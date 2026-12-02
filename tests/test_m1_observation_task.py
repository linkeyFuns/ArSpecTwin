"""Truth-free task contracts using an explicitly nonphysical polynomial fixture."""

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from scipy.constants import Boltzmann, elementary_charge

from arspectwin.infer import m1_observation_inputs as inputs
from arspectwin.infer import m1_observation_task as task
from arspectwin.infer.m1_native_forward import NativeForward
from arspectwin.infer.m1_native_recovery import starts_from_bounds
from arspectwin.instrument import load_general_spectrometer_config

REPO = Path(__file__).resolve().parents[1]
LO = np.array([13925.4217458601, 5e9, 2e-11, 1.5e4, -0.15, -0.25])
HI = np.array([20888.13261879015, 2e10, 3.5e-11, 4.5e4, 0.15, 0.35])


def _prepare(tmp_path, monkeypatch):
    instrument = REPO / "configs/instruments/generic_silicon_oes_ilsf_0p25nm_v0.1.0.yaml"
    model = replace(
        load_general_spectrometer_config(instrument).model,
        pixel_edges_m=np.linspace(650e-9, 950e-9, 33),
    )
    monkeypatch.setattr(task, "_load_instrument", lambda path: model)
    matrix = np.column_stack([np.linspace(-1, 1, 32) ** i for i in range(6)])

    def counts(values, exposure):
        z = np.r_[
            (np.log(values[:4]) - np.log(LO[:4])) / (np.log(HI[:4]) - np.log(LO[:4])),
            (values[4:] - LO[4:]) / (HI[4:] - LO[4:]),
        ]
        return exposure * (1000 + 60 * matrix @ z)

    def builder(model, bindings, lower, upper, corners_counts_s=None):
        def legacy(encoded):
            physical = np.r_[np.exp(encoded[:4]), encoded[4:]]
            physical[0] *= elementary_charge / Boltzmann
            return counts(physical, 1.0)

        return NativeForward(np.zeros((4, 32)), legacy)

    monkeypatch.setattr(task, "_build_backend", builder)
    monkeypatch.setattr(
        task,
        "_cpu_probe_counts",
        lambda model, bindings, values, exposure: counts(values, exposure),
    )
    values = starts_from_bounds(LO, HI, (0.5,))[0]
    values[4:] = [0, 0.05]
    observed = np.tile(counts(values, 0.2), (3, 1))
    sigma = np.ones_like(observed)
    sigma[2, 5] = 0  # Invalid active weight must fail, not disappear from the mask.
    arrays = dict(
        pixel_centers_m=model.pixel_centers_m,
        pixel_edges_m=model.pixel_edges_m,
        observed_counts=observed,
        sigma_counts=sigma,
        usable_mask=np.ones_like(observed, dtype=bool),
        exposure_s=np.full(3, 0.2),
    )
    packet = inputs.write_observation_packet(
        tmp_path / "packet",
        packet_id="software-only",
        source_kind="software_fixture",
        wavelength_medium="air",
        arrays=arrays,
        records=[
            dict(observation_id="good", status="ready", source_status="software"),
            dict(
                observation_id="blocked",
                status="blocked",
                source_status="source_failed",
                error_message="explicit fixture failure",
            ),
            dict(observation_id="bad-weight", status="ready", source_status="software"),
        ],
        source_bindings=[],
    )
    config = tmp_path / "request.json"
    config.write_text(
        json.dumps(
            dict(
                schema_version="1.0.0",
                task_id="software-observation-task",
                observation_directory=str(packet),
                instrument_config=str(instrument),
                atomic_snapshot=str(
                    REPO / "data/processed/ar_i_4p4s_650_950_nist_asd_5.12_20260911.yaml"
                ),
                line_selection=str(REPO / "configs/models/ar_i_m0_line_selection_v0.1.0.yaml"),
                preview_config=str(
                    REPO / "configs/simulate/ar_i_m1_pixel_sampling_preview_refined_v0.1.0.yaml"
                ),
                fit_wavelength_bounds_m=[650e-9, 950e-9],
                lower_parameters_SI=LO.tolist(),
                upper_parameters_SI=HI.tolist(),
                initial_bound_fractions=[0.25, 0.5, 0.75],
                fit_arms=["joint_shapes", "fixed_shapes"],
                fixed_shapes=[0, 0.05],
                relative_solution_tolerance=0.1,
                minimum_fit_pixels=7,
            )
        ),
        encoding="utf-8",
    )
    return config, packet, builder


