"""Audit reference-line provenance and Gaussian wavelength-window overlap."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from math import erfc, isfinite, log, sqrt
from pathlib import Path

import numpy as np

from arspectwin.atomic.io import file_sha256
from arspectwin.atomic.manifest import load_source_manifest, resolve_source_artifact
from arspectwin.atomic.nist import NistAsdWavelengthRecord, read_nist_asd_wavelength_catalog
from arspectwin.schemas import WavelengthMedium
from arspectwin.spectra.coordinates import convert_wavelength_medium

_ROOT = Path(__file__).resolve().parents[1]
_MANIFESTS = (
    Path("data/manifests/ar_i_4p4s_650_950_v0.1.0.yaml"),
    Path("data/manifests/ar_ii_broadband_200_1100_v0.1.0.yaml"),
)
_REFERENCE_PAIR_NM = (413.17232, 447.47591)
_WIDTH_CASES_NM = (0.10, 0.25, 0.36)
_SOURCE_PAPER = "https://doi.org/10.1063/1.555921"


def gaussian_window_fraction(offset_nm: float, fwhm_nm: float) -> float:
    """Integrate a normalized Gaussian over a target-centred window one FWHM wide."""
    if not isfinite(offset_nm) or not isfinite(fwhm_nm) or fwhm_nm <= 0.0:
        raise ValueError("a finite offset and a positive finite FWHM are required")
    distance_in_widths = abs(offset_nm) / fwhm_nm
    scale = 2.0 * sqrt(log(2.0))
    return 0.5 * (
        erfc(scale * (distance_in_widths - 0.5)) - erfc(scale * (distance_in_widths + 0.5))
    )


def _air_positions(
    catalog: tuple[NistAsdWavelengthRecord, ...],
) -> list[tuple[float, NistAsdWavelengthRecord]]:
    # A neighbourhood search for the visible pair needs only this broad visible band
    # and avoids converting UV rows outside the standard-air formula's domain.
    positions = []
    for medium in WavelengthMedium:
        rows = [
            row for row in catalog
            if row.wavelength_medium == medium and 395.0 <= row.wavelength_nm <= 465.0
        ]
        vector = np.array([row.wavelength_nm * 1e-9 for row in rows])
        in_air = convert_wavelength_medium(vector, source=medium, target=WavelengthMedium.AIR)
        positions.extend(
            (float(wavelength_m * 1e9), row)
            for wavelength_m, row in zip(in_air, rows, strict=True)
        )
    return positions


def _neighbours(
    positions: list[tuple[float, NistAsdWavelengthRecord]],
    target_nm: float,
    target_row: NistAsdWavelengthRecord,
) -> list[dict[str, object]]:
    nearest = sorted(
        ((air_nm, row) for air_nm, row in positions if row is not target_row),
        key=lambda item: abs(item[0] - target_nm),
    )[:5]
    return [
        {
            "source_record": asdict(row),
            "air_wavelength_nm": air_nm,
            "offset_nm": air_nm - target_nm,
            "window_fraction_per_unit_neighbour_radiance": {
                str(fwhm): gaussian_window_fraction(air_nm - target_nm, fwhm)
                for fwhm in _WIDTH_CASES_NM
            },
        }
        for air_nm, row in nearest
    ]


def audit_reference_pair() -> dict[str, object]:
    """Resolve the reference pair and nearby Ar I/Ar II positions on one air axis."""
    catalogs = {}
    sources = {}
    for manifest_path in _MANIFESTS:
        manifest = load_source_manifest(_ROOT / manifest_path)
        if manifest.species not in ("Ar I", "Ar II"):
            raise ValueError(f"unexpected species in {manifest_path}")
        raw, = (artifact for artifact in manifest.artifacts if artifact.role == "raw")
        catalog = read_nist_asd_wavelength_catalog(
            resolve_source_artifact(_ROOT, raw), expected_sha256=raw.sha256,
        )
        catalogs[manifest.species] = catalog
        sources[manifest.species] = {
            "manifest": manifest_path.as_posix(),
            "manifest_sha256": manifest.file_hash,
            "raw_sha256": raw.sha256,
            "position_count": len(catalog),
            "review_status": manifest.review_status,
        }
    positions = {species: _air_positions(catalog) for species, catalog in catalogs.items()}
    targets = [
        next(
            row for row in catalogs["Ar II"]
            if row.observed_wavelength_nm == target
            and row.wavelength_medium == WavelengthMedium.AIR
        )
        for target in _REFERENCE_PAIR_NM
    ]
    target_a = [row.einstein_a_s for row in targets]
    if target_a != [8.5e7, 2.90e7]:
        raise ValueError("reference A values differ from the published compilation")
    return {
        "schema_version": "ar-ii-line-audit/1",
        "analysis_code_sha256": file_sha256(Path(__file__)),
        "catalog_sources": sources,
        "comparison_medium": "air",
        "catalog_search_scope_nm": [395.0, 465.0],
        "width_cases_fwhm_nm": _WIDTH_CASES_NM,
        "width_basis": "Gaussian sensitivity scenarios without instrument calibration",
        "window_width": "one FWHM centred on the target",
        "target_capture_fraction": gaussian_window_fraction(0.0, 1.0),
        "published_reference": {
            "doi": _SOURCE_PAPER,
            "table": "Table 3",
            "transition_probability_s": target_a,
            "transition_probability_relative_error_estimates": [0.11, 0.11],
            "shared_upper_level_lifetime_s": 5.55e-9,
            "branching_fractions": [0.469, 0.161],
            "branching_fraction_ratio": 0.469 / 0.161,
        },
        "asd_bibliography": {
            "T926": "https://doi.org/10.1364/AO.4.S1.000034",
            "L11520": "https://doi.org/10.1016/0022-4073(94)00102-D",
        },
        "lines": [
            {
                "target": asdict(row),
                "nearest_catalog_positions": {
                    species: _neighbours(neighbours, target, row)
                    for species, neighbours in positions.items()
                },
            }
            for target, row in zip(_REFERENCE_PAIR_NM, targets, strict=True)
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New local JSON output file")
    report_path = parser.parse_args().output
    content = json.dumps(audit_reference_pair(), indent=2, allow_nan=False) + "\n"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(content)
