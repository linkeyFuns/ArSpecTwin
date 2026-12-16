"""Numerical identities and unabridged result records for the virtual workbench."""

from __future__ import annotations

import hashlib
from dataclasses import asdict
from typing import Any

import numpy as np
from numpy.typing import NDArray

from arspectwin.kinetics.transient_cr import TransientCRSolution
from arspectwin.run import _digest
from arspectwin.schemas import AtomicSnapshot, StrictModel
from arspectwin.simulate.virtual_observation import VirtualObservationResult
from arspectwin.spectra.contract_v2 import SpectrumV2
from arspectwin.spectra.cr import atomic_cr_spectrum
from backend.code_identity import CODE_IDENTITY

CODE_SHA256 = str(CODE_IDENTITY["source_tree_sha256"])


class VirtualSourceIdentity(StrictModel):
    physical_state_sha256: str
    spectral_representation_sha256: str
    code_sha256: str


def _array_binding(array: NDArray[Any]) -> dict[str, object]:
    """Hash bytes in a canonical byte order and bind the shape and numeric type."""
    array = np.ascontiguousarray(array, dtype=array.dtype.newbyteorder("<"))
    return {
        "shape": array.shape, "dtype": array.dtype.str,
        "sha256": f"sha256:{hashlib.sha256(array.tobytes()).hexdigest()}",
    }


def spectrum_record(spectrum: SpectrumV2) -> dict[str, object]:
    return {
        "grid": asdict(spectrum.grid),
        "source_wavelength_medium": spectrum.source_wavelength_medium,
        "wavelength_m": spectrum.wavelength_m.tolist(),
        "density_coordinate": spectrum.density_coordinate.tolist(),
        "spectral_density": spectrum.spectral_density.tolist(),
        "conservation": asdict(spectrum.conservation),
    }


def transient_spectral_arrays(
    solution: TransientCRSolution, atomic: AtomicSnapshot, spectrum: SpectrumV2, *,
    snapshot_s: float, gaussian_sigma_m: float, lorentz_hwhm_m: float,
) -> dict[str, NDArray[np.float64]]:
    """Evaluate the complete time × wavelength record on the solved output coordinates."""
    times = np.unique(np.append(solution.time_s, snapshot_s))
    wavelength = spectrum.wavelength_m
    if times.size * wavelength.size > 10_000_000:
        raise ValueError("瞬态科研产物超过 1000 万个时间×波长采样点")
    columns = []
    profiles = []
    for column, level_id in enumerate(solution.state_ids):
        transitions = tuple(line for line in atomic.transitions if line.upper_level_id == level_id)
        if not transitions:
            continue
        unit_profile = atomic_cr_spectrum(
            atomic, transitions, wavelength, population_by_level_m3={level_id: 1.0},
            line_of_sight_m=solution.line_of_sight_m, gaussian_sigma_m=gaussian_sigma_m,
            lorentz_hwhm_m=lorentz_hwhm_m, wavelength_medium=spectrum.grid.wavelength_medium,
            photon_energy_convention=spectrum.grid.photon_energy_convention,
        )
        columns.append(column)
        profiles.append(unit_profile.spectral_density_W_m2_sr_m)
    # Thin line emission is linear in upper-state population. Evaluate the existing profile
    # operator once per emitting state and reuse it at every exported time.
    density = solution.evaluate_at(times)[:, columns] @ np.stack(profiles)
    if not np.all(np.isfinite(density)):
        raise ValueError("瞬态科研产物含非有限谱密度")
    return {
        "time_s": times, "wavelength_m": wavelength,
        "intrinsic_and_emergent_density_W_m2_sr_m": density,
    }


