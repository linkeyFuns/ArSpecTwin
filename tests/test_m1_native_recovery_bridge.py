"""Software-only native-job transfer fixtures; not physical reference spectra."""

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import yaml

from arspectwin.infer import m1_native_recovery_bridge as bridge
from arspectwin.infer import m1_observation_inputs as packets
from arspectwin.infer import m1_observation_task as task
from arspectwin.instrument import load_general_spectrometer_config
from arspectwin.learn.m1_frozen_predictor import canonical, pin, read_json
from arspectwin.learn.m1_native_feature_adapter import NativeObservation
from arspectwin.learn.m1_native_job_bridge import NativeJob

pytestmark = pytest.mark.local_processed_data


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    repo = Path(__file__).resolve().parents[1]
    preset = repo / "configs/infer/ar_i_m1_observation_task_sampling_v0.1.0.yaml"
    cfg = task.ObservationTaskRequest.model_validate(yaml.safe_load(preset.read_text("utf-8")))
    paths = {
        name: (preset.parent / getattr(cfg, name)).resolve()
        for name in ("instrument_config", "atomic_snapshot", "line_selection", "preview_config")
    }
    loaded = load_general_spectrometer_config(paths["instrument_config"])
    job_root = tmp_path / "source-job"
    job_root.mkdir()
    marker = job_root / "software.txt"
    marker.write_text("software-only observable fixture, not atomic or experimental data", "utf-8")
    observations = []
    records = []
    for i, (noise, status) in enumerate(
        [("off", "sampled"), ("shot_read", "sampled"), ("shot_read", "upstream_case_failed")]
    ):
        observations.append(
            NativeObservation(
                schema_version="1.0.0",
                observation_id=f"software:{i}",
                source_kind="simulation_development",
                profile_id="sampling-4096",
                instrument_config_sha256=loaded.file_hash,
                wavelength_medium="air",
                metadata_SI=(1.0, 1.0, 1.0, 1.0),
                pixel_edges_m=tuple(loaded.model.pixel_edges_m),
                pixel_centers_m=tuple(loaded.model.pixel_centers_m),
                observed_counts=tuple(np.arange(4096, dtype=float) + i),
                sigma_counts=tuple(np.ones(4096)),
                usable_mask=tuple([True] * 4096),
                exposure_s=0.1 + i * 0.01,
                noise_mode=noise,
                source_status=status,
            )
        )
        records.append(
            dict(
                observation_id=f"software:{i}",
                job_id="software",
                source_job_directory=str(job_root),
                source_sample_index=i,
                case_id=f"software-{i}",
                case_index=i,
                profile_id="sampling-4096",
                noise_mode=noise,
                source_status=status,
                exposure_s=observations[-1].exposure_s,
            )
        )
    sources = [
        dict(pin(marker), role="native_observation_source", label="software provenance label")
    ]
    sources += [dict(pin(paths[name]), role=name) for name in paths if name != "instrument_config"]
    native = NativeJob(
        job_root, "software", "sampling-4096", tuple(observations), tuple(records), sources
    )
    fake = SimpleNamespace(
        sources=[pin(marker)],
        catalog=object(),
        predictors=SimpleNamespace(arm_ids=["software-model"]),
    )
    monkeypatch.setattr(bridge, "NativeJobBridge", lambda path: fake)
    monkeypatch.setattr(bridge, "read_native_job", lambda path, catalog: native)
    for name in ("_build_backend", "_cpu_probe_counts", "fit_observation_SI"):
        monkeypatch.setattr(
            task, name, lambda *a, **k: pytest.fail("prepare must not execute physics")
        )
    config = tmp_path / "bridge.yaml"
    config.write_bytes(
        canonical(
            dict(
                schema_version="1.0.0",
                bridge_id="software-bridge",
                native_bridge_config=str(marker),
                recovery_presets={"sampling-4096": str(preset)},
            )
        )
    )
    app = bridge.NativeRecoveryBridge(config)
    root = tmp_path / "recovery"
    app.prepare(job_root, root)
    return app, root, native, marker


def test_transfer_exact_observables_and_preserve_all_slots(prepared):
    _, root, native, _ = prepared
    packet = packets.load_observation_packet(root / "packet")
    assert set(packet.arrays) == set(packets.ARRAY_KEYS)
    assert [r.status for r in packet.manifest.records] == ["blocked", "ready", "blocked"]
    for i, o in enumerate(native.observations):
        np.testing.assert_array_equal(packet.arrays["observed_counts"][i], o.observed_counts)
        np.testing.assert_array_equal(packet.arrays["sigma_counts"][i], o.sigma_counts)
        assert packet.arrays["exposure_s"][i] == o.exposure_s
    ids = read_json(root / bridge.INPUTS)["identity_records"]
    assert len(set(r["packet_observation_id"] for r in ids)) == 3
    assert [r["learning_observation_id"] for r in ids] == [f"software:{i}" for i in range(3)]
    assert all(":" not in r["packet_observation_id"] for r in ids)
    assert task.inspect_observation_task(root / "task")["optimizer_attempt_count"] == 0
    assert bridge.inspect_recovery_bridge(root)["status"] == "prepared"


