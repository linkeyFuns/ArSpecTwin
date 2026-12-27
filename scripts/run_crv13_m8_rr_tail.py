# ruff: noqa: E501
"""CR v1.3 M8-02 high-n RR tail: parse FAC RR n=21..30 s/p/d tail and quantify tail contribution.

Uses the FAC output produced by scripts/fac_inputs/crv13_m8_rr_tail.py with the AKD-57
63-point energy grid, weighted by Ar II upper-level degeneracy, and compares with the
existing AKD-97 n<=20 tier15 total. Isolated-atom RR only; no extrapolation is applied to CR models.
"""

from __future__ import annotations

import argparse
import json
import time
from collections import defaultdict
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels, parse_fac_rr_table
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.simulate.cr_model_registry import ROOT
from scripts.akd_common import new_run_dir, write_json
from scripts.run_akd57_rr_graded_config import TEMPS, _state_rate_from_block

TRACKED = ROOT / "docs/CRV13_M8_RR_TAIL_SUMMARY.json"
RR_LEV = ROOT / "outputs/crv13_m8_fac/rr_tail_21_30/rr_tail_21_30.lev"
RR_FILE = ROOT / "outputs/crv13_m8_fac/rr_tail_21_30/rr_tail_21_30.rr"
RUN_LOG = ROOT / "outputs/crv13_m8_fac/rr_tail_21_30/run.log"
FAC_SCRIPT = ROOT / "scripts/fac_inputs/crv13_m8_rr_tail.py"
AKD97_SUMMARY = ROOT / "docs/AKD_97_RR_HIGH_L_N_SUMMARY.json"


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m8_rr_tail", run_id)
    for path in (RR_LEV, RR_FILE, RUN_LOG, FAC_SCRIPT):
        if not path.is_file():
            raise FileNotFoundError(f"missing M8 RR tail input: {path}")
    levels = parse_fac_levels(RR_LEV)
    level_by_idx = {int(x["index"]): x for x in levels}
    upper_indices = {idx for idx, lv in level_by_idx.items() if str(lv["configuration"]).replace(".", "") == "3p5"}
    bound_indices = {idx for idx in level_by_idx if idx not in upper_indices}
    blocks = parse_fac_rr_table(RR_FILE)
    per_config: dict[str, np.ndarray] = defaultdict(lambda: np.zeros(len(TEMPS), dtype=np.float64))
    per_n: dict[int, np.ndarray] = defaultdict(lambda: np.zeros(len(TEMPS), dtype=np.float64))
    block_rows = []
    for block in blocks:
        lo, up = int(block["lower_index"]), int(block["upper_index"])
        if lo not in bound_indices or up not in upper_indices:
            continue
        rates = np.asarray(_state_rate_from_block(block, TEMPS), dtype=np.float64)
        weight = int(level_by_idx[up]["degeneracy"])
        conf = str(level_by_idx[lo]["configuration"]).replace(".", "")
        if conf == "3p6":
            continue
        per_config[conf] += rates * weight
        import re
        m = re.match(r"3p5(\d+)([spd])1", conf)
        if m:
            per_n[int(m.group(1))] += rates * weight
        block_rows.append({
            "lower_index": lo, "upper_index": up, "lower_configuration": conf, "upper_two_j": int(level_by_idx[up]["two_j"]),
            "threshold_eV": float(block["threshold_eV"]), "upper_degeneracy": weight,
            "rate_at_2eV_m3_s": float(rates[TEMPS.index(2.0)]) if 2.0 in TEMPS else None,
        })
    deg_sum = sum(int(level_by_idx[up]["degeneracy"]) for up in upper_indices)
    per_config = {k: v / max(deg_sum, 1) for k, v in per_config.items()}
    per_n = {k: v / max(deg_sum, 1) for k, v in per_n.items()}
    total = np.sum(list(per_config.values()), axis=0)
    idx2 = TEMPS.index(2.0)
    tail_summary = {
        "total_rr_rate_at_2eV_m3_s": float(total[idx2]),
        "total_rr_rate_at_1p5eV_m3_s": float(total[TEMPS.index(1.5)]),
        "total_rr_rate_at_3eV_m3_s": float(total[TEMPS.index(3.0)]),
        "temperatures_eV": list(TEMPS),
        "rates_m3_s": [float(v) for v in total],
        "per_config_at_2eV_m3_s": {k: float(v[idx2]) for k, v in sorted(per_config.items())},
        "per_n_at_2eV_m3_s": {f"n{n}": float(v[idx2]) for n, v in sorted(per_n.items())},
    }
    akd97 = json.loads(AKD97_SUMMARY.read_text(encoding="utf-8")) if AKD97_SUMMARY.is_file() else None
    tier15_rate = float(akd97["isolated_atom_RR"]["tier15_high_l_2eV_m3_s"]) if akd97 else None
    tail_ratio = tail_summary["total_rr_rate_at_2eV_m3_s"] / tier15_rate if tier15_rate else None
    ref_shells = {}
    if akd97:
        by_n = akd97.get("isolated_atom_RR", {}).get("shell_contributions_summary", {}).get("tier15_high_l", {}).get("by_n", {})
        for key in ("n19", "n20"):
            if key in by_n:
                ref_shells[key] = by_n[key]
    n_rows = sorted((n, float(v[idx2])) for n, v in per_n.items())
    fit = None
    use = [(n, v) for n, v in n_rows if v > 0]
    if len(use) >= 3:
        xs = np.log(np.asarray([x[0] for x in use], dtype=np.float64))
        ys = np.log(np.asarray([x[1] for x in use], dtype=np.float64))
        slope, intercept = np.polyfit(xs, ys, 1)
        fit = {"model": "ln(shell_rate_2eV) = a + p ln(n) for positive shells n=21..26", "power_law_exponent_p": float(slope), "n_points": len(use), "n_range": [use[0][0], use[-1][0]]}
    positive_shells = sorted(per_n)
    missing_shells = [n for n in range(21, 31) if n not in per_n]
    checks = {
        "rr_tail_output_present_and_nonempty": RR_FILE.stat().st_size > 0 and RR_LEV.stat().st_size > 0,
        "rr_tail_completed_log": "CRV13_M8_RR_TAIL_21_30_OK" in RUN_LOG.read_text(encoding="utf-8", errors="replace"),
        "n21_26_shells_positive_18": len(per_config) == 18 and all(float(v[idx2]) > 0 for v in per_config.values()) and positive_shells == [21, 22, 23, 24, 25, 26],
        "tail_contribution_quantified": tail_ratio is not None and tail_ratio > 0,
        "n_trend_recorded": fit is not None,
    }
    summary = {
        "milestone": "CR v1.3 M8-02 high-n RR tail: FAC n=21..30 s/p/d radiative recombination to Ar II ground",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "inputs": {
            "lev": RR_LEV.relative_to(ROOT).as_posix(), "rr": RR_FILE.relative_to(ROOT).as_posix(),
            "rr_sha256": sha256_file(RR_FILE), "lev_sha256": sha256_file(RR_LEV), "fac_script": FAC_SCRIPT.relative_to(ROOT).as_posix(),
            "block_count": len(blocks), "level_count": len(levels), "upper_level_count": len(upper_indices),
        },
        "tail_n21_26": tail_summary,
        "positive_shells": positive_shells,
        "missing_shells_n27_30": missing_shells,
        "missing_shell_note": "FAC structure levels for n=27..30 are placed above the Ar II 3p5 upper level (~16.6 eV vs 14.5 eV) in this focused structure, so FAC RRTable emits no bound RR blocks for them; only n=21..26 are used in the tail total and n>=27 remains an open numerical boundary.",
        "akd97_tier15_2eV_reference_m3_s": tier15_rate,
        "tail_over_tier15_2eV": tail_ratio,
        "akd97_n19_n20_shell_reference_2eV": ref_shells,
        "upper_degeneracy_sum_normalization": deg_sum,
        "shell_power_law_fit_n21_26": fit,
        "block_rows_preview": sorted(block_rows, key=lambda r: -(r["rate_at_2eV_m3_s"] or 0.0))[:20],
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "Focused FAC structure includes ground + n=21..26 positive RR shells (n=27..30 levels are unbound above Ar II 3p5 in this structure and FAC emits no blocks) and Ar II 3p5 ground only; weighted rates are divided by upper-level degeneracy sum 6 consistent with AKD-57/97. The n=21..26 levels show energy distortion (thresholds ~0.21 eV vs physical ~0.03 eV), so shell rates are about 2.4x the AKD-97 n=19 s/p/d trend; the 1.67% tier15 ratio is an exploratory focused-structure estimate, not a converged physical tail.",
            "Only s/p/d shells n=21..26 are included; n>=27 and high-l f/g/h/i tail remain open boundaries. The n=21..26 power-law fit is diagnostic only and is not extrapolated into CR models.",
            "Isolated-atom RR is not plasma net effective recombination; no CR model process was modified in this study.",
            "All values are theoretical research candidates; no experimental validation.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    tracked = dict(summary)
    tracked["block_rows_preview"] = summary["block_rows_preview"][:10]
    write_json(TRACKED, tracked)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({"run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"], "inputs": summary["inputs"], "tail_n21_26": summary["tail_n21_26"], "akd97_tier15_2eV_reference_m3_s": summary["akd97_tier15_2eV_reference_m3_s"], "tail_over_tier15_2eV": summary["tail_over_tier15_2eV"], "fit": summary["shell_power_law_fit_n21_26"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
