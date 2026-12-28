"""Backend API tests for the V06-10 unified scientific diagnostics workbench."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend import diagnostics_engine as diag_mod
from backend.diagnostics_engine import (
    DiagnosticsEngineService,
    SyntheticDiagnosticStudyRequest,
)
from backend.main import create_app
from backend.routers import diagnostics as diag_router


@pytest.mark.parametrize("points,band", [
    (48_001, (300.0, 900.0)),
    (300_001, (250.0, 1000.0)),
    (3, (750.58, 750.60)),
    (4096, (690.0, 711.0)),
])
def test_identification_keeps_original_peak_indices(
    points: int, band: tuple[float, float], monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Engineering fixture with single-sample peaks and an empty catalog.
    monkeypatch.setattr(diag_router.service, "_load_sources", lambda: ({}, ()))
    wavelength = np.linspace(*band, points)
    heights = np.zeros(points)
    peaks = [points // 2]
    heights[peaks[0]] = 1
    if points > 3:
        peaks += [points // 2 + 2, points - 2]
        heights[peaks[1:]] = [0.002, 0.01]
    response = TestClient(create_app()).post("/api/diagnostics/identify-lines", json={
        "wavelength_nm": wavelength.tolist(),
        "intensity": heights.tolist(),
        "relative_prominence_fraction": 0.001,
    })
    assert response.status_code == 200
    assert [row["peak_index"] for row in response.json()["peaks"]] == peaks


def test_identification_rejects_above_cr_grid_capacity() -> None:
    maximum = diag_mod.MAX_LINE_IDENTIFICATION_POINTS
    response = TestClient(create_app()).post("/api/diagnostics/identify-lines", json={
        "wavelength_nm": [500.0] * (maximum + 1),
        "intensity": [0.0] * (maximum + 1),
    })
    assert response.status_code == 422
    assert {tuple(error["loc"]) for error in response.json()["detail"]} == {
        ("body", "wavelength_nm"), ("body", "intensity"),
    }


def test_diagnostics_status_unavailable_sanitizes_and_reports_only_missing(tmp_path: Path) -> None:
    # When manifests=None, source_root must be honored (no PROJECT_ROOT fallback, R5).
    svc_default = DiagnosticsEngineService(source_root=tmp_path, runs_root=tmp_path / "runs")
    st_default = svc_default.status()
    assert st_default.available is False
    assert len(st_default.missing) == 2
    for entry in st_default.missing:
        assert str(tmp_path) not in entry
        assert ":\\" not in entry

    # When only one manifest is missing, status.missing reports ONLY the missing one (R5).
    present = tmp_path / "present_ar_i.yaml"
    present.write_text("schema_version: 1.0.0\n", encoding="utf-8")
    svc_partial = DiagnosticsEngineService(
        source_root=tmp_path,
        runs_root=tmp_path / "runs",
        manifests={"Ar I": present, "Ar II": tmp_path / "missing_ar_ii.yaml"},
    )
    st_partial = svc_partial.status()
    assert st_partial.available is False
    assert st_partial.missing == ["missing_ar_ii.yaml"]


@pytest.mark.local_raw_data
def test_diagnostics_http_endpoints_end_to_end_and_security_guards(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    svc = DiagnosticsEngineService(runs_root=tmp_path / "diag_runs")
    monkeypatch.setattr(diag_mod, "service", svc)
    monkeypatch.setattr(diag_router, "service", svc)
    client = TestClient(create_app())

    # 1. GET /api/diagnostics/status
    st_resp = client.get("/api/diagnostics/status")
    assert st_resp.status_code == 200
    status = st_resp.json()
    assert status["available"] is True
    assert status["registered_source_rows"] == 3319
    assert status["computable_transitions"] == 735
    assert status["experimental_validation"] is False

    # 2. POST /api/diagnostics/identify-lines via HTTP
    wl = np.linspace(749.5, 752.0, 501)
    y = 5.0 + 120.0 * np.exp(-0.5 * ((wl - 750.593) / 0.03) ** 2)
    id_resp = client.post(
        "/api/diagnostics/identify-lines",
        json={
            "wavelength_nm": wl.tolist(),
            "intensity": y.tolist(),
            "wavelength_medium": "vacuum",
            "min_prominence": 20.0,
            "match_tolerance_nm": 0.05,
            "instrument_fwhm_nm": 0.10,
        },
    )
    assert id_resp.status_code == 200
    id_body = id_resp.json()
    assert id_body["peak_count"] == 1
    assert id_body["registered_source_rows"] == 3319
    assert id_body["computable_transitions"] == 735
    assert id_body["experimental_validation"] is False
    assert any(c["species"] == "Ar I" for c in id_body["peaks"][0]["candidates"])

    payload = {
        "wavelength_nm": wl.tolist(), "intensity": y.tolist(),
        "min_prominence": 20.0, "instrument_fwhm_nm": 0.10,
    }
    scaled = client.post("/api/diagnostics/identify-lines", json={
        **payload, "match_tolerance_policy": "resolution_scaled",
    })
    fixed = client.post("/api/diagnostics/identify-lines", json={
        **payload, "match_tolerance_nm": 0.06,
    })
    assert scaled.status_code == fixed.status_code == 200
    assert scaled.json() == fixed.json()
    relative_payload = {key: value for key, value in payload.items() if key != "min_prominence"}
    relative = client.post("/api/diagnostics/identify-lines", json={
        **relative_payload, "relative_prominence_fraction": 20.0 / float(np.max(y)),
        "match_tolerance_nm": 0.06,
    })
    assert relative.status_code == 200 and relative.json() == fixed.json()
    conflicting = client.post("/api/diagnostics/identify-lines", json={
        **payload, "relative_prominence_fraction": 0.05,
    })
    assert conflicting.status_code == 422
    invalid = client.post("/api/diagnostics/identify-lines", json={
        **payload, "match_tolerance_policy": "resolution_scaled", "match_tolerance_nm": 0.06,
    })
    assert invalid.status_code == 422

    # 3. POST /api/diagnostics/synthetic-study via HTTP (also check fine 0.02 nm boundary, R4).
    study_resp = client.post(
        "/api/diagnostics/synthetic-study",
        json={
            "wavelength_min_nm": 745.0,
            "wavelength_max_nm": 820.0,
            "pixel_count": 160,
            "ilsf_fwhm_nm": 0.10,
            "include_noise": False,
            "include_experiment_design": True,
            "max_evaluations": 140,
        },
    )
    assert study_resp.status_code == 200
    study = study_resp.json()
    run_id = study["run_id"]
    assert study["status"] == "converged"
    assert study["evaluation_point_source"] == "estimated_physical"
    assert study["experimental_validation"] is False
    assert study["is_data_locally_full_rank"] is True
    assert study["data_effective_rank"] == 3
    assert len(study["uncertainty_budget"]) == 6
    assert study["complete_scientific_uncertainty_quantified"] is False
    assert len(study["experiment_design"]) == 3
    assert study["experiment_design_ranking"][0] == "nominal_wide"
    for row in study["parameter_recovery"]:
        assert math.isfinite(row["relative_error"]) and row["relative_error"] < 1e-2

    # Permitted lower bound ilsf_fwhm_nm=0.02 nm must succeed cleanly (R4).
    fine_study = svc.run_synthetic_study(
        SyntheticDiagnosticStudyRequest(
            wavelength_min_nm=749.0,
            wavelength_max_nm=753.0,
            pixel_count=80,
            ilsf_fwhm_nm=0.02,
            include_noise=False,
            include_experiment_design=False,
            max_evaluations=80,
        )
    )
    assert fine_study.status == "converged"

    # Below lower bound ilsf_fwhm_nm=0.01 nm returns HTTP 422.
    bad_fwhm = client.post(
        "/api/diagnostics/synthetic-study",
        json={"ilsf_fwhm_nm": 0.01},
    )
    assert bad_fwhm.status_code == 422

    # 4. Artifact downloads (valid, unknown name 404, missing run 404, trailing newline 422).
    assert client.get(f"/api/diagnostics/runs/{run_id}/artifacts/result.json").status_code == 200
    assert client.get(f"/api/diagnostics/runs/{run_id}/artifacts/manifest.json").status_code == 200
    assert client.get(f"/api/diagnostics/runs/{run_id}/artifacts/other.txt").status_code == 404
    assert client.get("/api/diagnostics/runs/000000000000/artifacts/result.json").status_code == 404
    assert client.get(f"/api/diagnostics/runs/{run_id}%0A/artifacts/result.json").status_code == 422

    # 5. Tampering with result.json -> HTTP 409 (C2).
    run_dir = tmp_path / "diag_runs" / run_id
    res_file = run_dir / "result.json"
    orig_res = res_file.read_bytes()
    res_file.write_text('{"tampered": true}\n', encoding="utf-8")
    assert client.get(f"/api/diagnostics/runs/{run_id}/artifacts/result.json").status_code == 409
    res_file.write_bytes(orig_res)

    # 6. Tampering with manifest.json (both JSON tampering and non-dict JSON) -> HTTP 409 (C2).
    manifest_file = run_dir / "manifest.json"
    orig_manifest = manifest_file.read_bytes()
    manifest_file.write_text("[]\n", encoding="utf-8")
    assert client.get(f"/api/diagnostics/runs/{run_id}/artifacts/manifest.json").status_code == 409
    assert client.get(f"/api/diagnostics/runs/{run_id}/artifacts/result.json").status_code == 409
    manifest_file.write_bytes(orig_manifest)

    # 7. Symlinked artifact target -> HTTP 409 (C2), when platform allows creating symlinks.
    outside = tmp_path / "outside_secret.json"
    outside.write_text('{"secret": 1}\n', encoding="utf-8")
    res_file.unlink()
    try:
        res_file.symlink_to(outside)
    except OSError:
        res_file.write_bytes(orig_res)
    else:
        sym_resp = client.get(f"/api/diagnostics/runs/{run_id}/artifacts/result.json")
        assert sym_resp.status_code == 409
        res_file.unlink()
        res_file.write_bytes(orig_res)


def test_diagnostics_http_router_mounted() -> None:
    client = TestClient(create_app())
    resp = client.get("/api/diagnostics/status")
    assert resp.status_code == 200
    body = resp.json()
    assert "available" in body
    assert body["simulation_assumption_only"] is True
    assert body["experimental_validation"] is False

    # Invalid run_id returns 422 (including trailing newline bypass attempt, C2).
    bad_hex = client.get("/api/diagnostics/runs/not-hex-id/artifacts/result.json")
    assert bad_hex.status_code == 422
    bad_nl = client.get("/api/diagnostics/runs/0123456789ab%0A/artifacts/result.json")
    assert bad_nl.status_code == 422
