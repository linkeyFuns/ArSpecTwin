"""Synthetic-only response/ILSF stress tests; no calibration data are fabricated."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from pathlib import Path

import numpy as np
import pytest
import yaml
from typer.testing import CliRunner

from arspectwin.atomic import file_sha256
from arspectwin.cli import app
from arspectwin.identifiability import (
    M1CandidateScreenConfig,
    M1InstrumentNuisanceFisherConfig,
    M1InstrumentRobustnessConfig,
    M1InstrumentTiltVariant,
    M1NuisanceAblationSwitch,
    M1WrongInstrumentBiasConfig,
    evaluate_m1_instrument_nuisance_fisher,
    evaluate_m1_line_set_instrument_robustness,
    evaluate_m1_wrong_instrument_bias,
    make_tilted_instrument_assumption,
    screen_m1_line_candidates,
)
from arspectwin.identifiability import instrument_bias as bias_module
from arspectwin.infer.wls import fit_wls
from arspectwin.instrument import build_generic_silicon_oes_model
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)


def _synthetic_screen_inputs():  # type: ignore[no-untyped-def]
    source = SourceRecord(
        source_id="synthetic-robustness-test-only", source_version="test-only",
        access_date=date(2026, 9, 15), source_hash="sha256:" + "0" * 64,
        license_status=LicenseStatus.REVIEWED,
    )
    levels = (
        AtomicLevel(level_id="lower", species="synthetic test only", display_name="lower",
                    energy_eV=10.0, degeneracy=1, source_id=source.source_id),
        AtomicLevel(level_id="u1", species="synthetic test only", display_name="u1",
                    energy_eV=12.0, degeneracy=3, source_id=source.source_id),
        AtomicLevel(level_id="u2", species="synthetic test only", display_name="u2",
                    energy_eV=13.0, degeneracy=5, source_id=source.source_id),
    )
    transitions = (
        Transition(transition_id="weak-u1", upper_level_id="u1", lower_level_id="lower",
                   wavelength_nm=700.0, wavelength_medium=WavelengthMedium.AIR,
                   einstein_a_s=1e7, source_id=source.source_id),
        Transition(transition_id="strong-u1", upper_level_id="u1", lower_level_id="lower",
                   wavelength_nm=702.0, wavelength_medium=WavelengthMedium.AIR,
                   einstein_a_s=2e7, source_id=source.source_id),
        Transition(transition_id="u2", upper_level_id="u2", lower_level_id="lower",
                   wavelength_nm=750.0, wavelength_medium=WavelengthMedium.AIR,
                   einstein_a_s=3e7, source_id=source.source_id),
    )
    snapshot = AtomicSnapshot(
        schema_version="1.0.0", snapshot_id="synthetic-robustness-test-only",
        sources=(source,), levels=levels, transitions=transitions,
    )
    instrument = build_generic_silicon_oes_model(
        exposure_s=0.1, conversion_counts_m2_sr_per_joule=1e8,
        ilsf_fwhm_m=0.5e-9, dark_rate_counts_s=0.0,
        read_noise_std_counts=3.0, full_well_counts=1e6,
        wavelength_min_m=650e-9, wavelength_max_m=800e-9, pixel_count=600,
    )
    screen_config = M1CandidateScreenConfig(
        schema_version="1.0.0", screen_id="synthetic-screen-test-only",
        validation_status="software_test_only_not_experimental",
        reference_excitation_temperature_eV=1.5,
        total_upper_column_density_m2=1e10,
        intrinsic_gaussian_sigma_m=0.08e-9,
        coverage_min_nm=651.0, coverage_max_nm=799.0,
        line_window_half_width_m=1.5e-9,
        minimum_fit_pixels=10,
        minimum_separation_local_fwhm=2.0,
    )
    screen = screen_m1_line_candidates(
        snapshot, (transitions[0], transitions[2]), transitions, instrument,
        reference_excitation_temperature_eV=screen_config.reference_excitation_temperature_eV,
        total_upper_column_density_m2=screen_config.total_upper_column_density_m2,
        intrinsic_gaussian_sigma_m=screen_config.intrinsic_gaussian_sigma_m,
        coverage_min_m=screen_config.coverage_min_nm * 1e-9,
        coverage_max_m=screen_config.coverage_max_nm * 1e-9,
        line_window_half_width_m=screen_config.line_window_half_width_m,
        minimum_fit_pixels=screen_config.minimum_fit_pixels,
        minimum_separation_local_fwhm=screen_config.minimum_separation_local_fwhm,
    )
    assert screen.status == "evaluated", (
        screen.reason_code, tuple(record.reason_code for record in screen.set_records)
    )
    return snapshot, instrument, screen_config, screen


def _robustness_config(minimum_fit_pixels: int = 10):  # type: ignore[no-untyped-def]
    return M1InstrumentRobustnessConfig(
        schema_version="1.0.0", robustness_id="synthetic-robustness-test-only",
        validation_status="software_test_only_not_calibration",
        nominal_screen_id="synthetic-screen-test-only",
        nominal_screen_config_file_sha256="sha256:" + "1" * 64,
        source_grid_points=6001,
        minimum_fit_pixels=minimum_fit_pixels,
        relative_step_in_log_parameter_space=1e-5,
        svd_relative_rank_threshold=1e-10,
        variants=(
            M1InstrumentTiltVariant(
                variant_id="nominal", response_tilt_fraction=0.0,
                ilsf_fwhm_tilt_fraction=0.0,
            ),
            M1InstrumentTiltVariant(
                variant_id="response_plus", response_tilt_fraction=0.1,
                ilsf_fwhm_tilt_fraction=0.0,
            ),
            M1InstrumentTiltVariant(
                variant_id="ilsf_plus", response_tilt_fraction=0.0,
                ilsf_fwhm_tilt_fraction=0.2,
            ),
        ),
    )


def _bias_config(minimum_fit_pixels: int = 10):  # type: ignore[no-untyped-def]
    return M1WrongInstrumentBiasConfig(
        schema_version="1.0.0", bias_id="synthetic-wrong-instrument-test-only",
        validation_status="software_test_only_not_measured_calibration",
        nominal_screen_id="synthetic-screen-test-only",
        nominal_screen_config_file_sha256="sha256:" + "1" * 64,
        robustness_id="synthetic-robustness-test-only",
        robustness_config_file_sha256="sha256:" + "3" * 64,
        minimum_fit_pixels=minimum_fit_pixels,
        log_parameter_half_width=1.0986122886681098,
    )


def _nuisance_config(minimum_fit_pixels: int = 10):  # type: ignore[no-untyped-def]
    return M1InstrumentNuisanceFisherConfig(
        schema_version="1.0.0", nuisance_id="synthetic-nuisance-fisher-test-only",
        validation_status="software_test_only_no_calibration_prior",
        nominal_screen_id="synthetic-screen-test-only",
        nominal_screen_config_file_sha256="sha256:" + "1" * 64,
        robustness_id="synthetic-robustness-test-only",
        robustness_config_file_sha256="sha256:" + "3" * 64,
        minimum_fit_pixels=minimum_fit_pixels,
        nuisance_difference_step_fraction=1e-4,
        ablations=(
            M1NuisanceAblationSwitch(
                ablation_id="fixed_instrument", enable_response_tilt=False,
                enable_ilsf_fwhm_tilt=False,
            ),
            M1NuisanceAblationSwitch(
                ablation_id="response_free", enable_response_tilt=True,
                enable_ilsf_fwhm_tilt=False,
            ),
            M1NuisanceAblationSwitch(
                ablation_id="ilsf_free", enable_response_tilt=False,
                enable_ilsf_fwhm_tilt=True,
            ),
            M1NuisanceAblationSwitch(
                ablation_id="both_free", enable_response_tilt=True,
                enable_ilsf_fwhm_tilt=True,
            ),
        ),
    )


def test_m1_nuisance_fisher_runs_full_switch_ablation_and_retains_rank_semantics() -> None:
    snapshot, instrument, screen_config, screen = _synthetic_screen_inputs()
    robustness = _robustness_config()
    result = evaluate_m1_instrument_nuisance_fisher(
        snapshot, screen, screen_config, instrument, robustness,
        _nuisance_config(),
        nominal_screen_config_file_sha256="sha256:" + "1" * 64,
        robustness_config_file_sha256="sha256:" + "3" * 64,
    )
    assert len(result.ablations) == 4
    assert [ablation.ablation_id for ablation in result.ablations] == [
        "fixed_instrument", "response_free", "ilsf_free", "both_free",
    ]
    assert [ablation.parameter_count for ablation in result.ablations] == [3, 4, 4, 5]
    assert all(len(ablation.set_records) == 2 for ablation in result.ablations)
    assert all(
        record.selected_transition_ids == screen.set_records[index].selected_transition_ids
        for ablation in result.ablations
        for index, record in enumerate(ablation.set_records)
    )
    assert all(record.status == "success" for record in result.ablations[0].set_records)
    robust_result = evaluate_m1_line_set_instrument_robustness(
        snapshot, screen, screen_config, instrument, robustness,
        nominal_screen_config_file_sha256="sha256:" + "1" * 64,
    )
    for fixed_record, robust_record in zip(
        result.ablations[0].set_records,
        robust_result.variants[0].set_records, strict=True,
    ):
        assert fixed_record.sigma_ln_excitation_temperature is not None
        assert robust_record.sigma_ln_excitation_temperature is not None
        assert abs(
            fixed_record.sigma_ln_excitation_temperature /
            robust_record.sigma_ln_excitation_temperature - 1.0
        ) < 1e-3
    for ablation in result.ablations[1:]:
        for record in ablation.set_records:
            assert record.numerical_rank is not None
            assert record.numerical_rank <= ablation.parameter_count
            assert (
                (record.response_tilt_weighted_column_norm is not None)
                == ablation.enable_response_tilt
            )
            assert (
                (record.ilsf_tilt_weighted_column_norm is not None)
                == ablation.enable_ilsf_fwhm_tilt
            )
            if record.response_tilt_weighted_column_norm is not None:
                assert record.response_tilt_weighted_column_norm > 0.0
            if record.ilsf_tilt_weighted_column_norm is not None:
                assert record.ilsf_tilt_weighted_column_norm > 0.0
            if record.status == "rank_deficient":
                assert record.sigma_ln_excitation_temperature is None
                assert record.temperature_precision_inflation_vs_fixed is None
            else:
                assert record.status == "success"
                assert record.sigma_ln_excitation_temperature is not None
                assert record.temperature_precision_inflation_vs_fixed is not None
                assert record.temperature_precision_inflation_vs_fixed >= 1.0 - 1e-6
    assert result.source_records == snapshot.sources
    assert result.scientific_use_status == "not_authorized"


def test_m1_nuisance_difference_step_is_stable_on_synthetic_cpu_fixture() -> None:
    snapshot, instrument, screen_config, screen = _synthetic_screen_inputs()
    results = []
    for step in (5e-5, 1e-4, 2e-4):
        config = M1InstrumentNuisanceFisherConfig.model_validate({
            **_nuisance_config().model_dump(mode="json"),
            "nuisance_difference_step_fraction": step,
        })
        results.append(evaluate_m1_instrument_nuisance_fisher(
            snapshot, screen, screen_config, instrument, _robustness_config(),
            config, nominal_screen_config_file_sha256="sha256:" + "1" * 64,
            robustness_config_file_sha256="sha256:" + "3" * 64,
        ))
    assert all(result.status == "evaluated" for result in results)
    for ablation_index in range(4):
        for set_index in range(2):
            reference = results[1].ablations[ablation_index].set_records[set_index]
            assert reference.sigma_ln_excitation_temperature is not None
            for result in (results[0], results[2]):
                other = result.ablations[ablation_index].set_records[set_index]
                assert other.sigma_ln_excitation_temperature is not None
                assert abs(
                    other.sigma_ln_excitation_temperature /
                    reference.sigma_ln_excitation_temperature - 1.0
                ) < 1e-3


def test_m1_nuisance_rank_deficiency_has_no_pseudofinite_precision() -> None:
    snapshot, instrument, screen_config, screen = _synthetic_screen_inputs()
    robustness = M1InstrumentRobustnessConfig.model_validate({
        **_robustness_config().model_dump(mode="json"),
        "svd_relative_rank_threshold": 0.01,
    })
    result = evaluate_m1_instrument_nuisance_fisher(
        snapshot, screen, screen_config, instrument, robustness,
        _nuisance_config(),
        nominal_screen_config_file_sha256="sha256:" + "1" * 64,
        robustness_config_file_sha256="sha256:" + "3" * 64,
    )
    assert result.status == "incomplete"
    assert all(record.status == "success" for record in result.ablations[0].set_records)
    assert all(
        record.status == "rank_deficient"
        and record.reason_code == "rank_below_parameter_count"
        and record.sigma_ln_excitation_temperature is None
        and record.temperature_precision_inflation_vs_fixed is None
        for ablation in (result.ablations[1], result.ablations[3])
        for record in ablation.set_records
    )


def test_m1_nuisance_fisher_retains_too_small_windows_and_rejects_stale_binding() -> None:
    snapshot, instrument, screen_config, screen = _synthetic_screen_inputs()
    result = evaluate_m1_instrument_nuisance_fisher(
        snapshot, screen, screen_config, instrument, _robustness_config(),
        _nuisance_config(minimum_fit_pixels=10_000),
        nominal_screen_config_file_sha256="sha256:" + "1" * 64,
        robustness_config_file_sha256="sha256:" + "3" * 64,
    )
    assert result.status == "incomplete"
    assert len(result.ablations) == 4
    assert all(
        record.status == "insufficient_information"
        and record.reason_code == "too_few_fit_pixels"
        and record.sigma_ln_excitation_temperature is None
        for ablation in result.ablations for record in ablation.set_records
    )
    with pytest.raises(ValueError, match="robustness config hash"):
        evaluate_m1_instrument_nuisance_fisher(
            snapshot, screen, screen_config, instrument, _robustness_config(),
            _nuisance_config(),
            nominal_screen_config_file_sha256="sha256:" + "1" * 64,
            robustness_config_file_sha256="sha256:" + "4" * 64,
        )
    with pytest.raises(ValueError, match="full four-way ablation"):
        M1InstrumentNuisanceFisherConfig.model_validate({
            **_nuisance_config().model_dump(mode="json"),
            "ablations": [_nuisance_config().ablations[0].model_dump(mode="json")] * 4,
        })


def test_wrong_instrument_asimov_fit_has_exact_nominal_ablation_and_retains_sets() -> None:
    snapshot, instrument, screen_config, screen = _synthetic_screen_inputs()
    result = evaluate_m1_wrong_instrument_bias(
        snapshot, screen, screen_config, instrument, _robustness_config(),
        _bias_config(), nominal_screen_config_file_sha256="sha256:" + "1" * 64,
        robustness_config_file_sha256="sha256:" + "3" * 64,
    )
    assert result.status == "evaluated"
    assert len(result.variants) == 3
    assert all(len(variant.set_records) == 2 for variant in result.variants)
    assert all(
        record.status == "success"
        for variant in result.variants for record in variant.set_records
    )
    assert all(
        record.selected_transition_ids == screen.set_records[index].selected_transition_ids
        for variant in result.variants
        for index, record in enumerate(variant.set_records)
    )
    assert all(
        abs(record.log_excitation_temperature_bias) < 1e-7
        and record.weighted_rms_residual < 1e-7
        for record in result.variants[0].set_records
    )
    assert any(
        abs(record.log_excitation_temperature_bias) > 1e-5
        for record in result.variants[1].set_records
    )
    assert any(
        abs(record.log_intrinsic_gaussian_sigma_bias) > 1e-5
        for record in result.variants[2].set_records
    )
    assert result.source_records == snapshot.sources
    assert result.scientific_use_status == "not_authorized"


def test_wrong_instrument_bias_preserves_failed_fit_windows_and_rejects_stale_hash() -> None:
    snapshot, instrument, screen_config, screen = _synthetic_screen_inputs()
    result = evaluate_m1_wrong_instrument_bias(
        snapshot, screen, screen_config, instrument, _robustness_config(),
        _bias_config(minimum_fit_pixels=10_000),
        nominal_screen_config_file_sha256="sha256:" + "1" * 64,
        robustness_config_file_sha256="sha256:" + "3" * 64,
    )
    assert result.status == "incomplete"
    assert len(result.variants) == 3
    assert all(
        record.status == "insufficient_information"
        and record.reason_code == "too_few_fit_pixels"
        and record.log_excitation_temperature_bias is None
        for variant in result.variants for record in variant.set_records
    )
    with pytest.raises(ValueError, match="robustness config hash"):
        evaluate_m1_wrong_instrument_bias(
            snapshot, screen, screen_config, instrument, _robustness_config(),
            _bias_config(), nominal_screen_config_file_sha256="sha256:" + "1" * 64,
            robustness_config_file_sha256="sha256:" + "4" * 64,
        )


def test_wrong_instrument_bias_retains_rank_deficient_optimizer_outputs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    snapshot, instrument, screen_config, screen = _synthetic_screen_inputs()

    def rank_deficient_fit(*args, **kwargs):  # type: ignore[no-untyped-def]
        return replace(fit_wls(*args, **kwargs), covariance=None)

    monkeypatch.setattr(bias_module, "fit_wls", rank_deficient_fit)
    result = evaluate_m1_wrong_instrument_bias(
        snapshot, screen, screen_config, instrument, _robustness_config(),
        _bias_config(), nominal_screen_config_file_sha256="sha256:" + "1" * 64,
        robustness_config_file_sha256="sha256:" + "3" * 64,
    )
    assert result.status == "incomplete"
    assert all(
        record.status == "rank_deficient"
        and record.reason_code == "fit_rank_below_three"
        and record.log_excitation_temperature_bias is None
        for variant in result.variants for record in variant.set_records
    )


def test_zero_tilt_is_exact_ablation_and_perturbed_curves_stay_positive() -> None:
    _, instrument, screen_config, _ = _synthetic_screen_inputs()
    nominal, response, ilsf = _robustness_config().variants
    assert make_tilted_instrument_assumption(
        instrument, nominal,
        coverage_min_m=screen_config.coverage_min_nm * 1e-9,
        coverage_max_m=screen_config.coverage_max_nm * 1e-9,
    ) is instrument
    response_model = make_tilted_instrument_assumption(
        instrument, response,
        coverage_min_m=screen_config.coverage_min_nm * 1e-9,
        coverage_max_m=screen_config.coverage_max_nm * 1e-9,
    )
    ilsf_model = make_tilted_instrument_assumption(
        instrument, ilsf,
        coverage_min_m=screen_config.coverage_min_nm * 1e-9,
        coverage_max_m=screen_config.coverage_max_nm * 1e-9,
    )
    assert np.min(response_model.response) > 0.0
    assert np.min(ilsf_model.ilsf_fwhm_m) > 0.0
    assert np.interp(650e-9, response_model.response_wavelength_m,
                     response_model.response) == pytest.approx(0.9)
    assert np.interp(800e-9, response_model.response_wavelength_m,
                     response_model.response) == pytest.approx(1.1)
    assert np.interp(650e-9, ilsf_model.ilsf_wavelength_m,
                     ilsf_model.ilsf_fwhm_m) == pytest.approx(0.4e-9)
    assert np.interp(800e-9, ilsf_model.ilsf_wavelength_m,
                     ilsf_model.ilsf_fwhm_m) == pytest.approx(0.6e-9)


def test_cpu_fisher_retains_every_response_and_ilsf_variant_without_reselection() -> None:
    snapshot, instrument, screen_config, screen = _synthetic_screen_inputs()
    result = evaluate_m1_line_set_instrument_robustness(
        snapshot, screen, screen_config, instrument, _robustness_config(),
        nominal_screen_config_file_sha256="sha256:" + "1" * 64,
    )
    assert result.status == "evaluated"
    assert [variant.variant_id for variant in result.variants] == [
        "nominal", "response_plus", "ilsf_plus",
    ]
    assert all(len(variant.set_records) == 2 for variant in result.variants)
    assert all(
        record.status == "success"
        for variant in result.variants for record in variant.set_records
    )
    assert all(
        variant.set_records[0].selected_transition_ids ==
        screen.set_records[0].selected_transition_ids
        for variant in result.variants
    )
    assert all(
        variant.set_records[1].selected_transition_ids ==
        screen.set_records[1].selected_transition_ids
        for variant in result.variants
    )
    assert result.variants[0].sigma_ln_excitation_temperature_ratio is not None
    assert result.variants[0].sigma_ln_excitation_temperature_ratio < 1.0
    for cpu_record, fast_record in zip(
        result.variants[0].set_records, screen.set_records, strict=True
    ):
        assert fast_record.fisher_point is not None
        fast_sigma = fast_record.fisher_point.sigma_ln_excitation_temperature
        assert fast_sigma is not None
        assert cpu_record.sigma_ln_excitation_temperature is not None
        assert abs(cpu_record.sigma_ln_excitation_temperature / fast_sigma - 1.0) < 1e-3
    assert result.variants[1].set_records[0].sigma_ln_excitation_temperature != (
        result.variants[0].set_records[0].sigma_ln_excitation_temperature
    )
    assert result.variants[2].set_records[0].sigma_ln_intrinsic_gaussian_sigma != (
        result.variants[0].set_records[0].sigma_ln_intrinsic_gaussian_sigma
    )
    assert result.source_records == snapshot.sources
    assert result.scientific_use_status == "not_authorized"


def test_failed_fit_pixel_variants_remain_reason_coded() -> None:
    snapshot, instrument, screen_config, screen = _synthetic_screen_inputs()
    result = evaluate_m1_line_set_instrument_robustness(
        snapshot, screen, screen_config, instrument,
        _robustness_config(minimum_fit_pixels=10_000),
        nominal_screen_config_file_sha256="sha256:" + "1" * 64,
    )
    assert result.status == "incomplete"
    assert len(result.variants) == 3
    assert all(len(variant.set_records) == 2 for variant in result.variants)
    assert all(
        record.status == "insufficient_information"
        and record.reason_code == "too_few_fit_pixels"
        for variant in result.variants for record in variant.set_records
    )
    assert all(variant.sigma_ln_excitation_temperature_ratio is None
               for variant in result.variants)


def test_robustness_config_rejects_duplicate_or_unbounded_variants_and_wrong_binding() -> None:
    snapshot, instrument, screen_config, screen = _synthetic_screen_inputs()
    config = _robustness_config()
    with pytest.raises(ValueError, match="nominal screen config hash"):
        evaluate_m1_line_set_instrument_robustness(
            snapshot, screen, screen_config, instrument, config,
            nominal_screen_config_file_sha256="sha256:" + "2" * 64,
        )
    with pytest.raises(ValueError, match="nominal zero-tilt"):
        M1InstrumentRobustnessConfig.model_validate({
            **config.model_dump(mode="json"),
            "variants": [
                {"variant_id": "response_only",
                 "response_tilt_fraction": 0.1,
                 "ilsf_fwhm_tilt_fraction": 0.0},
                {"variant_id": "ilsf_only",
                 "response_tilt_fraction": 0.0,
                 "ilsf_fwhm_tilt_fraction": 0.2},
            ],
        })
    with pytest.raises(ValueError, match="greater than or equal to -0.5"):
        M1InstrumentTiltVariant(
            variant_id="invalid", response_tilt_fraction=-0.8,
            ilsf_fwhm_tilt_fraction=0.0,
        )
    with pytest.raises(ValueError, match="variant IDs must be unique"):
        M1InstrumentRobustnessConfig.model_validate({
            **config.model_dump(mode="json"),
            "variants": [config.variants[0].model_dump(mode="json")] * 2,
        })
    with pytest.raises(ValueError, match="baseline and alternative order"):
        evaluate_m1_line_set_instrument_robustness(
            snapshot, replace(screen, set_records=screen.set_records[::-1]),
            screen_config, instrument, config,
            nominal_screen_config_file_sha256="sha256:" + "1" * 64,
        )


def test_cli_runs_test_only_robustness_and_refuses_stale_screen_binding(
    tmp_path: Path,
) -> None:
    snapshot, _, screen_config, _ = _synthetic_screen_inputs()
    atomic_path = tmp_path / "atomic-test-only.yaml"
    screen_path = tmp_path / "screen-test-only.yaml"
    robustness_path = tmp_path / "robustness-test-only.yaml"
    bias_path = tmp_path / "bias-test-only.yaml"
    nuisance_path = tmp_path / "nuisance-test-only.yaml"
    selection_path = tmp_path / "selection-test-only.yaml"
    instrument_path = tmp_path / "instrument-test-only.yaml"
    atomic_payload = snapshot.model_dump(mode="json")
    for transition in atomic_payload["transitions"]:
        transition["observed_wavelength_nm"] = transition["wavelength_nm"]
    atomic_path.write_text(yaml.safe_dump(atomic_payload), encoding="utf-8")
    screen_path.write_text(
        yaml.safe_dump(screen_config.model_dump(mode="json")), encoding="utf-8"
    )
    robustness_payload = _robustness_config().model_dump(mode="json")
    robustness_payload["nominal_screen_config_file_sha256"] = file_sha256(screen_path)
    robustness_path.write_text(yaml.safe_dump(robustness_payload), encoding="utf-8")
    selection_path.write_text(yaml.safe_dump({
        "schema_version": "1.0.0", "selection_id": "synthetic-baseline-test-only",
        "source_snapshot_id": snapshot.snapshot_id,
        "review_status": "synthetic_test_only", "nominal_ilsf_fwhm_nm": 0.5,
        "minimum_separation_fwhm": 2.0,
        "lines": [
            {"observed_wavelength_nm": wavelength_nm,
             "role": "synthetic-test", "rationale": "test only"}
            for wavelength_nm in (700.0, 750.0)
        ],
    }), encoding="utf-8")
    instrument_path.write_text(yaml.safe_dump({
        "schema_version": "1.0.0", "model_id": "synthetic-robustness-cli-test-only",
        "simulation_assumption_only": True, "wavelength_medium": "air",
        "wavelength_min_nm": 650.0, "wavelength_max_nm": 800.0,
        "pixel_count": 600, "ilsf_wavelength_nm": [650.0, 800.0],
        "ilsf_fwhm_nm": [0.5, 0.5], "ilsf_lorentz_fraction": [0.0, 0.0],
        "response_wavelength_nm": [650.0, 800.0],
        "relative_response": [1.0, 1.0], "exposure_s": 0.1,
        "conversion_counts_m2_sr_per_joule": 1e8,
        "dark_rate_counts_s": 0.0, "read_noise_std_counts": 3.0,
        "full_well_counts": 1e6, "adc_bits": 16,
        "nonlinearity_curvature": 0.0,
    }), encoding="utf-8")
    paths = [str(path) for path in (
        screen_path, robustness_path, atomic_path, selection_path, instrument_path
    )]
    result = CliRunner().invoke(app, ["model", "test-m1-line-robustness", *paths])
    assert result.exit_code == 0, result.output
    assert "status: evaluated; simulation assumptions only" in result.output
    assert "response_plus: baseline success; alternative success" in result.output
    assert "ilsf_plus: baseline success; alternative success" in result.output
    assert "scientific or experimental winner: not evaluated" in result.output
    assert "robustness config file hash: sha256:" in result.output
    nuisance_payload = _nuisance_config().model_dump(mode="json")
    nuisance_payload["nominal_screen_config_file_sha256"] = file_sha256(screen_path)
    nuisance_payload["robustness_config_file_sha256"] = file_sha256(robustness_path)
    nuisance_path.write_text(yaml.safe_dump(nuisance_payload), encoding="utf-8")
    nuisance_paths = [str(path) for path in (
        screen_path, robustness_path, nuisance_path, atomic_path,
        selection_path, instrument_path,
    )]
    nuisance_result = CliRunner().invoke(app, [
        "model", "audit-m1-instrument-nuisance", *nuisance_paths,
    ])
    assert nuisance_result.exit_code == 0, nuisance_result.output
    assert "status: evaluated; no calibration prior" in nuisance_result.output
    assert "fixed_instrument: baseline success; alternative success" in nuisance_result.output
    assert "both_free: baseline success; alternative success" in nuisance_result.output
    assert "scientific use: not_authorized" in nuisance_result.output
    nuisance_payload["robustness_config_file_sha256"] = "sha256:" + "4" * 64
    nuisance_path.write_text(yaml.safe_dump(nuisance_payload), encoding="utf-8")
    nuisance_blocked = CliRunner().invoke(app, [
        "model", "audit-m1-instrument-nuisance", *nuisance_paths,
    ])
    assert nuisance_blocked.exit_code == 1
    assert "robustness config hash" in nuisance_blocked.output
    bias_payload = _bias_config().model_dump(mode="json")
    bias_payload["nominal_screen_config_file_sha256"] = file_sha256(screen_path)
    bias_payload["robustness_config_file_sha256"] = file_sha256(robustness_path)
    bias_path.write_text(yaml.safe_dump(bias_payload), encoding="utf-8")
    bias_paths = [str(path) for path in (
        screen_path, robustness_path, bias_path, atomic_path,
        selection_path, instrument_path,
    )]
    bias_result = CliRunner().invoke(app, [
        "model", "test-m1-calibration-bias", *bias_paths,
    ])
    assert bias_result.exit_code == 0, bias_result.output
    assert "status: evaluated; synthetic model mismatch only" in bias_result.output
    assert "nominal: baseline success; alternative success" in bias_result.output
    assert "response_plus: baseline success; alternative success" in bias_result.output
    assert "scientific use: not_authorized" in bias_result.output
    bias_payload["robustness_config_file_sha256"] = "sha256:" + "4" * 64
    bias_path.write_text(yaml.safe_dump(bias_payload), encoding="utf-8")
    bias_blocked = CliRunner().invoke(app, [
        "model", "test-m1-calibration-bias", *bias_paths,
    ])
    assert bias_blocked.exit_code == 1
    assert "robustness config hash" in bias_blocked.output
    robustness_payload["nominal_screen_config_file_sha256"] = "sha256:" + "2" * 64
    robustness_path.write_text(yaml.safe_dump(robustness_payload), encoding="utf-8")
    blocked = CliRunner().invoke(app, ["model", "test-m1-line-robustness", *paths])
    assert blocked.exit_code == 1
    assert "nominal screen config hash" in blocked.output
