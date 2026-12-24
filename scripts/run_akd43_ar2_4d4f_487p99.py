# ruff: noqa: E501
"""AKD-43: Ar II 4D/4F FAC ionization scenario and Ar II 487.99 nm state adjudication.

Research-only; Ar I / Ar II convergence scope. Ar III stays a closed boundary.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import time
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.kinetics.three_body_balance import three_body_from_ionization
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.akd_open_adas_research import load_nist_ar_ii_states, parse_adf04_research
from scripts.run_akd19_23_cr_full_research import (
    OPEN_ADAS_MANIFEST,
    REFERENCE_NE,
    REFERENCE_TOTAL_AR,
    TE_GRID,
    _load_yaml,
    _rate_at,
    _solve,
)
from scripts.run_akd31_38_science_convergence import (
    KEY_AR1_LINES,
    KEY_AR2_LINES,
    _fac_total_ionization,
    _line_list_for_sensitivity,
    _load_model_context,
    _verified_adf07_selection,
)
from scripts.run_akd42_ar1_ar2_crosschecks import FAC_AR2_MAP

TRACKED_SUMMARY = ROOT / "docs/AKD_43_AR2_4D4F_487P99_SUMMARY.json"


def _fractions(states, population) -> dict[str, float]:
    return {
        sp: float(sum(population[i] for i, state in enumerate(states) if state["species"] == sp) / REFERENCE_TOTAL_AR)
        for sp in ("ArI", "ArII", "ArIII")
    }


def _line_map(states, processes, population) -> dict[str, float]:
    return {
        row["transition_id"]: float(row["line_radiance_W_m2_sr"])
        for row in _line_list_for_sensitivity(states, processes, population)
    }


def _fac_calibrated_4d4f_curves(target_by_id) -> dict[str, np.ndarray]:
    fac_path = ROOT / "outputs/akd01-akd07/fac/akd33/ar2/ar2_ci/ar2_ci.cir"
    if not fac_path.is_file():
        raise FileNotFoundError(f"missing FAC Ar II output: {fac_path}")
    fac = _fac_total_ionization(fac_path)
    fac_temps = np.asarray(fac["temperatures_eV"], dtype=np.float64)
    adf_ground = _verified_adf07_selection("szd97_ar_ar1.dat", 1)
    ground_index = 0
    def fac_interp(index: int, te: float) -> float:
        return float(np.exp(np.interp(math.log(te), np.log(fac_temps), np.log(fac["totals"][index]))))
    curves = {}
    for fac_index, target_id in sorted(FAC_AR2_MAP.items()):
        if fac_index not in fac["totals"]:
            continue
        values = []
        for te in TE_GRID:
            fac_ground_raw = fac_interp(ground_index, float(te))
            adf_ground_rate = float(np.exp(np.interp(math.log(te), np.log(adf_ground["temperatures_eV"]), np.log(adf_ground["rates_m3_s"]))))
            calibration = adf_ground_rate / fac_ground_raw
            values.append(fac_interp(fac_index, float(te)) * calibration)
        curves[target_id] = np.asarray(values, dtype=np.float64)
    return curves


def _build_fac_4d4f_scenario(processes, target_by_id) -> tuple[list[dict[str, Any]], dict[str, np.ndarray]]:
    curves = _fac_calibrated_4d4f_curves(target_by_id)
    ion_ids = {p["process_id"]: p for p in processes if p["kind"] == "ionization"}
    # thresholds for 4D/4F initial terms from ADF07 selection 2/3
    term_threshold = {}
    sel2 = _verified_adf07_selection("szd97_ar_ar1.dat", 2)["threshold_eV"]
    sel3 = _verified_adf07_selection("szd97_ar_ar1.dat", 3)["threshold_eV"]
    for sid in ("ArII:T04", "ArII:T05", "ArII:T06", "ArII:T07"):
        term_threshold[sid] = float(sel2)
    for sid in ("ArII:T13", "ArII:T14", "ArII:T15", "ArII:T16"):
        term_threshold[sid] = float(sel3)
    # Preserve branch fractions per target state from baseline ionization processes.
    branch_fractions: dict[str, dict[str, np.ndarray]] = {}
    for sid in curves:
        related = [p for p in processes if p["kind"] == "ionization" and p["from_state"] == sid]
        if not related:
            continue
        total = np.zeros(len(TE_GRID), dtype=np.float64)
        for p in related:
            total += np.asarray(p["values"], dtype=np.float64)
        branch_fractions[sid] = {
            p["process_id"]: np.asarray(p["values"], dtype=np.float64) / np.maximum(total, 1e-300)
            for p in related
        }
    new_ion_values: dict[str, np.ndarray] = {}
    for sid, branches in branch_fractions.items():
        for pid, frac in branches.items():
            new_ion_values[pid] = frac * curves[sid]
    scenario_processes = []
    for p in processes:
        copied = dict(p)
        if p["process_id"] in new_ion_values:
            copied["values"] = tuple(float(v) for v in new_ion_values[p["process_id"]])
            copied["group"] = "ArII_ionization_FAC_4D4F_scenario"
            copied["source"] = "scenario_only FAC Ar II large calibrated to ADF07 ground; 4D/4F total ionization replaced preserving baseline ArIII branch fractions"
            scenario_processes.append(copied)
            continue
        if p["kind"] == "recombination" and p["rate_kind"] == "m6/s":
            inverse_id = f"ion:{p['to_state']}->{p['from_state']}"
            inverse_ion = ion_ids.get(inverse_id)
            if inverse_ion is not None and inverse_id in new_ion_values:
                lower = inverse_ion["from_state"]
                final = inverse_ion["to_state"]
                base_thr = term_threshold.get(lower)
                if base_thr is None:
                    base_thr = float(target_by_id[lower]["energy_eV"])
                threshold = base_thr + float(target_by_id[final]["energy_eV"])
                k_vals = new_ion_values[inverse_id]
                tbr_values = [
                    three_body_from_ionization(
                        float(k), float(te), ionization_energy_eV=threshold,
                        neutral_statistical_weight=int(target_by_id[lower]["degeneracy"]),
                        ion_statistical_weight=int(target_by_id[final]["degeneracy"]),
                    )
                    for k, te in zip(k_vals, TE_GRID, strict=True)
                ]
                copied["values"] = tuple(float(v) for v in tbr_values)
                copied["group"] = "ArII_TBR_FAC_4D4F_scenario"
                copied["source"] = "scenario_only detailed-balance inverse of FAC-calibrated 4D/4F ionization branch"
        scenario_processes.append(copied)
    return scenario_processes, curves


def _ionization_coeffs(states, state_ids, processes, target_by_id, population, te: float) -> dict[str, float]:
    index = {sid: i for i, sid in enumerate(state_ids)}
    charge = {"ArI": 0, "ArII": 1, "ArIII": 2}
    flux_ar2 = 0.0
    ground_rate = 0.0
    for process in processes:
        if process["kind"] != "ionization":
            continue
        if charge[target_by_id[process["from_state"]]["species"]] != 1:
            continue
        rate = _rate_at(te, REFERENCE_NE, process, 1.0)
        flux_ar2 += rate * float(population[index[process["from_state"]]])
        if process["from_state"] == "ArII:T01":
            ground_rate += rate / REFERENCE_NE
    n_ar2 = float(sum(population[i] for i, state in enumerate(states) if state["species"] == "ArII"))
    n_ar1 = float(sum(population[i] for i, state in enumerate(states) if state["species"] == "ArI"))
    flux_ar1 = 0.0
    for process in processes:
        if process["kind"] == "ionization" and charge[target_by_id[process["from_state"]]["species"]] == 0:
            flux_ar1 += _rate_at(te, REFERENCE_NE, process, 1.0) * float(population[index[process["from_state"]]])
    return {
        "ArII_ground_rate_m3_s": ground_rate,
        "ArII_population_weighted_effective_m3_s": flux_ar2 / max(REFERENCE_NE * n_ar2, 1e-300),
        "ArI_population_weighted_effective_m3_s": flux_ar1 / max(REFERENCE_NE * n_ar1, 1e-300),
    }


def _adjudicate_487p99(output_dir: Path) -> dict[str, Any]:
    manifest = _load_yaml(OPEN_ADAS_MANIFEST)
    entry = next(item for item in manifest["files"] if item["filename"] == "ssh42_cs_ic_ar1.dat")
    path = ROOT / entry["path"]
    adf = parse_adf04_research(
        path.read_text(encoding="utf-8", errors="replace"),
        filename=path.name,
        source_sha256=str(entry["sha256"]),
    )
    nist_states, _audit = load_nist_ar_ii_states(ROOT / "data/raw/nist_asd_ArII_vacuum_20261211.tsv")
    # Identity of ADF level 35: 3p44p, multiplicity 2, orbital l=2, odd, J=2.5
    target_identity = ("3p44p", 2, 2, "odd", 2.5)
    adf_candidates = [
        {
            "level_index": level.index,
            "raw_state": level.raw_state,
            "configuration_key": level.configuration_key,
            "multiplicity": level.multiplicity,
            "orbital_l": level.orbital_l,
            "parity": level.parity,
            "j": level.last_coupling_value,
            "excitation_energy_eV": level.excitation_energy_eV,
        }
        for level in adf.levels
        if (level.configuration_key, level.multiplicity, level.orbital_l, level.parity, level.last_coupling_value) == target_identity
    ]
    # NIST states matching 4p 2D* 5/2 or near 19.68 eV.
    nist_candidates = []
    for state in nist_states:
        # nist loader records term/j; select exact configuration/term/j via keys when present
        conf = str(state.get("conf", ""))
        term = str(state.get("term", ""))
        j_text = str(state.get("j_text", ""))
        if conf == "3s2.3p4.(3P).4p" and term.replace(" ", "") == "2D*" and j_text == "5/2":
            nist_candidates.append({
                "nist_conf": conf,
                "nist_term": term,
                "nist_j": j_text,
                "nist_energy_eV": state["energy_eV"],
                "parity": state.get("parity"),
                "multiplicity": state.get("multiplicity"),
                "orbital_l": state.get("orbital_l"),
            })
    # NIST lines for 487.99 nm class (air 487.99 -> vacuum ~488.1226)
    nist_lines = []
    with (ROOT / "data/raw/nist_asd_ArII_vacuum_20261211.tsv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            text = (row.get("obs_wl_vac(nm)") or "").strip()
            if not text:
                continue
            try:
                wl = float(text)
            except ValueError:
                continue
            if abs(wl - 488.12263) < 0.02:
                nist_lines.append({
                    "wavelength_vacuum_nm": wl,
                    "aki_s-1": (row.get("Aki(s^-1)") or "").strip(),
                    "lower_conf": (row.get("conf_i") or "").strip(),
                    "lower_term": (row.get("term_i") or "").strip(),
                    "lower_j": (row.get("J_i") or "").strip(),
                    "lower_energy_eV": (row.get("Ei(eV)") or "").strip(),
                    "upper_conf": (row.get("conf_k") or "").strip(),
                    "upper_term": (row.get("term_k") or "").strip(),
                    "upper_j": (row.get("J_k") or "").strip(),
                    "upper_energy_eV": (row.get("Ek(eV)") or "").strip(),
                })
    rows = []
    for adf_row in adf_candidates:
        for nist_row in nist_candidates:
            rows.append({
                "classic_air_nm": 487.99,
                "nist_obs_wavelength_vacuum_nm": 488.12263,
                "nist_aki_s-1": 8.23e7,
                "lower_state_target": "ArII:T11",
                "lines_from_nist": len(nist_lines),
                **adf_row,
                **nist_row,
                "abs_energy_difference_eV": abs(float(adf_row["excitation_energy_eV"]) - float(nist_row["nist_energy_eV"])),
                "identity_occurrences_in_adf04": len(adf_candidates),
                "nist_candidate_count": len(nist_candidates),
                "adjudication_status": "PENDING_MANUAL_MAPPING",
                "decision": "do_not_add_nearest_energy_state",
                "reason": "duplicate ADF04 identities and multiple NIST candidates; automatic nearest-energy mapping prohibited; NIST A=8.23e7 and lower ArII:T11 recorded for manual review",
            })
    write_csv(output_dir / "akd43_ar2_487p99_adjudication.csv", rows)
    return {
        "adf_candidate_count": len(adf_candidates),
        "adf_candidates": adf_candidates,
        "nist_candidate_count": len(nist_candidates),
        "nist_candidates": nist_candidates,
        "nist_lines_488p12nm": nist_lines,
        "rows": rows,
        "decision": "cannot uniquely add Ar II 4p 2D* 5/2 by nearest energy; manual adjudication required; classic 487.99 nm line remains missing from current target set",
    }


def _make_figure(rows, output_dir: Path) -> list[dict[str, Any]]:
    from scripts.atm08_13_common import configure_figure_style, save_figure
    configure_figure_style()
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(150.0 / 25.4, 2.9))
    fig.subplots_adjust(left=0.15, right=0.98, top=0.89, bottom=0.25, wspace=0.36)
    for scenario, color, marker in (("baseline", "#1F4E79", "o"), ("FAC_4D4F_scenario", "#B22222", "s")):
        sub = sorted([r for r in rows if r["scenario"] == scenario], key=lambda r: r["te_eV"])
        te = [r["te_eV"] for r in sub]
        axes[0].plot(te, [r["ArII_population_weighted_effective_m3_s"] for r in sub], marker=marker, ms=3, color=color, label=scenario)
    axes[0].plot([r["te_eV"] for r in rows if r["scenario"] == "baseline"], [r["ADF11_SCD_stage2_m3_s"] for r in rows if r["scenario"] == "baseline"], "^--", ms=3, color="#2E7D32", label="SCD stage2")
    axes[0].set_xlabel("electron temperature (eV)")
    axes[0].set_ylabel("Ar II effective ionization (m$^3$ s$^{-1}$)")
    axes[0].set_title("(a) Ar II ionization")
    axes[0].legend(frameon=False, fontsize=6)
    for scenario, color, marker in (("baseline", "#1F4E79", "o"), ("FAC_4D4F_scenario", "#B22222", "s")):
        sub = sorted([r for r in rows if r["scenario"] == scenario], key=lambda r: r["te_eV"])
        axes[1].plot([r["te_eV"] for r in sub], [r["fraction_ArIII"] for r in sub], marker=marker, ms=3, color=color, label=f"{scenario} ArIII")
    axes[1].set_xlabel("electron temperature (eV)")
    axes[1].set_ylabel("Ar III boundary fraction")
    axes[1].set_title("(b) Ar III boundary fraction")
    axes[1].legend(frameon=False, fontsize=6)
    return [save_figure(fig, output_dir / "figures", "fig_akd43_fac_4d4f_scenario", "AKD-43 Ar II 4D/4F FAC ionization scenario and Ar III boundary fraction")]


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    old_summary, old_root, line_rows, states, target_by_id, state_ids, processes, meta, ref = _load_model_context()
    run_id, output_dir = new_run_dir("akd43", run_id)
    fac_processes, fac_curves = _build_fac_4d4f_scenario(processes, target_by_id)
    from scripts.run_akd31_38_science_convergence import _adf11_bilinear_stage
    from scripts.run_akd40_recombination_closure import _load_scd
    scd = _load_scd()
    rows = []
    baseline_by_te = {}
    for scenario, variant in (("baseline", processes), ("FAC_4D4F_scenario", fac_processes)):
        for te in (1.0, 1.5, 2.0, 2.5, 3.0):
            solved = _solve(state_ids, variant, te=te, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR)
            pops = solved["population_m3"]
            frac = _fractions(states, pops)
            coeffs = _ionization_coeffs(states, state_ids, variant, target_by_id, pops, te)
            lines = _line_map(states, variant, pops)
            if scenario == "baseline":
                baseline_by_te[te] = dict(lines)
            baseline_at_te = baseline_by_te[te]
            key_changes = {
                key: abs(lines.get(key, 0.0) - baseline_at_te.get(key, 0.0)) / max(abs(baseline_at_te.get(key, 0.0)), 1e-300)
                for key in (*KEY_AR1_LINES, *KEY_AR2_LINES)
                if baseline_at_te.get(key, 0.0) > 0.0
            }
            scd_stage2 = _adf11_bilinear_stage(scd, 2, te, REFERENCE_NE) * 1e-6
            rows.append({
                "scenario": scenario,
                "te_eV": te,
                **coeffs,
                "ADF11_SCD_stage2_m3_s": scd_stage2,
                "ground_rate_over_SCD2": coeffs["ArII_ground_rate_m3_s"] / max(scd_stage2, 1e-300),
                "population_weighted_over_SCD2": coeffs["ArII_population_weighted_effective_m3_s"] / max(scd_stage2, 1e-300),
                "fraction_ArI": frac["ArI"],
                "fraction_ArII": frac["ArII"],
                "fraction_ArIII": frac["ArIII"],
                "max_key_line_relative_change_vs_baseline": max(key_changes.values()) if key_changes else 0.0,
                "relative_residual": solved["relative_residual"],
                **{f"line_{key}": lines.get(key) for key in (*KEY_AR1_LINES, *KEY_AR2_LINES)},
            })
    write_csv(output_dir / "akd43_ar2_4d4f_fac_scenario.csv", rows)
    adjudication = _adjudicate_487p99(output_dir)
    figures = _make_figure(rows, output_dir)
    fac_rows = [row for row in rows if row["scenario"] == "FAC_4D4F_scenario"]
    base_rows = [row for row in rows if row["scenario"] == "baseline"]
    summary = {
        "milestone": "AKD-43 Ar II 4D/4F FAC scenario and 487.99 nm adjudication",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "scope": "Ar I/Ar II convergence; Ar III closed boundary only",
        "baseline_run_id": old_summary["run_id"],
        "fac_4d4f_scenario": {
            "rows": rows,
            "mapped_4d4f_states": sorted(fac_curves),
            "max_ArIII_fraction_relative_change_vs_baseline": max(
                abs(a["fraction_ArIII"] - b["fraction_ArIII"]) / max(abs(b["fraction_ArIII"]), 1e-300)
                for a, b in zip(fac_rows, base_rows, strict=True)
            ),
            "max_key_line_relative_change_vs_baseline": max(row["max_key_line_relative_change_vs_baseline"] for row in fac_rows),
            "note": "FAC Ar II large 4D/4F total ionization calibrated to ADF07 ground; branch fractions to ArIII preserved; TBR recomputed; scenario only; mapping config+2J energy cross-check not approved identity.",
        },
        "ar2_487p99_adjudication": adjudication,
        "figures": figures,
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
        "run_id": summary["run_id"],
        "output_root": summary["output_root"],
        "elapsed_s": summary["elapsed_s"],
        "fac_scenario_states": len(summary["fac_4d4f_scenario"]["mapped_4d4f_states"]),
        "max_ArIII_fraction_change": summary["fac_4d4f_scenario"]["max_ArIII_fraction_relative_change_vs_baseline"],
        "adf_487p99_candidates": summary["ar2_487p99_adjudication"]["adf_candidate_count"],
        "nist_487p99_candidates": summary["ar2_487p99_adjudication"]["nist_candidate_count"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
