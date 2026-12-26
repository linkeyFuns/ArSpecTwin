# ruff: noqa: E501
"""CR v1.3 M7-02/05 unified M7 assembly: add prioritized remaining FAC CE channels to M7 base models.

Starts from M7-01 corrected/sliced models (M7E20_fliprepaired, M7E15_fromM7E20), adds:
- remaining 8 HI_FG configs (f7,f8,f9,g7,g8,g9,h7,i7) <-> all s/p/d (16 chunks, 24,960 pairs);
- s/p/d intra-band collisions: cross-n chunks (8 chunks) + within-n group pairs (10 chunks) for n=11-15 and 16-20;
- low-state remaining pairs: 4p same-config and 4s -> selected FG configs (filtered to baseline-missing pairs);
- optional HI_FG same-config pairs if available.
Builds M7E15/M7E20 explicit, M7R15/M7R20 reduced (preserve unmapped + drop direction conflicts), and a
C10 slice directly from M7E20 for exact common-data comparison.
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
from scripts.run_crv13_m6_unified_assembly import (
    FAST_BASIS,
    TE_GRID,
    _curve,
    _fast_mapping,
    _model_groups,
    _norm,
    _structure_mapping,
    _two_j,
)
from scripts.run_crv13_m7_model_control import _slice_model

TRACKED = ROOT / "docs/CRV13_M7_UNIFIED_ASSEMBLY_SUMMARY.json"
M7_CONTROL = ROOT / "docs/CRV13_M7_MODEL_CONTROL_SUMMARY.json"
M7_FGSPD = ROOT / "outputs/akd01-akd07/runs/crv13_m7_fgspd"
M7_SPDI = ROOT / "outputs/akd01-akd07/runs/crv13_m7_spd_internal"
M7_LOW = ROOT / "outputs/akd01-akd07/runs/crv13_m7_low"
M7_FGS = ROOT / "outputs/akd01-akd07/runs/crv13_m7_fg_same"
NEW_SOURCE_ID = "crv13-m7-fac-ce"
T_CE = (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5)
HARTREE_EV = 27.211386245988
FG_GROUPS = ["f6", "f7", "f8", "f9", "g5", "g6", "g7", "g8", "g9", "h6", "h7", "i7"]
FG_CONF_STRINGS = {
    "f6": "3p5.6f1", "f7": "3p5.7f1", "f8": "3p5.8f1", "f9": "3p5.9f1", "g5": "3p5.5g1",
    "g6": "3p5.6g1", "g7": "3p5.7g1", "g8": "3p5.8g1", "g9": "3p5.9g1", "h6": "3p5.6h1",
    "h7": "3p5.7h1", "i7": "3p5.7i1",
}
REMAINING_FG_INDICES = (1, 2, 3, 6, 7, 8, 10, 11)
SUP_11_15 = {"ArI:AKD98_S11_15_s", "ArI:AKD98_S11_15_p", "ArI:AKD98_S11_15_d"}
SUP_ALL = SUP_11_15 | {"ArI:AKD98_S16_20_s", "ArI:AKD98_S16_20_p", "ArI:AKD98_S16_20_d"}


def _read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _sources() -> list[dict[str, Any]]:
    sources: list[dict[str, Any]] = []
    for idx in REMAINING_FG_INDICES:
        for grp in (0, 1):
            d = M7_FGSPD / f"fg{idx}_{grp}"
            sources.append({"class": "fgspd_remaining", "part": f"fgspd_{idx}_{grp}", "lev": d / f"m6fgspd{idx}_{grp}.lev", "basis": d / f"m6fgspd{idx}_{grp}.basis", "cer": d / f"m6fgspd{idx}_{grp}_ce.cer"})
    for _band, n_list in ((0, (11, 12, 13, 14, 15)), (1, (16, 17, 18, 19, 20))):
        for i, n_lo in enumerate(n_list):
            for n_hi in n_list[i + 1:]:
                d = M7_SPDI / f"pair{n_lo}_{n_hi}"
                sources.append({"class": "spd_internal_cross", "part": f"spd_pair_{n_lo}_{n_hi}", "lev": d / f"m7spdpair{n_lo}_{n_hi}.lev", "basis": d / f"m7spdpair{n_lo}_{n_hi}.basis", "cer": d / f"m7spdpair{n_lo}_{n_hi}_ce.cer"})
    for n in range(11, 21):
        d = M7_SPDI / f"within{n}"
        sources.append({"class": "spd_internal_within", "part": f"spd_within_{n}", "lev": d / f"m7spdw{n}.lev", "basis": d / f"m7spdw{n}.basis", "cer": d / f"m7spdw{n}_ce.cer"})
    sources.append({"class": "low_pp", "part": "low_pp", "lev": M7_LOW / "pp" / "m7lowpp.lev", "basis": M7_LOW / "pp" / "m7lowpp.basis", "cer": M7_LOW / "pp" / "m7lowpp_ce.cer"})
    sources.append({"class": "low_fg", "part": "low_fg", "lev": M7_LOW / "fg" / "m7lowfg.lev", "basis": M7_LOW / "fg" / "m7lowfg.basis", "cer": M7_LOW / "fg" / "m7lowfg_ce.cer"})
    for idx in range(12):
        d = M7_FGS / f"fg{idx}"
        lev = d / f"m7fgs{idx}.lev"
        basis = d / f"m7fgs{idx}.basis"
        cer = d / f"m7fgs{idx}_ce.cer"
        if lev.is_file() and basis.is_file() and cer.is_file() and cer.stat().st_size > 0:
            sources.append({"class": "fg_same_config", "index": idx, "part": f"fgs_{idx}", "lev": lev, "basis": basis, "cer": cer})
    return sources


def _add_m7_processes(base: AtomicKineticDataset, pair_rates: dict[tuple[str, str], np.ndarray], source_hash: str, snapshot_id: str) -> tuple[AtomicKineticDataset, dict[str, Any]]:
    levels = {lv.level_id: lv for lv in base.snapshot.levels}
    applicability = KineticApplicability(
        temperature_min_eV=float(TE_GRID[0]), temperature_max_eV=float(TE_GRID[-1]),
        electron_distribution="Maxwellian",
        note="CR v1.3 M7 targeted remaining FAC CE research candidate (FGSPD remaining, SPD internal, low gaps, FG same-config); theoretical only",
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
            pid = f"crv13_m7_fac_{kind}:{frm}->{to}"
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
        source_id=NEW_SOURCE_ID, source_version="crv13-m7-fac-2026-12-26", access_date=date(2026, 12, 26),
        source_hash=f"sha256:{source_hash}", license_status=LicenseStatus.UNKNOWN,
    )
    payload["snapshot"]["sources"] = [s for s in payload["snapshot"]["sources"] if s["source_id"] != NEW_SOURCE_ID] + [source.model_dump(mode="json")]
    dataset = AtomicKineticDataset.model_validate(payload)
    return dataset, {"pairs_added": pairs_added, "processes_added": len(added), "skipped_missing_state_pairs": skipped_missing_state, "detailed_balance_max_relative_error": db_max_rel}


def _extract_pairs_variant(src: dict[str, Any], mapping: dict[int, str], model_levels: dict[str, Any]) -> tuple[dict[tuple[str, str], np.ndarray], dict[str, Any]]:
    """Like _extract_source_pairs but supports same-config/same-index blocks without duplicate-pair loss."""
    blocks = parse_fac_rate_table(src["cer"])
    pairs: dict[tuple[str, str], np.ndarray] = {}
    skipped: Counter[str] = Counter()
    flipped = 0
    flipped_back_error = 0.0
    duplicates = 0
    formula_samples = 0
    formula_errors: list[float] = []
    printed_errors: list[float] = []
    for block in blocks:
        lo_idx, up_idx = int(block["lower_index"]), int(block["upper_index"])
        lo_sid, up_sid = mapping.get(lo_idx), mapping.get(up_idx)
        if lo_sid is None or up_sid is None or lo_sid == up_sid:
            skipped["unmapped_or_same_block"] += 1
            continue
        values = _curve(block["rows"])
        if not np.any(values > 0):
            skipped["zero_rate"] += 1
            continue
        if formula_samples < 5:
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
        gap = float(model_levels[up_sid].energy_eV) - float(model_levels[lo_sid].energy_eV)
        if gap > 0:
            pair = (lo_sid, up_sid)
            k_exc = values
        elif gap < 0:
            high_sid, low_sid = lo_sid, up_sid
            gap_pos = -gap
            g_low, g_high = int(model_levels[low_sid].degeneracy), int(model_levels[high_sid].degeneracy)
            k_exc = (g_high / g_low) * np.exp(-gap_pos / np.asarray(TE_GRID, dtype=np.float64)) * values
            back = (g_low / g_high) * np.exp(gap_pos / np.asarray(TE_GRID, dtype=np.float64)) * k_exc
            mask = values > 0
            if np.any(mask):
                flipped_back_error = max(flipped_back_error, float(np.max(np.abs(back[mask] - values[mask]) / values[mask])))
            pair = (low_sid, high_sid)
            flipped += 1
        else:
            skipped["same_level"] += 1
            continue
        if pair in pairs:
            duplicates += 1
            continue
        pairs[pair] = np.asarray(k_exc, dtype=np.float64)
    stats = {
        "class": src["class"], "part": src["part"], "lev": Path(src["lev"]).relative_to(ROOT).as_posix(), "cer": Path(src["cer"]).relative_to(ROOT).as_posix(),
        "blocks": len(blocks), "pairs": len(pairs), "flipped": flipped, "duplicates": duplicates,
        "flipped_backreconstruction_max_rel_error": flipped_back_error,
        "skipped": dict(skipped),
        "formula_samples": formula_samples,
        "max_relative_formula_error": max(formula_errors, default=0.0),
        "max_relative_model_vs_printed_rate_error": max(printed_errors, default=0.0),
    }
    return pairs, stats


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m7_unified_assembly", run_id)
    control = _read(M7_CONTROL)
    base_e20 = AtomicKineticDataset.model_validate_json((ROOT / control["models"]["M7E20_fliprepaired"]["dataset_path"]).read_text(encoding="utf-8"))
    base_e15 = AtomicKineticDataset.model_validate_json((ROOT / control["models"]["M7E15_fromM7E20"]["dataset_path"]).read_text(encoding="utf-8"))
    model_levels = {lv.level_id: lv for lv in base_e20.snapshot.levels}
    groups = _model_groups(base_e20)
    fast_map = _fast_mapping(base_e20, groups)
    _fast_labels, fast_eigen = parse_basis(FAST_BASIS)
    j0_targets = {lv.level_id for lv in base_e20.snapshot.levels if lv.species == "ArI" and _norm(lv.configuration) in ("3p519p1", "3p520p1") and _two_j(lv) == 0}
    j0_fast = [idx for idx, sid in fast_map.items() if sid in j0_targets]
    j0_fast_by_key: dict[str, list[int]] = {"3p519p1": [], "3p520p1": []}
    for idx in j0_fast:
        sid = fast_map.get(idx)
        if sid in model_levels:
            key = _norm(model_levels[sid].configuration)
            if key in j0_fast_by_key:
                j0_fast_by_key[key].append(idx)
    all_sources = _sources()
    missing_files = [str(src["cer"]) for src in all_sources if not (src["lev"].is_file() and src["basis"].is_file() and src["cer"].is_file() and src["cer"].stat().st_size > 0)]
    if missing_files:
        raise FileNotFoundError(f"M7 FAC sources missing/incomplete: {missing_files}")
    input_hashes = []
    hash_map: dict[str, str] = {}
    for src in all_sources:
        for path in (src["lev"], src["cer"]):
            rel = path.relative_to(ROOT).as_posix()
            if rel not in hash_map:
                hash_map[rel] = sha256_file(path)
                input_hashes.append({"path": rel, "sha256": hash_map[rel]})
    combined_hash = hashlib.sha256("".join(item["sha256"] for item in input_hashes).encode("utf-8")).hexdigest()
    mapping_cache: dict[str, dict[int, str]] = {}
    mapping_stats = {}
    source_stats = []
    pair_rates: dict[tuple[str, str], np.ndarray] = {}
    pair_class: dict[tuple[str, str], str] = {}
    for src in all_sources:
        lev_key = str(src["lev"])
        if lev_key not in mapping_cache:
            present_keys = {_norm(str(lv["configuration"])) for lv in parse_fac_levels(src["lev"])}
            source_j0_fast = [idx for key in ("3p519p1", "3p520p1") if key in present_keys for idx in j0_fast_by_key[key]]
            mapping, stats = _structure_mapping(src["lev"], src["basis"], groups, fast_map, fast_eigen, source_j0_fast, auto_swap=True)
            mapping_cache[lev_key] = mapping
            mapping_stats[src["part"]] = stats
        pairs, stats = _extract_pairs_variant(src, mapping_cache[lev_key], model_levels)
        source_stats.append(stats)
        for pair, curve in pairs.items():
            if pair in pair_rates:
                raise ValueError(f"duplicate pair across M7 sources: {pair} class {pair_class.get(pair)} vs {src['class']}")
            pair_rates[pair] = curve
            pair_class[pair] = src["class"]
    baseline_exc = {(p.from_level_id, p.to_level_id) for p in base_e20.processes if p.kind == "excitation"}
    # low sources: only add pairs missing from baseline
    low_classes = {"low_pp", "low_fg"}
    low_all = {pair: curve for pair, curve in pair_rates.items() if pair_class[pair] in low_classes}
    low_existing = sorted(pair for pair in low_all if pair in baseline_exc)
    low_added = {pair: curve for pair, curve in low_all.items() if pair not in baseline_exc}
    low_source_pairs = {cls: sorted(pair for pair in low_all if pair_class[pair] == cls) for cls in low_classes}
    low_source_existing = {cls: sum(1 for pair in pairs if pair in baseline_exc) for cls, pairs in low_source_pairs.items()}
    low_source_added = {cls: sum(1 for pair in pairs if pair not in baseline_exc) for cls, pairs in low_source_pairs.items()}
    low_ids = {lv.level_id for lv in base_e20.snapshot.levels if lv.species == "ArI" and lv.level_id.startswith("ArI:T") and int(lv.level_id[-2:]) <= 15}
    low_fg_ids = {lv.level_id for lv in base_e20.snapshot.levels if lv.species == "ArI" and str(lv.configuration) in set(FG_CONF_STRINGS.values())}

    def _orient_all(left: set[str], right: set[str]) -> set[tuple[str, str]]:
        pairs = set()
        for a in left:
            for b in right:
                if a == b or float(model_levels[a].energy_eV) == float(model_levels[b].energy_eV):
                    continue
                pairs.add((a, b) if float(model_levels[b].energy_eV) > float(model_levels[a].energy_eV) else (b, a))
        return pairs

    missing_low_low = {p for p in _orient_all(low_ids, low_ids) if p not in baseline_exc}
    missing_low_fg = {p for p in _orient_all(low_ids, low_fg_ids) if p not in baseline_exc}
    missing_low_total = missing_low_low | missing_low_fg
    added_low_set = set(low_added)
    residual_low_low = sorted(missing_low_low - added_low_set)
    residual_low_fg = sorted(missing_low_fg - added_low_set)
    unexpected_low_added = sorted(added_low_set - missing_low_total)
    if unexpected_low_added:
        raise ValueError(f"low source added pairs not in baseline missing low set: {len(unexpected_low_added)}")
    low_residual_breakdown = {
        "baseline_missing_low_low_pairs": len(missing_low_low),
        "baseline_missing_low_fg_pairs": len(missing_low_fg),
        "added_low_low_pairs": sum(1 for pair in added_low_set if pair in missing_low_low),
        "added_low_fg_pairs": sum(1 for pair in added_low_set if pair in missing_low_fg),
        "residual_low_low_pairs": len(residual_low_low),
        "residual_low_fg_pairs": len(residual_low_fg),
        "residual_low_fg_note": "FAC low_fg CETable produced positive blocks only for pairs already present in baseline; the baseline-missing 4s(J=0)->FG pairs have no positive FAC blocks (selection/zero recorded, not fabricated)",
    }
    for pair in low_all:
        pair_rates.pop(pair, None)
        pair_class.pop(pair, None)
    for pair, curve in low_added.items():
        pair_rates[pair] = curve
        pair_class[pair] = "low_missing"
    overlap_other = sorted(pair for pair in pair_rates if pair in baseline_exc)
    if overlap_other:
        raise ValueError(f"new non-low M7 pairs already exist in baseline: {len(overlap_other)} e.g. {overlap_other[:3]}")
    # expected coverage sets
    def oriented(left: set[str], right: set[str]) -> set[tuple[str, str]]:
        return {(a, b) if float(model_levels[b].energy_eV) > float(model_levels[a].energy_eV) else (b, a) for a in left for b in right if a != b and float(model_levels[b].energy_eV) != float(model_levels[a].energy_eV)}
    fg_all_states = {lv.level_id for lv in base_e20.snapshot.levels if lv.species == "ArI" and str(lv.configuration) in set(FG_CONF_STRINGS.values())}
    spd11_configs = {f"3p5{n}{ang}1" for n in range(11, 16) for ang in ("s", "p", "d")}
    spd20_configs = {f"3p5{n}{ang}1" for n in range(16, 21) for ang in ("s", "p", "d")}
    spd11 = {lv.level_id for lv in base_e20.snapshot.levels if lv.species == "ArI" and _norm(lv.configuration) in spd11_configs}
    spd20 = {lv.level_id for lv in base_e20.snapshot.levels if lv.species == "ArI" and _norm(lv.configuration) in spd20_configs}
    all_spd = spd11 | spd20
    selected_remaining_fg = {lv.level_id for lv in base_e20.snapshot.levels if lv.species == "ArI" and str(lv.configuration) in {FG_CONF_STRINGS[FG_GROUPS[i]] for i in REMAINING_FG_INDICES}}
    expected_fgspd = oriented(selected_remaining_fg, all_spd)
    band_states = {0: spd11, 1: spd20}
    expected_spdi_cross = set()
    expected_spdi_within = set()
    for band in (0, 1):
        states = band_states[band]
        by_n: dict[int, set[str]] = defaultdict(set)
        for sid in states:
            conf = _norm(model_levels[sid].configuration)
            match = re.fullmatch(r"3p5(\d+)([spd])1", conf)
            if match:
                by_n[int(match.group(1))].add(sid)
        ns = sorted(by_n)
        for i, n in enumerate(ns):
            expected_spdi_within |= oriented(by_n[n], by_n[n])
            for later in ns[i + 1:]:
                expected_spdi_cross |= oriented(by_n[n], by_n[later])
    computed_by_class: dict[str, set[tuple[str, str]]] = defaultdict(set)
    for pair, cls in pair_class.items():
        computed_by_class[cls].add(pair)
    j0_model_states = {lv.level_id for lv in base_e20.snapshot.levels if lv.species == "ArI" and _norm(lv.configuration) in ("3p519p1", "3p520p1") and _two_j(lv) == 0}
    cross_missing = expected_spdi_cross - computed_by_class["spd_internal_cross"]
    cross_unexpected = computed_by_class["spd_internal_cross"] - expected_spdi_cross
    within_missing = expected_spdi_within - computed_by_class["spd_internal_within"]
    within_unexpected = computed_by_class["spd_internal_within"] - expected_spdi_within
    cross_relabel_ok = all(a in j0_model_states or b in j0_model_states for a, b in (cross_missing | cross_unexpected))
    within_relabel_ok = all(a in j0_model_states or b in j0_model_states for a, b in (within_missing | within_unexpected))
    expected_sets = {
        "fgspd_remaining": {"expected_pairs": len(expected_fgspd), "computed_pairs": len(computed_by_class["fgspd_remaining"]), "missing_pairs": len(expected_fgspd - computed_by_class["fgspd_remaining"]), "unexpected_pairs": len(computed_by_class["fgspd_remaining"] - expected_fgspd)},
        "spd_internal_cross": {"expected_pairs": len(expected_spdi_cross), "computed_pairs": len(computed_by_class["spd_internal_cross"]), "missing_pairs": len(cross_missing), "unexpected_pairs": len(cross_unexpected), "missing_unexpected_all_involve_fast_j0_assigned_states": cross_relabel_ok, "fast_j0_assigned_model_states": sorted(j0_model_states), "relabel_note": "J=0 basis-mixing states in 19p/20p compact structures are assigned by best shared-basis overlap to the fast reference; pairs involving these four model J=0 states may be relabeled across 19p/20p configs without changing pair count completeness."},
        "spd_internal_within": {"expected_pairs": len(expected_spdi_within), "computed_pairs": len(computed_by_class["spd_internal_within"]), "missing_pairs": len(within_missing), "unexpected_pairs": len(within_unexpected), "missing_unexpected_all_involve_fast_j0_assigned_states": within_relabel_ok, "fast_j0_assigned_model_states": sorted(j0_model_states)},
        "low_gap": {"fac_positive_pairs_total": len(low_all), "filtered_existing_baseline_pairs": len(low_existing), "added_pairs": len(low_added), "missing_low_total_from_baseline": len(missing_low_total), "remaining_after_m7": len(missing_low_total) - len(low_added), "source_pairs": {cls: len(pairs) for cls, pairs in low_source_pairs.items()}, "source_existing_baseline_pairs": low_source_existing, "source_added_pairs": low_source_added, "residual_breakdown": low_residual_breakdown},
    }
    if "fg_same_config" in computed_by_class or any(item["class"] == "fg_same_config" for item in source_stats):
        expected_fg_same = set()
        by_cfg: dict[str, set[str]] = defaultdict(set)
        for sid in fg_all_states:
            by_cfg[str(model_levels[sid].configuration)].add(sid)
        for cfg_states in by_cfg.values():
            expected_fg_same |= oriented(cfg_states, cfg_states)
        expected_sets["fg_same_config"] = {"expected_pairs": len(expected_fg_same), "computed_pairs": len(computed_by_class["fg_same_config"]), "missing_pairs": len(expected_fg_same - computed_by_class["fg_same_config"]), "unexpected_pairs": len(computed_by_class["fg_same_config"] - expected_fg_same)}
    # build explicit models
    m7e20, meta_e20 = _add_m7_processes(base_e20, pair_rates, combined_hash, "crv13-m7-unified-explicit-n11-20-v1.0.0")
    m7e15, meta_e15 = _add_m7_processes(base_e15, pair_rates, combined_hash, "crv13-m7-unified-explicit-n11-15-v1.0.0")
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    base_dataset = verify_model_dataset(base_entry)
    m7r15_full, red15 = aggregate_bands_to_superlevels(m7e15, base_dataset, snapshot_id="crv13-m7-unified-reduced-n11-15-v1.0.0-full", source_version="crv13-m7-fac-2026-12-26", selected_super_ids=SUP_11_15, drop_direction_conflicts=True, preserve_unmapped_processes=True)
    m7r15 = _remove_superlevels(m7r15_full, {"ArI:AKD98_S16_20_s", "ArI:AKD98_S16_20_p", "ArI:AKD98_S16_20_d"}, "crv13-m7-unified-reduced-n11-15-v1.0.0")
    m7r20, red20 = aggregate_bands_to_superlevels(m7e20, base_dataset, snapshot_id="crv13-m7-unified-reduced-n11-20-v1.0.0", source_version="crv13-m7-fac-2026-12-26", selected_super_ids=SUP_ALL, drop_direction_conflicts=True, preserve_unmapped_processes=True)
    c10_ids = {lv.level_id for lv in m7e20.snapshot.levels if not lv.level_id.startswith("ArI:CRV13_")}
    m7c10 = _slice_model(m7e20, c10_ids, "crv13-m7-c10-sliced-from-m7e20-v1.0.0")
    datasets = {"M7E15_unified_explicit": m7e15, "M7E20_unified_explicit": m7e20, "M7R15_unified_reduced": m7r15, "M7R20_unified_reduced": m7r20, "M7C10_sliced": m7c10}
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

    unmapped_e20 = _unmapped_process_ids(m7e20, SUP_ALL)
    unmapped_e15 = _unmapped_process_ids(m7e15, SUP_11_15)
    r20_ids = {proc.process_id for proc in m7r20.processes}
    r15_ids = {proc.process_id for proc in m7r15.processes}
    preservation = {
        "M7R20": {
            "explicit_unmapped_count": len(unmapped_e20),
            "preserved_count": len(unmapped_e20 & r20_ids),
            "m4_hh_retained_count": sum(1 for pid in r20_ids if pid.startswith("crv13_m4_fac_")),
            "m6_retained_count": sum(1 for pid in r20_ids if pid.startswith("crv13_m6_fac_")),
            "m7_retained_count": sum(1 for pid in r20_ids if pid.startswith("crv13_m7_fac_")),
            "super_reduced_count": sum(1 for pid in r20_ids if pid.startswith("crv13_super_reduced_")),
        },
        "M7R15": {
            "explicit_unmapped_count": len(unmapped_e15),
            "preserved_count": len(unmapped_e15 & r15_ids),
            "m4_hh_retained_count": sum(1 for pid in r15_ids if pid.startswith("crv13_m4_fac_")),
            "m6_retained_count": sum(1 for pid in r15_ids if pid.startswith("crv13_m6_fac_")),
            "m7_retained_count": sum(1 for pid in r15_ids if pid.startswith("crv13_m7_fac_")),
            "super_reduced_count": sum(1 for pid in r15_ids if pid.startswith("crv13_super_reduced_")),
        },
    }
    flipped_total = sum(item["flipped"] for item in source_stats)
    flipped_error_max = max((item["flipped_backreconstruction_max_rel_error"] for item in source_stats), default=0.0)
    levels_e20 = {lv.level_id: lv for lv in m7e20.snapshot.levels}
    new_exc = [p for p in m7e20.processes if p.process_id.startswith("crv13_m7_fac_") and p.kind == "excitation"]
    old_exc = [p for p in m7e20.processes if p.kind == "excitation" and not p.process_id.startswith("crv13_m7_fac_")]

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
    old_max = max((_rate_at_te15(p) for p in old_exc), default=0.0)
    near_degenerate_audit = {
        "new_excitation_pair_count": len(ranked),
        "new_excitation_rate_sum_at_Te1p5_m3_s": total_new_rate,
        "old_max_excitation_rate_at_Te1p5_m3_s": old_max,
        "new_max_excitation_rate_at_Te1p5_m3_s": ranked[0][0] if ranked else 0.0,
        "new_max_to_old_max_ratio": (ranked[0][0] / old_max) if ranked and old_max > 0 else None,
        "top_10_rate_share_at_Te1p5": sum(item[0] for item in ranked[:10]) / max(total_new_rate, 1e-300),
        "top_100_rate_share_at_Te1p5": sum(item[0] for item in ranked[:100]) / max(total_new_rate, 1e-300),
        "top_15": [{"process_id": item[2], "rate_m3_s_at_Te1p5": item[0], "model_gap_eV": item[1]} for item in ranked[:15]],
        "gap_threshold_screening": threshold_rows,
        "note": "Near-degenerate opposite-parity high-Rydberg transitions can produce very large E1 Maxwell rates; M7-04 high-precision FAC comparison checks selected near-degenerate config pairs on the full n=11-20 s/p/d structure.",
    }
    checks = {
        "all_sources_present": len(all_sources) >= 37 and not missing_files,
        "flipped_pairs_detailed_balance_consistent": flipped_total > 0 and flipped_error_max < 1e-12,
        "reduced_models_preserve_unmapped_processes": all(item["preserved_count"] == item["explicit_unmapped_count"] for item in preservation.values()) and all(item["m4_hh_retained_count"] == 24768 for item in preservation.values()),
        "near_degenerate_rate_audit_recorded": len(ranked) == len(new_exc) and len(threshold_rows) == 6,
        "fgspd_remaining_complete_24960": expected_sets["fgspd_remaining"]["missing_pairs"] == 0 and expected_sets["fgspd_remaining"]["unexpected_pairs"] == 0 and expected_sets["fgspd_remaining"]["computed_pairs"] == 24960,
        "spd_internal_cross_complete_13520": expected_sets["spd_internal_cross"]["computed_pairs"] == 13520 and expected_sets["spd_internal_cross"]["missing_unexpected_all_involve_fast_j0_assigned_states"],
        "spd_internal_within_complete_3250": expected_sets["spd_internal_within"]["computed_pairs"] == 3250 and expected_sets["spd_internal_within"]["missing_unexpected_all_involve_fast_j0_assigned_states"],
        "low_gap_handled": expected_sets["low_gap"]["added_pairs"] + expected_sets["low_gap"]["remaining_after_m7"] == 60,
        "no_overlap_with_baseline_new_channels": len(overlap_other) == 0,
        "mapping_verified_for_all_structures": all(stats["best_match_mismatch_count"] == 0 and stats["min_self_overlap"] > 0.7 for stats in mapping_stats.values()),
        "formula_checks_verified": all(item["max_relative_formula_error"] < 2e-4 and item["max_relative_model_vs_printed_rate_error"] < 1e-6 for item in source_stats),
        "detailed_balance_recomputed": max(meta_e20["detailed_balance_max_relative_error"], meta_e15["detailed_balance_max_relative_error"]) < 1e-12,
        "model_levels_expected": (models["M7E20_unified_explicit"]["level_count"], models["M7E15_unified_explicit"]["level_count"], models["M7R20_unified_reduced"]["level_count"], models["M7R15_unified_reduced"]["level_count"], models["M7C10_sliced"]["level_count"]) == (560, 430, 306, 303, 300),
    }
    if "fg_same_config" in expected_sets:
        checks["fg_same_config_complete_792"] = expected_sets["fg_same_config"]["missing_pairs"] == 0 and expected_sets["fg_same_config"]["unexpected_pairs"] == 0 and expected_sets["fg_same_config"]["computed_pairs"] == 792
    summary = {
        "milestone": "CR v1.3 M7 unified assembly: remaining FGSPD, SPD internal, low gaps and optional FG same-config FAC channels",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "fac_inputs": {"input_files": input_hashes, "combined_input_sha256": combined_hash, "temperature_grid_ce_eV": list(T_CE), "fac_version": "1.1.5", "environment": "WSL2 $HOME/akd-fac pfac Python 3.12"},
        "source_count": len(all_sources), "source_stats": source_stats, "mapping_stats": mapping_stats,
        "expected_sets": expected_sets, "new_pair_class_counts": dict(Counter(pair_class.values())),
        "flipped_pair_audit": {"total_flipped": flipped_total, "max_backreconstruction_relative_error": flipped_error_max},
        "near_degenerate_rate_audit": near_degenerate_audit,
        "reduced_process_preservation": preservation,
        "new_pairs_total": len(pair_rates), "low_filter_stats": {"fac_positive_pairs_total": len(low_all), "filtered_existing_baseline_pairs": len(low_existing), "added_pairs": len(low_added)},
        "models": models,
        "assembly_meta": {"M7E20_unified_explicit": meta_e20, "M7E15_unified_explicit": meta_e15, "M7R20_reduction": red20, "M7R15_reduction": red15},
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "M7 adds remaining HI_FG configs to all s/p/d, s/p/d intra-band cross-n and within-n pairs (as produced by FAC CETable), low-state gap pairs (filtered against baseline), and FG same-config pairs only if the FAC same-config runs produced finite blocks.",
            "Same-parity/within-config and low-state pairs are computed/attempted from FAC rather than assumed E1-forbidden; zero or missing blocks are recorded in expected_sets/source_stats.",
            "M7 base models include the M7-01 repair of the 38 inherited reversed pairs; frozen M4/M5 evidence remains unchanged.",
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
    print(json.dumps({"run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"], "expected_sets": summary["expected_sets"], "new_pairs_total": summary["new_pairs_total"], "new_pair_class_counts": summary["new_pair_class_counts"], "flipped_pair_audit": summary["flipped_pair_audit"], "models": {k: {kk: vv for kk, vv in v.items() if kk != "dataset_sha256"} for k, v in summary["models"].items()}, "assembly_meta": summary["assembly_meta"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
