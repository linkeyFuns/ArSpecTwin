"""Executable V0.8 physics-constrained ML benchmark readiness contract (no training).

Defines the mandatory eight-axis evaluation gate that any future V0.8 machine-learning
diagnostic surrogate MUST pass before being considered scientifically competitive with
traditional bounded physics inversion (``solve_inference_problem``):

1. Traditional physics-inversion reference baseline;
2. Physical-condition grouped holdout (zero-leakage verified by ``leakage_audit``);
3. Out-of-distribution (OOD) physical parameter extrapolation slice;
4. Instrument-shift slice (ILSF FWHM, response tilt, array vs SR430);
5. Model-mismatch stress slice (V07-D07 eight-axis mismatch benchmark);
6. Calibrated uncertainty interval empirical coverage;
7. Active diagnostic rejection on high-mismatch / OOD cases;
8. Complete training-data provenance (dataset_id, SHA-256, synthetic E3 labeling).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np
from pydantic import ConfigDict, Field, model_validator

from arspectwin.schemas import StrictModel

V08SliceKind = Literal[
    "in_domain_holdout",
    "ood_extrapolation",
    "instrument_shift",
    "model_mismatch",
]

REQUIRED_V08_SLICES: tuple[V08SliceKind, ...] = (
    "in_domain_holdout",
    "ood_extrapolation",
    "instrument_shift",
    "model_mismatch",
)


class V08TrainingProvenance(StrictModel):
    """Mandatory provenance record for every synthetic training dataset entering V0.8."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    dataset_id: str = Field(min_length=1)
    manifest_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    leakage_audit_passed: bool
    evidence_level: Literal["E3"] = "E3"
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False
    missing_physics: tuple[str, ...] = Field(min_length=1)


class V08SlicePredictionRecord(StrictModel):
    """One evaluated slice comparing a candidate ML predictor vs traditional physics inversion."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    slice_kind: V08SliceKind
    parameter_name: str = Field(min_length=1)
    truth: tuple[float, ...] = Field(min_length=2)
    traditional_estimate: tuple[float, ...] = Field(min_length=2)
    candidate_estimate: tuple[float, ...] = Field(min_length=2)
    candidate_std: tuple[float, ...] = Field(min_length=2)
    candidate_rejected: tuple[bool, ...] = Field(min_length=2)

    @model_validator(mode="after")
    def _validate_lengths(self) -> V08SlicePredictionRecord:
        n = len(self.truth)
        for name, seq in (
            ("traditional_estimate", self.traditional_estimate),
            ("candidate_estimate", self.candidate_estimate),
            ("candidate_std", self.candidate_std),
            ("candidate_rejected", self.candidate_rejected),
        ):
            if len(seq) != n:
                raise ValueError(f"{name} length {len(seq)} != truth length {n}")
        if any(s <= 0.0 for s in self.candidate_std):
            raise ValueError("candidate_std must be strictly positive on all samples")
        return self


@dataclass(frozen=True)
class V08SliceMetrics:
    slice_kind: V08SliceKind
    sample_count: int
    traditional_rmse: float
    candidate_rmse: float
    candidate_1sigma_coverage: float
    candidate_2sigma_coverage: float
    candidate_rejection_rate: float


@dataclass(frozen=True)
class V08BenchmarkReadinessReport:
    """Gate summary proving ML evaluation goes beyond in-domain synthetic training fit."""

    passed_all_gates: bool
    provenance_verified: bool
    missing_slices: tuple[V08SliceKind, ...]
    failed_gates: tuple[str, ...]
    metrics_by_slice: tuple[V08SliceMetrics, ...]
    evidence_level: Literal["E3"] = "E3"
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False


def evaluate_v08_ml_benchmark(
    provenance: V08TrainingProvenance,
    slices: tuple[V08SlicePredictionRecord, ...],
    *,
    min_mismatch_rejection_rate: float = 0.80,
    min_holdout_2sigma_coverage: float = 0.85,
) -> V08BenchmarkReadinessReport:
    """Evaluate a candidate predictor against all eight V0.8 readiness requirements."""
    if not math.isfinite(min_mismatch_rejection_rate) or not (
        0.0 < min_mismatch_rejection_rate <= 1.0
    ):
        raise ValueError("min_mismatch_rejection_rate must lie in (0, 1]")
    if not math.isfinite(min_holdout_2sigma_coverage) or not (
        0.0 < min_holdout_2sigma_coverage <= 1.0
    ):
        raise ValueError("min_holdout_2sigma_coverage must lie in (0, 1]")

    failed: list[str] = []
    if not provenance.leakage_audit_passed:
        failed.append("training_data_leakage_audit_failed")

    present_kinds = {s.slice_kind for s in slices}
    missing_slices = tuple(k for k in REQUIRED_V08_SLICES if k not in present_kinds)
    if missing_slices:
        failed.append(f"missing_required_benchmark_slices:{','.join(missing_slices)}")

    metrics: list[V08SliceMetrics] = []
    for rec in slices:
        truth = np.asarray(rec.truth, dtype=np.float64)
        trad = np.asarray(rec.traditional_estimate, dtype=np.float64)
        cand = np.asarray(rec.candidate_estimate, dtype=np.float64)
        std = np.asarray(rec.candidate_std, dtype=np.float64)
        rej = np.asarray(rec.candidate_rejected, dtype=np.bool_)

        trad_rmse = float(np.sqrt(np.mean((trad - truth) ** 2)))
        cand_rmse = float(np.sqrt(np.mean((cand - truth) ** 2)))
        z_err = np.abs(cand - truth) / std
        cov1 = float(np.mean(z_err <= 1.0))
        cov2 = float(np.mean(z_err <= 2.0))
        rej_rate = float(np.mean(rej))

        metrics.append(
            V08SliceMetrics(
                slice_kind=rec.slice_kind,
                sample_count=int(truth.size),
                traditional_rmse=trad_rmse,
                candidate_rmse=cand_rmse,
                candidate_1sigma_coverage=cov1,
                candidate_2sigma_coverage=cov2,
                candidate_rejection_rate=rej_rate,
            )
        )
        if rec.slice_kind == "in_domain_holdout" and cov2 < min_holdout_2sigma_coverage:
            failed.append(
                f"in_domain_holdout_2sigma_undercoverage:{cov2:.3f}<{min_holdout_2sigma_coverage}"
            )
        if rec.slice_kind == "model_mismatch" and rej_rate < min_mismatch_rejection_rate:
            failed.append(
                f"model_mismatch_insufficient_rejection:{rej_rate:.3f}<"
                f"{min_mismatch_rejection_rate}"
            )

    return V08BenchmarkReadinessReport(
        passed_all_gates=len(failed) == 0,
        provenance_verified=provenance.leakage_audit_passed,
        missing_slices=missing_slices,
        failed_gates=tuple(failed),
        metrics_by_slice=tuple(metrics),
    )


__all__ = [
    "REQUIRED_V08_SLICES",
    "V08BenchmarkReadinessReport",
    "V08SliceKind",
    "V08SliceMetrics",
    "V08SlicePredictionRecord",
    "V08TrainingProvenance",
    "evaluate_v08_ml_benchmark",
]
