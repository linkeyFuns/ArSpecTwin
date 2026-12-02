"""Planned saved-mean jobs; all arbitrary arrays are software fixtures, not physical data."""

from dataclasses import asdict
from pathlib import Path

import numpy as np
import pytest
import yaml
from test_exposure_plan import policy

from arspectwin.instrument.config import load_general_spectrometer_config
from arspectwin.instrument.exposure_plan import plan_exposure_from_expected_counts
from arspectwin.learn.m1_frozen_predictor import canonical, pin, read_json
from arspectwin.simulate import m1_exposure_job_bundle as bundle
from arspectwin.simulate import m1_planned_exposure_job as jobs


def fixture(tmp_path, monkeypatch):
    source = tmp_path / "software-source"
    source.mkdir()
    marker = source / "software-fixture.txt"
    marker.write_text("arbitrary analytic counts, not physical data", encoding="utf-8")
    raw = yaml.safe_load(
        Path("configs/instruments/generic_silicon_oes_ilsf_0p10nm_4096px_v0.1.0.yaml").read_text(
            "utf-8"
        )
    )
    raw.update(pixel_count=16, wavelength_min_nm=650, wavelength_max_nm=950)
    instrument = source / "instrument.json"
    instrument.write_bytes(canonical(raw))
    model = load_general_spectrometer_config(instrument).model
    mean = np.full(16, 11000.01)
    mask = np.ones(16, dtype=bool)
    rows = []
    policies = []
    for target, name in ((40000, "nominal"), (60000, "conflict")):
        current = policy(minimum_peak_net_expected_counts=target)
        plan = plan_exposure_from_expected_counts(
            mean,
            reference_exposure_s=0.1,
            model=model,
            signal_target_mask=mask,
            policy=current,
        )
        rows.append(
            dict(
                policy_id=name,
                mean_index=0,
                point_index=0,
                source_observation_index=0,
                reference_exposure_s=0.1,
                source_status="scaled",
                status=plan.status,
                plan=asdict(plan),
                error=None,
            )
        )
        policies.append(dict(policy_id=name, policy=current.model_dump(mode="json")))
    parent = tmp_path / "software-plan"
    parent.mkdir()
    manifest = parent / "exposure-plan.manifest.json"
    manifest.write_bytes(
        canonical(
            dict(
                schema_version="1.0.0",
                status="completed_with_retained_constraints_or_failures",
                source_integrity_error=None,
                source_bindings=[pin(marker), pin(instrument)],
                rows=rows,
                config=dict(policies=policies),
                outputs=[],
                input_kind="saved_stationary_linear_pre_ADC_means_including_dark",
            )
        )
    )
    context = dict(
        model=model,
        instrument_config=instrument,
        expected_linear_counts=mean[np.newaxis, :],
        signal_target_mask=mask,
        source_rows=[
            dict(
                mean_index=0,
                point_index=0,
                source_observation_index=0,
                exposure_s=0.1,
                status="scaled",
                error=None,
            )
        ],
    )
    monkeypatch.setattr(jobs, "_source_context", lambda *args: context)
    request = tmp_path / "request.yaml"
    request.write_bytes(
        canonical(
            dict(
                schema_version="1.0.0",
                job_id="software-planned-job",
                backend="saved_linear_cpu_mean_detector",
                plan_directory=str(parent),
                plan_manifest_sha256=pin(manifest)["sha256"],
                source_exposure_directory=str(source),
                plan_row_index=0,
                exposure_s=0.4,
                random_seed=20261007,
                noisy_replicates=2,
                noise_mode="shot_read",
                plot_wavelength_bounds_m=[650e-9, 950e-9],
                focus_wavelength_bounds_m=[750e-9, 820e-9],
            )
        )
    )
    recipe = tmp_path / "bundle.yaml"
    recipe.write_bytes(
        canonical(
            dict(
                schema_version="1.0.0",
                bundle_id="software-exposure-bundle",
                plan_directory=str(parent),
                plan_manifest_sha256=pin(manifest)["sha256"],
                source_exposure_directory=str(source),
                random_seed=20261007,
                noisy_replicates=2,
                noise_mode="shot_read",
                plot_wavelength_bounds_m=[650e-9, 950e-9],
                focus_wavelength_bounds_m=[750e-9, 820e-9],
            )
        )
    )
    return request, recipe, marker, context, manifest


