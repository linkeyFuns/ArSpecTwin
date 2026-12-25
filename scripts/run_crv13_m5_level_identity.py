# ruff: noqa: E501
"""CR v1.3 M5-02 level-identity evidence: FAC mixing coefficients and independent rate checks.

Builds mixing-overlap evidence between every compact/split M4 CE structure and the 505-level
fast structure (using the FAC BasisTable mixing coefficients), verifies that the
configuration+2J+energy-rank mapping used by the M4 assembly is the best-overlap assignment
for every mapped level (including the 38 near-degenerate cross-ordered blocks), and performs
independent CE-rate checks: printed Maxwellian-rate formula/units, bf/fb direction consistency,
and a cross-structure (full chunk-1 structure vs split subgroup structures) rate comparison.
"""

from __future__ import annotations

import argparse
import json
import math
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels, parse_fac_rate_table
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.simulate.cr_model_registry import ROOT
from scripts.akd_common import new_run_dir, write_json
from scripts.run_crv13_m2_assembly import HARTREE_EV
from scripts.run_crv13_m2_mixing_evidence import parse_basis
from scripts.run_crv13_m4_highhigh_assembly import (
    TE_GRID,
    _ce_sources,
    _curve,
    _model_target_groups,
    _norm,
)

TRACKED = ROOT / "docs/CRV13_M5_LEVEL_IDENTITY_SUMMARY.json"
M2_ASSEMBLY = ROOT / "docs/CRV13_M2_ASSEMBLY_SUMMARY.json"
FAST_LEV = ROOT / "outputs/akd01-akd07/runs/crv13_m2_fast_basis/fastbasis.lev"
FAST_BASIS = ROOT / "outputs/akd01-akd07/runs/crv13_m2_fast_basis/fastbasis.basis"
CE_ROOT = ROOT / "outputs/akd01-akd07/runs/crv13_m4_ce_chunks"
SPLIT_FROZEN = ROOT / "outputs/akd01-akd07/runs/crv13_m4_split_probe"
SPLIT_BASIS_DIR = ROOT / "outputs/akd01-akd07/runs/crv13_m5_split_basis"
TTEST_INDEX = TE_GRID.index(1.5)


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _map_levels(levels: list[dict[str, Any]], groups: dict[tuple[str, int], list[Any]]) -> dict[int, str]:
    grouped: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for lv in levels:
        key = (_norm(str(lv["configuration"])), int(lv["two_j"]))
        if key in groups:
            grouped[key].append(lv)
    mapping: dict[int, str] = {}
    for key, items in grouped.items():
        ordered = sorted(items, key=lambda lv: float(lv["energy_eV"]))
        targets = groups[key]
        if len(ordered) != len(targets):
            raise ValueError(f"level count mismatch for {key}: structure={len(ordered)} model={len(targets)}")
        for item, target in zip(ordered, targets, strict=True):
            mapping[int(item["index"])] = target.level_id
    return mapping


def _overlap(components: dict[str, float], reference: dict[str, float]) -> float:
    shared = components.keys() & reference.keys()
    if not shared:
        return 0.0
    left = np.asarray([components[key] for key in shared], dtype=np.float64)
    right = np.asarray([reference[key] for key in shared], dtype=np.float64)
    norm_left = float(np.linalg.norm(list(components.values())))
    norm_right = float(np.linalg.norm(list(reference.values())))
    if norm_left <= 0 or norm_right <= 0:
        return 0.0
    return float(abs(np.dot(left, right)) / (norm_left * norm_right))


