"""Run topology and failure persistence with software-only metadata fixtures."""

import pytest

from arspectwin.infer import m1_width_law_recovery_run as runner
from arspectwin.learn.m1_frozen_predictor import canonical, pin, read_json


def fixture_config(tmp_path, monkeypatch):
    marker = tmp_path / "source.txt"
    marker.write_text("software metadata, not spectroscopy", encoding="utf-8")
    lo, hi = [14000, 5e9, 2e-11, 15000, -0.15, -0.25], [21000, 2e10, 3.5e-11, 45000, 0.15, 0.35]
    records = [
        dict(
            observation_index=i,
            observation_id=f"software-{i}",
            status="converged" if i else "source_blocked",
            estimated_physical=[16000, 1e10, 2.2e-11, 30000, 0, 0.1] if i else None,
        )
        for i in range(2)
    ]
    monkeypatch.setattr(
        runner,
        "comparison_metadata",
        lambda directory: dict(
            task_directory=tmp_path / "task",
            source_bindings=[pin(marker)],
            records=records,
            request=dict(lower_parameters_SI=lo, upper_parameters_SI=hi),
            endpoint_cpu_source_grid_points=360001,
            relative_l2_tolerance=1e-3,
            active_max_relative_tolerance=7e-3,
        ),
    )
    config = tmp_path / "config.yaml"
    config.write_bytes(
        canonical(
            dict(
                schema_version="1.0.0",
                study_id="test-recovery",
                comparison_directory=str(tmp_path / "comparison"),
                velocity_lower_m_s=6000,
                velocity_upper_m_s=12000,
                initial_support_fractions=[0.25, 0.5, 0.75],
                boundary_coordinate_tolerance=1e-4,
                inter_start_coordinate_tolerance=0.1,
                max_nfev=120,
                max_forward_calls_per_attempt=400,
            )
        )
    )
    return config


def test_prepare_keeps_blocked_slots_units_domains_and_budget(tmp_path, monkeypatch):
    config = fixture_config(tmp_path, monkeypatch)
    root = runner.prepare_recovery(config, tmp_path / "out")
    spec = read_json(root / runner.INPUTS)
    assert runner.inspect_recovery(root)["status"] == "prepared"
    assert len(spec["slots"]) == 4 and spec["budget"]["optimizer_attempts_upper_bound"] == 6
    assert spec["budget"]["optimization_forward_calls_upper_bound"] == 2400
    assert spec["budget"]["endpoint_cpu_propagations_upper_bound"] == 2
    assert spec["domains"]["constant_velocity"]["lower_parameters_SI"][2] == 6000
    assert spec["domains"]["constant_wavelength"]["lower_parameters_SI"][2] == 2e-11
    assert all(len(s["attempts"]) == 3 for s in spec["slots"])


def test_failed_run_keeps_every_slot_and_attempt_no_resume(tmp_path, monkeypatch):
    config = fixture_config(tmp_path, monkeypatch)
    root = runner.prepare_recovery(config, tmp_path / "out")

    def fail(*args):
        raise RuntimeError("deliberate software failure")

    monkeypatch.setattr(runner, "execute_recovery", fail)
    with pytest.raises(RuntimeError, match="deliberate"):
        runner.run_recovery(root)
    result = read_json(root / runner.RESULT)
    assert runner.inspect_recovery(root)["status"] == "failed"
    assert len(result["slots"]) == 4
    assert all(
        s["status"] == "study_failed" and s["parameters_SI"] is None for s in result["slots"]
    )
    assert all(a["status"] == "study_failed" for s in result["slots"] for a in s["attempts"])
    with pytest.raises(ValueError, match="once"):
        runner.run_recovery(root)


def test_source_drift_blocks_before_science(tmp_path, monkeypatch):
    config = fixture_config(tmp_path, monkeypatch)
    root = runner.prepare_recovery(config, tmp_path / "out")
    (tmp_path / "source.txt").write_text("changed", encoding="utf-8")
    called = []
    monkeypatch.setattr(runner, "execute_recovery", lambda *args: called.append(True))
    with pytest.raises(ValueError):
        runner.run_recovery(root)
    assert not called and runner.inspect_recovery(root)["status"] == "failed"


def test_existing_output_and_protected_path_refused(tmp_path, monkeypatch):
    config = fixture_config(tmp_path, monkeypatch)
    runner.prepare_recovery(config, tmp_path / "out")
    with pytest.raises(FileExistsError):
        runner.prepare_recovery(config, tmp_path / "out")
    with pytest.raises(ValueError, match="independent"):
        runner.prepare_recovery(config, tmp_path / "task/child")


@pytest.mark.parametrize(
    "update",
    [
        {"velocity_lower_m_s": 12000},
        {"velocity_upper_m_s": 3e8},
        {"resume": True},
        {"max_forward_calls_per_attempt": 0},
        {"initial_support_fractions": [0.75, 0.25]},
    ],
)
def test_invalid_config_rejected_without_output(tmp_path, monkeypatch, update):
    config = fixture_config(tmp_path, monkeypatch)
    config.write_bytes(canonical(read_json(config) | update))
    with pytest.raises(ValueError):
        runner.prepare_recovery(config, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_inventory_tamper_detected(tmp_path, monkeypatch):
    config = fixture_config(tmp_path, monkeypatch)
    root = runner.prepare_recovery(config, tmp_path / "out")
    (root / "unexpected.txt").write_text("not in inventory", encoding="utf-8")
    with pytest.raises(ValueError, match="inventory"):
        runner.inspect_recovery(root)
