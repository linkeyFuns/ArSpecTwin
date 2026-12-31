"""Qualify neutral 4p identities before using mixed-charge FAC rates."""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from math import isclose, isfinite
from pathlib import Path
from typing import Any

from arspectwin.atomic.adf_parsers import fixed_configuration_parity
from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels, parse_fac_transition_table
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.three_body_balance import three_body_from_ionization
from arspectwin.schemas import AtomicLevel
from scripts.r47_cross_charge_closure import cosine_similarity
from scripts.r48_mixed_charge_closure import TE_GRID, verify_level_tables
from scripts.r49_mixed_charge_identity import (
    EXPECTED_ADMITTED,
    IDENTITY_CRITERIA,
    IONIZATION_LIMIT_EV,
)

FOUR_S = tuple(f"ArI:T{i:02d}" for i in range(2, 6))
FOUR_P = tuple(f"ArI:T{i:02d}" for i in range(6, 16))


def match_neutral_4p(
    dataset: AtomicKineticDataset, fac_levels: dict[int, dict[str, Any]], fac_lines: list[dict],
) -> tuple[dict[int, str], list[dict]]:
    levels = {level.level_id: level for level in dataset.snapshot.levels}
    anchors: dict[int, str] = {}
    for two_j in (0, 2, 4):
        reference = sorted(
            (levels[state] for state in FOUR_S if levels[state].degeneracy == two_j + 1),
            key=lambda level: level.energy_eV,
        )
        observed = sorted(
            (row for row in fac_levels.values() if row["configuration"] == "3p5.4s1"
             and row["two_j"] == two_j and row["parity"] == "odd"),
            key=lambda row: row["energy_eV"],
        )
        for level, row in zip(reference, observed, strict=True):
            if (fixed_configuration_parity(level.configuration) != row["parity"]
                    or abs(level.energy_eV - row["energy_eV"])
                    > IDENTITY_CRITERIA["maximum_abs_energy_offset_eV"]):
                raise ValueError(f"FAC 4s fingerprint anchor mismatch: {level.level_id}")
            anchors[row["index"]] = level.level_id
    if set(anchors.values()) != set(FOUR_S):
        raise ValueError("missing FAC 4s fingerprint anchor")

    fac_branches: dict[int, dict[str, float]] = defaultdict(dict)
    for line in fac_lines:
        lower = anchors.get(line["lower_index"])
        upper = line["upper_index"]
        if lower is None or fac_levels[upper]["configuration"] != "3p5.4p1":
            raise ValueError("unexpected transition in the neutral FAC E1 table")
        if lower in fac_branches[upper]:
            raise ValueError(f"duplicate FAC E1 branch: {upper} -> {lower}")
        fac_branches[upper][lower] = line["a_s"]
    reference_branches: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for line in dataset.snapshot.transitions:
        if line.lower_level_id in FOUR_S and line.upper_level_id in FOUR_P:
            reference_branches[line.upper_level_id][line.lower_level_id] += line.einstein_a_s

    rows = []
    for index, observed in sorted(fac_levels.items()):
        if observed["configuration"] != "3p5.4p1":
            continue
        matches = []
        for state in FOUR_P:
            level = levels[state]
            if level.degeneracy != observed["degeneracy"]:
                continue
            if fixed_configuration_parity(level.configuration) != observed["parity"]:
                continue
            branches = reference_branches[state]
            total_a = sum(branches.values())
            ratio = sum(fac_branches[index].values()) / total_a if total_a else 0.0
            cosine = cosine_similarity(branches, fac_branches[index])
            offset = observed["energy_eV"] - level.energy_eV
            qualifies = (
                observed["energy_eV"] < IONIZATION_LIMIT_EV
                and abs(offset) <= IDENTITY_CRITERIA["maximum_abs_energy_offset_eV"]
                and cosine >= IDENTITY_CRITERIA["minimum_e1_detailed_cosine"]
                and IDENTITY_CRITERIA["total_a_ratio_min"] <= ratio
                <= IDENTITY_CRITERIA["total_a_ratio_max"]
            )
            matches.append({"state_id": state, "energy_offset_eV": offset, "e1_cosine": cosine,
                            "total_a_ratio": ratio, "qualifies": qualifies})
        rows.append({"fac_index": index, "alternatives": matches})

    qualified = {
        row["fac_index"]: [item["state_id"] for item in row["alternatives"] if item["qualifies"]]
        for row in rows
    }
    references = Counter(state for states in qualified.values() for state in states)
    mapping = {index: states[0] for index, states in qualified.items()
               if len(states) == 1 and references[states[0]] == 1}
    for row in rows:
        row["admitted_state_id"] = mapping.get(row["fac_index"])
    return mapping, rows


