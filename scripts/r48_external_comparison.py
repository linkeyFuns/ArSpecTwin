"""R4.8 WP3: same-condition external comparison against OPEN-ADAS ADF11/ADF15.

Compares the frozen McElroy45 baseline and the R4.7 research candidate against
local OPEN-ADAS effective ionization/recombination coefficients (ADF11 scd89 /
acd89) and excitation-only line PECs (ADF15 transport_llu). ADF11 effective
coefficients are used only as an external reference, never injected into the
CR rate matrix. Research evidence only.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.atomic_dataset_solver import (
    require_solution_acceptance,
    solve_atomic_kinetic_dataset,
)
from arspectwin.simulate.cr_research import MCELROY45_MODEL_ID, load_cr_research_model
from scripts.r42_external_verification import _interp_grid, _parse_adf11_blocks
from scripts.r44_adf15_comparison import parse_excitation_tables
from scripts.r46_keyline_excitation_audit import KEY_TRANSITIONS

TOTAL_AR_M3 = 1.0e18
ADF11_TE = (1.0, 1.25, 1.5, 2.0, 3.0, 4.0)
ADF11_NE = (1e16, 1e17, 1e18)
ADF15_CONDITIONS = ((1.0, 1e16), (1.0, 1e18), (1.5, 1e17))
ADF15_LINES = {"ArI_750p59": 1, "ArI_811p75": 11}


def solve_fixed(dataset: AtomicKineticDataset, te_eV: float, ne_m3: float) -> dict[str, Any]:
    solved = solve_atomic_kinetic_dataset(
        dataset, te_eV=te_eV, ne_m3=ne_m3, total_ar_m3=TOTAL_AR_M3,
    )
    require_solution_acceptance(solved["solution_acceptance"], mode="fixed_ne")
    return solved


def adf11_model_rows(
    name: str, dataset: AtomicKineticDataset, scd: dict[int, np.ndarray],
    acd: dict[int, np.ndarray], axes: tuple[np.ndarray, np.ndarray],
) -> list[dict[str, Any]]:
    scd_te, scd_ne = axes
    rows = []
    for te in ADF11_TE:
        for ne in ADF11_NE:
            solved = solve_fixed(dataset, te, ne)
            fr = solved["fractions"]
            s0 = _interp_grid(scd_te, scd_ne, scd[1], te, ne)
            a0 = _interp_grid(scd_te, scd_ne, acd[1], te, ne)
            s1 = _interp_grid(scd_te, scd_ne, scd[2], te, ne)
            a1 = _interp_grid(scd_te, scd_ne, acd[2], te, ne)
            adas_r10 = s0 / max(a0, 1e-300)
            adas_r21 = s1 / max(a1, 1e-300)
            arspec_r10 = fr["ArII"] / max(fr["ArI"], 1e-300)
            arspec_r21 = fr["ArIII"] / max(fr["ArII"], 1e-300)
            denom = 1.0 + adas_r10 + adas_r10 * adas_r21
            adas_fr = {
                "ArI": 1.0 / denom,
                "ArII": adas_r10 / denom,
                "ArIII": adas_r10 * adas_r21 / denom,
            }
            rows.append({
                "model": name,
                "te_eV": te,
                "ne_m3": ne,
                "model_fractions": {k: float(fr[k]) for k in ("ArI", "ArII", "ArIII")},
                "adas_adf11_fractions": adas_fr,
                "max_charge_fraction_abs_diff": max(
                    abs(float(fr[k]) - adas_fr[k]) for k in ("ArI", "ArII", "ArIII")
                ),
                "ar2_over_ar1_model": arspec_r10,
                "ar2_over_ar1_adas": adas_r10,
                "log10_ratio_ar2_ar1": math.log10(
                    max(arspec_r10, 1e-300) / max(adas_r10, 1e-300)
                ),
                "ar3_over_ar2_model": arspec_r21,
                "ar3_over_ar2_adas": adas_r21,
            })
    return rows


def adf15_model_rows(
    name: str, dataset: AtomicKineticDataset, adf15_blocks: dict[int, tuple],
) -> list[dict[str, Any]]:
    transitions = {
        item.transition_id: item for item in dataset.snapshot.transitions
    }
    rows = []
    for te, ne in ADF15_CONDITIONS:
        solved = solve_fixed(dataset, te, ne)
        populations = solved["population_m3"]
        fractions = solved["fractions"]
        lines = {}
        for key, selector in ADF15_LINES.items():
            line_key = "ArI_811p75" if key == "ArI_811p75" else "ArI_750p59"
            transition_id = KEY_TRANSITIONS[line_key][0]
            transition = transitions[transition_id]
            photons = float(populations[transition.upper_level_id]) * transition.einstein_a_s
            effective = photons / (ne * TOTAL_AR_M3 * float(fractions["ArI"]))
            coefficient = float(_interp_grid(*adf15_blocks[selector], te, ne))
            lines[key] = {
                "selector": selector,
                "transition_id": transition_id,
                "photons_m-3_s-1": photons,
                "model_effective_photon_coefficient_m3_s": effective,
                "adf15_excitation_only_m3_s": coefficient,
                "ratio_model_over_adf15": effective / coefficient if coefficient > 0 else None,
            }
        rows.append({
            "model": name,
            "te_eV": te,
            "ne_m3": ne,
            "fractions": {k: float(fractions[k]) for k in ("ArI", "ArII", "ArIII")},
            "lines": lines,
        })
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-root", type=Path, required=True)
    parser.add_argument("--candidate-dataset", type=Path, required=True)
    parser.add_argument("--scd", type=Path, default=Path("data/raw/open_adas/scd89_ar.dat"))
    parser.add_argument("--acd", type=Path, default=Path("data/raw/open_adas/acd89_ar.dat"))
    parser.add_argument(
        "--adf15", type=Path, default=Path("outputs/r4-4/open-adas-personal/transport_llu_ar0.dat"),
    )
    parser.add_argument("--out", type=Path, default=Path("outputs/r4-8/external-comparison.json"))
    args = parser.parse_args()

    base = load_cr_research_model(MCELROY45_MODEL_ID, asset_root=args.asset_root)
    candidate = AtomicKineticDataset.model_validate_json(
        args.candidate_dataset.read_text(encoding="utf-8")
    )
    models = {
        "frozen_mcelroy45": base.dataset,
        "r47_research_candidate": candidate,
    }
    scd_text = args.scd.read_text(encoding="utf-8")
    acd_text = args.acd.read_text(encoding="utf-8")
    scd_te, scd_ne, scd = _parse_adf11_blocks(scd_text)
    acd_te, acd_ne, acd = _parse_adf11_blocks(acd_text)
    if not np.allclose(scd_te, acd_te) or not np.allclose(scd_ne, acd_ne):
        raise ValueError("ADF11 scd/acd grids differ")
    adf11_rows = []
    for name, dataset in models.items():
        print(f"ADF11 solve {name}", flush=True)
        adf11_rows.extend(adf11_model_rows(name, dataset, scd, acd, (scd_te, scd_ne)))
    adf15_blocks = parse_excitation_tables(args.adf15.read_text(encoding="ascii"))
    adf15_rows = []
    for name, dataset in models.items():
        print(f"ADF15 solve {name}", flush=True)
        adf15_rows.extend(adf15_model_rows(name, dataset, adf15_blocks))
    adf11_summary = {
        name: {
            "condition_count": 18,
            "max_charge_fraction_abs_diff": max(
                row["max_charge_fraction_abs_diff"]
                for row in adf11_rows if row["model"] == name
            ),
            "max_abs_log10_ar2_ar1_ratio": max(
                abs(row["log10_ratio_ar2_ar1"])
                for row in adf11_rows if row["model"] == name
            ),
        }
        for name in models
    }
    adf15_summary = {
        name: {
            key: {
                "min_ratio": min(
                    row["lines"][key]["ratio_model_over_adf15"]
                    for row in adf15_rows if row["model"] == name
                ),
                "max_ratio": max(
                    row["lines"][key]["ratio_model_over_adf15"]
                    for row in adf15_rows if row["model"] == name
                ),
            }
            for key in ADF15_LINES
        }
        for name in models
    }
    result = {
        "schema_version": "r4.8-external-comparison/1",
        "scope": (
            "Same-condition comparison of frozen and R4.7 research candidate against "
            "local OPEN-ADAS ADF11/ADF15 tables; ADF11 effective coefficients are "
            "external reference only and are not injected into the CR matrix."
        ),
        "research_only": True,
        "production_admission": False,
        "reference_sha256": {
            "scd": sha256_file(args.scd),
            "acd": sha256_file(args.acd),
            "adf15": sha256_file(args.adf15),
        },
        "candidate_dataset_sha256": sha256_file(args.candidate_dataset),
        "adf11_comparison": {
            "conditions": {"te_eV": list(ADF11_TE), "ne_m3": list(ADF11_NE)},
            "summary": adf11_summary,
            "rows": adf11_rows,
        },
        "adf15_comparison": {
            "conditions": [[te, ne] for te, ne in ADF15_CONDITIONS],
            "normalization": "line photon rate / (ne * total Ar I population); ADF15 EXCIT only",
            "summary": adf15_summary,
            "rows": adf15_rows,
        },
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, allow_nan=False)
    print(json.dumps({
        "adf11_summary": adf11_summary,
        "adf15_summary": adf15_summary,
    }, indent=2))


if __name__ == "__main__":
    main()
