"""M2/G2 input-readiness audit with no automatic scientific pass decision."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Any, Literal

import yaml
from pydantic import Field, field_validator, model_validator

from arspectwin.atomic import load_atomic_snapshot, load_line_selection
from arspectwin.experiment import load_experiment_intake_report
from arspectwin.kinetics import (
    load_effective_relaxation_snapshot,
    load_rate_coefficient_snapshot,
    load_reduced_cr_topology,
)
from arspectwin.schemas import StrictModel


class SemanticValidator(StrEnum):
    YAML_MAPPING = "yaml_mapping"
    ATOMIC_SNAPSHOT = "atomic_snapshot"
    LINE_SELECTION = "line_selection"
    CR_TOPOLOGY = "cr_topology"
    RATE_SNAPSHOT = "rate_snapshot"
    EFFECTIVE_RELAXATION = "effective_relaxation"
    EXPERIMENT_INTAKE_REPORT = "experiment_intake_report"
    G2_EVALUATION_PLAN = "g2_evaluation_plan"


class TrendStatistic(StrEnum):
    SPEARMAN_CORRELATION = "spearman_correlation"
    NORMALIZED_RMSE = "normalized_rmse"
    SIGNED_SLOPE_AGREEMENT = "signed_slope_agreement"


class AcceptanceDirection(StrEnum):
    MINIMUM = "minimum"
    MAXIMUM = "maximum"


class G2TrendMetric(StrictModel):
    metric_id: str = Field(min_length=1)
    observed_quantity: str = Field(min_length=1)
    unit: str = Field(min_length=1)
    statistic: TrendStatistic
    acceptance_direction: AcceptanceDirection
    acceptance_threshold: float
    scientific_rationale: str = Field(min_length=1)

    @field_validator("acceptance_threshold")
    @classmethod
    def finite_threshold(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("acceptance threshold must be finite")
        return value

    @model_validator(mode="after")
    def statistic_matches_threshold_and_direction(self) -> G2TrendMetric:
        expected_direction = {
            TrendStatistic.SPEARMAN_CORRELATION: AcceptanceDirection.MINIMUM,
            TrendStatistic.NORMALIZED_RMSE: AcceptanceDirection.MAXIMUM,
            TrendStatistic.SIGNED_SLOPE_AGREEMENT: AcceptanceDirection.MINIMUM,
        }[self.statistic]
        if self.acceptance_direction is not expected_direction:
            raise ValueError(
                f"{self.statistic.value} requires {expected_direction.value} acceptance"
            )
        if self.statistic is TrendStatistic.SPEARMAN_CORRELATION and not (
            -1.0 <= self.acceptance_threshold <= 1.0
        ):
            raise ValueError("Spearman threshold must lie in [-1, 1]")
        if self.statistic is TrendStatistic.NORMALIZED_RMSE and self.acceptance_threshold < 0.0:
            raise ValueError("normalized RMSE threshold must be non-negative")
        if self.statistic is TrendStatistic.SIGNED_SLOPE_AGREEMENT and not (
            0.0 <= self.acceptance_threshold <= 1.0
        ):
            raise ValueError("signed-slope agreement threshold must lie in [0, 1]")
        return self


class G2EvaluationPlan(StrictModel):
    schema_version: Literal["1.0.0"]
    plan_id: str = Field(min_length=1)
    review_status: Literal["pending", "approved", "rejected"]
    reviewer: str | None = None
    reviewed_at: datetime | None = None
    frozen_before_evaluation: bool = False
    metrics: tuple[G2TrendMetric, ...] = Field(min_length=1)
    required_ablation_ids: tuple[str, ...]
    failure_action: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_review_and_protocol(self) -> G2EvaluationPlan:
        decided = self.review_status in {"approved", "rejected"}
        if decided and (not self.reviewer or self.reviewed_at is None):
            raise ValueError("decided G2 plan requires reviewer and reviewed_at")
        if decided and (
            self.reviewed_at is None
            or self.reviewed_at.tzinfo is None
            or self.reviewed_at.utcoffset() is None
        ):
            raise ValueError("G2 plan reviewed_at must include a timezone offset")
        if self.review_status == "pending" and (
            self.reviewer is not None or self.reviewed_at is not None
        ):
            raise ValueError("pending G2 plan cannot claim a reviewer or review time")
        if self.review_status == "approved" and not self.frozen_before_evaluation:
            raise ValueError("approved G2 plan must be frozen before evaluation")
        if self.review_status == "approved" and not self.required_ablation_ids:
            raise ValueError("approved G2 plan requires at least one ablation")
        metric_ids = [metric.metric_id for metric in self.metrics]
        if len(metric_ids) != len(set(metric_ids)):
            raise ValueError("G2 metric IDs must be unique")
        if len(self.required_ablation_ids) != len(set(self.required_ablation_ids)):
            raise ValueError("G2 ablation IDs must be unique")
        return self


class GateInputRequirement(StrictModel):
    requirement_id: str = Field(min_length=1)
    purpose: str = Field(min_length=1)
    path: str | None = None
    expected_sha256: str | None = Field(default=None, pattern=r"^sha256:[0-9a-f]{64}$")
    semantic_validator: SemanticValidator
    approval_field: str | None = None
    accepted_approval_values: tuple[str, ...] = ()

    @field_validator("path")
    @classmethod
    def validate_relative_path(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if "\\" in value:
            raise ValueError("gate input paths must use forward slashes")
        path = PurePosixPath(value)
        if path.is_absolute() or ".." in path.parts or "." in path.parts:
            raise ValueError("gate input paths must stay below the project root")
        return value

    @model_validator(mode="after")
    def validate_approval_contract(self) -> GateInputRequirement:
        if self.path is None and self.expected_sha256 is not None:
            raise ValueError("an unconfigured gate path cannot declare a file hash")
        if (self.approval_field is None) != (not self.accepted_approval_values):
            raise ValueError("approval field and accepted values must be configured together")
        if len(self.accepted_approval_values) != len(set(self.accepted_approval_values)):
            raise ValueError("accepted approval values must be unique")
        return self


class M2G2ReadinessConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    gate_id: str = Field(min_length=1)
    purpose: str = Field(min_length=1)
    evaluation_policy: Literal["readiness_only_no_automatic_scientific_pass"]
    requirements: tuple[GateInputRequirement, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_requirements(self) -> M2G2ReadinessConfig:
        identifiers = [requirement.requirement_id for requirement in self.requirements]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("M2/G2 requirement IDs must be unique")
        return self


@dataclass(frozen=True)
class LoadedM2G2ReadinessConfig:
    config: M2G2ReadinessConfig
    path: Path
    file_hash: str


RequirementStatus = Literal["satisfied", "blocked", "failed"]
ReadinessStatus = Literal["blocked", "failed", "ready_for_evaluation"]


class GateRequirementInspection(StrictModel):
    requirement_id: str
    purpose: str
    path: str | None
    semantic_validator: SemanticValidator
    status: RequirementStatus
    reason_code: str
    expected_sha256: str | None = None
    actual_sha256: str | None = None
    approval_field: str | None = None
    observed_approval_value: str | None = None
    error_type: str | None = None
    error_message: str | None = None


class M2G2ReadinessReport(StrictModel):
    schema_version: Literal["1.0.0"] = "1.0.0"
    gate_id: str
    purpose: str
    evaluation_policy: Literal["readiness_only_no_automatic_scientific_pass"]
    config_file_sha256: str | None = Field(default=None, pattern=r"^sha256:[0-9a-f]{64}$")
    project_root: str
    status: ReadinessStatus
    scientific_gate_decision: Literal["not_evaluated"] = "not_evaluated"
    requirement_count: int = Field(ge=1)
    satisfied_count: int = Field(ge=0)
    blocked_count: int = Field(ge=0)
    failed_count: int = Field(ge=0)
    requirements: tuple[GateRequirementInspection, ...]


def _file_sha256(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def _load_mapping(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    raw: Any = json.loads(text) if path.suffix.lower() == ".json" else yaml.safe_load(text)
    if not isinstance(raw, dict):
        raise ValueError("gate input must contain a YAML or JSON mapping")
    return raw


def _semantic_validate(path: Path, validator: SemanticValidator) -> None:
    if validator is SemanticValidator.YAML_MAPPING:
        _load_mapping(path)
    elif validator is SemanticValidator.ATOMIC_SNAPSHOT:
        load_atomic_snapshot(path)
    elif validator is SemanticValidator.LINE_SELECTION:
        load_line_selection(path)
    elif validator is SemanticValidator.CR_TOPOLOGY:
        load_reduced_cr_topology(path)
    elif validator is SemanticValidator.RATE_SNAPSHOT:
        load_rate_coefficient_snapshot(path)
    elif validator is SemanticValidator.EFFECTIVE_RELAXATION:
        load_effective_relaxation_snapshot(path)
    elif validator is SemanticValidator.EXPERIMENT_INTAKE_REPORT:
        load_experiment_intake_report(path)
    elif validator is SemanticValidator.G2_EVALUATION_PLAN:
        G2EvaluationPlan.model_validate(_load_mapping(path))


def _approval_value(payload: dict[str, Any], field_path: str) -> str | None:
    value: Any = payload
    for component in field_path.split("."):
        if not isinstance(value, dict) or component not in value:
            return None
        value = value[component]
    return str(value) if isinstance(value, (str, int, float, bool)) else None


def load_m2_g2_readiness_config(path: str | Path) -> LoadedM2G2ReadinessConfig:
    """Load a versioned readiness config and retain its exact file identity."""

    resolved = Path(path).resolve()
    return LoadedM2G2ReadinessConfig(
        config=M2G2ReadinessConfig.model_validate(_load_mapping(resolved)),
        path=resolved,
        file_hash=_file_sha256(resolved),
    )


def _requirement_result(
    requirement: GateInputRequirement,
    *,
    status: RequirementStatus,
    reason_code: str,
    actual_sha256: str | None = None,
    observed_approval_value: str | None = None,
    error: Exception | None = None,
) -> GateRequirementInspection:
    return GateRequirementInspection(
        requirement_id=requirement.requirement_id,
        purpose=requirement.purpose,
        path=requirement.path,
        semantic_validator=requirement.semantic_validator,
        status=status,
        reason_code=reason_code,
        expected_sha256=requirement.expected_sha256,
        actual_sha256=actual_sha256,
        approval_field=requirement.approval_field,
        observed_approval_value=observed_approval_value,
        error_type=None if error is None else type(error).__name__,
        error_message=None if error is None else str(error),
    )


def audit_m2_g2_readiness(
    source: M2G2ReadinessConfig | LoadedM2G2ReadinessConfig,
    *,
    project_root: str | Path,
) -> M2G2ReadinessReport:
    """Audit all prerequisites while preserving every blocked or failed requirement."""

    if isinstance(source, LoadedM2G2ReadinessConfig):
        config = source.config
        config_hash = source.file_hash
    else:
        config = source
        config_hash = None
    supplied_root = Path(project_root)
    root = supplied_root.resolve()
    results: list[GateRequirementInspection] = []
    for requirement in config.requirements:
        if requirement.path is None:
            results.append(
                _requirement_result(
                    requirement,
                    status="blocked",
                    reason_code="path_not_configured",
                )
            )
            continue
        candidate = root.joinpath(*PurePosixPath(requirement.path).parts).resolve()
        if not candidate.is_relative_to(root):
            results.append(
                _requirement_result(
                    requirement,
                    status="failed",
                    reason_code="path_escapes_project_root",
                )
            )
            continue
        if not candidate.is_file():
            results.append(
                _requirement_result(
                    requirement,
                    status="blocked",
                    reason_code="file_missing",
                )
            )
            continue
        actual_hash = _file_sha256(candidate)
        if requirement.expected_sha256 is None:
            results.append(
                _requirement_result(
                    requirement,
                    status="blocked",
                    reason_code="expected_hash_not_frozen",
                    actual_sha256=actual_hash,
                )
            )
            continue
        if actual_hash != requirement.expected_sha256:
            results.append(
                _requirement_result(
                    requirement,
                    status="failed",
                    reason_code="file_hash_mismatch",
                    actual_sha256=actual_hash,
                )
            )
            continue
        try:
            _semantic_validate(candidate, requirement.semantic_validator)
            payload = _load_mapping(candidate)
        except (OSError, ValueError, json.JSONDecodeError) as error:
            results.append(
                _requirement_result(
                    requirement,
                    status="failed",
                    reason_code="semantic_validation_failed",
                    actual_sha256=actual_hash,
                    error=error,
                )
            )
            continue
        observed_approval = (
            None
            if requirement.approval_field is None
            else _approval_value(payload, requirement.approval_field)
        )
        if requirement.approval_field is not None and (
            observed_approval not in requirement.accepted_approval_values
        ):
            results.append(
                _requirement_result(
                    requirement,
                    status="blocked",
                    reason_code="approval_not_satisfied",
                    actual_sha256=actual_hash,
                    observed_approval_value=observed_approval,
                )
            )
            continue
        results.append(
            _requirement_result(
                requirement,
                status="satisfied",
                reason_code="requirement_satisfied",
                actual_sha256=actual_hash,
                observed_approval_value=observed_approval,
            )
        )

    failed_count = sum(record.status == "failed" for record in results)
    blocked_count = sum(record.status == "blocked" for record in results)
    if failed_count:
        readiness_status: ReadinessStatus = "failed"
    elif blocked_count:
        readiness_status = "blocked"
    else:
        readiness_status = "ready_for_evaluation"
    return M2G2ReadinessReport(
        gate_id=config.gate_id,
        purpose=config.purpose,
        evaluation_policy=config.evaluation_policy,
        config_file_sha256=config_hash,
        project_root=supplied_root.as_posix(),
        status=readiness_status,
        requirement_count=len(results),
        satisfied_count=len(results) - blocked_count - failed_count,
        blocked_count=blocked_count,
        failed_count=failed_count,
        requirements=tuple(results),
    )


def write_m2_g2_readiness_report(
    report: M2G2ReadinessReport,
    output_path: str | Path,
) -> Path:
    """Write a deterministic readiness report without overwriting an earlier audit."""

    destination = Path(output_path).resolve()
    if destination.exists():
        raise FileExistsError(f"refusing to overwrite existing G2 readiness report: {destination}")
    payload = report.model_dump(mode="json")
    canonical = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    payload["content_sha256"] = hashlib.sha256(canonical).hexdigest()
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return destination
