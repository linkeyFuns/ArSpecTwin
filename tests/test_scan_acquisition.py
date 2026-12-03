from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

from arspectwin.experiment.observation import pixel_channel_sample_labels
from arspectwin.experiment.preprocess import preprocessed_channel_sample_labels
from arspectwin.instrument.acquisition import (
    RepeatAccumulation,
    ScanAcquisition,
    ScanAcquisitionBlockedError,
    ScanAcquisitionSpec,
    ScanAxis,
    ScanCalibrationIdentity,
    TimeBinSpec,
    synthesize_scan_acquisition,
    validate_scan_request,
)
from arspectwin.instrument.general import GeneralSpectrometerModel
from arspectwin.schemas import WavelengthMedium
from workflows.generate_spectral_v2_golden import build_v2


def _spec(*, mode: str = "sum", synthetic: bool = True) -> ScanAcquisitionSpec:
    return ScanAcquisitionSpec(
        scan_id="synthetic-scan-v1",
        axis=ScanAxis(
            center_wavelengths_m=np.linspace(745e-9, 755e-9, 5),
            wavelength_medium=WavelengthMedium.VACUUM,
        ),
        time_bins=TimeBinSpec(bin_width_s=1e-3, bin_count=4, time_zero_s=2e-6),
        trigger_count=3,
        trigger_interval_s=1e-3,
        repeats=RepeatAccumulation(repeat_count=2, mode=mode),  # type: ignore[arg-type]
        synthetic_test_only=synthetic,
    )


def _model():
    return GeneralSpectrometerModel(
        model_id="synthetic-scan-test-only",
        wavelength_medium=WavelengthMedium.VACUUM,
        pixel_edges_m=np.linspace(731e-9, 769e-9, 129),
        ilsf_wavelength_m=np.array([729e-9, 771e-9]),
        ilsf_fwhm_m=np.array([0.05e-9, 0.05e-9]),
        ilsf_lorentz_fraction=np.zeros(2),
        response_wavelength_m=np.array([729e-9, 771e-9]),
        response=np.ones(2),
        exposure_s=0.01,
        conversion_counts_m2_sr_per_joule=1e9,
        dark_rate_counts_s=0.0,
        read_noise_std_counts=0.0,
        full_well_counts=1e9,
        adc_bits=24,
    )


def test_scan_replay_shape_time_axes_and_sum_accumulation() -> None:
    result = synthesize_scan_acquisition(
        build_v2(),
        _model(),
        _spec(),
        rng=np.random.default_rng(7),
    )
    assert result.counts.shape == (2, 3, 4, 5)
    assert result.expected_counts.shape == (2, 3, 4, 5)
    assert result.accumulated_counts.shape == (3, 4, 5)
    np.testing.assert_array_equal(result.accumulated_counts, result.counts.sum(axis=0))
    np.testing.assert_allclose(
        result.time_bins_s,
        2e-6 + (np.arange(4) + 0.5) * 1e-3,
        rtol=0.0,
        atol=1e-18,
    )
    np.testing.assert_allclose(
        result.trigger_times_s,
        2e-6 + np.arange(3) * 1e-3,
        rtol=0.0,
        atol=1e-18,
    )
    assert result.synthetic_test_only is True
    assert result.expected_counts[:, :, :, 2].sum() > 0.0


def test_scan_replay_is_deterministic_with_the_same_seed() -> None:
    first = synthesize_scan_acquisition(
        build_v2(), _model(), _spec(), rng=np.random.default_rng(11)
    )
    second = synthesize_scan_acquisition(
        build_v2(), _model(), _spec(), rng=np.random.default_rng(11)
    )
    np.testing.assert_array_equal(first.counts, second.counts)
    np.testing.assert_array_equal(first.accumulated_counts, second.accumulated_counts)


def test_repeat_mean_accumulation() -> None:
    result = synthesize_scan_acquisition(
        build_v2(),
        _model(),
        _spec(mode="mean"),
        rng=np.random.default_rng(3),
    )
    np.testing.assert_allclose(result.accumulated_counts, result.counts.mean(axis=0))


def test_non_synthetic_scan_without_calibration_is_blocked() -> None:
    with pytest.raises(ScanAcquisitionBlockedError) as captured:
        validate_scan_request(_spec(synthetic=False))
    assert captured.value.reason_code == "scan_calibration_missing"
    with pytest.raises(ScanAcquisitionBlockedError) as captured:
        synthesize_scan_acquisition(build_v2(), _model(), _spec(synthetic=False))
    assert captured.value.reason_code == "scan_calibration_missing"


