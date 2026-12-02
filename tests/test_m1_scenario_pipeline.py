"""Pipeline coordination contracts; tiny count arrays are software fixtures only."""

from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest
from test_m1_velocity_closure_run import config as closure_fixture

from arspectwin.instrument import build_generic_silicon_oes_model
from arspectwin.learn.m1_frozen_predictor import canonical, pin, read_json
from arspectwin.simulate import m1_scenario_pipeline as pipeline


def fixture(tmp_path, monkeypatch):
    original = closure_fixture(tmp_path, monkeypatch)
    closure_cfg = read_json(original)
    parent = tmp_path / "parent"
    parent.mkdir()
    manifest = parent / "width-law-recovery.manifest.json"
    manifest.write_text("software-only parent identity", encoding="utf-8")
    context = pipeline.closure.parent_metadata(parent)
    context.update(
        source_wavelength_bounds_m=[600e-9, 1000e-9],
        max_ilsf_truncated_mass_fraction=1e-3,
        source_grid_points=51,
    )
    monkeypatch.setattr(pipeline, "load_context", lambda *args: context)
    policy = dict(
        minimum_peak_net_expected_counts=100,
        maximum_full_well_fraction=0.8,
        noise_margin_standard_deviations=3,
        minimum_exposure_s=0.001,
        maximum_exposure_s=1,
        candidate_exposures_s=[0.1, 0.4],
    )
    cfg = tmp_path / "pipeline.json"
    cfg.write_bytes(
        canonical(
            dict(
                schema_version="1.0.0",
                pipeline_id="software-pipeline",
                parent_recovery_directory=str(parent),
                parent_manifest_sha256=pin(manifest)["sha256"],
                source_state=closure_cfg["source_state"],
                velocity_sigmas_m_s=[8500, 10500],
                reference_exposure_s=0.1,
                display_pivot_wavelength_m=800e-9,
                policies=[
                    dict(policy_id="execute", policy=policy),
                    dict(
                        policy_id="control",
                        policy=policy | {"minimum_peak_net_expected_counts": 60000},
                    ),
                ],
                execution_policy_id="execute",
                noisy_replicates=2,
                noise_mode="shot_read",
                random_seed=129,
                max_nfev=120,
                max_forward_calls_per_attempt=400,
                maximum_cpu_propagations=6,
                maximum_optimizer_attempts=36,
                maximum_optimization_forward_calls=14400,
            )
        )
    )
    model = replace(
        build_generic_silicon_oes_model(
            pixel_count=32,
            exposure_s=0.1,
            conversion_counts_m2_sr_per_joule=1.0,
            ilsf_fwhm_m=0.1e-9,
            dark_rate_counts_s=0.1,
            read_noise_std_counts=3.0,
            full_well_counts=65535.0,
        ),
        full_well_counts=65535,
        exposure_s=0.1,
        nonlinearity_curvature=0,
    )
    backend = SimpleNamespace(model=model, line_centers_m=np.array([800e-9]))
    monkeypatch.setattr(
        pipeline, "build_runtime", lambda *args: (backend, np.linspace(600e-9, 1000e-9, 51))
    )
    monkeypatch.setattr(pipeline, "render_pipeline", lambda *args: None)

    def generate(backend, grid, parameters, exposure, bounds, truncation, l2, active, trace):
        trace.update(cpu_propagations=1, fast_predictions=1)
        x = backend.model.pixel_centers_m
        mask = (x >= bounds[0]) & (x < bounds[1])
        mean = np.full(x.size, 300.0)
        return dict(
            status="generated",
            cpu_counts=mean,
            fast_counts=mean,
            sigma_counts=np.sqrt(mean),
            usable_mask=mask,
            CPU_relative_l2=0.0,
            CPU_active_max_relative=0.0,
        )

    monkeypatch.setattr(pipeline, "generate_pair", generate)
    return cfg, backend, tmp_path / "software-metadata.txt"


