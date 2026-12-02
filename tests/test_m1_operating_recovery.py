"""Batch inverse contracts use algebraic fixtures, not fabricated physical data."""

import json
from pathlib import Path

import numpy as np
import pytest

from arspectwin.infer import m1_operating_recovery as recovery
from arspectwin.infer.m1_joint_response_background import decode_joint_parameters
from arspectwin.infer.m1_operating_recovery import (
    M1OperatingRecoveryConfig,
    run_m1_operating_recovery,
    validate_m1_operating_recovery,
    write_m1_operating_recovery,
)


def _config():
    return M1OperatingRecoveryConfig(
        schema_version="1.0.0",
        study_id="algebraic-fixture",
        source_operating_directory=Path("fixture"),
        lower_physical=(0.5, 5.0, 1.0, 1.0, -0.3, -0.6),
        upper_physical=(2.0, 20.0, 4.0, 6.0, 0.3, 0.6),
        initial_physical=((1.0, 8.0, 1.5, 2.0, 0.0, 0.0), (1.8, 15.0, 3.0, 5.0, 0.1, 0.3)),
        weak_prior_mean_fraction=0.0,
        weak_prior_standard_deviation_fraction=0.1,
        minimum_fit_pixels=7,
        relative_solution_tolerance=0.1,
        displayed_sample_indices=(0,),
        focus_wavelength_bounds_m=(1.0, 8.0),
    )


def _fixture():
    truth = [1.4, 10.0, 2.0, 3.0, -0.1, 0.4]

    def forward(encoded, indices):
        return np.r_[20.0 + decode_joint_parameters(encoded), 25.0, 30.0][indices]

    expected = forward(np.r_[np.log(truth[:4]), truth[4:]], np.arange(8))
    payload = dict(
        base_exposure_s=0.1,
        dark_rate_counts_s=0.0,
        full_well_counts=1000.0,
        case_records=[
            dict(
                case_index=i,
                case_id=f"case-{i}",
                group="reference",
                status="ready",
                truth_physical=truth,
                exposure_s=0.1 * (i + 1),
            )
            for i in range(2)
        ],
        sample_records=[
            dict(
                sample_index=i,
                case_index=i,
                case_id=f"case-{i}",
                noise_mode="off",
                status="sampled",
            )
            for i in range(2)
        ],
    )
    arrays = dict(
        pixel_centers_m=np.arange(1.0, 9.0),
        cpu_expected_counts=np.stack([expected, 2 * expected]),
        sampled_counts=np.stack([expected, 2 * expected]),
        sigma_counts=np.ones((2, 8)),
        usable_mask=np.ones((2, 8), dtype=bool),
    )
    return payload, arrays, forward


def test_exposure_aware_fits_use_same_pixels_and_preserve_all_starts():
    p, a, forward = _fixture()
    # Exclude one pixel even though its measured value is finite.
    a["usable_mask"][1, 0] = False
    result = run_m1_operating_recovery(_config(), p, a, np.ones(8, dtype=bool), forward)
    assert len(result.payload["fit_rows"]) == 4
    assert len(result.payload["fit_attempts"]) == 8
    assert np.count_nonzero(result.arrays["fit_masks"][1]) == 7
    for row in result.payload["fit_rows"]:
        assert row["fit_pixel_count"] == (8 if row["sample_index"] == 0 else 7)
    first = result.payload["fit_rows"][0]
    np.testing.assert_allclose(
        first["estimated_physical"], p["case_records"][0]["truth_physical"], rtol=1e-6
    )
    # The excluded temperature coordinate cannot contribute to the fitted objective.
    second = result.payload["fit_rows"][2]
    assert second["data_chi_square"] < 1e-8
    np.testing.assert_allclose(
        second["estimated_physical"][1:], p["case_records"][1]["truth_physical"][1:], rtol=1e-5
    )
    for row in result.payload["fit_rows"]:
        assert row["objective_chi_square"] == pytest.approx(
            row["data_chi_square"] + row["prior_chi_square"]
        )


