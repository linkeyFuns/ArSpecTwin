"""Native export contracts use explicit numerical fixtures, never fabricated atomic data."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import yaml
from scipy.constants import Boltzmann, elementary_charge
from test_m1_instrument_profiles import _profile_request, _synthetic_backend
from typer.testing import CliRunner

from arspectwin.atomic import file_sha256
from arspectwin.cli import app
from arspectwin.datasets import m1_instrument as data
from arspectwin.datasets.m1_learning import TARGET_NAMES
from arspectwin.simulate import m1_instrument_job as jobs


def _source(profile: str = "fixture-a", pixels: int = 5, job: str = "fixture-1"):
    x = 700e-9 + np.arange(pixels) * 1e-9
    edges = np.r_[x - 0.5e-9, x[-1] + 0.5e-9]
    cases = [
        dict(
            case_index=0,
            case_id="reference",
            group="reference",
            status="ready",
            truth_physical=[1.5, 1e10, 2e-11, 3e4, -0.0, 0.2],
            exposure_s=0.1,
        )
    ]
    samples = [
        dict(
            sample_index=i,
            case_index=0,
            case_id="reference",
            draw_index=i,
            noise_mode="off" if i == 0 else "shot_read",
            seed_entropy=[123, 0, i],
            status="sampled",
            error_type=None,
            error_message=None,
        )
        for i in range(2)
    ]
    counts = np.arange(2 * pixels, dtype=float).reshape(2, pixels) + 10
    arrays = dict(
        pixel_centers_m=x,
        sampled_counts=counts,
        sigma_counts=np.ones_like(counts),
        usable_mask=np.ones_like(counts, dtype=bool),
        saturated_mask=np.zeros_like(counts, dtype=bool),
        bad_pixel_mask=np.zeros(pixels, dtype=bool),
        cpu_expected_counts=counts[[0]],
        sample_case_index=np.zeros(2, dtype=np.int64),
    )
    instrument = dict(
        profile_id=profile,
        model_id="numerical-grid-fixture",
        pixel_count=pixels,
        wavelength_medium="air",
        simulation_assumption_only=True,
        instrument_config_sha256="software-fixture-" + profile,
        wavelength_bounds_m=[float(edges[0]), float(edges[-1])],
    )
    payload = dict(
        instrument_profile=instrument,
        parameter_order=list(data.PARAMETER_ORDER),
        case_records=cases,
        sample_records=samples,
        atomic_sources=[],
        selection_review_status="software_fixture_only",
    )
    return data.InstrumentSource(
        Path(job),
        job,
        "completed",
        None,
        payload,
        arrays,
        edges,
        "explicit-software-fixture-context",
    )


def _settings(**updates):
    return data.InstrumentDatasetSettings(
        dataset_id="software-contract", minimum_usable_pixels=2, **updates
    )


def test_native_grids_are_separate_and_targets_are_si_truth() -> None:
    first, second = _source(), _source("fixture-b", 8, "fixture-2")
    built = data.assemble_instrument_dataset(_settings(), [first, second])
    assert built.payload["source_binding"] == "in_memory_unbound"
    assert built.payload["sample_count"] == 4 and len(built.domains) == 2
    assert built.domains["fixture-a"]["spectra_counts"].shape == (2, 5)
    assert built.domains["fixture-b"]["spectra_counts"].shape == (2, 8)
    np.testing.assert_array_equal(
        built.domains["fixture-a"]["spectra_counts"], first.arrays["sampled_counts"]
    )
    a = built.domains["fixture-a"]
    assert a["targets_SI"][0, 0] == pytest.approx(1.5 * elementary_charge / Boltzmann)
    assert built.payload["target_names"] == list(TARGET_NAMES)
    rows = built.payload["sample_records"]
    assert len({r["source_physical_group"] for r in rows}) == 1
    assert {r["split"] for r in rows} == {"development"}
    assert built.payload["evaluation_ready"] is False


def test_exposure_and_signed_zero_aliases_keep_one_physical_group() -> None:
    first, second = _source(), _source(job="fixture-2")
    second.payload["case_records"][0]["exposure_s"] = 0.2
    second.payload["case_records"][0]["truth_physical"][4] = 0.0
    second.arrays["sampled_counts"] *= 2
    second.arrays["cpu_expected_counts"] *= 2
    built = data.assemble_instrument_dataset(_settings(), [first, second])
    assert len({r["source_physical_group"] for r in built.payload["sample_records"]}) == 1
    assert all(r["duplicate_of_sample_index"] is None for r in built.payload["sample_records"])


def test_repeated_realization_is_preserved_but_not_double_counted() -> None:
    built = data.assemble_instrument_dataset(_settings(), [_source(), _source(job="fixture-2")])
    rows = built.payload["sample_records"]
    assert len(rows) == 4
    assert [r["duplicate_of_sample_index"] for r in rows] == [None, None, 0, 1]
    assert [r["eligibility_reason"] for r in rows] == [
        "noise_off_reference",
        "eligible",
        "noise_off_reference",
        "duplicate_observation",
    ]
    assert built.domains["fixture-a"]["eligible_for_model"].sum() == 1


def test_same_realization_cannot_claim_different_saved_counts() -> None:
    other = _source(job="fixture-2")
    other.arrays["sampled_counts"][1, 2] += 1
    with pytest.raises(ValueError, match="realization"):
        data.assemble_instrument_dataset(_settings(), [_source(), other])


@pytest.mark.parametrize("kind", ["sample", "case", "job"])
def test_failed_slots_keep_truth_and_nan_arrays(kind: str) -> None:
    source = _source()
    if kind in {"case", "job"}:
        source.payload["case_records"][0]["status"] = "model_failed"
        source.arrays["cpu_expected_counts"][:] = np.nan
    if kind == "job":
        source = data.InstrumentSource(
            source.job_directory,
            source.job_id,
            "failed",
            {"type": "ValueError", "message": "software injected failure"},
            source.payload,
            source.arrays,
            source.pixel_edges_m,
            source.context_id,
        )
    indices = [1] if kind == "sample" else [0, 1]
    for i in indices:
        source.payload["sample_records"][i]["status"] = (
            "sample_failed" if kind == "sample" else "source_failed"
        )
        source.arrays["sampled_counts"][i] = np.nan
        source.arrays["sigma_counts"][i] = np.nan
        source.arrays["usable_mask"][i] = False
    built = data.assemble_instrument_dataset(_settings(include_noise_off=True), [source])
    assert len(built.payload["sample_records"]) == 2
    assert np.isfinite(built.domains["fixture-a"]["targets_SI"]).all()
    for i in indices:
        assert built.payload["sample_records"][i]["eligibility_reason"] == "source_failed"
        assert np.isnan(built.domains["fixture-a"]["spectra_counts"][i]).all()


def test_masks_and_negative_values_are_retained_and_view_is_safe() -> None:
    source = _source()
    source.arrays["sampled_counts"][1, 0] = -2
    source.arrays["saturated_mask"][1, 2] = True
    source.arrays["usable_mask"][1, 2] = False
    source.arrays["bad_pixel_mask"][4] = True
    source.arrays["usable_mask"][:, 4] = False
    built = data.assemble_instrument_dataset(_settings(), [source])
    view = data.InstrumentDataset(built.payload, built.domains).view(
        "fixture-a", eligible_only=True
    )
    assert view.raw_counts.shape == (1, 5) and view.raw_counts[0, 0] == -2
    assert view.spectra_counts[0, 2] == 0 and not view.feature_mask[0, 2]
    assert view.raw_counts[0, 2] != 0
    np.testing.assert_array_equal(view.rate_counts_s, view.spectra_counts / 0.1)
    view.raw_counts[:] = 0
    assert built.domains["fixture-a"]["spectra_counts"][1, 0] == -2


@pytest.mark.parametrize("kind", ["grid", "medium", "context", "mapping", "mask", "truth"])
def test_incompatible_context_and_corrupt_axes_are_rejected(kind: str) -> None:
    first, other = _source(), _source(job="fixture-2")
    if kind == "grid":
        other.arrays["pixel_centers_m"][0] += 0.1e-9
    elif kind == "medium":
        other.payload["instrument_profile"]["wavelength_medium"] = "vacuum"
    elif kind == "context":
        other = data.InstrumentSource(
            other.job_directory,
            other.job_id,
            other.job_status,
            other.job_error,
            other.payload,
            other.arrays,
            other.pixel_edges_m,
            "different-context",
        )
    elif kind == "mapping":
        other.payload["sample_records"][0]["case_index"] = 99
    elif kind == "mask":
        other.arrays["usable_mask"] = np.ones((2, 5), dtype=np.int64)
    else:
        other.payload["case_records"][0]["truth_physical"][0] = np.nan
    with pytest.raises(ValueError):
        data.assemble_instrument_dataset(_settings(), [first, other])


def test_future_partition_audit_rejects_cross_instrument_leakage() -> None:
    rows = data.assemble_instrument_dataset(
        _settings(), [_source(), _source("fixture-b", 8, "fixture-2")]
    ).payload["sample_records"]
    data.check_group_partitions(rows, {i: "train" for i in range(4)})
    with pytest.raises(ValueError, match="group"):
        data.check_group_partitions(rows, {0: "train", 1: "train", 2: "test", 3: "test"})
    with pytest.raises(ValueError, match="inventory"):
        data.check_group_partitions(rows, {0: "train"})


def _file_config(tmp_path: Path, monkeypatch, *, terminal_failed: bool = False):
    origin = _profile_request(tmp_path)
    parent = tmp_path / "software-fixture-parent/m1-simulation-demo.manifest.json"
    payload = json.loads(parent.read_text("utf-8"))
    payload["case_records"] = [
        dict(case_id="control", status="ready", truth_physical=[1.0, 1.0, 1e-11, 0.0, 0.0, 0.0])
    ]
    parent.write_text(json.dumps(payload), encoding="utf-8")
    root = jobs.submit_instrument_job(origin, tmp_path / "source-job")
    _synthetic_backend(monkeypatch)
    if terminal_failed:

        def fail(root):
            raise ValueError("injected software job failure")

        monkeypatch.setattr(jobs, "build_instrument_sweep", fail)
    jobs.run_instrument_job(root)
    # This synthetic parent has no atomic records; never claim it as physical evidence.
    monkeypatch.setattr(data, "_source_context", lambda spec: "software-fixture-context")
    config = tmp_path / "dataset.yaml"
    config.write_text(
        yaml.safe_dump(
            dict(
                schema_version="1.0.0",
                dataset_id="file-contract",
                job_directories=[root.name],
                minimum_usable_pixels=2,
            )
        ),
        encoding="utf-8",
    )
    return config, root


@pytest.mark.parametrize("failed", [False, True])
def test_file_export_load_replay_no_rerun_and_run_once(tmp_path: Path, monkeypatch, failed) -> None:
    config, source = _file_config(tmp_path, monkeypatch, terminal_failed=failed)
    before = {p: p.read_bytes() for p in source.rglob("*") if p.is_file()}
    monkeypatch.setattr(jobs, "run_instrument_job", lambda root: pytest.fail("export reran CPU"))
    destination = tmp_path / "dataset"
    data.export_instrument_dataset(config, destination)
    dataset = data.load_instrument_dataset(destination)
    assert dataset.payload["sample_count"] == 2
    view = dataset.view("sampling-4096")
    assert view.raw_counts.shape == (2, 4096)
    if failed:
        assert np.isnan(view.raw_counts).all()
        assert not dataset.domains["sampling-4096"]["eligible_for_model"].any()
        assert dataset.payload["jobs"][0]["status"] == "failed"
    assert before == {p: p.read_bytes() for p in source.rglob("*") if p.is_file()}
    with pytest.raises(FileExistsError):
        data.export_instrument_dataset(config, destination)
    assert b"\r\r\n" not in (destination / "sample-index.csv").read_bytes()


def test_rehashed_output_tamper_is_caught_by_source_replay(tmp_path: Path, monkeypatch) -> None:
    config, _ = _file_config(tmp_path, monkeypatch)
    root = data.export_instrument_dataset(config, tmp_path / "dataset")
    path = root / "domains/sampling-4096.npz"
    with np.load(path, allow_pickle=False) as saved:
        arrays = {k: saved[k].copy() for k in saved.files}
    arrays["spectra_counts"][0, 0] += 1
    np.savez_compressed(path, **arrays)
    manifest = root / data.MANIFEST
    payload = json.loads(manifest.read_text("utf-8"))
    payload["output_hashes"]["domains/sampling-4096.npz"] = file_sha256(path)
    manifest.write_bytes(data._canonical(payload) + b"\n")
    state = json.loads((root / data.STATE).read_text("utf-8"))
    state.update(manifest_sha256=file_sha256(manifest), artifacts=data._inventory(root))
    data._write_state(root, state)
    with pytest.raises(ValueError, match="replay"):
        data.validate_instrument_dataset(root)


def test_partial_export_failure_is_preserved(tmp_path: Path, monkeypatch) -> None:
    config, _ = _file_config(tmp_path, monkeypatch)
    built = data.build_instrument_dataset(config)

    def fail(*args, **kwargs):
        raise OSError("injected software write failure")

    monkeypatch.setattr(data.np, "savez_compressed", fail)
    root = tmp_path / "partial-dataset"
    with pytest.raises(OSError, match="write failure"):
        data.write_instrument_dataset(built, root)
    state = data.inspect_instrument_dataset(root)
    assert state["status"] == "failed" and state["error"]["type"] == "OSError"
    assert root.exists()
    with pytest.raises(FileExistsError):
        data.write_instrument_dataset(built, root)


def test_nearby_truth_is_not_rounded_into_same_group() -> None:
    first, other = _source(), _source(job="fixture-2")
    other.payload["case_records"][0]["truth_physical"][0] = np.nextafter(1.5, 2.0).item()
    built = data.assemble_instrument_dataset(_settings(), [first, other])
    assert built.payload["physical_group_count"] == 2


def test_different_domains_cannot_mix_wavelength_media() -> None:
    other = _source("fixture-b", 8, "fixture-2")
    other.payload["instrument_profile"]["wavelength_medium"] = "vacuum"
    with pytest.raises(ValueError, match="medium"):
        data.assemble_instrument_dataset(_settings(), [_source(), other])


def test_source_drift_and_input_overlap_do_not_overwrite(tmp_path: Path, monkeypatch) -> None:
    config, source = _file_config(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="overlap"):
        data.export_instrument_dataset(config, source / "dataset")
    built = data.build_instrument_dataset(config)
    with pytest.raises(ValueError, match="overlap"):
        data.write_instrument_dataset(built, source / "dataset")
    assert not (source / "dataset").exists()
    root = data.export_instrument_dataset(config, tmp_path / "dataset")
    marker = tmp_path / "software-fixture-parent/software-fixture.txt"
    marker.write_text("drifted software fixture\n", encoding="utf-8")
    with pytest.raises(ValueError, match="source"):
        data.validate_instrument_dataset(root)


def test_config_rejects_duplicate_paths_and_live_jobs(tmp_path: Path, monkeypatch) -> None:
    config, source = _file_config(tmp_path, monkeypatch)
    raw = yaml.safe_load(config.read_text("utf-8"))
    raw["job_directories"] = [source.name, "./" + source.name]
    config.write_text(yaml.safe_dump(raw), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate"):
        data.export_instrument_dataset(config, tmp_path / "dataset")
    (tmp_path / "queued-input").mkdir()
    queued = jobs.submit_instrument_job(
        _profile_request(tmp_path / "queued-input"), tmp_path / "queued"
    )
    raw["job_directories"] = [str(queued)]
    config.write_text(yaml.safe_dump(raw), encoding="utf-8")
    with pytest.raises(ValueError, match="terminal"):
        data.export_instrument_dataset(config, tmp_path / "dataset")


def test_unbound_memory_build_cannot_be_written_as_verified(tmp_path: Path) -> None:
    built = data.assemble_instrument_dataset(_settings(), [_source()])
    with pytest.raises(ValueError, match="bound"):
        data.write_instrument_dataset(built, tmp_path / "dataset")


def test_cli_export_and_validate(tmp_path: Path, monkeypatch) -> None:
    config, _ = _file_config(tmp_path, monkeypatch)
    root = tmp_path / "dataset"
    runner = CliRunner()
    result = runner.invoke(
        app, ["simulate", "export-m1-instrument-dataset", str(root), str(config)]
    )
    assert result.exit_code == 0, result.output
    result = runner.invoke(app, ["simulate", "validate-m1-instrument-dataset", str(root)])
    assert result.exit_code == 0 and "no fresh generation" in result.output
