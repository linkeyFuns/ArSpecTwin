"""Source-bound band exports use explicitly labelled algebraic software fixtures."""

import json

import numpy as np
import pytest
from test_m1_shared_design import _backend, _fixture
from typer.testing import CliRunner

from arspectwin.atomic import file_sha256
from arspectwin.cli import app
from arspectwin.datasets import m1_common_bands as bands
from arspectwin.simulate import m1_instrument_job as jobs
from arspectwin.simulate import m1_shared_design as shared
from workflows.report_common_band_features import report


def _config(tmp_path, monkeypatch, *, failed=False):
    source = _fixture(tmp_path, monkeypatch)
    _backend(monkeypatch, failed_profile="resolution-2048" if failed else None)
    plan = shared.prepare_shared_design(source, tmp_path / "plan")
    shared.run_shared_design(plan)
    config = tmp_path / "features.json"
    config.write_text(
        json.dumps(
            dict(
                schema_version="1.0.0",
                export_id="software-common-bands",
                source_plan_directory=str(plan),
                wavelength_medium="air",
                band_edges_m=[650e-9, 750e-9, 850e-9, 950e-9],
                projection_mode="fractional_overlap",
                write_whole_pixel_ablation=True,
                pixel_covariance_policy="independent_native_pixels_conditional_on_stored_sigma",
            )
        ),
        encoding="utf-8",
    )
    return config, plan


@pytest.mark.parametrize("failed", [False, True])
def test_file_export_preserves_every_slot_truth_group_split_and_covariance(
    tmp_path, monkeypatch, failed
):
    config, plan = _config(tmp_path, monkeypatch, failed=failed)
    before = file_sha256(plan / shared.STATE)
    monkeypatch.setattr(jobs, "build_instrument_sweep", lambda root: pytest.fail("export ran CPU"))
    root = bands.export_common_bands(config, tmp_path / "features")
    data = bands.load_common_band_dataset(root)
    assert data.arrays["rate_counts_s"].shape == (20, 3)
    assert data.arrays["covariance_counts2_s2"].shape == (20, 3, 3)
    assert data.payload["eligible_row_count"] == (5 if failed else 10)
    assert len(data.geometries) == 2
    assert (data.arrays["targets_SI"] > -1).all()
    native = json.loads((plan / "dataset/instrument-dataset.manifest.json").read_text("utf-8"))
    for left, right in zip(native["sample_records"], data.payload["sample_records"], strict=True):
        for key in ("sample_index", "profile_id", "case_id", "source_physical_group", "noise_mode"):
            assert left[key] == right[key]
        assert right["native_split"] == "development"
    assert set(data.arrays["frozen_split"]) == {"train", "validation", "test"}
    if failed:
        selected = data.arrays["profile_id"] == "resolution-2048"
        assert np.isnan(data.arrays["rate_counts_s"][selected]).all()
        assert not data.arrays["valid_mask"][selected].any()
        assert (data.arrays["feature_status"][selected] == "upstream_failed").all()
    assert file_sha256(plan / shared.STATE) == before
    assert data.payload["new_cpu_propagation_count"] == data.payload["new_noise_draw_count"] == 0
    with pytest.raises(FileExistsError):
        bands.export_common_bands(config, root)


def test_source_drift_overlap_and_medium_mismatch_are_rejected(tmp_path, monkeypatch):
    config, plan = _config(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="overlap"):
        bands.export_common_bands(config, plan / "unsafe")
    payload = json.loads(config.read_text("utf-8"))
    payload["wavelength_medium"] = "vacuum"
    config.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="medium"):
        bands.export_common_bands(config, tmp_path / "features")
    payload["wavelength_medium"] = "air"
    config.write_text(json.dumps(payload), encoding="utf-8")
    (plan / shared.PARTITIONS).write_bytes(b"{}")
    with pytest.raises(ValueError, match="inventory"):
        bands.export_common_bands(config, tmp_path / "features")
    assert not (tmp_path / "features").exists()


