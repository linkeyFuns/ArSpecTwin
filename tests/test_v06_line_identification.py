"""V06-03 tests: peak detection, multi-medium line identification, blending, and branching."""

from __future__ import annotations

import math
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from arspectwin.atomic.nist import NistAsdCoverageRow, NistAsdWavelengthRecord
from arspectwin.infer.line_identification import (
    catalog_entries_from_nist_coverage,
    catalog_entries_from_snapshot,
    compute_branching_ratios,
    detect_spectral_peaks,
    identify_spectral_peaks,
    summarize_catalog_inventory,
)
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthKind,
    WavelengthMedium,
)
from arspectwin.simulate.line_catalog import load_nist_line_source
from arspectwin.spectra.coordinates import convert_wavelength_medium


def _gaussian(x: np.ndarray, center: float, sigma: float, area: float) -> np.ndarray:
    return area / (math.sqrt(2.0 * math.pi) * sigma) * np.exp(-0.5 * ((x - center) / sigma) ** 2)


def test_peak_detection_and_unique_vs_blended_and_incomplete_rows() -> None:
    wl = np.linspace(410.0, 450.0, 4001)
    # Peak 1: isolated at 413.288 nm (VACUUM), sigma=0.04 nm -> FWHM = 0.09419 nm
    # Peak 2: blended pair around 447.60 nm (two lines separated by 0.05 nm, FWHM = 0.12 nm)
    # Peak 3: unmatched peak at 430.00 nm
    sigma1 = 0.04
    y = (
        5.0
        + _gaussian(wl, 413.288, sigma1, 20.0)
        + _gaussian(wl, 447.60, 0.05, 15.0)
        + _gaussian(wl, 430.00, 0.04, 10.0)
    )
    peaks = detect_spectral_peaks(
        wl, y, wavelength_medium=WavelengthMedium.VACUUM, min_prominence=5.0, baseline=5.0
    )
    assert len(peaks) == 3
    assert peaks[0].wavelength_nm == pytest.approx(413.288, abs=2e-3)
    expected_fwhm = 2.0 * math.sqrt(2.0 * math.log(2.0)) * sigma1
    assert peaks[0].fwhm_nm == pytest.approx(expected_fwhm, rel=2e-2)
    assert peaks[0].integrated_area == pytest.approx(20.0, rel=3e-2)

    # Build catalog combining a computable line AND an incomplete (missing Einstein A) line!
    coverage_ar_ii = (
        NistAsdCoverageRow(
            source_row=10,
            wavelength_medium=WavelengthMedium.VACUUM,
            position=NistAsdWavelengthRecord(
                source_row=10,
                wavelength_medium=WavelengthMedium.VACUUM,
                observed_wavelength_nm=413.288,
                ritz_wavelength_nm=413.2881,
                wavelength_nm=413.288,
                wavelength_kind=WavelengthKind.OBSERVED,
                observed_uncertainty_nm=1e-4,
                ritz_uncertainty_nm=1e-4,
                einstein_a_s=8.5e7,
                accuracy_code="B",
                probability_reference="NIST",
                wavelength_reference="NIST",
            ),
            transition_id="ar-ii-413",
            missing_fields=(),
        ),
        NistAsdCoverageRow(
            source_row=20,
            wavelength_medium=WavelengthMedium.VACUUM,
            position=NistAsdWavelengthRecord(
                source_row=20,
                wavelength_medium=WavelengthMedium.VACUUM,
                observed_wavelength_nm=447.601,
                ritz_wavelength_nm=447.6012,
                wavelength_nm=447.601,
                wavelength_kind=WavelengthKind.OBSERVED,
                observed_uncertainty_nm=1e-4,
                ritz_uncertainty_nm=1e-4,
                einstein_a_s=2.9e7,
                accuracy_code="B",
                probability_reference="NIST",
                wavelength_reference="NIST",
            ),
            transition_id="ar-ii-447",
            missing_fields=(),
        ),
        # Incomplete line lacking Einstein A right next to 447.601 nm!
        NistAsdCoverageRow(
            source_row=21,
            wavelength_medium=WavelengthMedium.VACUUM,
            position=NistAsdWavelengthRecord(
                source_row=21,
                wavelength_medium=WavelengthMedium.VACUUM,
                observed_wavelength_nm=None,
                ritz_wavelength_nm=447.650,
                wavelength_nm=447.650,
                wavelength_kind=WavelengthKind.RITZ,
                observed_uncertainty_nm=None,
                ritz_uncertainty_nm=5e-4,
                einstein_a_s=None,
                accuracy_code=None,
                probability_reference=None,
                wavelength_reference="NIST",
            ),
            transition_id=None,
            missing_fields=("Aki(s^-1)",),
        ),
    )
    entries = catalog_entries_from_nist_coverage("Ar II", coverage_ar_ii)
    inv = summarize_catalog_inventory({"Ar II": coverage_ar_ii})
    assert inv.total_registered_rows == 3
    assert inv.computable_transitions == 2
    assert inv.identification_only_rows == 1

    ids = identify_spectral_peaks(
        peaks, entries, match_tolerance_nm=0.03, instrument_fwhm_nm=0.10
    )
    # Peak 0 (413.288 nm): unique, resolved.
    assert ids[0].assignment_status == "unique"
    assert ids[0].blended is False
    assert ids[0].resolution_adequacy == "resolved"
    assert ids[0].candidates[0].entry.transition_id == "ar-ii-413"
    assert ids[0].candidates[0].entry.wavelength_kind is WavelengthKind.OBSERVED

    # Peak 1 (430.00 nm): unmatched -> resolution_adequacy must be unknown_resolution (R8).
    assert ids[1].assignment_status == "unmatched"
    assert ids[1].resolution_adequacy == "unknown_resolution"
    assert len(ids[1].candidates) == 0

    # Peak 2 (447.60 nm): ambiguous/blended because missing-A Ritz neighbor lies within 1.5*FWHM!
    assert ids[2].assignment_status == "ambiguous"
    assert ids[2].blended is True
    assert ids[2].resolution_adequacy == "blended_at_instrument_fwhm"
    assert len(ids[2].nearby_blend_candidates) == 2
    incomplete = [c for c in ids[2].nearby_blend_candidates if not c.entry.computable_line_strength]
    assert len(incomplete) == 1
    assert incomplete[0].entry.einstein_a_s is None
    assert incomplete[0].entry.wavelength_kind is WavelengthKind.RITZ


