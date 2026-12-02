"""Constraint algebra and saved-packet contracts; software fixtures, not plasma evidence."""

import numpy as np
import pytest
from pydantic import ValidationError
from test_m1_saved_mean_robustness import source as upstream_source  # noqa: F401
from test_m1_scenario_pipeline import fake_recover
from test_m1_width_law_recovery import domain, probe

from arspectwin.identifiability.m1_observation_sensitivity import encode_support
from arspectwin.infer import m1_response_constraint_recovery as study
from arspectwin.infer import m1_saved_mean_robustness as cohort
from arspectwin.learn.m1_frozen_predictor import canonical, pin, read_json
from arspectwin.simulate import m1_scenario_pipeline as pipeline


def constraint(**changes):
    return study.ResponseConstraint.model_validate(
        dict(
            schema_version="1.0.0",
            constraint_id="software-oracle",
            parameter_name="response_tilt_fraction",
            units="1",
            value=0.04,
            standard_deviation=0.01,
            source_kind="synthetic_oracle",
            independently_measured=False,
            used_current_oes_observations=False,
            admission_status="synthetic_design",
            source_description="Synthetic software constraint; not experimental calibration.",
            source_bindings=[],
        )
        | changes
    )


@pytest.mark.parametrize("center", [0.04, -0.06])
def test_augmented_residual_matches_analytic_ridge_and_keeps_native_arrays(center):
    dom = domain()
    forward, y, calls, q = probe(dom)
    c = constraint(value=center)
    trace = {}
    result = study.fit_constrained_observation(
        forward,
        y,
        np.ones(y.shape),
        np.ones(y.shape, bool),
        0.2,
        dom,
        c,
        max_nfev=80,
        max_forward_calls_per_attempt=256,
        trace=trace,
    )
    expected = q.copy()
    span = dom.upper_parameters_SI[4] - dom.lower_parameters_SI[4]
    q_cal = (center - dom.lower_parameters_SI[4]) / span
    weight = (span / c.standard_deviation) ** 2
    expected[4] = (36 * q[4] + weight * q_cal) / (36 + weight)
    fitted_q = encode_support(
        result["parameters_SI"], dom.lower_parameters_SI, dom.upper_parameters_SI
    )
    np.testing.assert_allclose(fitted_q, expected, atol=1e-6)
    assert result is trace and result["status"] == "converged"
    assert result["predicted_counts"].shape == result["weighted_residuals"].shape == y.shape
    assert result["attempt_predicted_counts"].shape == (3, y.size)
    assert result["joint_chi_square"] == pytest.approx(
        result["spectrum_chi_square"] + result["constraint_chi_square"]
    )
    assert result["constraint_weighted_residual"] == pytest.approx(
        (result["parameters_SI"][4] - center) / c.standard_deviation
    )
    assert result["forward_calls"] == len(calls)
    assert "chi_square" not in result and all("chi_square" not in a for a in result["attempts"])
    assert not result["confidence_interval_computed"] and not result["global_minimum_guaranteed"]


@pytest.mark.parametrize("invalid", ["six_pixels", "float_mask", "outside_support"])
def test_virtual_constraint_cannot_supply_native_pixel_sufficiency(invalid):
    dom = domain()
    forward, y, calls, _ = probe(dom)
    mask = np.ones(y.shape, bool)
    c = constraint()
    if invalid == "six_pixels":
        mask[6:] = False
    elif invalid == "float_mask":
        mask = mask.astype(float)
    else:
        c = constraint(value=0.5)
    with pytest.raises(ValueError):
        study.fit_constrained_observation(
            forward,
            y,
            np.ones(y.shape),
            mask,
            0.2,
            dom,
            c,
            max_nfev=80,
            max_forward_calls_per_attempt=256,
        )
    assert not calls


