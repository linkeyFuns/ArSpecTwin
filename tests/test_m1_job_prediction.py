"""Job adapter tests use existing source-bound simulation data, never replacement physics."""

import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from arspectwin.atomic import file_sha256
from arspectwin.learn import m1_job_prediction as adapter
from arspectwin.learn.saved_prediction import PredictionResult

REPO = Path(__file__).resolve().parents[1]
JOB = REPO / "reports/pre_experiment_ar_i_m1_workbench_jobs_v0.1.0/web-24601828f113a7fdacfa"


pytestmark = pytest.mark.local_reports


@pytest.fixture
def registry(tmp_path, monkeypatch):
    if not JOB.exists():
        pytest.skip("source-bound local job is not distributed")
    path = tmp_path / "registry.json"
    path.write_text(
        json.dumps(
            dict(
                schema_version="1.0.0",
                models=[dict(model_id="software_spy", kind="pixel_ridge", directory=str(tmp_path))],
            )
        ),
        encoding="utf-8",
    )
    calls = []

    def load(reference):
        # Spy output is not a physical prediction and must never enter research artifacts.
        def predict(batch):
            calls.append(batch)
            assert not hasattr(batch, "truth_SI") and not hasattr(batch, "targets_SI")
            result = np.full((len(batch.counts), 6), np.nan)
            records = []
            for i, requested in enumerate(batch.requested):
                if requested:
                    result[i] = np.arange(6)
                records.append(
                    dict(
                        row_index=i,
                        sample_id=batch.sample_ids[i],
                        status="predicted" if requested else "excluded_source",
                        warnings=[],
                    )
                )
            return PredictionResult(result, records)

        return SimpleNamespace(
            reference=reference,
            predict=predict,
            contract={},
            context={"arm": None},
            source_records=[],
        )

    monkeypatch.setattr(adapter, "load_saved_predictor", load)
    return adapter.FrozenJobPredictors(path), calls


def test_batch_preserves_exact_pixels_exposure_masks_and_noise_off_rows():
    if not JOB.exists():
        pytest.skip("source-bound local job is not distributed")
    batch, payload = adapter.prepare_job_batch(JOB)
    with np.load(JOB / "outputs/m1-operating-sweep.npz", allow_pickle=False) as a:
        np.testing.assert_array_equal(batch.counts, a["sampled_counts"])
        np.testing.assert_array_equal(batch.usable_mask, a["usable_mask"])
        np.testing.assert_array_equal(batch.wavelength_m, a["pixel_centers_m"])
        np.testing.assert_array_equal(batch.saturated_mask, a["saturated_mask"])
        np.testing.assert_array_equal(batch.bad_pixel_mask, a["bad_pixel_mask"])
    np.testing.assert_array_equal(batch.requested, [False, True, False, True])
    np.testing.assert_array_equal(batch.exposure_s, [0.1, 0.1, 0.125, 0.125])
    assert len(set(batch.sample_ids)) == 4
    truth = adapter.configured_truth_SI(payload)
    assert truth.shape == (4, 6)
    assert truth[3, 0] > truth[1, 0] and truth[3, 0] != 1.575
    assert truth[3, 1] == 1e10


def test_independent_artifact_retains_every_slot_without_touching_core(registry, tmp_path):
    predictors, calls = registry
    core_hash = file_sha256(JOB / "job.state.json")
    output = tmp_path / "inference"
    adapter.reserve_job_prediction(JOB, predictors, output)
    assert adapter.inspect_job_prediction(output)["status"] == "queued"
    state = adapter.run_reserved_job_prediction(JOB, predictors, output)
    assert state["status"] == "completed" and len(calls) == 1
    result = adapter.read_job_prediction(output)
    assert result["model_order"] == ["software_spy"]
    assert len(result["predictions_SI"]) == 4
    assert result["predictions_SI"][0][0] == [None] * 6
    assert result["sample_records"][3]["case_id"] == "requested"
    assert result["new_training_fit_count"] == result["new_noise_draw_count"] == 0
    assert file_sha256(JOB / "job.state.json") == core_hash
    with pytest.raises(ValueError, match="exists"):
        adapter.reserve_job_prediction(JOB, predictors, output)


