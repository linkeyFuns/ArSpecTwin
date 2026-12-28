"""Independently audit equal-energy mixing and a priority-state FAC probe."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from bisect import bisect_right
from pathlib import Path

from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels, parse_fac_rate_table
from arspectwin.atomic.kinetic_adapters import KELVIN_TO_EV
from arspectwin.atomic.mcelroy_product import default_raw_path, load_parsed_source


def sha(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fac-prefix", required=True, type=Path)
    parser.add_argument("--old-audit", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--raw-adf04", default=default_raw_path(), type=Path)
    args = parser.parse_args()
    source, source_sha = load_parsed_source(args.raw_adf04)
    audit = json.loads(args.old_audit.read_bytes())
    levels = {level.index: level for level in source.levels}
    transitions = {(item.lower_index, item.upper_index): item for item in source.transitions}
    temperatures = [t * KELVIN_TO_EV for t in source.temperatures_K]
    equal = []
    for record in audit["equal_energy_zero_gap_audit"]["pairs"]:
        low, high = record["source_lower_index"], record["source_upper_index"]
        lower, upper = levels[low], levels[high]
        if lower.excitation_energy_eV != upper.excitation_energy_eV or low == high:
            raise ValueError("source pair is not a distinct equal-energy pair")
        strength = transitions[low, high].effective_collision_strengths
        samples = []
        for step in range(15):
            te = 1 + 0.25 * step
            if not temperatures[0] <= te <= temperatures[-1]:
                raise ValueError("temperature outside source table")
            right = min(bisect_right(temperatures, te), len(temperatures) - 1)
            left = right - 1
            fraction = (te - temperatures[left]) / (temperatures[right] - temperatures[left])
            ups = strength[left] * (1 - fraction) + strength[right] * fraction
            common = 8.629e-6 * ups / math.sqrt(te / KELVIN_TO_EV) * 1e-6
            forward, reverse = common / lower.degeneracy, common / upper.degeneracy
            if min(forward, reverse) <= 0:
                raise ValueError("nonpositive source-derived mixing rate")
            matrix = ((-forward, reverse), (forward, -reverse))
            column_residual = max(abs(matrix[0][j] + matrix[1][j]) for j in range(2))
            population = (lower.degeneracy, upper.degeneracy)
            equilibrium = [sum(matrix[i][j] * population[j] for j in range(2)) for i in range(2)]
            normalized = max(map(abs, equilibrium)) / max(
                forward * population[0], reverse * population[1]
            )
            if column_residual != 0 or normalized > 1e-12:
                raise ValueError(f"zero-gap conservation or equilibrium failed for {low}, {high}")
            samples.append(
                {
                    "te_eV": te,
                    "forward_m3_s": forward,
                    "reverse_m3_s": reverse,
                    "column_residual_m3_s": column_residual,
                    "equilibrium_relative_residual": normalized,
                }
            )
        equal.append(
            {
                "source_indices": [low, high],
                "degeneracies": [lower.degeneracy, upper.degeneracy],
                "samples": samples,
            }
        )
    fac_files = [args.fac_prefix.with_suffix(suffix) for suffix in (".lev", ".cir")]
    fac_levels, blocks = parse_fac_levels(fac_files[0]), parse_fac_rate_table(fac_files[1])
    candidates = []
    for index in (24, 44, 46, 47):
        target = levels[index]
        configuration = "3p4.3d1" if index in (24, 44) else "3p4.4p1"
        matching = [
            level
            for level in fac_levels
            if level["configuration"] == configuration
            and level["two_j"] == target.two_j
            and level["parity"] == target.parity
        ]
        candidates.append(
            {
                "source_index": index,
                "configuration": target.configuration,
                "two_j": target.two_j,
                "parity": target.parity,
                "energy_eV": target.excitation_energy_eV,
                "candidates": [
                    {
                        "fac_index": level["index"],
                        "energy_eV": level["energy_eV"],
                        "delta_eV": level["energy_eV"] - target.excitation_energy_eV,
                        "outgoing_blocks": sum(
                            block["lower_index"] == level["index"] for block in blocks
                        ),
                    }
                    for level in matching
                ],
                "status": "candidate_requires_term_and_identity_review"
                if matching
                else "configuration_not_in_probe",
            }
        )
    result = {
        "source_sha256": source_sha,
        "source_audit_sha256": sha(args.old_audit),
        "scope": "offline zero-gap mixing and independent FAC candidate; not model admission",
        "equal_pairs": equal,
        "fac": {
            "files": [{"path": str(path), "sha256": sha(path)} for path in fac_files],
            "level_count": len(fac_levels),
            "ionization_blocks": len(blocks),
            "priority": candidates,
        },
    }
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
    print(f"validated {len(equal)} pairs at 15 temperatures; FAC blocks {len(blocks)}")


if __name__ == "__main__":
    main()
