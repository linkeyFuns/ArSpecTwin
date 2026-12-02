"""Synthetic software packages exercise source-bound browser and HTTP contracts."""

import json
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import numpy as np
import pytest

from arspectwin.atomic import file_sha256
from arspectwin.datasets.m1_learning import TARGET_NAMES, TARGET_UNITS
from arspectwin.learn.m1_common_ridge import GroupedRidgeModel
from arspectwin.learn.m1_frozen_predictor import FrozenFeaturePredictors, canonical, digest, pin
from arspectwin.learn.m1_prediction_browser import PredictionBrowser, PredictRequest, create_server


def write(path, data):
    path.write_bytes(canonical(data))


def inventory(root):
    return {p.name: file_sha256(p) for p in root.iterdir() if p.is_file()}


@pytest.fixture
def source(tmp_path):
    intake, training, native, common = [
        tmp_path / name for name in ("intake", "training", "source/dataset", "common")
    ]
    for root in (intake, training, native, common):
        root.mkdir(parents=True)
    profile = dict(
        instrument_config_sha256="sha256:" + "3" * 64,
        wavelength_medium="air",
        pixel_width_m=1.0,
        ilsf_fwhm_m=[2.0],
        wavelength_bounds_m=[3.0, 4.0],
    )
    rows = [
        dict(
            global_sample_index=i,
            profile_id="software-profile",
            source_physical_group=f"g{i}",
            frozen_split=["train", "train", "validation", "test"][i],
            exposure_s=0.1,
            source_dataset_index=0,
            source_sample_index=i,
            domain_row_index=i,
            realization_id=f"r{i}",
            noise_mode="off" if i == 0 else "on",
            status="sampled",
            local_eligible_for_model=i > 0,
            local_eligibility_reason="eligible" if i else "noise_off_reference",
            cross_source_duplicate_of_global_index=None,
        )
        for i in range(4)
    ]
    native_arrays = native / "native.npz"
    np.savez_compressed(
        native_arrays,
        pixel_centers_m=np.linspace(3.0, 4.0, 5),
        spectra_counts=np.arange(20.0).reshape(4, 5),
        sigma_counts=np.ones((4, 5)),
        feature_mask=np.ones((4, 5), bool),
        exposure_s=np.full(4, 0.1),
        sample_indices=np.arange(4),
        targets_SI=np.zeros((4, 6)),
    )
    write(
        native / "instrument-dataset.manifest.json",
        dict(
            source_context_id="software-context",
            sample_records=rows,
            domains=[
                dict(profile_id="software-profile", array_file="native.npz", instrument=profile)
            ],
        ),
    )
    write(
        common / "common-bands.manifest.json",
        dict(config=dict(source_plan_directory=str(native.parent))),
    )
    native_sources = [
        pin(p)
        for p in (
            native_arrays,
            native / "instrument-dataset.manifest.json",
            common / "common-bands.manifest.json",
        )
    ]
    write(
        intake / "intake.plan.json",
        dict(existing_common_directories=[str(common)], new_common_exports=[]),
    )
    write(intake / "learning-row-index.json", dict(records=rows))
    write(intake / "intake.state.json", dict(status="completed"))
    write(
        intake / "intake.manifest.json",
        dict(
            status="completed",
            state_sha256=file_sha256(intake / "intake.state.json"),
            output_hashes=inventory(intake),
            source_bindings=native_sources,
        ),
    )
    kinds = ("common_only", "local_only", "common_plus_local")
    rates = np.arange(8.0).reshape(4, 2)
    a = dict(
        exposure_s=np.full(4, 0.1),
        metadata_SI=np.tile([1.0, 2.0, 3.0, 4.0], (4, 1)),
        profile_id=np.full(4, "software-profile"),
        source_physical_groups=np.array([f"g{i}" for i in range(4)]),
        frozen_split=np.array([r["frozen_split"] for r in rows]),
        eligible_for_model=np.array([False, True, True, True]),
        source_dataset_index=np.zeros(4, int),
        source_sample_index=np.arange(4),
        targets_SI=np.zeros((4, 6)),
        **{kind + "_rate_counts_s": rates for kind in kinds},
    )
    np.savez_compressed(training / "paired-inputs.npz", **a)
    arms, selected = [], {}
    for kind in kinds:
        for mode in ("bands_only", "instrument_aware"):
            arm = kind + "__" + mode
            arms.append(arm)
            q = 3 if mode == "bands_only" else 15
            model = GroupedRidgeModel(
                mode,
                1.0,
                np.ones(2),
                np.zeros(3),
                np.ones(3),
                np.zeros(4),
                np.ones(4),
                np.zeros(q),
                np.ones(q),
                np.array([1000.0, 2.0, 3e-12, 4.0, 0.1, 0.2]),
                np.ones(6),
                np.zeros((q, 6)),
            )
            path = training / ("model." + arm + ".npz")
            np.savez_compressed(path, **model.arrays())
            selected[arm] = dict(path=path.name, sha256=file_sha256(path), alpha=1.0)
    predictions = np.tile([1000.0, 2.0, 3e-12, 4.0, 0.1, 0.2], (6, 4, 1))
    predictions[:, 0] = np.nan
    np.savez_compressed(
        training / "predictions.npz",
        predictions_SI=predictions,
        arm_id=np.array(arms),
        targets_SI=np.zeros((4, 6)),
    )
    write(
        training / "intake-ridge.plan.json",
        dict(
            source_intake_directory=str(intake),
            source_intake_manifest_sha256=file_sha256(intake / "intake.manifest.json"),
        ),
    )
    cohort = dict(
        target_names=list(TARGET_NAMES),
        target_units=list(TARGET_UNITS),
        sample_count=4,
        source_context_id="software-context",
        nominal_profiles={"software-profile": profile},
        feature_names={kind: ["a", "b"] for kind in kinds},
    )
    method = "frozen_incremental_intake_six_arm_grouped_ridge"
    write(
        training / "feature-comparison.manifest.json",
        dict(
            method=method,
            cohort=cohort,
            source_bindings=native_sources,
            arm_ids=arms,
            selected_models=selected,
            sample_records=[
                dict(
                    arm_id=arm,
                    global_sample_index=i,
                    status="predicted" if i else "excluded_noise_off_reference",
                )
                for arm in arms
                for i in range(4)
            ],
            output_hashes=inventory(training),
        ),
    )
    state = dict(
        method=method,
        status="completed",
        directory=str(training.resolve()),
        manifest_sha256=file_sha256(training / "feature-comparison.manifest.json"),
    )
    write(training / "feature-comparison.state.json", dict(state, content_sha256=digest(state)))
    cfg = tmp_path / "browser.json"
    write(
        cfg,
        dict(
            schema_version="1.0.0",
            training_directory=str(training),
            expected_observation_count=4,
            expected_model_count=6,
            port=0,
        ),
    )
    return cfg, training


