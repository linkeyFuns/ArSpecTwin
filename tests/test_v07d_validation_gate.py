"""V07-D02 tests: fail-closed experimental validation claim gate."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest

from arspectwin.experiment.intake import (
    HumanReviewChecks,
    HumanReviewRecord,
    HumanReviewStatus,
)
from arspectwin.infer.unified_problem import (
    BoundInferenceProblem,
    DiagnosticObservation,
    ForwardModelIdentity,
    InferenceProblem,
    ParameterSpec,
    ScientificValidationClaim,
    solve_inference_problem,
)
from arspectwin.infer.validation_gate import (
    ExperimentalApprovalBinding,
    ExperimentalApprovalRecord,
    ExperimentalValidationGateError,
    write_experimental_approval_record,
)
from arspectwin.schemas import DatasetRole, WavelengthMedium


def _approved_human_review() -> HumanReviewRecord:
    return HumanReviewRecord(
        status=HumanReviewStatus.APPROVED,
        reviewer="Dr. Principal Investigator",
        reviewed_at=datetime(2026, 12, 13, 12, 0, tzinfo=UTC),
        checks=HumanReviewChecks(
            line_selection_reviewed=True,
            calibration_provenance_reviewed=True,
            experimental_conditions_reviewed=True,
            data_rights_reviewed=True,
        ),
        notes=("Independent holdout verified.",),
    )


def _model_identity(
    *,
    review_status: str = "approved",
    code_version: str | None = "041e35f646b395c0331959ebf97041bd7e8b639e",
    source_hashes: dict[str, str] | None = None,
) -> ForwardModelIdentity:
    return ForwardModelIdentity(
        model_id="ar-m2-thin-v1",
        model_family="custom",
        population_model="m2_maxwellian_cr",
        transfer_mode="optically_thin",
        source_hashes=source_hashes or {"atomic": "sha256:" + "a" * 64},
        review_status=review_status,  # type: ignore[arg-type]
        code_version=code_version,
    )


def _make_observation(
    *,
    wl_min_nm: float = 750.0,
    wl_max_nm: float = 755.0,
    medium: WavelengthMedium = WavelengthMedium.VACUUM,
    data_origin: str = "experimental_approved",
    evidence_level: str = "E5",
    approval_record_id: str | None = "EXP-AR-APPROVAL-2026-001",
    counts_scale: float = 100.0,
    sr430_live_time_s: float | None = None,
) -> DiagnosticObservation:
    n = 12
    edges = np.linspace(wl_min_nm * 1e-9, wl_max_nm * 1e-9, n + 1)
    centers = 0.5 * (edges[:-1] + edges[1:])
    grid = np.linspace(0.0, 1.0, n)
    values = counts_scale * np.exp(-0.8 * grid) + 5.0
    if sr430_live_time_s is not None:
        return DiagnosticObservation(
            observation_id="obs-sr430-holdout-01",
            observation_kind="sr430_scan_bins",
            wavelength_medium=medium,
            coordinate_m=centers,
            values=values,
            raw_counts=values,
            valid_mask=np.ones(n, dtype=np.bool_),
            variance=np.maximum(values, 1.0),
            time_bin_edges_s=np.array([0.0, sr430_live_time_s]),
            acquired_windows=(1,) * n,
            live_time_s=np.full(n, sr430_live_time_s),
            data_semantics="raw_counts",
            data_origin=data_origin,  # type: ignore[arg-type]
            evidence_level=evidence_level,  # type: ignore[arg-type]
            instrument_config_sha256="sha256:" + "b" * 64,
            source_provenance={"exp_intake": "sha256:" + "c" * 64},
            approval_record_id=approval_record_id,
        )
    return DiagnosticObservation(
        observation_id="obs-array-holdout-01",
        observation_kind="array_pixels",
        wavelength_medium=medium,
        coordinate_m=centers,
        coordinate_edges_m=edges,
        values=values,
        raw_counts=values,
        valid_mask=np.ones(n, dtype=np.bool_),
        variance=np.maximum(values, 1.0),
        data_semantics="raw_counts",
        data_origin=data_origin,  # type: ignore[arg-type]
        evidence_level=evidence_level,  # type: ignore[arg-type]
        instrument_config_sha256="sha256:" + "b" * 64,
        source_provenance={"exp_intake": "sha256:" + "c" * 64},
        approval_record_id=approval_record_id,
    )


def _make_problem(
    model: ForwardModelIdentity,
    *,
    evidence_level: str = "E5",
) -> InferenceProblem:
    return InferenceProblem(
        problem_id="v07d-gate-test",
        forward_model=model,
        parameters=(
            ParameterSpec(
                name="amp", unit="counts", role="free", value=80.0, lower=5.0, upper=1e6,
                transform="log",
            ),
            ParameterSpec(
                name="rate", unit="1", role="free", value=0.6, lower=0.05, upper=5.0,
                transform="identity",
            ),
            ParameterSpec(name="bg", unit="counts", role="fixed", value=5.0),
        ),
        likelihood="gaussian_wls",
        optimizer="trf_wls_multistart",
        evidence_level=evidence_level,  # type: ignore[arg-type]
    )


def _predictor(n: int):
    grid = np.linspace(0.0, 1.0, n)

    def _fn(phys: dict[str, float]) -> np.ndarray:
        return phys["amp"] * np.exp(-phys["rate"] * grid) + phys["bg"]

    return _fn


def _write_record(
    tmp_path: Path,
    obs: DiagnosticObservation,
    model: ForwardModelIdentity,
    *,
    name: str = "approval.json",
    evidence_level: str = "E5",
    dataset_role: DatasetRole = DatasetRole.VALIDATION,
    independent_holdout: bool = True,
    approval_record_id: str = "EXP-AR-APPROVAL-2026-001",
    model_code_version: str = "041e35f646b395c0331959ebf97041bd7e8b639e",
    cal_min_nm: float = 740.0,
    cal_max_nm: float = 770.0,
    cal_medium: WavelengthMedium = WavelengthMedium.VACUUM,
    cal_max_linear_rate: float | None = None,
    protocol_frozen: bool = True,
    human_review: HumanReviewRecord | None = None,
) -> tuple[Path, str]:
    record = ExperimentalApprovalRecord(
        approval_record_id=approval_record_id,
        intake_id="EXP-AR-INTAKE-2026-001",
        intake_report_content_sha256="sha256:" + "d" * 64,
        experiment_protocol_id="EXP-AR-G2-PROTO-v1",
        evaluation_protocol_sha256="sha256:" + "e" * 64,
        evaluation_protocol_frozen_before_eval=protocol_frozen,
        human_review=human_review or _approved_human_review(),
        model_id=model.model_id,
        model_code_version=model_code_version,
        model_source_hashes=dict(model.source_hashes),
        calibration_id="CAL-ANDOR-811-2026",
        calibration_config_sha256=obs.instrument_config_sha256,
        calibration_wavelength_medium=cal_medium,
        calibration_wavelength_min_m=cal_min_nm * 1e-9,
        calibration_wavelength_max_m=cal_max_nm * 1e-9,
        calibration_max_linear_rate_counts_s=cal_max_linear_rate,
        observation_id=obs.observation_id,
        observation_digest=obs.digest(),
        dataset_role=dataset_role,
        independent_holdout_observation=independent_holdout,
        evidence_level=evidence_level,  # type: ignore[arg-type]
    )
    return write_experimental_approval_record(record, tmp_path / name)


def test_bare_string_approval_cannot_claim_experimental_validation() -> None:
    model = _model_identity()
    obs = _make_observation()
    prob = _make_problem(model)
    bound = BoundInferenceProblem(prob, obs, _predictor(obs.coordinate_m.size))
    res = solve_inference_problem(bound)
    assert res.status == "converged"
    assert res.validation_claim.experimental_validation is False
    assert res.validation_claim.claim_scope == "experimental_unapproved_diagnostic"
    assert res.validation_claim.verified_approval_sha256 is None

    with pytest.raises(ExperimentalValidationGateError) as exc_info:
        BoundInferenceProblem(
            prob, obs, _predictor(obs.coordinate_m.size), strict_validation_gate=True
        )
    assert exc_info.value.reason_code == "missing_approval_binding"


def test_verified_e5_binding_succeeds_and_e4_never_promotes_to_e5(tmp_path: Path) -> None:
    model = _model_identity()
    code_ver = model.code_version
    assert code_ver is not None

    # 1. Valid E5 independent holdout binding succeeds.
    obs_e5 = _make_observation(evidence_level="E5")
    prob_e5 = _make_problem(model, evidence_level="E5")
    rec_path, rec_sha = _write_record(tmp_path, obs_e5, model, name="e5_valid.json")
    binding_e5 = ExperimentalApprovalBinding(
        record_path=rec_path,
        expected_file_sha256=rec_sha,
        expected_code_version=code_ver,
        allowed_root=tmp_path,
    )
    bound_e5 = BoundInferenceProblem(
        prob_e5,
        obs_e5,
        _predictor(obs_e5.coordinate_m.size),
        approval_binding=binding_e5,
        strict_validation_gate=True,
    )
    res_e5 = solve_inference_problem(bound_e5)
    assert res_e5.status == "converged"
    assert res_e5.validation_claim.claim_scope == "experimental_validated"
    assert res_e5.validation_claim.experimental_validation is True
    assert res_e5.validation_claim.calibration_validated is True
    assert res_e5.validation_claim.verified_approval_sha256 == rec_sha

    # 2. Valid E4 calibration binding CANNOT auto-promote to E5 experimental validation!
    obs_e4 = _make_observation(evidence_level="E4")
    prob_e4 = _make_problem(model, evidence_level="E4")
    rec_e4_path, rec_e4_sha = _write_record(
        tmp_path,
        obs_e4,
        model,
        name="e4_cal.json",
        evidence_level="E4",
        dataset_role=DatasetRole.DEVELOPMENT,
        independent_holdout=False,
    )
    binding_e4 = ExperimentalApprovalBinding(
        record_path=rec_e4_path,
        expected_file_sha256=rec_e4_sha,
        expected_code_version=code_ver,
        allowed_root=tmp_path,
    )
    res_e4 = solve_inference_problem(
        BoundInferenceProblem(
            prob_e4,
            obs_e4,
            _predictor(obs_e4.coordinate_m.size),
            approval_binding=binding_e4,
            strict_validation_gate=True,
        )
    )
    assert res_e4.validation_claim.claim_scope == "device_calibration_validated"
    assert res_e4.validation_claim.calibration_validated is True
    assert res_e4.validation_claim.experimental_validation is False
    assert res_e4.validation_claim.evidence_level == "E4"

    # 3. Direct schema guard: E4 cannot construct experimental_validated claim; E5 rejects dev role.
    with pytest.raises(ValueError, match="E4 calibration cannot auto-promote"):
        ScientificValidationClaim(
            claim_scope="experimental_validated",
            experimental_validation=True,
            calibration_validated=True,
            evidence_level="E4",
            verified_approval_sha256="sha256:" + "1" * 64,
        )
    with pytest.raises(ValueError, match="independent_holdout_observation=True"):
        _write_record(
            tmp_path,
            obs_e5,
            model,
            name="e5_dev_rejected.json",
            evidence_level="E5",
            dataset_role=DatasetRole.DEVELOPMENT,
            independent_holdout=False,
        )


def test_forged_id_version_mismatch_domain_and_synthetic_rejected(tmp_path: Path) -> None:
    model = _model_identity()
    code_ver = model.code_version
    assert code_ver is not None
    obs = _make_observation(evidence_level="E5")
    prob = _make_problem(model, evidence_level="E5")
    rec_path, rec_sha = _write_record(tmp_path, obs, model, name="base_e5.json")

    # 1. Forged approval_record_id mismatch.
    obs_forged = _make_observation(approval_record_id="FORGED-ID-999")
    with pytest.raises(ExperimentalValidationGateError) as exc:
        BoundInferenceProblem(
            prob,
            obs_forged,
            _predictor(obs_forged.coordinate_m.size),
            approval_binding=ExperimentalApprovalBinding(
                record_path=rec_path,
                expected_file_sha256=rec_sha,
                expected_code_version=code_ver,
                allowed_root=tmp_path,
            ),
        )
    assert exc.value.reason_code == "approval_record_id_mismatch"

    # 2. Missing approval file.
    with pytest.raises(ExperimentalValidationGateError) as exc:
        BoundInferenceProblem(
            prob,
            obs,
            _predictor(obs.coordinate_m.size),
            approval_binding=ExperimentalApprovalBinding(
                record_path=tmp_path / "does_not_exist.json",
                expected_file_sha256=rec_sha,
                expected_code_version=code_ver,
            ),
        )
    assert exc.value.reason_code == "approval_record_missing"

    # 3. Code version mismatch.
    with pytest.raises(ExperimentalValidationGateError) as exc:
        BoundInferenceProblem(
            prob,
            obs,
            _predictor(obs.coordinate_m.size),
            approval_binding=ExperimentalApprovalBinding(
                record_path=rec_path,
                expected_file_sha256=rec_sha,
                expected_code_version="deadbeef00000000000000000000000000000000",
            ),
        )
    assert exc.value.reason_code == "model_code_version_mismatch"

    # 4. Out of calibration wavelength domain.
    obs_oob = _make_observation(wl_min_nm=800.0, wl_max_nm=815.0)
    oob_path, oob_sha = _write_record(
        tmp_path, obs_oob, model, name="oob_wl.json", cal_min_nm=740.0, cal_max_nm=770.0
    )
    with pytest.raises(ExperimentalValidationGateError) as exc:
        BoundInferenceProblem(
            prob,
            obs_oob,
            _predictor(obs_oob.coordinate_m.size),
            approval_binding=ExperimentalApprovalBinding(
                record_path=oob_path,
                expected_file_sha256=oob_sha,
                expected_code_version=code_ver,
            ),
        )
    assert exc.value.reason_code == "outside_calibration_wavelength_domain"

    # 5. Exceeding calibrated SR430 linear count-rate ceiling.
    obs_rate = _make_observation(counts_scale=5e5, sr430_live_time_s=1e-2)
    rate_path, rate_sha = _write_record(
        tmp_path,
        obs_rate,
        model,
        name="rate_exceeded.json",
        cal_max_linear_rate=1e7,  # observed peak ~5e7 counts/s > 1e7!
    )
    with pytest.raises(ExperimentalValidationGateError) as exc:
        BoundInferenceProblem(
            prob,
            obs_rate,
            _predictor(obs_rate.coordinate_m.size),
            approval_binding=ExperimentalApprovalBinding(
                record_path=rate_path,
                expected_file_sha256=rate_sha,
                expected_code_version=code_ver,
            ),
        )
    assert exc.value.reason_code == "outside_calibration_linear_rate_domain"

    # 6. Synthetic data trying to bind an experimental approval record.
    obs_syn = _make_observation(
        data_origin="synthetic_simulation", evidence_level="E3", approval_record_id=None
    )
    prob_syn = _make_problem(model, evidence_level="E3")
    with pytest.raises(ExperimentalValidationGateError) as exc:
        BoundInferenceProblem(
            prob_syn,
            obs_syn,
            _predictor(obs_syn.coordinate_m.size),
            approval_binding=ExperimentalApprovalBinding(
                record_path=rec_path,
                expected_file_sha256=rec_sha,
                expected_code_version=code_ver,
            ),
        )
    assert exc.value.reason_code == "synthetic_data_cannot_be_experimentally_validated"

    # 7. Tampered content on disk detected even if expected_file_sha256 were updated.
    tampered = tmp_path / "tampered.json"
    tampered.write_text(
        rec_path.read_text(encoding="utf-8").replace("Dr. Principal Investigator", "Tampered"),
        encoding="utf-8",
    )
    import hashlib

    tampered_sha = "sha256:" + hashlib.sha256(tampered.read_bytes()).hexdigest()
    with pytest.raises(ExperimentalValidationGateError) as exc:
        BoundInferenceProblem(
            prob,
            obs,
            _predictor(obs.coordinate_m.size),
            approval_binding=ExperimentalApprovalBinding(
                record_path=tampered,
                expected_file_sha256=tampered_sha,
                expected_code_version=code_ver,
            ),
        )
    assert exc.value.reason_code == "approval_record_content_hash_mismatch"

    # 8. Record declaring calibration_max_linear_rate_counts_s MUST fail closed when observation
    #    lacks raw_counts / live_time_s (e.g. array_pixels observation)!
    array_rate_path, array_rate_sha = _write_record(
        tmp_path,
        obs,
        model,
        name="array_missing_rate.json",
        cal_max_linear_rate=1e7,
    )
    with pytest.raises(ExperimentalValidationGateError) as exc:
        BoundInferenceProblem(
            prob,
            obs,
            _predictor(obs.coordinate_m.size),
            approval_binding=ExperimentalApprovalBinding(
                record_path=array_rate_path,
                expected_file_sha256=array_rate_sha,
                expected_code_version=code_ver,
            ),
        )
    assert exc.value.reason_code == "calibration_linear_rate_unverifiable"

    # 9. ScientificValidationClaim rejects calibration_validated=True on synthetic scope.
    with pytest.raises(ValueError, match="calibration_validated=True"):
        ScientificValidationClaim(
            claim_scope="synthetic_recovery_only",
            experimental_validation=False,
            calibration_validated=True,
            evidence_level="E3",
        )
    with pytest.raises(ValueError, match="verified on-disk approval SHA-256"):
        ScientificValidationClaim(
            claim_scope="experimental_validated",
            experimental_validation=True,
            calibration_validated=True,
            evidence_level="E5",
            verified_approval_sha256="sha256:not-a-64-hex-digest",
        )