@pytest.mark.parametrize("drift", ["config", "array", "coherent_array"])
def test_saved_projection_and_provenance_drift_rejected(tmp_path, monkeypatch, drift):
    config, _ = _config(tmp_path, monkeypatch)
    root = bands.export_common_bands(config, tmp_path / "features")
    if drift == "config":
        config.write_bytes(config.read_bytes() + b"\n ")
    else:
        path = root / bands.ARRAYS
        with np.load(path, allow_pickle=False) as saved:
            arrays = {k: saved[k] for k in saved.files}
        arrays["rate_counts_s"][0, 0] += 1
        np.savez_compressed(path, **arrays)
        if drift == "coherent_array":
            manifest = bands._read(root / bands.MANIFEST)
            manifest["output_hashes"] = bands._inventory(root)
            (root / bands.MANIFEST).write_bytes(bands._canonical(manifest) + b"\n")
            state = bands._read(root / bands.STATE)
            state.update(
                manifest_sha256=file_sha256(root / bands.MANIFEST), artifacts=bands._inventory(root)
            )
            bands._write_state(root, state)
    with pytest.raises(ValueError, match="hash|artifact|replay"):
        bands.validate_common_bands(root)


def test_whole_pixel_mode_and_ablation_switch(tmp_path, monkeypatch):
    config, _ = _config(tmp_path, monkeypatch)
    payload = json.loads(config.read_text("utf-8"))
    payload.update(projection_mode="whole_pixels", write_whole_pixel_ablation=False)
    config.write_text(json.dumps(payload), encoding="utf-8")
    root = bands.export_common_bands(config, tmp_path / "features")
    data = bands.load_common_band_dataset(root)
    assert "whole_pixel_rate_counts_s" not in data.arrays
    assert data.payload["projection_mode"] == "whole_pixels"
    assert (data.arrays["feature_status"] == "ready_native_subset").all()


def test_partial_write_failure_preserves_error_and_artifacts(tmp_path, monkeypatch):
    config, _ = _config(tmp_path, monkeypatch)
    built = bands.build_common_band_dataset(config)

    def fail(*args, **kwargs):
        raise OSError("injected software-fixture write failure")

    monkeypatch.setattr(np, "savez_compressed", fail)
    root = tmp_path / "features"
    with pytest.raises(OSError):
        bands.write_common_band_dataset(built, root)
    state = bands.inspect_common_bands(root)
    assert state["status"] == "failed" and state["error"]["type"] == "OSError"


def test_cli_and_outside_band_slots_are_explicit(tmp_path, monkeypatch):
    config, _ = _config(tmp_path, monkeypatch)
    payload = json.loads(config.read_text("utf-8"))
    payload["band_edges_m"] = [150e-9, 250e-9, 750e-9, 950e-9]
    config.write_text(json.dumps(payload), encoding="utf-8")
    root = tmp_path / "features"
    runner = CliRunner()
    for args in (
        ["export-m1-common-bands", str(root), str(config)],
        ["validate-m1-common-bands", str(root)],
    ):
        result = runner.invoke(app, ["simulate", *args])
        assert result.exit_code == 0, result.output
    data = bands.load_common_band_dataset(root)
    assert not data.arrays["valid_mask"][:, 0].any()
    assert (data.arrays["feature_status"][:, 0] == "out_of_domain").all()
    assert data.payload["eligible_row_count"] == 0


def test_saved_feature_report_conserves_counts_and_does_not_mutate_inputs(tmp_path, monkeypatch):
    config, _ = _config(tmp_path, monkeypatch)
    root = bands.export_common_bands(config, tmp_path / "features")
    before = file_sha256(root / bands.STATE)
    monkeypatch.setattr(jobs, "build_instrument_sweep", lambda root: pytest.fail("report ran CPU"))
    result = report(root, tmp_path / "figures")
    assert len(result["output_hashes"]) == 3
    assert result["new_cpu_propagation_count"] == result["new_noise_draw_count"] == 0
    assert all(r["conservation_max_relative_error"] <= 1e-12 for r in result["summaries"])
    assert file_sha256(root / bands.STATE) == before
