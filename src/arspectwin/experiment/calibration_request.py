"""Prepare a generic OES calibration-acquisition contract without inventing data."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Protocol, TypeAlias

import yaml
from pydantic import Field, model_validator

from arspectwin.atomic.io import file_sha256
from arspectwin.schemas import StrictModel, WavelengthMedium

CalibrationRole: TypeAlias = Literal[
    "wavelength_calibration",
    "ilsf_calibration",
    "relative_response_calibration",
    "dark_spectrum",
    "detector_mask",
]

_ROLE_ORDER: tuple[CalibrationRole, ...] = (
    "wavelength_calibration",
    "ilsf_calibration",
    "relative_response_calibration",
    "dark_spectrum",
    "detector_mask",
)

_TABLE_CONTRACTS: dict[CalibrationRole, tuple[tuple[str, str], ...]] = {
    "wavelength_calibration": (
        ("pixel_index", "dimensionless"),
        ("wavelength_m", "m"),
        ("wavelength_standard_uncertainty_m", "m"),
    ),
    "ilsf_calibration": (
        ("wavelength_m", "m"),
        ("ilsf_fwhm_m", "m"),
        ("ilsf_lorentz_fraction", "dimensionless"),
    ),
    "relative_response_calibration": (
        ("wavelength_m", "m"),
        ("relative_response", "dimensionless"),
        ("relative_standard_uncertainty", "dimensionless"),
    ),
    "dark_spectrum": (
        ("pixel_index", "dimensionless"),
        ("counts", "count"),
    ),
    "detector_mask": (
        ("pixel_index", "dimensionless"),
        ("saturated", "dimensionless"),
        ("bad_pixel", "dimensionless"),
        ("cosmic_ray", "dimensionless"),
    ),
}

_METADATA_CONTRACT: tuple[tuple[str, str, str], ...] = (
    ("calibration_session_id", "text", "Stable ID shared by all files in one session."),
    ("instrument_asset_id", "text", "Physical asset or serial identity."),
    ("acquired_at", "ISO-8601 with timezone", "Acquisition time with timezone offset."),
    ("operator_id", "text", "Identified acquisition operator."),
    ("source_name", "text", "Calibration lamp, reference, or instrument export source."),
    ("source_version", "text", "Reference, firmware, or export-software version."),
    ("access_date", "YYYY-MM-DD", "Date the exact source or export was accessed."),
    ("source_sha256", "sha256", "SHA-256 of the exact preserved source or export."),
    ("rights_status", "reviewed|restricted|unknown", "Redistribution and use status."),
    ("wavelength_medium", "air|vacuum", "Medium used for reported wavelengths."),
    ("slit_width_m", "m", "Entrance slit width, or an explicit not-applicable status."),
    ("grating_id", "text", "Grating or spectrometer configuration identity."),
    ("optical_geometry_description", "text", "Fiber, probe, and collection geometry."),
    ("exposure_s", "s", "Exposure associated with applicable detector acquisitions."),
    ("gain_setting", "text", "Detector gain or an explicit not-applicable status."),
    ("averaging_count", "count", "Number of acquisitions averaged."),
    ("detector_temperature_K", "K", "Detector temperature or not-applicable status."),
)

_HUMAN_CHECKS: tuple[tuple[str, str, str], ...] = (
    (
        "source_traceability_and_rights",
        "Confirm source identity, version, exact hash, access date, and rights status.",
        "Preserved source/export plus provenance record",
    ),
    (
        "configuration_applicability",
        "Confirm slit, grating, optical geometry, detector settings, and calibration timing apply.",
        "Acquisition log and applicability statement",
    ),
    (
        "wavelength_medium_and_coverage",
        "Confirm wavelength medium and coverage include every planned OES feature.",
        "Wavelength-calibration export and planned line list",
    ),
    (
        "wavelength_uncertainty",
        "Review calibration residuals and stated wavelength uncertainties.",
        "Fit report, residuals, and uncertainty method",
    ),
    (
        "ilsf_characterization",
        "Review ILSF sampling, fit model, wavelength dependence, and uncertainty.",
        "Line-source observations and fit report",
    ),
    (
        "relative_response_characterization",
        "Review response normalization, spectral coverage, uncertainty, and reference "
        "traceability.",
        "Reference certificate/export and response derivation",
    ),
    (
        "dark_nonlinearity_and_masks",
        "Confirm matched dark acquisition, saturation/nonlinearity handling, and mask provenance.",
        "Dark exports, detector checks, and mask rationale",
    ),
)


class _InstrumentAssumptionGeometry(Protocol):
    """Geometry and scope from a generic instrument configuration."""

    @property
    def model_id(self) -> str: ...

    @property
    def simulation_assumption_only(self) -> bool: ...

    @property
    def wavelength_medium(self) -> WavelengthMedium: ...

    @property
    def wavelength_min_nm(self) -> float: ...

    @property
    def wavelength_max_nm(self) -> float: ...

    @property
    def pixel_count(self) -> int: ...


class CalibrationRequestInstrument(Protocol):
    """Generic instrument geometry and exact configuration file identity."""

    @property
    def config(self) -> _InstrumentAssumptionGeometry: ...

    @property
    def file_hash(self) -> str: ...


class CalibrationAcquisitionRequestConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    request_id: str = Field(min_length=1)
    review_status: str = Field(min_length=1)
    instrument_config_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    required_roles: tuple[CalibrationRole, ...]

    @model_validator(mode="after")
    def exact_roles(self) -> CalibrationAcquisitionRequestConfig:
        if self.required_roles != _ROLE_ORDER:
            raise ValueError(f"required calibration roles must be {_ROLE_ORDER}")
        return self


@dataclass(frozen=True)
class LoadedCalibrationAcquisitionRequestConfig:
    config: CalibrationAcquisitionRequestConfig
    path: Path
    file_hash: str


class CalibrationInstrumentReference(StrictModel):
    model_id: str
    config_file_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    simulation_assumption_only: bool
    geometry_is_calibration: Literal[False] = False
    wavelength_medium: WavelengthMedium
    wavelength_min_m: float = Field(gt=0.0)
    wavelength_max_m: float = Field(gt=0.0)
    pixel_count: int = Field(ge=2)


class CalibrationTableSpecification(StrictModel):
    role: CalibrationRole
    columns: tuple[str, ...] = Field(min_length=1)
    units: dict[str, str]
    measurement_row_count: Literal[0] = 0
    status: Literal["missing"] = "missing"

    @model_validator(mode="after")
    def exact_table_contract(self) -> CalibrationTableSpecification:
        expected = _TABLE_CONTRACTS[self.role]
        if self.columns != tuple(column for column, _unit in expected):
            raise ValueError(f"columns for {self.role} do not match the intake contract")
        if self.units != dict(expected):
            raise ValueError(f"units for {self.role} do not match the intake contract")
        return self


class CalibrationMetadataRequirement(StrictModel):
    field_id: str = Field(min_length=1)
    unit_or_format: str = Field(min_length=1)
    rationale: str = Field(min_length=1)
    status: Literal["missing"] = "missing"


class CalibrationHumanAcceptanceCheck(StrictModel):
    check_id: str = Field(min_length=1)
    check: str = Field(min_length=1)
    evidence_required: str = Field(min_length=1)
    decision: Literal["pending"] = "pending"


class CalibrationAcquisitionRequest(StrictModel):
    schema_version: Literal["1.0.0"] = "1.0.0"
    request_id: str
    status: Literal["blocked_missing_calibration_measurements"] = (
        "blocked_missing_calibration_measurements"
    )
    content_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    review_status: str
    config_file_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    instrument: CalibrationInstrumentReference
    tables: tuple[CalibrationTableSpecification, ...]
    required_metadata: tuple[CalibrationMetadataRequirement, ...] = Field(min_length=1)
    human_acceptance_checks: tuple[CalibrationHumanAcceptanceCheck, ...] = Field(min_length=1)
    calibration_values_present: Literal[False] = False
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def exact_request_contract(self) -> CalibrationAcquisitionRequest:
        if tuple(table.role for table in self.tables) != _ROLE_ORDER:
            raise ValueError("calibration table order or coverage does not match the contract")
        metadata_ids = tuple(record.field_id for record in self.required_metadata)
        if metadata_ids != tuple(record[0] for record in _METADATA_CONTRACT):
            raise ValueError("calibration metadata coverage does not match the contract")
        check_ids = tuple(record.check_id for record in self.human_acceptance_checks)
        if check_ids != tuple(record[0] for record in _HUMAN_CHECKS):
            raise ValueError("human acceptance checks do not match the contract")
        return self


@dataclass(frozen=True)
class ValidatedCalibrationAcquisitionRequestBundle:
    path: Path
    request: CalibrationAcquisitionRequest
    file_count: int


def load_calibration_acquisition_request_config(
    path: str | Path,
) -> LoadedCalibrationAcquisitionRequestConfig:
    """Load and hash the human-editable request configuration."""

    config_path = Path(path).resolve()
    payload: Any = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("calibration acquisition request config must be a YAML mapping")
    return LoadedCalibrationAcquisitionRequestConfig(
        config=CalibrationAcquisitionRequestConfig.model_validate(payload),
        path=config_path,
        file_hash=file_sha256(config_path),
    )


def build_calibration_acquisition_request(
    *,
    config: CalibrationAcquisitionRequestConfig,
    config_file_sha256: str,
    instrument: CalibrationRequestInstrument,
) -> CalibrationAcquisitionRequest:
    """Bind the empty acquisition contract to one exact instrument assumption file."""

    expected_instrument_hash = f"sha256:{config.instrument_config_sha256}"
    if instrument.file_hash != expected_instrument_hash:
        raise ValueError("instrument configuration hash does not match request config")
    if not config_file_sha256.startswith("sha256:") or len(config_file_sha256) != 71:
        raise ValueError("request config file hash must use sha256:<64 lowercase hex>")
    instrument_config = instrument.config
    return CalibrationAcquisitionRequest(
        request_id=config.request_id,
        review_status=config.review_status,
        config_file_sha256=config_file_sha256,
        instrument=CalibrationInstrumentReference(
            model_id=instrument_config.model_id,
            config_file_sha256=instrument.file_hash,
            simulation_assumption_only=instrument_config.simulation_assumption_only,
            wavelength_medium=instrument_config.wavelength_medium,
            wavelength_min_m=instrument_config.wavelength_min_nm * 1e-9,
            wavelength_max_m=instrument_config.wavelength_max_nm * 1e-9,
            pixel_count=instrument_config.pixel_count,
        ),
        tables=tuple(
            CalibrationTableSpecification(
                role=role,
                columns=tuple(column for column, _unit in _TABLE_CONTRACTS[role]),
                units=dict(_TABLE_CONTRACTS[role]),
            )
            for role in config.required_roles
        ),
        required_metadata=tuple(
            CalibrationMetadataRequirement(
                field_id=field_id,
                unit_or_format=unit_or_format,
                rationale=rationale,
            )
            for field_id, unit_or_format, rationale in _METADATA_CONTRACT
        ),
        human_acceptance_checks=tuple(
            CalibrationHumanAcceptanceCheck(
                check_id=check_id,
                check=check,
                evidence_required=evidence,
            )
            for check_id, check, evidence in _HUMAN_CHECKS
        ),
        limitations=(
            "The referenced generic instrument file supplies simulation geometry only; none of "
            "its response, ILSF, or detector assumptions are measured calibration values.",
            "This request contains no calibration observation, fit result, acceptance threshold, "
            "or human approval.",
            "Completed tables must pass the existing EXP-AR-v1.0.0 machine intake checks and a "
            "separate identified human review before experimental comparison.",
        ),
    )


def _canonical_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _request_json(request: CalibrationAcquisitionRequest) -> str:
    payload = request.model_dump(mode="json", exclude={"content_sha256"})
    payload["content_sha256"] = hashlib.sha256(_canonical_bytes(payload)).hexdigest()
    return json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def _instructions(request: CalibrationAcquisitionRequest) -> str:
    roles = "\n".join(f"- `{table.role}`: `{', '.join(table.columns)}`" for table in request.tables)
    return f"""# Generic OES calibration acquisition request: {request.request_id}

