from __future__ import annotations

from dataclasses import replace
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from arspectwin.instrument import GeneralSpectrometerModel
from arspectwin.kinetics import (
    CRProcessControl,
    CRStateRecord,
    ElectronImpactProcessRecord,
    ElectronImpactProcessType,
    RateCoefficientSnapshot,
    ReducedCRTopology,
    simulate_reduced_cr,
    validate_reduced_cr_topology,
)
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.simulate import (
    M2ForwardStressPolicy,
    M2SolverStressConfig,
    M2StressVariantConfig,
    load_m2_solver_stress_config,
    run_m2_forward_stress_audit,
    run_m2_solver_stress_audit,
    simulate_m2_observation,
    write_m2_forward_stress_audit,
    write_m2_solver_stress_audit,
)


def _atomic_snapshot() -> AtomicSnapshot:
    source = SourceRecord(
        source_id="synthetic-test-source",
        source_version="test-only",
        access_date=date(2026, 9, 11),
        source_hash="sha256:" + "0" * 64,
        license_status=LicenseStatus.REVIEWED,
    )
    levels = (
        AtomicLevel(
            level_id="4s",
            species="synthetic Ar-like test system",
            display_name="synthetic 4s",
            energy_eV=1.0,
            degeneracy=3,
            source_id=source.source_id,
            configuration="synthetic.4s",
        ),
        AtomicLevel(
            level_id="4p",
            species="synthetic Ar-like test system",
            display_name="synthetic 4p",
            energy_eV=2.0,
            degeneracy=5,
            source_id=source.source_id,
            configuration="synthetic.4p",
        ),
    )
    transition = Transition(
        transition_id="4p-to-4s",
        upper_level_id="4p",
        lower_level_id="4s",
        wavelength_nm=1000.0,
        wavelength_medium=WavelengthMedium.VACUUM,
        einstein_a_s=4.0,
        source_id=source.source_id,
    )
    return AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="synthetic-atomic",
        sources=(source,),
        levels=levels,
        transitions=(transition,),
    )


def _topology() -> ReducedCRTopology:
    return ReducedCRTopology(
        schema_version="1.0.0",
        model_id="synthetic-3-state-cr",
        review_status="synthetic_test_only",
        atomic_snapshot_id="synthetic-atomic",
        atomic_snapshot_sha256="1" * 64,
        states=(
            CRStateRecord(state_id="ground", role="ground_reservoir"),
            CRStateRecord(state_id="4s", role="4s", atomic_level_id="4s"),
            CRStateRecord(state_id="4p", role="4p", atomic_level_id="4p"),
        ),
        process_controls=(
            CRProcessControl(process_group="ground_to_4s", enabled_by_default=True, required=True),
            CRProcessControl(process_group="ground_to_4p", enabled_by_default=True, required=True),
            CRProcessControl(process_group="stepwise_4s_to_4p", enabled_by_default=True),
            CRProcessControl(
                process_group="electron_relaxation", enabled_by_default=True, required=True
            ),
            CRProcessControl(
                process_group="radiative_4p_to_4s", enabled_by_default=True, required=True
            ),
        ),
    )


def _rates() -> RateCoefficientSnapshot:
    def process(
        process_id: str,
        source: str,
        target: str,
        group: str,
        coefficient: float,
        process_type: ElectronImpactProcessType = ElectronImpactProcessType.EXCITATION,
    ) -> ElectronImpactProcessRecord:
        return ElectronImpactProcessRecord(
            process_id=process_id,
            from_state=source,
            to_state=target,
            process_type=process_type,
            process_group=group,
            threshold_eV=0.0,
            rate_coefficient_m3_s=(coefficient, coefficient),
            cross_section_reference="synthetic-test-process",
        )

    return RateCoefficientSnapshot(
        schema_version="1.0.0",
        snapshot_id="synthetic-rates",
        source_database="synthetic-test-source",
        contributor_database="synthetic-test-contributor",
        retrieval_date=date(2026, 9, 11),
        redistribution_allowed=False,
        cross_section_sha256="2" * 64,
        boltzmann_solver="synthetic-test-solver",
        boltzmann_solver_version="test-only",
        solver_input_sha256="3" * 64,
        solver_output_sha256="4" * 64,
        eedf_model="synthetic-test-eedf",
        gas_temperature_K=300.0,
        gas_composition={"synthetic-Ar": 1.0},
        reduced_field_Td=(1.0, 10.0),
        processes=(
            process("g-s", "ground", "4s", "ground_to_4s", 2.0),
            process("g-p", "ground", "4p", "ground_to_4p", 1.0),
            process("s-p", "4s", "4p", "stepwise_4s_to_4p", 3.0),
            process(
                "s-g",
                "4s",
                "ground",
                "electron_relaxation",
                1.0,
                ElectronImpactProcessType.DEEXCITATION,
            ),
        ),
    )