@pytest.mark.parametrize(
    "changes",
    [
        dict(standard_deviation=0),
        dict(standard_deviation=float("nan")),
        dict(independently_measured=True),
        dict(used_current_oes_observations=True),
        dict(
            source_kind="independent_calibration",
            independently_measured=True,
            admission_status="reviewed_calibration",
        ),
    ],
)
def test_missing_precision_or_false_provenance_rejected(changes):
    with pytest.raises(ValidationError):
        constraint(**changes)


def test_limited_candidate_retained_with_separated_costs_and_exact_budget():
    dom = domain(starts=(0.5,))
    forward, y, calls, _ = probe(dom)
    result = study.fit_constrained_observation(
        forward,
        y,
        np.ones(y.shape),
        np.ones(y.shape, bool),
        0.2,
        dom,
        constraint(),
        max_nfev=80,
        max_forward_calls_per_attempt=3,
    )
    assert result["status"] == "forward_budget_exhausted"
    assert result["parameters_SI"] is not None
    assert result["forward_calls"] == len(calls) == 3
    assert result["joint_chi_square"] == pytest.approx(
        result["spectrum_chi_square"] + result["constraint_chi_square"]
    )
    assert "best_evaluated_joint_chi_square" in result["attempts"][0]


def test_independent_calibration_requires_and_checks_declared_evidence(tmp_path):
    evidence = tmp_path / "software-calibration-evidence.txt"
    evidence.write_text("Software evidence, not real measured calibration.", encoding="utf-8")
    c = constraint(
        source_kind="independent_calibration",
        independently_measured=True,
        admission_status="reviewed_calibration",
        source_bindings=[pin(evidence)],
    )
    study.check_constraint(c, domain())
    evidence.write_text("software drift", encoding="utf-8")
    with pytest.raises(ValueError):
        study.check_constraint(c, domain())


@pytest.fixture
def saved_cohort(upstream_source, tmp_path, monkeypatch):  # noqa: F811
    config, _, backend = upstream_source
    root = cohort.prepare(config, tmp_path / "cohort")
    monkeypatch.setattr(cohort.noise, "recover_noise_packet", fake_recover)
    cohort.run(root)
    snap = tmp_path / "constraint.json"
    snap.write_bytes(canonical(constraint().model_dump(mode="json")))
    new = tmp_path / "constraint-config.json"
    new.write_bytes(
        canonical(
            dict(
                schema_version="1.0.0",
                study_id="software-constraint",
                source_directory=str(root),
                source_inputs_sha256=pin(root / cohort.INPUTS)["sha256"],
                source_state_sha256=pin(root / cohort.STATE)["sha256"],
                constraint_snapshot=str(snap),
                constraint_snapshot_sha256=pin(snap)["sha256"],
                max_nfev=120,
                max_forward_calls_per_attempt=400,
                maximum_optimizer_attempts=12,
                maximum_optimization_forward_calls=4800,
                maximum_endpoint_cpu_propagations=2,
            )
        )
    )
    return new, root, backend


def fake_constraint_fit(forward, y, sigma, mask, exposure, dom, c, *, trace, **limits):
    # No physical prediction: coordination fixture with declared costs and attempts.
    p = [16500, 1.1e10, 9000, 30000, 0.04, 0.1]
    trace.update(
        status="converged",
        parameters_SI=p,
        joint_chi_square=1.0,
        spectrum_chi_square=1.0,
        constraint_chi_square=0.0,
        constraint_weighted_residual=0.0,
        forward_calls=3,
        attempts=[dict(attempt_index=i, status="optimizer_converged") for i in range(3)],
        predicted_counts=y.copy(),
        weighted_residuals=np.where(mask, 0.0, np.nan),
        attempt_predicted_counts=np.tile(y, (3, 1)),
        boundary_indices=[],
    )
    return trace


