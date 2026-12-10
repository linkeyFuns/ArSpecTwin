"""Exercise the wavelength export and comparison entry points using synthetic counts."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from arspectwin.atomic.io import file_sha256
from arspectwin.cli import app
from arspectwin.experiment.sr430 import (
    SR430ReplaySources,
    compare_sr430_raw_counts,
    load_sr430_wavelength_scan,
)

_SCAN = """\
# 波长扫描（光谱）  grating=2
# start=811.0000 stop=811.0200 step=0.0200 nrec=8
# T_BIN=0.00032768s window=0.335544s nbins=1024 bg_mode=scan grating_req=2
wavelength_nm,cps,cps_bg_sub,total_counts,peak_bin,peak_bin_idx,nrec,elapsed_s,cps_sigma
811.0000,3051.8,2900.0,1024,6,9,1,30.0,95.4
811.0200,3051.8,2900.0,2048,8,9,2,45.0,67.4
# ok=2 fail=0 skip=0 total_elapsed_s=45.0 aborted=0 terminated=0
# nrec_req=8 nrec_got=1,2
"""


@pytest.fixture
def scan_csv(tmp_path: Path) -> Path:
    path = tmp_path / "synthetic-scan.csv"
    path.write_text(_SCAN, encoding="utf-8")
    return path


@pytest.fixture
def prediction_json(tmp_path: Path, scan_csv: Path) -> Path:
    sources = {}
    for role in SR430ReplaySources.model_fields:
        source = tmp_path / f"{role}.txt"
        source.write_text(f"Synthetic test fixture for {role}\n", encoding="utf-8")
        sources[role] = {"path": source.name, "sha256": file_sha256(source)}
    path = tmp_path / "prediction.json"
    path.write_text(json.dumps({
        "schema_version": "sr430-raw-count-prediction/1",
        "observation_sha256": file_sha256(scan_csv),
        "model_commit": "a" * 40,
        "grating": 2,
        "wavelength_medium": "air",
        "count_basis": "raw_total_including_dark",
        "sources": sources,
        "points": [
            {"setpoint_nm": 811.0, "live_time_s": 0.33554432, "expected_counts": 1022.5},
            {"setpoint_nm": 811.02, "live_time_s": 0.67108864, "expected_counts": 2050.0},
        ],
    }), encoding="utf-8")
    return path


def test_raw_counts_use_acquired_windows_instead_of_elapsed_or_requested_time(
    scan_csv: Path,
) -> None:
    scan = load_sr430_wavelength_scan(scan_csv)
    assert scan.source_sha256 == file_sha256(scan_csv)
    assert scan.background_mode == "scan"
    assert scan.recorded_grating == 2
    assert [point.acquired_windows for point in scan.points] == [1, 2]
    assert [point.live_time_s for point in scan.points] == [0.33554432, 0.67108864]
    assert [point.total_counts for point in scan.points] == [1024, 2048]


@pytest.mark.parametrize(("original", "changed", "message"), [
    ("3051.8,2900.0,1024", "2900.0,2900.0,1024", "raw cps disagrees"),
    ("aborted=0", "aborted=1", "incomplete acquisition"),
    ("ok=2", "ok=3", "footer point count"),
    ("wavelength_nm,cps,cps_bg_sub,total_counts", "line_idx,wavelength_nm,cps,total_counts",
     "with per-point nrec"),
    ("grating_req=2", "grating_req=1", "differs from the requested grating"),
    ("811.0200,3051.8", "811.0000,3051.8", "strictly increasing"),
])
def test_rejects_invalid_raw_export(
    scan_csv: Path, original: str, changed: str, message: str,
) -> None:
    scan_csv.write_text(_SCAN.replace(original, changed), encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        load_sr430_wavelength_scan(scan_csv)


def test_cli_persists_source_bound_residuals_without_overwriting(
    tmp_path: Path, scan_csv: Path, prediction_json: Path,
) -> None:
    runner = CliRunner()
    inspect = runner.invoke(app, ["experiment", "inspect-sr430-scan", str(scan_csv)])
    assert inspect.exit_code == 0, inspect.output
    assert json.loads(inspect.output)["points"][1]["total_counts"] == 2048
    report = tmp_path / "comparison.json"
    command = [
        "experiment", "compare-sr430-counts", str(scan_csv), str(prediction_json),
        "--output", str(report),
    ]
    result = runner.invoke(app, command)
    assert result.exit_code == 0, result.output
    report_bytes = report.read_bytes()
    payload = json.loads(report_bytes)
    assert payload["observation_sha256"] == file_sha256(scan_csv)
    assert payload["prediction_sha256"] == file_sha256(prediction_json)
    assert payload["scientific_review"] == "not_evaluated"
    assert payload["source_hashes"]["dark"] == file_sha256(tmp_path / "dark.txt")
    assert [row["predicted_minus_observed_counts"] for row in payload["points"]] == [-1.5, 2.0]
    assert payload["points"][0]["observed_poisson_sigma_counts"] == 32.0
    assert runner.invoke(app, command).exit_code == 1
    assert report.read_bytes() == report_bytes


@pytest.mark.parametrize(("field", "value", "message"), [
    ("setpoint_nm", 811.001, "setpoint differs"),
    ("live_time_s", 30.0, "live time differs"),
    ("expected_counts", -1, "greater than or equal"),
])
def test_prediction_must_match_scan_axis_exposure_and_count_basis(
    scan_csv: Path, prediction_json: Path, field: str, value: float, message: str,
) -> None:
    payload = json.loads(prediction_json.read_text(encoding="utf-8"))
    payload["points"][0][field] = value
    prediction_json.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        compare_sr430_raw_counts(scan_csv, prediction_json)


def test_comparison_rejects_source_hash_drift(
    tmp_path: Path, scan_csv: Path, prediction_json: Path,
) -> None:
    (tmp_path / "spectral_response.txt").write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256 hash mismatch"):
        compare_sr430_raw_counts(scan_csv, prediction_json)


def test_comparison_requires_quality_review_for_saturated_rows(
    scan_csv: Path, prediction_json: Path,
) -> None:
    scan_csv.write_text(_SCAN + "# saturated=1 nm=811.0000\n", encoding="utf-8")
    payload = json.loads(prediction_json.read_text(encoding="utf-8"))
    payload["observation_sha256"] = file_sha256(scan_csv)
    prediction_json.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="saturated counts"):
        compare_sr430_raw_counts(scan_csv, prediction_json)


def test_comparison_preserves_acquisition_qc_status(
    scan_csv: Path, prediction_json: Path,
) -> None:
    scan_csv.write_text(_SCAN + "# qc_flags=811.0200:1\n", encoding="utf-8")
    payload = json.loads(prediction_json.read_text(encoding="utf-8"))
    payload["observation_sha256"] = file_sha256(scan_csv)
    prediction_json.write_text(json.dumps(payload), encoding="utf-8")
    assert compare_sr430_raw_counts(scan_csv, prediction_json).qc_flags_reported
