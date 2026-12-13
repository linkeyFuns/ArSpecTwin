"""Verifiable experimental validation gate reusing EXP-AR and physical-review contracts.

A bare string ``approval_record_id`` or ``ForwardModelIdentity.review_status="approved"``
is NOT scientific validation evidence. This module binds an inference run to a persisted,
content-hashed approval record carrying:

- EXP-AR ``HumanReviewRecord`` (reviewer, timezone-aware timestamp, all four review checks);
- EXP-AR intake report content hash and frozen evaluation protocol identity;
- Forward-model ID, source hashes, and exact code version;
- Calibration identity, medium, wavelength range, and optional linear count-rate ceiling;
- Observation ID, canonical ``DiagnosticObservation.digest()``, and holdout ``DatasetRole``;
- Strict separation between E4 (device calibration validated, ``experimental_validation=False``)
  and E5/E6 (independent holdout discharge validation, ``experimental_validation=True``).
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Protocol

import numpy as np
from numpy.typing import NDArray
from pydantic import Field, model_validator

from arspectwin.experiment.intake import HumanReviewRecord, HumanReviewStatus
from arspectwin.schemas import DatasetRole, StrictModel, WavelengthMedium

EvidenceLevel = Literal["E0", "E1", "E2", "E3", "E4", "E5", "E6"]


class _ForwardModelProtocol(Protocol):
    @property
    def model_id(self) -> str: ...
    @property
    def source_hashes(self) -> dict[str, str]: ...
    @property
    def review_status(self) -> str: ...
    @property
    def code_version(self) -> str | None: ...


class _ObservationProtocol(Protocol):
    @property
    def observation_id(self) -> str: ...
    @property
    def data_origin(self) -> str: ...
    @property
    def evidence_level(self) -> EvidenceLevel: ...
    @property
    def approval_record_id(self) -> str | None: ...
    @property
    def instrument_config_sha256(self) -> str: ...
    @property
    def wavelength_medium(self) -> WavelengthMedium: ...
    @property
    def coordinate_m(self) -> NDArray[np.float64]: ...
    @property
    def valid_mask(self) -> NDArray[np.bool_]: ...
    @property
    def raw_counts(self) -> NDArray[np.float64] | None: ...
    @property
    def live_time_s(self) -> NDArray[np.float64] | None: ...

    def digest(self) -> str: ...


class _ProblemProtocol(Protocol):
    @property
    def forward_model(self) -> _ForwardModelProtocol: ...
    @property
    def evidence_level(self) -> EvidenceLevel: ...


class ScientificValidationClaim(StrictModel):
    """Explicit separation between synthetic recovery, E4 calibration, and E5/E6 validation."""

    claim_scope: Literal[
        "synthetic_recovery_only",
        "experimental_unapproved_diagnostic",
        "device_calibration_validated",
        "experimental_validated",
    ]
    experimental_validation: bool
    calibration_validated: bool = False
    evidence_level: EvidenceLevel
    verified_approval_sha256: str | None = None
    caveats: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _validate_claim(self) -> ScientificValidationClaim:
        if self.claim_scope != "experimental_validated" and self.experimental_validation:
            raise ValueError("experimental_validation=True requires experimental_validated scope")
        if self.claim_scope == "synthetic_recovery_only":
            if self.calibration_validated:
                raise ValueError(
                    "synthetic_recovery_only cannot claim calibration_validated=True"
                )
            if self.evidence_level in ("E4", "E5", "E6"):
                raise ValueError(
                    "synthetic_recovery_only cannot claim experimental evidence level E4-E6"
                )
        if self.claim_scope == "experimental_unapproved_diagnostic" and self.calibration_validated:
            raise ValueError(
                "experimental_unapproved_diagnostic cannot claim calibration_validated=True"
            )
        if self.claim_scope == "experimental_validated":
            if not self.experimental_validation:
                raise ValueError(
                    "experimental_validated scope requires experimental_validation=True"
                )
            if self.evidence_level not in ("E5", "E6"):
                raise ValueError(
                    "E5/E6 independent experimental validation is required; "
                    "E4 calibration cannot auto-promote to experimental_validated"
                )
            if not (
                self.verified_approval_sha256
                and _SHA256_PREFIX_PATTERN.fullmatch(self.verified_approval_sha256)
            ):
                raise ValueError(
                    "experimental_validated requires a verified on-disk approval SHA-256"
                )
        if self.claim_scope == "device_calibration_validated":
            if self.evidence_level != "E4" or not self.calibration_validated:
                raise ValueError(
                    "device_calibration_validated requires evidence_level='E4' "
                    "and calibration_validated=True"
                )
            if not (
                self.verified_approval_sha256
                and _SHA256_PREFIX_PATTERN.fullmatch(self.verified_approval_sha256)
            ):
                raise ValueError(
                    "device_calibration_validated requires a verified on-disk approval SHA-256"
                )
        return self

_SHA256_PREFIX_RE = r"^sha256:[0-9a-f]{64}$"
_SHA256_PREFIX_PATTERN = re.compile(_SHA256_PREFIX_RE)
_HEX64_RE = r"^[0-9a-f]{64}$"


class ExperimentalValidationGateError(ValueError):
    """Structured fail-closed error raised when an experimental approval binding fails."""

    def __init__(self, reason_code: str, message: str) -> None:
        super().__init__(f"[{reason_code}] {message}")
        self.reason_code = reason_code


def _canonical_json_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


class ExperimentalApprovalRecord(StrictModel):
    """Immutable, content-hashed approval artifact bound to EXP-AR & review identities."""

    schema_version: Literal["1.0.0"] = "1.0.0"
    approval_record_id: str = Field(min_length=1)
    intake_id: str = Field(min_length=1)
    intake_report_content_sha256: str = Field(pattern=_SHA256_PREFIX_RE)
    experiment_protocol_id: str = Field(min_length=1)
    evaluation_protocol_sha256: str = Field(pattern=_SHA256_PREFIX_RE)
    evaluation_protocol_frozen_before_eval: bool
    human_review: HumanReviewRecord
    model_id: str = Field(min_length=1)
    model_code_version: str = Field(min_length=1)
    model_source_hashes: dict[str, str] = Field(min_length=1)
    calibration_id: str = Field(min_length=1)
    calibration_config_sha256: str = Field(pattern=_SHA256_PREFIX_RE)
    calibration_wavelength_medium: WavelengthMedium
    calibration_wavelength_min_m: float = Field(gt=0.0, allow_inf_nan=False)
    calibration_wavelength_max_m: float = Field(gt=0.0, allow_inf_nan=False)
    calibration_max_linear_rate_counts_s: float | None = Field(
        default=None, gt=0.0, allow_inf_nan=False
    )
    observation_id: str = Field(min_length=1)
    observation_digest: str = Field(pattern=_SHA256_PREFIX_RE)
    dataset_role: DatasetRole
    independent_holdout_observation: bool
    evidence_level: Literal["E4", "E5", "E6"]
    physical_input_decision_id: str | None = None
    physical_input_packet_sha256: str | None = Field(default=None, pattern=_HEX64_RE)
    content_sha256: str | None = Field(default=None, pattern=_HEX64_RE)

    @model_validator(mode="after")
    def _validate_domain_and_evidence(self) -> ExperimentalApprovalRecord:
        for field_name in (
            "approval_record_id",
            "intake_id",
            "experiment_protocol_id",
            "model_id",
            "model_code_version",
            "calibration_id",
            "observation_id",
        ):
            if not str(getattr(self, field_name)).strip():
                raise ValueError(f"{field_name} cannot be whitespace-only")
        if self.human_review.reviewer is not None and not self.human_review.reviewer.strip():
            raise ValueError("human_review.reviewer cannot be whitespace-only")
        for key, digest in self.model_source_hashes.items():
            if not key.strip() or not _SHA256_PREFIX_PATTERN.fullmatch(digest):
                raise ValueError(
                    f"model_source_hashes[{key!r}] must carry a valid sha256:<64 hex> digest"
                )
        if (self.physical_input_decision_id is None) != (
            self.physical_input_packet_sha256 is None
        ):
            raise ValueError(
                "physical_input_decision_id and physical_input_packet_sha256 must be paired"
            )
        if self.calibration_wavelength_min_m >= self.calibration_wavelength_max_m:
            raise ValueError(
                "calibration_wavelength_min_m must be strictly below calibration_wavelength_max_m"
            )
        if self.evidence_level in ("E5", "E6") and (
            not self.independent_holdout_observation
            or self.dataset_role not in (DatasetRole.VALIDATION, DatasetRole.BLIND_TEST)
        ):
            raise ValueError(
                "E5/E6 independent discharge validation requires "
                "independent_holdout_observation=True and dataset_role in "
                "(validation, blind_test); E4 calibration cannot auto-promote to E5"
            )
        return self


@dataclass(frozen=True, kw_only=True)
class ExperimentalApprovalBinding:
    """Runtime pointer binding an inference run to a persisted approval record on disk."""

    record_path: Path
    expected_file_sha256: str
    expected_code_version: str
    allowed_root: Path | None = None

    def __post_init__(self) -> None:
        if not self.expected_file_sha256.startswith("sha256:"):
            raise ValueError("expected_file_sha256 must start with 'sha256:'")
        if not self.expected_code_version.strip():
            raise ValueError("expected_code_version must be non-empty")


@dataclass(frozen=True)
class VerifiedApprovalAudit:
    """Cryptographically verified summary produced by the validation gate."""

    approval_record_id: str
    record_file_sha256: str
    record_content_sha256: str
    intake_id: str
    calibration_id: str
    experiment_protocol_id: str
    reviewer: str
    evidence_level: Literal["E4", "E5", "E6"]
    calibration_validated: bool
    experimental_validation: bool


def write_experimental_approval_record(
    record: ExperimentalApprovalRecord,
    path: str | Path,
) -> tuple[Path, str]:
    """Write a content-hashed approval record atomically once; return (path, file_sha256)."""

    destination = Path(path)
    payload = record.model_dump(mode="json", exclude={"content_sha256"})
    payload["content_sha256"] = hashlib.sha256(_canonical_json_bytes(payload)).hexdigest()
    raw_bytes = (
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    ).encode("utf-8")
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        with destination.open("xb") as stream:
            stream.write(raw_bytes)
    except FileExistsError as error:
        raise FileExistsError(
            f"refusing to overwrite existing approval record: {destination}"
        ) from error
    return destination, "sha256:" + hashlib.sha256(raw_bytes).hexdigest()


def _check_confined_regular_file(path: Path, allowed_root: Path | None) -> Path:
    check_path = path if path.is_absolute() else (Path.cwd() / path)
    if allowed_root is not None:
        root_resolved = allowed_root.resolve()
        # Check leaf and every parent inside allowed_root (avoids OS temp symlinks like /var).
        cur = check_path
        while True:
            if cur.is_symlink():
                raise ExperimentalValidationGateError(
                    "approval_record_symlink_rejected",
                    f"approval record path or parent cannot be a symlink: {cur}",
                )
            if cur == allowed_root or cur.resolve() == root_resolved or cur == cur.parent:
                break
            cur = cur.parent
    elif check_path.is_symlink():
        raise ExperimentalValidationGateError(
            "approval_record_symlink_rejected",
            f"approval record path cannot be a symlink: {check_path}",
        )
    if not check_path.exists() or not check_path.is_file():
        raise ExperimentalValidationGateError(
            "approval_record_missing",
            f"approval record file does not exist: {path}",
        )
    resolved = check_path.resolve()
    if allowed_root is not None:
        root_resolved = allowed_root.resolve()
        if not resolved.is_relative_to(root_resolved):
            raise ExperimentalValidationGateError(
                "approval_record_outside_root",
                f"approval record escapes allowed_root: {resolved}",
            )
    return resolved


def load_experimental_approval_record(
    path: str | Path,
    *,
    allowed_root: Path | None = None,
) -> tuple[ExperimentalApprovalRecord, str]:
    """Load an approval record once (no TOCTOU) only if its canonical content_sha256 matches."""

    resolved = _check_confined_regular_file(Path(path), allowed_root)
    try:
        raw_bytes = resolved.read_bytes()
        file_digest = "sha256:" + hashlib.sha256(raw_bytes).hexdigest()
        payload: Any = json.loads(raw_bytes.decode("utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as error:
        raise ExperimentalValidationGateError(
            "approval_record_unreadable",
            f"could not parse approval record JSON: {error}",
        ) from error
    if not isinstance(payload, dict):
        raise ExperimentalValidationGateError(
            "approval_record_invalid_schema",
            "approval record must be a JSON object",
        )
    expected_content = payload.get("content_sha256")
    if not isinstance(expected_content, str):
        raise ExperimentalValidationGateError(
            "approval_record_missing_content_hash",
            "approval record is missing content_sha256",
        )
    unhashed = dict(payload)
    del unhashed["content_sha256"]
    try:
        actual_content = hashlib.sha256(_canonical_json_bytes(unhashed)).hexdigest()
    except (TypeError, ValueError) as error:
        raise ExperimentalValidationGateError(
            "approval_record_invalid_schema",
            f"approval record contains non-canonical or non-finite values: {error}",
        ) from error
    if actual_content != expected_content:
        raise ExperimentalValidationGateError(
            "approval_record_content_hash_mismatch",
            "approval record content_sha256 does not match canonical contents",
        )
    try:
        record = ExperimentalApprovalRecord.model_validate(payload)
    except ValueError as error:
        raise ExperimentalValidationGateError(
            "approval_record_invalid_schema",
            f"approval record failed schema validation: {error}",
        ) from error
    return record, file_digest


def verify_experimental_approval_binding(
    *,
    forward_model: _ForwardModelProtocol,
    observation: _ObservationProtocol,
    problem_evidence_level: str,
    binding: ExperimentalApprovalBinding,
) -> VerifiedApprovalAudit:
    """Verify every scientific, cryptographic, calibration, and holdout gate condition."""

    if observation.data_origin == "synthetic_simulation":
        raise ExperimentalValidationGateError(
            "synthetic_data_cannot_be_experimentally_validated",
            "synthetic_simulation observation cannot bind an experimental approval record",
        )
    if observation.data_origin != "experimental_approved":
        raise ExperimentalValidationGateError(
            "observation_not_marked_approved",
            f"observation.data_origin={observation.data_origin!r} is not 'experimental_approved'",
        )

    record, actual_file_sha = load_experimental_approval_record(
        binding.record_path, allowed_root=binding.allowed_root
    )
    if actual_file_sha != binding.expected_file_sha256:
        raise ExperimentalValidationGateError(
            "approval_record_file_hash_mismatch",
            "on-disk approval record file SHA-256 does not match expected_file_sha256",
        )
    if record.human_review.status is not HumanReviewStatus.APPROVED:
        raise ExperimentalValidationGateError(
            "human_review_not_approved",
            f"EXP-AR human_review.status={record.human_review.status.value!r} is not approved",
        )
    if not record.evaluation_protocol_frozen_before_eval:
        raise ExperimentalValidationGateError(
            "evaluation_protocol_not_frozen",
            "evaluation protocol must be frozen before experimental evaluation",
        )
    if record.approval_record_id != observation.approval_record_id:
        raise ExperimentalValidationGateError(
            "approval_record_id_mismatch",
            f"observation.approval_record_id={observation.approval_record_id!r} != "
            f"record.approval_record_id={record.approval_record_id!r}",
        )
    if forward_model.review_status != "approved":
        raise ExperimentalValidationGateError(
            "forward_model_not_approved",
            f"forward_model.review_status={forward_model.review_status!r} must be 'approved'",
        )
    if record.model_id != forward_model.model_id:
        raise ExperimentalValidationGateError(
            "model_id_mismatch",
            f"forward_model.model_id={forward_model.model_id!r} != "
            f"record.model_id={record.model_id!r}",
        )
    if record.model_source_hashes != forward_model.source_hashes:
        raise ExperimentalValidationGateError(
            "model_source_hashes_mismatch",
            "forward_model.source_hashes do not match the approved record",
        )
    if (
        forward_model.code_version is None
        or forward_model.code_version != record.model_code_version
        or binding.expected_code_version != record.model_code_version
    ):
        raise ExperimentalValidationGateError(
            "model_code_version_mismatch",
            f"code version mismatch: forward_model={forward_model.code_version!r}, "
            f"record={record.model_code_version!r}, expected={binding.expected_code_version!r}",
        )
    if record.observation_id != observation.observation_id:
        raise ExperimentalValidationGateError(
            "observation_id_mismatch",
            f"observation_id={observation.observation_id!r} != {record.observation_id!r}",
        )
    actual_obs_digest = observation.digest()
    if record.observation_digest != actual_obs_digest:
        raise ExperimentalValidationGateError(
            "observation_digest_mismatch",
            "observation data/metadata digest does not match the approved record",
        )
    if record.calibration_config_sha256 != observation.instrument_config_sha256:
        raise ExperimentalValidationGateError(
            "calibration_config_hash_mismatch",
            "observation.instrument_config_sha256 does not match the approved calibration",
        )
    if record.calibration_wavelength_medium != observation.wavelength_medium:
        raise ExperimentalValidationGateError(
            "calibration_medium_mismatch",
            f"observation medium {observation.wavelength_medium.value!r} != "
            f"calibration medium {record.calibration_wavelength_medium.value!r}",
        )
    valid_wl = observation.coordinate_m[observation.valid_mask]
    wl_min = float(np.min(valid_wl))
    wl_max = float(np.max(valid_wl))
    if (
        wl_min < record.calibration_wavelength_min_m
        or wl_max > record.calibration_wavelength_max_m
    ):
        raise ExperimentalValidationGateError(
            "outside_calibration_wavelength_domain",
            f"valid observation wavelengths [{wl_min:.6e}, {wl_max:.6e}] m lie outside "
            f"approved calibration domain [{record.calibration_wavelength_min_m:.6e}, "
            f"{record.calibration_wavelength_max_m:.6e}] m",
        )
    if record.calibration_max_linear_rate_counts_s is not None:
        if observation.raw_counts is None or observation.live_time_s is None:
            raise ExperimentalValidationGateError(
                "calibration_linear_rate_unverifiable",
                "approved record declares calibration_max_linear_rate_counts_s, "
                "which requires raw_counts and live_time_s on observation to verify",
            )
        peak_rate = float(
            np.max(
                observation.raw_counts[observation.valid_mask]
                / observation.live_time_s[observation.valid_mask]
            )
        )
        if not np.isfinite(peak_rate) or peak_rate > record.calibration_max_linear_rate_counts_s:
            raise ExperimentalValidationGateError(
                "outside_calibration_linear_rate_domain",
                f"observed count rate {peak_rate:.3e} s^-1 exceeds calibrated linear ceiling "
                f"{record.calibration_max_linear_rate_counts_s:.3e} s^-1",
            )
    if record.evidence_level != observation.evidence_level:
        raise ExperimentalValidationGateError(
            "evidence_level_mismatch",
            f"observation.evidence_level={observation.evidence_level!r} != "
            f"record.evidence_level={record.evidence_level!r}",
        )
    if problem_evidence_level != record.evidence_level:
        raise ExperimentalValidationGateError(
            "problem_evidence_level_mismatch",
            f"problem.evidence_level={problem_evidence_level!r} != "
            f"record.evidence_level={record.evidence_level!r}",
        )

    assert record.content_sha256 is not None
    assert record.human_review.reviewer is not None
    if record.evidence_level == "E4":
        return VerifiedApprovalAudit(
            approval_record_id=record.approval_record_id,
            record_file_sha256=actual_file_sha,
            record_content_sha256=record.content_sha256,
            intake_id=record.intake_id,
            calibration_id=record.calibration_id,
            experiment_protocol_id=record.experiment_protocol_id,
            reviewer=record.human_review.reviewer,
            evidence_level="E4",
            calibration_validated=True,
            experimental_validation=False,
        )
    # E5/E6 require independent holdout validation (also enforced by model validator).
    if not record.independent_holdout_observation or record.dataset_role not in (
        DatasetRole.VALIDATION,
        DatasetRole.BLIND_TEST,
    ):
        raise ExperimentalValidationGateError(
            "independent_holdout_required_for_e5",
            "E5/E6 experimental validation requires independent holdout observation "
            "with dataset_role in (validation, blind_test)",
        )
    return VerifiedApprovalAudit(
        approval_record_id=record.approval_record_id,
        record_file_sha256=actual_file_sha,
        record_content_sha256=record.content_sha256,
        intake_id=record.intake_id,
        calibration_id=record.calibration_id,
        experiment_protocol_id=record.experiment_protocol_id,
        reviewer=record.human_review.reviewer,
        evidence_level=record.evidence_level,
        calibration_validated=True,
        experimental_validation=True,
    )


def evaluate_validation_claim(
    problem: _ProblemProtocol,
    observation: _ObservationProtocol,
    *,
    verified_approval: VerifiedApprovalAudit | None = None,
) -> ScientificValidationClaim:
    """Build a fail-closed ScientificValidationClaim from verified evidence only."""

    if observation.data_origin == "synthetic_simulation":
        return ScientificValidationClaim(
            claim_scope="synthetic_recovery_only",
            experimental_validation=False,
            calibration_validated=False,
            evidence_level=problem.evidence_level,
            caveats=(
                "Synthetic recovery only; does not validate real experimental plasma parameters.",
                f"Forward model review_status={problem.forward_model.review_status}.",
            ),
        )
    if verified_approval is not None:
        if verified_approval.evidence_level == "E4":
            return ScientificValidationClaim(
                claim_scope="device_calibration_validated",
                experimental_validation=False,
                calibration_validated=True,
                evidence_level="E4",
                verified_approval_sha256=verified_approval.record_file_sha256,
                caveats=(
                    f"Verified E4 device calibration binding "
                    f"(approval_record_id={verified_approval.approval_record_id}, "
                    f"calibration_id={verified_approval.calibration_id}, "
                    f"reviewer={verified_approval.reviewer}).",
                    "E4 calibration does NOT auto-promote to E5 independent discharge validation.",
                ),
            )
        return ScientificValidationClaim(
            claim_scope="experimental_validated",
            experimental_validation=True,
            calibration_validated=True,
            evidence_level=verified_approval.evidence_level,
            verified_approval_sha256=verified_approval.record_file_sha256,
            caveats=(
                f"Verified {verified_approval.evidence_level} independent experimental validation "
                f"(approval_record_id={verified_approval.approval_record_id}, "
                f"intake_id={verified_approval.intake_id}, "
                f"protocol={verified_approval.experiment_protocol_id}, "
                f"reviewer={verified_approval.reviewer}).",
            ),
        )
    return ScientificValidationClaim(
        claim_scope="experimental_unapproved_diagnostic",
        experimental_validation=False,
        calibration_validated=False,
        evidence_level=observation.evidence_level,
        caveats=(
            "Not certified for experimental validation: bare string approval_record_id "
            "and review_status cannot replace a verified on-disk ExperimentalApprovalBinding "
            f"(data_origin={observation.data_origin}, "
            f"forward_model.review_status={problem.forward_model.review_status}).",
        ),
    )


__all__ = [
    "EvidenceLevel",
    "ExperimentalApprovalBinding",
    "ExperimentalApprovalRecord",
    "ExperimentalValidationGateError",
    "ScientificValidationClaim",
    "VerifiedApprovalAudit",
    "evaluate_validation_claim",
    "load_experimental_approval_record",
    "verify_experimental_approval_binding",
    "write_experimental_approval_record",
]
