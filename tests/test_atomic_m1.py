from __future__ import annotations

from datetime import date

import numpy as np
import pytest

from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.spectra import atomic_m1_line_radiance, atomic_m1_spectrum


def test_shared_upper_level_population_is_not_counted_twice() -> None:
    source = SourceRecord(
        source_id="synthetic-source",
        source_version="test-only",
        access_date=date(2026, 9, 11),
        source_hash="sha256:" + "0" * 64,
        license_status=LicenseStatus.REVIEWED,
    )
    levels = (
        AtomicLevel(
            level_id="lower-a",
            species="synthetic",
            display_name="lower a",
            energy_eV=0.0,
            degeneracy=1,
            source_id=source.source_id,
        ),
        AtomicLevel(
            level_id="lower-b",
            species="synthetic",
            display_name="lower b",
            energy_eV=0.1,
            degeneracy=1,
            source_id=source.source_id,
        ),
        AtomicLevel(
            level_id="upper",
            species="synthetic",
            display_name="shared upper",
            energy_eV=2.0,
            degeneracy=3,
            source_id=source.source_id,
        ),
    )
    transitions = (
        Transition(
            transition_id="line-a",
            upper_level_id="upper",
            lower_level_id="lower-a",
            wavelength_nm=700.0,
            wavelength_medium=WavelengthMedium.AIR,
            einstein_a_s=2.0,
            source_id=source.source_id,
        ),
        Transition(
            transition_id="line-b",
            upper_level_id="upper",
            lower_level_id="lower-b",
            wavelength_nm=800.0,
            wavelength_medium=WavelengthMedium.AIR,
            einstein_a_s=1.0,
            source_id=source.source_id,
        ),
    )
    snapshot = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="synthetic-snapshot",
        sources=(source,),
        levels=levels,
        transitions=transitions,
    )
    wavelength = np.linspace(650e-9, 850e-9, 20_001)
    result = atomic_m1_spectrum(
        snapshot,
        transitions,
        wavelength,
        total_upper_column_density_m2=1.0,
        excitation_temperature_eV=1.0,
        gaussian_sigma_m=0.05e-9,
        lorentz_hwhm_m=0.0,
        wavelength_medium=WavelengthMedium.AIR,
    )
    assert result.upper_level_ids == ("upper",)
    np.testing.assert_allclose(result.upper_relative_population, [1.0])
    expected_ratio = (2.0 / 700.0) / (1.0 / 800.0)
    assert result.integrated_line_radiance_W_m2_sr[0] / (
        result.integrated_line_radiance_W_m2_sr[1]
    ) == pytest.approx(expected_ratio)

    lines = atomic_m1_line_radiance(
        snapshot,
        transitions,
        total_upper_column_density_m2=1.0,
        excitation_temperature_eV=1.0,
    )
    assert lines.upper_level_ids == result.upper_level_ids
    np.testing.assert_allclose(
        lines.integrated_line_radiance_W_m2_sr,
        result.integrated_line_radiance_W_m2_sr,
    )


def test_atomic_m1_line_radiance_rejects_non_snapshot_transition() -> None:
    source = SourceRecord(
        source_id="synthetic-source",
        source_version="test-only",
        access_date=date(2026, 9, 11),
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
            level_id="upper",
            species="synthetic",
            display_name="upper",
            energy_eV=2.0,
            degeneracy=3,
            source_id=source.source_id,
        ),
    )
    transition = Transition(
        transition_id="line",
        upper_level_id="upper",
        lower_level_id="lower",
        wavelength_nm=700.0,
        wavelength_medium=WavelengthMedium.AIR,
        einstein_a_s=2.0,
        source_id=source.source_id,
    )
    snapshot = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="synthetic-snapshot",
        sources=(source,),
        levels=levels,
        transitions=(),
    )
    with pytest.raises(ValueError, match="not part of the atomic snapshot"):
        atomic_m1_line_radiance(
            snapshot,
            (transition,),
            total_upper_column_density_m2=1.0,
            excitation_temperature_eV=1.0,
        )
