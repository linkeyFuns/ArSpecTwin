"""Explicit synthetic velocity-source transport and post-fit scoring, not experimental data."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy.constants import c

from arspectwin.infer.m1_counts import detector_count_standard_deviation_counts
from arspectwin.infer.m1_joint_backend_audit import _signal_agreement
from arspectwin.infer.m1_response_tilt_mismatch import response_tilt_model
from arspectwin.infer.m1_width_law_forward import M1WidthLawForward
from arspectwin.infer.m1_width_law_recovery import WidthLawMode, source_and_law
from arspectwin.instrument import simulate_general_spectrometer
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.m1_source_continuum import _source_continuum_shape
from arspectwin.spectra.gaussian_width_law import WavelengthCoordinate
from arspectwin.spectra.lines import intrinsic_spectrum


def cpu_total_counts(
    backend: M1WidthLawForward,
    grid_m: NDArray[np.float64],
    parameters_SI: Any,
    mode: WidthLawMode,
    exposure_s: float,
    max_ilsf_truncated_mass_fraction: float,
    trace: dict[str, Any] | None = None,
) -> NDArray[np.float64]:
    """Propagate line plus source continuum together; linear expectation, dark once, no RNG."""
    if not np.isfinite(exposure_s) or exposure_s <= 0 or backend.model.nonlinearity_curvature != 0:
        raise ValueError("positive exposure and linear detector required")
    grid = np.asarray(grid_m, dtype=float)
    if grid.ndim != 1 or grid.size < 3 or not np.isfinite(grid).all() or np.any(np.diff(grid) <= 0):
        raise ValueError("finite increasing source grid required")
    coordinate: WavelengthCoordinate = (
        "vacuum"
        if backend.model.wavelength_medium == WavelengthMedium.VACUUM
        else "air_constant_index_approximation"
    )
    state, law = source_and_law(parameters_SI, mode, coordinate)
    widths = backend.line_sigmas_m(law)
    density = intrinsic_spectrum(
        grid,
        backend.line_centers_m,
        backend.line_radiances_W_m2_sr(state),
        widths,
        np.zeros(widths.size),
    )
    density += state.source_background_amplitude_W_m2_sr_m * _source_continuum_shape(
        grid, state.background_slope_fraction
    )
    model = response_tilt_model(
        replace(backend.model, exposure_s=exposure_s), state.response_tilt_fraction
    )
    if trace is not None:
        trace["cpu_propagations"] = trace.get("cpu_propagations", 0) + 1
    return np.asarray(
        simulate_general_spectrometer(
            grid,
            density,
            model,
            rng=None,
            max_ilsf_truncated_mass_fraction=max_ilsf_truncated_mass_fraction,
            wavelength_medium=model.wavelength_medium,
        ).expected_linear_counts,
        dtype=np.float64,
    )


def generate_pair(
    backend: M1WidthLawForward,
    grid_m: NDArray[np.float64],
    parameters_velocity_SI: Any,
    exposure_s: float,
    fit_wavelength_bounds_m: tuple[float, float],
    max_ilsf_truncated_mass_fraction: float,
    relative_l2_tolerance: float,
    active_max_relative_tolerance: float,
    trace: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """CPU total expectation and fast self-control share CPU-defined weights and one mask."""
    result = trace if trace is not None else {}
    pixels = backend.model.pixel_centers_m.size
    result.update(
        status="generation_failed",
        cpu_counts=np.full(pixels, np.nan),
        fast_counts=np.full(pixels, np.nan),
        sigma_counts=np.full(pixels, np.nan),
        usable_mask=np.zeros(pixels, dtype=bool),
    )
    cpu = cpu_total_counts(
        backend,
        grid_m,
        parameters_velocity_SI,
        "constant_velocity",
        exposure_s,
        max_ilsf_truncated_mass_fraction,
        result,
    )
    result["cpu_counts"] = cpu
    coordinate: WavelengthCoordinate = (
        "vacuum"
        if backend.model.wavelength_medium == WavelengthMedium.VACUUM
        else "air_constant_index_approximation"
    )
    state, law = source_and_law(parameters_velocity_SI, "constant_velocity", coordinate)
    result["fast_predictions"] = result.get("fast_predictions", 0) + 1
    fast = backend.predict_counts_SI(state, law, exposure_s)
    result["fast_counts"] = fast
    if (
        cpu.shape != (pixels,)
        or fast.shape != cpu.shape
        or not np.isfinite(cpu).all()
        or np.any(cpu < 0)
    ):
        raise ValueError("finite nonnegative CPU counts on native pixels required")
    dark = backend.model.dark_rate_counts_s * exposure_s
    l2, maximum = _signal_agreement(cpu - dark, fast - dark)
    result.update(
        CPU_relative_l2=l2,
        CPU_active_max_relative=maximum,
        sigma_counts=detector_count_standard_deviation_counts(cpu, backend.model),
    )
    x = backend.model.pixel_centers_m
    geometry = (x >= fit_wavelength_bounds_m[0]) & (x < fit_wavelength_bounds_m[1])
    if backend.model.bad_pixel_indices:
        geometry[np.asarray(backend.model.bad_pixel_indices)] = False
    admitted = l2 <= relative_l2_tolerance and maximum <= active_max_relative_tolerance
    # A saturated sample is retained as blocked, not repaired by dropping its strongest pixels.
    saturated = bool(
        np.any(cpu[geometry] >= backend.model.full_well_counts)
        or np.any(fast[geometry] >= backend.model.full_well_counts)
    )
    status = (
        "generated"
        if admitted and not saturated and geometry.sum() >= 7
        else (
            "CPU_outside_tolerance"
            if not admitted
            else "saturated_source"
            if saturated
            else "insufficient_pixels"
        )
    )
    result.update(
        status=status,
        usable_mask=geometry if status == "generated" else np.zeros(pixels, dtype=bool),
        fit_pixel_count=int(geometry.sum()),
        saturated_fit_pixel=saturated,
        weighted_generation_difference_l2=float(
            np.linalg.norm((fast[geometry] - cpu[geometry]) / result["sigma_counts"][geometry])
        ),
    )
    return result


def score_velocity_source(
    estimate: Any, mode: WidthLawMode, truth: Any, pivot: float
) -> dict[str, Any]:
    """Post-fit only. Mismatched wavelength width is scored as equivalent sigma, not velocity."""
    p, t = np.asarray(estimate, dtype=float), np.asarray(truth, dtype=float)
    if (
        mode not in ("constant_velocity", "constant_wavelength")
        or not np.isfinite(pivot)
        or pivot <= 0
    ):
        raise ValueError("declared law and positive finite display pivot required")
    source_and_law(p, mode, "vacuum")
    source_and_law(t, "constant_velocity", "vacuum")
    common_p, common_t = p.copy(), t.copy()
    common_p[2] = p[2] * pivot / c if mode == "constant_velocity" else p[2]
    common_t[2] = t[2] * pivot / c
    delta = common_p - common_t
    relative = [
        float(d / base) if base != 0 else None for d, base in zip(delta, common_t, strict=True)
    ]
    return dict(
        common_absolute_errors_SI=delta.tolist(),
        common_relative_errors=relative,
        common_units_SI=["K", "m^-2", "m", "W m^-2 sr^-1 m^-1", "1", "1"],
        width_score_kind="sigma_at_declared_display_pivot_not_independent_line_measurement",
        display_pivot_wavelength_m=pivot,
        velocity_relative_error=float(p[2] / t[2] - 1) if mode == "constant_velocity" else None,
        relative_error_undefined_indices=np.flatnonzero(common_t == 0).tolist(),
        error_is_synthetic_design_error_not_experimental_accuracy=True,
    )
