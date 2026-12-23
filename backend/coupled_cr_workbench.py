"""Synthetic-only coupled-CR workbench service over the authoritative simulate stack."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, TypeVar, cast
from uuid import uuid4

import numpy as np
from pydantic import Field, model_validator

from arspectwin.atomic.kinetic_admission import AdmittedKinetics
from arspectwin.atomic_io import replace_with_retry
from arspectwin.common.filesystem import reject_linked_path
from arspectwin.infer.unified_problem import ParameterSpec
from arspectwin.schemas import StrictModel
from arspectwin.simulate.ar_coupled_theory import (
    ATM01_EVIDENCE_LABEL,
    ATM01_P1_EVIDENCE_LABEL,
    ATM01_P1_PRESET_ID,
    ATM01_PRESET_ID,
    P1LxcatSourceUnavailableError,
    build_atm01_experiment_spec,
    solve_atm01_steady,
)
from arspectwin.simulate.capability_registry import (
    SYNTHETIC_COUPLED_CR_CAPABILITY_ID,
)
from arspectwin.simulate.coupled_cr_experiment import (
    CoupledCRExperimentSpec,
    apply_coupled_cr_parameters,
    coupled_cr_experiment_identity,
    evaluate_coupled_cr_experiment,
    make_coupled_cr_observation,
)
from arspectwin.simulate.coupled_cr_joint import (
    CoupledCRJointObservationCollection,
    JointObservationMember,
    JointParameterBinding,
    compare_joint_and_single_diagnosis,
)
from arspectwin.simulate.coupled_cr_sensitivity import (
    CoupledCRScanAxis,
    analyze_coupled_cr_sensitivity,
    run_coupled_cr_virtual_experiment_scan,
)
from arspectwin.simulate.coupled_cr_synthetic import (
    SYNTHETIC_COUPLED_CR_CAPABILITY,
    build_synthetic_coupled_cr_band_instrument,
    build_synthetic_coupled_cr_spec,
)
from arspectwin.simulate.coupled_cr_timeline import run_coupled_cr_timeline
from arspectwin.simulate.scientific_spec import NoBoolFloat
from backend.errors import (
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
)
from backend.runs import PROJECT_ROOT, RUN_ID_PATTERN, RUNS_ROOT

DEFAULT_COUPLED_CR_RUNS_ROOT = RUNS_ROOT / "coupled_cr"
_EVIDENCE_NOTE = (
    "Synthetic E3 software validation only; not real-plasma diagnostic evidence. "
    "Layer D remains BLOCKED and no real kinetics data are admitted."
)
CoupledCRPreset = Literal[
    "synthetic_two_level",
    "atm01_ar_coupled_23state",
    "atm01_ar_coupled_23state_lxcat_p1",
]


def _p1_lxcat_available() -> bool:
    """Whether local Puech/NGFSRDW v0.2.0 sources for the P1 preset are present."""

    try:
        from arspectwin.simulate.m2_public_sources import M2PublicSourceRepository

        repo = M2PublicSourceRepository.for_project_root(PROJECT_ROOT)
        return not repo.missing_paths()
    except Exception:
        return False




def _now() -> str:
    return datetime.now(UTC).isoformat()


def _reject_json_constant(token: str) -> Any:
    raise ValueError(f"non-standard JSON constant is not allowed: {token}")


def _strict_json_loads(text: str) -> Any:
    return json.loads(text, parse_constant=_reject_json_constant)


def _canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")


def _digest(value: Any) -> str:
    return "sha256:" + hashlib.sha256(_canonical_bytes(value)).hexdigest()


def _finite_or_none(value: float | None) -> float | None:
    if value is None:
        return None
    number = float(value)
    return number if np.isfinite(number) else None


def _reject_steady_transient_fields(
    mode: str,
    pulse_duration_s: float,
    afterglow_duration_s: float,
    initial_population_scale: float,
    exposure_start_s: float,
    exposure_end_s: float,
) -> None:
    if mode != "steady":
        return
    offending: list[str] = []
    if initial_population_scale != 1.0:
        offending.append("initial_population_scale")
    if pulse_duration_s != 0.2:
        offending.append("pulse_duration_s")
    if afterglow_duration_s != 1.0:
        offending.append("afterglow_duration_s")
    if exposure_start_s != 0.0 or exposure_end_s != 0.2:
        offending.append("exposure_start_s/exposure_end_s")
    if offending:
        raise ValueError(
            f"transient-only parameter(s) not supported in steady mode: {offending}"
        )


class CoupledCRSimulateRequest(StrictModel):
    preset: CoupledCRPreset = (
        "synthetic_two_level"
    )
    mode: Literal["steady", "transient"] = "steady"
    electron_temperature_eV: NoBoolFloat = Field(default=2.2, gt=0.0, le=10.0)
    electron_density_m3: NoBoolFloat = Field(default=1.0e17, ge=0.0, le=1.0e21)
    pulse_duration_s: NoBoolFloat = Field(default=0.2, gt=0.0, le=10.0)
    afterglow_duration_s: NoBoolFloat = Field(default=1.0, gt=0.0, le=100.0)
    initial_population_scale: NoBoolFloat = Field(default=1.0, gt=0.0, le=100.0)
    exposure_start_s: NoBoolFloat = Field(default=0.0, ge=0.0, le=100.0)
    exposure_end_s: NoBoolFloat = Field(default=0.2, gt=0.0, le=100.0)
    noisy_seed: int | None = Field(default=None, ge=0)
    save_artifact: bool = False

    @model_validator(mode="after")
    def _validate_window(self) -> CoupledCRSimulateRequest:
        if self.mode == "transient":
            if self.exposure_end_s <= self.exposure_start_s:
                raise ValueError("exposure_end_s must exceed exposure_start_s")
            total = self.pulse_duration_s + self.afterglow_duration_s
            if self.exposure_end_s > total + 1e-12:
                raise ValueError("exposure window exceeds pulse + afterglow duration")
        _reject_steady_transient_fields(
            self.mode,
            float(self.pulse_duration_s),
            float(self.afterglow_duration_s),
            float(self.initial_population_scale),
            float(self.exposure_start_s),
            float(self.exposure_end_s),
        )
        return self


class CoupledCRScanRequest(CoupledCRSimulateRequest):
    axis: Literal[
        "electron_temperature_eV", "electron_density_m3", "pulse_duration_s"
    ] = "electron_temperature_eV"
    values: tuple[NoBoolFloat, ...] = Field(default=(2.0, 2.2, 2.4), min_length=2, max_length=8)

    @model_validator(mode="after")
    def _validate_scan(self) -> CoupledCRScanRequest:
        if self.mode == "steady" and self.axis == "pulse_duration_s":
            raise ValueError("pulse_duration_s scan requires transient mode")
        if len(set(self.values)) != len(self.values):
            raise ValueError("scan values must be distinct")
        return self


class CoupledCRSensitivityRequest(StrictModel):
    preset: CoupledCRPreset = (
        "synthetic_two_level"
    )
    mode: Literal["steady", "transient"] = "steady"
    electron_temperature_eV: NoBoolFloat = Field(default=2.2, gt=0.0, le=10.0)
    electron_density_m3: NoBoolFloat = Field(default=1.0e17, ge=0.0, le=1.0e21)
    pulse_duration_s: NoBoolFloat = Field(default=0.2, gt=0.0, le=10.0)
    afterglow_duration_s: NoBoolFloat = Field(default=1.0, gt=0.0, le=100.0)
    exposure_start_s: NoBoolFloat = Field(default=0.0, ge=0.0, le=100.0)
    exposure_end_s: NoBoolFloat = Field(default=0.2, gt=0.0, le=100.0)
    observation_noise_std_counts: NoBoolFloat | None = Field(default=None, gt=0.0)
    relative_steps: NoBoolFloat = Field(default=1.0e-5, gt=0.0, le=1.0)
    line_window_nm: NoBoolFloat = Field(default=5.0, gt=0.0, le=100.0)
    band_count: int = Field(default=4, ge=1, le=16)
    save_artifact: bool = False

    @model_validator(mode="after")
    def _validate_sensitivity_window(self) -> CoupledCRSensitivityRequest:
        _reject_steady_transient_fields(
            self.mode,
            float(self.pulse_duration_s),
            float(self.afterglow_duration_s),
            1.0,
            float(self.exposure_start_s),
            float(self.exposure_end_s),
        )
        if self.mode == "transient" and self.exposure_end_s <= self.exposure_start_s:
            raise ValueError("exposure_end_s must exceed exposure_start_s")
        return self


class CoupledCRJointRequest(StrictModel):
    joint_kind: Literal["multiwindow", "multiband"] = "multiwindow"
    electron_temperature_eV: NoBoolFloat = Field(default=2.4, gt=1.3, lt=3.7)
    electron_density_m3: NoBoolFloat = Field(default=1.0e17, ge=2.5e16, le=4.5e17)
    max_evaluations: int = Field(default=180, ge=20, le=2000)
    save_artifact: bool = False


class CoupledCRStatusResponse(StrictModel):
    synthetic_test_only: Literal[True] = True
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False
    evidence_level: Literal["E3"] = "E3"
    scientific_validation: Literal["not_validated"] = "not_validated"
    production_model_release: Literal["not_released"] = "not_released"
    coupled_cr_readiness: Literal["blocked"] = "blocked"
    real_kinetics_data_admitted: Literal[False] = False
    capability: dict[str, Any]
    evidence_note: str = _EVIDENCE_NOTE


class CoupledCRSimulateResponse(StrictModel):
    run_id: str | None = None
    preset: CoupledCRPreset = (
        "synthetic_two_level"
    )
    mode: Literal["steady", "transient"]
    experiment_id: str
    spec_identity_sha256: str
    pixel_centers_nm: list[float]
    expected_counts: list[float]
    sampled_counts: list[float]
    valid_mask: list[bool]
    state_ids: list[str] | None = None
    sample_times_s: list[float] | None = None
    populations_m3: list[list[float]] | None = None
    instant_line_radiance_W_m2_sr: list[list[float]] | None = None
    synthetic_test_only: Literal[True] = True
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False
    evidence_level: Literal["E3"] = "E3"
    scientific_validation: Literal["not_validated"] = "not_validated"
    production_model_release: Literal["not_released"] = "not_released"


class CoupledCRScanResponse(StrictModel):
    run_id: str | None = None
    preset: CoupledCRPreset = (
        "synthetic_two_level"
    )
    experiment_id: str
    dataset_id: str
    axis_name: str
    axis_unit: str
    axis_values: list[float]
    parameter_cases: list[dict[str, float]]
    success_mask: list[bool]
    failure_reasons: list[str | None]
    pixel_centers_nm: list[float]
    expected_counts: list[list[float]]
    sampled_counts: list[list[float]]
    elapsed_s: float
    lineage: dict[str, str]
    synthetic_test_only: Literal[True] = True
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False
    evidence_level: Literal["E3"] = "E3"
    production_model_release: Literal["not_released"] = "not_released"


class CoupledCRUncertaintySource(StrictModel):
    category: str
    status: str
    method: str
    summary_note: str
    parameter_std_physical: dict[str, float] | None = None


class CoupledCRSensitivityResponse(StrictModel):
    run_id: str | None = None
    preset: CoupledCRPreset = (
        "synthetic_two_level"
    )
    problem_id: str
    mode: Literal["steady", "transient"]
    parameter_names: list[str]
    parameter_units: list[str]
    evaluation_physical: dict[str, float]
    data_effective_rank: int
    effective_rank: int
    is_data_locally_full_rank: bool
    is_locally_full_rank: bool
    condition_number_finite: bool
    condition_number: float | None
    strong_correlations: list[list[Any]]
    line_transition_ids: list[str]
    line_sensitivity: list[list[float | None]]
    line_coverage_status: list[str]
    line_valid_channel_counts: list[int]
    band_bounds_nm: list[list[float]]
    band_sensitivity: list[list[float]]
    observation_noise_status: str
    uncertainty_sources: dict[str, CoupledCRUncertaintySource]
    complete_scientific_uncertainty_quantified: bool
    locality_caveat: str
    synthetic_test_only: Literal[True] = True
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False
    evidence_level: Literal["E3"] = "E3"
    production_model_release: Literal["not_released"] = "not_released"


class CoupledCRJointSingleSummary(StrictModel):
    accepted: bool
    verdict: str
    rejection_reasons: list[str]
    estimated_physical: dict[str, float] | None
    confidence_intervals_1sigma_physical: dict[str, list[float]] | None
    data_effective_rank: int
    is_data_locally_full_rank: bool
    condition_number_finite: bool
    condition_number: float | None


class CoupledCRJointResponse(StrictModel):
    run_id: str | None = None
    joint_kind: Literal["multiwindow", "multiband"]
    collection_sha256: str
    joint: CoupledCRJointSingleSummary
    singles: dict[str, CoupledCRJointSingleSummary]
    rank_summary: dict[str, Any]
    recovery_summary: dict[str, Any]
    temporal_overlap_caveat: str
    synthetic_test_only: Literal[True] = True
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False
    evidence_level: Literal["E3"] = "E3"
    production_model_release: Literal["not_released"] = "not_released"


class CoupledCRRunSummary(StrictModel):
    run_id: str
    kind: Literal["simulate", "scan", "sensitivity", "joint"]
    archived_at: str
    request_sha256: str
    result_sha256: str
    evidence_level: Literal["E3"] = "E3"
    synthetic_test_only: Literal[True] = True
    experimental_validation: Literal[False] = False


class CoupledCRRunListResponse(StrictModel):
    runs: list[CoupledCRRunSummary]
    root_relative_path: str


class CoupledCRRunDetailResponse(StrictModel):
    manifest: dict[str, Any]
    request: dict[str, Any]
    result: dict[str, Any]


class CoupledCRReplayResponse(StrictModel):
    run_id: str
    kind: Literal["simulate", "scan", "sensitivity", "joint"]
    archived_result_sha256: str
    replayed_result_sha256: str
    replay_matched: bool
    evidence_level: Literal["E3"] = "E3"
    synthetic_test_only: Literal[True] = True
    experimental_validation: Literal[False] = False


_REQUEST_MODELS: dict[str, type[StrictModel]] = {
    "simulate": CoupledCRSimulateRequest,
    "scan": CoupledCRScanRequest,
    "sensitivity": CoupledCRSensitivityRequest,
    "joint": CoupledCRJointRequest,
}
_ResponseT = TypeVar("_ResponseT", bound=StrictModel)


def _inside_runs_root(path: Path, root: Path) -> Path:
    try:
        reject_linked_path(path)
        resolved = path.resolve()
        if not resolved.is_relative_to(root.resolve()):
            raise ValueError("path escapes coupled-CR runs root")
        return resolved
    except (OSError, ValueError) as error:
        raise SimulatorInvalidRequestError("coupled-CR run path is invalid") from error


def _archive_file(directory: Path, root: Path, name: str) -> Path:
    if name not in {"manifest.json", "request.json", "result.json"}:
        raise ValueError("unsupported coupled-CR archive file")
    candidate = directory / name
    try:
        reject_linked_path(candidate)
        resolved = candidate.resolve()
        if not resolved.is_relative_to(root.resolve()):
            raise ValueError("archive file escapes runs root")
        if candidate.is_symlink() or candidate.is_junction() or not resolved.is_file():
            raise ValueError("archive file is missing or not a regular file")
        return resolved
    except (OSError, ValueError) as error:
        raise SimulatorUnavailableError(
            f"coupled-CR archive file is unavailable: {name}"
        ) from error


def _parameter_bounds_specs(
    temperature: float, density: float,
) -> tuple[ParameterSpec, ParameterSpec]:
    return (
        ParameterSpec(
            name="electron_temperature_eV", unit="eV", role="free",
            value=float(temperature), lower=1.3, upper=3.7, transform="log", scale=1.0,
        ),
        ParameterSpec(
            name="electron_density_m3", unit="m-3", role="free",
            value=float(density), lower=2.5e16, upper=4.5e17, transform="log", scale=1.0,
        ),
    )


class CoupledCRWorkbenchService:
    def __init__(self, runs_root: Path | None = None) -> None:
        self.runs_root = (runs_root or DEFAULT_COUPLED_CR_RUNS_ROOT).resolve()

    def status(self) -> CoupledCRStatusResponse:
        capability = dict(SYNTHETIC_COUPLED_CR_CAPABILITY)
        p1_available = _p1_lxcat_available()
        available_presets = ["synthetic_two_level", ATM01_PRESET_ID]
        preset_options: list[dict[str, Any]] = [
            {
                "id": "synthetic_two_level",
                "label": "三能级合成夹具（软件测试）",
                "state_count": 3,
                "evidence_level": "E3",
                "evidence_label": "synthetic two-line/three-level software test fixture",
            },
            {
                "id": ATM01_PRESET_ID,
                "label": "Ar I/Ar II 23 态耦合理论预设（假设/E2-E3）",
                "state_count": 23,
                "evidence_level": "E3",
                "evidence_label": ATM01_EVIDENCE_LABEL,
            },
        ]
        if p1_available:
            available_presets.append(ATM01_P1_PRESET_ID)
            preset_options.append({
                "id": ATM01_P1_PRESET_ID,
                "label": "Ar I/Ar II 23 态 P1 LXCat 来源预设（本地数据/E3）",
                "state_count": 23,
                "evidence_level": "E3",
                "evidence_label": ATM01_P1_EVIDENCE_LABEL,
            })
        capability["available_presets"] = available_presets
        capability["default_preset"] = "synthetic_two_level"
        capability["atm01_preset"] = {
            "preset": ATM01_PRESET_ID,
            "state_count": 23,
            "species": ["Ar I (15 states)", "Ar II (8 states)"],
            "evidence_label": ATM01_EVIDENCE_LABEL,
        }
        capability["atm01_p1_preset_available"] = p1_available
        if p1_available:
            capability["atm01_p1_preset"] = {
                "preset": ATM01_P1_PRESET_ID,
                "state_count": 23,
                "species": ["Ar I (15 states)", "Ar II (8 states)"],
                "evidence_label": ATM01_P1_EVIDENCE_LABEL,
            }
        capability["preset_options"] = preset_options
        return CoupledCRStatusResponse(capability=capability)

    def _build_spec(
        self, request: Any, *, experiment_id: str, mode: str | None = None,
    ) -> CoupledCRExperimentSpec:
        resolved_mode: Literal["steady", "transient"] = (
            "transient"
            if (mode if mode is not None else getattr(request, "mode", "steady")) == "transient"
            else "steady"
        )
        preset = getattr(request, "preset", "synthetic_two_level")
        if preset in (ATM01_PRESET_ID, ATM01_P1_PRESET_ID):
            p1 = preset == ATM01_P1_PRESET_ID
            if p1 and not _p1_lxcat_available():
                raise SimulatorUnavailableError(
                    "P1 local LXCat source files (Puech/NGFSRDW v0.2.0) are unavailable"
                )
            try:
                return build_atm01_experiment_spec(
                    experiment_id=experiment_id,
                    mode=resolved_mode,
                    electron_temperature_eV=float(request.electron_temperature_eV),
                    electron_density_m3=float(request.electron_density_m3),
                    pulse_duration_s=float(getattr(request, "pulse_duration_s", 0.2)),
                    afterglow_duration_s=float(getattr(request, "afterglow_duration_s", 1.0)),
                    initial_population_scale=float(
                        getattr(request, "initial_population_scale", 1.0)
                    ),
                    exposure_window_s=(
                        float(getattr(request, "exposure_start_s", 0.0)),
                        float(getattr(request, "exposure_end_s", 0.2)),
                    ),
                    ar_i_rate_source="lxcat_puech_ngfsrdw" if p1 else "synthetic",
                    project_root=PROJECT_ROOT,
                )
            except P1LxcatSourceUnavailableError as error:
                raise SimulatorUnavailableError(str(error)) from error
        return build_synthetic_coupled_cr_spec(
            experiment_id=experiment_id,
            mode=resolved_mode,
            electron_temperature_eV=float(request.electron_temperature_eV),
            electron_density_m3=float(request.electron_density_m3),
            pulse_duration_s=float(getattr(request, "pulse_duration_s", 0.2)),
            afterglow_duration_s=float(getattr(request, "afterglow_duration_s", 1.0)),
            initial_population_scale=float(
                getattr(request, "initial_population_scale", 1.0)
            ),
            exposure_window_s=(
                float(getattr(request, "exposure_start_s", 0.0)),
                float(getattr(request, "exposure_end_s", 0.2)),
            ),
        )

    def _compute_simulate(
        self, request: CoupledCRSimulateRequest,
    ) -> CoupledCRSimulateResponse:
        spec = self._build_spec(request, experiment_id=f"synthetic-{request.mode}-coupled-cr")
        identity = coupled_cr_experiment_identity(spec)
        dataset = (
            spec.dataset.dataset
            if isinstance(spec.dataset, AdmittedKinetics)
            else spec.dataset
        )
        if spec.mode == "steady":
            prediction = evaluate_coupled_cr_experiment(spec, None, seed=request.noisy_seed)
            state_ids: list[str] | None = None
            populations: list[list[float]] | None = None
            if request.preset in (ATM01_PRESET_ID, ATM01_P1_PRESET_ID):
                total_argon = dict(spec.totals_m3).get("Ar", 1.0e18)
                period = spec.periods[0]
                steady = solve_atm01_steady(
                    dataset,
                    electron_temperature_eV=period.electron_temperature_eV,
                    electron_density_m3=period.electron_density_m3,
                    total_argon_m3=total_argon,
                    process_ids=spec.process_ids,
                    radiative_ids=spec.radiative_ids,
                )
                state_ids = list(steady.state_ids)
                populations = [steady.population_m3.tolist()]
            return CoupledCRSimulateResponse(
                preset=request.preset,
                mode="steady",
                experiment_id=spec.experiment_id,
                spec_identity_sha256=identity.identity_sha256,
                pixel_centers_nm=(prediction.pixel_centers_m * 1e9).tolist(),
                expected_counts=prediction.expected_counts.tolist(),
                sampled_counts=prediction.sampled_counts.tolist(),
                valid_mask=prediction.valid_mask.tolist(),
                state_ids=state_ids,
                populations_m3=populations,
            )
        periods, initial, instrument = apply_coupled_cr_parameters(spec, {})
        timeline = run_coupled_cr_timeline(
            dataset,
            process_ids=spec.process_ids,
            radiative_ids=spec.radiative_ids,
            periods=periods,
            sample_times_s=spec.sample_times_s,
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
            seed=request.noisy_seed,
        )
        observation = timeline.exposures[0].forward.instrument_observation
        if observation is None:
            raise SimulatorUnavailableError("timeline produced no exposure observation")
        return CoupledCRSimulateResponse(
            preset=request.preset,
            mode="transient",
            experiment_id=spec.experiment_id,
            spec_identity_sha256=identity.identity_sha256,
            pixel_centers_nm=(np.asarray(observation.pixel_centers_m) * 1e9).tolist(),
            expected_counts=np.asarray(observation.expected_linear_counts).tolist(),
            sampled_counts=np.asarray(observation.counts).tolist(),
            valid_mask=np.asarray(
                np.isfinite(observation.counts) & (observation.counts >= 0.0)
            ).tolist(),
            state_ids=list(timeline.state_ids),
            sample_times_s=np.asarray(timeline.sample_times_s).tolist(),
            populations_m3=np.asarray(timeline.populations_m3).tolist(),
            instant_line_radiance_W_m2_sr=np.asarray(
                timeline.instant_line_radiance_W_m2_sr
            ).tolist(),
        )

    def _compute_scan(self, request: CoupledCRScanRequest) -> CoupledCRScanResponse:
        spec = self._build_spec(request, experiment_id=f"synthetic-{request.mode}-scan")
        units = {"electron_temperature_eV": "eV", "electron_density_m3": "m-3",
                 "pulse_duration_s": "s"}
        axis = CoupledCRScanAxis(request.axis, units[request.axis], tuple(request.values))
        dataset = run_coupled_cr_virtual_experiment_scan(spec, (axis,), seed=request.noisy_seed)
        cases = [
            {str(name): float(value) for name, value in case}
            for case in dataset.parameter_cases
        ]
        return CoupledCRScanResponse(
            preset=request.preset,
            experiment_id=spec.experiment_id,
            dataset_id=dataset.dataset_id,
            axis_name=axis.name,
            axis_unit=axis.unit,
            axis_values=list(axis.values),
            parameter_cases=cases,
            success_mask=dataset.success_mask.tolist(),
            failure_reasons=list(dataset.failure_reasons),
            pixel_centers_nm=(dataset.pixel_centers_m * 1e9).tolist(),
            expected_counts=dataset.expected_counts.tolist(),
            sampled_counts=dataset.sampled_counts.tolist(),
            elapsed_s=float(dataset.elapsed_s),
            lineage=dict(dataset.lineage),
        )

    def _compute_sensitivity(
        self, request: CoupledCRSensitivityRequest,
    ) -> CoupledCRSensitivityResponse:
        spec = self._build_spec(
            request, experiment_id=f"synthetic-{request.mode}-sensitivity",
        )
        if spec.mode == "transient":
            if request.exposure_end_s <= request.exposure_start_s:
                raise SimulatorInvalidRequestError(
                    "exposure_end_s must exceed exposure_start_s"
                )
            if request.exposure_end_s > (
                request.pulse_duration_s + request.afterglow_duration_s
            ) + 1e-12:
                raise SimulatorInvalidRequestError(
                    "exposure window exceeds pulse + afterglow duration"
                )
        try:
            specs = _parameter_bounds_specs(
                float(request.electron_temperature_eV),
                float(request.electron_density_m3),
            )
        except ValueError as error:
            raise SimulatorInvalidRequestError(str(error)) from error
        report = analyze_coupled_cr_sensitivity(
            spec,
            problem_id=f"synthetic-{request.mode}-sensitivity",
            parameter_specs=specs,
            baseline_values={
                "electron_temperature_eV": float(request.electron_temperature_eV),
                "electron_density_m3": float(request.electron_density_m3),
            },
            observation_noise_std_counts=(
                None if request.observation_noise_std_counts is None
                else float(request.observation_noise_std_counts)
            ),
            relative_steps=float(request.relative_steps),
            line_window_m=float(request.line_window_nm) * 1e-9,
            band_count=int(request.band_count),
        )
        condition = _finite_or_none(report.identifiability.condition_number)
        line_sensitivity = [
            [_finite_or_none(float(value)) for value in row]
            for row in report.line_sensitivity
        ]
        sources: dict[str, CoupledCRUncertaintySource] = {
            str(name): CoupledCRUncertaintySource(
                category=record.category,
                status=record.status,
                method=record.method or "",
                summary_note=record.summary_note,
                parameter_std_physical=(
                    None if record.parameter_std_physical is None
                    else {
                        key: float(value)
                        for key, value in record.parameter_std_physical.items()
                        if np.isfinite(float(value))
                    }
                ),
            )
            for name, record in report.uncertainty_budget.sources.items()
        }
        return CoupledCRSensitivityResponse(
            preset=request.preset,
            problem_id=report.problem_id,
            mode=spec.mode,
            parameter_names=list(report.parameter_names),
            parameter_units=list(report.parameter_units),
            evaluation_physical=dict(report.evaluation_physical),
            data_effective_rank=int(report.identifiability.data_effective_rank),
            effective_rank=int(report.identifiability.effective_rank),
            is_data_locally_full_rank=bool(
                report.identifiability.is_data_locally_full_rank
            ),
            is_locally_full_rank=bool(report.identifiability.is_locally_full_rank),
            condition_number_finite=condition is not None,
            condition_number=condition,
            strong_correlations=[
                [str(name_a), str(name_b), float(corr)]
                for name_a, name_b, corr in report.identifiability.strong_correlations
            ],
            line_transition_ids=list(report.line_transition_ids),
            line_sensitivity=line_sensitivity,
            line_coverage_status=list(report.line_coverage_status),
            line_valid_channel_counts=list(report.line_valid_channel_counts),
            band_bounds_nm=[
                [float(low) * 1e9, float(high) * 1e9] for low, high in report.band_bounds_m
            ],
            band_sensitivity=[
                [float(value) for value in row] for row in report.band_sensitivity
            ],
            observation_noise_status=report.observation_noise_status,
            uncertainty_sources=sources,
            complete_scientific_uncertainty_quantified=bool(
                report.uncertainty_budget.complete_scientific_uncertainty_quantified
            ),
            locality_caveat=report.locality_caveat,
        )

    def _compute_joint(self, request: CoupledCRJointRequest) -> CoupledCRJointResponse:
        truth = {
            "electron_temperature_eV": float(request.electron_temperature_eV),
            "electron_density_m3": float(request.electron_density_m3),
        }
        try:
            specs = _parameter_bounds_specs(
                truth["electron_temperature_eV"], truth["electron_density_m3"],
            )
        except ValueError as error:
            raise SimulatorInvalidRequestError(str(error)) from error
        bindings = (
            JointParameterBinding(specs[0], ("member-a", "member-b")),
            JointParameterBinding(specs[1], ("member-a", "member-b")),
        )
        if request.joint_kind == "multiwindow":
            spec_a = build_synthetic_coupled_cr_spec(
                experiment_id="synthetic-joint-window-a", mode="transient",
                electron_temperature_eV=truth["electron_temperature_eV"],
                electron_density_m3=truth["electron_density_m3"],
                exposure_window_s=(0.0, 0.2),
            )
            spec_b = build_synthetic_coupled_cr_spec(
                experiment_id="synthetic-joint-window-b", mode="transient",
                electron_temperature_eV=truth["electron_temperature_eV"],
                electron_density_m3=truth["electron_density_m3"],
                exposure_window_s=(0.2, 0.8),
            )
            label_a, label_b = "pulse-window", "afterglow-window"
        else:
            spec_a = build_synthetic_coupled_cr_spec(
                experiment_id="synthetic-joint-band-a", mode="steady",
                electron_temperature_eV=truth["electron_temperature_eV"],
                electron_density_m3=truth["electron_density_m3"],
                instrument_model=build_synthetic_coupled_cr_band_instrument(
                    580.0e-9, 660.0e-9,
                ),
            )
            spec_b = build_synthetic_coupled_cr_spec(
                experiment_id="synthetic-joint-band-b", mode="steady",
                electron_temperature_eV=truth["electron_temperature_eV"],
                electron_density_m3=truth["electron_density_m3"],
                instrument_model=build_synthetic_coupled_cr_band_instrument(
                    460.0e-9, 530.0e-9,
                ),
            )
            label_a, label_b = "line1-band", "line2-band"
        observation_a = make_coupled_cr_observation(
            spec_a, truth, observation_id="member-a", noisy_seed=101,
            noise_model="synthetic_poisson_variance",
        )
        observation_b = make_coupled_cr_observation(
            spec_b, truth, observation_id="member-b", noisy_seed=102,
            noise_model="synthetic_poisson_variance",
        )
        collection = CoupledCRJointObservationCollection(
            collection_id=f"synthetic-joint-{request.joint_kind}",
            members=(
                JointObservationMember("member-a", spec_a, observation_a, label_a),
                JointObservationMember("member-b", spec_b, observation_b, label_b),
            ),
        )
        comparison = compare_joint_and_single_diagnosis(
            collection, bindings,
            problem_id=f"synthetic-joint-{request.joint_kind}",
            max_evaluations=request.max_evaluations,
            relative_solution_tolerance=1.0e-4,
        )

        def summary(report: Any) -> CoupledCRJointSingleSummary:
            ident = report.identifiability
            condition = _finite_or_none(ident.condition_number)
            intervals = report.confidence_intervals_1sigma_physical
            return CoupledCRJointSingleSummary(
                accepted=bool(report.accepted),
                verdict=report.reliability.verdict,
                rejection_reasons=list(report.reliability.rejection_reasons),
                estimated_physical=(
                    None if report.result.estimated_physical is None
                    else {
                        key: float(value)
                        for key, value in report.result.estimated_physical.items()
                    }
                ),
                confidence_intervals_1sigma_physical=(
                    None if intervals is None
                    else {
                        key: [float(bounds[0]), float(bounds[1])]
                        for key, bounds in intervals.items()
                    }
                ),
                data_effective_rank=int(ident.data_effective_rank),
                is_data_locally_full_rank=bool(ident.is_data_locally_full_rank),
                condition_number_finite=condition is not None,
                condition_number=condition,
            )

        return CoupledCRJointResponse(
            joint_kind=request.joint_kind,
            collection_sha256=collection.collection_sha256,
            joint=summary(comparison.joint_report),
            singles={
                member_id: summary(report)
                for member_id, report in comparison.single_reports.items()
            },
            rank_summary=comparison.rank_summary,
            recovery_summary=comparison.recovery_summary,
            temporal_overlap_caveat=collection.temporal_overlap_caveat,
        )

    def _write_atomic(self, path: Path, payload: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + "." + uuid4().hex + ".tmp")
        temporary.write_bytes(payload)
        replace_with_retry(temporary, path)

    def _result_digest_payload(self, kind: str, payload: dict[str, Any]) -> dict[str, Any]:
        normalized = dict(payload)
        normalized["run_id"] = None
        if kind == "scan":
            normalized["elapsed_s"] = 0.0
        return normalized

    def _persist(self, kind: str, request: StrictModel, response: StrictModel) -> str:
        run_id = uuid4().hex[:12]
        root = self.runs_root
        root.mkdir(parents=True, exist_ok=True)
        directory = _inside_runs_root(root / run_id, root)
        directory.mkdir(exist_ok=False)
        request_payload = request.model_dump(mode="json")
        result_payload = response.model_copy(update={"run_id": run_id}).model_dump(mode="json")
        result_without_run = self._result_digest_payload(kind, result_payload)
        manifest = {
            "schema_version": "1.1.0",
            "status": "synthetic_workbench_only",
            "capability_id": (
                getattr(request, "preset", "synthetic_two_level")
                if getattr(request, "preset", "synthetic_two_level") in (
                    ATM01_PRESET_ID, ATM01_P1_PRESET_ID,
                )
                else SYNTHETIC_COUPLED_CR_CAPABILITY_ID
            ),
            "preset": getattr(request, "preset", "synthetic_two_level"),
            "run_identity_schema": "coupled-cr-experiment-identity/1.1.0",
            "result_contract": "coupled-cr-workbench/1.1.0",
            "run_id": run_id,
            "kind": kind,
            "archived_at": _now(),
            "request_sha256": _digest(request_payload),
            "result_sha256": _digest(result_without_run),
            "synthetic_test_only": True,
            "evidence_level": "E3",
            "scientific_validation": "not_validated",
            "experimental_validation": False,
            "production_model_release": "not_released",
        }
        self._write_atomic(directory / "request.json", _canonical_bytes(request_payload))
        self._write_atomic(directory / "result.json", _canonical_bytes(result_payload))
        self._write_atomic(directory / "manifest.json", _canonical_bytes(manifest))
        return run_id

    def _save(
        self, kind: str, request: StrictModel, response: _ResponseT,
    ) -> _ResponseT:
        if not bool(getattr(request, "save_artifact", False)):
            return response
        try:
            run_id = self._persist(kind, request, response)
        except (OSError, ValueError) as error:
            raise SimulatorUnavailableError(
                f"coupled-CR artifact {kind} could not be archived"
            ) from error
        return response.model_copy(update={"run_id": run_id})

    def simulate(self, request: CoupledCRSimulateRequest) -> CoupledCRSimulateResponse:
        try:
            response = self._compute_simulate(request)
        except SimulatorInvalidRequestError:
            raise
        except ValueError as error:
            raise SimulatorInvalidRequestError(str(error)) from error
        return self._save("simulate", request, response)

    def scan(self, request: CoupledCRScanRequest) -> CoupledCRScanResponse:
        try:
            response = self._compute_scan(request)
        except SimulatorInvalidRequestError:
            raise
        except ValueError as error:
            raise SimulatorInvalidRequestError(str(error)) from error
        return self._save("scan", request, response)

    def sensitivity(
        self, request: CoupledCRSensitivityRequest,
    ) -> CoupledCRSensitivityResponse:
        try:
            response = self._compute_sensitivity(request)
        except SimulatorInvalidRequestError:
            raise
        except ValueError as error:
            raise SimulatorInvalidRequestError(str(error)) from error
        return self._save("sensitivity", request, response)

    def joint(self, request: CoupledCRJointRequest) -> CoupledCRJointResponse:
        try:
            response = self._compute_joint(request)
        except SimulatorInvalidRequestError:
            raise
        except ValueError as error:
            raise SimulatorInvalidRequestError(str(error)) from error
        return self._save("joint", request, response)

    def _run_dir(self, run_id: str) -> Path:
        if not RUN_ID_PATTERN.fullmatch(run_id):
            raise SimulatorInvalidRequestError("coupled-CR run ID must be 12 lowercase hex")
        root = self.runs_root
        directory = _inside_runs_root(root / run_id, root)
        if not directory.is_dir():
            raise SimulatorNotFoundError(f"coupled-CR run not found: {run_id}")
        return directory

    def _read_run(
        self, run_id: str,
    ) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
        directory = self._run_dir(run_id)
        files = {
            name: _archive_file(directory, self.runs_root, name)
            for name in ("manifest.json", "request.json", "result.json")
        }
        try:
            manifest = _strict_json_loads(files["manifest.json"].read_text(encoding="utf-8"))
            request = _strict_json_loads(files["request.json"].read_text(encoding="utf-8"))
            result = _strict_json_loads(files["result.json"].read_text(encoding="utf-8"))
        except (OSError, ValueError, UnicodeDecodeError) as error:
            raise SimulatorUnavailableError("coupled-CR archive is incomplete") from error
        if not isinstance(manifest, dict) or not isinstance(request, dict) or not isinstance(
            result, dict
        ):
            raise SimulatorUnavailableError("coupled-CR archive payload is invalid")
        try:
            if (
                manifest.get("schema_version") not in ("1.0.0", "1.1.0")
                or manifest.get("run_id") != run_id
                or manifest.get("request_sha256") != _digest(request)
                or manifest.get("status") != "synthetic_workbench_only"
                or manifest.get("synthetic_test_only") is not True
                or manifest.get("evidence_level") != "E3"
                or manifest.get("experimental_validation") is not False
            ):
                raise SimulatorUnavailableError(
                    "coupled-CR archive manifest or request hash mismatch"
                )
            result_without_run = self._result_digest_payload(
                str(manifest.get("kind", "")), result,
            )
            if manifest.get("result_sha256") != _digest(result_without_run):
                legacy = dict(result)
                legacy["run_id"] = None
                if manifest.get("kind") != "scan" or manifest.get(
                    "result_sha256"
                ) != _digest(legacy):
                    raise SimulatorUnavailableError(
                        "coupled-CR archive result hash mismatch"
                    )
        except ValueError as error:
            raise SimulatorUnavailableError(
                "coupled-CR archive contains non-canonical JSON values"
            ) from error
        return manifest, request, result

    def list_runs(self) -> CoupledCRRunListResponse:
        runs: list[CoupledCRRunSummary] = []
        if self.runs_root.is_dir():
            for directory in self.runs_root.iterdir():
                if not directory.is_dir() or not RUN_ID_PATTERN.fullmatch(directory.name):
                    continue
                try:
                    safe_directory = _inside_runs_root(directory, self.runs_root)
                    manifest_path = _archive_file(
                        safe_directory, self.runs_root, "manifest.json",
                    )
                    manifest = _strict_json_loads(
                        manifest_path.read_text(encoding="utf-8")
                    )
                    if not isinstance(manifest, dict):
                        continue
                    if manifest.get("status") != "synthetic_workbench_only":
                        continue
                    runs.append(CoupledCRRunSummary(
                        run_id=str(manifest["run_id"]),
                        kind=manifest["kind"],
                        archived_at=str(manifest["archived_at"]),
                        request_sha256=str(manifest["request_sha256"]),
                        result_sha256=str(manifest["result_sha256"]),
                    ))
                except (
                    OSError, json.JSONDecodeError, KeyError, ValueError,
                    SimulatorInvalidRequestError, SimulatorUnavailableError,
                ):
                    continue
        runs.sort(key=lambda item: item.archived_at, reverse=True)
        try:
            relative = self.runs_root.relative_to(PROJECT_ROOT.resolve()).as_posix()
        except ValueError:
            relative = self.runs_root.name
        return CoupledCRRunListResponse(runs=runs, root_relative_path=relative)

    def get_run(self, run_id: str) -> CoupledCRRunDetailResponse:
        manifest, request, result = self._read_run(run_id)
        return CoupledCRRunDetailResponse(
            manifest=manifest, request=request, result=result,
        )

    def replay_run(self, run_id: str) -> CoupledCRReplayResponse:
        manifest, request_payload, saved_result = self._read_run(run_id)
        kind = manifest.get("kind")
        if kind not in _REQUEST_MODELS:
            raise SimulatorUnavailableError("coupled-CR archive kind is unsupported")
        model_cls = _REQUEST_MODELS[kind]
        try:
            model_cls.model_validate(request_payload)
        except ValueError as error:
            raise SimulatorUnavailableError("coupled-CR archive request is invalid") from error
        try:
            replay_payload = {**request_payload, "save_artifact": False}
            fresh: Any
            if kind == "simulate":
                fresh = self._compute_simulate(
                    CoupledCRSimulateRequest.model_validate(replay_payload)
                )
            elif kind == "scan":
                fresh = self._compute_scan(
                    CoupledCRScanRequest.model_validate(replay_payload)
                )
            elif kind == "sensitivity":
                fresh = self._compute_sensitivity(
                    CoupledCRSensitivityRequest.model_validate(replay_payload)
                )
            else:
                fresh = self._compute_joint(
                    CoupledCRJointRequest.model_validate(replay_payload)
                )
        except (ValueError, SimulatorInvalidRequestError) as error:
            raise SimulatorUnavailableError(
                f"coupled-CR archive replay failed: {error}"
            ) from error
        replayed_sha = _digest(
            self._result_digest_payload(str(kind), fresh.model_dump(mode="json"))
        )
        archived_sha = _digest(self._result_digest_payload(str(kind), saved_result))
        kind_value = cast(
            Literal["simulate", "scan", "sensitivity", "joint"], kind,
        )
        return CoupledCRReplayResponse(
            run_id=run_id,
            kind=kind_value,
            archived_result_sha256=archived_sha,
            replayed_result_sha256=replayed_sha,
            replay_matched=archived_sha == replayed_sha,
        )


coupled_cr_service = CoupledCRWorkbenchService()
