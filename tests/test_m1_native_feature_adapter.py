"""Algebraic software fixtures; not atomic, calibration or experimental reference data."""

from dataclasses import replace

import numpy as np
import pytest

from arspectwin.learn import common_bands as bands
from arspectwin.learn import native_local_lines as lines
from arspectwin.learn.m1_native_feature_adapter import (
    NativeObservation,
    ProjectionBundle,
    feature_observation,
    project_native,
)


@pytest.fixture
def bundle():
    edges = np.linspace(1.0, 9.0, 81)  # algebraic SI-labelled coordinates, not physical spectra
    common = bands.make_band_geometry(edges, np.array([2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0]))
    local = lines.make_local_geometry(edges, np.array([5.0]), np.array([0.2]))
    names = {
        "common_only": tuple(f"software_band_{i}" for i in range(6)),
        "local_only": tuple("software_line__" + k for k in lines.KINDS),
    }
    names["common_plus_local"] = names["common_only"] + names["local_only"]
    return ProjectionBundle(
        "software-profile",
        "software-instrument-hash",
        "air",
        (0.1, 0.2, 1.0, 9.0),
        names,
        common,
        local,
    )


@pytest.fixture
def observation(bundle):
    centers = bundle.local.pixel_centers_m
    return NativeObservation(
        schema_version="1.0.0",
        observation_id="software-row",
        source_kind="simulation_development",
        profile_id=bundle.profile_id,
        instrument_config_sha256=bundle.instrument_config_sha256,
        wavelength_medium="air",
        metadata_SI=bundle.metadata_SI,
        pixel_edges_m=tuple(bundle.common.pixel_edges_m),
        pixel_centers_m=tuple(centers),
        observed_counts=tuple(10.0 + centers**2),
        sigma_counts=tuple(np.ones(len(centers)) * 2),
        usable_mask=tuple(True for _ in centers),
        exposure_s=2.0,
        noise_mode="shot_read",
        source_status="sampled",
    )


def test_exact_cpu_projection_and_full_joint_covariance(bundle, observation):
    projected = project_native(observation, bundle)
    assert projected.status == "ready" and projected.eligible
    c = np.asarray(observation.observed_counts)
    w, a = bundle.common.weights, bundle.local.operator
    np.testing.assert_allclose(projected.common_rate_counts_s, w @ c / 2, rtol=1e-14)
    np.testing.assert_allclose(projected.local_rate_counts_s, a @ c / 2, rtol=1e-13, atol=1e-13)
    operator = np.vstack((w, a))
    np.testing.assert_allclose(
        projected.joint_covariance_counts2_s2, operator @ operator.T, rtol=1e-14, atol=1e-14
    )
    assert projected.common_plus_local_rate_counts_s.shape == (11,)


def test_exposure_normalized_once_and_signed_counts_preserved(bundle, observation):
    neg = observation.model_copy(
        update={"observed_counts": tuple(-v for v in observation.observed_counts)}
    )
    result = project_native(neg, bundle)
    assert result.eligible and (result.common_rate_counts_s < 0).all()
    contract = dict(
        input_kind="common_plus_local",
        feature_names=list(bundle.feature_names["common_plus_local"]),
        feature_contract_sha256="software-contract",
    )
    packet = feature_observation(neg, result, contract)
    np.testing.assert_array_equal(packet.rate_counts_s, result.common_plus_local_rate_counts_s)
    assert packet.exposure_s == 2 and "targets_SI" not in packet.model_dump()


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"wavelength_medium": "vacuum"}, "failed_input_contract"),
        ({"instrument_config_sha256": "different"}, "failed_input_contract"),
        ({"profile_id": "unknown"}, "failed_input_contract"),
        ({"metadata_SI": (0.2, 0.2, 1.0, 9.0)}, "failed_input_contract"),
        ({"pixel_centers_m": (1.0,)}, "failed_input_contract"),
        ({"exposure_s": 0.0}, "failed_invalid_exposure"),
        ({"source_status": "draw_failed"}, "failed_upstream"),
    ],
)
def test_failed_rows_are_retained_without_projection(bundle, observation, change, reason):
    result = project_native(observation.model_copy(update=change), bundle)
    assert result.status == reason and not result.eligible
    assert result.observation_id == observation.observation_id
    assert result.projection_evaluation_count == 0
    assert np.isnan(result.common_plus_local_rate_counts_s).all()


