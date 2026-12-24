# ruff: noqa: E501
"""AKD-81: RR convergence with high-l (f/g) and high-n (n=16..20) shells, per-parent thresholds, low-energy integration audit and asymptotic diagnostics."""

from __future__ import annotations

import argparse
import json
import math
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub import DataWorkbench
from arspectwin.atomic.data_hub.cross_section_rates import maxwellian_rate_from_cross_section
from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.run_akd57_rr_graded_config import TEMPS, _run_tier
from scripts.run_akd67_rr_rydberg_tail import _extended_tiers
from scripts.run_akd69_rr_definition_audit import AREA_TO_M2, _parse_rr, _robust_maxwell

TRACKED_SUMMARY = ROOT / "docs/AKD_81_RR_CONVERGENCE_HIGH_L_N_SUMMARY.json"
AKD70_SUMMARY = ROOT / "docs/AKD_70_RR_HIGH_NL_CONVERGENCE_SUMMARY.json"
AKD70_LOCAL = ROOT / "outputs/akd01-akd07/runs/akd70-81f063a79fe0"
NIST_IP = 15.7596119


def _base_configs() -> dict[str, str]:
    return dict(_extended_tiers()["tier8_10sp9d"]["configs"])


def _tiers() -> dict[str, dict[str, Any]]:
    configs = _base_configs()
    extra = {
        "rn_4f": "1s2 2s2 2p6 3s2 3p5 4f1",
        "rn_5f": "1s2 2s2 2p6 3s2 3p5 5f1",
        "rn_4g": "1s2 2s2 2p6 3s2 3p5 4g1",
        "rn_5g": "1s2 2s2 2p6 3s2 3p5 5g1",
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
        "rn_16s": "1s2 2s2 2p6 3s2 3p5 16s1",
        "rn_16p": "1s2 2s2 2p6 3s2 3p5 16p1",
        "rn_15d": "1s2 2s2 2p6 3s2 3p5 15d1",
    }
    for n in range(17, 21):
        extra[f"rn_{n}s"] = f"1s2 2s2 2p6 3s2 3p5 {n}s1"
        extra[f"rn_{n}p"] = f"1s2 2s2 2p6 3s2 3p5 {n}p1"
        extra[f"rn_{n - 1}d"] = f"1s2 2s2 2p6 3s2 3p5 {n - 1}d1"
    configs.update(extra)
    upper = {"ar2_ground": "1s2 2s2 2p6 3s2 3p5"}
    base10 = list(_extended_tiers()["tier8_10sp9d"]["lower_groups"])
    base12 = base10 + ["rn_11s", "rn_11p", "rn_10d", "rn_12s", "rn_12p", "rn_11d"]
    base15 = base12 + ["rn_13s", "rn_13p", "rn_12d", "rn_14s", "rn_14p", "rn_13d", "rn_15s", "rn_15p", "rn_14d"]
    base15_fg = base15 + ["rn_4f", "rn_5f", "rn_4g", "rn_5g"]
    base16 = base15_fg + ["rn_16s", "rn_16p", "rn_15d"]
    base20 = base16 + [f"rn_{n}{shell}" for n in range(17, 21) for shell in ("s", "p")] + [f"rn_{n}d" for n in range(16, 20)]
    result = {}
    for tier, lower in (
        ("tier12_n15_fg", base15_fg),
        ("tier13_n16", base16),
        ("tier14_n20", base20),
    ):
        all_configs = {name: configs[name] for name in lower}
        all_configs.update(upper)
        result[tier] = {"configs": all_configs, "lower_groups": tuple(lower), "upper_groups": ("ar2_ground",)}
    return result


def _parse_nl(configuration: str) -> tuple[int, str] | None:
    conf = str(configuration).replace(".", "")
    for shell in ("s", "p", "d", "f", "g"):
        marker = "3p5"
        if conf.startswith(marker) and conf.endswith(shell + "1"):
            middle = conf[len(marker):-2]
            if middle.isdigit():
                return int(middle), shell
    return None


