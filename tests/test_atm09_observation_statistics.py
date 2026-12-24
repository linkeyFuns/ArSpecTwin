"""ATM-09 pixel observation statistics and exposure correction tests."""

from __future__ import annotations

import math

import numpy as np
import pytest

from scripts.atm08_13_common import default_pixel_model, exposure_for_target_snr
from scripts.run_atm09_observation_statistics import _noise_and_exposure_audit, _pixel_predict


def test_exposure_solver_matches_target_snr_definition() -> None:
    peak_rate = 1200.0
    dark = 0.2
    read = 2.0
    exposure = exposure_for_target_snr(peak_rate, dark, read, 50.0)
    signal = peak_rate * exposure
    variance = signal + dark * exposure + read ** 2
    assert math.isclose(signal / math.sqrt(variance), 50.0, rel_tol=1e-10)


def test_pixel_variance_separation_and_noise_reproducibility() -> None:
    instrument, matrix = default_pixel_model()
    audit = _noise_and_exposure_audit(matrix, instrument)
    assert audit["pixel_count"] == 128
    assert audit["bad_pixel_count"] == 2
    assert audit["noise_reproducible_same_seed"] is True
    assert audit["main_saturation_mask_count"] == 0
    assert audit["stress_full_well_500_saturated_pixel_count"] > 0
    assert audit["oracle_variance_mean"] != audit["observed_variance_mean"]
    assert audit["oracle_variance_mean"] != audit["model_variance_mean"]
    assert audit["exposure_audit"]["achieved_expected_peak_snr"] == pytest.approx(50.0, rel=1e-10)
    assert abs(audit["matrix_vs_full_forward_reference_total_relative_difference"]) < 1e-2
    pred = _pixel_predict(
        np.array([math.log(2.0), math.log(1.0e17)]), matrix, instrument,
    )
    assert pred.shape == (128,)
    assert np.all(np.isfinite(pred)) and np.all(pred >= 0.0)