def test_reduced_cr_conserves_density_is_nonnegative_and_supports_ablation() -> None:
    atomic = _atomic_snapshot()
    topology = _topology()
    validate_reduced_cr_topology(topology, atomic, "sha256:" + "1" * 64)

    complete = simulate_reduced_cr(
        topology,
        atomic,
        _rates(),
        reduced_field_Td=1.0,
        electron_density_m3=1.0,
        total_argon_density_m3=1.0,
    )
    ablated = simulate_reduced_cr(
        topology,
        atomic,
        _rates(),
        reduced_field_Td=1.0,
        electron_density_m3=1.0,
        total_argon_density_m3=1.0,
        process_overrides={"stepwise_4s_to_4p": False},
    )

    scaled = simulate_reduced_cr(
        topology,
        atomic,
        _rates(),
        reduced_field_Td=1.0,
        electron_density_m3=1.0,
        total_argon_density_m3=1.0,
        rate_scale_by_process_id={"s-p": 1.1},
    )
    assert scaled.rate_scale_by_process_id == (("s-p", 1.1),)
    assert scaled.population_by_state["4p"] > complete.population_by_state["4p"]

    assert np.all(complete.solution.population_m3 >= 0.0)
    assert complete.solution.population_m3.sum() == pytest.approx(1.0)
    assert complete.solution.relative_residual < 1e-12
    assert complete.population_by_state["4p"] > ablated.population_by_state["4p"]
    assert "s-p" in ablated.disabled_process_ids
    assert "s-p" not in ablated.active_process_ids


def test_topology_rejects_atomic_hash_mismatch() -> None:
    with pytest.raises(ValueError, match="hash"):
        validate_reduced_cr_topology(_topology(), _atomic_snapshot(), "sha256:" + "9" * 64)


def test_reduced_cr_rejects_missing_required_process_group() -> None:
    rates = _rates().model_copy(update={"processes": _rates().processes[1:]})
    with pytest.raises(ValueError, match="ground_to_4s"):
        simulate_reduced_cr(
            _topology(),
            _atomic_snapshot(),
            rates,
            reduced_field_Td=1.0,
            electron_density_m3=1.0,
            total_argon_density_m3=1.0,
        )


def test_reduced_cr_rejects_open_loss_in_density_constrained_model() -> None:
    open_loss = _rates().processes[0].model_copy(
        update={
            "process_id": "ionization-loss",
            "to_state": None,
            "process_type": ElectronImpactProcessType.IONIZATION,
        }
    )
    rates = _rates().model_copy(update={"processes": (*_rates().processes, open_loss)})
    with pytest.raises(ValueError, match="open loss"):
        simulate_reduced_cr(
            _topology(),
            _atomic_snapshot(),
            rates,
            reduced_field_Td=1.0,
            electron_density_m3=1.0,
            total_argon_density_m3=1.0,
        )


