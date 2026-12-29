"""Decoupled source-synthesis operators delegated by VirtualLabService."""

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

import numpy as np

from arspectwin.kinetics.electron_average import EnergyProbabilityDensity
from arspectwin.schemas import AtomicSnapshot, WavelengthMedium
from arspectwin.simulate.authoritative_entries import (
    synthesize_n2_sps_spectrum,
    synthesize_n2_sps_triplet_reference,
    synthesize_vacuum_plasma_spectra,
)
from arspectwin.simulate.broadband_forward import (
    BroadbandForwardParameters,
    VacuumPlasmaSourceInput,
    _BroadbandDomain,
    _calculate_broadband_source,
)
from arspectwin.simulate.dispatcher import (
    ValidatedModelContext,
)
from arspectwin.simulate.layer_contracts import (
    build_spectral_domain_ledger,
)
from arspectwin.simulate.line_catalog import load_nist_line_source
from arspectwin.simulate.m2_forward import (
    M2SourceResult,
    _build_m2_adaptive_source_grid,
)
from arspectwin.simulate.m2_public_sources import (
    M2PublicSourceUnavailableError,
)
from arspectwin.simulate.multispecies_scene import synthesize_ar_n2_independent_source
from arspectwin.simulate.scientific_spec import (
    BoltzmannNeutralGasPopulationSpec,
    BoltzmannUpperColumnPopulationSpec,
    MolecularRotationalBoltzmannSpec,
    NumericalSynthesisOptions,
    PrescribedArN2SuperpositionSpec,
    ReducedCRSteadyPopulationSpec,
    ReducedCRTransientPopulationSpec,
    ScientificModelSpec,
)
from arspectwin.spectra.contract_v2 import (
    SpectralGridDeclaration,
    spectrum_v2,
)
from arspectwin.spectra.coordinates import SpectralDensityUnit
from arspectwin.spectra.cr import atomic_cr_spectrum
from arspectwin.spectra.molecular_n2_sps import load_n2_sps_catalog
from arspectwin.spectra.photon_energy import PhotonEnergyConvention
from backend.code_identity import UNIFIED_RUN_MANIFEST_SCHEMA
from backend.errors import (
    SimulatorInvalidRequestError,
    SimulatorUnavailableError,
)
from backend.m2_eedf_rates import M2EEDFCRRequest
from backend.runs import sanitize_paths
from backend.virtual_lab_cache import (
    _argon_inventory_summary,
    _bounded_n2_grid_from_rep,
    _broadband_summary_from_result,
    _entry_identity,
    _five_part_for_entry,
    _sha256_spectrum,
    _spectrum_curves,
)
from backend.virtual_lab_results import (
    spectrum_record,
    transient_spectral_arrays,
)
from backend.virtual_lab_schemas import (
    _N2_CATALOG_REL,
    _NM,
    ArgonChargeInventorySummary,
    KineticsDiagnosticsSummary,
    M2MaxwellianSourceConditions,
    VirtualPhysicsRequest,
    VirtualSynthesizeResponse,
    VirtualTransientDrive,
    VirtualTransientSourcePreview,
    _CachedPhysicsEntry,
    _RawV2,
)


def _op_ar_n2_superposition(
    service: Any,
    ctx: ValidatedModelContext,
    numerical: NumericalSynthesisOptions,
    *,
    legacy_request: VirtualPhysicsRequest | None = None,
) -> _CachedPhysicsEntry:
    spec = ctx.spec
    mode = spec.inferred_preset_id()
    rep = spec.spectral_representation
    rad = spec.radiation_structure
    pop = spec.population_model
    assert isinstance(pop, PrescribedArN2SuperpositionSpec)
    medium = rep.wavelength_medium
    n2_sigma_m = float(rad.gaussian_sigma_m or 0.012e-9)
    ar_sigma_m = float(pop.ar_gaussian_sigma_m or n2_sigma_m)
    n2_path = service.source_root / _N2_CATALOG_REL
    if not n2_path.is_file():
        raise SimulatorUnavailableError("缺少 N2 SPS 常数配置文件")
    try:
        mixed = synthesize_ar_n2_independent_source(
            n2_path,
            n2_rotational_temperature_K=pop.n2_rotational_temperature_K,
            n2_upper_v0_column_density_m2=pop.n2_upper_v0_column_density_m2,
            ar_blend_population_m3=pop.ar_blend_upper_density_m3,
            ar_isolated_population_m3=pop.ar_isolated_upper_density_m3,
            grid_m=_bounded_n2_grid_from_rep(
                rep, sigma_nm=min(ar_sigma_m, n2_sigma_m) / _NM,
            ),
            medium=medium,
            line_of_sight_m=pop.line_of_sight_m,
            ar_sigma_m=ar_sigma_m,
            n2_sigma_m=n2_sigma_m,
            lorentz_hwhm_m=rad.lorentz_hwhm_m,
            band_ids=rad.n2_band_ids,
            max_rotational_quantum=rad.max_rotational_quantum,
            n2_use_triplet_reference=(
                rad.molecular_coupling == "exact_3pi_triplet_reference"
            ),
        )
    except ValueError as err:
        raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err
    return _CachedPhysicsEntry(
        cache_id=uuid.uuid4().hex[:12],
        request=legacy_request,
        scientific_spec=spec,
        numerical_options=numerical,
        species_mode=mode,
        intrinsic=mixed.combined_spectrum_v2,
        emergent=mixed.combined_spectrum_v2,
        spectrum_sha256=_sha256_spectrum(mixed.combined_spectrum_v2),
        line_counts={},
        scientific_scope="光学薄 Ar I 与 N₂ SPS 独立布居叠加。Ar I 为两条合成示例线。",
        review_status="simulation_assumption_only",
        source_sha256_by_role=mixed.species_provenance,
        species_spectra={
            "Ar I": mixed.ar_i_spectrum_v2, "N₂ SPS": mixed.n2_sps_spectrum_v2,
        },
        coupling_regime=mixed.coupling_regime,
        n2_coupling_model=mixed.n2_coupling_model,
        missing_physics=mixed.missing_physics,
    )


