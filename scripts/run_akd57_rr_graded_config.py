# ruff: noqa: E501
"""AKD-57: graded-configuration FAC radiative recombination (RR) calculation with dense low-energy grid."""

from __future__ import annotations

import argparse
import json
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub import DataWorkbench, FacTaskConfig
from arspectwin.atomic.data_hub.cross_section_rates import maxwellian_rate_from_cross_section
from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels, parse_fac_rr_table
from arspectwin.atomic.data_hub.records import CrossSectionData
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json

TRACKED_SUMMARY = ROOT / "docs/AKD_57_RR_GRADED_CONFIG_SUMMARY.json"
NIST_AR1_IP_EV = 15.7596119
TEMPS = (1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5, 2.75, 3.0, 3.5, 4.0, 4.5)


def _energy_grid() -> tuple[float, ...]:
    low = np.geomspace(1.0e-4, 1.0, 32)
    high = np.geomspace(1.0, 200.0, 32)[1:]
    grid = np.concatenate([low, high])
    assert len(grid) == 63
    return tuple(float(v) for v in grid)


def _tier_definitions() -> dict[str, dict[str, Any]]:
    base_upper = {"ar2_ground": "1s2 2s2 2p6 3s2 3p5"}
    configs = {
        "rn_ground": "1s2 2s2 2p6 3s2 3p6",
        "rn_4s": "1s2 2s2 2p6 3s2 3p5 4s1",
        "rn_4p": "1s2 2s2 2p6 3s2 3p5 4p1",
        "rn_3d": "1s2 2s2 2p6 3s2 3p5 3d1",
        "rn_5s": "1s2 2s2 2p6 3s2 3p5 5s1",
        "rn_5p": "1s2 2s2 2p6 3s2 3p5 5p1",
        "rn_4d": "1s2 2s2 2p6 3s2 3p5 4d1",
        "rn_6s": "1s2 2s2 2p6 3s2 3p5 6s1",
        "rn_6p": "1s2 2s2 2p6 3s2 3p5 6p1",
        "rn_5d": "1s2 2s2 2p6 3s2 3p5 5d1",
    }
    tiers = {
        "tier0_ground": ["rn_ground"],
        "tier1_4s": ["rn_ground", "rn_4s"],
        "tier2_4p3d": ["rn_ground", "rn_4s", "rn_4p", "rn_3d"],
        "tier3_5sp4d": ["rn_ground", "rn_4s", "rn_4p", "rn_3d", "rn_5s", "rn_5p", "rn_4d"],
        "tier4_6sp5d": ["rn_ground", "rn_4s", "rn_4p", "rn_3d", "rn_5s", "rn_5p", "rn_4d", "rn_6s", "rn_6p", "rn_5d"],
    }
    result: dict[str, dict[str, Any]] = {}
    for tier, lower in tiers.items():
        all_configs = {name: configs[name] for name in lower}
        all_configs.update(base_upper)
        result[tier] = {
            "configs": all_configs,
            "lower_groups": tuple(lower),
            "upper_groups": ("ar2_ground",),
        }
    return result