def fake_recover(request, backend, grid, slots, state, truncation, callback):
    assert not {"source_state", "generation_rows", "truth", "seeds", "expected_counts"} & set(
        request
    )
    packet = pipeline.inputs.load_observation_packet(request["observation_directory"])
    arrays = dict(packet.arrays)
    for name in ("fitted_counts", "weighted_residuals", "endpoint_CPU_total_counts"):
        arrays[name] = np.full((len(slots), backend.model.pixel_centers_m.size), np.nan)
    for i, slot in enumerate(slots):
        obs = slot["observation_index"]
        ready = packet.manifest.records[obs].status == "ready"
        slot.update(
            status="converged" if ready else "source_blocked",
            endpoint_CPU_status="within_tolerance"
            if ready and slot["endpoint_CPU_selected"]
            else "not_independently_checked",
            parameters_SI=(
                [
                    16500,
                    1.1e10,
                    9000 if slot["mode"] == "constant_velocity" else 2.4e-11,
                    30000,
                    0.04,
                    0.1,
                ]
                if ready
                else None
            ),
            chi_square=1.0 if ready else None,
        )
        for attempt in slot["attempts"]:
            attempt["status"] = slot["status"]
        if ready:
            arrays["fitted_counts"][i] = arrays["observed_counts"][obs]
            arrays["weighted_residuals"][i, arrays["usable_mask"][obs]] = 0
            state["optimizer_attempts"] += len(slot["attempts"])
            state["optimization_forward_calls"] += 3
            state["endpoint_cpu_propagations"] += int(slot["endpoint_CPU_selected"])
        callback(arrays)
    return arrays


def test_prepare_is_array_free_preserves_baseline_and_records_full_budgets(tmp_path, monkeypatch):
    cfg, _, marker = fixture(tmp_path, monkeypatch)
    before = pin(marker)
    monkeypatch.setattr(np, "load", lambda *a, **kw: pytest.fail("prepare loaded arrays"))
    root = pipeline.prepare_pipeline(cfg, tmp_path / "out")
    spec = read_json(root / pipeline.INPUTS)
    assert len(spec["generation_rows"]) == 2 and len(spec["plans"]) == 4
    assert len(spec["observations"]) == 6 and len(spec["slots"]) == 12
    assert spec["budget"]["optimizer_attempts_upper_bound"] == 36
    assert spec["budget"]["optimization_forward_calls_upper_bound"] == 14400
    assert spec["budget"]["generation_cpu_propagations_upper_bound"] == 2
    assert spec["budget"]["endpoint_cpu_propagations_upper_bound"] == 4
    assert pipeline.inspect_pipeline(root)["status"] == "prepared"
    assert pin(marker) == before
    with pytest.raises(FileExistsError):
        pipeline.prepare_pipeline(cfg, root)


