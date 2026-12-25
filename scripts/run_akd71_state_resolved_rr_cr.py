# ruff: noqa: E501
"""AKD-71: build Hub state-resolved FAC RR candidate dataset and compare with old empirical RR CR model."""

from __future__ import annotations

import argparse
import csv
import json
import time
from collections import defaultdict
from typing import Any

import numpy as np
from scipy.constants import c as SPEED_OF_LIGHT
from scipy.constants import h as PLANCK
from scipy.constants import pi

from arspectwin.atomic.data_hub import DataWorkbench
from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.kinetics.atomic_dataset_solver import solve_atomic_kinetic_dataset
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.ar1_4s_classification import classify_ar1_4s_levels
from scripts.run_adh13_dataset_binding import _build_dataset_from_processes
from scripts.run_akd19_23_cr_full_research import (
    LOS_M,
    REFERENCE_NE,
    REFERENCE_TOTAL_AR,
    TE_GRID,
)
from scripts.run_akd31_38_science_convergence import _load_model_context
from scripts.run_akd61_ar1_4s4p_ionization import _map_levels, _target_ar1_levels

TRACKED_SUMMARY = ROOT / "docs/AKD_71_STATE_RESOLVED_RR_CR_SUMMARY.json"
AKD69_SUMMARY = ROOT / "docs/AKD_69_RR_DEFINITION_INTEGRATION_SUMMARY.json"
AKD57_SUMMARY = ROOT / "docs/AKD_57_RR_GRADED_CONFIG_SUMMARY.json"
KEY_LINES = {"ArI_750p59_nm": 750.59, "ArI_811p75_nm": 811.75, "ArII_432p93_nm": 434.93, "ArII_480p74_nm": 480.74}


def _temp_columns(temps: list[float]) -> list[str]:
    return [f"rr_rate_T{float(t):g}_m3_s" for t in temps]


def _interp_loglog(temps: np.ndarray, values: np.ndarray, target: np.ndarray) -> np.ndarray:
    if np.any(temps <= 0) or np.any(values <= 0):
        return np.interp(target, temps, values)
    return np.exp(np.interp(np.log(target), np.log(temps), np.log(values)))


def _line_map(dataset, population: dict[str, float]) -> list[dict[str, Any]]:
    levels = {level.level_id: level for level in dataset.snapshot.levels}
    lines = []
    for tr in dataset.snapshot.transitions:
        n_upper = float(population[tr.upper_level_id])
        wavelength_nm = float(tr.wavelength_nm)
        photon_energy_j = PLANCK * SPEED_OF_LIGHT / (wavelength_nm * 1e-9)
        radiance = n_upper * float(tr.einstein_a_s) * photon_energy_j * LOS_M / (4.0 * pi)
        lines.append({
            "transition_id": tr.transition_id,
            "species": levels[tr.upper_level_id].species,
            "wavelength_nm": wavelength_nm,
            "upper_population_m3": n_upper,
            "energy_radiance_W_m2_sr": radiance,
        })
    return lines


def _nearest_radiance(lines: list[dict[str, Any]], wl: float) -> float:
    return float(min(lines, key=lambda row: abs(row["wavelength_nm"] - wl))["energy_radiance_W_m2_sr"])


