"""File-chain tests use explicit algebraic observation/catalog software fixtures."""

import json

import numpy as np
import pytest
from test_m1_common_band_dataset import _config

from arspectwin.atomic import file_sha256
from arspectwin.datasets import m1_common_bands as common
from arspectwin.datasets import m1_instrument as native
from arspectwin.datasets import m1_local_lines as local
from arspectwin.simulate import m1_instrument_job as jobs


def _source(tmp_path, monkeypatch, *, failed=False):
    common_config, _ = _config(tmp_path, monkeypatch, failed=failed)
    root = common.export_common_bands(common_config, tmp_path / "common")
    # No fake atomic constants enter the loader: inject an explicitly nonphysical
    # test catalog at the package's provenance boundary for structural tests.
    monkeypatch.setattr(
        local,
        "_line_catalog",
        lambda plan, medium: dict(
            catalog_type="algebraic_software_fixture_not_atomic_data",
            line_ids=["software-line-a", "software-line-b"],
            line_centers_m=[750.013e-9, 751.2e-9],
            wavelength_medium=medium,
            selection_review_status="software_fixture_only",
            atomic_sources=[],
        ),
    )
    config = tmp_path / "local.json"
    config.write_text(
        json.dumps(
            dict(
                schema_version="1.0.0",
                export_id="software-local-lines",
                source_common_band_directories=[str(root)],
                wavelength_medium="air",
                projection_mode="native_centers",
                write_fractional_ablation=True,
                fwhm_half_width_factor=2.0,
                pixel_half_width_factor=2.0,
                core_fraction=0.25,
                side_inner_factor=2.0,
                side_outer_factor=3.0,
                pixel_covariance_policy="independent_native_pixels_conditional_on_stored_sigma",
                figure_line_index=0,
            )
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        jobs, "build_instrument_sweep", lambda root: pytest.fail("feature export ran CPU")
    )
    return config, root


@pytest.mark.parametrize("failed", [False, True])
def test_all_slots_groups_truth_and_covariance_replay_without_generation(
    tmp_path, monkeypatch, failed
):
    config, source = _source(tmp_path, monkeypatch, failed=failed)
    before = file_sha256(source / common.MANIFEST)
    root = local.export_local_lines(config, tmp_path / "local")
    data = local.load_local_line_dataset(root)
    assert data.payload["sample_count"] == 20
    assert data.arrays["local_rate_counts_s"].shape == (20, 10)
    assert data.arrays["local_covariance_counts2_s2"].shape == (20, 10, 10)
    assert data.arrays["common_local_covariance_counts2_s2"].shape == (20, 3, 10)
    assert data.payload["eligible_row_count"] == (5 if failed else 10)
    assert len(data.payload["sample_records"]) == 20
    assert set(data.arrays["frozen_split"]) == {"train", "validation", "test"}
    assert data.payload["new_cpu_propagation_count"] == data.payload["new_noise_draw_count"] == 0
    assert data.payload["new_fit_count"] == 0 and data.payload["model_training_performed"] is False
    assert data.payload["figures"]["source"] == "saved_arrays_only"
    with np.load(source / common.ARRAYS, allow_pickle=False) as original:
        np.testing.assert_array_equal(data.arrays["targets_SI"], original["targets_SI"])
        np.testing.assert_array_equal(
            data.arrays["common_band_rate_counts_s"], original["rate_counts_s"]
        )
    if failed:
        mask = data.arrays["profile_id"] == "resolution-2048"
        assert np.isnan(data.arrays["local_rate_counts_s"][mask]).all()
        assert (data.arrays["local_feature_status"][mask] == "upstream_failed").all()
    assert file_sha256(source / common.MANIFEST) == before
    with pytest.raises(FileExistsError):
        local.export_local_lines(config, root)
    with pytest.raises(ValueError, match="overlap"):
        local.export_local_lines(config, source / "unsafe")


def test_joint_common_local_covariance_retains_shared_pixel_information(tmp_path, monkeypatch):
    config, _ = _source(tmp_path, monkeypatch)
    built = local.build_local_line_dataset(config)
    a = built.arrays
    for index in np.flatnonzero(a["eligible_for_model"]):
        upper = np.column_stack(
            (
                a["common_band_covariance_counts2_s2"][index],
                a["common_local_covariance_counts2_s2"][index],
            )
        )
        lower = np.column_stack(
            (
                a["common_local_covariance_counts2_s2"][index].T,
                a["local_covariance_counts2_s2"][index],
            )
        )
        covariance = np.vstack((upper, lower))
        assert np.linalg.eigvalsh(covariance).min() >= -1e-8 * np.linalg.norm(covariance)
    assert np.abs(a["common_local_covariance_counts2_s2"]).max() > 0


def test_source_drift_and_medium_mismatch_rejected_before_output(tmp_path, monkeypatch):
    config, source = _source(tmp_path, monkeypatch)
    p = json.loads(config.read_text("utf-8"))
    p["wavelength_medium"] = "vacuum"
    config.write_text(json.dumps(p), encoding="utf-8")
    with pytest.raises(ValueError, match="medium"):
        local.export_local_lines(config, tmp_path / "bad")
    assert not (tmp_path / "bad").exists()
    p["wavelength_medium"] = "air"
    config.write_text(json.dumps(p), encoding="utf-8")
    (source / common.ARRAYS).write_bytes(b"software-fixture corruption")
    with pytest.raises(ValueError, match="hash|inventory|artifact"):
        local.export_local_lines(config, tmp_path / "bad")
    assert not (tmp_path / "bad").exists()


def test_coherent_output_tamper_is_rejected_by_saved_projection_replay(tmp_path, monkeypatch):
    config, _ = _source(tmp_path, monkeypatch)
    root = local.export_local_lines(config, tmp_path / "local")
    with np.load(root / local.ARRAYS, allow_pickle=False) as stored:
        a = {k: stored[k] for k in stored.files}
    a["local_rate_counts_s"][0, 0] += 1.0
    np.savez_compressed(root / local.ARRAYS, **a)
    p = json.loads((root / local.MANIFEST).read_text("utf-8"))
    p["output_hashes"] = local._inventory(root)
    (root / local.MANIFEST).write_bytes(local._canonical(p) + b"\n")
    state = local.inspect_local_lines(root, verify_artifacts=False)
    state.update(
        artifacts=local._inventory(root), manifest_sha256=file_sha256(root / local.MANIFEST)
    )
    local._write_state(root, state)
    with pytest.raises(ValueError, match="replay"):
        local.validate_local_lines(root)


def test_partial_write_failure_retains_source_freeze_error_and_artifacts(tmp_path, monkeypatch):
    config, _ = _source(tmp_path, monkeypatch)
    built = local.build_local_line_dataset(config)

    def fail(*args, **kwargs):
        raise OSError("injected software-only output failure")

    monkeypatch.setattr(np, "savez_compressed", fail)
    root = tmp_path / "local"
    with pytest.raises(OSError):
        local.write_local_line_dataset(built, root)
    state = local.inspect_local_lines(root)
    assert state["status"] == "failed" and state["error"]["type"] == "OSError"
    assert (root / "feature-inputs.manifest.json").exists()
    native._check_sources(built.payload["source_bindings"])


def test_projection_switch_and_outside_domain_keep_all_invalid_slots(tmp_path, monkeypatch):
    config, _ = _source(tmp_path, monkeypatch)
    p = json.loads(config.read_text("utf-8"))
    p.update(projection_mode="fractional_uniform", write_fractional_ablation=False)
    config.write_text(json.dumps(p), encoding="utf-8")
    built = local.build_local_line_dataset(config)
    assert built.payload["projection_mode"] == "fractional_uniform"
    assert "fractional_local_rate_counts_s" not in built.arrays
    assert built.payload["eligible_row_count"] == 10
    monkeypatch.setattr(
        local,
        "_line_catalog",
        lambda plan, medium: dict(
            catalog_type="algebraic_software_fixture_not_atomic_data",
            line_ids=["software-boundary-a", "software-boundary-b"],
            line_centers_m=[1099.9e-9, 750.013e-9],
            wavelength_medium=medium,
            selection_review_status="software_fixture_only",
            atomic_sources=[],
        ),
    )
    built = local.build_local_line_dataset(config)
    assert built.payload["sample_count"] == 20 and built.payload["eligible_row_count"] == 0
    assert (built.arrays["local_feature_status"][:, :5] == "out_of_domain").all()
    assert np.isnan(built.arrays["local_rate_counts_s"][:, :5]).all()
    assert built.arrays["local_valid_mask"][:, 5:].all()
