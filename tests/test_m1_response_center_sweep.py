"""Finite offset-campaign contracts; tiny software fixtures, not plasma evidence."""

from pathlib import Path

import numpy as np
import pytest
from test_m1_response_constraint_recovery import constraint, fake_constraint_fit
from test_m1_response_constraint_recovery import saved_cohort as upstream_saved_cohort  # noqa: F401
from test_m1_saved_mean_robustness import source as upstream_source  # noqa: F401

from arspectwin.infer import m1_response_center_sweep as study
from arspectwin.infer import m1_response_constraint_recovery as child
from arspectwin.learn.m1_frozen_predictor import canonical, pin, read_json


@pytest.fixture
def campaign(upstream_saved_cohort, tmp_path, monkeypatch):  # noqa: F811
    config, _, backend = upstream_saved_cohort
    monkeypatch.setattr(child, "fit_constrained_observation", fake_constraint_fit)

    def cpu(*args):
        args[-1]["cpu_propagations"] = 1
        return np.ones(backend.model.pixel_centers_m.size)

    monkeypatch.setattr(child, "cpu_total_counts", cpu)
    monkeypatch.setattr(child, "_signal_agreement", lambda *args: (0.0, 0.0))
    reference = child.prepare(config, tmp_path / "reference")
    child.run(reference)
    values = read_json(config)
    arms = []
    for name, delta in (("low", -0.02), ("high", 0.02)):
        snapshot = tmp_path / (name + "-snapshot.json")
        snapshot.write_bytes(canonical(constraint(value=0.04 + delta).model_dump(mode="json")))
        arm_config = tmp_path / (name + "-config.json")
        arm_config.write_bytes(
            canonical(
                values
                | dict(
                    study_id="software-" + name,
                    constraint_snapshot=str(snapshot),
                    constraint_snapshot_sha256=pin(snapshot)["sha256"],
                )
            )
        )
        arms.append(
            dict(
                arm_id=name,
                center_offset=delta,
                config_path=str(arm_config),
                config_sha256=pin(arm_config)["sha256"],
            )
        )
    cfg = tmp_path / "campaign.json"
    cfg.write_bytes(
        canonical(
            dict(
                schema_version="1.0.0",
                sweep_id="software-offset-campaign",
                reference_directory=str(reference),
                reference_inputs_sha256=pin(reference / child.INPUTS)["sha256"],
                reference_state_sha256=pin(reference / child.STATE)["sha256"],
                arms=arms,
                total_ceilings=dict(
                    backend_builds_upper_bound=2,
                    observation_packet_loads_upper_bound=2,
                    optimizer_attempts_upper_bound=24,
                    optimization_forward_calls_upper_bound=9600,
                    endpoint_cpu_propagations_upper_bound=4,
                ),
            )
        )
    )
    return cfg, reference


@pytest.mark.local_reports
def test_metadata_prepare_and_once_run_reuses_reference_and_counts_only_new_arms(
    campaign, tmp_path, monkeypatch
):
    cfg, reference = campaign
    before = {str(p): pin(p)["sha256"] for p in reference.rglob("*") if p.is_file()}
    with monkeypatch.context() as patch:
        patch.setattr(np, "load", lambda *a, **k: pytest.fail("preparation decoded arrays"))
        root = study.prepare(cfg, tmp_path / "out")
    assert all(study.inspect(root)[k] == 0 for k in study.COUNTERS)
    spec = read_json(root / study.INPUTS)
    assert spec["new_fit_slots"] == 8 and spec["observations_reused"] == 4
    study.run(root)
    state = study.inspect(root)
    assert state["status"] == "completed" and state["optimizer_attempts"] == 24
    assert state["optimization_forward_calls"] == 24 and state["endpoint_cpu_propagations"] == 4
    assert state["backend_builds"] == state["observation_packet_loads"] == 2
    assert before == {str(p): pin(p)["sha256"] for p in reference.rglob("*") if p.is_file()}
    saved = read_json(root / study.RESULT)
    assert saved["reference_recovery_calls"] == saved["new_noise_draws"] == 0
    assert all(len(c["saved"]["slots"]) == 4 for c in saved["cases"])
    with pytest.raises(ValueError, match="once"):
        study.run(root)
    (root / "extra.txt").write_text("fixture drift", encoding="utf-8")
    with pytest.raises(ValueError, match="inventory"):
        study.inspect(root)


@pytest.mark.local_reports
def test_precision_change_or_aggregate_budget_rejected_before_allocation(campaign, tmp_path):
    cfg, _ = campaign
    values = read_json(cfg)
    ceilings = values["total_ceilings"].copy()
    ceilings["optimizer_attempts_upper_bound"] = 23
    cfg.write_bytes(canonical(values | dict(total_ceilings=ceilings)))
    with pytest.raises(ValueError, match="ceiling"):
        study.prepare(cfg, tmp_path / "too-small")
    assert not (tmp_path / "too-small").exists()
    cfg.write_bytes(canonical(values))
    arm = values["arms"][0]
    arm_config = read_json(Path(arm["config_path"]))
    snapshot = arm_config["constraint_snapshot"]
    Path(snapshot).write_bytes(
        canonical(constraint(value=0.02, standard_deviation=0.02).model_dump(mode="json"))
    )
    arm_config["constraint_snapshot_sha256"] = pin(Path(snapshot))["sha256"]
    Path(arm["config_path"]).write_bytes(canonical(arm_config))
    arm["config_sha256"] = pin(Path(arm["config_path"]))["sha256"]
    cfg.write_bytes(canonical(values))
    with pytest.raises(ValueError, match="unchanged precision"):
        study.prepare(cfg, tmp_path / "changed-precision")
    assert not (tmp_path / "changed-precision").exists()