def _op_transient_ar_i(
    service: Any,
    ctx: ValidatedModelContext,
    numerical: NumericalSynthesisOptions,
    *,
    legacy_request: VirtualPhysicsRequest | None = None,
) -> _CachedPhysicsEntry:
    return _synthesize_transient_spec_entry(
        service, ctx.spec, numerical, legacy_request=legacy_request,
    )


def _op_m2_cr_maxwellian(
    service: Any,
    ctx: ValidatedModelContext,
    numerical: NumericalSynthesisOptions,
    *,
    legacy_request: VirtualPhysicsRequest | None = None,
) -> _CachedPhysicsEntry:
    pop = ctx.spec.population_model
    assert isinstance(pop, ReducedCRSteadyPopulationSpec)
    assert pop.electron_temperature_eV is not None
    conditions = M2MaxwellianSourceConditions(
        electron_temperature_eV=pop.electron_temperature_eV,
        electron_density_m3=pop.electron_density_m3,
        neutral_argon_density_m3=pop.neutral_argon_density_m3,
        beta_1s4=pop.beta_1s4,
        beta_1s2=pop.beta_1s2,
        onset_policy=pop.onset_policy or "zero_onset",
    )
    return _finalize_m2_steady_entry(
        service, ctx.spec, numerical, conditions, legacy_request=legacy_request,
    )


def _op_m2_cr_eedf(
    service: Any,
    ctx: ValidatedModelContext,
    numerical: NumericalSynthesisOptions,
    *,
    legacy_request: VirtualPhysicsRequest | None = None,
) -> _CachedPhysicsEntry:
    pop = ctx.spec.population_model
    assert isinstance(pop, ReducedCRSteadyPopulationSpec)
    if pop.eedf_distribution is None:
        raise SimulatorInvalidRequestError(
            "tabulated_eedf 稳态 CR 需要显式提供 eedf_distribution"
        )
    if pop.energy_gap_convention is None:
        raise SimulatorInvalidRequestError(
            "tabulated_eedf 稳态 CR 需要显式提供 energy_gap_convention"
        )
    conditions = M2EEDFCRRequest(
        energy_eV=list(pop.eedf_distribution.energy_eV),
        probability_per_eV=list(pop.eedf_distribution.probability_per_eV),
        omitted_probability=pop.eedf_distribution.omitted_probability,
        description=pop.eedf_distribution.description,
        energy_gap_convention=pop.energy_gap_convention,
        electron_density_m3=pop.electron_density_m3,
        neutral_argon_density_m3=pop.neutral_argon_density_m3,
        beta_1s4=pop.beta_1s4,
        beta_1s2=pop.beta_1s2,
    )
    return _finalize_m2_steady_entry(
        service, ctx.spec, numerical, conditions, legacy_request=legacy_request,
    )


