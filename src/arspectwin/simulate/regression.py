"""Failure-retaining regression freeze for one deterministic M1 preview contract."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field

from arspectwin.atomic import file_sha256
from arspectwin.instrument import run_detector_noise_moment_audit_config
from arspectwin.schemas import StrictModel
from arspectwin.simulate.preview import validate_m1_simulation_preview_artifact

CheckStatus = Literal["passed", "failed", "blocked"]
AuditStatus = Literal["passed", "failed"]


class M1SimulationBaselinePolicy(StrictModel):
    schema_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    policy_id: str = Field(min_length=1)
    validation_status: Literal["simulation_software_regression_only"]
    expected_preview_id: str = Field(min_length=1)
    expected_preview_manifest_schema_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    expected_atomic_snapshot_file_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    expected_line_selection_file_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    expected_instrument_config_file_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    expected_preview_config_file_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    expected_noise_audit_config_file_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    expected_source_grid_points: int = Field(ge=3)
    expected_pixel_count: int = Field(ge=2)
    expected_selected_line_count: int = Field(ge=1)
    maximum_saturated_pixel_count: int = Field(ge=0)
    maximum_bad_pixel_count: int = Field(ge=0)
    require_grid_convergence: bool
    maximum_grid_relative_l1_difference: float = Field(ge=0.0, lt=1.0)
    maximum_grid_peak_relative_difference: float = Field(ge=0.0, lt=1.0)
    maximum_throughput_ratio_deviation_from_unity: float = Field(ge=0.0, lt=1.0)
    required_curve_out_of_bounds_policy: Literal["error", "constant_endpoint"]
    require_detector_noise_moment_pass: bool


@dataclass(frozen=True)
class LoadedM1SimulationBaselinePolicy:
    config: M1SimulationBaselinePolicy
    path: Path
    file_sha256: str


@dataclass(frozen=True)
class M1SimulationBaselineCheckRecord:
    check_id: str
    status: CheckStatus
    reason_code: str | None
    detail: str

    def manifest_record(self) -> dict[str, object]:
        return {
            "check_id": self.check_id,
            "status": self.status,
            "reason_code": self.reason_code,
            "detail": self.detail,
        }


@dataclass(frozen=True)
class M1SimulationBaselineAudit:
    policy_id: str
    policy_file_sha256: str
    preview_manifest_file_sha256: str | None
    detector_noise_config_file_sha256: str | None
    validation_status: str
    status: AuditStatus
    records: tuple[M1SimulationBaselineCheckRecord, ...]

    def manifest_record(self) -> dict[str, object]:
        return {
            "schema_version": "1.0.0",
            "policy_id": self.policy_id,
            "policy_file_sha256": self.policy_file_sha256,
            "preview_manifest_file_sha256": self.preview_manifest_file_sha256,
            "detector_noise_config_file_sha256": self.detector_noise_config_file_sha256,
            "validation_status": self.validation_status,
            "status": self.status,
            "records": [record.manifest_record() for record in self.records],
        }


def load_m1_simulation_baseline_policy(
    path: str | Path,
) -> LoadedM1SimulationBaselinePolicy:
    policy_path = Path(path).resolve()
    with policy_path.open("r", encoding="utf-8") as stream:
        payload: Any = yaml.safe_load(stream)
    if not isinstance(payload, dict):
        raise ValueError("M1 simulation baseline policy must be a YAML mapping")
    return LoadedM1SimulationBaselinePolicy(
        config=M1SimulationBaselinePolicy.model_validate(payload),
        path=policy_path,
        file_sha256=file_sha256(policy_path),
    )


def _record(
    check_id: str,
    passed: bool,
    *,
    reason_code: str,
    detail: str,
) -> M1SimulationBaselineCheckRecord:
    return M1SimulationBaselineCheckRecord(
        check_id=check_id,
        status="passed" if passed else "failed",
        reason_code=None if passed else reason_code,
        detail=detail,
    )


def _blocked(check_id: str, detail: str) -> M1SimulationBaselineCheckRecord:
    return M1SimulationBaselineCheckRecord(
        check_id=check_id,
        status="blocked",
        reason_code="preview_integrity_unavailable",
        detail=detail,
    )


def _noise_record(
    policy: M1SimulationBaselinePolicy,
    noise_config_path: str | Path,
) -> tuple[M1SimulationBaselineCheckRecord, str | None]:
    try:
        configured = run_detector_noise_moment_audit_config(noise_config_path)
    except Exception as error:  # noqa: BLE001 - retain the failed independent audit.
        return (
            M1SimulationBaselineCheckRecord(
                check_id="detector_noise_moments",
                status="failed",
                reason_code="detector_noise_audit_error",
                detail=f"{type(error).__name__}: {error}",
            ),
            None,
        )
    identity_ok = (
        configured.config_file_sha256
        == policy.expected_noise_audit_config_file_sha256
    )
    moment_ok = (
        not policy.require_detector_noise_moment_pass
        or configured.audit.status == "passed"
    )
    passed = identity_ok and moment_ok
    reason = (
        "detector_noise_config_identity_mismatch"
        if not identity_ok
        else "detector_noise_moment_failure"
    )
    detail = (
        f"config={configured.config_file_sha256}; status={configured.audit.status}; "
        f"levels={len(configured.audit.records)}"
    )
    return (
        _record(
            "detector_noise_moments",
            passed,
            reason_code=reason,
            detail=detail,
        ),
        configured.config_file_sha256,
    )


def evaluate_m1_simulation_baseline(
    policy_path: str | Path,
    preview_directory: str | Path,
    noise_config_path: str | Path,
) -> M1SimulationBaselineAudit:
    """Evaluate and retain every baseline check without treating it as physical validation."""

    loaded = load_m1_simulation_baseline_policy(policy_path)
    policy = loaded.config
    directory = Path(preview_directory).resolve()
    manifest_path = directory / "spectrum-preview.manifest.json"
    manifest_hash = file_sha256(manifest_path) if manifest_path.is_file() else None
    noise_record, noise_hash = _noise_record(policy, noise_config_path)
    check_ids = (
        "source_identity",
        "dimensions",
        "grid_convergence",
        "detector_masks",
        "spectral_throughput",
        "curve_policy",
    )
    try:
        validated = validate_m1_simulation_preview_artifact(directory)
        with manifest_path.open("r", encoding="utf-8") as stream:
            payload: Any = json.load(stream)
        if not isinstance(payload, dict):
            raise ValueError("preview manifest must be a JSON object")
    except Exception as error:  # noqa: BLE001 - retain all blocked checks.
        records = [M1SimulationBaselineCheckRecord(
            check_id="artifact_integrity",
            status="failed",
            reason_code="preview_artifact_invalid",
            detail=f"{type(error).__name__}: {error}",
        )]
        records.extend(
            _blocked(check_id, "preview artifact integrity failed")
            for check_id in check_ids
        )
        records.append(noise_record)
        return M1SimulationBaselineAudit(
            policy_id=policy.policy_id,
            policy_file_sha256=loaded.file_sha256,
            preview_manifest_file_sha256=manifest_hash,
            detector_noise_config_file_sha256=noise_hash,
            validation_status=policy.validation_status,
            status="failed",
            records=tuple(records),
        )

    records = [M1SimulationBaselineCheckRecord(
        check_id="artifact_integrity",
        status="passed",
        reason_code=None,
        detail=f"manifest={validated.manifest_file_hash}",
    )]
    identity_pairs = (
        ("preview_id", policy.expected_preview_id),
        ("schema_version", policy.expected_preview_manifest_schema_version),
        ("atomic_snapshot_file_sha256", policy.expected_atomic_snapshot_file_sha256),
        ("line_selection_file_sha256", policy.expected_line_selection_file_sha256),
        ("instrument_config_file_sha256", policy.expected_instrument_config_file_sha256),
        ("preview_config_file_sha256", policy.expected_preview_config_file_sha256),
    )
    identity_ok = all(payload.get(key) == expected for key, expected in identity_pairs)
    records.append(_record(
        "source_identity",
        identity_ok,
        reason_code="source_identity_mismatch",
        detail="; ".join(f"{key}={payload.get(key)}" for key, _ in identity_pairs),
    ))
    dimensions_ok = (
        validated.source_grid_points == policy.expected_source_grid_points
        and validated.pixel_count == policy.expected_pixel_count
        and validated.selected_line_count == policy.expected_selected_line_count
    )
    records.append(_record(
        "dimensions",
        dimensions_ok,
        reason_code="baseline_dimensions_mismatch",
        detail=(
            f"source_points={validated.source_grid_points}; pixels={validated.pixel_count}; "
            f"lines={validated.selected_line_count}"
        ),
    ))
    convergence = payload.get("grid_convergence")
    if policy.require_grid_convergence:
        final = (
            convergence.get("records", [])[-1]
            if isinstance(convergence, dict) and convergence.get("records")
            else None
        )
        grid_ok = (
            isinstance(convergence, dict)
            and convergence.get("status") == "converged"
            and isinstance(final, dict)
            and isinstance(final.get("relative_l1_signal_count_difference"), (int, float))
            and isinstance(final.get("maximum_pixel_difference_over_peak_signal"), (int, float))
            and final["relative_l1_signal_count_difference"]
            <= policy.maximum_grid_relative_l1_difference
            and final["maximum_pixel_difference_over_peak_signal"]
            <= policy.maximum_grid_peak_relative_difference
        )
        grid_status = convergence.get("status") if isinstance(convergence, dict) else None
        grid_detail = f"status={grid_status}; final={final}"
    else:
        grid_ok = True
        grid_detail = "grid convergence not required by this policy"
    records.append(_record(
        "grid_convergence",
        grid_ok,
        reason_code="grid_convergence_policy_failure",
        detail=grid_detail,
    ))
    saturated = payload.get("saturated_pixel_count")
    bad = payload.get("bad_pixel_count")
    mask_ok = (
        isinstance(saturated, int)
        and isinstance(bad, int)
        and saturated <= policy.maximum_saturated_pixel_count
        and bad <= policy.maximum_bad_pixel_count
    )
    records.append(_record(
        "detector_masks",
        mask_ok,
        reason_code="detector_mask_limit_exceeded",
        detail=f"saturated={saturated}; bad={bad}",
    ))
    throughput = payload.get("spectral_throughput_audit")
    ratios = (
        throughput.get("response_weighted_to_source_ratio"),
        throughput.get("ilsf_retained_fraction"),
        throughput.get("detector_band_retained_fraction"),
    ) if isinstance(throughput, dict) else (None, None, None)
    throughput_ok = all(
        isinstance(value, (int, float))
        and np.isfinite(value)
        and abs(float(value) - 1.0)
        <= policy.maximum_throughput_ratio_deviation_from_unity
        for value in ratios
    )
    records.append(_record(
        "spectral_throughput",
        throughput_ok,
        reason_code="throughput_ratio_regression",
        detail=f"ratios={ratios}",
    ))
    assumptions = payload.get("assumptions")
    actual_curve_policy = (
        assumptions.get("curve_out_of_bounds_policy")
        if isinstance(assumptions, dict)
        else None
    )
    records.append(_record(
        "curve_policy",
        actual_curve_policy == policy.required_curve_out_of_bounds_policy,
        reason_code="curve_policy_mismatch",
        detail=f"policy={actual_curve_policy}",
    ))
    records.append(noise_record)
    status: AuditStatus = (
        "passed" if all(record.status == "passed" for record in records) else "failed"
    )
    return M1SimulationBaselineAudit(
        policy_id=policy.policy_id,
        policy_file_sha256=loaded.file_sha256,
        preview_manifest_file_sha256=manifest_hash,
        detector_noise_config_file_sha256=noise_hash,
        validation_status=policy.validation_status,
        status=status,
        records=tuple(records),
    )


def write_m1_simulation_baseline_audit(
    audit: M1SimulationBaselineAudit,
    output_path: str | Path,
) -> Path:
    """Write a non-overwriting JSON audit; no local spectral arrays are copied."""

    path = Path(output_path).resolve()
    if path.exists():
        raise FileExistsError(f"refusing to overwrite M1 baseline audit: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(audit.manifest_record(), indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return path
