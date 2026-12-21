"""V0.12-C multi-window and multi-band joint spectral diagnosis tests."""

from __future__ import annotations

import dataclasses
import json
from datetime import date

import numpy as np
import pytest

from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticProcess,
    KineticSpecies,
)
from arspectwin.infer.unified_problem import ParameterSpec
from arspectwin.instrument.general import build_generic_silicon_oes_model
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.simulate.coupled_cr_experiment import (
    CoupledCRExperimentSpec,
    make_coupled_cr_observation,
)
from arspectwin.simulate.coupled_cr_forward import CoupledCRPeriod
from arspectwin.simulate.coupled_cr_joint import (
    CoupledCRJointObservationCollection,
    JointObservationMember,
    JointParameterBinding,
    compare_joint_and_single_diagnosis,
    make_joint_inference_problem,
    solve_joint_coupled_cr_inversion,
    validate_joint_diagnosis_archive,
    write_joint_diagnosis_archive,
)
from arspectwin.simulate.coupled_cr_timeline import CoupledCRExposureWindow

_SRC = "synthetic-v012c"


def _dataset() -> AtomicKineticDataset:
    processes = (
        KineticProcess(
            process_id="up1", from_level_id="g", to_level_id="e1", kind="excitation",
            recombination_mechanism=None, quantity="maxwellian_rate", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=(1.0, 2.0, 4.0),
            density_grid_m3=(), values=(1.0e-17, 4.0e-17, 16.0e-17), source_id=_SRC,
        ),
        KineticProcess(
            process_id="up2", from_level_id="g", to_level_id="e2", kind="excitation",
            recombination_mechanism=None, quantity="maxwellian_rate", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=(1.0, 2.0, 4.0),
            density_grid_m3=(), values=(4.0e-17, 8.0e-17, 16.0e-17), source_id=_SRC,
        ),
    )
    return AtomicKineticDataset(
        schema_version="atomic-kinetics/1",
        origin="synthetic",
        species=(KineticSpecies(
            species_id="synthetic-He", element="He", atomic_number=2, charge=0,
        ),),
        snapshot=AtomicSnapshot(
            schema_version="1.0.0",
            snapshot_id="synthetic-v012c",
            sources=(SourceRecord(
                source_id=_SRC, source_version="1", access_date=date(2026, 12, 21),
                source_hash="sha256:" + "c" * 64, license_status=LicenseStatus.REVIEWED,
            ),),
            levels=(
                AtomicLevel(
                    level_id="g", species="synthetic-He", energy_eV=0.0, degeneracy=1,
                    display_name="g", source_id=_SRC,
                ),
                AtomicLevel(
                    level_id="e1", species="synthetic-He", energy_eV=2.0, degeneracy=1,
                    display_name="e1", source_id=_SRC,
                ),
                AtomicLevel(
                    level_id="e2", species="synthetic-He", energy_eV=2.5, degeneracy=1,
                    display_name="e2", source_id=_SRC,
                ),
            ),
            transitions=(
                Transition(
                    transition_id="line1", upper_level_id="e1", lower_level_id="g",
                    wavelength_nm=1239.841984 / 2.0, einstein_a_s=5.0, source_id=_SRC,
                    wavelength_medium=WavelengthMedium.VACUUM,
                ),
                Transition(
                    transition_id="line2", upper_level_id="e2", lower_level_id="g",
                    wavelength_nm=1239.841984 / 2.5, einstein_a_s=10.0, source_id=_SRC,
                    wavelength_medium=WavelengthMedium.VACUUM,
                ),
            ),
        ),
        processes=processes,
    )


def _instrument(wavelength_min_m: float = 300.0e-9, wavelength_max_m: float = 800.0e-9):
    return build_generic_silicon_oes_model(
        exposure_s=1.0,
        conversion_counts_m2_sr_per_joule=1.0e7,
        ilsf_fwhm_m=0.5e-9,
        dark_rate_counts_s=0.5,
        read_noise_std_counts=0.0,
        full_well_counts=1.0e9,
        wavelength_min_m=wavelength_min_m,
        wavelength_max_m=wavelength_max_m,
        pixel_count=32,
        adc_bits=32,
        wavelength_medium=WavelengthMedium.VACUUM,
    )


def _band_instrument(lo: float, hi: float):
    base = _instrument()
    return dataclasses.replace(
        base, pixel_edges_m=np.linspace(lo, hi, 33, dtype=np.float64),
    )