def _analyze_structure(
    lev_path: Path,
    basis_path: Path,
    groups: dict[tuple[str, int], list[Any]],
    fast_eigen: dict[int, dict[str, Any]],
    fast_model_to_index: dict[str, int],
    fast_eigen_mapped: set[int],
    *,
    swap_indices: tuple[int, int] | None = None,
) -> tuple[dict[str, Any], dict[int, str], dict[int, dict[str, Any]]]:
    if not lev_path.is_file() or not basis_path.is_file():
        raise FileNotFoundError(f"missing structure/basis: {lev_path} / {basis_path}")
    lev = parse_fac_levels(lev_path)
    mapping = _map_levels(lev, groups)
    if len(mapping) != len(lev):
        raise ValueError(f"unmapped structure levels for {lev_path}: mapped={len(mapping)} total={len(lev)}")
    if swap_indices is not None and set(swap_indices) <= set(mapping):
        mapping[swap_indices[0]], mapping[swap_indices[1]] = mapping[swap_indices[1]], mapping[swap_indices[0]]
    _labels, eigen = parse_basis(basis_path)
    by_index: dict[int, dict[str, Any]] = {}
    rows = []
    mismatch = 0
    best_targets = []
    for ci in sorted(mapping):
        sid = mapping[ci]
        if ci not in eigen:
            raise ValueError(f"structure level {ci} missing in basis {basis_path}")
        comps = eigen[ci]["components"]
        fi = fast_model_to_index.get(sid)
        self_overlap = _overlap(comps, fast_eigen[fi]["components"]) if fi is not None and fi in fast_eigen else 0.0
        block = eigen[ci]["block"]
        candidates = []
        for j in fast_eigen_mapped:
            if fast_eigen[j]["block"] != block:
                continue
            candidates.append((_overlap(comps, fast_eigen[j]["components"]), j))
        candidates.sort(key=lambda item: (-item[0], item[1]))
        best_value, best_j = candidates[0] if candidates else (0.0, None)
        second_value, second_j = candidates[1] if len(candidates) > 1 else (0.0, None)
        best_sid = mapping_inverse_lookup(fast_model_to_index, fast_eigen, best_j)
        consistent = best_j == fi
        if not consistent:
            mismatch += 1
        best_targets.append(best_j)
        row = {
            "level_index": ci,
            "model_state": sid,
            "configuration": str(lev[ci]["configuration"]),
            "two_j": int(lev[ci]["two_j"]),
            "energy_eV": float(lev[ci]["energy_eV"]),
            "block": block,
            "self_overlap_with_fast_eigenstate": self_overlap,
            "best_overlap": best_value,
            "best_match_model_state": best_sid,
            "second_overlap": second_value,
            "second_match_model_state": mapping_inverse_lookup(fast_model_to_index, fast_eigen, second_j),
            "overlap_margin": self_overlap - second_value,
            "best_match_is_mapped_state": consistent,
        }
        rows.append(row)
        by_index[ci] = row
    overlaps = sorted(row["self_overlap_with_fast_eigenstate"] for row in rows)
    margins = sorted(row["overlap_margin"] for row in rows)
    low_rows = sorted(rows, key=lambda r: r["self_overlap_with_fast_eigenstate"])[:8]
    summary = {
        "lev": lev_path.relative_to(ROOT).as_posix(),
        "basis": basis_path.relative_to(ROOT).as_posix(),
        "level_count": len(lev),
        "mapped_level_count": len(mapping),
        "basis_eigenstate_count": len(eigen),
        "best_match_mismatch_count": mismatch,
        "bijection_best_matches": len(set(best_targets)) == len(best_targets),
        "min_self_overlap": overlaps[0],
        "p10_self_overlap": overlaps[max(0, int(0.10 * len(overlaps)) - 1)],
        "median_self_overlap": overlaps[len(overlaps) // 2],
        "max_self_overlap": overlaps[-1],
        "min_overlap_margin": margins[0],
        "median_overlap_margin": margins[len(margins) // 2],
        "levels_with_self_overlap_below_0p8": sum(1 for value in overlaps if value < 0.8),
        "swap_indices_applied": list(swap_indices) if swap_indices is not None else None,
        "lowest_overlap_levels": low_rows,
        "levels": rows,
    }
    return summary, mapping, by_index


def mapping_inverse_lookup(
    fast_model_to_index: dict[str, int],
    fast_eigen: dict[int, dict[str, Any]],
    eigen_index: int | None,
) -> str | None:
    if eigen_index is None:
        return None
    for sid, idx in fast_model_to_index.items():
        if idx == eigen_index:
            return sid
    return None


def _analyze_with_detected_swap(
    lev_path: Path,
    basis_path: Path,
    groups: dict[tuple[str, int], list[Any]],
    fast_eigen: dict[int, dict[str, Any]],
    fast_model_to_index: dict[str, int],
    fast_eigen_mapped: set[int],
) -> tuple[dict[str, Any], dict[int, str], dict[int, dict[str, Any]], dict[str, Any] | None]:
    """Analyze raw energy-rank mapping; if exactly two levels are mutually mis-assigned, swap them and record the correction."""
    raw_summary, raw_mapping, raw_by_index = _analyze_structure(lev_path, basis_path, groups, fast_eigen, fast_model_to_index, fast_eigen_mapped)
    mismatched = sorted((row for row in raw_summary["levels"] if not row["best_match_is_mapped_state"]), key=lambda row: row["level_index"])
    if not mismatched:
        return raw_summary, raw_mapping, raw_by_index, None
    if len(mismatched) != 2:
        raise ValueError(f"expected 0 or 2 mismatched levels in {lev_path}, found {len(mismatched)}")
    left, right = mismatched
    swapped_ok = (
        left["best_match_model_state"] == right["model_state"]
        and right["best_match_model_state"] == left["model_state"]
        and {left["model_state"], right["model_state"]} == {left["best_match_model_state"], right["best_match_model_state"]}
    )
    if not swapped_ok:
        raise ValueError(f"mismatched levels in {lev_path} are not a simple mutual swap: {left} / {right}")
    swap = (left["level_index"], right["level_index"])
    corrected, mapping, by_index = _analyze_structure(lev_path, basis_path, groups, fast_eigen, fast_model_to_index, fast_eigen_mapped, swap_indices=swap)
    if corrected["best_match_mismatch_count"] != 0 or not corrected["bijection_best_matches"]:
        raise ValueError(f"swap correction did not resolve mapping mismatches for {lev_path}")
    raw_rows = [row for row in raw_summary["levels"] if row["level_index"] in swap]
    corrected["raw_energy_rank_mapping"] = {
        "best_match_mismatch_count": raw_summary["best_match_mismatch_count"],
        "min_self_overlap": raw_summary["min_self_overlap"],
        "swapped_level_rows": raw_rows,
        "corrected_best_match_mismatch_count": corrected["best_match_mismatch_count"],
        "corrected_min_self_overlap": corrected["min_self_overlap"],
    }
    correction = {
        "structure": None,
        "swap_indices": list(swap),
        "raw_mismatch_count": raw_summary["best_match_mismatch_count"],
        "corrected_mismatch_count": corrected["best_match_mismatch_count"],
        "raw_self_overlaps": {str(row["level_index"]): row["self_overlap_with_fast_eigenstate"] for row in raw_rows},
        "raw_best_matches": {str(row["level_index"]): row["best_match_model_state"] for row in raw_rows},
        "corrected_self_overlaps": {str(row["level_index"]): row["self_overlap_with_fast_eigenstate"] for row in corrected["levels"] if row["level_index"] in swap},
        "reason": "basis-mixing overlap identifies the two mapped states as mutually swapped by the energy-rank rule (raw self-overlap low vs best overlap of the crossed partner); corrected mapping follows maximum mixing overlap.",
    }
    return corrected, mapping, by_index, correction


def _extract_pairs(
    lev_path: Path,
    cer_path: Path,
    groups: dict[tuple[str, int], list[Any]],
    model_levels: dict[str, Any],
    *,
    swap_indices: tuple[int, int] | None = None,
) -> tuple[dict[tuple[str, str], np.ndarray], dict[str, Any]]:
    mapping = _map_levels(parse_fac_levels(lev_path), groups)
    if swap_indices is not None and set(swap_indices) <= set(mapping):
        mapping[swap_indices[0]], mapping[swap_indices[1]] = mapping[swap_indices[1]], mapping[swap_indices[0]]
    pairs: dict[tuple[str, str], np.ndarray] = {}
    zero_blocks = 0
    unmapped_blocks = 0
    flipped = 0
    duplicate_blocks = 0
    blocks = parse_fac_rate_table(cer_path)
    for block in blocks:
        lo_idx, up_idx = int(block["lower_index"]), int(block["upper_index"])
        lo_sid, up_sid = mapping.get(lo_idx), mapping.get(up_idx)
        if lo_sid is None or up_sid is None:
            unmapped_blocks += 1
            continue
        values = _curve(block["rows"])
        if not np.any(values > 0):
            zero_blocks += 1
            continue
        gap = float(model_levels[up_sid].energy_eV) - float(model_levels[lo_sid].energy_eV)
        if gap > 0:
            pair = (lo_sid, up_sid)
            curve = values
        elif gap < 0:
            gap_pos = -gap
            g_low, g_high = int(model_levels[up_sid].degeneracy), int(model_levels[lo_sid].degeneracy)
            curve = (g_low / g_high) * np.exp(-gap_pos / np.asarray(TE_GRID, dtype=np.float64)) * values
            pair = (up_sid, lo_sid)
            flipped += 1
        else:
            zero_blocks += 1
            continue
        if pair in pairs:
            duplicate_blocks += 1
            continue
        pairs[pair] = np.asarray(curve, dtype=np.float64)
    stats = {"blocks": len(blocks), "pairs": len(pairs), "zero_blocks": zero_blocks, "unmapped_blocks": unmapped_blocks, "flipped": flipped, "duplicate_blocks": duplicate_blocks}
    return pairs, stats


def _compare_rate_sets(
    left: dict[tuple[str, str], np.ndarray],
    right: dict[tuple[str, str], np.ndarray],
) -> dict[str, Any]:
    common = sorted(set(left) & set(right))
    only_left = len(set(left) - set(right))
    only_right = len(set(right) - set(left))
    rel_at_1p5 = []
    rel_max = []
    total_abs = 0.0
    total_scale = 0.0
    for key in common:
        a = np.asarray(left[key], dtype=np.float64)
        b = np.asarray(right[key], dtype=np.float64)
        denom = np.maximum(np.abs(a), np.abs(b))
        mask = denom > 0
        if not np.any(mask):
            continue
        diff = np.abs(a[mask] - b[mask])
        total_abs += float(np.sum(diff))
        total_scale += float(np.sum(denom[mask]))
        rel = diff / denom[mask]
        rel_max.append(float(np.max(rel)))
        if a[TTEST_INDEX] > 0 and b[TTEST_INDEX] > 0:
            rel_at_1p5.append(float(abs(a[TTEST_INDEX] - b[TTEST_INDEX]) / max(a[TTEST_INDEX], b[TTEST_INDEX])))
    rel_max_sorted = sorted(rel_max)
    rel_1p5_sorted = sorted(rel_at_1p5)
    return {
        "left_pairs": len(left),
        "right_pairs": len(right),
        "common_pairs": len(common),
        "only_left_pairs": only_left,
        "only_right_pairs": only_right,
        "median_max_rel_diff_over_grid": rel_max_sorted[len(rel_max_sorted) // 2] if rel_max_sorted else None,
        "p95_max_rel_diff_over_grid": rel_max_sorted[int(0.95 * (len(rel_max_sorted) - 1))] if rel_max_sorted else None,
        "max_rel_diff_over_grid": rel_max_sorted[-1] if rel_max_sorted else None,
        "median_rel_diff_at_Te1p5": rel_1p5_sorted[len(rel_1p5_sorted) // 2] if rel_1p5_sorted else None,
        "max_rel_diff_at_Te1p5": rel_1p5_sorted[-1] if rel_1p5_sorted else None,
        "pairs_rel_diff_gt_1pct": sum(1 for value in rel_max_sorted if value > 0.01),
        "pairs_rel_diff_gt_10pct": sum(1 for value in rel_max_sorted if value > 0.10),
        "total_abs_diff_over_total_reference": total_abs / max(total_scale, 1e-300),
    }


def _formula_checks(
    lev_path: Path,
    cer_path: Path,
    groups: dict[tuple[str, int], list[Any]],
    max_samples: int = 3,
) -> dict[str, Any]:
    mapping = _map_levels(parse_fac_levels(lev_path), groups)
    blocks = parse_fac_rate_table(cer_path)
    samples = 0
    zero_blocks = 0
    formula_rows = 0
    printed_rows = 0
    max_formula_error = 0.0
    max_printed_error = 0.0
    for block in blocks:
        lo_sid = mapping.get(int(block["lower_index"]))
        up_sid = mapping.get(int(block["upper_index"]))
        if lo_sid is None or up_sid is None:
            continue
        values = _curve(block["rows"])
        if not np.any(values > 0):
            zero_blocks += 1
            continue
        if samples >= max_samples:
            break
        g_low = int(block["lower_two_j"]) + 1
        threshold = float(block["threshold_eV"])
        temp_counts = Counter(round(float(row[0]), 2) for row in block["rows"] if len(row) >= 3 and float(row[0]) > 0)
        ferrs = []
        perrs = []
        for row in block["rows"]:
            if len(row) >= 3 and float(row[0]) > 0 and float(row[1]) > 0 and float(row[2]) > 0:
                temp = float(row[0])
                expected = 217.16 * math.sqrt(HARTREE_EV / (2.0 * temp)) * math.exp(-threshold / temp) * float(row[1]) / g_low
                ferrs.append(abs(expected - float(row[2])) / float(row[2]))
                t_round = round(temp, 2)
                if t_round in TE_GRID and temp_counts[t_round] == 1:
                    idx = TE_GRID.index(t_round)
                    perrs.append(abs(float(values[idx]) - float(row[2]) * 1e-16) / (float(row[2]) * 1e-16))
        if ferrs:
            samples += 1
            formula_rows += len(ferrs)
            max_formula_error = max(max_formula_error, max(ferrs))
        if perrs:
            printed_rows += len(perrs)
            max_printed_error = max(max_printed_error, max(perrs))
    return {
        "sampled_blocks": samples,
        "formula_rows_checked": formula_rows,
        "printed_interpolation_rows_checked": printed_rows,
        "zero_blocks_seen": zero_blocks,
        "max_relative_formula_error": max_formula_error,
        "max_relative_model_vs_printed_rate_error": max_printed_error,
        "formula": "rate = 217.16*sqrt(Hartree_eV/(2*T_eV))*exp(-threshold/T_eV)*effective_collision_strength/(2J_lower+1); printed rate column units 10^-10 cm^3/s (x1e-16 -> m^3/s)",
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m5_level_identity", run_id)
    m2 = _read_json(M2_ASSEMBLY)
    m2e20 = AtomicKineticDataset.model_validate_json((ROOT / m2["models"]["M2E20_ce11_explicit"]["dataset_path"]).read_text(encoding="utf-8"))
    model_levels = {lv.level_id: lv for lv in m2e20.snapshot.levels}
    groups = _model_target_groups(m2e20)
    fast_lev = parse_fac_levels(FAST_LEV)
    fast_map = _map_levels(fast_lev, groups)
    fast_model_to_index = {sid: idx for idx, sid in fast_map.items()}
    _fast_labels, fast_eigen = parse_basis(FAST_BASIS)
    fast_eigen_mapped = {idx for idx in fast_map if idx in fast_eigen}
    if len(fast_eigen_mapped) != len(fast_model_to_index):
        raise ValueError(f"fast eigenstates missing for mapped levels: mapped={len(fast_map)} eigen={len(fast_eigen_mapped)}")
    # actual sources used by the M4 assembly
    actual_sources = []
    for src in _ce_sources():
        chunk = int(src["chunk"])
        if src["part"].startswith("split_group_"):
            group = int(src["part"].split("_")[-1])
            lev = SPLIT_FROZEN / f"m4sp{chunk}_{group}.lev"
            basis = SPLIT_BASIS_DIR / f"m4sp{chunk}_{group}.basis"
            basis_lev = SPLIT_BASIS_DIR / f"m4sp{chunk}_{group}.lev"
            if lev.read_bytes() != basis_lev.read_bytes():
                # TSess header timestamp may differ; compare parsed levels instead
                a, b = parse_fac_levels(lev), parse_fac_levels(basis_lev)
                if len(a) != len(b):
                    raise ValueError(f"split structure lev mismatch {chunk}/{group}")
            structure_id = f"chunk{chunk}_split_group{group}"
        else:
            lev = src["lev"]
            basis = CE_ROOT / f"c{chunk}" / f"m4hh{chunk}.basis"
            structure_id = f"chunk{chunk}_full"
        actual_sources.append({**src, "structure_id": structure_id, "basis": basis})
    structure_results: dict[str, dict[str, Any]] = {}
    structure_maps: dict[str, dict[int, str]] = {}
    structure_by_index: dict[str, dict[int, dict[str, Any]]] = {}
    structure_swap_indices: dict[str, tuple[int, int] | None] = {}
    mapping_corrections: list[dict[str, Any]] = []
    for src in actual_sources:
        sid = src["structure_id"]
        if sid in structure_results:
            continue
        summary, mapping, by_index, correction = _analyze_with_detected_swap(src["lev"], src["basis"], groups, fast_eigen, fast_model_to_index, fast_eigen_mapped)
        if correction is not None:
            mapping_corrections.append({**correction, "structure": sid, "structure_type": "actual", "chunk": int(src["chunk"]), "part": src["part"]})
            structure_swap_indices[sid] = (correction["swap_indices"][0], correction["swap_indices"][1])
        else:
            structure_swap_indices[sid] = None
        structure_results[sid] = summary
        structure_maps[sid] = mapping
        structure_by_index[sid] = by_index
    # supplementary split structures (chunk1 subgroups are only used for the cross-structure check; all split bases are verified)
    for chunk in (1, 2, 3):
        for group in (0, 1, 2):
            sid = f"chunk{chunk}_split_group{group}"
            if sid in structure_results:
                continue
            lev = SPLIT_FROZEN / f"m4sp{chunk}_{group}.lev"
            basis = SPLIT_BASIS_DIR / f"m4sp{chunk}_{group}.basis"
            if lev.is_file() and basis.is_file():
                summary, mapping, by_index, correction = _analyze_with_detected_swap(lev, basis, groups, fast_eigen, fast_model_to_index, fast_eigen_mapped)
                if correction is not None:
                    mapping_corrections.append({**correction, "structure": sid, "structure_type": "supplementary", "chunk": chunk, "part": f"split_group_{group}"})
                    structure_swap_indices[sid] = (correction["swap_indices"][0], correction["swap_indices"][1])
                else:
                    structure_swap_indices[sid] = None
                structure_results[sid] = summary
                structure_maps[sid] = mapping
                structure_by_index[sid] = by_index
    # 38 near-degenerate cross-ordered blocks
    flipped_rows = []
    gap_zero_blocks = 0
    source_stats = []
    for src in actual_sources:
        mapping = structure_maps[src["structure_id"]]
        by_index = structure_by_index[src["structure_id"]]
        blocks = parse_fac_rate_table(src["cer"])
        pairs = 0
        for block in blocks:
            lo_idx, up_idx = int(block["lower_index"]), int(block["upper_index"])
            lo_sid, up_sid = mapping.get(lo_idx), mapping.get(up_idx)
            if lo_sid is None or up_sid is None:
                continue
            values = _curve(block["rows"])
            if not np.any(values > 0):
                continue
            pairs += 1
            gap = float(model_levels[up_sid].energy_eV) - float(model_levels[lo_sid].energy_eV)
            if gap == 0:
                gap_zero_blocks += 1
            elif gap < 0:
                lo_row, up_row = by_index[lo_idx], by_index[up_idx]
                flipped_rows.append({
                    "structure": src["structure_id"],
                    "chunk": int(src["chunk"]),
                    "part": src["part"],
                    "cer": Path(src["cer"]).relative_to(ROOT).as_posix(),
                    "compact_lower_index": lo_idx,
                    "compact_upper_index": up_idx,
                    "compact_lower_model_state": lo_sid,
                    "compact_upper_model_state": up_sid,
                    "model_low_state": up_sid,
                    "model_high_state": lo_sid,
                    "model_gap_positive_eV": -gap,
                    "compact_lower_self_overlap": lo_row["self_overlap_with_fast_eigenstate"],
                    "compact_upper_self_overlap": up_row["self_overlap_with_fast_eigenstate"],
                    "compact_lower_best_match_is_mapped": lo_row["best_match_is_mapped_state"],
                    "compact_upper_best_match_is_mapped": up_row["best_match_is_mapped_state"],
                    "compact_lower_overlap_margin": lo_row["overlap_margin"],
                    "compact_upper_overlap_margin": up_row["overlap_margin"],
                })
        source_stats.append({"chunk": int(src["chunk"]), "part": src["part"], "structure": src["structure_id"], "cer": Path(src["cer"]).relative_to(ROOT).as_posix(), "positive_blocks": pairs})
    flipped_identity_ok = all(row["compact_lower_best_match_is_mapped"] and row["compact_upper_best_match_is_mapped"] for row in flipped_rows)
    # formula/unit checks on every actual source
    formula_checks = []
    for src in actual_sources:
        fc = _formula_checks(src["lev"], src["cer"], groups, max_samples=3)
        formula_checks.append({
            "chunk": int(src["chunk"]), "part": src["part"], "structure": src["structure_id"],
            "cer": Path(src["cer"]).relative_to(ROOT).as_posix(), **fc,
        })
    # direction-argument consistency (bf vs fb) where both exist
    direction_checks = []
    direction_specs = [
        ("chunk0_full", 0, "full", CE_ROOT / "c0" / "m4hh0.lev", CE_ROOT / "c0" / "m4hh0_bf.cer", CE_ROOT / "c0" / "m4hh0_fb.cer"),
    ]
    for chunk in (2, 3):
        for group in range(3):
            direction_specs.append((f"chunk{chunk}_split_group{group}", chunk, f"split_group_{group}", SPLIT_FROZEN / f"m4sp{chunk}_{group}.lev", SPLIT_FROZEN / f"m4sp{chunk}_{group}_bf.cer", SPLIT_FROZEN / f"m4sp{chunk}_{group}_fb.cer"))
    for sid, chunk, part, lev, bf_path, fb_path in direction_specs:
        swap = structure_swap_indices.get(sid)
        left, left_stats = _extract_pairs(lev, bf_path, groups, model_levels, swap_indices=swap)
        right, right_stats = _extract_pairs(lev, fb_path, groups, model_levels, swap_indices=swap)
        comparison = _compare_rate_sets(left, right)
        direction_checks.append({
            "structure": sid, "chunk": chunk, "part": part,
            "bf": {"cer": bf_path.relative_to(ROOT).as_posix(), **left_stats},
            "fb": {"cer": fb_path.relative_to(ROOT).as_posix(), **right_stats},
            "comparison": comparison,
        })
    # independent cross-structure rate check: full chunk1 (167-level) vs split chunk1 subgroups (71-level)
    full1_lev = CE_ROOT / "c1" / "m4hh1.lev"
    full1_cer = CE_ROOT / "c1" / "m4hh1_bf.cer"
    full1_pairs, full1_stats = _extract_pairs(full1_lev, full1_cer, groups, model_levels)
    split1_pairs: dict[tuple[str, str], np.ndarray] = {}
    split1_stats = []
    for group in range(3):
        lev = SPLIT_FROZEN / f"m4sp1_{group}.lev"
        cer = SPLIT_FROZEN / f"m4sp1_{group}_fb.cer"
        if not lev.is_file() or not cer.is_file():
            continue
        swap = structure_swap_indices.get(f"chunk1_split_group{group}")
        pairs, stats = _extract_pairs(lev, cer, groups, model_levels, swap_indices=swap)
        split1_pairs.update(pairs)
        split1_stats.append({"group": group, "lev": lev.relative_to(ROOT).as_posix(), "cer": cer.relative_to(ROOT).as_posix(), **stats})
    chunk1_cross = {
        "full": {"lev": full1_lev.relative_to(ROOT).as_posix(), "cer": full1_cer.relative_to(ROOT).as_posix(), **full1_stats},
        "split": split1_stats,
        "comparison": _compare_rate_sets(full1_pairs, split1_pairs),
    }
    actual_ids = sorted({src["structure_id"] for src in actual_sources})
    identity_mismatch_total = sum(structure_results[sid]["best_match_mismatch_count"] for sid in actual_ids)
    all_identity_mismatch_total = sum(item["best_match_mismatch_count"] for item in structure_results.values())
    raw_actual_mismatch = sum(structure_results[sid].get("raw_energy_rank_mapping", {}).get("best_match_mismatch_count", 0) for sid in actual_ids)
    min_actual_overlap = min(structure_results[sid]["min_self_overlap"] for sid in actual_ids)
    min_all_overlap = min(item["min_self_overlap"] for item in structure_results.values())
    valid_direction = [item for item in direction_checks if item["comparison"]["common_pairs"] > 0]
    corrected_states = set()
    for item in mapping_corrections:
        corrected_states.update(v for v in item["raw_best_matches"].values() if v is not None)
    actual_corrections = [item for item in mapping_corrections if item["structure_type"] == "actual"]
    supplementary_corrections = [item for item in mapping_corrections if item["structure_type"] == "supplementary"]
    chunk3_group0_items = [item for item in direction_checks if item["structure"] == "chunk3_split_group0"]
    checks = {
        "all_actual_structures_have_basis": all(structure_results[sid]["basis"] for sid in actual_ids),
        "all_actual_structure_mappings_bijective": all(structure_results[sid]["bijection_best_matches"] and structure_results[sid]["best_match_mismatch_count"] == 0 for sid in actual_ids),
        "all_supplementary_structures_mapping_resolved": all(item["bijection_best_matches"] and item["best_match_mismatch_count"] == 0 for item in structure_results.values()),
        "mapping_identity_correction_closed": raw_actual_mismatch == 4 and identity_mismatch_total == 0 and all_identity_mismatch_total == 0 and corrected_states == {"ArI:CRV11_G9_tj8_r2", "ArI:CRV11_G9_tj8_r3"} and len(actual_corrections) == 2 and len(supplementary_corrections) == 1 and supplementary_corrections[0]["structure"] == "chunk1_split_group2" and supplementary_corrections[0]["corrected_mismatch_count"] == 0,
        "mixing_overlap_min_above_half": min_actual_overlap > 0.5 and min_all_overlap > 0.5,
        "flipped_pairs_identity_verified": len(flipped_rows) == 38 and flipped_identity_ok,
        "ce_column_formula_verified": len(formula_checks) == 8 and all(item["sampled_blocks"] >= 1 and item["max_relative_formula_error"] < 2e-4 and item["max_relative_model_vs_printed_rate_error"] < 1e-6 for item in formula_checks),
        "direction_argument_consistency_verified": len(valid_direction) >= 6 and all(item["comparison"]["common_pairs"] == item["comparison"]["left_pairs"] == item["comparison"]["right_pairs"] and item["comparison"]["total_abs_diff_over_total_reference"] < 0.05 for item in valid_direction),
        "chunk3_group0_bf_nan_documented": len(chunk3_group0_items) == 1 and chunk3_group0_items[0]["bf"]["zero_blocks"] == 1152 and chunk3_group0_items[0]["fb"]["pairs"] == 1152,
        "chunk1_cross_structure_comparison_complete": chunk1_cross["comparison"]["common_pairs"] > 0 and chunk1_cross["comparison"]["common_pairs"] == chunk1_cross["comparison"]["left_pairs"] == chunk1_cross["comparison"]["right_pairs"] and chunk1_cross["comparison"]["only_left_pairs"] == 0 and chunk1_cross["comparison"]["only_right_pairs"] == 0 and chunk1_cross["comparison"]["median_max_rel_diff_over_grid"] < 0.05,
        "all_sources_positive_block_counts_recorded": len(source_stats) == 8 and sum(item["positive_blocks"] for item in source_stats) == 12384,
    }
    summary = {
        "milestone": "CR v1.3 M5-02 FAC level-identity mixing-overlap evidence and independent CE rate verification",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "fast_structure": {"lev": FAST_LEV.relative_to(ROOT).as_posix(), "basis": FAST_BASIS.relative_to(ROOT).as_posix(), "level_count": len(fast_lev), "description": "fast structure table has 507 rows = 505 Ar I bound levels + 2 Ar II parent rows; mapped Ar I target states = 231 (ground + 230 HI_BASE/HI_FG levels)", "mapped_target_states": len(fast_map), "eigenstates": len(fast_eigen)},
        "mapping_rule": "configuration (normalized) + 2J + ascending energy rank within each (configuration, 2J) group; verified against basis-mixing overlaps",
        "actual_source_mapping_mismatch_total": identity_mismatch_total,
        "actual_source_min_self_overlap": min_actual_overlap,
        "overlap_definition": "|<psi_compact|psi_fast_mapped>| / (||psi_compact|| * ||psi_fast||) over shared basis components, with full-basis norms (not shared-only norms), so omitted-configuration weight in the compact structure is not normalized away.",
        "structures": {sid: structure_results[sid] for sid in actual_ids},
        "supplementary_split_structures": {sid: {k: v for k, v in structure_results[sid].items() if k != "levels"} for sid in sorted(structure_results) if sid not in actual_ids},
        "source_block_stats": source_stats,
        "mapping_identity_corrections": mapping_corrections,
        "all_structure_mapping_mismatch_total_after_correction": all_identity_mismatch_total,
        "raw_actual_source_mapping_mismatch_total": raw_actual_mismatch,
        "structure_swap_indices": {sid: (list(indices) if indices is not None else None) for sid, indices in sorted(structure_swap_indices.items())},
        "flipped_non_positive_gap_blocks": {"count": len(flipped_rows), "gap_zero_blocks": gap_zero_blocks, "all_endpoints_identity_verified": flipped_identity_ok, "rows": flipped_rows},
        "formula_checks": formula_checks,
        "direction_checks": direction_checks,
        "chunk1_cross_structure_rate_check": chunk1_cross,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "Basis-overlap evidence verifies that the energy-rank mapping with the detected mutual swap correction is the maximum-overlap assignment within each block for the compact/split active space; it does not replace an all-electron ab-initio structure or experimental level energies.",
            "The raw M4 energy-rank mapping swapped G9_tj8_r2/r3 in the chunk2/chunk3 split group-2 structures (compact indices 70/71, raw self-overlap 0.19 vs 0.98 for the basis-mixing assignment) and in the supplementary chunk1 split group-2 structure (compact indices 68/69); M5 detects the swap per structure from the basis-overlap mismatch and corrects it in the M5 corrected assembly for the actual sources (96 pairs/192 processes changed).",
            "Compact/split structures omit low configurations (e.g. 4d/5d/3d subspaces) relative to the fast structure (507 rows = 505 Ar I bound levels + 2 Ar II parent rows), so self-overlaps below 1 reflect omitted-configuration mixing; the lowest corrected self-overlaps are reported explicitly.",
            "The chunk-1 full-vs-split comparison uses the corrected split mappings and remains a cross-structure rate sensitivity check (different active spaces), not an exact duplicate computation; bf/fb argument-order checks show small typical differences with larger relative deviations for weak blocks and are reported without forcing exact equality.",
            "All values are theoretical research candidates; no experimental validation.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    write_json(TRACKED, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    compact = {
        "run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"],
        "structures": {sid: {k: v for k, v in item.items() if k not in ("levels", "lowest_overlap_levels")} | {"worst_3": [{"model_state": r["model_state"], "self_overlap": r["self_overlap_with_fast_eigenstate"], "best_overlap": r["best_overlap"], "second_overlap": r["second_overlap"], "best_is_mapped": r["best_match_is_mapped_state"]} for r in sorted(item["levels"], key=lambda r: r["self_overlap_with_fast_eigenstate"])[:3]]} for sid, item in summary["structures"].items()},
        "flipped_blocks": summary["flipped_non_positive_gap_blocks"]["count"],
        "formula_checks": [{k: v for k, v in item.items() if k not in ("formula",)} for item in summary["formula_checks"]],
        "direction_checks": [{k: v for k, v in item.items() if k != "comparison"} | {"common_pairs": item["comparison"]["common_pairs"], "max_rel": item["comparison"]["max_rel_diff_over_grid"]} for item in summary["direction_checks"]],
        "chunk1_cross_structure": summary["chunk1_cross_structure_rate_check"],
    }
    print(json.dumps(compact, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
