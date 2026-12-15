"""Evaluate diagnostic models on native count data from a bound physics sweep."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from arspectwin.datasets.v08_ml_benchmark import (
    REQUIRED_V08_SLICES,
    V08BenchmarkReadinessReport,
    V08SliceKind,
    V08SlicePredictionRecord,
    V08TrainingProvenance,
    evaluate_v08_ml_benchmark,
)

FloatArray = NDArray[np.float64]
Candidate = Literal["instrument_blind", "instrument_conditioned", "physics_constrained"]


@dataclass(frozen=True)
class DiagnosticCounts:
    """One sampled spectrum with its target, group and externally known instrument."""

    physical_group: str
    temperature_eV: float
    counts: FloatArray
    instrument_id: str
    instrument_features: tuple[float, ...]
    read_noise_variance: float


@dataclass(frozen=True)
class CountManifold:
    """Forward-evaluated detector expectations on a declared temperature support."""

    temperature_eV: FloatArray
    expected_counts: FloatArray

    def fit(
        self, observation: DiagnosticCounts, *, prior_eV: float = 0.0, prior_std_eV: float = 0.0,
    ) -> tuple[float, float]:
        """Minimize weighted count residual over the piecewise-linear forward curve."""
        delta_counts = np.diff(self.expected_counts, axis=0)
        delta_temp = np.diff(self.temperature_eV)
        residual = observation.counts - self.expected_counts[:-1]
        weight = 1.0 / (np.maximum(observation.counts, 1.0) + observation.read_noise_variance)
        slope = (delta_counts * residual) @ weight
        curvature = delta_counts**2 @ weight
        if prior_std_eV > 0.0:
            precision = prior_std_eV**-2
            slope += (prior_eV - self.temperature_eV[:-1]) * delta_temp * precision
            curvature += delta_temp**2 * precision
        alpha = np.clip(slope / np.maximum(curvature, 1e-30), 0.0, 1.0)
        best_temp = self.temperature_eV[:-1] + alpha * delta_temp
        chi2 = (residual - alpha[:, None] * delta_counts)**2 @ weight
        loss = chi2 if prior_std_eV == 0.0 else chi2 + ((best_temp - prior_eV) / prior_std_eV)**2
        picked = int(np.argmin(loss))
        return float(best_temp[picked]), float(np.sqrt(chi2[picked] / observation.counts.size))


@dataclass(frozen=True)
class RiskCoveragePoint:
    accepted_fraction: float
    rmse_eV: float


@dataclass(frozen=True)
class DiagnosticPrediction:
    physical_group: str
    instrument_id: str
    truth_eV: float
    traditional_eV: float
    estimate_eV: float
    rejection_score: float
    rejected: bool


@dataclass(frozen=True)
class DiagnosticSliceReport:
    kind: V08SliceKind
    accepted: int
    accepted_rmse_eV: float | None
    traditional_rmse_on_accepted_eV: float | None
    accepted_interval_coverage: float | None
    uncertainty_half_width_eV: float
    rejection_threshold: float
    risk_coverage: tuple[RiskCoveragePoint, ...]
    predictions: tuple[DiagnosticPrediction, ...]


@dataclass(frozen=True)
class PhysicsDiagnosticReport:
    candidate: Candidate
    passed_all_gates: bool
    readiness: V08BenchmarkReadinessReport
    failed_admission_gates: tuple[str, ...]
    slices: tuple[DiagnosticSliceReport, ...]


@dataclass(frozen=True)
class _Ridge:
    offset: FloatArray
    scale: FloatArray
    coefficients: FloatArray
    temperature_mean_eV: float
    training_features: FloatArray

    def predict(self, x: FloatArray) -> FloatArray:
        return (x - self.offset) / self.scale @ self.coefficients + self.temperature_mean_eV

    def distances(self, x: FloatArray) -> FloatArray:
        standardized = (x - self.offset) / self.scale
        return np.sqrt(np.min(np.mean(
            (standardized[:, None, :] - self.training_features[None, :, :])**2, axis=2,
        ), axis=1))


def _features(rows: tuple[DiagnosticCounts, ...], conditioned: bool) -> FloatArray:
    x = np.log1p(np.stack([row.counts for row in rows]))
    if not conditioned:
        return x
    return np.column_stack((x, np.asarray([row.instrument_features for row in rows])))


def _ridge(features: FloatArray, targets: FloatArray) -> _Ridge:
    center = features.mean(axis=0)
    scale = features.std(axis=0)
    scale[scale == 0.0] = 1.0
    x = (features - center) / scale
    mean = float(np.mean(targets))
    # Fixed, prespecified ridge penalty. Calibration cases are reserved for intervals and rejection.
    weights = x.T @ np.linalg.solve(x @ x.T + 0.1 * np.eye(x.shape[0]), targets - mean)
    return _Ridge(center, scale, weights, mean, x)


def _bounds(rows: tuple[DiagnosticCounts, ...], models: dict[str, CountManifold]) -> FloatArray:
    return np.asarray([[models[row.instrument_id].temperature_eV[0],
                        models[row.instrument_id].temperature_eV[-1]] for row in rows])


def _predictions(
    name: Candidate, model: _Ridge, rows: tuple[DiagnosticCounts, ...],
    manifolds: dict[str, CountManifold], *, prior_std: float,
) -> tuple[FloatArray, FloatArray]:
    features = _features(rows, name != "instrument_blind")
    bounds = _bounds(rows, manifolds)
    predicted = np.clip(model.predict(features), bounds[:, 0], bounds[:, 1])
    if name != "physics_constrained":
        return predicted, model.distances(features)
    prior = np.asarray([
        manifolds[row.instrument_id].fit(row, prior_eV=float(pred), prior_std_eV=prior_std)[0]
        for row, pred in zip(rows, predicted, strict=True)
    ])
    residual = np.asarray([manifolds[row.instrument_id].fit(row)[1] for row in rows])
    return prior, residual


def _risk_curve(errors: FloatArray, score: FloatArray) -> tuple[RiskCoveragePoint, ...]:
    ranked = errors[np.argsort(score, kind="stable")]**2
    last = len(ranked)
    steps = sorted({max(1, int(np.ceil(last * fraction))) for fraction in (0.25, 0.5, 0.75, 1.0)})
    return tuple(RiskCoveragePoint(n / last, float(np.sqrt(np.mean(ranked[:n])))) for n in steps)


def evaluate_physics_diagnostics(
    provenance: V08TrainingProvenance, train: tuple[DiagnosticCounts, ...],
    calibration: tuple[DiagnosticCounts, ...],
    slices: dict[V08SliceKind, tuple[DiagnosticCounts, ...]],
    manifolds: dict[str, CountManifold], *, max_rmse_ratio: float,
) -> tuple[PhysicsDiagnosticReport, ...]:
    """Compare learned predictors to the count-space physics inverse with leakage gates."""
    if not np.isfinite(max_rmse_ratio) or max_rmse_ratio <= 0.0:
        raise ValueError("max_rmse_ratio must be finite and positive")
    if len(train) < 4 or len(calibration) < 4 or set(slices) != set(REQUIRED_V08_SLICES):
        raise ValueError("training, calibration and all four evaluation slices are required")
    if any(len(rows) < 2 for rows in slices.values()):
        raise ValueError("each diagnostic evaluation slice needs at least two observations")
    cohorts = (train, calibration, *slices.values())
    groups = [{item.physical_group for item in rows} for rows in cohorts]
    if len(set.union(*groups)) != sum(map(len, groups)):
        raise ValueError("a physical group is shared between benchmark cohorts")
    train_instruments = {row.instrument_id for row in train}
    shift_instruments = {row.instrument_id for row in slices["instrument_shift"]}
    if train_instruments & shift_instruments:
        raise ValueError("instrument shift must hold out every evaluation instrument from training")
    if any(row.instrument_id in shift_instruments for row in calibration):
        raise ValueError("instrument shift leaked into uncertainty calibration")
    lower = min(row.temperature_eV for row in train)
    upper = max(row.temperature_eV for row in train)
    if any(lower <= row.temperature_eV <= upper for row in slices["ood_extrapolation"]):
        raise ValueError("OOD temperatures must be outside the development envelope")
    if any(not lower <= row.temperature_eV <= upper for row in slices["in_domain_holdout"]):
        raise ValueError("in-domain temperatures must lie inside the development envelope")
    rows_all = tuple(row for cohort in cohorts for row in cohort)
    width = train[0].counts.size
    for row in rows_all:
        if (
            row.counts.shape != (width,) or not np.all(np.isfinite(row.counts))
            or np.any(row.counts < 0) or not np.isfinite(row.temperature_eV)
            or not np.isfinite(row.read_noise_variance) or row.read_noise_variance < 0
            or not np.all(np.isfinite(row.instrument_features))
            or row.instrument_id not in manifolds
        ):
            raise ValueError("benchmark counts, temperature and read variance must be valid")
    for template in manifolds.values():
        temperature, counts = template.temperature_eV, template.expected_counts
        if (
            temperature.ndim != 1 or temperature.size < 2
            or counts.shape != (temperature.size, width)
            or np.any(np.diff(temperature) <= 0) or not np.all(np.isfinite(temperature))
            or np.any(counts < 0) or not np.all(np.isfinite(counts))
        ):
            raise ValueError("invalid forward inversion manifold")

    truth_train = np.asarray([row.temperature_eV for row in train])
    truth_cal = np.asarray([row.temperature_eV for row in calibration])
    traditional = {kind: np.asarray([manifolds[row.instrument_id].fit(row)[0] for row in rows])
                   for kind, rows in slices.items()}
    conditioned = _ridge(_features(train, True), truth_train)
    cal_ridge = conditioned.predict(_features(calibration, True))
    prior_std = max(float(np.sqrt(np.mean((cal_ridge - truth_cal)**2))), 1e-6)
    reports = []
    candidates: dict[Candidate, _Ridge] = {
        "instrument_blind": _ridge(_features(train, False), truth_train),
        "instrument_conditioned": conditioned,
        "physics_constrained": conditioned,
    }
    for name, model in candidates.items():
        cal_prediction, cal_score = _predictions(
            name, model, calibration, manifolds, prior_std=prior_std,
        )
        half_width = max(float(np.quantile(np.abs(cal_prediction - truth_cal), 0.90)), 1e-6)
        threshold = float(np.quantile(cal_score, 0.95))
        predictions = []
        details = []
        failures = []
        for kind in REQUIRED_V08_SLICES:
            rows = slices[kind]
            truth = np.asarray([row.temperature_eV for row in rows])
            predicted, scores = _predictions(name, model, rows, manifolds, prior_std=prior_std)
            baseline = traditional[kind]
            accepted = scores <= threshold
            errors = predicted - truth
            base_errors = baseline - truth
            risk = float(np.sqrt(np.mean(errors[accepted]**2))) if np.any(accepted) else None
            base_risk = (float(np.sqrt(np.mean(base_errors[accepted]**2)))
                         if np.any(accepted) else None)
            coverage = (float(np.mean(np.abs(errors[accepted]) <= half_width))
                        if np.any(accepted) else None)
            if kind != "model_mismatch":
                bound = max_rmse_ratio * float(np.linalg.norm(base_errors))
                if float(np.linalg.norm(errors)) > bound:
                    failures.append(f"{kind}:all_sample_rmse_exceeds_physics_reference")
                if risk is None or base_risk is None:
                    failures.append(f"{kind}:all_diagnoses_rejected")
                elif risk > max_rmse_ratio * base_risk:
                    failures.append(f"{kind}:accepted_risk_exceeds_physics_reference")
                if coverage is not None and coverage < 0.85:
                    failures.append(f"{kind}:accepted_interval_undercoverage")
            predictions.append(V08SlicePredictionRecord(
                slice_kind=kind, parameter_name="electron_temperature_eV", truth=tuple(truth),
                traditional_estimate=tuple(baseline), candidate_estimate=tuple(predicted),
                candidate_std=(half_width / 2,) * len(rows),
                candidate_rejected=tuple(map(bool, ~accepted)),
            ))
            details.append(DiagnosticSliceReport(
                kind, int(np.sum(accepted)), risk, base_risk, coverage, half_width,
                threshold, _risk_curve(errors, scores),
                tuple(DiagnosticPrediction(
                    row.physical_group, row.instrument_id, row.temperature_eV,
                    float(ref), float(est), float(score), not bool(good),
                ) for row, ref, est, score, good in zip(
                    rows, baseline, predicted, scores, accepted, strict=True,
                )),
            ))
        readiness = evaluate_v08_ml_benchmark(provenance, tuple(predictions))
        reports.append(PhysicsDiagnosticReport(
            name, readiness.passed_all_gates and not failures, readiness,
            tuple(failures), tuple(details),
        ))
    return tuple(reports)