def _steady_spec(
    experiment_id: str, instrument, *, wavelength_medium: WavelengthMedium = (
        WavelengthMedium.VACUUM
    )
) -> CoupledCRExperimentSpec:
    return CoupledCRExperimentSpec(
        experiment_id=experiment_id,
        dataset=_dataset(),
        process_ids=("up1", "up2"),
        radiative_ids=("line1", "line2"),
        mode="steady",
        periods=(CoupledCRPeriod(2.55, 1.25e17, duration_s=0.0),),
        totals_m3=(("He", 1.0e18),),
        boundary="closed",
        wavelength_m=tuple(np.linspace(300.0e-9, 800.0e-9, 1001)),
        wavelength_medium=wavelength_medium,
        line_of_sight_m=0.01,
        gaussian_sigma_m=0.05e-9,
        lorentz_hwhm_m=0.01e-9,
        instrument_model=instrument,
    )


def _transient_spec(
    experiment_id: str, window: CoupledCRExposureWindow, instrument=None,
) -> CoupledCRExperimentSpec:
    return CoupledCRExperimentSpec(
        experiment_id=experiment_id,
        dataset=_dataset(),
        process_ids=("up1", "up2"),
        radiative_ids=("line1", "line2"),
        mode="transient",
        periods=(
            CoupledCRPeriod(2.4, 1.0e17, duration_s=0.2),
            CoupledCRPeriod(2.4, 0.0, duration_s=1.0),
        ),
        initial_population_m3=(1.0e18, 0.0, 0.0),
        boundary="closed",
        wavelength_m=tuple(np.linspace(300.0e-9, 800.0e-9, 1001)),
        wavelength_medium=WavelengthMedium.VACUUM,
        line_of_sight_m=0.01,
        gaussian_sigma_m=0.05e-9,
        lorentz_hwhm_m=0.01e-9,
        instrument_model=_instrument() if instrument is None else instrument,
        exposures=(window,),
        sample_times_s=(0.0, 0.2, 0.8),
    )


def _temperature_spec(*, value: float = 2.3) -> ParameterSpec:
    return ParameterSpec(
        name="electron_temperature_eV", unit="eV", role="free", value=value,
        lower=1.3, upper=3.7, transform="log", scale=1.0,
    )


def _density_spec(*, value: float = 1.0e17) -> ParameterSpec:
    return ParameterSpec(
        name="electron_density_m3", unit="m-3", role="free", value=value,
        lower=2.5e16, upper=4.5e17, transform="log", scale=1.0,
    )


def _member(
    spec, observation_id: str, band: str = "full", *, noisy_seed: int | None = None,
) -> JointObservationMember:
    params = {
        "electron_temperature_eV": spec.periods[0].electron_temperature_eV,
        "electron_density_m3": spec.periods[0].electron_density_m3,
    }
    seed = (
        noisy_seed if noisy_seed is not None
        else 1000 + sum(ord(char) for char in f"{spec.experiment_id}:{observation_id}")
    )
    observation = make_coupled_cr_observation(
        spec, params, observation_id=observation_id, noisy_seed=seed,
        noise_model="synthetic_poisson_variance",
    )
    return JointObservationMember(
        member_id=observation_id, spec=spec, observation=observation, band_label=band,
    )