def test_saved_output_tampering_is_rejected(registry, tmp_path):
    predictors, _ = registry
    output = tmp_path / "inference"
    adapter.reserve_job_prediction(JOB, predictors, output)
    adapter.run_reserved_job_prediction(JOB, predictors, output)
    with (output / "predictions.csv").open("a", encoding="utf-8") as stream:
        stream.write("tampered\n")
    with pytest.raises(ValueError, match="hash"):
        adapter.read_job_prediction(output)


def test_global_contract_failure_is_durable_and_does_not_replace_old_output(registry, tmp_path):
    predictors, _ = registry
    predictors.load()[0].predict = lambda batch: (_ for _ in ()).throw(ValueError("contract"))
    output = tmp_path / "inference"
    adapter.reserve_job_prediction(JOB, predictors, output)
    result = adapter.run_reserved_job_prediction(JOB, predictors, output)
    assert result["status"] == "failed" and result["error"]["message"] == "contract"
    assert adapter.inspect_job_prediction(output)["status"] == "failed"
    assert not (output / adapter.MANIFEST).exists()


def test_cached_sources_must_still_match(registry):
    predictors, _ = registry
    assert predictors.load() is predictors.load()
    with predictors.path.open("a", encoding="utf-8") as stream:
        stream.write("\n")
    with pytest.raises(ValueError, match="source changed"):
        predictors.load()


def test_upstream_failed_slot_is_retained_with_explicit_reason(registry, tmp_path, monkeypatch):
    predictors, _ = registry
    batch, payload = adapter.prepare_job_batch(JOB)
    requested = batch.requested.copy()
    requested[1] = False
    payload["sample_records"][1]["status"] = "sample_failed"
    batch = replace(batch, requested=requested)
    monkeypatch.setattr(adapter, "prepare_job_batch", lambda root: (batch, payload))
    output = tmp_path / "inference"
    adapter.reserve_job_prediction(JOB, predictors, output)
    adapter.run_reserved_job_prediction(JOB, predictors, output)
    p = adapter.read_job_prediction(output)
    assert len(p["predictions_SI"]) == 4 and p["predictions_SI"][1][0] == [None] * 6
    assert p["records"]["software_spy"][1]["exclusion_reason"] == "upstream_sample_failed"
    assert p["records"]["software_spy"][1]["upstream_status"] == "sample_failed"


def test_one_runner_claim_and_state_integrity(registry, tmp_path):
    predictors, _ = registry
    output = tmp_path / "inference"
    adapter.reserve_job_prediction(JOB, predictors, output)
    adapter.run_reserved_job_prediction(JOB, predictors, output)
    with pytest.raises(ValueError, match="queued"):
        adapter.run_reserved_job_prediction(JOB, predictors, output)
    with (output / adapter.INPUTS).open("a", encoding="utf-8") as stream:
        stream.write("\n")
    with pytest.raises(ValueError, match="hash"):
        adapter.inspect_job_prediction(output)


def test_truth_does_not_enter_predictor_even_when_its_report_value_changes(
    registry, tmp_path, monkeypatch
):
    predictors, calls = registry
    monkeypatch.setattr(adapter, "configured_truth_SI", lambda payload: np.full((4, 6), -7.0))
    output = tmp_path / "inference"
    adapter.reserve_job_prediction(JOB, predictors, output)
    adapter.run_reserved_job_prediction(JOB, predictors, output)
    result = adapter.read_job_prediction(output)
    assert result["predictions_SI"][3][0] == list(np.arange(6))
    assert result["configured_truth_SI"][3] == [-7.0] * 6
    assert len(calls) == 1