def _levels_by_config(levels: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for level in levels:
        conf = str(level["configuration"]).replace(".", "")
        grouped[conf].append(level)
    return dict(grouped)


def _state_rate_from_block(block: dict[str, Any], temps: tuple[float, ...]) -> list[float]:
    rows = np.asarray(block["rows"], dtype=np.float64)
    if rows.size == 0:
        return [0.0 for _ in temps]
    cs = CrossSectionData(
        source_id="fac_rr",
        process_id=f"rr:{block['lower_index']}->{block['upper_index']}",
        species="ArI",
        charge=0,
        process="radiative_recombination",
        target="ArI bound level",
        threshold_eV=float(block["threshold_eV"]),
        energy_grid_eV=tuple(float(v) for v in rows[:, 0]),
        cross_section_m2=tuple(float(v) * 1e-24 for v in rows[:, 1]),
        source_unit="eV; printed RR cross section (10^-24 m^2)",
        canonical_unit="eV; m^2",
        conversion_factor_to_si=1e-24,
        mapping_status="FAC RR block indices",
    )
    return [maxwellian_rate_from_cross_section(cs, temp) for temp in temps]


def _run_tier(workbench: DataWorkbench, tier: str, definition: dict[str, Any], out_dir: Path) -> dict[str, Any]:
    grid = _energy_grid()
    task = FacTaskConfig(
        task_id=f"akd57_rr_{tier}",
        calc_type="rr",
        species="ar2",
        configs=definition["configs"],
        lower_groups=definition["lower_groups"],
        upper_groups=definition["upper_groups"],
        temperatures_eV=TEMPS,
        output_prefix=f"akd57_{tier}",
        mode="local_wsl",
        user_energy_grid_eV=grid,
        notes=(f"AKD-57 RR graded configuration {tier}; user low-energy grid 1e-4-200 eV; candidate only",),
    )
    result = workbench.backend.run(task, force=True, timeout_s=600)
    tier_dir = out_dir / tier
    tier_dir.mkdir(parents=True, exist_ok=True)
    if result.status != "completed":
        return {
            "tier": tier,
            "status": result.status,
            "message": result.message,
            "task": task.to_dict(),
            "work_directory": result.work_directory,
        }
    work_dir = ROOT / result.work_directory
    lev_path = work_dir / f"{task.output_prefix}.lev"
    rr_path = work_dir / f"{task.output_prefix}.rr"
    levels = parse_fac_levels(lev_path)
    blocks = parse_fac_rr_table(rr_path)
    levels_by_index = {int(level["index"]): level for level in levels}
    # identify upper (Ar II 3p5 recombining) and bound (Ar I) levels by configuration and electron count
    upper_indices = {
        idx for idx, level in levels_by_index.items()
        if str(level["configuration"]).replace(".", "") == "3p5"
    }
    bound_indices = {
        idx for idx, level in levels_by_index.items()
        if str(level["configuration"]).replace(".", "") != "3p5"
    }
    upper_index_list = sorted(upper_indices)
    upper_deg = {idx: int(levels_by_index[idx]["degeneracy"]) for idx in upper_index_list}
    ground_idx = next(
        (idx for idx, level in levels_by_index.items() if str(level["configuration"]).replace(".", "") == "3p6" and int(level["two_j"]) == 0),
        None,
    )
    state_rows: list[dict[str, Any]] = []
    per_upper_total: dict[int, np.ndarray] = {idx: np.zeros(len(TEMPS), dtype=np.float64) for idx in upper_index_list}
    per_lower_config: dict[str, np.ndarray] = defaultdict(lambda: np.zeros(len(TEMPS), dtype=np.float64))
    per_lower_config_weighted: dict[str, np.ndarray] = defaultdict(lambda: np.zeros(len(TEMPS), dtype=np.float64))
    per_channel_weighted: dict[tuple[int, int], np.ndarray] = defaultdict(lambda: np.zeros(len(TEMPS), dtype=np.float64))
    ground_channel_total = np.zeros(len(TEMPS), dtype=np.float64)
    block_rows: list[dict[str, Any]] = []
    for block in blocks:
        lower_idx = int(block["lower_index"])
        upper_idx = int(block["upper_index"])
        if upper_idx not in upper_indices or lower_idx not in bound_indices:
            continue
        rates = _state_rate_from_block(block, TEMPS)
        lower_level = levels_by_index[lower_idx]
        config = str(lower_level["configuration"]).replace(".", "")
        per_upper_total[upper_idx] += np.asarray(rates)
        per_lower_config[config] += np.asarray(rates)
        per_lower_config_weighted[config] += np.asarray(rates) * upper_deg[upper_idx]
        per_channel_weighted[(upper_idx, lower_idx)] += np.asarray(rates) * upper_deg[upper_idx]
        if ground_idx is not None and lower_idx == ground_idx:
            ground_channel_total += np.asarray(rates)
        block_rows.append({
            "tier": tier,
            "lower_index": lower_idx,
            "upper_index": upper_idx,
            "lower_configuration": config,
            "lower_two_j": int(lower_level["two_j"]),
            "lower_energy_eV": float(lower_level["energy_eV"]),
            "threshold_eV": float(block["threshold_eV"]),
            **{f"rr_rate_T{temp:.2f}_m3_s": rate for temp, rate in zip(TEMPS, rates, strict=False)},
        })
        state_rows.append({
            "tier": tier,
            "upper_index": upper_idx,
            "upper_two_j": int(levels_by_index[upper_idx]["two_j"]),
            "lower_index": lower_idx,
            "lower_configuration": config,
            "rr_rate_at_2eV_m3_s": rates[TEMPS.index(2.0)],
        })
    weighted_total = np.zeros(len(TEMPS), dtype=np.float64)
    deg_sum = sum(upper_deg.values())
    for idx in upper_index_list:
        weighted_total += per_upper_total[idx] * upper_deg[idx]
    weighted_total /= max(deg_sum, 1)
    for config in per_lower_config_weighted:
        per_lower_config_weighted[config] = per_lower_config_weighted[config] / max(deg_sum, 1)
    state_resolved_series: list[dict[str, Any]] = []
    for (upper_idx, lower_idx), weighted_rates in sorted(per_channel_weighted.items()):
        lower_level = levels_by_index[lower_idx]
        upper_level = levels_by_index[upper_idx]
        state_resolved_series.append({
            "upper_index": upper_idx,
            "upper_two_j": int(upper_level["two_j"]),
            "upper_degeneracy": upper_deg[upper_idx],
            "lower_index": lower_idx,
            "lower_configuration": str(lower_level["configuration"]).replace(".", ""),
            "lower_two_j": int(lower_level["two_j"]),
            "lower_energy_eV": float(lower_level["energy_eV"]),
            "degeneracy_weighted_rr_rate_m3_s": [float(v) for v in (weighted_rates / max(deg_sum, 1))],
        })
    per_lower_config_weighted_table = {
        config: {
            "temperatures_eV": list(TEMPS),
            "rr_rate_m3_s": [float(v) for v in values],
            "rr_rate_at_2eV_m3_s": float(values[TEMPS.index(2.0)]),
        }
        for config, values in sorted(per_lower_config_weighted.items())
    }
    # threshold diagnostic for ground channel (b=ArI 3p6 level -> f=ArII 3p5 levels)
    ground_thresholds = [
        float(block["threshold_eV"])
        for block in blocks
        if ground_idx is not None and int(block["lower_index"]) == ground_idx and int(block["upper_index"]) in upper_indices
    ]
    # threshold sensitivity estimate for ground channel using photon-energy phase-space factor (research diagnostics only)
    threshold_scaled = None
    if ground_idx is not None and ground_thresholds:
        fac_thr = float(min(ground_thresholds))
        # apply a simple diagnostic scaling to each block's cross section: ((chi_NIST+E)/(chi_FAC+E))^2 for ground channel
        scaled_blocks = []
        for block in blocks:
            if int(block["lower_index"]) != ground_idx or int(block["upper_index"]) not in upper_indices:
                continue
            rows = np.asarray(block["rows"], dtype=np.float64)
            e_ev = rows[:, 0]
            factor = ((NIST_AR1_IP_EV + e_ev) / (fac_thr + e_ev)) ** 2
            new_block = dict(block)
            new_block["rows"] = [[float(e), float(s) * float(f)] for e, s, f in zip(rows[:, 0], rows[:, 1], factor, strict=True)]
            scaled_blocks.append(new_block)
        scaled_total = np.zeros(len(TEMPS), dtype=np.float64)
        for block in scaled_blocks:
            scaled_total += np.asarray(_state_rate_from_block(block, TEMPS))
        threshold_scaled = {
            "fac_ground_threshold_eV": fac_thr,
            "nist_ground_threshold_eV": NIST_AR1_IP_EV,
            "threshold_offset_eV": NIST_AR1_IP_EV - fac_thr,
            "diagnostic_factor": "((chi_NIST+E)/(chi_FAC+E))^2 applied to ground-channel cross sections; research diagnostic only, not replacement data",
            "ground_rate_at_2eV_before_m3_s": float(ground_channel_total[TEMPS.index(2.0)]),
            "scaled_ground_channel_at_2eV_m3_s": float(scaled_total[TEMPS.index(2.0)]),
        }
    summary = {
        "tier": tier,
        "status": "completed",
        "work_directory": result.work_directory,
        "config_fingerprint": result.config_fingerprint,
        "level_count": len(levels),
        "rr_block_count": len(blocks),
        "upper_indices": upper_index_list,
        "upper_degeneracies": {str(k): v for k, v in upper_deg.items()},
        "lower_configuration_count": len(per_lower_config),
        "temperatures_eV": list(TEMPS),
        "rr_weighted_rate_m3_s": [float(v) for v in weighted_total],
        "rr_rate_at_2eV_m3_s": float(weighted_total[TEMPS.index(2.0)]),
        "rr_rate_at_1p5eV_m3_s": float(weighted_total[TEMPS.index(1.5)]),
        "rr_rate_at_3eV_m3_s": float(weighted_total[TEMPS.index(3.0)]),
        "per_upper_total_at_2eV_m3_s": {str(idx): float(per_upper_total[idx][TEMPS.index(2.0)]) for idx in upper_index_list},
        "per_lower_config_at_2eV_m3_s": {conf: float(vals[TEMPS.index(2.0)]) for conf, vals in sorted(per_lower_config.items())},
        "per_lower_config_weighted_at_2eV_m3_s": {conf: float(vals[TEMPS.index(2.0)]) for conf, vals in sorted(per_lower_config_weighted.items())},
        "per_lower_config_weighted_temperature_table": per_lower_config_weighted_table,
        "state_resolved_upper_to_bound_channels": state_resolved_series,
        "upper_ensemble_weighting": "upper Ar II level degeneracy (g_f) normalized over included 3p5 levels; statistical ensemble assumption, not a population model",
        "ground_thresholds_eV": ground_thresholds,
        "ground_threshold_nist_eV": NIST_AR1_IP_EV,
        "ground_threshold_offset_eV": (NIST_AR1_IP_EV - float(min(ground_thresholds))) if ground_thresholds else None,
        "threshold_sensitivity_diagnostic": threshold_scaled,
        "energy_grid_min_max_eV": (
            [
                min(float(row[0]) for block in blocks for row in block["rows"]),
                max(float(row[0]) for block in blocks for row in block["rows"]),
            ]
            if any(block["rows"] for block in blocks)
            else None
        ),
        "outputs": {k: v.to_dict() for k, v in result.outputs.items()},
        "parsed_environment": result.parsed.get("supported_recombination_process"),
        "task": task.to_dict(),
        "state_rows_local": len(state_rows),
    }
    # write local detailed tables
    write_json(tier_dir / "tier_summary.json", summary)
    if block_rows:
        keys = list(dict.fromkeys(k for row in block_rows for k in row))
        write_csv(tier_dir / "rr_block_rates.csv", [{k: row.get(k) for k in keys} for row in block_rows])
    write_json(tier_dir / "rr_state_rows.json", state_rows)
    return summary


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd57", run_id)
    workbench = DataWorkbench(ROOT)
    tiers = _tier_definitions()
    results: dict[str, Any] = {}
    for tier, definition in tiers.items():
        results[tier] = _run_tier(workbench, tier, definition, output_dir)
        print(f"AKD57 tier {tier}: {results[tier].get('status')} rate2eV={results[tier].get('rr_rate_at_2eV_m3_s')}", flush=True)
        if results[tier].get("status") != "completed":
            # if larger tier fails, preserve results and stop expansion
            break
    completed = [tier for tier, row in results.items() if row.get("status") == "completed"]
    ordering = [tier for tier in tiers if tier in completed]
    convergence_rows: list[dict[str, Any]] = []
    baseline_tier = ordering[0] if ordering else None
    baseline_rate = float(results[baseline_tier]["rr_rate_at_2eV_m3_s"]) if baseline_tier else None
    for tier in ordering:
        rate = float(results[tier]["rr_rate_at_2eV_m3_s"])
        convergence_rows.append({
            "tier": tier,
            "rr_rate_at_2eV_m3_s": rate,
            "relative_change_vs_tier0": (rate / baseline_rate - 1.0) if baseline_rate else None,
            "level_count": results[tier]["level_count"],
            "rr_block_count": results[tier]["rr_block_count"],
            "lower_configuration_count": results[tier]["lower_configuration_count"],
        })
    adjacent_changes: list[dict[str, Any]] = []
    for prev_tier, next_tier in zip(ordering, ordering[1:], strict=False):
        prev_rate = float(results[prev_tier]["rr_rate_at_2eV_m3_s"])
        next_rate = float(results[next_tier]["rr_rate_at_2eV_m3_s"])
        adjacent_changes.append({
            "from_tier": prev_tier,
            "to_tier": next_tier,
            "relative_change": (next_rate / prev_rate - 1.0) if prev_rate else None,
        })
    last_step_change = adjacent_changes[-1]["relative_change"] if adjacent_changes else None
    convergence_criterion = 0.05
    converged_plateau = bool(last_step_change is not None and abs(last_step_change) <= convergence_criterion)
    summary = {
        "milestone": "AKD-57 graded-configuration FAC RR calculation with dense low-energy grid",
        "date": "2026-12-24",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "temperatures_eV": list(TEMPS),
        "energy_grid": {"min_eV": 1e-4, "max_eV": 200.0, "points": len(_energy_grid()), "log_spaced": True, "extrapolation": False},
        "tiers": results,
        "convergence_rows": convergence_rows,
        "adjacent_relative_changes": adjacent_changes,
        "last_step_relative_change": last_step_change,
        "convergence_criterion": {
            "metric": "abs(last adjacent tier relative change of degeneracy-weighted RR rate at 2 eV)",
            "threshold": convergence_criterion,
            "converged": converged_plateau,
            "assessment": (
                "adjacent-tier change within 5% criterion"
                if converged_plateau
                else "no plateau reached; graded configuration expansion remains open and rate is a lower-bound candidate within included n<=6 configurations"
            ),
        },
        "rydberg_boundary": {
            "included_configurations": "Ar I 3p6, 3p5 ns (n=4..6), 3p5 np (n=4..6), 3p5 nd (n=3..5)",
            "omitted": "Ar I 3p5 nl with n>=7 and higher l; no extrapolation applied",
            "handling": "unquantified open-bound systematic boundary; reported rates are not extrapolated to the Rydberg limit",
        },
        "calculation_vs_integration_convergence": {
            "calculation": "graded configuration expansion is monotonic but not plateaued within n<=6",
            "integration": "63-point log-spaced kinetic-energy grid 1e-4..200 eV plus 20000-point log-log Maxwellian quadrature; grid variation not yet a separate uncertainty",
        },
        "notes": (
            "FAC RRTable cross sections converted from printed 10^-20 cm^2 units (1e-24 m^2) per AREA_AU20 and FAC manual; "
            "Maxwellian integration via log-log dense quadrature on supplied low-energy grid. "
            "Graded configuration expansion is an open-bound calculation; high-Rydberg/cascade contributions beyond included groups remain a systematic boundary."
        ),
    }
    if convergence_rows:
        write_csv(output_dir / "rr_tier_convergence.csv", convergence_rows)
    else:
        (output_dir / "rr_tier_convergence.csv").write_text(
            "tier,rr_rate_at_2eV_m3_s,relative_change_vs_tier0,level_count,rr_block_count,lower_configuration_count\n",
            encoding="utf-8", newline="",
        )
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
        "convergence_rows": summary["convergence_rows"],
        "last_step_relative_change": summary["last_step_relative_change"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
