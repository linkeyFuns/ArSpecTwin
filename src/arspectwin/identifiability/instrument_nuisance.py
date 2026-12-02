"""CPU M1 Fisher ablation for hypothetical response and ILSF tilt nuisance terms.

This is a local, no-prior identifiability check of simulation assumptions, not an
experimental calibration fit or approval to estimate excitation temperature.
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
from arspectwin.identifiability.instrument_robustness import (
    M1InstrumentRobustnessConfig,
    M1InstrumentTiltVariant,
    _cpu_expected_counts,
    make_tilted_instrument_assumption,
)
from arspectwin.identifiability.local import (
    finite_difference_jacobian,
    fisher_diagnostics,
)
from arspectwin.infer.m1_counts import (
    detector_count_fit_mask,
    detector_count_standard_deviation_counts,
)
from arspectwin.instrument.general import GeneralSpectrometerModel
from arspectwin.schemas import AtomicSnapshot, SourceRecord, StrictModel, Transition

FloatArray = NDArray[np.float64]
SetID = Literal["baseline", "nominal_bright_isolated"]
NuisanceStatus = Literal[
    "success", "insufficient_information", "rank_deficient", "model_failed"
]


class M1NuisanceAblationSwitch(StrictModel):
    ablation_id: str = Field(min_length=1)
    enable_response_tilt: bool
    enable_ilsf_fwhm_tilt: bool


class M1InstrumentNuisanceFisherConfig(StrictModel):
    schema_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    nuisance_id: str = Field(min_length=1)
    validation_status: str = Field(min_length=1)
    nominal_screen_id: str = Field(min_length=1)
    nominal_screen_config_file_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    robustness_id: str = Field(min_length=1)
    robustness_config_file_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    minimum_fit_pixels: int = Field(ge=5)
    nuisance_difference_step_fraction: float = Field(gt=0.0, le=0.01)
    ablations: tuple[M1NuisanceAblationSwitch, ...] = Field(min_length=4, max_length=4)

    @model_validator(mode="after")
    def full_factorial_switches(self) -> M1InstrumentNuisanceFisherConfig:
        switches = tuple(
            (ablation.enable_response_tilt, ablation.enable_ilsf_fwhm_tilt)
            for ablation in self.ablations
        )
        if switches != (
            (False, False), (True, False), (False, True), (True, True)
        ):
            raise ValueError("nuisance config requires the ordered full four-way ablation")
        ids = [ablation.ablation_id for ablation in self.ablations]
        if len(ids) != len(set(ids)):
            raise ValueError("nuisance ablation IDs must be unique")
        return self


@dataclass(frozen=True)
class LoadedM1InstrumentNuisanceFisherConfig:
    config: M1InstrumentNuisanceFisherConfig
    path: Path
    file_hash: str


def load_m1_instrument_nuisance_fisher_config(
    path: str | Path,
) -> LoadedM1InstrumentNuisanceFisherConfig:
    file_path = Path(path).resolve()
    with file_path.open("r", encoding="utf-8") as stream:
        payload = yaml.safe_load(stream)
    if not isinstance(payload, dict):
        raise ValueError("M1 instrument-nuisance config must be a YAML mapping")
    return LoadedM1InstrumentNuisanceFisherConfig(
        config=M1InstrumentNuisanceFisherConfig.model_validate(payload),
        path=file_path, file_hash=file_sha256(file_path),
    )


@dataclass(frozen=True)
class M1NuisanceFisherSetRecord:
    set_id: SetID
    selected_transition_ids: tuple[str, ...]
    status: NuisanceStatus
    reason_code: str | None
    fit_pixel_count: int | None
    saturated_fit_window_pixel_count: int | None
    numerical_rank: int | None
    condition_number: float | None
    sigma_ln_excitation_temperature: float | None
    sigma_ln_total_upper_column_density: float | None
    sigma_ln_intrinsic_gaussian_sigma: float | None
    sigma_response_tilt_fraction: float | None
    sigma_ilsf_fwhm_tilt_fraction: float | None
    correlation_ln_temperature_response_tilt: float | None
    correlation_ln_temperature_ilsf_tilt: float | None
    correlation_ln_intrinsic_width_ilsf_tilt: float | None
    response_tilt_weighted_column_norm: float | None
    ilsf_tilt_weighted_column_norm: float | None
    temperature_precision_inflation_vs_fixed: float | None = None


@dataclass(frozen=True)
class M1NuisanceFisherAblationRecord:
    ablation_id: str
    enable_response_tilt: bool
    enable_ilsf_fwhm_tilt: bool
    parameter_count: int
    set_records: tuple[M1NuisanceFisherSetRecord, M1NuisanceFisherSetRecord]


@dataclass(frozen=True)
class M1InstrumentNuisanceFisherResult:
    status: Literal["evaluated", "incomplete"]
    ablations: tuple[M1NuisanceFisherAblationRecord, ...]
    source_records: tuple[SourceRecord, ...]
    scientific_use_status: Literal["not_authorized"] = "not_authorized"


def _failed_set(
    set_id: SetID,
    selected_transition_ids: tuple[str, ...],
    status: NuisanceStatus,
    reason_code: str,
    *,
    fit_pixel_count: int | None = None,
    saturated_fit_window_pixel_count: int | None = None,
) -> M1NuisanceFisherSetRecord:
    return M1NuisanceFisherSetRecord(
        set_id=set_id, selected_transition_ids=selected_transition_ids,
        status=status, reason_code=reason_code,
        fit_pixel_count=fit_pixel_count,
        saturated_fit_window_pixel_count=saturated_fit_window_pixel_count,
        numerical_rank=None, condition_number=None,
        sigma_ln_excitation_temperature=None,
        sigma_ln_total_upper_column_density=None,
        sigma_ln_intrinsic_gaussian_sigma=None,
        sigma_response_tilt_fraction=None,
        sigma_ilsf_fwhm_tilt_fraction=None,
        correlation_ln_temperature_response_tilt=None,
        correlation_ln_temperature_ilsf_tilt=None,
        correlation_ln_intrinsic_width_ilsf_tilt=None,
        response_tilt_weighted_column_norm=None,
        ilsf_tilt_weighted_column_norm=None,
    )


def _fisher_set_ablations(
    snapshot: AtomicSnapshot,
    transitions: tuple[Transition, ...],
    set_id: SetID,
    source_wavelength_m: FloatArray,
    nominal_instrument: GeneralSpectrometerModel,
    screen_config: M1CandidateScreenConfig,
    robustness_config: M1InstrumentRobustnessConfig,
    nuisance_config: M1InstrumentNuisanceFisherConfig,
) -> tuple[M1NuisanceFisherSetRecord, ...]:
    ids = tuple(line.transition_id for line in transitions)
    try:
        log_reference = np.log(np.array([
            screen_config.reference_excitation_temperature_eV,
            screen_config.total_upper_column_density_m2,
            screen_config.intrinsic_gaussian_sigma_m,
        ], dtype=np.float64))
        expected = _cpu_expected_counts(
            snapshot, transitions, source_wavelength_m,
            nominal_instrument, log_reference,
        )
        pixel_centers_m = nominal_instrument.pixel_centers_m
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
            candidate_mask & (expected >= nominal_instrument.full_well_counts)
        ))
        fit_mask = candidate_mask & detector_count_fit_mask(expected, nominal_instrument)
        fit_count = int(np.count_nonzero(fit_mask))
        if fit_count < nuisance_config.minimum_fit_pixels:
            return tuple(
                _failed_set(
                    set_id, ids, "insufficient_information", "too_few_fit_pixels",
                    fit_pixel_count=fit_count,
                    saturated_fit_window_pixel_count=saturated_count,
                )
                for _ in nuisance_config.ablations
            )
        count_sigma = detector_count_standard_deviation_counts(
            expected, nominal_instrument
        )
        coverage_min_m = screen_config.coverage_min_nm * 1e-9
        coverage_max_m = screen_config.coverage_max_nm * 1e-9

        def full_forward(parameters: FloatArray) -> FloatArray:
            tilt = M1InstrumentTiltVariant(
                variant_id="local-nuisance-derivative",
                response_tilt_fraction=float(parameters[3]),
                ilsf_fwhm_tilt_fraction=float(parameters[4]),
            )
            instrument = make_tilted_instrument_assumption(
                nominal_instrument, tilt,
                coverage_min_m=coverage_min_m,
                coverage_max_m=coverage_max_m,
            )
            return _cpu_expected_counts(
                snapshot, transitions, source_wavelength_m,
                instrument, parameters[:3],
            )[fit_mask]

        full_reference = np.concatenate((log_reference, np.zeros(2, dtype=np.float64)))
        steps = np.array([
            robustness_config.relative_step_in_log_parameter_space,
            robustness_config.relative_step_in_log_parameter_space,
            robustness_config.relative_step_in_log_parameter_space,
            nuisance_config.nuisance_difference_step_fraction,
            nuisance_config.nuisance_difference_step_fraction,
        ], dtype=np.float64)
        weighted_jacobian = finite_difference_jacobian(
            full_forward, full_reference, relative_steps=steps,
        ) / count_sigma[fit_mask, np.newaxis]
        response_norm = float(np.linalg.norm(weighted_jacobian[:, 3]))
        ilsf_norm = float(np.linalg.norm(weighted_jacobian[:, 4]))
        records: list[M1NuisanceFisherSetRecord] = []
        for ablation in nuisance_config.ablations:
            indices = [0, 1, 2]
            if ablation.enable_response_tilt:
                indices.append(3)
            if ablation.enable_ilsf_fwhm_tilt:
                indices.append(4)
            fisher = fisher_diagnostics(
                weighted_jacobian[:, indices],
                relative_threshold=robustness_config.svd_relative_rank_threshold,
            )
            sigma = fisher.parameter_standard_deviations
            correlation = fisher.correlation_matrix
            response_index = indices.index(3) if 3 in indices else None
            ilsf_index = indices.index(4) if 4 in indices else None
            records.append(M1NuisanceFisherSetRecord(
                set_id=set_id, selected_transition_ids=ids,
                status=("success" if sigma is not None else "rank_deficient"),
                reason_code=(None if sigma is not None else "rank_below_parameter_count"),
                fit_pixel_count=fit_count,
                saturated_fit_window_pixel_count=saturated_count,
                numerical_rank=fisher.numerical_rank,
                condition_number=fisher.condition_number,
                sigma_ln_excitation_temperature=(float(sigma[0]) if sigma is not None else None),
                sigma_ln_total_upper_column_density=(
                    float(sigma[1]) if sigma is not None else None
                ),
                sigma_ln_intrinsic_gaussian_sigma=(
                    float(sigma[2]) if sigma is not None else None
                ),
                sigma_response_tilt_fraction=(
                    float(sigma[response_index])
                    if sigma is not None and response_index is not None else None
                ),
                sigma_ilsf_fwhm_tilt_fraction=(
                    float(sigma[ilsf_index])
                    if sigma is not None and ilsf_index is not None else None
                ),
                correlation_ln_temperature_response_tilt=(
                    float(correlation[0, response_index])
                    if correlation is not None and response_index is not None else None
                ),
                correlation_ln_temperature_ilsf_tilt=(
                    float(correlation[0, ilsf_index])
                    if correlation is not None and ilsf_index is not None else None
                ),
                correlation_ln_intrinsic_width_ilsf_tilt=(
                    float(correlation[2, ilsf_index])
                    if correlation is not None and ilsf_index is not None else None
                ),
                response_tilt_weighted_column_norm=(
                    response_norm if ablation.enable_response_tilt else None
                ),
                ilsf_tilt_weighted_column_norm=(
                    ilsf_norm if ablation.enable_ilsf_fwhm_tilt else None
                ),
            ))
        fixed_sigma = records[0].sigma_ln_excitation_temperature
        return tuple(
            replace(
                record,
                temperature_precision_inflation_vs_fixed=(
                    record.sigma_ln_excitation_temperature / fixed_sigma
                    if fixed_sigma is not None
                    and record.sigma_ln_excitation_temperature is not None
                    else None
                ),
            )
            for record in records
        )
    except Exception as error:  # noqa: BLE001 - no ablation/set row disappears.
        return tuple(
            _failed_set(set_id, ids, "model_failed", f"{type(error).__name__}: {error}")
            for _ in nuisance_config.ablations
        )


def evaluate_m1_instrument_nuisance_fisher(
    snapshot: AtomicSnapshot,
    screen: M1LineCandidateScreen,
    screen_config: M1CandidateScreenConfig,
    nominal_instrument: GeneralSpectrometerModel,
    robustness_config: M1InstrumentRobustnessConfig,
    nuisance_config: M1InstrumentNuisanceFisherConfig,
    *,
    nominal_screen_config_file_sha256: str,
    robustness_config_file_sha256: str,
) -> M1InstrumentNuisanceFisherResult:
    """Compare nested, no-prior Fisher ranks on the same CPU expected-count model."""

    if screen.status != "evaluated" or screen.source_records != snapshot.sources:
        raise ValueError("nuisance Fisher needs an evaluated, source-matched screen")
    if tuple(record.set_id for record in screen.set_records) != (
        "baseline", "nominal_bright_isolated"
    ):
        raise ValueError("nuisance Fisher needs baseline and alternative order")
    if (
        screen_config.screen_id != robustness_config.nominal_screen_id
        or screen_config.screen_id != nuisance_config.nominal_screen_id
        or nominal_screen_config_file_sha256
        != robustness_config.nominal_screen_config_file_sha256
        or nominal_screen_config_file_sha256
        != nuisance_config.nominal_screen_config_file_sha256
    ):
        raise ValueError("nuisance Fisher nominal screen identity/hash does not match")
    if (
        robustness_config.robustness_id != nuisance_config.robustness_id
        or robustness_config_file_sha256 != nuisance_config.robustness_config_file_sha256
    ):
        raise ValueError("nuisance Fisher robustness config hash or ID does not match")
    if any(
        record.energy_audit is None
        or record.energy_audit.instrument_model_id != nominal_instrument.model_id
        for record in screen.set_records
    ):
        raise ValueError("nuisance Fisher nominal instrument differs from frozen screen")
    if nominal_instrument.nonlinearity_curvature != 0.0:
        raise ValueError("nuisance Fisher currently requires a linear detector")
    if (
        nominal_instrument.response_wavelength_m[0] > nominal_instrument.pixel_edges_m[0]
        or nominal_instrument.response_wavelength_m[-1] < nominal_instrument.pixel_edges_m[-1]
        or nominal_instrument.ilsf_wavelength_m[0] > nominal_instrument.pixel_edges_m[0]
        or nominal_instrument.ilsf_wavelength_m[-1] < nominal_instrument.pixel_edges_m[-1]
    ):
        raise ValueError("nuisance Fisher source grid cannot extrapolate instrument curves")
    by_id = {line.transition_id: line for line in snapshot.transitions}
    sets: tuple[tuple[Transition, ...], tuple[Transition, ...]] = (
        tuple(by_id[line_id] for line_id in screen.set_records[0].selected_transition_ids),
        tuple(by_id[line_id] for line_id in screen.set_records[1].selected_transition_ids),
    )
    source_wavelength_m = np.linspace(
        nominal_instrument.pixel_edges_m[0], nominal_instrument.pixel_edges_m[-1],
        robustness_config.source_grid_points, dtype=np.float64,
    )
    baseline_records = _fisher_set_ablations(
        snapshot, sets[0], "baseline", source_wavelength_m,
        nominal_instrument, screen_config, robustness_config, nuisance_config,
    )
    alternative_records = _fisher_set_ablations(
        snapshot, sets[1], "nominal_bright_isolated", source_wavelength_m,
        nominal_instrument, screen_config, robustness_config, nuisance_config,
    )
    ablations = tuple(
        M1NuisanceFisherAblationRecord(
            ablation_id=switch.ablation_id,
            enable_response_tilt=switch.enable_response_tilt,
            enable_ilsf_fwhm_tilt=switch.enable_ilsf_fwhm_tilt,
            parameter_count=(
                3 + int(switch.enable_response_tilt) + int(switch.enable_ilsf_fwhm_tilt)
            ),
            set_records=(baseline_records[index], alternative_records[index]),
        )
        for index, switch in enumerate(nuisance_config.ablations)
    )
    return M1InstrumentNuisanceFisherResult(
        status=(
            "evaluated" if all(
                record.status == "success"
                for ablation in ablations for record in ablation.set_records
            ) else "incomplete"
        ),
        ablations=ablations, source_records=snapshot.sources,
    )