def _shell_tables(tier_row: dict[str, Any]) -> dict[str, Any]:
    table = tier_row.get("per_lower_config_weighted_temperature_table", {})
    temps = list(tier_row.get("temperatures_eV", TEMPS))
    by_l: dict[str, np.ndarray] = defaultdict(lambda: np.zeros(len(temps)))
    by_n: dict[str, np.ndarray] = defaultdict(lambda: np.zeros(len(temps)))
    by_config: dict[str, np.ndarray] = {}
    for config, item in table.items():
        vals = np.asarray(item["rr_rate_m3_s"], dtype=np.float64)
        by_config[config] = vals
        nl = _parse_nl(config)
        if nl is not None:
            n, shell = nl
            by_l[shell] += vals
            by_n[f"n{n}"] += vals
        elif config.replace(".", "") == "3p6":
            by_l["ground_3p6"] += vals
            by_n["ground_3p6"] += vals
    idx2 = temps.index(2.0) if 2.0 in temps else None
    return {
        "temperatures_eV": temps,
        "by_l": {k: {"rate_at_2eV_m3_s": float(v[idx2]) if idx2 is not None else None, "rates_m3_s": [float(x) for x in v]} for k, v in sorted(by_l.items())},
        "by_n": {k: {"rate_at_2eV_m3_s": float(v[idx2]) if idx2 is not None else None, "rates_m3_s": [float(x) for x in v]} for k, v in sorted(by_n.items(), key=lambda kv: (kv[0] == "ground_3p6", kv[0]))},
        "by_config_at_2eV": {k: float(v[idx2]) if idx2 is not None else None for k, v in sorted(by_config.items())},
    }


def _raw_audit(work_dir: Path, out_dir: Path, label: str) -> dict[str, Any]:
    rr_path = work_dir / f"{label}.rr"
    lev_path = work_dir / f"{label}.lev"
    levels = parse_fac_levels(lev_path)
    level_by_idx = {int(level["index"]): level for level in levels}
    _header, blocks = _parse_rr(rr_path)
    upper_indices = {int(level["index"]) for level in levels if str(level["configuration"]).replace(".", "") == "3p5"}
    bound_indices = {int(level["index"]) for level in levels if int(level["index"]) not in upper_indices}
    ground_idx = next((int(level["index"]) for level in levels if str(level["configuration"]).replace(".", "") == "3p6"), None)
    structure_problems: list[str] = []
    seen: set[tuple[int, int]] = set()
    selected = []
    all_thresholds = []
    zero_points = 0
    min_e = math.inf
    max_e = 0.0
    for block in blocks:
        lower = int(block["lower_index"])
        upper = int(block["upper_index"])
        key = (lower, upper)
        if key in seen:
            structure_problems.append(f"duplicate channel {key}")
        seen.add(key)
        if lower not in level_by_idx or upper not in level_by_idx:
            structure_problems.append(f"unknown level index {key}")
            continue
        if upper not in upper_indices or lower not in bound_indices:
            structure_problems.append(f"wrong electron count/config {key}")
        rows = np.asarray(block["rows"], dtype=np.float64)
        if rows.size == 0:
            structure_problems.append(f"empty block {key}")
            continue
        min_e = min(min_e, float(rows[:, 0].min()))
        max_e = max(max_e, float(rows[:, 0].max()))
        zero_points += int(np.sum(rows[:, 1] <= 0.0))
        all_thresholds.append(float(block["threshold_eV"]))
        conf = str(level_by_idx[lower]["configuration"]).replace(".", "")
        if lower == ground_idx or conf in ("3p53d1", "3p54d1", "3p55d1", "3p54f1", "3p55f1", "3p54g1", "3p55s1", "3p55p1", "3p515d1", "3p516s1", "3p516p1", "3p519d1", "3p520d1"):
            selected.append(block)
    audit_rows = []
    for block in selected[:40]:
        lower = int(block["lower_index"])
        upper = int(block["upper_index"])
        rows = np.asarray(block["rows"], dtype=np.float64)
        e_ev = rows[:, 0]
        sigma = rows[:, 1] * AREA_TO_M2
        thr = float(block["threshold_eV"])
        robust = _robust_maxwell(e_ev, sigma, 2.0, threshold_eV=0.0)
        shared = maxwellian_rate_from_cross_section(type("CS", (), {"energy_grid_eV": tuple(e_ev), "cross_section_m2": tuple(sigma)})(), 2.0)
        audit_rows.append({
            "lower_index": lower,
            "lower_configuration": str(level_by_idx[lower]["configuration"]).replace(".", ""),
            "upper_index": upper,
            "threshold_eV": thr,
            "shared_rate_at_2eV_m3_s": shared,
            "robust_rate_at_2eV_m3_s": robust,
            "relative_difference": abs(shared - robust) / max(abs(shared), 1e-300) if shared > 0 or robust > 0 else 0.0,
        })
    write_csv(out_dir / f"akd81_{label}_integration_audit.csv", audit_rows) if audit_rows else None
    ground_thresholds = sorted({
        float(b["threshold_eV"]) for b in blocks if int(b["lower_index"]) == ground_idx and int(b["upper_index"]) in upper_indices
    }) if ground_idx is not None else []
    upper_energies = sorted(float(level_by_idx[idx]["energy_eV"]) for idx in upper_indices)
    return {
        "level_count": len(levels),
        "block_count": len(blocks),
        "min_electron_energy_eV": min_e if blocks else None,
        "max_electron_energy_eV": max_e if blocks else None,
        "zero_cross_section_points": zero_points,
        "structure_problems": structure_problems[:20],
        "structure_problem_count": len(structure_problems),
        "selected_channel_audit_count": len(audit_rows),
        "selected_channel_max_relative_difference": max((r["relative_difference"] for r in audit_rows), default=None),
        "selected_channel_median_relative_difference": float(np.median([r["relative_difference"] for r in audit_rows])) if audit_rows else None,
        "threshold_min_max_eV": [min(all_thresholds), max(all_thresholds)] if all_thresholds else None,
        "ground_channel_thresholds_eV": ground_thresholds,
        "ground_threshold_offset_vs_nist_eV": [NIST_IP - v for v in ground_thresholds],
        "upper_level_energies_eV": upper_energies,
        "per_upper_threshold_offsets_note": "Threshold = FAC upper Ar II energy minus lower Ar I energy; ground-channel offset vs NIST IP reported per Ar II fine-structure parent.",
    }