def test_prepare_is_queued_not_science_and_freezes_source_and_request(tmp_path, monkeypatch):
    request, _, _, context, _ = fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(jobs, "_execute", lambda *args: pytest.fail("prepare executed science"))
    root = jobs.submit_planned_exposure_job(request, tmp_path / "job")
    state = jobs.inspect_planned_exposure_job(root)
    assert state["status"] == "queued" and state["result"] is None and state["artifacts"] == []
    spec = read_json(root / jobs.durable.SPEC_NAME)
    assert spec["source_identity"]["width_law_inherited_without_reconstruction"]
    assert spec["forecast"]["detector_peak_expected_counts"] == pytest.approx(44000.04)
    with np.load(root / "reference.npz", allow_pickle=False) as saved:
        np.testing.assert_array_equal(
            saved["expected_linear_counts"], context["expected_linear_counts"][0]
        )
    request.write_text("user edits original request after submission", encoding="utf-8")
    assert jobs.inspect_planned_exposure_job(root)["status"] == "queued"
    with pytest.raises(FileExistsError):
        jobs.submit_planned_exposure_job(request, root)


def test_bundle_prepares_only_ready_rows_and_retains_infeasible_rows(tmp_path, monkeypatch):
    _, recipe, _, _, _ = fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(jobs, "_execute", lambda *args: pytest.fail("bundle executed science"))
    root = bundle.prepare_exposure_job_bundle(recipe, tmp_path / "bundle")
    result = read_json(root / bundle.MANIFEST)
    assert [r["status"] for r in result["rows"]] == ["queued", "plan_blocked"]
    assert result["rows"][1]["job_directory"] is None
    assert result["rows"][1]["plan_status"] == "infeasible_interval"
    assert len(list((root / "requests").glob("*.json"))) == 1
    assert len(list((root / "jobs").iterdir())) == 1
    assert not list(root.rglob("runner.claim.json"))


@pytest.mark.parametrize(
    "update",
    [dict(plan_row_index=1), dict(exposure_s=0.5), dict(plan_row_index=99), dict(exposure_s=0)],
)
def test_blocked_mismatched_or_missing_selection_never_creates_job(tmp_path, monkeypatch, update):
    request, _, _, _, _ = fixture(tmp_path, monkeypatch)
    request.write_bytes(canonical(read_json(request) | update))
    with pytest.raises(ValueError):
        jobs.submit_planned_exposure_job(request, tmp_path / "job")
    assert not (tmp_path / "job").exists()


def test_tampered_parent_plan_rejected_before_prepare(tmp_path, monkeypatch):
    request, _, _, _, manifest = fixture(tmp_path, monkeypatch)
    manifest.write_bytes(manifest.read_bytes() + b" ")
    with pytest.raises(ValueError, match="plan manifest hash"):
        jobs.submit_planned_exposure_job(request, tmp_path / "job")
    assert not (tmp_path / "job").exists()


def test_source_drift_fails_job_before_sampling_and_remains_inspectable(tmp_path, monkeypatch):
    request, _, marker, _, _ = fixture(tmp_path, monkeypatch)
    root = jobs.submit_planned_exposure_job(request, tmp_path / "job")
    marker.write_text("changed after queue", encoding="utf-8")
    monkeypatch.setattr(jobs, "_execute", lambda *args: pytest.fail("stale source executed"))
    state = jobs.run_planned_exposure_job(root)
    assert state["status"] == "failed"
    assert "source hash mismatch" in state["error"]["message"]
    assert jobs.inspect_planned_exposure_job(root)["status"] == "failed"


def test_noiseless_job_matches_saved_linear_mean_and_exports_six_field_packet(
    tmp_path, monkeypatch
):
    request, _, _, context, _ = fixture(tmp_path, monkeypatch)
    request.write_bytes(canonical(read_json(request) | dict(noisy_replicates=0)))
    monkeypatch.setattr(jobs, "render_planned_exposure_job", lambda *args: None)
    root = jobs.submit_planned_exposure_job(request, tmp_path / "job")
    state = jobs.run_planned_exposure_job(root)
    assert state["status"] == "completed" and state["result"]["noise_draws"] == 0
    packet = jobs.inputs.load_observation_packet(root / "outputs/observations")
    assert set(packet.arrays) == set(jobs.inputs.ARRAY_KEYS)
    np.testing.assert_array_equal(
        packet.arrays["observed_counts"][0], context["expected_linear_counts"][0] * 4
    )
    assert state["result"]["all_samples_ready"] and len(packet.manifest.records) == 1
    assert packet.arrays["exposure_s"][0] == 0.4
    with pytest.raises(ValueError, match="queued"):
        jobs.run_planned_exposure_job(root)