def test_masked_support_keeps_nan_and_disables_all_six_arms(bundle, observation):
    mask = list(observation.usable_mask)
    mask[np.flatnonzero(bundle.local.dependencies.any(axis=0))[0]] = False
    result = project_native(observation.model_copy(update={"usable_mask": tuple(mask)}), bundle)
    assert result.status == "incomplete_features" and not result.eligible
    assert not result.local_valid_mask.all()
    assert np.isnan(result.local_rate_counts_s).any()
    assert result.joint_covariance_counts2_s2.shape == (11, 11)


def test_noise_off_is_retained_as_projection_diagnostic_but_not_prediction_input(
    bundle, observation
):
    result = project_native(observation.model_copy(update={"noise_mode": "off"}), bundle)
    assert result.status == "excluded_noise_off" and not result.eligible
    assert result.projection_evaluation_count == 1
    assert np.isfinite(result.common_plus_local_rate_counts_s).all()


def test_nonfinite_usable_or_zero_sigma_never_imputed(bundle, observation):
    for key in ("observed_counts", "sigma_counts"):
        values = list(getattr(observation, key))
        values[40] = float("nan")
        result = project_native(observation.model_copy(update={key: tuple(values)}), bundle)
        assert result.status == "incomplete_features" and not result.eligible
    values = list(observation.sigma_counts)
    values[40] = 0.0
    assert (
        project_native(
            observation.model_copy(update={"sigma_counts": tuple(values)}), bundle
        ).status
        == "incomplete_features"
    )


def test_grid_change_even_one_ulp_is_rejected(bundle, observation):
    edges = np.asarray(observation.pixel_edges_m).copy()
    edges[20] = np.nextafter(edges[20], np.inf)
    assert (
        project_native(
            observation.model_copy(update={"pixel_edges_m": tuple(edges)}), bundle
        ).status
        == "failed_input_contract"
    )


def test_feature_order_truth_and_nonboolean_mask_rejected(bundle, observation):
    projected = project_native(observation, bundle)
    contract = dict(
        input_kind="common_only",
        feature_names=list(reversed(bundle.feature_names["common_only"])),
        feature_contract_sha256="software-contract",
    )
    with pytest.raises(ValueError, match="order"):
        feature_observation(observation, projected, contract)
    data = observation.model_dump()
    data["targets_SI"] = [1.0] * 6
    with pytest.raises(ValueError, match="Extra inputs"):
        NativeObservation.model_validate(data)
    data.pop("targets_SI")
    data["usable_mask"] = [1] * len(observation.usable_mask)
    with pytest.raises(ValueError):
        NativeObservation.model_validate(data)


def test_geometry_ablation_is_not_silently_sent_to_frozen_models(bundle, observation):
    whole = bands.make_band_geometry(
        bundle.common.pixel_edges_m, bundle.common.band_edges_m, mode="whole_pixels"
    )
    with pytest.raises(ValueError, match="primary"):
        project_native(observation, replace(bundle, common=whole))


@pytest.fixture
def bridge_fixture(bundle, observation, tmp_path, monkeypatch):
    from types import SimpleNamespace

    import arspectwin.learn.m1_native_job_bridge as module
    from arspectwin.learn.m1_frozen_predictor import parameters, pin

    marker = tmp_path / "software-source.txt"
    marker.write_text("software-only lineage", encoding="utf-8")
    job_directory = tmp_path / "job"
    job_directory.mkdir()
    cfg = module.BridgeConfig(
        schema_version="1.0.0",
        bridge_id="software-bridge",
        training_directory=tmp_path / "training",
        common_geometry_directory=tmp_path / "common",
        local_geometry_directory=tmp_path / "local",
        expected_common_feature_count=6,
        expected_local_feature_count=5,
    )
    bridge = module.NativeJobBridge.__new__(module.NativeJobBridge)
    bridge.config = cfg
    bridge.sources = [pin(marker)]
    calls = []
    contract = dict(
        input_kind="common_plus_local",
        feature_names=list(bundle.feature_names["common_plus_local"]),
        feature_contract_sha256="software-contract",
    )

    def predict(arm, packet):
        assert "targets_SI" not in packet.model_dump()
        if packet.eligible:
            calls.append(packet.observation_id)
        return dict(
            observation_id=packet.observation_id,
            model_id=arm,
            status="predicted" if packet.eligible else "excluded_source",
            parameters=parameters(),
            warnings=[],
            error=None,
            prediction_evaluation_count=int(packet.eligible),
        )

    bridge.predictors = SimpleNamespace(
        root=cfg.training_directory,
        intake_root=tmp_path / "intake",
        arm_ids=["software-model"],
        models={"software-model": True},
        contracts={"software-model": contract},
        predict_features=predict,
    )
    bridge.catalog = SimpleNamespace(
        common_root=cfg.common_geometry_directory,
        local_root=cfg.local_geometry_directory,
        bundles={bundle.profile_id: bundle},
    )
    inputs = [
        observation.model_copy(update={"observation_id": f"software:{i}", **change})
        for i, change in enumerate(({"noise_mode": "off"}, {}, {"source_status": "draw_failed"}))
    ]
    records = tuple(dict(observation_id=o.observation_id, exposure_s=o.exposure_s) for o in inputs)
    job = module.NativeJob(
        job_directory, "software-job", bundle.profile_id, tuple(inputs), records, [pin(marker)]
    )
    monkeypatch.setattr(module, "read_native_job", lambda *args: job)
    return bridge, job_directory, tmp_path / "output", calls, marker


