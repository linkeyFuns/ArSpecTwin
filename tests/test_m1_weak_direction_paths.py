"""Finite-path algebraic tests, not fabricated plasma or experimental data."""

import json
from collections import Counter

import numpy as np
import pytest

from arspectwin.identifiability import m1_weak_direction_paths as paths


@pytest.fixture
def config():
    return paths.WeakPathConfig(
        schema_version="1.0.0",
        study_id="analytic-path-test",
        sensitivity_directory="unused",
        support_steps=(-0.1, -0.02, 0, 0.02, 0.1),
        maximum_relative_linearity_error=0.05,
        linear_norm_floor=1e-12,
        display_support_step=-0.1,
    )


def evaluate(forward, point, direction, matrix, steps, *, sigma=None, observed=None, free=None):
    base = np.asarray(forward(point), dtype=float)
    return paths.evaluate_weak_path(
        forward,
        point,
        tuple(range(6)) if free is None else free,
        direction,
        matrix,
        base,
        base if observed is None else observed,
        np.ones(base.size) if sigma is None else sigma,
        np.ones(base.size, dtype=bool),
        steps,
        0.05,
        1e-12,
    )


def test_linear_path_agrees_and_reuses_baseline_without_call():
    point = np.full(6, 0.5)
    seen = []

    def linear(q):
        seen.append(q.copy())
        return q.copy()

    record, arrays = paths.evaluate_weak_path(
        linear,
        point,
        tuple(range(6)),
        np.eye(6)[0],
        np.eye(6),
        point,
        point + 0.1,
        np.ones(6),
        np.ones(6, dtype=bool),
        (-0.1, 0, 0.1),
        0.05,
        1e-12,
    )
    assert len(seen) == record["prediction_evaluation_count"] == 2
    assert [r["status"] for r in record["points"]] == ["computed", "baseline_reused", "computed"]
    for row in record["points"]:
        assert row["metrics"]["weighted_linearity_error_l2"] < 1e-14
        assert row["metrics"]["data_chi_square_change"] == pytest.approx(
            row["metrics"]["linear_residual_chi_square_change"], abs=1e-14
        )
    assert record["points"][1]["metrics"]["relative_linearity_error"] is None
    assert record["points"][-1]["metrics"]["data_chi_square_change"] < 0
    np.testing.assert_array_equal(arrays["predicted_counts"][1], point)


def test_quadratic_remainder_has_declared_relative_error():
    point = np.full(6, 0.5)
    record, _ = evaluate(
        lambda q: q * q,
        point,
        np.eye(6)[0],
        np.eye(6),
        (-0.1, -0.02, 0, 0.02, 0.1),
    )
    for row in record["points"]:
        step = row["support_step"]
        metric = row["metrics"]
        assert metric["weighted_linearity_error_l2"] == pytest.approx(step * step, abs=1e-14)
        if step:
            assert metric["relative_linearity_error"] == pytest.approx(abs(step), abs=1e-13)
            expected = "within_declared_limit" if abs(step) <= 0.05 else "outside_declared_limit"
            assert metric["linearity_status"] == expected


@pytest.mark.parametrize("coordinate", [0.99, 1.0])
def test_infeasible_points_are_retained_never_clipped_or_evaluated(coordinate):
    point = np.full(6, 0.5)
    point[0] = coordinate
    seen = []

    def forward(q):
        assert np.all((q >= 0) & (q <= 1))
        seen.append(q.copy())
        return q.copy()

    record, arrays = paths.evaluate_weak_path(
        forward,
        point,
        tuple(range(6)),
        np.eye(6)[0],
        np.eye(6),
        point,
        point,
        np.ones(6),
        np.ones(6, dtype=bool),
        (-0.02, 0, 0.02),
        0.05,
        1e-12,
    )
    assert len(seen) == 1
    assert record["points"][-1]["status"] == "infeasible"
    assert record["points"][-1]["metrics"] is None
    assert arrays["candidate_coordinates"][-1, 0] == coordinate + 0.02
    assert np.isnan(arrays["predicted_counts"][-1]).all()
    assert record["points"][-1]["violated_indices"] == [0]


def test_fixed_shapes_are_unchanged_through_finite_path():
    point = np.array([0.5, 0.5, 0.5, 0.5, 0.2, 0.8])
    record, arrays = evaluate(
        lambda q: q.copy(),
        point,
        np.eye(4)[0],
        np.eye(6)[:, :4],
        (-0.1, 0, 0.1),
        free=(0, 1, 2, 3),
    )
    np.testing.assert_array_equal(
        arrays["candidate_coordinates"][:, 4:], np.tile(point[4:], (3, 1))
    )
    assert record["prediction_evaluation_count"] == 2


