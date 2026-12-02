"""M1 count-space forward and detector weighting contracts for recovery."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
from numpy.typing import ArrayLike, NDArray

from arspectwin.instrument import GaussianLineInstrumentOperator, GeneralSpectrometerModel
from arspectwin.schemas import AtomicSnapshot, Transition
from arspectwin.spectra import atomic_m1_line_radiance

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]


def detector_count_fit_mask(
    observed_counts: ArrayLike,
    model: GeneralSpectrometerModel,
    *,
    saturated_mask: ArrayLike | None = None,
    bad_pixel_mask: ArrayLike | None = None,
    cosmic_ray_mask: ArrayLike | None = None,
    saturation_margin_counts: float = 0.0,
) -> BoolArray:
    """Select finite detector pixels that are neither saturated nor explicitly corrupted."""

    counts = np.asarray(observed_counts, dtype=np.float64)
    pixel_count = model.pixel_edges_m.size - 1
    if counts.shape != (pixel_count,):
        raise ValueError("observed counts must match the instrument pixel count")
    if (
        not np.isfinite(saturation_margin_counts)
        or saturation_margin_counts < 0.0
        or saturation_margin_counts >= model.full_well_counts
    ):
        raise ValueError("saturation margin must lie in [0, full well)")
    mask = np.isfinite(counts)
    if saturated_mask is None:
        mask &= counts < model.full_well_counts - saturation_margin_counts
    else:
        saturated = np.asarray(saturated_mask, dtype=np.bool_)
        if saturated.shape != counts.shape:
            raise ValueError("saturated mask must match observed counts")
        mask &= ~saturated
    if bad_pixel_mask is not None:
        bad = np.asarray(bad_pixel_mask, dtype=np.bool_)
        if bad.shape != counts.shape:
            raise ValueError("bad-pixel mask must match observed counts")
        mask &= ~bad
    elif model.bad_pixel_indices:
        mask[np.asarray(model.bad_pixel_indices, dtype=np.int64)] = False
    if cosmic_ray_mask is not None:
        cosmic = np.asarray(cosmic_ray_mask, dtype=np.bool_)
        if cosmic.shape != counts.shape:
            raise ValueError("cosmic-ray mask must match observed counts")
        mask &= ~cosmic
    return np.asarray(mask, dtype=np.bool_)


def detector_count_standard_deviation_counts(
    observed_counts: ArrayLike,
    model: GeneralSpectrometerModel,
) -> FloatArray:
    """Estimate count uncertainty from plug-in shot, read, and ADC quantization variance."""

    counts = np.asarray(observed_counts, dtype=np.float64)
    if counts.ndim != 1 or not np.all(np.isfinite(counts)) or np.any(counts < 0.0):
        raise ValueError("observed counts must be a finite non-negative one-dimensional array")
    quantization_step = model.full_well_counts / float(2**model.adc_bits - 1)
    variance = (
        counts
        + model.read_noise_std_counts**2
        + quantization_step**2 / 12.0
    )
    return np.asarray(np.sqrt(variance), dtype=np.float64)


def make_m1_log_expected_count_forward(
    snapshot: AtomicSnapshot,
    transitions: tuple[Transition, ...],
    operator: GaussianLineInstrumentOperator,
    *,
    fit_mask: ArrayLike | None = None,
    fixed_intrinsic_gaussian_sigma_m: float | None = None,
) -> Callable[[FloatArray], FloatArray]:
    """Create an M1 expected-count model in natural-log space.

    The first two parameters are ``ln(excitation_temperature_eV)`` and
    ``ln(total_upper_column_density_m2)``. The third is
    ``ln(intrinsic_gaussian_sigma_m)`` unless a positive fixed width is supplied. The
    excitation temperature is not an electron temperature.
    """

    centers = np.array(
        [transition.wavelength_nm * 1e-9 for transition in transitions],
        dtype=np.float64,
    )
    if centers.shape != operator.line_centers_m.shape or not np.allclose(
        centers,
        operator.line_centers_m,
        rtol=1e-14,
        atol=0.0,
    ):
        raise ValueError("transition wavelengths do not match the line instrument operator")
    media = {transition.wavelength_medium for transition in transitions}
    if len(media) != 1 or next(iter(media)) is not operator.model.wavelength_medium:
        raise ValueError("transition and instrument wavelength media do not match")
    pixel_count = operator.model.pixel_edges_m.size - 1
    if fit_mask is None:
        selected = np.ones(pixel_count, dtype=np.bool_)
    else:
        selected = np.asarray(fit_mask, dtype=np.bool_)
        if selected.shape != (pixel_count,) or not np.any(selected):
            raise ValueError("fit mask must select at least one instrument pixel")
    if fixed_intrinsic_gaussian_sigma_m is not None and (
        not np.isfinite(fixed_intrinsic_gaussian_sigma_m)
        or fixed_intrinsic_gaussian_sigma_m <= 0.0
    ):
        raise ValueError("fixed intrinsic Gaussian sigma must be positive and finite")

    def forward(log_parameters: FloatArray) -> FloatArray:
        values = np.asarray(log_parameters, dtype=np.float64)
        expected_size = 3 if fixed_intrinsic_gaussian_sigma_m is None else 2
        if values.shape != (expected_size,) or not np.all(np.isfinite(values)):
            raise ValueError(f"M1 count model requires {expected_size} finite log parameters")
        physical = np.exp(values)
        excitation_temperature_eV = physical[0]
        total_upper_column_density_m2 = physical[1]
        intrinsic_gaussian_sigma_m = (
            physical[2]
            if fixed_intrinsic_gaussian_sigma_m is None
            else fixed_intrinsic_gaussian_sigma_m
        )
        lines = atomic_m1_line_radiance(
            snapshot,
            transitions,
            excitation_temperature_eV=float(excitation_temperature_eV),
            total_upper_column_density_m2=float(total_upper_column_density_m2),
        )
        counts = operator.expected_linear_counts(
            lines.integrated_line_radiance_W_m2_sr,
            float(intrinsic_gaussian_sigma_m),
        )
        return np.asarray(counts[selected], dtype=np.float64)

    return forward