@pytest.mark.local_reports
def test_saved_packet_preparation_run_once_cpu_selection_and_truth_blindness(
    saved_cohort, tmp_path, monkeypatch
):
    config, parent, backend = saved_cohort
    original = cohort.inputs.load_observation_packet(parent / "observations")
    before = {str(p): pin(p)["sha256"] for p in parent.rglob("*") if p.is_file()}
    with monkeypatch.context() as patch:
        patch.setattr(np, "load", lambda *a, **k: pytest.fail("prepare decoded arrays"))
        root = study.prepare(config, tmp_path / "out")
    assert all(study.inspect(root)[k] == 0 for k in study.COUNTERS)
    monkeypatch.setattr(study, "fit_constrained_observation", fake_constraint_fit)

    def cpu(backend, grid, p, mode, exposure, truncation, trace):
        trace["cpu_propagations"] = 1
        return original.arrays["observed_counts"][0 if p[2] == 9000 else 2].copy()

    monkeypatch.setattr(study, "cpu_total_counts", cpu)
    # A fixture CPU signal can differ from other noisy rows; this test uses an
    # agreement stub, not a physical tolerance claim.
    monkeypatch.setattr(study, "_signal_agreement", lambda *a: (0.0, 0.0))
    monkeypatch.setattr(pipeline, "generate_pair", lambda *a: pytest.fail("new source"))
    monkeypatch.setattr(
        cohort.noise, "sample_saved_expectation", lambda *a: pytest.fail("new noise")
    )
    study.run(root)
    state = study.inspect(root)
    assert state["status"] == "completed"
    assert state["optimizer_attempts"] == 12 and state["optimization_forward_calls"] == 12
    assert state["endpoint_cpu_propagations"] == 2 and state["observation_packet_loads"] == 1
    request = read_json(root / "recovery-request.json")
    assert (
        not {"points", "truth", "baseline", "source_state", "seeds", "expected_counts"}
        & request.keys()
    )
    assert request["explicit_oracle_response_information"]
    assert not request["source_vectors_and_scoring_targets_supplied"]
    saved = read_json(root / study.RESULT)
    assert len(saved["slots"]) == len(saved["baseline"]) == 4
    assert [s["endpoint_CPU_selected"] for s in saved["slots"]] == [True, False, True, False]
    with np.load(root / study.ARRAYS, allow_pickle=False) as archive:
        for key in cohort.inputs.ARRAY_KEYS:
            np.testing.assert_array_equal(archive[key], original.arrays[key])
        assert archive["fitted_counts"].shape == (4, backend.model.pixel_centers_m.size)
    assert before == {str(p): pin(p)["sha256"] for p in parent.rglob("*") if p.is_file()}
    with pytest.raises(ValueError, match="once"):
        study.run(root)


@pytest.mark.local_reports
def test_budget_drift_and_global_failure_preserve_full_inventory(
    saved_cohort, tmp_path, monkeypatch
):
    config, _, _ = saved_cohort
    values = read_json(config)
    config.write_bytes(canonical(values | dict(maximum_optimizer_attempts=11)))
    with pytest.raises(ValueError, match="ceiling"):
        study.prepare(config, tmp_path / "too-small")
    assert not (tmp_path / "too-small").exists()
    config.write_bytes(canonical(values))
    root = study.prepare(config, tmp_path / "out")
    config.write_bytes(b"drift")
    with pytest.raises(ValueError):
        study.run(root)
    assert not (root / study.CLAIM).exists()
    config.write_bytes(canonical(values))

    def fail(*a):
        raise RuntimeError("software failure")

    monkeypatch.setattr(pipeline, "build_runtime", fail)
    study.run(root)
    assert study.inspect(root)["status"] == "failed"
    saved = read_json(root / study.RESULT)
    assert len(saved["slots"]) == 4 and all(s["status"] == "not_executed" for s in saved["slots"])
    assert all(len(s["attempts"]) == 3 for s in saved["slots"])
    assert all(a["status"] == "not_completed" for s in saved["slots"] for a in s["attempts"])


