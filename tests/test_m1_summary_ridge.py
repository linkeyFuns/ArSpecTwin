"""Numerical peak fixtures test software, not invented atomic/experimental lines."""

import json
import shutil
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from typer.testing import CliRunner

from arspectwin.atomic import file_sha256
from arspectwin.cli import app
from arspectwin.learn.m1_summary_ridge import (
    FeatureGeometry,
    SummaryRidgeModel,
    extract_features,
    fit_summary_ridge,
    select_summary_ridge,
    validate_summary_ridge,
)

pytestmark = pytest.mark.local_reports


def _algebraic_spectrum():
    # Abstract numerical coordinates and peaks; no species or atomic coefficients.
    w = 1e-6 + np.linspace(-50e-9, 50e-9, 201)
    centers = np.array([1e-6 - 20e-9, 1e-6 + 20e-9])
    geometry = FeatureGeometry(w, centers, 2e-9, 4e-9, 10e-9, 2, 0, True, True)
    u = (w - geometry.wavelength_reference_m) / geometry.wavelength_scale_m
    background = 50 + 20 * u
    peaks = [100 * np.exp(-0.5 * ((w - c) / 0.5e-9) ** 2) for c in centers]
    rate = background + peaks[0] + peaks[1]
    return geometry, background, peaks, rate


def test_integrals_ratios_moments_and_continuum_have_numerical_golden():
    geometry, _, peaks, rate = _algebraic_spectrum()
    f = extract_features(
        geometry, rate[None, :] * 0.2, np.ones((1, rate.size), bool), np.array([0.2])
    )
    assert f.values.shape == (1, 9)
    assert f.valid.all() and f.valid_line_count[0] == 2
    for j, c in enumerate(geometry.line_centers_m):
        core = np.abs(geometry.feature_wavelength_m - c) <= geometry.core_half_width_m
        integral = peaks[j][core].sum()
        moment = np.sum(peaks[j][core] * (geometry.feature_wavelength_m[core] - c) ** 2) / integral
        assert f.values[0, j] == pytest.approx(np.log(integral), abs=1e-9)
        assert f.values[0, 3 + j] == pytest.approx(np.log(moment / 1e-18), abs=1e-8)
    assert f.values[0, 2] == pytest.approx(0, abs=1e-9)
    np.testing.assert_allclose(f.values[0, 5:8], [50, 20, 0], atol=1e-8)


def test_exposure_normalization_and_masked_pixels_are_not_zero_flux():
    geometry, _, _, rate = _algebraic_spectrum()
    counts = np.array([rate * 0.1, rate * 0.3])
    mask = np.ones_like(counts, bool)
    f = extract_features(geometry, counts, mask, np.array([0.1, 0.3]))
    np.testing.assert_allclose(f.values[0, :-1], f.values[1, :-1], atol=1e-10)
    mask[0, np.argmin(abs(geometry.feature_wavelength_m - geometry.line_centers_m[0]))] = False
    counts[~mask] = np.nan
    missing = extract_features(geometry, counts, mask, np.array([0.1, 0.3]))
    assert not missing.valid[0, 0] and np.isnan(missing.values[0, 0])
    assert missing.line_status[0, 0] == "incomplete_core"
    assert not missing.valid[0, 2]  # reference-dependent ratio not fabricated
    counts[~mask] = 1e200
    other = extract_features(geometry, counts, mask, np.array([0.1, 0.3]))
    np.testing.assert_array_equal(missing.valid, other.valid)
    np.testing.assert_allclose(missing.values, other.values, equal_nan=True)


def test_nonpositive_integrals_and_missing_continuum_retain_failure_status():
    geometry, _, _, rate = _algebraic_spectrum()
    mask = np.ones((1, rate.size), bool)
    counts = -rate[None, :]
    f = extract_features(geometry, counts, mask, np.ones(1))
    assert f.valid_line_count[0] == 0
    assert "nonpositive_integral" in f.line_status[0]
    mask[:] = False
    failed = extract_features(geometry, np.full_like(counts, np.nan), mask, np.ones(1))
    assert not failed.background_valid[0]
    assert failed.valid_line_count[0] == 0 and failed.values.shape[0] == 1