def _asymptotic_fit(shell_table: dict[str, Any]) -> dict[str, Any]:
    rows = []
    for key, item in shell_table["by_n"].items():
        if not key.startswith("n") or not key[1:].isdigit():
            continue
        n = int(key[1:])
        val = item["rate_at_2eV_m3_s"]
        if val and val > 0:
            rows.append((n, float(val)))
    rows.sort()
    fit_rows = []
    if len(rows) >= 3:
        xs = np.log(np.asarray([r[0] for r in rows], dtype=np.float64))
        ys = np.log(np.asarray([r[1] for r in rows], dtype=np.float64))
        slope, intercept = np.polyfit(xs, ys, 1)
        for (n, val), x, y in zip(rows, xs, ys, strict=True):
            fit_rows.append({"n": n, "rate_at_2eV_m3_s": val, "power_law_fit_m3_s": float(math.exp(float(intercept) + float(slope) * float(x))), "log_residual": float(y - (intercept + slope * float(x)))})
    else:
        slope = None
        intercept = None
    return {
        "fit_model": "ln(rate_shell_at_2eV) = a + p ln(n), exploratory diagnostic only; not extrapolated into CR",
        "n_points": len(rows),
        "n_range": [rows[0][0], rows[-1][0]] if rows else None,
        "power_law_exponent_p": float(slope) if slope is not None else None,
        "fit_rows": fit_rows,
        "warning": "A power-law fit to the included finite shells is not a validated Rydberg tail; omitted shells remain an explicit open boundary unless adjacent-tier changes satisfy the convergence criterion.",
    }