def test_m2_solver_stress_grid_retains_all_conditions_and_switch_ablations(
    tmp_path: Path,
) -> None:
    path = (
        Path(__file__).parents[1]
        / "configs"
        / "simulate"
        / "synthetic_m2_solver_stress_v0.1.0.yaml"
    )
    loaded = load_m2_solver_stress_config(path)
    audit = run_m2_solver_stress_audit(
        loaded,
        topology=_topology(),
        atomic_snapshot=_atomic_snapshot(),
        rate_snapshot=_rates(),
    )
    assert loaded.file_sha256.startswith("sha256:")
    assert audit.status == "passed"
    assert len(audit.records) == 54
    assert [record.attempt_index for record in audit.records] == list(range(54))
    assert all(record.status == "success" for record in audit.records)
    assert all(record.minimum_population_m3 is not None for record in audit.records)
    assert all(record.relative_density_error is not None for record in audit.records)
    ablated = [
        record for record in audit.records
        if record.variant_id == "no_stepwise_4s_to_4p"
    ]
    assert len(ablated) == 27
    assert all("s-p" in record.disabled_process_ids for record in ablated)
    by_condition: dict[tuple[float, float, float], dict[str, float]] = {}
    for record in audit.records:
        key = (
            record.reduced_field_Td,
            record.electron_density_m3,
            record.total_argon_density_m3,
        )
        assert record.tracked_state_population_fraction is not None
        by_condition.setdefault(key, {})[record.variant_id] = (
            record.tracked_state_population_fraction
        )
    assert all(
        variants["baseline"] > variants["no_stepwise_4s_to_4p"]
        for variants in by_condition.values()
    )
    assert audit.manifest_record()["config_file_sha256"] == loaded.file_sha256
    report_path = tmp_path / "m2-stress.json"
    write_m2_solver_stress_audit(audit, report_path)
    assert report_path.is_file()
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m2_solver_stress_audit(audit, report_path)


def test_m2_solver_stress_audit_retains_model_failures_without_dropping_grid_rows() -> None:
    config = M2SolverStressConfig(
        schema_version="1.0.0",
        audit_id="synthetic-m2-failure-retention-test-only",
        validation_status="synthetic_software_test_only",
        reduced_field_Td=(1.0, 10.0),
        electron_density_m3=(1.0,),
        total_argon_density_m3=(1.0,),
        tracked_state_id="4p",
        maximum_relative_residual=1e-12,
        maximum_density_relative_error=1e-12,
        maximum_condition_number=1e16,
        variants=(
            M2StressVariantConfig(variant_id="baseline"),
            M2StressVariantConfig(
                variant_id="unknown-switch",
                process_overrides={"not_a_process_group": False},
            ),
        ),
    )
    audit = run_m2_solver_stress_audit(
        config,
        topology=_topology(),
        atomic_snapshot=_atomic_snapshot(),
        rate_snapshot=_rates(),
    )
    assert audit.status == "failed"
    assert len(audit.records) == 4
    assert [record.attempt_index for record in audit.records] == [0, 1, 2, 3]
    failures = [record for record in audit.records if record.status == "model_failed"]
    assert len(failures) == 2
    assert all(record.reason_code == "simulation_error" for record in failures)
    assert all("unknown process-control" in record.error_message for record in failures)


def _synthetic_forward_instrument() -> GeneralSpectrometerModel:
    return GeneralSpectrometerModel(
        model_id="synthetic-m2-forward-stress-instrument-test-only",
        wavelength_medium=WavelengthMedium.VACUUM,
        pixel_edges_m=np.linspace(998e-9, 1002e-9, 17),
        ilsf_wavelength_m=np.array([997.5e-9, 1002.5e-9]),
        ilsf_fwhm_m=np.array([0.1e-9, 0.1e-9]),
        ilsf_lorentz_fraction=np.zeros(2),
        response_wavelength_m=np.array([997.5e-9, 1002.5e-9]),
        response=np.ones(2),
        exposure_s=1.0,
        conversion_counts_m2_sr_per_joule=1e8,
        dark_rate_counts_s=0.0,
        read_noise_std_counts=0.0,
        full_well_counts=1e9,
        adc_bits=24,
        curve_out_of_bounds_policy="error",
    )


def _synthetic_forward_policy() -> M2ForwardStressPolicy:
    return M2ForwardStressPolicy(
        policy_id="synthetic-m2-forward-stress-test-only",
        validation_status="synthetic_software_test_only",
        maximum_relative_residual=1e-12,
        maximum_density_relative_error=1e-12,
        maximum_condition_number=1e16,
        maximum_saturated_pixel_count=0,
        maximum_signal_to_line_radiance_relative_difference=1e-3,
    )


