"""Asimov M1 inversion bias from a deliberately wrong simulated instrument model.

The tilted curve is a synthetic generating assumption, never measured calibration.
The three-parameter fit deliberately uses the unperturbed instrument. This isolates
model-mismatch bias from stochastic noise and from the correctly specified Fisher
study in ``instrument_robustness``. No experimental inference is authorized.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np
import yaml
from numpy.typing import NDArray
from pydantic import Field

from arspectwin.atomic import file_sha256
from arspectwin.identifiability.candidate_screen import (
    M1CandidateScreenConfig,
    M1LineCandidateScreen,
)
from arspectwin.identifiability.instrument_robustness import (
    M1InstrumentRobustnessConfig,
    _cpu_expected_counts,
    make_tilted_instrument_assumption,
)
from arspectwin.infer.m1_counts import (
    detector_count_fit_mask,
    detector_count_standard_deviation_counts,
)
from arspectwin.infer.wls import fit_wls
from arspectwin.instrument.general import GeneralSpectrometerModel
from arspectwin.schemas import AtomicSnapshot, SourceRecord, StrictModel, Transition

FloatArray = NDArray[np.float64]
BiasStatus = Literal[
    "success", "insufficient_information", "rank_deficient", "optimizer_failed",
    "boundary_hit", "model_failed",
]
SetID = Literal["baseline", "nominal_bright_isolated"]


class M1WrongInstrumentBiasConfig(StrictModel):
    """Exact bindings and bounded log-space optimization for a synthetic mismatch test."""

    schema_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    bias_id: str = Field(min_length=1)
    validation_status: str = Field(min_length=1)
    nominal_screen_id: str = Field(min_length=1)
    nominal_screen_config_file_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    robustness_id: str = Field(min_length=1)
    robustness_config_file_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    minimum_fit_pixels: int = Field(ge=4)
    log_parameter_half_width: float = Field(gt=0.0, le=3.0)


@dataclass(frozen=True)
class LoadedM1WrongInstrumentBiasConfig:
    config: M1WrongInstrumentBiasConfig
    path: Path
    file_hash: str


def load_m1_wrong_instrument_bias_config(
    path: str | Path,
) -> LoadedM1WrongInstrumentBiasConfig:
    """Read a versioned mismatch design and hash its exact input bytes."""

    file_path = Path(path).resolve()
    with file_path.open("r", encoding="utf-8") as stream:
        payload = yaml.safe_load(stream)
    if not isinstance(payload, dict):
        raise ValueError("M1 wrong-instrument bias config must be a YAML mapping")
    return LoadedM1WrongInstrumentBiasConfig(
        config=M1WrongInstrumentBiasConfig.model_validate(payload),
        path=file_path,
        file_hash=file_sha256(file_path),
    )


@dataclass(frozen=True)
class M1WrongInstrumentBiasSetRecord:
    set_id: SetID
    selected_transition_ids: tuple[str, ...]
    status: BiasStatus
    reason_code: str | None
    fit_pixel_count: int | None
    saturated_fit_window_pixel_count: int | None
    fitted_excitation_temperature_eV: float | None
    fitted_total_upper_column_density_m2: float | None
    fitted_intrinsic_gaussian_sigma_m: float | None
    log_excitation_temperature_bias: float | None
    log_total_upper_column_density_bias: float | None
    log_intrinsic_gaussian_sigma_bias: float | None
    weighted_rms_residual: float | None
    chi_square: float | None
    optimizer_evaluations: int | None
    active_bounds: tuple[int, int, int] | None


@dataclass(frozen=True)
class M1WrongInstrumentBiasVariantRecord:
    variant_id: str
    response_tilt_fraction: float
    ilsf_fwhm_tilt_fraction: float
    set_records: tuple[M1WrongInstrumentBiasSetRecord, M1WrongInstrumentBiasSetRecord]


@dataclass(frozen=True)
class M1WrongInstrumentBiasResult:
    status: Literal["evaluated", "incomplete"]
    variants: tuple[M1WrongInstrumentBiasVariantRecord, ...]
    source_records: tuple[SourceRecord, ...]
    scientific_use_status: Literal["not_authorized"] = "not_authorized"


def _failure_record(
    set_id: SetID,
    selected_transition_ids: tuple[str, ...],
    status: BiasStatus,
    reason_code: str,
    *,
    fit_pixel_count: int | None = None,
    saturated_fit_window_pixel_count: int | None = None,
) -> M1WrongInstrumentBiasSetRecord:
    return M1WrongInstrumentBiasSetRecord(
        set_id=set_id, selected_transition_ids=selected_transition_ids,
        status=status, reason_code=reason_code,
        fit_pixel_count=fit_pixel_count,
        saturated_fit_window_pixel_count=saturated_fit_window_pixel_count,
        fitted_excitation_temperature_eV=None,
        fitted_total_upper_column_density_m2=None,
        fitted_intrinsic_gaussian_sigma_m=None,
        log_excitation_temperature_bias=None,
        log_total_upper_column_density_bias=None,
        log_intrinsic_gaussian_sigma_bias=None,
        weighted_rms_residual=None, chi_square=None,
        optimizer_evaluations=None, active_bounds=None,
    )


def _fit_wrong_instrument_set(
    snapshot: AtomicSnapshot,
    transitions: tuple[Transition, ...],
    set_id: SetID,
    source_wavelength_m: FloatArray,
    generating_model: GeneralSpectrometerModel,
    fitting_model: GeneralSpectrometerModel,
    screen_config: M1CandidateScreenConfig,
    bias_config: M1WrongInstrumentBiasConfig,
) -> M1WrongInstrumentBiasSetRecord:
    ids = tuple(line.transition_id for line in transitions)
    try:
        log_reference = np.log(np.array([
            screen_config.reference_excitation_temperature_eV,
            screen_config.total_upper_column_density_m2,
            screen_config.intrinsic_gaussian_sigma_m,
        ], dtype=np.float64))
        generated_counts = _cpu_expected_counts(
            snapshot, transitions, source_wavelength_m, generating_model, log_reference
        )
        pixel_centers_m = fitting_model.pixel_centers_m
        line_centers_m = np.array(
            [line.wavelength_nm * 1e-9 for line in transitions], dtype=np.float64
        )
        line_window = np.any(
            np.abs(pixel_centers_m[:, np.newaxis] - line_centers_m[np.newaxis, :])
            <= screen_config.line_window_half_width_m,
            axis=1,
        )
        candidate_mask = (
            (pixel_centers_m >= screen_config.coverage_min_nm * 1e-9)
            & (pixel_centers_m <= screen_config.coverage_max_nm * 1e-9)
            & line_window
        )
        saturated_count = int(np.count_nonzero(
            candidate_mask & (generated_counts >= fitting_model.full_well_counts)
        ))
        fit_mask = candidate_mask & detector_count_fit_mask(
            generated_counts, fitting_model
        )
        fit_count = int(np.count_nonzero(fit_mask))
        if fit_count < bias_config.minimum_fit_pixels:
            return _failure_record(
                set_id, ids, "insufficient_information", "too_few_fit_pixels",
                fit_pixel_count=fit_count,
                saturated_fit_window_pixel_count=saturated_count,
            )
        count_sigma = detector_count_standard_deviation_counts(
            generated_counts, fitting_model
        )

        def nominal_forward(log_parameters: FloatArray) -> FloatArray:
            return _cpu_expected_counts(
                snapshot, transitions, source_wavelength_m, fitting_model, log_parameters
            )[fit_mask]

        half_width = bias_config.log_parameter_half_width
        fitted = fit_wls(
            generated_counts[fit_mask], count_sigma[fit_mask], nominal_forward,
            log_reference,
            bounds=(log_reference - half_width, log_reference + half_width),
        )
        if not fitted.success:
            return _failure_record(
                set_id, ids, "optimizer_failed", fitted.message,
                fit_pixel_count=fit_count,
                saturated_fit_window_pixel_count=saturated_count,
            )
        if fitted.covariance is None:
            return _failure_record(
                set_id, ids, "rank_deficient", "fit_rank_below_three",
                fit_pixel_count=fit_count,
                saturated_fit_window_pixel_count=saturated_count,
            )
        if not np.all(np.isfinite(fitted.parameters)):
            raise ValueError("wrong-instrument fit returned nonfinite log parameters")
        physical = np.exp(fitted.parameters)
        biases = fitted.parameters - log_reference
        if not np.all(np.isfinite(physical)) or not np.all(np.isfinite(biases)):
            raise ValueError("wrong-instrument fit produced nonfinite physical parameters or bias")
        active_bounds = tuple(int(value) for value in fitted.active_bounds)
        if len(active_bounds) != 3:
            raise ValueError("wrong-instrument fit must return three bound statuses")
        status: BiasStatus = "boundary_hit" if any(active_bounds) else "success"
        return M1WrongInstrumentBiasSetRecord(
            set_id=set_id, selected_transition_ids=ids,
            status=status, reason_code=("optimizer_boundary_hit" if any(active_bounds) else None),
            fit_pixel_count=fit_count,
            saturated_fit_window_pixel_count=saturated_count,
            fitted_excitation_temperature_eV=float(physical[0]),
            fitted_total_upper_column_density_m2=float(physical[1]),
            fitted_intrinsic_gaussian_sigma_m=float(physical[2]),
            log_excitation_temperature_bias=float(biases[0]),
            log_total_upper_column_density_bias=float(biases[1]),
            log_intrinsic_gaussian_sigma_bias=float(biases[2]),
            weighted_rms_residual=float(np.sqrt(fitted.chi_square / fit_count)),
            chi_square=fitted.chi_square,
            optimizer_evaluations=fitted.evaluations,
            active_bounds=(active_bounds[0], active_bounds[1], active_bounds[2]),
        )
    except Exception as error:  # noqa: BLE001 - every set keeps its failed result.
        return _failure_record(
            set_id, ids, "model_failed", f"{type(error).__name__}: {error}"
        )


def evaluate_m1_wrong_instrument_bias(
    snapshot: AtomicSnapshot,
    screen: M1LineCandidateScreen,
    screen_config: M1CandidateScreenConfig,
    nominal_instrument: GeneralSpectrometerModel,
    robustness_config: M1InstrumentRobustnessConfig,
    bias_config: M1WrongInstrumentBiasConfig,
    *,
    nominal_screen_config_file_sha256: str,
    robustness_config_file_sha256: str,
) -> M1WrongInstrumentBiasResult:
    """Generate each Asimov spectrum with a tilt but fit with the nominal model."""

    if screen.status != "evaluated" or screen.source_records != snapshot.sources:
        raise ValueError("wrong-instrument bias needs an evaluated, source-matched screen")
    if tuple(record.set_id for record in screen.set_records) != (
        "baseline", "nominal_bright_isolated"
    ):
        raise ValueError("wrong-instrument screen needs baseline and alternative order")
    if (
        screen_config.screen_id != robustness_config.nominal_screen_id
        or screen_config.screen_id != bias_config.nominal_screen_id
        or nominal_screen_config_file_sha256
        != robustness_config.nominal_screen_config_file_sha256
        or nominal_screen_config_file_sha256
        != bias_config.nominal_screen_config_file_sha256
    ):
        raise ValueError("wrong-instrument nominal screen identity/hash does not match")
    if (
        robustness_config.robustness_id != bias_config.robustness_id
        or robustness_config_file_sha256 != bias_config.robustness_config_file_sha256
    ):
        raise ValueError("wrong-instrument robustness config hash or ID does not match")
    if any(
        record.energy_audit is None
        or record.energy_audit.instrument_model_id != nominal_instrument.model_id
        for record in screen.set_records
    ):
        raise ValueError("wrong-instrument nominal model differs from the frozen screen")
    if nominal_instrument.nonlinearity_curvature != 0.0:
        raise ValueError("wrong-instrument bias currently requires a linear detector")
    if (
        nominal_instrument.response_wavelength_m[0] > nominal_instrument.pixel_edges_m[0]
        or nominal_instrument.response_wavelength_m[-1] < nominal_instrument.pixel_edges_m[-1]
        or nominal_instrument.ilsf_wavelength_m[0] > nominal_instrument.pixel_edges_m[0]
        or nominal_instrument.ilsf_wavelength_m[-1] < nominal_instrument.pixel_edges_m[-1]
    ):
        raise ValueError("wrong-instrument source grid cannot extrapolate instrument curves")
    by_id = {line.transition_id: line for line in snapshot.transitions}
    sets: tuple[tuple[Transition, ...], tuple[Transition, ...]] = (
        tuple(by_id[line_id] for line_id in screen.set_records[0].selected_transition_ids),
        tuple(by_id[line_id] for line_id in screen.set_records[1].selected_transition_ids),
    )
    source_wavelength_m = np.linspace(
        nominal_instrument.pixel_edges_m[0], nominal_instrument.pixel_edges_m[-1],
        robustness_config.source_grid_points, dtype=np.float64,
    )
    results: list[M1WrongInstrumentBiasVariantRecord] = []
    for variant in robustness_config.variants:
        try:
            generating_model = make_tilted_instrument_assumption(
                nominal_instrument, variant,
                coverage_min_m=screen_config.coverage_min_nm * 1e-9,
                coverage_max_m=screen_config.coverage_max_nm * 1e-9,
            )
            records = (
                _fit_wrong_instrument_set(
                    snapshot, sets[0], "baseline", source_wavelength_m,
                    generating_model, nominal_instrument, screen_config, bias_config,
                ),
                _fit_wrong_instrument_set(
                    snapshot, sets[1], "nominal_bright_isolated", source_wavelength_m,
                    generating_model, nominal_instrument, screen_config, bias_config,
                ),
            )
        except Exception as error:  # noqa: BLE001 - every failed variant keeps both set rows.
            reason = f"{type(error).__name__}: {error}"
            records = (
                _failure_record(
                    "baseline", screen.set_records[0].selected_transition_ids,
                    "model_failed", reason,
                ),
                _failure_record(
                    "nominal_bright_isolated",
                    screen.set_records[1].selected_transition_ids,
                    "model_failed", reason,
                ),
            )
        results.append(M1WrongInstrumentBiasVariantRecord(
            variant_id=variant.variant_id,
            response_tilt_fraction=variant.response_tilt_fraction,
            ilsf_fwhm_tilt_fraction=variant.ilsf_fwhm_tilt_fraction,
            set_records=(records[0], records[1]),
        ))
    return M1WrongInstrumentBiasResult(
        status=(
            "evaluated" if all(
                record.status == "success"
                for variant in results for record in variant.set_records
            ) else "incomplete"
        ),
        variants=tuple(results), source_records=snapshot.sources,
    )
