"""Native provenance association and saved-fit diagnostics; nonphysical fixtures."""

import copy
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from arspectwin.infer import m1_native_batch_comparison as report


def fixture():
    row = dict(
        sample_index=11,
        profile_id="p",
        case_id="joint-0001",
        source_physical_group="group",
        noise_mode="shot_read",
        status="sampled",
    )
    manifest = dict(sample_records=[row], case_records="POISON: no truth access")
    partition = [
        {k: row[k] for k in ("sample_index", "profile_id", "case_id", "source_physical_group")}
        | dict(split="validation")
    ]
    selection = dict(
        profile_id="p", case_id="joint-0001", source_physical_group="group", split="validation"
    )
    observation = dict(source_global_index=11, source_profile_id="p", source_split="validation")
    return manifest, partition, selection, observation


def test_association_uses_native_global_index_not_historical_recovery_fields():
    manifest, partition, selection, observation = fixture()
    original = copy.deepcopy(manifest)
    assert report.associate_observation(manifest, partition, selection, observation) == dict(
        source_physical_group="group",
        source_split="validation",
        sample_index=11,
        profile_id="p",
        case_id="joint-0001",
        upstream_status="sampled",
    )
    assert manifest == original


@pytest.mark.parametrize("field", ["source_global_index", "source_profile_id", "source_split"])
def test_observation_metadata_mismatch_rejected(field):
    manifest, partition, selection, observation = fixture()
    observation[field] = 99 if field == "source_global_index" else "wrong"
    with pytest.raises(ValueError):
        report.associate_observation(manifest, partition, selection, observation)


@pytest.mark.parametrize("field", ["profile_id", "case_id", "source_physical_group", "split"])
def test_frozen_partition_mismatch_rejected(field):
    manifest, partition, selection, observation = fixture()
    partition[0][field] = "wrong"
    with pytest.raises(ValueError):
        report.associate_observation(manifest, partition, selection, observation)


def test_duplicate_native_index_not_silently_selected():
    manifest, partition, selection, observation = fixture()
    manifest["sample_records"].append(manifest["sample_records"][0])
    with pytest.raises(ValueError, match="unique"):
        report.associate_observation(manifest, partition, selection, observation)


def test_noisy_failure_status_is_retained_not_filtered():
    manifest, partition, selection, observation = fixture()
    manifest["sample_records"][0]["status"] = "failed"
    assert (
        report.associate_observation(manifest, partition, selection, observation)["upstream_status"]
        == "failed"
    )


def test_masked_residual_matches_saved_objective_without_truth():
    arm = report.saved_arm(
        dict(
            arm="joint_shapes",
            status="converged",
            estimated_physical=[1.0] * 6,
            data_chi_square=5.0,
            fit_pixel_count=2,
        ),
        np.array([2.0, 8.0, 7.0]),
        np.array([1.0, 2.0, 3.0]),
        np.array([1.0, 0.0, 2.0]),
        np.array([True, False, True]),
    )
    assert arm["summary"]["replay_data_chi_square"] == 5.0
    assert arm["summary"]["weighted_residual_rms"] == np.sqrt(2.5)
    assert np.isnan(arm["weighted_residual"][1])


def test_failed_arm_keeps_nan_predictions_and_null_diagnostics():
    arm = report.saved_arm(
        dict(
            arm="fixed_shapes",
            status="not_run",
            estimated_physical=None,
            data_chi_square=None,
            fit_pixel_count=0,
        ),
        np.full(8, np.nan),
        np.zeros(8),
        np.ones(8),
        np.ones(8, dtype=bool),
    )
    assert arm["summary"]["record"]["status"] == "not_run"
    assert arm["summary"]["weighted_residual_rms"] is None
    assert arm["summary"]["parameter_is_fixed"] == [False] * 4 + [True] * 2


def test_changed_saved_objective_not_relabelled_as_success():
    with pytest.raises(ValueError, match="objective"):
        report.saved_arm(
            dict(
                arm="joint_shapes",
                status="converged",
                estimated_physical=[1.0] * 6,
                data_chi_square=99.0,
                fit_pixel_count=8,
            ),
            np.ones(8),
            np.zeros(8),
            np.ones(8),
            np.ones(8, dtype=bool),
        )


