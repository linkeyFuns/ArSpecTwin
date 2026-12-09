"""Width-response contracts; synthetic curves and export mocks are software-only."""

from dataclasses import replace

import numpy as np
import pytest
from test_m1_job_components import _model
from test_m1_workbench import _app, _call, _server

from arspectwin.instrument import simulate_general_spectrometer
from arspectwin.simulate import m1_width_response as widths


def test_gaussian_budget_quadrature_sensitivity_and_ilsf_ablation():
    row = widths.gaussian_width_budget(2e-11, 1e-10, 1.1e-10)
    f = 2 * np.sqrt(2 * np.log(2))
    expected = np.hypot(2e-11, 1e-10 / f) * f
    assert row["status"] == "ready"
    assert row["nominal_convolved_fwhm_m"] == pytest.approx(expected)
    assert row["nominal_fwhm_per_pixel"] == pytest.approx(expected / 1.1e-10)
    assert "nominal_fwhm_lt_two_pixels" in row["warnings"]
    eps = 1e-5
    higher = widths.gaussian_width_budget(2e-11 * np.exp(eps), 1e-10, 1.1e-10)
    lower = widths.gaussian_width_budget(2e-11 * np.exp(-eps), 1e-10, 1.1e-10)
    derivative = np.log(higher["nominal_convolved_fwhm_m"] / lower["nominal_convolved_fwhm_m"]) / (
        2 * eps
    )
    assert derivative == pytest.approx(row["intrinsic_log_width_sensitivity"], rel=1e-8)
    off = widths.gaussian_width_budget(2e-11, 1e-10, 1.1e-10, ilsf_enabled=False)
    assert off["nominal_convolved_fwhm_m"] == pytest.approx(2e-11 * f)
    assert off["intrinsic_log_width_sensitivity"] == 1.0
    mixed = widths.gaussian_width_budget(2e-11, 1e-10, 1.1e-10, gaussian_assumption=False)
    assert mixed["status"] == "not_applicable_non_gaussian"
    assert mixed["nominal_convolved_fwhm_m"] is None
    assert "observed_fwhm_m" not in row


@pytest.mark.parametrize("values", [(0, 1, 1), (1, 0, 1), (1, 1, 0), (np.nan, 1, 1), (1e308, 1, 1)])
def test_gaussian_budget_invalid_inputs(values):
    with pytest.raises(ValueError):
        widths.gaussian_width_budget(*values)


def test_resolved_synthetic_gaussian_peak_changes_but_total_is_conserved():
    model = replace(_model(), pixel_edges_m=np.linspace(650e-9, 652e-9, 401), dark_rate_counts_s=0)
    grid = np.linspace(650e-9, 652e-9, 4001)
    rows = []
    for sigma in [1.5e-11, 2e-11, 3e-11]:
        # Normalized synthetic source, not a transition or calibration datum.
        density = np.exp(-0.5 * ((grid - 651e-9) / sigma) ** 2) / (sigma * np.sqrt(2 * np.pi))
        counts = simulate_general_spectrometer(
            grid, density, model, wavelength_medium=model.wavelength_medium
        ).expected_linear_counts
        rows.append(
            widths.native_line_metrics(
                model.pixel_centers_m,
                counts,
                np.ones(len(counts), dtype=bool),
                0.1,
                np.array([651e-9]),
            )
        )
    assert (
        rows[0]["windows"][0]["peak_pixel_rate_counts_s"]
        > rows[2]["windows"][0]["peak_pixel_rate_counts_s"]
    )
    sums = [r["whole_detector_line_rate_counts_s"] for r in rows]
    np.testing.assert_allclose(sums, sums[0], rtol=1e-10)
    assert all(r["windows"][0]["status"] == "ready" for r in rows)


def test_native_metrics_preserve_bad_nonfinite_zero_and_negative_slots():
    x = np.linspace(650e-9, 652e-9, 21)
    mask = np.ones(21, dtype=bool)
    bad = mask.copy()
    bad[10] = False
    a = widths.native_line_metrics(x, np.ones(21), bad, 0.1, np.array([651e-9, 660e-9]))
    assert a["status"] == "incomplete_detector" and a["whole_detector_line_rate_counts_s"] is None
    assert [r["status"] for r in a["windows"]] == ["incomplete_window", "outside_detector"]
    assert all(r["peak_pixel_rate_counts_s"] is None for r in a["windows"])
    y = np.ones(21)
    y[10] = np.nan
    a = widths.native_line_metrics(x, y, mask, 0.1, np.array([651e-9]))
    assert a["status"] == "nonfinite_detector"
    assert a["windows"][0]["status"] == "nonfinite_window"
    a = widths.native_line_metrics(x, np.zeros(21), mask, 0.1, np.array([651e-9]))
    assert a["whole_detector_line_rate_counts_s"] == 0
    assert a["windows"][0]["peak_pixel_rate_counts_s"] == 0
    y = np.ones(21)
    y[10] = -1
    with pytest.raises(ValueError, match="negative"):
        widths.native_line_metrics(x, y, mask, 0.1, np.array([651e-9]))