def test_packet_has_no_truth_expected_spectra_or_estimates(tmp_path, monkeypatch):
    _, root, _ = _prepare(tmp_path, monkeypatch)
    packet = inputs.load_observation_packet(root)
    assert set(packet.arrays) == set(inputs.ARRAY_KEYS)
    assert len(packet.manifest.records) == 3
    assert packet.arrays["sigma_counts"][2, 5] == 0
    assert not packet.arrays["observed_counts"].flags.writeable
    for forbidden in ("targets_SI", "cpu_expected_counts", "estimated_parameters_SI"):
        arrays = dict(packet.arrays, **{forbidden: np.zeros((3, 6))})
        with pytest.raises(ValueError, match="array contract"):
            inputs.write_observation_packet(
                tmp_path / forbidden,
                packet_id="invalid",
                source_kind="software_fixture",
                wavelength_medium="air",
                arrays=arrays,
                records=[r.model_dump() for r in packet.manifest.records],
                source_bindings=[],
            )


@pytest.mark.local_processed_data
def test_submit_is_no_calculation_then_run_keeps_all_arm_slots(tmp_path, monkeypatch):
    config, packet, builder = _prepare(tmp_path, monkeypatch)
    before = {p: p.read_bytes() for p in packet.iterdir() if p.is_file()}
    monkeypatch.setattr(
        task, "_build_backend", lambda *a, **k: pytest.fail("submit evaluated backend")
    )
    root = task.submit_observation_task(config, tmp_path / "task")
    assert task.inspect_observation_task(root)["status"] == "submitted"
    monkeypatch.setattr(task, "_build_backend", builder)
    original = task.fit_observation_SI

    def fit(*a, **k):
        admission = json.loads((root / task.ADMISSION).read_bytes())
        assert admission["status"] == "admitted" and not admission["optimizer_started_at_freeze"]
        return original(*a, **k)

    monkeypatch.setattr(task, "fit_observation_SI", fit)
    task.run_observation_task(root)
    result = json.loads((root / task.RESULT).read_bytes())
    assert len(result["sample_records"]) == 6 and len(result["optimizer_attempts"]) == 6
    assert sum(r["status"] == "source_blocked" for r in result["sample_records"]) == 2
    assert sum(r["status"] == "sample_failed" for r in result["sample_records"]) == 2
    assert result["truth_policy"] == "not_an_input_no_truth_initialization_or_scoring"
    assert before == {p: p.read_bytes() for p in packet.iterdir() if p.is_file()}
    assert task.inspect_observation_task(root)["status"] == "completed_with_failures"
    with pytest.raises(RuntimeError, match="run once"):
        task.run_observation_task(root)
    with pytest.raises(FileExistsError):
        task.submit_observation_task(config, root)


@pytest.mark.local_processed_data
def test_cpu_gate_failure_denies_optimization_and_keeps_every_slot(tmp_path, monkeypatch):
    config, _, _ = _prepare(tmp_path, monkeypatch)
    monkeypatch.setattr(task, "_cpu_probe_counts", lambda *a: np.zeros(32))
    monkeypatch.setattr(task, "fit_observation_SI", lambda *a, **k: pytest.fail("unadmitted fit"))
    root = task.submit_observation_task(config, tmp_path / "denied")
    task.run_observation_task(root)
    p = json.loads((root / task.RESULT).read_bytes())
    assert len(p["sample_records"]) == 6 and not p["optimizer_attempts"]
    assert sum(r["status"] == "backend_not_admitted" for r in p["sample_records"]) == 4
    assert json.loads((root / task.ADMISSION).read_bytes())["probe_records"]
    task.validate_observation_task(root)


