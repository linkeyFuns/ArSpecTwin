"""V06-01 tests: decoupled Maxwellian M2 and EEDF unified source scenes."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from arspectwin.atomic.lxcat import (
    LXCatCollisionType,
    LXCatCrossSectionProcess,
    MappedGroundExcitation,
)
from arspectwin.instrument.acquisition import ScanAxis, TimeBinSpec
from arspectwin.instrument.config import GeneralSpectrometerConfig
from arspectwin.instrument.sr430 import SR430Configuration, SR430SyntheticCalibration
from arspectwin.kinetics.electron_average import EnergyProbabilityDensity, maxwellian_reference
from arspectwin.kinetics.mixing_4s import Mapped4sMixing
from arspectwin.kinetics.ngfsrdw_stepwise import MappedStepwiseCrossSection
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthKind,
    WavelengthMedium,
)
from arspectwin.simulate.m2_forward import (
    M2EEDFSourceInput,
    M2EEDFSourceResult,
    M2ForwardInput,
    M2SourceInput,
    M2SourceResult,
)
from arspectwin.simulate.scene import (
    SceneSource,
    SceneSpec,
    execute_scene,
    m2_scene_sources,
    observe_scene,
    synthesize_scene,
)
from arspectwin.simulate.scene_observation import (
    ArraySceneAcquisition,
    ArraySceneObservation,
    SR430SceneAcquisition,
    SR430SceneObservation,
)


def _synthetic_15_state_inputs() -> tuple[
    AtomicSnapshot,
    AtomicSnapshot,
    tuple[MappedGroundExcitation, ...],
    tuple[MappedStepwiseCrossSection, ...],
    tuple[Mapped4sMixing, ...],
]:
    src = SourceRecord(
        source_id="syn_cr_v06",
        source_version="1.0",
        access_date=date(2026, 12, 13),
        source_hash="sha256:" + "a" * 64,
        license_status=LicenseStatus.UNKNOWN,
    )
    anchor_states = (
        ("1s5", "4s", 2, 11.54835442),
        ("1s4", "4s", 1, 11.62359272),
        ("1s3", "4s", 0, 11.72316039),
        ("1s2", "4s", 1, 11.82807116),
        ("2p10", "4p", 1, 12.90701530),
        ("2p9", "4p", 3, 13.07571571),
        ("2p8", "4p", 2, 13.09487256),
        ("2p7", "4p", 1, 13.15314387),
        ("2p6", "4p", 2, 13.17177770),
        ("2p5", "4p", 0, 13.27303810),
        ("2p4", "4p", 1, 13.28263902),
        ("2p3", "4p", 2, 13.30222747),
        ("2p2", "4p", 1, 13.32785705),
        ("2p1", "4p", 0, 13.47988682),
    )
    state_meta = {name: (shell, j_val, energy) for name, shell, j_val, energy in anchor_states}
    all_levels = tuple(
        AtomicLevel(
            level_id=f"ar-i-{name}",
            species="Ar I",
            display_name=name,
            energy_eV=energy,
            degeneracy=2 * j_val + 1,
            configuration=f"3s2.3p5.{shell}",
            j_value=str(j_val),
            source_id=src.source_id,
        )
        for name, shell, j_val, energy in anchor_states
    )
    s_levels = list(all_levels[:4])
    p_levels = list(all_levels[4:])

    transitions: list[Transition] = []
    idx = 0
    for p_lvl in p_levels:
        for s_lvl in s_levels[:3]:
            if len(transitions) >= 29:
                break
            idx += 1
            transitions.append(
                Transition(
                    transition_id=f"tr-{idx}",
                    upper_level_id=p_lvl.level_id,
                    lower_level_id=s_lvl.level_id,
                    wavelength_nm=750.0 + idx * 1.5,
                    wavelength_medium=WavelengthMedium.AIR,
                    wavelength_kind=WavelengthKind.OBSERVED,
                    einstein_a_s=2.0e7,
                    source_id=src.source_id,
                )
            )
    atomic = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="syn-m2-atomic-14",
        sources=(src,),
        levels=all_levels,
        transitions=tuple(transitions),
    )

    ground_level = AtomicLevel(
        level_id="ar-i-ground",
        species="Ar I",
        display_name="ground",
        energy_eV=0.0,
        degeneracy=1,
        configuration="3s2.3p6",
        term="1S",
        j_value="0",
        source_id=src.source_id,
    )
    res_levels = (ground_level, s_levels[1], s_levels[3])
    resonance = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="syn-m2-resonance",
        sources=(src,),
        levels=res_levels,
        transitions=(
            Transition(
                transition_id="res-1s4",
                upper_level_id=s_levels[1].level_id,
                lower_level_id="ar-i-ground",
                wavelength_nm=106.666,
                wavelength_medium=WavelengthMedium.VACUUM,
                wavelength_kind=WavelengthKind.OBSERVED,
                einstein_a_s=1.2e8,
                transition_probability_reference="NIST_ASD",
                source_id=src.source_id,
            ),
            Transition(
                transition_id="res-1s2",
                upper_level_id=s_levels[3].level_id,
                lower_level_id="ar-i-ground",
                wavelength_nm=104.822,
                wavelength_medium=WavelengthMedium.VACUUM,
                wavelength_kind=WavelengthKind.OBSERVED,
                einstein_a_s=5.1e8,
                transition_probability_reference="NIST_ASD",
                source_id=src.source_id,
            ),
        ),
    )

    def _xsec(threshold: float, peak: float) -> tuple[tuple[float, ...], tuple[float, ...]]:
        grid = (0.0, threshold, threshold + 2.0, threshold + 10.0, 100.0, 500.0)
        vals = (0.0, 0.0, peak, 0.7 * peak, 0.2 * peak, 0.05 * peak)
        return grid, vals

    def _lxcat_label(name: str) -> str:
        shell, j_val, _ = state_meta[name]
        return f"Ar(3p5 {shell} J={j_val} {name})"

    ground_mapped = tuple(
        MappedGroundExcitation(
            process_id=f"g-{i}",
            atomic_level_id=lvl.level_id,
            process_group="ground_to_4s" if "1s" in lvl.level_id else "ground_to_4p",
            threshold_eV=lvl.energy_eV,
            energy_eV=_xsec(lvl.energy_eV, 1.5e-21)[0],
            cross_section_m2=_xsec(lvl.energy_eV, 1.5e-21)[1],
            lxcat_target=lvl.display_name,
        )
        for i, lvl in enumerate(all_levels)
    )

    stepwise_list: list[MappedStepwiseCrossSection] = []
    for s_lvl in s_levels:
        for p_lvl in p_levels:
            if len(stepwise_list) >= 34:
                break
            gap = p_lvl.energy_eV - s_lvl.energy_eV
            e_grid, s_vals = _xsec(gap, 4.0e-20)
            proc = LXCatCrossSectionProcess(
                process_id=f"sw-{s_lvl.display_name}-{p_lvl.display_name}",
                collision_type=LXCatCollisionType.EXCITATION,
                target=f"{_lxcat_label(s_lvl.display_name)} -> {_lxcat_label(p_lvl.display_name)}",
                threshold_eV=gap,
                energy_eV=e_grid,
                cross_section_m2=s_vals,
                metadata={"COLUMNS": "Energy (eV) | Cross section (m2)"},
            )
            stepwise_list.append(
                MappedStepwiseCrossSection(
                    process=proc,
                    lower_level_id=s_lvl.level_id,
                    upper_level_id=p_lvl.level_id,
                    lower_paschen=s_lvl.display_name,
                    upper_paschen=p_lvl.display_name,
                    atomic_gap_eV=gap,
                    threshold_minus_atomic_gap_eV=0.0,
                    threshold_interval_supported=True,
                )
            )

    mixing_list: list[Mapped4sMixing] = []
    for i in range(len(s_levels)):
        for j in range(i + 1, len(s_levels)):
            lo, hi = s_levels[i], s_levels[j]
            gap = hi.energy_eV - lo.energy_eV
            e_grid, s_vals = _xsec(gap, 8.0e-20)
            proc = LXCatCrossSectionProcess(
                process_id=f"mx-{lo.display_name}-{hi.display_name}",
                collision_type=LXCatCollisionType.EXCITATION,
                target=f"{_lxcat_label(lo.display_name)} -> {_lxcat_label(hi.display_name)}",
                threshold_eV=gap,
                energy_eV=e_grid,
                cross_section_m2=s_vals,
                metadata={"COLUMNS": "Energy (eV) | Cross section (m2)"},
            )
            mixing_list.append(
                Mapped4sMixing(
                    process=proc,
                    lower_level_id=lo.level_id,
                    upper_level_id=hi.level_id,
                    lower_paschen=lo.display_name,
                    upper_paschen=hi.display_name,
                    atomic_gap_eV=gap,
                    threshold_minus_atomic_gap_eV=0.0,
                    threshold_interval_supported=True,
                )
            )

    return atomic, resonance, ground_mapped, tuple(stepwise_list), tuple(mixing_list)


def _array_acq(medium: WavelengthMedium) -> ArraySceneAcquisition:
    return ArraySceneAcquisition(
        instrument=GeneralSpectrometerConfig(
            schema_version="1.0.0",
            model_id="v06-m2-array",
            simulation_assumption_only=True,
            wavelength_medium=medium,
            wavelength_min_nm=750.0,
            wavelength_max_nm=815.0,
            pixel_count=200,
            ilsf_wavelength_nm=(740.0, 820.0),
            ilsf_fwhm_nm=(0.15, 0.15),
            ilsf_lorentz_fraction=(0.0, 0.0),
            response_wavelength_nm=(740.0, 820.0),
            relative_response=(1.0, 1.0),
            exposure_s=0.1,
            conversion_counts_m2_sr_per_joule=2.0e4,
            dark_rate_counts_s=5.0,
            read_noise_std_counts=1.5,
            full_well_counts=1.0e6,
            adc_bits=24,
            nonlinearity_curvature=0.0,
        ),
        random_seed=11,
    )


def _sr430_acq(medium: WavelengthMedium) -> SR430SceneAcquisition:
    cfg = SR430Configuration(
        instrument_id="v06-m2-sr430",
        grating=2,
        entrance_slit_m=50e-6,
        exit_slit_m=100e-6,
        counting_settings_id="v06-pmt",
    )
    cal = SR430SyntheticCalibration(
        configuration=cfg,
        response_axis=ScanAxis(np.array([740.0, 820.0]) * 1e-9, medium),
        quantum_efficiency=(0.25, 0.25),
        collection_etendue_m2_sr=1.0e-13,
        monochromator_passband_m=0.12e-9,
        monochromator_transmission=0.3,
        wavelength_offset_m=0.0,
        dark_rate_counts_s=10.0,
        maximum_linear_rate_counts_s=1.0e7,
    )
    return SR430SceneAcquisition(
        setpoints=ScanAxis(np.array([751.5, 753.0, 754.5]) * 1e-9, medium),
        time_bins=TimeBinSpec(0.01, 5, time_zero_s=0.0),
        acquired_windows=(4, 4, 4),
        configuration=cfg,
        calibration=cal,
        synthetic_test_only=True,
        random_seed=13,
    )


def test_m2_maxwellian_source_decoupled_to_array_and_sr430(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    atomic, resonance, ground, stepwise, mixing = _synthetic_15_state_inputs()
    source_in = M2SourceInput(
        atomic=atomic,
        resonance=resonance,
        resonance_1s4_id="ar-i-1s4",
        resonance_1s2_id="ar-i-1s2",
        ground_mapped=ground,
        stepwise_mapped=stepwise,
        mixing_mapped=mixing,
        electron_temperature_eV=2.5,
        electron_density_m3=1.0e16,
        neutral_argon_density_m3=1.0e21,
        line_of_sight_m=0.05,
        beta_1s4=0.01,
        beta_1s2=0.1,
        onset_policy="zero_onset",
        wavelength_medium=WavelengthMedium.AIR,
        source_bounds_m=(746.0e-9, 816.0e-9),
        sampling_fwhm_m=0.10e-9,
        intrinsic_gaussian_sigma_pm=20.0,
        intrinsic_lorentz_hwhm_pm=0.0,
        source_grid_points=2001,
    )
    sources = m2_scene_sources(source_in)
    array_spec = SceneSpec(
        run_id="a00000000001",
        sources=sources,
        wavelength_medium=WavelengthMedium.AIR,
        transfer="optically_thin",
        observation="array_expected_counts",
        evidence="simulation_assumption_only",
    )
    scan_spec = array_spec.model_copy(
        update={"run_id": "a00000000002", "observation": "sr430_scan_expected_counts"}
    )

    def _forbid_instrument(*args: object, **kwargs: object) -> object:
        pytest.fail("synthesize_scene must not invoke any instrument operator")

    monkeypatch.setattr(
        "arspectwin.simulate.m2_forward.simulate_general_spectrometer", _forbid_instrument
    )
    monkeypatch.setattr(
        "arspectwin.simulate.scene_observation.simulate_general_spectrometer", _forbid_instrument
    )
    spectrum = synthesize_scene(array_spec, source_in)
    assert isinstance(spectrum.native, M2SourceResult)
    assert spectrum.capabilities.population_model == "maxwellian_cr"
    assert spectrum.capabilities.supports_non_maxwellian_eedf is False
    assert spectrum.capabilities.supports_absorption is False
    assert len(spectrum.population_states) == 1
    assert spectrum.population_states[0].scope == "reduced_network"
    assert spectrum.emergent.wavelength_m.flags.writeable is False

    # Restore instrument operator and feed the EXACT same emergent spectrum to Array & SR430.
    monkeypatch.undo()
    array_obs = observe_scene(array_spec, spectrum, _array_acq(WavelengthMedium.AIR))
    scan_obs = observe_scene(scan_spec, spectrum, _sr430_acq(WavelengthMedium.AIR))
    assert array_obs.spectrum is scan_obs.spectrum
    assert array_obs.spectrum.emergent_sha256 == scan_obs.spectrum.emergent_sha256
    assert isinstance(array_obs.observation, ArraySceneObservation)
    assert isinstance(scan_obs.observation, SR430SceneObservation)
    assert np.all(np.isfinite(array_obs.observation.native.expected_linear_counts))
    assert np.max(array_obs.observation.native.expected_linear_counts) > 0.0
    assert np.all(np.isfinite(scan_obs.observation.native.expected_raw_counts))
    assert np.max(scan_obs.observation.native.expected_raw_counts) > 0.0

    # execute_scene one-shot produces the exact same emergent spectrum digest.
    one_shot = execute_scene(scan_spec, source_in, acquisition=_sr430_acq(WavelengthMedium.AIR))
    assert one_shot.spectrum.emergent_sha256 == spectrum.emergent_sha256


def test_m2_eedf_source_dual_gap_unreviewed_and_maxwellian_limit() -> None:
    atomic, resonance, ground, stepwise, mixing = _synthetic_15_state_inputs()
    maxwell_dist = maxwellian_reference(2.5, max_energy_eV=120.0, points=4001)

    # Non-Maxwellian Druyvesteyn-like PDF on [0, 120] eV.
    e_grid = np.linspace(0.0, 120.0, 2001)
    raw_pdf = np.sqrt(e_grid) * np.exp(-((e_grid / 4.0) ** 2))
    raw_pdf /= np.trapezoid(raw_pdf, e_grid)
    non_maxwell_dist = EnergyProbabilityDensity(
        tuple(map(float, e_grid)),
        tuple(map(float, raw_pdf)),
        omitted_probability=0.0,
        description="synthetic_druyvesteyn_like_v06",
    )

    eedf_maxwell_in = M2EEDFSourceInput(
        atomic=atomic,
        resonance=resonance,
        resonance_1s4_id="ar-i-1s4",
        resonance_1s2_id="ar-i-1s2",
        ground_mapped=ground,
        stepwise_mapped=stepwise,
        mixing_mapped=mixing,
        distribution=maxwell_dist,
        energy_gap_convention="atomic_gap",
        electron_density_m3=1.0e16,
        neutral_argon_density_m3=1.0e21,
        line_of_sight_m=0.05,
        beta_1s4=0.01,
        beta_1s2=0.1,
        wavelength_medium=WavelengthMedium.VACUUM,
        source_bounds_m=(746.0e-9, 816.0e-9),
        sampling_fwhm_m=0.10e-9,
        intrinsic_gaussian_sigma_pm=20.0,
    )
    maxwell_in = M2SourceInput(
        atomic=atomic,
        resonance=resonance,
        resonance_1s4_id="ar-i-1s4",
        resonance_1s2_id="ar-i-1s2",
        ground_mapped=ground,
        stepwise_mapped=stepwise,
        mixing_mapped=mixing,
        electron_temperature_eV=2.5,
        electron_density_m3=1.0e16,
        neutral_argon_density_m3=1.0e21,
        line_of_sight_m=0.05,
        beta_1s4=0.01,
        beta_1s2=0.1,
        onset_policy="zero_onset",
        wavelength_medium=WavelengthMedium.VACUUM,
        source_bounds_m=(746.0e-9, 816.0e-9),
        sampling_fwhm_m=0.10e-9,
        intrinsic_gaussian_sigma_pm=20.0,
    )

    spec_vac = SceneSpec(
        run_id="b00000000001",
        sources=m2_scene_sources(eedf_maxwell_in),
        wavelength_medium=WavelengthMedium.VACUUM,
        transfer="optically_thin",
        observation="array_expected_counts",
        evidence="simulation_assumption_only",
    )
    eedf_maxwell_spec = synthesize_scene(spec_vac, eedf_maxwell_in)
    maxwell_spec = synthesize_scene(spec_vac, maxwell_in)
    assert isinstance(eedf_maxwell_spec.native, M2EEDFSourceResult)
    assert eedf_maxwell_spec.capabilities.population_model == "eedf_cr"
    assert eedf_maxwell_spec.capabilities.supports_non_maxwellian_eedf is True
    assert eedf_maxwell_spec.capabilities.review_status == "unreviewed"
    assert eedf_maxwell_spec.native.review_status == "unreviewed"
    assert eedf_maxwell_spec.native.energy_gap_convention == "atomic_gap"
    meta = json.loads(eedf_maxwell_spec.model_input_json)
    assert meta["review_status"] == "unreviewed"
    assert meta["energy_gap_convention"] == "atomic_gap"
    assert meta["distribution"]["sha256"].startswith("sha256:")

    # Maxwellian EEDF recovers Maxwellian M2 populations closely when threshold == atomic gap.
    np.testing.assert_allclose(
        eedf_maxwell_spec.population_states[0].values,
        maxwell_spec.population_states[0].values,
        rtol=2e-3,
    )

    # Non-Maxwellian EEDF flows to both Array and SR430 in VACUUM.
    eedf_nonmax_in = replace(
        eedf_maxwell_in,
        distribution=non_maxwell_dist,
        energy_gap_convention="nominal_threshold",
    )
    nonmax_spectrum = synthesize_scene(spec_vac, eedf_nonmax_in)
    assert nonmax_spectrum.emergent_sha256 != eedf_maxwell_spec.emergent_sha256
    arr_obs = observe_scene(spec_vac, nonmax_spectrum, _array_acq(WavelengthMedium.VACUUM))
    scan_spec_vac = spec_vac.model_copy(
        update={"run_id": "b00000000002", "observation": "sr430_scan_expected_counts"}
    )
    sr_obs = observe_scene(scan_spec_vac, nonmax_spectrum, _sr430_acq(WavelengthMedium.VACUUM))
    assert arr_obs.spectrum is sr_obs.spectrum
    assert isinstance(arr_obs.observation, ArraySceneObservation)
    assert isinstance(sr_obs.observation, SR430SceneObservation)


def test_m2_scene_rejects_unsupported_combinations_and_legacy_replay_works() -> None:
    atomic, resonance, ground, stepwise, mixing = _synthetic_15_state_inputs()
    m2_in = M2SourceInput(
        atomic=atomic,
        resonance=resonance,
        resonance_1s4_id="ar-i-1s4",
        resonance_1s2_id="ar-i-1s2",
        ground_mapped=ground,
        stepwise_mapped=stepwise,
        mixing_mapped=mixing,
        electron_temperature_eV=2.5,
        electron_density_m3=1.0e16,
        neutral_argon_density_m3=1.0e21,
        line_of_sight_m=0.05,
        beta_1s4=0.01,
        beta_1s2=0.1,
        onset_policy="zero_onset",
        wavelength_medium=WavelengthMedium.AIR,
        source_bounds_m=(746.0e-9, 816.0e-9),
        sampling_fwhm_m=0.10e-9,
        intrinsic_gaussian_sigma_pm=20.0,
    )
    sources = m2_scene_sources(m2_in)
    valid_spec = SceneSpec(
        run_id="c00000000001",
        sources=sources,
        wavelength_medium=WavelengthMedium.AIR,
        transfer="optically_thin",
        observation="array_expected_counts",
        evidence="simulation_assumption_only",
    )

    # 1. Reject unsupported uniform_slab absorption.
    with pytest.raises(ValueError, match="optically_thin"):
        synthesize_scene(valid_spec.model_copy(update={"transfer": "uniform_slab"}), m2_in)

    # 2. Reject medium mismatch.
    with pytest.raises(ValueError, match="wavelength medium"):
        synthesize_scene(
            valid_spec.model_copy(update={"wavelength_medium": WavelengthMedium.VACUUM}), m2_in
        )

    # 3. Reject missing/tampered source binding.
    tampered = (SceneSource(role="atomic:Ar I:syn_cr_v06", sha256="sha256:" + "9" * 64),)
    with pytest.raises(ValueError, match="atomic or resonance source"):
        synthesize_scene(valid_spec.model_copy(update={"sources": tampered}), m2_in)

    # 4. Reject multi-species snapshot.
    ar_ii_lvl = AtomicLevel(
        level_id="ar-ii-extra",
        species="Ar II",
        display_name="Ar II extra",
        energy_eV=17.0,
        degeneracy=2,
        source_id=atomic.sources[0].source_id,
    )
    mixed_atomic = atomic.model_copy(update={"levels": (*atomic.levels, ar_ii_lvl)})
    with pytest.raises(ValueError, match="single-species Ar I"):
        synthesize_scene(valid_spec, replace(m2_in, atomic=mixed_atomic))

    # 5. Reject missing acquisition on execute_scene.
    with pytest.raises(ValueError, match="explicit instrument acquisition"):
        execute_scene(valid_spec, m2_in)  # type: ignore[call-overload]

    # 6. Legacy M2ForwardInput replay compatibility remains intact.
    legacy_in = M2ForwardInput(
        atomic=atomic,
        resonance=resonance,
        resonance_1s4_id="ar-i-1s4",
        resonance_1s2_id="ar-i-1s2",
        ground_mapped=ground,
        stepwise_mapped=stepwise,
        mixing_mapped=mixing,
        instrument=_array_acq(WavelengthMedium.AIR).instrument,
        electron_temperature_eV=2.5,
        electron_density_m3=1.0e16,
        neutral_argon_density_m3=1.0e21,
        line_of_sight_m=0.05,
        beta_1s4=0.01,
        beta_1s2=0.1,
        onset_policy="zero_onset",
        intrinsic_gaussian_sigma_pm=20.0,
        intrinsic_lorentz_hwhm_pm=0.0,
        source_grid_points=2001,
    )
    legacy_res = execute_scene(valid_spec, legacy_in)
    assert legacy_res.capabilities.population_model == "maxwellian_cr"
    assert legacy_res.observation.expected_linear_counts.size == 200


@pytest.mark.local_raw_data
@pytest.mark.local_reports
def test_real_public_m2_and_eedf_unified_source_scene() -> None:
    """Smoke-verify real NIST + LXCat Puech/NGFSRDW inputs through SceneSpectrum -> Array/SR430."""
    from arspectwin.simulate.m2_public_sources import M2PublicSourceRepository

    repo = M2PublicSourceRepository.for_project_root(Path(__file__).resolve().parents[1])
    loaded = repo.load_public_inputs()
    atomic = loaded.atomic_loaded.snapshot
    m2_in = M2SourceInput(
        atomic=atomic,
        resonance=loaded.resonance,
        resonance_1s4_id=loaded.resonance_1s4_id,
        resonance_1s2_id=loaded.resonance_1s2_id,
        ground_mapped=loaded.ground_mapped,
        stepwise_mapped=loaded.stepwise_mapped,
        mixing_mapped=loaded.mixing_mapped,
        electron_temperature_eV=2.5,
        electron_density_m3=1.0e16,
        neutral_argon_density_m3=1.0e21,
        line_of_sight_m=0.05,
        beta_1s4=0.01,
        beta_1s2=0.1,
        onset_policy="zero_onset",
        wavelength_medium=WavelengthMedium.AIR,
        source_bounds_m=(745.0e-9, 815.0e-9),
        sampling_fwhm_m=0.10e-9,
        intrinsic_gaussian_sigma_pm=20.0,
    )
    extra = tuple(
        SceneSource(role=f"public:{b.role}:{Path(b.path).name}", sha256=b.sha256)
        for b in loaded.source_bindings
        if b.role not in ("atomic_29line_snapshot", "nist_raw_resonance")
    )
    spec = SceneSpec(
        run_id="d00000000001",
        sources=m2_scene_sources(m2_in, extra_sources=extra),
        wavelength_medium=WavelengthMedium.AIR,
        transfer="optically_thin",
        observation="array_expected_counts",
        evidence="simulation_assumption_only",
    )
    spectrum = synthesize_scene(spec, m2_in)
    arr = observe_scene(spec, spectrum, _array_acq(WavelengthMedium.AIR))
    scan_spec = spec.model_copy(
        update={"run_id": "d00000000002", "observation": "sr430_scan_expected_counts"}
    )
    sr = observe_scene(scan_spec, spectrum, _sr430_acq(WavelengthMedium.AIR))
    assert arr.spectrum.emergent_sha256 == sr.spectrum.emergent_sha256
    assert isinstance(arr.observation, ArraySceneObservation)
    assert isinstance(sr.observation, SR430SceneObservation)
    assert float(np.max(arr.observation.native.expected_linear_counts)) > 100.0
    assert float(np.max(sr.observation.native.expected_raw_counts)) > 0.0

    # Also exercise real NIST + LXCat EEDF with both energy_gap_conventions on the same EEDF!
    dist_real = maxwellian_reference(2.5, max_energy_eV=100.0, points=2001)
    eedf_real_atomic = M2EEDFSourceInput(
        atomic=atomic,
        resonance=loaded.resonance,
        resonance_1s4_id=loaded.resonance_1s4_id,
        resonance_1s2_id=loaded.resonance_1s2_id,
        ground_mapped=loaded.ground_mapped,
        stepwise_mapped=loaded.stepwise_mapped,
        mixing_mapped=loaded.mixing_mapped,
        distribution=dist_real,
        energy_gap_convention="atomic_gap",
        electron_density_m3=1.0e16,
        neutral_argon_density_m3=1.0e21,
        line_of_sight_m=0.05,
        beta_1s4=0.01,
        beta_1s2=0.1,
        wavelength_medium=WavelengthMedium.AIR,
        source_bounds_m=(745.0e-9, 815.0e-9),
        sampling_fwhm_m=0.10e-9,
        intrinsic_gaussian_sigma_pm=20.0,
    )
    eedf_real_nom = replace(eedf_real_atomic, energy_gap_convention="nominal_threshold")
    s_atomic = synthesize_scene(spec, eedf_real_atomic)
    s_nom = synthesize_scene(spec, eedf_real_nom)
    assert s_atomic.capabilities.review_status == "unreviewed"
    assert s_atomic.emergent_sha256 != s_nom.emergent_sha256
    sr_eedf = observe_scene(scan_spec, s_atomic, _sr430_acq(WavelengthMedium.AIR))
    assert sr_eedf.spectrum is s_atomic
    assert float(np.max(sr_eedf.observation.native.expected_raw_counts)) > 0.0
