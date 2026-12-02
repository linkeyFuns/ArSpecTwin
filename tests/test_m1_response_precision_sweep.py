"""Focused precision-only contracts; tiny fixtures are not plasma accuracy evidence."""

from pathlib import Path

import numpy as np
import pytest
from test_m1_response_center_sweep import campaign as upstream_campaign  # noqa: F401
from test_m1_response_constraint_recovery import saved_cohort as upstream_saved_cohort  # noqa: F401
from test_m1_saved_mean_robustness import source as upstream_source  # noqa: F401

from arspectwin.infer import m1_response_center_sweep as old
from arspectwin.infer import m1_response_precision_sweep as study
from arspectwin.learn.m1_frozen_predictor import canonical, pin, read_json


@pytest.fixture
def precision(upstream_campaign, tmp_path):  # noqa: F811
    old_config, _ = upstream_campaign
    strong = old.prepare(old_config, tmp_path / "strong")
    old.run(strong)
    strong_config = read_json(old_config)
    arms = []
    for arm in strong_config["arms"]:
        config = read_json(Path(arm["config_path"]))
        constraint_path = Path(config["constraint_snapshot"])
        snapshot = read_json(constraint_path)
        new_snapshot = tmp_path / (arm["arm_id"] + "-weak-snapshot.json")
        new_snapshot.write_bytes(canonical(snapshot | dict(standard_deviation=0.03)))
        new_config = tmp_path / (arm["arm_id"] + "-weak-config.json")
        new_config.write_bytes(
            canonical(
                config
                | dict(
                    study_id="software-weak-" + arm["arm_id"],
                    constraint_snapshot=str(new_snapshot),
                    constraint_snapshot_sha256=pin(new_snapshot)["sha256"],
                )
            )
        )
        arms.append(
            arm
            | dict(
                arm_id="weak-" + arm["arm_id"],
                config_path=str(new_config),
                config_sha256=pin(new_config)["sha256"],
            )
        )
    cfg = tmp_path / "precision.json"
    cfg.write_bytes(
        canonical(
            dict(
                schema_version="1.0.0",
                sweep_id="software-precision",
                strong_directory=str(strong),
                strong_inputs_sha256=pin(strong / old.INPUTS)["sha256"],
                strong_state_sha256=pin(strong / old.STATE)["sha256"],
                relaxed_standard_deviation=0.03,
                arms=arms,
                total_ceilings=strong_config["total_ceilings"],
            )
        )
    )
    return cfg, strong


@pytest.mark.local_reports
def test_precision_prepare_zero_decode_once_execution_and_saved_source_preservation(
    precision, tmp_path, monkeypatch
):
    cfg, strong = precision
    before = {str(p): pin(p)["sha256"] for p in strong.rglob("*") if p.is_file()}
    with monkeypatch.context() as patch:
        patch.setattr(np, "load", lambda *a, **k: pytest.fail("preparation decoded arrays"))
        root = study.prepare(cfg, tmp_path / "out")
    assert all(study.inspect(root)[k] == 0 for k in study.COUNTERS)
    spec = read_json(root / study.INPUTS)
    assert spec["new_fit_slots"] == 8 and spec["observations_reused"] == 4
    assert spec["strong_saved"] == read_json(strong / old.RESULT)
    study.run(root)
    state = study.inspect(root)
    assert state["status"] == "completed"
    assert state["optimizer_attempts"] == state["optimization_forward_calls"] == 24
    assert state["endpoint_cpu_propagations"] == 4
    assert state["backend_builds"] == state["observation_packet_loads"] == 2
    assert before == {str(p): pin(p)["sha256"] for p in strong.rglob("*") if p.is_file()}
    with pytest.raises(ValueError, match="once"):
        study.run(root)


@pytest.mark.local_reports
def test_changed_center_or_unrelaxed_precision_rejected_before_allocation(precision, tmp_path):
    cfg, _ = precision
    values = read_json(cfg)
    arm = values["arms"][0]
    config = read_json(Path(arm["config_path"]))
    snapshot_path = Path(config["constraint_snapshot"])
    snapshot = read_json(snapshot_path)
    for change in (dict(value=0.021), dict(standard_deviation=0.01)):
        snapshot_path.write_bytes(canonical(snapshot | change))
        config["constraint_snapshot_sha256"] = pin(snapshot_path)["sha256"]
        Path(arm["config_path"]).write_bytes(canonical(config))
        arm["config_sha256"] = pin(Path(arm["config_path"]))["sha256"]
        cfg.write_bytes(canonical(values))
        with pytest.raises(ValueError, match="fixed synthetic biased center"):
            study.prepare(cfg, tmp_path / "bad")
        assert not (tmp_path / "bad").exists()


