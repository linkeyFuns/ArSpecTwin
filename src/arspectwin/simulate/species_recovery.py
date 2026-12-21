"""Generic synthetic recovery of a species Boltzmann component using existing WLS fitting.

This module adds no optimizer or spectral model: it reuses
``fit_bounded_wls`` and the authoritative species-independent forward operator to
recover an effective excitation temperature and upper-state column density from a
supplied synthetic spectrum.  It never claims self-consistent kinetics or E4-E6.
"""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray

from arspectwin.infer.bounded_fit import BoundedFitSpec, BoundedParameter, fit_bounded_wls
from arspectwin.simulate.scientific_spec import ScientificModelSpec
from arspectwin.simulate.species_contract import (
    BoltzmannSpeciesPopulationComponent,
    SpeciesIndependentPopulationSpec,
)
from arspectwin.simulate.species_forward import synthesize_species_independent_spectrum

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class SpeciesBoltzmannRecoveryResult:
    status: Literal["fitted", "blocked"]
    reason_code: str | None
    species_id: str
    fitted_excitation_temperature_eV: float | None
    fitted_total_upper_column_density_m2: float | None
    objective: float | None
    evaluations: int
    evidence_level: Literal["E2", "E3"]
    synthetic_test_only: bool
    explicit_limitations: tuple[str, ...]


