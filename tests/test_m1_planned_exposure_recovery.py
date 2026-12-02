"""Adapter contracts: arbitrary tiny detector counts are software fixtures only."""

import csv
from pathlib import Path

import numpy as np
import pytest
from test_m1_planned_exposure_jobs import fixture as job_fixture
from test_m1_width_law_recovery import domain

from arspectwin.infer import m1_planned_exposure_recovery as study
from arspectwin.learn.m1_frozen_predictor import canonical, pin, read_json
from arspectwin.simulate import m1_exposure_job_bundle as bundles
from arspectwin.simulate import m1_planned_exposure_job as jobs


def fixture(tmp_path, monkeypatch, blocked=False):
    _, recipe, marker, _, _ = job_fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(jobs, "render_planned_exposure_job", lambda *args: None)
    if blocked:
        original = jobs.sample_saved_expectation

        def sample(mean, model, mask, mode, entropy, trace):
            result = original(mean, model, mask, mode, entropy, trace)
            return (
                (result[0], "saturation_blocked", "software injected sample block")
                if entropy[-1] == 1
                else result
            )

        monkeypatch.setattr(jobs, "sample_saved_expectation", sample)
    bundle = bundles.prepare_exposure_job_bundle(recipe, tmp_path / "bundle")
    jobs.run_planned_exposure_job(bundle / "jobs/row-000")
    metadata = dict(
        source_bindings=[pin(marker)],
        task_directory=str(tmp_path / "old-task"),
        domains={mode: domain(mode).model_dump(mode="json") for mode in study.noise.MODES},
        fit_wavelength_bounds_m=[650e-9, 950e-9],
        source_grid_points=51,
        relative_l2_tolerance=1e-3,
        active_max_relative_tolerance=7e-3,
        source_wavelength_bounds_m=[650e-9, 950e-9],
        max_ilsf_truncated_mass_fraction=1e-3,
        display_pivot_wavelength_m=800e-9,
        parent_closure_directory=str(tmp_path / "closure"),
    )
    monkeypatch.setattr(study, "_load_context", lambda *args: metadata)
    cfg = tmp_path / "recovery.json"
    cfg.write_bytes(
        canonical(
            dict(
                schema_version="1.0.0",
                study_id="software-planned-recovery",
                bundle_directory=str(bundle),
                bundle_manifest_sha256=pin(bundle / bundles.MANIFEST)["sha256"],
                selected_plan_row_indices=[0],
                endpoint_CPU_draw_index=0,
                max_nfev=120,
                max_forward_calls_per_attempt=400,
            )
        )
    )
    return cfg, bundle, marker


def test_prepare_is_metadata_only_declares_all_rows_and_budgets(tmp_path, monkeypatch):
    cfg, bundle, _ = fixture(tmp_path, monkeypatch)
    before = [pin(p) for p in (bundle / "jobs/row-000").rglob("*") if p.is_file()]
    monkeypatch.setattr(np, "load", lambda *args, **kwargs: pytest.fail("prepare decoded arrays"))
    root = study.prepare_recovery(cfg, tmp_path / "study")
    spec = read_json(root / study.INPUTS)
    assert len(spec["catalog_rows"]) == 2 and spec["catalog_rows"][1]["status"] == "plan_blocked"
    assert len(spec["observations"]) == 3 and len(spec["slots"]) == 6
    assert sum(s["endpoint_CPU_selected"] for s in spec["slots"]) == 2
    assert spec["budget"]["optimizer_attempts_upper_bound"] == 18
    assert spec["budget"]["optimization_forward_calls_upper_bound"] == 7200
    assert spec["budget"]["noise_draws_upper_bound"] == 0
    assert study.inspect_recovery(root)["status"] == "prepared"
    assert before == [pin(Path(p["path"])) for p in before]
    with pytest.raises(FileExistsError):
        study.prepare_recovery(cfg, root)


