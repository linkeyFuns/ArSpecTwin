"""Saved source API contracts; use repository atomic snapshot, never fabricated atoms."""

from pathlib import Path

import numpy as np
import pytest

from arspectwin.infer.m1_native_forward import build_native_forward
from arspectwin.infer.m1_width_law_forward import M1WidthSourceState, build_width_law_forward
from arspectwin.instrument import load_general_spectrometer_config
from arspectwin.learn.m1_frozen_predictor import pin
from arspectwin.spectra.gaussian_width_law import GaussianWidthLaw

pytestmark = pytest.mark.local_processed_data


def make_backend():
    model = load_general_spectrometer_config(
        "configs/instruments/generic_silicon_oes_ilsf_0p10nm_4096px_v0.1.0.yaml"
    ).model
    bindings = [
        dict(pin(Path(path)), role=role)
        for role, path in (
            ("atomic_snapshot", "data/processed/ar_i_4p4s_650_950_nist_asd_5.12_20260911.yaml"),
            ("line_selection", "configs/models/ar_i_m0_line_selection_v0.1.0.yaml"),
            (
                "preview_config",
                "configs/simulate/ar_i_m1_pixel_sampling_preview_refined_v0.1.0.yaml",
            ),
        )
    ]
    lo = np.array([14000, 5e9, 2e-11, 15000, -0.15, -0.25])
    hi = np.array([21000, 2e10, 3.5e-11, 45000, 0.15, 0.35])
    # Positive geometric software rate fixture; no claim of calibration or CPU basis admission.
    corners = np.full((4, model.pixel_centers_m.size), 0.01)
    return model, bindings, lo, hi, corners


def state() -> M1WidthSourceState:
    return M1WidthSourceState(
        excitation_temperature_K=16000,
        total_upper_column_density_m2=1e10,
        source_background_amplitude_W_m2_sr_m=30000,
        response_tilt_fraction=-0.04,
        background_slope_fraction=0.2,
    )


def test_constant_law_total_counts_agree_with_old_SI_facade() -> None:
    model, bindings, lo, hi, corners = make_backend()
    new = build_width_law_forward(model, bindings, lo, hi, corners)
    old = build_native_forward(model, bindings, lo, hi, corners_counts_s=corners)
    law = GaussianWidthLaw(
        mode="constant_wavelength",
        constant_sigma_m=2.2e-11,
        wavelength_coordinate="air_constant_index_approximation",
    )
    p = np.array([16000, 1e10, 2.2e-11, 30000, -0.04, 0.2])
    np.testing.assert_allclose(
        new.predict_counts_SI(state(), law, 0.125),
        old.predict_counts_SI(p, 0.125),
        rtol=1e-12,
        atol=1e-10,
    )
    np.testing.assert_allclose(
        new.predict_counts_SI(state(), law, 0.25),
        2 * new.predict_counts_SI(state(), law, 0.125),
        rtol=1e-14,
    )


def test_medium_mismatch_and_shape_extrapolation_rejected() -> None:
    model, bindings, lo, hi, corners = make_backend()
    backend = build_width_law_forward(model, bindings, lo, hi, corners)
    vacuum = GaussianWidthLaw(
        mode="constant_velocity", velocity_sigma_m_s=1000, wavelength_coordinate="vacuum"
    )
    with pytest.raises(ValueError, match="coordinate"):
        backend.predict_counts_SI(state(), vacuum, 0.1)
    air = vacuum.model_copy(update={"wavelength_coordinate": "air_constant_index_approximation"})
    outside = state().model_copy(update={"response_tilt_fraction": 0.2})
    with pytest.raises(ValueError, match="bounds"):
        backend.predict_counts_SI(outside, air, 0.1)


@pytest.mark.parametrize("exposure", [0, -1, float("nan")])
def test_invalid_exposure_rejected(exposure: float) -> None:
    model, bindings, lo, hi, corners = make_backend()
    law = GaussianWidthLaw(
        mode="constant_velocity",
        velocity_sigma_m_s=1000,
        wavelength_coordinate="air_constant_index_approximation",
    )
    with pytest.raises(ValueError, match="exposure"):
        build_width_law_forward(model, bindings, lo, hi, corners).predict_counts_SI(
            state(), law, exposure
        )


def test_bad_saved_corner_shape_or_source_binding_rejected() -> None:
    model, bindings, lo, hi, corners = make_backend()
    with pytest.raises(ValueError, match="geometry"):
        build_width_law_forward(model, bindings, lo, hi, corners[:, :-1])
    wrong = [
        dict(r, sha256="sha256:" + "0" * 64) if r["role"] == "atomic_snapshot" else r
        for r in bindings
    ]
    with pytest.raises(ValueError):
        build_width_law_forward(model, wrong, lo, hi, corners)
