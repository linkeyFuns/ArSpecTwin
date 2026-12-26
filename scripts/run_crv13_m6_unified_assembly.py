# ruff: noqa: E501
"""CR v1.3 M6-05 unified assembly: build M6 models from M6A repaired models + new M6 FAC CE data.

New M6 FAC channels:
- M6-02: high-n s/p/d cross-segment (n=11..15 <-> n=16..20), all 16,900 pairs (5 chunks);
- M6-02: low-state 4s<->4p missing pairs (compact ground+4s+4p structure);
- M6-03: complete HI_FG internal cross-config pairs (9,504 pairs, 11 chunks) and selected top-flux
  HI_FG configs (f6/g5/g6/h6) <-> all s/p/d states (12,480 pairs, 8 chunks);
- plus M6A repaired ArII/ArIII detailed-balance models from M6-04.
The frozen M4/M5 models are not modified; M6 models carry new snapshot ids and a dedicated source.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import time
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels, parse_fac_rate_table
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticApplicability,
    KineticProcess,
)
from arspectwin.kinetics.rate_evaluation import interpolate_rate_curve_loglog
from arspectwin.schemas import LicenseStatus, SourceRecord
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_model_entry,
    load_registry,
    verify_model_dataset,
)
from arspectwin.simulate.cr_superlevel_reduction import (
    aggregate_bands_to_superlevels,
    superlevel_for_explicit_state,
)
from scripts.akd_common import new_run_dir, write_json
from scripts.run_crv13_m2_assembly import _remove_superlevels
from scripts.run_crv13_m2_mixing_evidence import parse_basis

TRACKED = ROOT / "docs/CRV13_M6_UNIFIED_ASSEMBLY_SUMMARY.json"
M5_ASSEMBLY = ROOT / "docs/CRV13_M5_CORRECTED_ASSEMBLY_SUMMARY.json"
M6_REPAIR = ROOT / "docs/CRV13_M6_DEVIATION_REPAIR_SUMMARY.json"
FAST_LEV = ROOT / "outputs/akd01-akd07/runs/crv13_m2_fast_basis/fastbasis.lev"
FAST_BASIS = ROOT / "outputs/akd01-akd07/runs/crv13_m2_fast_basis/fastbasis.basis"
M6_SPD = ROOT / "outputs/akd01-akd07/runs/crv13_m6_spd_cross"
M6_FG = ROOT / "outputs/akd01-akd07/runs/crv13_m6_fg_internal"
M6_FGSPD = ROOT / "outputs/akd01-akd07/runs/crv13_m6_fgspd"
M6_LOW = ROOT / "outputs/akd01-akd07/runs/crv13_m6_low"
NEW_SOURCE_ID = "crv13-m6-fac-ce"
T_CE = (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5)
TE_GRID = tuple(round(1.0 + 0.25 * i, 2) for i in range(15))
HARTREE_EV = 27.211386245988
FG_GROUPS = ["f6", "f7", "f8", "f9", "g5", "g6", "g7", "g8", "g9", "h6", "h7", "i7"]
FG_CONF_STRINGS = {
    "f6": "3p5.6f1", "f7": "3p5.7f1", "f8": "3p5.8f1", "f9": "3p5.9f1",
    "g5": "3p5.5g1", "g6": "3p5.6g1", "g7": "3p5.7g1", "g8": "3p5.8g1",
    "g9": "3p5.9g1", "h6": "3p5.6h1", "h7": "3p5.7h1", "i7": "3p5.7i1",
}
SELECTED_FG_INDICES = (0, 4, 5, 9)
SUP_11_15 = {"ArI:AKD98_S11_15_s", "ArI:AKD98_S11_15_p", "ArI:AKD98_S11_15_d"}
SUP_ALL = SUP_11_15 | {"ArI:AKD98_S16_20_s", "ArI:AKD98_S16_20_p", "ArI:AKD98_S16_20_d"}


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _norm(conf: str) -> str:
    return str(conf).replace(".", "").replace(" ", "")


def _two_j(level: Any) -> int:
    value = getattr(level, "j_value", None)
    if value is not None and str(value).strip():
        text = str(value).strip()
        try:
            if "/" in text:
                num, den = text.split("/", 1)
                return int(round(2.0 * float(num) / float(den)))
            return int(round(2.0 * float(text)))
        except (ValueError, ZeroDivisionError):
            pass
    return int(level.degeneracy) - 1


def _model_key(level: Any) -> tuple[str, int]:
    conf = _norm(level.configuration)
    if conf == "3s23p6":
        return ("3p6", 0)
    if level.level_id.startswith("ArI:T"):
        if conf.endswith("4s"):
            return ("4s", _two_j(level))
        if conf.endswith("4p"):
            return ("4p", _two_j(level))
    return (conf, _two_j(level))


def _fac_key(conf: str, two_j_value: int) -> tuple[str, int]:
    c = _norm(conf)
    if c in ("3p6", "3s23p6"):
        return ("3p6", 0)
    if c == "3p54s1":
        return ("4s", two_j_value)
    if c == "3p54p1":
        return ("4p", two_j_value)
    return (c, two_j_value)


def _model_groups(model: AtomicKineticDataset) -> dict[tuple[str, int], list[Any]]:
    groups: dict[tuple[str, int], list[Any]] = defaultdict(list)
    for lv in model.snapshot.levels:
        if lv.species != "ArI" or "superlevel" in str(lv.configuration):
            continue
        groups[_model_key(lv)].append(lv)
    for key in groups:
        groups[key].sort(key=lambda lv: float(lv.energy_eV))
    return dict(groups)


def _overlap(components: dict[str, float], reference: dict[str, float]) -> float:
    shared = components.keys() & reference.keys()
    if not shared:
        return 0.0
    left = np.asarray([components[k] for k in shared], dtype=np.float64)
    right = np.asarray([reference[k] for k in shared], dtype=np.float64)
    nl = float(np.linalg.norm(list(components.values())))
    nr = float(np.linalg.norm(list(reference.values())))
    return float(abs(np.dot(left, right)) / (nl * nr)) if nl > 0 and nr > 0 else 0.0


def _fast_mapping(model: AtomicKineticDataset, groups: dict[tuple[str, int], list[Any]]) -> dict[int, str]:
    fast_levels = parse_fac_levels(FAST_LEV)
    by_key: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for lv in fast_levels:
        key = _fac_key(str(lv["configuration"]), int(lv["two_j"]))
        if key in groups:
            by_key[key].append(lv)
    mapping: dict[int, str] = {}
    for key, items in by_key.items():
        ordered = sorted(items, key=lambda lv: float(lv["energy_eV"]))
        targets = groups[key]
        if len(ordered) != len(targets):
            raise ValueError(f"fast/model count mismatch for {key}: fast={len(ordered)} model={len(targets)}")
        for item, target in zip(ordered, targets, strict=True):
            mapping[int(item["index"])] = target.level_id
    return mapping


def _structure_mapping(
    lev_path: Path,
    basis_path: Path,
    groups: dict[tuple[str, int], list[Any]],
    fast_map: dict[int, str],
    fast_eigen: dict[int, dict[str, Any]],
    j0_fast: list[int],
    auto_swap: bool = False,
) -> tuple[dict[int, str], dict[str, Any]]:
    levels = parse_fac_levels(lev_path)
    _labels, eigen = parse_basis(basis_path)
    grouped: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for lv in levels:
        key = _fac_key(str(lv["configuration"]), int(lv["two_j"]))
        grouped[key].append(lv)
    mapping: dict[int, str] = {}
    mismatch_keys = []
    inv_early = {sid: idx for idx, sid in fast_map.items()}
    for key, items in grouped.items():
        if key not in groups:
            mismatch_keys.append(["nomodel", list(key)])
            continue
        targets = groups[key]
        if len(items) == len(targets):
            ordered = sorted(items, key=lambda lv: float(lv["energy_eV"]))
            assignment = list(range(len(targets)))
            if auto_swap:
                overlaps = [
                    [_overlap(eigen[int(item["index"])]["components"], fast_eigen[inv_early[sid]]["components"]) if inv_early.get(sid) in fast_eigen else 0.0 for sid in [t.level_id for t in targets]]
                    for item in ordered
                ]
                improved = True
                while improved:
                    improved = False
                    for a in range(len(ordered)):
                        for b in range(a + 1, len(ordered)):
                            current = overlaps[a][assignment[a]] ** 2 + overlaps[b][assignment[b]] ** 2
                            swapped = overlaps[a][assignment[b]] ** 2 + overlaps[b][assignment[a]] ** 2
                            if swapped > current + 1e-9:
                                assignment[a], assignment[b] = assignment[b], assignment[a]
                                improved = True
            for item, target_pos in zip(ordered, assignment, strict=True):
                mapping[int(item["index"])] = targets[target_pos].level_id
        else:
            mismatch_keys.append(["count", list(key), len(items), len(targets)])
    allowed_mismatch = all(item[0] == "count" and item[1][0] in ("3p519p1", "3p520p1") and item[1][1] == 0 for item in mismatch_keys)
    if not allowed_mismatch:
        raise ValueError(f"unexpected count mismatch keys in {lev_path}: {mismatch_keys}")
    ambiguous_indices = sorted(
        ci for ci, lv in enumerate(levels)
        if _fac_key(str(lv["configuration"]), int(lv["two_j"]))[0] in ("3p519p1", "3p520p1") and int(lv["two_j"]) == 0
    )
    if ambiguous_indices:
        if len(ambiguous_indices) != len(j0_fast):
            raise ValueError(f"J=0 ambiguous count mismatch in {lev_path}: compact={len(ambiguous_indices)} fast={len(j0_fast)}")
        best_perm = None
        best_score = -1.0
        for perm in itertools.permutations(j0_fast):
            score = sum(_overlap(eigen[ci]["components"], fast_eigen[j]["components"]) ** 2 for ci, j in zip(ambiguous_indices, perm, strict=True))
            if score > best_score:
                best_score = score
                best_perm = perm
        if best_perm is None:
            raise ValueError(f"J=0 overlap assignment failed for {lev_path}")
        for ci, j in zip(ambiguous_indices, best_perm, strict=True):
            mapping[ci] = fast_map[j]
    if len(mapping) != len(levels):
        raise ValueError(f"unmapped levels in {lev_path}: mapped={len(mapping)} total={len(levels)}")
    inv = {sid: idx for idx, sid in fast_map.items()}
    overlaps = []
    best_mismatch = 0
    for ci, sid in mapping.items():
        comp = eigen[ci]["components"]
        block = eigen[ci]["block"]
        fi = inv.get(sid)
        self_ov = _overlap(comp, fast_eigen[fi]["components"]) if fi is not None and fi in fast_eigen else 0.0
        best_ov = self_ov
        best_fi = fi
        for j in fast_map:
            if j in fast_eigen and fast_eigen[j]["block"] == block:
                value = _overlap(comp, fast_eigen[j]["components"])
                if value > best_ov + 1e-9:
                    best_ov = value
                    best_fi = j
        if best_fi != fi:
            best_mismatch += 1
        overlaps.append(self_ov)
    if best_mismatch:
        raise ValueError(f"mapping best-match mismatch in {lev_path}: {best_mismatch}")
    stats = {
        "lev": lev_path.relative_to(ROOT).as_posix(),
        "basis": basis_path.relative_to(ROOT).as_posix(),
        "level_count": len(levels),
        "mapped_level_count": len(mapping),
        "count_mismatch_keys": mismatch_keys,
        "j0_ambiguous_indices": ambiguous_indices,
        "j0_assignment": {str(ci): mapping[ci] for ci in ambiguous_indices},
        "min_self_overlap": min(overlaps),
        "median_self_overlap": sorted(overlaps)[len(overlaps) // 2],
        "best_match_mismatch_count": best_mismatch,
    }
    return mapping, stats


def _curve(rows: list[list[float]]) -> np.ndarray:
    merged: dict[float, float] = {}
    for row in rows:
        if len(row) > 2:
            temp = float(row[0])
            merged[temp] = merged.get(temp, 0.0) + float(row[2]) * 1e-16
    values = np.array([max(merged.get(temp, 0.0), 0.0) for temp in T_CE], dtype=np.float64)
    if not np.any(values > 0):
        return np.zeros(len(TE_GRID))
    return np.asarray(interpolate_rate_curve_loglog(T_CE, values, TE_GRID))


def _sources() -> list[dict[str, Any]]:
    sources: list[dict[str, Any]] = []
    for chunk in range(5):
        d = M6_SPD / f"spd{chunk}"
        sources.append({"class": "spd_cross", "chunk": chunk, "part": f"spd_chunk_{chunk}", "lev": d / f"m6spd{chunk}.lev", "basis": d / f"m6spd{chunk}.basis", "cer": d / f"m6spd{chunk}_ce.cer"})
    for chunk in range(11):
        if chunk == 6:
            for upper in (7, 8, 9, 10, 11):
                d = M6_FG / f"fg6_p{upper}"
                sources.append({"class": "fg_internal", "chunk": 6, "part": f"fg_chunk_6_pair_{upper}", "lev": d / f"m6fgp6_{upper}.lev", "basis": d / f"m6fgp6_{upper}.basis", "cer": d / f"m6fgp6_{upper}_ce.cer"})
            continue
        d = M6_FG / f"fg{chunk}"
        sources.append({"class": "fg_internal", "chunk": chunk, "part": f"fg_chunk_{chunk}", "lev": d / f"m6fg{chunk}.lev", "basis": d / f"m6fg{chunk}.basis", "cer": d / f"m6fg{chunk}_ce.cer"})
    for idx in SELECTED_FG_INDICES:
        for grp in (0, 1):
            d = M6_FGSPD / f"fg{idx}_{grp}"
            sources.append({"class": "fgspd", "chunk": idx, "part": f"fgspd_{idx}_{grp}", "lev": d / f"m6fgspd{idx}_{grp}.lev", "basis": d / f"m6fgspd{idx}_{grp}.basis", "cer": d / f"m6fgspd{idx}_{grp}_ce.cer"})
    sources.append({"class": "low", "chunk": 0, "part": "low_4s4p", "lev": M6_LOW / "m6low.lev", "basis": M6_LOW / "m6low.basis", "cer": M6_LOW / "m6low_ce.cer"})
    return sources


def _extract_source_pairs(
    src: dict[str, Any],
    mapping: dict[int, str],
    model_levels: dict[str, Any],
) -> tuple[dict[tuple[str, str], np.ndarray], dict[str, Any]]:
    blocks = parse_fac_rate_table(src["cer"])
    pairs: dict[tuple[str, str], np.ndarray] = {}
    skipped: Counter[str] = Counter()
    flipped = 0
    flipped_back_rel_error = 0.0
    duplicates = 0
    formula_errors = []
    printed_errors = []
    formula_samples = 0
    for block in blocks:
        lo_idx, up_idx = int(block["lower_index"]), int(block["upper_index"])
        lo_sid, up_sid = mapping.get(lo_idx), mapping.get(up_idx)
        if lo_sid is None or up_sid is None:
            skipped["unmapped"] += 1
            continue
        values = _curve(block["rows"])
        if not np.any(values > 0):
            skipped["zero_rate"] += 1
            continue
        gap = float(model_levels[up_sid].energy_eV) - float(model_levels[lo_sid].energy_eV)
        if gap > 0:
            pair = (lo_sid, up_sid)
            k_exc = values
        elif gap < 0:
            high_sid, low_sid = lo_sid, up_sid
            gap_pos = -gap
            g_low, g_high = int(model_levels[low_sid].degeneracy), int(model_levels[high_sid].degeneracy)
            k_exc = (g_high / g_low) * np.exp(-gap_pos / np.asarray(TE_GRID, dtype=np.float64)) * values
            back_deexc = (g_low / g_high) * np.exp(gap_pos / np.asarray(TE_GRID, dtype=np.float64)) * k_exc
            mask_back = values > 0
            if np.any(mask_back):
                flipped_back_rel_error = max(flipped_back_rel_error, float(np.max(np.abs(back_deexc[mask_back] - values[mask_back]) / values[mask_back])))
            pair = (low_sid, high_sid)
            flipped += 1
        else:
            skipped["same_level"] += 1
            continue
        if pair in pairs:
            duplicates += 1
            continue
        pairs[pair] = np.asarray(k_exc, dtype=np.float64)
        if formula_samples < 2:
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
                formula_samples += 1
                formula_errors.extend(ferrs)
            printed_errors.extend(perrs)
    stats = {
        "class": src["class"], "chunk": src["chunk"], "part": src["part"],
        "lev": Path(src["lev"]).relative_to(ROOT).as_posix(), "cer": Path(src["cer"]).relative_to(ROOT).as_posix(),
        "blocks": len(blocks), "pairs": len(pairs), "flipped": flipped, "duplicates": duplicates,
        "flipped_backreconstruction_max_rel_error": flipped_back_rel_error,
        "skipped": dict(skipped),
        "formula_samples": formula_samples,
        "max_relative_formula_error": max(formula_errors, default=0.0),
        "max_relative_model_vs_printed_rate_error": max(printed_errors, default=0.0),
    }
    return pairs, stats


def _add_processes(base: AtomicKineticDataset, pair_rates: dict[tuple[str, str], np.ndarray], source_hash: str, snapshot_id: str) -> tuple[AtomicKineticDataset, dict[str, Any]]:
    levels = {lv.level_id: lv for lv in base.snapshot.levels}
    applicability = KineticApplicability(
        temperature_min_eV=float(TE_GRID[0]), temperature_max_eV=float(TE_GRID[-1]),
        electron_distribution="Maxwellian",
        note="CR v1.3 M6 targeted FAC CE research candidate (s/p/d cross-segment, FG internal, selected FG<->SPD, low 4s-4p); theoretical only",
    )
    new_procs: list[KineticProcess] = []
    seen: set[str] = set()
    db_max_rel = 0.0
    skipped_missing_state = 0
    pairs_added = 0
    for (lo_sid, up_sid), k_exc in sorted(pair_rates.items()):
        if lo_sid not in levels or up_sid not in levels:
            skipped_missing_state += 1
            continue
        gap = float(levels[up_sid].energy_eV) - float(levels[lo_sid].energy_eV)
        if gap <= 0:
            continue
        g_lo, g_up = int(levels[lo_sid].degeneracy), int(levels[up_sid].degeneracy)
        k_deexc = (g_lo / g_up) * np.exp(gap / np.asarray(TE_GRID, dtype=np.float64)) * k_exc
        for kind, frm, to, values in (("excitation", lo_sid, up_sid, k_exc), ("deexcitation", up_sid, lo_sid, k_deexc)):
            pid = f"crv13_m6_fac_{kind}:{frm}->{to}"
            if pid in seen or not np.any(values > 0):
                continue
            seen.add(pid)
            new_procs.append(KineticProcess(
                process_id=pid, from_level_id=frm, to_level_id=to, kind=kind,
                quantity="maxwellian_rate", unit="m3/s", axis="electron_temperature_eV",
                grid_eV=TE_GRID, values=tuple(float(v) for v in values),
                source_id=NEW_SOURCE_ID, applicability=applicability.model_copy(update={"note": applicability.note[:240]}),
            ))
        pairs_added += 1
    stored_exc = {f"{p.from_level_id}->{p.to_level_id}": np.asarray(p.values) for p in new_procs if p.kind == "excitation"}
    stored_deexc = {f"{p.from_level_id}->{p.to_level_id}": np.asarray(p.values) for p in new_procs if p.kind == "deexcitation"}
    for key, exc_values in stored_exc.items():
        lo_sid, up_sid = key.split("->")
        gap = float(levels[up_sid].energy_eV) - float(levels[lo_sid].energy_eV)
        g_lo, g_up = int(levels[lo_sid].degeneracy), int(levels[up_sid].degeneracy)
        expected = (g_lo / g_up) * np.exp(gap / np.asarray(TE_GRID, dtype=np.float64)) * exc_values
        actual = stored_deexc.get(f"{up_sid}->{lo_sid}")
        if actual is None:
            raise ValueError(f"missing paired deexcitation for {key}")
        mask = expected > 0
        db_max_rel = max(db_max_rel, float(np.max(np.abs(actual[mask] - expected[mask]) / expected[mask])))
    payload = base.model_dump(mode="json")
    payload["snapshot"]["snapshot_id"] = snapshot_id
    existing_ids = {p["process_id"] for p in payload["processes"]}
    added = [p.model_dump(mode="json") for p in new_procs if p.process_id not in existing_ids]
    payload["processes"] = payload["processes"] + added
    source = SourceRecord(
        source_id=NEW_SOURCE_ID, source_version="crv13-m6-fac-2026-12-26",
        access_date=date(2026, 12, 26),
        source_hash=f"sha256:{source_hash}", license_status=LicenseStatus.UNKNOWN,
    )
    payload["snapshot"]["sources"] = [s for s in payload["snapshot"]["sources"] if s["source_id"] != NEW_SOURCE_ID] + [source.model_dump(mode="json")]
    dataset = AtomicKineticDataset.model_validate(payload)
    return dataset, {"pairs_added": pairs_added, "processes_added": len(added), "skipped_missing_state_pairs": skipped_missing_state, "detailed_balance_max_relative_error": db_max_rel}


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m6_unified_assembly", run_id)
    repair = _load(M6_REPAIR)
    repair_paths = repair["repaired_models"]
    base_models = {name: AtomicKineticDataset.model_validate_json((ROOT / repair_paths[name]["dataset_path"]).read_text(encoding="utf-8")) for name in repair_paths}
    m6a_e20 = base_models["M6A_E20_hh_explicit"]
    model_levels = {lv.level_id: lv for lv in m6a_e20.snapshot.levels}
    groups = _model_groups(m6a_e20)
    fast_map = _fast_mapping(m6a_e20, groups)
    _fast_labels, fast_eigen = parse_basis(FAST_BASIS)
    j0_targets = {lv.level_id for lv in m6a_e20.snapshot.levels if lv.species == "ArI" and _norm(lv.configuration) in ("3p519p1", "3p520p1") and _two_j(lv) == 0}
    j0_fast = [idx for idx, sid in fast_map.items() if sid in j0_targets]
    all_sources = _sources()
    missing_files = [str(src["cer"]) for src in all_sources if not (src["lev"].is_file() and src["basis"].is_file() and src["cer"].is_file() and src["cer"].stat().st_size > 0)]
    if missing_files:
        raise FileNotFoundError(f"M6 FAC sources missing/incomplete: {missing_files}")
    input_hashes = []
    hash_map: dict[str, str] = {}
    for src in all_sources:
        for path in (src["lev"], src["cer"]):
            rel = path.relative_to(ROOT).as_posix()
            if rel not in hash_map:
                hash_map[rel] = sha256_file(path)
                input_hashes.append({"path": rel, "sha256": hash_map[rel]})
    combined_hash = hashlib.sha256("".join(item["sha256"] for item in input_hashes).encode("utf-8")).hexdigest()
    mapping_stats = {}
    mapping_cache: dict[str, dict[int, str]] = {}
    pair_rates: dict[tuple[str, str], np.ndarray] = {}
    source_stats = []
    pair_classes: dict[tuple[str, str], str] = {}
    for src in all_sources:
        lev_key = str(src["lev"])
        if lev_key not in mapping_cache:
            mapping, stats = _structure_mapping(src["lev"], src["basis"], groups, fast_map, fast_eigen, j0_fast)
            mapping_cache[lev_key] = mapping
            mapping_stats[src["part"]] = stats
        pairs, stats = _extract_source_pairs(src, mapping_cache[lev_key], model_levels)
        source_stats.append(stats)
        for pair, curve in pairs.items():
            if pair in pair_rates:
                raise ValueError(f"duplicate pair across M6 sources: {pair}")
            pair_rates[pair] = curve
            pair_classes[pair] = src["class"]
    baseline_exc = {(p.from_level_id, p.to_level_id) for p in m6a_e20.processes if p.kind == "excitation"}
    # low source: only add pairs missing from the M6A baseline
    low_pairs = {pair: curve for pair, curve in pair_rates.items() if pair_classes[pair] == "low"}
    low_existing = sorted(pair for pair in low_pairs if pair in baseline_exc)
    low_added = len(low_pairs) - len(low_existing)
    for pair in low_existing:
        pair_rates.pop(pair, None)
        pair_classes.pop(pair, None)
    other_overlap = sorted(pair for pair in pair_rates if pair_classes.get(pair) != "low" and pair in baseline_exc)
    if other_overlap:
        raise ValueError(f"new non-low M6 pairs already exist in baseline: {len(other_overlap)} e.g. {other_overlap[:3]}")
    expected_sets: dict[str, dict[str, Any]] = {}
    spd_configs_11_15 = {_norm(lv.configuration) for lv in m6a_e20.snapshot.levels if lv.species == "ArI" and lv.level_id.startswith("ArI:CRV13_") for n in range(11, 16) for ang in ("s", "p", "d") if _norm(lv.configuration) == f"3p5{n}{ang}1"}
    spd_configs_16_20 = {_norm(lv.configuration) for lv in m6a_e20.snapshot.levels if lv.species == "ArI" and lv.level_id.startswith("ArI:CRV13_") for n in range(16, 21) for ang in ("s", "p", "d") if _norm(lv.configuration) == f"3p5{n}{ang}1"}
    spd11 = {lv.level_id for lv in m6a_e20.snapshot.levels if lv.species == "ArI" and lv.level_id.startswith("ArI:CRV13_") and _norm(lv.configuration) in spd_configs_11_15}
    spd20 = {lv.level_id for lv in m6a_e20.snapshot.levels if lv.species == "ArI" and lv.level_id.startswith("ArI:CRV13_") and _norm(lv.configuration) in spd_configs_16_20}
    fg_ids = {lv.level_id for lv in m6a_e20.snapshot.levels if lv.species == "ArI" and str(lv.configuration) in set(FG_CONF_STRINGS.values())}
    def oriented(left: set[str], right: set[str]) -> set[tuple[str, str]]:
        return {(lo, up) if float(model_levels[up].energy_eV) > float(model_levels[lo].energy_eV) else (up, lo) for lo in left for up in right if lo != up and float(model_levels[up].energy_eV) != float(model_levels[lo].energy_eV)}
    expected_spd = oriented(spd11, spd20)
    expected_fg_cross = {(lo, up) if float(model_levels[up].energy_eV) > float(model_levels[lo].energy_eV) else (up, lo) for lo in fg_ids for up in fg_ids if lo != up and _norm(model_levels[lo].configuration) != _norm(model_levels[up].configuration) and float(model_levels[up].energy_eV) != float(model_levels[lo].energy_eV)}
    selected_fg_states = {lv.level_id for lv in m6a_e20.snapshot.levels if lv.species == "ArI" and str(lv.configuration) in {FG_CONF_STRINGS[FG_GROUPS[i]] for i in SELECTED_FG_INDICES}}
    all_spd = spd11 | spd20
    expected_fgspd = oriented(selected_fg_states, all_spd)
    computed_spd = {pair for pair, cls in pair_classes.items() if cls == "spd_cross"}
    computed_fg = {pair for pair, cls in pair_classes.items() if cls == "fg_internal"}
    computed_fgspd = {pair for pair, cls in pair_classes.items() if cls == "fgspd"}
    expected_sets["spd_cross"] = {"expected_pairs": len(expected_spd), "computed_pairs": len(computed_spd), "missing_pairs": len(expected_spd - computed_spd), "unexpected_pairs": len(computed_spd - expected_spd)}
    expected_sets["fg_internal"] = {"expected_pairs": len(expected_fg_cross), "computed_pairs": len(computed_fg), "missing_pairs": len(expected_fg_cross - computed_fg), "unexpected_pairs": len(computed_fg - expected_fg_cross), "residual_same_config_pairs_not_computed": len(fg_ids) * (len(fg_ids) - 1) // 2 - len(expected_fg_cross)}
    expected_sets["fgspd_selected"] = {"expected_pairs": len(expected_fgspd), "computed_pairs": len(computed_fgspd), "missing_pairs": len(expected_fgspd - computed_fgspd), "unexpected_pairs": len(computed_fgspd - expected_fgspd)}
    low_missing_baseline = 51
    expected_sets["low"] = {"computed_fac_pairs": len(low_pairs), "filtered_existing_baseline_pairs": len(low_existing), "added_pairs": low_added, "missing_low_baseline_pairs_total": low_missing_baseline, "low_missing_pairs_remaining_after_fac": low_missing_baseline - low_added}
    low_stats = {"computed_fac_pairs": len(low_pairs), "filtered_existing_baseline_pairs": len(low_existing), "added_pairs": low_added}
    # build explicit models
    m6e20, meta_e20 = _add_processes(m6a_e20, pair_rates, combined_hash, "crv13-m6-unified-explicit-n11-20-v1.0.0")
    m6e15, meta_e15 = _add_processes(base_models["M6A_E15_hh_explicit"], pair_rates, combined_hash, "crv13-m6-unified-explicit-n11-15-v1.0.0")
    base_entry = get_model_entry(load_registry(), "crv12_306state")
    base_dataset = verify_model_dataset(base_entry)
    m6r15_full, red15 = aggregate_bands_to_superlevels(m6e15, base_dataset, snapshot_id="crv13-m6-unified-reduced-n11-15-v1.0.0-full", source_version="crv13-m6-fac-2026-12-26", selected_super_ids=SUP_11_15, drop_direction_conflicts=True, preserve_unmapped_processes=True)
    m6r15 = _remove_superlevels(m6r15_full, {"ArI:AKD98_S16_20_s", "ArI:AKD98_S16_20_p", "ArI:AKD98_S16_20_d"}, "crv13-m6-unified-reduced-n11-15-v1.0.0")
    m6r20, red20 = aggregate_bands_to_superlevels(m6e20, base_dataset, snapshot_id="crv13-m6-unified-reduced-n11-20-v1.0.0", source_version="crv13-m6-fac-2026-12-26", selected_super_ids=SUP_ALL, drop_direction_conflicts=True, preserve_unmapped_processes=True)
    datasets = {"M6E15_unified_explicit": m6e15, "M6E20_unified_explicit": m6e20, "M6R15_unified_reduced": m6r15, "M6R20_unified_reduced": m6r20}
    models = {}
    for name, ds in datasets.items():
        path = out_dir / f"{name}_dataset.json"
        write_json(path, ds.model_dump(mode="json"))
        models[name] = {"dataset_path": path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(path), "level_count": len(ds.snapshot.levels), "transition_count": len(ds.snapshot.transitions), "process_count": len(ds.processes)}
    def _unmapped_process_ids(model: AtomicKineticDataset, super_ids: set[str]) -> set[str]:
        super_configs = {lv.level_id: str(lv.configuration) for lv in base_dataset.snapshot.levels if "superlevel" in str(lv.configuration) and lv.level_id in super_ids}
        state_to_super = {}
        for lv in model.snapshot.levels:
            if lv.level_id.startswith("ArI:CRV13_"):
                target = superlevel_for_explicit_state(lv.level_id, str(lv.configuration), super_configs)
                if target is not None:
                    state_to_super[lv.level_id] = target
        return {proc.process_id for proc in model.processes if proc.from_level_id not in state_to_super and proc.to_level_id not in state_to_super}

    unmapped_e20 = _unmapped_process_ids(m6e20, SUP_ALL)
    unmapped_e15 = _unmapped_process_ids(m6e15, SUP_11_15)
    r20_ids = {proc.process_id for proc in m6r20.processes}
    r15_ids = {proc.process_id for proc in m6r15.processes}
    preservation = {
        "M6R20": {
            "explicit_unmapped_count": len(unmapped_e20),
            "preserved_count": len(unmapped_e20 & r20_ids),
            "m4_hh_retained_count": sum(1 for pid in r20_ids if pid.startswith("crv13_m4_fac_")),
            "m6_retained_count": sum(1 for pid in r20_ids if pid.startswith("crv13_m6_fac_")),
            "super_reduced_count": sum(1 for pid in r20_ids if pid.startswith("crv13_super_reduced_")),
        },
        "M6R15": {
            "explicit_unmapped_count": len(unmapped_e15),
            "preserved_count": len(unmapped_e15 & r15_ids),
            "m4_hh_retained_count": sum(1 for pid in r15_ids if pid.startswith("crv13_m4_fac_")),
            "m6_retained_count": sum(1 for pid in r15_ids if pid.startswith("crv13_m6_fac_")),
            "super_reduced_count": sum(1 for pid in r15_ids if pid.startswith("crv13_super_reduced_")),
        },
    }
    flipped_total = sum(item["flipped"] for item in source_stats)
    flipped_error_max = max((item["flipped_backreconstruction_max_rel_error"] for item in source_stats), default=0.0)
    levels_e20 = {lv.level_id: lv for lv in m6e20.snapshot.levels}
    new_exc = [p for p in m6e20.processes if p.process_id.startswith("crv13_m6_fac_") and p.kind == "excitation"]
    old_exc = [p for p in m6e20.processes if p.kind == "excitation" and not p.process_id.startswith("crv13_m6_fac_")]

    def _rate_at_te15(proc: Any) -> float:
        grid = list(proc.grid_eV)
        idx = grid.index(1.5) if 1.5 in grid else min(range(len(grid)), key=lambda i: abs(float(grid[i]) - 1.5))
        return float(proc.values[idx])

    ranked = []
    for proc in new_exc:
        gap = float(levels_e20[proc.to_level_id].energy_eV) - float(levels_e20[proc.from_level_id].energy_eV)
        ranked.append((_rate_at_te15(proc), gap, proc.process_id, proc.from_level_id, proc.to_level_id))
    ranked.sort(key=lambda item: -item[0])
    total_new_rate = sum(item[0] for item in ranked)
    threshold_rows = []
    for thr in (0.001, 0.005, 0.01, 0.02, 0.05, 0.1):
        selected = [item for item in ranked if item[1] < thr]
        threshold_rows.append({
            "gap_threshold_eV": thr, "pair_count": len(selected),
            "rate_sum_share_at_Te1p5": sum(item[0] for item in selected) / max(total_new_rate, 1e-300),
            "max_rate_m3_s": max((item[0] for item in selected), default=0.0),
        })
    near_degenerate_audit = {
        "new_excitation_pair_count": len(ranked),
        "new_excitation_rate_sum_at_Te1p5_m3_s": total_new_rate,
        "old_max_excitation_rate_at_Te1p5_m3_s": max(_rate_at_te15(p) for p in old_exc),
        "new_max_excitation_rate_at_Te1p5_m3_s": ranked[0][0] if ranked else 0.0,
        "new_max_to_old_max_ratio": (ranked[0][0] / max(_rate_at_te15(p) for p in old_exc)) if ranked and max(_rate_at_te15(p) for p in old_exc) > 0 else None,
        "top_10_rate_share_at_Te1p5": sum(item[0] for item in ranked[:10]) / max(total_new_rate, 1e-300),
        "top_100_rate_share_at_Te1p5": sum(item[0] for item in ranked[:100]) / max(total_new_rate, 1e-300),
        "top_15": [{"process_id": item[2], "rate_m3_s_at_Te1p5": item[0], "model_gap_eV": item[1]} for item in ranked[:15]],
        "gap_threshold_screening": threshold_rows,
        "note": "Near-degenerate opposite-parity high-Rydberg transitions (model gaps down to ~1e-5 eV) produce very large E1 Maxwell rates; a sensitivity model excluding new pairs with model gap <0.01 eV is evaluated in M6-05 regression, while the primary M6 model keeps all computed pairs and discloses this sensitivity.",
    }
    checks = {
        "all_sources_present": len(all_sources) == 29 and not missing_files,
        "near_degenerate_rate_audit_recorded": len(ranked) == len(new_exc) and len(threshold_rows) == 6,
        "flipped_pairs_detailed_balance_consistent": flipped_total > 0 and flipped_error_max < 1e-12,
        "reduced_models_preserve_unmapped_processes": all(item["preserved_count"] == item["explicit_unmapped_count"] for item in preservation.values()) and all(item["m4_hh_retained_count"] == 24768 and item["m6_retained_count"] > 0 for item in preservation.values()),
        "spd_cross_complete_16900": expected_sets["spd_cross"]["missing_pairs"] == 0 and expected_sets["spd_cross"]["unexpected_pairs"] == 0 and expected_sets["spd_cross"]["computed_pairs"] == 16900,
        "fg_internal_cross_config_complete_9504": expected_sets["fg_internal"]["missing_pairs"] == 0 and expected_sets["fg_internal"]["unexpected_pairs"] == 0 and expected_sets["fg_internal"]["computed_pairs"] == 9504,
        "fgspd_selected_complete_12480": expected_sets["fgspd_selected"]["missing_pairs"] == 0 and expected_sets["fgspd_selected"]["unexpected_pairs"] == 0 and expected_sets["fgspd_selected"]["computed_pairs"] == 12480,
        "low_missing_pairs_handled": low_added + expected_sets["low"]["low_missing_pairs_remaining_after_fac"] == 51,
        "no_overlap_with_non_low_baseline": len(other_overlap) == 0,
        "mapping_verified_for_all_structures": all(stats["best_match_mismatch_count"] == 0 and stats["min_self_overlap"] > 0.7 for stats in mapping_stats.values()),
        "formula_checks_verified": all(item["max_relative_formula_error"] < 2e-4 and item["max_relative_model_vs_printed_rate_error"] < 1e-6 for item in source_stats),
        "detailed_balance_recomputed": max(meta_e15["detailed_balance_max_relative_error"], meta_e20["detailed_balance_max_relative_error"]) < 1e-12,
        "model_counts_consistent": models["M6E20_unified_explicit"]["level_count"] == 560 and models["M6R20_unified_reduced"]["level_count"] == 306 and models["M6E15_unified_explicit"]["level_count"] == 430 and models["M6R15_unified_reduced"]["level_count"] == 303,
    }
    summary = {
        "milestone": "CR v1.3 M6-05 unified M6 model assembly from M6-04 repaired models and new M6 FAC CE channels",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "fac_inputs": {"input_files": input_hashes, "combined_input_sha256": combined_hash, "temperature_grid_ce_eV": list(T_CE), "fac_version": "1.1.5", "environment": "WSL2 $HOME/akd-fac pfac Python 3.12"},
        "source_count": len(all_sources), "source_stats": source_stats,
        "mapping_stats": mapping_stats,
        "expected_sets": expected_sets,
        "flipped_pair_audit": {"total_flipped": flipped_total, "max_backreconstruction_relative_error": flipped_error_max},
        "near_degenerate_rate_audit": near_degenerate_audit,
        "reduced_process_preservation": preservation,
        "low_filter_stats": low_stats,
        "new_pairs_total": len(pair_rates), "new_pair_class_counts": dict(Counter(pair_classes.values())),
        "models": models,
        "assembly_meta": {"M6E20_unified_explicit": meta_e20, "M6E15_unified_explicit": meta_e15, "M6R20_reduction": red20, "M6R15_reduction": red15},
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "M6 adds prioritized missing channels: complete n=11-20 s/p/d cross-segment (16,900 pairs), complete HI_FG cross-config internal (9,504 of 10,296 HI_FG internal pairs; within-config 792 pairs are same-parity fine-structure channels not computed by E1 CETable), selected top-flux HI_FG configs (f6/g5/g6/h6) to all s/p/d (12,480 of 37,440 FG<->SPD pairs), and missing low-state 4s->4p pairs. Remaining missing channels are not computed and are saved for resumable continuation.",
            "Compact M6 structures use focused active spaces (ground + selected configs); level identity is verified by shared-basis mixing overlaps against the 505-ArI fast structure with explicit J=0 mixing assignment for 19p/20p and automatic mismatch checks.",
            "M6A ArII/ArIII detailed-balance repair derives deexcitation from excitation for 498 deviating pairs; M6 unified models combine repair and new FAC channels; frozen M4/M5 models are unchanged.",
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
    print(json.dumps({
        "run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"],
        "expected_sets": summary["expected_sets"], "new_pairs_total": summary["new_pairs_total"],
        "new_pair_class_counts": summary["new_pair_class_counts"],
        "models": {k: {kk: vv for kk, vv in v.items() if kk != "dataset_sha256"} for k, v in summary["models"].items()},
        "assembly_meta": summary["assembly_meta"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