def test_non_synthetic_scan_with_calibration_still_requires_authorization() -> None:
    calibration = ScanCalibrationIdentity(
        monochromator_id="synthetic-mono",
        pmt_id="synthetic-pmt",
        counter_id="synthetic-counter",
        calibration_file_sha256="sha256:" + "0" * 64,
    )
    with pytest.raises(ScanAcquisitionBlockedError) as captured:
        validate_scan_request(_spec(synthetic=False), calibration)
    assert captured.value.reason_code == "scan_real_hardware_not_authorized"


def test_invalid_scan_contracts_are_rejected() -> None:
    with pytest.raises(ValueError, match="strictly increasing"):
        ScanAxis(np.array([501e-9, 500e-9]), WavelengthMedium.VACUUM)
    with pytest.raises(ValueError, match="width"):
        TimeBinSpec(bin_width_s=0.0, bin_count=1)
    with pytest.raises(ValueError, match="repeat count"):
        RepeatAccumulation(repeat_count=0)
    with pytest.raises(ValueError, match="trigger count"):
        replace(_spec(), trigger_count=0)


def _valid_scan_counts() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    counts = np.arange(2 * 3 * 4 * 5, dtype=np.int64).reshape(2, 3, 4, 5)
    return counts, np.zeros_like(counts, dtype=np.float64), counts.sum(axis=0).astype(float)


@pytest.mark.parametrize("value", [np.nan, np.inf])
def test_scan_rejects_nonfinite_raw_expected_and_accumulated_counts(value: float) -> None:
    for field in ("counts", "expected_counts", "accumulated_counts"):
        arrays = list(_valid_scan_counts())
        index = ("counts", "expected_counts", "accumulated_counts").index(field)
        arrays[index] = np.full_like(arrays[index], value, dtype=float)
        with pytest.raises(ValueError, match="finite"):
            ScanAcquisition(_spec(), *arrays)


def test_scan_rejects_fractional_or_noninteger_raw_counts() -> None:
    for counts in (
        np.full((2, 3, 4, 5), 0.5),
        np.zeros((2, 3, 4, 5), dtype=bool),
    ):
        with pytest.raises(ValueError, match="integer"):
            ScanAcquisition(_spec(), counts, np.zeros((2, 3, 4, 5)), np.zeros((3, 4, 5)))


def test_scan_rejects_negative_counts() -> None:
    counts, expected, accumulated = _valid_scan_counts()
    counts[0, 0, 0, 0] = -1
    with pytest.raises(ValueError, match="non-negative"):
        ScanAcquisition(_spec(), counts, expected, accumulated)
    counts, expected, accumulated = _valid_scan_counts()
    expected[0, 0, 0, 0] = -1.0
    with pytest.raises(ValueError, match="non-negative"):
        ScanAcquisition(_spec(), counts, expected, accumulated)


def test_scan_rejects_accumulation_inconsistent_with_declared_mode() -> None:
    counts, expected, accumulated = _valid_scan_counts()
    with pytest.raises(ValueError, match="sum"):
        ScanAcquisition(_spec(mode="sum"), counts, expected, accumulated + 1.0)
    with pytest.raises(ValueError, match="mean"):
        ScanAcquisition(_spec(mode="mean"), counts, expected, accumulated)


def test_channel_sample_labels_are_backward_compatible() -> None:
    pixels = np.array([0, 1, 1], dtype=np.int64)
    labels = pixel_channel_sample_labels(pixels)
    assert labels == (("pixel-0", "sample"), ("pixel-1", "sample"), ("pixel-1", "sample"))
    explicit = pixel_channel_sample_labels(
        pixels,
        channel_ids=("a", "b", "c"),
        sample_ids=("s1", "s2", "s3"),
    )
    assert explicit == (("a", "s1"), ("b", "s2"), ("c", "s3"))
    with pytest.raises(ValueError, match="match the pixel count"):
        pixel_channel_sample_labels(pixels, channel_ids=("a",))


def test_preprocessed_labels_reuse_the_observation_compatibility_layer() -> None:
    prepared = SimpleNamespace(input_observation=SimpleNamespace(pixel_index=np.array([4, 7])))
    assert preprocessed_channel_sample_labels(prepared) == (
        ("pixel-4", "sample"),
        ("pixel-7", "sample"),
    )