def test_air_to_vacuum_matching_and_branching_ratios() -> None:
    src = SourceRecord(
        source_id="syn-id",
        source_version="1.0",
        access_date=date(2026, 12, 13),
        source_hash="sha256:" + "a" * 64,
        license_status=LicenseStatus.UNKNOWN,
    )
    snapshot = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="syn-branching",
        sources=(src,),
        levels=(
            AtomicLevel(
                level_id="lo1", species="Ar I", display_name="1s5", energy_eV=11.55, degeneracy=5,
                source_id=src.source_id,
            ),
            AtomicLevel(
                level_id="lo2", species="Ar I", display_name="1s4", energy_eV=11.62, degeneracy=3,
                source_id=src.source_id,
            ),
            AtomicLevel(
                level_id="up1", species="Ar I", display_name="2p6", energy_eV=13.17, degeneracy=5,
                source_id=src.source_id,
            ),
        ),
        transitions=(
            Transition(
                transition_id="t-763", upper_level_id="up1", lower_level_id="lo1",
                wavelength_nm=763.5106, wavelength_medium=WavelengthMedium.AIR,
                wavelength_kind=WavelengthKind.OBSERVED, einstein_a_s=2.45e7,
                source_id=src.source_id,
            ),
            Transition(
                transition_id="t-800", upper_level_id="up1", lower_level_id="lo2",
                wavelength_nm=800.6157, wavelength_medium=WavelengthMedium.AIR,
                wavelength_kind=WavelengthKind.OBSERVED, einstein_a_s=4.90e6,
                source_id=src.source_id,
            ),
        ),
    )

    # Check exact branching ratios from shared upper level.
    branches = compute_branching_ratios(snapshot)["up1"]
    assert len(branches) == 2
    assert sum(b.photon_branching_ratio for b in branches) == pytest.approx(1.0, rel=1e-14)
    assert sum(b.energy_branching_ratio for b in branches) == pytest.approx(1.0, rel=1e-14)
    assert branches[0].photon_branching_ratio == pytest.approx(2.45e7 / (2.45e7 + 4.90e6))
    # Higher photon energy line (763 nm) carries a slightly larger energy share than photon share.
    assert branches[0].energy_branching_ratio > branches[0].photon_branching_ratio

    # Catalog is in AIR, spectrum is in VACUUM: must convert using Peck-Reeder, not raw AIR value!
    vac_763 = float(
        convert_wavelength_medium(
            np.array([763.5106e-9]),
            source=WavelengthMedium.AIR,
            target=WavelengthMedium.VACUUM,
        )[0]
        * 1e9
    )
    wl_vac = np.linspace(762.0, 765.0, 3001)
    y = _gaussian(wl_vac, vac_763, 0.03, 10.0)
    peaks = detect_spectral_peaks(
        wl_vac, y, wavelength_medium=WavelengthMedium.VACUUM, min_prominence=5.0, baseline=0.0
    )
    entries = catalog_entries_from_snapshot(snapshot)
    ids = identify_spectral_peaks(peaks, entries, match_tolerance_nm=0.02, instrument_fwhm_nm=0.06)
    assert len(ids) == 1
    assert ids[0].assignment_status == "unique"
    assert ids[0].candidates[0].entry.wavelength_medium is WavelengthMedium.AIR
    assert ids[0].candidates[0].matched_wavelength_nm == pytest.approx(vac_763, abs=1e-6)
    assert abs(ids[0].candidates[0].delta_wavelength_nm) < 2e-3