@pytest.mark.parametrize(
    "update",
    [
        dict(velocity_sigmas_m_s=[10500, 8500]),
        dict(velocity_sigmas_m_s=[13000]),
        dict(execution_policy_id="absent"),
        dict(noisy_replicates=9),
        dict(resume=True),
        dict(maximum_cpu_propagations=5),
        dict(maximum_optimizer_attempts=35),
        dict(maximum_optimization_forward_calls=14399),
        dict(reference_exposure_s=0),
        dict(parent_manifest_sha256="sha256:" + "0" * 64),
    ],
)
def test_invalid_config_or_insufficient_budget_does_not_create_output(
    tmp_path, monkeypatch, update
):
    cfg, _, _ = fixture(tmp_path, monkeypatch)
    cfg.write_bytes(canonical(read_json(cfg) | update))
    with pytest.raises(ValueError):
        pipeline.prepare_pipeline(cfg, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_actual_coordinator_copies_native_packet_and_fits_only_execution_policy(
    tmp_path, monkeypatch
):
    cfg, backend, _ = fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(pipeline, "recover_noise_packet", fake_recover)
    root = pipeline.prepare_pipeline(cfg, tmp_path / "out")
    pipeline.run_pipeline(root)
    state = pipeline.inspect_pipeline(root)
    result = read_json(root / pipeline.RESULT)
    assert state["status"] == "completed"
    assert state["generation_cpu_propagations"] == 2 and state["noise_draws"] == 4
    assert state["optimizer_attempts"] == 36 and state["endpoint_cpu_propagations"] == 4
    assert all(
        r["status"] == "infeasible_interval" for r in result["plans"] if r["policy_id"] == "control"
    )
    assert len(result["observations"]) == 6 and len(result["slots"]) == 12
    packet = pipeline.inputs.load_observation_packet(root / "observations")
    np.testing.assert_array_equal(packet.arrays["pixel_edges_m"], backend.model.pixel_edges_m)
    with np.load(root / pipeline.ARRAYS, allow_pickle=False) as saved:
        for name in pipeline.inputs.ARRAY_KEYS:
            np.testing.assert_array_equal(saved[name], packet.arrays[name])
    request = read_json(root / "recovery-request.json")
    assert request["generation_metadata_read_by_fitter"] is False
    assert not {"truth", "source_state", "seeds"} & set(request)
    assert all(s["synthetic_score"] is not None for s in result["slots"])
    with pytest.raises(ValueError, match="once"):
        pipeline.run_pipeline(root)


def test_all_blocked_plans_keep_observation_and_branch_slots_without_sampling(
    tmp_path, monkeypatch
):
    cfg, _, _ = fixture(tmp_path, monkeypatch)
    payload = read_json(cfg)
    payload["policies"][0]["policy"]["minimum_peak_net_expected_counts"] = 60000
    cfg.write_bytes(canonical(payload))
    monkeypatch.setattr(
        pipeline, "sample_saved_expectation", lambda *a: pytest.fail("blocked plan sampled")
    )
    monkeypatch.setattr(pipeline, "recover_noise_packet", fake_recover)
    root = pipeline.prepare_pipeline(cfg, tmp_path / "out")
    pipeline.run_pipeline(root)
    state = pipeline.inspect_pipeline(root)
    result = read_json(root / pipeline.RESULT)
    assert state["status"] == "completed_with_retained_blocks_or_limits"
    assert state["noise_draws"] == state["optimizer_attempts"] == 0
    assert all(
        r["exposure_s"] is None and r["status"] == "source_blocked" for r in result["observations"]
    )
    assert all(s["status"] == "source_blocked" for s in result["slots"])
    packet = pipeline.inputs.load_observation_packet(root / "observations")
    assert (
        np.isnan(packet.arrays["observed_counts"]).all() and not packet.arrays["usable_mask"].any()
    )


def test_failed_noisy_sample_is_retained_and_not_replaced(tmp_path, monkeypatch):
    cfg, _, _ = fixture(tmp_path, monkeypatch)
    original = pipeline.sample_saved_expectation

    def sampled(mean, model, mask, mode, entropy, trace):
        if mode != "off" and entropy[-1] == 1:
            trace["noise_draws"] = trace.get("noise_draws", 0) + 1
            raise ValueError("software sample failure")
        return original(mean, model, mask, mode, entropy, trace)

    monkeypatch.setattr(pipeline, "sample_saved_expectation", sampled)
    monkeypatch.setattr(pipeline, "recover_noise_packet", fake_recover)
    root = pipeline.prepare_pipeline(cfg, tmp_path / "out")
    pipeline.run_pipeline(root)
    result = read_json(root / pipeline.RESULT)
    failed = [r for r in result["observations"] if r["draw_index"] == 1]
    assert len(failed) == 2 and all(r["status"] == "source_blocked" and r["error"] for r in failed)
    assert len(result["observations"]) == 6 and len(result["slots"]) == 12
    assert pipeline.inspect_pipeline(root)["noise_draws"] == 4


def test_source_drift_fails_before_runtime_and_retains_all_declared_slots(tmp_path, monkeypatch):
    cfg, _, marker = fixture(tmp_path, monkeypatch)
    root = pipeline.prepare_pipeline(cfg, tmp_path / "out")
    marker.write_text("changed fixture", encoding="utf-8")
    monkeypatch.setattr(pipeline, "build_runtime", lambda *a: pytest.fail("stale source execution"))
    pipeline.run_pipeline(root)
    result = read_json(root / pipeline.RESULT)
    assert pipeline.inspect_pipeline(root)["status"] == "failed"
    assert all(s["status"] == "study_failed" for s in result["slots"])
    assert all(a["status"] == "study_failed" for s in result["slots"] for a in s["attempts"])


def test_interruption_is_terminal_and_run_once(tmp_path, monkeypatch):
    cfg, _, _ = fixture(tmp_path, monkeypatch)
    root = pipeline.prepare_pipeline(cfg, tmp_path / "out")

    def interrupt(*args):
        raise KeyboardInterrupt("software interruption probe")

    monkeypatch.setattr(pipeline, "build_runtime", interrupt)
    with pytest.raises(KeyboardInterrupt):
        pipeline.run_pipeline(root)
    assert pipeline.inspect_pipeline(root)["status"] == "failed"
    with pytest.raises(ValueError, match="once"):
        pipeline.run_pipeline(root)


def test_output_identity_and_hash_drift_are_rejected(tmp_path, monkeypatch):
    cfg, _, _ = fixture(tmp_path, monkeypatch)
    with pytest.raises(ValueError):
        pipeline.prepare_pipeline(cfg, tmp_path / "parent/child")
    root = pipeline.prepare_pipeline(cfg, tmp_path / "out")
    (root / pipeline.INPUTS).write_text("altered", encoding="utf-8")
    with pytest.raises(ValueError, match="hash|inventory"):
        pipeline.inspect_pipeline(root)


def test_configuration_cannot_be_rebound_after_context_loading(tmp_path, monkeypatch):
    cfg, _, _ = fixture(tmp_path, monkeypatch)
    original = pipeline.load_context

    def changed(parent):
        value = original(parent)
        cfg.write_bytes(cfg.read_bytes() + b"\n ")
        return value

    monkeypatch.setattr(pipeline, "load_context", changed)
    with pytest.raises(ValueError, match="hash"):
        pipeline.prepare_pipeline(cfg, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_mid_draw_interruption_preserves_already_realized_rows(tmp_path, monkeypatch):
    cfg, _, _ = fixture(tmp_path, monkeypatch)
    original = pipeline.sample_saved_expectation

    def interrupted(mean, model, mask, mode, entropy, trace):
        if entropy[-1] == 1:
            raise KeyboardInterrupt("interrupt after saved ideal row")
        return original(mean, model, mask, mode, entropy, trace)

    monkeypatch.setattr(pipeline, "sample_saved_expectation", interrupted)
    root = pipeline.prepare_pipeline(cfg, tmp_path / "out")
    with pytest.raises(KeyboardInterrupt):
        pipeline.run_pipeline(root)
    assert pipeline.inspect_pipeline(root)["status"] == "failed"
    with np.load(root / pipeline.ARRAYS, allow_pickle=False) as saved:
        assert np.isfinite(saved["observed_counts"][0]).all()
        assert np.isnan(saved["observed_counts"][1:]).all()
    assert read_json(root / pipeline.RESULT)["observations"][0]["status"] == "ready"


def test_generation_admission_failure_blocks_plans_draws_and_branches(tmp_path, monkeypatch):
    cfg, _, _ = fixture(tmp_path, monkeypatch)
    original = pipeline.generate_pair

    def invalid(*args):
        result = original(*args)
        return result | dict(status="CPU_outside_tolerance")

    monkeypatch.setattr(pipeline, "generate_pair", invalid)
    monkeypatch.setattr(pipeline, "recover_noise_packet", fake_recover)
    monkeypatch.setattr(
        pipeline,
        "sample_saved_expectation",
        lambda *a: pytest.fail("unadmitted generation sampled"),
    )
    root = pipeline.prepare_pipeline(cfg, tmp_path / "out")
    pipeline.run_pipeline(root)
    result = read_json(root / pipeline.RESULT)
    assert all(p["status"] == "source_blocked" for p in result["plans"])
    assert all(s["status"] == "source_blocked" for s in result["slots"])
    assert pipeline.inspect_pipeline(root)["noise_draws"] == 0


def test_saved_only_bilingual_report_has_local_links_and_no_execution_script(tmp_path, monkeypatch):
    import re

    import arspectwin.instrument as instrument
    from arspectwin.simulate.m1_scenario_pipeline_report import render_pipeline

    cfg, backend, _ = fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(pipeline, "recover_noise_packet", fake_recover)
    monkeypatch.setattr(pipeline, "render_pipeline", render_pipeline)
    task_dir = tmp_path / "old-task"
    task_dir.mkdir()
    (task_dir / pipeline.task.SPEC).write_bytes(
        canonical(dict(request=dict(instrument_config="software-fixture")))
    )
    monkeypatch.setattr(
        instrument,
        "load_general_spectrometer_config",
        lambda *a: SimpleNamespace(model=backend.model),
    )
    root = pipeline.prepare_pipeline(cfg, tmp_path / "out")
    pipeline.run_pipeline(root)
    assert pipeline.inspect_pipeline(root)["status"] == "completed"
    for language in ("zh", "en"):
        page = root / f"review/index.{language}.html"
        content = page.read_text(encoding="utf-8")
        assert "<script" not in content and "<form" not in content
        for href in re.findall(r'(?:href|src)="([^\"]+)"', content):
            if not href.startswith("#"):
                assert (page.parent / href).exists()
    receipt = read_json(root / "review/render-receipt.json")
    assert receipt["scientific_evaluations"] == 0 and receipt["native_steps_use_original_edges"]
    with pytest.raises(FileExistsError):
        render_pipeline(root)