def test_multiband_joint_recovery_improves_rank_over_single_bands() -> None:
    true_t, true_n = 2.55, 1.25e17
    spec_a = _steady_spec("band-a", _band_instrument(580.0e-9, 660.0e-9))
    spec_b = _steady_spec("band-b", _band_instrument(460.0e-9, 530.0e-9))
    member_a = _member(spec_a, "band-a", "line1-band")
    member_b = _member(spec_b, "band-b", "line2-band")
    collection = CoupledCRJointObservationCollection(
        collection_id="multiband", members=(member_a, member_b),
    )
    bindings = (
        JointParameterBinding(_temperature_spec(), ("band-a", "band-b")),
        JointParameterBinding(_density_spec(), ("band-a", "band-b")),
    )
    comparison = compare_joint_and_single_diagnosis(
        collection, bindings, problem_id="multiband-joint",
        max_evaluations=220, relative_solution_tolerance=1e-4,
    )
    joint = comparison.joint_report
    assert joint.accepted is True
    assert joint.identifiability.is_data_locally_full_rank is True
    assert joint.result.estimated_physical is not None
    assert joint.result.estimated_physical["electron_temperature_eV"] == pytest.approx(
        true_t, rel=5e-2,
    )
    assert joint.result.estimated_physical["electron_density_m3"] == pytest.approx(
        true_n, rel=1.5e-1,
    )
    assert comparison.full_rank_improved_by_joint is False
    assert comparison.identifiability_improved_by_joint is True
    assert joint.identifiability.data_effective_rank == 2
    for member_id in ("band-a", "band-b"):
        single = comparison.single_reports[member_id]
        assert single.accepted is False
        single_rank = comparison.rank_summary["single"][member_id]
        assert single_rank["strong_correlations"]
        joint_condition = comparison.rank_summary["joint"]["condition_number"]
        assert joint_condition is not None
        assert single_rank["condition_number"] is not None
        assert joint_condition < 0.01 * single_rank["condition_number"]
    assert comparison.rank_summary["joint"]["is_data_locally_full_rank"] is True
    assert comparison.rank_summary["joint"]["strong_correlations"] == []
    t_summary = comparison.recovery_summary["electron_temperature_eV"]
    assert t_summary["joint"]["accepted"] is True
    assert t_summary["joint"]["confidence_interval_1sigma"] is not None
    assert "band-a" in t_summary["single"] and "band-b" in t_summary["single"]
    assert joint.temporal_overlap_pairs == ()
    assert joint.evidence_level == "E3" and joint.synthetic_test_only is True
    assert "inverse crime" in joint.inverse_crime_notice.casefold()


def test_multiwindow_shared_and_local_bindings_and_overlap_rules() -> None:
    pulse_spec = _transient_spec("pulse", CoupledCRExposureWindow(0.0, 0.2))
    afterglow_spec = _transient_spec("afterglow", CoupledCRExposureWindow(0.2, 0.8))
    pulse = _member(pulse_spec, "pulse", "pulse-window")
    afterglow = _member(afterglow_spec, "afterglow", "afterglow-window")
    collection = CoupledCRJointObservationCollection(
        collection_id="multiwindow", members=(pulse, afterglow),
    )
    shared_bindings = (
        JointParameterBinding(_temperature_spec(), ("pulse", "afterglow")),
        JointParameterBinding(_density_spec(), ("pulse", "afterglow")),
    )
    report = solve_joint_coupled_cr_inversion(
        collection, shared_bindings, problem_id="multiwindow",
        max_evaluations=220, relative_solution_tolerance=1e-4,
    )
    assert report.result.status == "converged"
    assert report.result.estimated_physical is not None
    assert report.result.estimated_physical["electron_temperature_eV"] == pytest.approx(
        2.4, rel=1e-1,
    )
    assert report.observation.source_provenance["joint_collection_id"] == "multiwindow"
    assert report.accepted is True
    assert report.identifiability.is_data_locally_full_rank is True

    # Local binding: second member uses an aliased parameter targeting density.
    local_bindings = (
        JointParameterBinding(_temperature_spec(), ("pulse", "afterglow")),
        JointParameterBinding(
            ParameterSpec(
                name="pulse_density_m3", unit="m-3", role="free", value=1.0e17,
                lower=2.5e16, upper=4.5e17, transform="log", scale=1.0,
            ),
            ("pulse",), target_name="electron_density_m3",
        ),
        JointParameterBinding(
            ParameterSpec(
                name="afterglow_density_m3", unit="m-3", role="fixed", value=1.0e17,
            ),
            ("afterglow",), target_name="electron_density_m3",
        ),
    )
    problem = make_joint_inference_problem(
        collection, local_bindings, problem_id="multiwindow-local",
    )
    assert [item.name for item in problem.parameters] == [
        "electron_temperature_eV", "pulse_density_m3", "afterglow_density_m3",
    ]
    with pytest.raises(ValueError, match="without explicit parameter bindings"):
        make_joint_inference_problem(
            collection,
            (JointParameterBinding(_temperature_spec(), ("pulse",)),),
            problem_id="missing-binding",
        )
    with pytest.raises(ValueError, match="multiple joint parameters target"):
        make_joint_inference_problem(
            collection,
            (
                JointParameterBinding(_temperature_spec(), ("pulse", "afterglow")),
                JointParameterBinding(_density_spec(), ("pulse",)),
                JointParameterBinding(
                    ParameterSpec(
                        name="density_alias", unit="m-3", role="fixed", value=1.0e17,
                    ),
                    ("pulse",), target_name="electron_density_m3",
                ),
            ),
            problem_id="conflict",
        )

    # Overlapping windows are rejected unless explicitly allowed with a caveat.
    overlap_spec = _transient_spec("overlap", CoupledCRExposureWindow(0.1, 0.5))
    overlap = _member(overlap_spec, "overlap", "overlap-window")
    with pytest.raises(ValueError, match="overlapping exposure windows"):
        CoupledCRJointObservationCollection(
            collection_id="overlap-rejected", members=(pulse, overlap),
        )
    allowed = CoupledCRJointObservationCollection(
        collection_id="overlap-allowed", members=(pulse, overlap),
        allow_overlapping_windows=True,
    )
    assert allowed.temporal_overlap_pairs == (("pulse", "overlap"),)
    assert "not automatically" in allowed.temporal_overlap_caveat
    with pytest.raises(ValueError, match="duplicate joint observation"):
        CoupledCRJointObservationCollection(
            collection_id="duplicate",
            members=(
                pulse,
                dataclasses.replace(pulse, member_id="pulse-copy"),
            ),
        )
    renamed_observation = dataclasses.replace(
        pulse.observation, observation_id="pulse-renamed-observation",
    )
    renamed_member = JointObservationMember(
        member_id="pulse-renamed",
        spec=pulse.spec,
        observation=renamed_observation,
        band_label="pulse-window",
    )
    with pytest.raises(ValueError, match="ID rename"):
        CoupledCRJointObservationCollection(
            collection_id="duplicate-by-id-rename",
            members=(pulse, renamed_member),
        )
    assert renamed_observation.digest() != pulse.observation.digest()
    assert pulse.physical_wavelength_range_m == (
        float(pulse.observation.coordinate_edges_m[0]),
        float(pulse.observation.coordinate_edges_m[-1]),
    )
    assert pulse.acquisition_event["window_s"] == (0.0, 0.2)
    assert pulse.acquisition_event["physical_wavelength_range_m"][0] > 0.0
    assert "collection_sha256" in {
        field.name for field in dataclasses.fields(
            CoupledCRJointObservationCollection,
        )
    }


