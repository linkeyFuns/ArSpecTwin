from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from test_reduced_cr import (
    _atomic_snapshot,
    _rates,
    _synthetic_forward_instrument,
    _synthetic_forward_policy,
    _topology,
)
from typer.testing import CliRunner

from arspectwin.cli import app
from arspectwin.simulate import (
    M2SolverStressConfig,
    M2StressVariantConfig,
    run_m2_forward_stress_audit,
    validate_m2_forward_stress_artifact,
    write_m2_forward_stress_audit,
)


def _audit(*, instrument_failure: bool = False, saturation: bool = False):
    config = M2SolverStressConfig(
        schema_version="1.0.0",
        audit_id="synthetic-m2-forward-artifact-test-only",
        validation_status="synthetic_software_test_only",
        reduced_field_Td=(1.0, 10.0),
        electron_density_m3=(1.0,),
        total_argon_density_m3=(1e20 if saturation else 1.0,),
        tracked_state_id="4p",
        maximum_relative_residual=1e-12,
        maximum_density_relative_error=1e-12,
        maximum_condition_number=1e16,
        variants=(M2StressVariantConfig(variant_id="baseline"),),
    )
    return run_m2_forward_stress_audit(
        config,
        policy=_synthetic_forward_policy(),
        topology=_topology(),
        atomic_snapshot=_atomic_snapshot(),
        transitions=_atomic_snapshot().transitions,
        rate_snapshot=_rates(),
        instrument=(
            replace(_synthetic_forward_instrument(), full_well_counts=1.0)
            if saturation
            else _synthetic_forward_instrument()
        ),
        source_wavelength_m=np.linspace(
            997e-9 if instrument_failure else 997.5e-9,
            1003e-9 if instrument_failure else 1002.5e-9,
            1001,
        ),
        line_of_sight_m=0.1,
        gaussian_sigma_m=0.02e-9,
        lorentz_hwhm_m=0.0,
    )


def _rewrite_with_digest(path: Path, payload: dict[str, object]) -> None:
    unsigned = {key: value for key, value in payload.items() if key != "content_sha256"}
    canonical = json.dumps(
        unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )
    payload["content_sha256"] = "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def test_m2_forward_artifact_static_validation_and_cli(tmp_path: Path) -> None:
    path = tmp_path / "forward.json"
    write_m2_forward_stress_audit(_audit(), path)
    validated = validate_m2_forward_stress_artifact(path)
    assert validated.audit_id == "synthetic-m2-forward-artifact-test-only"
    assert validated.status_counts == {"success": 2, "qc_failed": 0, "model_failed": 0}
    assert validated.record_count == 2
    cli_result = CliRunner().invoke(app, ["simulate", "validate-m2-forward", str(path)])
    assert cli_result.exit_code == 0, cli_result.output
    assert "valid M2 forward artifact" in cli_result.output


def test_m2_forward_artifact_rejects_content_tamper(tmp_path: Path) -> None:
    path = tmp_path / "forward.json"
    write_m2_forward_stress_audit(_audit(), path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["records"][0]["expected_linear_counts"][0] += 1.0
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="content hash mismatch"):
        validate_m2_forward_stress_artifact(path)


def test_m2_forward_artifact_checks_statuses_even_with_updated_digest(tmp_path: Path) -> None:
    path = tmp_path / "forward.json"
    write_m2_forward_stress_audit(_audit(), path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["status_counts"]["success"] = 1
    _rewrite_with_digest(path, payload)
    with pytest.raises(ValueError, match="status counts"):
        validate_m2_forward_stress_artifact(path)


def test_m2_forward_artifact_retains_failed_rows(tmp_path: Path) -> None:
    path = tmp_path / "failed.json"
    write_m2_forward_stress_audit(_audit(instrument_failure=True), path)
    validated = validate_m2_forward_stress_artifact(path)
    assert validated.status == "failed"
    assert validated.status_counts["model_failed"] == 2


def test_m2_forward_artifact_retains_qc_failed_pixels(tmp_path: Path) -> None:
    path = tmp_path / "qc-failed.json"
    write_m2_forward_stress_audit(_audit(saturation=True), path)
    validated = validate_m2_forward_stress_artifact(path)
    assert validated.status == "failed"
    assert validated.status_counts["qc_failed"] == 2


def test_m2_forward_artifact_rejects_legacy_unsigned_report(tmp_path: Path) -> None:
    path = tmp_path / "legacy.json"
    path.write_text(json.dumps(_audit().manifest_record()), encoding="utf-8")
    with pytest.raises(ValueError, match="unsigned legacy"):
        validate_m2_forward_stress_artifact(path)