Status: `blocked_missing_calibration_measurements`.

The referenced `{request.instrument.model_id}` file defines a simulation geometry over
{request.instrument.wavelength_min_m:.12g}–{request.instrument.wavelength_max_m:.12g} m with
{request.instrument.pixel_count} pixels in `{request.instrument.wavelength_medium.value}`
wavelengths. It is not a measured calibration.

Required machine tables:

{roles}

1. Preserve every raw export and calibration reference before transformation.
2. Record source, version, access date, SHA-256, rights status, acquisition time with timezone,
   instrument asset identity, settings, and optical geometry.
3. Use the exact SI headers above; do not silently impute, smooth, merge, or discard failed rows.
4. Record rejected acquisitions and reasons explicitly outside the machine tables.
5. Run `arspec experiment validate-intake` after creating a complete EXP-AR-v1.0.0 manifest.
6. Obtain an identified human decision for every acceptance check in `request.json`.

No numeric calibration acceptance threshold is frozen by this request. The reviewer must document
the chosen criteria and their physical justification before the data can support a model claim.
"""


def _field_guide(request: CalibrationAcquisitionRequest) -> str:
    metadata = "\n".join(
        f"- `{record.field_id}` ({record.unit_or_format}): {record.rationale}"
        for record in request.required_metadata
    )
    checks = "\n".join(
        f"- `{record.check_id}`: {record.evidence_required}"
        for record in request.human_acceptance_checks
    )
    return f"""# Calibration workbook field guide