@pytest.mark.local_reports
def test_source_drift_before_claim_and_first_arm_failure_stops_second(
    campaign, tmp_path, monkeypatch
):
    cfg, _ = campaign
    root = study.prepare(cfg, tmp_path / "out")
    original = cfg.read_bytes()
    cfg.write_bytes(b"source drift")
    with pytest.raises(ValueError):
        study.run(root)
    assert not (root / study.CLAIM).exists()
    cfg.write_bytes(original)

    def fail(*a):
        raise RuntimeError("software backend failure")

    monkeypatch.setattr(child.pipeline, "build_runtime", fail)
    study.run(root)
    state = study.inspect(root)
    assert state["status"] == "failed" and state["backend_builds"] == 1
    assert state["children"][0]["child_status"] == "failed"
    assert state["children"][1]["execution_status"] == "not_executed"
    assert state["children"][1]["child_status"] == "prepared"
    second = root / "runs/high"
    assert not (second / child.CLAIM).exists()
    saved = read_json(root / study.RESULT)
    assert len(saved["cases"]) == 2 and all(
        s["status"] == "not_executed" for s in saved["cases"][1]["saved"]["slots"]
    )


@pytest.mark.local_reports
def test_saved_only_four_case_report_no_array_decode_or_science(campaign, tmp_path, monkeypatch):
    from arspectwin.infer import m1_response_center_report as report

    cfg, reference = campaign
    root = study.prepare(cfg, tmp_path / "out")
    with pytest.raises(ValueError, match="terminal"):
        report.render(root, tmp_path / "premature")
    study.run(root)
    before = {str(p): pin(p)["sha256"] for p in root.rglob("*") if p.is_file()}
    monkeypatch.setattr(np, "load", lambda *a, **k: pytest.fail("report decoded arrays"))
    monkeypatch.setattr(child, "run", lambda *a: pytest.fail("report reran child"))
    monkeypatch.setattr(
        child, "fit_constrained_observation", lambda *a, **k: pytest.fail("report fitted")
    )
    out = report.render(root, tmp_path / "report")
    manifest = report.inspect_report(out)
    assert manifest["scientific_calls"] == manifest["array_decodes"] == 0
    assert len(manifest["output_hashes"]) == 13
    data = read_json(out / "center-offset-summary.json")
    assert len(data["fits"]) == 16 and len(data["pairs"]) == 8
    assert len(data["groups"]) == 8 and data["scenarios"][0]["reused"]
    assert all(g["temperature_error_K"]["finite_count"] == 2 for g in data["groups"])
    assert all((out / (name + ".png")).is_file() for name in report.FIGURES)
    assert before == {str(p): pin(p)["sha256"] for p in root.rglob("*") if p.is_file()}
    assert "故意" in (out / "results.zh.md").read_text("utf-8")
    (out / "extra.txt").write_text("fixture drift", encoding="utf-8")
    with pytest.raises(ValueError, match="inventory"):
        report.inspect_report(out)


def test_four_case_scalar_statistics_keep_finite_boundary_missing_pairs_and_units():
    from arspectwin.infer import m1_response_center_report as report

    point = dict(point_index=0, parameters_velocity_SI=[15000, 1e10, 9000, 30000, 0.04, 0.1])

    def slots(error, response, slope):
        return [
            dict(
                point_index=0,
                draw_index=i,
                observation_index=i,
                status="boundary_limited" if i == 0 else "source_blocked",
                parameters_SI=[15000 + error, 1e10, 9000, 30000, response, slope]
                if i == 0
                else None,
                chi_square=1.0 if i == 0 else None,
                spectrum_chi_square=1.5 if i == 0 else None,
                constraint_chi_square=0.04 if i == 0 else None,
                joint_chi_square=1.54 if i == 0 else None,
            )
            for i in range(2)
        ]

    reference = dict(
        points=[point],
        baseline=slots(10, 0.04, 0.1),
        slots=slots(5, 0.04, 0.1),
        constraint=constraint().model_dump(mode="json"),
    )
    cases = [
        dict(
            arm_id=name,
            center_offset=delta,
            saved=dict(
                slots=slots(error, r, b),
                constraint=constraint(value=0.04 + delta).model_dump(mode="json"),
            ),
        )
        for name, delta, error, r, b in (
            ("low", -0.02, -10, 0.022, 0.13),
            ("high", 0.02, 40, 0.058, 0.08),
        )
    ]
    saved = dict(
        reference_saved=reference,
        cases=cases,
        sweep_id="software-report",
        status="completed_with_retained_blocks_or_limits",
        counters={},
        budget={},
    )
    data = report.summarize_saved(saved)
    assert len(data["fits"]) == 8 and len(data["pairs"]) == 4
    assert all(c["declared_pairs"] == 2 and c["finite_pairs"] == 1 for c in data["comparisons"])
    assert data["comparisons"][0]["mean_temperature_shift_K"] == -15
    assert data["comparisons"][1]["mean_temperature_shift_K"] == 35
    assert data["pairs"][0]["shift_continuum_slope"] == pytest.approx(0.03)
    assert data["groups"][0]["temperature_error_K"]["sample_sd"] is None
    assert data["groups"][0]["status_counts"]["boundary_limited"] == 1
    assert not data["confidence_interval_computed"] and not data["model_probability_computed"]
    cases[0]["saved"]["slots"][0]["observation_index"] = 9
    with pytest.raises(ValueError, match="observation"):
        report.summarize_saved(saved)
