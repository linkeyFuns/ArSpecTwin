from __future__ import annotations

from datetime import date

import numpy as np

from arspectwin.infer import fit_wls_multistart
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.spectra import (
    atomic_m1_line_radiance,
    make_atomic_m1_log_line_radiance_forward,
)


def _two_upper_level_snapshot() -> tuple[AtomicSnapshot, tuple[Transition, ...]]:
    source = SourceRecord(
        source_id="synthetic-source",
        source_version="test-only",
        access_date=date(2026, 9, 13),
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
    )
    transitions = (
        Transition(
            transition_id="line-a",
            upper_level_id="upper-a",
            lower_level_id="lower",
            wavelength_nm=700.0,
            wavelength_medium=WavelengthMedium.AIR,
            einstein_a_s=2.0e6,
            source_id=source.source_id,
        ),
        Transition(
            transition_id="line-b",
            upper_level_id="upper-b",
            lower_level_id="lower",
            wavelength_nm=800.0,
            wavelength_medium=WavelengthMedium.AIR,
            einstein_a_s=3.0e6,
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
    return snapshot, transitions


def test_m1_log_line_radiance_forward_recovers_excitation_parameters() -> None:
    snapshot, transitions = _two_upper_level_snapshot()
    truth = np.array([1.5, 2.0e10])
    observation = atomic_m1_line_radiance(
        snapshot,
        transitions,
        excitation_temperature_eV=truth[0],
        total_upper_column_density_m2=truth[1],
    ).integrated_line_radiance_W_m2_sr
    model = make_atomic_m1_log_line_radiance_forward(snapshot, transitions)
    initial_physical = np.array(
        [[0.8, 1.0e8], [1.0, 1.0e11], [2.8, 1.0e9], [2.5, 5.0e10]]
    )
    result = fit_wls_multistart(
        observation,
        np.maximum(observation * 0.01, np.finfo(np.float64).tiny),
        model,
        initial_points=np.log(initial_physical),
        parameter_scales=np.ones(2),
        bounds=(np.log([0.5, 1.0e7]), np.log([4.0, 1.0e12])),
        relative_solution_tolerance=1e-5,
    )
    assert result.successful_attempts == 4
    assert not result.inconsistent_solutions
    assert result.best_parameters is not None
    np.testing.assert_allclose(np.exp(result.best_parameters), truth, rtol=1e-6)


def test_m1_log_forward_requires_two_finite_log_parameters() -> None:
    snapshot, transitions = _two_upper_level_snapshot()
    model = make_atomic_m1_log_line_radiance_forward(snapshot, transitions)
    for invalid in (np.array([1.0]), np.array([1.0, np.nan])):
        try:
            model(invalid)
        except ValueError as error:
            assert "two finite log parameters" in str(error)
        else:
            raise AssertionError("invalid log parameters were accepted")
