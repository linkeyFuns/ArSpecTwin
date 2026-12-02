"""Software fixture contracts; no physical generation/recovery validation runs."""

import numpy as np
import pytest
from test_m1_scenario_pipeline import fake_recover
from test_m1_scenario_pipeline import fixture as pipeline_fixture

from arspectwin.infer import m1_saved_mean_robustness as study
from arspectwin.learn.m1_frozen_predictor import canonical, pin, read_json
from arspectwin.simulate import m1_scenario_batch as batch
from arspectwin.simulate import m1_scenario_pipeline as pipeline


@pytest.fixture
def source(tmp_path, monkeypatch):
    base, backend, _ = pipeline_fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(pipeline, "recover_noise_packet", fake_recover)
    original = read_json(base)
    request = tmp_path / "batch.json"
    request.write_bytes(
        canonical(
            dict(
                schema_version="1.0.0",
                batch_id="software-source",
                base_pipeline_config=str(base),
                base_pipeline_config_sha256=pin(base)["sha256"],
                recipes=[
                    dict(
                        recipe_id="source-one",
                        source_state=original["source_state"],
                        velocity_sigmas_m_s=original["velocity_sigmas_m_s"],
                        random_seed=129,
                    )
                ],
                total_ceilings=dict(
                    backend_builds_upper_bound=1,
                    generation_cpu_propagations_upper_bound=2,
                    generation_fast_predictions_upper_bound=2,
                    scaled_mean_rows_upper_bound=2,
                    noise_draws_upper_bound=4,
                    optimizer_attempts_upper_bound=36,
                    optimization_forward_calls_upper_bound=14400,
                    endpoint_cpu_propagations_upper_bound=4,
                    full_cpu_propagations_upper_bound=6,
                ),
            )
        )
    )
    parent = batch.prepare_batch(request, tmp_path / "source")
    batch.run_batch(parent)
    config = tmp_path / "robustness.json"
    config.write_bytes(
        canonical(
            dict(
                schema_version="1.0.0",
                study_id="software-robustness",
                source_batch_directory=str(parent),
                source_batch_inputs_sha256=pin(parent / batch.INPUTS)["sha256"],
                source_batch_state_sha256=pin(parent / batch.STATE)["sha256"],
                replicates_per_point=2,
                random_seed=138,
                noise_mode="shot_read",
                max_nfev=120,
                max_forward_calls_per_attempt=400,
                maximum_optimizer_attempts=24,
                maximum_optimization_forward_calls=9600,
                maximum_endpoint_cpu_propagations=4,
            )
        )
    )
    return config, parent, backend


@pytest.mark.local_reports
def test_preview_preparation_metadata_only_budget_and_new_seeds(source, tmp_path, monkeypatch):
    config, parent, _ = source
    before = {str(p): pin(p)["sha256"] for p in parent.rglob("*") if p.is_file()}
    monkeypatch.setattr(np, "load", lambda *a, **k: pytest.fail("preparation decoded arrays"))
    plan = study.preview(config)
    assert len(plan["points"]) == 2 and len(plan["observations"]) == 4
    assert len(plan["slots"]) == 8
    assert plan["budget"]["optimizer_attempts_upper_bound"] == 24
    assert plan["budget"]["generation_cpu_propagations_upper_bound"] == 0
    assert len({tuple(o["seed_entropy"]) for o in plan["observations"]}) == 4
    assert all(o["seed_entropy"][1] == 138 for o in plan["observations"])
    root = study.prepare(config, tmp_path / "out")
    assert all(study.inspect(root)[k] == 0 for k in study.COUNTERS)
    assert before == {str(p): pin(p)["sha256"] for p in parent.rglob("*") if p.is_file()}


