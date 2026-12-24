# ruff: noqa: E501
"""ADH-09 follow-up: controlled Ar I 4s/4p FAC task, candidate ingest and CR scenario (research only)."""

from __future__ import annotations

import argparse
import json
import math
import time
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub import AtomicCatalog, DataWorkbench, FacTaskConfig
from arspectwin.atomic.data_hub.adapters import NormalizedBundle
from arspectwin.atomic.data_hub.fac_backend import (
    parse_fac_levels,
    parse_fac_rate_table,
    summarize_fac_rate_table,
)
from arspectwin.atomic.data_hub.models import ParsedSummary
from arspectwin.kinetics.three_body_balance import three_body_from_ionization
from arspectwin.simulate.ar_coupled_theory import _IONIZATION_ENERGY_EV
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.run_adh01_08_atomic_data_hub import (
    TRACKED_CATALOG_SNAPSHOT,
    _candidate_asset_from_fac,
    _catalog_snapshot,
    _fractions_from_pop,
    _line_list,
    _line_ratio,
)
from scripts.run_akd19_23_cr_full_research import (
    REFERENCE_NE,
    REFERENCE_TE,
    REFERENCE_TOTAL_AR,
    TE_GRID,
    _solve,
)
from scripts.run_akd31_38_science_convergence import (
    _fac_total_ionization,
    _load_model_context,
    _map_fac_state_to_target,
    _verified_adf07_selection,
)

TRACKED_SUMMARY = ROOT / "docs/ADH_09_AR1_4S4P_FAC_FOLLOWUP_SUMMARY.json"


def _make_task(raw: dict[str, Any]) -> FacTaskConfig:
    return FacTaskConfig(
        task_id=str(raw["task_id"]),
        calc_type=raw["calc_type"],
        species=raw["species"],
        configs={str(k): str(v) for k, v in raw["configs"].items()},
        lower_groups=tuple(str(v) for v in raw["lower_groups"]),
        upper_groups=tuple(str(v) for v in raw["upper_groups"]),
        temperatures_eV=tuple(float(v) for v in raw["temperatures_eV"]),
        output_prefix=str(raw["output_prefix"]),
        mode=str(raw["mode"]),  # type: ignore[arg-type]
        existing_directory=raw.get("existing_directory"),
        notes=tuple(str(v) for v in raw.get("notes", [])),
    )


def _fac_interp(totals: dict[int, np.ndarray], temps: np.ndarray, idx: int, te: float) -> float:
    rates = np.asarray(totals[idx], dtype=np.float64)
    return float(np.exp(np.interp(math.log(te), np.log(temps), np.log(rates))))


