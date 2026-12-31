"""R4.9: expanded mixed-charge Ar I/Ar II identity disambiguation for L017/L046/L047.

Audits configuration/2J/parity candidates with mixing purity, E1 branch-family
cosine, detailed lower-level E1 fingerprint, total-A ratio and energy offset.
Also analyzes the expanded-basis CI/TBR and RR evidence for strictly admitted
targets. Research evidence only; no process is admitted to a CR model.
"""

from __future__ import annotations

import argparse
import json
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
from scripts.r48_mixed_charge_closure import (
    MASTER_COUNT,
    STRIDE,
    TE_GRID,
    WINDOW,
    cosine,
    master_grid,
    norm_config,
    validate_ci_temperatures,
    verify_level_tables,
)

IONIZATION_LIMIT_EV = 15.7596117
TARGETS = (("ArII:MC2024:L017", 17), ("ArII:MC2024:L046", 46), ("ArII:MC2024:L047", 47))
EXPECTED_ADMITTED = {"ArII:MC2024:L046": 87, "ArII:MC2024:L047": 88}
IDENTITY_CRITERIA = {
    "minimum_mixing_purity": 0.90,
    "minimum_e1_branch_family_cosine": 0.85,
    "minimum_e1_detailed_cosine": 0.85,
    "total_a_ratio_min": 0.50,
    "total_a_ratio_max": 2.00,
    "maximum_abs_energy_offset_eV": 1.30,
}
MAPPED_LOWER_CONFIGS = ("3p5", "3p4.4s1", "3p4.3d1", "3p4.4p1")


def build_detailed_lower_mapping(
    parsed, mixed_levels: dict[int, dict[str, Any]],
) -> tuple[dict[int, int], int, dict[str, Any]]:
    mc = {level.index: level for level in parsed.levels}
    mc_groups: dict[tuple[str, int, str], list[Any]] = defaultdict(list)
    mixed_ionic = [
        item for item in mixed_levels.values()
        if item["configuration"] in ("3p5", *MAPPED_LOWER_CONFIGS) and item["index"] >= 43
    ]
    mixed_groups: dict[tuple[str, int, str], list[dict[str, Any]]] = defaultdict(list)
    for level in parsed.levels:
        if level.index > 73:
            continue
        fac_config = mcelroy_config_to_fac(level.configuration)
        if fac_config not in MAPPED_LOWER_CONFIGS:
            continue
        mc_groups[(fac_config, int(round(level.j_value * 2)), level.parity)].append(level)
    for item in mixed_ionic:
        mixed_groups[(item["configuration"], int(item["two_j"]), item["parity"])].append(item)
    mapping: dict[int, int] = {}
    skipped = []
    for key, mc_list in sorted(mc_groups.items()):
        mixed_list = mixed_groups.get(key, [])
        if len(mc_list) != len(mixed_list):
            skipped.append({
                "configuration_2J_parity": list(key),
                "mc_count": len(mc_list),
                "mixed_count": len(mixed_list),
            })
            continue
        for mc_level, mixed_level in zip(
            sorted(mc_list, key=lambda item: item.excitation_energy_eV),
            sorted(mixed_list, key=lambda item: item["energy_eV"]),
            strict=True,
        ):
            mapping[int(mixed_level["index"])] = int(mc_level.index)
    return mapping, len(mc), {"mapped_levels": len(mapping), "skipped_groups": skipped}


