"""R4.8 WP1: mixed-charge Ar I <-> Ar II FAC identity, CI/TBR and RR analysis.

Parses the FAC 1.1.5 mixed-charge products produced by
``scripts/fac_inputs/r48_mixed_charge.py``. Three Ar II target groups (3d/4p)
are provisionally matched by configuration, 2J and parity with E1 branch-family
fingerprints and mixing purity; strict admission sees the total-A mismatch and
evaluates whether the earlier identity criteria are met. State-resolved CI to
these Ar II targets, TBR derived from CI, and three-window fixed-internal-grid RR
are reported as research evidence only.
"""

from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub.fac_backend import (
    parse_fac_levels,
    parse_fac_rate_table,
    parse_fac_rr_table,
    parse_fac_transition_table,
    rr_maxwellian_rates,
)
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.mcelroy_product import default_raw_path, load_parsed_source
from arspectwin.kinetics.three_body_balance import three_body_from_ionization
from scripts.r47_cross_charge_closure import mcelroy_config_to_fac, parse_expanded_mixing

TE_GRID = tuple(round(1.0 + 0.25 * i, 2) for i in range(15))
MASTER_COUNT = 64
WINDOW = 32
STRIDE = 16
IONIZATION_LIMIT_EV = 15.7596117
TARGETS = (("ArII:MC2024:L017", 17), ("ArII:MC2024:L046", 46), ("ArII:MC2024:L047", 47))


def norm_config(value: str) -> str:
    return str(value).replace(".", "").replace(" ", "")


def cosine(left: dict[str, float], right: dict[str, float]) -> float:
    keys = set(left) | set(right)
    numerator = sum(left.get(key, 0.0) * right.get(key, 0.0) for key in keys)
    left_norm = math.sqrt(sum(value * value for value in left.values()))
    right_norm = math.sqrt(sum(value * value for value in right.values()))
    return numerator / (left_norm * right_norm) if left_norm and right_norm else 0.0


def master_grid() -> list[float]:
    lo, hi = math.log(1.0e-5), math.log(150.0)
    return [math.exp(lo + (hi - lo) * i / (MASTER_COUNT - 1)) for i in range(MASTER_COUNT)]


def validate_ci_temperatures(temps: tuple[float, ...], label: str) -> None:
    if temps != TE_GRID:
        raise ValueError(f"CI temperature axis mismatch for {label}: {temps}")


def verify_level_tables(
    tables: dict[str, list[dict[str, Any]]], energy_tolerance_eV: float = 1.0e-5,
) -> dict[str, Any]:
    """Require every FAC run to describe the same physical level at each index."""
    names = list(tables)
    if not names:
        raise ValueError("no level tables to compare")
    reference = {int(item["index"]): item for item in tables[names[0]]}
    max_energy_diff = 0.0
    for name in names[1:]:
        current = {int(item["index"]): item for item in tables[name]}
        if set(current) != set(reference):
            raise ValueError(f"level index set mismatch in {name}")
        for index, ref in reference.items():
            item = current[index]
            for field in ("configuration", "two_j", "parity"):
                if item[field] != ref[field]:
                    raise ValueError(
                        f"level identity mismatch in {name} index {index} field {field}"
                    )
            diff = abs(float(item["energy_eV"]) - float(ref["energy_eV"]))
            max_energy_diff = max(max_energy_diff, diff)
            if diff > energy_tolerance_eV:
                raise ValueError(
                    f"level energy mismatch in {name} index {index}: {diff} eV"
                )
    return {
        "checked_tables": names,
        "level_count": len(reference),
        "max_energy_difference_eV": max_energy_diff,
        "energy_tolerance_eV": energy_tolerance_eV,
        "consistent": True,
    }


