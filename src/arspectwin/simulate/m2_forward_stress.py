"""Failure-retaining M2 population-to-pixel stress audit on a synthetic grid."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike
from pydantic import Field

from arspectwin.instrument import GeneralSpectrometerModel, simulate_general_spectrometer
from arspectwin.kinetics import RateCoefficientSnapshot, ReducedCRTopology, simulate_reduced_cr
from arspectwin.schemas import AtomicSnapshot, StrictModel, Transition
from arspectwin.simulate.m2_stress import LoadedM2SolverStressConfig, M2SolverStressConfig
from arspectwin.spectra import atomic_cr_spectrum

ForwardStatus = Literal["success", "qc_failed", "model_failed"]
ForwardStage = Literal["kinetics", "spectrum", "instrument", "qc"]


class M2ForwardStressPolicy(StrictModel):
    policy_id: str = Field(min_length=1)
    validation_status: Literal["synthetic_software_test_only"]
    maximum_relative_residual: float = Field(ge=0.0)
    maximum_density_relative_error: float = Field(ge=0.0)
    maximum_condition_number: float = Field(gt=0.0)
    maximum_saturated_pixel_count: int = Field(ge=0)
    maximum_signal_to_line_radiance_relative_difference: float = Field(ge=0.0)


@dataclass(frozen=True)
class M2ForwardStressRecord:
    attempt_index: int
    variant_id: str
    reduced_field_Td: float
    electron_density_m3: float
    total_argon_density_m3: float
    status: ForwardStatus
    failed_stage: ForwardStage | None
    reason_code: str | None
    reason_codes: tuple[str, ...]
    error_message: str | None
    relative_steady_state_residual: float | None
    relative_density_error: float | None
    condition_number: float | None
    solved_rank: int | None
    tracked_state_population_fraction: float | None
    integrated_line_radiance_W_m2_sr: float | None
    intrinsic_spectral_integral_W_m2_sr: float | None
    expected_signal_counts_sum: float | None
    expected_total_counts_sum: float | None
    signal_to_line_radiance_relative_difference: float | None
    pixel_count: int | None
    saturated_pixel_count: int | None
    expected_linear_counts: tuple[float, ...] | None
    detector_counts: tuple[float, ...] | None
    saturated_mask: tuple[bool, ...] | None
    active_process_ids: tuple[str, ...]
    disabled_process_ids: tuple[str, ...]

    def manifest_record(self) -> dict[str, object]:
        return {
            "attempt_index": self.attempt_index,
            "variant_id": self.variant_id,
            "reduced_field_Td": self.reduced_field_Td,
            "electron_density_m3": self.electron_density_m3,
            "total_argon_density_m3": self.total_argon_density_m3,
            "status": self.status,
            "failed_stage": self.failed_stage,
            "reason_code": self.reason_code,
            "reason_codes": list(self.reason_codes),
            "error_message": self.error_message,
            "relative_steady_state_residual": self.relative_steady_state_residual,
            "relative_density_error": self.relative_density_error,
            "condition_number": self.condition_number,
            "solved_rank": self.solved_rank,
            "tracked_state_population_fraction": self.tracked_state_population_fraction,
            "integrated_line_radiance_W_m2_sr": self.integrated_line_radiance_W_m2_sr,
            "intrinsic_spectral_integral_W_m2_sr": self.intrinsic_spectral_integral_W_m2_sr,
            "expected_signal_counts_sum": self.expected_signal_counts_sum,
            "expected_total_counts_sum": self.expected_total_counts_sum,
            "signal_to_line_radiance_relative_difference": (
                self.signal_to_line_radiance_relative_difference
            ),
            "pixel_count": self.pixel_count,
            "saturated_pixel_count": self.saturated_pixel_count,
            "expected_linear_counts": (
                list(self.expected_linear_counts)
                if self.expected_linear_counts is not None
                else None
            ),
            "detector_counts": (
                list(self.detector_counts) if self.detector_counts is not None else None
            ),
            "saturated_mask": (
                list(self.saturated_mask) if self.saturated_mask is not None else None
            ),
            "active_process_ids": list(self.active_process_ids),
            "disabled_process_ids": list(self.disabled_process_ids),
        }


@dataclass(frozen=True)
class M2ForwardStressAudit:
    audit_id: str
    policy_id: str
    validation_status: str
    grid_config_file_sha256: str | None
    topology_id: str
    atomic_snapshot_id: str
    rate_snapshot_id: str
    instrument_model_id: str
    selected_transition_ids: tuple[str, ...]
    source_grid_points: int
    pixel_centers_m: tuple[float, ...]
    status: Literal["passed", "failed"]
    records: tuple[M2ForwardStressRecord, ...]
    replay_config_file_sha256: str | None = None
    atomic_snapshot_file_sha256: str | None = None
    topology_file_sha256: str | None = None
    rate_snapshot_file_sha256: str | None = None
    rate_topology_binding_status: Literal["matched", "unbound_legacy"] | None = None
    instrument_file_sha256: str | None = None
    rate_scale_by_process_id: tuple[tuple[str, float], ...] = ()

    def manifest_record(self) -> dict[str, object]:
        status_counts = {
            state: sum(record.status == state for record in self.records)
            for state in ("success", "qc_failed", "model_failed")
        }
        payload: dict[str, object] = {
            "schema_version": "1.1.0",
            "audit_id": self.audit_id,
            "policy_id": self.policy_id,
            "validation_status": self.validation_status,
            "grid_config_file_sha256": self.grid_config_file_sha256,
            "replay_config_file_sha256": self.replay_config_file_sha256,
            "atomic_snapshot_file_sha256": self.atomic_snapshot_file_sha256,
            "topology_file_sha256": self.topology_file_sha256,
            "rate_snapshot_file_sha256": self.rate_snapshot_file_sha256,
            "rate_topology_binding_status": self.rate_topology_binding_status,
            "instrument_file_sha256": self.instrument_file_sha256,
            "topology_id": self.topology_id,
            "atomic_snapshot_id": self.atomic_snapshot_id,
            "rate_snapshot_id": self.rate_snapshot_id,
            "instrument_model_id": self.instrument_model_id,
            "selected_transition_ids": list(self.selected_transition_ids),
            "source_grid_points": self.source_grid_points,
            "pixel_centers_m": list(self.pixel_centers_m),
            "status": self.status,
            "status_counts": status_counts,
            "records": [record.manifest_record() for record in self.records],
        }
        if self.rate_scale_by_process_id:
            payload["rate_scale_by_process_id"] = [
                [process_id, factor] for process_id, factor in self.rate_scale_by_process_id
            ]
        return payload


def run_m2_forward_stress_audit(
    config_or_loaded: M2SolverStressConfig | LoadedM2SolverStressConfig,
    *,
    policy: M2ForwardStressPolicy,
    topology: ReducedCRTopology,
    atomic_snapshot: AtomicSnapshot,
    transitions: tuple[Transition, ...],
    rate_snapshot: RateCoefficientSnapshot,
    instrument: GeneralSpectrometerModel,
    source_wavelength_m: ArrayLike,
    line_of_sight_m: float,
    gaussian_sigma_m: ArrayLike | float,
    lorentz_hwhm_m: ArrayLike | float,
    rate_scale_by_process_id: Mapping[str, float] | None = None,
) -> M2ForwardStressAudit:
    """Exercise every grid point through CR, intrinsic lines, and deterministic detector pixels."""

    if isinstance(config_or_loaded, LoadedM2SolverStressConfig):
        config = config_or_loaded.config
        grid_hash: str | None = config_or_loaded.file_sha256
    else:
        config = config_or_loaded
        grid_hash = None
    if config.tracked_state_id not in {state.state_id for state in topology.states}:
        raise ValueError("tracked M2 state is absent from the topology")
    wavelength = np.asarray(source_wavelength_m, dtype=np.float64)
    if wavelength.ndim != 1 or wavelength.size < 3 or not np.all(np.isfinite(wavelength)):
        raise ValueError("M2 forward stress source grid must be finite with at least three points")
    if np.any(np.diff(wavelength) <= 0.0):
        raise ValueError("M2 forward stress source grid must be strictly increasing")

    records: list[M2ForwardStressRecord] = []
    conditions = product(
        config.reduced_field_Td,
        config.electron_density_m3,
        config.total_argon_density_m3,
        config.variants,
    )
    for attempt_index, (field, electron_density, argon_density, variant) in enumerate(conditions):
        stage: ForwardStage = "kinetics"
        residual: float | None = None
        density_error: float | None = None
        condition_number: float | None = None
        rank: int | None = None
        tracked_fraction: float | None = None
        line_radiance: float | None = None
        intrinsic_integral: float | None = None
        signal_counts: float | None = None
        total_counts: float | None = None
        signal_difference: float | None = None
        pixel_count: int | None = None
        saturated_count: int | None = None
        expected_linear_counts: tuple[float, ...] | None = None
        detector_counts: tuple[float, ...] | None = None
        saturated_mask: tuple[bool, ...] | None = None
        active: tuple[str, ...] = ()
        disabled: tuple[str, ...] = ()
        try:
            kinetics = simulate_reduced_cr(
                topology,
                atomic_snapshot,
                rate_snapshot,
                reduced_field_Td=field,
                electron_density_m3=electron_density,
                total_argon_density_m3=argon_density,
                process_overrides=dict(variant.process_overrides),
                rate_scale_by_process_id=rate_scale_by_process_id,
            )
            residual = kinetics.solution.relative_residual
            density_error = abs(float(np.sum(kinetics.solution.population_m3)) - argon_density) / (
                argon_density
            )
            condition_number = kinetics.solution.condition_number
            rank = kinetics.solution.rank
            tracked_fraction = (
                kinetics.population_by_state[config.tracked_state_id] / argon_density
            )
            active = kinetics.active_process_ids
            disabled = kinetics.disabled_process_ids

            stage = "spectrum"
            intrinsic = atomic_cr_spectrum(
                atomic_snapshot,
                transitions,
                wavelength,
                population_by_level_m3=kinetics.population_by_state,
                line_of_sight_m=line_of_sight_m,
                gaussian_sigma_m=gaussian_sigma_m,
                lorentz_hwhm_m=lorentz_hwhm_m,
                wavelength_medium=instrument.wavelength_medium,
            )
            line_radiance = float(np.sum(intrinsic.integrated_line_radiance_W_m2_sr))
            intrinsic_integral = float(
                np.trapezoid(intrinsic.spectral_density_W_m2_sr_m, intrinsic.wavelength_m)
            )

            stage = "instrument"
            if intrinsic.wavelength_medium is not instrument.wavelength_medium:
                raise ValueError("atomic and instrument wavelength medium do not match")
            observation = simulate_general_spectrometer(
                intrinsic.wavelength_m,
                intrinsic.spectral_density_W_m2_sr_m,
                instrument,
                rng=None,
                cosmic_ray_probability=0.0,
                wavelength_medium=instrument.wavelength_medium,
            )
            throughput = observation.spectral_throughput_audit
            signal_counts = throughput.expected_signal_counts_sum
            total_counts = throughput.expected_total_counts_sum
            pixel_count = int(observation.expected_linear_counts.size)
            saturated_count = int(np.count_nonzero(observation.saturated_mask))
            expected_linear_counts = tuple(
                float(value) for value in observation.expected_linear_counts
            )
            detector_counts = tuple(float(value) for value in observation.counts)
            saturated_mask = tuple(bool(value) for value in observation.saturated_mask)
            signal_integral = signal_counts / (
                instrument.exposure_s * instrument.conversion_counts_m2_sr_per_joule
            )
            signal_difference = (
                abs(signal_integral - line_radiance) / line_radiance
                if line_radiance > 0.0
                else None
            )

            stage = "qc"
            reasons: list[str] = []
            if residual > policy.maximum_relative_residual:
                reasons.append("steady_state_residual_exceeded")
            if density_error > policy.maximum_density_relative_error:
                reasons.append("density_conservation_error")
            if (
                not np.isfinite(condition_number)
                or condition_number > policy.maximum_condition_number
            ):
                reasons.append("condition_number_exceeded")
            if rank != len(kinetics.state_ids):
                reasons.append("solved_rank_mismatch")
            if not set(variant.expected_disabled_process_ids).issubset(disabled):
                reasons.append("process_ablation_mismatch")
            if line_radiance <= 0.0 or intrinsic_integral <= 0.0:
                reasons.append("line_radiance_unavailable")
            if signal_counts <= 0.0 or not np.isfinite(signal_counts):
                reasons.append("pixel_signal_unavailable")
            if saturated_count > policy.maximum_saturated_pixel_count:
                reasons.append("saturation_limit_exceeded")
            if signal_difference is None or (
                signal_difference > policy.maximum_signal_to_line_radiance_relative_difference
            ):
                reasons.append("signal_to_line_radiance_difference_exceeded")
            if not np.isclose(
                total_counts,
                float(np.sum(observation.expected_linear_counts)),
                rtol=1e-12,
                atol=0.0,
            ):
                reasons.append("expected_count_identity_mismatch")
            records.append(M2ForwardStressRecord(
                attempt_index=attempt_index,
                variant_id=variant.variant_id,
                reduced_field_Td=float(field),
                electron_density_m3=float(electron_density),
                total_argon_density_m3=float(argon_density),
                status="success" if not reasons else "qc_failed",
                failed_stage=None if not reasons else "qc",
                reason_code=None if not reasons else reasons[0],
                reason_codes=tuple(reasons),
                error_message=None,
                relative_steady_state_residual=residual,
                relative_density_error=density_error,
                condition_number=condition_number,
                solved_rank=rank,
                tracked_state_population_fraction=tracked_fraction,
                integrated_line_radiance_W_m2_sr=line_radiance,
                intrinsic_spectral_integral_W_m2_sr=intrinsic_integral,
                expected_signal_counts_sum=signal_counts,
                expected_total_counts_sum=total_counts,
                signal_to_line_radiance_relative_difference=signal_difference,
                pixel_count=pixel_count,
                saturated_pixel_count=saturated_count,
                expected_linear_counts=expected_linear_counts,
                detector_counts=detector_counts,
                saturated_mask=saturated_mask,
                active_process_ids=active,
                disabled_process_ids=disabled,
            ))
        except Exception as error:  # noqa: BLE001 - retain the stage and all partial values.
            records.append(M2ForwardStressRecord(
                attempt_index=attempt_index,
                variant_id=variant.variant_id,
                reduced_field_Td=float(field),
                electron_density_m3=float(electron_density),
                total_argon_density_m3=float(argon_density),
                status="model_failed",
                failed_stage=stage,
                reason_code=f"{stage}_simulation_error",
                reason_codes=(f"{stage}_simulation_error",),
                error_message=f"{type(error).__name__}: {error}",
                relative_steady_state_residual=residual,
                relative_density_error=density_error,
                condition_number=condition_number,
                solved_rank=rank,
                tracked_state_population_fraction=tracked_fraction,
                integrated_line_radiance_W_m2_sr=line_radiance,
                intrinsic_spectral_integral_W_m2_sr=intrinsic_integral,
                expected_signal_counts_sum=signal_counts,
                expected_total_counts_sum=total_counts,
                signal_to_line_radiance_relative_difference=signal_difference,
                pixel_count=pixel_count,
                saturated_pixel_count=saturated_count,
                expected_linear_counts=expected_linear_counts,
                detector_counts=detector_counts,
                saturated_mask=saturated_mask,
                active_process_ids=active,
                disabled_process_ids=disabled,
            ))
    status: Literal["passed", "failed"] = (
        "passed" if all(record.status == "success" for record in records) else "failed"
    )
    return M2ForwardStressAudit(
        audit_id=config.audit_id,
        policy_id=policy.policy_id,
        validation_status=policy.validation_status,
        grid_config_file_sha256=grid_hash,
        topology_id=topology.model_id,
        atomic_snapshot_id=atomic_snapshot.snapshot_id,
        rate_snapshot_id=rate_snapshot.snapshot_id,
        instrument_model_id=instrument.model_id,
        selected_transition_ids=tuple(t.transition_id for t in transitions),
        source_grid_points=wavelength.size,
        pixel_centers_m=tuple(float(value) for value in instrument.pixel_centers_m),
        status=status,
        records=tuple(records),
        rate_scale_by_process_id=tuple(sorted((rate_scale_by_process_id or {}).items())),
    )


def write_m2_forward_stress_audit(audit: M2ForwardStressAudit, output_path: str | Path) -> Path:
    """Write a checksummed JSON audit without replacing earlier attempts."""

    path = Path(output_path).resolve()
    payload = audit.manifest_record()
    payload["content_sha256"] = _m2_forward_content_sha256(payload)
    serialized = json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(serialized)
    except FileExistsError as error:
        raise FileExistsError(f"refusing to overwrite M2 forward stress audit: {path}") from error
    return path


def _m2_forward_content_sha256(payload: dict[str, object]) -> str:
    """Hash canonical report content excluding its own checksum field."""

    unsigned = {key: value for key, value in payload.items() if key != "content_sha256"}
    canonical = json.dumps(
        unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()
