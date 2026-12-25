# ruff: noqa: E501
"""CR v1.3 M5-02 corrected M4 assembly using basis-mixing identity for the swapped 9g J=8 pair.

The M5-02 mixing-overlap audit found that the energy-rank mapping used in M4-02 swapped the two
near-degenerate 9g J=8 states (ArI:CRV11_G9_tj8_r2 / r3) in the split subgroup-2 structures
(compact level indices 70/71): the basis-overlap assignment is <=0.1946 for the energy-rank
mapping versus >=0.9809 for the swapped assignment. This script rebuilds the four M4-style models
with that single identity correction (all other pairs/rates unchanged) and records the exact diff
against the frozen M4 models. The frozen M4 summary/models are not modified.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels, parse_fac_rate_table
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.simulate.cr_model_registry import ROOT
from scripts.akd_common import new_run_dir, write_json
from scripts.run_crv13_m4_highhigh_assembly import (
    ASSEMBLY_M2,
    FG_GROUP_CONF,
    TE_GRID,
    _add_processes,
    _ce_sources,
    _chunk_mapping,
    _curve,
    _load,
    _model_target_groups,
)

TRACKED = ROOT / "docs/CRV13_M5_CORRECTED_ASSEMBLY_SUMMARY.json"
M4_TRACKED = ROOT / "docs/CRV13_M4_HIGHHIGH_ASSEMBLY_SUMMARY.json"
SWAPPED_MODEL_STATES = {"ArI:CRV11_G9_tj8_r2", "ArI:CRV11_G9_tj8_r3"}
SWAP_LEVEL_INDICES = (70, 71)


def _identity_corrected_mapping(src: dict[str, Any], model_groups: dict[tuple[str, int], list[Any]]) -> tuple[dict[int, str], dict[str, Any] | None]:
    mapping = _chunk_mapping(parse_fac_levels(src["lev"]), model_groups)
    override = None
    if src["part"] == "split_group_2":
        first, second = mapping.get(SWAP_LEVEL_INDICES[0]), mapping.get(SWAP_LEVEL_INDICES[1])
        if {first, second} != SWAPPED_MODEL_STATES:
            raise ValueError(f"unexpected group-2 levels 70/71 mapping: {first}, {second}")
        mapping[SWAP_LEVEL_INDICES[0]], mapping[SWAP_LEVEL_INDICES[1]] = second, first
        override = {
            "chunk": int(src["chunk"]),
            "part": src["part"],
            "lev": Path(src["lev"]).name,
            "swap_indices": list(SWAP_LEVEL_INDICES),
            "old_mapping": {str(SWAP_LEVEL_INDICES[0]): first, str(SWAP_LEVEL_INDICES[1]): second},
            "new_mapping": {str(SWAP_LEVEL_INDICES[0]): second, str(SWAP_LEVEL_INDICES[1]): first},
            "reason": "basis-mixing overlap: energy-rank self overlap 0.1946/0.1946 vs swapped best overlap 0.9809/0.9809 for G9_tj8_r2/r3; actual assembly sources affected are chunk2/chunk3 split group 2 at compact indices 70/71; the supplementary chunk1 split group 2 has the same swapped pair at compact indices 68/69 (detected and corrected per structure in the M5-02 identity audit)",
        }
    return mapping, override


def _collect_corrected(m2e20: AtomicKineticDataset) -> tuple[dict[tuple[str, str], np.ndarray], dict[str, Any]]:
    levels = {lv.level_id: lv for lv in m2e20.snapshot.levels}
    model_groups = _model_target_groups(m2e20)
    pair_rates: dict[tuple[str, str], np.ndarray] = {}
    stats = []
    skipped: Counter[str] = Counter()
    duplicates = 0
    flipped = 0
    overrides = []
    for src in _ce_sources():
        if not src["lev"].is_file() or not src["cer"].is_file() or src["cer"].stat().st_size == 0:
            raise FileNotFoundError(f"M5 CE source missing/empty: {src}")
        chunk_to_model, override = _identity_corrected_mapping(src, model_groups)
        if override is not None:
            overrides.append(override)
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
    return pair_rates, {"sources": stats, "skipped": dict(skipped), "duplicates": duplicates, "source_count": len(stats), "flipped_non_positive_gap_blocks": flipped, "identity_overrides": overrides}


def _hh_values(model: AtomicKineticDataset) -> dict[str, np.ndarray]:
    return {p.process_id: np.asarray(p.values, dtype=np.float64) for p in model.processes if p.process_id.startswith("crv13_m4_fac_")}


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m5_corrected_assembly", run_id)
    m2_assembly = _load(ASSEMBLY_M2)
    m4_summary = _load(M4_TRACKED)

    def m2(name: str) -> AtomicKineticDataset:
        return AtomicKineticDataset.model_validate_json((ROOT / m2_assembly["models"][name]["dataset_path"]).read_text(encoding="utf-8"))

    def m4(name: str) -> AtomicKineticDataset:
        return AtomicKineticDataset.model_validate_json((ROOT / m4_summary["models"][name]["dataset_path"]).read_text(encoding="utf-8"))

    m2e20, m2e15, m2r20, m2r15 = m2("M2E20_ce11_explicit"), m2("M2E15_ce11_explicit"), m2("M2R20_ce11_reduced"), m2("M2R15_ce11_reduced")
    pair_rates, collection = _collect_corrected(m2e20)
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
    m5e20, meta_e20 = _add_processes(m2e20, pair_rates, combined, "crv13-m5-corrected-explicit-n11-20-hh-v1.0.0")
    m5e15, meta_e15 = _add_processes(m2e15, pair_rates, combined, "crv13-m5-corrected-explicit-n11-15-hh-v1.0.0")
    m5r20, meta_r20 = _add_processes(m2r20, pair_rates, combined, "crv13-m5-corrected-reduced-n11-20-hh-v1.0.0")
    m5r15, meta_r15 = _add_processes(m2r15, pair_rates, combined, "crv13-m5-corrected-reduced-n11-15-hh-v1.0.0")
    datasets = {"M5E20_hh_explicit": m5e20, "M5E15_hh_explicit": m5e15, "M5R20_hh_reduced": m5r20, "M5R15_hh_reduced": m5r15}
    m4_datasets = {"M5E20_hh_explicit": m4("M4E20_hh_explicit"), "M5E15_hh_explicit": m4("M4E15_hh_explicit"), "M5R20_hh_reduced": m4("M4R20_hh_reduced"), "M5R15_hh_reduced": m4("M4R15_hh_reduced")}
    models = {}
    for name, ds in datasets.items():
        path = out_dir / f"{name}_dataset.json"
        write_json(path, ds.model_dump(mode="json"))
        models[name] = {
            "dataset_path": path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(path),
            "level_count": len(ds.snapshot.levels), "transition_count": len(ds.snapshot.transitions), "process_count": len(ds.processes),
        }
    diffs = {}
    for name in datasets:
        new_vals = _hh_values(datasets[name])
        old_vals = _hh_values(m4_datasets[name])
        if set(new_vals) != set(old_vals):
            raise ValueError(f"corrected process id set differs from M4 for {name}")
        changed = []
        max_rel = 0.0
        for pid in sorted(new_vals):
            a, b = old_vals[pid], new_vals[pid]
            if not np.array_equal(a, b):
                denom = np.maximum(np.abs(a), np.abs(b))
                mask = denom > 0
                rel = float(np.max(np.abs(a[mask] - b[mask]) / denom[mask])) if np.any(mask) else 0.0
                changed.append({"process_id": pid, "max_rel_diff_old_vs_corrected": rel})
                max_rel = max(max_rel, rel)
        diffs[name] = {
            "changed_process_count": len(changed),
            "changed_pair_count": len({pid.split(":", 1)[1] for pid in (item["process_id"] for item in changed)}) // 2,
            "max_relative_rate_change_old_vs_corrected": max_rel,
            "changed_process_examples": changed[:6],
        }
    levels = {lv.level_id: lv for lv in m2e20.snapshot.levels}
    base_ids = [lv.level_id for lv in m2e20.snapshot.levels if lv.species == "ArI" and lv.configuration in {f"3p5.{g}1" for g in ("3d", "5s", "5p", "4d", "5d", "6d", "4f", "5f")}]
    fg_ids = [lv.level_id for lv in m2e20.snapshot.levels if lv.species == "ArI" and lv.configuration.replace(".", "") in set(FG_GROUP_CONF.values())]
    expected_pairs = {(lo, up) if float(levels[up].energy_eV) > float(levels[lo].energy_eV) else (up, lo) for lo in base_ids for up in fg_ids}
    checks = {
        "identity_overrides_recorded": len(collection["identity_overrides"]) == 2 and all({item["new_mapping"]["70"], item["new_mapping"]["71"]} == SWAPPED_MODEL_STATES for item in collection["identity_overrides"]),
        "all_hh_pairs_covered": set(pair_rates) == expected_pairs and len(expected_pairs) == 12384,
        "no_unmapped_or_duplicate_blocks": collection["skipped"].get("unmapped", 0) == 0 and collection["duplicates"] == 0 and collection["skipped"].get("zero_rate", 0) == 0,
        "model_counts_expected": models["M5E20_hh_explicit"]["process_count"] == 97055 and models["M5R20_hh_reduced"]["process_count"] == 44223 and models["M5E15_hh_explicit"]["process_count"] == 70015 and models["M5R15_hh_reduced"]["process_count"] == 43599,
        "detailed_balance_recomputed": max(meta_e20["detailed_balance_max_relative_error"], meta_e15["detailed_balance_max_relative_error"], meta_r20["detailed_balance_max_relative_error"], meta_r15["detailed_balance_max_relative_error"]) < 1e-12,
        "base_and_fg_level_counts": (len(base_ids), len(fg_ids)) == (86, 144),
        "exactly_96_pairs_192_processes_changed_vs_m4": all(item["changed_pair_count"] == 96 and item["changed_process_count"] == 192 for item in diffs.values()),
        "all_levels_and_transitions_unchanged_vs_m2": all(ds.snapshot.levels == src.snapshot.levels and ds.snapshot.transitions == src.snapshot.transitions for ds, src in zip(datasets.values(), (m2e20, m2e15, m2r20, m2r15), strict=True)),
    }
    summary = {
        "milestone": "CR v1.3 M5-02 corrected M4 high-high CE assembly: basis-mixing identity swap for 9g J=8 r2/r3 in split group 2",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "m4_reference_models": m4_summary["models"],
        "fac_inputs": {"ce_chunk_root": CE_ROOT_REL, "split_root": SPLIT_ROOT_REL, "input_files": input_hashes, "combined_input_sha256": combined, "temperature_grid_ce_eV": list((1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5)), "fac_version": "1.1.5", "environment": "WSL2 $HOME/akd-fac pfac Python 3.12"},
        "collection": collection, "hi_base_state_count": len(base_ids), "hi_fg_state_count": len(fg_ids),
        "pairs_total": len(pair_rates), "expected_pairs_total": len(expected_pairs),
        "models": models,
        "assembly_meta": {"M5E20_hh_explicit": meta_e20, "M5E15_hh_explicit": meta_e15, "M5R20_hh_reduced": meta_r20, "M5R15_hh_reduced": meta_r15},
        "old_vs_corrected_diff": diffs,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "The M4 frozen models are unchanged; M5 corrects only the basis-mixing-identified swap of G9_tj8_r2/r3 in the chunk2/chunk3 split group-2 mapping and records the exact diff.",
            "Corrected rates are FAC distorted-wave theoretical research candidates; no experimental validation.",
            "Only HI_BASE<->HI_FG CE is covered; HI_SPD<->HI_FG, HI_SPD internal and HI_FG internal classes remain uncomputed open boundaries.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    write_json(TRACKED, summary)
    return summary


CE_ROOT_REL = "outputs/akd01-akd07/runs/crv13_m4_ce_chunks"
SPLIT_ROOT_REL = "outputs/akd01-akd07/runs/crv13_m4_split_probe"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({
        "run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"],
        "pairs": summary["pairs_total"], "collection": summary["collection"],
        "models": {k: {kk: vv for kk, vv in v.items() if kk != "dataset_sha256"} for k, v in summary["models"].items()},
        "old_vs_corrected_diff": summary["old_vs_corrected_diff"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
