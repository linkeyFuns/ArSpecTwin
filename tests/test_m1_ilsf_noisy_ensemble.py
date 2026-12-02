"""Software-only detector sampling tests; values are not physical data."""

from __future__ import annotations

from dataclasses import replace

import numpy as np

from arspectwin.instrument import GeneralSpectrometerModel
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate import m1_ilsf_noisy_ensemble as module


def _models() -> tuple[GeneralSpectrometerModel, ...]:
    model = GeneralSpectrometerModel(
        model_id="synthetic-test-only", wavelength_medium=WavelengthMedium.AIR,
        pixel_edges_m=np.linspace(650e-9, 651e-9, 5),
        ilsf_wavelength_m=np.array([649e-9, 652e-9]),
        ilsf_fwhm_m=np.array([0.10e-9, 0.10e-9]),
        ilsf_lorentz_fraction=np.zeros(2),
        response_wavelength_m=np.array([649e-9, 652e-9]), response=np.ones(2),
        exposure_s=0.1, conversion_counts_m2_sr_per_joule=1e8,
        dark_rate_counts_s=0.1, read_noise_std_counts=3.0,
        full_well_counts=100.0, adc_bits=8,
    )
    return tuple(replace(model, model_id=f"synthetic-{width}",
                         ilsf_fwhm_m=np.array([width, width]) * 1e-9)
                 for width in (0.09, 0.10, 0.11))


def test_ensemble_is_replayable_and_noise_off_is_ablation() -> None:
    means = np.array([[10., 20., 30., 40.], [12., 22., 32., 42.],
                      [14., 24., 34., 44.]])
    first = module.sample_ilsf_ensemble(means, _models(), "shot_read", seed=17,
                                        replicates_per_width=3)
    second = module.sample_ilsf_ensemble(means, _models(), "shot_read", seed=17,
                                         replicates_per_width=3)
    np.testing.assert_array_equal(first.sampled_counts, second.sampled_counts)
    assert len(first.rows) == 9
    assert all(row["status"] == "completed" for row in first.rows)
    off = module.sample_ilsf_ensemble(means, _models(), "off", seed=17,
                                      replicates_per_width=1)
    np.testing.assert_array_equal(off.sampled_counts[:, 0, :], means)


def test_ensemble_retains_failed_and_saturated_draws(monkeypatch) -> None:
    means = np.full((3, 4), 20.0)
    original = module.sample_m1_detector_counts
    calls = 0

    def fail_once(mean, model, mode, rng):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise ValueError("synthetic sampler failure")
        if calls == 3:
            return np.full_like(mean, model.full_well_counts)
        return original(mean, model, mode, rng)

    monkeypatch.setattr(module, "sample_m1_detector_counts", fail_once)
    result = module.sample_ilsf_ensemble(means, _models(), "shot_read", seed=7,
                                         replicates_per_width=2)
    assert len(result.rows) == 6
    assert result.rows[1]["status"] == "failed"
    assert result.rows[1]["error_type"] == "ValueError"
    assert np.all(np.isnan(result.sampled_counts[0, 1]))
    assert result.rows[2]["status"] == "saturated"
    assert result.rows[2]["saturated_pixel_count"] == 4
