"""Numerical fixtures test bookkeeping, not new atomic or experimental data."""

import json

import numpy as np
import pytest
from test_m1_workbench import _app, _call, _server

from arspectwin.simulate import m1_parameter_scan as scan
from arspectwin.simulate import m1_workbench as web


@pytest.mark.parametrize("axis", ["temperature", "column_density", "width", "exposure"])
def test_presets_change_exactly_one_factor_with_unit_exposure_elsewhere(axis):
    request = scan.M1ScanRequest(axis=axis)
    batch = web.M1WorkbenchBatch.model_validate(scan.scan_batch(request))
    scenarios = web._scenarios(batch)
    assert len(scenarios) == 3 and scenarios[0].scenario_id == "reference"
    field = scan.PRESETS[axis]["field"]
    for row in scenarios[1:]:
        values = row.model_dump()
        assert row.group == axis
        assert [k for k, v in values.items() if k.endswith("_factor") and v != 1] == [field]
        assert row.response_tilt_fraction is None and row.background_slope_fraction is None
        if axis != "exposure":
            assert row.exposure_factor == 1.0


def test_window_sum_rate_retains_negative_and_masked_slots():
    x = np.arange(7, dtype=float) * 1e-10 + 750e-9
    centers = np.asarray([x[3], 850e-9])
    counts = np.asarray([[1, 2, 3, 4, 5, 6, 7], [-1, -2, -3, -4, -5, -6, -7]], float)
    mask = np.ones_like(counts, dtype=bool)
    result = scan.window_response(x, counts, mask, np.asarray([0.5, 1.0]), centers, 1.1e-10)
    assert result[0][0]["sum_counts"] == 12 and result[0][0]["rate_counts_s"] == 24
    assert result[1][0]["rate_counts_s"] == -12  # Never clip or discard a finite row.
    assert result[0][1]["status"] == "outside_detector"
    mask[0, 3] = False
    result = scan.window_response(x, counts, mask, np.asarray([0.5, 1.0]), centers, 1.1e-10)
    assert result[0][0]["status"] == "incomplete_window"
    assert result[0][0]["rate_counts_s"] is None
    counts[1, 2] = np.nan
    result = scan.window_response(x, counts, mask, np.asarray([0.5, 1.0]), centers, 1.1e-10)
    assert result[1][0]["status"] == "nonfinite_window"


def test_exposure_only_linear_fixture_has_equal_count_rates():
    x = np.arange(7, dtype=float) * 1e-10 + 750e-9
    exposure = np.asarray([0.06, 0.1, 0.14])
    counts = exposure[:, None] * np.arange(1, 8)[None, :]
    rows = scan.window_response(x, counts, np.ones_like(counts, bool), exposure, x[3:4], 1.1e-10)
    np.testing.assert_allclose([r[0]["rate_counts_s"] for r in rows], 12, rtol=1e-14)


@pytest.mark.parametrize("seconds", [0.0, -1.0, np.nan])
def test_invalid_exposure_retains_null_window(seconds):
    x = np.arange(7, dtype=float) * 1e-10 + 750e-9
    rows = scan.window_response(
        x, np.ones((1, 7)), np.ones((1, 7), bool), np.asarray([seconds]), x[3:4], 1.1e-10
    )
    assert rows[0][0]["status"] == "invalid_exposure"
    assert rows[0][0]["sum_counts"] is None


def test_saved_diagnostic_is_run_once_and_detects_modified_csv(tmp_path, monkeypatch):
    job = tmp_path / "software-fixture"
    job.mkdir()
    x = np.linspace(749e-9, 752e-9, 31)
    counts = np.arange(31, dtype=float)[None, :]
    windows = scan.window_response(
        x, counts, np.ones_like(counts, bool), np.asarray([0.1]), np.asarray([750.5e-9])
    )
    record = dict(
        kind="cpu_ideal",
        case_index=0,
        wavelength_m=750.5e-9,
        reference_rate_ratio=1.0,
        **windows[0][0],
    )
    payload = dict(
        job_id=job.name,
        job_directory=str(job.resolve()),
        wavelength_medium="air",
        case_records=[dict(case_id="reference", exposure_s=0.1)],
        line_count=1,
        records=[record],
        source_bindings=[],
    )
    monkeypatch.setattr(
        scan,
        "build_scan_response",
        lambda p: (payload, dict(pixel_centers_m=x, cpu_expected_counts=counts)),
    )
    assert scan.save_scan_response(job)["status"] == "completed"
    root = job / scan.DIRECTORY
    assert scan.read_scan_response(root)["records"][0]["status"] == "ready"
    with pytest.raises(FileExistsError):
        scan.save_scan_response(job)
    with (root / "line-windows.csv").open("a", encoding="utf-8") as stream:
        stream.write("software tamper fixture\n")
    with pytest.raises(ValueError, match="hash mismatch"):
        scan.inspect_scan_response(root)


@pytest.mark.parametrize(
    "payload",
    [
        {"axis": "electron_temperature"},
        {"axis": "exposure", "values": [9]},
        {"axis": "width", "noisy_replicates": True},
    ],
)
def test_scan_rejects_unbounded_or_unknown_requests(tmp_path, monkeypatch, payload):
    with _server(_app(tmp_path, monkeypatch)) as server:
        assert _call(server, "/api/scans", method="POST", payload=payload)[0] == 422
        assert not list(server.app.jobs_directory.glob("web-*"))


def test_scan_admission_freezes_axis_and_response_failure_is_independent(tmp_path, monkeypatch):
    with _server(_app(tmp_path, monkeypatch)) as server:
        code, body, _ = _call(
            server, "/api/scans", method="POST", payload={"axis": "exposure", "random_seed": 42}
        )
        assert code == 202
        job = json.loads(body)["job_id"]
        server.app.wait_for_active(timeout=10)
        state = json.loads(_call(server, f"/api/jobs/{job}")[1])
        assert state["status"] == "completed"  # Software CPU fixture has no physical source lines.
        assert state["scan_response"]["status"] == "failed"
        assert state["web_submission"]["scan_request"]["axis"] == "exposure"
        assert state["web_submission"]["request_kind"] == "scan"
        assert state["summaries"]["simulation"]["status"] == "completed"
        assert _call(server, f"/api/jobs/{job}/scan-response")[0] == 409