def test_job_run_preserves_failed_excluded_slots_and_writes_si_outputs(bridge_fixture):
    import json

    bridge, job, out, calls, _ = bridge_fixture
    state = bridge.run([job], out)
    assert state["status"] == "completed_with_failures"
    assert state["counts"]["observation_count"] == 3
    assert state["counts"]["prediction_evaluation_count"] == 1 and calls == ["software:1"]
    assert len(list((out / "requests").glob("*.json"))) == 3
    records = json.loads((out / "predictions.json").read_bytes())["records"]
    assert [r["status"] for r in records] == ["excluded_source", "predicted", "failed_upstream"]
    with np.load(out / "features.npz", allow_pickle=False) as saved:
        assert saved["common_plus_local_rate_counts_s"].shape == (3, 11)
        assert np.isnan(saved["common_plus_local_rate_counts_s"][-1]).all()
        assert saved["joint_covariance_counts2_s2"].shape == (3, 11, 11)
    assert "m^-2" in (out / "predictions-SI.csv").read_text("utf-8")
    assert (out / "bridge.zh.md").exists() and (out / "bridge.en.md").exists()


def test_admission_failure_is_recorded_without_claiming_sample_inventory(
    bridge_fixture, monkeypatch
):
    import json

    import arspectwin.learn.m1_native_job_bridge as module

    bridge, job, out, calls, _ = bridge_fixture

    def fail(*args):
        raise ValueError("software unsupported profile")

    monkeypatch.setattr(module, "read_native_job", fail)
    state = bridge.run([job], out)
    assert state["status"] == "completed_with_failures" and not calls
    index = json.loads((out / "observation-index.json").read_bytes())
    assert index["jobs"][0]["status"] == "failed_admission"
    assert index["jobs"][0]["sample_count"] is None and index["records"] == []


def test_overwrite_overlap_unknown_model_and_duplicate_jobs_rejected(bridge_fixture):
    bridge, job, out, _, _ = bridge_fixture
    for selected, models in (([job, job], None), ([job], ["unknown"]), ([job], [])):
        with pytest.raises(ValueError):
            bridge.run(selected, out, models)
    with pytest.raises(ValueError, match="independent"):
        bridge.run([job], job / "output")
    out.mkdir()
    with pytest.raises(FileExistsError):
        bridge.run([job], out)


def test_prediction_boundary_abort_keeps_failed_durable_request(bridge_fixture):
    import json

    bridge, job, out, _, _ = bridge_fixture

    def fail(*args):
        raise ValueError("software source drift before or after evaluation")

    bridge.predictors.predict_features = fail
    with pytest.raises(ValueError, match="drift"):
        bridge.run([job], out)
    assert json.loads((out / "bridge.state.json").read_bytes())["status"] == "failed"
    receipt = json.loads((out / "requests/observation-000000.json").read_bytes())
    assert receipt["results"][0]["status"] == "failed_prediction_boundary"
    assert receipt["results"][0]["prediction_evaluation_count"] is None


def test_source_drift_after_prediction_retains_prefix_and_failed_run(bridge_fixture):
    import json

    bridge, job, out, _, marker = bridge_fixture
    original = bridge.predictors.predict_features

    def drift(arm, packet):
        result = original(arm, packet)
        marker.write_text("changed software-only source", encoding="utf-8")
        return result

    bridge.predictors.predict_features = drift
    with pytest.raises(ValueError, match="hash"):
        bridge.run([job], out)
    assert json.loads((out / "bridge.state.json").read_bytes())["status"] == "failed"
    assert len(json.loads((out / "observation-index.json").read_bytes())["records"]) == 3
    assert len(list((out / "requests").glob("*.json"))) == 3
