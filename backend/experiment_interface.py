"""Read-only surface for the preserved real experimental data contract (EXP-AR-v1.0.0).

Exposes calibration acquisition and preprocessing contracts plus non-destructive intake inspection
without altering any experimental gate or mixing simulation assumptions with measured data.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath
from typing import Literal

from pydantic import BaseModel, Field

from arspectwin.experiment.calibration_request import load_calibration_acquisition_request_config
from arspectwin.experiment.intake import (
    ExperimentFileRole,
    inspect_experiment_intake,
    load_experiment_intake_manifest,
)
from arspectwin.experiment.preprocess import load_experimental_preprocessing_config
from backend.errors import (
    SimulatorInvalidRequestError,
    SimulatorUnavailableError,
)
from backend.errors import (
    sanitize_error as _sanitize_error,
)
from backend.runs import PROJECT_ROOT, display_path

DEFAULT_CALIBRATION_REQUEST = (
    PROJECT_ROOT
    / "configs"
    / "experiments"
    / "generic_oes_calibration_acquisition_request_v0.1.0.yaml"
)
DEFAULT_PREPROCESSING_CONFIG = (
    PROJECT_ROOT / "configs" / "experiments" / "generic_oes_preprocessing_interface_v0.1.0.yaml"
)
DEFAULT_CALIBRATION_DIR = PROJECT_ROOT / "data" / "calibration"


class RoleSchemaRequirement(BaseModel):
    """Required SI columns and units for one EXP-AR-v1.0.0 CSV file role."""

    role: str
    required_columns: list[str]
    units: dict[str, str]


class ExperimentInterfaceStatusResponse(BaseModel):
    """Read-only readiness status of the preserved EXP-AR-v1.0.0 experimental intake interface."""

    protocol_id: str = "EXP-AR-v1.0.0"
    interface_preserved: bool = True
    experimental_data_present: bool
    readiness_status: str
    device_connection_status: Literal["paused"] = "paused"
    calibration_validation_status: Literal["blocked"] = "blocked"
    calibration_dir: str
    calibration_file_count: int
    calibration_request_id: str
    calibration_request_path: str
    calibration_request_sha256: str
    calibration_review_status: str
    required_calibration_roles: list[str]
    preprocessing_id: str
    preprocessing_path: str
    preprocessing_sha256: str
    preprocessing_review_status: str
    dark_subtraction_enabled: bool
    negative_corrected_counts_policy: str
    uncertainty_mode: str
    role_schemas: list[RoleSchemaRequirement]
    human_review_gates: list[str]


class ExperimentIntakeInspectRequest(BaseModel):
    """Repo-relative paths for read-only EXP-AR-v1.0.0 intake verification."""

    manifest_path: str = Field(min_length=1, max_length=260)
    data_root: str = Field(min_length=1, max_length=260)


class ExperimentFileAuditSummary(BaseModel):
    """Audit outcome for one experimental or calibration CSV declared in an intake manifest."""

    file_id: str
    role: str
    relative_path: str
    status: str
    reasons: list[str]


class ExperimentMeasurementAuditSummary(BaseModel):
    """Audit outcome for one experimental measurement record."""

    measurement_id: str
    condition_id: str
    replicate_id: str
    dataset_role: str
    status: str
    blocking_file_ids: list[str]


class ExperimentIntakeInspectResponse(BaseModel):
    """Non-destructive EXP-AR-v1.0.0 intake audit summary with repo-relative paths only."""

    intake_id: str
    experiment_protocol_id: str
    instrument_id: str
    manifest_path: str
    manifest_file_sha256: str
    data_root: str
    status: str
    human_review_status: str
    file_count: int
    verified_file_count: int
    failed_file_count: int
    measurement_count: int
    machine_valid_measurement_count: int
    blocked_measurement_count: int
    files: list[ExperimentFileAuditSummary]
    measurements: list[ExperimentMeasurementAuditSummary]


ROLE_SCHEMA_REQUIREMENTS: tuple[RoleSchemaRequirement, ...] = (
    RoleSchemaRequirement(
        role=ExperimentFileRole.SAMPLE_SPECTRUM.value,
        required_columns=["pixel_index (or wavelength_m)", "counts"],
        units={"pixel_index": "dimensionless", "wavelength_m": "m", "counts": "count"},
    ),
    RoleSchemaRequirement(
        role=ExperimentFileRole.DARK_SPECTRUM.value,
        required_columns=["pixel_index (or wavelength_m)", "counts"],
        units={"pixel_index": "dimensionless", "wavelength_m": "m", "counts": "count"},
    ),
    RoleSchemaRequirement(
        role=ExperimentFileRole.WAVELENGTH_CALIBRATION.value,
        required_columns=["pixel_index", "wavelength_m", "wavelength_standard_uncertainty_m"],
        units={
            "pixel_index": "dimensionless",
            "wavelength_m": "m",
            "wavelength_standard_uncertainty_m": "m",
        },
    ),
    RoleSchemaRequirement(
        role=ExperimentFileRole.ILSF_CALIBRATION.value,
        required_columns=["wavelength_m", "ilsf_fwhm_m", "ilsf_lorentz_fraction"],
        units={
            "wavelength_m": "m",
            "ilsf_fwhm_m": "m",
            "ilsf_lorentz_fraction": "dimensionless",
        },
    ),
    RoleSchemaRequirement(
        role=ExperimentFileRole.RELATIVE_RESPONSE_CALIBRATION.value,
        required_columns=["wavelength_m", "relative_response", "relative_standard_uncertainty"],
        units={
            "wavelength_m": "m",
            "relative_response": "dimensionless",
            "relative_standard_uncertainty": "dimensionless",
        },
    ),
    RoleSchemaRequirement(
        role=ExperimentFileRole.DETECTOR_MASK.value,
        required_columns=["pixel_index", "saturated", "bad_pixel", "cosmic_ray"],
        units={
            "pixel_index": "dimensionless",
            "saturated": "dimensionless",
            "bad_pixel": "dimensionless",
            "cosmic_ray": "dimensionless",
        },
    ),
)

HUMAN_REVIEW_GATES: tuple[str, ...] = (
    "Machine intake validation only yields ready_for_human_review; it never authorizes inversion.",
    "Simulation instrument presets (generic_silicon_oes_v1) cannot substitute for measured "
    "calibration.",
    "Dark subtraction requires matched exposure and detector settings; negative counts are "
    "retained.",
    "Weighted experimental likelihood stays blocked until reviewed CountVarianceProvider and full "
    "count^2 calibration covariance snapshot are both supplied and approved.",
)


def _resolve_repo_relative(root: Path, raw_value: str, label: str) -> Path:
    if "\\" in raw_value:
        raise SimulatorInvalidRequestError(f"{label} must use forward slashes and be repo-relative")
    pure = PurePosixPath(raw_value)
    if pure.is_absolute() or ".." in pure.parts or raw_value.startswith("/"):
        raise SimulatorInvalidRequestError(f"{label} must stay inside the repository root")
    resolved_root = root.resolve()
    candidate = (resolved_root / pure).resolve()
    if not candidate.is_relative_to(resolved_root):
        raise SimulatorInvalidRequestError(f"{label} resolves outside the repository root")
    return candidate


class ExperimentInterfaceService:
    """Read-only adapter over the EXP-AR-v1.0.0 experimental intake and calibration contracts."""

    def __init__(
        self,
        *,
        project_root: Path = PROJECT_ROOT,
        calibration_request_path: Path = DEFAULT_CALIBRATION_REQUEST,
        preprocessing_config_path: Path = DEFAULT_PREPROCESSING_CONFIG,
        calibration_dir: Path = DEFAULT_CALIBRATION_DIR,
    ) -> None:
        self._project_root = project_root
        self._calibration_request_path = calibration_request_path
        self._preprocessing_config_path = preprocessing_config_path
        self._calibration_dir = calibration_dir

    def status(self) -> ExperimentInterfaceStatusResponse:
        cal_req = load_calibration_acquisition_request_config(self._calibration_request_path)
        preproc = load_experimental_preprocessing_config(self._preprocessing_config_path)
        cal_files = (
            [
                p
                for p in self._calibration_dir.rglob("*")
                if p.is_file() and p.name != ".gitkeep"
            ]
            if self._calibration_dir.is_dir()
            else []
        )
        present = len(cal_files) > 0
        readiness = (
            "local_files_detected_pending_intake" if present else "awaiting_experimental_data"
        )
        return ExperimentInterfaceStatusResponse(
            experimental_data_present=present,
            readiness_status=readiness,
            calibration_dir=display_path(self._calibration_dir),
            calibration_file_count=len(cal_files),
            calibration_request_id=cal_req.config.request_id,
            calibration_request_path=display_path(cal_req.path),
            calibration_request_sha256=cal_req.file_hash,
            calibration_review_status=cal_req.config.review_status,
            required_calibration_roles=list(cal_req.config.required_roles),
            preprocessing_id=preproc.config.preprocessing_id,
            preprocessing_path=display_path(preproc.path),
            preprocessing_sha256=preproc.file_hash,
            preprocessing_review_status=preproc.config.review_status,
            dark_subtraction_enabled=preproc.config.dark_subtraction_enabled,
            negative_corrected_counts_policy=preproc.config.negative_corrected_counts_policy,
            uncertainty_mode=preproc.config.uncertainty_mode,
            role_schemas=list(ROLE_SCHEMA_REQUIREMENTS),
            human_review_gates=list(HUMAN_REVIEW_GATES),
        )

    def inspect_intake(
        self, request: ExperimentIntakeInspectRequest
    ) -> ExperimentIntakeInspectResponse:
        manifest = _resolve_repo_relative(
            self._project_root, request.manifest_path, "manifest_path"
        )
        data_root = _resolve_repo_relative(self._project_root, request.data_root, "data_root")
        if not manifest.is_file():
            raise SimulatorUnavailableError(
                f"intake manifest not found: {display_path(manifest)}"
            )
        if not data_root.is_dir():
            raise SimulatorUnavailableError(
                f"experimental data_root directory not found: {display_path(data_root)}"
            )
        try:
            loaded = load_experiment_intake_manifest(manifest)
            report = inspect_experiment_intake(loaded, data_root=data_root)
        except Exception as error:
            raise SimulatorInvalidRequestError(_sanitize_error(error)) from error

        return ExperimentIntakeInspectResponse(
            intake_id=report.intake_id,
            experiment_protocol_id=report.experiment_protocol_id,
            instrument_id=report.instrument_id,
            manifest_path=display_path(manifest),
            manifest_file_sha256=report.manifest_file_sha256,
            data_root=display_path(data_root),
            status=report.status,
            human_review_status=report.human_review_status.value,
            file_count=report.file_count,
            verified_file_count=report.verified_file_count,
            failed_file_count=report.failed_file_count,
            measurement_count=report.measurement_count,
            machine_valid_measurement_count=report.machine_valid_measurement_count,
            blocked_measurement_count=report.blocked_measurement_count,
            files=[
                ExperimentFileAuditSummary(
                    file_id=f.file_id,
                    role=f.role.value,
                    relative_path=f.relative_path,
                    status=f.status,
                    reasons=(
                        [f"{f.error_type}: {f.error_message}"]
                        if f.error_message
                        else []
                    ),
                )
                for f in report.files
            ],
            measurements=[
                ExperimentMeasurementAuditSummary(
                    measurement_id=m.measurement_id,
                    condition_id=m.condition_id,
                    replicate_id=m.replicate_id,
                    dataset_role=m.dataset_role.value,
                    status=m.status,
                    blocking_file_ids=list(m.blocking_file_ids),
                )
                for m in report.measurements
            ],
        )


service = ExperimentInterfaceService()
