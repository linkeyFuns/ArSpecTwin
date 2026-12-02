"""Analytic numerical tests only; no invented atomic or experimental data."""

import json

import numpy as np
import pytest

from arspectwin.identifiability import m1_observation_sensitivity as sensitivity


@pytest.fixture
def declared_config():
    return sensitivity.SensitivityConfig(
        schema_version="1.0.0",
        study_id="analytic-numerical-test",
        comparison_directory="unused",
        support_steps=(1e-3, 5e-4),
        maximum_relative_column_change=1e-3,
        svd_relative_rank_tolerance=1e-8,
        active_bound_coordinate_tolerance=1e-7,
    )


def test_support_coordinates_roundtrip_and_units_are_explicit():
    lo = np.array([10000.0, 1e9, 1e-11, 1e4, -0.2, -0.3])
    hi = np.array([20000.0, 2e9, 4e-11, 4e4, 0.2, 0.3])
    point = np.array([0.3, 0.4, 0.5, 0.6, 0.7, 0.8])
    physical = sensitivity.decode_support(point, lo, hi)
    np.testing.assert_allclose(sensitivity.encode_support(physical, lo, hi), point, atol=1e-14)
    np.testing.assert_allclose(physical[:4], lo[:4] * (hi[:4] / lo[:4]) ** point[:4])
    np.testing.assert_allclose(physical[4:], lo[4:] + point[4:] * (hi[4:] - lo[4:]))


@pytest.mark.parametrize("point", [np.full(6, 0.5), np.array([0.0, 1.0, 0.5, 0.5, 0.5, 0.5])])
def test_quadratic_jacobian_central_and_inward_stencils(point):
    seen = []

    def forward(q):
        assert np.all((q >= 0) & (q <= 1))
        seen.append(q.copy())
        return np.r_[q * q, np.nan]

    sigma, mask = np.r_[np.arange(1, 7), 0.0], np.r_[np.ones(6, dtype=bool), False]
    result = sensitivity.bounded_jacobians(
        forward, point, tuple(range(6)), sigma, mask, (1e-3, 5e-4)
    )
    for matrix in result["weighted_jacobians"]:
        np.testing.assert_allclose(matrix[mask], np.diag(2 * point / sigma[:6]), atol=2e-10)
        assert np.isnan(matrix[~mask]).all()
    assert result["prediction_evaluation_count"] == len(seen) == 25
    if point[0] == 0:
        assert result["stencils"][0][0]["kind"] == "forward_second_order"
        assert result["stencils"][0][1]["kind"] == "backward_second_order"


def test_fixed_shapes_are_never_perturbed():
    point = np.array([0.4, 0.5, 0.6, 0.7, 0.2, 0.8])
    result = sensitivity.bounded_jacobians(
        lambda q: q[:4], point, (0, 1, 2, 3), np.ones(4), np.ones(4, dtype=bool), (1e-3, 5e-4)
    )
    assert result["prediction_evaluation_count"] == 17
    assert np.all(result["evaluation_coordinates"][:, 4:] == point[4:])


@pytest.mark.parametrize("bad_sigma", [0.0, -1.0, np.nan, np.inf])
def test_bad_active_weights_fail_before_forward(bad_sigma):
    def forbidden(q):
        pytest.fail("invalid sigma was silently dropped")

    with pytest.raises(ValueError, match="sigma"):
        sensitivity.bounded_jacobians(
            forbidden,
            np.full(6, 0.5),
            (0,),
            np.array([bad_sigma]),
            np.ones(1, dtype=bool),
            (1e-3, 5e-4),
        )


def test_nonfinite_active_prediction_is_explicit_failure():
    with pytest.raises(ValueError, match="prediction"):
        sensitivity.bounded_jacobians(
            lambda q: np.array([np.nan]),
            np.full(6, 0.5),
            (0,),
            np.ones(1),
            np.ones(1, dtype=bool),
            (1e-3, 5e-4),
        )


def test_unstable_derivative_is_not_presented_as_accepted_diagnostics():
    point = np.full(6, 0.5)
    result = sensitivity.bounded_jacobians(
        lambda q: np.array([(q[0] - 0.5) ** 3]),
        point,
        (0,),
        np.ones(1),
        np.ones(1, dtype=bool),
        (1e-3, 5e-4),
    )
    check = sensitivity.step_check(result["weighted_jacobians"][:, np.array([True])], 1e-3)
    assert check["status"] == "step_unstable"
    assert check["maximum_relative_column_change"] > 2.9


