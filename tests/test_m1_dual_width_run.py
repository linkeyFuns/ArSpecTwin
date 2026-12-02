"""Run-once metadata admission uses real sealed miniature parents, not scientific replay."""

import importlib
import importlib.util
from pathlib import Path

import numpy as np
import pytest
import yaml

from arspectwin.infer import m1_saved_mean_robustness as seals
from arspectwin.learn.m1_frozen_predictor import pin
from arspectwin.platform.m1_native_jobs import atomic_json
from arspectwin.simulate import m1_pixel_sampling_scan as sampling


def module():
    name = "arspectwin.infer.m1_dual_width_run"
    assert importlib.util.find_spec(name) is not None, "Dual-width runner not implemented"
    return importlib.import_module(name)


def miniature_config(tmp_path):
    parent, task = tmp_path / "parent", tmp_path / "task"
    parent.mkdir()
    task.mkdir()
    instrument = Path(
        "configs/instruments/generic_silicon_oes_ilsf_0p10nm_4096px_v0.1.0.yaml"
    ).resolve()
    atomic_json(
        task / "task.inputs.manifest.json", dict(request=dict(instrument_config=str(instrument)))
    )
    spec = dict(
        directory=str(parent.resolve()),
        context=dict(task_directory=str(task.resolve())),
        scope="line_only_fixed_optical_width_density_grid_phase",
        config=dict(ilsf_fwhm_nm=0.1),
        points=[
            dict(point_index=2, parameters_velocity_SI=[16500, 1.1e10, 9000, 30000, 0.04, 0.1])
        ],
        source_bindings=[pin(instrument), pin(task / "task.inputs.manifest.json")],
        budget={k + "_upper_bound": 0 for k in sampling.COUNTERS},
    )
    atomic_json(parent / sampling.INPUTS, seals.seal(spec))
    rows = [
        dict(
            condition_index=0,
            point_index=2,
            pixel_count=4096,
            phase_fraction=0.0,
            geometry_index=0,
            exposure_s=0.4,
            ilsf_fwhm_nm=0.1,
            saturated_line_only=False,
            CPU_status="reused_stage146_within_tolerance",
        )
    ]
    atomic_json(parent / sampling.RESULT, seals.seal(dict(status="completed", rows=rows)))
    np.savez(parent / sampling.ARRAYS, miniature=np.array([1.0]))
    sampling.checkpoint(
        parent,
        dict(
            directory=str(parent.resolve()),
            status="completed",
            error=None,
            inputs_sha256=pin(parent / sampling.INPUTS)["sha256"],
            budget={k + "_upper_bound": 0 for k in sampling.COUNTERS},
            **dict.fromkeys(sampling.COUNTERS, 0),
        ),
    )
    config = dict(
        schema_version="1.0.0",
        study_id="miniature-width-recovery",
        parent_directory=str(parent.resolve()),
        parent_inputs_sha256=pin(parent / sampling.INPUTS)["sha256"],
        parent_state_sha256=pin(parent / sampling.STATE)["sha256"],
        pixel_counts=[4096],
        phase_fractions=[0.0],
        known_ilsf_fwhm_nm=0.1,
        known_response_tilt_fraction=0.04,
        settings={},
    )
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    return path


def test_preparation_creates_two_arms_for_each_generator_without_decoding(tmp_path, monkeypatch):
    runner = module()
    config = miniature_config(tmp_path)
    monkeypatch.setattr(
        np, "load", lambda *a, **k: pytest.fail("metadata preparation decoded arrays")
    )
    spec = runner.preview(config)
    assert len(spec["observations"]) == 2
    assert len(spec["slots"]) == 4
    assert {o["generator"] for o in spec["observations"]} == {"analytic_mean", "CPU_reference_mean"}
    assert spec["budget"]["optimizer_attempts_upper_bound"] == 12
    assert spec["budget"]["basis_calls_upper_bound"] == 3600


def test_saved_input_tampering_is_rejected_before_fit(tmp_path):
    runner = module()
    config = miniature_config(tmp_path)
    value = yaml.safe_load(config.read_bytes())
    value["parent_inputs_sha256"] = "sha256:" + "0" * 64
    config.write_text(yaml.safe_dump(value), encoding="utf-8")
    with pytest.raises(ValueError, match="identity"):
        runner.preview(config)