@pytest.mark.local_reports
def test_saved_only_six_case_report_preserves_science_and_actual_sigma(
    precision, tmp_path, monkeypatch
):
    from arspectwin.infer import m1_response_precision_report as report

    cfg, _ = precision
    root = study.prepare(cfg, tmp_path / "out")
    with pytest.raises(ValueError, match="terminal"):
        report.render(root, tmp_path / "early")
    study.run(root)
    before = {str(p): pin(p)["sha256"] for p in root.rglob("*") if p.is_file()}
    monkeypatch.setattr(np, "load", lambda *a, **k: pytest.fail("report decoded arrays"))
    monkeypatch.setattr(study, "run", lambda *a: pytest.fail("report reran campaign"))
    out = report.render(root, tmp_path / "report")
    manifest = report.inspect_report(out)
    assert manifest["scientific_calls"] == manifest["array_decodes"] == 0
    assert len(manifest["output_hashes"]) == 15
    data = read_json(out / "precision-summary.json")
    assert len(data["fits"]) == 24 and len(data["groups"]) == 12
    assert len(data["pairs"]) == 16 and len(data["comparisons"]) == 4
    assert sum(not r["reused"] for r in data["fits"]) == 8
    for row in data["fits"]:
        if not row["reused"]:
            assert row["standard_deviation"] == 0.03
            assert row["constraint_pull"] == pytest.approx(
                (row["response_tilt"] - row["center"]) / 0.03
            )
    assert all((out / (name + ".png")).is_file() for name in report.FIGURES)
    assert before == {str(p): pin(p)["sha256"] for p in root.rglob("*") if p.is_file()}
    (out / "extra.txt").write_text("fixture drift", encoding="utf-8")
    with pytest.raises(ValueError, match="inventory"):
        report.inspect_report(out)


def test_scalar_comparators_finite_boundary_missing_slots_and_pull_denominators():
    from test_m1_response_constraint_recovery import constraint

    from arspectwin.infer import m1_response_precision_report as report

    point = dict(point_index=0, parameters_velocity_SI=[15000, 1e10, 9000, 30000, 0.04, 0.1])

    def slots(error, response):
        return [
            dict(
                point_index=0,
                draw_index=i,
                observation_index=i,
                status="boundary_limited" if i == 0 else "source_blocked",
                parameters_SI=[15000 + error, 1e10, 9000, 30000, response, 0.1] if i == 0 else None,
                chi_square=1.0 if i == 0 else None,
                spectrum_chi_square=1.0 if i == 0 else None,
                constraint_chi_square=0.04 if i == 0 else None,
                joint_chi_square=1.04 if i == 0 else None,
            )
            for i in range(2)
        ]

    reference = dict(
        points=[point],
        baseline=slots(50, 0.04),
        slots=slots(10, 0.04),
        constraint=constraint().model_dump(mode="json"),
    )

    def cases(sigma, prefix, errors):
        return [
            dict(
                arm_id=prefix + name,
                center_offset=delta,
                saved=dict(
                    slots=slots(error, response),
                    constraint=constraint(value=0.04 + delta, standard_deviation=sigma).model_dump(
                        mode="json"
                    ),
                ),
            )
            for name, delta, response, error in zip(
                ("low", "high"), (-0.02, 0.02), (0.023, 0.057), errors, strict=True
            )
        ]

    strong_cases, weak_cases = cases(0.01, "", (-20, 40)), cases(0.03, "weak-", (-5, 25))
    common = dict(
        reference_saved=reference,
        sweep_id="software-precision",
        status="completed_with_retained_blocks_or_limits",
        counters={},
        budget={},
    )
    spec = dict(
        strong_saved=common | dict(cases=strong_cases),
        arms=[
            dict(
                arm_id=w["arm_id"],
                strong_arm_id=s["arm_id"],
                constraint=w["saved"]["constraint"],
            )
            for s, w in zip(strong_cases, weak_cases, strict=True)
        ],
    )
    saved = common | dict(cases=weak_cases)
    data = report.summarize_saved(spec, saved)
    assert len(data["fits"]) == 12 and len(data["groups"]) == 6
    assert data["center_contrast_summary"]["finite_pairs"] == 1
    assert data["center_contrast_summary"]["declared_pairs"] == 2
    assert data["center_contrast_summary"]["mean_strong_T_center_contrast_K"] == 60
    assert data["center_contrast_summary"]["mean_weak_T_center_contrast_K"] == 30
    assert data["center_contrast_summary"]["absolute_mean_contrast_reduction_percent"] == 50
    assert all(c["declared_pairs"] == 2 and c["finite_pairs"] == 1 for c in data["comparisons"])
    weak_low = next(r for r in data["fits"] if r["scenario"] == "weak-low" and r["finite"])
    assert weak_low["constraint_pull"] == pytest.approx(0.1)
    low = [c for c in data["comparisons"] if c["scenario"] == "weak-low"]
    assert low[0]["comparison_reference"] == "low" and low[0]["mean_T_shift_K"] == 15
    assert low[1]["comparison_reference"] == "aligned-reference" and low[1]["mean_T_shift_K"] == -15
    assert all(g["temperature_error_K"]["sample_sd"] is None for g in data["groups"])
    assert data["case_summaries"][3]["status_counts"]["boundary_limited"] == 1
    assert data["costs"][0]["constraint_chi_square"] is None
    weak_cases[0]["saved"]["slots"][0]["observation_index"] = 9
    with pytest.raises(ValueError, match="observation"):
        report.summarize_saved(spec, saved)