def test_m2_full_forward_stress_retains_54_pixel_results_and_ablation(tmp_path: Path) -> None:
    config_path = (
        Path(__file__).parents[1]
        / "configs"
        / "simulate"
        / "synthetic_m2_solver_stress_v0.1.0.yaml"
    )
    loaded = load_m2_solver_stress_config(config_path)
    policy = _synthetic_forward_policy()
    audit = run_m2_forward_stress_audit(
        loaded,
        policy=policy,
        topology=_topology(),
        atomic_snapshot=_atomic_snapshot(),
        transitions=_atomic_snapshot().transitions,
        rate_snapshot=_rates(),
        instrument=_synthetic_forward_instrument(),
        source_wavelength_m=np.linspace(997.5e-9, 1002.5e-9, 1001),
        line_of_sight_m=0.1,
        gaussian_sigma_m=0.02e-9,
        lorentz_hwhm_m=0.0,
    )
    assert audit.status == "passed"
    assert len(audit.records) == 54
    assert len(audit.pixel_centers_m) == 16
    assert [record.attempt_index for record in audit.records] == list(range(54))
    assert all(record.status == "success" for record in audit.records)
    assert all(record.pixel_count == 16 for record in audit.records)
    assert all(record.expected_signal_counts_sum is not None for record in audit.records)
    assert all(record.expected_linear_counts is not None for record in audit.records)
    assert all(
        len(record.expected_linear_counts) == 16
        for record in audit.records
        if record.expected_linear_counts is not None
    )
    assert all(record.detector_counts is not None for record in audit.records)
    assert all(record.saturated_mask == (False,) * 16 for record in audit.records)
    assert all(record.failed_stage is None for record in audit.records)
    assert all(record.saturated_pixel_count == 0 for record in audit.records)
    paired: dict[tuple[float, float, float], dict[str, float]] = {}
    for record in audit.records:
        assert record.expected_signal_counts_sum is not None
        key = (
            record.reduced_field_Td,
            record.electron_density_m3,
            record.total_argon_density_m3,
        )
        paired.setdefault(key, {})[record.variant_id] = record.expected_signal_counts_sum
    assert all(
        values["baseline"] > values["no_stepwise_4s_to_4p"]
        for values in paired.values()
    )
    path = tmp_path / "forward-stress.json"
    write_m2_forward_stress_audit(audit, path)
    assert path.is_file()
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m2_forward_stress_audit(audit, path)


def test_m2_full_forward_stress_retains_instrument_failures_and_later_attempts() -> None:
    config = M2SolverStressConfig(
        schema_version="1.0.0",
        audit_id="synthetic-m2-forward-failures-test-only",
        validation_status="synthetic_software_test_only",
        reduced_field_Td=(1.0, 10.0),
        electron_density_m3=(1.0,),
        total_argon_density_m3=(1.0,),
        tracked_state_id="4p",
        maximum_relative_residual=1e-12,
        maximum_density_relative_error=1e-12,
        maximum_condition_number=1e16,
        variants=(M2StressVariantConfig(variant_id="baseline"),),
    )
    audit = run_m2_forward_stress_audit(
        config,
        policy=_synthetic_forward_policy(),
        topology=_topology(),
        atomic_snapshot=_atomic_snapshot(),
        transitions=_atomic_snapshot().transitions,
        rate_snapshot=_rates(),
        instrument=_synthetic_forward_instrument(),
        source_wavelength_m=np.linspace(997e-9, 1003e-9, 1001),
        line_of_sight_m=0.1,
        gaussian_sigma_m=0.02e-9,
        lorentz_hwhm_m=0.0,
    )
    assert audit.status == "failed"
    assert [record.attempt_index for record in audit.records] == [0, 1]
    assert all(record.status == "model_failed" for record in audit.records)
    assert all(record.failed_stage == "instrument" for record in audit.records)
    assert all(record.reason_code == "instrument_simulation_error" for record in audit.records)
    assert all(record.integrated_line_radiance_W_m2_sr is not None for record in audit.records)
    assert all(record.expected_linear_counts is None for record in audit.records)