def target_energy(level: AtomicLevel) -> float:
    """FAC uses the Ar I ground as energy zero for both charge states."""
    return level.energy_eV + (IONIZATION_LIMIT_EV if level.species == "ArII" else 0.0)


def validate_rate_triplet(
    ci: dict, rr: dict, *, gap: float, neutral_weight: int, ion_weight: int,
) -> dict[str, float]:
    """Verify FAC CI/TBR at a specified energy gap and RR on the same temperature grid."""
    ci_threshold = float(ci["threshold_eV"])
    rr_threshold = float(rr["threshold_eV"])
    # The CI table retains more energy digits than the RR table.
    if not isclose(ci_threshold, gap, rel_tol=0.0, abs_tol=1e-5):
        raise ValueError(f"CI threshold {ci_threshold} eV disagrees with level gap {gap} eV")
    if not isclose(rr_threshold, gap, rel_tol=0.0, abs_tol=5e-4):
        raise ValueError(f"RR threshold {rr_threshold} eV disagrees with level gap {gap} eV")
    quality = rr["quality"]
    rr_temperatures = quality["temperatures"]
    if (quality["integration_quality_passed"] is not True
            or tuple(row["temperature_eV"] for row in rr_temperatures) != TE_GRID):
        raise ValueError("RR integration quality or temperature grid failed")
    errors = []
    for te, ci_rate, tbr, rr_rate, diagnostic in zip(
        TE_GRID, ci["ci_rates_m3_s"], ci["tbr_rates_m6_s"], rr["rates_m3_s"],
        rr_temperatures, strict=True,
    ):
        if not all(isfinite(x) and x > 0 for x in (ci_rate, tbr, rr_rate)):
            raise ValueError("CI, TBR and RR must have finite positive rates at every node")
        if diagnostic["trapezoid_m3_s"] != rr_rate:
            raise ValueError("RR rate differs from its integration record")
        reverse = three_body_from_ionization(
            ci_rate, te, ionization_energy_eV=gap,
            neutral_statistical_weight=neutral_weight, ion_statistical_weight=ion_weight,
        )
        error = abs(tbr / reverse - 1.0)
        if error > 1e-5:
            raise ValueError(f"TBR detailed balance failed at {te} eV, relative error {error}")
        errors.append(error)
    return {"level_gap_eV": gap, "source_ci_threshold_eV": ci_threshold,
            "source_rr_threshold_eV": rr_threshold, "max_balance_relative_error": max(errors)}


def calibration_energies(
    dataset: AtomicKineticDataset, state_mapping: dict[int, str],
) -> dict[str, float]:
    levels = {level.level_id: level for level in dataset.snapshot.levels}
    return {"0": 0.0, **{str(i): target_energy(levels[state])
                        for i, state in sorted(state_mapping.items())}}


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare matched FAC threshold calibration input.")
    parser.add_argument("--parent-dataset", type=Path, required=True)
    parser.add_argument("--mixed-levels", type=Path, required=True)
    parser.add_argument("--neutral-tr-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    dataset = AtomicKineticDataset.model_validate_json(args.parent_dataset.read_bytes())
    levels = parse_fac_levels(args.mixed_levels)
    verify_level_tables({"ci": levels, "neutral_tr": parse_fac_levels(
        args.neutral_tr_root / "mixed.lev",
    )})
    neutral, _rows = match_neutral_4p(dataset, {row["index"]: row for row in levels},
                                     parse_fac_transition_table(args.neutral_tr_root / "mixed.tr"))
    energies = calibration_energies(dataset, neutral | {v: k for k, v in EXPECTED_ADMITTED.items()})
    # Preserve the byte identity of the FAC input generated on Windows.
    with args.out.open("x", encoding="utf-8", newline="\r\n") as output:
        json.dump({"energies_by_fac_index": energies}, output, indent=2)


if __name__ == "__main__":
    main()