def source_identity(
    *, model: str, physical_parameters: dict[str, Any], source_sha256: dict[str, str],
    numerical_settings: dict[str, Any], spectra: dict[str, SpectrumV2],
) -> VirtualSourceIdentity:
    physical = _digest({
        "schema": "virtual-physical-state/1", "model": model,
        "parameters": physical_parameters, "sources": source_sha256,
    })
    representation = _digest({
        "schema": "virtual-spectral-representation/1", "physical_state_sha256": physical,
        "code_sha256": CODE_SHA256, "settings": numerical_settings,
        "spectra": {name: {
            "declaration": asdict(spec.grid),
            "source_wavelength_medium": spec.source_wavelength_medium,
            "wavelength_m": _array_binding(spec.wavelength_m),
            "density_coordinate": _array_binding(spec.density_coordinate),
            "spectral_density": _array_binding(spec.spectral_density),
        } for name, spec in spectra.items()},
    })
    return VirtualSourceIdentity(
        physical_state_sha256=physical, spectral_representation_sha256=representation,
        code_sha256=CODE_SHA256,
    )


def observation_arrays(observation: VirtualObservationResult) -> dict[str, NDArray[Any]]:
    """Expose the original coordinates and arrays before any UI projection or downsampling."""
    arrays: dict[str, NDArray[Any]] = {
        "observation_axis_m": observation.observation_axis_m,
        "expected_observation": observation.expected_observation,
    }
    if observation.sampled_observation is not None:
        arrays["sampled_observation"] = observation.sampled_observation
    if observation.convolved_spectral_density is not None:
        arrays.update(
            instrument_grid_wavelength_m=observation.source_wavelength_m,
            convolved_density_W_m2_sr_m=observation.convolved_spectral_density,
        )
    if (array := observation.native_array) is not None:
        arrays["pixel_edges_m"] = array.pixel_edges_m
        if observation.iccd_readout is None and observation.sampled_observation is not None:
            arrays["sampled_saturated_mask"] = array.native.saturated_mask
    if (iccd := observation.iccd_readout) is not None:
        arrays.update(
            iccd_gate_mean_density_W_m2_sr_m=observation.emergent_spectral_density,
            iccd_expected_primary_photoelectrons=iccd.expected_primary_photoelectrons,
            iccd_linear_variance_counts2=iccd.linear_variance_counts2,
            iccd_expected_full_well_mask=iccd.expected_full_well_mask,
        )
        if iccd.sampled_readout is not None:
            arrays["sampled_saturated_mask"] = iccd.sampled_readout.saturated_mask
    if (steady := observation.native_sr430) is not None:
        arrays.update(
            time_bin_edges_s=steady.time_bin_edges_s,
            bin_live_time_s=steady.native.live_time_s,
            expected_counts_per_bin=steady.native.expected_counts_per_bin,
            signal_rate_counts_s=steady.native.signal_rate_counts_s,
        )
        if steady.native.sampled_raw_counts is not None:
            arrays["sampled_counts_per_setpoint"] = steady.native.sampled_raw_counts
    if (transient := observation.native_transient_sr430) is not None:
        arrays.update(
            time_bin_edges_s=transient.time_bin_edges_s,
            bin_live_time_s=transient.bin_live_time_s,
            expected_counts_per_bin=transient.expected_counts_per_bin,
            expected_counts_per_setpoint=transient.expected_total_counts,
            peak_instantaneous_rate_counts_s=transient.peak_instantaneous_rate_counts_s,
        )
        if transient.sampled_counts_per_bin is not None:
            arrays["sampled_counts_per_bin"] = transient.sampled_counts_per_bin
        if transient.per_trigger_jitter_extra_variance_per_bin is not None:
            arrays["per_trigger_jitter_extra_variance_per_bin"] = (
                transient.per_trigger_jitter_extra_variance_per_bin
            )
        if transient.per_trigger_bin_covariance is not None:
            arrays["per_trigger_bin_covariance"] = transient.per_trigger_bin_covariance
    return arrays


def observation_identity(
    source: VirtualSourceIdentity, *, config_sha256: str, seed: int | None,
    observation: VirtualObservationResult, arrays: dict[str, NDArray[Any]],
) -> str:
    return _digest({
        "schema": "virtual-observation/1",
        "source": source.model_dump(mode="json"), "config_sha256": config_sha256,
        "random_seed": seed, "unit": observation.observation_unit,
        "capability": observation.output_capability, "regime": observation.temporal_regime,
        "arrays": {name: _array_binding(array) for name, array in arrays.items()},
    })
