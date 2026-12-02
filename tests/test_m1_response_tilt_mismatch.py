"""Response-tilt switch and topology tests, without stored artifacts."""

from __future__ import annotations

import numpy as np
import pytest

from arspectwin.infer.m1_response_tilt_mismatch import (
    M1ResponseTiltMismatchConfig,
    response_tilt_model,
)
from arspectwin.instrument import build_generic_silicon_oes_model


def _model():
    return build_generic_silicon_oes_model(
        exposure_s=0.2, conversion_counts_m2_sr_per_joule=1.0e11,
        ilsf_fwhm_m=0.1e-9, dark_rate_counts_s=0.0,
        read_noise_std_counts=0.0, full_well_counts=1.0e9,
        wavelength_min_m=500e-9, wavelength_max_m=800e-9, pixel_count=100,
    )


def test_response_tilt_switch_has_positive_midpoint_normalization() -> None:
    model = _model()
    tilted = response_tilt_model(model, 0.2)
    np.testing.assert_allclose(tilted.response, [0.8, 1.2])
    assert np.array_equal(tilted.pixel_edges_m, model.pixel_edges_m)
    assert np.array_equal(tilted.ilsf_fwhm_m, model.ilsf_fwhm_m)
    np.testing.assert_array_equal(response_tilt_model(model, 0.0).response, model.response)
    with pytest.raises(ValueError, match="tilt"):
        response_tilt_model(model, 1.0)


def test_response_tilt_config_requires_explicit_nonzero_unique_arms() -> None:
    base = {
        "schema_version": "1.0.0", "case_id": "test",
        "fit_replicate_indices": [0, 1],
    }
    valid = M1ResponseTiltMismatchConfig.model_validate({
        **base, "alternative_arms": [
            {"arm": "low", "response_tilt_fraction": -0.2},
            {"arm": "high", "response_tilt_fraction": 0.2},
        ],
    })
    assert len(valid.alternative_arms) == 2
    with pytest.raises(ValueError, match="nonzero"):
        M1ResponseTiltMismatchConfig.model_validate({
            **base, "alternative_arms": [
                {"arm": "flat", "response_tilt_fraction": 0.0}
            ],
        })
    with pytest.raises(ValueError, match="unique"):
        M1ResponseTiltMismatchConfig.model_validate({
            **base, "alternative_arms": [
                {"arm": "same", "response_tilt_fraction": -0.2},
                {"arm": "same", "response_tilt_fraction": 0.2},
            ],
        })
