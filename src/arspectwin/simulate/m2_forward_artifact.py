"""Static integrity validation for checksummed M2 population-to-pixel reports."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.simulate.m2_forward_stress import _m2_forward_content_sha256

_HASH_PATTERN = re.compile(r"^sha256:[0-9a-f]{64}$")
_STATUSES = ("success", "qc_failed", "model_failed")
_STAGES = ("kinetics", "spectrum", "instrument", "qc")
_INPUT_HASH_FIELDS = (
    "grid_config_file_sha256",
    "replay_config_file_sha256",
    "atomic_snapshot_file_sha256",
    "topology_file_sha256",
    "rate_snapshot_file_sha256",
    "instrument_file_sha256",
)


@dataclass(frozen=True)
class ValidatedM2ForwardStressArtifact:
    path: Path
    audit_id: str
    status: str
    status_counts: dict[str, int]
    record_count: int
    pixel_count: int
    content_sha256: str


def _mapping(value: Any, name: str) -> dict[str, Any]:
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise ValueError(f"{name} must be a JSON object with string keys")
    return value


def _finite_number(value: Any, name: str, *, positive: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number")
    number = float(value)
    if not math.isfinite(number) or (positive and number <= 0.0):
        raise ValueError(f"{name} must be a finite {'positive ' if positive else ''}number")
    return number


def _nonnegative_integer(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be a non-negative integer")
    return int(value)


def _nonempty_string(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{name} must be a non-empty string")
    return value


def _string_list(value: Any, name: str) -> list[str]:
    if not isinstance(value, list) or any(not isinstance(item, str) or not item for item in value):
        raise ValueError(f"{name} must be a list of non-empty strings")
    if len(set(value)) != len(value):
        raise ValueError(f"{name} must not contain duplicates")
    return value


def _check_pixels(record: dict[str, Any], pixel_count: int, index: int) -> None:
    expected = record.get("expected_linear_counts")
    detector = record.get("detector_counts")
    saturated = record.get("saturated_mask")
    arrays = (expected, detector, saturated)
    if all(value is None for value in arrays):
        if record.get("pixel_count") is not None or record.get("saturated_pixel_count") is not None:
            raise ValueError(f"record {index} has pixel counts without arrays")
        return
    if any(not isinstance(value, list) or len(value) != pixel_count for value in arrays):
        raise ValueError(f"record {index} pixel arrays have inconsistent lengths")
    if _nonnegative_integer(record.get("pixel_count"), "pixel count") != pixel_count:
        raise ValueError(f"record {index} pixel count mismatch")
    assert isinstance(expected, list) and isinstance(detector, list)
    assert isinstance(saturated, list)
    for channel, values in (("expected", expected), ("detector", detector)):
        for value in values:
            if _finite_number(value, f"record {index} {channel} pixel") < 0.0:
                raise ValueError(f"record {index} {channel} pixel must be non-negative")
    if any(not isinstance(value, bool) for value in saturated):
        raise ValueError(f"record {index} saturated mask must contain booleans")
    if _nonnegative_integer(record.get("saturated_pixel_count"), "saturated pixel count") != sum(
        saturated
    ):
        raise ValueError(f"record {index} saturated pixel count mismatch")
    total = _finite_number(record.get("expected_total_counts_sum"), "expected total counts")
    if not np.isclose(total, sum(expected), rtol=1e-12, atol=0.0):
        raise ValueError(f"record {index} expected count sum mismatch")
    if _finite_number(record.get("expected_signal_counts_sum"), "expected signal counts") < 0.0:
        raise ValueError(f"record {index} expected signal counts must be non-negative")


def _check_record(record: dict[str, Any], pixel_count: int, index: int) -> str:
    if _nonnegative_integer(record.get("attempt_index"), "attempt index") != index:
        raise ValueError("M2 forward attempt indices must be contiguous from zero")
    _nonempty_string(record.get("variant_id"), f"record {index} variant ID")
    for field in ("reduced_field_Td", "electron_density_m3", "total_argon_density_m3"):
        _finite_number(record.get(field), f"record {index} {field}", positive=True)
    status = record.get("status")
    if status not in _STATUSES:
        raise ValueError(f"record {index} status is invalid")
    reason_codes = _string_list(record.get("reason_codes"), f"record {index} reason codes")
    reason_code = record.get("reason_code")
    stage = record.get("failed_stage")
    if status == "success":
        if stage is not None or reason_code is not None or reason_codes:
            raise ValueError(f"record {index} successful status has failure metadata")
    elif stage not in _STAGES or not reason_codes or reason_code != reason_codes[0]:
        raise ValueError(f"record {index} failure metadata is inconsistent")
    elif status == "qc_failed" and stage != "qc":
        raise ValueError(f"record {index} QC failure has the wrong stage")
    active = _string_list(record.get("active_process_ids"), f"record {index} active processes")
    disabled = _string_list(
        record.get("disabled_process_ids"), f"record {index} disabled processes"
    )
    if set(active) & set(disabled):
        raise ValueError(f"record {index} process lists overlap")
    _check_pixels(record, pixel_count, index)
    if status != "model_failed" and record.get("expected_linear_counts") is None:
        raise ValueError(f"record {index} non-model-failure is missing pixel arrays")
    return str(status)


def validate_m2_forward_stress_artifact(
    report_path: str | Path,
) -> ValidatedM2ForwardStressArtifact:
    """Validate checksum, source identities, ordered attempts, statuses, and pixel invariants."""

    path = Path(report_path).resolve()
    try:
        payload = _mapping(json.loads(path.read_text(encoding="utf-8")), "M2 forward report")
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise ValueError(f"M2 forward report is not valid UTF-8 JSON: {error}") from error
    checksum = payload.get("content_sha256")
    if checksum is None:
        raise ValueError("unsigned legacy M2 forward report lacks a content checksum")
    if payload.get("schema_version") != "1.1.0":
        raise ValueError("unsupported M2 forward artifact schema version")
    if not isinstance(checksum, str) or _HASH_PATTERN.fullmatch(checksum) is None:
        raise ValueError("M2 forward content checksum has invalid format")
    if _m2_forward_content_sha256(payload) != checksum:
        raise ValueError("M2 forward content hash mismatch")
    audit_id = _nonempty_string(payload.get("audit_id"), "M2 forward audit ID")
    for field in ("policy_id", "topology_id", "atomic_snapshot_id", "rate_snapshot_id",
                  "instrument_model_id"):
        _nonempty_string(payload.get(field), field)
    if payload.get("validation_status") != "synthetic_software_test_only":
        raise ValueError("M2 forward report must remain synthetic software test only")
    for field in _INPUT_HASH_FIELDS:
        value = payload.get(field)
        if value is not None and (
            not isinstance(value, str) or _HASH_PATTERN.fullmatch(value) is None
        ):
            raise ValueError(f"{field} must be a SHA-256 identity or null")
    if payload.get("replay_config_file_sha256") is not None and any(
        payload.get(field) is None for field in _INPUT_HASH_FIELDS
    ):
        raise ValueError("file-bound M2 forward report lacks an input file hash")
    binding_status = payload.get("rate_topology_binding_status")
    if binding_status is not None and binding_status not in ("matched", "unbound_legacy"):
        raise ValueError("M2 forward rate-topology binding status is invalid")
    if not _string_list(payload.get("selected_transition_ids"), "selected transitions"):
        raise ValueError("M2 forward report has no selected transitions")
    source_points = _nonnegative_integer(payload.get("source_grid_points"), "source grid points")
    if source_points < 3:
        raise ValueError("M2 forward source grid must have at least three points")
    pixel_centers = payload.get("pixel_centers_m")
    if not isinstance(pixel_centers, list) or not pixel_centers:
        raise ValueError("M2 forward pixel centers must be a non-empty list")
    centers = [
        _finite_number(value, "pixel center", positive=True) for value in pixel_centers
    ]
    if any(right <= left for left, right in zip(centers, centers[1:], strict=False)):
        raise ValueError("M2 forward pixel centers must be strictly increasing")
    records = payload.get("records")
    if not isinstance(records, list) or not records:
        raise ValueError("M2 forward records must be a non-empty list")
    observed = {status: 0 for status in _STATUSES}
    for index, value in enumerate(records):
        record = _mapping(value, f"record {index}")
        observed[_check_record(record, len(centers), index)] += 1
    declared = _mapping(payload.get("status_counts"), "M2 forward status counts")
    if set(declared) != set(_STATUSES) or any(
        _nonnegative_integer(declared[status], f"{status} count") != observed[status]
        for status in _STATUSES
    ):
        raise ValueError("M2 forward status counts do not match records")
    expected_status = "passed" if observed["success"] == len(records) else "failed"
    if payload.get("status") != expected_status:
        raise ValueError("M2 forward overall status does not match records")
    return ValidatedM2ForwardStressArtifact(
        path=path,
        audit_id=audit_id,
        status=expected_status,
        status_counts=observed,
        record_count=len(records),
        pixel_count=len(centers),
        content_sha256=checksum,
    )
