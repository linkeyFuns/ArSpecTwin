from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError
from typer.testing import CliRunner

from arspectwin.cli import app
from arspectwin.gates import (
    G2EvaluationPlan,
    G2TrendMetric,
    M2G2ReadinessConfig,
    audit_m2_g2_readiness,
    load_m2_g2_readiness_config,
    write_m2_g2_readiness_report,
)


def _sha256(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def _requirement(
    requirement_id: str,
    *,
    path: str | None,
    expected_sha256: str | None,
    approval_field: str | None = None,
    accepted_values: list[str] | None = None,
    validator: str = "yaml_mapping",
) -> dict[str, object]:
    return {
        "requirement_id": requirement_id,
        "purpose": f"synthetic test requirement {requirement_id}",
        "path": path,
        "expected_sha256": expected_sha256,
        "semantic_validator": validator,
        "approval_field": approval_field,
        "accepted_approval_values": accepted_values or [],
    }


def _config_payload(requirements: list[dict[str, object]]) -> dict[str, object]:
    return {
        "schema_version": "1.0.0",
        "gate_id": "synthetic-m2-g2-readiness-test-only",
        "purpose": "unit test only",
        "evaluation_policy": "readiness_only_no_automatic_scientific_pass",
        "requirements": requirements,
    }


def test_readiness_audit_preserves_every_blocked_requirement(tmp_path: Path) -> None:
    pending = tmp_path / "pending.yaml"
    pending.write_text("review_status: pending_human_review\n", encoding="utf-8")
    config_path = tmp_path / "gate.yaml"
    config_path.write_text(
        yaml.safe_dump(
            _config_payload(
                [
                    _requirement(
                        "pending-review",
                        path="pending.yaml",
                        expected_sha256=_sha256(pending),
                        approval_field="review_status",
                        accepted_values=["human_reviewed"],
                    ),
                    _requirement(
                        "missing-file",
                        path="missing.yaml",
                        expected_sha256="sha256:" + "0" * 64,
                    ),
                    _requirement(
                        "not-configured",
                        path=None,
                        expected_sha256=None,
                    ),
                ]
            ),
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    report = audit_m2_g2_readiness(
        load_m2_g2_readiness_config(config_path), project_root=tmp_path
    )

    assert report.status == "blocked"
    assert report.requirement_count == 3
    assert report.satisfied_count == 0
    assert report.blocked_count == 3
    assert report.failed_count == 0
    assert [record.reason_code for record in report.requirements] == [
        "approval_not_satisfied",
        "file_missing",
        "path_not_configured",
    ]
    assert report.scientific_gate_decision == "not_evaluated"


def test_hash_mismatch_is_failed_not_blocked(tmp_path: Path) -> None:
    source = tmp_path / "source.yaml"
    source.write_text("review_status: human_reviewed\n", encoding="utf-8")
    config = M2G2ReadinessConfig.model_validate(
        _config_payload(
            [
                _requirement(
                    "bad-hash",
                    path="source.yaml",
                    expected_sha256="sha256:" + "0" * 64,
                )
            ]
        )
    )

    report = audit_m2_g2_readiness(config, project_root=tmp_path)

    assert report.status == "failed"
    assert report.failed_count == 1
    assert report.requirements[0].reason_code == "file_hash_mismatch"
    assert report.requirements[0].actual_sha256 == _sha256(source)


def test_all_satisfied_inputs_only_make_gate_ready_for_evaluation(tmp_path: Path) -> None:
    source = tmp_path / "approved.yaml"
    source.write_text("review:\n  status: approved\n", encoding="utf-8")
    config = M2G2ReadinessConfig.model_validate(
        _config_payload(
            [
                _requirement(
                    "approved-input",
                    path="approved.yaml",
                    expected_sha256=_sha256(source),
                    approval_field="review.status",
                    accepted_values=["approved"],
                )
            ]
        )
    )

    report = audit_m2_g2_readiness(config, project_root=tmp_path)

    assert report.status == "ready_for_evaluation"
    assert report.satisfied_count == 1
    assert report.scientific_gate_decision == "not_evaluated"


def test_g2_evaluation_plan_requires_frozen_human_approval_and_ablation() -> None:
    payload = {
        "schema_version": "1.0.0",
        "plan_id": "synthetic-g2-plan-test-only",
        "review_status": "approved",
        "reviewer": "test reviewer",
        "reviewed_at": "2026-09-14T12:00:00+08:00",
        "frozen_before_evaluation": False,
        "metrics": [
            {
                "metric_id": "synthetic-correlation-test-only",
                "observed_quantity": "synthetic test quantity",
                "unit": "dimensionless",
                "statistic": "spearman_correlation",
                "acceptance_direction": "minimum",
                "acceptance_threshold": 0.5,
                "scientific_rationale": "unit test only",
            }
        ],
        "required_ablation_ids": [],
        "failure_action": "stop and review the model",
    }
    with pytest.raises(ValidationError, match="frozen before evaluation"):
        G2EvaluationPlan.model_validate(payload)

    payload["frozen_before_evaluation"] = True
    with pytest.raises(ValidationError, match="ablation"):
        G2EvaluationPlan.model_validate(payload)

    payload["required_ablation_ids"] = ["synthetic-ablation-test-only"]
    assert G2EvaluationPlan.model_validate(payload).review_status == "approved"


@pytest.mark.parametrize(
    ("statistic", "direction", "threshold", "message"),
    [
        ("spearman_correlation", "minimum", 1.1, "Spearman threshold"),
        ("normalized_rmse", "maximum", -0.1, "non-negative"),
        ("signed_slope_agreement", "minimum", 1.1, "agreement threshold"),
        ("normalized_rmse", "minimum", 0.1, "requires maximum"),
    ],
)
def test_g2_metric_rejects_invalid_statistic_threshold_contract(
    statistic: str, direction: str, threshold: float, message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        G2TrendMetric.model_validate(
            {
                "metric_id": "synthetic-invalid-metric-test-only",
                "observed_quantity": "synthetic test quantity",
                "unit": "dimensionless",
                "statistic": statistic,
                "acceptance_direction": direction,
                "acceptance_threshold": threshold,
                "scientific_rationale": "unit test only",
            }
        )


def test_readiness_report_writer_hashes_content_and_refuses_overwrite(tmp_path: Path) -> None:
    source = tmp_path / "source.yaml"
    source.write_text("value: 1\n", encoding="utf-8")
    config = M2G2ReadinessConfig.model_validate(
        _config_payload(
            [_requirement("input", path="source.yaml", expected_sha256=_sha256(source))]
        )
    )
    report = audit_m2_g2_readiness(config, project_root=tmp_path)
    destination = tmp_path / "reports" / "readiness.json"

    written = write_m2_g2_readiness_report(report, destination)
    payload = json.loads(written.read_text(encoding="utf-8"))
    expected = payload.pop("content_sha256")
    canonical = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")

    assert expected == hashlib.sha256(canonical).hexdigest()
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m2_g2_readiness_report(report, destination)


def test_cli_writes_blocked_report_and_returns_distinct_exit_code(tmp_path: Path) -> None:
    config_path = tmp_path / "gate.yaml"
    config_path.write_text(
        yaml.safe_dump(
            _config_payload(
                [_requirement("missing", path=None, expected_sha256=None)]
            ),
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    report_path = tmp_path / "blocked.json"

    result = CliRunner().invoke(
        app,
        [
            "gate",
            "audit-m2-g2",
            str(config_path),
            str(tmp_path),
            str(report_path),
        ],
    )

    assert result.exit_code == 2, result.output
    assert "status: blocked" in result.output
    assert "scientific decision: not_evaluated" in result.output
    assert report_path.exists()