def test_failed_and_saturated_samples_retained_with_full_slots(tmp_path, monkeypatch):
    request, _, _, _, _ = fixture(tmp_path, monkeypatch)
    original = jobs.sample_saved_expectation

    def sampler(mean, model, mask, mode, entropy, trace):
        if entropy[-1] == 1:
            trace["noise_draws"] = trace.get("noise_draws", 0) + 1
            raise RuntimeError("injected sample failure")
        if entropy[-1] == 2:
            trace["noise_draws"] = trace.get("noise_draws", 0) + 1
            y = mean.copy()
            y[0] = model.full_well_counts
            return y, "saturation_blocked", "retained saturation fixture"
        return original(mean, model, mask, mode, entropy, trace)

    monkeypatch.setattr(jobs, "sample_saved_expectation", sampler)
    monkeypatch.setattr(jobs, "render_planned_exposure_job", lambda *args: None)
    root = jobs.submit_planned_exposure_job(request, tmp_path / "job")
    state = jobs.run_planned_exposure_job(root)
    packet = jobs.inputs.load_observation_packet(root / "outputs/observations")
    assert state["status"] == "completed" and not state["result"]["all_samples_ready"]
    assert [r.source_status for r in packet.manifest.records] == [
        "ready",
        "sample_failed",
        "saturation_blocked",
    ]
    assert len(packet.manifest.records) == 3 and state["result"]["noise_draws"] == 2
    assert np.isnan(packet.arrays["observed_counts"][1]).all()
    assert packet.arrays["observed_counts"][2, 0] == 65535
    assert not packet.arrays["usable_mask"][1:].any()


def test_existing_claim_and_snapshot_drift_block_execution(tmp_path, monkeypatch):
    request, _, _, _, _ = fixture(tmp_path, monkeypatch)
    root = jobs.submit_planned_exposure_job(request, tmp_path / "job")
    (root / jobs.durable.CLAIM_NAME).write_text("existing claim", encoding="utf-8")
    with pytest.raises(FileExistsError):
        jobs.run_planned_exposure_job(root)
    assert jobs.inspect_planned_exposure_job(root)["status"] == "queued"
    with (root / "reference.npz").open("ab") as stream:
        stream.write(b"changed")
    with pytest.raises(ValueError, match="snapshot hash"):
        jobs.inspect_planned_exposure_job(root)


def test_partial_outputs_and_catchable_interrupt_preserved(tmp_path, monkeypatch):
    request, _, _, _, _ = fixture(tmp_path, monkeypatch)
    root = jobs.submit_planned_exposure_job(request, tmp_path / "job")

    def interrupted(current, *args):
        output = current / "outputs"
        output.mkdir()
        (output / "partial.txt").write_text("software fixture", encoding="utf-8")
        raise KeyboardInterrupt("injected interruption")

    monkeypatch.setattr(jobs, "_execute", interrupted)
    with pytest.raises(KeyboardInterrupt):
        jobs.run_planned_exposure_job(root)
    state = jobs.inspect_planned_exposure_job(root)
    assert state["status"] == "failed" and state["error"]["type"] == "KeyboardInterrupt"
    assert state["artifacts"][0]["path"] == "outputs/partial.txt"


def test_inconsistent_forecast_rejected_even_with_current_parent_hash(tmp_path, monkeypatch):
    request, _, _, _, manifest = fixture(tmp_path, monkeypatch)
    payload = read_json(manifest)
    payload["rows"][0]["plan"]["detector_peak_rate_counts_s"] *= 1.2
    manifest.write_bytes(canonical(payload))
    request.write_bytes(
        canonical(read_json(request) | dict(plan_manifest_sha256=pin(manifest)["sha256"]))
    )
    with pytest.raises(ValueError, match="planning replay"):
        jobs.submit_planned_exposure_job(request, tmp_path / "job")
    assert not (tmp_path / "job").exists()


def test_bundle_failure_does_not_drop_later_slots(tmp_path, monkeypatch):
    _, recipe, _, _, _ = fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(
        bundle,
        "submit_planned_exposure_job",
        lambda *args: (_ for _ in ()).throw(RuntimeError("injected submission error")),
    )
    root = bundle.prepare_exposure_job_bundle(recipe, tmp_path / "bundle")
    rows = read_json(root / bundle.MANIFEST)["rows"]
    assert [r["status"] for r in rows] == ["submit_failed", "plan_blocked"]
    assert rows[0]["error"]["type"] == "RuntimeError"
