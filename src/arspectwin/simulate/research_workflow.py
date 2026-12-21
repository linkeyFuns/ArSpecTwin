"""Normalized research workflow: raw spectrum to archived scientific evidence.

This orchestration layer composes the existing read-only research-preparation
adapter, theory/observation comparison, and optional authoritative diagnosis
callbacks. It does not acquire data, implement calibration mathematics, or
create a parallel inversion stack. Raw files stay read-only and every stage
records an explicit status, provenance hash, and blocked reason.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

import numpy as np
from numpy.typing import NDArray

from arspectwin.atomic_io import replace_with_retry
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.research_preparation import (
    PreparedResearchSpectrum,
    compare_theory_with_prepared_spectrum,
    load_research_preparation_package,
)

FloatArray = NDArray[np.float64]
StageStatus = Literal["completed", "blocked", "not_configured", "skipped"]

SOFTWARE_RESPONSIBILITIES: dict[str, str] = {
    "spectro-acq": "实验仪器控制与原始光谱采集；本仓库不重复建设采集系统。",
    "spectra-platform": "光谱标准化与数据后处理；通过规范化只读文件接口交接。",
    "ArSpecTwin": "科学模拟、仪器孪生与参数诊断；不替代上游采集或标准化系统。",
}


@dataclass(frozen=True)
class WorkflowStageRecord:
    stage: str
    status: StageStatus
    details: dict[str, Any]


@dataclass(frozen=True)
class ResearchWorkflowResult:
    workflow_id: str
    status: Literal["completed", "blocked"]
    blocked_reason: str | None
    evidence_level: Literal["E0", "E3"]
    synthetic_test_only: bool
    experimental_validation: Literal[False]
    scientific_validation: Literal["not_validated"]
    raw_files_read_only: Literal[True]
    stages: tuple[WorkflowStageRecord, ...]
    prepared_spectrum: PreparedResearchSpectrum | None
    comparison: Any | None
    diagnosis: Mapping[str, Any] | None
    processing_history: tuple[dict[str, Any], ...]
    software_responsibilities: dict[str, str]


@dataclass(frozen=True)
class WrittenWorkflowArchive:
    manifest_path: Path
    manifest_sha256: str


def _sha256_bytes(payload: bytes) -> str:
    return "sha256:" + hashlib.sha256(payload).hexdigest()


def _stage(stage: str, status: StageStatus, **details: Any) -> WorkflowStageRecord:
    return WorkflowStageRecord(stage=stage, status=status, details=details)


def run_research_workflow(
    *,
    workflow_id: str,
    manifest_path: str | Path,
    data_root: str | Path,
    theoretical_wavelength_m: FloatArray | tuple[float, ...] | None,
    theoretical_values: FloatArray | tuple[float, ...] | None,
    wavelength_medium: WavelengthMedium,
    theory_source_label: str = "unspecified_theory_source",
    diagnosis_provider: (
        Callable[[PreparedResearchSpectrum, Any], Mapping[str, Any]] | None
    ) = None,
    expected_manifest_sha256: str | None = None,
) -> ResearchWorkflowResult:
    """Run the normalized workflow over read-only files and retain all blocks."""

    if not isinstance(workflow_id, str) or not workflow_id.strip():
        raise ValueError("workflow_id is required")
    if not theory_source_label.strip():
        raise ValueError("theory_source_label is required")
    stages: list[WorkflowStageRecord] = []
    history: list[dict[str, Any]] = [
        {
            "workflow_id": workflow_id,
            "step": "workflow_started",
            "software_responsibilities": dict(SOFTWARE_RESPONSIBILITIES),
        }
    ]
    loaded = load_research_preparation_package(
        manifest_path,
        data_root=data_root,
        expected_manifest_sha256=expected_manifest_sha256,
    )
    report = loaded.report
    synthetic = report.synthetic_test_only
    stages.append(_stage(
        "raw_spectrum_read_and_metadata_validation",
        "completed",
        manifest_sha256=report.manifest_sha256,
        basis=report.basis.value,
        source_file_sha256=dict(sorted(report.source_file_sha256.items())),
        raw_read_only=True,
        integration_window_s=list(report.integration_window_s),
        time_bin_edges_s=(
            None if report.time_bin_edges_s is None
            else list(report.time_bin_edges_s)
        ),
    ))
    if loaded.spectrum is None:
        blocked_status = report.status
        stages.append(_stage(
            "instrument_calibration_and_standardization",
            "blocked",
            blocked_status=blocked_status,
            missing_reasons=list(report.missing_reasons),
        ))
        stages.append(_stage("theory_observation_comparison", "skipped"))
        stages.append(_stage("parameter_diagnosis", "skipped"))
        stages.append(_stage(
            "evidence_archive", "not_configured", reason="workflow_blocked",
        ))
        return ResearchWorkflowResult(
            workflow_id=workflow_id,
            status="blocked",
            blocked_reason=blocked_status,
            evidence_level=report.evidence_level,
            synthetic_test_only=synthetic,
            experimental_validation=False,
            scientific_validation="not_validated",
            raw_files_read_only=True,
            stages=tuple(stages),
            prepared_spectrum=None,
            comparison=None,
            diagnosis=None,
            processing_history=tuple(history),
            software_responsibilities=dict(SOFTWARE_RESPONSIBILITIES),
        )

    spectrum = loaded.spectrum
    stages.append(_stage(
        "instrument_calibration_and_standardization",
        "completed",
        observation_wavelength_range_m=list(spectrum.observation_wavelength_range_m),
        wavelength_calibration_wavelength_medium=(
            spectrum.wavelength_calibration_wavelength_medium.value
        ),
        wavelength_calibration_pixel_range=list(
            spectrum.wavelength_calibration_pixel_range
        ),
        relative_response_wavelength_medium=(
            spectrum.relative_response_wavelength_medium.value
        ),
        relative_response_applicability_m=list(
            spectrum.relative_response_applicability_m
        ),
        observation_wavelength_m_sha256=_array_digest(spectrum.wavelength_m),
        raw_counts_sha256=_array_digest(spectrum.raw_counts),
        corrected_counts_sha256=_array_digest(spectrum.corrected_counts),
        theory_separated_from_observation=True,
    ))
    if theoretical_wavelength_m is None or theoretical_values is None:
        comparison_status: StageStatus = "blocked"
        comparison: Any = None
        stages.append(_stage(
            "theory_observation_comparison",
            comparison_status,
            reason="theory_reference_not_supplied",
        ))
    else:
        comparison = compare_theory_with_prepared_spectrum(
            spectrum,
            theoretical_wavelength_m=theoretical_wavelength_m,
            theoretical_values=theoretical_values,
            wavelength_medium=wavelength_medium,
        )
        comparison_status = "completed" if comparison.status == "compared" else "blocked"
        stages.append(_stage(
            "theory_observation_comparison",
            comparison_status,
            theory_source_label=theory_source_label,
            theory_wavelength_medium=wavelength_medium.value,
            reason_code=comparison.reason_code,
            error_message=comparison.error_message,
            max_abs_residual=comparison.max_abs_residual,
            rms_residual=comparison.rms_residual,
            mean_residual=comparison.mean_residual,
            theory_observation_identity_separated=True,
        ))

    diagnosis: Mapping[str, Any] | None = None
    if comparison is None or comparison.status != "compared":
        stages.append(_stage(
            "parameter_diagnosis",
            "blocked",
            reason="theory_observation_comparison_not_ready",
        ))
    elif diagnosis_provider is None:
        stages.append(_stage(
            "parameter_diagnosis",
            "not_configured",
            reason="authoritative_diagnosis_provider_not_configured",
        ))
    else:
        raw_diagnosis = diagnosis_provider(spectrum, comparison)
        if not isinstance(raw_diagnosis, Mapping):
            raise TypeError("diagnosis_provider must return a mapping")
        raw_declared_level = raw_diagnosis.get("evidence_level")
        diagnosis = dict(raw_diagnosis)
        diagnosis = {
            **diagnosis,
            "experimental_validation": False,
            "scientific_validation": "not_validated",
            "evidence_level": "E3" if synthetic else "E0",
        }
        stages.append(_stage(
            "parameter_diagnosis",
            "completed",
            provider_evidence_level=diagnosis.get("evidence_level"),
            provider_declared_evidence_level=raw_declared_level,
            evidence_level_clamped=True,
            experimental_validation=False,
            scientific_validation="not_validated",
            keys=sorted(diagnosis),
        ))

    history.append({
        "step": "preparation_processing_history",
        "records": [dict(item) for item in spectrum.processing_history],
    })
    history.append({
        "step": "workflow_stages_completed",
        "stages": [
            {"stage": item.stage, "status": item.status} for item in stages
        ],
    })
    blocked = any(
        item.status == "blocked"
        and item.stage in (
            "theory_observation_comparison",
            "parameter_diagnosis",
        )
        for item in stages
    )
    diagnosis_unconfigured = any(
        item.stage == "parameter_diagnosis" and item.status == "not_configured"
        for item in stages
    )
    workflow_blocked = blocked or diagnosis_unconfigured
    return ResearchWorkflowResult(
        workflow_id=workflow_id,
        status="blocked" if workflow_blocked else "completed",
        blocked_reason=(
            "theory_observation_comparison_not_ready" if blocked
            else "authoritative_diagnosis_provider_not_configured"
            if diagnosis_unconfigured else None
        ),
        evidence_level=report.evidence_level,
        synthetic_test_only=synthetic,
        experimental_validation=False,
        scientific_validation="not_validated",
        raw_files_read_only=True,
        stages=tuple(stages),
        prepared_spectrum=spectrum,
        comparison=comparison,
        diagnosis=diagnosis,
        processing_history=tuple(history),
        software_responsibilities=dict(SOFTWARE_RESPONSIBILITIES),
    )


def _array_digest(values: tuple[float, ...]) -> str:
    array = np.ascontiguousarray(np.asarray(values, dtype=np.float64))
    return "sha256:" + hashlib.sha256(array.tobytes()).hexdigest()


def write_research_workflow_archive(
    result: ResearchWorkflowResult,
    output_directory: str | Path,
    *,
    requester_notes: str = "",
) -> WrittenWorkflowArchive:
    """Write a traceable evidence archive without copying raw experimental files."""

    directory = Path(output_directory).resolve()
    if directory.exists():
        raise FileExistsError(f"refusing to overwrite existing workflow archive: {directory}")
    directory.mkdir(parents=True, exist_ok=False)
    manifest_path = directory / "research-workflow.manifest.json"
    payload: dict[str, Any] = {
        "schema_version": "arspectwin-research-workflow/1.0.0",
        "workflow_id": result.workflow_id,
        "status": result.status,
        "blocked_reason": result.blocked_reason,
        "evidence_level": result.evidence_level,
        "synthetic_test_only": result.synthetic_test_only,
        "experimental_validation": False,
        "scientific_validation": "not_validated",
        "raw_files_read_only": True,
        "stages": [
            {
                "stage": item.stage,
                "status": item.status,
                "details": item.details,
            }
            for item in result.stages
        ],
        "prepared_spectrum_sha256": (
            None if result.prepared_spectrum is None
            else {
                "manifest_sha256": result.prepared_spectrum.manifest_sha256,
                "wavelength_m_sha256": _array_digest(
                    result.prepared_spectrum.wavelength_m
                ),
                "raw_counts_sha256": _array_digest(
                    result.prepared_spectrum.raw_counts
                ),
                "corrected_counts_sha256": _array_digest(
                    result.prepared_spectrum.corrected_counts
                ),
                "source_file_sha256": dict(
                    sorted(result.prepared_spectrum.source_file_sha256.items())
                ),
            }
        ),
        "comparison": (
            None if result.comparison is None
            else result.comparison.model_dump(mode="json")
        ),
        "diagnosis": (
            None if result.diagnosis is None
            else _json_safe(result.diagnosis)
        ),
        "processing_history": list(result.processing_history),
        "software_responsibilities": dict(result.software_responsibilities),
        "requester_notes": requester_notes,
    }
    raw = (
        json.dumps(payload, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
    ).encode("utf-8")
    temporary = manifest_path.with_name(
        manifest_path.name + "." + uuid4().hex + ".tmp"
    )
    try:
        temporary.write_bytes(raw)
        replace_with_retry(temporary, manifest_path)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return WrittenWorkflowArchive(
        manifest_path=manifest_path,
        manifest_sha256=_sha256_bytes(raw),
    )


def _json_safe(value: Any) -> Any:
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return value


def validate_research_workflow_archive(
    manifest_path: str | Path,
    *,
    expected_manifest_sha256: str | None = None,
) -> dict[str, Any]:
    """Validate workflow archive evidence boundaries and optional manifest hash."""

    path = Path(manifest_path)
    raw = path.read_bytes()
    if expected_manifest_sha256 is not None:
        actual = _sha256_bytes(raw)
        if actual != expected_manifest_sha256:
            raise ValueError("workflow archive manifest hash mismatch")
    def _reject_constant(token: str) -> Any:
        raise ValueError(f"non-standard JSON constant is not allowed: {token}")

    payload = json.loads(raw.decode("utf-8"), parse_constant=_reject_constant)
    if not isinstance(payload, dict):
        raise ValueError("workflow archive manifest must be a JSON object")
    if payload.get("schema_version") != "arspectwin-research-workflow/1.0.0":
        raise ValueError("unsupported workflow archive schema")
    if payload.get("status") not in ("completed", "blocked"):
        raise ValueError("workflow archive status is invalid")
    blocked_reason = payload.get("blocked_reason")
    if payload.get("status") == "completed" and blocked_reason is not None:
        raise ValueError("completed workflow archive cannot carry blocked_reason")
    if payload.get("status") == "blocked" and not (
        isinstance(blocked_reason, str) and blocked_reason.strip()
    ):
        raise ValueError("blocked workflow archive requires blocked_reason")
    synthetic = payload.get("synthetic_test_only")
    if not isinstance(synthetic, bool):
        raise ValueError("workflow archive synthetic_test_only must be boolean")
    if (
        payload.get("raw_files_read_only") is not True
        or payload.get("experimental_validation") is not False
        or payload.get("scientific_validation") != "not_validated"
    ):
        raise ValueError("workflow archive must preserve read-only and no-validation boundary")
    if payload.get("evidence_level") not in ("E0", "E3"):
        raise ValueError("workflow archive evidence level must be E0 or E3")
    if synthetic and payload.get("evidence_level") != "E3":
        raise ValueError("synthetic workflow evidence must stay E3")
    if not synthetic and payload.get("evidence_level") != "E0":
        raise ValueError("experimental workflow interface must stay E0")
    diagnosis = payload.get("diagnosis")
    if diagnosis is not None:
        if not isinstance(diagnosis, dict):
            raise ValueError("workflow diagnosis payload must be an object")
        if diagnosis.get("experimental_validation") is not False or diagnosis.get(
            "scientific_validation"
        ) != "not_validated":
            raise ValueError("workflow diagnosis must not claim validation")
        if diagnosis.get("evidence_level") != ("E3" if synthetic else "E0"):
            raise ValueError("workflow diagnosis evidence level was not clamped")
    stages = payload.get("stages")
    if not isinstance(stages, list) or not stages:
        raise ValueError("workflow archive requires stage records")
    allowed_stages = {
        "raw_spectrum_read_and_metadata_validation",
        "instrument_calibration_and_standardization",
        "theory_observation_comparison",
        "parameter_diagnosis",
        "evidence_archive",
    }
    expected_order = [
        "raw_spectrum_read_and_metadata_validation",
        "instrument_calibration_and_standardization",
        "theory_observation_comparison",
        "parameter_diagnosis",
        "evidence_archive",
    ]
    stage_names = []
    stage_by_name: dict[str, dict[str, Any]] = {}
    for stage in stages:
        if not isinstance(stage, dict) or stage.get("stage") not in allowed_stages:
            raise ValueError("workflow stage record is invalid")
        if stage.get("status") not in {
            "completed", "blocked", "not_configured", "skipped",
        }:
            raise ValueError("workflow stage status is invalid")
        stage_names.append(stage["stage"])
        stage_by_name[stage["stage"]] = stage
    if len(stage_names) not in (4, 5) or stage_names != expected_order[:len(stage_names)]:
        raise ValueError("workflow stage order is invalid")
    if len(stage_names) == 5 and stage_by_name["evidence_archive"]["status"] != (
        "not_configured"
    ):
        raise ValueError("workflow evidence_archive stage is invalid")
    diagnosis_stage = stage_by_name["parameter_diagnosis"]
    status = payload.get("status")
    prepared_sha = payload.get("prepared_spectrum_sha256")
    if status == "completed":
        if len(stage_names) != 4 or any(
            stage["status"] != "completed" for stage in stages
        ):
            raise ValueError("completed workflow archive requires all stages completed")
        if diagnosis is None:
            raise ValueError("completed workflow archive requires diagnosis payload")
        if not isinstance(prepared_sha, dict):
            raise ValueError("completed workflow archive requires prepared spectrum hash")
    else:
        if all(stage["status"] == "completed" for stage in stages):
            raise ValueError("blocked workflow archive requires a non-completed stage")
        if diagnosis_stage["status"] == "completed":
            raise ValueError("blocked workflow archive cannot carry completed diagnosis")
        if len(stage_names) == 5:
            if prepared_sha is not None:
                raise ValueError(
                    "blocked workflow archive with evidence_archive requires no prepared "
                    "spectrum"
                )
            if blocked_reason not in (
                "blocked_missing_calibration", "blocked_missing_authorization",
            ):
                raise ValueError(
                    "blocked workflow archive with evidence_archive requires prerequisite "
                    "blocked_reason"
                )
            if (
                stage_by_name["raw_spectrum_read_and_metadata_validation"]["status"]
                != "completed"
                or stage_by_name["instrument_calibration_and_standardization"]["status"]
                != "blocked"
                or stage_by_name["theory_observation_comparison"]["status"] != "skipped"
                or stage_by_name["parameter_diagnosis"]["status"] != "skipped"
            ):
                raise ValueError(
                    "blocked workflow archive prerequisite stages are inconsistent"
                )
        elif not isinstance(prepared_sha, dict):
            raise ValueError("blocked workflow archive requires prepared spectrum hash")
    if diagnosis is not None and diagnosis_stage["status"] != "completed":
        raise ValueError("diagnosis payload requires completed diagnosis stage")
    return payload
