"""Compare two identified Ar I lines against local, excitation-only OPEN-ADAS PECs."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

import numpy as np
from scipy.constants import c, h

from arspectwin.simulate.cr_research import CRResearchResult
from arspectwin.simulate.external_verification import (
    ExternalReferenceSpec,
    ExternalVerificationDiscrepancy,
    ExternalVerificationReport,
)
from arspectwin.spectra.cr_observables import KEY_LINES
from backend.cr_research_archive import _validate_bound_identity
from scripts.r42_external_verification import _interp_grid

LINES = {1: ("ArI_750p59", 7505.9), 11: ("ArI_811p75", 8117.5)}
HEADER = re.compile(
    r"^\s*([\d.]+) A\s+(\d+)\s+(\d+)\s+/FILMEM = om08#ar0"
    r"/TYPE = EXCIT\s+/INDM = T/ISEL =\s*(\d+)\s*$",
    re.MULTILINE,
)


def parse_excitation_tables(adf: str) -> dict[int, tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """Read the two fixed EXCIT entries on log10(eV), log10(cm^-3) axes."""
    blocks = {}
    for match in HEADER.finditer(adf):
        wavelength, densities, temperatures, selector = match.groups()
        nd, nt, idx = int(densities), int(temperatures), int(selector)
        if idx not in LINES:
            continue
        if idx in blocks or float(wavelength) != LINES[idx][1]:
            raise ValueError("unexpected ADF15 line identity")
        count = nd + nt + nd * nt
        values = np.asarray(adf[match.end() :].split()[:count], dtype=float)
        if len(values) != count or np.any(values <= 0) or not np.isfinite(values).all():
            raise ValueError("invalid ADF15 table data")
        density, temperature = values[:nd], values[nd : nd + nt]
        if nd < 2 or nt < 2 or np.any(np.diff(density) <= 0) or np.any(np.diff(temperature) <= 0):
            raise ValueError("ADF15 density and temperature axes must increase")
        blocks[idx] = (
            np.log10(temperature),
            np.log10(density),
            np.log10(values[nd + nt :].reshape(nd, nt).T),
        )
    if blocks.keys() != LINES.keys():
        raise ValueError("expected two identified Ar I lines in transport_llu#ar0")
    return blocks


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adf15", type=Path, required=True)
    parser.add_argument("--result", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    raw = args.adf15.read_bytes()
    blocks = parse_excitation_tables(raw.decode("ascii"))
    reference = ExternalReferenceSpec(
        name="OPEN-ADAS transport_llu#ar0",
        kind="ADF15",
        version="om08#ar0 / EXCIT / INDM=T",
        same_atomic_dataset=False,
        asset_sha256_by_role={"pec_ar0": hashlib.sha256(raw).hexdigest()},
    )
    rows, reports = [], []
    for path in args.result:
        result = CRResearchResult.model_validate_json(path.read_bytes())
        _validate_bound_identity(result, allow_legacy_read=True)
        request = result.input
        if (
            request.mode != "fixed_ne"
            or request.pressure_Pa is not None
            or request.model_id != "crv13_mcelroy45_explicit_560"
        ):
            raise ValueError("this comparison expects McElroy45 at fixed electron and Ar density")
        lines = {line.name: line for line in result.key_lines}
        comparisons = {}
        for idx, (key, _) in LINES.items():
            line = lines[key]
            identity = KEY_LINES[key]
            if (
                line.transition_id != identity["transition_id"] or line.wavelength_nm is None
                or not np.isclose(line.wavelength_nm, identity["vacuum_nm"], rtol=0, atol=0.005)
            ):
                raise ValueError(f"CR result does not contain the canonical vacuum line {key}")
            coefficient = _interp_grid(*blocks[idx], request.te_eV, result.ne_m3)
            if line.radiance_W_m2_sr is None or coefficient <= 0:
                raise ValueError(f"missing line intensity or PEC for {key}")
            emit = line.radiance_W_m2_sr * 4 * np.pi / request.los_m
            photons = emit * line.wavelength_nm * 1e-9 / (h * c)
            effective = photons / (result.ne_m3 * request.total_ar_m3 * result.fractions["ArI"])
            comparisons[key] = {
                "selector": idx,
                "transition_id": line.transition_id,
                "vacuum_nm": line.wavelength_nm,
                "coupled_line_over_total_ArI_m3_s": effective,
                "adf15_excitation_only_m3_s": coefficient,
                "ratio": effective / coefficient,
            }
        rows.append(
            {
                "condition_identity": result.condition_identity,
                "te_eV": request.te_eV,
                "ne_m3": result.ne_m3,
                "lines": comparisons,
            }
        )
        reports.append(
            ExternalVerificationReport(
                category="model_comparison",
                run_condition_identity=result.condition_identity,
                arspectwin_model_id=result.model_id,
                arspectwin_dataset_sha256=result.dataset_sha256,
                reference=reference,
                discrepancy=ExternalVerificationDiscrepancy(
                    max_emission_coeff_relative_diff=max(
                        abs(v["ratio"] - 1) for v in comparisons.values()
                    ),
                    notes="Coupled line photon rate per ne and total Ar I. ADF15 EXCIT only.",
                ),
                applicability_scope="Ar I vacuum line IDs at 750.59 and 811.75 nm, optically thin",
            ).model_dump(mode="json")
        )
    with args.out.open("x", encoding="utf-8") as out:
        json.dump(
            {"rows": rows, "external_verification_reports": reports}, out, indent=2, allow_nan=False
        )


if __name__ == "__main__":
    main()