def _finalize_m2_steady_entry(
    service: Any,
    spec: ScientificModelSpec,
    numerical: NumericalSynthesisOptions,
    conditions: M2MaxwellianSourceConditions | M2EEDFCRRequest,
    *,
    legacy_request: VirtualPhysicsRequest | None = None,
) -> _CachedPhysicsEntry:
    mode = spec.inferred_preset_id()
    rep = spec.spectral_representation
    rad = spec.radiation_structure
    pop = spec.population_model
    assert isinstance(pop, ReducedCRSteadyPopulationSpec)
    sigma_pm = float((rad.gaussian_sigma_m or 20.0e-12) * 1e12)
    lorentz_pm = float(rad.lorentz_hwhm_m * 1e12)
    photon_conv = PhotonEnergyConvention(rad.photon_energy_convention)
    grid_points = numerical.source_grid_points or 2001
    try:
        if isinstance(conditions, M2EEDFCRRequest):
            distribution = EnergyProbabilityDensity(
                tuple(conditions.energy_eV),
                tuple(conditions.probability_per_eV),
                conditions.omitted_probability,
                conditions.description,
            )
            scene: Any = service._m2_repo.synthesize_eedf_source(
                distribution=distribution,
                energy_gap_convention=conditions.energy_gap_convention,
                electron_density_m3=conditions.electron_density_m3,
                neutral_argon_density_m3=conditions.neutral_argon_density_m3,
                beta_1s4=conditions.beta_1s4,
                beta_1s2=conditions.beta_1s2,
                source_bounds_m=(rep.source_min_nm * _NM, rep.source_max_nm * _NM),
                sampling_fwhm_m=rep.source_sampling_fwhm_nm * _NM,
                line_of_sight_m=pop.line_of_sight_m,
                gaussian_sigma_pm=sigma_pm,
                lorentz_hwhm_pm=lorentz_pm,
                wavelength_medium=rep.wavelength_medium,
                photon_energy_convention=photon_conv,
                source_grid_points=grid_points,
            )
        else:
            scene = service._m2_repo.synthesize_maxwellian_source(
                electron_temperature_eV=conditions.electron_temperature_eV,
                electron_density_m3=conditions.electron_density_m3,
                neutral_argon_density_m3=conditions.neutral_argon_density_m3,
                beta_1s4=conditions.beta_1s4,
                beta_1s2=conditions.beta_1s2,
                onset_policy=conditions.onset_policy,
                source_bounds_m=(rep.source_min_nm * _NM, rep.source_max_nm * _NM),
                sampling_fwhm_m=rep.source_sampling_fwhm_nm * _NM,
                line_of_sight_m=pop.line_of_sight_m,
                gaussian_sigma_pm=sigma_pm,
                lorentz_hwhm_pm=lorentz_pm,
                wavelength_medium=rep.wavelength_medium,
                photon_energy_convention=photon_conv,
                source_grid_points=grid_points,
            )
    except M2PublicSourceUnavailableError as err:
        raise SimulatorUnavailableError(sanitize_paths(str(err))) from err
    except ValueError as err:
        raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err
    native = scene.native
    if isinstance(native, M2SourceResult):
        col_err = float(native.max_column_conservation_error)
        state_ids = native.network.system.state_ids
        pop_vals = native.solution.population_m3
        rel_res = float(native.solution.relative_residual)
        cond_num = float(native.solution.condition_number)
    else:
        eedf_sol = native.solution
        col_err = float(eedf_sol.network.column_conservation_error)
        state_ids = eedf_sol.network.system.state_ids
        pop_vals = eedf_sol.population.population_m3
        rel_res = float(eedf_sol.population.relative_residual)
        cond_num = float(eedf_sol.population.condition_number)
    kinetics_diag = KineticsDiagnosticsSummary(
        model=pop.eedf_model,
        state_count=len(state_ids),
        column_conservation_error=col_err,
        relative_residual=rel_res,
        condition_number=cond_num,
        population_by_state_m3={
            sid: float(val) for sid, val in zip(state_ids, pop_vals, strict=True)
        },
    )
    return _CachedPhysicsEntry(
        cache_id=scene.synthesis_spec.run_id,
        request=legacy_request,
        scientific_spec=spec,
        numerical_options=numerical,
        species_mode=mode,
        intrinsic=scene.intrinsic,
        emergent=scene.emergent,
        spectrum_sha256=_sha256_spectrum(scene.emergent),
        line_counts={"Ar I CR": len(scene.native.intrinsic.transition_ids)},
        scientific_scope=(
            "Ar I 15 态光学薄 CR，非 Maxwellian EEDF 逆向速率未审核。"
            if mode == "m2_eedf" else
            "Ar I 15 态 Maxwellian 碰撞辐射平衡与光学薄线谱。"
        ),
        review_status=scene.capabilities.review_status,
        source_sha256_by_role={x.role: x.sha256 for x in scene.synthesis_spec.sources},
        kinetics_diagnostics=kinetics_diag,
    )