def test_sealed_inventory_refuses_extra_files_and_overwrite(tmp_path):
    runner = module()
    config = miniature_config(tmp_path)
    root = tmp_path / "run"
    runner.prepare(config, root)
    assert runner.inspect(root)["status"] == "prepared"
    with pytest.raises(FileExistsError):
        runner.prepare(config, root)
    (root / "unexpected.txt").write_text("not registered", encoding="utf-8")
    with pytest.raises(ValueError, match="inventory"):
        runner.inspect(root)


def test_competing_claim_cannot_be_overwritten_after_prepared_check(tmp_path, monkeypatch):
    runner = module()
    config = miniature_config(tmp_path)
    root = tmp_path / "run"
    runner.prepare(config, root)
    state_before = (root / runner.STATE).read_bytes()
    original = runner.seals.check_sources

    def another_runner_claims_during_read_only_source_checks(records):
        original(records)
        (root / "runner.claim.json").write_text("other runner owns claim", encoding="utf-8")

    monkeypatch.setattr(
        runner.seals, "check_sources", another_runner_claims_during_read_only_source_checks
    )
    with pytest.raises(FileExistsError):
        runner.run(root)
    assert (root / "runner.claim.json").read_text(encoding="utf-8") == "other runner owns claim"
    assert (root / runner.STATE).read_bytes() == state_before
    assert not (root / runner.RESULT).exists()


@pytest.mark.parametrize(
    "status,claimed", [("completed", False), ("failed", False), ("prepared", True)]
)
def test_runner_refuses_replay_before_opening_inputs(tmp_path, monkeypatch, status, claimed):
    runner = module()
    monkeypatch.setattr(runner, "inspect", lambda directory: {"status": status})
    if claimed:
        (tmp_path / "runner.claim.json").touch()
    with pytest.raises(ValueError, match="once"):
        runner.run(tmp_path)


def test_render_saved_partial_results_retains_failed_fit(tmp_path):
    assert importlib.util.find_spec("arspectwin.infer.m1_dual_width_report") is not None
    report = importlib.import_module("arspectwin.infer.m1_dual_width_report")
    assert hasattr(report, "write_report"), "Saved fit report renderer not implemented"
    fits = [
        dict(
            observation_index=0,
            mode="known_ilsf",
            status="interior_consistent",
            velocity_error_m_s=0.1,
            ilsf_error_nm=0,
            parameters_SI=[9000.1, 1e-10],
            point_index=2,
            pixel_count=4096,
            phase_fraction=0,
            generator="analytic_mean",
            chi_square=1e-6,
            attempts=[],
            line_radiances_W_m2_sr=[0.001],
        ),
        dict(
            observation_index=0,
            mode="joint_widths",
            status="no_converged_start",
            velocity_error_m_s=None,
            ilsf_error_nm=None,
            parameters_SI=None,
            point_index=2,
            pixel_count=4096,
            phase_fraction=0,
            generator="analytic_mean",
            chi_square=None,
            attempts=[],
            line_radiances_W_m2_sr=None,
        ),
    ]
    arrays = {
        "observation_000_pixel_centers_m": np.linspace(700e-9, 701e-9, 8),
        "observation_000_counts": np.ones(8),
        "observation_000_sigma": np.ones(8),
        "fit_000_prediction": np.ones(8),
        "fit_000_residual": np.zeros(8),
        "fit_001_prediction": np.full(8, np.nan),
        "fit_001_residual": np.full(8, np.nan),
    }
    report.write_report(
        tmp_path,
        dict(observations=[dict(observation_index=0, generator="analytic_mean")]),
        dict(fits=fits, counters={}, duration_s=1.0),
        arrays,
    )
    assert "no_converged_start" in (tmp_path / "fit-summary.csv").read_text(encoding="utf-8")
    assert (tmp_path / "results.zh.md").exists()
    assert (tmp_path / "results.en.md").exists()
    assert len(list(tmp_path.glob("*.png"))) == 3
