"""V0.8 ML benchmark readiness contract tests (zero unconstrained training)."""

from __future__ import annotations

from arspectwin.datasets.v08_ml_benchmark import (
    V08SlicePredictionRecord,
    V08TrainingProvenance,
    evaluate_v08_ml_benchmark,
)


def test_v08_ml_benchmark_enforces_leakage_slices_coverage_and_mismatch_rejection() -> None:
    prov_ok = V08TrainingProvenance(
        dataset_id="ar-synthetic-sweep-v08-prep",
        manifest_sha256="sha256:" + "a" * 64,
        leakage_audit_passed=True,
        missing_physics=("wall_diffusion", "ar_ii_coupled_kinetics"),
    )
    slices_ok = (
        V08SlicePredictionRecord(
            slice_kind="in_domain_holdout",
            parameter_name="te_eV",
            truth=(1.5, 2.0, 2.5, 3.0),
            traditional_estimate=(1.51, 1.99, 2.52, 2.98),
            candidate_estimate=(1.52, 2.03, 2.48, 3.04),
            candidate_std=(0.05, 0.05, 0.05, 0.05),
            candidate_rejected=(False, False, False, False),
        ),
        V08SlicePredictionRecord(
            slice_kind="ood_extrapolation",
            parameter_name="te_eV",
            truth=(4.5, 5.0),
            traditional_estimate=(4.52, 4.98),
            candidate_estimate=(4.40, 4.85),
            candidate_std=(0.15, 0.15),
            candidate_rejected=(True, True),
        ),
        V08SlicePredictionRecord(
            slice_kind="instrument_shift",
            parameter_name="te_eV",
            truth=(2.0, 3.0),
            traditional_estimate=(2.02, 2.97),
            candidate_estimate=(2.05, 3.08),
            candidate_std=(0.10, 0.10),
            candidate_rejected=(False, False),
        ),
        V08SlicePredictionRecord(
            slice_kind="model_mismatch",
            parameter_name="te_eV",
            truth=(2.0, 2.5, 3.0, 3.5),
            traditional_estimate=(2.4, 3.1, 3.6, 4.2),
            candidate_estimate=(2.3, 3.0, 3.5, 4.0),
            candidate_std=(0.1, 0.1, 0.1, 0.1),
            candidate_rejected=(True, True, True, True),
        ),
    )
    rep_ok = evaluate_v08_ml_benchmark(prov_ok, slices_ok)
    assert rep_ok.passed_all_gates is True
    assert rep_ok.simulation_assumption_only is True
    assert rep_ok.experimental_validation is False
    assert rep_ok.missing_slices == ()

    # Missing OOD/mismatch slices OR failed leakage audit OR unrejected mismatch MUST fail!
    prov_bad = prov_ok.model_copy(update={"leakage_audit_passed": False})
    rep_bad = evaluate_v08_ml_benchmark(prov_bad, slices_ok[:1])
    assert rep_bad.passed_all_gates is False
    assert "training_data_leakage_audit_failed" in rep_bad.failed_gates
    assert "ood_extrapolation" in rep_bad.missing_slices

    # Unrejected model mismatch fails gate even if in-domain accuracy is high.
    slices_no_rej = (
        *slices_ok[:3],
        slices_ok[3].model_copy(update={"candidate_rejected": (False, False, False, False)}),
    )
    rep_no_rej = evaluate_v08_ml_benchmark(prov_ok, slices_no_rej)
    assert rep_no_rej.passed_all_gates is False
    assert any("model_mismatch_insufficient_rejection" in g for g in rep_no_rej.failed_gates)
