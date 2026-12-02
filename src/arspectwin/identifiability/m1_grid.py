"""Assumption-grid local identifiability maps for M1 detector counts."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Literal

import numpy as np

from arspectwin.identifiability.local import finite_difference_jacobian, fisher_diagnostics
from arspectwin.infer.m1_counts import (
    detector_count_fit_mask,
    detector_count_standard_deviation_counts,
    make_m1_log_expected_count_forward,
)
from arspectwin.instrument.fast_lines import GaussianLineInstrumentOperator
from arspectwin.instrument.general import GeneralSpectrometerModel
from arspectwin.schemas import AtomicSnapshot, Transition

GridPointStatus = Literal["success", "insufficient_information", "model_failed"]


@dataclass(frozen=True)
class SpectralCoverage:
    """Inclusive wavelength window used as a simulated detector crop."""

    coverage_id: str
    wavelength_min_m: float
    wavelength_max_m: float

    def __post_init__(self) -> None:
        if not self.coverage_id:
            raise ValueError("coverage ID is required")
        if (
            not np.isfinite(self.wavelength_min_m)
            or not np.isfinite(self.wavelength_max_m)
            or self.wavelength_min_m <= 0.0
            or self.wavelength_max_m <= self.wavelength_min_m
        ):
            raise ValueError("coverage limits must be positive, finite, and increasing")


@dataclass(frozen=True)
class M1IdentifiabilityGridPoint:
    """One retained signal-resolution-coverage evaluation."""

    coverage_id: str
    wavelength_min_m: float
    wavelength_max_m: float
    selected_line_count: int
    unique_upper_level_count: int
    ilsf_fwhm_m: float
    ilsf_sampling_pixels: float
    total_upper_column_density_m2: float
    status: GridPointStatus
    peak_expected_counts: float | None = None
    peak_signal_counts: float | None = None
    peak_signal_to_noise: float | None = None
    saturated_pixel_count: int | None = None
    fit_pixel_count: int | None = None
    numerical_rank: int | None = None
    condition_number: float | None = None
    sigma_ln_excitation_temperature: float | None = None
    sigma_ln_total_upper_column_density: float | None = None
    sigma_ln_intrinsic_gaussian_sigma: float | None = None
    meets_fixed_fisher_rule: bool = False
    error_type: str | None = None
    error_message: str | None = None


@dataclass(frozen=True)
class M1IdentifiabilityGrid:
    """Complete grid result; failed or insufficient points remain present."""

    excitation_temperature_eV: float
    intrinsic_gaussian_sigma_m: float
    records: tuple[M1IdentifiabilityGridPoint, ...]


@dataclass(frozen=True)
class _GridCoordinates:
    coverage_id: str
    wavelength_min_m: float
    wavelength_max_m: float
    selected_line_count: int
    unique_upper_level_count: int
    ilsf_fwhm_m: float
    ilsf_sampling_pixels: float
    total_upper_column_density_m2: float


def _grid_point(
    coordinates: _GridCoordinates,
    status: GridPointStatus,
    *,
    peak_expected_counts: float | None = None,
    peak_signal_counts: float | None = None,
    peak_signal_to_noise: float | None = None,
    saturated_pixel_count: int | None = None,
    fit_pixel_count: int | None = None,
    numerical_rank: int | None = None,
    condition_number: float | None = None,
    sigma_ln_excitation_temperature: float | None = None,
    sigma_ln_total_upper_column_density: float | None = None,
    sigma_ln_intrinsic_gaussian_sigma: float | None = None,
    meets_fixed_fisher_rule: bool = False,
    error_type: str | None = None,
    error_message: str | None = None,
) -> M1IdentifiabilityGridPoint:
    return M1IdentifiabilityGridPoint(
        coverage_id=coordinates.coverage_id,
        wavelength_min_m=coordinates.wavelength_min_m,
        wavelength_max_m=coordinates.wavelength_max_m,
        selected_line_count=coordinates.selected_line_count,
        unique_upper_level_count=coordinates.unique_upper_level_count,
        ilsf_fwhm_m=coordinates.ilsf_fwhm_m,
        ilsf_sampling_pixels=coordinates.ilsf_sampling_pixels,
        total_upper_column_density_m2=coordinates.total_upper_column_density_m2,
        status=status,
        peak_expected_counts=peak_expected_counts,
        peak_signal_counts=peak_signal_counts,
        peak_signal_to_noise=peak_signal_to_noise,
        saturated_pixel_count=saturated_pixel_count,
        fit_pixel_count=fit_pixel_count,
        numerical_rank=numerical_rank,
        condition_number=condition_number,
        sigma_ln_excitation_temperature=sigma_ln_excitation_temperature,
        sigma_ln_total_upper_column_density=sigma_ln_total_upper_column_density,
        sigma_ln_intrinsic_gaussian_sigma=sigma_ln_intrinsic_gaussian_sigma,
        meets_fixed_fisher_rule=meets_fixed_fisher_rule,
        error_type=error_type,
        error_message=error_message,
    )


def evaluate_m1_identifiability_grid(
    snapshot: AtomicSnapshot,
    transitions: tuple[Transition, ...],
    base_instrument: GeneralSpectrometerModel,
    *,
    coverages: tuple[SpectralCoverage, ...],
    ilsf_fwhm_m: tuple[float, ...],
    total_upper_column_density_m2: tuple[float, ...],
    excitation_temperature_eV: float,
    intrinsic_gaussian_sigma_m: float,
    line_window_half_width_m: float,
    minimum_fit_pixels: int,
    relative_step_in_log_parameter_space: float = 1.0e-5,
    svd_relative_rank_threshold: float = 1.0e-10,
    maximum_sigma_ln_excitation_temperature: float = 0.1,
) -> M1IdentifiabilityGrid:
    """Evaluate a three-parameter Asimov-count Fisher map over explicit assumptions."""

    positive_scalars = (
        excitation_temperature_eV,
        intrinsic_gaussian_sigma_m,
        line_window_half_width_m,
        relative_step_in_log_parameter_space,
        svd_relative_rank_threshold,
        maximum_sigma_ln_excitation_temperature,
    )
    if any(not np.isfinite(value) or value <= 0.0 for value in positive_scalars):
        raise ValueError("grid scalar assumptions must be positive and finite")
    if minimum_fit_pixels < 3:
        raise ValueError("minimum fit pixels must be at least three")
    if not transitions or not coverages or not ilsf_fwhm_m or not total_upper_column_density_m2:
        raise ValueError("grid axes and transitions must be non-empty")
    if len({coverage.coverage_id for coverage in coverages}) != len(coverages):
        raise ValueError("coverage IDs must be unique")
    if any(
        coverage.wavelength_min_m < base_instrument.pixel_edges_m[0]
        or coverage.wavelength_max_m > base_instrument.pixel_edges_m[-1]
        for coverage in coverages
    ):
        raise ValueError("coverage must lie within the base instrument domain")
    if any(not np.isfinite(value) or value <= 0.0 for value in ilsf_fwhm_m):
        raise ValueError("ILSF FWHM values must be positive and finite")
    if any(
        not np.isfinite(value) or value <= 0.0
        for value in total_upper_column_density_m2
    ):
        raise ValueError("column-density values must be positive and finite")

    line_centers_m = np.asarray(
        [transition.wavelength_nm * 1e-9 for transition in transitions],
        dtype=np.float64,
    )
    pixel_centers_m = base_instrument.pixel_centers_m
    median_pixel_pitch_m = float(np.median(np.diff(base_instrument.pixel_edges_m)))
    dark_counts = base_instrument.dark_rate_counts_s * base_instrument.exposure_s
    records: list[M1IdentifiabilityGridPoint] = []

    for coverage in coverages:
        selected_lines = (
            (line_centers_m >= coverage.wavelength_min_m)
            & (line_centers_m <= coverage.wavelength_max_m)
        )
        selected_centers_m = line_centers_m[selected_lines]
        selected_transitions = tuple(
            transition
            for transition, selected in zip(transitions, selected_lines, strict=True)
            if selected
        )
        unique_upper_count = len(
            {transition.upper_level_id for transition in selected_transitions}
        )
        coverage_mask = (
            (pixel_centers_m >= coverage.wavelength_min_m)
            & (pixel_centers_m <= coverage.wavelength_max_m)
        )
        if selected_centers_m.size:
            line_window_mask = np.any(
                np.abs(
                    pixel_centers_m[:, np.newaxis]
                    - selected_centers_m[np.newaxis, :]
                )
                <= line_window_half_width_m,
                axis=1,
            )
        else:
            line_window_mask = np.zeros(pixel_centers_m.shape, dtype=np.bool_)
        candidate_mask = coverage_mask & line_window_mask

        for fwhm_m in ilsf_fwhm_m:
            instrument = replace(
                base_instrument,
                model_id=f"{base_instrument.model_id}-fwhm-{fwhm_m:.8g}-assumption",
                ilsf_fwhm_m=np.full_like(base_instrument.ilsf_fwhm_m, fwhm_m),
            )
            sampling = float(fwhm_m / median_pixel_pitch_m)
            for column_density_m2 in total_upper_column_density_m2:
                coordinates = _GridCoordinates(
                    coverage_id=coverage.coverage_id,
                    wavelength_min_m=coverage.wavelength_min_m,
                    wavelength_max_m=coverage.wavelength_max_m,
                    selected_line_count=int(selected_centers_m.size),
                    unique_upper_level_count=unique_upper_count,
                    ilsf_fwhm_m=fwhm_m,
                    ilsf_sampling_pixels=sampling,
                    total_upper_column_density_m2=column_density_m2,
                )
                if unique_upper_count < 2 or np.count_nonzero(candidate_mask) < minimum_fit_pixels:
                    records.append(
                        _grid_point(
                            coordinates,
                            "insufficient_information",
                            fit_pixel_count=int(np.count_nonzero(candidate_mask)),
                            error_message=(
                                "coverage requires at least two distinct upper levels and the "
                                "configured minimum number of line-window pixels"
                            ),
                        )
                    )
                    continue
                try:
                    operator = GaussianLineInstrumentOperator.from_model(
                        instrument, line_centers_m
                    )
                    full_forward = make_m1_log_expected_count_forward(
                        snapshot,
                        transitions,
                        operator,
                    )
                    log_parameters = np.log(
                        np.asarray(
                            [
                                excitation_temperature_eV,
                                column_density_m2,
                                intrinsic_gaussian_sigma_m,
                            ],
                            dtype=np.float64,
                        )
                    )
                    expected_counts = full_forward(log_parameters)
                    detector_mask = detector_count_fit_mask(expected_counts, instrument)
                    fit_mask = candidate_mask & detector_mask
                    fit_pixel_count = int(np.count_nonzero(fit_mask))
                    selected_expected = expected_counts[candidate_mask]
                    peak_expected = float(np.max(selected_expected))
                    peak_signal = max(peak_expected - dark_counts, 0.0)
                    peak_index = int(np.argmax(expected_counts * candidate_mask))
                    count_sigma = detector_count_standard_deviation_counts(
                        expected_counts, instrument
                    )
                    peak_snr = float(peak_signal / count_sigma[peak_index])
                    saturated_count = int(
                        np.count_nonzero(
                            candidate_mask
                            & (expected_counts >= instrument.full_well_counts)
                        )
                    )
                    if fit_pixel_count < minimum_fit_pixels:
                        records.append(
                            _grid_point(
                                coordinates,
                                "insufficient_information",
                                peak_expected_counts=peak_expected,
                                peak_signal_counts=peak_signal,
                                peak_signal_to_noise=peak_snr,
                                saturated_pixel_count=saturated_count,
                                fit_pixel_count=fit_pixel_count,
                                error_message="too few unsaturated line-window pixels",
                            )
                        )
                        continue
                    masked_forward = make_m1_log_expected_count_forward(
                        snapshot,
                        transitions,
                        operator,
                        fit_mask=fit_mask,
                    )
                    jacobian = finite_difference_jacobian(
                        masked_forward,
                        log_parameters,
                        relative_steps=relative_step_in_log_parameter_space,
                    )
                    weighted_jacobian = (
                        jacobian / count_sigma[fit_mask, np.newaxis]
                    )
                    fisher = fisher_diagnostics(
                        weighted_jacobian,
                        relative_threshold=svd_relative_rank_threshold,
                    )
                    parameter_sigma = fisher.parameter_standard_deviations
                    sigma_values = (
                        (None, None, None)
                        if parameter_sigma is None
                        else tuple(float(value) for value in parameter_sigma)
                    )
                    sigma_temperature = sigma_values[0]
                    meets_rule = bool(
                        fisher.numerical_rank == 3
                        and sigma_temperature is not None
                        and sigma_temperature
                        <= maximum_sigma_ln_excitation_temperature
                    )
                    records.append(
                        _grid_point(
                            coordinates,
                            "success",
                            peak_expected_counts=peak_expected,
                            peak_signal_counts=peak_signal,
                            peak_signal_to_noise=peak_snr,
                            saturated_pixel_count=saturated_count,
                            fit_pixel_count=fit_pixel_count,
                            numerical_rank=fisher.numerical_rank,
                            condition_number=fisher.condition_number,
                            sigma_ln_excitation_temperature=sigma_values[0],
                            sigma_ln_total_upper_column_density=sigma_values[1],
                            sigma_ln_intrinsic_gaussian_sigma=sigma_values[2],
                            meets_fixed_fisher_rule=meets_rule,
                        )
                    )
                except Exception as error:  # noqa: BLE001 - every grid failure is retained.
                    records.append(
                        _grid_point(
                            coordinates,
                            "model_failed",
                            error_type=type(error).__name__,
                            error_message=str(error),
                        )
                    )

    return M1IdentifiabilityGrid(
        excitation_temperature_eV=excitation_temperature_eV,
        intrinsic_gaussian_sigma_m=intrinsic_gaussian_sigma_m,
        records=tuple(records),
    )
