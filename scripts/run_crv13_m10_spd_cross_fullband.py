# ruff: noqa: E501
"""CR v1.3 M10-02 cross-n full-band s/p/d FAC comparison and batched replacement.

Uses completed M10 131-level cross-n full-band FAC outputs for all 20 late/early band
n-pairs, maps them to the M10 base model (after M10 3d gap closure), compares them with
M7 focused pair structures, and replaces compact cross-n processes in priority batches.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticApplicability,
    KineticProcess,
)
from arspectwin.schemas import LicenseStatus, SourceRecord
from arspectwin.simulate.cr_metrics import solve_and_measure
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_model_entry,
    load_registry,
    state_roles_for_derived_dataset,
)
from scripts.akd_common import new_run_dir, write_json
from scripts.run_crv13_m2_mixing_evidence import parse_basis
from scripts.run_crv13_m4_regression import (
    KEY_CONDS,
    TOTAL,
    _all_conditions,
    _pair_row,
    _read_json,
    _snapshot,
)
from scripts.run_crv13_m6_unified_assembly import (
    FAST_BASIS,
    _fast_mapping,
    _model_groups,
    _norm,
    _structure_mapping,
    _two_j,
)
from scripts.run_crv13_m9_spd_internal_priority import _extract_with_thresholds

TRACKED = ROOT / "docs/CRV13_M10_SPD_CROSS_FULLBAND_SUMMARY.json"
M10_GAP = ROOT / "docs/CRV13_M10_AR2_3D_GAP_SUMMARY.json"
NEW_SOURCE_ID = "crv13-m10-fac-spd-cross-fullband"
TE_GRID = tuple(round(1.0 + 0.25 * i, 2) for i in range(15))
CROSS_PAIRS = (
    (19, 20), (17, 18), (18, 19), (16, 17), (17, 19), (18, 20),
    (16, 18), (16, 19), (17, 20), (16, 20),
    (14, 15), (13, 15), (12, 15), (11, 15), (13, 14), (12, 14), (11, 14), (12, 13), (11, 13), (11, 12),
)
BATCHES = {
    "batch1_late_priority": CROSS_PAIRS[:6],
    "batch2_late_remaining": CROSS_PAIRS[6:10],
    "batch3_early_band": CROSS_PAIRS[10:],
}


def _full_paths(nlo: int, nhi: int) -> tuple[Path, Path, Path]:
    d = ROOT / f"outputs/crv13_m10_fac/spd_cross_fullband/n{nlo}_{nhi}"
    return d / f"m10spdpair{nlo}_{nhi}.lev", d / f"m10spdpair{nlo}_{nhi}.basis", d / f"m10spdpair{nlo}_{nhi}_ce.cer"


def _compact_paths(nlo: int, nhi: int) -> tuple[Path, Path, Path]:
    d = ROOT / f"outputs/akd01-akd07/runs/crv13_m7_spd_internal/pair{nlo}_{nhi}"
    return d / f"m7spdpair{nlo}_{nhi}.lev", d / f"m7spdpair{nlo}_{nhi}.basis", d / f"m7spdpair{nlo}_{nhi}_ce.cer"


def _build_variant(base: AtomicKineticDataset, pair_sets: dict[tuple[int, int], set[tuple[str, str]]], selected: tuple[tuple[int, int], ...], full_pairs: dict[tuple[str, str], np.ndarray], levels: dict[str, Any]) -> tuple[AtomicKineticDataset, int, int]:
    remove_pairs = set()
    for npair in selected:
        remove_pairs |= pair_sets.get(npair, set())
    remove_fs = {frozenset(p) for p in remove_pairs}

    def is_compact_cross(proc: KineticProcess) -> bool:
        if not proc.process_id.startswith("crv13_m7_fac_"):
            return False
        return frozenset((proc.from_level_id, proc.to_level_id)) in remove_fs

    allowed = set()
    for npair in selected:
        # pairs are collected per n-pair during extraction
        allowed |= pair_sets.get(npair, set())
    new_procs = [p for p in base.processes if not is_compact_cross(p)]
    removed = len(base.processes) - len(new_procs)
    applicability = KineticApplicability(
        temperature_min_eV=float(TE_GRID[0]), temperature_max_eV=float(TE_GRID[-1]), electron_distribution="Maxwellian",
        note="CR v1.3 M10 full-band 131-level cross-n s/p-d FAC CE replacement; research only",
    )
    added = 0
    nonlocal_pairs = {p: full_pairs[p] for p in full_pairs if p in allowed}
    for (lo_sid, up_sid), k_exc in sorted(nonlocal_pairs.items()):
        gap = float(levels[up_sid].energy_eV) - float(levels[lo_sid].energy_eV)
        if gap <= 0:
            continue
        g_lo, g_up = int(levels[lo_sid].degeneracy), int(levels[up_sid].degeneracy)
        k_deexc = (g_lo / g_up) * np.exp(gap / np.asarray(TE_GRID, dtype=np.float64)) * k_exc
        for kind, frm, to, values in (("excitation", lo_sid, up_sid, k_exc), ("deexcitation", up_sid, lo_sid, k_deexc)):
            if not np.any(values > 0):
                continue
            new_procs.append(KineticProcess(
                process_id=f"crv13_m10_fac_{kind}:{frm}->{to}", from_level_id=frm, to_level_id=to, kind=kind,
                quantity="maxwellian_rate", unit="m3/s", axis="electron_temperature_eV", grid_eV=TE_GRID,
                values=tuple(float(v) for v in values), source_id=NEW_SOURCE_ID, applicability=applicability,
            ))
            added += 1
    return base.model_copy(update={"processes": tuple(new_procs)}), removed, added


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m10_spd_cross_fullband", run_id)
    if not M10_GAP.is_file():
        raise FileNotFoundError(f"missing M10 gap summary: {M10_GAP}")
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    gap = _read_json(M10_GAP)
    base_path = ROOT / gap["model"]["dataset_path"]
    if not base_path.is_file():
        raise FileNotFoundError(f"M10 gap base model missing: {base_path}")
    if sha256_file(base_path) != gap["model"]["dataset_sha256"]:
        raise ValueError("M10 gap base model hash mismatch")
    base = AtomicKineticDataset.model_validate_json(base_path.read_text(encoding="utf-8"))
    levels = {lv.level_id: lv for lv in base.snapshot.levels}
    groups = _model_groups(base)
    fast_map = _fast_mapping(base, groups)
    _fast_labels, fast_eigen = parse_basis(FAST_BASIS)
    j0_targets = {lv.level_id for lv in base.snapshot.levels if lv.species == "ArI" and _norm(lv.configuration) in ("3p519p1", "3p520p1") and _two_j(lv) == 0}
    j0_fast = [i for i, sid in fast_map.items() if sid in j0_targets]
    j0_by_conf = defaultdict(list)
    for i in j0_fast:
        j0_by_conf[_norm(levels[fast_map[i]].configuration)].append(i)
    comparison = {}
    full_pairs_all: dict[tuple[str, str], np.ndarray] = {}
    pair_sets: dict[tuple[int, int], set[tuple[str, str]]] = {}
    pair_to_np: dict[frozenset[str], tuple[int, int]] = {}
    for nlo, nhi in CROSS_PAIRS:
        flev, fbas, fcer = _full_paths(nlo, nhi)
        clev, cbas, ccer = _compact_paths(nlo, nhi)
        for p in (flev, fbas, fcer, clev, cbas, ccer):
            if not p.is_file():
                raise FileNotFoundError(f"missing cross-n FAC input: {p}")
        present = {_norm(str(x["configuration"])) for x in parse_fac_levels(flev)}
        sub = [i for k in ("3p519p1", "3p520p1") if k in present for i in j0_by_conf[k]]
        fmap, fstats = _structure_mapping(flev, fbas, groups, fast_map, fast_eigen, sub, auto_swap=True)
        fpairs, fst, fthr = _extract_with_thresholds({"class": "fullband", "part": f"cross{nlo}_{nhi}", "lev": flev, "basis": fbas, "cer": fcer}, fmap, levels)
        present_c = {_norm(str(x["configuration"])) for x in parse_fac_levels(clev)}
        sub_c = [i for k in ("3p519p1", "3p520p1") if k in present_c for i in j0_by_conf[k]]
        cmap, cstats = _structure_mapping(clev, cbas, groups, fast_map, fast_eigen, sub_c, auto_swap=True)
        cpairs, cst, cthr = _extract_with_thresholds({"class": "focused", "part": f"cross{nlo}_{nhi}", "lev": clev, "basis": cbas, "cer": ccer}, cmap, levels)
        pair_sets[(nlo, nhi)] = set(cpairs)
        for p in set(fpairs) | set(cpairs):
            pair_to_np.setdefault(frozenset(p), (nlo, nhi))
        common = sorted(set(fpairs) & set(cpairs))
        idx15 = TE_GRID.index(1.5)
        ratios = [float(fpairs[p][idx15] / cpairs[p][idx15]) for p in common if cpairs[p][idx15] > 0 and fpairs[p][idx15] > 0]
        rel = [abs(float(fpairs[p][idx15] - cpairs[p][idx15]) / max(float(cpairs[p][idx15]), 1e-300)) for p in common]
        diffs = []
        for p in common:
            gapv = float(levels[p[1]].energy_eV) - float(levels[p[0]].energy_eV)
            diffs.append((abs(float(fpairs[p][idx15] - cpairs[p][idx15]) / max(float(cpairs[p][idx15]), 1e-300)), p, gapv, float(cpairs[p][idx15]), float(fpairs[p][idx15])))
        diffs.sort(key=lambda x: -x[0])
        threshold_diffs = []
        for p in common:
            if p in fthr and p in cthr:
                threshold_diffs.append({"pair": list(p), "model_gap_eV": float(levels[p[1]].energy_eV) - float(levels[p[0]].energy_eV), "fac_full_thresholds_eV": fthr[p], "fac_focus_thresholds_eV": cthr[p]})
        comparison[f"{nlo}_{nhi}"] = {
            "fullband_mapping": fstats, "focused_mapping": cstats,
            "fullband_stats": fst, "focused_stats": cst,
            "fullband_pairs": len(fpairs), "focused_pairs": len(cpairs), "common_pairs": len(common),
            "fullband_only_pairs": len(set(fpairs) - set(cpairs)), "focused_only_pairs": len(set(cpairs) - set(fpairs)),
            "ratio_full_over_focus_Te1p5": {"count": len(ratios), "min": min(ratios) if ratios else None, "median": float(np.median(ratios)) if ratios else None, "max": max(ratios) if ratios else None},
            "max_abs_relative_difference_Te1p5": max(rel) if rel else None,
            "top_10_abs_differences": [{"pair": list(x[1]), "gap_eV": x[2], "focused_rate_m3_s": x[3], "fullband_rate_m3_s": x[4], "abs_relative_difference": x[0]} for x in diffs[:10]],
            "top_5_threshold_records": threshold_diffs[:5],
        }
        for p, curve in fpairs.items():
            if p in full_pairs_all:
                raise ValueError(f"duplicate fullband cross pair: {p}")
            full_pairs_all[p] = curve
    final_model, removed_count, added = _build_variant(base, pair_sets, CROSS_PAIRS, full_pairs_all, levels)
    sources = list(final_model.snapshot.sources)
    if all(s.source_id != NEW_SOURCE_ID for s in sources):
        h = hashlib.sha256(("crv13-m10-spd-cross-fullband:" + ",".join(f"{sha256_file(_full_paths(a,b)[2])}" for a, b in CROSS_PAIRS)).encode()).hexdigest()
        sources.append(SourceRecord(
            source_id=NEW_SOURCE_ID, source_version="crv13-m10-spd-cross-fullband-2026-12-27", access_date=date(2026, 12, 27),
            source_hash=f"sha256:{h}", license_status=LicenseStatus.UNKNOWN,
        ))
    snapshot = final_model.snapshot.model_copy(update={"snapshot_id": str(final_model.snapshot.snapshot_id) + "-m10-spd-cross-fullband-v1.0.0", "sources": tuple(sources)})
    final_model = final_model.model_copy(update={"snapshot": snapshot})
    dataset_path = out_dir / "M10E20_final_dataset.json"
    write_json(dataset_path, final_model.model_dump(mode="json"))
    # Batch sensitivity on key conditions vs base gap model.
    conds = {c["condition"]: c for c in _all_conditions()}
    models = {"base_gap3d": base}
    cumulative: tuple[tuple[int, int], ...] = ()
    for label, selected in BATCHES.items():
        cumulative = cumulative + selected
        models[label], _r, _a = _build_variant(base, pair_sets, cumulative, full_pairs_all, levels)
    models["final_all_cross"] = final_model
    snaps: dict[str, dict[str, dict[str, Any]]] = {}
    for label, ds in models.items():
        if label == "final_all_cross":
            snaps[label] = snaps["batch3_early_band"]
            continue
        roles = state_roles_for_derived_dataset(base_entry, ds)
        per = {}
        for cond_name in KEY_CONDS:
            cond = conds[cond_name]
            per[cond_name] = _snapshot(ds, solve_and_measure(ds, roles=roles, mode=cond["mode"], te_eV=cond["te_eV"], ne_m3=cond["ne_m3"], total_ar_m3=TOTAL))
        snaps[label] = per
        print(f"M10-02 solved {label} key conditions", flush=True)
    impacts = {}
    for label in ("batch1_late_priority", "batch2_late_remaining", "batch3_early_band", "final_all_cross"):
        impacts[label] = {}
        for cond_name in KEY_CONDS:
            cond = conds[cond_name]
            row = _pair_row(snaps["base_gap3d"][cond_name], snaps[label][cond_name], "base_gap3d", label, cond)
            impacts[label][cond_name] = {
                "fraction_delta_signed_pp": row["fraction_delta_signed_pp"],
                "charge_fraction_max_abs_change_pp": row["charge_fraction_max_abs_change_pp"],
                "visible_NIR_abs_relative_change": row["visible_NIR_abs_relative_change"],
                "main_nonweak_line_max_abs_relative_change": row["main_nonweak_line_max_abs_relative_change"],
                "net_high_effective_rate_abs_relative_change": row["net_high_effective_rate_abs_relative_change"],
                "all_criteria_met": row["all_criteria_met"],
            }
    compact_total = sum(len(v) for v in pair_sets.values())
    checks = {
        "all_20_cross_sources_parsed": len(comparison) == 20,
        "all_20_mappings_verified": all(comparison[k]["fullband_mapping"]["best_match_mismatch_count"] == 0 and comparison[k]["fullband_mapping"]["min_self_overlap"] > 0.7 and comparison[k]["focused_mapping"]["best_match_mismatch_count"] == 0 for k in comparison),
        "all_20_formula_and_printed_checks": all(comparison[k]["fullband_stats"]["max_relative_formula_error"] < 2e-4 and comparison[k]["fullband_stats"]["max_relative_model_vs_printed_rate_error"] < 1e-6 and comparison[k]["focused_stats"]["max_relative_formula_error"] < 2e-4 for k in comparison),
        "cross_pair_total_matches_m7_13520": compact_total == 13520 and len(full_pairs_all) > 0,
        "fullband_replacement_process_count": removed_count == 27040 and added == 27040 and len(final_model.processes) == len(base.processes),
        "m10_level_count_560": len(final_model.snapshot.levels) == 560,
        "batch_sensitivity_computed": len(impacts) == 4,
        "final_model_sha_recorded": True,
    }
    summary = {
        "milestone": "CR v1.3 M10-02 cross-n full-band s/p/d FAC comparison and batched replacement",
        "date": "2026-12-27", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "base_model": {"dataset_path": base_path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(base_path)},
        "fullband_vs_focused": comparison,
        "ratio_full_over_focus_Te1p5_summary": {k: v["ratio_full_over_focus_Te1p5"] for k, v in comparison.items()},
        "threshold_comparison": {k: v["top_5_threshold_records"] for k, v in comparison.items()},
        "fullband_pairs_total": len(full_pairs_all), "compact_cross_pairs_total": compact_total,
        "batch_definition": {k: [list(x) for x in v] for k, v in BATCHES.items()},
        "batch_impacts_vs_base_gap3d": impacts,
        "model": {
            "dataset_path": dataset_path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(dataset_path),
            "level_count": len(final_model.snapshot.levels), "process_count": len(final_model.processes),
            "removed_cross_processes": removed_count, "added_fullband_processes": added,
        },
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "All 20 cross-n n-pair structures use the 131-level band full structure (band0 n=11..15, band1 n=16..20), matching the M9 within-n full-band approach.",
            "Compacted/focused cross-n pairs are replaced by full-band pairs in batches; batch effects are evaluated only at the four key conditions, while final acceptance evaluates all 12.",
            "Formula/printed-rate checks verify FAC output consistency, not experimental accuracy; all values are theoretical research candidates.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    tracked = dict(summary)
    tracked["fullband_vs_focused"] = {k: {kk: vv for kk, vv in v.items() if kk not in ("top_10_abs_differences", "top_5_threshold_records")} for k, v in summary["fullband_vs_focused"].items()}
    tracked["tracked_summary_note"] = "top difference and threshold snippets trimmed; full details in output_root/summary.json"
    write_json(TRACKED, tracked)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    result = run_study(args.run_id)
    print(json.dumps({"run_id": result["run_id"], "status": result["status"], "checks": result["checks"], "model": result["model"], "ratio_summary": result["ratio_full_over_focus_Te1p5_summary"], "batch_impacts": result["batch_impacts_vs_base_gap3d"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