def test_svd_projection_and_sign_in_analytic_full_rank_matrix():
    matrix = np.diag([4.0, 2.0, 1.0])
    result = sensitivity.matrix_diagnostics(matrix, 1e-8)
    assert result["numerical_rank"] == 3
    assert result["condition_number"] == 4
    np.testing.assert_allclose(result["singular_values"], [4, 2, 1])
    np.testing.assert_allclose(result["retained_norm_fractions"], 1)
    np.testing.assert_allclose(result["weak_direction"], [0, 0, 1])
    np.testing.assert_allclose(result["column_cosines"], np.eye(3))
    assert "covariance" not in result


def test_exact_compensation_is_rank_deficient_not_finite_uncertainty():
    result = sensitivity.matrix_diagnostics(np.array([[1.0, 1.0], [2.0, 2.0], [3.0, 3.0]]), 1e-8)
    assert result["numerical_rank"] == 1 and result["condition_number"] is None
    np.testing.assert_allclose(result["retained_norm_fractions"], 0, atol=1e-14)
    assert result["column_cosines"][0][1] == pytest.approx(1)


def test_zero_column_has_undefined_cosine():
    result = sensitivity.matrix_diagnostics(np.array([[1.0, 0.0], [2.0, 0.0]]), 1e-8)
    assert result["column_cosines"][0][1] is None
    assert result["column_cosines"][1][1] is None
    assert result["numerical_rank"] == 1


def test_feasible_weak_direction_is_one_sided_at_upper_bound():
    interval = sensitivity.feasible_interval(np.array([0.5, 1.0]), np.array([0.2, 0.8]))
    assert interval[1] == 0
    assert interval[0] < 0


@pytest.mark.parametrize("point", [np.ones(5), np.array([0.5] * 5 + [1.001])])
def test_invalid_coordinate_never_extrapolates(point):
    with pytest.raises(ValueError, match="coordinate"):
        sensitivity.bounded_jacobians(
            lambda q: np.ones(7), point, (0,), np.ones(7), np.ones(7, dtype=bool), (1e-3, 5e-4)
        )


def test_accepted_point_retains_same_point_ablation_and_boundary_slope(declared_config):
    point = np.array([0.5] * 4 + [1.0, 0.5])
    observed = point.copy()
    observed[4] = 2.0  # Analytic residual only; not experimental or atomic data.
    record, trace = sensitivity.analyse_point(
        lambda q: q.copy(),
        point,
        tuple(range(6)),
        np.ones(6),
        np.ones(6, dtype=bool),
        observed,
        point,
        declared_config,
    )
    assert record["status"] == "accepted"
    assert record["metrics"]["numerical_rank"] == 6
    assert record["fixed_shapes_same_point_ablation"]["numerical_rank"] == 4
    assert record["data_chi_square"] == 1.0
    assert record["active_bounds"][0]["bound"] == "upper"
    assert record["active_bounds"][0]["feasible_inward_half_chi_square_slope"] == pytest.approx(1)
    assert trace["stencils"][0][4]["kind"] == "backward_second_order"


def test_partial_prediction_failure_is_preserved_with_nan_slot(declared_config):
    calls = 0

    def failing(q):
        nonlocal calls
        calls += 1
        if calls == 3:
            raise ArithmeticError("analytic test failure")
        return q.copy()

    point = np.full(6, 0.5)
    record, trace = sensitivity.analyse_point(
        failing,
        point,
        tuple(range(6)),
        np.ones(6),
        np.ones(6, dtype=bool),
        point,
        point,
        declared_config,
    )
    assert record["status"] == "numerical_failed" and record["metrics"] is None
    assert record["prediction_evaluation_count"] == calls == 3
    assert record["error"]["type"] == "ArithmeticError"
    assert trace["evaluation_status"] == ["computed", "computed", "failed"]
    assert np.isnan(trace["evaluation_predicted_counts"][-1]).all()
    assert len(trace["evaluation_coordinates"]) == 3


def test_unstable_point_keeps_trace_without_svd_or_ablation(declared_config):
    point = np.full(6, 0.5)
    record, trace = sensitivity.analyse_point(
        lambda q: np.array([(q[0] - 0.5) ** 3]),
        point,
        (0,),
        np.ones(1),
        np.ones(1, dtype=bool),
        np.zeros(1),
        np.zeros(1),
        declared_config,
    )
    assert record["status"] == "step_unstable"
    assert record["metrics"] is None and record["fixed_shapes_same_point_ablation"] is None
    assert len(trace["evaluation_coordinates"]) == 5


