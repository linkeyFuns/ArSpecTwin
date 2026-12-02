"""File-backed M1 width states preserve non-identifiability and replay inputs."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
import test_m1_shape_confusion
import yaml
from test_m1_source_background_recovery import _source
from typer.testing import CliRunner

from arspectwin.atomic import file_sha256
from arspectwin.cli import app
from arspectwin.infer.m1_width_ablation_report import (
    build_m1_width_ablation_report,
    validate_m1_width_ablation_report,
    write_m1_width_ablation_report,
)


def test_control_report_replays_and_preserves_no_constraint(tmp_path: Path) -> None:
    source = _source(tmp_path)
    result = build_m1_width_ablation_report(source, source, [source], scenario_ids=("baseline",))
    assert len(result.rows) == 2
    fixed, missing = result.rows
    assert fixed.arm == "fixed_ilsf"
    assert fixed.status in {"recovered", "boundary_limited"}
    assert missing.arm == "no_constraint"
    assert missing.status == "not_identifiable"
    assert missing.fitted_ilsf_fwhm_m is None
    assert missing.successful_attempts == 0
    assert all(attempt.arm == "fixed_ilsf" for attempt in result.attempts)
    written = write_m1_width_ablation_report(result, tmp_path / "report")
    validated = validate_m1_width_ablation_report(written.directory)
    assert validated.row_count == 2
    assert validated.not_identifiable_count == 1
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m1_width_ablation_report(result, written.directory)
    payload = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert payload["schema_version"] == "1.0.0"
    assert payload["arm_order"] == ["fixed_ilsf", "no_constraint"]
    payload["rows"][1]["status"] = "recovered"
    written.manifest_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="identity is invalid"):
        validate_m1_width_ablation_report(written.directory)


def test_constraint_inputs_must_be_complete_and_reviewed(tmp_path: Path) -> None:
    source = _source(tmp_path)
    with pytest.raises(ValueError, match="all four independent-constraint inputs"):
        build_m1_width_ablation_report(
            source, source, [source], scenario_ids=("baseline",),
            constraint_snapshot_path=tmp_path / "missing.yaml",
        )
    with pytest.raises(FileNotFoundError):
        build_m1_width_ablation_report(
            source, source, [source], scenario_ids=("baseline",),
            constraint_snapshot_path=tmp_path / "missing.yaml",
            constraint_source_path=tmp_path / "missing.txt",
            ilsf_fwhm_bounds_m=(0.4e-9, 0.6e-9),
            source_unit_endpoint_directories=(source, source),
        )


def test_synthetic_review_contract_adds_third_arm_and_replays(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Test-only approval checks the software gate; it is not calibration evidence.
    original_inputs = test_m1_shape_confusion._inputs
    current_width_nm = 0.5

    def width_inputs(directory: Path) -> tuple[Path, Path, Path, Path]:
        paths = original_inputs(directory)
        instrument = yaml.safe_load(paths[3].read_text(encoding="utf-8"))
        instrument["ilsf_fwhm_nm"] = [current_width_nm, current_width_nm]
        paths[3].write_text(yaml.safe_dump(instrument), encoding="utf-8")
        return paths

    monkeypatch.setattr(test_m1_shape_confusion, "_inputs", width_inputs)
    sources = []
    for name, width_nm in (("lower", 0.4), ("nominal", 0.5), ("upper", 0.6)):
        current_width_nm = width_nm
        directory = tmp_path / name
        directory.mkdir()
        sources.append(_source(directory))
    lower, nominal, upper = sources
    calibration_source = tmp_path / "synthetic-width-contract.txt"
    calibration_source.write_text("synthetic test-only width contract\n", encoding="utf-8")
    snapshot = tmp_path / "synthetic-width-contract.yaml"
    snapshot.write_text(yaml.safe_dump({
        "schema_version": "1.0.0",
        "snapshot_id": "synthetic-width-report-test-only",
        "source_name": "test-only bytes, not an external calibration",
        "source_version": "test-only",
        "access_date": date(2026, 9, 28).isoformat(),
        "source_sha256": file_sha256(calibration_source).removeprefix("sha256:"),
        "license_status": "reviewed",
        "review_status": "approved",
        "reviewer": "synthetic-unit-test-only",
        "reviewed_at": datetime(2026, 9, 28, tzinfo=UTC).isoformat(),
        "instrument_model_id": "synthetic-preview-instrument-test-only",
        "wavelength_medium": "air",
        "wavelength_min_m": 650e-9,
        "wavelength_max_m": 670e-9,
        "ilsf_fwhm_m": 0.5e-9,
        "standard_uncertainty_m": 0.01e-9,
        "measurement_method": "synthetic contract test only",
        "independent_of_oes_fit": True,
        "applicability_statement": "Synthetic test-only fit coverage",
    }), encoding="utf-8")
    result = build_m1_width_ablation_report(
        nominal, nominal, [nominal], scenario_ids=("baseline",),
        constraint_snapshot_path=snapshot,
        constraint_source_path=calibration_source,
        ilsf_fwhm_bounds_m=(0.4e-9, 0.6e-9),
        source_unit_endpoint_directories=(lower, upper),
    )
    assert result.arms == ("fixed_ilsf", "independent_constraint", "no_constraint")
    assert [row.arm for row in result.rows] == list(result.arms)
    assert result.rows[1].status in {"recovered", "boundary_limited"}
    assert result.rows[1].constraint_chi_square is not None
    assert result.rows[2].status == "not_identifiable"
    written = write_m1_width_ablation_report(result, tmp_path / "three-arm-report")
    payload = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert payload["schema_version"] == "1.1.0"
    assert payload["rows"][1]["constraint_chi_square"] is not None
    assert validate_m1_width_ablation_report(written.directory).row_count == 3
    cli = CliRunner().invoke(app, [
        "simulate", "recover-m1-width-ablation", str(tmp_path / "cli-three-arm"),
        str(nominal), str(nominal), str(nominal),
        "--constraint-snapshot", str(snapshot),
        "--constraint-source", str(calibration_source),
        "--ilsf-lower-nm", "0.4", "--ilsf-upper-nm", "0.6",
        "--lower-endpoint-source", str(lower),
        "--upper-endpoint-source", str(upper),
    ])
    assert cli.exit_code == 0, cli.output
    assert validate_m1_width_ablation_report(tmp_path / "cli-three-arm").row_count == 27
    with pytest.raises(ValueError, match="endpoint does not match"):
        build_m1_width_ablation_report(
            nominal, nominal, [nominal], scenario_ids=("baseline",),
            constraint_snapshot_path=snapshot,
            constraint_source_path=calibration_source,
            ilsf_fwhm_bounds_m=(0.4e-9, 0.6e-9),
            source_unit_endpoint_directories=(upper, lower),
        )
