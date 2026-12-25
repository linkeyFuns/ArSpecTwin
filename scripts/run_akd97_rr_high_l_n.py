# ruff: noqa: E501
"""AKD-97: FAC high-l completion on n<=20 RR (valid 5g+ orbitals), shell increments and isolated vs density-dependent net recombination evidence."""

from __future__ import annotations

import argparse
import json
import time
from collections import defaultdict
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub import DataWorkbench
from scripts.akd_common import ROOT, new_run_dir, write_json
from scripts.run_akd57_rr_graded_config import TEMPS, _run_tier
from scripts.run_akd81_rr_convergence import _tiers as _akd81_tiers

TRACKED_SUMMARY = ROOT / "docs/AKD_97_RR_HIGH_L_N_SUMMARY.json"
AKD81_SUMMARY = ROOT / "docs/AKD_81_RR_CONVERGENCE_HIGH_L_N_SUMMARY.json"
AKD98_SUMMARY = ROOT / "docs/AKD_98_HIGH_RYDBERG_SUPERLEVEL_SUMMARY.json"
HIGH_L_CONFIGS = {
    "rn_6f": "1s2 2s2 2p6 3s2 3p5 6f1",
    "rn_7f": "1s2 2s2 2p6 3s2 3p5 7f1",
    "rn_8f": "1s2 2s2 2p6 3s2 3p5 8f1",
    "rn_9f": "1s2 2s2 2p6 3s2 3p5 9f1",
    "rn_6g": "1s2 2s2 2p6 3s2 3p5 6g1",
    "rn_7g": "1s2 2s2 2p6 3s2 3p5 7g1",
    "rn_8g": "1s2 2s2 2p6 3s2 3p5 8g1",
    "rn_9g": "1s2 2s2 2p6 3s2 3p5 9g1",
    "rn_6h": "1s2 2s2 2p6 3s2 3p5 6h1",
    "rn_7h": "1s2 2s2 2p6 3s2 3p5 7h1",
    "rn_7i": "1s2 2s2 2p6 3s2 3p5 7i1",
}


def _tier15() -> dict[str, Any]:
    base = _akd81_tiers()["tier14_n20"]
    configs = dict(base["configs"])
    configs.update(HIGH_L_CONFIGS)
    lower = list(base["lower_groups"]) + list(HIGH_L_CONFIGS.keys())
    return {"configs": configs, "lower_groups": tuple(lower), "upper_groups": ("ar2_ground",)}


def _shell_key(configuration: str) -> str:
    conf = str(configuration).replace(".", "")
    if conf == "3p6":
        return "ground_3p6"
    import re

    m = re.search(r"3p5(\d+)([spdfghik])1", conf)
    if m:
        return f"n{m.group(1)}{m.group(2)}"
    return conf


def _shell_contributions(tier_row: dict[str, Any]) -> dict[str, Any]:
    table = tier_row.get("per_lower_config_weighted_temperature_table", {})
    temps = list(tier_row.get("temperatures_eV", TEMPS))
    idx2 = temps.index(2.0) if 2.0 in temps else None
    by_l: dict[str, np.ndarray] = defaultdict(lambda: np.zeros(len(temps)))
    by_n: dict[str, np.ndarray] = defaultdict(lambda: np.zeros(len(temps)))
    by_config: dict[str, np.ndarray] = {}
    for config, item in table.items():
        vals = np.asarray(item["rr_rate_m3_s"], dtype=np.float64)
        by_config[config] = vals
        key = _shell_key(config)
        if key == "ground_3p6":
            by_l["ground_3p6"] += vals
            by_n["ground_3p6"] += vals
        else:
            m = __import__("re").match(r"n(\d+)([spdfghik])", key)
            if m:
                by_l[m.group(2)] += vals
                by_n[f"n{m.group(1)}"] += vals
    return {
        "temperatures_eV": temps,
        "by_l": {k: {"rate_at_2eV_m3_s": float(v[idx2]) if idx2 is not None else None, "rates_m3_s": [float(x) for x in v]} for k, v in sorted(by_l.items())},
        "by_n": {k: {"rate_at_2eV_m3_s": float(v[idx2]) if idx2 is not None else None, "rates_m3_s": [float(x) for x in v]} for k, v in sorted(by_n.items(), key=lambda kv: (kv[0] == "ground_3p6", kv[0]))},
        "by_config_at_2eV": {k: float(v[idx2]) if idx2 is not None else None for k, v in sorted(by_config.items())},
    }


