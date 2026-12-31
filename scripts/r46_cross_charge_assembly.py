"""Audit state-resolved cross-charge mapping for high-contribution Ar II states.

Uses the existing R4.3 expanded FAC calculation as read-only evidence. A state is
admitted only when configuration, parity, total J and LS-term mixing evidence are
unambiguous. Candidate-level diagnostics are recorded separately and never enter
a model when the identity is ambiguous. RR/DR directions not covered by the
available FAC basis are recorded as not computed, not as zero rates.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub.fac_backend import parse_fac_rate_table
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.mcelroy_product import default_raw_path, load_parsed_source
from arspectwin.kinetics.three_body_balance import three_body_from_ionization

TARGETS = (
    "ArII:MC2024:L018",
    "ArII:MC2024:L017",
    "ArII:MC2024:L047",
    "ArII:MC2024:L046",
)
DEFERRED = (
    "ArII:MC2024:L027",
    "ArII:MC2024:L025",
)
FINAL_INDICES = (511, 512, 513, 514, 515)
ARII_FINALS = (
    "ArIII:T01", "ArIII:T02", "ArIII:T03", "ArIII:T04", "ArIII:T05",
)


def fac_config_for_mc2024(configuration: str) -> str | None:
    compact = configuration.replace(" ", "")
    mapping = {
        "3s23p43d": "3p4.3d1",
        "3s23p44p": "3p4.4p1",
        "3s23p44d": "3p4.4d1",
        "3s23p45s": "3p4.5s1",
        "3s23p44s": "3p4.4s1",
        "3s23p44f": "3p4.4f1",
    }
    for prefix, fac_config in mapping.items():
        if compact.startswith(prefix):
            return fac_config
    return None


def parse_fac_levels(path: Path) -> dict[int, dict[str, Any]]:
    levels: dict[int, dict[str, Any]] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.split()
        if len(parts) < 8 or not parts[0].isdigit():
            continue
        try:
            levels[int(parts[0])] = {
                "index": int(parts[0]),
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


def match_ar3_finals(fac_levels: dict[int, dict[str, Any]]) -> dict[int, str]:
    finals = [fac_levels[index] for index in FINAL_INDICES if index in fac_levels]
    if len(finals) != len(ARII_FINALS):
        raise ValueError("expanded FAC output must contain five Ar III 3p4 final levels")
    ordered = sorted(finals, key=lambda item: (item["energy_eV"], item["two_j"]))
    if [item["two_j"] for item in ordered] != [4, 2, 0, 4, 0]:
        raise ValueError("unexpected Ar III final 2J energy ordering")
    mapping: dict[int, str] = {}
    for level, sid in zip(ordered, ARII_FINALS, strict=True):
        mapping[level["index"]] = sid
    return mapping


def map_targets(
    parsed_levels: dict[int, Any], fac_levels: dict[int, dict[str, Any]],
) -> list[dict[str, Any]]:
    rows = []
    for state_id in TARGETS:
        index = int(state_id.rsplit("L", 1)[1])
        source = parsed_levels[index]
        fac_config = fac_config_for_mc2024(str(source.configuration))
        two_j = int(round(float(source.j_value) * 2))
        expected_parity = (
            "even" if fac_config and fac_config.endswith(("3d1", "4d1", "4s1", "5s1"))
            else "odd"
        )
        candidates = [
            item for item in fac_levels.values()
            if fac_config is not None and item["configuration"] == fac_config
            and item["two_j"] == two_j and item["parity"] == expected_parity
        ]
        target_energy = float(source.excitation_energy_eV)
        candidates.sort(key=lambda item: abs(item["energy_eV"] - target_energy))
        rows.append({
            "level_id": state_id,
            "mcelroy_index": index,
            "configuration": str(source.configuration),
            "term": str(source.term),
            "j_value": float(source.j_value),
            "energy_eV": float(source.excitation_energy_eV),
            "fac_configuration_expected": fac_config,
            "candidate_count": len(candidates),
            "candidates": [
                {
                    "fac_index": item["index"],
                    "fac_energy_eV": item["energy_eV"],
                    "energy_difference_FAC_minus_MC2024_eV": (
                        item["energy_eV"] - float(source.excitation_energy_eV)
                    ),
                    "fac_configuration": item["configuration"],
                    "two_j": item["two_j"],
                    "parity": item["parity"],
                }
                for item in candidates
            ],
            "identity_status": (
                "unresolved_LS_term_mixing_ambiguous_candidates"
                if len(candidates) != 1 else "single_configuration_J_candidate_requires_LS_evidence"
            ),
            "admitted": False,
        })
    return rows


def provisional_diagnostics(
    rows: list[dict[str, Any]],
    fac_levels: dict[int, dict[str, Any]],
    fac_cir_blocks: list[dict[str, Any]],
    final_mapping: dict[int, str],
) -> None:
    blocks_by_pair = {
        (int(block["lower_index"]), int(block["upper_index"])): block
        for block in fac_cir_blocks
    }
    for row in rows:
        nearest = row["candidates"][0] if row["candidates"] else None
        if nearest is None:
            row["provisional_diagnostic"] = {"status": "no_candidate"}
            continue
        lower = int(nearest["fac_index"])
        branches = []
        for upper_index in FINAL_INDICES:
            block = blocks_by_pair.get((lower, upper_index))
            if block is None:
                branches.append({
                    "fac_upper_index": upper_index,
                    "ar3_final": final_mapping.get(upper_index),
                    "status": "uncomputed_no_FAC_block",
                    "ci_rate_1eV_m3_s": None,
                    "tbr_rate_1eV_m6_s": None,
                })
                continue
            rows_at_1 = [values for values in block["rows"] if abs(float(values[0]) - 1.0) < 1e-12]
            if not rows_at_1:
                branches.append({
                    "fac_upper_index": upper_index,
                    "ar3_final": final_mapping.get(upper_index),
                    "status": "uncomputed_temperature_missing",
                    "ci_rate_1eV_m3_s": None,
                    "tbr_rate_1eV_m6_s": None,
                })
                continue
            ci_printed = float(rows_at_1[0][2])
            if ci_printed <= 0.0:
                status = "computed_zero_printed"
                ci_rate = 0.0
                tbr_rate = 0.0
            else:
                status = "computed_positive"
                ci_rate = ci_printed * 1.0e-16
                final_g = int(fac_levels[upper_index]["two_j"]) + 1
                lower_g = int(nearest["two_j"]) + 1
                tbr_rate = float(three_body_from_ionization(
                    ci_rate, 1.0,
                    ionization_energy_eV=float(block["threshold_eV"]),
                    neutral_statistical_weight=lower_g,
                    ion_statistical_weight=final_g,
                ))
            branches.append({
                "fac_upper_index": upper_index,
                "ar3_final": final_mapping.get(upper_index),
                "status": status,
                "threshold_eV": float(block["threshold_eV"]),
                "ci_rate_1eV_m3_s": ci_rate,
                "tbr_rate_1eV_m6_s": tbr_rate,
            })
        row["provisional_diagnostic"] = {
            "status": "unadmitted_provisional_nearest_candidate_only",
            "fac_index": lower,
            "fac_energy_eV": nearest["fac_energy_eV"],
            "energy_difference_eV": nearest["energy_difference_FAC_minus_MC2024_eV"],
            "ci_tbr_branches_at_1eV": branches,
            "positive_ci_branch_count": sum(
                1 for branch in branches if branch["status"] == "computed_positive"
            ),
            "rr": {
                "status": "not_computed_wrong_charge_direction",
                "reason": "expanded FAC RR output is Ar III -> Ar II excited; "
                "Ar II excited -> Ar I requires an Ar I bound-state target structure",
            },
            "dr": {
                "status": "not_computed_no_reliable_source",
                "reason": "no state-resolved Ar I doubly-excited autoionization channel "
                "with verified mapping exists in the retained FAC evidence",
            },
        }



def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fac-root", type=Path, default=Path("outputs/r4-3-fac/expanded"))
    parser.add_argument("--out", type=Path, default=Path("outputs/r4-6/cross-charge-audit.json"))
    args = parser.parse_args()
    parsed, raw_sha = load_parsed_source(default_raw_path())
    parsed_levels = {int(level.index): level for level in parsed.levels}
    fac_levels_path = args.fac_root / "expanded.lev"
    fac_cir_path = args.fac_root / "expanded.cir"
    fac_levels = parse_fac_levels(fac_levels_path)
    final_mapping = match_ar3_finals(fac_levels)
    rows = map_targets(parsed_levels, fac_levels)
    blocks = parse_fac_rate_table(fac_cir_path)
    provisional_diagnostics(rows, fac_levels, blocks, final_mapping)
    result = {
        "schema_version": "r4.6-cross-charge-audit/1",
        "raw_adf04_sha256": raw_sha,
        "fac_evidence": {
            "root": args.fac_root.as_posix(),
            "lev_sha256": sha256_file(fac_levels_path),
            "cir_sha256": sha256_file(fac_cir_path),
            "level_count_17e": len(fac_levels),
            "ci_block_count": len(blocks),
        },
        "selected_targets": list(TARGETS),
        "deferred_targets": [
            {"level_id": sid, "reason": "shared nearest FAC candidate with ~51x branch conflict; "
             "requires LSJ + E1 disambiguation before any calculation"}
            for sid in DEFERRED
        ],
        "targets": rows,
        "admitted_process_count": 0,
        "reason_not_admitted": (
            "No selected state has a unique configuration/J/parity/LS-term-resolved FAC "
            "identity in the retained expanded calculation; provisional branch diagnostics "
            "are retained for the next targeted FAC run with LSJ overlap evidence. "
            "RR/DR are recorded as not computed, not as zero rates."
        ),
        "status_taxonomy": {
            "unresolved_LS_term_mixing_ambiguous_candidates": (
                "configuration/2J/parity admits multiple FAC eigenstates; no admission"
            ),
            "uncomputed_no_FAC_block": "endpoint pair absent from FAC table; not zero",
            "computed_zero_printed": "FAC printed a zero branch on this grid",
            "not_computed_wrong_charge_direction": (
                "available RR table has the wrong charge direction"
            ),
            "not_computed_no_reliable_source": "no retained state-resolved DR source",
        },
        "research_only": True,
        "production_admission": False,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as output:
        json.dump(result, output, indent=2, allow_nan=False)


if __name__ == "__main__":
    main()