@pytest.mark.parametrize("payload", [[], {"fit": True}, {"path": "arbitrary"}])
def test_width_http_payload_is_empty_only(tmp_path, monkeypatch, payload):
    with _server(_app(tmp_path, monkeypatch)) as server:
        job = server.app.submit({})["job_id"]
        server.app.wait_for_active(10)
        assert (
            _call(server, f"/api/jobs/{job}/width-response", method="POST", payload=payload)[0]
            == 422
        )


def test_width_http_requires_width_scan_components_and_token(tmp_path, monkeypatch):
    with _server(_app(tmp_path, monkeypatch)) as server:
        job = server.app.submit({})["job_id"]
        server.app.wait_for_active(10)
        assert _call(server, f"/api/jobs/{job}/width-response", method="POST", payload={})[0] == 409
        assert (
            _call(
                server,
                f"/api/jobs/{job}/width-response",
                method="POST",
                payload={},
                headers={"X-ArSpec-Token": "wrong"},
            )[0]
            == 403
        )
        assert not (server.app._root(job) / widths.DIRECTORY).exists()
        job = server.app.submit_scan({"axis": "width"})["job_id"]
        server.app.wait_for_active(10)
        assert _call(server, f"/api/jobs/{job}/width-response", method="POST", payload={})[0] == 409


def test_width_saved_export_integrity_failure_isolation_and_no_overwrite(tmp_path, monkeypatch):
    with _server(_app(tmp_path, monkeypatch)) as server:
        job = server.app.submit({})["job_id"]
        server.app.wait_for_active(10)
        root = server.app._root(job)
        before = (root / "job.state.json").read_bytes()
        source = tmp_path / "source.txt"
        source.write_text("software fixture", encoding="utf-8")
        monkeypatch.setattr(widths, "_require_prerequisites", lambda p: None)
        monkeypatch.setattr(widths, "_sources", lambda p: [widths._source(source)])
        payload = dict(
            job_id=job,
            job_directory=str(root.resolve()),
            case_records=[dict(case_id="reference", status="ready")],
            window_records=[dict(case_id="reference", status="ready", peak_ratio=None)],
            case_status_counts={"ready": 1},
            all_cases_ready=True,
        )
        monkeypatch.setattr(widths, "build_width_response", lambda p: payload)
        monkeypatch.setattr(widths, "_figure", lambda *a: None)
        output = widths.reserve_width_response(root)
        assert widths.run_reserved_width_response(root, output)["status"] == "completed"
        assert widths.read_width_response(output)["window_records"][0]["peak_ratio"] is None
        assert _call(server, f"/api/jobs/{job}/width-response")[0] == 200
        assert _call(server, f"/jobs/{job}/{widths.DIRECTORY}/{widths.MANIFEST}")[0] == 200
        assert _call(server, f"/jobs/{job}/{widths.DIRECTORY}/runner.claim.json")[0] == 404
        with pytest.raises(FileExistsError):
            widths.reserve_width_response(root)
        assert (root / "job.state.json").read_bytes() == before
        with (output / "width-windows.csv").open("ab") as s:
            s.write(b"tamper")
        with pytest.raises(ValueError, match="hash mismatch"):
            widths.read_width_response(output)


def test_width_source_drift_and_builder_error_are_retained(tmp_path, monkeypatch):
    with _server(_app(tmp_path, monkeypatch)) as server:
        monkeypatch.setattr(widths, "_require_prerequisites", lambda p: None)
        source = tmp_path / "source.txt"
        source.write_text("fixture", encoding="utf-8")
        monkeypatch.setattr(widths, "_sources", lambda p: [widths._source(source)])

        def fail(p):
            raise ValueError("software builder failure")

        monkeypatch.setattr(widths, "build_width_response", fail)
        for drift in [False, True]:
            job = server.app.submit({})["job_id"]
            server.app.wait_for_active(10)
            root = server.app._root(job)
            output = widths.reserve_width_response(root)
            if drift:
                source.write_text("changed", encoding="utf-8")
            state = widths.run_reserved_width_response(root, output)
            assert state["status"] == "failed"
            assert ("hash changed" if drift else "builder failure") in state["error"]["message"]
            assert server.app.status(job)["status"] == "completed"
            with pytest.raises(ValueError, match="not queued"):
                widths.run_reserved_width_response(root, output)
