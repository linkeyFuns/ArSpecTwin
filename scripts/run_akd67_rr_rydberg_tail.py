# ruff: noqa: E501
"""AKD-67: extend FAC graded-configuration RR to higher Rydberg shells (n=7, n=8) for tail convergence."""

from __future__ import annotations

import argparse
import json
import time
from typing import Any

from arspectwin.atomic.data_hub import DataWorkbench
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.run_akd57_rr_graded_config import (
    _run_tier,
    _tier_definitions,
)

TRACKED_SUMMARY = ROOT / "docs/AKD_67_RR_RYDBERG_TAIL_SUMMARY.json"
AKD57_SUMMARY = ROOT / "docs/AKD_57_RR_GRADED_CONFIG_SUMMARY.json"


def _extended_tiers() -> dict[str, dict[str, Any]]:
    base = _tier_definitions()["tier4_6sp5d"]
    configs = dict(base["configs"])
    configs.update({
        "rn_7s": "1s2 2s2 2p6 3s2 3p5 7s1",
        "rn_7p": "1s2 2s2 2p6 3s2 3p5 7p1",
        "rn_6d": "1s2 2s2 2p6 3s2 3p5 6d1",
        "rn_8s": "1s2 2s2 2p6 3s2 3p5 8s1",
        "rn_8p": "1s2 2s2 2p6 3s2 3p5 8p1",
        "rn_7d": "1s2 2s2 2p6 3s2 3p5 7d1",
        "rn_9s": "1s2 2s2 2p6 3s2 3p5 9s1",
        "rn_9p": "1s2 2s2 2p6 3s2 3p5 9p1",
        "rn_8d": "1s2 2s2 2p6 3s2 3p5 8d1",
        "rn_10s": "1s2 2s2 2p6 3s2 3p5 10s1",
        "rn_10p": "1s2 2s2 2p6 3s2 3p5 10p1",
        "rn_9d": "1s2 2s2 2p6 3s2 3p5 9d1",
    })
    upper = {"ar2_ground": "1s2 2s2 2p6 3s2 3p5"}
    tiers: dict[str, dict[str, Any]] = {}
    lower4 = list(base["lower_groups"])
    lower5 = lower4 + ["rn_7s", "rn_7p", "rn_6d"]
    lower6 = lower5 + ["rn_8s", "rn_8p", "rn_7d"]
    specs = {
        "tier5_7sp6d": lower5,
        "tier6_8sp7d": lower6,
        "tier7_9sp8d": lower6 + ["rn_9s", "rn_9p", "rn_8d"],
        "tier8_10sp9d": lower6 + ["rn_9s", "rn_9p", "rn_8d", "rn_10s", "rn_10p", "rn_9d"],
    }
    for tier, lower in specs.items():
        all_configs = {name: configs[name] for name in lower}
        all_configs.update(upper)
        tiers[tier] = {"configs": all_configs, "lower_groups": tuple(lower), "upper_groups": ("ar2_ground",)}
    return tiers


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd67", run_id)
    workbench = DataWorkbench(ROOT)
    previous = json.loads(AKD57_SUMMARY.read_text(encoding="utf-8"))
    results: dict[str, Any] = {}
    for tier, definition in _extended_tiers().items():
        results[tier] = _run_tier(workbench, tier, definition, output_dir)
        print(f"AKD67 tier {tier}: {results[tier].get('status')} rate2eV={results[tier].get('rr_rate_at_2eV_m3_s')}", flush=True)
        if results[tier].get("status") != "completed":
            break
    # Build convergence chain from tracked tier4 through new tiers.
    chain = []
    tier4 = previous["tiers"]["tier4_6sp5d"]
    chain.append({
        "tier": "tier4_6sp5d",
        "rr_rate_at_2eV_m3_s": float(tier4["rr_rate_at_2eV_m3_s"]),
        "level_count": tier4["level_count"],
        "rr_block_count": tier4["rr_block_count"],
        "lower_configuration_count": tier4["lower_configuration_count"],
        "source": "AKD-57",
    })
    for tier, row in results.items():
        if row.get("status") == "completed":
            chain.append({
                "tier": tier,
                "rr_rate_at_2eV_m3_s": float(row["rr_rate_at_2eV_m3_s"]),
                "level_count": row["level_count"],
                "rr_block_count": row["rr_block_count"],
                "lower_configuration_count": row["lower_configuration_count"],
                "source": "AKD-67",
            })
    adjacent = []
    for prev, nxt in zip(chain, chain[1:], strict=False):
        adjacent.append({
            "from_tier": prev["tier"],
            "to_tier": nxt["tier"],
            "relative_change": nxt["rr_rate_at_2eV_m3_s"] / prev["rr_rate_at_2eV_m3_s"] - 1.0,
        })
    last_change = adjacent[-1]["relative_change"] if adjacent else None
    criterion = 0.05
    converged = bool(last_change is not None and abs(last_change) <= criterion)
    rows = []
    for row in chain:
        rows.append({
            "tier": row["tier"],
            "rr_rate_at_2eV_m3_s": row["rr_rate_at_2eV_m3_s"],
            "relative_change_vs_tier4": row["rr_rate_at_2eV_m3_s"] / chain[0]["rr_rate_at_2eV_m3_s"] - 1.0,
            "level_count": row["level_count"],
            "rr_block_count": row["rr_block_count"],
            "lower_configuration_count": row["lower_configuration_count"],
            "source": row["source"],
        })
    write_csv(output_dir / "akd67_rr_tail_convergence.csv", rows)
    summary = {
        "milestone": "AKD-67 FAC RR Rydberg tail extension to n=7/n=8 shells",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "temperatures_eV": previous["temperatures_eV"],
        "energy_grid": previous["energy_grid"],
        "tiers": results,
        "convergence_rows": rows,
        "adjacent_relative_changes": adjacent,
        "last_step_relative_change": last_change,
        "convergence_criterion": {
            "metric": "abs(last adjacent tier relative change of degeneracy-weighted RR rate at 2 eV)",
            "threshold": criterion,
            "converged": converged,
            "assessment": "adjacent-tier change within 5% criterion" if converged else "no plateau reached even with n<=10 configurations; rate remains an open lower-bound candidate; higher shells/Rydberg limit not extrapolated",
        },
        "rydberg_boundary": {
            "included_configurations": "Ar I 3p6, 3p5 ns (n=4..10), 3p5 np (n=4..10), 3p5 nd (n=3..9)",
            "omitted": "Ar I 3p5 nl with n>=11 and higher l; no extrapolation applied",
            "handling": "unquantified open-bound systematic boundary; reported rates are not extrapolated to the Rydberg limit",
        },
        "notes": "This extension follows the AKD-57 FAC RR setup, including SetPEGrid-only workaround and OptimizeRadial on the lowest recombined-ion configuration; same 63-point 1e-4-200 eV grid and 20000-point log-log Maxwell quadrature.",
        "status": "COMPLETED" if all(row.get("status") == "completed" for row in results.values()) else "CHECK",
    }
    write_json(output_dir / "summary.json", summary)
    tracked = dict(summary)
    compact_tiers = {}
    keep = (
        "tier", "status", "work_directory", "config_fingerprint", "level_count", "rr_block_count",
        "lower_configuration_count", "temperatures_eV", "rr_weighted_rate_m3_s", "rr_rate_at_2eV_m3_s",
        "rr_rate_at_1p5eV_m3_s", "rr_rate_at_3eV_m3_s", "upper_indices", "ground_thresholds_eV",
        "ground_threshold_nist_eV", "ground_threshold_offset_eV", "threshold_sensitivity_diagnostic",
        "energy_grid_min_max_eV",
    )
    for tier, row in summary["tiers"].items():
        compact_tiers[tier] = {key: row.get(key) for key in keep if key in row}
        compact_tiers[tier]["full_detail_local"] = f"{summary['output_root']}/{tier}/tier_summary.json"
    tracked["tiers"] = compact_tiers
    tracked["notes"] = str(summary.get("notes", "")) + " Tracked summary retains compact tier convergence fields; full state-resolved tables are local-only under the run directory."
    write_json(TRACKED_SUMMARY, tracked)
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
        "status": summary["status"],
        "convergence_rows": summary["convergence_rows"],
        "adjacent_relative_changes": summary["adjacent_relative_changes"],
        "last_step_relative_change": summary["last_step_relative_change"],
        "convergence_criterion": summary["convergence_criterion"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