@pytest.mark.local_processed_data
def test_replay_calls_no_cpu_or_optimizer_and_detects_tampering(tmp_path, monkeypatch):
    config, _, builder = _prepare(tmp_path, monkeypatch)
    root = task.submit_observation_task(config, tmp_path / "replay")
    task.run_observation_task(root)

    def replay_builder(*a, **k):
        assert k.get("corners_counts_s") is not None
        return builder(*a, **k)

    monkeypatch.setattr(task, "_build_backend", replay_builder)
    monkeypatch.setattr(task, "_cpu_probe_counts", lambda *a: pytest.fail("CPU on replay"))
    monkeypatch.setattr(task, "fit_observation_SI", lambda *a, **k: pytest.fail("refit"))
    task.validate_observation_task(root)
    (root / "results.npz").write_bytes(b"corrupt software fixture")
    with pytest.raises(ValueError, match="inventory"):
        task.inspect_observation_task(root)


@pytest.mark.local_processed_data
def test_source_drift_fails_claimed_task_without_losing_slots(tmp_path, monkeypatch):
    config, _, _ = _prepare(tmp_path, monkeypatch)
    root = task.submit_observation_task(config, tmp_path / "drift")
    config.write_bytes(config.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="source hash"):
        task.run_observation_task(root)
    state = task.inspect_observation_task(root)
    assert state["status"] == "failed" and state["error"]
    p = json.loads((root / task.RESULT).read_bytes())
    assert len(p["sample_records"]) == 6 and all(
        r["status"] == "task_failed" for r in p["sample_records"]
    )


def test_native_alignment_rejected_before_submit_and_no_truth_request(tmp_path, monkeypatch):
    config, _, _ = _prepare(tmp_path, monkeypatch)
    raw = json.loads(config.read_bytes())
    for extra in (dict(targets_SI=[1] * 6), dict(initial_parameters_SI=[1] * 6)):
        config.write_text(json.dumps(dict(raw, **extra)), encoding="utf-8")
        with pytest.raises(ValueError):
            task.submit_observation_task(config, tmp_path / "invalid")
    config.write_text(json.dumps(raw), encoding="utf-8")
    original = task._load_instrument(config)
    monkeypatch.setattr(
        task,
        "_load_instrument",
        lambda p: replace(original, pixel_edges_m=original.pixel_edges_m + 1e-12),
    )
    with pytest.raises(ValueError, match="native grid"):
        task.submit_observation_task(config, tmp_path / "mismatch")


@pytest.mark.local_processed_data
def test_backend_build_failure_is_explicit_with_unknown_partial_cpu_count(tmp_path, monkeypatch):
    config, _, _ = _prepare(tmp_path, monkeypatch)

    def failed(*a, **k):
        raise ValueError("software unsupported backend")

    monkeypatch.setattr(task, "_build_backend", failed)
    root = task.submit_observation_task(config, tmp_path / "unsupported")
    task.run_observation_task(root)
    state = task.inspect_observation_task(root)
    admission = json.loads((root / task.ADMISSION).read_bytes())
    assert not state["cpu_count_complete"] and admission["partial_cpu_corner_count_unknown"]
    assert admission["error"]["message"] == "software unsupported backend"
    task.validate_observation_task(root)


@pytest.mark.local_processed_data
def test_partial_report_failure_preserves_finished_fits(tmp_path, monkeypatch):
    config, _, _ = _prepare(tmp_path, monkeypatch)
    root = task.submit_observation_task(config, tmp_path / "partial")

    def plot_failed(*a, **k):
        raise OSError("software report disk failure")

    monkeypatch.setattr(task, "_plot", plot_failed)
    with pytest.raises(OSError, match="disk failure"):
        task.run_observation_task(root)
    assert task.inspect_observation_task(root)["status"] == "failed"
    result = json.loads((root / task.RESULT).read_bytes())
    assert len(result["sample_records"]) == 6 and len(result["optimizer_attempts"]) == 6
    assert sum(r["estimated_physical"] is not None for r in result["sample_records"]) == 2


