# ruff: noqa: E501
"""AKD-70: high-n / high-l RR convergence analysis and extended FAC tiers (n=12,15 and f channels)."""

from __future__ import annotations

import argparse
import json
import re
import time
from collections import defaultdict
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub import DataWorkbench
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.run_akd57_rr_graded_config import TEMPS, _run_tier
from scripts.run_akd67_rr_rydberg_tail import _extended_tiers

TRACKED_SUMMARY = ROOT / "docs/AKD_70_RR_HIGH_NL_CONVERGENCE_SUMMARY.json"
AKD67_SUMMARY = ROOT / "docs/AKD_67_RR_RYDBERG_TAIL_SUMMARY.json"
CONFIG_RE = re.compile(r"3p5(\d+)([spdf])1")


def _base_configs() -> dict[str, str]:
    return dict(_extended_tiers()["tier8_10sp9d"]["configs"])


def _tiers() -> dict[str, dict[str, Any]]:
    configs = _base_configs()
    extra = {
        "rn_4f": "1s2 2s2 2p6 3s2 3p5 4f1",
        "rn_5f": "1s2 2s2 2p6 3s2 3p5 5f1",
        "rn_11s": "1s2 2s2 2p6 3s2 3p5 11s1",
        "rn_11p": "1s2 2s2 2p6 3s2 3p5 11p1",
        "rn_10d": "1s2 2s2 2p6 3s2 3p5 10d1",
        "rn_12s": "1s2 2s2 2p6 3s2 3p5 12s1",
        "rn_12p": "1s2 2s2 2p6 3s2 3p5 12p1",
        "rn_11d": "1s2 2s2 2p6 3s2 3p5 11d1",
        "rn_13s": "1s2 2s2 2p6 3s2 3p5 13s1",
        "rn_13p": "1s2 2s2 2p6 3s2 3p5 13p1",
        "rn_12d": "1s2 2s2 2p6 3s2 3p5 12d1",
        "rn_14s": "1s2 2s2 2p6 3s2 3p5 14s1",
        "rn_14p": "1s2 2s2 2p6 3s2 3p5 14p1",
        "rn_13d": "1s2 2s2 2p6 3s2 3p5 13d1",
        "rn_15s": "1s2 2s2 2p6 3s2 3p5 15s1",
        "rn_15p": "1s2 2s2 2p6 3s2 3p5 15p1",
        "rn_14d": "1s2 2s2 2p6 3s2 3p5 14d1",
    }
    configs.update(extra)
    upper = {"ar2_ground": "1s2 2s2 2p6 3s2 3p5"}
    base10 = list(_extended_tiers()["tier8_10sp9d"]["lower_groups"])
    base10_nf = base10 + ["rn_4f", "rn_5f"]
    base12 = base10 + ["rn_11s", "rn_11p", "rn_10d", "rn_12s", "rn_12p", "rn_11d"]
    base15 = base12 + ["rn_13s", "rn_13p", "rn_12d", "rn_14s", "rn_14p", "rn_13d", "rn_15s", "rn_15p", "rn_14d"]
    result = {}
    for tier, lower in (
        ("tier9_4f5f", base10_nf),
        ("tier10_n12", base12),
        ("tier11_n15", base15),
    ):
        all_configs = {name: configs[name] for name in lower}
        all_configs.update(upper)
        result[tier] = {"configs": all_configs, "lower_groups": tuple(lower), "upper_groups": ("ar2_ground",)}
    return result


def _shell_key(configuration: str) -> str:
    conf = str(configuration).replace(".", "")
    if conf == "3p6":
        return "ground_3p6"
    match = CONFIG_RE.search(conf)
    if match:
        return f"n{match.group(1)}{match.group(2)}"
    return conf


