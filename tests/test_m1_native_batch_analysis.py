"""Analytic contracts for the native saved-fit adapter; no physical fixture data."""

import json

import numpy as np
import pytest

from arspectwin.atomic import file_sha256
from arspectwin.identifiability import m1_native_batch_analysis as native
from arspectwin.identifiability import m1_observation_sensitivity as sensitivity
from arspectwin.identifiability import m1_weak_direction_paths as paths
from arspectwin.infer import m1_native_batch_comparison as comparison
from arspectwin.infer import m1_observation_task as task


@pytest.fixture
def config():
    return sensitivity.SensitivityConfig(
        schema_version="1.0.0",
        study_id="analytic-adapter-contract",
        comparison_directory="comparison",
        support_steps=(0.001, 0.0005),
        maximum_relative_column_change=0.001,
        svd_relative_rank_tolerance=1e-8,
        active_bound_coordinate_tolerance=1e-7,
    )


def weak_config():
    return paths.WeakPathConfig(
        schema_version="1.0.0",
        study_id="analytic-path-contract",
        sensitivity_directory="unused",
        support_steps=(-0.1, -0.05, -0.01, -0.002, 0, 0.002, 0.01, 0.05, 0.1),
        maximum_relative_linearity_error=0.05,
        linear_norm_floor=1e-12,
        display_support_step=-0.1,
    )


def source_fixture(tmp_path):
    root = tmp_path / "comparison"
    root.mkdir()
    fit = tmp_path / "task"
    fit.mkdir()
    rows = [dict(arm=a, estimated_physical=None) for a in ("joint_shapes", "fixed_shapes")]
    result = fit / task.RESULT
    result.write_text(json.dumps(dict(sample_records=rows)), encoding="utf-8")
    outputs = {}
    for name in native.COMPARISON_OUTPUTS:
        (root / name).write_bytes(b"nonphysical output contract")
        outputs[name] = file_sha256(root / name)
    payload = dict(
        method=comparison.METHOD,
        source_physical_group="test-identity",
        source_split="validation",
        output_hashes=outputs,
        source_bindings=[dict(path=str(result), sha256=file_sha256(result), role="test_fixture")],
        tasks=[
            dict(
                task_directory=str(fit),
                association=dict(source_physical_group="test-identity", source_split="validation"),
                arms={r["arm"]: dict(record=r) for r in rows},
            )
        ],
    )
    (root / "comparison.manifest.json").write_text(json.dumps(payload), encoding="utf-8")
    return root, payload


def test_native_source_identity_does_not_require_historical_manifest_field(tmp_path, config):
    source_fixture(tmp_path)
    _, payload, bindings = native.native_sources(tmp_path / "config.yaml", config, pin_code=False)
    assert payload["method"] == comparison.METHOD
    assert "result_manifest_sha256" not in payload["tasks"][0]
    assert len(bindings) == 6  # original result, comparison manifest, four report outputs


@pytest.mark.parametrize("tamper", ["method", "inventory", "group", "arm", "fit", "unbound"])
def test_native_preflight_rejects_wrong_or_unbound_sources(tmp_path, config, tamper):
    root, payload = source_fixture(tmp_path)
    if tamper == "method":
        payload["method"] = "read_only_paired_native_observation_diagnostics"
    elif tamper == "inventory":
        payload["output_hashes"].pop("native-fit-summary-SI.csv")
    elif tamper == "group":
        payload["tasks"][0]["association"]["source_physical_group"] = "different"
    elif tamper == "arm":
        payload["tasks"][0]["arms"].pop("fixed_shapes")
    elif tamper == "fit":
        payload["tasks"][0]["arms"]["joint_shapes"]["record"]["estimated_physical"] = [1] * 6
    else:
        payload["source_bindings"] = []
    (root / "comparison.manifest.json").write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError):
        native.native_sources(tmp_path / "config.yaml", config, pin_code=False)


def test_mutated_comparison_output_is_blocked(tmp_path, config):
    root, _ = source_fixture(tmp_path)
    (root / "native-fit-summary-SI.csv").write_bytes(b"changed")
    with pytest.raises(ValueError, match="output"):
        native.native_sources(tmp_path / "config.yaml", config, pin_code=False)


def test_budget_is_conservative_and_does_not_use_outcomes():
    result = native.analysis_envelope(3, weak_config())
    assert result == dict(
        fit_arm_slots=6,
        finite_path_slots=54,
        maximum_sensitivity_predictions=126,
        maximum_path_predictions=48,
        maximum_analysis_prediction_evaluations=174,
        maximum_new_cpu_propagations=0,
        maximum_new_optimizer_attempts=0,
        maximum_new_noise_draws=0,
    )
    with pytest.raises(ValueError):
        native.analysis_envelope(0, weak_config())


@pytest.mark.parametrize("arm,expected", [("joint_shapes", 25), ("fixed_shapes", 17)])
def test_adapter_reuses_bounded_numerics_and_retains_fixed_coordinates(config, arm, expected):
    # Dimensionless algebraic model only, not an atomic/calibration/experimental fixture.
    low, high = np.array([1.0, 1.0, 1.0, 1.0, -1.0, -1.0]), np.array([2.0] * 4 + [1.0, 1.0])
    q = np.array([1.0, 0.5, 0.5, 0.5, 0.5, 0.5])
    physical = sensitivity.decode_support(q, low, high)
    saved = dict(estimated_physical=physical.tolist(), data_chi_square=0.0)
    calls = []

    class AlgebraicBackend:
        def predict_counts_SI(self, p, exposure_s):
            value = sensitivity.encode_support(p, low, high)
            calls.append(value)
            return value

    record, trace = native.analyse_saved_arm(
        AlgebraicBackend(),
        saved,
        arm,
        low,
        high,
        1.0,
        np.ones(6),
        np.ones(6, dtype=bool),
        q,
        q,
        config,
        None,
    )
    assert record["status"] == "accepted"
    assert record["prediction_evaluation_count"] == len(calls) == expected
    assert trace["stencils"][0][0]["kind"] == "backward_second_order"
    if arm == "fixed_shapes":
        np.testing.assert_allclose(np.asarray(calls)[:, 4:], 0.5)