def evaluate_targets(
    parsed, mixed_levels, transitions, mixing, lower_map: dict[int, int],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    mc = {level.index: level for level in parsed.levels}
    rows = []
    admitted: dict[str, int] = {}
    for state_id, mc_index in TARGETS:
        level = mc[mc_index]
        fac_config = mcelroy_config_to_fac(level.configuration)
        two_j = int(round(level.j_value * 2))
        mc_family: dict[str, float] = defaultdict(float)
        mc_detailed: dict[int, float] = defaultdict(float)
        mc_total = 0.0
        for transition in parsed.transitions:
            if transition.upper_index != mc_index or transition.einstein_a_s <= 0:
                continue
            lower = mc[transition.lower_index]
            lower_config = mcelroy_config_to_fac(lower.configuration)
            if lower_config is not None:
                mc_family[norm_config(lower_config)] += float(transition.einstein_a_s)
            mc_detailed[transition.lower_index] += float(transition.einstein_a_s)
            mc_total += float(transition.einstein_a_s)
        expected_basis = norm_config(fac_config) if fac_config else None
        candidates = sorted(
            [
                item for item in mixed_levels.values()
                if item["configuration"] == fac_config and item["two_j"] == two_j
                and item["parity"] == level.parity
            ],
            key=lambda item: item["energy_eV"],
        )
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
            family: dict[str, float] = defaultdict(float)
            detailed: dict[int, float] = defaultdict(float)
            total_a = 0.0
            for transition in transitions:
                if transition["upper_index"] != index or transition["a_s"] <= 0:
                    continue
                lower = mixed_levels.get(int(transition["lower_index"]))
                if lower is None:
                    continue
                family[norm_config(lower["configuration"])] += float(transition["a_s"])
                mapped_lower = lower_map.get(int(transition["lower_index"]))
                if mapped_lower is not None:
                    detailed[mapped_lower] += float(transition["a_s"])
                total_a += float(transition["a_s"])
            ratio = total_a / mc_total if mc_total > 0 else None
            energy_offset = float(candidate["energy_eV"]) - (
                IONIZATION_LIMIT_EV + float(level.excitation_energy_eV)
            )
            family_cos = cosine(mc_family, family)
            detailed_cos = cosine(mc_detailed, detailed)
            qualifies = bool(
                purity >= IDENTITY_CRITERIA["minimum_mixing_purity"]
                and family_cos >= IDENTITY_CRITERIA["minimum_e1_branch_family_cosine"]
                and detailed_cos >= IDENTITY_CRITERIA["minimum_e1_detailed_cosine"]
                and ratio is not None
                and IDENTITY_CRITERIA["total_a_ratio_min"]
                <= ratio <= IDENTITY_CRITERIA["total_a_ratio_max"]
                and abs(energy_offset)
                <= IDENTITY_CRITERIA["maximum_abs_energy_offset_eV"]
            )
            candidate_rows.append({
                "mixed_fac_index": index,
                "mixed_energy_eV": float(candidate["energy_eV"]),
                "mixing_purity": purity,
                "e1_branch_family_cosine": family_cos,
                "e1_detailed_cosine_mapped_lower": detailed_cos,
                "mapped_lower_branch_count": len(detailed),
                "total_a_s-1": total_a,
                "mc_total_a_s-1": mc_total,
                "total_a_ratio_mixed_over_mc": ratio,
                "energy_offset_vs_mc_plus_ion_limit_eV": energy_offset,
                "qualifies_identity": qualifies,
            })
        qualifying = [row for row in candidate_rows if row["qualifies_identity"]]
        status = (
            "admitted_research_identity" if len(qualifying) == 1
            else "unresolved_ambiguous_candidates"
        )
        chosen = int(qualifying[0]["mixed_fac_index"]) if len(qualifying) == 1 else None
        if chosen is not None:
            admitted[state_id] = chosen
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
            "identity_status": status,
            "admitted_fac_index": chosen,
        })
    return rows, {"criteria": IDENTITY_CRITERIA, "admitted_states": admitted}


def analyze_ci(
    ci_path: Path, mixed_levels: dict[int, dict[str, Any]], admitted: dict[str, int],
) -> dict[str, Any]:
    blocks = parse_fac_rate_table(ci_path)
    target_uppers = {index: state_id for state_id, index in admitted.items()}
    records = []
    positive_processes = 0
    for upper_index, state_id in sorted(target_uppers.items()):
        target_blocks = [block for block in blocks if int(block["upper_index"]) == upper_index]
        branch_rows = []
        for block in target_blocks:
            lower_index = int(block["lower_index"])
            temps = tuple(round(float(row[0]), 6) for row in block["rows"])
            validate_ci_temperatures(
                temps, f"lower {lower_index} upper {upper_index}",
            )
            lower_level = mixed_levels[lower_index]
            upper_level = mixed_levels[upper_index]
            lower_g = int(lower_level["two_j"]) + 1
            upper_g = int(upper_level["two_j"]) + 1
            printed = np.asarray([float(row[2]) for row in block["rows"]], dtype=np.float64)
            if np.any(printed < 0.0):
                status = "rejected_negative_rate"
                ci_values = tbr_values = None
            else:
                ci_values = [float(value) * 1.0e-16 for value in printed]
                threshold = float(block["threshold_eV"])
                if any(value > 0.0 for value in ci_values):
                    status = "computed_positive"
                    tbr_values = [
                        float(three_body_from_ionization(
                            ci_rate, temp, ionization_energy_eV=threshold,
                            neutral_statistical_weight=lower_g,
                            ion_statistical_weight=upper_g,
                        ))
                        for ci_rate, temp in zip(ci_values, TE_GRID, strict=True)
                    ]
                    positive_processes += 1
                else:
                    status = "computed_zero_printed"
                    tbr_values = None
            branch_rows.append({
                "lower_fac_index": lower_index,
                "lower_configuration": lower_level["configuration"],
                "threshold_eV": float(block["threshold_eV"]),
                "status": status,
                "ci_rates_m3_s": ci_values,
                "tbr_rates_m6_s": tbr_values,
            })
        records.append({
            "state_id": state_id,
            "upper_fac_index": upper_index,
            "branch_count": len(branch_rows),
            "positive_count": sum(1 for row in branch_rows if row["status"] == "computed_positive"),
            "blocks": branch_rows,
        })
    return {
        "block_count": len(blocks),
        "positive_process_count": positive_processes,
        "target_records": records,
    }