def test_joint_diagnosis_no_improvement_when_single_observations_are_identifiable() -> None:
    spec_a = _steady_spec("full-a", _instrument())
    spec_b = _steady_spec("full-b", _instrument())
    member_a = _member(spec_a, "full-a", "full-a", noisy_seed=301)
    member_b = _member(spec_b, "full-b", "full-b", noisy_seed=302)
    collection = CoupledCRJointObservationCollection(
        collection_id="no-improvement", members=(member_a, member_b),
    )
    bindings = (
        JointParameterBinding(_temperature_spec(), ("full-a", "full-b")),
        JointParameterBinding(_density_spec(), ("full-a", "full-b")),
    )
    comparison = compare_joint_and_single_diagnosis(
        collection, bindings, problem_id="no-improvement",
        max_evaluations=220, relative_solution_tolerance=1e-4,
    )
    assert comparison.joint_report.accepted is True
    assert comparison.joint_report.identifiability.is_data_locally_full_rank is True
    assert all(report.accepted for report in comparison.single_reports.values())
    assert all(
        report.identifiability.is_data_locally_full_rank is True
        for report in comparison.single_reports.values()
    )
    assert comparison.full_rank_improved_by_joint is False
    assert comparison.identifiability_improved_by_joint is False


def test_joint_model_mismatch_is_rejected() -> None:
    spec_a = _steady_spec("band-a", _band_instrument(580.0e-9, 660.0e-9))
    spec_b = _steady_spec("band-b", _band_instrument(460.0e-9, 530.0e-9))
    member_a = _member(spec_a, "band-a", "line1-band")
    member_b = _member(spec_b, "band-b", "line2-band")
    values = np.array(member_b.observation.values, copy=True)
    values[0] += 1.0e6
    bad_observation = dataclasses.replace(
        member_b.observation,
        observation_id="band-b-outlier",
        values=values,
        raw_counts=values,
    )
    bad_member = JointObservationMember(
        member_id="band-b", spec=spec_b, observation=bad_observation, band_label="outlier",
    )
    collection = CoupledCRJointObservationCollection(
        collection_id="mismatch", members=(member_a, bad_member),
    )
    bindings = (
        JointParameterBinding(_temperature_spec(), ("band-a", "band-b")),
        JointParameterBinding(_density_spec(), ("band-a", "band-b")),
    )
    report = solve_joint_coupled_cr_inversion(
        collection, bindings, problem_id="mismatch",
        max_evaluations=180, relative_solution_tolerance=1e-4,
    )
    assert report.accepted is False
    assert report.reliability.verdict == "rejected_unreliable_diagnostic"
    assert report.reliability.rejection_reasons
    assert report.confidence_intervals_1sigma_physical is None