def test_failed_source_and_backend_mismatch_are_retained_without_optimization():
    p, a, forward = _fixture()
    p["sample_records"][0]["status"] = "sample_failed"
    a["sampled_counts"][0] = np.nan
    a["cpu_expected_counts"][1] *= 1.1
    result = run_m1_operating_recovery(_config(), p, a, np.ones(8, dtype=bool), forward)
    assert [r["status"] for r in result.payload["fit_rows"]] == [
        "source_unavailable",
        "source_unavailable",
        "backend_qc_failed",
        "backend_qc_failed",
    ]
    assert result.payload["fit_attempts"] == []
    assert np.isnan(result.arrays["fitted_counts"]).all()


def test_config_rejects_unbounded_starts_and_invalid_prior():
    payload = _config().model_dump(mode="json")
    payload["initial_physical"] = [[9.0, 8.0, 1.5, 2.0, 0.0, 0.0]]
    with pytest.raises(ValueError, match="initial"):
        M1OperatingRecoveryConfig.model_validate(payload)
    payload = _config().model_dump(mode="json")
    payload["weak_prior_standard_deviation_fraction"] = 0
    with pytest.raises(ValueError):
        M1OperatingRecoveryConfig.model_validate(payload)


def test_saved_recovery_checks_objectives_inventory_and_hashes(tmp_path):
    p, a, forward = _fixture()
    result = run_m1_operating_recovery(_config(), p, a, np.ones(8, dtype=bool), forward)
    root = write_m1_operating_recovery(result, tmp_path / "recovery")
    validate_m1_operating_recovery(root)
    with pytest.raises(ValueError, match="exists"):
        write_m1_operating_recovery(result, root)
    (root / "fit-summary.csv").write_text("altered", encoding="utf-8")
    with pytest.raises(ValueError, match="hash"):
        validate_m1_operating_recovery(root)


def test_saved_backend_and_attempt_records_are_replayed_without_refitting(tmp_path):
    p, a, forward = _fixture()
    result = run_m1_operating_recovery(_config(), p, a, np.ones(8, dtype=bool), forward)
    root = write_m1_operating_recovery(result, tmp_path / "recovery")
    manifest = root / "m1-operating-recovery.manifest.json"
    original = json.loads(manifest.read_text(encoding="utf-8"))
    changed = dict(original)
    changed["backend_audits"] = json.loads(json.dumps(original["backend_audits"]))
    changed["backend_audits"][0]["relative_l2"] = 0.01
    manifest.write_text(json.dumps(changed), encoding="utf-8")
    with pytest.raises(ValueError, match="backend agreement"):
        validate_m1_operating_recovery(root)
    original["fit_attempts"] = original["fit_attempts"][:-1]
    original["optimizer_attempt_count"] -= 1
    manifest.write_text(json.dumps(original), encoding="utf-8")
    with pytest.raises(ValueError, match="multi-start inventory"):
        validate_m1_operating_recovery(root)


def test_insufficient_mask_keeps_all_pairs_without_fit_attempts():
    p, a, forward = _fixture()
    a["usable_mask"][:, :2] = False
    result = run_m1_operating_recovery(_config(), p, a, np.ones(8, dtype=bool), forward)
    assert [r["status"] for r in result.payload["fit_rows"]] == ["insufficient_pixels"] * 4
    assert result.payload["fit_attempts"] == []
    assert np.isnan(result.arrays["fitted_counts"]).all()


def test_unexpected_fit_error_does_not_reuse_previous_optimizer_row(tmp_path, monkeypatch):
    p, a, forward = _fixture()
    original = recovery.fit_joint_shape_observation
    calls = 0

    def injected(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 3:
            raise ValueError("software-only fit wrapper exception")
        return original(*args, **kwargs)

    monkeypatch.setattr(recovery, "fit_joint_shape_observation", injected)
    result = run_m1_operating_recovery(_config(), p, a, np.ones(8, dtype=bool), forward)
    failed = result.payload["fit_rows"][2]
    assert failed["status"] == "fit_exception"
    assert failed["original_optimizer_row"] is None
    assert failed["estimated_physical"] is None
    assert len(result.payload["fit_attempts"]) == 6
    root = write_m1_operating_recovery(result, tmp_path / "exception")
    validate_m1_operating_recovery(root)