@pytest.mark.local_raw_data
def test_full_vacuum_nist_3319_rows_vs_735_computable_inventory() -> None:
    root = Path(__file__).resolve().parents[1]
    ar_i = load_nist_line_source(
        root / "data" / "manifests" / "ar_i_nist_asd_5.12_full_vacuum_20261211.yaml", root, "Ar I"
    )
    ar_ii = load_nist_line_source(
        root / "data" / "manifests" / "ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml", root, "Ar II"
    )
    summary = summarize_catalog_inventory({"Ar I": ar_i.coverage, "Ar II": ar_ii.coverage})
    assert summary.total_registered_rows == 3319
    assert summary.computable_transitions == 735
    assert summary.identification_only_rows > 2000

    # Verify Ar II 413.17232 nm (air) / 413.2886 nm (vac) neighborhood catches 412.968 nm neighbor!
    entries = catalog_entries_from_nist_coverage("Ar I", ar_i.coverage, ar_i.snapshot) + (
        catalog_entries_from_nist_coverage("Ar II", ar_ii.coverage, ar_ii.snapshot)
    )
    wl_vac = np.linspace(412.5, 414.0, 3001)
    # Put a synthetic peak right at Ar II 413.2886 nm vacuum.
    y = _gaussian(wl_vac, 413.2886, 0.04, 25.0)
    peaks = detect_spectral_peaks(
        wl_vac, y, wavelength_medium=WavelengthMedium.VACUUM, min_prominence=5.0, baseline=0.0
    )
    ids = identify_spectral_peaks(peaks, entries, match_tolerance_nm=0.05, instrument_fwhm_nm=0.10)
    assert len(ids) == 1
    assert any(
        c.entry.species == "Ar II" and c.entry.computable_line_strength
        for c in ids[0].candidates
    )


def test_non_uniform_grid_peak_refinement_and_out_of_domain_medium_note() -> None:
    """Regression for R8: exact Lagrange vertex on non-uniform grid and Peck-Reeder domain note."""
    # Strongly non-uniform grid around 500.123 nm.
    wl = np.array([499.5, 500.0, 500.10, 500.12, 500.13, 500.18, 500.40, 500.80])
    y = _gaussian(wl, 500.123, 0.04, 10.0)
    peaks = detect_spectral_peaks(
        wl, y, wavelength_medium=WavelengthMedium.VACUUM, min_prominence=5.0, baseline=0.0
    )
    assert len(peaks) == 1
    assert peaks[0].wavelength_nm == pytest.approx(500.123, abs=2e-3)

    # VUV peak at 105.0 nm compared against opposite-medium (AIR) catalog -> explicit domain note.
    wl_vuv = np.linspace(104.5, 105.5, 201)
    y_vuv = _gaussian(wl_vuv, 105.0, 0.03, 10.0)
    vuv_peaks = detect_spectral_peaks(
        wl_vuv, y_vuv, wavelength_medium=WavelengthMedium.VACUUM, min_prominence=5.0, baseline=0.0
    )
    from arspectwin.infer.line_identification import CatalogLineEntry

    air_entry = CatalogLineEntry(
        species="Ar I",
        source_row=1,
        transition_id="t-vuv",
        upper_level_id="u",
        lower_level_id="l",
        wavelength_nm=105.0,
        wavelength_medium=WavelengthMedium.AIR,
        wavelength_kind=WavelengthKind.RITZ,
        observed_wavelength_nm=None,
        ritz_wavelength_nm=105.0,
        einstein_a_s=1e7,
        computable_line_strength=True,
    )
    vuv_ids = identify_spectral_peaks(vuv_peaks, (air_entry,), match_tolerance_nm=0.05)
    assert vuv_ids[0].assignment_status == "unmatched"
    assert "185-1700 nm" in vuv_ids[0].uncertainty_note
