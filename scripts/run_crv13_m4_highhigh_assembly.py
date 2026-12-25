# ruff: noqa: E501
"""CR v1.3 M4-02 assembly: integrate targeted HI_BASE<->HI_FG FAC CE into the M2 models.

Reads the four chunk outputs (two directions each; FAC allows only one DB_CE file per session),
maps chunk levels to model states by configuration + 2J + energy rank (counts verified equal to the
fast structure for all four compact structures), builds excitation/deexcitation pairs with detailed
balance, and adds them to the M2 explicit and reduced models.
"""

from __future__ import annotations

import argparse
import hashlib
import json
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
from arspectwin.kinetics.rate_evaluation import interpolate_rate_curve_loglog
from arspectwin.schemas import LicenseStatus, SourceRecord
from arspectwin.simulate.cr_model_registry import ROOT
from scripts.akd_common import new_run_dir, write_json

TRACKED = ROOT / "docs/CRV13_M4_HIGHHIGH_ASSEMBLY_SUMMARY.json"
ASSEMBLY_M2 = ROOT / "docs/CRV13_M2_ASSEMBLY_SUMMARY.json"
CE_ROOT = ROOT / "outputs/akd01-akd07/runs/crv13_m4_ce_chunks"
SPLIT_ROOT = ROOT / "outputs/akd01-akd07/runs/crv13_m4_split_probe"
NEW_SOURCE_ID = "crv13-m4-fac-hh-ce"
T_CE = (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5)
TE_GRID = tuple(round(1.0 + 0.25 * i, 2) for i in range(15))
BASE_CHUNKS = [["d3", "s5"], ["p5", "d4"], ["d5", "d6"], ["f4", "f5"]]
FG_GROUPS = ["f6", "f7", "f8", "f9", "g5", "g6", "g7", "g8", "g9", "h6", "h7", "i7"]
BASE_GROUP_CONF = {
    "d3": "3p53d1", "s5": "3p55s1", "p5": "3p55p1", "d4": "3p54d1", "d5": "3p55d1", "d6": "3p56d1", "f4": "3p54f1", "f5": "3p55f1",
}
FG_GROUP_CONF = {
    "f6": "3p56f1", "f7": "3p57f1", "f8": "3p58f1", "f9": "3p59f1", "g5": "3p55g1", "g6": "3p56g1",
    "g7": "3p57g1", "g8": "3p58g1", "g9": "3p59g1", "h6": "3p56h1", "h7": "3p57h1", "i7": "3p57i1",
}


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _norm(conf: str) -> str:
    return str(conf).replace(".", "").replace(" ", "")


def _two_j(level: Any) -> int:
    j_value = getattr(level, "j_value", None)
    if j_value is not None and str(j_value).strip():
        text = str(j_value).strip()
        try:
            if "/" in text:
                num, den = text.split("/", 1)
                return int(round(2.0 * float(num) / float(den)))
            return int(round(2.0 * float(text)))
        except (ValueError, ZeroDivisionError):
            pass
    return int(level.degeneracy) - 1


def _model_target_groups(dataset: AtomicKineticDataset) -> dict[tuple[str, int], list[Any]]:
    groups: dict[tuple[str, int], list[Any]] = defaultdict(list)
    for lv in dataset.snapshot.levels:
        if lv.species != "ArI" or "superlevel" in str(lv.configuration) or lv.level_id.startswith("ArI:CRV13_"):
            continue
        conf_norm = _norm(lv.configuration)
        if lv.level_id == "ArI:T01" or conf_norm == "3s23p6":
            groups[("3p6", 0)].append(lv)
        elif re.fullmatch(r"3p5\d+[spdfghi]1", conf_norm):
            groups[(conf_norm, _two_j(lv))].append(lv)
    for key in groups:
        groups[key].sort(key=lambda lv: float(lv.energy_eV))
    return groups


