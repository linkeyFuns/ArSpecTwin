"""Cache entry identity, preview slicing, and response summary helpers for VirtualLabService."""

from __future__ import annotations

import hashlib
from typing import Any

import numpy as np
from numpy.typing import NDArray

from arspectwin.instrument.virtual_twin import (
    InstrumentCapabilityLevel,
    VirtualInstrumentConfig,
)
from arspectwin.simulate.broadband_forward import (
    BroadbandForwardParameters,
    BroadbandSourceResult,
)
from arspectwin.simulate.composition_closure import inventory_for_population
from arspectwin.simulate.layer_contracts import (
    FivePartRunIdentity,
    build_five_part_identity,
)
from arspectwin.simulate.scientific_spec import (
    BoltzmannNeutralGasPopulationSpec,
    BoltzmannUpperColumnPopulationSpec,
    SpectralRepresentationSpec,
)
from arspectwin.spectra.contract_v2 import (
    SpectrumV2,
)
from backend.errors import (
    SimulatorInvalidRequestError,
)
from backend.virtual_lab_results import (
    VirtualSourceIdentity,
    source_identity,
)
from backend.virtual_lab_schemas import (
    _NM,
    ArgonChargeInventorySummary,
    BroadbandRadiationSummary,
    VirtualPhysicsRequest,
    VirtualSpectrumCurves,
    _CachedPhysicsEntry,
)


def _recover_archived_doppler_temperature(submitted: dict[str, Any]) -> bool:
    """Recover the pre-R8 fallback after archive integrity checks, in memory only."""
    physics = submitted.get("physics")
    if not isinstance(physics, dict) or physics.get("species_mode") not in ("ar_i", "ar_i_ar_ii"):
        return False
    spec = physics.get("scientific_spec")
    if not isinstance(spec, dict):
        return False
    radiation = spec.get("radiation_structure")
    if not isinstance(radiation, dict) or radiation.get("gas_temperature_K") is not None:
        return False
    if radiation.get("broadening_mode", "doppler_gas_temperature") != "doppler_gas_temperature":
        return False
    radiation["gas_temperature_K"] = physics.get("gas_temperature_K", 600.0)
    return True


def _preview_indices(size: int, *arrays: NDArray[np.float64]) -> NDArray[np.intp]:
    if size <= 2048:
        return np.arange(size, dtype=np.intp)
    edges = np.linspace(0, size - 1, 512, dtype=np.intp)
    picked: list[int] = [0, size - 1]
    for lo, hi in zip(edges[:-1], edges[1:], strict=True):
        if hi > lo:
            for arr in arrays:
                seg = arr[lo:hi]
                picked.append(int(lo + np.argmax(seg)))
                picked.append(int(lo + np.argmin(seg)))
    return np.unique(np.asarray(picked, dtype=np.intp))


def _sha256_spectrum(spec: SpectrumV2) -> str:
    h = hashlib.sha256()
    h.update(spec.grid.wavelength_medium.value.encode("utf-8"))
    h.update(np.ascontiguousarray(spec.wavelength_m, dtype="<f8").tobytes())
    h.update(np.ascontiguousarray(spec.spectral_density, dtype="<f8").tobytes())
    return "sha256:" + h.hexdigest()


def _entry_identity(entry: _CachedPhysicsEntry) -> VirtualSourceIdentity:
    spec = entry.resolved_spec()
    fields: dict[str, Any] = spec.active_physical_state_payload()
    if isinstance(spec.population_model, BoltzmannUpperColumnPopulationSpec):
        fields["normalization_line_window_nm"] = [
            spec.spectral_representation.source_min_nm,
            spec.spectral_representation.source_max_nm,
        ]
    pop_dump = fields.get("population_model")
    if isinstance(pop_dump, dict) and isinstance(pop_dump.get("eedf_distribution"), dict):
        pop_dump["eedf_distribution"] = {
            k: v for k, v in pop_dump["eedf_distribution"].items() if k != "description"
        }
    numerical: dict[str, Any] = {
        "wavelength_medium": spec.spectral_representation.wavelength_medium.value,
        "source_min_nm": spec.spectral_representation.source_min_nm,
        "source_max_nm": spec.spectral_representation.source_max_nm,
        "source_sampling_fwhm_nm": spec.spectral_representation.source_sampling_fwhm_nm,
    }
    if entry.numerical_options.source_grid_points is not None:
        numerical["source_grid_points"] = entry.numerical_options.source_grid_points
    if entry.transient_preview is not None:
        if isinstance(pop_dump, dict):
            numerical["transient_method"] = pop_dump.pop("method", entry.transient_preview.method)
        numerical["trajectory_sha256"] = entry.transient_preview.trajectory_sha256
    return source_identity(
        model=entry.species_mode, physical_parameters=fields,
        source_sha256=entry.source_sha256_by_role or {}, numerical_settings=numerical,
        spectra={"intrinsic": entry.intrinsic, "emergent": entry.emergent,
                 **(entry.species_spectra or {})},
    )


def _five_part_for_entry(
    entry: _CachedPhysicsEntry,
    *,
    code_sha256: str,
    observation_sha256: str | None,
) -> FivePartRunIdentity:
    spec = entry.resolved_spec()
    return build_five_part_identity(
        spec,
        source_sha256_by_role=entry.source_sha256_by_role or {},
        code_sha256=code_sha256,
        trajectory_sha256=(
            entry.transient_preview.trajectory_sha256
            if entry.transient_preview is not None
            else None
        ),
        observation_sha256=observation_sha256,
    )


