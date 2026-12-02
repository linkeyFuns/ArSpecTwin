"""Named SI state and width-law forward API; reuse saved continuum, no hidden CPU rebuild."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

import numpy as np
from numpy.typing import NDArray
from pydantic import Field
from scipy.constants import Boltzmann, elementary_charge

from arspectwin.atomic import load_atomic_snapshot, load_line_selection, match_line_selection
from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.infer.m1_response_tilt_mismatch import response_tilt_model
from arspectwin.instrument import GeneralSpectrometerModel
from arspectwin.instrument.bilinear_continuum import BilinearContinuumBasis
from arspectwin.instrument.linewise_gaussian import LinewiseGaussianOperator
from arspectwin.schemas import AtomicSnapshot, StrictModel, Transition, WavelengthMedium
from arspectwin.spectra import atomic_m1_line_radiance
from arspectwin.spectra.gaussian_width_law import GaussianWidthLaw


class M1WidthSourceState(StrictModel):
    """Excitation temperature in K, not electron or heavy-particle temperature."""

    excitation_temperature_K: float = Field(gt=0, allow_inf_nan=False)
    total_upper_column_density_m2: float = Field(gt=0, allow_inf_nan=False)
    source_background_amplitude_W_m2_sr_m: float = Field(ge=0, allow_inf_nan=False)
    response_tilt_fraction: float = Field(gt=-1, lt=1, allow_inf_nan=False)
    background_slope_fraction: float = Field(gt=-1, lt=1, allow_inf_nan=False)


@dataclass(frozen=True)
class M1WidthLawForward:
    snapshot: AtomicSnapshot
    transitions: tuple[Transition, ...]
    model: GeneralSpectrometerModel  # Unit exposure, so saved corners are rates.
    basis: BilinearContinuumBasis
    endpoint_operators: tuple[LinewiseGaussianOperator, LinewiseGaussianOperator]

    @property
    def line_centers_m(self) -> NDArray[np.float64]:
        return np.array([line.wavelength_nm * 1e-9 for line in self.transitions])

    def line_radiances_W_m2_sr(self, state: M1WidthSourceState) -> NDArray[np.float64]:
        return atomic_m1_line_radiance(
            self.snapshot,
            self.transitions,
            excitation_temperature_eV=state.excitation_temperature_K
            * Boltzmann
            / elementary_charge,
            total_upper_column_density_m2=state.total_upper_column_density_m2,
        ).integrated_line_radiance_W_m2_sr

    def line_sigmas_m(self, law: GaussianWidthLaw) -> NDArray[np.float64]:
        coordinate = (
            "vacuum"
            if self.model.wavelength_medium == WavelengthMedium.VACUUM
            else "air_constant_index_approximation"
        )
        if law.wavelength_coordinate != coordinate:
            raise ValueError(
                "width-law wavelength coordinate differs from atomic/instrument medium"
            )
        return law.line_sigmas_m(self.line_centers_m)

    def predict_line_counts_SI(
        self, state: M1WidthSourceState, law: GaussianWidthLaw, exposure_s: float
    ) -> NDArray[np.float64]:
        if not np.isfinite(exposure_s) or exposure_s <= 0:
            raise ValueError("positive finite exposure_s required")
        # Validate both shape bounds even for a line-only call; no extrapolation.
        self.basis.unit_signal_counts(state.response_tilt_fraction, state.background_slope_fraction)
        radiance, widths = self.line_radiances_W_m2_sr(state), self.line_sigmas_m(law)
        lo, hi = (op.expected_linear_counts(radiance, widths) for op in self.endpoint_operators)
        rlo, rhi = self.basis.response_bounds
        u = (state.response_tilt_fraction - rlo) / (rhi - rlo)
        return np.asarray(((1 - u) * lo + u * hi) * exposure_s)

    def predict_counts_SI(
        self, state: M1WidthSourceState, law: GaussianWidthLaw, exposure_s: float
    ) -> NDArray[np.float64]:
        line = self.predict_line_counts_SI(state, law, exposure_s)
        unit = self.basis.unit_signal_counts(
            state.response_tilt_fraction, state.background_slope_fraction
        )
        return np.asarray(line + state.source_background_amplitude_W_m2_sr_m * unit * exposure_s)


def build_width_law_forward(
    model: GeneralSpectrometerModel,
    physical_bindings: list[dict[str, Any]],
    lower_SI: NDArray[np.float64],
    upper_SI: NDArray[np.float64],
    saved_corner_rate_counts_s: NDArray[np.float64],
) -> M1WidthLawForward:
    """Construct from pinned atomic data and supplied one-second continuum corners only."""
    check_sources(physical_bindings)
    sources = {}
    for role in ("atomic_snapshot", "line_selection"):
        found = [r for r in physical_bindings if r.get("role") == role]
        if len(found) != 1:
            raise ValueError("one pinned physical source required: " + role)
        sources[role] = found[0]["path"]
    snapshot = load_atomic_snapshot(sources["atomic_snapshot"]).snapshot
    transitions = match_line_selection(snapshot, load_line_selection(sources["line_selection"]))
    if {t.wavelength_medium for t in transitions} != {model.wavelength_medium}:
        raise ValueError("atomic line and instrument wavelength media differ")
    lo, hi = np.asarray(lower_SI, dtype=float), np.asarray(upper_SI, dtype=float)
    if (
        lo.shape != (6,)
        or hi.shape != (6,)
        or not np.isfinite(lo).all()
        or not np.isfinite(hi).all()
        or np.any(lo >= hi)
    ):
        raise ValueError("original six-parameter bounds must be finite and ordered")
    if saved_corner_rate_counts_s.shape != (4, model.pixel_centers_m.size):
        raise ValueError("saved continuum rate/native geometry mismatch")
    basis = BilinearContinuumBasis(
        (float(lo[4]), float(hi[4])),
        (float(lo[5]), float(hi[5])),
        saved_corner_rate_counts_s.copy(),
    )
    unit_model = replace(model, exposure_s=1.0)
    centers = [t.wavelength_nm * 1e-9 for t in transitions]
    endpoints = tuple(
        LinewiseGaussianOperator.from_model(response_tilt_model(unit_model, r), centers)
        for r in basis.response_bounds
    )
    return M1WidthLawForward(snapshot, transitions, unit_model, basis, (endpoints[0], endpoints[1]))