def _chunk_mapping(chunk_levels: list[dict[str, Any]], model_groups: dict[tuple[str, int], list[Any]]) -> dict[int, str]:
    chunk_groups: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for lv in chunk_levels:
        chunk_groups[(_norm(lv["configuration"]), int(lv["two_j"]))].append(lv)
    mapping: dict[int, str] = {}
    for key, items in chunk_groups.items():
        items = sorted(items, key=lambda lv: float(lv["energy_eV"]))
        targets = model_groups.get(key, [])
        if len(targets) != len(items):
            raise ValueError(f"chunk/model count mismatch for {key}: chunk={len(items)} model={len(targets)}")
        for item, target in zip(items, targets, strict=True):
            mapping[int(item["index"])] = target.level_id
    return mapping


def _curve(rows: list[list[float]]) -> np.ndarray:
    merged: dict[float, float] = {}
    for row in rows:
        if len(row) > 2:
            temperature = float(row[0])
            merged[temperature] = merged.get(temperature, 0.0) + float(row[2]) * 1e-16
    values = np.array([max(merged.get(t, 0.0), 0.0) for t in T_CE], dtype=np.float64)
    if not np.any(values > 0):
        return np.zeros(len(TE_GRID))
    return np.asarray(interpolate_rate_curve_loglog(T_CE, values, TE_GRID))


def _ce_sources() -> list[dict[str, Any]]:
    """Primary CE sources: one FAC CETable call per chunk/subgroup yields all cross-pair blocks (energy-ordered inside FAC)."""
    sources: list[dict[str, Any]] = [
        {"chunk": 0, "part": "full", "lev": CE_ROOT / "c0" / "m4hh0.lev", "cer": CE_ROOT / "c0" / "m4hh0_bf.cer"},
        {"chunk": 1, "part": "full", "lev": CE_ROOT / "c1" / "m4hh1.lev", "cer": CE_ROOT / "c1" / "m4hh1_bf.cer"},
    ]
    for chunk in (2, 3):
        for group in range(3):
            # chunk 3 group 0 (4f/5f <-> 6f-9f): the bf call returned all-NaN zero-threshold blocks while the
            # reversed-argument call (fb) returned finite positive-threshold rates for the same 1152 pairs.
            suffix = "fb" if (chunk, group) == (3, 0) else "bf"
            sources.append({"chunk": chunk, "part": f"split_group_{group}", "lev": SPLIT_ROOT / f"m4sp{chunk}_{group}.lev", "cer": SPLIT_ROOT / f"m4sp{chunk}_{group}_{suffix}.cer"})
    return sources


