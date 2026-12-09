"""CPU M1 Fisher sensitivity to explicitly hypothetical response and ILSF tilts.

These curves are not calibration data. Each variant is evaluated for both frozen line
sets; failed points and rank-deficient directions remain reason-coded. The study varies
the assumed instrument as a correctly specified design model and does not estimate
parameter bias from using an incorrect calibration.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal

import numpy as np
import yaml
from numpy.typing import NDArray
from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.identifiability.candidate_screen import (
    M1CandidateScreenConfig,
    M1LineCandidateScreen,
)
from arspectwin.identifiability.local import (
    finite_difference_jacobian,
    fisher_diagnostics,
)
from arspectwin.infer.m1_counts import (
    detector_count_fit_mask,
    detector_count_standard_deviation_counts,
)
from arspectwin.instrument.general import (
    GeneralSpectrometerModel,
    simulate_general_spectrometer,
)
from arspectwin.schemas import AtomicSnapshot, SourceRecord, StrictModel, Transition
from arspectwin.spectra import atomic_m1_spectrum

FloatArray = NDArray[np.float64]
SetStatus = Literal["success", "insufficient_information", "rank_deficient", "model_failed"]


class M1InstrumentTiltVariant(StrictModel):
    """Symmetric linear assumption tilt at the configured wavelength-window ends."""

    variant_id: str = Field(min_length=1)
    response_tilt_fraction: float = Field(ge=-0.5, le=0.5)
    ilsf_fwhm_tilt_fraction: float = Field(ge=-0.5, le=0.5)

    @model_validator(mode="after")
    def finite_tilts(self) -> M1InstrumentTiltVariant:
        if not np.all(np.isfinite((
            self.response_tilt_fraction, self.ilsf_fwhm_tilt_fraction
        ))):
            raise ValueError("instrument assumption tilts must be finite")
        return self


class M1InstrumentRobustnessConfig(StrictModel):
    schema_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    robustness_id: str = Field(min_length=1)
    validation_status: str = Field(min_length=1)
    nominal_screen_id: str = Field(min_length=1)
    nominal_screen_config_file_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    source_grid_points: int = Field(ge=1001, le=2_000_001)
    minimum_fit_pixels: int = Field(ge=3)
    relative_step_in_log_parameter_space: float = Field(gt=0.0)
    svd_relative_rank_threshold: float = Field(gt=0.0, lt=1.0)
    variants: tuple[M1InstrumentTiltVariant, ...] = Field(min_length=2)

    @model_validator(mode="after")
    def nominal_first_and_unique(self) -> M1InstrumentRobustnessConfig:
        if not np.all(np.isfinite((
            self.relative_step_in_log_parameter_space,
            self.svd_relative_rank_threshold,
        ))):
            raise ValueError("robustness numerical controls must be finite")
        if (
            self.variants[0].response_tilt_fraction != 0.0
            or self.variants[0].ilsf_fwhm_tilt_fraction != 0.0
        ):
            raise ValueError("first variant must be the nominal zero-tilt ablation")
        ids = [variant.variant_id for variant in self.variants]
        if len(ids) != len(set(ids)):
            raise ValueError("instrument robustness variant IDs must be unique")
        if any(
            variant.response_tilt_fraction == 0.0
            and variant.ilsf_fwhm_tilt_fraction == 0.0
            for variant in self.variants[1:]
        ):
            raise ValueError("nominal zero-tilt variant must appear exactly once")
        return self


@dataclass(frozen=True)
class LoadedM1InstrumentRobustnessConfig:
    config: M1InstrumentRobustnessConfig
    path: Path
    file_hash: str


def load_m1_instrument_robustness_config(
    path: str | Path,
) -> LoadedM1InstrumentRobustnessConfig:
    """Read a versioned assumption config and hash the exact bytes."""

    file_path = Path(path).resolve()
    with file_path.open("r", encoding="utf-8") as stream:
        payload = yaml.safe_load(stream)
    if not isinstance(payload, dict):
        raise ValueError("M1 instrument-robustness config must be a YAML mapping")
    return LoadedM1InstrumentRobustnessConfig(
        config=M1InstrumentRobustnessConfig.model_validate(payload),
        path=file_path,
        file_hash=file_sha256(file_path),
    )


@dataclass(frozen=True)
class M1RobustnessSetRecord:
    set_id: Literal["baseline", "nominal_bright_isolated"]
    selected_transition_ids: tuple[str, ...]
    status: SetStatus
    reason_code: str | None
    fit_pixel_count: int | None
    saturated_fit_window_pixel_count: int | None
    numerical_rank: int | None
    sigma_ln_excitation_temperature: float | None
    sigma_ln_total_upper_column_density: float | None
    sigma_ln_intrinsic_gaussian_sigma: float | None
    peak_nominal_signal_to_noise: float | None


@dataclass(frozen=True)
class M1RobustnessVariantRecord:
    variant_id: str
    response_tilt_fraction: float
    ilsf_fwhm_tilt_fraction: float
    set_records: tuple[M1RobustnessSetRecord, M1RobustnessSetRecord]
    sigma_ln_excitation_temperature_ratio: float | None
    alternative_lower_sigma: bool | None


@dataclass(frozen=True)
class M1LineSetInstrumentRobustness:
    status: Literal["evaluated", "incomplete"]
    variants: tuple[M1RobustnessVariantRecord, ...]
    source_records: tuple[SourceRecord, ...]
    scientific_use_status: Literal["not_authorized"] = "not_authorized"


def _model_failed_set(
    set_id: Literal["baseline", "nominal_bright_isolated"],
    selected_transition_ids: tuple[str, ...],
    reason_code: str,
) -> M1RobustnessSetRecord:
    return M1RobustnessSetRecord(
        set_id=set_id, selected_transition_ids=selected_transition_ids,
        status="model_failed", reason_code=reason_code,
        fit_pixel_count=None, saturated_fit_window_pixel_count=None,
        numerical_rank=None,
        sigma_ln_excitation_temperature=None,
        sigma_ln_total_upper_column_density=None,
        sigma_ln_intrinsic_gaussian_sigma=None,
        peak_nominal_signal_to_noise=None,
    )


def _linear_tilt_factor(
    wavelength_m: FloatArray,
    coverage_min_m: float,
    coverage_max_m: float,
    fraction: float,
) -> FloatArray:
    coordinate = np.clip(
        2.0 * (wavelength_m - coverage_min_m) / (coverage_max_m - coverage_min_m) - 1.0,
        -1.0, 1.0,
    )
    return np.asarray(1.0 + fraction * coordinate, dtype=np.float64)


def make_tilted_instrument_assumption(
    base: GeneralSpectrometerModel,
    variant: M1InstrumentTiltVariant,
    *,
    coverage_min_m: float,
    coverage_max_m: float,
) -> GeneralSpectrometerModel:
    """Create only positive, in-domain response/width assumption curves.

    A fraction `f` multiplies the base curve by `1-f` at the window minimum and
    `1+f` at the maximum, with constant endpoint factors outside the window.
    Zero tilt returns the original model exactly and is the ablation reference.
    """

    if (
        not np.isfinite(coverage_min_m)
        or not np.isfinite(coverage_max_m)
        or coverage_min_m < base.pixel_edges_m[0]
        or coverage_max_m > base.pixel_edges_m[-1]
        or coverage_max_m <= coverage_min_m
    ):
        raise ValueError("tilt coverage must lie inside the instrument wavelength domain")
    if (
        variant.response_tilt_fraction == 0.0
        and variant.ilsf_fwhm_tilt_fraction == 0.0
    ):
        return base
    response_knots = np.unique(np.concatenate((
        base.response_wavelength_m, np.array([coverage_min_m, coverage_max_m])
    )))
    ilsf_knots = np.unique(np.concatenate((
        base.ilsf_wavelength_m, np.array([coverage_min_m, coverage_max_m])
    )))
    response = (
        np.interp(response_knots, base.response_wavelength_m, base.response)
        * _linear_tilt_factor(
            response_knots, coverage_min_m, coverage_max_m,
            variant.response_tilt_fraction,
        )
    )
    widths = (
        np.interp(ilsf_knots, base.ilsf_wavelength_m, base.ilsf_fwhm_m)
        * _linear_tilt_factor(
            ilsf_knots, coverage_min_m, coverage_max_m,
            variant.ilsf_fwhm_tilt_fraction,
        )
    )
    if np.any(response <= 0.0) or np.any(widths <= 0.0):
        raise ValueError("tilted instrument assumptions must remain positive")
    return replace(
        base,
        model_id=f"{base.model_id}-{variant.variant_id}-simulation-tilt",
        response_wavelength_m=response_knots,
        response=response,
        ilsf_wavelength_m=ilsf_knots,
        ilsf_fwhm_m=widths,
        ilsf_lorentz_fraction=np.interp(
            ilsf_knots, base.ilsf_wavelength_m, base.ilsf_lorentz_fraction
        ),
    )


def _cpu_expected_counts(
    snapshot: AtomicSnapshot,
    transitions: tuple[Transition, ...],
    source_wavelength_m: FloatArray,
    model: GeneralSpectrometerModel,
    log_parameters: FloatArray,
) -> FloatArray:
    if log_parameters.shape != (3,) or not np.all(np.isfinite(log_parameters)):
        raise ValueError("CPU M1 robustness forward requires three finite log parameters")
    physical = np.exp(log_parameters)
    if not np.all(np.isfinite(physical)) or np.any(physical <= 0.0):
        raise ValueError("CPU M1 robustness parameters must exponentiate to positive finite values")
    intrinsic = atomic_m1_spectrum(
        snapshot, transitions, source_wavelength_m,
        excitation_temperature_eV=float(physical[0]),
        total_upper_column_density_m2=float(physical[1]),
        gaussian_sigma_m=float(physical[2]),
        lorentz_hwhm_m=0.0,
        wavelength_medium=model.wavelength_medium,
    )
    detector = simulate_general_spectrometer(
        intrinsic.wavelength_m, intrinsic.spectral_density_W_m2_sr_m,
        model, rng=None, cosmic_ray_probability=0.0,
        wavelength_medium=model.wavelength_medium,
    )
    return np.asarray(detector.expected_linear_counts, dtype=np.float64)


def _evaluate_fisher_set(
    snapshot: AtomicSnapshot,
    transitions: tuple[Transition, ...],
    set_id: Literal["baseline", "nominal_bright_isolated"],
    source_wavelength_m: FloatArray,
    model: GeneralSpectrometerModel,
    screen_config: M1CandidateScreenConfig,
    robustness_config: M1InstrumentRobustnessConfig,
) -> M1RobustnessSetRecord:
    ids = tuple(line.transition_id for line in transitions)
    try:
        log_reference = np.log(np.array([
            screen_config.reference_excitation_temperature_eV,
            screen_config.total_upper_column_density_m2,
            screen_config.intrinsic_gaussian_sigma_m,
        ], dtype=np.float64))
        expected = _cpu_expected_counts(
            snapshot, transitions, source_wavelength_m, model, log_reference
        )
        pixel_centers_m = model.pixel_centers_m
        line_centers_m = np.array(
            [line.wavelength_nm * 1e-9 for line in transitions], dtype=np.float64
        )
        candidate_mask = (
            (pixel_centers_m >= screen_config.coverage_min_nm * 1e-9)
            & (pixel_centers_m <= screen_config.coverage_max_nm * 1e-9)
            & np.any(
                np.abs(pixel_centers_m[:, np.newaxis] - line_centers_m[np.newaxis, :])
                <= screen_config.line_window_half_width_m,
                axis=1,
            )
        )
        saturated = candidate_mask & (expected >= model.full_well_counts)
        fit_mask = candidate_mask & detector_count_fit_mask(expected, model)
        fit_count = int(np.count_nonzero(fit_mask))
        if fit_count < robustness_config.minimum_fit_pixels:
            return M1RobustnessSetRecord(
                set_id=set_id, selected_transition_ids=ids,
                status="insufficient_information", reason_code="too_few_fit_pixels",
                fit_pixel_count=fit_count,
                saturated_fit_window_pixel_count=int(np.count_nonzero(saturated)),
                numerical_rank=None,
                sigma_ln_excitation_temperature=None,
                sigma_ln_total_upper_column_density=None,
                sigma_ln_intrinsic_gaussian_sigma=None,
                peak_nominal_signal_to_noise=None,
            )
        count_sigma = detector_count_standard_deviation_counts(expected, model)
        peak_index = int(np.argmax(expected * candidate_mask))
        dark_counts = model.dark_rate_counts_s * model.exposure_s
        peak_snr = float(max(expected[peak_index] - dark_counts, 0.0)
                         / count_sigma[peak_index])

        def masked_forward(log_parameters: FloatArray) -> FloatArray:
            return _cpu_expected_counts(
                snapshot, transitions, source_wavelength_m, model, log_parameters
            )[fit_mask]

        jacobian = finite_difference_jacobian(
            masked_forward, log_reference,
            relative_steps=robustness_config.relative_step_in_log_parameter_space,
        )
        fisher = fisher_diagnostics(
            jacobian / count_sigma[fit_mask, np.newaxis],
            relative_threshold=robustness_config.svd_relative_rank_threshold,
        )
        sigma = fisher.parameter_standard_deviations
        if sigma is None:
            return M1RobustnessSetRecord(
                set_id=set_id, selected_transition_ids=ids,
                status="rank_deficient", reason_code="rank_below_three",
                fit_pixel_count=fit_count,
                saturated_fit_window_pixel_count=int(np.count_nonzero(saturated)),
                numerical_rank=fisher.numerical_rank,
                sigma_ln_excitation_temperature=None,
                sigma_ln_total_upper_column_density=None,
                sigma_ln_intrinsic_gaussian_sigma=None,
                peak_nominal_signal_to_noise=peak_snr,
            )
        return M1RobustnessSetRecord(
            set_id=set_id, selected_transition_ids=ids,
            status="success", reason_code=None,
            fit_pixel_count=fit_count,
            saturated_fit_window_pixel_count=int(np.count_nonzero(saturated)),
            numerical_rank=fisher.numerical_rank,
            sigma_ln_excitation_temperature=float(sigma[0]),
            sigma_ln_total_upper_column_density=float(sigma[1]),
            sigma_ln_intrinsic_gaussian_sigma=float(sigma[2]),
            peak_nominal_signal_to_noise=peak_snr,
        )
    except Exception as error:  # noqa: BLE001 - no point may disappear on an evaluator failure.
        return _model_failed_set(
            set_id, ids, f"{type(error).__name__}: {error}"
        )


def evaluate_m1_line_set_instrument_robustness(
    snapshot: AtomicSnapshot,
    screen: M1LineCandidateScreen,
    screen_config: M1CandidateScreenConfig,
    base_instrument: GeneralSpectrometerModel,
    robustness_config: M1InstrumentRobustnessConfig,
    *,
    nominal_screen_config_file_sha256: str,
) -> M1LineSetInstrumentRobustness:
    """Compare frozen line sets across every response/width assumption variant."""

    if screen.status != "evaluated" or screen.source_records != snapshot.sources:
        raise ValueError("robustness needs an evaluated, source-matched nominal candidate screen")
    if tuple(record.set_id for record in screen.set_records) != (
        "baseline", "nominal_bright_isolated"
    ):
        raise ValueError("robustness screen needs baseline and alternative order")
    if screen_config.screen_id != robustness_config.nominal_screen_id:
        raise ValueError("robustness nominal screen ID does not match the screen config")
    if (
        nominal_screen_config_file_sha256
        != robustness_config.nominal_screen_config_file_sha256
    ):
        raise ValueError("robustness nominal screen config hash does not match")
    if any(
        record.energy_audit is None
        or record.energy_audit.instrument_model_id != base_instrument.model_id
        for record in screen.set_records
    ):
        raise ValueError("robustness instrument identity differs from the nominal screen")
    if (
        base_instrument.response_wavelength_m[0] > base_instrument.pixel_edges_m[0]
        or base_instrument.response_wavelength_m[-1] < base_instrument.pixel_edges_m[-1]
        or base_instrument.ilsf_wavelength_m[0] > base_instrument.pixel_edges_m[0]
        or base_instrument.ilsf_wavelength_m[-1] < base_instrument.pixel_edges_m[-1]
    ):
        raise ValueError("robustness source grid cannot extrapolate instrument assumption curves")
    by_id = {line.transition_id: line for line in snapshot.transitions}
    sets: tuple[tuple[Transition, ...], tuple[Transition, ...]] = (
        tuple(by_id[line_id] for line_id in screen.set_records[0].selected_transition_ids),
        tuple(by_id[line_id] for line_id in screen.set_records[1].selected_transition_ids),
    )
    source_wavelength_m = np.linspace(
        base_instrument.pixel_edges_m[0], base_instrument.pixel_edges_m[-1],
        robustness_config.source_grid_points, dtype=np.float64,
    )
    results: list[M1RobustnessVariantRecord] = []
    for variant in robustness_config.variants:
        try:
            model = make_tilted_instrument_assumption(
                base_instrument, variant,
                coverage_min_m=screen_config.coverage_min_nm * 1e-9,
                coverage_max_m=screen_config.coverage_max_nm * 1e-9,
            )
            set_records = (
                _evaluate_fisher_set(
                    snapshot, sets[0], "baseline", source_wavelength_m,
                    model, screen_config, robustness_config,
                ),
                _evaluate_fisher_set(
                    snapshot, sets[1], "nominal_bright_isolated", source_wavelength_m,
                    model, screen_config, robustness_config,
                ),
            )
        except Exception as error:  # noqa: BLE001 - a failed variant retains both set rows.
            reason = f"{type(error).__name__}: {error}"
            set_records = (
                _model_failed_set(
                    "baseline", screen.set_records[0].selected_transition_ids, reason
                ),
                _model_failed_set(
                    "nominal_bright_isolated",
                    screen.set_records[1].selected_transition_ids, reason,
                ),
            )
        baseline_sigma = set_records[0].sigma_ln_excitation_temperature
        alternative_sigma = set_records[1].sigma_ln_excitation_temperature
        ratio = (
            alternative_sigma / baseline_sigma
            if baseline_sigma is not None and alternative_sigma is not None
            else None
        )
        results.append(M1RobustnessVariantRecord(
            variant_id=variant.variant_id,
            response_tilt_fraction=variant.response_tilt_fraction,
            ilsf_fwhm_tilt_fraction=variant.ilsf_fwhm_tilt_fraction,
            set_records=(set_records[0], set_records[1]),
            sigma_ln_excitation_temperature_ratio=ratio,
            alternative_lower_sigma=(ratio < 1.0 if ratio is not None else None),
        ))
    return M1LineSetInstrumentRobustness(
        status=(
            "evaluated" if all(
                record.status == "success"
                for variant in results for record in variant.set_records
            ) else "incomplete"
        ),
        variants=tuple(results), source_records=snapshot.sources,
    )