def _spectrum_curves(
    wavelength_m: NDArray[np.float64], intrinsic: NDArray[np.float64],
    emergent: NDArray[np.float64], *, convolved: NDArray[np.float64] | None = None,
    species: dict[str, SpectrumV2] | None = None,
) -> VirtualSpectrumCurves:
    components = {name: spec.spectral_density for name, spec in (species or {}).items()}
    arrays = [intrinsic, emergent, *components.values()]
    if convolved is not None:
        arrays.append(convolved)
    idx = _preview_indices(int(wavelength_m.size), *arrays)
    return VirtualSpectrumCurves(
        wavelength_nm=(wavelength_m[idx] / _NM).tolist(),
        intrinsic_W_m2_sr_nm=(intrinsic[idx] * _NM).tolist(),
        emergent_W_m2_sr_nm=(emergent[idx] * _NM).tolist(),
        convolved_W_m2_sr_nm=(None if convolved is None else (convolved[idx] * _NM).tolist()),
        full_point_count=int(wavelength_m.size),
        species_W_m2_sr_nm={
            name: (values[idx] * _NM).tolist() for name, values in components.items()
        },
    )


def _bounded_n2_grid_from_rep(
    rep: SpectralRepresentationSpec, *, sigma_nm: float | None = None,
) -> NDArray[np.float64]:
    spacing_nm = min(rep.source_sampling_fwhm_nm / 6.0, 0.005)
    if sigma_nm is not None:
        spacing_nm = min(spacing_nm, sigma_nm / 3.0)
    size = max(int(np.ceil((rep.source_max_nm - rep.source_min_nm) / spacing_nm)) + 1, 200)
    if size > 80_000:
        raise SimulatorInvalidRequestError("N₂ 源谱采样点数超过工作台预算（> 80000）")
    return np.linspace(rep.source_min_nm * _NM, rep.source_max_nm * _NM, size)


def _bounded_n2_grid(
    req: VirtualPhysicsRequest, *, sigma_nm: float | None = None,
) -> NDArray[np.float64]:
    """Compatibility helper forwarding legacy flat request to _bounded_n2_grid_from_rep."""
    return _bounded_n2_grid_from_rep(
        req.resolve_scientific_spec().spectral_representation,
        sigma_nm=sigma_nm,
    )


def _broadband_summary_from_result(
    params: BroadbandForwardParameters, result: BroadbandSourceResult
) -> BroadbandRadiationSummary:
    return BroadbandRadiationSummary(
        broadening_mode=params.broadening_mode,
        self_absorption_mode=params.self_absorption_mode,
        include_continuum=params.include_continuum,
        equivalent_pressure_Pa=result.assumptions.pressure_Pa,
        max_natural_hwhm_pm=result.assumptions.maximum_natural_hwhm_pm,
        max_vdw_hwhm_pm=result.assumptions.maximum_vdw_hwhm_pm,
        max_stark_hwhm_pm=result.assumptions.maximum_stark_hwhm_pm,
        stark_model=result.assumptions.stark_model,
        max_line_center_optical_depth=result.lines.maximum_center_optical_depth,
        optically_thick_line_count=result.lines.optically_thick_count,
        transmission_ratio=result.radiance.transmission_ratio,
        continuum_total_W_m2_sr=result.radiance.continuum_total_W_m2_sr,
        free_free_W_m2_sr=result.radiance.free_free_W_m2_sr,
        free_bound_W_m2_sr=result.radiance.free_bound_W_m2_sr,
    )


def _argon_inventory_summary(
    population: BoltzmannNeutralGasPopulationSpec,
    electron_density_m3: float | None,
) -> ArgonChargeInventorySummary:
    inventory, violations = inventory_for_population(population, electron_density_m3)
    if violations:
        raise ValueError("；".join(violations))
    return ArgonChargeInventorySummary(
        ar_ii_abundance_parameterization=inventory.ar_ii_abundance_parameterization,
        ar_ii_excitation_temperature_eV=inventory.ar_ii_excitation_temperature_eV,
        charge_balance_mode=inventory.charge_balance_mode,
        quasineutral_enforced=inventory.quasineutral_enforced,
        argon_density_m3=inventory.argon_density_m3,
        ion_density_m3=inventory.ion_density_m3,
        total_argon_density_m3=inventory.total_argon_density_m3,
        declared_total_argon_density_m3=inventory.declared_total_argon_density_m3,
        required_electron_density_m3=inventory.required_electron_density_m3,
        input_electron_density_m3=inventory.input_electron_density_m3,
        argon_nuclei_residual_m3=inventory.argon_nuclei_residual_m3,
        charge_number_residual_m3=inventory.charge_number_residual_m3,
        nuclei_consistent=inventory.nuclei_consistent,
        quasineutral_consistent=inventory.quasineutral_consistent,
        consistent=inventory.consistent,
    )


def _n2_applicability(
    config: VirtualInstrumentConfig,
    capability: InstrumentCapabilityLevel,
) -> tuple[str, ...]:
    omitted = "Hund case (b) 省略三重态精细结构。"
    if capability == "ideal_physical_only":
        return (omitted + "可用三重态参考谱对照理想源谱。",)
    if config.kind == "scanning_monochromator":
        return (omitted + "矩形通带宽度不可直接套用 Gaussian 0.25 nm 的数值验证边界。",)
    start = config.ilsf_fwhm_nm.value
    assert start is not None
    end = config.ilsf_fwhm_end_nm.value if config.ilsf_fwhm_end_nm is not None else start
    assert end is not None
    if min(start, end) < 0.25:
        return (omitted + "最小仪器 FWHM 小于 0.25 nm，建议用三重态参考谱核对混线及转动温度。",)
    if config.ilsf_lorentz_fraction.value != 0.0 or start != end:
        return (omitted + "0.25 nm 的既有证据限于固定 Gaussian 线型。",)
    return (omitted + "既有固定 Gaussian 对照限于 650 K 的 (0,0) 带及 0.25、0.50 nm。",)