def test_failed_nonzero_prediction_does_not_erase_other_points():
    point = np.full(6, 0.5)

    def forward(q):
        if q[0] < 0.5:
            raise ArithmeticError("analytic trial failure")
        return q.copy()

    record, arrays = evaluate(
        forward,
        point,
        np.eye(6)[0],
        np.eye(6),
        (-0.1, 0, 0.1),
    )
    assert record["prediction_evaluation_count"] == 2
    assert [r["status"] for r in record["points"]] == [
        "numerical_failed",
        "baseline_reused",
        "computed",
    ]
    assert record["points"][0]["error"]["type"] == "ArithmeticError"
    assert record["points"][0]["metrics"] is None
    assert np.isnan(arrays["predicted_counts"][0]).all()
    assert arrays["candidate_coordinates"][0, 0] == 0.4


@pytest.mark.parametrize("bad", [0, -1, np.nan, np.inf])
def test_invalid_active_sigma_rejects_before_forward(bad):
    def forbidden(q):
        pytest.fail("invalid weights triggered a prediction")

    sigma = np.ones(6)
    sigma[0] = bad
    with pytest.raises(ValueError, match="sigma"):
        paths.evaluate_weak_path(
            forbidden,
            np.full(6, 0.5),
            tuple(range(6)),
            np.eye(6)[0],
            np.eye(6),
            np.ones(6),
            np.ones(6),
            sigma,
            np.ones(6, dtype=bool),
            (-0.1, 0, 0.1),
            0.05,
            1e-12,
        )


def test_masked_bad_values_remain_native_slots():
    point = np.full(6, 0.5)
    mask = np.r_[np.ones(6, dtype=bool), False]
    record, arrays = paths.evaluate_weak_path(
        lambda q: np.r_[q, np.nan],
        point,
        tuple(range(6)),
        np.eye(6)[0],
        np.vstack([np.eye(6), np.full(6, np.nan)]),
        np.r_[point, np.nan],
        np.r_[point, np.nan],
        np.r_[np.ones(6), 0],
        mask,
        (-0.1, 0, 0.1),
        0.05,
        1e-12,
    )
    assert record["fit_pixel_count"] == 6
    assert np.isnan(arrays["weighted_changes"][:, -1]).all()
    assert arrays["predicted_counts"].shape == (3, 7)


def test_zero_linear_norm_does_not_manufacture_relative_accuracy():
    point = np.full(6, 0.5)
    record, _ = evaluate(
        lambda q: np.zeros(6),
        point,
        np.eye(6)[0],
        np.zeros((6, 6)),
        (-0.1, 0, 0.1),
    )
    assert all(row["metrics"]["relative_linearity_error"] is None for row in record["points"])
    assert all(row["metrics"]["linearity_status"] == "not_assessed" for row in record["points"])


@pytest.mark.parametrize("steps", [(0, 0.1), (-0.1, 0, 0, 0.1), (0.1, 0, -0.1), (-0.1, 0, np.inf)])
def test_bad_protocol_rejected_before_execution(config, steps):
    with pytest.raises(ValueError, match="steps"):
        paths.WeakPathConfig.model_validate(dict(config.model_dump(), support_steps=steps))


def test_direction_must_be_unit_and_dimensions_aligned():
    with pytest.raises(ValueError, match="unit"):
        paths.candidate_coordinates(np.full(6, 0.5), tuple(range(6)), np.ones(6), (-0.1, 0, 0.1))


def test_unavailable_path_retains_every_declared_slot(config):
    record, arrays = paths.unavailable_path(config.support_steps, 12, "upstream unavailable")
    assert len(record["points"]) == len(config.support_steps)
    assert record["prediction_evaluation_count"] == 0
    assert all(row["status"] == "sensitivity_unavailable" for row in record["points"])
    assert all(row["metrics"] is None for row in record["points"])
    assert np.isnan(arrays["predicted_counts"]).all()


def test_nonfinite_trial_is_not_success_and_next_trial_survives():
    point = np.full(6, 0.5)
    record, arrays = evaluate(
        lambda q: np.full(6, np.nan) if q[0] < 0.5 else q.copy(),
        point,
        np.eye(6)[0],
        np.eye(6),
        (-0.1, 0, 0.1),
    )
    assert record["points"][0]["status"] == "numerical_failed"
    assert record["points"][-1]["status"] == "computed"
    assert np.isnan(arrays["predicted_counts"][0]).all()


