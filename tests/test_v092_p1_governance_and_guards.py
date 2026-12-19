"""V0.9.2 P1 (C08–C09) legacy flat endpoint governance & expanded architecture guards."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.main import app
from scripts.check_architecture_compliance import DEPRECATED_FLAT_ENDPOINTS, audit


def test_c08_legacy_flat_endpoints_emit_deprecation_headers_and_openapi_flag() -> None:
    schema = app.openapi()
    paths = schema["paths"]
    for ep in DEPRECATED_FLAT_ENDPOINTS:
        assert paths[ep]["post"].get("deprecated") is True

    client = TestClient(app)
    compat = client.post(
        "/api/scene-lab/virtual/check-compatibility",
        json={
            "physics": {
                "species_mode": "n2_sps",
                "source_min_nm": 332.0,
                "source_max_nm": 383.0,
            },
            "instrument_enabled": False,
        },
    )
    assert compat.status_code == 200, compat.text
    assert compat.headers.get("Deprecation") == "true"
    assert compat.headers.get("X-ArSpecTwin-Deprecated-Endpoint") == "true"
    assert (
        compat.headers.get("X-ArSpecTwin-Successor-Endpoint")
        == "/api/scene-lab/virtual/spec/check-compatibility"
    )
    assert compat.headers.get("X-ArSpecTwin-Sunset-Phase") == "V1.0.0"

    synth = client.post(
        "/api/scene-lab/virtual/synthesize",
        json={
            "species_mode": "n2_sps",
            "source_min_nm": 332.0,
            "source_max_nm": 383.0,
        },
    )
    assert synth.status_code == 200, synth.text
    assert synth.headers.get("Deprecation") == "true"
    assert (
        synth.headers.get("X-ArSpecTwin-Successor-Endpoint")
        == "/api/scene-lab/virtual/spec/synthesize"
    )
    cache_id = synth.json()["physics_cache_id"]

    obs = client.post(
        "/api/scene-lab/virtual/observe",
        json={
            "physics_cache_id": cache_id,
            "require_cached": True,
            "instrument_enabled": False,
        },
    )
    assert obs.status_code == 200, obs.text
    assert obs.headers.get("Deprecation") == "true"
    assert (
        obs.headers.get("X-ArSpecTwin-Successor-Endpoint")
        == "/api/scene-lab/virtual/spec/observe"
    )
    assert obs.json()["kinetics_recomputed"] is False


def test_c09_expanded_19_architecture_compliance_guards_pass() -> None:
    report = audit(None)
    checks = report["checks"]
    assert len(checks) == 19
    for expected_key in (
        "16_four_tier_coverage_domain_integrity",
        "17_operator_parameter_consumption_matrix",
        "18_parent_run_lineage_verification_guard",
        "19_legacy_flat_endpoint_deprecation_governance",
    ):
        assert expected_key in checks
        assert checks[expected_key]["status"] == "passed", checks[expected_key]["errors"]

    failed = {name: res["errors"] for name, res in checks.items() if res["status"] != "passed"}
    assert not failed, f"Failed architecture checks: {failed}"