@pytest.mark.parametrize("missing_fit", [False, True])
def test_missing_backend_or_fit_preserves_slot_without_predictions(config, missing_fit):
    row = dict(estimated_physical=None if missing_fit else [1.0] * 6)
    record, trace = native.analyse_saved_arm(
        None,
        row,
        "joint_shapes",
        np.ones(6),
        np.ones(6) * 2,
        1.0,
        np.ones(6),
        np.ones(6, dtype=bool),
        np.zeros(6),
        np.zeros(6),
        config,
        dict(type="DeclaredFailure", message="kept"),
    )
    assert record["status"] == ("fit_unavailable" if missing_fit else "backend_unavailable")
    assert record["prediction_evaluation_count"] == 0
    assert record["error"]["message"] == "kept" and not trace


def test_first_prediction_failure_retains_attempt_and_nan_trace(config):
    class FailingBackend:
        def predict_counts_SI(self, p, exposure_s):
            raise RuntimeError("analytic failure")

    low, high = np.array([1.0] * 4 + [-1.0, -1.0]), np.array([2.0] * 4 + [1.0, 1.0])
    record, trace = native.analyse_saved_arm(
        FailingBackend(),
        dict(estimated_physical=[1.5] * 4 + [0.0, 0.0]),
        "joint_shapes",
        low,
        high,
        1.0,
        np.ones(6),
        np.ones(6, dtype=bool),
        np.zeros(6),
        np.zeros(6),
        config,
        None,
    )
    assert record["status"] == "numerical_failed" and record["metrics"] is None
    assert record["prediction_evaluation_count"] == 1
    assert len(trace["evaluation_status"]) == 1
    assert np.isnan(trace["evaluation_predicted_counts"]).all()


def test_invalid_arm_is_not_silently_treated_as_fixed(config):
    with pytest.raises(ValueError, match="arm"):
        native.analyse_saved_arm(
            None,
            {},
            "unknown",
            np.ones(6),
            np.ones(6),
            1.0,
            np.ones(6),
            np.ones(6, dtype=bool),
            np.zeros(6),
            np.zeros(6),
            config,
            None,
        )


def test_pipeline_freezes_before_evaluations_and_claim_blocks_retry(tmp_path, monkeypatch, config):
    import yaml

    from workflows import run_native_batch_analysis as runner

    root = tmp_path / "analysis"
    a, b = tmp_path / "configs" / "a.yaml", tmp_path / "configs" / "b.yaml"
    a.parent.mkdir()
    a.write_text(yaml.safe_dump(config.model_dump(mode="json")), encoding="utf-8")
    finite = weak_config().model_dump(mode="json")
    finite["sensitivity_directory"] = str(root / "sensitivity")
    b.write_text(yaml.safe_dump(finite), encoding="utf-8")
    monkeypatch.setattr(
        native,
        "native_sources",
        lambda *args: (
            tmp_path / "comparison",
            dict(tasks=[{}], source_physical_group="algebraic-group", source_split="validation"),
            [],
        ),
    )
    monkeypatch.setattr(
        native,
        "run_native_sensitivity",
        lambda *args: pytest.fail("preparation evaluated predictions"),
    )
    monkeypatch.setattr(
        paths, "run_saved_weak_paths", lambda *args: pytest.fail("preparation evaluated paths")
    )
    runner.prepare(a, b, root)
    plan = json.loads((root / runner.PLAN).read_bytes())
    assert plan["envelope"]["maximum_analysis_prediction_evaluations"] == 58
    assert not (root / "sensitivity").exists()
    # Failure is preserved once; an occupied claim cannot trigger a second prediction.
    monkeypatch.setattr(
        native,
        "run_native_sensitivity",
        lambda *args: (_ for _ in ()).throw(RuntimeError("declared failure")),
    )
    with pytest.raises(RuntimeError, match="declared failure"):
        runner.run(root)
    state = json.loads((root / runner.STATE).read_bytes())
    assert state["status"] == "failed_preserved_no_retry" and state["counts"] is None
    assert state["count_complete"] is False and (root / runner.CLAIM).is_file()
    with pytest.raises(ValueError, match="prepared"):
        runner.run(root)


def test_source_drift_blocks_claim_and_any_prediction(tmp_path, monkeypatch):
    from workflows import run_native_batch_analysis as runner

    source = tmp_path / "source.cfg"
    source.write_bytes(b"before")
    root = tmp_path / "run"
    root.mkdir()
    plan = dict(source_bindings=[native._pin(source, "test_source")])
    (root / runner.PLAN).write_text(json.dumps(plan), encoding="utf-8")
    (root / runner.STATE).write_text(
        json.dumps(dict(status="prepared", plan_sha256=file_sha256(root / runner.PLAN))),
        encoding="utf-8",
    )
    source.write_bytes(b"changed")
    monkeypatch.setattr(native, "run_native_sensitivity", lambda *a: pytest.fail("new prediction"))
    with pytest.raises(ValueError, match="hash"):
        runner.run(root)
    assert not (root / runner.CLAIM).exists()