@pytest.mark.parametrize(
    "tamper", [None, "metrics", "coordinates", "tangent", "physical", "infeasible", "baseline"]
)
def test_saved_replay_is_arithmetic_only_and_rejects_tampering(
    tmp_path, monkeypatch, config, tamper
):
    point = np.full(6, 0.5)
    point[0] = 0.99
    direction = np.eye(6)[0]
    mask = np.ones(6, dtype=bool)
    record, data = paths.evaluate_weak_path(
        lambda q: q.copy(),
        point,
        tuple(range(6)),
        direction,
        np.eye(6),
        point,
        point,
        np.ones(6),
        mask,
        config.support_steps,
        config.maximum_relative_linearity_error,
        config.linear_norm_floor,
    )
    # Algebraic coordinate/array fixture only, not a plasma observation or physical database.
    low = np.r_[np.ones(4), -0.5, -0.5]
    high = np.r_[np.full(4, 2.0), 0.5, 0.5]
    baseline_SI = paths.sensitivity.decode_support(point, low, high)
    physical = np.full((len(config.support_steps), 6), np.nan)
    for index, candidate in enumerate(data["candidate_coordinates"]):
        if np.all((candidate >= 0) & (candidate <= 1)):
            physical[index] = paths.sensitivity.decode_support(candidate, low, high)
    data.update(
        candidate_parameters_SI=physical,
        baseline_counts=point,
        weighted_jacobian=np.eye(6),
        baseline_coordinates=point,
        weak_direction=direction,
        lower_parameters_SI=low,
        upper_parameters_SI=high,
    )
    record.update(
        array_prefix="task0_joint_shapes",
        source_sensitivity_record=dict(
            free_indices=list(range(6)),
            support_coordinates=point.tolist(),
            metrics=dict(weak_direction=direction.tolist()),
            data_chi_square=0.0,
            source_fit_record=dict(estimated_physical=baseline_SI.tolist()),
        ),
    )
    if tamper == "metrics":
        record["points"][0]["metrics"]["weighted_prediction_change_l2"] += 1
    elif tamper == "coordinates":
        data["candidate_coordinates"][0, 0] += 0.01
    elif tamper == "tangent":
        data["weighted_tangent"][0] += 0.01
    elif tamper == "physical":
        data["candidate_parameters_SI"][0, 0] += 0.01
    elif tamper == "infeasible":
        record["points"][-1]["status"] = "computed"
        record["prediction_evaluation_count"] += 1
    elif tamper == "baseline":
        data["predicted_counts"][2, 0] += 0.01
    arrays = {"task0_joint_shapes_" + key: value for key, value in data.items()}
    arrays.update(
        support_steps=np.asarray(config.support_steps),
        task0_fit_mask=mask,
        task0_sigma_counts=np.ones(6),
        task0_observed_counts=point,
    )
    np.savez(tmp_path / paths.ARRAYS, **arrays)
    payload = dict(
        method=paths.METHOD,
        source_bindings=[],
        output_hashes={paths.ARRAYS: paths.file_sha256(tmp_path / paths.ARRAYS)},
        config=config.model_dump(mode="json"),
        records=[record],
        status_counts=dict(Counter(p["status"] for p in record["points"])),
        fast_prediction_evaluation_count=record["prediction_evaluation_count"],
        new_cpu_propagation_count=0,
        new_optimizer_attempt_count=0,
        new_noise_draw_count=0,
    )
    (tmp_path / paths.MANIFEST).write_text(json.dumps(payload), encoding="utf-8")

    def forbidden(*args, **kwargs):
        pytest.fail("saved path replay called a forward model")

    monkeypatch.setattr(paths, "build_native_forward", forbidden)
    monkeypatch.setattr(paths.sensitivity.NativeForward, "predict_counts_SI", forbidden)
    if tamper is None:
        paths.validate_saved_weak_paths(tmp_path)
    else:
        expected = dict(
            metrics="numerical metrics",
            coordinates="candidate coordinate",
            tangent="saved tangent",
            physical="SI parameter decode",
            infeasible="infeasible path point",
            baseline="baseline prediction",
        )[tamper]
        with pytest.raises(ValueError, match=expected):
            paths.validate_saved_weak_paths(tmp_path)
