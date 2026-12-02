"""Algebraic grouped-regression tests are not physical/experimental data."""

import inspect
from dataclasses import replace

import numpy as np
import pytest

from arspectwin.datasets.m1_common_bands import CommonBandDataset
from arspectwin.learn import m1_common_ridge as ridge


def _algebra():
    rng = np.random.default_rng(85)
    rates = rng.uniform(2.0, 20.0, (18, 3))
    rates[0, 0] = -1.0  # Negative measured features are allowed, not clipped.
    exposure = np.linspace(0.06, 0.16, 18)
    metadata = np.tile(
        [
            [2e-10, 1e-10, 2e-7, 1.1e-6],
            [4e-10, 2.5e-10, 2e-7, 1.1e-6],
            [4e-11, 1e-10, 6.5e-7, 9.5e-7],
        ],
        (6, 1),
    )
    targets = np.repeat(rng.uniform(1, 3, (6, 6)), 3, axis=0)
    groups = np.repeat(np.arange(6).astype(str), 3)
    return rates, exposure, metadata, targets, groups


def _dataset(prefix="a", *, shared_reference=False):
    rates, exposure, meta, targets, groups = _algebra()
    names = np.tile(["p0", "p1", "p2"], 6)
    groups = np.array(["ref" if shared_reference and g == "0" else prefix + g for g in groups])
    splits = np.repeat(["train"] * 4 + ["validation", "test"], 3)
    rows = [
        dict(
            sample_index=i,
            profile_id=names[i],
            source_physical_group=groups[i],
            case_id="reference" if i < 3 else f"joint-{i // 3}",
            noise_mode="shot_read",
            status="sampled",
            eligible_for_model=True,
            eligibility_reason="eligible",
            realization_id=f"{prefix}-realization-{i}",
            frozen_split=splits[i],
            exposure_s=float(exposure[i]),
        )
        for i in range(18)
    ]
    payload = dict(
        source_plan_id=prefix,
        feature_names=["a", "b", "c"],
        feature_units=["counts/s"] * 3,
        target_names=[f"t{i}" for i in range(6)],
        target_units=["1"] * 6,
        wavelength_medium="air",
        projection_mode="fractional_overlap",
        pixel_covariance_policy="independent_native_pixels_conditional_on_stored_sigma",
        profiles=[
            dict(
                profile_id=f"p{i}",
                instrument=dict(
                    pixel_width_m=float(meta[i, 0]),
                    ilsf_fwhm_m=[float(meta[i, 1])] * 3,
                    wavelength_bounds_m=meta[i, 2:].tolist(),
                    wavelength_medium="air",
                    instrument_config_sha256=f"software-instrument-{i}",
                ),
            )
            for i in range(3)
        ],
        sample_records=rows,
    )
    arrays = dict(
        rate_counts_s=rates,
        sigma_counts_s=np.ones_like(rates),
        covariance_counts2_s2=np.tile(np.eye(3), (18, 1, 1)),
        valid_mask=np.ones_like(rates, bool),
        targets_SI=targets,
        exposure_s=exposure,
        profile_id=names,
        source_physical_groups=groups,
        frozen_split=splits,
        eligible_for_model=np.ones(18, bool),
        band_edges_m=np.array([1e-7, 2e-7, 3e-7, 4e-7]),
    )
    return CommonBandDataset(payload, arrays, {})


def test_weights_and_duplicate_group_training_invariance():
    batch = _algebra()
    np.testing.assert_allclose(ridge.group_weights(np.array(["a", "a", "b"])), [0.25, 0.25, 0.5])
    model = ridge.fit_grouped_ridge(*batch, "instrument_aware", 0.1)
    indices = np.r_[np.arange(18), [0, 1, 2]]
    duplicate = ridge.fit_grouped_ridge(*(a[indices] for a in batch), "instrument_aware", 0.1)
    np.testing.assert_allclose(model.target_mean_SI, duplicate.target_mean_SI, rtol=1e-12)
    np.testing.assert_allclose(model.coefficients, duplicate.coefficients, rtol=1e-9, atol=1e-10)


@pytest.mark.parametrize("mode", ["bands_only", "instrument_aware"])
def test_weighted_primal_golden_roundtrip_and_rate_not_divided_twice(mode):
    batch = _algebra()
    model = ridge.fit_grouped_ridge(*batch, mode, 0.1)
    x = model.features(*batch[:3])
    weights = ridge.group_weights(batch[4])
    y = (batch[3] - model.target_mean_SI) / model.target_scale_SI
    golden = np.linalg.solve(
        x.T @ (weights[:, None] * x) + 0.1 * np.eye(x.shape[1]), x.T @ (weights[:, None] * y)
    )
    np.testing.assert_allclose(model.coefficients, golden, rtol=1e-10, atol=1e-10)
    np.testing.assert_allclose(model.rate_scale_counts_s, np.sqrt(weights @ batch[0] ** 2))
    saved = ridge.GroupedRidgeModel.from_arrays(model.arrays())
    np.testing.assert_array_equal(saved.predict(*batch[:3]), model.predict(*batch[:3]))
    assert ridge.stationarity_residual(model, batch) < ridge.NORMAL_EQUATION_RTOL


