# ruff: noqa: E501
"""CR v1.3 M2-02 assembly: integrate the complete 11-group low-state FAC CE into the explicit n=11-20 model.

Reads the chunked FAC CE runs (lower = 11 low-state groups, upper = n=11-20 s/p/d) plus the
fast-structure 19p/20p CE run, replaces the 5-group CE subset of CR v1.3 with the complete
11-group CE data, and derives the same-source explicit n<=15 model and statistical-weight
superlevel reduced models.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import time
from collections import Counter, defaultdict
from datetime import date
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
from arspectwin.simulate.cr_superlevel_reduction import aggregate_bands_to_superlevels

TRACKED = ROOT / "docs/CRV13_M2_ASSEMBLY_SUMMARY.json"
ASSEMBLY = ROOT / "docs/CRV13_SPD_ASSEMBLY_SUMMARY.json"
CE_CHUNK_ROOT = ROOT / "outputs/akd01-akd07/runs/crv13_m2_ce_chunks"
MIXING_EVIDENCE = ROOT / "docs/CRV13_M2_19P20P_MIXING_EVIDENCE.json"
NEW_SOURCE_ID = "crv13-m2-fac-ce11"
T_CE = (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5)
TE_GRID = tuple(round(1.0 + 0.25 * i, 2) for i in range(15))
HARTREE_EV = 27.211386245988
LOW_GROUPS = {
    "g": "3p6", "s": "3p54s1", "p": "3p54p1", "d3": "3p53d1", "s5": "3p55s1", "p5": "3p55p1",
    "d4": "3p54d1", "d5": "3p55d1", "d6": "3p56d1", "f4": "3p54f1", "f5": "3p55f1",
}
LOW_GROUP_OF_CONF = {value: key for key, value in LOW_GROUPS.items()}
N_RANGES = [(11, 12), (13, 14), (15, 16), (17, 18), (19, 20)]
SUPER_BANDS = {"11_15": (11, 15), "16_20": (16, 20)}


def _norm(conf: str) -> str:
    return str(conf).replace(".", "").replace(" ", "")


def _state_two_j(level: Any) -> int:
    value = getattr(level, "j_value", None)
    if value is not None and str(value).strip():
        text = str(value).strip()
        try:
            if "/" in text:
                numerator, denominator = text.split("/", 1)
                return int(round(2.0 * float(numerator) / float(denominator)))
            return int(round(2.0 * float(text)))
        except (ValueError, ZeroDivisionError):
            pass
    return int(level.degeneracy) - 1


def _fast_level_key(level: dict[str, Any]) -> tuple[str, int]:
    return _norm(str(level["configuration"])), int(level["two_j"])


def _build_fast_state_maps(
    fast_levels: list[dict[str, Any]],
    model: AtomicKineticDataset,
) -> tuple[dict[int, str], dict[int, str]]:
    """Map fast FAC level indices to model state IDs for low groups and CRV13 new states."""
    levels = list(model.snapshot.levels)
    new_ids = {lv.level_id for lv in levels if lv.level_id.startswith("ArI:CRV13_")}
    low_candidates: dict[tuple[str, int], list[Any]] = defaultdict(list)
    for lv in levels:
        if lv.level_id.startswith("ArI:CRV13_") or "superlevel" in str(lv.configuration):
            continue
        if lv.species != "ArI":
            continue
        conf_norm = _norm(lv.configuration)
        two_j = _state_two_j(lv)
        if conf_norm == "3s23p6":
            low_candidates[("3p6", 0)].append(lv)
        elif conf_norm.startswith("3s23p5") and conf_norm.endswith("4s"):
            low_candidates[("3p54s1", two_j)].append(lv)
        elif conf_norm.startswith("3s23p5") and conf_norm.endswith("4p"):
            low_candidates[("3p54p1", two_j)].append(lv)
        elif re.fullmatch(r"3p5\d+[spdf]1", conf_norm):
            low_candidates[(conf_norm, two_j)].append(lv)
    for key in low_candidates:
        low_candidates[key].sort(key=lambda lv: float(lv.energy_eV))
    new_candidates: dict[tuple[str, int], list[Any]] = defaultdict(list)
    for lv in levels:
        if lv.level_id not in new_ids:
            continue
        new_candidates[(_norm(lv.configuration), _state_two_j(lv))].append(lv)
    for key in new_candidates:
        new_candidates[key].sort(key=lambda lv: float(lv.energy_eV))
    fast_groups: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for lv in fast_levels:
        fast_groups[_fast_level_key(lv)].append(lv)
    low_map: dict[int, str] = {}
    new_map: dict[int, str] = {}
    for key, items in fast_groups.items():
        items = sorted(items, key=lambda lv: float(lv["energy_eV"]))
        conf, _two_j = key
        if conf in LOW_GROUP_OF_CONF:
            candidates = low_candidates.get(key, [])
            if len(candidates) != len(items):
                raise ValueError(f"low-level count mismatch for {key}: fast={len(items)} model={len(candidates)}")
            for item, target in zip(items, candidates, strict=True):
                low_map[int(item["index"])] = target.level_id
        else:
            match = re.fullmatch(r"3p5(\d+)([spd])1", conf)
            if match is None or not 11 <= int(match.group(1)) <= 20:
                continue
            candidates = new_candidates.get(key, [])
            if not candidates:
                continue
            if len(candidates) != len(items):
                raise ValueError(f"new-state count mismatch for {key}: fast={len(items)} model={len(candidates)}")
            for item, target in zip(items, candidates, strict=True):
                new_map[int(item["index"])] = target.level_id
    return low_map, new_map


def _curve_from_rows(rows: list[list[float]]) -> np.ndarray:
    merged: dict[float, float] = defaultdict(float)
    for row in rows:
        if len(row) > 2:
            merged[float(row[0])] += float(row[2]) * 1e-16
    values = np.asarray([max(merged.get(t, 0.0), 0.0) for t in T_CE], dtype=np.float64)
    if not np.any(values > 0):
        return np.zeros(len(TE_GRID), dtype=np.float64)
    return np.asarray(interpolate_rate_curve_loglog(T_CE, values, TE_GRID), dtype=np.float64)


def _detailed_balance(k_exc: np.ndarray, gap_eV: float, g_low: int, g_up: int) -> np.ndarray:
    if gap_eV <= 0 or g_low <= 0 or g_up <= 0:
        raise ValueError("invalid detailed-balance inputs")
    return (g_low / g_up) * np.exp(gap_eV / np.asarray(TE_GRID, dtype=np.float64)) * k_exc


def _collect_chunk_ce(fast_levels: list[dict[str, Any]], model: AtomicKineticDataset) -> tuple[dict[tuple[str, str], np.ndarray], dict[str, Any]]:
    levels = {lv.level_id: lv for lv in model.snapshot.levels}
    new_ids = {sid for sid in levels if sid.startswith("ArI:CRV13_")}
    fast_low_map, fast_new_map = _build_fast_state_maps(fast_levels, model)
    # Chunk structures: same (config, 2J) counts as fast except 19p/20p J=0 in chunk 4 (handled on fast structure).
    pair_rates: dict[tuple[str, str], np.ndarray] = {}
    max_ce_column_formula_rel_error = 0.0
    max_model_vs_printed_ce_rel_error = 0.0
    ce_column_samples = 0
    skipped: Counter[str] = Counter()
    duplicate_blocks = 0
    chunk_stats: list[dict[str, Any]] = []
    mixing_map: dict[int, int] = {}
    if MIXING_EVIDENCE.is_file():
        evidence = json.loads(MIXING_EVIDENCE.read_text(encoding="utf-8"))
        assignment = evidence.get("recommended_mixing_overlap_assignment") or {}
        mixing_map = {int(item["chunk_level_index"]): int(item["fast_level_index"]) for item in assignment.get("mapping", [])}
    for chunk_index, (n_lo, n_hi) in enumerate(N_RANGES):
        chunk_dir = CE_CHUNK_ROOT / f"c{chunk_index}"
        lev_path = chunk_dir / f"m2ce{chunk_index}.lev"
        cer_path = chunk_dir / f"m2ce{chunk_index}.cer"
        if not cer_path.is_file() or cer_path.stat().st_size == 0:
            raise FileNotFoundError(f"M2 CE chunk output missing: {cer_path}")
        chunk_levels = parse_fac_levels(lev_path)
        # Build chunk local index -> low-level model ID using fast low map via (config, 2J, energy rank) as well
        chunk_groups: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
        for lv in chunk_levels:
            chunk_groups[_fast_level_key(lv)].append(lv)
        chunk_to_model: dict[int, str] = {}
        fast_groups: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
        for lv in fast_levels:
            fast_groups[_fast_level_key(lv)].append(lv)
        for key, items in chunk_groups.items():
            items = sorted(items, key=lambda lv: float(lv["energy_eV"]))
            fast_items = sorted(fast_groups.get(key, []), key=lambda lv: float(lv["energy_eV"]))
            if len(fast_items) != len(items):
                continue  # 19p/20p J=0: handled by the chunk-4 mixing-overlap mapping below
            for rank, item in enumerate(items):
                fast_index = int(fast_items[rank]["index"])
                if fast_index in fast_low_map:
                    chunk_to_model[int(item["index"])] = fast_low_map[fast_index]
                elif fast_index in fast_new_map:
                    chunk_to_model[int(item["index"])] = fast_new_map[fast_index]
        # Chunk 4: the four J=0 levels with ambiguous configuration labels are mapped to fast
        # J=0 eigenstates by the globally optimal basis-mixing overlap (never by nearest energy).
        if chunk_index == 4:
            for chunk_level_index, fast_level_index in mixing_map.items():
                if fast_level_index in fast_new_map:
                    chunk_to_model[chunk_level_index] = fast_new_map[fast_level_index]
                elif fast_level_index in fast_low_map:
                    chunk_to_model[chunk_level_index] = fast_low_map[fast_level_index]
        blocks = parse_fac_rate_table(cer_path)
        chunk_pairs = 0
        for block in blocks:
            lo_idx, up_idx = int(block["lower_index"]), int(block["upper_index"])
            lo_sid, up_sid = chunk_to_model.get(lo_idx), chunk_to_model.get(up_idx)
            if lo_sid is None or up_sid is None:
                skipped["unmapped_block"] += 1
                continue
            if up_sid not in new_ids or lo_sid in new_ids:
                skipped["unexpected_endpoint"] += 1
                continue
            if (lo_sid, up_sid) in pair_rates:
                duplicate_blocks += 1
                continue
            gap = float(levels[up_sid].energy_eV) - float(levels[lo_sid].energy_eV)
            if gap <= 0:
                skipped["energy_order"] += 1
                continue
            values = _curve_from_rows(block["rows"])
            if not np.any(values > 0):
                skipped["zero_rate"] += 1
                continue
            if chunk_pairs == 0:
                # Verify FAC CEMaxwell columns (T, effective collision strength, Maxwell rate) on the first
                # mapped block of every chunk and compare the interpolated model curve with the printed rate.
                g_low = int(block["lower_two_j"]) + 1
                threshold = float(block["threshold_eV"])
                formula_errors = []
                printed_errors = []
                for row in block["rows"]:
                    if len(row) >= 3 and float(row[2]) > 0 and float(row[1]) > 0 and float(row[0]) > 0:
                        expected_rate = 217.16 * math.sqrt(HARTREE_EV / (2.0 * float(row[0]))) * math.exp(-threshold / float(row[0])) * float(row[1]) / g_low
                        formula_errors.append(abs(expected_rate - float(row[2])) / float(row[2]))
                        t_index = TE_GRID.index(round(float(row[0]), 2)) if round(float(row[0]), 2) in TE_GRID else None
                        if t_index is not None:
                            printed_errors.append(abs(float(values[t_index]) - float(row[2]) * 1e-16) / (float(row[2]) * 1e-16))
                if formula_errors:
                    max_ce_column_formula_rel_error = max(max_ce_column_formula_rel_error, max(formula_errors))
                    ce_column_samples += 1
                if printed_errors:
                    max_model_vs_printed_ce_rel_error = max(max_model_vs_printed_ce_rel_error, max(printed_errors))
            pair_rates[(lo_sid, up_sid)] = values
            chunk_pairs += 1
        chunk_stats.append({"chunk": chunk_index, "n_range": [n_lo, n_hi], "blocks": len(blocks), "mapped_pairs": chunk_pairs})
    return pair_rates, {
        "chunks": chunk_stats, "skipped": dict(skipped),
        "duplicate_blocks": duplicate_blocks,
        "mixing_overlap_mapping_used_for_chunk4_j0": mixing_map,
        "ce_column_formula_checks": {
            "samples": ce_column_samples,
            "formula": "rate = 217.16*sqrt(Hartree_eV/(2*T_eV))*exp(-threshold/T_eV)*effective_collision_strength/(2J_lower+1); printed rate column units 10^-10 cm^3/s (x1e-16 -> m^3/s)",
            "max_relative_formula_error": max_ce_column_formula_rel_error,
            "max_relative_model_vs_printed_rate_error": max_model_vs_printed_ce_rel_error,
        },
    }


def _old_ce_map(model: AtomicKineticDataset) -> dict[tuple[str, str], np.ndarray]:
    levels = {lv.level_id: lv for lv in model.snapshot.levels}
    out: dict[tuple[str, str], np.ndarray] = {}
    for proc in model.processes:
        if proc.process_id.startswith("crv13_fac_exc:") and proc.from_level_id in levels and proc.to_level_id in levels:
            out[(proc.from_level_id, proc.to_level_id)] = np.asarray(proc.values, dtype=np.float64)
    return out


def _build_m2_model(e20: AtomicKineticDataset, pair_rates: dict[tuple[str, str], np.ndarray], base: AtomicKineticDataset, source_hash: str) -> tuple[AtomicKineticDataset, dict[str, Any]]:
    levels = {lv.level_id: lv for lv in e20.snapshot.levels}
    applicability = KineticApplicability(
        temperature_min_eV=float(TE_GRID[0]), temperature_max_eV=float(TE_GRID[-1]),
        electron_distribution="Maxwellian",
        note="CR v1.3 M2 complete 11-group low-state FAC CE for explicit n=11-20 s/p/d; research only",
    )
    new_processes: list[KineticProcess] = []
    seen: set[str] = set()
    ce_pairs = 0
    for (lo_sid, up_sid), k_exc in sorted(pair_rates.items()):
        gap = float(levels[up_sid].energy_eV) - float(levels[lo_sid].energy_eV)
        if gap <= 0:
            continue
        g_lo, g_up = int(levels[lo_sid].degeneracy), int(levels[up_sid].degeneracy)
        k_deexc = _detailed_balance(k_exc, gap, g_lo, g_up)
        for kind, frm, to, values in (
            ("excitation", lo_sid, up_sid, k_exc),
            ("deexcitation", up_sid, lo_sid, k_deexc),
        ):
            pid = f"crv13_m2_fac_{kind}:{frm}->{to}"
            if pid in seen or not np.any(values > 0):
                continue
            seen.add(pid)
            new_processes.append(KineticProcess(
                process_id=pid, from_level_id=frm, to_level_id=to, kind=kind,
                quantity="maxwellian_rate", unit="m3/s", axis="electron_temperature_eV",
                grid_eV=TE_GRID, values=tuple(float(v) for v in values),
                source_id=NEW_SOURCE_ID,
                applicability=applicability.model_copy(update={"note": applicability.note[:240]}),
            ))
        ce_pairs += 1
    payload = e20.model_dump(mode="json")
    payload["snapshot"]["snapshot_id"] = "crv13-m2-explicit-n11-20-ce11-v1.0.0"
    kept_processes = [p for p in payload["processes"] if not (p["process_id"].startswith("crv13_fac_exc:") or p["process_id"].startswith("crv13_fac_deexc:"))]
    payload["processes"] = kept_processes + [p.model_dump(mode="json") for p in new_processes]
    source = SourceRecord(
        source_id=NEW_SOURCE_ID, source_version="crv13-m2-ce11-fac-2026-12-26",
        access_date=date(2026, 12, 26), source_hash=f"sha256:{source_hash}", license_status=LicenseStatus.UNKNOWN,
    )
    payload["snapshot"]["sources"] = [s for s in payload["snapshot"]["sources"] if s["source_id"] != NEW_SOURCE_ID] + [source.model_dump(mode="json")]
    dataset = AtomicKineticDataset.model_validate(payload)
    low_group_ids: set[str] = set()
    for lv in levels.values():
        if lv.level_id.startswith("ArI:T") and lv.species == "ArI" and int(lv.level_id[-2:]) <= 15:
            low_group_ids.add(lv.level_id)
    for lv in levels.values():
        if lv.species != "ArI" or lv.level_id in low_group_ids or lv.level_id.startswith("ArI:CRV13_") or "superlevel" in str(lv.configuration):
            continue
        if _norm(lv.configuration) in LOW_GROUPS.values():
            low_group_ids.add(lv.level_id)
    expected_pairs = sum(
        1
        for lo_sid in low_group_ids
        for up_sid in levels
        if up_sid.startswith("ArI:CRV13_") and float(levels[up_sid].energy_eV) > float(levels[lo_sid].energy_eV)
    )
    meta = {
        "ce_pairs": ce_pairs, "new_ce_processes": len(new_processes),
        "level_count": len(dataset.snapshot.levels), "transition_count": len(dataset.snapshot.transitions),
        "process_count": len(dataset.processes),
        "expected_low_to_upper_pairs_by_energy_order": expected_pairs,
    }
    return dataset, meta


def _slice_explicit_band(dataset: AtomicKineticDataset, *, max_n: int, snapshot_id: str) -> AtomicKineticDataset:
    """Return the dataset restricted to explicit CRV13 states with n <= max_n plus all non-CRV13 states."""
    keep: set[str] = set()
    for lv in dataset.snapshot.levels:
        if not lv.level_id.startswith("ArI:CRV13_"):
            keep.add(lv.level_id)
            continue
        match = re.fullmatch(r"3p5\.?(\d+)([spd])1", str(lv.configuration).replace(" ", ""))
        if match and int(match.group(1)) <= max_n:
            keep.add(lv.level_id)
    payload = dataset.model_dump(mode="json")
    payload["snapshot"]["snapshot_id"] = snapshot_id
    payload["snapshot"]["levels"] = [lv for lv in payload["snapshot"]["levels"] if lv["level_id"] in keep]
    payload["snapshot"]["transitions"] = [t for t in payload["snapshot"]["transitions"] if t["upper_level_id"] in keep and t["lower_level_id"] in keep]
    payload["processes"] = [p for p in payload["processes"] if p["from_level_id"] in keep and p["to_level_id"] in keep]
    return AtomicKineticDataset.model_validate(payload)


def _remove_superlevels(dataset: AtomicKineticDataset, drop_ids: set[str], snapshot_id: str) -> AtomicKineticDataset:
    payload = dataset.model_dump(mode="json")
    snapshot = payload["snapshot"]
    snapshot["snapshot_id"] = snapshot_id
    kept_levels = [lv for lv in snapshot["levels"] if lv["level_id"] not in drop_ids]
    if len(kept_levels) + len(drop_ids) != len(dataset.snapshot.levels):
        raise ValueError("superlevel removal set does not match dataset levels")
    snapshot["levels"] = kept_levels
    snapshot["transitions"] = [t for t in snapshot["transitions"] if not ({t["upper_level_id"], t["lower_level_id"]} & drop_ids)]
    payload["processes"] = [proc for proc in payload["processes"] if not ({proc["from_level_id"], proc["to_level_id"]} & drop_ids)]
    return AtomicKineticDataset.model_validate(payload)


def _dataset_hash(dataset: AtomicKineticDataset) -> str:
    raw = json.dumps(dataset.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    from scripts.akd_common import new_run_dir, write_json

    run_id, out_dir = new_run_dir("crv13_m2_assembly", run_id)
    assembly = json.loads(ASSEMBLY.read_text(encoding="utf-8"))
    registry = load_registry()
    base = verify_model_dataset(get_model_entry(registry, "crv12_306state"))
    e20 = AtomicKineticDataset.model_validate_json((ROOT / assembly["models"]["E20_explicit_n11_20"]["dataset_path"]).read_text(encoding="utf-8"))
    fac_dir = ROOT / assembly["fac_inputs"]["fac_dir"]
    fast_levels = parse_fac_levels(fac_dir / "spd.lev")
    pair_rates, collection_meta = _collect_chunk_ce(fast_levels, e20)
    old_ce = _old_ce_map(e20)
    common = sorted(set(pair_rates) & set(old_ce))
    ratios = []
    for key in common:
        old_v = old_ce[key]
        new_v = pair_rates[key]
        mask = (old_v > 0) & (new_v > 0)
        if np.any(mask):
            ratios.extend((new_v[mask] / old_v[mask]).tolist())
    ratio_arr = np.asarray(ratios, dtype=np.float64)
    ce_hashes = []
    for i in range(5):
        for fname in (f"m2ce{i}.lev", f"m2ce{i}.cer", f"m2ce{i}.basis"):
            ce_hashes.append(sha256_file(CE_CHUNK_ROOT / f"c{i}" / fname))
    source_hash = hashlib.sha256("".join(ce_hashes).encode("utf-8")).hexdigest()
    m2e20, m2meta = _build_m2_model(e20, pair_rates, base, source_hash)
    # Independent detailed-balance reconstruction check on all new CE excitation/deexcitation pairs of the assembled dataset.
    model_levels = {lv.level_id: lv for lv in m2e20.snapshot.levels}
    excitation: dict[tuple[str, str], np.ndarray] = {}
    deexcitation: dict[tuple[str, str], np.ndarray] = {}
    for proc in m2e20.processes:
        if not proc.process_id.startswith("crv13_m2_fac_"):
            continue
        values = np.asarray(proc.values, dtype=np.float64)
        if proc.kind == "excitation":
            excitation[(proc.from_level_id, proc.to_level_id)] = values
        elif proc.kind == "deexcitation":
            deexcitation[(proc.from_level_id, proc.to_level_id)] = values
    max_db_rel_error = 0.0
    for (lo_sid, up_sid), k_exc in excitation.items():
        reverse = deexcitation.get((up_sid, lo_sid))
        if reverse is None:
            raise ValueError(f"missing paired deexcitation for {lo_sid}->{up_sid}")
        gap = float(model_levels[up_sid].energy_eV) - float(model_levels[lo_sid].energy_eV)
        if gap <= 0:
            raise ValueError(f"non-positive gap for CE pair {lo_sid}->{up_sid}")
        g_lo, g_up = int(model_levels[lo_sid].degeneracy), int(model_levels[up_sid].degeneracy)
        for t_value, t_kelvin in enumerate(TE_GRID):
            expected = (g_lo / g_up) * math.exp(gap / float(t_kelvin)) * k_exc[t_value]
            if reverse[t_value] > 0 and expected > 0:
                max_db_rel_error = max(max_db_rel_error, abs(reverse[t_value] - expected) / expected)
            elif abs(reverse[t_value] - expected) > 1e-300:
                max_db_rel_error = max(max_db_rel_error, 1.0)
    if len(excitation) != m2meta["ce_pairs"] or len(deexcitation) != m2meta["ce_pairs"]:
        raise ValueError("excitation/deexcitation pair count mismatch in M2 dataset")
    m2e15 = _slice_explicit_band(m2e20, max_n=15, snapshot_id="crv13-m2-explicit-n11-15-ce11-v1.0.0")
    sup_11_15 = {"ArI:AKD98_S11_15_s", "ArI:AKD98_S11_15_p", "ArI:AKD98_S11_15_d"}
    sup_all = sup_11_15 | {"ArI:AKD98_S16_20_s", "ArI:AKD98_S16_20_p", "ArI:AKD98_S16_20_d"}
    r20, r20meta = aggregate_bands_to_superlevels(m2e20, base, snapshot_id="crv13-m2-reduced-n11-20-ce11-v1.0.0", source_version="crv13-m2-ce11-2026-12-26", selected_super_ids=sup_all)
    r15_full, r15meta = aggregate_bands_to_superlevels(m2e15, base, snapshot_id="crv13-m2-reduced-n11-15-ce11-v1.0.0-full", source_version="crv13-m2-ce11-2026-12-26", selected_super_ids=sup_11_15)
    # True n<=15 reduced cutoff: the S16_20 superlevels (n>15) are removed as well, matching the M1 controls R15 definition (303 levels).
    r15 = _remove_superlevels(r15_full, {"ArI:AKD98_S16_20_s", "ArI:AKD98_S16_20_p", "ArI:AKD98_S16_20_d"}, "crv13-m2-reduced-n11-15-ce11-v1.0.0")
    datasets = {"M2E20_ce11_explicit": m2e20, "M2E15_ce11_explicit": m2e15, "M2R20_ce11_reduced": r20, "M2R15_ce11_reduced": r15}
    models: dict[str, Any] = {}
    for name, ds in datasets.items():
        path = out_dir / f"{name}_dataset.json"
        write_json(path, ds.model_dump(mode="json"))
        models[name] = {
            "dataset_path": path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(path),
            "canonical_content_sha256": _dataset_hash(ds),
            "level_count": len(ds.snapshot.levels), "transition_count": len(ds.snapshot.transitions),
            "process_count": len(ds.processes),
        }
    lower_groups_covered = Counter()
    levels_all = {lv.level_id: lv for lv in m2e20.snapshot.levels}
    for (lo_sid, _up_sid) in pair_rates:
        conf = _norm(levels_all[lo_sid].configuration)
        if conf == "3s23p6":
            lower_groups_covered["g"] += 1
        elif conf.startswith("3s23p5") and conf.endswith("4s"):
            lower_groups_covered["s"] += 1
        elif conf.startswith("3s23p5") and conf.endswith("4p"):
            lower_groups_covered["p"] += 1
        else:
            lower_groups_covered[LOW_GROUP_OF_CONF.get(conf, conf)] += 1
    checks = {
        "ce_pairs_expected_count": m2meta["ce_pairs"] == m2meta["expected_low_to_upper_pairs_by_energy_order"],
        "all_11_lower_groups_covered": all(lower_groups_covered.get(group, 0) > 0 for group in LOW_GROUPS),
        "no_unmapped_ce_blocks": collection_meta["skipped"].get("unmapped_block", 0) == 0 and all(k in collection_meta["mixing_overlap_mapping_used_for_chunk4_j0"] for k in (108, 124, 138, 147)),
        "no_duplicate_ce_blocks": collection_meta["duplicate_blocks"] == 0,
        "model_counts_expected": models["M2E20_ce11_explicit"]["level_count"] == 560 and models["M2E15_ce11_explicit"]["level_count"] == 430 and models["M2R20_ce11_reduced"]["level_count"] == 306 and models["M2R15_ce11_reduced"]["level_count"] == 303,
        "old_ce_subset_replaced_with_consistent_rates": len(common) > 0 and float(np.median(ratio_arr)) > 0.5 and float(np.median(ratio_arr)) < 2.0,
        "ce_detailed_balance_recomputed": max_db_rel_error < 1e-12,
        "fac_ce_columns_and_units_verified": collection_meta["ce_column_formula_checks"]["samples"] >= 5 and collection_meta["ce_column_formula_checks"]["max_relative_formula_error"] < 2e-4 and collection_meta["ce_column_formula_checks"]["max_relative_model_vs_printed_rate_error"] < 1e-6,
    }
    summary = {
        "milestone": "CR v1.3 M2-02 complete 11-group low-state FAC collisional excitation integrated into explicit n=11-20 and reduced models",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "fac_inputs": {
            "ce_chunk_root": CE_CHUNK_ROOT.relative_to(ROOT).as_posix(),
            "mixing_evidence": MIXING_EVIDENCE.relative_to(ROOT).as_posix() if MIXING_EVIDENCE.is_file() else None,
            "input_file_sha256": ce_hashes, "combined_input_sha256": source_hash,
            "temperature_grid_ce_eV": list(T_CE), "solver_grid_eV": list(TE_GRID),
            "fac_version": "1.1.5", "environment": "WSL2 $HOME/akd-fac pfac Python 3.12",
        },
        "collection": collection_meta,
        "ce_pairs_total": m2meta["ce_pairs"],
        "ce_detailed_balance_max_relative_error": max_db_rel_error,
        "expected_pairs_by_energy_order": m2meta["expected_low_to_upper_pairs_by_energy_order"],
        "lower_group_pair_counts": dict(lower_groups_covered),
        "old_5group_vs_new_11group_common_pair_comparison": {
            "common_pairs": len(common), "rate_ratio_samples": int(ratio_arr.size),
            "ratio_min": float(np.min(ratio_arr)) if ratio_arr.size else None,
            "ratio_median": float(np.median(ratio_arr)) if ratio_arr.size else None,
            "ratio_p05": float(np.percentile(ratio_arr, 5)) if ratio_arr.size else None,
            "ratio_p95": float(np.percentile(ratio_arr, 95)) if ratio_arr.size else None,
            "ratio_max": float(np.max(ratio_arr)) if ratio_arr.size else None,
            "fraction_within_factor_2": float(np.mean((ratio_arr >= 0.5) & (ratio_arr <= 2.0))) if ratio_arr.size else None,
            "note": "Chunk structures differ in configuration mixing from the fast structure; ratios quantify cross-structure rate consistency for the old 5-group overlap.",
        },
        "models": models,
        "reduction_metadata": {"M2R20_ce11_reduced": r20meta, "M2R15_ce11_reduced": r15meta},
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "CE rates are FAC distorted-wave theoretical research candidates; no experimental validation.",
            "High-state-to-high-state collisional excitation (including s/p/d with f_g high states) is not included in this assembly and remains an explicit open boundary (M2-03).",
            "Chunks 0-3 are mapped to the 505-level fast structure by configuration + 2J + energy rank with verified equal level counts; chunk 4 19p/20p J=0 states use the globally optimal basis-mixing overlap assignment documented in docs/CRV13_M2_19P20P_MIXING_EVIDENCE.json (no nearest-energy mapping). A direct 505-level fast-structure 19p/20p CE run exceeded the compute budget and is not used.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    write_json(TRACKED, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    s = run_study(args.run_id)
    print(json.dumps({
        "run_id": s["run_id"], "status": s["status"], "checks": s["checks"],
        "ce_pairs_total": s["ce_pairs_total"], "expected": s["expected_pairs_by_energy_order"],
        "lower_group_pair_counts": s["lower_group_pair_counts"],
        "old_vs_new": s["old_5group_vs_new_11group_common_pair_comparison"],
        "models": {k: {kk: vv for kk, vv in v.items() if kk != "canonical_content_sha256"} for k, v in s["models"].items()},
        "collection": s["collection"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
