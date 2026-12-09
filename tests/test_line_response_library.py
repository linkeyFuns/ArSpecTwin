"""Numerical instrument superposition; retain original profile-area constraint."""

from dataclasses import replace

import numpy as np
import pytest
from test_m2_population_spectrum import settings
from test_reduced_cr import _atomic_snapshot

from arspectwin.instrument.general import simulate_general_spectrometer
from arspectwin.simulate.m2_line_response_library import (
    build_line_response_basis,
    combine_line_radiances,
)
from arspectwin.spectra.lines import intrinsic_spectrum


def test_two_lines_match_full_numerical_forward_and_dark_added_once():
    atomic = _atomic_snapshot()
    first = atomic.transitions[0]
    atomic = atomic.model_copy(
        update={
            "transitions": (
                first,
                first.model_copy(update={"transition_id": "second", "wavelength_nm": 1000.3}),
            )
        }
    )
    request = settings()
    basis = build_line_response_basis(atomic, request)
    x = np.linspace(998, 1002, 2001) * 1e-9
    radiances = np.array([[1e-7, 2e-7], [0.0, 0.0]])
    rates = combine_line_radiances(radiances, basis)
    source = intrinsic_spectrum(
        x,
        np.array([1000.0, 1000.3]) * 1e-9,
        radiances[0],
        np.array([0.02, 0.02]) * 1e-9,
        np.zeros(2),
    )
    model = replace(request.instrument.to_model(), exposure_s=0.7, dark_rate_counts_s=0.2)
    full = simulate_general_spectrometer(
        x, source, model, wavelength_medium=model.wavelength_medium
    ).expected_linear_counts
    np.testing.assert_allclose(rates[0] * 0.7 + 0.14, full, rtol=1e-12)
    assert np.all(rates[1] == 0)
    assert basis.transition_ids == (first.transition_id, "second")


def test_unresolved_profile_and_nonlinearity_rejected():
    with pytest.raises(ValueError, match="branch integral"):
        build_line_response_basis(_atomic_snapshot(), settings(gaussian_sigma_nm=0.00001))
    request = settings()
    instrument = request.instrument.model_copy(update={"nonlinearity_curvature": 0.01})
    with pytest.raises(ValueError, match="linear detector"):
        build_line_response_basis(
            _atomic_snapshot(), request.model_copy(update={"instrument": instrument})
        )


def test_invalid_radiance_shape_and_negative_rejected():
    basis = build_line_response_basis(_atomic_snapshot(), settings())
    for radiance in (np.ones((1, 2)), np.array([[-1.0]]), np.array([[np.nan]])):
        with pytest.raises(ValueError):
            combine_line_radiances(radiance, basis)
