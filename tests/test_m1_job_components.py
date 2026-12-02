"""Source additivity and durable diagnostics; small arrays are software-only fixtures."""

import json
from dataclasses import replace

import numpy as np
import pytest
from test_m1_workbench import _app, _call, _server

from arspectwin.instrument import build_generic_silicon_oes_model
from arspectwin.simulate import m1_job_components as components


def _model():
    return build_generic_silicon_oes_model(
        wavelength_min_m=650e-9,
        wavelength_max_m=652e-9,
        ilsf_fwhm_m=0.1e-9,
        exposure_s=0.1,
        conversion_counts_m2_sr_per_joule=1e10,
        dark_rate_counts_s=2.0,
        read_noise_std_counts=0,
        full_well_counts=1e6,
        pixel_count=40,
    )


def test_component_switches_add_before_adc_and_dark_is_counted_once():
    model = _model()
    grid = np.linspace(650e-9, 652e-9, 1001)
    lines = np.exp(-0.5 * ((grid - 651e-9) / (0.02e-9)) ** 2) * 100
    background = np.ones_like(grid) * 3
    all_on = components.propagate_source(grid, lines, background, model)
    only_lines = components.propagate_source(
        grid,
        lines,
        background,
        model,
        lines_enabled=True,
        background_enabled=False,
        dark_enabled=False,
    )
    only_bg = components.propagate_source(
        grid,
        lines,
        background,
        model,
        lines_enabled=False,
        background_enabled=True,
        dark_enabled=False,
    )
    only_dark = components.propagate_source(
        grid,
        lines,
        background,
        model,
        lines_enabled=False,
        background_enabled=False,
        dark_enabled=True,
    )
    np.testing.assert_allclose(only_dark, 0.2, rtol=0, atol=0)
    np.testing.assert_allclose(all_on, only_lines + only_bg + only_dark, rtol=1e-11, atol=1e-8)
    assert components.closure_statistics(all_on, only_lines + only_bg + only_dark)["passed"]
    assert not components.closure_statistics(all_on, only_lines + only_bg + 2 * only_dark)["passed"]
    off = components.propagate_source(
        grid,
        lines,
        background,
        model,
        lines_enabled=False,
        background_enabled=False,
        dark_enabled=False,
    )
    np.testing.assert_array_equal(off, np.zeros(40))


def test_line_scaling_does_not_scale_background_and_exposure_scales_all():
    model = _model()
    grid = np.linspace(650e-9, 652e-9, 501)
    lines = np.exp(-0.5 * ((grid - 651e-9) / (0.02e-9)) ** 2) * 100
    background = np.ones_like(grid) * 3
    baseline = components.propagate_source(grid, lines, background, model)
    doubled_lines = components.propagate_source(grid, 2 * lines, background, model)
    line_only = components.propagate_source(
        grid, lines, background, model, background_enabled=False, dark_enabled=False
    )
    np.testing.assert_allclose(doubled_lines - baseline, line_only, rtol=1e-11, atol=1e-8)
    longer = components.propagate_source(grid, lines, background, replace(model, exposure_s=0.2))
    np.testing.assert_allclose(longer, 2 * baseline, rtol=1e-11, atol=1e-8)


def test_closure_rejects_shape_and_nonfinite_values():
    with pytest.raises(ValueError, match="closure"):
        components.closure_statistics(np.ones(3), np.ones(2))
    with pytest.raises(ValueError, match="closure"):
        components.closure_statistics(np.ones(3), np.asarray([1, np.nan, 1]))


@pytest.mark.parametrize("payload", [None, [], {"fit_background": True}, {"path": "client-path"}])
def test_components_accepts_only_empty_request(tmp_path, monkeypatch, payload):
    with _server(_app(tmp_path, monkeypatch)) as server:
        accepted = server.app.submit({})
        server.app.wait_for_active(timeout=10)
        assert _call(
            server, f"/api/jobs/{accepted['job_id']}/components", method="POST", payload=payload
        )[0] == (413 if payload is None else 422)


