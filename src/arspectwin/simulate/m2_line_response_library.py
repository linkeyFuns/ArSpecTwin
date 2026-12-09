"""Fixed-profile numerical line basis for linear pre-saturation detector means."""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
from numpy.typing import ArrayLike, NDArray

from arspectwin.instrument.general import simulate_general_spectrometer
from arspectwin.schemas import AtomicSnapshot
from arspectwin.simulate.m2_population_spectrum_checked import PopulationSpectrumRequest
from arspectwin.spectra.lines import voigt_profile


@dataclass(frozen=True)
class LineResponseBasis:
    transition_ids: tuple[str, ...]
    pixel_centers_m: NDArray[np.float64]
    source_count_rate_per_radiance: NDArray[np.float64]
    profile_integral_errors: NDArray[np.float64]


def build_line_response_basis(
    snapshot: AtomicSnapshot, request: PopulationSpectrumRequest
) -> LineResponseBasis:
    """Propagate unit-radiance profiles with the original finite-grid instrument.

    Rows are counts/s per W m^-2 sr^-1 integrated branch radiance, dark excluded.
    Response/ILSF/pixel quadrature and finite support remain unchanged. Profiles
    are checked individually and never renormalized. All branches are included.
    A new basis is required when profiles, source grid or instrument optics change.
    Saturation, ADC and noise apply only after assembling the expected counts.
    """
    snapshot = AtomicSnapshot.model_validate(snapshot.model_dump())
    request = PopulationSpectrumRequest.model_validate(request.model_dump())
    model = request.instrument.to_model()
    if model.nonlinearity_curvature != 0:
        raise ValueError("linear detector required for reusable source count-rate basis")
    if not snapshot.transitions or {t.wavelength_medium for t in snapshot.transitions} != {
        request.instrument.wavelength_medium
    }:
        raise ValueError("nonempty atomic branches with matching wavelength medium required")
    intervals = int(
        np.ceil((request.source_max_nm - request.source_min_nm) / request.source_step_nm)
    )
    wavelength = np.linspace(request.source_min_nm, request.source_max_nm, intervals + 1) * 1e-9
    unit_model = replace(model, exposure_s=1.0, dark_rate_counts_s=0.0)
    rows, errors = [], []
    for transition in snapshot.transitions:
        center = transition.wavelength_nm * 1e-9
        if not wavelength[0] <= center <= wavelength[-1]:
            raise ValueError("source grid must cover all branch centers")
        profile = voigt_profile(
            wavelength, center, request.gaussian_sigma_nm * 1e-9, request.lorentz_hwhm_nm * 1e-9
        )
        error = abs(float(np.trapezoid(profile, wavelength)) - 1)
        if not np.isfinite(error) or error > request.max_relative_line_integral_error:
            raise ValueError(f"branch integral mismatch for {transition.transition_id}")
        rows.append(
            simulate_general_spectrometer(
                wavelength,
                profile,
                unit_model,
                wavelength_medium=unit_model.wavelength_medium,
            ).expected_linear_counts
        )
        errors.append(error)
    rates = np.stack(rows)
    if not np.isfinite(rates).all() or np.any(rates < 0):
        raise ValueError("invalid basis count rates")
    return LineResponseBasis(
        tuple(t.transition_id for t in snapshot.transitions),
        model.pixel_centers_m.copy(),
        rates,
        np.array(errors),
    )


def combine_line_radiances(
    line_radiance_W_m2_sr: ArrayLike, basis: LineResponseBasis
) -> NDArray[np.float64]:
    """Return source-only counts/s; caller must match columns to transition_ids."""
    radiance = np.asarray(line_radiance_W_m2_sr, dtype=np.float64)
    if (
        radiance.ndim != 2
        or radiance.shape[1] != len(basis.transition_ids)
        or not np.isfinite(radiance).all()
        or np.any(radiance < 0)
    ):
        raise ValueError("finite nonnegative case-by-branch radiances required")
    result = radiance @ basis.source_count_rate_per_radiance
    if not np.isfinite(result).all():
        raise ValueError("combined count-rate overflow")
    return result
