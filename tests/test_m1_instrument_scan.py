"""Synthetic window/admission fixtures; no invented atomic or calibration data."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from test_m1_instrument_profiles import _multi_app
from test_m1_workbench import _call, _server

from arspectwin.simulate import m1_instrument_job as jobs
from arspectwin.simulate import m1_instrument_scan as scan
from arspectwin.simulate import m1_parameter_scan as golden


def _windows() -> tuple[dict, dict, list[dict], np.ndarray]:
    x = 750e-9 + np.arange(21) * 1e-10
    exposures = np.asarray([0.1, 0.06, 0.14])
    ideal = exposures[:, None] * np.arange(1, 22)[None, :]
    samples = np.repeat(ideal, 2, axis=0)
    cases = [
        dict(case_index=i, case_id=name, exposure_s=float(e), status="ready")
        for i, (name, e) in enumerate(
            zip(("reference", "case_001", "case_002"), exposures, strict=True)
        )
    ]
    records = [
        dict(
            sample_index=i,
            case_index=i // 2,
            case_id=cases[i // 2]["case_id"],
            draw_index=i % 2,
            noise_mode="off" if i % 2 == 0 else "shot_read",
            status="sampled",
        )
        for i in range(6)
    ]
    arrays = dict(
        pixel_centers_m=x,
        cpu_expected_counts=ideal,
        sampled_counts=samples,
        bad_pixel_mask=np.zeros(21, bool),
        usable_mask=np.ones((6, 21), bool),
    )
    lines = [
        dict(transition_id="software-window-fixture", wavelength_m=x[10], wavelength_medium="air")
    ]
    edges = np.concatenate((x - 0.5e-10, [x[-1] + 0.5e-10]))
    return dict(case_records=cases, sample_records=records), arrays, lines, edges


def test_native_windows_match_golden_and_exposure_rate_is_invariant() -> None:
    payload, arrays, lines, edges = _windows()
    rows = scan.native_window_records(payload, arrays, lines, edges)
    assert len(rows) == 9
    expected = golden.window_response(
        arrays["pixel_centers_m"],
        arrays["cpu_expected_counts"],
        np.ones_like(arrays["cpu_expected_counts"], bool),
        np.asarray([0.1, 0.06, 0.14]),
        np.asarray([lines[0]["wavelength_m"]]),
    )
    for i, row in enumerate(rows[:3]):
        for field in ("status", "sum_counts", "rate_counts_s", "pixel_count"):
            assert row[field] == expected[i][0][field]
        assert row["reference_rate_ratio"] == pytest.approx(1.0, rel=1e-14)
        assert row["native_lower_m"] < row["native_upper_m"]
        assert row["native_upper_m"] - row["native_lower_m"] == pytest.approx(
            row["pixel_count"] * row["pixel_width_m"], rel=1e-11
        )


@pytest.mark.parametrize("kind", ["masked", "nonfinite", "upstream", "outside", "zero-ref"])
def test_unavailable_and_failed_windows_keep_all_slots(kind: str) -> None:
    payload, arrays, lines, edges = _windows()
    if kind == "masked":
        arrays["usable_mask"][1, 10] = False
    elif kind == "nonfinite":
        arrays["sampled_counts"][1, 10] = np.nan
    elif kind == "upstream":
        payload["sample_records"][1]["status"] = "source_failed"
    elif kind == "outside":
        lines[0]["wavelength_m"] = 900e-9
    else:
        arrays["cpu_expected_counts"][0] = 0
    rows = scan.native_window_records(payload, arrays, lines, edges)
    assert len(rows) == 9
    if kind == "zero-ref":
        assert rows[0]["sum_counts"] == 0
        assert rows[0]["reference_rate_ratio"] is None
        assert rows[0]["ratio_status"] == "invalid_reference"
    else:
        row = rows[4]
        assert row["status"] != "ready" and row["sum_counts"] is None
        assert row["rate_counts_s"] is None and row["reference_rate_ratio"] is None


def test_negative_finite_window_is_not_clipped() -> None:
    payload, arrays, lines, edges = _windows()
    arrays["sampled_counts"][1] *= -1
    row = scan.native_window_records(payload, arrays, lines, edges)[4]
    assert row["status"] == "ready" and row["sum_counts"] < 0
    assert row["reference_rate_ratio"] < 0


def test_csv_columns_survive_canonical_json_round_trip() -> None:
    payload, arrays, lines, edges = _windows()
    records = scan.native_window_records(payload, arrays, lines, edges)
    original = dict(records=records)
    replay = json.loads(json.dumps(original, sort_keys=True))
    assert scan._csv(original) == scan._csv(replay)
    assert b"\r\r\n" not in scan._csv(original)


def _software_lines(payload: dict) -> tuple[list[dict], list[dict]]:
    # An explicit numerical coordinate, not a claimed atomic transition.
    return [
        dict(transition_id="software-window-fixture", wavelength_m=751e-9, wavelength_medium="air")
    ], []


@pytest.mark.parametrize("axis", list(golden.PRESETS))
def test_each_instrument_preset_runs_and_serves_isolated_sidecar(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    axis: str,
) -> None:
    app = _multi_app(tmp_path, monkeypatch)
    original = jobs.build_instrument_sweep

    def build(root: Path):
        built = original(root)
        built.payload.update(atomic_sources=[], selection_review_status="software_fixture_only")
        return built

    monkeypatch.setattr(jobs, "build_instrument_sweep", build)
    monkeypatch.setattr(scan, "_line_context", _software_lines)
    with _server(app) as server:
        prefix = "/instruments/sampling-4096"
        code, body, _ = _call(
            server,
            prefix + "/api/scans",
            method="POST",
            payload=dict(axis=axis, noisy_replicates=1, random_seed=123),
        )
        assert code == 202, body
        job_id = json.loads(body)["job_id"]
        app.wait_for_active(timeout=30)
        state = json.loads(_call(server, prefix + "/api/jobs/" + job_id)[1])
        assert state["status"] == "completed" and state["scan_response"]["status"] == "completed"
        assert _call(server, "/api/jobs/" + job_id)[0] == 404
        code, body, _ = _call(server, prefix + f"/api/jobs/{job_id}/scan-response")
        result = json.loads(body)
        assert code == 200 and result["axis"] == axis and result["profile_id"] == "sampling-4096"
        assert len(result["case_records"]) == 3 and len(result["sample_records"]) == 6
        assert len(result["records"]) == 9 and result["new_cpu_propagation_count"] == 0
        root = tmp_path / "profile-jobs" / job_id / scan.DIRECTORY
        before = (root.parent / "job.state.json").read_bytes()
        scan.validate_instrument_scan(root)
        assert before == (root.parent / "job.state.json").read_bytes()
        with pytest.raises(FileExistsError):
            scan.save_instrument_scan(root.parent)
        assert _call(server, prefix + f"/jobs/{job_id}/{scan.DIRECTORY}/line-windows.csv")[0] == 200
        assert _call(server, prefix + f"/jobs/{job_id}/{scan.DIRECTORY}/../request.yaml")[0] == 404


def test_diagnostic_failure_is_independent_and_retained(tmp_path: Path, monkeypatch) -> None:
    with _server(_multi_app(tmp_path, monkeypatch)) as server:
        prefix = "/instruments/sampling-4096"
        _, body, _ = _call(server, prefix + "/api/scans", method="POST", payload={"axis": "width"})
        job_id = json.loads(body)["job_id"]
        server.app.wait_for_active(timeout=30)
        state = json.loads(_call(server, prefix + "/api/jobs/" + job_id)[1])
        assert state["status"] == "completed" and state["scan_response"]["status"] == "failed"
        assert state["scan_response"]["error"]
        assert _call(server, prefix + f"/api/jobs/{job_id}/scan-response")[0] == 409