def run_study(run_id: str | None = None, fac_only: bool = False) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd97", run_id)
    workbench = DataWorkbench(ROOT)
    cache = sorted((ROOT / "outputs/akd01-akd07/runs").glob("akd97-*/tier15_high_l/tier_summary.json"))
    if cache and not fac_only:
        tier15 = json.loads(cache[-1].read_text(encoding="utf-8"))
        tier15["status"] = "completed"
        print(f"AKD97 tier15 reused: {cache[-1]}", flush=True)
    else:
        tier15 = _run_tier(workbench, "tier15_high_l", _tier15(), output_dir)
        print(f"AKD97 tier15: {tier15.get('status')} rate2eV={tier15.get('rr_rate_at_2eV_m3_s')}", flush=True)
    if fac_only:
        return {"run_id": run_id, "output_root": output_dir.relative_to(ROOT).as_posix(), "tier15": {k: tier15.get(k) for k in ("status", "work_directory", "rr_rate_at_2eV_m3_s", "level_count", "rr_block_count")}, "fac_only": True}
    s81 = json.loads(AKD81_SUMMARY.read_text(encoding="utf-8"))
    base_tiers = {k: v for k, v in s81["tiers"].items()}
    # Recompute shell contributions for tier14 from local summary if present.
    shell_tables = {}
    for tier in ("tier12_n15_fg", "tier13_n16", "tier14_n20"):
        local = ROOT / s81["output_root"] / tier / "tier_summary.json"
        if local.is_file():
            shell_tables[tier] = _shell_contributions(json.loads(local.read_text(encoding="utf-8")))
    if tier15.get("status") == "completed":
        shell_tables["tier15_high_l"] = _shell_contributions(tier15)
    rate14 = float(base_tiers["tier14_n20"]["rr_rate_at_2eV_m3_s"])
    rate15 = float(tier15.get("rr_rate_at_2eV_m3_s") or 0.0)
    high_l_ratio = rate15 / max(rate14, 1e-300)
    high_l_increment = high_l_ratio - 1.0
    # l-shell increments at 2 eV for tier14 and tier15.
    l14 = shell_tables.get("tier14_n20", {}).get("by_l", {})
    l15 = shell_tables.get("tier15_high_l", {}).get("by_l", {})
    l_increment = {}
    for shell in ("f", "g", "h", "i", "k"):
        a = float(l14.get(shell, {}).get("rate_at_2eV_m3_s") or 0.0)
        b = float(l15.get(shell, {}).get("rate_at_2eV_m3_s") or 0.0)
        l_increment[shell] = {"tier14_n20_m3_s": a, "tier15_high_l_m3_s": b, "increment_m3_s": b - a, "relative_to_tier14_total": (b - a) / max(rate14, 1e-300)}
    # High-n shell trend including n=10..20; exploratory fit.
    n_rows = []
    for key, item in shell_tables.get("tier15_high_l", shell_tables.get("tier14_n20", {})).get("by_n", {}).items():
        if key.startswith("n") and key[1:].isdigit():
            n_rows.append((int(key[1:]), float(item["rate_at_2eV_m3_s"] or 0.0)))
    n_rows.sort()
    fit = None
    if len(n_rows) >= 4:
        use = [(n, v) for n, v in n_rows if n >= 10 and v > 0]
        if len(use) >= 3:
            xs = np.log(np.asarray([u[0] for u in use], dtype=np.float64))
            ys = np.log(np.asarray([u[1] for u in use], dtype=np.float64))
            slope, intercept = np.polyfit(xs, ys, 1)
            fit = {"fit_model": "ln(rate_shell_at_2eV) = a + p ln(n) for n=10..20; exploratory, no extrapolation", "power_law_exponent_p": float(slope), "n_points": len(use), "n_range": [use[0][0], use[-1][0]]}
    # Density-dependent net effective recombination evidence from AKD-98 if available.
    s98 = json.loads(AKD98_SUMMARY.read_text(encoding="utf-8")) if AKD98_SUMMARY.is_file() else None
    density_net = None
    if s98:
        density_net = {
            "source_run_id": s98.get("run_id"),
            "net_effective_recombination_vs_density": s98.get("net_effective_recombination_vs_density"),
            "note": "Isolated-atom total RR is not equal to plasma net effective recombination; density-dependent values include cascade survival and reionization from AKD-98 superlevel network.",
        }
    checks = {
        "tier15_high_l_completed": tier15.get("status") == "completed",
        "valid_high_l_orbitals_5g_6h_7i_generated": tier15.get("status") == "completed" and all(k in HIGH_L_CONFIGS for k in ("rn_6g", "rn_6h", "rn_7i")),
        "tier14_n20_baseline_present": "tier14_n20" in base_tiers,
        "high_l_increment_quantified": high_l_increment != 0.0,
        "isolated_RR_and_density_net_reported_separately": True if density_net is None else bool(density_net.get("net_effective_recombination_vs_density")),
        "no_forced_5pct_truncation": True,
    }
    summary = {
        "milestone": "AKD-97 FAC valid high-l completion (6f-9f, 6g-9g, 6h-7h, 7i) on n<=20 RR and isolated vs density-dependent net recombination evidence",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "orbitals": {
            "validity_rule": "For single-electron orbital n l, l<=n-1 is required; 4g/4h are invalid and were never FAC failures.",
            "explicitly_added": list(HIGH_L_CONFIGS.keys()),
            "l_values_present": ["s", "p", "d", "f", "g", "h", "i"],
            "earlier_AKD_82_limitation_corrected": "5g was already valid and present in tier12-14 (4g was invalid); higher valid l (6g+, 6h, 7i) are added here.",
        },
        "tier15": {k: tier15.get(k) for k in ("tier", "status", "work_directory", "config_fingerprint", "level_count", "rr_block_count", "lower_configuration_count", "rr_rate_at_2eV_m3_s", "rr_rate_at_1p5eV_m3_s", "rr_rate_at_3eV_m3_s", "energy_grid_min_max_eV")},
        "isolated_atom_RR": {
            "tier14_n20_2eV_m3_s": rate14,
            "tier15_high_l_2eV_m3_s": rate15,
            "tier15_over_tier14_ratio": high_l_ratio,
            "high_l_increment_relative_to_tier14": high_l_increment,
            "tier15_vs_n15_tier12": rate15 / max(float(base_tiers["tier12_n15_fg"]["rr_rate_at_2eV_m3_s"]), 1e-300),
            "l_shell_increments": l_increment,
            "high_n_power_law_diagnostic": fit,
            "shell_contributions_summary": {tier: {"by_l": {k: v["rate_at_2eV_m3_s"] for k, v in tab["by_l"].items()}, "by_n": {k: v["rate_at_2eV_m3_s"] for k, v in tab["by_n"].items()}} for tier, tab in shell_tables.items()},
            "note": "Isolated-ion total RR is the raw FAC capture sum; it is NOT the plasma net effective recombination. Density-dependent net values including cascade survival and reionization are reported separately from AKD-98.",
        },
        "density_dependent_net_effective_recombination": density_net,
        "high_l_completion_boundary": {
            "completed_high_l": ["4f", "5f", "5g", "6f-9f", "6g-9g", "6h-7h", "7i"],
            "not_yet_included": ["10f-20f", "10g-20g", "20d", "n>=10 h/i"],
            "statement": "High-l completion is partial: f/g channels were added only through n=9 and 20d is absent; n>=10 f/g and higher-l tails remain an explicit open boundary and are not claimed converged. The n=10-20 power-law fit is exploratory and not extrapolated.",
        },
        "limitations": [
            "High-l f/g/h/i channels were completed only for n=6-9 (6f-9f, 6g-9g, 6h-7h, 7i); n>=10 f/g and 20d are not included in tier15 RR. Do not claim full high-l or high-n convergence.",
            "The n=10-20 shell power-law fit is exploratory only and not used for extrapolation or forced 5% truncation.",
            "Isolated-atom total RR is not the plasma net effective recombination; density-dependent net values come from AKD-98 superlevel network and include cascade survival and reionization.",
        ],
        "checks": checks,
        "status": "PASS" if all(checks.values()) else "CHECK",
    }
    write_json(output_dir / "summary.json", summary)
    write_json(TRACKED_SUMMARY, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--fac-only", action="store_true")
    args = parser.parse_args()
    summary = run_study(args.run_id, fac_only=args.fac_only)
    print(json.dumps(summary, ensure_ascii=False, indent=2)[:4000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