def _shell_contributions(tier_row: dict[str, Any]) -> dict[str, Any]:
    table = tier_row.get("per_lower_config_weighted_temperature_table", {})
    temps = list(tier_row.get("temperatures_eV", TEMPS))
    by_shell: dict[str, np.ndarray] = defaultdict(lambda: np.zeros(len(temps), dtype=np.float64))
    for config, item in table.items():
        key = _shell_key(config)
        by_shell[key] += np.asarray(item["rr_rate_m3_s"], dtype=np.float64)
    return {
        "shells": {
            key: {
                "rate_at_2eV_m3_s": float(values[temps.index(2.0)]) if 2.0 in temps else None,
                "rates_m3_s": [float(v) for v in values],
            }
            for key, values in sorted(by_shell.items())
        },
        "temperatures_eV": temps,
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd70", run_id)
    workbench = DataWorkbench(ROOT)
    results: dict[str, Any] = {}
    for tier, definition in _tiers().items():
        results[tier] = _run_tier(workbench, tier, definition, output_dir)
        print(f"AKD70 tier {tier}: {results[tier].get('status')} rate2eV={results[tier].get('rr_rate_at_2eV_m3_s')}", flush=True)
        if results[tier].get("status") != "completed":
            break
    previous = json.loads(AKD67_SUMMARY.read_text(encoding="utf-8"))
    local_prev = ROOT / "outputs/akd01-akd07/runs/akd67-1e5b0f3b3d70/summary.json"
    tier8_full = json.loads(local_prev.read_text(encoding="utf-8"))["tiers"]["tier8_10sp9d"] if local_prev.is_file() else None
    chain = [{
        "tier": "tier8_10sp9d",
        "rr_rate_at_2eV_m3_s": float(previous["tiers"]["tier8_10sp9d"]["rr_rate_at_2eV_m3_s"]),
        "level_count": previous["tiers"]["tier8_10sp9d"]["level_count"],
        "rr_block_count": previous["tiers"]["tier8_10sp9d"]["rr_block_count"],
        "lower_configuration_count": previous["tiers"]["tier8_10sp9d"]["lower_configuration_count"],
        "source": "AKD-67",
    }]
    for tier, row in results.items():
        if row.get("status") == "completed":
            chain.append({
                "tier": tier,
                "rr_rate_at_2eV_m3_s": float(row["rr_rate_at_2eV_m3_s"]),
                "level_count": row["level_count"],
                "rr_block_count": row["rr_block_count"],
                "lower_configuration_count": row["lower_configuration_count"],
                "source": "AKD-70",
            })
    adjacent = []
    for prev, nxt in zip(chain, chain[1:], strict=False):
        adjacent.append({"from_tier": prev["tier"], "to_tier": nxt["tier"], "relative_change": nxt["rr_rate_at_2eV_m3_s"] / prev["rr_rate_at_2eV_m3_s"] - 1.0})
    # Temperature-wise convergence at 1-4.5 eV; only compare tiers with same TEMPS.
    temp_changes = []
    for temp in TEMPS:
        values = []
        for tier, row in results.items():
            if row.get("status") != "completed":
                continue
            values.append((tier, float(row["rr_weighted_rate_m3_s"][list(TEMPS).index(temp)])))
        if len(values) >= 2:
            temp_changes.append({
                "te_eV": temp,
                "from_tier": values[-2][0], "to_tier": values[-1][0],
                "from_rate_m3_s": values[-2][1], "to_rate_m3_s": values[-1][1],
                "relative_change": values[-1][1] / values[-2][1] - 1.0,
            })
    shell_tables = {}
    if tier8_full is not None:
        shell_tables["tier8_10sp9d"] = _shell_contributions(tier8_full)
    for tier, row in results.items():
        if row.get("status") == "completed":
            shell_tables[tier] = _shell_contributions(row)
    rows = []
    for row in chain:
        rows.append({**row, "relative_change_vs_tier8": row["rr_rate_at_2eV_m3_s"] / chain[0]["rr_rate_at_2eV_m3_s"] - 1.0})
    write_csv(output_dir / "akd70_rr_high_nl_convergence.csv", rows)
    shell_rows = []
    for tier, table in shell_tables.items():
        temps = table["temperatures_eV"]
        for shell, item in table["shells"].items():
            shell_rows.append({"tier": tier, "shell": shell, "rr_rate_at_2eV_m3_s": item["rate_at_2eV_m3_s"], "rates_m3_s": item["rates_m3_s"], "temperatures_eV": temps})
    if shell_rows:
        write_csv(output_dir / "akd70_shell_contributions.csv", shell_rows)
    last_change = adjacent[-1]["relative_change"] if adjacent else None
    max_abs_temp_change = max((abs(item["relative_change"]) for item in temp_changes), default=None)
    converged = bool(last_change is not None and abs(last_change) <= 0.05 and max_abs_temp_change is not None and max_abs_temp_change <= 0.05)
    compact_tiers = {}
    keep = ("tier", "status", "work_directory", "config_fingerprint", "level_count", "rr_block_count", "lower_configuration_count", "temperature_count", "rr_rate_at_2eV_m3_s", "rr_rate_at_1p5eV_m3_s", "rr_rate_at_3eV_m3_s", "upper_indices", "ground_thresholds_eV", "threshold_sensitivity_diagnostic")
    for tier, row in results.items():
        compact_tiers[tier] = {key: row.get(key) for key in keep if key in row}
        compact_tiers[tier]["full_detail_local"] = f"{output_dir.relative_to(ROOT).as_posix()}/{tier}/tier_summary.json"
    summary = {
        "milestone": "AKD-70 FAC RR high-n/high-l convergence and Rydberg-tail analysis",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "temperatures_eV": list(TEMPS),
        "energy_grid": {"min_eV": 1e-4, "max_eV": 200.0, "points": 63, "log_spaced": True},
        "tiers": compact_tiers,
        "convergence_rows": rows,
        "adjacent_relative_changes": adjacent,
        "temperature_convergence_1_to_4p5eV": temp_changes,
        "last_step_relative_change_at_2eV": last_change,
        "max_abs_temperature_step_change": max_abs_temp_change,
        "convergence_criterion": {
            "metric": "last adjacent tier relative change at 2 eV and max absolute adjacent change over 1-4.5 eV",
            "threshold": 0.05,
            "converged": converged,
            "assessment": "within 5% convergence budget" if converged else "not converged within 5% budget; high Rydberg tail beyond included n/l remains an open systematic boundary",
        },
        "shell_contributions": {tier: {"shells": {key: {"rate_at_2eV_m3_s": item["rate_at_2eV_m3_s"]} for key, item in table["shells"].items()}} for tier, table in shell_tables.items()},
        "shell_rows_local_csv": (output_dir / "akd70_shell_contributions.csv").relative_to(ROOT).as_posix() if shell_rows else None,
        "l_convergence": {
            "included_l": ["s", "p", "d", "f (4f,5f in tier9)"],
            "missing_l": "g and higher l; nf included only at n=4,5 in the targeted tier; high-l/high-n combined limit not reached",
            "note": "f-channel extension is an explicit l-convergence probe; no g/l>3 extrapolation",
        },
        "rydberg_tail": {
            "included_configurations": "Ar I 3p6, 3p5 ns/np n<=15, 3p5 nd n<=14, plus 4f/5f probe",
            "tail_estimation": "A reliable analytic asymptotic tail is not yet validated against these FAC absolute cross sections; no extrapolated tail is added to the CR model. The measured increment is retained as an explicit open uncertainty.",
            "plasma_effective_complex": "The calculated values are isolated-ion total RR; high-Rydberg reionization, collisional cascade and plasma cutoff are not included and are separated into the CR boundary discussion.",
        },
        "status": "COMPLETED" if all(row.get("status") == "completed" for row in results.values()) else "CHECK",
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
        "status": summary["status"], "convergence_rows": summary["convergence_rows"],
        "adjacent_relative_changes": summary["adjacent_relative_changes"],
        "max_abs_temperature_step_change": summary["max_abs_temperature_step_change"],
        "convergence_criterion": summary["convergence_criterion"],
        "shells_tier11": summary["shell_contributions"].get("tier11_n15", {}).get("shells"),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