@pytest.mark.local_reports
def test_new_noise_only_uses_saved_mean_sigma_mask_and_truth_blind_request(
    source, tmp_path, monkeypatch
):
    config, parent, _ = source
    root = study.prepare(config, tmp_path / "out")
    before = {str(p): pin(p)["sha256"] for p in parent.rglob("*") if p.is_file()}
    original = study.inputs.load_observation_packet(parent / "runs/source-one/observations")
    means = []
    sampler = study.noise.sample_saved_expectation

    def capture(mean, *args):
        means.append(mean.copy())
        return sampler(mean, *args)

    monkeypatch.setattr(study.noise, "sample_saved_expectation", capture)
    monkeypatch.setattr(study.noise, "recover_noise_packet", fake_recover)
    monkeypatch.setattr(pipeline, "generate_pair", lambda *a: pytest.fail("generated source"))
    monkeypatch.setattr(pipeline, "run_pipeline", lambda *a: pytest.fail("replayed source"))
    study.run(root)
    state = study.inspect(root)
    assert state["status"] == "completed" and state["noise_draws"] == 4
    assert state["optimizer_attempts"] == 24 and state["endpoint_cpu_propagations"] == 4
    assert state["generation_cpu_propagations"] == state["generation_fast_predictions"] == 0
    request = read_json(root / "recovery-request.json")
    assert not {"points", "seeds", "source_state", "expected_counts", "truth"} & request.keys()
    packet = study.inputs.load_observation_packet(root / "observations")
    for point, source_i in enumerate((0, 3)):
        for new_i in range(point * 2, point * 2 + 2):
            assert np.array_equal(means[new_i], original.arrays["observed_counts"][source_i])
            for name in ("sigma_counts", "usable_mask"):
                assert np.array_equal(packet.arrays[name][new_i], original.arrays[name][source_i])
    assert before == {str(p): pin(p)["sha256"] for p in parent.rglob("*") if p.is_file()}
    with pytest.raises(ValueError, match="once"):
        study.run(root)


@pytest.mark.parametrize(
    "field,value",
    [
        ("maximum_optimizer_attempts", 23),
        ("maximum_optimization_forward_calls", 9599),
        ("maximum_endpoint_cpu_propagations", 3),
        ("random_seed", 129),
        ("max_nfev", 119),
        ("source_batch_state_sha256", "sha256:" + "0" * 64),
    ],
)
@pytest.mark.local_reports
def test_identity_and_budget_rejected_before_allocation(source, tmp_path, field, value):
    config, _, _ = source
    cfg = read_json(config)
    cfg[field] = value
    config.write_bytes(canonical(cfg))
    with pytest.raises(ValueError):
        study.prepare(config, tmp_path / "no-output")
    assert not (tmp_path / "no-output").exists()


@pytest.mark.local_reports
def test_source_drift_rejects_before_claim(source, tmp_path):
    config, _, _ = source
    root = study.prepare(config, tmp_path / "out")
    config.write_bytes(b"drift")
    with pytest.raises(ValueError):
        study.run(root)
    assert not (root / study.CLAIM).exists()


@pytest.mark.local_reports
def test_backend_failure_retained_no_retry_and_not_executed_denominators(
    source, tmp_path, monkeypatch
):
    config, _, _ = source
    root = study.prepare(config, tmp_path / "out")

    def fail(*args):
        raise RuntimeError("software backend failure")

    monkeypatch.setattr(pipeline, "build_runtime", fail)
    study.run(root)
    assert study.inspect(root)["status"] == "failed"
    saved = read_json(root / study.RESULT)
    assert len(saved["slots"]) == 8 and len(saved["observations"]) == 4
    assert all(s["status"] == "not_executed" for s in saved["slots"])
    assert all(p["status"] == "missing_cost_pair" for p in saved["paired_summary"]["pairs"])
    with pytest.raises(ValueError):
        study.run(root)


@pytest.mark.local_reports
def test_saturation_block_retained_without_replacement(source, tmp_path, monkeypatch):
    config, _, backend = source
    root = study.prepare(config, tmp_path / "out")

    def saturated(mean, model, mask, mode, entropy, trace):
        values = np.full(mean.shape, backend.model.full_well_counts)
        trace.update(noise_draws=1, observed_counts=values)
        return values, "saturation_blocked", "fixture saturation"

    monkeypatch.setattr(study.noise, "sample_saved_expectation", saturated)
    monkeypatch.setattr(study.noise, "recover_noise_packet", fake_recover)
    study.run(root)
    state = study.inspect(root)
    assert state["noise_draws"] == 4 and state["optimizer_attempts"] == 0
    assert state["status"] == "completed_with_retained_blocks_or_limits"
    saved = read_json(root / study.RESULT)
    assert len(saved["observations"]) == 4
    assert all(o["source_status"] == "saturation_blocked" for o in saved["observations"])