def analyze_rr(rr_root: Path, target_indices: set[int]) -> dict[str, Any]:
    master = master_grid()
    maps = []
    fragments = []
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
            "segment": index, "rr_sha256": sha256_file(path),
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
        threshold_values = [float(block_map[key]["threshold_eV"]) for block_map in maps]
        if max(threshold_values) - min(threshold_values) > 1.0e-9:
            raise ValueError(f"RR threshold mismatch across windows for {key}")
        thresholds[key] = threshold_values[0]
        values = []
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
    return {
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
        "target_channels": [
            {
                "lower_fac_index": int(item["lower_index"]),
                "upper_fac_index": int(item["upper_index"]),
                "threshold_eV": float(item["threshold_eV"]),
                "rates_m3_s": item["rate_coefficients_m3_s"],
                "quality": item["quality"],
            }
            for item in target_results
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ci-root", type=Path, default=Path("outputs/r4-9/fac-expanded-ci"))
    parser.add_argument("--rr-root", type=Path, default=Path("outputs/r4-9/fac-expanded-rr"))
    parser.add_argument("--tr-root", type=Path, default=Path("outputs/r4-9/fac-expanded-tr"))
    parser.add_argument(
        "--out", type=Path, default=Path("outputs/r4-9/mixed-charge-identity.json"),
    )
    args = parser.parse_args()
    lev_path = args.ci_root / "mixed.lev"
    mix_path = args.ci_root / "mixed.mix"
    ci_path = args.ci_root / "mixed.cir"
    tr_path = args.tr_root / "mixed.tr"
    levels_list = parse_fac_levels(lev_path)
    levels = {int(item["index"]): item for item in levels_list}
    rr_tables = {
        f"rr_seg{index}": parse_fac_levels(args.rr_root / f"seg{index}" / "mixed.lev")
        for index in range(3)
    }
    tr_levels = parse_fac_levels(args.tr_root / "mixed.lev")
    level_identity = verify_level_tables({
        "ci": levels_list, **rr_tables, "tr": tr_levels,
    })
    mixing = parse_expanded_mixing(mix_path)
    transitions = parse_fac_transition_table(tr_path)
    parsed, raw_sha = load_parsed_source(default_raw_path())
    lower_map, mc_low_count, lower_meta = build_detailed_lower_mapping(parsed, levels)
    identity_rows, identity_meta = evaluate_targets(
        parsed, levels, transitions, mixing, lower_map,
    )
    admitted = identity_meta["admitted_states"]
    if admitted != EXPECTED_ADMITTED:
        raise ValueError(
            f"expanded identity admission changed: found {admitted}, "
            f"expected {EXPECTED_ADMITTED}"
        )
    ci_summary = analyze_ci(ci_path, levels, admitted)
    rr_summary = analyze_rr(args.rr_root, set(admitted.values()))
    result = {
        "schema_version": "r4.9-mixed-charge-identity/1",
        "scope": (
            "Expanded mixed-charge FAC structure identity disambiguation for "
            "L017/L046/L047 and CI/TBR/RR research evidence; no CR model admission."
        ),
        "research_only": True,
        "production_admission": False,
        "raw_adf04_sha256": raw_sha,
        "cross_run_level_identity": level_identity,
        "fac_evidence": {
            "ci_root": args.ci_root.as_posix(),
            "rr_root": args.rr_root.as_posix(),
            "tr_root": args.tr_root.as_posix(),
            "lev_sha256": sha256_file(lev_path),
            "mix_sha256": sha256_file(mix_path),
            "ci_sha256": sha256_file(ci_path),
            "transition_sha256": sha256_file(tr_path),
            "level_count": len(levels_list),
            "fac_input_script_sha256": sha256_file(
                Path(__file__).with_name("fac_inputs") / "r49_mixed_charge_expanded.py"
            ),
        },
        "lower_level_mapping": {
            "mc_low_level_count": mc_low_count,
            **lower_meta,
        },
        "identity_criteria": identity_meta["criteria"],
        "identity_evidence": identity_rows,
        "admitted_identity_states": [
            {
                "state_id": state_id,
                "fac_index": index,
            }
            for state_id, index in sorted(admitted.items())
        ],
        "ci_tbr": ci_summary,
        "rr": rr_summary,
        "admission_note": (
            "L046 and L047 satisfy the strict research identity criteria in the expanded "
            "basis; CI/TBR/RR rates are computed as research evidence but remain "
            "unadmitted to any CR model pending independent review."
        ),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, allow_nan=False)
    print(json.dumps({
        "admitted": admitted,
        "identity_status": {row["state_id"]: row["identity_status"] for row in identity_rows},
        "ci_positive": ci_summary["positive_process_count"],
        "rr_blocks": rr_summary["block_count"],
        "rr_quality": rr_summary["integration_quality_passed_count"],
        "rr_overlap": [row["max_relative_difference"] for row in rr_summary["overlap_checks"]],
    }, indent=2))


if __name__ == "__main__":
    main()