def _op_n2_sps_hund_b(
    service: Any,
    ctx: ValidatedModelContext,
    numerical: NumericalSynthesisOptions,
    *,
    legacy_request: VirtualPhysicsRequest | None = None,
) -> _CachedPhysicsEntry:
    spec = ctx.spec
    rep = spec.spectral_representation
    rad = spec.radiation_structure
    pop = spec.population_model
    assert isinstance(pop, MolecularRotationalBoltzmannSpec)
    n2_path = service.source_root / _N2_CATALOG_REL
    if not n2_path.is_file():
        raise SimulatorUnavailableError(
            "缺少 N2 SPS 常数配置 configs/models/n2_sps_v0_minimal_v0.1.0.yaml"
        )
    catalog, catalog_sha = load_n2_sps_catalog(n2_path)
    sigma_m = float(rad.gaussian_sigma_m or 0.012e-9)
    grid_m = _bounded_n2_grid_from_rep(rep, sigma_nm=None)
    try:
        sps_kwargs: dict[str, Any] = {
            "rotational_temperature_K": pop.rotational_temperature_K,
            "upper_v0_column_density_m2": pop.upper_v0_column_density_m2,
            "wavelength_m": grid_m,
            "wavelength_medium": rep.wavelength_medium,
            "gaussian_sigma_m": sigma_m,
            "lorentz_hwhm_m": rad.lorentz_hwhm_m,
            "band_ids": rad.n2_band_ids,
            "catalog_sha256": catalog_sha,
        }
        if rad.max_rotational_quantum is not None:
            sps_kwargs["max_n_upper"] = rad.max_rotational_quantum
        res = synthesize_n2_sps_spectrum(catalog, **sps_kwargs)
    except ValueError as error:
        raise SimulatorInvalidRequestError(f"N₂ SPS 源谱：{error}") from error
    return _CachedPhysicsEntry(
        cache_id=uuid.uuid4().hex[:12],
        request=legacy_request,
        scientific_spec=spec,
        numerical_options=numerical,
        species_mode=spec.inferred_preset_id(),
        intrinsic=res.spectrum_v2,
        emergent=res.spectrum_v2,
        spectrum_sha256=_sha256_spectrum(res.spectrum_v2),
        line_counts={"N2 SPS (v'=0)": len(res.lines)},
        scientific_scope="N₂ SPS v'=0 Hund case (b) 光学薄合成谱，使用自旋求和线强。",
        source_sha256_by_role={"n2_sps_catalog": catalog_sha},
    )


def _op_n2_sps_triplet_reference(
    service: Any,
    ctx: ValidatedModelContext,
    numerical: NumericalSynthesisOptions,
    *,
    legacy_request: VirtualPhysicsRequest | None = None,
) -> _CachedPhysicsEntry:
    spec = ctx.spec
    rep = spec.spectral_representation
    rad = spec.radiation_structure
    pop = spec.population_model
    assert isinstance(pop, MolecularRotationalBoltzmannSpec)
    n2_path = service.source_root / _N2_CATALOG_REL
    if not n2_path.is_file():
        raise SimulatorUnavailableError(
            "缺少 N2 SPS 常数配置 configs/models/n2_sps_v0_minimal_v0.1.0.yaml"
        )
    catalog, catalog_sha = load_n2_sps_catalog(n2_path)
    sigma_m = float(rad.gaussian_sigma_m or 0.012e-9)
    grid_m = _bounded_n2_grid_from_rep(rep, sigma_nm=sigma_m / _NM)
    try:
        res = synthesize_n2_sps_triplet_reference(
            catalog,
            rotational_temperature_K=pop.rotational_temperature_K,
            upper_v0_column_density_m2=pop.upper_v0_column_density_m2,
            wavelength_m=grid_m,
            wavelength_medium=rep.wavelength_medium,
            gaussian_sigma_m=sigma_m,
            lorentz_hwhm_m=rad.lorentz_hwhm_m,
            band_ids=rad.n2_band_ids,
            max_j_upper=rad.max_rotational_quantum or 100,
        )
    except ValueError as error:
        raise SimulatorInvalidRequestError(f"N₂ 三重态源谱：{error}") from error
    return _CachedPhysicsEntry(
        cache_id=uuid.uuid4().hex[:12],
        request=legacy_request,
        scientific_spec=spec,
        numerical_options=numerical,
        species_mode=spec.inferred_preset_id(),
        intrinsic=res.spectrum_v2,
        emergent=res.spectrum_v2,
        spectrum_sha256=_sha256_spectrum(res.spectrum_v2),
        line_counts={"N2 SPS triplet (v'=0)": len(res.lines)},
        scientific_scope="N₂ SPS v'=0 中间耦合三重态参考谱，包含精细结构，证据 E2。",
        source_sha256_by_role={"n2_sps_catalog": catalog_sha},
    )


