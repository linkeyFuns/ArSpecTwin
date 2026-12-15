"""Analytic inverse and admission-boundary checks for the full-physics benchmark."""

import numpy as np
import pytest

from arspectwin.datasets.physics_diagnostic_benchmark import (
    CountManifold,
    DiagnosticCounts,
    evaluate_physics_diagnostics,
)
from arspectwin.datasets.v08_ml_benchmark import V08TrainingProvenance


def _counts(group: str, temp: float, *, shifted: bool = False) -> DiagnosticCounts:
    rate = np.asarray([20.0 + 10.0 * temp, 100.0 - 3.0 * temp])
    return DiagnosticCounts(
        group, temp, rate * (0.5 if shifted else 1.0), "shifted" if shifted else "known",
        (0.5 if shifted else 1.0,), 0.0,
    )


def test_count_manifold_inverse_and_prior() -> None:
    temps = np.asarray([1.0, 2.0, 4.0])
    manifold = CountManifold(temps, np.stack([_counts("test", temp).counts for temp in temps]))
    target = _counts("sample", 2.6)
    estimate, residual = manifold.fit(target)
    assert estimate == pytest.approx(2.6)
    assert residual < 1e-12
    regularized, _ = manifold.fit(target, prior_eV=1.5, prior_std_eV=0.2)
    assert 1.5 < regularized < estimate


def test_physics_benchmark_detects_admission_failures_and_instrument_leakage() -> None:
    train = tuple(_counts(f"train{i}", temp) for i, temp in enumerate((1.5, 2, 3, 3.5, 4)))
    calibration = tuple(_counts(f"cal{i}", temp) for i, temp in enumerate((1.6, 2.2, 3.1, 3.8)))
    slices = {
        "in_domain_holdout": (_counts("test-a", 1.75), _counts("test-b", 3.2)),
        "ood_extrapolation": (_counts("ood-a", 1.1), _counts("ood-b", 4.8)),
        "instrument_shift": (_counts("inst-a", 2.45, shifted=True),
                             _counts("inst-b", 3.24, shifted=True)),
        "model_mismatch": (_counts("stress-a", 2.37), _counts("stress-b", 2.58)),
    }
    temps = np.asarray([1.0, 2.0, 4.0, 5.0])
    manifolds = {name: CountManifold(temps, np.stack([
        _counts("reference", temp, shifted=name == "shifted").counts for temp in temps
    ])) for name in ("known", "shifted")}
    provenance = V08TrainingProvenance(
        dataset_id="analytic-test", manifest_sha256="sha256:" + "a" * 64,
        leakage_audit_passed=True, missing_physics=("analytic_test_only",),
    )
    reports = evaluate_physics_diagnostics(provenance, train, calibration, slices, manifolds,
                                          max_rmse_ratio=1.0)
    assert len(reports) == 3
    assert all(not report.passed_all_gates for report in reports)
    for report in reports:
        kinds = {item.kind: item for item in report.slices}
        assert kinds["instrument_shift"].risk_coverage[-1].accepted_fraction == 1.0
        assert len(kinds["instrument_shift"].predictions) == 2
    leaked = {**slices, "instrument_shift": (_counts("inst-a", 2.45), _counts("inst-b", 3.24))}
    with pytest.raises(ValueError, match="hold out every evaluation instrument"):
        evaluate_physics_diagnostics(provenance, train, calibration, leaked, manifolds,
                                     max_rmse_ratio=1.0)
