"""Reproducible statistical-moment audit for the synthetic detector noise model."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from numpy.typing import ArrayLike
from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.instrument.detector import sample_detector
from arspectwin.schemas import StrictModel

MomentStatus = Literal["passed", "failed"]


@dataclass(frozen=True)
class DetectorNoiseMomentRecord:
    mean_counts: float
    expected_mean_counts: float
    sampled_mean_counts: float
    expected_variance_counts2: float
    sampled_variance_counts2: float
    mean_standard_error_counts: float
    variance_standard_error_counts2: float
    mean_absolute_z_score: float
    variance_absolute_z_score: float
    status: MomentStatus
    reason_codes: tuple[str, ...]

    def manifest_record(self) -> dict[str, object]:
        return {
            "mean_counts": self.mean_counts,
            "expected_mean_counts": self.expected_mean_counts,
            "sampled_mean_counts": self.sampled_mean_counts,
            "expected_variance_counts2": self.expected_variance_counts2,
            "sampled_variance_counts2": self.sampled_variance_counts2,
            "mean_standard_error_counts": self.mean_standard_error_counts,
            "variance_standard_error_counts2": self.variance_standard_error_counts2,
            "mean_absolute_z_score": self.mean_absolute_z_score,
            "variance_absolute_z_score": self.variance_absolute_z_score,
            "status": self.status,
            "reason_codes": list(self.reason_codes),
        }


@dataclass(frozen=True)
class DetectorNoiseMomentAudit:
    audit_id: str
    seed: int
    samples_per_level: int
    read_noise_std_counts: float
    z_score_limit: float
    shot_noise_enabled: bool
    read_noise_enabled: bool
    status: MomentStatus
    records: tuple[DetectorNoiseMomentRecord, ...]

    def manifest_record(self) -> dict[str, object]:
        return {
            "schema_version": "1.0.0",
            "audit_id": self.audit_id,
            "seed": self.seed,
            "samples_per_level": self.samples_per_level,
            "read_noise_std_counts": self.read_noise_std_counts,
            "z_score_limit": self.z_score_limit,
            "process_switches": {
                "shot_noise_enabled": self.shot_noise_enabled,
                "read_noise_enabled": self.read_noise_enabled,
            },
            "status": self.status,
            "records": [record.manifest_record() for record in self.records],
        }


class DetectorNoiseMomentAuditConfig(StrictModel):
    schema_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    audit_id: str = Field(min_length=1)
    validation_status: Literal["synthetic_software_test_only"]
    mean_counts_levels: tuple[float, ...] = Field(min_length=1)
    read_noise_std_counts: float = Field(ge=0.0)
    samples_per_level: int = Field(ge=2)
    seed: int = Field(ge=0)
    z_score_limit: float = Field(gt=0.0)

    @model_validator(mode="after")
    def validate_levels(self) -> DetectorNoiseMomentAuditConfig:
        levels = np.asarray(self.mean_counts_levels, dtype=np.float64)
        if not np.all(np.isfinite(levels)) or np.any(levels < 0.0):
            raise ValueError("mean-count levels must be finite and non-negative")
        if np.unique(levels).size != levels.size:
            raise ValueError("mean-count levels must be unique")
        return self


@dataclass(frozen=True)
class ConfiguredDetectorNoiseMomentAudit:
    config: DetectorNoiseMomentAuditConfig
    config_path: Path
    config_file_sha256: str
    audit: DetectorNoiseMomentAudit

    def manifest_record(self) -> dict[str, object]:
        payload = self.audit.manifest_record()
        payload["validation_status"] = self.config.validation_status
        payload["config_file_sha256"] = self.config_file_sha256
        return payload


def _absolute_z_score(sampled: float, expected: float, standard_error: float) -> float:
    difference = abs(sampled - expected)
    if standard_error == 0.0:
        return 0.0 if difference == 0.0 else float("inf")
    return float(difference / standard_error)


def run_detector_noise_moment_audit(
    *,
    audit_id: str,
    mean_counts_levels: ArrayLike,
    read_noise_std_counts: float,
    samples_per_level: int,
    seed: int,
    z_score_limit: float,
) -> DetectorNoiseMomentAudit:
    """Compare sampled moments with exact Poisson-plus-Gaussian moment expectations.

    The sample-variance standard error uses the exact fourth central moment of an independent
    Poisson variate plus a zero-mean Gaussian variate. Every requested count level is retained.
    """

    if not audit_id:
        raise ValueError("audit_id is required")
    levels = np.asarray(mean_counts_levels, dtype=np.float64)
    if levels.ndim != 1 or levels.size == 0:
        raise ValueError("at least one one-dimensional mean-count level is required")
    if not np.all(np.isfinite(levels)) or np.any(levels < 0.0):
        raise ValueError("mean-count levels must be finite and non-negative")
    if np.unique(levels).size != levels.size:
        raise ValueError("mean-count levels must be unique")
    if isinstance(samples_per_level, bool) or samples_per_level < 2:
        raise ValueError("samples_per_level must be an integer of at least two")
    if not np.isfinite(read_noise_std_counts) or read_noise_std_counts < 0.0:
        raise ValueError("read noise standard deviation must be non-negative and finite")
    if not np.isfinite(z_score_limit) or z_score_limit <= 0.0:
        raise ValueError("z-score limit must be positive and finite")
    if isinstance(seed, bool) or seed < 0:
        raise ValueError("seed must be a non-negative integer")

    rng = np.random.default_rng(seed)
    records: list[DetectorNoiseMomentRecord] = []
    gaussian_variance = float(read_noise_std_counts**2)
    for mean_count in levels:
        mean = float(mean_count)
        samples = sample_detector(
            np.full(samples_per_level, mean, dtype=np.float64),
            read_noise_std_counts,
            rng,
        )
        sampled_mean = float(np.mean(samples))
        sampled_variance = float(np.var(samples, ddof=1))
        expected_variance = mean + gaussian_variance
        mean_standard_error = float(np.sqrt(expected_variance / samples_per_level))
        fourth_central_moment = mean + 3.0 * expected_variance**2
        variance_sampling_variance = (
            fourth_central_moment
            - ((samples_per_level - 3.0) / (samples_per_level - 1.0))
            * expected_variance**2
        ) / samples_per_level
        variance_standard_error = float(np.sqrt(max(variance_sampling_variance, 0.0)))
        mean_z = _absolute_z_score(sampled_mean, mean, mean_standard_error)
        variance_z = _absolute_z_score(
            sampled_variance,
            expected_variance,
            variance_standard_error,
        )
        reasons: list[str] = []
        if mean_z > z_score_limit:
            reasons.append("mean_moment_outside_z_limit")
        if variance_z > z_score_limit:
            reasons.append("variance_moment_outside_z_limit")
        records.append(DetectorNoiseMomentRecord(
            mean_counts=mean,
            expected_mean_counts=mean,
            sampled_mean_counts=sampled_mean,
            expected_variance_counts2=expected_variance,
            sampled_variance_counts2=sampled_variance,
            mean_standard_error_counts=mean_standard_error,
            variance_standard_error_counts2=variance_standard_error,
            mean_absolute_z_score=mean_z,
            variance_absolute_z_score=variance_z,
            status="passed" if not reasons else "failed",
            reason_codes=tuple(reasons),
        ))
    status: MomentStatus = (
        "passed" if all(record.status == "passed" for record in records) else "failed"
    )
    return DetectorNoiseMomentAudit(
        audit_id=audit_id,
        seed=seed,
        samples_per_level=samples_per_level,
        read_noise_std_counts=float(read_noise_std_counts),
        z_score_limit=float(z_score_limit),
        shot_noise_enabled=True,
        read_noise_enabled=read_noise_std_counts > 0.0,
        status=status,
        records=tuple(records),
    )


def run_detector_noise_moment_audit_config(
    path: str | Path,
) -> ConfiguredDetectorNoiseMomentAudit:
    """Load a versioned synthetic audit contract, hash it, and execute it reproducibly."""

    config_path = Path(path).resolve()
    with config_path.open("r", encoding="utf-8") as stream:
        payload: Any = yaml.safe_load(stream)
    if not isinstance(payload, dict):
        raise ValueError("detector-noise audit configuration must be a YAML mapping")
    config = DetectorNoiseMomentAuditConfig.model_validate(payload)
    audit = run_detector_noise_moment_audit(
        audit_id=config.audit_id,
        mean_counts_levels=config.mean_counts_levels,
        read_noise_std_counts=config.read_noise_std_counts,
        samples_per_level=config.samples_per_level,
        seed=config.seed,
        z_score_limit=config.z_score_limit,
    )
    return ConfiguredDetectorNoiseMomentAudit(
        config=config,
        config_path=config_path,
        config_file_sha256=file_sha256(config_path),
        audit=audit,
    )