def _collect(m2e20: AtomicKineticDataset) -> tuple[dict[tuple[str, str], np.ndarray], dict[str, Any]]:
    levels = {lv.level_id: lv for lv in m2e20.snapshot.levels}
    model_groups = _model_target_groups(m2e20)
    mapping_cache: dict[str, dict[int, str]] = {}
    pair_rates: dict[tuple[str, str], np.ndarray] = {}
    stats = []
    skipped: Counter[str] = Counter()
    duplicates = 0
    flipped = 0
    for src in _ce_sources():
        if not src["lev"].is_file() or not src["cer"].is_file() or src["cer"].stat().st_size == 0:
            raise FileNotFoundError(f"M4 CE source missing/empty: {src}")
        lev_key = str(src["lev"])
        if lev_key not in mapping_cache:
            mapping_cache[lev_key] = _chunk_mapping(parse_fac_levels(src["lev"]), model_groups)
        chunk_to_model = mapping_cache[lev_key]
        pairs = 0
        blocks = parse_fac_rate_table(src["cer"])
        for block in blocks:
            lo_idx, up_idx = int(block["lower_index"]), int(block["upper_index"])
            lo_sid, up_sid = chunk_to_model.get(lo_idx), chunk_to_model.get(up_idx)
            if lo_sid is None or up_sid is None:
                skipped["unmapped"] += 1
                continue
            values = _curve(block["rows"])
            if not np.any(values > 0):
                skipped["zero_rate"] += 1
                continue
            gap_model = float(levels[up_sid].energy_eV) - float(levels[lo_sid].energy_eV)
            if gap_model > 0:
                pair = (lo_sid, up_sid)
                k_exc = values
            else:
                # Compact structure orders this cross pair opposite to the model energies (near-degenerate levels with
                # small orbital-shift crossing). The block is the excitation of compact-lower -> compact-upper, which is
                # the deexcitation direction in model ordering; reconstruct the model excitation by detailed balance.
                high_sid, low_sid = lo_sid, up_sid
                gap_positive = -gap_model
                if gap_positive <= 0:
                    skipped["same_level"] += 1
                    continue
                g_low, g_high = int(levels[low_sid].degeneracy), int(levels[high_sid].degeneracy)
                k_exc = (g_low / g_high) * np.exp(-gap_positive / np.asarray(TE_GRID, dtype=np.float64)) * values
                pair = (low_sid, high_sid)
                flipped += 1
            if pair in pair_rates:
                duplicates += 1
                continue
            pair_rates[pair] = np.asarray(k_exc, dtype=np.float64)
            pairs += 1
        stats.append({"chunk": src["chunk"], "part": src["part"], "lev": src["lev"].name, "cer": src["cer"].name, "blocks": len(blocks), "pairs": pairs})
    return pair_rates, {"sources": stats, "skipped": dict(skipped), "duplicates": duplicates, "source_count": len(stats), "flipped_non_positive_gap_blocks": flipped}


