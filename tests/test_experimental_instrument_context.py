from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from dataclasses import dataclass, replace
from datetime import date, datetime
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pytest
import yaml
from typer.testing import CliRunner

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.cli import app
from arspectwin.experiment import ExperimentalObservation, PreparedExperimentalObservation
from arspectwin.experiment.preprocess import (
    ExperimentalPreprocessingAssembly,
    PreprocessedObservationRecord,
)
from arspectwin.infer import (
    ExperimentalForwardTrialRecorder,
    ExperimentalWeightedObjectiveAdapter,
    ObjectiveTrialBlockedError,
    build_experimental_likelihood_context,
    build_experimental_m1_forward_context,
    build_experimental_m2_forward_context,
    compare_calibrated_detector_prediction,
    load_full_calibration_covariance_snapshot,
    make_experimental_m1_log_evaluator,
    make_experimental_m2_log_evaluator,
    run_experimental_forward_trials,
    run_experimental_m1_rehearsal,
    validate_experimental_forward_trial_artifact,
    write_experimental_forward_trial_artifact,
)
from arspectwin.instrument import (
    CalibratedInstrumentCompileConfig,
    DetectorElectronicsSnapshot,
    LoadedDetectorElectronicsSnapshot,
    compile_calibrated_instrument_context,
    load_calibrated_instrument_compile_config,
    load_detector_electronics_snapshot,
    predict_calibrated_detector_counts,
    simulate_general_spectrometer,
)
from arspectwin.kinetics import (
    CRProcessControl,
    CRStateRecord,
    EffectiveRelaxationRecord,
    EffectiveRelaxationSnapshot,
    ElectronImpactProcessRecord,
    LoadedEffectiveRelaxationSnapshot,
    RateCoefficientSnapshot,
    ReducedCRTopology,
    load_reduced_cr_topology,
)
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from tests.test_experimental_likelihood import _static_covariance_snapshot


@pytest.mark.parametrize(
    ("package", "entry", "independent_package"),
    [
        ("experiment", "build_calibration_acquisition_request", "instrument"),
        ("instrument", "compile_calibrated_instrument_context", "experiment"),
    ],
)
def test_calibration_entry_points_load_without_the_other_package(
    package: str, entry: str, independent_package: str
) -> None:
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys
from importlib import import_module

