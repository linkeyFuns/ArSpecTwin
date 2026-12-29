"""Decoupled virtual instrument observation and optics helpers delegated by VirtualLabService."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from arspectwin.instrument.acquisition import ScanAcquisitionBlockedError
from arspectwin.instrument.virtual_twin import (
    DerivedGratingOptics,
    GratingOpticsSpec,
    VirtualInstrumentConfig,
    derive_grating_spectrometer_parameters,
)
from arspectwin.simulate.authoritative_entries import (
    observe_steady_spectrum_with_virtual_instrument,
    observe_transient_solution_with_virtual_instrument,
)
from arspectwin.simulate.capability_registry import evaluate_scientific_compatibility
from arspectwin.simulate.layer_contracts import (
    FivePartRunIdentity,
    build_spectral_domain_ledger,
)
from arspectwin.simulate.virtual_observation import VirtualObservationResult
from backend.code_identity import UNIFIED_RUN_MANIFEST_SCHEMA
from backend.errors import SimulatorInvalidRequestError
from backend.runs import sanitize_paths
from backend.virtual_lab_cache import (
    _entry_identity,
    _five_part_for_entry,
    _n2_applicability,
    _preview_indices,
    _spectrum_curves,
)
from backend.virtual_lab_results import (
    VirtualSourceIdentity,
    observation_arrays,
    observation_identity,
    spectrum_record,
    transient_spectral_arrays,
)
from backend.virtual_lab_schemas import (
    _NM,
    VirtualICCDReadout,
    VirtualObserveResponse,
    VirtualTimeResolvedCounts,
    _CachedPhysicsEntry,
)


def prepare_observation(
    service: Any,
    entry: _CachedPhysicsEntry,
    *,
    kinetics_recomputed: bool,
    instrument_enabled: bool,
    instrument: VirtualInstrumentConfig | None,
    random_seed: int | None,
    replaying_archive: bool = False,
) -> tuple[
    VirtualInstrumentConfig,
    bool,
    VirtualObservationResult,
    VirtualSourceIdentity,
    FivePartRunIdentity,
    VirtualObserveResponse,
    Any,
    str,
    Any,
    dict[str, Any],
]:
    """Validate compatibility, run instrument observation, and build the response."""
    spec = entry.resolved_spec()
    wl_src = entry.emergent.wavelength_m
    src_lo_nm = float(wl_src[0]) / _NM
    src_hi_nm = float(wl_src[-1]) / _NM

    if not instrument_enabled or instrument is None:
        cfg = VirtualInstrumentConfig(
            config_id="ideal-physical-off",
            label="无仪器（纯物理本征/出射谱）",
            mode="ideal",
            kind="ideal_spectrum",
            wavelength_medium=entry.emergent.grid.wavelength_medium,
            band_min_nm=src_lo_nm,
            band_max_nm=src_hi_nm,
            n_channels=min(int(wl_src.size), 2048),
        )
        enabled = False
    else:
        cfg = instrument
        enabled = cfg.kind != "ideal_spectrum"

    if enabled:
        compat = evaluate_scientific_compatibility(
            spec, cfg, numerical_options=entry.numerical_options,
            replaying_archive=replaying_archive,
        )
        if not compat.compatible:
            raise SimulatorInvalidRequestError("；".join(compat.rejection_reasons))

    try:
        if entry.transient_source is not None and enabled:
            obs = service._observe_transient(entry, cfg, random_seed=random_seed)
        else:
            obs = observe_steady_spectrum_with_virtual_instrument(
                entry.emergent, cfg, random_seed=random_seed
            )
    except (ValueError, ScanAcquisitionBlockedError) as err:
        raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err

    obs_ax = obs.observation_axis_m
    obs_exp = obs.expected_observation
    obs_smp = obs.sampled_observation
    unit = obs.observation_unit
    time_resolved = None
    gate_mean = None
    iccd_readout = None
    sampled_unit = unit if obs_smp is not None else None
    convolved = obs.convolved_spectral_density
    if (scan := obs.native_transient_sr430) is not None:
        obs_exp = scan.expected_total_counts
        obs_smp = None if obs_smp is None else obs_smp.sum(axis=1)
        unit = "counts (sum over native time bins per setpoint)"
        sampled_unit = unit if obs_smp is not None else None
        time_resolved = VirtualTimeResolvedCounts(
            time_bin_edges_s=scan.time_bin_edges_s.tolist(),
            time_bin_centers_s=(
                0.5 * (scan.time_bin_edges_s[:-1] + scan.time_bin_edges_s[1:])
            ).tolist(),
            bin_live_time_s=scan.bin_live_time_s.tolist(),
            expected_counts_by_wavelength_and_bin=scan.expected_counts_per_bin.tolist(),
            sampled_counts_by_wavelength_and_bin=(
                None if scan.sampled_counts_per_bin is None
                else scan.sampled_counts_per_bin.tolist()
            ),
            peak_instantaneous_rate_counts_s=scan.peak_instantaneous_rate_counts_s.tolist(),
            trigger_delay_s=scan.trigger_delay_s,
            trigger_jitter_std_s=scan.trigger_jitter_std_s,
        )
    elif (iccd := obs.iccd_readout) is not None:
        gate_mean = _spectrum_curves(
            obs.source_wavelength_m, obs.emergent_spectral_density,
            obs.emergent_spectral_density, convolved=convolved,
        )
        convolved = None
        unit = "linear counts (ICCD gain-amplified expectation)"
        sampled_unit = "ADC-quantized counts (full-well scale)" if obs_smp is not None else None
        assert obs.temporal_quadrature_panel_count is not None
        assert obs.temporal_quadrature_relative_error_estimate is not None
        iccd_readout = VirtualICCDReadout(
            expected_primary_photoelectrons=iccd.expected_primary_photoelectrons.tolist(),
            linear_variance_counts2=iccd.linear_variance_counts2.tolist(),
            expected_full_well_mask=iccd.expected_full_well_mask.tolist(),
            sampled_saturated_mask=(
                None if iccd.sampled_readout is None
                else iccd.sampled_readout.saturated_mask.tolist()
            ),
            gate_integration_panels=obs.temporal_quadrature_panel_count,
            gate_integration_relative_error_estimate=obs.temporal_quadrature_relative_error_estimate,
        )

    # Preview only the dense ideal axis. Instrument channels and time bins are native data.
    if not enabled and obs_ax.size > 2048:
        o_idx = _preview_indices(int(obs_ax.size), obs_exp)
        obs_ax = obs_ax[o_idx]
        obs_exp = obs_exp[o_idx]
        if obs_smp is not None:
            obs_smp = obs_smp[o_idx]

    hund_n2 = spec.radiation_structure.molecular_coupling == "hund_case_b_spin_summed"
    identity = _entry_identity(entry)
    full_observation_arrays = observation_arrays(obs)
    bound_observation = observation_identity(
        identity, config_sha256=cfg.config_sha256, seed=random_seed,
        observation=obs, arrays=full_observation_arrays,
    )
    five_part = _five_part_for_entry(
        entry,
        code_sha256=identity.code_sha256,
        observation_sha256=bound_observation if enabled else None,
    )
    phys_bounds_nm = (
        (
            float(obs.physical_integration_bounds_m[0]) / _NM,
            float(obs.physical_integration_bounds_m[1]) / _NM,
        )
        if obs.physical_integration_bounds_m is not None
        else (float(wl_src[0]) / _NM, float(wl_src[-1]) / _NM)
    )
    ledger = build_spectral_domain_ledger(
        spec,
        physical_integration_nm=phys_bounds_nm,
        instrument=cfg if enabled else None,
        detector_axis_nm=(
            (float(obs.observation_axis_m[0]) / _NM, float(obs.observation_axis_m[-1]) / _NM)
            if enabled and obs.observation_axis_m.size > 0
            else None
        ),
    )
    response = VirtualObserveResponse(
        physics_cache_id=entry.cache_id,
        kinetics_recomputed=kinetics_recomputed,
        species_mode=entry.species_mode,
        wavelength_medium=entry.emergent.grid.wavelength_medium.value,
        spectrum_sha256=entry.spectrum_sha256,
        source_identity=identity, observation_sha256=bound_observation,
        instrument_enabled=enabled,
        config_id=cfg.config_id,
        config_sha256=cfg.config_sha256,
        mode=cfg.mode,
        kind=cfg.kind,
        capability_level=obs.output_capability,
        calibrated_absolute_counts=obs.calibrated_absolute_counts,
        simulation_assumption_only=obs.simulation_assumption_only,
        degradation_reasons=obs.degradation_reasons,
        assumption_parameters=obs.capability.assumption_parameters,
        provenance_summary=obs.capability.provenance_summary,
        parameter_roles=obs.capability.parameter_roles,
        scientific_scope=entry.scientific_scope,
        review_status=entry.review_status,
        source_sha256_by_role=entry.source_sha256_by_role or {},
        missing_physics=entry.missing_physics, transient_source=entry.transient_preview,
        coupling_regime=entry.coupling_regime, n2_coupling_model=entry.n2_coupling_model,
        time_resolved_counts=time_resolved, gate_mean_spectrum=gate_mean,
        iccd_readout=iccd_readout,
        applicability_notes=_n2_applicability(cfg, obs.output_capability) if hund_n2 else (),
        line_counts=entry.line_counts,
        spectrum=_spectrum_curves(
            wl_src, entry.intrinsic.spectral_density, entry.emergent.spectral_density,
            convolved=convolved, species=entry.species_spectra,
        ),
        observation_axis_nm=(obs_ax / _NM).tolist(),
        observation_unit=unit,
        sampled_observation_unit=sampled_unit,
        expected_observation=obs_exp.tolist(),
        sampled_observation=(None if obs_smp is None else obs_smp.tolist()),
        photon_energy_convention=entry.emergent.grid.photon_energy_convention.value,
        five_part_identity=five_part,
        domain_ledger=ledger,
        resolved_scientific_spec=spec.model_dump(mode="json"),
        broadband_summary=entry.broadband_summary,
        composition_inventory=entry.composition_inventory,
        kinetics_diagnostics=entry.kinetics_diagnostics,
    )
    return (
        cfg,
        enabled,
        obs,
        identity,
        five_part,
        response,
        ledger,
        bound_observation,
        scan,
        full_observation_arrays,
    )


def finalize_observation_artifacts(
    service: Any,
    entry: _CachedPhysicsEntry,
    *,
    cfg: VirtualInstrumentConfig,
    obs: VirtualObservationResult,
    identity: VirtualSourceIdentity,
    five_part: FivePartRunIdentity,
    response: VirtualObserveResponse,
    ledger: Any,
    bound_observation: str,
    scan: Any,
    full_observation_arrays: dict[str, Any],
    resolved_parent_run_id: str | None,
    save_artifacts: bool,
    submitted_payload_builder: Callable[[VirtualInstrumentConfig], dict[str, object]],
) -> VirtualObserveResponse:
    """Persist full observation artifacts when requested and attach parent lineage."""
    spec = entry.resolved_spec()
    if not save_artifacts:
        return response.model_copy(update={"parent_run_id": resolved_parent_run_id})

    spectra = {"intrinsic": entry.intrinsic, "emergent": entry.emergent,
               **(entry.species_spectra or {})}
    source_preview = entry.transient_preview
    transient_spectra = None
    if source_preview is not None and (transient := entry.transient_source) is not None:
        try:
            transient_spectra = transient_spectral_arrays(
                transient.solution, transient.atomic, entry.emergent,
                snapshot_s=source_preview.spectrum_time_s,
                gaussian_sigma_m=float(spec.radiation_structure.gaussian_sigma_m or 20.0e-12),
                lorentz_hwhm_m=float(spec.radiation_structure.lorentz_hwhm_m or 0.0),
            )
        except ValueError as error:
            raise SimulatorInvalidRequestError(sanitize_paths(str(error))) from error
    scope = {
        "scientific_scope": entry.scientific_scope, "missing_physics": entry.missing_physics,
        "review_status": entry.review_status,
        "applicability_notes": response.applicability_notes,
        "coupling_regime": entry.coupling_regime, "n2_coupling_model": entry.n2_coupling_model,
        "simulation_assumption_only": True, "experimental_validation": False,
    }
    identities = {
        **identity.model_dump(mode="json"),
        "five_part_identity": five_part.model_dump(mode="json"),
        "domain_ledger": ledger.model_dump(mode="json"),
        "photon_energy_convention": entry.emergent.grid.photon_energy_convention.value,
        "observation_sha256": bound_observation,
        "instrument_config_sha256": cfg.config_sha256, "spectrum_sha256": entry.spectrum_sha256,
    }
    run_id, artifacts = service._artifacts.write(
        submitted=submitted_payload_builder(cfg),
        result={
            "identities": identities,
            "wavelength_medium": entry.emergent.grid.wavelength_medium.value,
            "resolved_scientific_spec": spec.model_dump(mode="json"),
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
                None if source_preview is None else source_preview.model_dump(mode="json")
            ),
            "transient_spectra": None if transient_spectra is None else {
                "order": ["time_s", "wavelength_m"], "transfer": "optically_thin",
                "artifact": "transient-spectra.npz",
            },
            "observation": {
                "observation_unit": (
                    response.observation_unit if scan is None else obs.observation_unit
                ),
                "sampled_unit": (
                    obs.observation_unit
                    if scan is not None and obs.sampled_observation is not None
                    else response.sampled_observation_unit
                ),
                "temporal_regime": obs.temporal_regime, "capability": obs.output_capability,
                "wavelength_medium": obs.wavelength_medium,
                "temporal_quadrature_panel_count": obs.temporal_quadrature_panel_count,
                "temporal_quadrature_relative_error_estimate": (
                    obs.temporal_quadrature_relative_error_estimate
                ),
                "arrays": {
                    name: array.tolist() for name, array in full_observation_arrays.items()
                },
            },
            "scientific_scope": scope,
        },
        manifest={
            "unified_manifest_schema": UNIFIED_RUN_MANIFEST_SCHEMA,
            "task_id": "SPEC_OBSERVE",
            "run_kind": "observation",
            "parent_run_id": resolved_parent_run_id,
            "execution_status": "completed",
            "identities": identities, "sources": entry.source_sha256_by_role or {},
            "wavelength_medium": entry.emergent.grid.wavelength_medium.value,
            "science": scope, "instrument_configuration": cfg.model_dump(mode="json"),
        },
        transient_spectra=transient_spectra,
    )
    return response.model_copy(
        update={
            "run_id": run_id,
            "parent_run_id": resolved_parent_run_id,
            "artifacts": artifacts,
        }
    )


def _observe_transient(
    service: Any, entry: _CachedPhysicsEntry, config: VirtualInstrumentConfig, *,
    random_seed: int | None,
) -> VirtualObservationResult:
    source = entry.transient_source
    assert source is not None
    spec = entry.resolved_spec()
    if config.wavelength_medium != entry.emergent.grid.wavelength_medium:
        raise ValueError("瞬态工作台仪器与源谱必须使用相同的波长介质")
    return observe_transient_solution_with_virtual_instrument(
        source.solution, source.atomic, line_of_sight_m=source.solution.line_of_sight_m,
        config=config,
        intrinsic_gaussian_sigma_m=float(spec.radiation_structure.gaussian_sigma_m or 20.0e-12),
        intrinsic_lorentz_hwhm_m=float(spec.radiation_structure.lorentz_hwhm_m or 0.0),
        photon_energy_convention=entry.emergent.grid.photon_energy_convention,
        random_seed=random_seed,
    )



def derive_optics(service: Any, optics: GratingOpticsSpec) -> DerivedGratingOptics:
    try:
        return derive_grating_spectrometer_parameters(optics)
    except ValueError as err:
        raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err

