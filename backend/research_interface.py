"""Read-only REST adapter for research preparation and normalized workflow reports.

This module only validates repository-relative paths, delegates to the authoritative
``arspectwin.simulate.research_preparation`` / ``research_workflow`` modules, and
returns strict read-only reports. It never writes raw data, mutates archives, grants
experimental validation, or exposes offline atomic format parsers to the web UI.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Mapping
from pathlib import Path, PurePosixPath
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from arspectwin.common.filesystem import reject_linked_path
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.research_preparation import (
    PreparationBasis,
    ResearchComparisonReport,
    ResearchPreparationReport,
    load_research_preparation_package,
)
from arspectwin.simulate.research_workflow import (
    SOFTWARE_RESPONSIBILITIES,
    run_research_workflow,
    validate_research_workflow_archive,
)
from backend.errors import (
    SimulatorInvalidRequestError,
    SimulatorUnavailableError,
)
from backend.runs import PROJECT_ROOT, display_path, sanitize_paths

_STAGE_NAMES: tuple[str, ...] = (
    "raw_spectrum_read_and_metadata_validation",
    "instrument_calibration_and_standardization",
    "theory_observation_comparison",
    "parameter_diagnosis",
    "evidence_archive",
)
_STAGE_STATUS = Literal["completed", "blocked", "not_configured", "skipped"]
_DIGEST = r"^sha256:[0-9a-f]{64}$"


def _array_sha256(values: tuple[float, ...] | list[float]) -> str:
    array = np.ascontiguousarray(np.asarray(values, dtype="<f8"))
    return "sha256:" + hashlib.sha256(array.tobytes()).hexdigest()


_ABSOLUTE_PATH = re.compile(
    r"""(?<![\w:./\\-])(?:[A-Za-z]:[\\/]|\\\\|/)[^\s"'<>|,;]+"""
)


def _absolute_path_basename(match: re.Match[str]) -> str:
    raw = match.group(0)
    trimmed = raw.rstrip(".:")
    suffix = raw[len(trimmed):]
    parts = [part for part in re.split(r"[\\/]+", trimmed) if part]
    if not parts or (len(parts) == 1 and parts[0].endswith(":")):
        return "[host path omitted]" + suffix
    return parts[-1] + suffix


def _sanitize_text(value: str, root: Path | None = None) -> str:
    """Remove repo roots and any remaining host absolute paths from text."""
    cleaned = sanitize_paths(value)
    if root is not None:
        resolved = root.resolve()
        prefixes = {
            str(resolved),
            resolved.as_posix(),
            str(resolved).replace("\\", "\\\\"),
        }
        for prefix in sorted(prefixes, key=len, reverse=True):
            for separator in ("/", "\\"):
                cleaned = cleaned.replace(prefix + separator, "")
            cleaned = cleaned.replace(prefix, "")
    return _ABSOLUTE_PATH.sub(_absolute_path_basename, cleaned)


