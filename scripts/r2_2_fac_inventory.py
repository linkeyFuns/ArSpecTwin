# ruff: noqa: E501
"""Recheck R2.2 missing FAC blocks without changing frozen model assets."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels, parse_fac_rate_table
from arspectwin.atomic.kinetic_adapters import KELVIN_TO_EV
from arspectwin.atomic.mcelroy_product import default_raw_path, load_parsed_source
from arspectwin.simulate.cr_research import load_cr_research_model

ROOT = Path(__file__).resolve().parents[1]
DENSE = ROOT / "outputs/akd01-akd07/runs/akd68-690a4a7eafd6/ar2_4d4f/dense"
T03 = ROOT / "outputs/crv13_m8_fac/ar2_t03/t03"
FINAL = {"ArIII:T01": 112, "ArIII:T02": 113, "ArIII:T03": 114, "ArIII:T04": 119, "ArIII:T05": 120}
M10_INITIAL = {"ArII:T17": 20, "ArII:T18": 21, "ArII:T19": 23, "ArII:T22": 33, "ArII:T23": 34}


def read(path: Path) -> dict:
    return json.loads(path.read_bytes())


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--dense-prefix", default=DENSE, type=Path)
    parser.add_argument("--t03-prefix", default=T03, type=Path)
    parser.add_argument("--raw-adf04", default=default_raw_path(), type=Path)
    args = parser.parse_args()
    original = read(ROOT / "docs/R2_250_INTERNAL_AUDIT_SUMMARY.json")
    gap = original["existing_45_state_gap_diagnostics"]
    m8 = read(ROOT / "docs/CRV13_M8_AR2_IONIZATION_SUMMARY.json")
    state_index = {item["state_id"]: item["fac_index"] for item in m8["mapping"]["rows"]}
    state_index.update(M10_INITIAL)
    files = [args.dense_prefix.with_suffix(".lev"), args.dense_prefix.with_suffix(".cir"),
             args.t03_prefix.with_suffix(".lev"), args.t03_prefix.with_suffix(".cir")]
    file_hashes = [sha(path) for path in files]
    # The recorded state-index mapping belongs to these exact dense tables.
    expected_dense = [m8["inputs"][f"dense_ar2_{kind}_sha256"] for kind in ("lev", "cir")]
    if file_hashes[:2] != expected_dense:
        raise ValueError("dense FAC table SHA-256 differs from the recorded M8 mapping inputs")
    dense_levels = parse_fac_levels(files[0])
    dense_blocks = parse_fac_rate_table(files[1])
    level_by_index = {item["index"]: item for item in dense_levels}
    by_pair = {}
    for block in dense_blocks:
        by_pair.setdefault((block["lower_index"], block["upper_index"]), []).append(block)
    branches = []
    for item in gap["absent_fac_branch_rows"]:
        source, target = item["branch"].split("->")
        pair = (state_index[source], FINAL[target])
        blocks = by_pair.get(pair, [])
        branches.append({
            "branch": item["branch"], "dense_fac_indices": pair,
            "matching_block_count": len(blocks),
            "positive_points": sum(float(row[2]) > 0 for block in blocks for row in block["rows"]),
            "source_configuration": level_by_index[pair[0]]["configuration"],
            "target_configuration": level_by_index[pair[1]]["configuration"],
            "status": "present_requires_review" if blocks else "source_block_absent_not_physical_zero",
        })
    t03_levels = parse_fac_levels(files[2])
    t03_blocks = parse_fac_rate_table(files[3])
    t03_indices = [int(item["index"]) for item in t03_levels if str(item["configuration"]).replace(".", "") == "3s1"]
    loaded = load_cr_research_model("crv13_mcelroy45_explicit_560", asset_root=args.asset_root)
    model_levels = {item.level_id: item for item in loaded.dataset.snapshot.levels}
    t03 = model_levels["ArII:T03"]
    candidates = []
    for state in gap["remaining_gap_states_reference"]:
        level = model_levels[state]
        choices = []
        for candidate in dense_levels:
            if int(candidate["two_j"]) != int(level.degeneracy) - 1:
                continue
            if not str(candidate["configuration"]).startswith(("3p4.4d", "3p4.5s")):
                continue
            choices.append({
                "fac_index": int(candidate["index"]), "configuration": candidate["configuration"],
                "energy_eV": candidate["energy_eV"],
                "energy_difference_eV": float(level.energy_eV) - float(candidate["energy_eV"]),
                "outgoing_branch_blocks": sum(key[0] == candidate["index"] and key[1] in FINAL.values() for key in by_pair),
            })
        choices.sort(key=lambda row: abs(row["energy_difference_eV"]))
        candidates.append({
            "state": state, "configuration": level.configuration, "degeneracy": level.degeneracy,
            "energy_eV": level.energy_eV, "fac_same_2j_candidate_count": len(choices),
            "nearest_three_candidates": choices[:3],
            "status": "identity_not_proven_same_2j_energy_not_sufficient" if state != "ArII:T03" else "t03_probe_identity_threshold_mismatch",
        })
    parsed, raw_sha = load_parsed_source(args.raw_adf04)
    native_t = np.asarray(parsed.temperatures_K) * KELVIN_TO_EV
    te = np.arange(1.0, 4.51, 0.25)
    source_levels = {row.index: row for row in parsed.levels}
    transitions = {(row.lower_index, row.upper_index): row for row in parsed.transitions}
    equal = []
    for row in original["equal_energy_zero_gap_audit"]["pairs"]:
        low, high = row["source_lower_index"], row["source_upper_index"]
        low_level, high_level = source_levels[low], source_levels[high]
        if low_level.excitation_energy_eV != high_level.excitation_energy_eV:
            raise ValueError("source levels are no longer equal-energy")
        ups = np.interp(te, native_t, transitions[(low, high)].effective_collision_strengths)
        factor = 8.629e-12 * ups / np.sqrt(te / KELVIN_TO_EV)
        up = factor / low_level.degeneracy
        down = factor / high_level.degeneracy
        relative_error = np.max(np.abs(down / up - low_level.degeneracy / high_level.degeneracy)
                                / (low_level.degeneracy / high_level.degeneracy))
        equal.append({
            "source_indices": [low, high], "g_lower": low_level.degeneracy,
            "g_upper": high_level.degeneracy, "temperature_eV": te.tolist(),
            "excitation_m3_s": up.tolist(), "deexcitation_m3_s": down.tolist(),
            "max_relative_detailed_balance_error": float(relative_error),
            "status": "source_derived_offline_not_admitted_to_frozen_solver",
        })
    result = {
        "dataset_sha256": loaded.entry["dataset_sha256"], "source_files": [
            {"path": str(path.resolve().relative_to(ROOT)) if path.resolve().is_relative_to(ROOT)
             else str(path.resolve()), "sha256": digest, "bytes": path.stat().st_size}
            for path, digest in zip(files, file_hashes, strict=True)
        ],
        "dense_blocks_total": len(dense_blocks), "branches": branches,
        "remaining_state_candidates": candidates,
        "t03_probe": {
            "model_energy_eV": t03.energy_eV,
            "fac_candidates": [item for item in t03_levels if item["index"] in t03_indices],
            "blocks": [{"lower_index": b["lower_index"], "upper_index": b["upper_index"],
                        "threshold_eV": b["threshold_eV"], "rows": len(b["rows"])} for b in t03_blocks],
            "status": "candidate_computed_identity_and_threshold_not_validated",
        },
        "missing_205": {
            "count": original["cross_charge_gap_inventory"]["new_state_count"],
            "verified_existing_reuse": original["cross_charge_gap_inventory"]["existing_verified_cross_charge_reuse_count"],
            "priority": original["cross_charge_gap_inventory"]["top_priority_states"],
            "status": "not_computed_for_new_states_and_identity_not_validated",
        },
        "equal_energy_pairs": original["equal_energy_zero_gap_audit"],
        "equal_energy_derived_rates": {
            "source_sha256": raw_sha,
            "unit": "m3/s",
            "source_interpolation": "linear temperature in original ADF04",
            "pairs": equal,
        },
        "interpretation": (
            "Existing FAC block absence is evidence of unavailable computed data, "
            "not evidence of a forbidden physical process. Candidate identities require independent review."
        ),
    }
    with args.output.open("x", encoding="utf-8", newline="\n") as output:
        json.dump(result, output, ensure_ascii=False, indent=2, allow_nan=False)
        output.write("\n")
    print("audited branches", len(branches), "missing", sum(not b["matching_block_count"] for b in branches))
    print("audited states", len(candidates), "T03 blocks", len(t03_blocks))


if __name__ == "__main__":
    main()