def test_loader_and_browser_never_read_labels_or_infer_on_browse(source, monkeypatch):
    original = np.lib.npyio.NpzFile.__getitem__
    reads = []

    def checked(self, key):
        assert key not in {"targets_SI", "source_truth_physical", "cpu_expected_counts"}
        reads.append(key)
        return original(self, key)

    monkeypatch.setattr(np.lib.npyio.NpzFile, "__getitem__", checked)
    monkeypatch.setattr(
        GroupedRidgeModel, "predict", lambda *a: pytest.fail("browse must not predict")
    )
    app = PredictionBrowser(source[0])
    assert len(app.catalog()["observations"]) == 4
    view = app.view(0, app.predictors.arm_ids[0])
    assert view["saved_result"]["status"].startswith("excluded")
    assert len(view["spectrum"]["observed_counts"]) == 5
    assert view["saved_result"]["parameters"][0]["value_SI"] is None
    assert "targets_SI" not in reads


def test_prediction_receipt_and_no_overwrite(source, tmp_path):
    app = PredictionBrowser(source[0])
    output = app.reserve(tmp_path / "browser")
    result = app.predict(PredictRequest(row_index=1, model_id=app.predictors.arm_ids[0]))
    receipt = json.loads((output / "requests" / (result["receipt_id"] + ".json")).read_bytes())
    assert receipt["status"] == "completed"
    assert result["prediction_evaluation_count"] == 1
    excluded = app.predict(PredictRequest(row_index=0, model_id=app.predictors.arm_ids[0]))
    assert excluded["status"] == "excluded_source"
    assert len(list((output / "requests").glob("*.json"))) == 2
    with pytest.raises(ValueError, match="already reserved"):
        app.reserve(tmp_path / "other")
    with pytest.raises(FileExistsError):
        PredictionBrowser(source[0]).reserve(output)