def _scrub(value: Any, *, root: Path | None = None) -> Any:
    """Convert to strict JSON-safe primitives; reject non-finite values and scrub paths."""
    if isinstance(value, (str,)):
        return _sanitize_text(value, root)
    if value is None or isinstance(value, (bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("non-finite value is not valid strict JSON")
        return value
    if isinstance(value, np.generic):
        return _scrub(value.item(), root=root)
    if isinstance(value, np.ndarray):
        return _scrub(value.tolist(), root=root)
    if isinstance(value, Mapping):
        return {str(key): _scrub(item, root=root) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_scrub(item, root=root) for item in value]
    if hasattr(value, "model_dump"):
        return _scrub(value.model_dump(mode="json"), root=root)
    raise TypeError(f"unsupported strict JSON value: {type(value).__name__}")


class ResearchPreparationStatusResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    protocol_id: str = "EXP-AR-v1.0.0"
    interface_status: Literal["read_only_interface_only"] = "read_only_interface_only"
    preparation_read_only: Literal[True] = True
    workflow_read_only: Literal[True] = True
    experimental_validation: Literal[False] = False
    scientific_validation: Literal["not_validated"] = "not_validated"
    evidence_level_interface: Literal["E0"] = "E0"
    evidence_level_synthetic_fixture: Literal["E3"] = "E3"
    offline_adf_parsers_exposed: Literal[False] = False
    stages: list[str]
    software_responsibilities: dict[str, str]
    boundary_note: str


class ResearchPreparationInspectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    manifest_path: str = Field(min_length=1, max_length=500)
    data_root: str = Field(min_length=1, max_length=500)
    expected_manifest_sha256: str | None = Field(default=None, pattern=_DIGEST)


class PreparedSpectrumSummary(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    preparation_id: str
    basis: PreparationBasis
    manifest_sha256: str
    synthetic_test_only: bool
    wavelength_medium: Literal["vacuum", "air"]
    pixel_count: int
    wavelength_range_m: tuple[float, float]
    corrected_counts_sha256: str
    source_file_sha256: dict[str, str]
    processing_history_steps: list[str]


class ResearchPreparationInspectResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    manifest_path: str
    data_root: str
    report: ResearchPreparationReport
    spectrum_summary: PreparedSpectrumSummary | None = None
    raw_files_read_only: Literal[True] = True
    experimental_validation: Literal[False] = False
    scientific_validation: Literal["not_validated"] = "not_validated"


class ResearchWorkflowReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    workflow_id: str = Field(min_length=1, max_length=120)
    manifest_path: str = Field(min_length=1, max_length=500)
    data_root: str = Field(min_length=1, max_length=500)
    expected_manifest_sha256: str | None = Field(default=None, pattern=_DIGEST)
    theoretical_wavelength_m: tuple[float, ...] | None = None
    theoretical_values: tuple[float, ...] | None = None
    wavelength_medium: Literal["vacuum", "air"] = "vacuum"
    theory_source_label: str = Field(
        default="unspecified_theory_source", min_length=1, max_length=200
    )

    @model_validator(mode="after")
    def _validate_theory_pair(self) -> ResearchWorkflowReportRequest:
        if (self.theoretical_wavelength_m is None) != (self.theoretical_values is None):
            raise ValueError(
                "theoretical_wavelength_m and theoretical_values must be provided together"
            )
        if self.theoretical_wavelength_m is not None and self.theoretical_values is not None:
            if len(self.theoretical_wavelength_m) != len(self.theoretical_values):
                raise ValueError("theory wavelength and value arrays must have equal length")
            if len(self.theoretical_wavelength_m) < 2:
                raise ValueError("theory arrays require at least two points")
            if len(self.theoretical_wavelength_m) > 20000:
                raise ValueError("theory arrays exceed the 20000 point read-only budget")
            if any(
                not math.isfinite(value)
                for value in (*self.theoretical_wavelength_m, *self.theoretical_values)
            ):
                raise ValueError("theory arrays must contain only finite numbers")
        return self


class ResearchWorkflowStageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    stage: str
    status: _STAGE_STATUS
    details: dict[str, Any]


class ResearchWorkflowReportResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    workflow_id: str
    status: Literal["completed", "blocked"]
    blocked_reason: str | None
    evidence_level: Literal["E0", "E3"]
    synthetic_test_only: bool
    experimental_validation: Literal[False] = False
    scientific_validation: Literal["not_validated"] = "not_validated"
    raw_files_read_only: Literal[True] = True
    diagnosis_provider_configured: Literal[False] = False
    stages: list[ResearchWorkflowStageResponse]
    comparison: ResearchComparisonReport | None = None
    prepared_spectrum_summary: PreparedSpectrumSummary | None = None
    software_responsibilities: dict[str, str]
    processing_history: list[dict[str, Any]]


class ResearchWorkflowArchiveValidationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    archive_path: str = Field(min_length=1, max_length=500)
    expected_manifest_sha256: str | None = Field(default=None, pattern=_DIGEST)


class ResearchWorkflowArchiveValidationResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    archive_path: str
    manifest_sha256: str
    schema_version: Literal["arspectwin-research-workflow/1.0.0"]
    workflow_id: str
    status: Literal["completed", "blocked"]
    blocked_reason: str | None
    evidence_level: Literal["E0", "E3"]
    synthetic_test_only: bool
    experimental_validation: Literal[False] = False
    scientific_validation: Literal["not_validated"] = "not_validated"
    raw_files_read_only: Literal[True] = True
    stages: list[ResearchWorkflowStageResponse]
    software_responsibilities: dict[str, str]


def _resolve_repo_relative(root: Path, raw_value: str, label: str) -> Path:
    """Resolve a clean repo-relative POSIX path while rejecting traversal and links."""
    if not raw_value.strip() or "\\" in raw_value or "\x00" in raw_value:
        raise SimulatorInvalidRequestError(f"{label} must be a clean repo-relative POSIX path")
    pure = PurePosixPath(raw_value)
    if (
        pure.is_absolute()
        or raw_value.startswith("/")
        or ":" in pure.parts[0]
        or ".." in pure.parts
        or "." in pure.parts
    ):
        raise SimulatorInvalidRequestError(f"{label} must stay inside the repository root")
    resolved_root = root.resolve()
    current = resolved_root
    try:
        reject_linked_path(current)
        for part in pure.parts:
            current = current / part
            reject_linked_path(current)
    except (OSError, ValueError) as error:
        raise SimulatorInvalidRequestError(
            _sanitize_text(f"{label} must not traverse linked paths: {error}", root)
        ) from error
    resolved = current.resolve()
    if not resolved.is_relative_to(resolved_root):
        raise SimulatorInvalidRequestError(f"{label} resolves outside the repository root")
    return resolved


def _summary_from_prepared_spectrum(result: Any) -> PreparedSpectrumSummary | None:
    spectrum = result
    if spectrum is None:
        return None
    return PreparedSpectrumSummary(
        preparation_id=spectrum.preparation_id,
        basis=spectrum.basis,
        manifest_sha256=spectrum.manifest_sha256,
        synthetic_test_only=spectrum.synthetic_test_only,
        wavelength_medium=spectrum.wavelength_medium.value,
        pixel_count=len(spectrum.pixel_index),
        wavelength_range_m=(
            float(spectrum.wavelength_m[0]),
            float(spectrum.wavelength_m[-1]),
        ),
        corrected_counts_sha256=_array_sha256(spectrum.corrected_counts),
        source_file_sha256=dict(sorted(spectrum.source_file_sha256.items())),
        processing_history_steps=[str(step["step"]) for step in spectrum.processing_history],
    )


class ResearchInterfaceService:
    """Thin read-only adapter over research preparation and workflow core modules."""

    def __init__(self, *, project_root: Path = PROJECT_ROOT) -> None:
        self._project_root = Path(project_root)

    def preparation_status(self) -> ResearchPreparationStatusResponse:
        return ResearchPreparationStatusResponse(
            stages=list(_STAGE_NAMES),
            software_responsibilities=dict(SOFTWARE_RESPONSIBILITIES),
            boundary_note=(
                "Read-only research preparation/workflow interface only; raw files are "
                "hash-bound and never modified, EXP-AR-v1.0.0 remains PAUSED/BLOCKED, "
                "and no experimental validation (E4-E6) is claimed."
            ),
        )

    def inspect_preparation(
        self, request: ResearchPreparationInspectRequest
    ) -> ResearchPreparationInspectResponse:
        manifest = _resolve_repo_relative(
            self._project_root, request.manifest_path, "manifest_path"
        )
        data_root = _resolve_repo_relative(self._project_root, request.data_root, "data_root")
        if not data_root.is_dir():
            raise SimulatorUnavailableError(
                f"research preparation data_root directory not found: {display_path(data_root)}"
            )
        if not manifest.is_file():
            raise SimulatorUnavailableError(
                f"research preparation manifest not found: {display_path(manifest)}"
            )
        if not manifest.is_relative_to(data_root):
            raise SimulatorInvalidRequestError("manifest_path must stay below data_root")
        try:
            loaded = load_research_preparation_package(
                manifest,
                data_root=data_root,
                expected_manifest_sha256=request.expected_manifest_sha256,
            )
        except FileNotFoundError as error:
            raise SimulatorUnavailableError(
                _sanitize_text(f"research preparation file missing: {error}", self._project_root)
            ) from error
        except OSError as error:
            raise SimulatorUnavailableError(
                _sanitize_text(f"research preparation file unreadable: {error}", self._project_root)
            ) from error
        except (ValueError, TypeError, KeyError) as error:
            raise SimulatorUnavailableError(
                _sanitize_text(
                    f"research preparation manifest/data invalid: {error}",
                    self._project_root,
                )
            ) from error
        try:
            scrubbed_report = ResearchPreparationReport.model_validate(
                _scrub(loaded.report.model_dump(mode="json"), root=self._project_root)
            )
            summary = _summary_from_prepared_spectrum(loaded.spectrum)
            if summary is not None:
                summary = PreparedSpectrumSummary.model_validate(
                    _scrub(summary.model_dump(mode="json"), root=self._project_root)
                )
        except (ValueError, TypeError) as error:
            raise SimulatorUnavailableError(
                _sanitize_text(f"research preparation report invalid: {error}", self._project_root)
            ) from error
        return ResearchPreparationInspectResponse(
            manifest_path=PurePosixPath(request.manifest_path).as_posix(),
            data_root=PurePosixPath(request.data_root).as_posix(),
            report=scrubbed_report,
            spectrum_summary=summary,
        )

    def workflow_report(
        self, request: ResearchWorkflowReportRequest
    ) -> ResearchWorkflowReportResponse:
        manifest = _resolve_repo_relative(
            self._project_root, request.manifest_path, "manifest_path"
        )
        data_root = _resolve_repo_relative(self._project_root, request.data_root, "data_root")
        if not data_root.is_dir():
            raise SimulatorUnavailableError(
                f"research workflow data_root directory not found: {display_path(data_root)}"
            )
        if not manifest.is_file():
            raise SimulatorUnavailableError(
                f"research workflow manifest not found: {display_path(manifest)}"
            )
        if not manifest.is_relative_to(data_root):
            raise SimulatorInvalidRequestError("manifest_path must stay below data_root")
        try:
            result = run_research_workflow(
                workflow_id=request.workflow_id,
                manifest_path=manifest,
                data_root=data_root,
                theoretical_wavelength_m=request.theoretical_wavelength_m,
                theoretical_values=request.theoretical_values,
                wavelength_medium=WavelengthMedium(request.wavelength_medium),
                theory_source_label=request.theory_source_label,
                diagnosis_provider=None,
                expected_manifest_sha256=request.expected_manifest_sha256,
            )
        except FileNotFoundError as error:
            raise SimulatorUnavailableError(
                _sanitize_text(f"research workflow file missing: {error}", self._project_root)
            ) from error
        except OSError as error:
            raise SimulatorUnavailableError(
                _sanitize_text(f"research workflow file unreadable: {error}", self._project_root)
            ) from error
        except (ValueError, TypeError, KeyError) as error:
            raise SimulatorUnavailableError(
                _sanitize_text(f"research workflow input invalid: {error}", self._project_root)
            ) from error
        try:
            stages = [
                ResearchWorkflowStageResponse(
                    stage=item.stage,
                    status=item.status,
                    details=_scrub(item.details, root=self._project_root),
                )
                for item in result.stages
            ]
            summary = _summary_from_prepared_spectrum(result.prepared_spectrum)
            if summary is not None:
                summary = PreparedSpectrumSummary.model_validate(
                    _scrub(summary.model_dump(mode="json"), root=self._project_root)
                )
            comparison: ResearchComparisonReport | None = None
            if result.comparison is not None:
                comparison = ResearchComparisonReport.model_validate(
                    _scrub(result.comparison.model_dump(mode="json"), root=self._project_root)
                )
            response = ResearchWorkflowReportResponse(
                workflow_id=result.workflow_id,
                status=result.status,
                blocked_reason=result.blocked_reason,
                evidence_level=result.evidence_level,
                synthetic_test_only=result.synthetic_test_only,
                stages=stages,
                comparison=comparison,
                prepared_spectrum_summary=summary,
                software_responsibilities=dict(result.software_responsibilities),
                processing_history=_scrub(list(result.processing_history), root=self._project_root),
            )
        except (ValueError, TypeError) as error:
            raise SimulatorUnavailableError(
                _sanitize_text(f"research workflow report invalid: {error}", self._project_root)
            ) from error
        return response

    def validate_workflow_archive(
        self, request: ResearchWorkflowArchiveValidationRequest
    ) -> ResearchWorkflowArchiveValidationResponse:
        archive_path = _resolve_repo_relative(
            self._project_root, request.archive_path, "archive_path"
        )
        if not archive_path.is_file():
            raise SimulatorUnavailableError(
                f"research workflow archive not found: {display_path(archive_path)}"
            )
        try:
            payload = validate_research_workflow_archive(
                archive_path,
                expected_manifest_sha256=request.expected_manifest_sha256,
            )
            archive_bytes = archive_path.read_bytes()
            manifest_sha = "sha256:" + hashlib.sha256(archive_bytes).hexdigest()
            stages = [
                ResearchWorkflowStageResponse(
                    stage=item["stage"],
                    status=item["status"],
                    details=_scrub(item.get("details", {}), root=self._project_root),
                )
                for item in payload["stages"]
            ]
            response = ResearchWorkflowArchiveValidationResponse(
                archive_path=PurePosixPath(request.archive_path).as_posix(),
                manifest_sha256=manifest_sha,
                schema_version=payload["schema_version"],
                workflow_id=payload["workflow_id"],
                status=payload["status"],
                blocked_reason=payload["blocked_reason"],
                evidence_level=payload["evidence_level"],
                synthetic_test_only=payload["synthetic_test_only"],
                stages=stages,
                software_responsibilities=dict(payload["software_responsibilities"]),
            )
        except (OSError, ValueError, TypeError, KeyError, UnicodeError) as error:
            raise SimulatorUnavailableError(
                _sanitize_text(f"research workflow archive invalid: {error}", self._project_root)
            ) from error
        return response


service = ResearchInterfaceService()

__all__ = [
    "PreparedSpectrumSummary",
    "ResearchInterfaceService",
    "ResearchPreparationInspectRequest",
    "ResearchPreparationInspectResponse",
    "ResearchPreparationStatusResponse",
    "ResearchWorkflowArchiveValidationRequest",
    "ResearchWorkflowArchiveValidationResponse",
    "ResearchWorkflowReportRequest",
    "ResearchWorkflowReportResponse",
    "ResearchWorkflowStageResponse",
    "service",
]
