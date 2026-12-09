from __future__ import annotations

from datetime import date

import numpy as np
import pytest
from scipy.constants import c, h

from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.spectra import atomic_cr_spectrum


def _snapshot() -> AtomicSnapshot:
    source = SourceRecord(
        source_id="synthetic",
        source_version="test-only",
        access_date=date(2026, 9, 11),
        source_hash="sha256:" + "0" * 64,
        license_status=LicenseStatus.REVIEWED,
    )
    levels = (
        AtomicLevel(
            level_id="4s",
            species="synthetic",
            display_name="4s",
            energy_eV=1.0,
            degeneracy=3,
            source_id="synthetic",
        ),
        AtomicLevel(
            level_id="4p",
            species="synthetic",
            display_name="4p",
            energy_eV=2.0,
            degeneracy=5,
            source_id="synthetic",
        ),
    )
    line = Transition(
        transition_id="line",
        upper_level_id="4p",
        lower_level_id="4s",
        wavelength_nm=1000.0,
        wavelength_medium=WavelengthMedium.VACUUM,
        einstein_a_s=2.0,
        source_id="synthetic",
    )
    return AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="synthetic",
        sources=(source,),
        levels=levels,
        transitions=(line,),
    )


def test_atomic_cr_spectrum_uses_volume_population_and_line_of_sight() -> None:
    snapshot = _snapshot()
    wavelength = np.linspace(998e-9, 1002e-9, 4001)
    result = atomic_cr_spectrum(
        snapshot,
        snapshot.transitions,
        wavelength,
        population_by_level_m3={"4s": 3e10, "4p": 2e10},
        line_of_sight_m=0.1,
        gaussian_sigma_m=0.02e-9,
        lorentz_hwhm_m=0.0,
        wavelength_medium=WavelengthMedium.AIR,
    )
    expected = 2e10 * 0.1 * 2.0 * h * c / (4.0 * np.pi * 1000e-9)
    assert result.integrated_line_radiance_W_m2_sr[0] == pytest.approx(expected)
    assert result.upper_population_m3[0] == pytest.approx(2e10)
    assert np.trapezoid(result.spectral_density_W_m2_sr_m, wavelength) == pytest.approx(
        expected, rel=1e-8
    )


def test_atomic_cr_spectrum_rejects_missing_upper_population() -> None:
    snapshot = _snapshot()
    with pytest.raises(ValueError, match="missing population"):
        atomic_cr_spectrum(
            snapshot,
            snapshot.transitions,
            np.linspace(998e-9, 1002e-9, 1001),
            population_by_level_m3={"4s": 1.0},
            line_of_sight_m=0.1,
            gaussian_sigma_m=0.02e-9,
            lorentz_hwhm_m=0.0,
            wavelength_medium=WavelengthMedium.AIR,
        )


def test_atomic_cr_spectrum_requires_explicit_wavelength_medium() -> None:
    snapshot = _snapshot()
    with pytest.raises(TypeError, match="wavelength_medium"):
        atomic_cr_spectrum(
            snapshot,
            snapshot.transitions,
            np.linspace(998e-9, 1002e-9, 1001),
            population_by_level_m3={"4s": 3e10, "4p": 2e10},
            line_of_sight_m=0.1,
            gaussian_sigma_m=0.02e-9,
            lorentz_hwhm_m=0.0,
        )