def test_join_copies_six_fields_without_reweighting_or_resampling(tmp_path, monkeypatch):
    cfg, bundle, _ = fixture(tmp_path, monkeypatch)
    root = study.prepare_recovery(cfg, tmp_path / "study")
    spec = read_json(root / study.INPUTS)
    model = jobs.load_general_spectrometer_config(
        bundle / "jobs/row-000/instrument.snapshot.json"
    ).model
    monkeypatch.setattr(jobs, "sample_saved_expectation", lambda *args: pytest.fail("resampled"))
    joined = study.join_observations(root, spec, model)
    old = jobs.inputs.load_observation_packet(bundle / "jobs/row-000/outputs/observations")
    new = jobs.inputs.load_observation_packet(joined)
    assert set(new.arrays) == set(jobs.inputs.ARRAY_KEYS)
    for key in new.arrays:
        np.testing.assert_array_equal(new.arrays[key], old.arrays[key])
    request = study.recovery_request(root, spec)
    assert not {
        "truth",
        "source_state",
        "seeds",
        "expected_counts",
        "observations",
        "synthetic_score",
    } & set(request)
    assert request["initialization_policy"] == "support_fractions_only_no_truth_ML_saved_fit"


def test_failed_sample_stays_blocked_in_packet_and_both_fit_branches(tmp_path, monkeypatch):
    cfg, bundle, _ = fixture(tmp_path, monkeypatch, blocked=True)
    root = study.prepare_recovery(cfg, tmp_path / "study")
    spec = read_json(root / study.INPUTS)
    model = jobs.load_general_spectrometer_config(
        bundle / "jobs/row-000/instrument.snapshot.json"
    ).model
    packet = jobs.inputs.load_observation_packet(study.join_observations(root, spec, model))
    assert len(packet.manifest.records) == 3 and packet.manifest.records[1].status == "blocked"
    assert not packet.arrays["usable_mask"][1].any()
    slots = spec["slots"]
    assert len([s for s in slots if s["observation_index"] == 1]) == 2


@pytest.mark.parametrize(
    "update",
    [
        dict(selected_plan_row_indices=[0, 0]),
        dict(selected_plan_row_indices=[99]),
        dict(selected_plan_row_indices=[1]),
        dict(max_nfev=0),
        dict(endpoint_CPU_draw_index=9),
        dict(resume=True),
        dict(bundle_manifest_sha256="sha256:" + "0" * 64),
    ],
)
def test_invalid_selection_or_config_rejected_before_output(tmp_path, monkeypatch, update):
    cfg, _, _ = fixture(tmp_path, monkeypatch)
    cfg.write_bytes(canonical(read_json(cfg) | update))
    with pytest.raises(ValueError):
        study.prepare_recovery(cfg, tmp_path / "study")
    assert not (tmp_path / "study").exists()


def test_drift_fails_before_fit_and_retains_every_branch_start(tmp_path, monkeypatch):
    cfg, _, marker = fixture(tmp_path, monkeypatch)
    root = study.prepare_recovery(cfg, tmp_path / "study")
    marker.write_text("software source changed", encoding="utf-8")
    monkeypatch.setattr(study, "execute_recovery", lambda *args: pytest.fail("stale source fit"))
    study.run_recovery(root)
    state = study.inspect_recovery(root)
    result = read_json(root / study.RESULT)
    assert state["status"] == "failed" and state["optimizer_attempts"] == 0
    assert len(result["slots"]) == 6 and all(s["status"] == "study_failed" for s in result["slots"])
    assert all(a["status"] == "study_failed" for s in result["slots"] for a in s["attempts"])
    with pytest.raises(ValueError, match="once"):
        study.run_recovery(root)


def test_interruption_is_terminal_and_inspectable(tmp_path, monkeypatch):
    cfg, _, _ = fixture(tmp_path, monkeypatch)
    root = study.prepare_recovery(cfg, tmp_path / "study")

    def interrupt(*args):
        raise KeyboardInterrupt("software interruption probe")

    monkeypatch.setattr(study, "execute_recovery", interrupt)
    study.run_recovery(root)
    assert study.inspect_recovery(root)["status"] == "failed"
    assert read_json(root / study.RESULT)["slots"][0]["error"]["type"] == "KeyboardInterrupt"


def test_selected_pending_job_is_not_implicitly_executed(tmp_path, monkeypatch):
    cfg, bundle, _ = fixture(tmp_path, monkeypatch)
    # Software fixture resets only its own tiny job; no production data are touched.
    state = read_json(bundle / "jobs/row-000/job.state.json")
    monkeypatch.setattr(
        jobs, "inspect_planned_exposure_job", lambda _: state | dict(status="queued")
    )
    monkeypatch.setattr(
        jobs, "run_planned_exposure_job", lambda *args: pytest.fail("auto execution")
    )
    with pytest.raises(ValueError, match="terminal"):
        study.prepare_recovery(cfg, tmp_path / "study")


