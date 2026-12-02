"""File workflow tests consume saved, explicitly algebraic software-fixture spectra."""

import json

import numpy as np
import pytest
import yaml
from test_m1_common_band_dataset import _config

from arspectwin.atomic import file_sha256
from arspectwin.datasets import m1_common_bands as bands
from arspectwin.learn import m1_common_ridge as numerical
from arspectwin.learn import m1_common_ridge_run as runner
from arspectwin.simulate import m1_instrument_job as jobs


def _source(tmp_path, monkeypatch, *, failed=False):
    config, _ = _config(tmp_path, monkeypatch, failed=failed)
    features = bands.export_common_bands(config, tmp_path / "features")
    path = tmp_path / "learn.yaml"
    path.write_text(
        yaml.safe_dump(
            dict(
                schema_version="1.0.0",
                run_id="software-common-ridge",
                dataset_directories=[str(features)],
                alpha_candidates=[0.01, 0.1],
                instrument_modes=["bands_only", "instrument_aware"],
                group_weight_policy="equal_physical_groups_then_equal_observations",
                selection_score="mean_group_normalized_rmse_over_six_targets",
            )
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        jobs, "build_instrument_sweep", lambda root: pytest.fail("baseline ran CPU")
    )
    return path, features


@pytest.mark.parametrize("failed", [False, True])
def test_file_run_preserves_all_slots_and_replays_without_refitting(tmp_path, monkeypatch, failed):
    config, features = _source(tmp_path, monkeypatch, failed=failed)
    before = file_sha256(features / bands.MANIFEST)
    root = runner.run_common_ridge(config, tmp_path / "baseline")
    result = json.loads((root / runner.MANIFEST).read_text("utf-8"))
    assert result["cohort"]["sample_count"] == 20
    assert result["cohort"]["eligible_row_count"] == (5 if failed else 10)
    assert result["training_fit_attempt_count"] == 4
    assert result["selection_uses_test"] is False and result["scaling_fit_split"] == "train"
    assert result["new_cpu_propagation_count"] == result["new_noise_draw_count"] == 0
    with np.load(root / "predictions.npz", allow_pickle=False) as saved:
        assert saved["predictions_SI"].shape == (2, 20, 6)
        assert np.isnan(saved["predictions_SI"][:, ~saved["eligible_for_model"]]).all()
    assert len(result["sample_records"]) == 40  # All slots for each of two models.
    selection = json.loads((root / runner.SELECTION).read_text("utf-8"))
    assert selection["test_evaluated_at_freeze"] is False
    assert set(selection["selected_models"]) == {"bands_only", "instrument_aware"}
    monkeypatch.setattr(
        numerical, "fit_grouped_ridge", lambda *args: pytest.fail("replay refitted")
    )
    runner.validate_common_ridge(root)
    assert file_sha256(features / bands.MANIFEST) == before
    with pytest.raises(FileExistsError):
        runner.run_common_ridge(tmp_path / "missing", root)
    with pytest.raises(ValueError, match="overlap"):
        runner.run_common_ridge(config, features / "unsafe")
    (root / "predictions.npz").write_bytes(b"injected software-only corruption")
    with pytest.raises(ValueError, match="hash|inventory"):
        runner.validate_common_ridge(root)


def test_failed_candidates_and_model_slots_are_retained(tmp_path, monkeypatch):
    config, _ = _source(tmp_path, monkeypatch)

    def fail(*args):
        raise ValueError("injected software-only failed fit")

    monkeypatch.setattr(numerical, "fit_grouped_ridge", fail)
    root = runner.run_common_ridge(config, tmp_path / "baseline")
    result = json.loads((root / runner.MANIFEST).read_text("utf-8"))
    assert runner.inspect_common_ridge(root)["status"] == "completed_with_failures"
    assert result["training_fit_attempt_count"] == result["failed_candidate_count"] == 4
    assert sum(r["status"] == "model_failed" for r in result["sample_records"]) == 20
    runner.validate_common_ridge(root)


def test_partial_write_failure_keeps_error_and_input_manifest(tmp_path, monkeypatch):
    config, _ = _source(tmp_path, monkeypatch)

    def fail(*args, **kwargs):
        raise OSError("injected software-only write failure")

    monkeypatch.setattr(np, "savez_compressed", fail)
    root = tmp_path / "baseline"
    with pytest.raises(OSError):
        runner.run_common_ridge(config, root)
    state = runner.inspect_common_ridge(root)
    assert state["status"] == "failed" and state["error"]["type"] == "OSError"
    assert (root / runner.INPUTS).exists()


def test_source_drift_is_rejected_before_training_or_output_creation(tmp_path, monkeypatch):
    config, features = _source(tmp_path, monkeypatch)
    (features / bands.ARRAYS).write_bytes(b"injected software-only source corruption")
    monkeypatch.setattr(numerical, "fit_grouped_ridge", lambda *args: pytest.fail("drift fitted"))
    with pytest.raises(ValueError):
        runner.run_common_ridge(config, tmp_path / "baseline")
    assert not (tmp_path / "baseline").exists()