def _metrics(dataset, provenance: list[dict[str, Any]], te: float, ne: float, total: float) -> dict[str, Any]:
    solved = solve_atomic_kinetic_dataset(dataset, te_eV=te, ne_m3=ne, total_ar_m3=total)
    pops = solved["population_m3"]
    levels = {level.level_id: level for level in dataset.snapshot.levels}
    groups = {row["process_id"]: row.get("process_group", "") for row in provenance}
    # Kinetic fluxes
    flux_by_group = defaultdict(float)
    flux_by_kind = defaultdict(float)
    for p in dataset.processes:
        vals = p.values_si()
        coeff = float(vals[0] if len(p.grid_eV) == 1 else np.interp(te, np.asarray(p.grid_eV), np.asarray(vals)))
        unit = str(p.unit)
        if p.recombination_mechanism == "three_body":
            unit = "m6/s"
        rate_s = coeff * (ne * ne if unit == "m6/s" else ne)
        flux = rate_s * float(pops[p.from_level_id])
        flux_by_group[groups.get(p.process_id, p.source_id)] += flux
        flux_by_kind[str(p.kind)] += flux
    # ArII->ArI gross recombination and ArI->ArII ionization net stage flux
    recomb_flux = 0.0
    ion_flux = 0.0
    for p in dataset.processes:
        vals = p.values_si()
        coeff = float(vals[0] if len(p.grid_eV) == 1 else np.interp(te, np.asarray(p.grid_eV), np.asarray(vals)))
        unit = str(p.unit)
        if p.recombination_mechanism == "three_body":
            unit = "m6/s"
        rate_s = coeff * (ne * ne if unit == "m6/s" else ne)
        flux = rate_s * float(pops[p.from_level_id])
        if p.kind == "recombination" and levels[p.from_level_id].species == "ArII" and levels[p.to_level_id].species == "ArI":
            recomb_flux += flux
        if p.kind == "ionization" and levels[p.from_level_id].species == "ArI" and levels[p.to_level_id].species == "ArII":
            ion_flux += flux
    lines = _line_map(dataset, pops)
    visible = [row for row in lines if 300.0 <= row["wavelength_nm"] <= 900.0]
    key = {name: _nearest_radiance(lines, wl) for name, wl in KEY_LINES.items()}
    ar1_4s_classes = classify_ar1_4s_levels(dataset.snapshot.levels)
    metastable = ar1_4s_classes["metastable"]
    resonance = ar1_4s_classes["resonance"]
    emitting = [level.level_id for level in dataset.snapshot.levels if ".4p" in str(level.configuration or "")]
    return {
        "te_eV": te, "ne_m3": ne,
        "fractions": solved["fractions"],
        "relative_residual": solved["relative_residual"],
        "total_density_relative_error": abs(sum(pops.values()) - total) / total,
        "metastable_ArI_4s_fraction": float(sum(pops[sid] for sid in metastable) / total),
        "resonance_ArI_4s_fraction": float(sum(pops[sid] for sid in resonance) / total),
        "metastable_ArI_4s_state_ids": sorted(metastable),
        "resonance_ArI_4s_state_ids": sorted(resonance),
        "metastable_state_populations_m3": {sid: float(pops[sid]) for sid in sorted(metastable)},
        "emitting_4p_population_fraction": float(sum(pops[sid] for sid in emitting) / total),
        "flux_by_group_m-3_s-1": dict(flux_by_group),
        "flux_by_kind_m-3_s-1": dict(flux_by_kind),
        "gross_recomb_flux_ArII_to_ArI_m-3_s-1": recomb_flux,
        "gross_ion_flux_ArI_to_ArII_m-3_s-1": ion_flux,
        "net_ArII_to_ArI_recomb_flux_m-3_s-1": recomb_flux - ion_flux,
        "full_band_line_sum_W_m2_sr": float(sum(row["energy_radiance_W_m2_sr"] for row in lines)),
        "full_band_line_count": len(lines),
        "visible_NIR_300_900_line_sum_W_m2_sr": float(sum(row["energy_radiance_W_m2_sr"] for row in visible)),
        "visible_NIR_300_900_line_count": len(visible),
        "key_lines_W_m2_sr": key,
        "line_ratios": {
            "ArII_480p74_over_434p93": key["ArII_480p74_nm"] / max(key["ArII_432p93_nm"], 1e-300),
            "ArI_811p75_over_750p59": key["ArI_811p75_nm"] / max(key["ArI_750p59_nm"], 1e-300),
        },
        "population_m3": pops,
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd71", run_id)
    workbench = DataWorkbench(ROOT)
    _old_summary, _old_root, _rows, states, target_by_id, state_ids, baseline_processes, _meta, ref = _load_model_context()
    akd69 = json.loads(AKD69_SUMMARY.read_text(encoding="utf-8"))
    channel_csv = ROOT / akd69["channel_rows_local_csv"]
    with channel_csv.open(encoding="utf-8", newline="") as stream:
        channels = list(csv.DictReader(stream))
    akd57 = json.loads(AKD57_SUMMARY.read_text(encoding="utf-8"))
    source_temps = np.asarray(akd57["temperatures_eV"], dtype=np.float64)
    columns = _temp_columns(akd57["temperatures_eV"])
    # Verify tier8 levels and map bound states to target states.
    rr_summary_path = ROOT / akd69["raw_rr"]["lev_path"]
    levels = parse_fac_levels(rr_summary_path)
    ar1_targets = _target_ar1_levels(states)
    shell_mapping, mapping_rows = _map_levels(levels, ar1_targets)
    ground_index = next(int(level["index"]) for level in levels if str(level["configuration"]).replace(".", "") == "3p6")
    lower_to_target = {ground_index: "ArI:T01", **shell_mapping}
    mapping_valid = len(lower_to_target) == 15 and len(set(lower_to_target.values())) == 15
    upper_to_target = {3: "ArII:T01", 1: "ArII:T02"}
    # Compute per-channel mapped/unresolved rates and collect FAC RR processes.
    fac_processes = []
    unresolved_rows = []
    mapped_rows = []
    for row in channels:
        lower_idx = int(row["lower_index"])
        upper_j = int(row["upper_two_j"])
        upper_target = upper_to_target.get(upper_j)
        lower_target = lower_to_target.get(lower_idx)
        rates = np.asarray([float(row[col]) for col in columns], dtype=np.float64)
        series_te = _interp_loglog(source_temps, np.maximum(rates, 0.0), np.asarray(TE_GRID, dtype=np.float64))
        if upper_target is not None and lower_target is not None:
            mapped_rows.append({
                "lower_index": lower_idx, "lower_target": lower_target, "upper_two_j": upper_j, "upper_target": upper_target,
                "lower_configuration": row["lower_configuration"], "threshold_eV": float(row["threshold_eV"]),
                "fac_rate_at_2eV_m3_s": float(rates[list(akd57["temperatures_eV"]).index(2.0)]),
            })
            fac_processes.append({
                "process_id": f"fac_rr:{upper_target}->{lower_target}",
                "from_state": upper_target,
                "to_state": lower_target,
                "kind": "recombination",
                "group": "ArII_RR_FAC_state_resolved",
                "grade": "C",
                "rate_kind": "m3/s",
                "values": tuple(float(v) for v in series_te),
                "source": f"AKD-69/71 FAC RRTable unweighted state-resolved block lower={lower_idx} upper={upper_j} threshold={float(row['threshold_eV']):.6g} eV; robust Maxwell integration; research candidate",
                "source_id_override": "fac_akd69_rr_state_resolved",
                "source_asset_id": "fac_akd69_rr_tier8_unweighted",
                "conversion_method": "FAC PrintRRTable cross section 10^-20 cm^2 -> m^2 x1e-24; segment log-log Maxwell integration; log-log interpolation to TE_GRID",
                "quality_state": "research_candidate_state_resolved_rr_pending_human_review",
            })
        else:
            unresolved_rows.append({
                "lower_index": lower_idx, "lower_configuration": row["lower_configuration"], "lower_two_j": int(row["lower_two_j"]),
                "upper_two_j": upper_j, "threshold_eV": float(row["threshold_eV"]),
                "rate_2eV_m3_s": float(rates[list(akd57["temperatures_eV"]).index(2.0)]),
            })
    # Replace old empirical ArII_RR_C processes; keep DR, TBR and ArIII boundary untouched.
    old_rr_ids = [p["process_id"] for p in baseline_processes if p["group"] == "ArII_RR_C"]
    candidate_processes = [p for p in baseline_processes if p["group"] != "ArII_RR_C"] + fac_processes
    # High-Rydberg boundary accounting (unmapped final states omitted, never assigned to ground).
    unresolved_by_upper = {}
    for temp in akd57["temperatures_eV"]:
        col = f"rr_rate_T{float(temp):g}_m3_s"
        for upper_j in sorted(upper_to_target):
            mapped_sum = sum(float(r[col]) for r in channels if int(r["upper_two_j"]) == upper_j and int(r["lower_index"]) in lower_to_target)
            unresolved_sum = sum(float(r[col]) for r in channels if int(r["upper_two_j"]) == upper_j and int(r["lower_index"]) not in lower_to_target)
            unresolved_by_upper.setdefault(upper_to_target[upper_j], {})[f"{float(temp):g}_eV"] = {
                "mapped_rate_m3_s": mapped_sum, "unresolved_high_rydberg_rate_m3_s": unresolved_sum,
                "mapped_fraction": mapped_sum / max(mapped_sum + unresolved_sum, 1e-300),
            }
    write_csv(output_dir / "akd71_state_mapping.csv", [
        {**row, "mapping_basis": "AKD-61 core/2J/energy-rank mapping; ground 3p6 J=0 unique"} for row in mapping_rows
    ])
    write_csv(output_dir / "akd71_mapped_fac_rr_channels.csv", mapped_rows)
    write_csv(output_dir / "akd71_unresolved_high_rydberg_channels.csv", unresolved_rows)
    extra_sources = {
        "fac_akd69_rr_state_resolved": {"restricted": True, "sha256": sha256_file(channel_csv)},
    }
    datasets = {}
    provenance_by_scenario = {}
    for name, procs, snapshot in (
        ("baseline_empirical_RR", baseline_processes, "akd71-baseline-empirical-rr"),
        ("FAC_state_resolved_RR_candidate", candidate_processes, "akd71-fac-state-resolved-rr"),
    ):
        dataset_path = output_dir / f"akd71_{name}_dataset.json"
        dataset, provenance, validation = _build_dataset_from_processes(
            workbench=workbench, states=states, target_by_id=target_by_id, processes=procs,
            snapshot_id=f"{snapshot}-53state-v1.0.0", output_path=dataset_path,
            extra_sources=extra_sources, provenance_tag=name,
        )
        datasets[name] = {
            "dataset": dataset, "provenance": provenance, "validation": validation,
            "dataset_path": dataset_path.relative_to(ROOT).as_posix(),
            "dataset_sha256": sha256_file(dataset_path),
            "quality_research": workbench.gate.evaluate_cr_dataset(dataset, policy="research_scenario", provenance_rows=provenance).to_dict(),
            "quality_strict": workbench.gate.evaluate_cr_dataset(dataset, policy="strict", provenance_rows=provenance).to_dict(),
        }
        provenance_by_scenario[name] = provenance
    conditions = []
    comparison_rows = []
    for name in datasets:
        dataset = datasets[name]["dataset"]
        prov = provenance_by_scenario[name]
        for te in (1.5, 2.0, 2.5):
            metrics = _metrics(dataset, prov, float(te), REFERENCE_NE, REFERENCE_TOTAL_AR)
            metrics.pop("population_m3", None)
            conditions.append({"dataset": name, **metrics})
            comparison_rows.append({
                "dataset": name, "te_eV": float(te), "fraction_ArI": metrics["fractions"]["ArI"], "fraction_ArII": metrics["fractions"]["ArII"], "fraction_ArIII": metrics["fractions"]["ArIII"],
                "metastable_ArI_4s_fraction": metrics["metastable_ArI_4s_fraction"],
                "emitting_4p_population_fraction": metrics["emitting_4p_population_fraction"],
                "gross_recomb_flux_m-3_s-1": metrics["gross_recomb_flux_ArII_to_ArI_m-3_s-1"],
                "net_recomb_flux_m-3_s-1": metrics["net_ArII_to_ArI_recomb_flux_m-3_s-1"],
                "full_band_line_sum_W_m2_sr": metrics["full_band_line_sum_W_m2_sr"],
                "visible_NIR_line_sum_W_m2_sr": metrics["visible_NIR_300_900_line_sum_W_m2_sr"],
                "ArII_ratio_480p74_over_434p93": metrics["line_ratios"]["ArII_480p74_over_434p93"],
                "ArI_ratio_811p75_over_750p59": metrics["line_ratios"]["ArI_811p75_over_750p59"],
            })
    write_csv(output_dir / "akd71_rr_cr_comparison.csv", comparison_rows)
    base2 = next(row for row in conditions if row["dataset"] == "baseline_empirical_RR" and row["te_eV"] == 2.0)
    fac2 = next(row for row in conditions if row["dataset"] == "FAC_state_resolved_RR_candidate" and row["te_eV"] == 2.0)
    difference = {
        "fractions_delta_ArI": fac2["fractions"]["ArI"] - base2["fractions"]["ArI"],
        "fractions_delta_ArII": fac2["fractions"]["ArII"] - base2["fractions"]["ArII"],
        "fractions_delta_ArIII": fac2["fractions"]["ArIII"] - base2["fractions"]["ArIII"],
        "relative_change_gross_recomb_flux": fac2["gross_recomb_flux_ArII_to_ArI_m-3_s-1"] / max(base2["gross_recomb_flux_ArII_to_ArI_m-3_s-1"], 1e-300) - 1.0,
        "net_recomb_flux_delta_m-3_s-1": fac2["net_ArII_to_ArI_recomb_flux_m-3_s-1"] - base2["net_ArII_to_ArI_recomb_flux_m-3_s-1"],
        "note_net_flux": "Steady-state net stage flux is near solver residual for both closed models; gross recombination flux is the meaningful comparison here.",
        "relative_change_visible_NIR_radiance": fac2["visible_NIR_300_900_line_sum_W_m2_sr"] / max(base2["visible_NIR_300_900_line_sum_W_m2_sr"], 1e-300) - 1.0,
        "relative_change_full_band_radiance": fac2["full_band_line_sum_W_m2_sr"] / max(base2["full_band_line_sum_W_m2_sr"], 1e-300) - 1.0,
        "relative_change_metastable_fraction": fac2["metastable_ArI_4s_fraction"] / max(base2["metastable_ArI_4s_fraction"], 1e-300) - 1.0,
    }
    checks = {
        "state_mapping_15_unique": mapping_valid,
        "old_empirical_RR_replaced_not_added": len(old_rr_ids) == 2 and not any(p["group"] == "ArII_RR_C" for p in candidate_processes),
        "fac_channels_in_dataset": sum(1 for p in candidate_processes if p["group"] == "ArII_RR_FAC_state_resolved") == len(fac_processes),
        "dr_tbr_ar3_unchanged": all(sum(1 for p in baseline_processes if p["group"] == g) == sum(1 for p in candidate_processes if p["group"] == g) for g in ("ArII_DR_C", "ArI_TBR_C", "ArII_TBR_C", "ArIII_RR_C", "ArIII_DR_C")),
        "candidate_research_accepted_with_warnings": datasets["FAC_state_resolved_RR_candidate"]["quality_research"]["accepted"] and datasets["FAC_state_resolved_RR_candidate"]["quality_strict"]["accepted"] is False,
        "candidate_dataset_changed": datasets["FAC_state_resolved_RR_candidate"]["dataset_sha256"] != datasets["baseline_empirical_RR"]["dataset_sha256"],
        "full_visible_band_separated": {"full_band_line_sum_W_m2_sr", "visible_NIR_300_900_line_sum_W_m2_sr"} <= set(fac2),
    }
    summary = {
        "milestone": "AKD-71 state-resolved FAC RR candidate dataset and CR comparison",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "fac_rr_source": {"akd69_run_id": akd69["run_id"], "raw_rr": akd69["raw_rr"], "unweighted_channel_csv": channel_csv.relative_to(ROOT).as_posix(), "channel_count": len(channels)},
        "state_mapping": {"mapped_bound_levels": len(lower_to_target), "unique_target_count": len(set(lower_to_target.values())), "upper_map": upper_to_target, "mapping_valid": mapping_valid},
        "process_replacement": {
            "old_empirical_RR_process_ids": old_rr_ids,
            "old_RR_process_count": len(old_rr_ids),
            "new_FAC_state_resolved_process_count": len(fac_processes),
            "baseline_kinetic_process_count": sum(1 for p in baseline_processes if p["kind"] != "radiative"),
            "candidate_kinetic_process_count": sum(1 for p in candidate_processes if p["kind"] != "radiative"),
            "note": "Old ArII_RR_C processes are replaced, not added to; DR, TBR and ArIII boundary remain separately identified.",
        },
        "high_rydberg_boundary": {
            "mapped_fraction_by_upper_temperature": unresolved_by_upper,
            "treatment": "Unmapped high-Rydberg final Ar I states are not assigned to ground and not added to the 53-state baseline; their rate is retained as an explicit open-boundary fraction. No fictitious cascade/reionization rates were invented.",
            "unresolved_channel_count": len(unresolved_rows),
        },
        "datasets": {
            name: {
                "dataset_path": item["dataset_path"], "dataset_sha256": item["dataset_sha256"],
                "level_count": item["validation"]["level_count"], "transition_count": item["validation"]["transition_count"],
                "kinetic_process_count": item["validation"]["kinetic_process_count"],
                "provenance_rows": len(item["provenance"]),
                "quality_research_state": item["quality_research"]["state"], "quality_research_accepted": item["quality_research"]["accepted"],
                "quality_strict_state": item["quality_strict"]["state"], "quality_strict_accepted": item["quality_strict"]["accepted"],
            } for name, item in datasets.items()
        },
        "conditions": conditions,
        "at_2eV_comparison": {"baseline_empirical_RR": base2, "FAC_state_resolved_RR_candidate": fac2, "difference": difference},
        "checks": checks,
        "limitations": [
            "High-Rydberg final states outside the 53-state target set account for the reported unmapped fraction; they are not folded into ground and remain an explicit boundary scenario.",
            "FAC RR state-resolved channels are research candidates pending human review and Rydberg-tail convergence; all data remain research_only with production_admission=false.",
            "The candidate replaces old empirical RR only; it does not modify ionization, DR, TBR or Ar III boundary processes.",
        ],
        "status": "PASS" if all(checks.values()) else "CHECK",
    }
    write_json(output_dir / "summary.json", summary)
    write_json(TRACKED_SUMMARY, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({
        "run_id": summary["run_id"], "output_root": summary["output_root"], "elapsed_s": summary["elapsed_s"],
        "status": summary["status"], "checks": summary["checks"],
        "process_replacement": summary["process_replacement"],
        "at_2eV_difference": summary["at_2eV_comparison"]["difference"],
        "datasets": summary["datasets"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