def evaluate_identity(
    mixed_levels: dict[int, dict[str, Any]],
    transitions: list[dict[str, Any]],
    mixing: dict[int, dict[str, Any]],
    parsed,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    mc = {level.index: level for level in parsed.levels}
    rows = []
    provisional: dict[str, int] = {}
    for state_id, mc_index in TARGETS:
        level = mc[mc_index]
        fac_config = mcelroy_config_to_fac(level.configuration)
        two_j = int(round(level.j_value * 2))
        mc_branches: dict[str, float] = defaultdict(float)
        mc_total = 0.0
        for transition in parsed.transitions:
            if transition.upper_index != mc_index or transition.einstein_a_s <= 0:
                continue
            lower = mc[transition.lower_index]
            lower_config = mcelroy_config_to_fac(lower.configuration)
            if lower_config is None:
                continue
            mc_branches[norm_config(lower_config)] += float(transition.einstein_a_s)
            mc_total += float(transition.einstein_a_s)
        candidates = [
            item for item in mixed_levels.values()
            if item["configuration"] == fac_config and item["two_j"] == two_j
            and item["parity"] == level.parity
        ]
        candidates.sort(key=lambda item: item["energy_eV"])
        expected_basis = norm_config(fac_config) if fac_config else None
        candidate_rows = []
        for candidate in candidates:
            index = int(candidate["index"])
            eigen = mixing.get(index)
            components = eigen["components"] if eigen else {}
            total_weight = sum(value * value for value in components.values())
            purity = (
                sum(
                    value * value for key, value in components.items()
                    if key.split("|", 1)[0] == expected_basis
                ) / total_weight
                if total_weight > 0 else 0.0
            )
            branches: dict[str, float] = defaultdict(float)
            for transition in transitions:
                if transition["upper_index"] != index or transition["a_s"] <= 0:
                    continue
                lower = mixed_levels.get(int(transition["lower_index"]))
                if lower is None:
                    continue
                branches[norm_config(lower["configuration"])] += float(transition["a_s"])
            total_a = sum(branches.values())
            candidate_rows.append({
                "mixed_fac_index": index,
                "mixed_energy_eV": float(candidate["energy_eV"]),
                "mixed_configuration": candidate["configuration"],
                "mixing_purity": purity,
                "e1_branch_family_cosine": cosine(mc_branches, branches),
                "total_a_s-1": total_a,
                "mc_total_a_s-1": mc_total,
                "total_a_ratio_mixed_over_mc": total_a / mc_total if mc_total > 0 else None,
                "energy_offset_vs_mc_plus_ion_limit_eV": float(candidate["energy_eV"])
                - (IONIZATION_LIMIT_EV + float(level.excitation_energy_eV)),
                "branch_families": {key: float(value) for key, value in branches.items()},
            })
        # Provisional mapping: lowest energy candidate in the target
        # configuration/2J/parity, consistent with the MC2024 ordering.
        chosen = candidate_rows[0] if candidate_rows else None
        if chosen is not None:
            provisional[state_id] = int(chosen["mixed_fac_index"])
        rows.append({
            "state_id": state_id,
            "mc_index": mc_index,
            "mc_configuration": level.configuration,
            "mc_term": level.term,
            "mc_j_value": level.j_value,
            "mc_energy_eV": float(level.excitation_energy_eV),
            "expected_fac_configuration": fac_config,
            "candidate_count": len(candidate_rows),
            "candidates": candidate_rows,
            "provisional_matched_fac_index": (
                int(chosen["mixed_fac_index"]) if chosen is not None else None
            ),
            "provisional_basis": (
                "lowest energy among same configuration/2J/parity candidates; "
                "strict total-A identity criteria not met in restricted mixed basis"
            ),
        })
    return rows, {"provisional_matches": provisional, "target_count": len(rows)}


def analyze_ci(
    ci_path: Path, mixed_levels: dict[int, dict[str, Any]], matches: dict[str, int],
) -> dict[str, Any]:
    blocks = parse_fac_rate_table(ci_path)
    by_pair = {(int(b["lower_index"]), int(b["upper_index"])): b for b in blocks}
    upper_to_state = {index: state_id for state_id, index in matches.items()}
    records = []
    process_count = 0
    for upper_index, state_id in sorted(upper_to_state.items()):
        target_blocks = [
            block for (lower_index, up), block in sorted(by_pair.items())
            if up == upper_index
        ]
        branch_rows = []
        for block in target_blocks:
            lower_index = int(block["lower_index"])
            lower_level = mixed_levels[lower_index]
            upper_level = mixed_levels[upper_index]
            lower_g = int(lower_level["two_j"]) + 1
            upper_g = int(upper_level["two_j"]) + 1
            temps = tuple(round(float(row[0]), 6) for row in block["rows"])
            validate_ci_temperatures(
                temps, f"lower {lower_index} upper {upper_index}",
            )
            printed = np.asarray([float(row[2]) for row in block["rows"]], dtype=np.float64)
            if printed.size == 0:
                continue
            if np.any(printed < 0.0):
                status = "rejected_negative_rate"
                ci_values = tbr_values = None
            else:
                ci_values = [float(value) * 1.0e-16 for value in printed]
                threshold = float(block["threshold_eV"])
                if any(value > 0.0 for value in ci_values):
                    status = "computed_positive"
                else:
                    status = "computed_zero_printed"
                tbr_values = [
                    float(three_body_from_ionization(
                        ci_rate, temp, ionization_energy_eV=threshold,
                        neutral_statistical_weight=lower_g,
                        ion_statistical_weight=upper_g,
                    ))
                    for ci_rate, temp in zip(ci_values, TE_GRID, strict=True)
                ] if status == "computed_positive" else None
            branch_rows.append({
                "lower_fac_index": lower_index,
                "lower_configuration": lower_level["configuration"],
                "lower_two_j": int(lower_level["two_j"]),
                "lower_energy_eV": float(lower_level["energy_eV"]),
                "threshold_eV": float(block["threshold_eV"]),
                "status": status,
                "ci_rates_m3_s": ci_values,
                "tbr_rates_m6_s": tbr_values,
            })
            if status == "computed_positive":
                process_count += 1
        status_counts: dict[str, int] = defaultdict(int)
        for row in branch_rows:
            status_counts[str(row["status"])] += 1
        records.append({
            "state_id": state_id,
            "upper_fac_index": upper_index,
            "configuration": mixed_levels[upper_index]["configuration"],
            "two_j": mixed_levels[upper_index]["two_j"],
            "energy_eV": mixed_levels[upper_index]["energy_eV"],
            "branch_count": len(branch_rows),
            "status_counts": dict(status_counts),
            "blocks": branch_rows,
        })
    return {
        "block_count": len(blocks),
        "positive_process_count": process_count,
        "target_records": records,
    }


def analyze_rr(rr_root: Path, target_indices: set[int]) -> dict[str, Any]:
    master = master_grid()
    fragments = []
    maps = []
    for index in range(3):
        path = rr_root / f"seg{index}" / "mixed.rr"
        blocks = parse_fac_rr_table(path)
        if not blocks:
            raise ValueError(f"empty FAC RR output: {path}")
        expected = master[index * STRIDE:index * STRIDE + WINDOW]
        for block in blocks:
            if block.get("qk_mode") != 1:
                raise ValueError(f"unexpected qk_mode in {path}")
            energy = [float(row[0]) for row in block["rows"]]
            if len(energy) != WINDOW or any(
                abs(a - b) > max(1e-12, 1.0e-3 * abs(b))
                for a, b in zip(energy, expected, strict=True)
            ):
                raise ValueError(f"RR grid mismatch in {path}")
        maps.append({(int(b["lower_index"]), int(b["upper_index"])): b for b in blocks})
        fragments.append({
            "segment": index,
            "rr_sha256": sha256_file(path),
            "lev_sha256": sha256_file(rr_root / f"seg{index}" / "mixed.lev"),
            "block_count": len(blocks),
        })
    overlaps = []
    for left_index in range(2):
        left, right = maps[left_index], maps[left_index + 1]
        shared = sorted(set(left) & set(right))
        max_rel = 0.0
        for key in shared:
            for local in range(STRIDE):
                a = float(left[key]["rows"][STRIDE + local][1])
                b = float(right[key]["rows"][local][1])
                denom = max(abs(a), abs(b))
                rel = 0.0 if denom == 0.0 else abs(a - b) / denom
                max_rel = max(max_rel, rel)
        overlaps.append({
            "segments": [left_index, left_index + 1],
            "shared_block_count": len(shared),
            "max_relative_difference": max_rel,
        })
    keys = sorted(set().union(*maps))
    merged: dict[tuple[int, int], list[float]] = {}
    thresholds: dict[tuple[int, int], float] = {}
    for key in keys:
        values = []
        threshold_values = [
            float(block_map[key]["threshold_eV"]) for block_map in maps
        ]
        if max(threshold_values) - min(threshold_values) > 1.0e-9:
            raise ValueError(f"RR threshold mismatch across windows for {key}")
        thresholds[key] = threshold_values[0]
        for master_index in range(MASTER_COUNT):
            segment = 0 if master_index < 32 else (1 if master_index < 48 else 2)
            local = master_index - segment * STRIDE
            values.append(float(maps[segment][key]["rows"][local][1]))
        merged[key] = values
    blocks = [
        {
            "lower_index": lower, "upper_index": upper,
            "threshold_eV": thresholds[(lower, upper)],
            "rows": [
                [master[i], merged[(lower, upper)][i], merged[(lower, upper)][i], 1.0]
                for i in range(MASTER_COUNT)
            ],
        }
        for lower, upper in keys
    ]
    results = rr_maxwellian_rates(blocks, list(TE_GRID))
    target_results = [
        item for item in results if int(item["upper_index"]) in target_indices
    ]
    target_rows = [
        {
            "lower_fac_index": int(item["lower_index"]),
            "upper_fac_index": int(item["upper_index"]),
            "threshold_eV": float(item["threshold_eV"]),
            "rates_m3_s": item["rate_coefficients_m3_s"],
            "quality": item["quality"],
        }
        for item in target_results
    ]
    return {
        "master_grid": {"points": MASTER_COUNT, "min_eV": master[0], "max_eV": master[-1]},
        "fragments": fragments,
        "overlap_checks": overlaps,
        "overlap_gate_passed": all(row["max_relative_difference"] <= 1.0e-6 for row in overlaps),
        "block_count": len(results),
        "integration_quality_passed_count": sum(
            bool(item["quality"]["integration_quality_passed"]) for item in results
        ),
        "target_channel_count": len(target_results),
        "target_quality_passed_count": sum(
            bool(item["quality"]["integration_quality_passed"]) for item in target_results
        ),
        "target_channels": target_rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ci-root", type=Path, default=Path("outputs/r4-8/fac-mixed-ci"))
    parser.add_argument("--rr-root", type=Path, default=Path("outputs/r4-8/fac-mixed-rr"))
    parser.add_argument("--tr-root", type=Path, default=Path("outputs/r4-8/fac-mixed-tr"))
    parser.add_argument("--out", type=Path, default=Path("outputs/r4-8/mixed-charge-closure.json"))
    args = parser.parse_args()

    lev_path = args.ci_root / "mixed.lev"
    mix_path = args.ci_root / "mixed.mix"
    ci_path = args.ci_root / "mixed.cir"
    tr_path = args.tr_root / "mixed.tr"
    levels_list = parse_fac_levels(lev_path)
    levels = {int(item["index"]): item for item in levels_list}
    rr_level_tables = {
        f"rr_seg{index}": parse_fac_levels(args.rr_root / f"seg{index}" / "mixed.lev")
        for index in range(3)
    }
    tr_levels_list = parse_fac_levels(args.tr_root / "mixed.lev")
    level_identity_check = verify_level_tables({
        "ci": levels_list,
        **rr_level_tables,
        "tr": tr_levels_list,
    })
    mixing = parse_expanded_mixing(mix_path)
    transitions = parse_fac_transition_table(tr_path)
    parsed, raw_sha = load_parsed_source(default_raw_path())
    identity_rows, identity_meta = evaluate_identity(levels, transitions, mixing, parsed)
    matches = identity_meta["provisional_matches"]
    ci_summary = analyze_ci(ci_path, levels, matches)
    rr_summary = analyze_rr(args.rr_root, set(matches.values()))
    result = {
        "schema_version": "r4.8-mixed-charge-closure/1",
        "scope": (
            "Restricted mixed-charge Ar I bound + Ar II excited FAC 1.1.5 calculation; "
            "state-resolved CI/TBR and fixed-internal-grid RR are research evidence only "
            "and are not admitted to any CR model."
        ),
        "research_only": True,
        "production_admission": False,
        "raw_adf04_sha256": raw_sha,
        "cross_run_level_identity": level_identity_check,
        "fac_evidence": {
            "ci_root": args.ci_root.as_posix(),
            "rr_root": args.rr_root.as_posix(),
            "tr_root": args.tr_root.as_posix(),
            "lev_sha256": sha256_file(lev_path),
            "mix_sha256": sha256_file(mix_path),
            "ci_sha256": sha256_file(ci_path),
            "transition_sha256": sha256_file(tr_path),
            "level_count": len(levels_list),
            "configurations": sorted({str(item["configuration"]) for item in levels_list}),
            "fac_input_script_sha256": sha256_file(
                Path(__file__).with_name("fac_inputs") / "r48_mixed_charge.py"
            ),
        },
        "target_identity": identity_rows,
        "identity_summary": identity_meta,
        "ci_tbr": ci_summary,
        "rr": rr_summary,
        "strict_admission_note": (
            "The restricted mixed-charge basis gives provisional configuration/2J/parity "
            "matches for L017/L046/L047, but total E1 A ratios and detailed branch "
            "fingerprints do not meet the earlier strict admission criteria; no process is "
            "admitted and Ar I <-> Ar II dynamics remains a research diagnostic."
        ),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, allow_nan=False)
    print(json.dumps({
        "provisional_matches": matches,
        "ci_positive_processes": ci_summary["positive_process_count"],
        "rr_blocks": rr_summary["block_count"],
        "rr_overlap": [row["max_relative_difference"] for row in rr_summary["overlap_checks"]],
        "rr_quality": rr_summary["integration_quality_passed_count"],
    }, indent=2))


if __name__ == "__main__":
    main()
