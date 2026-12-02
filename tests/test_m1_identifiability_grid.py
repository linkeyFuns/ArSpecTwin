from __future__ import annotations

from datetime import date

import numpy as np
import pytest

from arspectwin.identifiability import (
    SpectralCoverage,
    evaluate_m1_identifiability_grid,
)
from arspectwin.instrument import GeneralSpectrometerModel
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)


def _problem() -> tuple[AtomicSnapshot, tuple[Transition, ...], GeneralSpectrometerModel]:
    source = SourceRecord(
        source_id="synthetic-source",
        source_version="test-only",
        access_date=date(2026, 9, 14),
        source_hash="sha256:" + "0" * 64,
        license_status=LicenseStatus.REVIEWED,
    )
    levels = (
        AtomicLevel(
            level_id="lower",
            species="synthetic",
            display_name="lower",
            energy_eV=0.0,
            degeneracy=1,
            source_id=source.source_id,
        ),
        AtomicLevel(
            level_id="upper-a",
            species="synthetic",
            display_name="upper a",
            energy_eV=2.0,
            degeneracy=3,
            source_id=source.source_id,
        ),
        AtomicLevel(
            level_id="upper-b",
            species="synthetic",
            display_name="upper b",
            energy_eV=3.0,
            degeneracy=5,
            source_id=source.source_id,
        ),
        AtomicLevel(
            level_id="upper-c",
            species="synthetic",
            display_name="upper c",
            energy_eV=4.0,
            degeneracy=7,
            source_id=source.source_id,
        ),
    )
    transitions = tuple(
        Transition(
            transition_id=f"line-{index}",
            upper_level_id=f"upper-{label}",
            lower_level_id="lower",
            wavelength_nm=wavelength_nm,
            wavelength_medium=WavelengthMedium.AIR,
            einstein_a_s=coefficient,
            source_id=source.source_id,
        )
        for index, (label, wavelength_nm, coefficient) in enumerate(
            (("a", 502.0, 2.0e6), ("b", 506.0, 3.0e6), ("c", 508.0, 4.0e6))
        )
    )
    snapshot = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="synthetic-snapshot",
        sources=(source,),
        levels=levels,
        transitions=transitions,
    )
    instrument = GeneralSpectrometerModel(
        model_id="synthetic-flat-gaussian",
        wavelength_medium=WavelengthMedium.AIR,
        pixel_edges_m=np.linspace(500e-9, 510e-9, 201),
        ilsf_wavelength_m=np.array([500e-9, 510e-9]),
        ilsf_fwhm_m=np.array([0.2e-9, 0.2e-9]),
        ilsf_lorentz_fraction=np.zeros(2),
        response_wavelength_m=np.array([500e-9, 510e-9]),
        response=np.ones(2),
        exposure_s=0.1,
        conversion_counts_m2_sr_per_joule=1.0e12,
        dark_rate_counts_s=0.1,
        read_noise_std_counts=3.0,
        full_well_counts=1.0e12,
        adc_bits=24,
    )
    return snapshot, transitions, instrument


def test_spectral_coverage_requires_positive_increasing_limits() -> None:
    with pytest.raises(ValueError, match="coverage limits"):
        SpectralCoverage("invalid", 510e-9, 500e-9)


def test_m1_identifiability_grid_preserves_every_requested_point() -> None:
    snapshot, transitions, instrument = _problem()
    grid = evaluate_m1_identifiability_grid(
        snapshot,
        transitions,
        instrument,
        coverages=(
            SpectralCoverage("all", 501e-9, 509e-9),
            SpectralCoverage("short", 501e-9, 507e-9),
        ),
        ilsf_fwhm_m=(0.2e-9, 0.5e-9),
        total_upper_column_density_m2=(1.0e9, 1.0e10),
        excitation_temperature_eV=1.5,
        intrinsic_gaussian_sigma_m=0.05e-9,
        line_window_half_width_m=0.8e-9,
        minimum_fit_pixels=6,
    )

    assert len(grid.records) == 8
    assert all(record.status == "success" for record in grid.records)
    assert {record.selected_line_count for record in grid.records} == {2, 3}
    assert all(record.numerical_rank == 3 for record in grid.records)
    assert all(record.peak_signal_to_noise > 0.0 for record in grid.records)
    assert all(record.sigma_ln_excitation_temperature is not None for record in grid.records)


def test_m1_identifiability_grid_retains_insufficient_coverage() -> None:
    snapshot, transitions, instrument = _problem()
    grid = evaluate_m1_identifiability_grid(
        snapshot,
        transitions,
        instrument,
        coverages=(SpectralCoverage("empty", 503e-9, 505e-9),),
        ilsf_fwhm_m=(0.2e-9,),
        total_upper_column_density_m2=(1.0e9,),
        excitation_temperature_eV=1.5,
        intrinsic_gaussian_sigma_m=0.05e-9,
        line_window_half_width_m=0.8e-9,
        minimum_fit_pixels=6,
    )

    assert len(grid.records) == 1
    assert grid.records[0].status == "insufficient_information"
    assert grid.records[0].selected_line_count == 0
    assert grid.records[0].error_message is not None
