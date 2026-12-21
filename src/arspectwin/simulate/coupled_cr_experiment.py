"""Parameterized synthetic coupled-CR virtual experiment and observation contract.

Reuses the canonical steady/time-resolved forward services and the existing
``DiagnosticObservation`` / ``InferenceProblem`` contracts. Parameter values are
explicit physical values or documented instrument/initial-population transforms;
no level mapping, real-data calibration or production release is implied.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from math import isfinite
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from arspectwin.atomic.kinetic_admission import AdmittedKinetics
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.infer.unified_problem import (
    BoundInferenceProblem,
    DiagnosticObservation,
    ForwardModelIdentity,
    InferenceProblem,
    ParameterSpec,
)
from arspectwin.instrument.general import GeneralSpectrometerModel
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.coupled_cr_forward import (
    CoupledCRPeriod,
    _canonical_sha256,
    _instrument_model_payload,
    run_coupled_cr_forward,
)
from arspectwin.simulate.coupled_cr_timeline import (
    CoupledCRExposureWindow,
    run_coupled_cr_timeline,
)
from arspectwin.spectra.photon_energy import (
    LEGACY_PHOTON_ENERGY_CONVENTION,
    PhotonEnergyConvention,
)
from arspectwin.spectra.tau import OpticalDepth

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]

_ModelMode = Literal["steady", "transient"]


@dataclass(frozen=True)
class CoupledCRExperimentSpec:
    """One canonical synthetic steady or time-gated coupled-CR observable."""

    experiment_id: str
    dataset: AtomicKineticDataset | AdmittedKinetics
    process_ids: tuple[str, ...]
    radiative_ids: tuple[str, ...]
    mode: _ModelMode
    periods: tuple[CoupledCRPeriod, ...]
    initial_population_m3: tuple[float, ...] = ()
    totals_m3: tuple[tuple[str, float], ...] = ()
    boundary: Literal["closed", "open"] = "closed"
    wavelength_m: tuple[float, ...] = ()
    wavelength_medium: WavelengthMedium = WavelengthMedium.VACUUM
    line_of_sight_m: float = 0.1
    gaussian_sigma_m: float = 0.05e-9
    lorentz_hwhm_m: float = 0.01e-9
    instrument_model: GeneralSpectrometerModel | None = None
    exposures: tuple[CoupledCRExposureWindow, ...] = ()
    sample_times_s: tuple[float, ...] = ()
    optical_depth: OpticalDepth | None = None
    photon_energy_convention: PhotonEnergyConvention = LEGACY_PHOTON_ENERGY_CONVENTION


@dataclass(frozen=True)
class CoupledCRExperimentPrediction:
    expected_counts: FloatArray
    sampled_counts: FloatArray
    pixel_centers_m: FloatArray
    pixel_edges_m: FloatArray
    valid_mask: BoolArray
    saturated_mask: BoolArray
    bad_pixel_mask: BoolArray
    cosmic_ray_mask: BoolArray
    instrument_model_sha256: str
    coordinate_edges_present: bool = True


def _dataset_of(spec: CoupledCRExperimentSpec) -> AtomicKineticDataset:
    return spec.dataset.dataset if isinstance(spec.dataset, AdmittedKinetics) else spec.dataset


def _validate_params(params: Mapping[str, float]) -> None:
    supported = {
        "electron_temperature_eV", "electron_density_m3", "initial_population_scale",
        "pulse_duration_s", "instrument_exposure_s",
        "instrument_conversion_counts_m2_sr_per_joule", "instrument_ilsf_fwhm_m",
    }
    unknown = set(params) - supported
    if unknown:
        raise ValueError(f"unsupported coupled-CR experiment parameter(s): {sorted(unknown)}")
    for name, value in params.items():
        if isinstance(value, bool) or not isfinite(float(value)):
            raise ValueError(f"{name} must be finite")
        if name == "electron_density_m3":
            if float(value) < 0.0:
                raise ValueError("electron_density_m3 must be finite and nonnegative")
        elif float(value) <= 0.0:
            raise ValueError(f"{name} must be finite and positive")


def apply_coupled_cr_parameters(
    spec: CoupledCRExperimentSpec, params: Mapping[str, float],
) -> tuple[tuple[CoupledCRPeriod, ...], tuple[float, ...], GeneralSpectrometerModel]:
    """Apply explicit parameter values to schedule, initial state and instrument."""

    _validate_params(params)
    if spec.instrument_model is None:
        raise ValueError("experiment spec requires an instrument_model")
    if not spec.periods:
        raise ValueError("experiment spec requires at least one period")
    base_periods = spec.periods
    periods = list(base_periods)
    initial = tuple(float(value) for value in spec.initial_population_m3)
    instrument = spec.instrument_model
    if "electron_density_m3" in params:
        positive = [period.electron_density_m3 for period in base_periods
                    if period.electron_density_m3 > 0.0]
        if not positive:
            periods = [
                replace(period, electron_density_m3=float(params["electron_density_m3"]))
                for period in periods
            ]
        else:
            reference = max(positive)
            target = float(params["electron_density_m3"])
            periods = [
                replace(
                    period,
                    electron_density_m3=(
                        target * (period.electron_density_m3 / reference)
                        if period.electron_density_m3 > 0.0 else 0.0
                    ),
                )
                for period in periods
            ]
    if "electron_temperature_eV" in params:
        target = float(params["electron_temperature_eV"])
        periods = [replace(period, electron_temperature_eV=target) for period in periods]
    if "initial_population_scale" in params:
        if not initial:
            raise ValueError("initial_population_scale requires a transient experiment")
        scale = float(params["initial_population_scale"])
        initial = tuple(value * scale for value in initial)
    if "pulse_duration_s" in params:
        if spec.mode != "transient":
            raise ValueError("pulse_duration_s requires a transient experiment")
        periods[0] = replace(periods[0], duration_s=float(params["pulse_duration_s"]))
    if "instrument_exposure_s" in params:
        if spec.mode == "transient":
            raise ValueError(
                "instrument_exposure_s is not supported for transient coupled-CR experiments; "
                "exposure duration is defined by the exposure window"
            )
        instrument = replace(instrument, exposure_s=float(params["instrument_exposure_s"]))
    if "instrument_conversion_counts_m2_sr_per_joule" in params:
        instrument = replace(
            instrument,
            conversion_counts_m2_sr_per_joule=float(
                params["instrument_conversion_counts_m2_sr_per_joule"]
            ),
        )
    if "instrument_ilsf_fwhm_m" in params:
        width = float(params["instrument_ilsf_fwhm_m"])
        instrument = replace(
            instrument,
            ilsf_fwhm_m=np.full_like(instrument.ilsf_fwhm_m, width, dtype=np.float64),
        )
    return tuple(periods), initial, instrument


def evaluate_coupled_cr_experiment(
    spec: CoupledCRExperimentSpec,
    params: Mapping[str, float] | None = None,
    *,
    seed: int | None = None,
) -> CoupledCRExperimentPrediction:
    """Evaluate deterministic expectations and optional sampled counts for one case."""

    values = {} if params is None else dict(params)
    periods, initial, instrument = apply_coupled_cr_parameters(spec, values)
    if spec.instrument_model is None:
        raise ValueError("experiment spec requires an instrument_model")
    if seed is not None and (
        isinstance(seed, bool) or not isinstance(seed, int) or seed < 0
    ):
        raise ValueError("seed must be a nonnegative integer or None")
    dataset = _dataset_of(spec)
    if spec.mode == "steady":
        if len(periods) != 1:
            raise ValueError("steady experiment requires exactly one period")
        if spec.exposures or spec.sample_times_s:
            raise ValueError("steady experiment does not accept exposure windows/sample times")
        totals = dict(spec.totals_m3) if spec.totals_m3 else None
        steady_result = run_coupled_cr_forward(
            dataset,
            process_ids=spec.process_ids,
            radiative_ids=spec.radiative_ids,
            periods=periods,
            mode="steady",
            totals_m3=totals,
            boundary=spec.boundary,
            wavelength_m=np.asarray(spec.wavelength_m, dtype=np.float64),
            wavelength_medium=spec.wavelength_medium,
            line_of_sight_m=spec.line_of_sight_m,
            gaussian_sigma_m=spec.gaussian_sigma_m,
            lorentz_hwhm_m=spec.lorentz_hwhm_m,
            instrument_model=instrument,
            optical_depth=spec.optical_depth,
            photon_energy_convention=spec.photon_energy_convention,
            seed=seed,
        )
        observation = steady_result.forward.instrument_observation
        if observation is None:
            raise ValueError("steady experiment requires an instrument observation")
        valid = ~(
            observation.saturated_mask
            | observation.bad_pixel_mask
            | observation.cosmic_ray_mask
        )
        valid &= np.isfinite(observation.counts) & (observation.counts >= 0.0)
        return CoupledCRExperimentPrediction(
            expected_counts=np.asarray(observation.expected_linear_counts, dtype=np.float64),
            sampled_counts=np.asarray(observation.counts, dtype=np.float64),
            pixel_centers_m=np.asarray(observation.pixel_centers_m, dtype=np.float64),
            pixel_edges_m=np.asarray(instrument.pixel_edges_m, dtype=np.float64),
            valid_mask=np.asarray(valid, dtype=np.bool_),
            saturated_mask=np.asarray(observation.saturated_mask, dtype=np.bool_),
            bad_pixel_mask=np.asarray(observation.bad_pixel_mask, dtype=np.bool_),
            cosmic_ray_mask=np.asarray(observation.cosmic_ray_mask, dtype=np.bool_),
            instrument_model_sha256=_canonical_sha256(_instrument_model_payload(instrument)),
        )
    if spec.mode != "transient":
        raise ValueError("experiment mode must be steady or transient")
    if not initial:
        raise ValueError("transient experiment requires initial_population_m3")
    if spec.totals_m3:
        raise ValueError("transient experiment does not accept closed inventory totals")
    if len(spec.exposures) != 1:
        raise ValueError("transient experiment observation requires exactly one exposure window")
    total_s = float(sum(period.duration_s for period in periods))
    sample_times = spec.sample_times_s or (0.0, total_s)
    timeline_result = run_coupled_cr_timeline(
        dataset,
        process_ids=spec.process_ids,
        radiative_ids=spec.radiative_ids,
        periods=periods,
        sample_times_s=sample_times,
        initial_population_m3=initial,
        exposures=spec.exposures,
        boundary=spec.boundary,
        wavelength_m=np.asarray(spec.wavelength_m, dtype=np.float64),
        wavelength_medium=spec.wavelength_medium,
        line_of_sight_m=spec.line_of_sight_m,
        gaussian_sigma_m=spec.gaussian_sigma_m,
        lorentz_hwhm_m=spec.lorentz_hwhm_m,
        instrument_model=instrument,
        optical_depth=spec.optical_depth,
        photon_energy_convention=spec.photon_energy_convention,
        seed=seed,
    )
    observation = timeline_result.exposures[0].forward.instrument_observation
    if observation is None:
        raise ValueError("transient experiment requires an exposure observation")
    valid = ~(observation.saturated_mask | observation.bad_pixel_mask | observation.cosmic_ray_mask)
    valid &= np.isfinite(observation.counts) & (observation.counts >= 0.0)
    return CoupledCRExperimentPrediction(
        expected_counts=np.asarray(observation.expected_linear_counts, dtype=np.float64),
        sampled_counts=np.asarray(observation.counts, dtype=np.float64),
        pixel_centers_m=np.asarray(observation.pixel_centers_m, dtype=np.float64),
        pixel_edges_m=np.asarray(instrument.pixel_edges_m, dtype=np.float64),
        valid_mask=np.asarray(valid, dtype=np.bool_),
        saturated_mask=np.asarray(observation.saturated_mask, dtype=np.bool_),
        bad_pixel_mask=np.asarray(observation.bad_pixel_mask, dtype=np.bool_),
        cosmic_ray_mask=np.asarray(observation.cosmic_ray_mask, dtype=np.bool_),
        instrument_model_sha256=_canonical_sha256(_instrument_model_payload(instrument)),
    )


def make_coupled_cr_observation(
    spec: CoupledCRExperimentSpec,
    params: Mapping[str, float] | None,
    *,
    observation_id: str,
    noisy_seed: int | None = None,
    noise_model: Literal["noise_free_uniform", "synthetic_poisson_variance"] = (
        "noise_free_uniform"
    ),
    variance_floor_counts2: float = 1.0,
) -> DiagnosticObservation:
    """Create the existing unified DiagnosticObservation from the experiment."""

    if not observation_id.strip():
        raise ValueError("observation_id is required")
    if not isfinite(variance_floor_counts2) or variance_floor_counts2 <= 0.0:
        raise ValueError("variance_floor_counts2 must be positive and finite")
    if noise_model not in ("noise_free_uniform", "synthetic_poisson_variance"):
        raise ValueError("unsupported synthetic noise_model")
    prediction = evaluate_coupled_cr_experiment(spec, params, seed=noisy_seed)
    values = (
        prediction.sampled_counts if noisy_seed is not None else prediction.expected_counts
    )
    if noise_model == "noise_free_uniform":
        variance = np.full_like(prediction.expected_counts, variance_floor_counts2)
    else:
        variance = np.maximum(prediction.expected_counts, 0.0) + variance_floor_counts2
    if np.any(variance <= 0.0) or not np.all(np.isfinite(variance)):
        raise ValueError("synthetic observation variance must be positive and finite")
    dataset = _dataset_of(spec)
    provenance = {
        "observable": (
            "steady_expected_pixel_counts" if spec.mode == "steady"
            else "time_gated_expected_pixel_counts"
        ),
        "value_semantics": (
            "sampled_counts" if noisy_seed is not None else "expected_counts"
        ),
        "experiment_id": spec.experiment_id,
        "mode": spec.mode,
        "wavelength_medium": spec.wavelength_medium.value,
        "photon_energy_convention": spec.photon_energy_convention.value,
        "time_unit": "s",
        "synthetic_test_only": "true" if dataset.origin == "synthetic" else "false",
        "origin": dataset.origin,
        "state_basis_sha256": _canonical_sha256(dataset.snapshot.model_dump(mode="json")),
        "instrument_model_sha256": prediction.instrument_model_sha256,
        "noise_model": noise_model,
        "noisy_seed": "" if noisy_seed is None else str(noisy_seed),
        "variance_floor_counts2": f"{variance_floor_counts2:.12g}",
        "inverse_crime_warning": "synthetic_recovery_only_not_experimental_validation",
    }
    if spec.mode == "transient" and spec.exposures:
        window = spec.exposures[0]
        provenance["exposure_start_s"] = f"{window.start_s:.12g}"
        provenance["exposure_end_s"] = f"{window.end_s:.12g}"
    return DiagnosticObservation(
        observation_id=observation_id,
        observation_kind="array_pixels",
        wavelength_medium=spec.wavelength_medium,
        coordinate_m=prediction.pixel_centers_m,
        coordinate_edges_m=prediction.pixel_edges_m,
        values=np.asarray(values, dtype=np.float64),
        raw_counts=np.asarray(values, dtype=np.float64),
        valid_mask=prediction.valid_mask,
        saturated_mask=prediction.saturated_mask,
        bad_channel_mask=prediction.bad_pixel_mask | prediction.cosmic_ray_mask,
        variance=np.asarray(variance, dtype=np.float64),
        data_semantics="raw_counts",
        data_origin="synthetic_simulation",
        evidence_level="E3",
        instrument_config_sha256=prediction.instrument_model_sha256,
        source_provenance=provenance,
    )


def make_coupled_cr_forward_predictor(
    spec: CoupledCRExperimentSpec,
) -> Callable[[Mapping[str, float]], FloatArray]:
    """Return the deterministic expected-count predictor for unified inference."""

    def predict(physical: Mapping[str, float]) -> FloatArray:
        return evaluate_coupled_cr_experiment(spec, physical).expected_counts

    return predict


def make_coupled_cr_inference_problem(
    spec: CoupledCRExperimentSpec,
    *,
    problem_id: str,
    parameter_specs: tuple[ParameterSpec, ...],
    additional_starts_physical: tuple[tuple[float, ...], ...] = (),
    max_evaluations: int = 400,
    relative_solution_tolerance: float = 1e-4,
    random_seed: int | None = None,
) -> InferenceProblem:
    """Build the existing unified InferenceProblem for a coupled-CR experiment."""

    dataset = _dataset_of(spec)
    if spec.instrument_model is None:
        raise ValueError("experiment spec requires an instrument_model")
    source_hashes = {
        "atomic_snapshot": _canonical_sha256(dataset.snapshot.model_dump(mode="json")),
        "instrument_model": _canonical_sha256(
            _instrument_model_payload(spec.instrument_model)
        ),
        "experiment_spec": _canonical_sha256({
            "experiment_id": spec.experiment_id,
            "mode": spec.mode,
            "process_ids": list(spec.process_ids),
            "radiative_ids": list(spec.radiative_ids),
            "wavelength_medium": spec.wavelength_medium.value,
            "photon_energy_convention": spec.photon_energy_convention.value,
            "line_of_sight_m": spec.line_of_sight_m,
        }),
    }
    return InferenceProblem(
        problem_id=problem_id,
        forward_model=ForwardModelIdentity(
            model_id=f"coupled_cr_{spec.mode}_{spec.experiment_id}",
            model_family="custom",
            population_model="coupled_cr_state_resolved",
            transfer_mode="optically_thin",
            source_hashes=source_hashes,
            review_status="simulation_assumption_only",
        ),
        parameters=parameter_specs,
        likelihood="gaussian_wls",
        optimizer="trf_wls_multistart",
        additional_starts_physical=additional_starts_physical,
        max_evaluations=max_evaluations,
        relative_solution_tolerance=relative_solution_tolerance,
        random_seed=random_seed,
        evidence_level="E3",
    )


def bind_coupled_cr_inference_problem(
    spec: CoupledCRExperimentSpec,
    observation: DiagnosticObservation,
    *,
    problem_id: str,
    parameter_specs: tuple[ParameterSpec, ...],
    additional_starts_physical: tuple[tuple[float, ...], ...] = (),
    max_evaluations: int = 400,
    relative_solution_tolerance: float = 1e-4,
    random_seed: int | None = None,
) -> BoundInferenceProblem:
    """Bind the unified InferenceProblem to a DiagnosticObservation and predictor."""

    problem = make_coupled_cr_inference_problem(
        spec,
        problem_id=problem_id,
        parameter_specs=parameter_specs,
        additional_starts_physical=additional_starts_physical,
        max_evaluations=max_evaluations,
        relative_solution_tolerance=relative_solution_tolerance,
        random_seed=random_seed,
    )
    return BoundInferenceProblem(
        problem=problem,
        observation=observation,
        forward_predictor=make_coupled_cr_forward_predictor(spec),
    )