def recover_species_boltzmann_component(
    spec: ScientificModelSpec,
    species_id: str,
    observed_wavelength_m: ArrayLike,
    observed_spectral_density_W_m2_sr_m: ArrayLike,
    *,
    initial_excitation_temperature_eV: float,
    initial_total_upper_column_density_m2: float,
    temperature_bounds_eV: tuple[float, float] = (0.15, 10.0),
    column_bounds_m2: tuple[float, float] = (1.0e8, 1.0e24),
    standard_deviation_W_m2_sr_m: ArrayLike | float | None = None,
    max_evaluations: int = 120,
) -> SpeciesBoltzmannRecoveryResult:
    """Fit one Boltzmann upper-column component against a synthetic spectrum.

    The species model must use ``species_independent_population`` with a
    ``boltzmann_upper_column`` component for ``species_id``.  Observation x-coordinates
    must lie inside the model output window; interpolation is linear in wavelength.
    """
    pop = spec.population_model
    if not isinstance(pop, SpeciesIndependentPopulationSpec):
        raise ValueError("species recovery requires species_independent_population")
    component = pop.component_or_none(species_id)
    if component is None:
        raise ValueError(f"species recovery has no population component for {species_id!r}")
    if not isinstance(component, BoltzmannSpeciesPopulationComponent):
        raise ValueError(
            "species recovery currently supports boltzmann_upper_column components only"
        )
    wl = np.asarray(observed_wavelength_m, dtype=np.float64)
    observed = np.asarray(observed_spectral_density_W_m2_sr_m, dtype=np.float64)
    if wl.ndim != 1 or observed.shape != wl.shape or wl.size < 8:
        raise ValueError("observed wavelength and spectral density must be matching 1-D arrays")
    if not np.all(np.isfinite(wl)) or np.any(wl <= 0.0) or np.any(np.diff(wl) <= 0.0):
        raise ValueError("observed wavelength grid must be finite, positive and increasing")
    if not np.all(np.isfinite(observed)):
        raise ValueError("observed spectral density must be finite")
    rep = spec.spectral_representation
    lo = float(rep.source_min_nm) * 1.0e-9
    hi = float(rep.source_max_nm) * 1.0e-9
    if wl[0] < lo or wl[-1] > hi:
        raise ValueError("observed wavelength grid must lie inside the model source window")
    if standard_deviation_W_m2_sr_m is None:
        floor = max(float(np.max(observed)) * 1.0e-2, 1.0e-30)
        sigma = np.full(wl.shape, floor, dtype=np.float64)
    else:
        sigma = np.broadcast_to(
            np.asarray(standard_deviation_W_m2_sr_m, dtype=np.float64), wl.shape
        ).copy()
        if not np.all(np.isfinite(sigma)) or np.any(sigma <= 0.0):
            raise ValueError("standard deviations must be finite and positive")
    t_lo, t_hi = map(float, temperature_bounds_eV)
    n_lo, n_hi = map(float, column_bounds_m2)
    if not (0.0 < t_lo < t_hi <= 20.0):
        raise ValueError("temperature_bounds_eV must lie inside (0, 20] eV")
    if not (0.0 < n_lo < n_hi <= 1.0e26):
        raise ValueError("column_bounds_m2 must lie inside (0, 1e26] m^-2")
    if not (t_lo <= initial_excitation_temperature_eV <= t_hi):
        raise ValueError("initial_excitation_temperature_eV must lie inside bounds")
    if not (n_lo <= initial_total_upper_column_density_m2 <= n_hi):
        raise ValueError("initial_total_upper_column_density_m2 must lie inside bounds")
    if max_evaluations < 5:
        raise ValueError("max_evaluations must be at least 5")

    base_payload = spec.model_dump(mode="json")
    baseline = synthesize_species_independent_spectrum(spec)
    synthetic_only = baseline.synthetic_test_only
    evidence_level: Literal["E2", "E3"] = baseline.evidence_level

    def build_spec(log_t: float, log_n: float) -> ScientificModelSpec:
        payload = copy.deepcopy(base_payload)
        components = payload["population_model"]["components"]
        for entry in components:
            if entry["species_id"] == species_id:
                entry["excitation_temperature_eV"] = 10.0**log_t
                entry["total_upper_column_density_m2"] = 10.0**log_n
                break
        return ScientificModelSpec.model_validate(payload)

    def forward(log_parameters: FloatArray) -> FloatArray:
        values = np.asarray(log_parameters, dtype=np.float64)
        if values.shape != (2,) or not np.all(np.isfinite(values)):
            raise ValueError("recovery forward requires two finite log10 parameters")
        model = build_spec(float(values[0]), float(values[1]))
        result = synthesize_species_independent_spectrum(model)
        # Always fit the declared observable: emergent equals intrinsic when thin,
        # and includes uniform-slab self-absorption when enabled.
        grid_m = np.asarray(result.emergent_spectrum.wavelength_m, dtype=np.float64)
        density = np.asarray(result.emergent_spectrum.spectral_density, dtype=np.float64)
        return np.asarray(np.interp(wl, grid_m, density), dtype=np.float64)

    fit_spec = BoundedFitSpec(
        parameters=(
            BoundedParameter(
                name="log10_excitation_temperature_eV",
                lower=math.log10(t_lo),
                upper=math.log10(t_hi),
                initial=math.log10(initial_excitation_temperature_eV),
                scale=math.log10(t_hi) - math.log10(t_lo),
            ),
            BoundedParameter(
                name="log10_total_upper_column_density_m2",
                lower=math.log10(n_lo),
                upper=math.log10(n_hi),
                initial=math.log10(initial_total_upper_column_density_m2),
                scale=math.log10(n_hi) - math.log10(n_lo),
            ),
        ),
        max_evaluations=max_evaluations,
        relative_solution_tolerance=1.0e-4,
    )
    fit = fit_bounded_wls(observed, sigma, forward, fit_spec)
    limitations = (
        "synthetic_recovery_only_E3"
        if synthetic_only
        else "admitted_source_recovery_reported_as_E2_not_experimental_validation",
        "given_population_not_self_consistent_kinetics",
        "single_boltzmann_component_recovery_no_experimental_validation",
        f"fitted_observable_transfer_mode:{spec.transfer_model.mode}",
    )
    if fit.status != "fitted" or fit.parameters is None:
        return SpeciesBoltzmannRecoveryResult(
            status="blocked",
            reason_code=fit.reason_code,
            species_id=species_id,
            fitted_excitation_temperature_eV=None,
            fitted_total_upper_column_density_m2=None,
            objective=fit.objective,
            evaluations=fit.evaluations,
            evidence_level=evidence_level,
            synthetic_test_only=synthetic_only,
            explicit_limitations=limitations,
        )
    return SpeciesBoltzmannRecoveryResult(
        status="fitted",
        reason_code=None,
        species_id=species_id,
        fitted_excitation_temperature_eV=10.0 ** float(fit.parameters[0]),
        fitted_total_upper_column_density_m2=10.0 ** float(fit.parameters[1]),
        objective=fit.objective,
        evaluations=fit.evaluations,
        evidence_level=evidence_level,
        synthetic_test_only=synthetic_only,
        explicit_limitations=limitations,
    )


__all__ = ["SpeciesBoltzmannRecoveryResult", "recover_species_boltzmann_component"]