package, entry, independent_package = sys.argv[1:]
module = import_module(f"arspectwin.{package}")
assert callable(getattr(module, entry))
other = f"arspectwin.{independent_package}"
assert not any(name == other or name.startswith(other + ".") for name in sys.modules)
""",
            package,
            entry,
            independent_package,
        ],
        check=True,
    )


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _observation(*, approved: bool = True) -> ExperimentalObservation:
    return ExperimentalObservation(
        intake_id="synthetic-intake-test-only",
        instrument_id="synthetic-instrument-test-only",
        measurement_id="synthetic-measurement-test-only",
        condition_id="synthetic-condition-test-only",
        replicate_id="synthetic-replicate-test-only",
        calibration_id="synthetic-calibration-test-only",
        wavelength_medium="air",
        exposure_s=0.2,
        manifest_file_sha256="sha256:" + "1" * 64,
        intake_report_file_sha256="sha256:" + "2" * 64,
        intake_report_content_sha256="sha256:" + "3" * 64,
        file_sha256_by_role=MappingProxyType(
            {
                "wavelength_calibration": "sha256:" + "4" * 64,
                "ilsf_calibration": "sha256:" + "5" * 64,
                "relative_response_calibration": "sha256:" + "6" * 64,
            }
        ),
        source_files=(),
        approved_for_scientific_use=approved,
        pixel_index=np.array([0, 1, 2], dtype=np.int64),
        counts=np.array([12.0, 8.0, 3.0]),
        dark_counts=np.array([1.0, 2.0, 1.0]),
        wavelength_m=np.array([650e-9, 660e-9, 670e-9]),
        wavelength_standard_uncertainty_m=np.array([1e-11, 1e-11, 2e-11]),
        ilsf_wavelength_m=np.array([645e-9, 675e-9]),
        ilsf_fwhm_m=np.array([0.5e-9, 0.6e-9]),
        ilsf_lorentz_fraction=np.array([0.1, 0.2]),
        response_wavelength_m=np.array([645e-9, 675e-9]),
        relative_response=np.array([0.8, 0.9]),
        relative_response_standard_uncertainty=np.array([0.02, 0.03]),
        saturated_mask=np.array([False, False, False]),
        bad_pixel_mask=np.array([False, True, False]),
        cosmic_ray_mask=np.array([False, False, False]),
        usable_mask=np.array([True, False, True]),
    )


def _prepared(*, dark_subtracted: bool = True, approved: bool = True):  # type: ignore[no-untyped-def]
    observation = _observation(approved=approved)
    corrected = observation.counts - observation.dark_counts
    return PreparedExperimentalObservation(
        preprocessing_id="synthetic-preprocessing-test-only",
        preprocessing_config_file_sha256="sha256:" + "7" * 64,
        input_observation=observation,
        dark_subtraction_applied=dark_subtracted,
        ablation_override={"dark_subtraction_enabled": False},
        negative_corrected_counts_policy="retain",
        corrected_counts=corrected if dark_subtracted else observation.counts.copy(),
        negative_corrected_counts_mask=np.zeros(3, dtype=np.bool_),
        usable_mask=observation.usable_mask.copy(),
        uncertainty_status="unavailable",
        variance_provider_id=None,
        variance_counts2=None,
    )


def _electronics(source_path: Path, *, approved: bool = True) -> LoadedDetectorElectronicsSnapshot:
    snapshot = DetectorElectronicsSnapshot(
        schema_version="1.0.0",
        snapshot_id="synthetic-electronics-test-only",
        review_status="approved" if approved else "pending",
        reviewer="synthetic test reviewer" if approved else None,
        reviewed_at=(
            datetime.fromisoformat("2026-09-15T12:00:00+08:00") if approved else None
        ),
        source_name="synthetic electronics source",
        source_version="test-only",
        access_date=date(2026, 9, 15),
        source_sha256=_sha256(source_path),
        license_status="reviewed",
        applicability_statement="synthetic unit test only",
        conversion_counts_m2_sr_per_joule=2.0e8,
        conversion_relative_standard_uncertainty=0.04,
        dark_rate_counts_s=3.0,
        read_noise_std_counts=2.0,
        full_well_counts=60000.0,
        adc_bits=16,
        nonlinearity_curvature=0.01,
    )
    return LoadedDetectorElectronicsSnapshot(
        snapshot=snapshot,
        path=Path("synthetic-electronics.yaml"),
        file_hash="sha256:" + "8" * 64,
    )


def _config(*, require_approval: bool = True) -> CalibratedInstrumentCompileConfig:
    return CalibratedInstrumentCompileConfig(
        schema_version="1.0.0",
        compilation_id="synthetic-instrument-compilation-test-only",
        review_status="synthetic_test_only",
        electronics_snapshot_sha256="8" * 64,
        pixel_edge_method="center_midpoint_linear_endpoint",
        require_scientific_approval=require_approval,
    )


def _compile(
    tmp_path: Path,
    *,
    prepared: PreparedExperimentalObservation | None = None,
    electronics_approved: bool = True,
    require_approval: bool = True,
):  # type: ignore[no-untyped-def]
    source_path = tmp_path / "electronics-source.txt"
    source_path.write_text("synthetic unit-test electronics evidence\n", encoding="utf-8")
    return compile_calibrated_instrument_context(
        prepared or _prepared(),
        config=_config(require_approval=require_approval),
        config_file_sha256="sha256:" + "9" * 64,
        electronics=_electronics(source_path, approved=electronics_approved),
        electronics_source_path=source_path,
    )


@dataclass(frozen=True)
class _SyntheticIntrinsicSpectrum:
    wavelength_m: np.ndarray
    spectral_density_W_m2_sr_m: np.ndarray
    wavelength_medium: WavelengthMedium


def _intrinsic_spectrum() -> _SyntheticIntrinsicSpectrum:
    wavelength = np.linspace(645e-9, 675e-9, 3001)
    sigma = 0.05e-9
    density = 2e-5 * np.exp(-0.5 * ((wavelength - 660e-9) / sigma) ** 2) / (
        sigma * np.sqrt(2.0 * np.pi)
    )
    return _SyntheticIntrinsicSpectrum(
        wavelength_m=wavelength,
        spectral_density_W_m2_sr_m=density,
        wavelength_medium=WavelengthMedium.AIR,
    )


def test_compiler_builds_pixel_edges_and_preserves_calibration_uncertainty(
    tmp_path: Path,
) -> None:
    context = _compile(tmp_path)

    np.testing.assert_allclose(context.model.pixel_edges_m, [645e-9, 655e-9, 665e-9, 675e-9])
    np.testing.assert_allclose(
        context.wavelength_standard_uncertainty_m,
        [1e-11, 1e-11, 2e-11],
    )
    np.testing.assert_allclose(
        context.relative_response_standard_uncertainty,
        [0.02, 0.03],
    )
    assert context.model.exposure_s == pytest.approx(0.2)
    assert context.model.bad_pixel_indices == (1,)
    assert context.input_intake_id == "synthetic-intake-test-only"
    assert context.input_instrument_id == "synthetic-instrument-test-only"
    assert context.input_measurement_id == "synthetic-measurement-test-only"
    assert context.input_calibration_id == "synthetic-calibration-test-only"
    assert context.preprocessing_id == "synthetic-preprocessing-test-only"
    assert context.approved_for_scientific_use is True
    assert context.uncertainty_propagation_status == "not_implemented"


def test_dark_current_switch_matches_preprocessing_and_has_ablation(tmp_path: Path) -> None:
    corrected_context = _compile(tmp_path, prepared=_prepared(dark_subtracted=True))
    assert corrected_context.dark_current_enabled is False
    assert corrected_context.model.dark_rate_counts_s == 0.0
    assert corrected_context.detector_dark_rate_counts_s == pytest.approx(3.0)
    assert corrected_context.ablation_override == {"dark_current_enabled": False}

    raw_context = _compile(tmp_path, prepared=_prepared(dark_subtracted=False))
    assert raw_context.dark_current_enabled is True
    assert raw_context.model.dark_rate_counts_s == pytest.approx(3.0)


def test_compiler_rejects_calibration_that_does_not_cover_pixel_edges(tmp_path: Path) -> None:
    prepared = _prepared()
    observation = replace(
        prepared.input_observation,
        ilsf_wavelength_m=np.array([650e-9, 670e-9]),
    )
    prepared = replace(prepared, input_observation=observation)

    with pytest.raises(ValueError, match="ILSF.*pixel edges"):
        _compile(tmp_path, prepared=prepared)


def test_compiler_rejects_unapproved_inputs_and_source_hash_drift(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="experimental observation is not approved"):
        _compile(tmp_path, prepared=_prepared(approved=False))

    with pytest.raises(ValueError, match="electronics snapshot is not approved"):
        _compile(tmp_path, electronics_approved=False)

    source_path = tmp_path / "electronics-source.txt"
    source_path.write_text("first synthetic content\n", encoding="utf-8")
    electronics = _electronics(source_path)
    source_path.write_text("changed synthetic content\n", encoding="utf-8")
    with pytest.raises(ValueError, match="electronics source hash"):
        compile_calibrated_instrument_context(
            _prepared(),
            config=_config(),
            config_file_sha256="sha256:" + "9" * 64,
            electronics=electronics,
            electronics_source_path=source_path,
        )


def test_explicit_development_compilation_remains_unapproved(tmp_path: Path) -> None:
    context = _compile(
        tmp_path,
        prepared=_prepared(approved=False),
        electronics_approved=False,
        require_approval=False,
    )

    assert context.approved_for_scientific_use is False


def test_snapshot_and_compile_config_loaders_retain_hashes(tmp_path: Path) -> None:
    source_path = tmp_path / "electronics-source.txt"
    source_path.write_text("synthetic unit-test electronics evidence\n", encoding="utf-8")
    electronics = _electronics(source_path).snapshot
    electronics_path = tmp_path / "electronics.yaml"
    electronics_path.write_text(
        yaml.safe_dump(electronics.model_dump(mode="json"), sort_keys=False),
        encoding="utf-8",
    )
    loaded_electronics = load_detector_electronics_snapshot(electronics_path)
    assert loaded_electronics.file_hash.startswith("sha256:")

    config_payload = _config().model_dump(mode="json")
    config_payload["electronics_snapshot_sha256"] = loaded_electronics.file_hash.removeprefix(
        "sha256:"
    )
    config_path = tmp_path / "compile.yaml"
    config_path.write_text(
        yaml.safe_dump(config_payload, sort_keys=False),
        encoding="utf-8",
    )
    loaded_config = load_calibrated_instrument_compile_config(config_path)
    assert loaded_config.file_hash.startswith("sha256:")

    result = CliRunner().invoke(
        app,
        ["instrument", "validate-electronics", str(electronics_path), str(source_path)],
    )
    assert result.exit_code == 0, result.output
    assert "valid detector electronics snapshot" in result.output
    assert "review: approved" in result.output


def test_calibrated_prediction_replays_matched_dark_subtraction_deterministically(
    tmp_path: Path,
) -> None:
    prepared = _prepared(dark_subtracted=True)
    context = _compile(tmp_path, prepared=prepared)
    intrinsic = _intrinsic_spectrum()

    prediction = predict_calibrated_detector_counts(
        intrinsic,
        context,
        prediction_id="synthetic-m1-prediction-test-only",
        source_model_kind="M1",
        model_input_identity={"atomic_snapshot": "sha256:" + "a" * 64},
    )

    acquisition_model = replace(
        context.model,
        dark_rate_counts_s=context.detector_dark_rate_counts_s,
    )
    sample = simulate_general_spectrometer(
        intrinsic.wavelength_m,
        intrinsic.spectral_density_W_m2_sr_m,
        acquisition_model,
        wavelength_medium=acquisition_model.wavelength_medium,
    )
    dark = simulate_general_spectrometer(
        intrinsic.wavelength_m,
        np.zeros_like(intrinsic.wavelength_m),
        acquisition_model,
        wavelength_medium=acquisition_model.wavelength_medium,
    )
    np.testing.assert_allclose(
        prediction.expected_observed_linear_counts,
        sample.expected_linear_counts - dark.expected_linear_counts,
    )
    np.testing.assert_allclose(
        prediction.predicted_observed_counts,
        sample.counts - dark.counts,
    )
    assert prediction.dark_subtraction_applied is True
    assert prediction.stochastic_detector_enabled is False
    assert prediction.source_model_kind == "M1"
    assert prediction.source_wavelength_grid_sha256.startswith("sha256:")
    assert prediction.preprocessing_id == prepared.preprocessing_id
    assert dict(prediction.calibration_file_sha256_by_role) == dict(
        context.calibration_file_sha256_by_role
    )

    likelihood = build_experimental_likelihood_context(prepared, context)
    comparison = compare_calibrated_detector_prediction(likelihood, prediction)
    assert comparison.status == "compared"
    np.testing.assert_allclose(
        comparison.predicted_counts,
        prediction.predicted_observed_counts,
    )


def test_calibrated_prediction_without_preprocessing_dark_subtraction_returns_raw_counts(
    tmp_path: Path,
) -> None:
    prepared = _prepared(dark_subtracted=False)
    context = _compile(tmp_path, prepared=prepared)
    intrinsic = _intrinsic_spectrum()

    prediction = predict_calibrated_detector_counts(
        intrinsic,
        context,
        prediction_id="synthetic-m2-prediction-test-only",
        source_model_kind="M2",
        model_input_identity={"rate_snapshot": "sha256:" + "b" * 64},
    )
    expected = simulate_general_spectrometer(
        intrinsic.wavelength_m,
        intrinsic.spectral_density_W_m2_sr_m,
        context.model,
        wavelength_medium=context.model.wavelength_medium,
    )

    np.testing.assert_allclose(prediction.predicted_observed_counts, expected.counts)
    np.testing.assert_allclose(
        prediction.expected_observed_linear_counts,
        expected.expected_linear_counts,
    )
    assert prediction.dark_subtraction_applied is False
    assert prediction.source_model_kind == "M2"


def test_calibrated_prediction_rejects_medium_mismatch_and_calibration_extrapolation(
    tmp_path: Path,
) -> None:
    context = _compile(tmp_path)
    intrinsic = _intrinsic_spectrum()
    vacuum = replace(intrinsic, wavelength_medium=WavelengthMedium.VACUUM)
    with pytest.raises(ValueError, match="wavelength medium"):
        predict_calibrated_detector_counts(
            vacuum,
            context,
            prediction_id="synthetic-mismatch-test-only",
            source_model_kind="M1",
            model_input_identity={"atomic_snapshot": "sha256:" + "a" * 64},
        )

    extended = replace(
        intrinsic,
        wavelength_m=np.linspace(640e-9, 680e-9, intrinsic.wavelength_m.size),
    )
    with pytest.raises(ValueError, match="calibration domain"):
        predict_calibrated_detector_counts(
            extended,
            context,
            prediction_id="synthetic-extrapolation-test-only",
            source_model_kind="M1",
            model_input_identity={"atomic_snapshot": "sha256:" + "a" * 64},
        )


def _m1_atomic_and_selection(tmp_path: Path):  # type: ignore[no-untyped-def]
    source = SourceRecord(
        source_id="synthetic-atomic-source-test-only",
        source_version="test-only",
        access_date=date(2026, 9, 15),
        source_hash="sha256:" + "a" * 64,
        license_status="reviewed",
    )
    snapshot = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="synthetic-m1-atomic-test-only",
        sources=(source,),
        levels=(
            AtomicLevel(
                level_id="synthetic-lower",
                species="synthetic",
                display_name="lower",
                energy_eV=0.0,
                degeneracy=1,
                source_id=source.source_id,
            ),
            AtomicLevel(
                level_id="synthetic-upper",
                species="synthetic",
                display_name="upper",
                energy_eV=2.0,
                degeneracy=3,
                source_id=source.source_id,
            ),
        ),
        transitions=(
            Transition(
                transition_id="synthetic-660nm-line-test-only",
                upper_level_id="synthetic-upper",
                lower_level_id="synthetic-lower",
                wavelength_nm=660.0,
                observed_wavelength_nm=660.0,
                wavelength_medium=WavelengthMedium.AIR,
                einstein_a_s=1e6,
                source_id=source.source_id,
            ),
        ),
    )
    atomic_path = tmp_path / "synthetic-atomic.yaml"
    atomic_path.write_text(
        yaml.safe_dump(snapshot.model_dump(mode="json"), sort_keys=False),
        encoding="utf-8",
    )
    selection_path = tmp_path / "synthetic-line-selection.yaml"
    selection_path.write_text(
        yaml.safe_dump(
            {
                "schema_version": "1.0.0",
                "selection_id": "synthetic-m1-selection-test-only",
                "source_snapshot_id": snapshot.snapshot_id,
                "review_status": "provisional_test_only",
                "nominal_ilsf_fwhm_nm": 0.5,
                "minimum_separation_fwhm": 1.0,
                "lines": [
                    {
                        "observed_wavelength_nm": 660.0,
                        "role": "synthetic_test",
                        "rationale": "synthetic software test only",
                    }
                ],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    return load_atomic_snapshot(atomic_path), selection_path


def _preprocessing_assembly(*, blocked: bool = False) -> ExperimentalPreprocessingAssembly:
    prepared = _prepared()
    observation = prepared.input_observation
    return ExperimentalPreprocessingAssembly(
        preprocessing_id=prepared.preprocessing_id,
        preprocessing_config_file_sha256=prepared.preprocessing_config_file_sha256,
        input_intake_id=observation.intake_id,
        input_manifest_file_sha256=observation.manifest_file_sha256,
        input_intake_report_file_sha256=observation.intake_report_file_sha256,
        records=(
            PreprocessedObservationRecord(
                measurement_id=observation.measurement_id,
                condition_id=observation.condition_id,
                replicate_id=observation.replicate_id,
                status="blocked" if blocked else "processed",
                reason_code="invalid_count_variance" if blocked else None,
                error_message="synthetic preprocessing failure" if blocked else None,
                prepared=None if blocked else prepared,
            ),
        ),
    )


def test_m1_rehearsal_runs_all_candidates_and_retains_trial_failures(tmp_path: Path) -> None:
    atomic, selection_path = _m1_atomic_and_selection(tmp_path)
    source_path = tmp_path / "electronics-source.txt"
    source_path.write_text("synthetic unit-test electronics evidence\n", encoding="utf-8")
    measurement_id = "synthetic-measurement-test-only"
    result = run_experimental_m1_rehearsal(
        _preprocessing_assembly(),
        atomic=atomic,
        selection_path=selection_path,
        instrument_config=_config(),
        instrument_config_file_sha256="sha256:" + "9" * 64,
        electronics=_electronics(source_path),
        electronics_source_path=source_path,
        source_wavelength_m_by_measurement={measurement_id: np.linspace(645e-9, 675e-9, 3001)},
        intrinsic_lorentz_hwhm_m=0.0,
        log_parameter_candidates_by_measurement={
            measurement_id: [np.log([1.0, 1e7, 0.05e-9]), [0.0, np.nan, 0.0]]
        },
    )
    assert result.total_measurements == 1
    assert result.evaluated_measurements == 1
    assert result.blocked_measurements == 0
    record = result.records[0]
    assert record.status == "evaluated"
    assert record.trials is not None
    assert record.trials.total_trials == 2
    assert record.trials.raw_compared_trials == 1
    assert record.trials.blocked_trials == 1
    assert record.trials.weighted_likelihood_blocked_trials == 1


def test_m1_rehearsal_retains_upstream_block_and_missing_grid(tmp_path: Path) -> None:
    atomic, selection_path = _m1_atomic_and_selection(tmp_path)
    source_path = tmp_path / "electronics-source.txt"
    source_path.write_text("synthetic unit-test electronics evidence\n", encoding="utf-8")
    common = dict(
        atomic=atomic,
        selection_path=selection_path,
        instrument_config=_config(),
        instrument_config_file_sha256="sha256:" + "9" * 64,
        electronics=_electronics(source_path),
        electronics_source_path=source_path,
        intrinsic_lorentz_hwhm_m=0.0,
        source_wavelength_m_by_measurement={},
        log_parameter_candidates_by_measurement={},
    )
    upstream = run_experimental_m1_rehearsal(_preprocessing_assembly(blocked=True), **common)
    assert upstream.records[0].reason_code == "upstream_preprocessing_blocked"
    assert "invalid_count_variance" in upstream.records[0].error_message
    missing = run_experimental_m1_rehearsal(_preprocessing_assembly(), **common)
    assert missing.total_measurements == 1
    assert missing.blocked_measurements == 1
    assert missing.records[0].reason_code == "missing_source_grid"
    assert missing.records[0].trials is None


def test_m1_rehearsal_blocks_empty_trials_and_atomic_hash_drift(tmp_path: Path) -> None:
    atomic, selection_path = _m1_atomic_and_selection(tmp_path)
    source_path = tmp_path / "electronics-source.txt"
    source_path.write_text("synthetic unit-test electronics evidence\n", encoding="utf-8")
    measurement_id = "synthetic-measurement-test-only"
    common = dict(
        atomic=atomic,
        selection_path=selection_path,
        instrument_config=_config(),
        instrument_config_file_sha256="sha256:" + "9" * 64,
        electronics=_electronics(source_path),
        electronics_source_path=source_path,
        source_wavelength_m_by_measurement={measurement_id: np.linspace(645e-9, 675e-9, 3001)},
        intrinsic_lorentz_hwhm_m=0.0,
    )
    empty = run_experimental_m1_rehearsal(
        _preprocessing_assembly(),
        log_parameter_candidates_by_measurement={measurement_id: []},
        **common,
    )
    assert empty.records[0].reason_code == "no_trial_candidates"
    atomic.path.write_text("synthetic atomic file changed\n", encoding="utf-8")
    stale = run_experimental_m1_rehearsal(
        _preprocessing_assembly(),
        log_parameter_candidates_by_measurement={measurement_id: [np.log([1.0, 1e7, 0.05e-9])]},
        **common,
    )
    assert stale.records[0].stage == "m1"
    assert stale.records[0].reason_code == "m1_context_error"
    assert "atomic snapshot hash changed" in stale.records[0].error_message


def test_m1_rehearsal_preserves_measurement_order_across_mixed_statuses(tmp_path: Path) -> None:
    atomic, selection_path = _m1_atomic_and_selection(tmp_path)
    source_path = tmp_path / "electronics-source.txt"
    source_path.write_text("synthetic unit-test electronics evidence\n", encoding="utf-8")
    base = _preprocessing_assembly()
    assert base.records[0].prepared is not None
    second_observation = replace(
        base.records[0].prepared.input_observation,
        measurement_id="synthetic-second-measurement-test-only",
    )
    second_prepared = replace(base.records[0].prepared, input_observation=second_observation)
    second_record = replace(
        base.records[0],
        measurement_id=second_observation.measurement_id,
        prepared=second_prepared,
    )
    mixed = replace(base, records=(base.records[0], second_record))
    first_id = base.records[0].measurement_id
    result = run_experimental_m1_rehearsal(
        mixed,
        atomic=atomic,
        selection_path=selection_path,
        instrument_config=_config(),
        instrument_config_file_sha256="sha256:" + "9" * 64,
        electronics=_electronics(source_path),
        electronics_source_path=source_path,
        source_wavelength_m_by_measurement={first_id: np.linspace(645e-9, 675e-9, 3001)},
        intrinsic_lorentz_hwhm_m=0.0,
        log_parameter_candidates_by_measurement={
            first_id: [np.log([1.0, 1e7, 0.05e-9])],
        },
    )
    assert [record.measurement_id for record in result.records] == [
        first_id, second_observation.measurement_id
    ]
    assert [record.status for record in result.records] == ["evaluated", "blocked"]
    assert result.reason_counts == {"missing_source_grid": 1}


def test_m1_log_factory_generates_traceable_calibrated_prediction_and_comparison(
    tmp_path: Path,
) -> None:
    prepared = _prepared()
    instrument = _compile(tmp_path, prepared=prepared)
    likelihood = build_experimental_likelihood_context(prepared, instrument)
    atomic, selection_path = _m1_atomic_and_selection(tmp_path)
    context = build_experimental_m1_forward_context(
        atomic,
        selection_path,
        likelihood,
        source_wavelength_m=np.linspace(645e-9, 675e-9, 3001),
        intrinsic_lorentz_hwhm_m=0.0,
    )
    evaluator = make_experimental_m1_log_evaluator(context)

    result = evaluator(np.log([1.0, 1e7, 0.05e-9]))

    assert result.status == "evaluated"
    assert result.reason_code is None
    assert result.prediction is not None
    assert result.comparison is not None
    assert result.prediction.source_model_kind == "M1"
    assert result.prediction.model_input_identity["atomic_snapshot_file_sha256"] == atomic.file_hash
    assert result.prediction.model_input_identity["line_selection_file_sha256"] == (
        "sha256:" + _sha256(selection_path)
    )
    assert result.comparison.predicted_counts is not None
    assert result.comparison.predicted_counts.shape == (3,)
    assert result.comparison.weighted_likelihood_status == "blocked"
    assert result.physical_input_review_status == "provisional_test_only"

    doubled = evaluator(np.log([1.0, 2e7, 0.05e-9]))
    assert doubled.status == "evaluated"
    assert doubled.prediction is not None
    np.testing.assert_allclose(
        doubled.prediction.expected_observed_linear_counts,
        2.0 * result.prediction.expected_observed_linear_counts,
        rtol=1e-12,
        atol=0.0,
    )


def test_m1_log_factory_retains_invalid_parameter_and_spectrum_failures(
    tmp_path: Path,
) -> None:
    prepared = _prepared()
    likelihood = build_experimental_likelihood_context(prepared, _compile(tmp_path))
    atomic, selection_path = _m1_atomic_and_selection(tmp_path)
    context = build_experimental_m1_forward_context(
        atomic,
        selection_path,
        likelihood,
        source_wavelength_m=np.linspace(645e-9, 675e-9, 3001),
        intrinsic_lorentz_hwhm_m=0.0,
    )
    evaluator = make_experimental_m1_log_evaluator(context)

    invalid = evaluator([0.0, np.nan, 0.0])
    assert invalid.status == "blocked"
    assert invalid.reason_code == "invalid_log_parameters"
    assert invalid.prediction is None

    overflow = evaluator([0.0, 1000.0, np.log(0.05e-9)])
    assert overflow.status == "blocked"
    assert overflow.reason_code == "invalid_physical_parameters"
    assert overflow.error_message is not None


def test_m1_factory_rejects_atomic_or_line_selection_hash_drift(tmp_path: Path) -> None:
    likelihood = build_experimental_likelihood_context(_prepared(), _compile(tmp_path))
    atomic, selection_path = _m1_atomic_and_selection(tmp_path)
    atomic.path.write_text("changed synthetic atomic file\n", encoding="utf-8")
    with pytest.raises(ValueError, match="atomic snapshot hash"):
        build_experimental_m1_forward_context(
            atomic,
            selection_path,
            likelihood,
            source_wavelength_m=np.linspace(645e-9, 675e-9, 3001),
            intrinsic_lorentz_hwhm_m=0.0,
        )


def test_m1_evaluator_retains_line_selection_drift_after_context_creation(
    tmp_path: Path,
) -> None:
    likelihood = build_experimental_likelihood_context(_prepared(), _compile(tmp_path))
    atomic, selection_path = _m1_atomic_and_selection(tmp_path)
    context = build_experimental_m1_forward_context(
        atomic,
        selection_path,
        likelihood,
        source_wavelength_m=np.linspace(645e-9, 675e-9, 3001),
        intrinsic_lorentz_hwhm_m=0.0,
    )
    selection_path.write_text("changed synthetic selection\n", encoding="utf-8")

    result = make_experimental_m1_log_evaluator(context)(np.log([1.0, 1e7, 0.05e-9]))

    assert result.status == "blocked"
    assert result.reason_code == "source_file_changed"
    assert result.prediction is None
    assert result.error_message is not None


def test_m1_factory_rejects_source_grid_outside_calibration(tmp_path: Path) -> None:
    likelihood = build_experimental_likelihood_context(_prepared(), _compile(tmp_path))
    atomic, selection_path = _m1_atomic_and_selection(tmp_path)
    with pytest.raises(ValueError, match="calibration domain"):
        build_experimental_m1_forward_context(
            atomic,
            selection_path,
            likelihood,
            source_wavelength_m=np.linspace(640e-9, 680e-9, 3001),
            intrinsic_lorentz_hwhm_m=0.0,
        )


def _synthetic_m2_inputs(tmp_path: Path):  # type: ignore[no-untyped-def]
    atomic, selection_path = _m1_atomic_and_selection(tmp_path)
    levels = tuple(
        level.model_copy(update={"configuration": f"synthetic.{role}"})
        for level, role in zip(atomic.snapshot.levels, ("4s", "4p"), strict=True)
    )
    snapshot = atomic.snapshot.model_copy(update={"levels": levels})
    atomic.path.write_text(
        yaml.safe_dump(snapshot.model_dump(mode="json"), sort_keys=False), encoding="utf-8"
    )
    atomic = load_atomic_snapshot(atomic.path)
    lower, upper = (level.level_id for level in snapshot.levels)
    topology = ReducedCRTopology(
        schema_version="1.0.0",
        model_id="synthetic-m2-topology-test-only",
        review_status="synthetic_test_only",
        atomic_snapshot_id=snapshot.snapshot_id,
        atomic_snapshot_sha256=_sha256(atomic.path),
        states=(
            CRStateRecord(state_id="ground", role="ground_reservoir"),
            CRStateRecord(state_id=lower, role="4s", atomic_level_id=lower),
            CRStateRecord(state_id=upper, role="4p", atomic_level_id=upper),
        ),
        process_controls=(
            CRProcessControl(process_group="ground_to_4s", enabled_by_default=True),
            CRProcessControl(process_group="ground_to_4p", enabled_by_default=True),
            CRProcessControl(process_group="stepwise_4s_to_4p", enabled_by_default=True),
            CRProcessControl(process_group="electron_relaxation", enabled_by_default=True),
            CRProcessControl(process_group="radiative_4p_to_4s", enabled_by_default=True),
            CRProcessControl(process_group="effective_4s_to_ground", enabled_by_default=False),
        ),
    )
    topology_path = tmp_path / "synthetic-m2-topology.yaml"
    topology_path.write_text(
        yaml.safe_dump(topology.model_dump(mode="json"), sort_keys=False), encoding="utf-8"
    )
    def process(process_id: str, source: str, target: str, group: str, coefficient: float):
        return ElectronImpactProcessRecord(
            process_id=process_id,
            from_state=source,
            to_state=target,
            process_type="excitation" if source != lower or target != "ground" else "deexcitation",
            process_group=group,
            threshold_eV=0.0,
            rate_coefficient_m3_s=(coefficient, coefficient),
            cross_section_reference="synthetic software test only",
        )
    rates = RateCoefficientSnapshot(
        schema_version="1.0.0",
        snapshot_id="synthetic-m2-rates-test-only",
        source_database="synthetic software test only",
        contributor_database="synthetic software test only",
        retrieval_date=date(2026, 9, 15),
        redistribution_allowed=False,
        cross_section_sha256="1" * 64,
        boltzmann_solver="synthetic software test only",
        boltzmann_solver_version="test-only",
        solver_input_sha256="2" * 64,
        solver_output_sha256="3" * 64,
        eedf_model="synthetic software test only",
        gas_temperature_K=300.0,
        gas_composition={"synthetic-Ar": 1.0},
        reduced_field_Td=(1.0, 10.0),
        processes=(
            process("g-s", "ground", lower, "ground_to_4s", 1e-6),
            process("g-p", "ground", upper, "ground_to_4p", 1e-6),
            process("s-p", lower, upper, "stepwise_4s_to_4p", 2e-6),
            process("s-g", lower, "ground", "electron_relaxation", 1e-6),
        ),
    )
    rate_path = tmp_path / "synthetic-m2-rates.yaml"
    rate_path.write_text(
        yaml.safe_dump(rates.model_dump(mode="json"), sort_keys=False), encoding="utf-8"
    )
    return atomic, selection_path, load_reduced_cr_topology(topology_path), rate_path


def test_m2_log_evaluator_preserves_process_ablation_and_detector_comparison(
    tmp_path: Path,
) -> None:
    likelihood = build_experimental_likelihood_context(_prepared(), _compile(tmp_path))
    atomic, selection_path, topology, rate_path = _synthetic_m2_inputs(tmp_path)
    context = build_experimental_m2_forward_context(
        atomic, topology, rate_path, selection_path, likelihood,
        source_wavelength_m=np.linspace(645e-9, 675e-9, 3001),
        intrinsic_lorentz_hwhm_m=0.0,
    )
    assert context.model_input_identity["rate_topology_binding_status"] == "unbound_legacy"
    assert "rate_topology_binding=unbound_legacy" in context.physical_input_review_status
    parameters = np.log([1.0, 1e6, 1e16, 0.01, 0.05e-9])
    complete = make_experimental_m2_log_evaluator(context)(parameters)
    assert complete.status == "evaluated"
    assert complete.kinetics is not None
    assert complete.kinetics.solution.population_m3.sum() == pytest.approx(1e16)
    assert np.all(complete.kinetics.solution.population_m3 >= 0.0)
    assert complete.intrinsic_spectrum is not None
    assert complete.prediction is not None
    assert complete.comparison is not None
    assert complete.prediction.source_model_kind == "M2"
    assert complete.prediction.model_input_identity["rate_snapshot_file_sha256"] == (
        "sha256:" + _sha256(rate_path)
    )
    assert complete.physical_input_review_status != "approved"
    assert complete.comparison.weighted_likelihood_status == "blocked"
    longer_sight = make_experimental_m2_log_evaluator(context)(
        np.log([1.0, 1e6, 1e16, 0.02, 0.05e-9])
    )
    assert longer_sight.status == "evaluated"
    assert longer_sight.intrinsic_spectrum is not None
    np.testing.assert_allclose(
        longer_sight.intrinsic_spectrum.integrated_line_radiance_W_m2_sr,
        2.0 * complete.intrinsic_spectrum.integrated_line_radiance_W_m2_sr,
        rtol=1e-12, atol=0.0,
    )
    ablated_context = build_experimental_m2_forward_context(
        atomic, topology, rate_path, selection_path, likelihood,
        source_wavelength_m=np.linspace(645e-9, 675e-9, 3001),
        intrinsic_lorentz_hwhm_m=0.0,
        process_overrides={"stepwise_4s_to_4p": False},
    )
    ablated = make_experimental_m2_log_evaluator(ablated_context)(parameters)
    assert ablated.status == "evaluated"
    assert ablated.kinetics is not None
    assert ablated.intrinsic_spectrum is not None
    assert "s-p" in ablated.kinetics.disabled_process_ids
    assert ablated.intrinsic_spectrum.integrated_line_radiance_W_m2_sr[0] < (
        complete.intrinsic_spectrum.integrated_line_radiance_W_m2_sr[0]
    )


def test_m2_context_rejects_rate_bound_to_another_topology(tmp_path: Path) -> None:
    likelihood = build_experimental_likelihood_context(_prepared(), _compile(tmp_path))
    atomic, selection_path, topology, rate_path = _synthetic_m2_inputs(tmp_path)
    payload = yaml.safe_load(rate_path.read_text(encoding="utf-8"))
    payload["topology_file_sha256"] = "9" * 64
    rate_path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    with pytest.raises(ValueError, match="rate snapshot topology hash"):
        build_experimental_m2_forward_context(
            atomic, topology, rate_path, selection_path, likelihood,
            source_wavelength_m=np.linspace(645e-9, 675e-9, 3001),
            intrinsic_lorentz_hwhm_m=0.0,
        )


def test_m2_context_records_matching_rate_topology_binding(tmp_path: Path) -> None:
    likelihood = build_experimental_likelihood_context(_prepared(), _compile(tmp_path))
    atomic, selection_path, topology, rate_path = _synthetic_m2_inputs(tmp_path)
    payload = yaml.safe_load(rate_path.read_text(encoding="utf-8"))
    payload["topology_file_sha256"] = topology.file_hash.removeprefix("sha256:")
    rate_path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    context = build_experimental_m2_forward_context(
        atomic, topology, rate_path, selection_path, likelihood,
        source_wavelength_m=np.linspace(645e-9, 675e-9, 3001),
        intrinsic_lorentz_hwhm_m=0.0,
    )
    assert context.model_input_identity["rate_topology_binding_status"] == "matched"
    assert "rate_topology_binding=matched" in context.physical_input_review_status


def test_m2_evaluator_retains_invalid_parameters_and_source_drift(tmp_path: Path) -> None:
    likelihood = build_experimental_likelihood_context(_prepared(), _compile(tmp_path))
    atomic, selection_path, topology, rate_path = _synthetic_m2_inputs(tmp_path)
    context = build_experimental_m2_forward_context(
        atomic, topology, rate_path, selection_path, likelihood,
        source_wavelength_m=np.linspace(645e-9, 675e-9, 3001),
        intrinsic_lorentz_hwhm_m=0.0,
    )
    evaluator = make_experimental_m2_log_evaluator(context)
    invalid = evaluator([0.0, np.nan, 0.0, 0.0, 0.0])
    assert invalid.status == "blocked"
    assert invalid.reason_code == "invalid_log_parameters"
    overflow = evaluator([0.0, 1000.0, 0.0, 0.0, 0.0])
    assert overflow.status == "blocked"
    assert overflow.reason_code == "invalid_physical_parameters"
    out_of_grid = evaluator(np.log([20.0, 1e6, 1e16, 0.01, 0.05e-9]))
    assert out_of_grid.status == "blocked"
    assert out_of_grid.reason_code == "reduced_cr_error"
    assert out_of_grid.physical_parameters is not None
    assert out_of_grid.kinetics is None
    rate_path.write_text("changed synthetic rate source\n", encoding="utf-8")
    changed = evaluator(np.log([1.0, 1e6, 1e16, 0.01, 0.05e-9]))
    assert changed.status == "blocked"
    assert changed.reason_code == "source_file_changed"
    assert changed.kinetics is None


def test_m2_factory_rejects_topology_atomic_hash_mismatch(tmp_path: Path) -> None:
    likelihood = build_experimental_likelihood_context(_prepared(), _compile(tmp_path))
    atomic, selection_path, topology, rate_path = _synthetic_m2_inputs(tmp_path)
    bad = topology.topology.model_copy(update={"atomic_snapshot_sha256": "9" * 64})
    bad_path = tmp_path / "bad-topology.yaml"
    bad_path.write_text(
        yaml.safe_dump(bad.model_dump(mode="json"), sort_keys=False), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="atomic snapshot hash"):
        build_experimental_m2_forward_context(
            atomic, load_reduced_cr_topology(bad_path), rate_path, selection_path, likelihood,
            source_wavelength_m=np.linspace(645e-9, 675e-9, 3001),
            intrinsic_lorentz_hwhm_m=0.0,
        )


def test_m2_effective_relaxation_requires_named_switch_and_supports_ablation(
    tmp_path: Path,
) -> None:
    likelihood = build_experimental_likelihood_context(_prepared(), _compile(tmp_path))
    atomic, selection_path, topology, rate_path = _synthetic_m2_inputs(tmp_path)
    evidence_path = tmp_path / "synthetic-relaxation-evidence.txt"
    evidence_path.write_text("synthetic software test only\n", encoding="utf-8")
    lower = atomic.snapshot.levels[0].level_id
    relaxation = EffectiveRelaxationSnapshot(
        schema_version="1.0.0",
        snapshot_id="synthetic-relaxation-test-only",
        review_status="synthetic_test_only",
        source_name="synthetic software test only",
        source_version="test-only",
        access_date=date(2026, 9, 15),
        source_sha256=_sha256(evidence_path),
        redistribution_allowed=False,
        applicability="synthetic software test only",
        rates=(EffectiveRelaxationRecord(
            process_id="synthetic-s-ground-relaxation",
            from_state=lower,
            to_state="ground",
            rate_s=2.0,
            source_reference="synthetic software test only",
        ),),
    )
    relaxation_path = tmp_path / "synthetic-relaxation.yaml"
    relaxation_path.write_text(
        yaml.safe_dump(relaxation.model_dump(mode="json"), sort_keys=False),
        encoding="utf-8",
    )
    loaded_relaxation = LoadedEffectiveRelaxationSnapshot(
        snapshot=relaxation,
        file_hash="sha256:" + _sha256(relaxation_path),
        path=relaxation_path,
    )
    common = dict(
        source_wavelength_m=np.linspace(645e-9, 675e-9, 3001),
        intrinsic_lorentz_hwhm_m=0.0,
        effective_relaxation=loaded_relaxation,
    )
    enabled = build_experimental_m2_forward_context(
        atomic, topology, rate_path, selection_path, likelihood,
        process_overrides={"effective_4s_to_ground": True}, **common,
    )
    disabled = build_experimental_m2_forward_context(
        atomic, topology, rate_path, selection_path, likelihood,
        process_overrides={"effective_4s_to_ground": False}, **common,
    )
    parameters = np.log([1.0, 1e6, 1e16, 0.01, 0.05e-9])
    with_relaxation = make_experimental_m2_log_evaluator(enabled)(parameters)
    ablated = make_experimental_m2_log_evaluator(disabled)(parameters)
    assert with_relaxation.status == ablated.status == "evaluated"
    assert with_relaxation.kinetics is not None
    assert ablated.kinetics is not None
    assert with_relaxation.intrinsic_spectrum is not None
    assert ablated.intrinsic_spectrum is not None
    assert "synthetic-s-ground-relaxation" in with_relaxation.kinetics.active_process_ids
    assert "synthetic-s-ground-relaxation" in ablated.kinetics.disabled_process_ids
    assert with_relaxation.intrinsic_spectrum.integrated_line_radiance_W_m2_sr[0] < (
        ablated.intrinsic_spectrum.integrated_line_radiance_W_m2_sr[0]
    )


def test_experimental_m1_trial_recorder_retains_order_failures_and_weighted_gate(
    tmp_path: Path,
) -> None:
    likelihood = build_experimental_likelihood_context(_prepared(), _compile(tmp_path))
    atomic, selection_path = _m1_atomic_and_selection(tmp_path)
    context = build_experimental_m1_forward_context(
        atomic, selection_path, likelihood,
        source_wavelength_m=np.linspace(645e-9, 675e-9, 3001),
        intrinsic_lorentz_hwhm_m=0.0,
    )
    recorder = ExperimentalForwardTrialRecorder(context)
    good = np.log([1.0, 1e7, 0.05e-9])
    original = good.copy()
    batch = run_experimental_forward_trials(
        context, [original, np.array([0.0, np.nan, 0.0])]
    )
    assert batch.total_trials == 2
    assert [trial.trial_index for trial in batch.trials] == [0, 1]
    assert batch.weighted_likelihood_trials == 0
    first = recorder.evaluate(good)
    good[0] = 99.0
    second = recorder.evaluate([0.0, np.nan, 0.0])
    selection_path.write_text("changed synthetic selection\n", encoding="utf-8")
    third = recorder.evaluate(original)

    assert [trial.trial_index for trial in recorder.records] == [0, 1, 2]
    assert [trial.status for trial in recorder.records] == [
        "evaluated", "blocked", "blocked",
    ]
    assert first.log_parameters is not None
    np.testing.assert_array_equal(first.log_parameters, original)
    assert first.log_parameters.flags.writeable is False
    assert first.weighted_likelihood_status == "blocked"
    assert second.reason_code == "invalid_log_parameters"
    assert third.reason_code == "source_file_changed"
    summary = recorder.summary()
    assert summary.total_trials == 3
    assert summary.raw_compared_trials == 1
    assert summary.blocked_trials == 2
    assert summary.weighted_likelihood_trials == 0
    assert summary.reason_counts["invalid_log_parameters"] == 1
    assert summary.reason_counts["source_file_changed"] == 1
    assert summary.physical_input_review_status == "provisional_test_only"


def test_experimental_m2_trial_recorder_keeps_cr_failure_and_model_identity(
    tmp_path: Path,
) -> None:
    likelihood = build_experimental_likelihood_context(_prepared(), _compile(tmp_path))
    atomic, selection_path, topology, rate_path = _synthetic_m2_inputs(tmp_path)
    context = build_experimental_m2_forward_context(
        atomic, topology, rate_path, selection_path, likelihood,
        source_wavelength_m=np.linspace(645e-9, 675e-9, 3001),
        intrinsic_lorentz_hwhm_m=0.0,
    )
    recorder = ExperimentalForwardTrialRecorder(context)
    valid = recorder.evaluate(np.log([1.0, 1e6, 1e16, 0.01, 0.05e-9]))
    failed = recorder.evaluate(np.log([20.0, 1e6, 1e16, 0.01, 0.05e-9]))

    assert valid.status == "evaluated"
    assert valid.model_kind == "M2"
    assert failed.status == "blocked"
    assert failed.reason_code == "reduced_cr_error"
    assert failed.evaluation is not None
    assert failed.evaluation.physical_parameters is not None
    assert recorder.summary().model_input_identity["rate_snapshot_file_sha256"] == (
        "sha256:" + _sha256(rate_path)
    )


def test_experimental_trial_recorder_preserves_unexpected_evaluator_exception(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    likelihood = build_experimental_likelihood_context(_prepared(), _compile(tmp_path))
    atomic, selection_path = _m1_atomic_and_selection(tmp_path)
    context = build_experimental_m1_forward_context(
        atomic, selection_path, likelihood,
        source_wavelength_m=np.linspace(645e-9, 675e-9, 3001),
        intrinsic_lorentz_hwhm_m=0.0,
    )
    def raising_factory(_context):  # type: ignore[no-untyped-def]
        def raise_exception(_parameters):  # type: ignore[no-untyped-def]
            raise RuntimeError("synthetic unexpected software failure")
        return raise_exception
    monkeypatch.setattr(
        "arspectwin.infer.experimental_trials.make_experimental_m1_log_evaluator",
        raising_factory,
    )
    recorder = ExperimentalForwardTrialRecorder(context)
    trial = recorder.evaluate(np.log([1.0, 1e7, 0.05e-9]))

    assert trial.status == "evaluator_exception"
    assert trial.reason_code == "evaluator_exception"
    assert trial.error_message == "RuntimeError: synthetic unexpected software failure"
    assert trial.evaluation is None
    assert recorder.summary().evaluator_exception_trials == 1


def test_experimental_trial_recorder_retains_input_capture_exception(tmp_path: Path) -> None:
    likelihood = build_experimental_likelihood_context(_prepared(), _compile(tmp_path))
    atomic, selection_path = _m1_atomic_and_selection(tmp_path)
    context = build_experimental_m1_forward_context(
        atomic, selection_path, likelihood,
        source_wavelength_m=np.linspace(645e-9, 675e-9, 3001),
        intrinsic_lorentz_hwhm_m=0.0,
    )
    class BrokenArray:
        def __array__(self, _dtype=None):  # type: ignore[no-untyped-def]
            raise RuntimeError("synthetic array capture failure")
    recorder = ExperimentalForwardTrialRecorder(context)
    trial = recorder.evaluate(BrokenArray())  # type: ignore[arg-type]
    assert trial.trial_index == 0
    assert trial.status == "evaluator_exception"
    assert trial.log_parameters is None
    assert trial.error_message == "RuntimeError: synthetic array capture failure"
    assert recorder.summary().total_trials == 1


def test_experimental_trial_artifact_preserves_failed_rows_and_nonfinite_input(
    tmp_path: Path,
) -> None:
    likelihood = build_experimental_likelihood_context(_prepared(), _compile(tmp_path))
    atomic, selection_path = _m1_atomic_and_selection(tmp_path)
    context = build_experimental_m1_forward_context(
        atomic, selection_path, likelihood,
        source_wavelength_m=np.linspace(645e-9, 675e-9, 3001),
        intrinsic_lorentz_hwhm_m=0.0,
    )
    recorder = ExperimentalForwardTrialRecorder(context)
    valid_parameters = np.log([1.0, 1e7, 0.05e-9])
    recorder.evaluate(valid_parameters)
    recorder.evaluate([0.0, np.nan, 0.0])
    selection_path.write_text("changed synthetic source\n", encoding="utf-8")
    recorder.evaluate(valid_parameters)
    artifact_dir = tmp_path / "experimental-trial-artifact"
    written = write_experimental_forward_trial_artifact(recorder.summary(), artifact_dir)
    payload = json.loads(written.trials_path.read_text(encoding="utf-8"))
    assert payload["status"] == "forward_trials_only"
    assert payload["model_kind"] == "M1"
    assert payload["total_trials"] == 3
    assert payload["atomic_source_records"][0]["source_version"] == "test-only"
    assert payload["likelihood_input_identity"]["intake_manifest_file_sha256"] == (
        likelihood.instrument_context.input_manifest_file_sha256
    )
    assert [trial["trial_index"] for trial in payload["trials"]] == [0, 1, 2]
    assert [trial["status"] for trial in payload["trials"]] == [
        "evaluated", "blocked", "blocked",
    ]
    assert payload["trials"][1]["input_log_parameters"]["values"][1] == "nan"
    assert payload["trials"][0]["comparison"]["weighted_likelihood_status"] == "blocked"
    assert len(payload["trials"][0]["comparison"]["predicted_counts"]) == 3
    assert payload["trials"][2]["reason_code"] == "source_file_changed"
    validated = validate_experimental_forward_trial_artifact(artifact_dir)
    assert validated.total_trials == 3
    assert validated.raw_compared_trials == 1
    assert validated.weighted_likelihood_trials == 0
    cli_result = CliRunner().invoke(app, [
        "experiment", "validate-forward-trials", str(artifact_dir),
    ])
    assert cli_result.exit_code == 0, cli_result.output
    assert "scientific approval: not evaluated" in cli_result.output
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_experimental_forward_trial_artifact(recorder.summary(), artifact_dir)


def test_experimental_trial_artifact_detects_hash_damage_and_keeps_m2_ablation(
    tmp_path: Path,
) -> None:
    likelihood = build_experimental_likelihood_context(_prepared(), _compile(tmp_path))
    atomic, selection_path, topology, rate_path = _synthetic_m2_inputs(tmp_path)
    context = build_experimental_m2_forward_context(
        atomic, topology, rate_path, selection_path, likelihood,
        source_wavelength_m=np.linspace(645e-9, 675e-9, 3001),
        intrinsic_lorentz_hwhm_m=0.0,
        process_overrides={"stepwise_4s_to_4p": False},
    )
    recorder = ExperimentalForwardTrialRecorder(context)
    recorder.evaluate(np.log([1.0, 1e6, 1e16, 0.01, 0.05e-9]))
    written = write_experimental_forward_trial_artifact(
        recorder.summary(), tmp_path / "m2-trial-artifact"
    )
    payload = json.loads(written.trials_path.read_text(encoding="utf-8"))
    assert payload["model_input_identity"]["rate_snapshot_file_sha256"] == (
        "sha256:" + _sha256(rate_path)
    )
    assert payload["rate_source_provenance"]["retrieval_date"] == "2026-09-15"
    assert "s-p" in payload["trials"][0]["kinetics"]["disabled_process_ids"]
    written.trials_path.write_text("synthetic corruption test only\n", encoding="utf-8")
    with pytest.raises(ValueError, match="trial content hash"):
        validate_experimental_forward_trial_artifact(written.output_directory)


class _SyntheticFullCovarianceForObjective:
    provider_id = "synthetic-objective-covariance-test-only"
    provider_version = "test-only-v1"
    implementation_sha256 = "sha256:" + "a" * 64
    coverage_declaration = "full_instrument_calibration"
    approved_for_scientific_use = True
    reviewer = "synthetic test reviewer"
    reviewed_at = datetime.fromisoformat("2026-09-15T13:00:00+08:00")

    def covariance_counts2(
        self, predicted_counts: np.ndarray, context,  # type: ignore[no-untyped-def]
    ) -> np.ndarray:
        assert predicted_counts.shape == context.observed_counts.shape
        return np.diag([1.0, 2.0, 3.0])


def test_experimental_objective_adapter_keeps_weighted_gate_and_trial_failures(
    tmp_path: Path,
) -> None:
    prepared = _prepared()
    likelihood = build_experimental_likelihood_context(prepared, _compile(tmp_path))
    atomic, selection_path = _m1_atomic_and_selection(tmp_path)
    context = build_experimental_m1_forward_context(
        atomic, selection_path, likelihood,
        source_wavelength_m=np.linspace(645e-9, 675e-9, 3001),
        intrinsic_lorentz_hwhm_m=0.0,
    )
    adapter = ExperimentalWeightedObjectiveAdapter(context, software_debug_only=True)
    parameters = np.log([1.0, 1e7, 0.05e-9])
    blocked = adapter.evaluate(parameters)
    assert blocked.status == "blocked"
    assert blocked.reason_code == "weighted_likelihood_blocked"
    assert blocked.negative_log_likelihood is None
    assert blocked.forward_trial.status == "evaluated"
    with pytest.raises(ObjectiveTrialBlockedError, match="weighted_likelihood_blocked"):
        adapter.objective(parameters)
    assert adapter.recorder.summary().total_trials == 2
    assert adapter.recorder.summary().weighted_likelihood_trials == 0


def test_experimental_objective_adapter_requires_explicit_debug_mode_even_when_weighted_ready(
    tmp_path: Path,
) -> None:
    prepared = replace(
        _prepared(), uncertainty_status="provided",
        variance_provider_id="synthetic-variance-test-only",
        variance_counts2=np.array([4.0, 5.0, 9.0]),
    )
    likelihood = build_experimental_likelihood_context(
        prepared, _compile(tmp_path, prepared=prepared),
        calibration_covariance_provider=_SyntheticFullCovarianceForObjective(),
    )
    assert likelihood.ready_for_weighted_likelihood
    atomic, selection_path = _m1_atomic_and_selection(tmp_path)
    context = build_experimental_m1_forward_context(
        atomic, selection_path, likelihood,
        source_wavelength_m=np.linspace(645e-9, 675e-9, 3001),
        intrinsic_lorentz_hwhm_m=0.0,
    )
    parameters = np.log([1.0, 1e7, 0.05e-9])
    default = ExperimentalWeightedObjectiveAdapter(context)
    unauthorized = default.evaluate(parameters)
    assert unauthorized.status == "blocked"
    assert unauthorized.reason_code == "scientific_authorization_unavailable"
    assert unauthorized.forward_trial.weighted_likelihood_status == "evaluated"
    with pytest.raises(
        ObjectiveTrialBlockedError, match="scientific_authorization_unavailable"
    ):
        default.objective(parameters)
    assert default.recorder.summary().total_trials == 2
    debug = ExperimentalWeightedObjectiveAdapter(context, software_debug_only=True)
    evaluated = debug.evaluate(parameters)
    assert evaluated.status == "evaluated"
    assert evaluated.scientific_use_status == "not_authorized"
    assert evaluated.negative_log_likelihood is not None
    assert np.isfinite(evaluated.negative_log_likelihood)
    assert evaluated.forward_trial.evaluation is not None
    assert evaluated.forward_trial.evaluation.comparison is not None
    assert evaluated.negative_log_likelihood == pytest.approx(
        evaluated.forward_trial.evaluation.comparison.gaussian_negative_log_likelihood
    )
    assert debug.objective(parameters) == pytest.approx(evaluated.negative_log_likelihood)
    invalid = debug.evaluate([0.0, np.nan, 0.0])
    assert invalid.status == "blocked"
    assert invalid.reason_code == "forward_blocked"
    assert debug.recorder.summary().total_trials == 3


def test_experimental_m2_objective_adapter_retains_ablation_when_likelihood_blocked(
    tmp_path: Path,
) -> None:
    likelihood = build_experimental_likelihood_context(_prepared(), _compile(tmp_path))
    atomic, selection_path, topology, rate_path = _synthetic_m2_inputs(tmp_path)
    context = build_experimental_m2_forward_context(
        atomic, topology, rate_path, selection_path, likelihood,
        source_wavelength_m=np.linspace(645e-9, 675e-9, 3001),
        intrinsic_lorentz_hwhm_m=0.0,
        process_overrides={"stepwise_4s_to_4p": False},
    )
    adapter = ExperimentalWeightedObjectiveAdapter(context, software_debug_only=True)
    result = adapter.evaluate(np.log([1.0, 1e6, 1e16, 0.01, 0.05e-9]))
    assert result.status == "blocked"
    assert result.reason_code == "weighted_likelihood_blocked"
    assert result.forward_trial.model_kind == "M2"
    assert result.forward_trial.evaluation is not None
    assert result.forward_trial.evaluation.kinetics is not None
    assert "s-p" in result.forward_trial.evaluation.kinetics.disabled_process_ids
    assert adapter.recorder.summary().total_trials == 1


def test_experimental_m2_weighted_debug_objective_preserves_provider_identity(
    tmp_path: Path,
) -> None:
    prepared = replace(
        _prepared(),
        uncertainty_status="provided",
        variance_provider_id="synthetic-variance-test-only",
        variance_counts2=np.array([4.0, 5.0, 9.0]),
    )
    provider = _SyntheticFullCovarianceForObjective()
    likelihood = build_experimental_likelihood_context(
        prepared,
        _compile(tmp_path, prepared=prepared),
        calibration_covariance_provider=provider,
    )
    assert likelihood.ready_for_weighted_likelihood
    atomic, selection_path, topology, rate_path = _synthetic_m2_inputs(tmp_path)
    context = build_experimental_m2_forward_context(
        atomic,
        topology,
        rate_path,
        selection_path,
        likelihood,
        source_wavelength_m=np.linspace(645e-9, 675e-9, 3001),
        intrinsic_lorentz_hwhm_m=0.0,
    )
    parameters = np.log([1.0, 1e6, 1e16, 0.01, 0.05e-9])
    default = ExperimentalWeightedObjectiveAdapter(context)
    unauthorized = default.evaluate(parameters)
    assert unauthorized.status == "blocked"
    assert unauthorized.reason_code == "scientific_authorization_unavailable"
    assert unauthorized.forward_trial.weighted_likelihood_status == "evaluated"

    debug = ExperimentalWeightedObjectiveAdapter(context, software_debug_only=True)
    evaluated = debug.evaluate(parameters)
    assert evaluated.status == "evaluated"
    assert evaluated.scientific_use_status == "not_authorized"
    assert evaluated.negative_log_likelihood is not None
    assert np.isfinite(evaluated.negative_log_likelihood)
    summary = debug.recorder.summary()
    assert summary.weighted_likelihood_trials == 1
    identity = summary.likelihood_input_identity
    assert identity["count_variance_provider_id"] == "synthetic-variance-test-only"
    assert identity["calibration_covariance_provider_id"] == provider.provider_id
    assert identity["calibration_covariance_provider_version"] == provider.provider_version
    assert identity["calibration_covariance_implementation_sha256"] == (
        provider.implementation_sha256
    )
    assert identity["calibration_coverage_declaration"] == provider.coverage_declaration
    assert identity["calibration_covariance_reviewer"] == provider.reviewer
    assert identity["calibration_covariance_reviewed_at"] == (
        provider.reviewed_at.isoformat()
    )

    written = write_experimental_forward_trial_artifact(
        summary, tmp_path / "m2-weighted-trial-artifact"
    )
    payload = json.loads(written.trials_path.read_text(encoding="utf-8"))
    assert payload["likelihood_input_identity"]["calibration_covariance_provider_id"] == (
        provider.provider_id
    )
    assert payload["weighted_likelihood_trials"] == 1


def test_static_covariance_identity_reaches_trial_artifact(tmp_path: Path) -> None:
    prepared = replace(
        _prepared(),
        uncertainty_status="provided",
        variance_provider_id="synthetic-variance-test-only",
        variance_counts2=np.array([4.0, 5.0, 9.0]),
    )
    instrument = _compile(tmp_path, prepared=prepared)
    metadata_path = _static_covariance_snapshot(tmp_path, instrument, reviewed=True)
    provider = load_full_calibration_covariance_snapshot(metadata_path, data_root=tmp_path)
    likelihood = build_experimental_likelihood_context(
        prepared, instrument, calibration_covariance_provider=provider
    )
    atomic, selection_path = _m1_atomic_and_selection(tmp_path)
    context = build_experimental_m1_forward_context(
        atomic,
        selection_path,
        likelihood,
        source_wavelength_m=np.linspace(645e-9, 675e-9, 3001),
        intrinsic_lorentz_hwhm_m=0.0,
    )
    recorder = ExperimentalForwardTrialRecorder(context)
    trial = recorder.evaluate(np.log([1.0, 1e7, 0.05e-9]))
    assert trial.status == "evaluated"
    assert trial.weighted_likelihood_status == "blocked"
    summary = recorder.summary()
    identity = summary.likelihood_input_identity
    assert identity["calibration_covariance_approved_for_scientific_use"] == "true"
    assert identity["calibration_covariance_snapshot_id"] == provider.snapshot_id
    assert identity["calibration_covariance_source_id"] == provider.source.source_id
    assert identity["calibration_covariance_source_hash"] == provider.source.source_hash
    assert identity["calibration_covariance_metadata_file_sha256"] == (
        provider.metadata_file_sha256
    )
    assert identity["calibration_covariance_npz_file_sha256"] == provider.npz_file_sha256
    assert identity["calibration_covariance_method_document_sha256"] == (
        provider.method_document_sha256
    )
    written = write_experimental_forward_trial_artifact(
        summary, tmp_path / "static-covariance-trial-artifact"
    )
    payload = json.loads(written.trials_path.read_text(encoding="utf-8"))
    assert payload["likelihood_input_identity"]["calibration_covariance_snapshot_id"] == (
        provider.snapshot_id
    )
    assert payload["likelihood_input_identity"]["calibration_covariance_npz_file_sha256"] == (
        provider.npz_file_sha256
    )
