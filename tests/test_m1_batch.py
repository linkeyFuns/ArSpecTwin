from __future__ import annotations

from datetime import date

import numpy as np
import pytest

from arspectwin.instrument import build_generic_silicon_oes_model
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.simulate import (
    M1BatchContext,
    make_m1_batch_forward,
    validate_m1_batch_input_identity,
)


def _atomic() -> AtomicSnapshot:
    source = SourceRecord(
        source_id="synthetic-source",
        source_version="test-only",
        access_date=date(2026, 9, 13),
        source_hash="sha256:" + "0" * 64,
        license_status=LicenseStatus.REVIEWED,
    )
    return AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="synthetic-atomic",
        sources=(source,),
        levels=(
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
                energy_eV=1.0,
                degeneracy=3,
                source_id=source.source_id,
            ),
        ),
        transitions=(
            Transition(
                transition_id="synthetic-line",
                upper_level_id="upper",
                lower_level_id="lower",
                wavelength_nm=1000.0,
                wavelength_medium=WavelengthMedium.VACUUM,
                einstein_a_s=1.0,
                source_id=source.source_id,
            ),
        ),
    )


def _context(*, stochastic_detector: bool = False) -> M1BatchContext:
    instrument = build_generic_silicon_oes_model(
        exposure_s=1.0,
        conversion_counts_m2_sr_per_joule=1e20,
        ilsf_fwhm_m=0.1e-9,
        dark_rate_counts_s=0.0,
        read_noise_std_counts=1.0,
        full_well_counts=1e9,
        wavelength_min_m=998e-9,
        wavelength_max_m=1002e-9,
        pixel_count=16,
        wavelength_medium=WavelengthMedium.VACUUM,
        curve_out_of_bounds_policy="constant_endpoint",
    )
    atomic = _atomic()
    return M1BatchContext(
        atomic_snapshot=atomic,
        transitions=atomic.transitions,
        instrument=instrument,
        source_wavelength_m=np.linspace(997.5e-9, 1002.5e-9, 501),
        intrinsic_lorentz_hwhm_m=0.0,
        stochastic_detector=stochastic_detector,
        atomic_snapshot_file_sha256="sha256:" + "1" * 64,
        line_selection_id="synthetic-selection",
        line_selection_file_sha256="sha256:" + "2" * 64,
        instrument_config_sha256="sha256:" + "3" * 64,
    )


def test_m1_batch_forward_produces_detector_counts_and_masks() -> None:
    forward = make_m1_batch_forward(_context())
    parameters = {
        "excitation_temperature_eV": 1.0,
        "total_upper_column_density_m2": 1e10,
        "intrinsic_gaussian_sigma_m": 0.02e-9,
    }
    output = forward(parameters, np.random.default_rng(3))

    assert output.values.shape == (16,)
    assert np.all(output.values >= 0.0)
    assert output.saturated_mask is not None
    assert output.bad_pixel_mask is not None
    assert output.cosmic_ray_mask is not None


def test_m1_batch_forward_requires_exact_unit_named_parameters() -> None:
    forward = make_m1_batch_forward(_context())
    with pytest.raises(ValueError, match="parameter names"):
        forward(
            {
                "electron_temperature_eV": 1.0,
                "total_upper_column_density_m2": 1e10,
                "intrinsic_gaussian_sigma_m": 0.02e-9,
            },
            np.random.default_rng(3),
        )


def test_m1_batch_context_rejects_wavelength_medium_mismatch() -> None:
    instrument = _context().instrument
    transition = _atomic().transitions[0].model_copy(
        update={"wavelength_medium": WavelengthMedium.AIR}
    )
    with pytest.raises(ValueError, match="wavelength medium"):
        M1BatchContext(
            atomic_snapshot=_atomic(),
            transitions=(transition,),
            instrument=instrument,
            source_wavelength_m=np.linspace(997.5e-9, 1002.5e-9, 501),
            intrinsic_lorentz_hwhm_m=0.0,
            stochastic_detector=False,
            atomic_snapshot_file_sha256="sha256:" + "1" * 64,
            line_selection_id="synthetic-selection",
            line_selection_file_sha256="sha256:" + "2" * 64,
            instrument_config_sha256="sha256:" + "3" * 64,
        )


def test_m1_batch_rejects_stale_input_identity_before_execution() -> None:
    context = _context()
    identity = context.input_identity()
    validate_m1_batch_input_identity(context, identity)
    stale = {**identity, "atomic_snapshot_id": "wrong-snapshot"}
    with pytest.raises(ValueError, match="atomic_snapshot_id"):
        validate_m1_batch_input_identity(context, stale)
