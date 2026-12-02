from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pytest
import yaml
from typer.testing import CliRunner

from arspectwin.cli import app
from arspectwin.infer.experimental_rehearsal_files import (
    load_m1_rehearsal_file_config,
    load_m1_rehearsal_numeric_inputs,
)


def _asset(path: Path, root: Path) -> dict[str, str]:
    return {
        "relative_path": path.relative_to(root).as_posix(),
        "sha256": "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def _config_payload(root: Path) -> dict[str, object]:
    setup = root / "setup.yaml"
    setup.write_text("synthetic software test only\n", encoding="utf-8")
    reference = _asset(setup, root)
    grid = root / "grid.csv"
    grid.write_text("wavelength_m\n6.4e-7\n6.5e-7\n6.6e-7\n", encoding="utf-8")
    trials = root / "trials.csv"
    trials.write_text(
        "ln_excitation_temperature_eV,ln_total_upper_column_density_m2,"
        "ln_intrinsic_gaussian_sigma_m\n0,16,-23\n",
        encoding="utf-8",
    )
    return {
        "schema_version": "1.0.0",
        "run_id": "synthetic-file-rehearsal-test-only",
        "review_policy": "approved_only",
        "raw_data_root_relative_path": "raw",
        "intake_manifest": reference,
        "intake_report": reference,
        "preprocessing_config": reference,
        "instrument_compile_config": reference,
        "detector_electronics_snapshot": reference,
        "detector_electronics_source": reference,
        "atomic_snapshot": reference,
        "line_selection": reference,
        "intrinsic_lorentz_hwhm_m": 0.0,
        "measurements": [
            {
                "measurement_id": "synthetic-m1",
                "source_grid_csv": _asset(grid, root),
                "log_parameter_trials_csv": _asset(trials, root),
            }
        ],
    }


def _write_config(root: Path, payload: dict[str, object]) -> Path:
    path = root / "run.yaml"
    path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    return path


def test_file_rehearsal_loads_hashed_numeric_inputs(tmp_path: Path) -> None:
    payload = _config_payload(tmp_path)
    loaded = load_m1_rehearsal_file_config(_write_config(tmp_path, payload))
    grids, candidates, blocks = load_m1_rehearsal_numeric_inputs(loaded, bundle_root=tmp_path)
    assert not blocks
    assert grids["synthetic-m1"].tolist() == [6.4e-7, 6.5e-7, 6.6e-7]
    assert candidates["synthetic-m1"][0].tolist() == [0.0, 16.0, -23.0]


def test_file_rehearsal_retains_stale_trial_file_per_measurement(tmp_path: Path) -> None:
    payload = _config_payload(tmp_path)
    loaded = load_m1_rehearsal_file_config(_write_config(tmp_path, payload))
    (tmp_path / "trials.csv").write_text("changed synthetic trial file\n", encoding="utf-8")
    grids, candidates, blocks = load_m1_rehearsal_numeric_inputs(loaded, bundle_root=tmp_path)
    assert "synthetic-m1" in grids
    assert "synthetic-m1" not in candidates
    assert blocks["synthetic-m1"][0] == "trial_candidate_file_error"
    assert "hash" in blocks["synthetic-m1"][1]


def test_file_rehearsal_rejects_escape_path_and_duplicate_measurement(tmp_path: Path) -> None:
    payload = _config_payload(tmp_path)
    payload["measurements"] = [payload["measurements"][0]] * 2  # type: ignore[index]
    with pytest.raises(ValueError, match="duplicate measurement"):
        load_m1_rehearsal_file_config(_write_config(tmp_path, payload))
    payload = _config_payload(tmp_path)
    payload["atomic_snapshot"] = {
        "relative_path": "../outside.yaml",
        "sha256": "sha256:" + "a" * 64,
    }
    loaded = load_m1_rehearsal_file_config(_write_config(tmp_path, payload))
    from arspectwin.infer.experimental_rehearsal_files import resolve_hashed_asset

    with pytest.raises(ValueError, match="confined"):
        resolve_hashed_asset(loaded.config.atomic_snapshot, bundle_root=tmp_path)


def test_file_rehearsal_command_is_registered() -> None:
    result = CliRunner().invoke(app, ["experiment", "run-m1-rehearsal", "--help"])
    assert result.exit_code == 0
    assert "run-m1-rehearsal" in result.output


def test_file_rehearsal_command_preserves_pending_review_from_real_file_chain(
    tmp_path: Path,
) -> None:
    from test_experimental_instrument_context import _config, _electronics, _m1_atomic_and_selection
    from test_experimental_observation_adapter import _build_intake

    manifest_path, report_path, _raw_root = _build_intake(tmp_path, approved=False)
    atomic, selection_path = _m1_atomic_and_selection(tmp_path)
    source_path = tmp_path / "electronics-source.txt"
    source_path.write_text("synthetic unit-test electronics evidence\n", encoding="utf-8")
    electronics_path = tmp_path / "electronics.yaml"
    electronics_path.write_text(
        yaml.safe_dump(_electronics(source_path, approved=False).snapshot.model_dump(mode="json")),
        encoding="utf-8",
    )
    instrument_path = tmp_path / "instrument-compile.yaml"
    instrument_path.write_text(
        yaml.safe_dump(_config(require_approval=False).model_dump(mode="json")),
        encoding="utf-8",
    )
    preprocessing_path = tmp_path / "preprocessing.yaml"
    preprocessing_path.write_text(
        yaml.safe_dump(
            {
                "schema_version": "1.0.0",
                "preprocessing_id": "synthetic-file-preprocessing-test-only",
                "review_status": "synthetic_test_only",
                "dark_subtraction_enabled": True,
                "dark_match_requirement": "same_exposure_and_detector_settings",
                "negative_corrected_counts_policy": "retain",
                "uncertainty_mode": "unavailable",
            }
        ),
        encoding="utf-8",
    )
    payload = _config_payload(tmp_path)
    payload.update(
        {
            "intake_manifest": _asset(manifest_path, tmp_path),
            "intake_report": _asset(report_path, tmp_path),
            "preprocessing_config": _asset(preprocessing_path, tmp_path),
            "instrument_compile_config": _asset(instrument_path, tmp_path),
            "detector_electronics_snapshot": _asset(electronics_path, tmp_path),
            "detector_electronics_source": _asset(source_path, tmp_path),
            "atomic_snapshot": _asset(atomic.path, tmp_path),
            "line_selection": _asset(selection_path, tmp_path),
        }
    )
    result = CliRunner().invoke(
        app,
        ["experiment", "run-m1-rehearsal", str(_write_config(tmp_path, payload)), str(tmp_path)],
    )
    assert result.exit_code == 2
    assert "measurements: 1; evaluated: 0; blocked: 1" in result.output
    assert "upstream_preprocessing_blocked" in result.output
    assert "human_review_not_approved" in result.output


def test_file_rehearsal_command_runs_approved_synthetic_raw_comparison(
    tmp_path: Path,
) -> None:
    from test_experimental_instrument_context import _electronics, _m1_atomic_and_selection
    from test_experimental_observation_adapter import _build_intake

    from arspectwin.experiment import (
        inspect_experiment_intake,
        load_experiment_intake_manifest,
        write_experiment_intake_report,
    )

    manifest_path, _old_report_path, raw_root = _build_intake(tmp_path, approved=True)
    for name, header, rows in (
        (
            "ilsf.csv",
            "wavelength_m,ilsf_fwhm_m,ilsf_lorentz_fraction",
            ("6.45e-7,5e-10,0.1", "6.75e-7,5.1e-10,0.2"),
        ),
        (
            "response.csv",
            "wavelength_m,relative_response,relative_standard_uncertainty",
            ("6.45e-7,0.8,0.02", "6.75e-7,0.9,0.03"),
        ),
    ):
        (raw_root / name).write_text(header + "\n" + "\n".join(rows) + "\n", encoding="utf-8")
    manifest_payload = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    for item in manifest_payload["files"]:
        if item["relative_path"] in ("ilsf.csv", "response.csv"):
            item["sha256"] = _asset(raw_root / item["relative_path"], raw_root)["sha256"]
    manifest_path.write_text(yaml.safe_dump(manifest_payload, sort_keys=False), encoding="utf-8")
    new_report = inspect_experiment_intake(
        load_experiment_intake_manifest(manifest_path), data_root=raw_root
    )
    assert new_report.status == "approved"
    report_path = tmp_path / "approved-intake-report.json"
    write_experiment_intake_report(new_report, report_path)

    atomic, selection_path = _m1_atomic_and_selection(tmp_path)
    source_path = tmp_path / "electronics-source.txt"
    source_path.write_text("synthetic unit-test electronics evidence\n", encoding="utf-8")
    electronics_path = tmp_path / "electronics.yaml"
    electronics_path.write_text(
        yaml.safe_dump(_electronics(source_path).snapshot.model_dump(mode="json")),
        encoding="utf-8",
    )
    instrument_path = tmp_path / "instrument-compile.yaml"
    instrument_path.write_text(
        yaml.safe_dump(
            {
                "schema_version": "1.0.0",
                "compilation_id": "synthetic-file-compilation-test-only",
                "review_status": "synthetic_test_only",
                "electronics_snapshot_sha256": _asset(electronics_path, tmp_path)["sha256"][7:],
                "pixel_edge_method": "center_midpoint_linear_endpoint",
                "require_scientific_approval": True,
            }
        ),
        encoding="utf-8",
    )
    preprocessing_path = tmp_path / "preprocessing.yaml"
    preprocessing_path.write_text(
        yaml.safe_dump(
            {
                "schema_version": "1.0.0",
                "preprocessing_id": "synthetic-file-preprocessing-test-only",
                "review_status": "synthetic_test_only",
                "dark_subtraction_enabled": True,
                "dark_match_requirement": "same_exposure_and_detector_settings",
                "negative_corrected_counts_policy": "retain",
                "uncertainty_mode": "unavailable",
            }
        ),
        encoding="utf-8",
    )
    payload = _config_payload(tmp_path)
    grid_path = tmp_path / "grid.csv"
    grid_path.write_text(
        "wavelength_m\n" + "\n".join(f"{value:.17g}" for value in np.linspace(645e-9, 675e-9, 301))
        + "\n",
        encoding="utf-8",
    )
    trials_path = tmp_path / "trials.csv"
    trials_path.write_text(
        "ln_excitation_temperature_eV,ln_total_upper_column_density_m2,"
        "ln_intrinsic_gaussian_sigma_m\n"
        + ",".join(f"{value:.17g}" for value in np.log([1.0, 1e7, 0.05e-9])) + "\n",
        encoding="utf-8",
    )
    payload["measurements"] = [{
        "measurement_id": "synthetic-measurement-test-only",
        "source_grid_csv": _asset(grid_path, tmp_path),
        "log_parameter_trials_csv": _asset(trials_path, tmp_path),
    }]
    payload.update({
        "intake_manifest": _asset(manifest_path, tmp_path),
        "intake_report": _asset(report_path, tmp_path),
        "preprocessing_config": _asset(preprocessing_path, tmp_path),
        "instrument_compile_config": _asset(instrument_path, tmp_path),
        "detector_electronics_snapshot": _asset(electronics_path, tmp_path),
        "detector_electronics_source": _asset(source_path, tmp_path),
        "atomic_snapshot": _asset(atomic.path, tmp_path),
        "line_selection": _asset(selection_path, tmp_path),
    })
    result = CliRunner().invoke(
        app,
        ["experiment", "run-m1-rehearsal", str(_write_config(tmp_path, payload)), str(tmp_path)],
    )
    assert result.exit_code == 0, result.output
    assert "measurements: 1; evaluated: 1; blocked: 0" in result.output
    assert "raw compared: 1" in result.output
    assert "weighted: 0" in result.output
    trials_path.write_text("changed synthetic test trial file\n", encoding="utf-8")
    stale = CliRunner().invoke(
        app,
        ["experiment", "run-m1-rehearsal", str(tmp_path / "run.yaml"), str(tmp_path)],
    )
    assert stale.exit_code == 2
    assert "trial_candidate_file_error" in stale.output
    assert "measurements: 1; evaluated: 0; blocked: 1" in stale.output