All five machine-data sheets start empty. Blank cells are missing data, never zero. Export only
the exact machine columns listed in `request.json`; keep session metadata in a separate record.

## Required acquisition metadata

{metadata}

## Pending human acceptance evidence

{checks}

The workbook is an acquisition aid, not an approved calibration database. Preserve any incomplete
or rejected acquisition with an explicit status and reason.
"""


def _bundle_files(request: CalibrationAcquisitionRequest) -> dict[str, str]:
    return {
        "request.json": _request_json(request),
        "ACQUISITION_INSTRUCTIONS.md": _instructions(request),
        "WORKBOOK_FIELD_GUIDE.md": _field_guide(request),
    }


def write_calibration_acquisition_request_bundle(
    request: CalibrationAcquisitionRequest,
    directory: str | Path,
) -> Path:
    """Write the immutable three-file request bundle to a new directory."""

    destination = Path(directory)
    if destination.exists():
        raise FileExistsError(
            f"refusing to overwrite existing calibration acquisition request: {destination}"
        )
    destination.mkdir(parents=True)
    for name, text in _bundle_files(request).items():
        (destination / name).write_text(text, encoding="utf-8", newline="\n")
    return destination


def load_calibration_acquisition_request(path: str | Path) -> CalibrationAcquisitionRequest:
    """Load the request only when its embedded canonical content hash matches."""

    payload: Any = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("calibration acquisition request must be a JSON mapping")
    expected = payload.get("content_sha256")
    if not isinstance(expected, str):
        raise ValueError("calibration acquisition request is missing content_sha256")
    unhashed = dict(payload)
    del unhashed["content_sha256"]
    actual = hashlib.sha256(_canonical_bytes(unhashed)).hexdigest()
    if actual != expected:
        raise ValueError("calibration acquisition request content hash does not match")
    return CalibrationAcquisitionRequest.model_validate(payload)


def validate_calibration_acquisition_request_bundle(
    directory: str | Path,
) -> ValidatedCalibrationAcquisitionRequestBundle:
    """Verify the request content hash and every derived handoff file."""

    bundle = Path(directory)
    request = load_calibration_acquisition_request(bundle / "request.json")
    expected_files = _bundle_files(request)
    actual_names = {path.name for path in bundle.iterdir() if path.is_file()}
    if actual_names != set(expected_files):
        raise ValueError("calibration acquisition request file set does not match the contract")
    for name, expected_text in expected_files.items():
        if (bundle / name).read_text(encoding="utf-8") != expected_text:
            raise ValueError(f"calibration acquisition request file does not match: {name}")
    return ValidatedCalibrationAcquisitionRequestBundle(
        path=bundle,
        request=request,
        file_count=len(expected_files),
    )