@pytest.mark.local_reports
def test_saved_only_report_retains_limits_and_never_decodes_arrays_or_refits(
    saved_cohort, tmp_path, monkeypatch
):
    from arspectwin.infer import m1_response_constraint_report as report

    config, _, _ = saved_cohort
    root = study.prepare(config, tmp_path / "out")
    with pytest.raises(ValueError, match="terminal"):
        report.render(root, tmp_path / "premature-report")
    monkeypatch.setattr(study, "fit_constrained_observation", fake_constraint_fit)

    def cpu_failure(*a):
        raise RuntimeError("fixture CPU failure")

    monkeypatch.setattr(study, "cpu_total_counts", cpu_failure)
    study.run(root)
    before = {str(p): pin(p)["sha256"] for p in root.rglob("*") if p.is_file()}
    monkeypatch.setattr(np, "load", lambda *a, **k: pytest.fail("report decoded arrays"))
    monkeypatch.setattr(study, "run", lambda *a: pytest.fail("report replayed science"))
    monkeypatch.setattr(
        study, "fit_constrained_observation", lambda *a, **k: pytest.fail("report refitted")
    )
    out = report.render(root, tmp_path / "report")
    manifest = report.inspect_report(out)
    assert manifest["scientific_calls"] == manifest["array_decodes"] == 0
    assert len(manifest["output_hashes"]) == 13
    data = read_json(out / "constraint-summary.json")
    assert data["declared_pairs"] == data["finite_pairs"] == 4
    assert data["constrained_status_counts"] == {"slot_failed": 2, "converged": 2}
    assert data["passed_selected_CPU_endpoints"] == 0
    assert not data["confidence_interval_computed"] and not data["model_probability_computed"]
    assert all((out / (name + ".png")).is_file() for name in report.FIGURES)
    assert before == {str(p): pin(p)["sha256"] for p in root.rglob("*") if p.is_file()}
    (out / "extra.txt").write_text("drift", encoding="utf-8")
    with pytest.raises(ValueError, match="inventory"):
        report.inspect_report(out)


def test_paired_statistics_do_not_drop_finite_boundaries_or_missing_pairs():
    from arspectwin.infer import m1_response_constraint_report as report

    common = dict(point_index=0, observation_index=0, draw_index=0)
    baseline = [
        common
        | dict(
            status="boundary_limited",
            parameters_SI=[15010, 1e10, 9000, 30000, 0.04, 0.1],
            chi_square=1,
        )
    ]
    slots = [
        common
        | dict(
            status="forward_budget_exhausted",
            parameters_SI=[15005, 1e10, 9000, 30000, 0.045, 0.1],
            spectrum_chi_square=2,
            constraint_chi_square=0.25,
            joint_chi_square=2.25,
            attempts=[],
            endpoint_CPU_selected=True,
            endpoint_CPU_status="no_finite_estimate",
        )
    ]
    common2 = common | dict(observation_index=1, draw_index=1)
    baseline.append(common2 | dict(status="source_blocked", parameters_SI=None, chi_square=None))
    slots.append(
        common2
        | dict(
            status="source_blocked",
            parameters_SI=None,
            attempts=[],
            endpoint_CPU_selected=False,
            endpoint_CPU_status="not_independently_checked",
        )
    )
    saved = dict(
        study_id="software-summary",
        status="completed_with_retained_blocks_or_limits",
        points=[dict(point_index=0, parameters_velocity_SI=[15000, 1e10, 9000, 30000, 0.04, 0.1])],
        baseline=baseline,
        slots=slots,
        constraint=constraint().model_dump(mode="json"),
        counters={},
        budget={},
    )
    data = report.summarize_saved(saved)
    assert data["finite_pairs"] == data["abs_error_improved_pairs"] == 1
    assert data["declared_pairs"] == 2 and data["groups"][0]["both_interior_converged"] == 0
    assert data["groups"][0]["constrained_temperature_error_K"]["sample_sd"] is None
    assert data["groups"][0]["constrained_temperature_error_K"]["bias"] == 5
    assert data["costs"][0]["spectrum_chi_square_change"] == 1
    assert data["pairs"][0]["constraint_pull"] == pytest.approx(0.5)
    slots[0]["joint_chi_square"] = 99
    with pytest.raises(ValueError, match="reconcile"):
        report.summarize_saved(saved)