def test_source_drift_blocks_cached_data_and_preserves_request_failure(source, tmp_path):
    app = PredictionBrowser(source[0])
    output = app.reserve(tmp_path / "browser")
    path = source[1] / "paired-inputs.npz"
    path.write_bytes(path.read_bytes() + b"drift")
    with pytest.raises(ValueError, match="hash"):
        app.view(1, app.predictors.arm_ids[0])
    with pytest.raises(ValueError, match="hash"):
        app.predict(PredictRequest(row_index=1, model_id=app.predictors.arm_ids[0]))
    receipt = json.loads(next((output / "requests").glob("*.json")).read_bytes())
    assert receipt["status"] == "failed" and receipt["error"]["type"] == "ValueError"


@pytest.mark.parametrize("index", [-1, 4, True])
def test_unknown_row_id_rejected_not_python_negative_index(source, index):
    with pytest.raises(ValueError, match="index"):
        FrozenFeaturePredictors(source[1]).row(index)


def test_target_unit_and_status_inventory_admission(source):
    training = source[1]
    path = training / "feature-comparison.manifest.json"
    payload = json.loads(path.read_bytes())
    payload["cohort"]["target_units"][0] = "eV"
    write(path, payload)
    state_path = training / "feature-comparison.state.json"
    state = json.loads(state_path.read_bytes())
    state.pop("content_sha256")
    state["manifest_sha256"] = file_sha256(path)
    write(state_path, dict(state, content_sha256=digest(state)))
    with pytest.raises(ValueError, match="units"):
        FrozenFeaturePredictors(training)


def test_output_overlap_rejected(source):
    app = PredictionBrowser(source[0])
    with pytest.raises(ValueError, match="overlaps"):
        app.reserve(source[1] / "browser")


def test_http_is_loopback_bounded_and_rejects_truth_payload(source, tmp_path):
    app = PredictionBrowser(source[0])
    app.reserve(tmp_path / "browser")
    server = create_server(app, 0)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        with urlopen(base + "/api/catalog") as response:
            assert len(json.load(response)["models"]) == 6
        for headers, code in (
            ({"Origin": "https://outside.invalid"}, 403),
            ({"Host": "outside.invalid"}, 403),
        ):
            with pytest.raises(HTTPError) as failed:
                urlopen(Request(base + "/api/catalog", headers=headers))
            assert failed.value.code == code
        payload = dict(row_index=1, model_id=app.predictors.arm_ids[0], targets_SI=[1.0] * 6)
        with pytest.raises(HTTPError) as failed:
            urlopen(
                Request(
                    base + "/api/predict",
                    data=canonical(payload),
                    headers={"Content-Type": "application/json"},
                )
            )
        assert failed.value.code == 400
        with pytest.raises(HTTPError) as failed:
            urlopen(base + "/../../AGENTS.md")
        assert failed.value.code == 404
        payload.pop("targets_SI")
        with urlopen(
            Request(
                base + "/api/predict",
                data=canonical(payload),
                headers={"Content-Type": "application/json"},
            )
        ) as response:
            assert json.load(response)["prediction_evaluation_count"] == 1
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)
