# ruff: noqa: E501
"""CR v1.3 M7-04 small-sample high-precision FAC comparison for near-degenerate s/p/d channels.

Compares M7 high-precision FAC rates computed on the full ground+n=11-20 s/p/d structure (261 levels)
against the M6 chunked-structure rates (ground + lower n + n=16-20) for two config-pair samples:
sample 0: lower 15d -> upper 16p (120 pairs); sample 1: lower 15p -> upper 16s (40 pairs).
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.simulate.cr_model_registry import (
    ROOT,
)
from scripts.akd_common import new_run_dir, write_json
from scripts.run_crv13_m2_mixing_evidence import parse_basis
from scripts.run_crv13_m6_unified_assembly import (
    FAST_BASIS,
    M6_SPD,
    TE_GRID,
    _fast_mapping,
    _model_groups,
    _structure_mapping,
    _two_j,
)
from scripts.run_crv13_m7_unified_assembly import _extract_pairs_variant

TRACKED = ROOT / "docs/CRV13_M7_HIGHPREC_CHECK_SUMMARY.json"
M7_ASSEMBLY = ROOT / "docs/CRV13_M7_UNIFIED_ASSEMBLY_SUMMARY.json"
HP_DIR = ROOT / "outputs/akd01-akd07/runs/crv13_m7_highprec"
SAMPLE_SPECS = {
    0: {"lower_conf": "3p515d1", "upper_conf": "3p516p1", "expected_pairs": 120, "m6_source": "spd4"},
    1: {"lower_conf": "3p515p1", "upper_conf": "3p516s1", "expected_pairs": 40, "m6_source": "spd4"},
}


def _read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _rel_diff(a: np.ndarray, b: np.ndarray) -> dict[str, float]:
    mask = (a > 0) & (b > 0)
    if not np.any(mask):
        return {"count": 0, "min_ratio": 0.0, "median_ratio": 0.0, "max_ratio": 0.0, "max_abs_rel_diff": 0.0, "median_abs_rel_diff": 0.0}
    ratio = a[mask] / b[mask]
    rel = np.abs(a[mask] - b[mask]) / b[mask]
    return {
        "count": int(np.sum(mask)),
        "min_ratio": float(np.min(ratio)), "median_ratio": float(np.median(ratio)), "max_ratio": float(np.max(ratio)),
        "max_abs_rel_diff": float(np.max(rel)), "median_abs_rel_diff": float(np.median(rel)),
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m7_highprec_check", run_id)
    m7 = _read(M7_ASSEMBLY)
    model = AtomicKineticDataset.model_validate_json((ROOT / m7["models"]["M7E20_unified_explicit"]["dataset_path"]).read_text(encoding="utf-8"))
    model_levels = {lv.level_id: lv for lv in model.snapshot.levels}
    groups = _model_groups(model)
    fast_map = _fast_mapping(model, groups)
    _fast_labels, fast_eigen = parse_basis(FAST_BASIS)
    j0_targets = {lv.level_id for lv in model.snapshot.levels if lv.species == "ArI" and str(lv.configuration).replace(".", "").replace(" ", "") in ("3p519p1", "3p520p1") and _two_j(lv) == 0}
    j0_fast = [idx for idx, sid in fast_map.items() if sid in j0_targets]
    # M6 chunked source mapping on M7 model level space (identical levels to M6)
    m6_lev = M6_SPD / "spd4" / "m6spd4.lev"
    m6_basis = M6_SPD / "spd4" / "m6spd4.basis"
    m6_map, m6_map_stats = _structure_mapping(m6_lev, m6_basis, groups, fast_map, fast_eigen, j0_fast)
    m6_pairs, m6_stats = _extract_pairs_variant({"class": "m6_spd4", "part": "spd4", "lev": m6_lev, "basis": m6_basis, "cer": M6_SPD / "spd4" / "m6spd4_ce.cer"}, m6_map, model_levels)
    sample_rows = {}
    all_pair_rows = []
    for sample, spec in SAMPLE_SPECS.items():
        hp_dir = HP_DIR / f"hp{sample}"
        hp_lev, hp_basis, hp_cer = hp_dir / f"m7hp{sample}.lev", hp_dir / f"m7hp{sample}.basis", hp_dir / f"m7hp{sample}_ce.cer"
        if not (hp_lev.is_file() and hp_basis.is_file() and hp_cer.is_file() and hp_cer.stat().st_size > 0):
            raise FileNotFoundError(f"high-precision FAC sample missing: {hp_cer}")
        hp_map, hp_map_stats = _structure_mapping(hp_lev, hp_basis, groups, fast_map, fast_eigen, j0_fast)
        hp_pairs, hp_stats = _extract_pairs_variant({"class": "m7_highprec", "part": f"hp{sample}", "lev": hp_lev, "basis": hp_basis, "cer": hp_cer}, hp_map, model_levels)
        target_pairs = set()
        low_ids = [lv.level_id for lv in model.snapshot.levels if lv.species == "ArI" and str(lv.configuration).replace(".", "").replace(" ", "") == spec["lower_conf"]]
        up_ids = [lv.level_id for lv in model.snapshot.levels if lv.species == "ArI" and str(lv.configuration).replace(".", "").replace(" ", "") == spec["upper_conf"]]
        for a in low_ids:
            for b in up_ids:
                if float(model_levels[a].energy_eV) < float(model_levels[b].energy_eV):
                    target_pairs.add((a, b))
                elif float(model_levels[b].energy_eV) < float(model_levels[a].energy_eV):
                    target_pairs.add((b, a))
        matched = sorted(set(hp_pairs) & set(m6_pairs) & target_pairs)
        missing_m6 = sorted(set(hp_pairs) & target_pairs - set(m6_pairs))
        missing_hp = sorted(target_pairs - set(hp_pairs))
        ratios_te15 = []
        near_degenerate = []
        for pair in matched:
            k_hp = np.asarray(hp_pairs[pair], dtype=np.float64)
            k_m6 = np.asarray(m6_pairs[pair], dtype=np.float64)
            if k_hp[TE_GRID.index(1.5)] > 0 and k_m6[TE_GRID.index(1.5)] > 0:
                ratios_te15.append(float(k_hp[TE_GRID.index(1.5)] / k_m6[TE_GRID.index(1.5)]))
            gap = float(model_levels[pair[1]].energy_eV) - float(model_levels[pair[0]].energy_eV)
            row = {
                "pair": list(pair), "gap_eV": gap,
                "hp_rate_Te1p5_m3_s": float(k_hp[TE_GRID.index(1.5)]), "m6_rate_Te1p5_m3_s": float(k_m6[TE_GRID.index(1.5)]),
                "ratio_hp_over_m6_Te1p5": float(k_hp[TE_GRID.index(1.5)] / k_m6[TE_GRID.index(1.5)]) if k_m6[TE_GRID.index(1.5)] > 0 else None,
                "max_abs_rel_diff_over_grid": float(np.max(np.abs(k_hp - k_m6) / np.maximum(k_m6, 1e-300))),
            }
            if gap < 0.01:
                near_degenerate.append(row)
            all_pair_rows.append({"sample": sample, **row})
        sample_rows[str(sample)] = {
            "spec": spec, "hp_mapping": hp_map_stats, "hp_stats": hp_stats,
            "expected_pairs": len(target_pairs), "hp_pairs_observed": len(hp_pairs), "m6_pairs_matched": len(matched),
            "missing_from_m6": len(missing_m6), "missing_from_hp": len(missing_hp),
            "overall_grid_difference_hp_vs_m6": _rel_diff(
                np.concatenate([np.asarray(hp_pairs[p]) for p in matched]) if matched else np.array([]),
                np.concatenate([np.asarray(m6_pairs[p]) for p in matched]) if matched else np.array([]),
            ),
            "ratio_te1p5_min": min(ratios_te15) if ratios_te15 else None,
            "ratio_te1p5_median": float(np.median(ratios_te15)) if ratios_te15 else None,
            "ratio_te1p5_max": max(ratios_te15) if ratios_te15 else None,
            "near_degenerate_pair_count": len(near_degenerate),
            "near_degenerate_max_abs_rel_diff_over_grid": max((r["max_abs_rel_diff_over_grid"] for r in near_degenerate), default=None),
            "top_10_abs_rel_diff": sorted(matched, key=lambda p: -float(np.max(np.abs(hp_pairs[p] - m6_pairs[p]) / np.maximum(m6_pairs[p], 1e-300))))[:10],
        }
    checks = {
        "both_samples_present": all(str(k) in sample_rows for k in SAMPLE_SPECS),
        "mapping_verified": all(stats["best_match_mismatch_count"] == 0 and stats["min_self_overlap"] > 0.7 for row in sample_rows.values() for stats in (row["hp_mapping"], m6_map_stats)),
        "all_expected_pairs_observed_in_hp": all(row["hp_pairs_observed"] == row["expected_pairs"] for row in sample_rows.values()),
        "all_hp_pairs_matched_in_m6": all(row["missing_from_m6"] == 0 for row in sample_rows.values()),
        "near_degenerate_comparison_quantified": sum(row["near_degenerate_pair_count"] for row in sample_rows.values()) > 0,
        "rate_difference_reported": all(row["overall_grid_difference_hp_vs_m6"]["count"] > 0 for row in sample_rows.values()),
    }
    summary = {
        "milestone": "CR v1.3 M7-04 small-sample high-precision FAC comparison of near-degenerate s/p/d rates",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "description": "High-precision FAC on full ground+n=11-20 s/p/d structure (261 levels) compared against M6 chunked structure (ground + lower n + n=16-20) at Te=1.5 eV and across the 15-point grid.",
        "m6_source_stats": m6_stats, "m6_mapping_stats": m6_map_stats,
        "samples": sample_rows,
        "pair_rows": all_pair_rows,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "Both FAC structures omit the low-lying 3s/3p parent configurations beyond the ground core and the high-angular-momentum FG/high-l configs; the comparison tests structure-size sensitivity of near-degenerate SPD rates, not complete basis convergence.",
            "Only two config-pair samples (15d->16p, 15p->16s) are computed; results are not a full high-precision replacement of M6/M7 rates.",
            "All values are theoretical research candidates; no experimental validation.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    tracked = dict(summary)
    tracked["pair_rows"] = sorted(all_pair_rows, key=lambda r: -r["max_abs_rel_diff_over_grid"])[:40]
    tracked["tracked_summary_note"] = "pair_rows trimmed to top 40 by grid max relative difference; full list in output_root/summary.json"
    write_json(TRACKED, tracked)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({"run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"], "samples": summary["samples"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
