"""Unified scene-driven synthetic parameter inference closed-loop (V06-04).

Connects ``synthesize_scene`` and ``observe_scene`` directly to ``BoundInferenceProblem`` and
``solve_inference_problem`` for:
1. Optically thin vacuum Ar I scenes (excitation temperature, upper column density, intrinsic
   Gaussian line width under known instrument ILSF; plus explicit degenerate density*path case).
2. Maxwellian M2 15-state CR scenes (electron temperature and neutral density scaling).

Supports both array-pixel Gaussian WLS/MAP and low-count raw Poisson MLE on array or SR430 scans.
Every closed-loop report explicitly tags ``experimental_validation=False``.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray

from arspectwin.infer.unified_problem import (
    BoundInferenceProblem,
    DiagnosticObservation,
    ForwardModelIdentity,
    InferenceProblem,
    InferenceResult,
    LikelihoodKind,
    OptimizerKind,
    ParameterSpec,
    observation_from_scene,
    solve_inference_problem,
)
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.broadband_forward import (
    BroadbandForwardParameters,
    VacuumPlasmaSourceInput,
)
from arspectwin.simulate.m2_forward import M2SourceInput
from arspectwin.simulate.scene import (
    SceneSource,
    SceneSpec,
    m2_scene_sources,
    observe_scene,
    synthesize_scene,
    vacuum_plasma_sources,
)
from arspectwin.simulate.scene_observation import (
    ArraySceneAcquisition,
    ArraySceneObservation,
    SceneAcquisition,
    SR430SceneObservation,
)

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class ParameterRecoveryError:
    """Pointwise comparison between synthetic truth and recovered parameter."""

    name: str
    unit: str
    truth: float
    estimate: float
    absolute_error: float
    relative_error: float


@dataclass(frozen=True)
class SyntheticRecoveryReport:
    """Complete closed-loop report comparing noiseless/noisy recovery against synthetic truth."""

    case_id: str
    truth_physical: dict[str, float]
    result: InferenceResult
    parameter_errors: tuple[ParameterRecoveryError, ...]
    unrecoverable_diagnosis: tuple[str, ...]
    experimental_validation: bool = False


def _deterministic_acquisition(acquisition: SceneAcquisition) -> SceneAcquisition:
    return replace(acquisition, random_seed=None)


def _extract_expected_counts(
    spec: SceneSpec,
    source_input: VacuumPlasmaSourceInput | M2SourceInput,
    det_acquisition: SceneAcquisition,
) -> FloatArray:
    if isinstance(source_input, VacuumPlasmaSourceInput):
        observed: Any = observe_scene(spec, synthesize_scene(spec, source_input), det_acquisition)
    else:
        observed = observe_scene(spec, synthesize_scene(spec, source_input), det_acquisition)
    if isinstance(observed.observation, ArraySceneObservation):
        return np.asarray(observed.observation.native.expected_linear_counts, dtype=np.float64)
    assert isinstance(observed.observation, SR430SceneObservation)
    return np.asarray(observed.observation.native.expected_raw_counts, dtype=np.float64)


_VACUUM_NUMERIC_PARAMETERS: frozenset[str] = frozenset(
    {
        "excitation_temperature_eV",
        "neutral_argon_density_m3",
        "line_of_sight_m",
        "total_upper_column_density_m2",
        "gas_temperature_K",
        "electron_density_m3",
        "electron_temperature_eV",
        "intrinsic_gaussian_sigma_pm",
        "intrinsic_lorentz_hwhm_pm",
        "metastable_4s_density_m3",
        "ar_ii_ion_fraction",
        "ar_ii_excitation_temperature_eV",
        "continuum_gaunt_ff",
        "continuum_biberman_xi_fb",
    }
)


def _reject_nonlinear_array_predictor(acquisition: SceneAcquisition) -> None:
    if (
        isinstance(acquisition, ArraySceneAcquisition)
        and acquisition.instrument.nonlinearity_curvature != 0.0
    ):
        raise ValueError(
            "linear expected-count scene predictors require nonlinearity_curvature == 0.0"
        )


def make_vacuum_ar_i_predictor(
    base_source: VacuumPlasmaSourceInput,
    acquisition: SceneAcquisition,
    *,
    run_id: str = "640000000001",
) -> tuple[ForwardModelIdentity, Callable[[dict[str, float]], FloatArray]]:
    """Create a deterministic scene predictor parameterized by vacuum Ar I plasma parameters."""
    _reject_nonlinear_array_predictor(acquisition)
    det_acq = _deterministic_acquisition(acquisition)
    obs_mode: Literal["array_expected_counts", "sr430_scan_expected_counts"] = (
        "array_expected_counts"
        if isinstance(det_acq, ArraySceneAcquisition)
        else "sr430_scan_expected_counts"
    )
    transfer: Literal["optically_thin", "uniform_slab"] = (
        "optically_thin"
        if base_source.parameters.self_absorption_mode == "none"
        else "uniform_slab"
    )
    sources = vacuum_plasma_sources(base_source)
    spec = SceneSpec(
        run_id=run_id,
        sources=sources,
        wavelength_medium=WavelengthMedium.VACUUM,
        transfer=transfer,
        observation=obs_mode,
        evidence="simulation_assumption_only",
    )
    identity = ForwardModelIdentity(
        model_id="vacuum_ar_i_scene_forward",
        model_family="vacuum_boltzmann",
        population_model="truncated_boltzmann",
        transfer_mode=transfer,
        source_hashes={s.role: s.sha256 for s in sources},
        review_status="simulation_assumption_only",
    )

    def predict(physical: dict[str, float]) -> FloatArray:
        unknown = set(physical) - _VACUUM_NUMERIC_PARAMETERS
        if unknown:
            raise ValueError(f"unsupported/non-numeric vacuum Ar I parameter(s): {sorted(unknown)}")
        data = base_source.parameters.model_dump()
        data.update(physical)
        new_params = BroadbandForwardParameters.model_validate(data)
        updated_source = replace(base_source, parameters=new_params)
        return _extract_expected_counts(spec, updated_source, det_acq)

    return identity, predict


def make_m2_cr_predictor(
    base_source: M2SourceInput,
    acquisition: SceneAcquisition,
    *,
    extra_sources: tuple[SceneSource, ...] = (),
    run_id: str = "640000000002",
) -> tuple[ForwardModelIdentity, Callable[[dict[str, float]], FloatArray]]:
    """Create a deterministic scene predictor parameterized by Maxwellian M2 CR parameters."""
    _reject_nonlinear_array_predictor(acquisition)
    det_acq = _deterministic_acquisition(acquisition)
    obs_mode: Literal["array_expected_counts", "sr430_scan_expected_counts"] = (
        "array_expected_counts"
        if isinstance(det_acq, ArraySceneAcquisition)
        else "sr430_scan_expected_counts"
    )
    sources = m2_scene_sources(base_source, extra_sources=extra_sources)
    spec = SceneSpec(
        run_id=run_id,
        sources=sources,
        wavelength_medium=base_source.wavelength_medium,
        transfer="optically_thin",
        observation=obs_mode,
        evidence="simulation_assumption_only",
    )
    identity = ForwardModelIdentity(
        model_id="m2_maxwellian_cr_scene_forward",
        model_family="m2_maxwellian_cr",
        population_model="maxwellian_cr",
        transfer_mode="optically_thin",
        source_hashes={s.role: s.sha256 for s in sources},
        review_status="simulation_assumption_only",
    )
    allowed_fields = {
        "electron_temperature_eV",
        "electron_density_m3",
        "neutral_argon_density_m3",
        "line_of_sight_m",
        "beta_1s4",
        "beta_1s2",
        "intrinsic_gaussian_sigma_pm",
        "intrinsic_lorentz_hwhm_pm",
    }

    def predict(physical: dict[str, float]) -> FloatArray:
        unknown = set(physical) - allowed_fields
        if unknown:
            raise ValueError(f"unknown M2 CR parameter(s): {sorted(unknown)}")
        updated_source = replace(
            base_source,
            electron_temperature_eV=physical.get(
                "electron_temperature_eV", base_source.electron_temperature_eV
            ),
            electron_density_m3=physical.get(
                "electron_density_m3", base_source.electron_density_m3
            ),
            neutral_argon_density_m3=physical.get(
                "neutral_argon_density_m3", base_source.neutral_argon_density_m3
            ),
            line_of_sight_m=physical.get("line_of_sight_m", base_source.line_of_sight_m),
            beta_1s4=physical.get("beta_1s4", base_source.beta_1s4),
            beta_1s2=physical.get("beta_1s2", base_source.beta_1s2),
            intrinsic_gaussian_sigma_pm=physical.get(
                "intrinsic_gaussian_sigma_pm", base_source.intrinsic_gaussian_sigma_pm
            ),
            intrinsic_lorentz_hwhm_pm=physical.get(
                "intrinsic_lorentz_hwhm_pm", base_source.intrinsic_lorentz_hwhm_pm
            ),
        )
        return _extract_expected_counts(spec, updated_source, det_acq)

    return identity, predict


def generate_synthetic_observation(
    source_input: VacuumPlasmaSourceInput | M2SourceInput,
    acquisition: SceneAcquisition,
    *,
    observation_id: str,
    use_sampled: bool = True,
    extra_sources: tuple[SceneSource, ...] = (),
    run_id: str = "640000000099",
) -> DiagnosticObservation:
    """Synthesize a physical scene and generate a DiagnosticObservation via observe_scene."""
    obs_mode: Literal["array_expected_counts", "sr430_scan_expected_counts"] = (
        "array_expected_counts"
        if isinstance(acquisition, ArraySceneAcquisition)
        else "sr430_scan_expected_counts"
    )
    if isinstance(source_input, VacuumPlasmaSourceInput):
        sources = vacuum_plasma_sources(source_input)
        transfer: Literal["optically_thin", "uniform_slab"] = (
            "optically_thin"
            if source_input.parameters.self_absorption_mode == "none"
            else "uniform_slab"
        )
        spec = SceneSpec(
            run_id=run_id,
            sources=sources,
            wavelength_medium=WavelengthMedium.VACUUM,
            transfer=transfer,
            observation=obs_mode,
            evidence="simulation_assumption_only",
        )
        observed: Any = observe_scene(spec, synthesize_scene(spec, source_input), acquisition)
    else:
        sources = m2_scene_sources(source_input, extra_sources=extra_sources)
        spec = SceneSpec(
            run_id=run_id,
            sources=sources,
            wavelength_medium=source_input.wavelength_medium,
            transfer="optically_thin",
            observation=obs_mode,
            evidence="simulation_assumption_only",
        )
        observed = observe_scene(spec, synthesize_scene(spec, source_input), acquisition)
    return observation_from_scene(
        observed,
        observation_id=observation_id,
        use_sampled=use_sampled,
    )


def run_synthetic_recovery_closed_loop(
    *,
    case_id: str,
    forward_model: ForwardModelIdentity,
    predictor: Callable[[dict[str, float]], FloatArray],
    observation: DiagnosticObservation,
    parameters: tuple[ParameterSpec, ...],
    truth_physical: dict[str, float],
    likelihood: LikelihoodKind = "gaussian_wls",
    optimizer: OptimizerKind = "trf_wls_multistart",
    additional_starts_physical: tuple[tuple[float, ...], ...] = (),
    max_evaluations: int = 300,
    relative_solution_tolerance: float = 1e-3,
    random_seed: int | None = None,
) -> SyntheticRecoveryReport:
    """Run an end-to-end synthetic closed-loop inversion and diagnose recovery vs truth."""
    if observation.data_origin != "synthetic_simulation":
        raise ValueError("run_synthetic_recovery_closed_loop requires synthetic_simulation data")
    problem = InferenceProblem(
        problem_id=case_id,
        forward_model=forward_model,
        parameters=parameters,
        likelihood=likelihood,
        optimizer=optimizer,
        additional_starts_physical=additional_starts_physical,
        max_evaluations=max_evaluations,
        relative_solution_tolerance=relative_solution_tolerance,
        random_seed=random_seed,
        evidence_level="E3",
    )
    free_names = {p.name for p in problem.free_parameters}
    missing_truth = sorted(free_names - set(truth_physical))
    if missing_truth:
        raise ValueError(f"truth_physical missing free parameter(s): {missing_truth}")
    all_param_names = {p.name for p in problem.parameters}
    unknown_truth = sorted(set(truth_physical) - all_param_names)
    if unknown_truth:
        raise ValueError(f"truth_physical contains unknown parameter(s): {unknown_truth}")

    bound = BoundInferenceProblem(problem, observation, predictor)
    result = solve_inference_problem(bound)

    errors: list[ParameterRecoveryError] = []
    diagnosis: list[str] = []
    if result.status != "converged" or result.estimated_physical is None:
        diagnosis.append(
            f"Optimization did not converge (status={result.status}, reason={result.reason_code})."
        )
    else:
        for param in problem.free_parameters:
            truth_val = float(truth_physical[param.name])
            est_val = float(result.estimated_physical[param.name])
            abs_err = est_val - truth_val
            rel_err = abs(abs_err) / abs(truth_val) if truth_val != 0.0 else math.nan
            errors.append(
                ParameterRecoveryError(
                    name=param.name,
                    unit=param.unit,
                    truth=truth_val,
                    estimate=est_val,
                    absolute_error=abs_err,
                    relative_error=rel_err,
                )
            )
            if math.isfinite(rel_err) and rel_err > 0.15:
                diagnosis.append(
                    f"{param.name} relative recovery error {rel_err:.2%} exceeds 15% "
                    "(check noise, boundary hit, or parameter coupling)."
                )
        if result.inconsistent_multistart:
            sep_text = (
                f"{result.maximum_scaled_separation:.4g}"
                if result.maximum_scaled_separation is not None
                else "unknown"
            )
            diagnosis.append(
                "Multi-start solutions separated beyond tolerance "
                f"(max_scaled_sep={sep_text}); "
                "parameters are likely non-identifiable or weakly constrained."
            )
        if result.best_solution_on_boundary:
            diagnosis.append("Best solution hit at least one parameter bound.")

    return SyntheticRecoveryReport(
        case_id=case_id,
        truth_physical=dict(truth_physical),
        result=result,
        parameter_errors=tuple(errors),
        unrecoverable_diagnosis=tuple(diagnosis),
        experimental_validation=False,
    )