def test_priors_unchanged_and_not_initialized_from_prediction(prepared):
    app, root, _, _ = prepared
    preset = task.ObservationTaskRequest.model_validate(
        yaml.safe_load(app.presets["sampling-4096"].read_text("utf-8"))
    )
    actual = task.ObservationTaskRequest.model_validate(
        yaml.safe_load((root / "request.yaml").read_text("utf-8"))
    )
    for field in (
        "lower_parameters_SI",
        "upper_parameters_SI",
        "initial_bound_fractions",
        "fit_arms",
        "fixed_shapes",
    ):
        assert getattr(actual, field) == getattr(preset, field)
    assert (
        read_json(root / bridge.INPUTS)["execution_budget"]["maximum_optimizer_attempt_count"] == 6
    )


def test_nonoverwrite_and_source_overlap(prepared):
    app, root, native, _ = prepared
    with pytest.raises(FileExistsError):
        app.prepare(native.directory, root)
    with pytest.raises(ValueError, match="independent"):
        app.prepare(native.directory, native.directory / "bad")


def test_input_or_source_drift_rejected_before_execution(prepared):
    _, root, _, marker = prepared
    marker.write_text("software drift", "utf-8")
    with pytest.raises(ValueError, match="hash"):
        bridge.run_recovery_bridge(root)
    assert not (root / "task" / task.CLAIM).exists()


def test_failed_admission_is_retained_not_fabricated(prepared, monkeypatch):
    app, root, native, _ = prepared

    def fail(*args):
        raise ValueError("software admission failure")

    monkeypatch.setattr(bridge, "read_native_job", fail)
    output = root.parent / "failed"
    with pytest.raises(ValueError, match="admission"):
        app.prepare(native.directory, output)
    state = read_json(output / bridge.STATE)
    assert state["status"] == "failed_preparation"
    assert state["error"]["message"] == "software admission failure"
    assert not (output / "packet").exists()


def test_fingerprint_sensitive_to_exposure_mask_and_values(prepared):
    _, _, native, _ = prepared
    observation = native.observations[1]
    digest = bridge.observation_digest(observation)
    for change in (
        dict(exposure_s=0.5),
        dict(usable_mask=tuple([False] + [True] * 4095)),
        dict(observed_counts=tuple(np.zeros(4096))),
    ):
        assert bridge.observation_digest(observation.model_copy(update=change)) != digest


def test_reject_extra_truth_config(prepared):
    app, _, _, _ = prepared
    data = read_json(app.path)
    data["truth_parameters_SI"] = [1] * 6
    with pytest.raises(ValueError):
        bridge.RecoveryBridgeConfig.model_validate(data)


def test_explicit_run_once_and_budget(prepared, monkeypatch):
    _, root, _, _ = prepared
    calls = []

    def run(directory):
        calls.append(directory)
        state = task.inspect_observation_task(directory)
        state.update(
            status="completed_with_failures",
            optimizer_attempt_count=6,
            new_cpu_propagation_count=10,
        )
        task._checkpoint(directory, state, "software-only mock completion")

    monkeypatch.setattr(task, "run_observation_task", run)
    state = bridge.run_recovery_bridge(root)
    assert state["status"] == "completed_with_failures" and len(calls) == 1
    with pytest.raises(ValueError, match="once"):
        bridge.run_recovery_bridge(root)
    assert len(calls) == 1


def test_failed_execution_retained_without_retry(prepared, monkeypatch):
    _, root, _, _ = prepared
    calls = []

    def fail(directory):
        calls.append(directory)
        raise ValueError("software run failure")

    monkeypatch.setattr(task, "run_observation_task", fail)
    with pytest.raises(ValueError, match="software run failure"):
        bridge.run_recovery_bridge(root)
    assert bridge.inspect_recovery_bridge(root)["status"] == "failed_execution"
    with pytest.raises(ValueError, match="once"):
        bridge.run_recovery_bridge(root)
    assert len(calls) == 1


def test_existing_outer_claim_prevents_execution(prepared, monkeypatch):
    _, root, _, _ = prepared
    (root / "runner.claim.json").write_text("software interrupted owner", "utf-8")
    monkeypatch.setattr(
        task, "run_observation_task", lambda *a: pytest.fail("claimed task must not run")
    )
    with pytest.raises(FileExistsError):
        bridge.run_recovery_bridge(root)
    assert bridge.inspect_recovery_bridge(root)["status"] == "prepared"