def test_baseline_replay_mismatch_is_explicit_not_success(declared_config):
    point = np.full(6, 0.5)
    record, _ = sensitivity.analyse_point(
        lambda q: q.copy(),
        point,
        tuple(range(6)),
        np.ones(6),
        np.ones(6, dtype=bool),
        point,
        point + 0.1,
        declared_config,
    )
    assert record["status"] == "numerical_failed" and record["metrics"] is None
    assert "base prediction replay mismatch" in record["error"]["message"]


def test_output_never_overwrites_source_or_existing_report(tmp_path):
    comparison = tmp_path / "frozen-comparison"
    source = tmp_path / "source" / "implementation.py"
    bindings = [dict(path=str(source))]
    for target in (source.parent / "new", comparison / "new", tmp_path):
        with pytest.raises(ValueError, match="frozen"):
            sensitivity._protect_output(target, comparison, bindings)
    existing = tmp_path / "existing-report"
    existing.mkdir()
    with pytest.raises(FileExistsError, match="overwrite"):
        sensitivity._protect_output(existing, comparison, bindings)
    sensitivity._protect_output(tmp_path / "new-report", comparison, bindings)


@pytest.mark.parametrize("steps", [(0.0, 0.0), (0.001, 0.002), (0.25, 0.001)])
def test_invalid_declared_steps_reject_before_execution(declared_config, steps):
    with pytest.raises(ValueError, match="steps"):
        sensitivity.SensitivityConfig.model_validate(
            dict(declared_config.model_dump(), support_steps=steps)
        )


@pytest.mark.parametrize("tamper", [None, "gradient", "ablation", "interval", "step_check"])
def test_saved_arithmetic_replay_never_uses_forward(tmp_path, monkeypatch, declared_config, tamper):
    point = np.array([0.3, 0.4, 0.5, 0.6, 0.7, 0.8])
    observed = point + 0.1
    mask = np.ones(6, dtype=bool)
    record, trace = sensitivity.analyse_point(
        lambda q: q.copy(),
        point,
        tuple(range(6)),
        np.ones(6),
        mask,
        observed,
        point,
        declared_config,
    )
    assert record["status"] == "accepted"
    record.update(
        array_prefix="task0_joint_shapes",
        stencils=trace["stencils"],
        evaluation_status=trace["evaluation_status"],
        source_fit_record=dict(data_chi_square=record["data_chi_square"]),
    )
    if tamper == "gradient":
        record["half_chi_square_gradient"][0] += 1
    elif tamper == "ablation":
        record["fixed_shapes_same_point_ablation"]["numerical_rank"] = 1
    elif tamper == "interval":
        record["weak_direction_bound_step_interval"][0] += 0.1
    elif tamper == "step_check":
        record["step_check"]["maximum_relative_column_change"] += 1
    np.savez(
        tmp_path / sensitivity.ARRAYS,
        task0_fit_mask=mask,
        task0_sigma_counts=np.ones(6),
        task0_observed_counts=observed,
        task0_joint_shapes_weighted_jacobians=trace["weighted_jacobians"],
        task0_joint_shapes_evaluation_coordinates=trace["evaluation_coordinates"],
        task0_joint_shapes_evaluation_predicted_counts=trace["evaluation_predicted_counts"],
    )
    payload = dict(
        method=sensitivity.METHOD,
        source_bindings=[],
        output_hashes={sensitivity.ARRAYS: sensitivity.file_sha256(tmp_path / sensitivity.ARRAYS)},
        config=declared_config.model_dump(mode="json"),
        records=[record],
        status_counts=dict(accepted=1),
        fast_prediction_evaluation_count=25,
        new_cpu_propagation_count=0,
        new_optimizer_attempt_count=0,
        new_noise_draw_count=0,
    )
    (tmp_path / sensitivity.MANIFEST).write_text(json.dumps(payload), encoding="utf-8")

    def forbidden(*args, **kwargs):
        pytest.fail("arithmetic replay attempted forward evaluation")

    monkeypatch.setattr(sensitivity, "build_native_forward", forbidden)
    monkeypatch.setattr(sensitivity.NativeForward, "predict_counts_SI", forbidden)
    if tamper is None:
        sensitivity.validate_saved_sensitivity(tmp_path)
    else:
        expected = {
            "gradient": "residual/gradient/objective",
            "ablation": "same-point fixed-shape ablation",
            "interval": "feasible weak-direction interval",
            "step_check": "derivative step check",
        }[tamper]
        with pytest.raises(ValueError, match=expected):
            sensitivity.validate_saved_sensitivity(tmp_path)