@pytest.mark.local_processed_data
def test_packet_source_drift_is_saved_after_claim(tmp_path, monkeypatch):
    from arspectwin.atomic import file_sha256

    config, packet, _ = _prepare(tmp_path, monkeypatch)
    source = tmp_path / "software-source.txt"
    source.write_text("software fixture provenance", encoding="utf-8")
    manifest_path = packet / inputs.MANIFEST
    manifest = json.loads(manifest_path.read_bytes())
    manifest["source_bindings"] = [
        dict(path=str(source), sha256=file_sha256(source), role="software_source")
    ]
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    root = task.submit_observation_task(config, tmp_path / "source-drift")
    source.write_text("changed software source", encoding="utf-8")
    with pytest.raises(ValueError, match="source hash"):
        task.run_observation_task(root)
    assert task.inspect_observation_task(root)["status"] == "failed"
    assert len(json.loads((root / task.RESULT).read_bytes())["sample_records"]) == 6


def test_frozen_export_reads_no_oracle_arrays(tmp_path, monkeypatch):
    from arspectwin.atomic import file_sha256

    _, packet, _ = _prepare(tmp_path, monkeypatch)
    arrays = inputs.load_observation_packet(packet).arrays
    source = tmp_path / "legacy-source"
    (source / "native").mkdir(parents=True)
    np.savez(
        source / "native/resolution-2048.npz",
        pixel_centers_m=arrays["pixel_centers_m"],
        pixel_edges_m=arrays["pixel_edges_m"],
        spectra_counts=arrays["observed_counts"],
        sigma_counts=arrays["sigma_counts"],
        feature_mask=arrays["usable_mask"],
        exposure_s=arrays["exposure_s"],
        global_sample_index=np.array([17, 18, 19]),
        targets_SI=np.full((3, 6), -999.0),
        cpu_expected_counts=np.full((3, 32), -999.0),
    )
    instrument = REPO / "configs/instruments/generic_silicon_oes_ilsf_0p25nm_v0.1.0.yaml"
    payload = dict(
        config=dict(fit_arms=["joint_shapes"]),
        sample_records=[
            dict(
                arm="joint_shapes",
                global_sample_index=17,
                profile_id="resolution-2048",
                upstream_status="sampled",
                frozen_split="validation",
            )
        ],
        source_bindings=[dict(path=str(instrument), sha256=file_sha256(instrument))],
    )
    (source / inputs.RECOVERY_MANIFEST).write_text(json.dumps(payload), encoding="utf-8")
    (source / inputs.RECOVERY_STATE).write_text("{}", encoding="utf-8")
    monkeypatch.setattr(inputs, "inspect_native_recovery", lambda p: dict(status="completed"))
    original = np.lib.npyio.NpzFile.__getitem__

    def read_only_observations(self, key):
        assert key not in {"targets_SI", "cpu_expected_counts", "predicted_counts"}
        return original(self, key)

    monkeypatch.setattr(np.lib.npyio.NpzFile, "__getitem__", read_only_observations)
    config = tmp_path / "export.json"
    config.write_text(
        json.dumps(
            dict(
                schema_version="1.0.0",
                packet_id="software-export",
                source_recovery_directory=str(source),
                profile_id="resolution-2048",
                global_indices=[17],
            )
        ),
        encoding="utf-8",
    )
    root = inputs.export_frozen_observations(config, tmp_path / "exported")
    result = inputs.load_observation_packet(root)
    assert set(result.arrays) == set(inputs.ARRAY_KEYS)
    assert np.array_equal(result.arrays["observed_counts"][0], arrays["observed_counts"][0])