def _add_processes(base_dataset: AtomicKineticDataset, pair_rates: dict[tuple[str, str], np.ndarray], source_hash: str, snapshot_id: str) -> tuple[AtomicKineticDataset, dict[str, Any]]:
    levels = {lv.level_id: lv for lv in base_dataset.snapshot.levels}
    applicability = KineticApplicability(
        temperature_min_eV=float(TE_GRID[0]), temperature_max_eV=float(TE_GRID[-1]),
        electron_distribution="Maxwellian",
        note="CR v1.3 M4 targeted HI_BASE<->HI_FG FAC CE research candidate; theoretical only",
    )
    new_procs: list[KineticProcess] = []
    seen: set[str] = set()
    db_max_rel = 0.0
    pairs = 0
    for (lo_sid, up_sid), k_exc in sorted(pair_rates.items()):
        if lo_sid not in levels or up_sid not in levels:
            continue
        gap = float(levels[up_sid].energy_eV) - float(levels[lo_sid].energy_eV)
        if gap <= 0:
            continue
        g_lo, g_up = int(levels[lo_sid].degeneracy), int(levels[up_sid].degeneracy)
        k_deexc = (g_lo / g_up) * np.exp(gap / np.asarray(TE_GRID, dtype=np.float64)) * k_exc
        for kind, frm, to, values in (("excitation", lo_sid, up_sid, k_exc), ("deexcitation", up_sid, lo_sid, k_deexc)):
            pid = f"crv13_m4_fac_{kind}:{frm}->{to}"
            if pid in seen or not np.any(values > 0):
                continue
            seen.add(pid)
            new_procs.append(KineticProcess(
                process_id=pid, from_level_id=frm, to_level_id=to, kind=kind,
                quantity="maxwellian_rate", unit="m3/s", axis="electron_temperature_eV",
                grid_eV=TE_GRID, values=tuple(float(v) for v in values),
                source_id=NEW_SOURCE_ID, applicability=applicability.model_copy(update={"note": applicability.note[:240]}),
            ))
        pairs += 1
    # reconstruction check on generated tables
    stored_exc = {p.from_level_id + "->" + p.to_level_id: np.asarray(p.values) for p in new_procs if p.kind == "excitation"}
    stored_deexc = {p.from_level_id + "->" + p.to_level_id: np.asarray(p.values) for p in new_procs if p.kind == "deexcitation"}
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
    payload = base_dataset.model_dump(mode="json")
    payload["snapshot"]["snapshot_id"] = snapshot_id
    existing_ids = {p["process_id"] for p in payload["processes"]}
    added = [p.model_dump(mode="json") for p in new_procs if p.process_id not in existing_ids]
    payload["processes"] = payload["processes"] + added
    source = SourceRecord(
        source_id=NEW_SOURCE_ID, source_version="crv13-m4-hh-fac-2026-12-26",
        access_date=date(2026, 12, 26), source_hash=f"sha256:{source_hash}", license_status=LicenseStatus.UNKNOWN,
    )
    payload["snapshot"]["sources"] = [s for s in payload["snapshot"]["sources"] if s["source_id"] != NEW_SOURCE_ID] + [source.model_dump(mode="json")]
    dataset = AtomicKineticDataset.model_validate(payload)
    return dataset, {"pairs_added": pairs, "processes_added": len(added), "detailed_balance_max_relative_error": db_max_rel}


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m4_hh_assembly", run_id)
    assembly_m2 = _load(ASSEMBLY_M2)

    def m2(name: str) -> AtomicKineticDataset:
        return AtomicKineticDataset.model_validate_json((ROOT / assembly_m2["models"][name]["dataset_path"]).read_text(encoding="utf-8"))

    m2e20, m2e15, m2r20, m2r15 = m2("M2E20_ce11_explicit"), m2("M2E15_ce11_explicit"), m2("M2R20_ce11_reduced"), m2("M2R15_ce11_reduced")
    pair_rates, collection = _collect(m2e20)
    input_hashes = []
    hash_paths: dict[str, str] = {}
    for src in _ce_sources():
        for path in (src["lev"], src["cer"]):
            rel = path.relative_to(ROOT).as_posix()
            if rel not in hash_paths:
                digest = sha256_file(path)
                hash_paths[rel] = digest
                input_hashes.append({"path": rel, "sha256": digest})
    combined = hashlib.sha256("".join(item["sha256"] for item in input_hashes).encode("utf-8")).hexdigest()
    m4e20, meta_e20 = _add_processes(m2e20, pair_rates, combined, "crv13-m4-explicit-n11-20-hh-v1.0.0")
    m4e15, meta_e15 = _add_processes(m2e15, pair_rates, combined, "crv13-m4-explicit-n11-15-hh-v1.0.0")
    m4r20, meta_r20 = _add_processes(m2r20, pair_rates, combined, "crv13-m4-reduced-n11-20-hh-v1.0.0")
    m4r15, meta_r15 = _add_processes(m2r15, pair_rates, combined, "crv13-m4-reduced-n11-15-hh-v1.0.0")
    datasets = {"M4E20_hh_explicit": m4e20, "M4E15_hh_explicit": m4e15, "M4R20_hh_reduced": m4r20, "M4R15_hh_reduced": m4r15}
    models = {}
    for name, ds in datasets.items():
        path = out_dir / f"{name}_dataset.json"
        write_json(path, ds.model_dump(mode="json"))
        models[name] = {
            "dataset_path": path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(path),
            "level_count": len(ds.snapshot.levels), "transition_count": len(ds.snapshot.transitions), "process_count": len(ds.processes),
        }
    # coverage check against all unordered HI_BASE x HI_FG pairs
    levels = {lv.level_id: lv for lv in m2e20.snapshot.levels}
    base_ids = [lv.level_id for lv in m2e20.snapshot.levels if lv.species == "ArI" and lv.configuration in {f"3p5.{g}1" for g in ("3d", "5s", "5p", "4d", "5d", "6d", "4f", "5f")}]
    fg_ids = [lv.level_id for lv in m2e20.snapshot.levels if lv.species == "ArI" and lv.configuration.replace(".", "") in set(FG_GROUP_CONF.values())]
    expected_pairs = {(lo, up) if float(levels[up].energy_eV) > float(levels[lo].energy_eV) else (up, lo) for lo in base_ids for up in fg_ids}
    checks = {
        "all_hh_pairs_covered": set(pair_rates) == expected_pairs and len(expected_pairs) == 12384,
        "no_unmapped_or_duplicate_blocks": collection["skipped"].get("unmapped", 0) == 0 and collection["duplicates"] == 0 and collection["skipped"].get("zero_rate", 0) == 0,
        "model_counts_expected": models["M4E20_hh_explicit"]["process_count"] == 97055 and models["M4R20_hh_reduced"]["process_count"] == 44223 and models["M4E15_hh_explicit"]["process_count"] == 70015 and models["M4R15_hh_reduced"]["process_count"] == 43599,
        "detailed_balance_recomputed": max(meta_e20["detailed_balance_max_relative_error"], meta_e15["detailed_balance_max_relative_error"], meta_r20["detailed_balance_max_relative_error"], meta_r15["detailed_balance_max_relative_error"]) < 1e-12,
        "base_and_fg_level_counts": (len(base_ids), len(fg_ids)) == (86, 144),
        "all_levels_and_transitions_unchanged": all(
            ds.snapshot.levels == src.snapshot.levels and ds.snapshot.transitions == src.snapshot.transitions
            for ds, src in zip(datasets.values(), (m2e20, m2e15, m2r20, m2r15), strict=True)
        ),
    }
    summary = {
        "milestone": "CR v1.3 M4-02 targeted HI_BASE<->HI_FG FAC CE assembly into M2 explicit/reduced models",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "fac_inputs": {"ce_chunk_root": CE_ROOT.relative_to(ROOT).as_posix(), "split_root": SPLIT_ROOT.relative_to(ROOT).as_posix(), "input_files": input_hashes, "combined_input_sha256": combined, "temperature_grid_ce_eV": list(T_CE), "fac_version": "1.1.5", "environment": "WSL2 $HOME/akd-fac pfac Python 3.12"},
        "collection": collection, "hi_base_state_count": len(base_ids), "hi_fg_state_count": len(fg_ids),
        "pairs_total": len(pair_rates), "expected_pairs_total": len(expected_pairs),
        "models": models,
        "assembly_meta": {"M4E20_hh_explicit": meta_e20, "M4E15_hh_explicit": meta_e15, "M4R20_hh_reduced": meta_r20, "M4R15_hh_reduced": meta_r15},
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "CE rates are FAC distorted-wave theoretical research candidates; no experimental validation.",
            "Compact 161-169 level chunk structures contain the chunk HI_BASE configs plus all 12 HI_FG configs and the ground configuration; level counts per (configuration, 2J) match the 505-ArI-level fast structure exactly, so mapping is by configuration + 2J + energy rank with verified equal counts.",
            "Only HI_BASE<->HI_FG collisional excitation is added in M4-02; HI_SPD<->HI_FG and HI_SPD internal/f_g-internal classes remain uncomputed open boundaries.",
            "A single FAC CETable call on the two configuration groups outputs all cross-pair blocks with internal energy ordering; chunks 0/1 used 161/167-level compact structures and chunks 2/3 were split into 73-level subgroup structures (12 HI_FG configs in three subgroups of four) with verified equal level counts per (configuration, 2J) and configuration + 2J + energy-rank mapping. Blocks whose compact-structure ordering is opposite to model energies (near-degenerate crossings) are reconstructed by detailed balance and counted explicitly.",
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
        "run_id": s["run_id"], "status": s["status"], "checks": s["checks"], "pairs": s["pairs_total"], "expected": s["expected_pairs_total"],
        "collection": s["collection"], "models": {k: {kk: vv for kk, vv in v.items() if kk != "dataset_sha256"} for k, v in s["models"].items()},
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