def test_descriptive_statistics_keep_failed_denominators_and_width_units():
    from arspectwin.infer import m1_saved_mean_robustness_report as report

    assert report.statistics([])["bias"] is None
    stats = report.statistics([1.0, 3.0])
    assert stats["bias"] == 2 and stats["sample_sd"] == pytest.approx(np.sqrt(2))
    point = dict(point_index=0, parameters_velocity_SI=[15000, 1e10, 9000, 30000, 0.04, 0.1])
    slots = []
    for mode in study.noise.MODES:
        for draw in range(2):
            slots.append(
                dict(
                    point_index=0,
                    draw_index=draw,
                    mode=mode,
                    status="forward_call_limited" if draw == 0 else "source_blocked",
                    parameters_SI=[
                        15030,
                        1e10,
                        9100 if mode == "constant_velocity" else 2.4e-11,
                        30000,
                        0.04,
                        0.1,
                    ]
                    if draw == 0
                    else None,
                    endpoint_CPU_selected=draw == 0,
                    endpoint_CPU_status="no_finite_estimate",
                )
            )
    pairs = [
        dict(
            job_key="point-000",
            wavelength_minus_velocity_chi_square=d,
            wavelength_status="forward_call_limited",
            velocity_status="source_blocked",
        )
        for d in (-2.0, None)
    ]
    saved = dict(
        study_id="software-statistics",
        status="completed_with_retained_blocks_or_limits",
        points=[point],
        slots=slots,
        observations=[dict(status=s) for s in ("ready", "source_blocked")],
        paired_summary=dict(pairs=pairs),
        counters={},
        budget={},
    )
    data = report.summarize_saved(saved)
    assert data["cost_signs"][0]["declared_pairs"] == 2
    assert data["cost_signs"][0]["finite_pairs"] == 1
    assert data["cost_signs"][0]["negative_pairs"] == 1
    assert data["cost_signs"][0]["both_interior_converged"] == 0
    assert data["groups"][0]["declared_branches"] == 2
    assert data["groups"][0]["temperature_error_K"]["finite_count"] == 1
    assert data["groups"][0]["temperature_error_K"]["sample_sd"] is None
    assert data["groups"][0]["velocity_error_m_s"] is None
    assert data["fits"][0]["fitted_width_unit"] == "m"
    assert data["fits"][2]["fitted_width_unit"] == "m/s"
    assert not data["confidence_interval_computed"] and not data["model_probability_computed"]


@pytest.mark.local_reports
def test_saved_only_report_does_not_decode_arrays_or_run_science(source, tmp_path, monkeypatch):
    from arspectwin.infer import m1_saved_mean_robustness_report as report

    config, _, _ = source
    root = study.prepare(config, tmp_path / "out")
    with pytest.raises(ValueError, match="terminal"):
        report.render(root, tmp_path / "not-report")
    assert not (tmp_path / "not-report").exists()
    monkeypatch.setattr(study.noise, "recover_noise_packet", fake_recover)
    study.run(root)
    before = {str(p): pin(p)["sha256"] for p in root.rglob("*") if p.is_file()}
    monkeypatch.setattr(np, "load", lambda *a, **k: pytest.fail("report decoded arrays"))
    monkeypatch.setattr(
        study.noise, "sample_saved_expectation", lambda *a: pytest.fail("report sampled")
    )
    monkeypatch.setattr(
        study.noise, "recover_noise_packet", lambda *a: pytest.fail("report fitted")
    )
    out = report.render(root, tmp_path / "report")
    manifest = report.inspect_report(out)
    assert manifest["array_decodes"] == manifest["scientific_evaluations"] == 0
    assert len(manifest["output_hashes"]) == 15
    assert "每点2次新抽样" in (out / "results.zh.md").read_text("utf-8")
    assert all((out / (name + ".png")).is_file() for name in report.FIGURES)
    assert before == {str(p): pin(p)["sha256"] for p in root.rglob("*") if p.is_file()}
    (out / "extra.txt").write_bytes(b"software drift")
    with pytest.raises(ValueError, match="inventory"):
        report.inspect_report(out)