def test_summary_keeps_ideal_and_noise_separate_and_counts_limits():
    observations = [
        dict(observation_index=0, job_key="row-000", draw_index=0, noise_mode="off"),
        dict(observation_index=1, job_key="row-000", draw_index=1, noise_mode="shot_read"),
    ]
    slots = [
        dict(
            observation_index=i,
            mode=m,
            status="converged" if i == 0 else "boundary_limited",
            chi_square=float(i + j),
            parameters_SI=[16000, 1e10, 8000 if m == "constant_velocity" else 2e-11, 30000, 0, 0],
            synthetic_score=None,
            endpoint_CPU_status="not_independently_checked",
        )
        for i in range(2)
        for j, m in enumerate(study.noise.MODES)
    ]
    result = study.summarize(observations, slots)
    assert len(result["pairs"]) == 2
    assert result["groups"][0]["noise_mode"] == "off"
    assert result["groups"][1]["noise_mode"] == "shot_read"
    assert result["groups"][1]["constant_velocity"]["interior_converged"] == 0
    assert result["chi_square_difference_is_model_probability"] is False


def test_velocity_estimate_and_common_width_error_have_separate_csv_units(tmp_path):
    dom = domain("constant_velocity")
    slot = dict(
        observation_index=0,
        job_key="software-unit-fixture",
        draw_index=0,
        noise_mode="off",
        mode="constant_velocity",
        status="software_stub_not_physical_validation",
        parameter_names=dom.parameter_names,
        parameter_units_SI=dom.parameter_units_SI,
        parameters_SI=[16000, 1e10, 8000, 30000, 0, 0],
        synthetic_score=dict(
            common_absolute_errors_SI=[0, 0, 1e-12, 0, 0, 0],
            common_units_SI=["K", "m^-2", "m", "W m^-2 sr^-1 m^-1", "1", "1"],
        ),
        attempts=[dict(attempt_index=0, status="software_stub")],
    )
    study.export_tables(tmp_path, [slot], dict(pairs=[dict(status="software_stub")]))
    with (tmp_path / "parameters-SI.csv").open(encoding="utf-8", newline="") as handle:
        width = list(csv.DictReader(handle))[2]
    assert width["unit_SI"] == "m s^-1"
    assert width["synthetic_common_error_unit_SI"] == "m"
    assert width["synthetic_common_error_coordinate"] == "sigma_at_display_pivot"


def test_successful_software_stub_saves_and_renders_without_changing_source(tmp_path, monkeypatch):
    cfg, bundle, _ = fixture(tmp_path, monkeypatch)
    root = study.prepare_recovery(cfg, tmp_path / "study")
    old_files = [pin(p) for p in (bundle / "jobs/row-000").rglob("*") if p.is_file()]

    def stub_execute(root, spec, slots, state):
        # Check lifecycle/rendering only, not a physical fit or convergence test.
        model = jobs.load_general_spectrometer_config(
            bundle / "jobs/row-000/instrument.snapshot.json"
        ).model
        packet = jobs.inputs.load_observation_packet(study.join_observations(root, spec, model))
        arrays = dict(packet.arrays)
        arrays["fitted_counts"] = np.stack(
            [packet.arrays["observed_counts"][s["observation_index"]] for s in slots]
        )
        arrays["weighted_residuals"] = np.zeros_like(arrays["fitted_counts"])
        for slot in slots:
            slot.update(
                status="converged",
                parameters_SI=domain(slot["mode"]).lower_parameters_SI,
                chi_square=0.0,
                endpoint_CPU_status="software_stub_not_independently_checked",
            )
            for attempt in slot["attempts"]:
                attempt["status"] = "software_stub"
        summary = study.summarize(spec["observations"], slots)
        study.save_result(root, spec, slots, state, arrays, summary)
        study.export_tables(root, slots, summary)

    monkeypatch.setattr(study, "execute_recovery", stub_execute)
    study.run_recovery(root)
    assert study.inspect_recovery(root)["status"] == "completed"
    receipt = read_json(root / "render-receipt.json")
    assert receipt["scientific_evaluations"] == 0
    assert receipt["source_bindings"] == [pin(Path(p["path"])) for p in receipt["source_bindings"]]
    assert all(Path(p["path"]).is_file() for p in receipt["outputs"])
    assert old_files == [pin(Path(p["path"])) for p in old_files]
    assert (root / "planned-recovery.zh.md").is_file()
    assert (root / "planned-recovery.en.md").is_file()