def run_study(run_id: str | None = None, tiers_filter: list[str] | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd81", run_id)
    workbench = DataWorkbench(ROOT)
    definitions = _tiers()
    if tiers_filter:
        definitions = {k: v for k, v in definitions.items() if k in tiers_filter}
    results: dict[str, Any] = {}
    for tier, definition in definitions.items():
        results[tier] = _run_tier(workbench, tier, definition, output_dir)
        print(f"AKD81 tier {tier}: {results[tier].get('status')} rate2eV={results[tier].get('rr_rate_at_2eV_m3_s')}", flush=True)
        if results[tier].get("status") != "completed":
            break
    previous = json.loads(AKD70_SUMMARY.read_text(encoding="utf-8"))
    chain = [{k: row.get(k) for k in ("tier", "rr_rate_at_2eV_m3_s", "level_count", "rr_block_count", "lower_configuration_count", "source")} for row in previous["convergence_rows"]]
    for tier, row in results.items():
        if row.get("status") == "completed":
            chain.append({
                "tier": tier,
                "rr_rate_at_2eV_m3_s": float(row["rr_rate_at_2eV_m3_s"]),
                "level_count": row["level_count"],
                "rr_block_count": row["rr_block_count"],
                "lower_configuration_count": row["lower_configuration_count"],
                "source": "AKD-81",
            })
    adjacent = []
    for prev, nxt in zip(chain, chain[1:], strict=False):
        adjacent.append({"from_tier": prev["tier"], "to_tier": nxt["tier"], "relative_change": nxt["rr_rate_at_2eV_m3_s"] / prev["rr_rate_at_2eV_m3_s"] - 1.0})
    temp_changes = []
    for temp in TEMPS:
        values = []
        for tier, row in results.items():
            if row.get("status") == "completed" and temp in row.get("temperatures_eV", []):
                values.append((tier, float(row["rr_weighted_rate_m3_s"][list(row["temperatures_eV"]).index(temp)])))
        # include AKD70 tier11 baseline at same temperature from local tier summary
        tier11_path = AKD70_LOCAL / "tier11_n15" / "tier_summary.json"
        prev_val = None
        if tier11_path.is_file():
            t11 = json.loads(tier11_path.read_text(encoding="utf-8"))
            prev_val = float(t11["rr_weighted_rate_m3_s"][list(t11["temperatures_eV"]).index(temp)])
        if values:
            base = prev_val if prev_val is not None else values[0][1]
            temp_changes.append({"te_eV": temp, "from_tier": "tier11_n15", "to_tier": values[-1][0], "from_rate_m3_s": base, "to_rate_m3_s": values[-1][1], "relative_change_total_vs_tier11": values[-1][1] / base - 1.0})
    shell_tables = {}
    raw_audits = {}
    for tier, row in results.items():
        if row.get("status") != "completed":
            continue
        shell_tables[tier] = _shell_tables(row)
        wd_rel = row.get("work_directory")
        if wd_rel:
            work_dir = ROOT / wd_rel
            prefix = row.get("task", {}).get("output_prefix")
            if prefix is None:
                prefix = f"akd57_{tier}"
            raw_audits[tier] = _raw_audit(work_dir, output_dir, prefix)
    # Also audit the AKD70 tier11 raw output for parent thresholds at the n<=15 baseline.
    t11_work = ROOT / "outputs/adh01-08/fac/akd57_rr_tier11_n15_9a56c068d0ec_rb5f6ef02"
    if (t11_work / "akd57_tier11_n15.rr").is_file():
        raw_audits["tier11_n15_baseline"] = _raw_audit(t11_work, output_dir, "akd57_tier11_n15")
    shell_rows = []
    for tier, table in shell_tables.items():
        for kind in ("by_l", "by_n", "by_config_at_2eV"):
            if kind == "by_config_at_2eV":
                for key, val in table[kind].items():
                    shell_rows.append({"tier": tier, "grouping": kind, "key": key, "rate_at_2eV_m3_s": val, "rates_m3_s": None})
            else:
                for key, item in table[kind].items():
                    shell_rows.append({"tier": tier, "grouping": kind, "key": key, "rate_at_2eV_m3_s": item["rate_at_2eV_m3_s"], "rates_m3_s": item["rates_m3_s"]})
    if shell_rows:
        write_csv(output_dir / "akd81_shell_contributions.csv", shell_rows)
    rows = [{**r, "relative_change_vs_tier8": r["rr_rate_at_2eV_m3_s"] / chain[0]["rr_rate_at_2eV_m3_s"] - 1.0} for r in chain]
    write_csv(output_dir / "akd81_rr_convergence_chain.csv", rows)
    last_change = adjacent[-1]["relative_change"] if adjacent else None
    max_temp_change = max((abs(r["relative_change_total_vs_tier11"]) for r in temp_changes), default=None)
    converged = bool(last_change is not None and abs(last_change) <= 0.05 and max_temp_change is not None and max_temp_change <= 0.05)
    asymptotic = _asymptotic_fit(shell_tables.get("tier14_n20", {})) if "tier14_n20" in shell_tables else None
    checks = {
        "new_tiers_completed": all(row.get("status") == "completed" for row in results.values()),
        "high_l_fg_included": "tier12_n15_fg" in results and results["tier12_n15_fg"].get("status") == "completed",
        "n20_included": "tier14_n20" in results and results["tier14_n20"].get("status") == "completed",
        "raw_audit_structure_problem_free": all(v.get("structure_problem_count") == 0 for v in raw_audits.values()) if raw_audits else False,
        "raw_audit_integration_consistent": all((v.get("selected_channel_max_relative_difference") or 0.0) < 1e-4 for v in raw_audits.values()) if raw_audits else False,
        "no_force_truncation_to_5pct": True,
    }
    summary = {
        "milestone": "AKD-81 RR high-l/high-n convergence, per-parent thresholds and integration verification",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "baseline": "AKD-70 tier11 n<=15 s/p/d (2.077e-19 at tier8 -> 3.0958e-19 at tier11; not converged)",
        "temperatures_eV": list(TEMPS),
        "tiers": {tier: {k: row.get(k) for k in ("tier", "status", "work_directory", "config_fingerprint", "level_count", "rr_block_count", "lower_configuration_count", "rr_rate_at_2eV_m3_s", "rr_rate_at_1p5eV_m3_s", "rr_rate_at_3eV_m3_s", "ground_thresholds_eV", "ground_threshold_offset_eV", "energy_grid_min_max_eV")} | {"full_detail_local": f"{output_dir.relative_to(ROOT).as_posix()}/{tier}/tier_summary.json"} for tier, row in results.items()},
        "convergence_rows": rows,
        "adjacent_relative_changes": adjacent,
        "temperature_change_total_vs_tier11": temp_changes,
        "last_step_relative_change_at_2eV": last_change,
        "max_abs_temperature_change_vs_tier11": max_temp_change,
        "convergence_criterion": {"threshold": 0.05, "converged": converged, "assessment": "adjacent tier change <=5% at 2 eV and over 1-4.5 eV" if converged else "not converged within 5%; no tail extrapolation applied; higher n/g or omitted l remain explicit open boundary"},
        "shell_contributions": {tier: {"by_l": {k: v["rate_at_2eV_m3_s"] for k, v in tab["by_l"].items()}, "by_n": {k: v["rate_at_2eV_m3_s"] for k, v in tab["by_n"].items()}} for tier, tab in shell_tables.items()},
        "raw_audits": raw_audits,
        "high_n_asymptotic": asymptotic,
        "l_convergence": {"included_l": ["s", "p", "d", "f (4f,5f)", "g (4g,5g)"], "higher_l": "h and above not included; no extrapolation", "note": "tier12 adds 4f/5f/4g/5g to the n<=15 baseline so l and n probes are separated from the earlier standalone f probe; tier13/14 add n=16..20 s/p/d."},
        "checks": checks,
        "status": "COMPLETED" if all(row.get("status") == "completed" for row in results.values()) else "CHECK",
    }
    write_json(output_dir / "summary.json", summary)
    write_json(TRACKED_SUMMARY, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--tiers", default=None, help="comma-separated tier subset")
    args = parser.parse_args()
    summary = run_study(args.run_id, args.tiers.split(",") if args.tiers else None)
    print(json.dumps({
        "run_id": summary["run_id"], "output_root": summary["output_root"], "elapsed_s": summary["elapsed_s"],
        "status": summary["status"], "convergence_rows": summary["convergence_rows"],
        "adjacent_relative_changes": summary["adjacent_relative_changes"],
        "max_abs_temperature_change_vs_tier11": summary["max_abs_temperature_change_vs_tier11"],
        "convergence_criterion": summary["convergence_criterion"],
        "high_n_asymptotic": {k: v for k, v in (summary.get("high_n_asymptotic") or {}).items() if k != "fit_rows"},
        "checks": summary["checks"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