def run_followup(run_id: str | None = None, *, force_fac: bool = False, timeout_s: int = 300) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("adh09", run_id)
    workbench = DataWorkbench(ROOT)
    gap = workbench.gap_analysis()
    raw = gap["generated_fac_configs"]["adh_gap_ar1_4s4p_ci"]
    task = _make_task(raw)
    result = workbench.backend.run(task, force=force_fac, timeout_s=timeout_s)
    write_json(output_dir / "adh09_fac_task.json", result.to_dict())
    summary: dict[str, Any] = {
        "milestone": "ADH-09 Ar I 4s/4p FAC gap follow-up",
        "date": "2026-12-24",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": 0.0,
        "research_only": True,
        "production_admission": False,
        "scope": "Ar I 4s/4p P0 ionization gap follow-up; research candidate only",
        "task": result.to_dict(),
    }
    if result.status != "completed":
        summary["status"] = result.status
        summary["blocked_reason"] = result.message
        summary["research_only"] = True
        summary["production_admission"] = False
        write_json(output_dir / "summary.json", summary)
        write_json(TRACKED_SUMMARY, summary)
        return summary

    work_dir = ROOT / result.work_directory
    new_lev = work_dir / f"{task.output_prefix}.lev"
    new_cir = work_dir / f"{task.output_prefix}.cir"
    old_lev = ROOT / "outputs/akd01-akd07/fac/akd33/ar1/ar1_ci/ar1_ci.lev"
    old_cir = ROOT / "outputs/akd01-akd07/fac/akd33/ar1/ar1_ci/ar1_ci.cir"
    new_levels = parse_fac_levels(new_lev)
    old_levels = parse_fac_levels(old_lev)
    _old_summary, _old_root, _line_rows, states, target_by_id, state_ids, processes, _meta, ref_solution = _load_model_context()
    baseline_pop = np.asarray(ref_solution["population_m3"], dtype=np.float64)

    # State mapping: explicit config+2J mapping from existing helper; record all Ar I matches/unmapped.
    mapping_rows: list[dict[str, Any]] = []
    state_map: dict[str, int] = {}
    for level in new_levels:
        target_id, diff, note = _map_fac_state_to_target(level, states, "ArI")
        row = {
            "fac_index": int(level["index"]),
            "fac_configuration": level["configuration"],
            "fac_two_j": int(level["two_j"]),
            "fac_energy_eV": float(level["energy_eV"]),
            "target_state_id": target_id,
            "mapping_note": note,
            "energy_difference_eV": diff,
            "status": "mapped" if target_id else "unmapped",
        }
        mapping_rows.append(row)
        if target_id in ("ArI:T02", "ArI:T03", "ArI:T04", "ArI:T05"):
            state_map[target_id] = int(level["index"])
    write_csv(output_dir / "adh09_state_mapping_verification.csv", mapping_rows)
    if sorted(state_map) != ["ArI:T02", "ArI:T03", "ArI:T04", "ArI:T05"]:
        raise ValueError(f"incomplete Ar I 4s FAC mapping: {sorted(state_map)}")

    # Compare structure with existing larger-config AKD33 Ar I FAC output for common level key.
    def level_key(level: dict[str, Any]) -> tuple[str, int, str]:
        return (str(level["configuration"]).replace(".", ""), int(level["two_j"]), str(level["tail"]))

    new_by_key = {level_key(level): level for level in new_levels}
    old_by_key = {level_key(level): level for level in old_levels}
    common_keys = sorted(set(new_by_key) & set(old_by_key))
    energy_diffs = [
        abs(float(new_by_key[key]["energy_eV"]) - float(old_by_key[key]["energy_eV"]))
        for key in common_keys
    ]
    new_blocks = parse_fac_rate_table(new_cir)
    old_blocks = parse_fac_rate_table(old_cir)
    new_index_key = {int(level["index"]): level_key(level) for level in new_levels}
    old_index_key = {int(level["index"]): level_key(level) for level in old_levels}
    old_block_by_key = {
        (old_index_key.get(int(b["lower_index"])), old_index_key.get(int(b["upper_index"]))): b
        for b in old_blocks
    }
    common_blocks: list[tuple[tuple[str, int, str], tuple[str, int, str]]] = []
    block_diffs: list[float] = []
    for block in new_blocks:
        pair = (
            new_index_key.get(int(block["lower_index"])),
            new_index_key.get(int(block["upper_index"])),
        )
        match = old_block_by_key.get(pair)
        if pair[0] is None or pair[1] is None or match is None:
            continue
        a = np.asarray(block["rows"], dtype=np.float64)
        b = np.asarray(match["rows"], dtype=np.float64)
        if a.shape == b.shape and a.size:
            common_blocks.append(pair)
            rel = np.abs(a[:, 2] - b[:, 2]) / np.maximum(np.abs(b[:, 2]), 1e-300)
            block_diffs.extend(float(v) for v in rel)

    # Calibrate new task Ar I 4s rates to ADF07 dere07 ground at each Te, as AKD-39 convention.
    fac = _fac_total_ionization(new_cir)
    fac_temps = np.asarray(fac["temperatures_eV"], dtype=np.float64)
    adf_ground = _verified_adf07_selection("dere07_ar.dat", 1)
    ground_index = next(
        idx for idx, level in fac["levels"].items()
        if str(level["configuration"]).replace(".", "") == "3p6" and int(level["two_j"]) == 0
    )
    calibrated_by_te: dict[float, dict[str, float]] = {}
    rate_rows: list[dict[str, Any]] = []
    ratio_samples: list[float] = []
    for te in TE_GRID:
        if te < float(fac_temps[0]) or te > float(fac_temps[-1]):
            continue
        fac_ground = _fac_interp(fac["totals"], fac_temps, ground_index, float(te))
        adf_ground_rate = float(
            np.exp(np.interp(math.log(float(te)), np.log(adf_ground["temperatures_eV"]), np.log(adf_ground["rates_m3_s"])))
        )
        scale = adf_ground_rate / fac_ground
        calibrated = {
            sid: _fac_interp(fac["totals"], fac_temps, idx, float(te)) * scale
            for sid, idx in state_map.items()
        }
        calibrated_by_te[float(te)] = calibrated
        baseline_total = {
            sid: float(
                sum(
                    np.interp(float(te), TE_GRID, np.asarray(p["values"], dtype=np.float64))
                    for p in processes if p["kind"] == "ionization" and p["from_state"] == sid
                )
            )
            for sid in state_map
        }
        ratios = {sid: calibrated[sid] / max(baseline_total[sid], 1e-300) for sid in state_map}
        ratio_samples.extend(ratios.values())
        rate_rows.append(
            {
                "te_eV": float(te),
                "fac_ground_raw": fac_ground,
                "adf07_dere07_ground_m3_s": adf_ground_rate,
                "calibration_factor_m3_s_per_FAC_raw": scale,
                **{f"fac_calibrated_{sid}_m3_s": calibrated[sid] for sid in sorted(calibrated)},
                **{f"baseline_{sid}_m3_s": baseline_total[sid] for sid in sorted(baseline_total)},
                **{f"ratio_FACcal_vs_baseline_{sid}": ratios[sid] for sid in sorted(ratios)},
            }
        )
    write_csv(output_dir / "adh09_ar1_4s_calibrated_rates.csv", rate_rows)
    ratio_range = [min(ratio_samples), max(ratio_samples)] if ratio_samples else [None, None]

    # Build scenario replacing Ar I 4s ionization branches and paired TBR.
    ion_ids = {p["process_id"]: p for p in processes if p["kind"] == "ionization"}
    scenario_processes: list[dict[str, Any]] = []
    for process in processes:
        copied = dict(process)
        if process["kind"] == "ionization" and process["from_state"] in state_map:
            old_values = np.asarray(process["values"], dtype=np.float64)
            if len(old_values) == len(TE_GRID):
                old_total = np.zeros_like(old_values)
                for p in processes:
                    if p["kind"] == "ionization" and p["from_state"] == process["from_state"]:
                        old_total += np.asarray(p["values"], dtype=np.float64)
                branch_fraction = old_values / np.maximum(old_total, 1e-300)
                new_total = np.asarray(
                    [calibrated_by_te.get(float(te), {}).get(process["from_state"], float("nan")) for te in TE_GRID],
                    dtype=np.float64,
                )
                if np.any(~np.isfinite(new_total)):
                    raise ValueError("FAC calibration missing TE_GRID point")
                copied["values"] = tuple(float(v) for v in branch_fraction * new_total)
                copied["group"] = "ArI_ionization_FAC_calibrated_scenario"
                copied["source"] = "scenario_only ADH-09 controlled FAC Ar I 4s ionization calibrated to ADF07 dere07 ground at each Te; branch fraction preserved"
            scenario_processes.append(copied)
        elif process["kind"] == "recombination" and process["rate_kind"] == "m6/s":
            inverse_id = f"ion:{process['to_state']}->{process['from_state']}"
            inverse_ion = ion_ids.get(inverse_id)
            if inverse_ion is not None and inverse_ion["from_state"] in state_map:
                lower = inverse_ion["from_state"]
                final = inverse_ion["to_state"]
                e_lower = float(target_by_id[lower]["energy_eV"])
                e_final = float(target_by_id[final]["energy_eV"])
                threshold = _IONIZATION_ENERGY_EV - e_lower + e_final
                new_ion_values = next(
                    np.asarray(p["values"], dtype=np.float64)
                    for p in scenario_processes if p["process_id"] == inverse_id
                )
                copied["values"] = tuple(
                    float(
                        three_body_from_ionization(
                            float(k), float(te), ionization_energy_eV=threshold,
                            neutral_statistical_weight=int(target_by_id[lower]["degeneracy"]),
                            ion_statistical_weight=int(target_by_id[final]["degeneracy"]),
                        )
                    )
                    for k, te in zip(new_ion_values, TE_GRID, strict=True)
                )
                copied["group"] = "ArI_TBR_FAC_calibrated_scenario"
                copied["source"] = "scenario_only detailed-balance inverse of ADH-09 FAC-calibrated Ar I 4s ionization branch"
            scenario_processes.append(copied)
        else:
            scenario_processes.append(copied)

    scenario_rows: list[dict[str, Any]] = []
    baseline_lines = _line_list(states, processes, baseline_pop)
    for te in (1.0, 1.5, 2.0, 2.5):
        base_solved = _solve(state_ids, processes, te=te, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR)
        base_pops = np.asarray(base_solved["population_m3"], dtype=np.float64)
        scen_solved = _solve(state_ids, scenario_processes, te=te, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR)
        scen_pops = np.asarray(scen_solved["population_m3"], dtype=np.float64)
        base_frac = _fractions_from_pop(states, base_pops, REFERENCE_TOTAL_AR)
        scen_frac = _fractions_from_pop(states, scen_pops, REFERENCE_TOTAL_AR)
        base_lines = _line_list(states, processes, base_pops) if te != REFERENCE_TE else baseline_lines
        scen_lines = _line_list(states, scenario_processes, scen_pops)
        scenario_rows.append(
            {
                "te_eV": te,
                "baseline_fractions": base_frac,
                "fac_scenario_fractions": scen_frac,
                "max_abs_fraction_change": max(abs(scen_frac[sp] - base_frac[sp]) for sp in ("ArI", "ArII", "ArIII")),
                "baseline_line_ratio_480p74_over_434p93": _line_ratio(base_lines, 480.736, 434.93),
                "fac_line_ratio_480p74_over_434p93": _line_ratio(scen_lines, 480.736, 434.93),
                "baseline_line_ratio_811p75_over_750p59": _line_ratio(base_lines, 811.75, 750.59),
                "fac_line_ratio_811p75_over_750p59": _line_ratio(scen_lines, 811.75, 750.59),
                "residual": scen_solved["relative_residual"],
            }
        )
    write_json(output_dir / "adh09_cr_scenario_comparison.json", scenario_rows)

    # Ingest new candidate in catalog.
    catalog_path = ROOT / "data/catalog/atomic_data_hub_catalog.json"
    catalog = AtomicCatalog(catalog_path)
    catalog.load()
    if not catalog.entries:
        catalog.build(workbench.registry, workbench.gate)
    candidate_asset = _candidate_asset_from_fac(
        asset_id="fac_adh_ar1_4s4p_ionization",
        name="ADH-09 controlled FAC Ar I 4s/4p excitation/ionization candidate",
        source=f"FAC/pfac WSL task {task.task_id} ({result.work_directory})",
        species=("ArI", "ArII"),
        charges=(0, 1),
        process_types=("excitation", "ionization"),
        outputs=result.outputs,
        limitations=(
            "research candidate only; absolute .cir rate units pending independent verification",
            "only Ar I ground+4s states mapped explicitly; 4p target mapping unresolved",
            "structure smaller than AKD-33 ar1 (17 vs 55 levels); rate differences vs larger basis retained",
            "no experimental validation; production_admission=false",
        ),
        upstream_ids=("open_adas_adf07_dere07", "fac_akd33_ar1_4s4p_ionization"),
    )
    candidate_summary = ParsedSummary(
        asset_id=candidate_asset.asset_id,
        adapter="fac_controlled_ci",
        source_unit="eV; FAC rate table columns",
        canonical_unit="eV; candidate rate table (absolute units pending verification)",
        conversion_factor_to_si=None,
        records=len(new_levels) + len(new_blocks),
        levels=len(new_levels),
        transitions=0,
        processes=len(new_blocks),
        grids={"rate_blocks": len(new_blocks), "levels": len(new_levels)},
        mapping_status="Ar I ground+4s config+2J explicit; 4p unresolved",
        notes=(
            f"controlled task {task.task_id}; fingerprint={result.config_fingerprint}",
            f"structure 17 levels vs AKD33 ar1 55 levels; common keys={len(common_keys)}; max abs energy difference={max(energy_diffs):.3e} eV",
            f"common rate blocks={len(common_blocks)}; median relative rate diff={float(np.median(block_diffs)) if block_diffs else float('nan'):.3e}; max={max(block_diffs) if block_diffs else float('nan'):.3e}",
        ),
        warnings=("FAC candidate unverified; 4p mapping unresolved; absolute rates not production admitted",),
    )
    candidate_bundle = NormalizedBundle(summary=candidate_summary)
    candidate_report = workbench.gate.evaluate(candidate_asset, candidate_bundle)
    workbench.registry.register(candidate_asset)
    catalog.upsert_candidate(candidate_asset, candidate_bundle, candidate_report)
    catalog.save()
    write_json(output_dir / "adh09_candidate_asset.json", catalog.entry(candidate_asset.asset_id))
    snapshot = _catalog_snapshot(catalog)
    write_json(TRACKED_CATALOG_SNAPSHOT, snapshot)

    summary.update(
        {
            "status": "COMPLETED",
            "fac_task": result.to_dict(),
            "outputs": {k: v.to_dict() for k, v in result.outputs.items()},
            "verification": {
                "level_count_new": len(new_levels),
                "level_count_existing_AKD33_ar1": len(old_levels),
                "mapped_targets": sorted(state_map),
                "ar1_4p_mapping_status": "unresolved; retained in raw FAC candidate only",
                "common_level_key_count": len(common_keys),
                "max_abs_energy_difference_vs_AKD33_ar1_eV": max(energy_diffs) if energy_diffs else None,
                "new_rate_blocks": len(new_blocks),
                "common_rate_blocks_with_AKD33_ar1": len(common_blocks),
                "median_relative_rate_difference_vs_AKD33_ar1": float(np.median(block_diffs)) if block_diffs else None,
                "max_relative_rate_difference_vs_AKD33_ar1": max(block_diffs) if block_diffs else None,
                "rate_table_summary": summarize_fac_rate_table(new_blocks),
                "state_mapping_rows": mapping_rows,
                "mapping_note": "Ar I 4s T02-T05 mapped by config+2J/core evidence; 4p target mapping unresolved; not identity approval",
            },
            "calibrated_4s_rates": {
                "method": "FAC Ar I totals calibrated at each Te to ADF07 dere07 ground; branch fractions preserved",
                "ratio_FACcal_to_baseline_profile_C_range": ratio_range,
                "rows": rate_rows,
            },
            "cr_scenario_comparison": scenario_rows,
            "candidate_ingest": {
                "asset_id": candidate_asset.asset_id,
                "quality_state": candidate_report.state,
                "quality_grade": candidate_report.quality_grade,
                "production_admission": False,
                "catalog_path": catalog.path.relative_to(ROOT).as_posix(),
            },
            "gap_status_after_followup": {
                "GAP-P0-AR1-4S4P-IONIZATION": "PARTIAL_OPEN: real FAC 4s candidate regenerated/mapped and CR scenario compared; 4p target mapping and absolute unit approval still open",
                "notes": "candidate remains research-only; baseline unchanged; no parameterized rates generated from gaps",
            },
            "catalog_snapshot": TRACKED_CATALOG_SNAPSHOT.relative_to(ROOT).as_posix(),
        }
    )
    summary["elapsed_s"] = time.perf_counter() - started
    write_json(output_dir / "summary.json", summary)
    write_json(TRACKED_SUMMARY, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--force-fac", action="store_true")
    parser.add_argument("--timeout-s", type=int, default=300)
    args = parser.parse_args()
    summary = run_followup(args.run_id, force_fac=args.force_fac, timeout_s=args.timeout_s)
    print(
        json.dumps(
            {
                "run_id": summary["run_id"],
                "output_root": summary["output_root"],
                "elapsed_s": summary["elapsed_s"],
                "status": summary["status"],
                "mapped": summary.get("verification", {}).get("mapped_targets"),
                "ratio_range": summary.get("calibrated_4s_rates", {}).get("ratio_FACcal_to_baseline_profile_C_range"),
                "candidate": summary.get("candidate_ingest"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