def test_bands_only_ignores_nominal_metadata_and_neither_model_clips_predictions():
    batch = _algebra()
    model = ridge.fit_grouped_ridge(*batch, "bands_only", 0.1)
    changed = batch[2].copy()
    changed[:, :2] *= 2
    np.testing.assert_array_equal(
        model.predict(*batch[:3]), model.predict(batch[0], batch[1], changed)
    )
    altered = replace(
        model, target_mean_SI=-np.ones(6), coefficients=np.zeros_like(model.coefficients)
    )
    np.testing.assert_array_equal(altered.predict(*batch[:3]), -np.ones((18, 6)))


@pytest.mark.parametrize("bad", ["target", "rate", "exposure", "metadata"])
def test_invalid_training_inputs_have_explicit_failures(bad):
    batch = list(_algebra())
    if bad == "target":
        batch[3][:, 2] = 1
    if bad == "rate":
        batch[0][0, 0] = np.nan
    if bad == "exposure":
        batch[1][0] = 0
    if bad == "metadata":
        batch[2][0, 0] = 0
    with pytest.raises(ValueError):
        ridge.fit_grouped_ridge(*batch, "instrument_aware", 0.1)


def test_selection_has_no_test_argument_and_preserves_failed_candidates(monkeypatch):
    batch = _algebra()
    train, val = tuple(a[:12] for a in batch), tuple(a[12:] for a in batch)
    real = ridge.fit_grouped_ridge

    def fail_first(*args):
        if args[-1] == 0.01:
            raise ValueError("software-only injected fit failure")
        return real(*args)

    monkeypatch.setattr(ridge, "fit_grouped_ridge", fail_first)
    model, records = ridge.select_grouped_ridge(train, val, "bands_only", (0.01, 0.1))
    assert "test" not in inspect.signature(ridge.select_grouped_ridge).parameters
    assert records[0]["status"] == "fit_failed" and records[0]["error"]["type"] == "ValueError"
    assert model.alpha == 0.1
    model, records = ridge.select_grouped_ridge(train, val, "bands_only", (0.01,))
    assert model is None and len(records) == 1


def test_assembly_preserves_slots_and_excludes_duplicate_realizations_with_pointer():
    old, new = _dataset("a", shared_reference=True), _dataset("b", shared_reference=True)
    new.arrays["targets_SI"][:3] = old.arrays["targets_SI"][:3]
    new.arrays["rate_counts_s"][:3] = old.arrays["rate_counts_s"][:3]
    for i in range(3):
        new.payload["sample_records"][i]["realization_id"] = old.payload["sample_records"][i][
            "realization_id"
        ]
    merged = ridge.assemble_inputs([old, new], ["software-context"] * 2)
    assert len(merged.rows) == 36 and merged.arrays["eligible_for_model"].sum() == 33
    assert merged.rows[18]["cross_source_duplicate_of_global_index"] == 0
    assert merged.rows[18]["baseline_eligibility_reason"] == "cross_source_duplicate"
    assert merged.arrays["metadata_SI"].shape == (36, 4)
    np.testing.assert_array_equal(merged.arrays["rate_counts_s"][:18], old.arrays["rate_counts_s"])


@pytest.mark.parametrize("bad", ["split", "truth", "geometry", "instrument", "context"])
def test_assembly_rejects_leakage_and_incompatible_input_semantics(bad):
    old, new = _dataset("a", shared_reference=True), _dataset("b", shared_reference=True)
    contexts = ["software-context"] * 2
    if bad == "split":
        new.arrays["frozen_split"][:3] = "test"
        for row in new.payload["sample_records"][:3]:
            row["frozen_split"] = "test"
    if bad == "truth":
        new.arrays["targets_SI"][0, 0] += 1
    if bad == "geometry":
        new.arrays["band_edges_m"][0] *= 0.9
    if bad == "instrument":
        new.payload["profiles"][0]["instrument"]["pixel_width_m"] *= 2
    if bad == "context":
        contexts[1] = "different-context"
    with pytest.raises(ValueError):
        ridge.assemble_inputs([old, new], contexts)