def test_m2_full_forward_stress_retains_saturation_qc_failure() -> None:
    config = M2SolverStressConfig(
        schema_version="1.0.0",
        audit_id="synthetic-m2-forward-qc-test-only",
        validation_status="synthetic_software_test_only",
        reduced_field_Td=(1.0,),
        electron_density_m3=(1.0,),
        total_argon_density_m3=(1e20,),
        tracked_state_id="4p",
        maximum_relative_residual=1e-12,
        maximum_density_relative_error=1e-12,
        maximum_condition_number=1e16,
        variants=(M2StressVariantConfig(variant_id="baseline"),),
    )
    audit = run_m2_forward_stress_audit(
        config,
        policy=_synthetic_forward_policy(),
        topology=_topology(),
        atomic_snapshot=_atomic_snapshot(),
        transitions=_atomic_snapshot().transitions,
        rate_snapshot=_rates(),
        instrument=replace(_synthetic_forward_instrument(), full_well_counts=1.0),
        source_wavelength_m=np.linspace(997.5e-9, 1002.5e-9, 1001),
        line_of_sight_m=0.1,
        gaussian_sigma_m=0.02e-9,
        lorentz_hwhm_m=0.0,
    )
    assert audit.status == "failed"
    assert len(audit.records) == 1
    record = audit.records[0]
    assert record.status == "qc_failed"
    assert record.failed_stage == "qc"
    assert "saturation_limit_exceeded" in record.reason_codes
    assert record.saturated_pixel_count is not None
    assert record.saturated_pixel_count > 0
    assert record.expected_linear_counts is not None
    assert record.detector_counts is not None
    assert record.saturated_mask is not None
    assert any(record.saturated_mask)


def test_m2_pipeline_connects_cr_population_to_detector_counts() -> None:
    atomic = _atomic_snapshot()
    instrument = GeneralSpectrometerModel(
        model_id="synthetic-test-instrument",
        wavelength_medium=WavelengthMedium.VACUUM,
        pixel_edges_m=np.linspace(998e-9, 1002e-9, 17),
        ilsf_wavelength_m=np.array([998e-9, 1002e-9]),
        ilsf_fwhm_m=np.array([0.1e-9, 0.1e-9]),
        ilsf_lorentz_fraction=np.zeros(2),
        response_wavelength_m=np.array([998e-9, 1002e-9]),
        response=np.ones(2),
        exposure_s=1.0,
        conversion_counts_m2_sr_per_joule=1e24,
        dark_rate_counts_s=0.0,
        read_noise_std_counts=0.0,
        full_well_counts=1e9,
        adc_bits=24,
        curve_out_of_bounds_policy="constant_endpoint",
    )
    result = simulate_m2_observation(
        topology=_topology(),
        atomic_snapshot=atomic,
        transitions=atomic.transitions,
        rate_snapshot=_rates(),
        instrument=instrument,
        source_wavelength_m=np.linspace(997.5e-9, 1002.5e-9, 5001),
        reduced_field_Td=1.0,
        electron_density_m3=1.0,
        total_argon_density_m3=1e10,
        line_of_sight_m=0.1,
        gaussian_sigma_m=0.02e-9,
        lorentz_hwhm_m=0.0,
        process_overrides={"stepwise_4s_to_4p": False},
    )
    assert result.kinetics.population_by_state["4p"] > 0.0
    assert result.intrinsic.integrated_line_radiance_W_m2_sr[0] > 0.0
    assert np.max(result.observation.counts) > 0.0
    assert "s-p" in result.kinetics.disabled_process_ids


def test_m2_pipeline_rejects_wavelength_medium_mismatch() -> None:
    atomic = _atomic_snapshot()
    instrument = GeneralSpectrometerModel(
        model_id="synthetic-test-instrument",
        wavelength_medium=WavelengthMedium.AIR,
        pixel_edges_m=np.linspace(998e-9, 1002e-9, 5),
        ilsf_wavelength_m=np.array([998e-9, 1002e-9]),
        ilsf_fwhm_m=np.array([0.1e-9, 0.1e-9]),
        ilsf_lorentz_fraction=np.zeros(2),
        response_wavelength_m=np.array([998e-9, 1002e-9]),
        response=np.ones(2),
        exposure_s=1.0,
        conversion_counts_m2_sr_per_joule=1.0,
        dark_rate_counts_s=0.0,
        read_noise_std_counts=0.0,
        full_well_counts=1e9,
        adc_bits=24,
    )
    with pytest.raises(ValueError, match="wavelength medium"):
        simulate_m2_observation(
            topology=_topology(),
            atomic_snapshot=atomic,
            transitions=atomic.transitions,
            rate_snapshot=_rates(),
            instrument=instrument,
            source_wavelength_m=np.linspace(997.5e-9, 1002.5e-9, 1001),
            reduced_field_Td=1.0,
            electron_density_m3=1.0,
            total_argon_density_m3=1.0,
            line_of_sight_m=0.1,
            gaussian_sigma_m=0.02e-9,
            lorentz_hwhm_m=0.0,
        )