def test_failed_component_diagnostic_retains_original_completed_job(tmp_path, monkeypatch):
    with _server(_app(tmp_path, monkeypatch)) as server:
        accepted = server.app.submit({})
        server.app.wait_for_active(timeout=10)
        job = accepted["job_id"]
        code, _, _ = _call(server, f"/api/jobs/{job}/components", method="POST", payload={})
        assert code == 202
        server.app.wait_for_active(timeout=10)
        state = server.app.status(job)
        assert state["status"] == "completed"
        assert state["components"]["status"] == "failed"  # Mock job has no physical context.
        assert _call(server, f"/api/jobs/{job}/components")[0] == 409
        assert _call(server, f"/api/jobs/{job}/components", method="POST", payload={})[0] == 409
        assert _call(server, f"/jobs/{job}/{components.DIRECTORY}/{components.STATE}")[0] == 200
        assert _call(server, f"/jobs/{job}/{components.DIRECTORY}/runner.claim.json")[0] == 404


def test_source_drift_fails_without_running_or_overwriting_cpu(tmp_path, monkeypatch):
    with _server(_app(tmp_path, monkeypatch)) as server:
        job = server.app.submit({})["job_id"]
        server.app.wait_for_active(timeout=10)
        root = server.app._root(job)
        original = (root / "job.state.json").read_bytes()
        source = tmp_path / "software-source.txt"
        source.write_text("software fixture", encoding="utf-8")
        monkeypatch.setattr(components, "_sources", lambda p: [components._source(source)])
        output = components.reserve_job_components(root)
        source.write_text("changed fixture", encoding="utf-8")
        state = components.run_reserved_job_components(root, output)
        assert state["status"] == "failed" and "hash changed" in state["error"]["message"]
        assert (root / "job.state.json").read_bytes() == original
        with pytest.raises(ValueError, match="not queued"):
            components.run_reserved_job_components(root, output)


def test_completed_export_is_read_only_and_rejects_modified_npz(tmp_path, monkeypatch):
    with _server(_app(tmp_path, monkeypatch)) as server:
        job = server.app.submit({})["job_id"]
        server.app.wait_for_active(timeout=10)
        root = server.app._root(job)
        row = dict(case_index=0, case_id="reference", status="ready", exposure_s=0.1)
        payload = dict(
            job_id=job,
            job_directory=str(root.resolve()),
            case_records=[row],
            window_records=[dict(case_id="reference", status="ready")],
            case_status_counts=dict(ready=1),
            all_cases_ready=True,
        )
        monkeypatch.setattr(
            components,
            "build_job_components",
            lambda p: (
                payload,
                dict(
                    pixel_centers_m=np.asarray([650e-9, 651e-9]),
                    line_counts=np.asarray([[1.0, np.nan]]),
                ),
            ),
        )
        monkeypatch.setattr(components, "_figure", lambda *a: None)
        output = components.reserve_job_components(root)
        assert components.run_reserved_job_components(root, output)["status"] == "completed"
        result = components.read_job_components(output)
        assert result["arrays"]["line_counts"] == [[1.0, None]]
        assert _call(server, f"/api/jobs/{job}/components")[0] == 200
        assert _call(server, f"/jobs/{job}/{components.DIRECTORY}/{components.ARRAYS}")[0] == 200
        assert json.loads(_call(server, f"/api/jobs/{job}")[1])["status"] == "completed"
        with (output / components.ARRAYS).open("ab") as stream:
            stream.write(b"software-tamper")
        with pytest.raises(ValueError, match="hash mismatch"):
            components.inspect_job_components(output)


def test_component_write_requires_same_origin_capability(tmp_path, monkeypatch):
    with _server(_app(tmp_path, monkeypatch)) as server:
        job = server.app.submit({})["job_id"]
        server.app.wait_for_active(timeout=10)
        assert (
            _call(
                server,
                f"/api/jobs/{job}/components",
                method="POST",
                payload={},
                headers={"X-ArSpec-Token": "wrong"},
            )[0]
            == 403
        )
        assert not (server.app._root(job) / components.DIRECTORY).exists()