def test_joint_archive_contains_complete_evidence_and_tamper_rejects(
    tmp_path,
) -> None:
    spec = _steady_spec("archive", _instrument())
    member = _member(spec, "archive", "full-band")
    collection = CoupledCRJointObservationCollection(
        collection_id="archive-collection", members=(member,),
    )
    bindings = (
        JointParameterBinding(_temperature_spec(), ("archive",)),
        JointParameterBinding(_density_spec(), ("archive",)),
    )
    comparison = compare_joint_and_single_diagnosis(
        collection, bindings, problem_id="archive-joint",
        max_evaluations=120, relative_solution_tolerance=1e-4,
    )
    manifest_path, manifest_sha = write_joint_diagnosis_archive(
        comparison, tmp_path / "joint-archive",
    )
    assert manifest_sha.startswith("sha256:")
    payload = validate_joint_diagnosis_archive(manifest_path)
    assert payload["status"] == "synthetic_joint_recovery_only"
    assert payload["evidence_level"] == "E3"
    assert payload["experimental_validation"] is False
    assert payload["collection"]["members"][0]["acquisition_event"][
        "physical_wavelength_range_m"
    ][0] > 0.0
    assert payload["bindings"][0]["member_ids"] == ["archive"]
    assert "identifiability" in payload and "uncertainty_budget" in payload
    assert "strong_correlations" in payload["identifiability"]
    assert "rejection_reasons" in payload
    assert "problem" in payload and "result" in payload
    assert payload["observation"]["array_sha256"]
    assert not list((tmp_path / "joint-archive").glob("*.tmp*"))
    with pytest.raises(FileExistsError):
        write_joint_diagnosis_archive(comparison, tmp_path / "joint-archive")
    arrays_path = manifest_path.parent / "joint-diagnosis.npz"
    arrays_path.write_bytes(arrays_path.read_bytes() + b"tamper")
    with pytest.raises(ValueError, match="arrays file hash mismatch"):
        validate_joint_diagnosis_archive(manifest_path)

    manifest_path, _ = write_joint_diagnosis_archive(
        comparison, tmp_path / "joint-archive-json-tamper",
    )
    text = manifest_path.read_text(encoding="utf-8")
    tampered_text = (
        text.replace('"accepted": true', '"accepted": NaN', 1)
        if '"accepted": true' in text else '{"bad": NaN}'
    )
    manifest_path.write_text(tampered_text, encoding="utf-8")
    with pytest.raises(ValueError, match="non-standard JSON"):
        validate_joint_diagnosis_archive(manifest_path)

    manifest_path, _ = write_joint_diagnosis_archive(
        comparison, tmp_path / "joint-archive-tamper",
    )
    original = json.loads(manifest_path.read_text(encoding="utf-8"))

    def _rewrite(mutator) -> None:
        payload = json.loads(json.dumps(original))
        mutator(payload)
        manifest_path.write_text(json.dumps(payload), encoding="utf-8")

    _rewrite(lambda p: p.update({"accepted": False, "rejection_reasons": ["forced"]}))
    with pytest.raises(ValueError, match="disagree with reliability"):
        validate_joint_diagnosis_archive(manifest_path)
    _rewrite(lambda p: p["reliability"].update(
        {"verdict": "rejected_unreliable_diagnostic", "rejection_reasons": []},
    ) or p.update({"accepted": False, "rejection_reasons": []}))
    with pytest.raises(ValueError, match="rejected joint diagnosis"):
        validate_joint_diagnosis_archive(manifest_path)
    _rewrite(lambda p: p.update({"rejection_reasons": [123]}))
    with pytest.raises(ValueError, match="accepted/rejection_reasons"):
        validate_joint_diagnosis_archive(manifest_path)
    _rewrite(lambda p: p.pop("problem"))
    with pytest.raises(ValueError, match="missing section"):
        validate_joint_diagnosis_archive(manifest_path)
    _rewrite(lambda p: p.update({"result": "not-an-object"}))
    with pytest.raises(ValueError, match="evidence sections"):
        validate_joint_diagnosis_archive(manifest_path)
    manifest_path.write_text(
        manifest_path.read_text(encoding="utf-8").replace(
            '"accepted": true', '"accepted": NaN',
        ) if '"accepted": true' in original else '{"bad": NaN}',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="non-standard JSON"):
        validate_joint_diagnosis_archive(manifest_path)