def test_ablation_switches_axis_contract_and_overlapping_window_rejection():
    geometry, _, _, rate = _algebraic_spectrum()
    no_ratio = replace(geometry, include_line_ratios=False)
    no_moment = replace(no_ratio, include_second_moments=False)
    f = extract_features(no_moment, rate[None, :], np.ones((1, rate.size), bool), np.ones(1))
    assert f.values.shape == (1, 6)
    with pytest.raises(ValueError, match="overlap"):
        replace(geometry, core_half_width_m=30e-9, sideband_inner_m=35e-9, sideband_outer_m=40e-9)
    with pytest.raises(ValueError, match="increasing"):
        replace(geometry, feature_wavelength_m=geometry.feature_wavelength_m[::-1])
    with pytest.raises(ValueError, match="exposure"):
        extract_features(geometry, rate[None, :], np.ones((1, rate.size), bool), np.zeros(1))


def test_train_only_imputation_primal_golden_roundtrip_and_selection():
    rng = np.random.default_rng(82)
    features = rng.normal(size=(18, 9))
    valid = np.ones_like(features, bool)
    valid[0, 0] = False
    features[0, 0] = np.nan
    targets = rng.uniform(1, 2, (18, 6))
    model = fit_summary_ridge(features[:12], valid[:12], targets[:12], 1)
    assert model.imputation_mean[0] == pytest.approx(features[1:12, 0].mean())
    x = model.features(features[:12], valid[:12])
    y = (targets[:12] - model.target_mean_SI) / model.target_scale_SI
    golden = np.linalg.solve(x.T @ x + np.eye(x.shape[1]), x.T @ y)
    np.testing.assert_allclose(model.coefficients, golden, rtol=1e-10, atol=1e-10)
    recovered = SummaryRidgeModel.from_arrays(model.arrays())
    np.testing.assert_array_equal(
        model.predict(features, valid), recovered.predict(features, valid)
    )
    selected, grid = select_summary_ridge(
        (features[:12], valid[:12], targets[:12]),
        (features[12:], valid[12:], targets[12:]),
        np.arange(6).astype(str),
        (0.1, 1.0, 10.0),
    )
    assert selected.alpha == min(grid, key=lambda r: r["validation_score"])["alpha"]
    before = model.imputation_mean.copy()
    model.predict(features[12:] * 1000, valid[12:])
    np.testing.assert_array_equal(model.imputation_mean, before)


def test_cli_refuses_overwrite_before_config_read(tmp_path):
    r = CliRunner().invoke(
        app, ["simulate", "train-m1-summary-ridge", str(tmp_path), "missing.yaml"]
    )
    assert r.exit_code == 1 and "exists" in r.output


def test_local_saved_run_replays_and_rejects_rehashed_feature_change(tmp_path):
    # Optional local integration: use actual saved observations, never fabricated atomic data.
    saved = (
        Path(__file__).resolve().parents[1] / "reports/pre_experiment_ar_i_m1_summary_ridge_v0.1.0"
    )
    if not saved.exists():
        pytest.skip("local external-source-bound summary artifact is not distributed")
    root = tmp_path / "run"
    shutil.copytree(saved, root)
    validate_summary_ridge(root)
    r = CliRunner().invoke(app, ["simulate", "validate-m1-summary-ridge", str(root)])
    assert r.exit_code == 0, r.output
    path = root / "summaries-and-predictions.npz"
    with np.load(path, allow_pickle=False) as stored:
        arrays = {k: stored[k] for k in stored.files}
    arrays["line_integral_counts_per_s"][0, 0] += 1
    np.savez_compressed(path, **arrays)
    manifest = root / "m1-summary-ridge.manifest.json"
    p = json.loads(manifest.read_text(encoding="utf-8"))
    p["output_hashes"][path.name] = file_sha256(path)
    manifest.write_text(json.dumps(p), encoding="utf-8")
    with pytest.raises(ValueError, match="replay mismatch"):
        validate_summary_ridge(root)
