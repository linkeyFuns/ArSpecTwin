"""R4.7 WP3: E1-fingerprint state identity and minimal Ar II cross-charge closure.

Uses the retained R4.3 expanded FAC Ar II/Ar III calculation and the MC2024
ADF04 transitions as read-only evidence. Identity is admitted only when the
configuration mixing purity, E1 branching fingerprint and total A magnitude
agree for a unique candidate. Admitted states receive Ar II <-> Ar III CI/TBR
process definitions from the retained FAC tables; RR blocks are audited and
rejected if their integration grid fails the strict quality gate. Ar I <-> Ar II
processes require a new mixed-charge FAC structure and remain explicitly
not computed (never represented as zero rates).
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
    parse_fac_rate_table,
    parse_fac_rr_table,
    parse_fac_transition_table,
    rr_maxwellian_rates,
)
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.mcelroy_product import default_raw_path, load_parsed_source
from arspectwin.kinetics.three_body_balance import three_body_from_ionization

TE_GRID = tuple(round(1.0 + 0.25 * i, 2) for i in range(15))
TARGETS = (
    ("ArII:MC2024:L017", 17),
    ("ArII:MC2024:L018", 18),
    ("ArII:MC2024:L047", 47),
    ("ArII:MC2024:L046", 46),
)
ADMITTED_STATE_IDS = {
    16: "ArII:MC2024:L017",
    45: "ArII:MC2024:L047",
    44: "ArII:MC2024:L046",
}
FINAL_INDICES = (511, 512, 513, 514, 515)
FINAL_TO_AR3 = {
    511: "ArIII:T01", 512: "ArIII:T02", 513: "ArIII:T03",
    514: "ArIII:T04", 515: "ArIII:T05",
}
SOURCE_ID = "r47-fac-1.1.5-ar2-cross-charge"
CONFIG_MAP = {
    "3s23p5": "3p5",
    "3s3p6": "3s1",
    "3s23p43d": "3p4.3d1",
    "3s23p44s": "3p4.4s1",
    "3s23p44p": "3p4.4p1",
    "3s23p44d": "3p4.4d1",
    "3s23p45s": "3p4.5s1",
    "3s23p44f": "3p4.4f1",
}
IDENTITY_CRITERIA = {
    "minimum_configuration_mixing_purity": 0.90,
    "minimum_e1_branch_fraction_cosine": 0.85,
    "fac_over_mc_total_a_min": 0.50,
    "fac_over_mc_total_a_max": 2.00,
    "maximum_abs_energy_offset_eV": 1.30,
}


def parse_expanded_levels(path: Path) -> dict[int, dict[str, Any]]:
    levels: dict[int, dict[str, Any]] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.split()
        if len(parts) < 8 or not parts[0].isdigit() or parts[1] != "-1":
            continue
        try:
            index = int(parts[0])
            levels[index] = {
                "index": index,
                "energy_eV": float(parts[2]),
                "parity_code": int(parts[3]),
                "parity": "even" if int(parts[3]) == 0 else "odd",
                "two_j": int(parts[5]),
                "configuration": parts[7],
                "tail": " ".join(parts[8:]),
            }
        except ValueError:
            continue
    return levels


def parse_expanded_mixing(path: Path) -> dict[int, dict[str, Any]]:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    split = next(i for i, line in enumerate(lines) if "Mixing Coefficients" in line)
    labels: dict[tuple[int, int, int, int], tuple[str, str]] = {}
    for line in lines[1:split]:
        if line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) < 10:
            continue
        try:
            key = (int(parts[0]), int(parts[1]), int(parts[2]), int(parts[3]))
        except ValueError:
            continue
        labels[key] = (parts[-2].replace(".", ""), parts[-1])
    eigen: dict[int, dict[str, Any]] = {}
    current: int | None = None
    for line in lines[split + 1:]:
        if line.startswith("#"):
            parts = line.split()
            if len(parts) >= 7:
                current = int(parts[1])
                eigen[current] = {
                    "block": int(parts[2]),
                    "parity": int(parts[3]),
                    "J": int(parts[4]),
                    "energy_eV": float(parts[6]),
                    "components": {},
                }
            continue
        parts = line.split()
        if current is None or len(parts) < 10:
            continue
        try:
            local = int(parts[5])
            coefficient = float(parts[-2])
        except ValueError:
            continue
        entry = eigen[current]
        key = (entry["block"], entry["parity"], entry["J"], local)
        if key in labels:
            config, label = labels[key]
            entry["components"][f"{config}|{label}"] = coefficient
    return eigen


def mcelroy_config_to_fac(configuration: str) -> str | None:
    compact = configuration.replace(" ", "")
    prefix = compact.split("(", 1)[0]
    return CONFIG_MAP.get(prefix)


def build_low_level_mapping(
    parsed, fac_levels: dict[int, dict[str, Any]],
) -> tuple[dict[int, int], dict[str, Any]]:
    mc_groups: dict[tuple[str, int, str], list[Any]] = defaultdict(list)
    fac_groups: dict[tuple[str, int, str], list[dict[str, Any]]] = defaultdict(list)
    for level in parsed.levels:
        if level.index > 52:
            continue
        fac_config = mcelroy_config_to_fac(level.configuration)
        if fac_config is None:
            continue
        mc_groups[(fac_config, int(round(level.j_value * 2)), level.parity)].append(level)
    for item in fac_levels.values():
        if item["index"] > 130:
            continue
        key = (item["configuration"], item["two_j"], item["parity"])
        fac_groups[key].append(item)
    mapping: dict[int, int] = {}
    skipped = []
    for key, mc_list in sorted(mc_groups.items()):
        fac_list = fac_groups.get(key, [])
        if len(mc_list) != len(fac_list):
            skipped.append({
                "configuration_2J_parity": list(key),
                "mc_count": len(mc_list),
                "fac_count": len(fac_list),
            })
            continue
        for mc_level, fac_level in zip(
            sorted(mc_list, key=lambda item: item.excitation_energy_eV),
            sorted(fac_list, key=lambda item: item["energy_eV"]),
            strict=True,
        ):
            mapping[mc_level.index] = fac_level["index"]
    return mapping, {
        "mapped_mc_levels": len(mapping),
        "skipped_ambiguous_groups": skipped,
    }


def cosine_similarity(left: dict[int, float], right: dict[int, float]) -> float:
    keys = set(left) | set(right)
    numerator = sum(left.get(key, 0.0) * right.get(key, 0.0) for key in keys)
    left_norm = math.sqrt(sum(value * value for value in left.values()))
    right_norm = math.sqrt(sum(value * value for value in right.values()))
    return numerator / (left_norm * right_norm) if left_norm and right_norm else 0.0


def evaluate_identity(
    parsed, fac_levels, transitions, mixing, low_map,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows = []
    for state_id, mc_index in TARGETS:
        level = next(item for item in parsed.levels if item.index == mc_index)
        fac_config = mcelroy_config_to_fac(level.configuration)
        expected_basis_config = fac_config.replace(".", "") if fac_config else None
        two_j = int(round(level.j_value * 2))
        candidates = [
            item for item in fac_levels.values()
            if item["configuration"] == fac_config and item["two_j"] == two_j
            and item["parity"] == level.parity
        ]
        candidates.sort(key=lambda item: abs(item["energy_eV"] - level.excitation_energy_eV))
        mc_branches: dict[int, float] = {}
        for transition in parsed.transitions:
            if transition.upper_index != mc_index or transition.einstein_a_s <= 0:
                continue
            if transition.lower_index in low_map:
                mc_branches[low_map[transition.lower_index]] = (
                    mc_branches.get(low_map[transition.lower_index], 0.0)
                    + float(transition.einstein_a_s)
                )
        mc_total_a = math.fsum(mc_branches.values())
        candidate_rows = []
        for candidate in candidates:
            index = int(candidate["index"])
            eigen = mixing.get(index)
            components = eigen["components"] if eigen else {}
            total_weight = math.fsum(value * value for value in components.values())
            config_purity = (
                math.fsum(
                    value * value for key, value in components.items()
                    if key.split("|", 1)[0] == expected_basis_config
                ) / total_weight
                if total_weight > 0 else 0.0
            )
            top_components = sorted(
                components.items(), key=lambda item: -item[1] * item[1],
            )[:4]
            fac_branches: dict[int, float] = {}
            for transition in transitions:
                if transition["upper_index"] != index or transition["a_s"] <= 0:
                    continue
                if transition["lower_index"] in low_map.values():
                    fac_branches[transition["lower_index"]] = (
                        fac_branches.get(transition["lower_index"], 0.0)
                        + float(transition["a_s"])
                    )
            fac_total_a = math.fsum(fac_branches.values())
            total_a_ratio = fac_total_a / mc_total_a if mc_total_a > 0 else None
            cosine = cosine_similarity(mc_branches, fac_branches)
            energy_offset = float(candidate["energy_eV"]) - float(level.excitation_energy_eV)
            qualifies = bool(
                config_purity >= IDENTITY_CRITERIA["minimum_configuration_mixing_purity"]
                and cosine >= IDENTITY_CRITERIA["minimum_e1_branch_fraction_cosine"]
                and total_a_ratio is not None
                and IDENTITY_CRITERIA["fac_over_mc_total_a_min"]
                <= total_a_ratio <= IDENTITY_CRITERIA["fac_over_mc_total_a_max"]
                and abs(energy_offset)
                <= IDENTITY_CRITERIA["maximum_abs_energy_offset_eV"]
            )
            candidate_rows.append({
                "fac_index": index,
                "fac_energy_eV": float(candidate["energy_eV"]),
                "energy_offset_fac_minus_mc_eV": energy_offset,
                "fac_two_j": int(candidate["two_j"]),
                "fac_parity": candidate["parity"],
                "configuration_mixing_purity": config_purity,
                "top_mixing_components": [
                    {"component": key, "weight": value * value / total_weight}
                    for key, value in top_components
                ],
                "mc_mapped_branch_count": len(mc_branches),
                "mc_total_a_s-1": mc_total_a,
                "fac_mapped_branch_count": len(fac_branches),
                "fac_total_a_s-1": fac_total_a,
                "fac_over_mc_total_a_ratio": total_a_ratio,
                "e1_branch_fraction_cosine": cosine,
                "qualifies_identity": qualifies,
            })
        qualifying = [row for row in candidate_rows if row["qualifies_identity"]]
        status = (
            "admitted_research_identity" if len(qualifying) == 1
            else "unresolved_ambiguous_candidates"
        )
        rows.append({
            "state_id": state_id,
            "mcelroy_index": mc_index,
            "configuration": level.configuration,
            "term": level.term,
            "j_value": level.j_value,
            "energy_eV": level.excitation_energy_eV,
            "expected_fac_configuration": fac_config,
            "candidate_count": len(candidate_rows),
            "candidates": candidate_rows,
            "identity_status": status,
            "admitted_fac_index": qualifying[0]["fac_index"] if len(qualifying) == 1 else None,
        })
    expected_admitted = set(ADMITTED_STATE_IDS)
    found = {
        row["admitted_fac_index"] for row in rows
        if row["identity_status"] == "admitted_research_identity"
    }
    if found != expected_admitted:
        raise ValueError(f"identity admission set changed: found {sorted(found)}")
    return rows, IDENTITY_CRITERIA


def resolved_admitted_states(identity_rows: list[dict[str, Any]]) -> dict[int, str]:
    """Single source of truth for admitted FAC index -> frozen state identity."""
    mapping: dict[int, str] = {}
    for row in identity_rows:
        if row.get("identity_status") != "admitted_research_identity":
            continue
        fac_index = row.get("admitted_fac_index")
        if fac_index is None:
            raise ValueError(f"admitted identity has no FAC index: {row['state_id']}")
        if fac_index in mapping:
            raise ValueError(f"duplicate admitted FAC index {fac_index}")
        mapping[int(fac_index)] = str(row["state_id"])
    return mapping


def interpolate_loglog(
    source_grid: tuple[float, ...], values: np.ndarray, target: tuple[float, ...],
) -> list[float]:
    x = np.log(np.asarray(source_grid, dtype=np.float64))
    y = np.log(np.maximum(np.asarray(values, dtype=np.float64), 1.0e-300))
    result = np.exp(np.interp(np.log(np.asarray(target, dtype=np.float64)), x, y))
    return [float(value) for value in result]


def assemble_processes(
    fac_levels: dict[int, dict[str, Any]],
    cir_blocks: list[dict[str, Any]],
    rr_blocks: list[dict[str, Any]],
    admitted_states: dict[int, str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    cir_by_pair = {
        (int(block["lower_index"]), int(block["upper_index"])): block
        for block in cir_blocks
    }
    rr_by_pair = {
        (int(block["lower_index"]), int(block["upper_index"])): block
        for block in rr_blocks
    }
    processes: list[dict[str, Any]] = []
    state_records: list[dict[str, Any]] = []
    rr_audit: dict[str, Any] = {}
    for fac_index, state_id in sorted(admitted_states.items()):
        state_level = fac_levels[fac_index]
        lower_g = int(state_level["two_j"]) + 1
        ci_branches = []
        rr_branches = {}
        for final_index in FINAL_INDICES:
            ar3_id = FINAL_TO_AR3[final_index]
            final_level = fac_levels[final_index]
            upper_g = int(final_level["two_j"]) + 1
            block = cir_by_pair.get((fac_index, final_index))
            if block is None:
                ci_branches.append({
                    "final_fac_index": final_index, "ar3_state": ar3_id,
                    "status": "uncomputed_no_FAC_block", "ci_rate_m3_s": None,
                    "tbr_rate_m6_s": None,
                })
            else:
                temps = tuple(round(float(row[0]), 6) for row in block["rows"])
                printed = np.asarray([float(row[2]) for row in block["rows"]], dtype=np.float64)
                if np.any(printed < 0.0):
                    status = "rejected_negative_rate"
                    ci_values = tbr_values = None
                else:
                    rates = printed * 1.0e-16
                    ci_values = interpolate_loglog(temps, rates, TE_GRID)
                    threshold = float(block["threshold_eV"])
                    tbr_values = [
                        float(three_body_from_ionization(
                            ci_rate, temp,
                            ionization_energy_eV=threshold,
                            neutral_statistical_weight=lower_g,
                            ion_statistical_weight=upper_g,
                        ))
                        for ci_rate, temp in zip(ci_values, TE_GRID, strict=True)
                    ]
                    status = "computed_positive" if any(value > 0 for value in ci_values) else (
                        "computed_zero_printed"
                    )
                ci_branches.append({
                    "final_fac_index": final_index, "ar3_state": ar3_id,
                    "status": status,
                    "threshold_eV": float(block["threshold_eV"]),
                    "lower_degeneracy": lower_g, "upper_degeneracy": upper_g,
                    "ci_rate_m3_s": ci_values, "tbr_rate_m6_s": tbr_values,
                    "cir_sha256": None,
                })
                if (
                    ci_values is not None and tbr_values is not None
                    and status == "computed_positive"
                ):
                    processes.append({
                        "process_id": f"r47fac:ion:{state_id}->{ar3_id}",
                        "from_level_id": state_id, "to_level_id": ar3_id,
                        "kind": "ionization", "quantity": "maxwellian_rate",
                        "unit": "m3/s", "axis": "electron_temperature_eV",
                        "grid_eV": list(TE_GRID), "values": ci_values,
                        "source_id": SOURCE_ID,
                        "threshold_eV": float(block["threshold_eV"]),
                    })
                    processes.append({
                        "process_id": f"r47fac:tbr:{ar3_id}->{state_id}",
                        "from_level_id": ar3_id, "to_level_id": state_id,
                        "kind": "recombination", "quantity": "maxwellian_three_body_rate",
                        "unit": "m6/s", "recombination_mechanism": "three_body",
                        "axis": "electron_temperature_eV",
                        "grid_eV": list(TE_GRID), "values": tbr_values,
                        "source_id": SOURCE_ID,
                        "threshold_eV": float(block["threshold_eV"]),
                    })
            rr_block = rr_by_pair.get((fac_index, final_index))
            if rr_block is None:
                rr_branches[ar3_id] = {
                    "status": "uncomputed_no_FAC_block", "rates_m3_s": None,
                }
            else:
                results = rr_maxwellian_rates([rr_block], list(TE_GRID))
                item = results[0]
                rr_branches[ar3_id] = {
                    "status": "rejected_integration_quality",
                    "integration_quality_passed": item["quality"]["integration_quality_passed"],
                    "rates_m3_s_diagnostic": item["rate_coefficients_m3_s"],
                    "quadrature_relative_difference": [
                        diag["quadrature_relative_difference"]
                        for diag in item["quality"]["temperatures"]
                    ],
                    "low_tail_fraction_bound": [
                        diag["low_tail_fraction_bound"]
                        for diag in item["quality"]["temperatures"]
                    ],
                    "row_count": int(item["quality"]["row_count"]),
                    "admitted": False,
                }
        rr_audit[state_id] = rr_branches
        state_records.append({
            "state_id": state_id,
            "fac_index": fac_index,
            "fac_configuration": state_level["configuration"],
            "fac_two_j": state_level["two_j"],
            "fac_energy_eV": state_level["energy_eV"],
            "ci_tbr_branches": ci_branches,
            "rr_diagnostic_branches": rr_branches,
        })
    return processes, state_records, rr_audit


def analyze(fac_root: Path, out: Path) -> dict[str, Any]:
    parsed, raw_sha = load_parsed_source(default_raw_path())
    lev_path = fac_root / "expanded.lev"
    mix_path = fac_root / "expanded.mix"
    cir_path = fac_root / "expanded.cir"
    rr_path = fac_root / "expanded.rr"
    tr_path = Path("outputs/r4-3-fac/radiative/expanded.tr")
    fac_levels = parse_expanded_levels(lev_path)
    mixing = parse_expanded_mixing(mix_path)
    transitions = parse_fac_transition_table(tr_path)
    cir_blocks = parse_fac_rate_table(cir_path)
    rr_blocks = parse_fac_rr_table(rr_path)
    low_map, mapping_meta = build_low_level_mapping(parsed, fac_levels)
    identity_rows, criteria = evaluate_identity(
        parsed, fac_levels, transitions, mixing, low_map,
    )
    admitted_states = resolved_admitted_states(identity_rows)
    if admitted_states != ADMITTED_STATE_IDS:
        raise ValueError(
            f"admitted identity mapping changed: found {admitted_states}, "
            f"expected {ADMITTED_STATE_IDS}"
        )
    processes, state_records, rr_audit = assemble_processes(
        fac_levels, cir_blocks, rr_blocks, admitted_states,
    )
    # Verify expanded transition energies are consistent with expanded levels.
    max_energy_mismatch = 0.0
    for transition in transitions:
        upper = fac_levels.get(int(transition["upper_index"]))
        lower = fac_levels.get(int(transition["lower_index"]))
        if upper is None or lower is None:
            continue
        expected = float(upper["energy_eV"]) - float(lower["energy_eV"])
        max_energy_mismatch = max(
            max_energy_mismatch, abs(float(transition["energy_eV"]) - expected),
        )
    result = {
        "schema_version": "r4.7-cross-charge-closure/1",
        "scope": (
            "Research-only Ar II state identity and Ar II <-> Ar III cross-charge "
            "closure from retained FAC 1.1.5 evidence; no model admission."
        ),
        "research_only": True,
        "production_admission": False,
        "raw_adf04_sha256": raw_sha,
        "fac_evidence": {
            "root": fac_root.as_posix(),
            "lev_sha256": sha256_file(lev_path),
            "mix_sha256": sha256_file(mix_path),
            "cir_sha256": sha256_file(cir_path),
            "rr_sha256": sha256_file(rr_path),
            "transition_sha256": sha256_file(tr_path),
            "level_count": len(fac_levels),
            "ci_block_count": len(cir_blocks),
            "rr_block_count": len(rr_blocks),
            "max_transition_energy_mismatch_eV": max_energy_mismatch,
        },
        "low_level_mapping": mapping_meta,
        "identity_criteria": criteria,
        "identity_evidence": identity_rows,
        "admitted_identity_states": [
            {
                "fac_index": fac_index,
                "state_id": state_id,
                "mc_index": next(
                    row["mcelroy_index"] for row in identity_rows
                    if row["state_id"] == state_id
                    and row["identity_status"] == "admitted_research_identity"
                ),
            }
            for fac_index, state_id in sorted(admitted_states.items())
        ],
        "admitted_process_count": len(processes),
        "admitted_processes": processes,
        "state_cross_charge_records": state_records,
        "rr_quality_audit": {
            state_id: {
                "status": "computed_diagnostic_not_admitted",
                "reason": (
                    "Retained expanded RR blocks have only 6 rows starting at "
                    "0.4355 eV electron energy; strict quadrature and low-tail "
                    "gates reject them for model admission."
                ),
                "branches": branches,
            }
            for state_id, branches in rr_audit.items()
        },
        "uncomputed_cross_charge_directions": {
            "ar1_ar2_ionization": {
                "status": "not_computed_requires_new_mixed_charge_fac_ci",
                "reason": (
                    "No retained FAC calculation couples Ar I bound groups to Ar II "
                    "excited 3d/4p targets; the retained expanded table is Ar II -> Ar III."
                ),
            },
            "ar1_ar2_three_body_recombination": {
                "status": "not_computed_depends_on_ar1_ar2_ionization",
                "reason": (
                    "TBR inverse requires the state-resolved Ar I -> Ar II ionization "
                    "cross sections; not replaced with zero."
                ),
            },
            "ar1_ar2_radiative_recombination": {
                "status": "not_computed_requires_new_bound_ar1_free_ar2_structure",
                "reason": (
                    "Retained RR table is Ar III free -> Ar II bound; Ar I bound <- "
                    "Ar II excited free requires a new mixed-charge structure."
                ),
            },
            "dielectronic_recombination": {
                "status": "not_computed_no_reliable_state_resolved_source",
                "reason": (
                    "No state-resolved Ar I doubly-excited autoionizing channel with "
                    "verified identity mapping is retained for these states."
                ),
            },
        },
        "source_record_fields": {
            "source_id": SOURCE_ID,
            "source_version": "FAC 1.1.5 retained expanded Ar II/Ar III identity and CI tables",
            "license_status": "unknown",
        },
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, allow_nan=False)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fac-root", type=Path, default=Path("outputs/r4-3-fac/expanded"))
    parser.add_argument("--out", type=Path, default=Path("outputs/r4-7/cross-charge-closure.json"))
    args = parser.parse_args()
    result = analyze(args.fac_root, args.out)
    print(json.dumps({
        "admitted_states": result["admitted_identity_states"],
        "admitted_processes": result["admitted_process_count"],
        "lev_count": result["fac_evidence"]["level_count"],
        "transition_energy_mismatch": result["fac_evidence"]["max_transition_energy_mismatch_eV"],
    }, indent=2))


if __name__ == "__main__":
    main()