def _op_ar_boltzmann_broadband(
    service: Any,
    ctx: ValidatedModelContext,
    numerical: NumericalSynthesisOptions,
    *,
    legacy_request: VirtualPhysicsRequest | None = None,
) -> _CachedPhysicsEntry:
    spec = ctx.spec
    mode = spec.inferred_preset_id()
    rep = spec.spectral_representation
    rad = spec.radiation_structure
    pop = spec.population_model
    medium = rep.wavelength_medium
    # Ar I or Ar I + Ar II Boltzmann broadband source (optically thin OR uniform slab A1/A2/A3,
    # supporting both VACUUM and AIR wavelength media via ScientificModelSpec).
    include_ar_ii = "Ar II" in spec.species_composition.species
    transfer = spec.transfer_model
    gas_temp_k = rad.gas_temperature_K
    if rad.broadening_mode in ("doppler_gas_temperature", "physical_plasma") and (
        gas_temp_k is None
    ):
        raise SimulatorInvalidRequestError(f"{rad.broadening_mode} 需要显式 gas_temperature_K")

    los_m = (
        pop.line_of_sight_m
        if isinstance(pop, BoltzmannNeutralGasPopulationSpec)
        else (transfer.line_of_sight_m or 0.05)
    )
    common_broadband: dict[str, Any] = {
        "wavelength_min_nm": rep.source_min_nm,
        "wavelength_max_nm": rep.source_max_nm,
        "broadening_mode": rad.broadening_mode,
        "gas_temperature_K": gas_temp_k if gas_temp_k is not None else 400.0,
        "electron_density_m3": (
            rad.electron_density_m3 if rad.electron_density_m3 is not None else 0.0
        ),
        "electron_temperature_eV": (
            rad.electron_temperature_eV if rad.electron_temperature_eV is not None else 2.5
        ),
        "include_natural_broadening": rad.include_natural_broadening,
        "include_vdw_broadening": rad.include_vdw_broadening,
        "include_stark_broadening": rad.include_stark_broadening,
        "intrinsic_gaussian_sigma_pm": (
            float(rad.gaussian_sigma_m * 1e12) if rad.gaussian_sigma_m is not None else 20.0
        ),
        "intrinsic_lorentz_hwhm_pm": float(rad.lorentz_hwhm_m * 1e12),
        "self_absorption_mode": transfer.self_absorption_mode,
        "metastable_4s_density_m3": (
            transfer.metastable_4s_density_m3
            if transfer.metastable_4s_density_m3 is not None
            else 0.0
        ),
        "include_ar_ii": include_ar_ii,
        "include_continuum": rad.include_continuum,
        "include_free_free": rad.include_free_free,
        "include_free_bound": rad.include_free_bound,
        "continuum_gaunt_ff": rad.continuum_gaunt_ff,
        "continuum_biberman_xi_fb": rad.continuum_biberman_xi_fb,
        "require_observed_wavelength": rad.require_observed_wavelength,
        "photon_energy_convention": rad.photon_energy_convention,
        "include_detector_noise": False,
    }
    composition_inventory: ArgonChargeInventorySummary | None = None
    try:
        if isinstance(pop, BoltzmannNeutralGasPopulationSpec):
            composition_inventory = _argon_inventory_summary(pop, rad.electron_density_m3)
            params = BroadbandForwardParameters(
                population_mode="boltzmann_neutral_gas",
                excitation_temperature_eV=pop.excitation_temperature_eV,
                neutral_argon_density_m3=pop.neutral_argon_density_m3,
                line_of_sight_m=pop.line_of_sight_m,
                ar_ii_to_ar_i_density_ratio=pop.ar_ii_to_ar_i_density_ratio,
                single_ionization_fraction=pop.single_ionization_fraction,
                ar_ii_excitation_temperature_eV=(
                    pop.ar_ii_excitation_temperature_eV
                    if pop.ar_ii_excitation_temperature_eV is not None
                    else 1.8
                ),
                **common_broadband,
            )
        elif isinstance(pop, BoltzmannUpperColumnPopulationSpec):
            params = BroadbandForwardParameters(
                population_mode="boltzmann_upper_column",
                excitation_temperature_eV=pop.excitation_temperature_eV,
                total_upper_column_density_m2=pop.total_upper_column_density_m2,
                line_of_sight_m=los_m,
                ar_ii_to_ar_i_upper_column_ratio=pop.ar_ii_to_ar_i_upper_column_ratio,
                ar_ii_excitation_temperature_eV=(
                    pop.ar_ii_excitation_temperature_eV
                    if pop.ar_ii_excitation_temperature_eV is not None
                    else 1.8
                ),
                **common_broadband,
            )
        else:
            raise ValueError(f"unsupported Ar Boltzmann population model: {pop.kind!r}")

        if medium is WavelengthMedium.VACUUM:
            try:
                neutral = load_nist_line_source(
                    service._manifest_path("Ar I"), service.source_root, "Ar I"
                )
                ion = (
                    load_nist_line_source(
                        service._manifest_path("Ar II"), service.source_root, "Ar II"
                    )
                    if include_ar_ii
                    else None
                )
            except (FileNotFoundError, ValueError, OSError) as err:
                raise SimulatorUnavailableError(
                    f"Ar 原子线表不可用：{sanitize_paths(str(err))}"
                ) from err
            if neutral.snapshot is None or (ion is not None and ion.snapshot is None):
                raise SimulatorUnavailableError("Ar 原子线表缺少可计算跃迁")
            src_in = VacuumPlasmaSourceInput(
                parameters=params,
                neutral_snapshot=neutral.snapshot,
                ion_snapshot=ion.snapshot if ion is not None else None,
                source_bounds_m=(rep.source_min_nm * _NM, rep.source_max_nm * _NM),
                sampling_fwhm_m=rep.source_sampling_fwhm_nm * _NM,
            )
            src_res, intr, emer = synthesize_vacuum_plasma_spectra(src_in)
            sources = {
                f"{sp}:{role}": digest
                for sp, data in (("Ar I", neutral), ("Ar II", ion)) if data is not None
                for role, digest in (
                    ("manifest", data.manifest_sha256), ("raw_export", data.raw_sha256),
                )
            }
        else:
            try:
                neutral_air, n_msha, n_rsha = service._load_air_nist_snapshot("Ar I")
                ion_air: AtomicSnapshot | None = None
                i_msha: str | None = None
                i_rsha: str | None = None
                if include_ar_ii:
                    ion_air, i_msha, i_rsha = service._load_air_nist_snapshot("Ar II")
            except (FileNotFoundError, ValueError, OSError) as err:
                raise SimulatorUnavailableError(
                    f"Ar 空气波长 NIST 线表不可用：{sanitize_paths(str(err))}"
                ) from err
            src_res = _calculate_broadband_source(
                params,
                neutral_air,
                ion_air,
                _BroadbandDomain(
                    medium=WavelengthMedium.AIR,
                    source_bounds_m=(rep.source_min_nm * _NM, rep.source_max_nm * _NM),
                    line_selection_nm=(rep.source_min_nm, rep.source_max_nm),
                    sampling_fwhm_m=rep.source_sampling_fwhm_nm * _NM,
                ),
            )
            photon_conv = PhotonEnergyConvention(rad.photon_energy_convention)
            grid_decl = SpectralGridDeclaration(
                wavelength_medium=WavelengthMedium.AIR,
                photon_energy_convention=photon_conv,
                spectral_density_unit=SpectralDensityUnit.PER_METRE,
            )
            intr = spectrum_v2(
                _RawV2(
                    src_res.source_wavelength_m,
                    src_res.radiance.thin_density_W_m2_sr_m,
                    WavelengthMedium.AIR,
                    photon_conv,
                ),
                grid=grid_decl,
            )
            emer = spectrum_v2(
                _RawV2(
                    src_res.source_wavelength_m,
                    src_res.radiance.emergent_density_W_m2_sr_m,
                    WavelengthMedium.AIR,
                    photon_conv,
                ),
                grid=grid_decl,
            )
            sources = {"Ar I:manifest": n_msha, "Ar I:raw_export": n_rsha}
            if i_msha is not None and i_rsha is not None:
                sources["Ar II:manifest"] = i_msha
                sources["Ar II:raw_export"] = i_rsha
    except ValueError as err:
        raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err

    spec_sha = _sha256_spectrum(emer)
    if composition_inventory is not None:
        composition_inventory = composition_inventory.model_copy(update={
            "continuum_ion_density_m3": src_res.assumptions.continuum_ion_density_m3,
            "continuum_ion_density_basis": src_res.assumptions.continuum_ion_density_basis,
        })
    counts = {"Ar I": src_res.lines.neutral_count}
    if include_ar_ii:
        counts["Ar II"] = (
            src_res.lines.ion_count if src_res.radiance.ion_line_total_W_m2_sr > 0.0 else 0
        )
    return _CachedPhysicsEntry(
        cache_id=uuid.uuid4().hex[:12],
        request=legacy_request,
        scientific_spec=spec,
        numerical_options=numerical,
        species_mode=mode,
        intrinsic=intr,
        emergent=emer,
        spectrum_sha256=spec_sha,
        line_counts=counts,
        scientific_scope=(
            f"{'全真空' if medium is WavelengthMedium.VACUUM else '空气波长'} "
            "Ar I/Ar II 玻尔兹曼合成物理源谱（支持物理展宽、均匀平板自吸收与连续谱，"
            "E2，仪器无关，simulation_assumption_only=True）。"
        ),
        source_sha256_by_role=sources,
        broadband_summary=_broadband_summary_from_result(params, src_res),
        composition_inventory=composition_inventory,
    )


