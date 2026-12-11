"""Analytic checks for the synthetic SR430 linear counting model."""

from dataclasses import replace

import numpy as np
import pytest
from scipy.constants import c, h

from arspectwin.instrument.acquisition import ScanAcquisitionBlockedError, ScanAxis, TimeBinSpec
from arspectwin.instrument.sr430 import (
    SR430Configuration,
    SR430SyntheticCalibration,
    predict_synthetic_sr430_counts,
)
from arspectwin.schemas import WavelengthMedium

AXIS = ScanAxis(np.array([810.0, 811.0, 812.0, 813.0]) * 1e-9, WavelengthMedium.VACUUM)
POINTS = ScanAxis(np.array([811.0, 812.0]) * 1e-9, WavelengthMedium.VACUUM)
SETTINGS = SR430Configuration(
    instrument_id="synthetic-chain",
    grating=2,
    entrance_slit_m=50e-6,
    exit_slit_m=100e-6,
    counting_settings_id="synthetic-threshold",
)
CALIBRATION = SR430SyntheticCalibration(
    configuration=SETTINGS,
    response_axis=AXIS,
    quantum_efficiency=(0.5,) * 4,
    collection_etendue_m2_sr=1e-8,
    monochromator_passband_m=0.2e-9,
    monochromator_transmission=0.25,
    wavelength_offset_m=0.0,
    dark_rate_counts_s=8.0,
    maximum_linear_rate_counts_s=1e6,
)


def _predict(**changes):
    arguments = dict(
        source_axis=AXIS,
        spectral_radiance_W_m2_sr_m=np.full(4, 30.0),
        setpoints=POINTS,
        time_bins=TimeBinSpec(0.25, 4),
        acquired_windows=(1, 3),
        configuration=SETTINGS,
        calibration=CALIBRATION,
        synthetic_test_only=True,
    )
    arguments.update(changes)
    return predict_synthetic_sr430_counts(**arguments)


def test_constant_radiance_integrates_vacuum_photons_in_analytic_passband() -> None:
    result = _predict()
    # Integral of photon conversion factor lambda/(h*c) over symmetric passband.
    signal = 30.0 * POINTS.center_wavelengths_m * 0.2e-9 * 0.5 * 0.25 * 1e-8 / (h * c)
    np.testing.assert_allclose(result.signal_rate_counts_s, signal, rtol=1e-11)
    np.testing.assert_allclose(result.expected_counts_per_bin, (signal + 8.0) * 0.25, rtol=1e-11)
    np.testing.assert_allclose(result.expected_raw_counts, (signal + 8.0) * [1, 3], rtol=1e-11)
    doubled = _predict(time_bins=TimeBinSpec(0.25, 8))
    np.testing.assert_array_equal(doubled.expected_raw_counts, result.expected_raw_counts * 2)
    assert result.sampled_raw_counts is None


def test_dark_only_and_zero_counts_follow_window_time() -> None:
    dark = _predict(spectral_radiance_W_m2_sr_m=np.zeros(4))
    np.testing.assert_array_equal(dark.expected_counts_per_bin, [2.0, 2.0])
    np.testing.assert_array_equal(dark.live_time_s, [1.0, 3.0])
    np.testing.assert_array_equal(dark.expected_raw_counts, [8.0, 24.0])
    zero = _predict(
        spectral_radiance_W_m2_sr_m=np.zeros(4),
        calibration=replace(CALIBRATION, dark_rate_counts_s=0.0),
        rng=np.random.default_rng(34),
    )
    np.testing.assert_array_equal(zero.expected_raw_counts, [0.0, 0.0])
    np.testing.assert_array_equal(zero.sampled_raw_counts, [0, 0])


@pytest.mark.parametrize(("changes", "message"), [
    ({"configuration": replace(SETTINGS, grating=1)}, "configuration differ"),
    ({"configuration": replace(SETTINGS, exit_slit_m=70e-6)}, "configuration differ"),
    ({"source_axis": replace(AXIS, wavelength_medium=WavelengthMedium.AIR)}, "wavelength media"),
    ({"setpoints": replace(POINTS, center_wavelengths_m=np.array([810.0, 812.0]) * 1e-9)},
     "outside the source or calibration domain"),
    ({"calibration": replace(CALIBRATION, maximum_linear_rate_counts_s=7.0)}, "linear domain"),
    ({"acquired_windows": (1, 0)}, "positive integer window count"),
])
def test_invalid_prediction_domain_and_configuration_are_rejected(changes, message) -> None:
    with pytest.raises(ValueError, match=message):
        _predict(**changes)


@pytest.mark.parametrize("changes", [{"calibration": None}, {"synthetic_test_only": False}])
def test_real_requests_and_missing_calibration_are_blocked(changes) -> None:
    with pytest.raises(ScanAcquisitionBlockedError, match="sr430_calibration_required"):
        _predict(**changes)