@pytest.mark.parametrize("state_status", ["completed", "submitted", "failed"])
def test_collect_preserves_all_declared_arms_with_one_replay_only_when_completed(
    tmp_path, monkeypatch, state_status
):
    # Structural collection fixture. No native truth NPZ is created at all.
    import yaml

    from arspectwin.atomic import file_sha256

    parent = tmp_path / "batch"
    root = parent / "tasks/p"
    root.mkdir(parents=True)
    dataset = parent / "simulation/dataset"
    dataset.mkdir(parents=True)
    manifest, partitions, selection, observation = fixture()
    repo = Path(__file__).resolve().parents[1]
    preset = repo / "configs/infer/ar_i_m1_observation_task_resolution_v0.1.0.yaml"
    config = yaml.safe_load(preset.read_bytes())
    for field in (*report.batch.RESOURCE_FIELDS, "observation_directory"):
        config[field] = str((preset.parent / config[field]).resolve())
    plan = dict(
        selections=[selection],
        shared_design=dict(
            profiles=[
                dict(
                    profile_id="p",
                    instrument=dict(
                        instrument_config_sha256=file_sha256(config["instrument_config"])
                    ),
                )
            ]
        ),
    )
    queue = dict(records=[dict(selection, task_directory=str(root))])
    for path, payload in [
        (parent / report.batch.PLAN, plan),
        (parent / report.batch.STATE, {}),
        (parent / report.batch.QUEUE, queue),
        (dataset / report.native.MANIFEST, manifest),
        (parent / "simulation" / report.shared.PARTITIONS, dict(rows=partitions)),
        (root / report.task.STATE, {}),
        (root / report.task.SPEC, dict(request=config, source_bindings=[])),
    ]:
        path.write_text(json.dumps(payload), encoding="utf-8")
    record = report.packets.ObservationRecord(
        observation_id="fixture", status="ready", source_status="software", **observation
    )
    packet = SimpleNamespace(
        manifest=SimpleNamespace(
            records=[record],
            source_kind="simulation_development",
            source_bindings=[
                SimpleNamespace(role="source_manifest", path=dataset / report.native.MANIFEST)
            ],
        ),
        arrays=dict(
            observed_counts=np.zeros((1, 8)),
            sigma_counts=np.ones((1, 8)),
            usable_mask=np.ones((1, 8), dtype=bool),
            exposure_s=np.array([0.1]),
            pixel_centers_m=np.linspace(650e-9, 950e-9, 8),
            pixel_edges_m=np.linspace(640e-9, 960e-9, 9),
        ),
    )
    state = dict(
        status=state_status,
        output_hashes={},
        duration_s=1.0,
        cpu_count_complete=True,
        new_cpu_propagation_count=0,
        optimizer_attempt_count=0,
        new_noise_draw_count=0,
    )
    monkeypatch.setattr(report.batch, "inspect_batch", lambda _: dict(status="completed"))
    monkeypatch.setattr(report.task, "inspect_observation_task", lambda _: state)
    monkeypatch.setattr(report.packets, "load_observation_packet", lambda _: packet)
    monkeypatch.setattr(report.task, "_load_instrument", lambda _: None)
    monkeypatch.setattr(report.task, "_geometry", lambda *args: np.ones(8, dtype=bool))
    replays = []
    monkeypatch.setattr(report.task, "validate_observation_task", lambda _: replays.append(1))
    monkeypatch.setattr(
        report.task, "run_observation_task", lambda *args: pytest.fail("report ran fit")
    )
    if state_status != "submitted":
        records = [
            dict(
                arm=a,
                status="converged" if state_status == "completed" else "sample_failed",
                estimated_physical=[1.0] * 6 if state_status == "completed" else None,
                data_chi_square=8.0 if state_status == "completed" else None,
                fit_pixel_count=8,
            )
            for a in config["fit_arms"]
        ]
        (root / report.task.RESULT).write_text(
            json.dumps(dict(sample_records=records)), encoding="utf-8"
        )
        np.savez(
            root / "results.npz",
            predicted_counts=np.full((2, 1, 8), 1.0 if state_status == "completed" else np.nan),
            fit_mask=np.ones((1, 8), dtype=bool),
        )
    payload, spectra = report.collect_native_batch(parent)
    arms = payload["tasks"][0]["arms"]
    assert list(arms) == config["fit_arms"] and len(spectra) == 1
    assert replays == ([1] if state_status == "completed" else [])
    assert payload["report_cpu_propagation_count"] == 0
    if state_status == "submitted":
        assert all(a["record"]["status"] == "not_run" for a in arms.values())
        assert all(a["weighted_residual_rms"] is None for a in arms.values())
    elif state_status == "failed":
        assert all(a["record"]["status"] == "sample_failed" for a in arms.values())
    else:
        assert all(a["weighted_residual_rms"] == 1.0 for a in arms.values())