def _synthesize_transient_spec_entry(
    service: Any,
    spec: ScientificModelSpec,
    numerical: NumericalSynthesisOptions,
    *,
    legacy_request: VirtualPhysicsRequest | None = None,
) -> _CachedPhysicsEntry:
    pop = spec.population_model
    assert isinstance(pop, ReducedCRTransientPopulationSpec)
    rep = spec.spectral_representation
    rad = spec.radiation_structure
    sigma_m = float(rad.gaussian_sigma_m or 20.0e-12)
    lorentz_m = float(rad.lorentz_hwhm_m)
    try:
        drive = VirtualTransientDrive(
            time_s=pop.time_s,
            electron_temperature_eV=pop.electron_temperature_eV,
            electron_density_m3=pop.electron_density_m3,
            neutral_argon_density_m3=pop.neutral_argon_density_m3,
            line_of_sight_m=pop.line_of_sight_m,
        )
        try:
            transient = service._transient_engine.solve(
                drive,
                method=pop.method,
                rtol=numerical.transient_rtol,
                atol_rel=numerical.transient_atol_rel,
            )
        except M2PublicSourceUnavailableError as err:
            raise SimulatorUnavailableError(sanitize_paths(str(err))) from err
        solution = transient.solution
        snapshot_s = drive.time_s[int(np.argmax(drive.electron_density_m3))]
        grid = _build_m2_adaptive_source_grid(
            transient.atomic,
            wavelength_medium=rep.wavelength_medium,
            lower_m=rep.source_min_nm * _NM,
            upper_m=rep.source_max_nm * _NM,
            sampling_fwhm_m=rep.source_sampling_fwhm_nm * _NM,
            gaussian_sigma_m=sigma_m,
            lorentz_hwhm_m=lorentz_m,
            source_grid_points=numerical.source_grid_points or 1001,
        )
        populations = dict(zip(
            solution.state_ids, solution.evaluate_at(snapshot_s).tolist(), strict=True,
        ))
        transitions = tuple(
            tr for tr in transient.atomic.transitions if tr.upper_level_id in populations
        )
        photon_conv = PhotonEnergyConvention(rad.photon_energy_convention)
        native = atomic_cr_spectrum(
            transient.atomic, transitions, grid, population_by_level_m3=populations,
            line_of_sight_m=solution.line_of_sight_m,
            gaussian_sigma_m=sigma_m, lorentz_hwhm_m=lorentz_m,
            photon_energy_convention=photon_conv,
            wavelength_medium=rep.wavelength_medium,
        )
        spectrum = spectrum_v2(
            _RawV2(native.wavelength_m, native.spectral_density_W_m2_sr_m,
                   native.wavelength_medium, native.photon_energy_convention),
            grid=SpectralGridDeclaration(
                wavelength_medium=rep.wavelength_medium,
                photon_energy_convention=photon_conv,
                spectral_density_unit=SpectralDensityUnit.PER_METRE,
            ),
        )
    except ValueError as error:
        raise SimulatorInvalidRequestError(sanitize_paths(str(error))) from error

    bindings = {f"{b.role}:{b.path}": b.sha256 for b in transient.source_bindings}
    conditions_dump = {
        "drive": drive.model_dump(mode="json"),
        "method": pop.method,
    }
    trajectory_sha = hashlib.sha256(json.dumps({
        "model": "ar_i_15_state_transient_maxwellian",
        "conditions": conditions_dump, "sources": bindings,
        "state_ids": solution.state_ids,
    }, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8"))
    for array in (solution.time_s, solution.populations_m3):
        trajectory_sha.update(np.ascontiguousarray(array, dtype="<f8").tobytes())
    times = solution.time_s
    return _CachedPhysicsEntry(
        cache_id=uuid.uuid4().hex[:12],
        request=legacy_request,
        scientific_spec=spec,
        numerical_options=numerical,
        species_mode="transient_ar_i",
        intrinsic=spectrum,
        emergent=spectrum,
        spectrum_sha256=_sha256_spectrum(spectrum),
        line_counts={"Ar I CR": len(transitions)},
        scientific_scope="15 态 Maxwellian 瞬态 CR，给定驱动和基态初值，光学薄源谱。",
        review_status="simulation_assumption_only",
        source_sha256_by_role=bindings,
        missing_physics=solution.missing_physics,
        transient_source=transient,
        transient_preview=VirtualTransientSourcePreview(
            trajectory_sha256=f"sha256:{trajectory_sha.hexdigest()}",
            method=solution.method,
            spectrum_time_s=snapshot_s,
            time_s=times.tolist(),
            electron_temperature_eV=np.interp(
                times, drive.time_s, drive.electron_temperature_eV,
            ).tolist(),
            electron_density_m3=np.interp(
                times, drive.time_s, drive.electron_density_m3,
            ).tolist(),
            population_by_state_m3={
                name: solution.populations_m3[:, column].tolist()
                for column, name in enumerate(solution.state_ids)
            },
            state_labels={
                "ar-i-ground": "Ar I 基态",
                **{level.level_id: level.display_name for level in transient.atomic.levels},
            },
        ),
    )


def _build_synthesize_response(
    service: Any,
    entry: _CachedPhysicsEntry,
    *,
    save_artifacts: bool,
    submitted_payload: dict[str, object],
) -> VirtualSynthesizeResponse:
    ident = _entry_identity(entry)
    spec = entry.resolved_spec()
    five_part = _five_part_for_entry(
        entry, code_sha256=ident.code_sha256, observation_sha256=None
    )
    ledger = build_spectral_domain_ledger(
        spec,
        physical_integration_nm=(
            float(entry.emergent.wavelength_m[0]) / _NM,
            float(entry.emergent.wavelength_m[-1]) / _NM,
        ),
    )
    run_id: str | None = None
    artifacts: dict[str, str] = {}
    if save_artifacts:
        spectra = {
            "intrinsic": entry.intrinsic,
            "emergent": entry.emergent,
            **(entry.species_spectra or {}),
        }
        transient_spectra = None
        source_preview = entry.transient_preview
        if source_preview is not None and (transient := entry.transient_source) is not None:
            try:
                transient_spectra = transient_spectral_arrays(
                    transient.solution,
                    transient.atomic,
                    entry.emergent,
                    snapshot_s=source_preview.spectrum_time_s,
                    gaussian_sigma_m=float(
                        spec.radiation_structure.gaussian_sigma_m or 20.0e-12
                    ),
                    lorentz_hwhm_m=float(spec.radiation_structure.lorentz_hwhm_m or 0.0),
                )
            except ValueError as error:
                raise SimulatorInvalidRequestError(sanitize_paths(str(error))) from error
        scope = {
            "scientific_scope": entry.scientific_scope,
            "missing_physics": entry.missing_physics,
            "review_status": entry.review_status,
            "coupling_regime": entry.coupling_regime,
            "n2_coupling_model": entry.n2_coupling_model,
            "simulation_assumption_only": True,
            "experimental_validation": False,
        }
        identities = {
            **ident.model_dump(mode="json"),
            "five_part_identity": five_part.model_dump(mode="json"),
            "domain_ledger": ledger.model_dump(mode="json"),
            "photon_energy_convention": entry.emergent.grid.photon_energy_convention.value,
            "spectrum_sha256": entry.spectrum_sha256,
        }
        run_id, artifacts = service._artifacts.write(
            submitted=submitted_payload,
            result={
                "run_mode": "pure_physical_source",
                "species_mode": entry.species_mode,
                "wavelength_medium": entry.emergent.grid.wavelength_medium.value,
                "resolved_scientific_spec": spec.model_dump(mode="json"),
                "identities": identities,
                "scope": scope,
                "sources": entry.source_sha256_by_role or {},
                "line_counts": entry.line_counts,
                "broadband_summary": (
                    None
                    if entry.broadband_summary is None
                    else entry.broadband_summary.model_dump(mode="json")
                ),
                "composition_inventory": (
                    None
                    if entry.composition_inventory is None
                    else entry.composition_inventory.model_dump(mode="json")
                ),
                "kinetics_diagnostics": (
                    None
                    if entry.kinetics_diagnostics is None
                    else entry.kinetics_diagnostics.model_dump(mode="json")
                ),
                "spectra": {name: spectrum_record(s) for name, s in spectra.items()},
                "transient_source": (
                    None
                    if source_preview is None
                    else source_preview.model_dump(mode="json")
                ),
            },
            manifest={
                "unified_manifest_schema": UNIFIED_RUN_MANIFEST_SCHEMA,
                "task_id": "SPEC_SYNTHESIZE",
                "run_kind": "source",
                "parent_run_id": None,
                "execution_status": "completed",
                "run_mode": "pure_physical_source",
                "species_mode": entry.species_mode,
                "wavelength_medium": entry.emergent.grid.wavelength_medium.value,
                "identities": identities,
                "sources": entry.source_sha256_by_role or {},
                "scope": scope,
            },
            transient_spectra=transient_spectra,
        )
        with service._lock:
            service._archived_source_runs[entry.cache_id] = run_id
    return VirtualSynthesizeResponse(
        physics_cache_id=entry.cache_id,
        species_mode=entry.species_mode,
        wavelength_medium=entry.emergent.grid.wavelength_medium.value,
        spectrum_sha256=entry.spectrum_sha256,
        source_identity=ident,
        line_counts=entry.line_counts,
        scientific_scope=entry.scientific_scope,
        review_status=entry.review_status,
        source_sha256_by_role=entry.source_sha256_by_role or {},
        missing_physics=entry.missing_physics,
        transient_source=entry.transient_preview,
        coupling_regime=entry.coupling_regime,
        n2_coupling_model=entry.n2_coupling_model,
        photon_energy_convention=entry.emergent.grid.photon_energy_convention.value,
        five_part_identity=five_part,
        domain_ledger=ledger,
        resolved_scientific_spec=spec.model_dump(mode="json"),
        broadband_summary=entry.broadband_summary,
        composition_inventory=entry.composition_inventory,
        kinetics_diagnostics=entry.kinetics_diagnostics,
        run_id=run_id,
        artifacts=artifacts,
        spectrum=_spectrum_curves(
            entry.emergent.wavelength_m, entry.intrinsic.spectral_density,
            entry.emergent.spectral_density, species=entry.species_spectra,
        ),
    )

