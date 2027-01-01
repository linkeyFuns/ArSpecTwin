"""Replay the reference grids and rank cross-charge gaps on the integrated candidate."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from arspectwin.atomic.io import read_verified_bytes
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from scripts.r42_external_verification import _interp_grid, _parse_adf11_blocks
from scripts.r46_convergence_reassessment import write_exclusive_payload
from scripts.r48_external_comparison import adf11_model_rows
from scripts.r49_process_diagnostics import assess_key_lines, solve
from scripts.r492_cross_charge_and_l017 import EXPECTED_ACD_SHA256, EXPECTED_SCD_SHA256
from scripts.r492_keyline_puech_audit import (
    ADF15_CONDITIONS,
    ADF15_SELECTORS,
    EXPECTED_ADF15_SHA256,
    parse_excitation_tables,
)
from scripts.r494_integrated_candidate import MODEL_ID


def load_and_verify_integrated_candidate(
    dataset_path: Path,
    expected_sha256: str,
    *,
    expected_model_id: str = MODEL_ID,
) -> AtomicKineticDataset:
    model = AtomicKineticDataset.model_validate_json(read_verified_bytes(
        dataset_path, expected_sha256,
    )[0])
    if model.snapshot.snapshot_id != expected_model_id:
        raise ValueError("unexpected integrated model snapshot")
    return model


def validate_adf11_axes(
    scd_te: np.ndarray,
    scd_ne: np.ndarray,
    acd_te: np.ndarray,
    acd_ne: np.ndarray,
) -> None:
    if not (np.array_equal(scd_te, acd_te) and np.array_equal(scd_ne, acd_ne)):
        raise ValueError("ADF11 grid mismatch")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    model = load_and_verify_integrated_candidate(args.dataset, args.sha256)
    scd_te, scd_ne, scd = _parse_adf11_blocks(read_verified_bytes(
        Path("data/raw/open_adas/scd89_ar.dat"), EXPECTED_SCD_SHA256,
    )[0].decode())
    acd_te, acd_ne, acd = _parse_adf11_blocks(read_verified_bytes(
        Path("data/raw/open_adas/acd89_ar.dat"), EXPECTED_ACD_SHA256,
    )[0].decode())
    validate_adf11_axes(scd_te, scd_ne, acd_te, acd_ne)
    pec = parse_excitation_tables(read_verified_bytes(
        Path("outputs/r4-4/open-adas-personal/transport_llu_ar0.dat"), EXPECTED_ADF15_SHA256,
    )[0].decode("ascii"))

    conditions = []
    for te, ne in ADF15_CONDITIONS:
        print(f"ADF15 and flux ranking at {te} eV, ne={ne:g}", flush=True)
        reference = {
            key: float(_interp_grid(*pec[selector], te, ne))
            for key, selector in ADF15_SELECTORS.items()
        }
        state = solve(model, te, ne)
        rows = assess_key_lines(model, state, ne, reference)
        for row in rows["key_lines"].values():
            row["ratio_to_adf15"] = (
                row["coefficient_per_total_neutral_m3_s"] / row["adf15_excitation_pec_m3_s"]
            )
        conditions.append({"te_eV": te, "ne_m3": ne, **rows})

    print("ADF11: 18 fixed-density conditions", flush=True)
    adf11 = adf11_model_rows(MODEL_ID, model, scd, acd, (scd_te, scd_ne))
    payload = {
        "model_id": MODEL_ID, "dataset_sha256": args.sha256,
        "reference_sha256": {
            "scd": EXPECTED_SCD_SHA256, "acd": EXPECTED_ACD_SHA256, "adf15": EXPECTED_ADF15_SHA256,
        },
        "adf11": adf11,
        "adf15_and_flux_rankings": conditions,
        "research_only": True,
    }
    write_exclusive_payload(args.out, json.dumps(payload, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
