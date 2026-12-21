"""Parameterized synthetic coupled-CR virtual experiment and observation contract.

Reuses the canonical steady/time-resolved forward services and the existing
``DiagnosticObservation`` / ``InferenceProblem`` contracts. Parameter values are
explicit physical values or documented instrument/initial-population transforms;
no level mapping, real-data calibration or production release is implied.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from hashlib import sha256
from math import isfinite
from pathlib import Path
from typing import Any, Literal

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
    _array_sha256,
    _canonical_sha256,
    _instrument_model_payload,
    _validate_period,
    run_coupled_cr_forward,
)
from arspectwin.simulate.coupled_cr_timeline import (
    CoupledCRExposureWindow,
    run_coupled_cr_timeline,
)
from arspectwin.simulate.layer_contracts import FivePartRunIdentity
from arspectwin.spectra.photon_energy import (
    LEGACY_PHOTON_ENERGY_CONVENTION,
    PhotonEnergyConvention,
)
from arspectwin.spectra.tau import OpticalDepth, validate_optical_depth_binding

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]

_ModelMode = Literal["steady", "transient"]
_ParameterMode = Literal["steady", "transient"]

# name -> (unit, supported modes, affects instrument)
COUPLED_CR_PARAMETER_CONTRACT: dict[str, tuple[str, frozenset[str], bool]] = {
    "electron_temperature_eV": ("eV", frozenset({"steady", "transient"}), False),
    "electron_density_m3": ("m-3", frozenset({"steady", "transient"}), False),
    "initial_population_scale": ("1", frozenset({"transient"}), False),
    "pulse_duration_s": ("s", frozenset({"transient"}), False),
    "instrument_exposure_s": ("s", frozenset({"steady"}), True),
    "instrument_conversion_counts_m2_sr_per_joule": (
        "m-2 sr-1 J-1", frozenset({"steady", "transient"}), True,
    ),
    "instrument_ilsf_fwhm_m": ("m", frozenset({"steady", "transient"}), True),
}
# Compatibility alias for existing internal callers; new code uses the public name.
_PARAMETER_CONTRACT = COUPLED_CR_PARAMETER_CONTRACT
_INSTRUMENT_PARAMETER_NAMES = frozenset(
    name for name, (_, _, affects) in COUPLED_CR_PARAMETER_CONTRACT.items() if affects
)
_IDENTITY_SCHEMA = "coupled-cr-experiment-identity/1.1.0"

_Code_Modules = (
    "simulate/coupled_cr_experiment.py",
    "simulate/coupled_cr_forward.py",
    "simulate/coupled_cr_timeline.py",
    "simulate/coupled_cr_joint.py",
    "simulate/coupled_cr_inversion.py",
    "simulate/coupled_cr_sensitivity.py",
    "simulate/coupled_cr_synthetic.py",
    "simulate/coupled_cr_validation.py",
)
_SIMULATE_DIR = Path(__file__).resolve().parent


def _coupled_cr_code_sha256() -> str:
    hashes = {
        rel: "sha256:" + sha256((_SIMULATE_DIR.parent / rel).read_bytes()).hexdigest()
        for rel in _Code_Modules
    }
    return _canonical_sha256(hashes)


def _serialize_scalar_or_array(value: Any) -> Any:
    array = np.asarray(value, dtype=np.float64)
    if not np.all(np.isfinite(array)):
        raise ValueError("line broadening parameters must be finite")
    return float(array) if array.ndim == 0 else [float(item) for item in array]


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


@dataclass(frozen=True)
class CoupledCRExperimentIdentity:
    payload: dict[str, Any]
    identity_sha256: str
    baseline_instrument_sha256: str
    effective_instrument_sha256: str
    kinetics_payload_sha256: str
    rate_table_sha256: str
    admitted_manifest_sha256: str | None
    optical_depth_source_kind: str
    transfer_mode: Literal["optically_thin", "uniform_slab"]
    five_part_identity: FivePartRunIdentity


def _dataset_of(spec: CoupledCRExperimentSpec) -> AtomicKineticDataset:
    return spec.dataset.dataset if isinstance(spec.dataset, AdmittedKinetics) else spec.dataset


def _validate_experiment_spec(spec: CoupledCRExperimentSpec) -> None:
    if not isinstance(spec.experiment_id, str) or not spec.experiment_id.strip():
        raise ValueError("experiment_id is required")
    if spec.mode not in ("steady", "transient"):
        raise ValueError("experiment mode must be steady or transient")
    if spec.boundary not in ("closed", "open"):
        raise ValueError("experiment boundary must be closed or open")
    if spec.instrument_model is None:
        raise ValueError("experiment spec requires an instrument_model")
    if not spec.periods:
        raise ValueError("experiment spec requires at least one period")
    if not spec.process_ids or len(set(spec.process_ids)) != len(spec.process_ids):
        raise ValueError("process_ids must be non-empty and unique")
    if not spec.radiative_ids or len(set(spec.radiative_ids)) != len(spec.radiative_ids):
        raise ValueError("radiative_ids must be non-empty and unique")
    dataset = _dataset_of(spec)
    if isinstance(spec.dataset, AdmittedKinetics):
        if dataset.origin != "external":
            raise ValueError("AdmittedKinetics must carry an external admitted dataset")
        if not set(spec.process_ids) <= spec.dataset.process_ids:
            raise ValueError("selected process IDs exceed the admitted channel set")
        if not set(spec.radiative_ids) <= spec.dataset.radiative_ids:
            raise ValueError("selected radiative IDs exceed the admitted channel set")
    elif dataset.origin != "synthetic":
        raise ValueError(
            "external kinetic datasets require the AdmittedKinetics admission boundary"
        )
    medium = WavelengthMedium(spec.wavelength_medium)
    convention = PhotonEnergyConvention(spec.photon_energy_convention)
    wavelength = np.asarray(spec.wavelength_m, dtype=np.float64)
    if (
        wavelength.ndim != 1 or wavelength.size < 3
        or not np.all(np.isfinite(wavelength))
        or np.any(wavelength <= 0.0)
        or np.any(np.diff(wavelength) <= 0.0)
    ):
        raise ValueError(
            "wavelength_m must be a finite, positive, strictly increasing 1-D grid "
            "with at least three samples"
        )
    instrument = spec.instrument_model
    if instrument.wavelength_medium is not medium:
        raise ValueError("instrument and experiment wavelength media differ")
    edges = np.asarray(instrument.pixel_edges_m, dtype=np.float64)
    if (
        edges.ndim != 1 or edges.size < 2
        or not np.all(np.isfinite(edges))
        or np.any(edges <= 0.0)
        or np.any(np.diff(edges) <= 0.0)
    ):
        raise ValueError("instrument pixel_edges_m must be finite, positive and increasing")
    if not isfinite(float(spec.line_of_sight_m)) or float(spec.line_of_sight_m) <= 0.0:
        raise ValueError("line_of_sight_m must be positive and finite")
    _serialize_scalar_or_array(spec.gaussian_sigma_m)
    _serialize_scalar_or_array(spec.lorentz_hwhm_m)
    if spec.optical_depth is not None:
        tau = spec.optical_depth
        if not isinstance(tau, OpticalDepth):
            raise TypeError("optical_depth must be an OpticalDepth with an explicit source")
        validate_optical_depth_binding(tau)
        if tau.wavelength_medium is not medium:
            raise ValueError("optical depth and experiment wavelength media differ")
        if tau.wavelength_m.shape != wavelength.shape or not np.array_equal(
            tau.wavelength_m, wavelength
        ):
            raise ValueError("optical depth and experiment must use the same wavelength grid")
    for period in spec.periods:
        _validate_period(period, mode=spec.mode, boundary=spec.boundary)
    if spec.mode == "steady":
        if len(spec.periods) != 1:
            raise ValueError("steady experiment requires exactly one period")
        if spec.exposures or spec.sample_times_s:
            raise ValueError("steady experiment does not accept exposure windows/sample times")
    else:
        if not spec.initial_population_m3:
            raise ValueError("transient experiment requires initial_population_m3")
        if spec.totals_m3:
            raise ValueError("transient experiment does not accept closed inventory totals")
        if len(spec.exposures) != 1:
            raise ValueError(
                "transient experiment observation requires exactly one exposure window"
            )
        window = spec.exposures[0]
        total_s = float(sum(period.duration_s for period in spec.periods))
        if (
            isinstance(window.start_s, bool) or isinstance(window.end_s, bool)
            or not isfinite(float(window.start_s)) or not isfinite(float(window.end_s))
            or float(window.start_s) < 0.0 or float(window.end_s) <= float(window.start_s)
            or float(window.end_s) > total_s + 1e-12
        ):
            raise ValueError("exposure window must lie within the experiment duration")
    # Coerce enums for downstream identity serialization.
    object.__setattr__(spec, "wavelength_medium", medium)
    object.__setattr__(spec, "photon_energy_convention", convention)
    if not isfinite(float(spec.instrument_model.exposure_s)) or (
        float(spec.instrument_model.exposure_s) <= 0.0
    ):
        raise ValueError("instrument exposure_s must be positive and finite")


def _validate_parameter_specs(
    spec: CoupledCRExperimentSpec, parameter_specs: tuple[ParameterSpec, ...],
) -> None:
    if not parameter_specs:
        raise ValueError("at least one parameter specification is required")
    seen: set[str] = set()
    for item in parameter_specs:
        if item.name not in _PARAMETER_CONTRACT:
            raise ValueError(f"unsupported coupled-CR experiment parameter: {item.name}")
        if item.name in seen:
            raise ValueError(f"duplicate coupled-CR parameter: {item.name}")
        seen.add(item.name)
        unit, modes, _ = _PARAMETER_CONTRACT[item.name]
        if item.unit != unit:
            raise ValueError(
                f"{item.name} unit must be {unit!r}, got {item.unit!r}"
            )
        if spec.mode not in modes:
            raise ValueError(
                f"{item.name} is not supported for {spec.mode} coupled-CR experiments"
            )
        _validate_params({item.name: item.value})


def _effective_instrument(
    spec: CoupledCRExperimentSpec, instrument: GeneralSpectrometerModel,
) -> GeneralSpectrometerModel:
    if spec.mode == "transient":
        window = spec.exposures[0]
        return replace(instrument, exposure_s=float(window.end_s) - float(window.start_s))
    return instrument


def _period_identity(period: CoupledCRPeriod) -> dict[str, Any]:
    return {
        "electron_temperature_eV": float(period.electron_temperature_eV),
        "electron_density_m3": float(period.electron_density_m3),
        "duration_s": float(period.duration_s),
        "source_m3_s": sorted([str(k), float(v)] for k, v in period.source_m3_s),
        "loss_s": sorted([str(k), float(v)] for k, v in period.loss_s),
    }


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
    _validate_experiment_spec(spec)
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


def coupled_cr_experiment_identity(
    spec: CoupledCRExperimentSpec,
    params: Mapping[str, float] | None = None,
) -> CoupledCRExperimentIdentity:
    """Return a complete, content-addressed scientific run identity."""

    _validate_experiment_spec(spec)
    values = {} if params is None else dict(params)
    _validate_params(values)
    periods, initial, instrument = apply_coupled_cr_parameters(spec, values)
    effective_instrument = _effective_instrument(spec, instrument)
    dataset = _dataset_of(spec)
    baseline_payload = _instrument_model_payload(spec.instrument_model)  # type: ignore[arg-type]
    baseline_sha = _canonical_sha256(baseline_payload)
    effective_payload = _instrument_model_payload(effective_instrument)
    effective_sha = _canonical_sha256(effective_payload)
    kinetics_payload = dataset.model_dump(mode="json")
    kinetics_sha = _canonical_sha256(kinetics_payload)
    rate_table_sha = _canonical_sha256(
        [process.model_dump(mode="json") for process in dataset.processes]
    )
    admitted_sha = (
        spec.dataset.manifest_sha256 if isinstance(spec.dataset, AdmittedKinetics) else None
    )
    process_map = {process.process_id: process for process in dataset.processes}
    transition_map = {
        transition.transition_id: transition for transition in dataset.snapshot.transitions
    }
    selected_processes = [
        process_map[process_id].model_dump(mode="json") for process_id in spec.process_ids
    ]
    selected_transitions = [
        transition_map[transition_id].model_dump(mode="json")
        for transition_id in spec.radiative_ids
    ]
    wavelength = np.asarray(spec.wavelength_m, dtype=np.float64)
    tau = spec.optical_depth
    if tau is None:
        tau_identity: dict[str, Any] = {
            "mode": "implicit_synthetic_zero",
            "source_kind": "synthetic_test_only",
            "source_id": "implicit-zero",
            "synthetic_test_only": True,
            "numerical_sha256": None,
            "wavelength_medium": spec.wavelength_medium.value,
            "optical_depth_sha256": None,
        }
        transfer_mode: Literal["optically_thin", "uniform_slab"] = "optically_thin"
    else:
        tau_identity = {
            "mode": "explicit",
            "source_kind": tau.source.kind.value,
            "source_id": tau.source.source_id,
            "source_sha256": tau.source.sha256,
            "synthetic_test_only": tau.source.synthetic_test_only,
            "numerical_sha256": tau.source.numerical_sha256,
            "wavelength_medium": tau.wavelength_medium.value,
            "optical_depth_sha256": _array_sha256(tau.optical_depth),
        }
        transfer_mode = (
            "uniform_slab" if bool(np.any(tau.optical_depth > 0.0)) else "optically_thin"
        )
    payload: dict[str, Any] = {
        "identity_schema": _IDENTITY_SCHEMA,
        "experiment_id": spec.experiment_id,
        "mode": spec.mode,
        "boundary": spec.boundary,
        "process_ids": list(spec.process_ids),
        "radiative_ids": list(spec.radiative_ids),
        "selected_processes_sha256": _canonical_sha256(selected_processes),
        "selected_transitions_sha256": _canonical_sha256(selected_transitions),
        "state_ids": [level.level_id for level in dataset.snapshot.levels],
        "kinetics": {
            "origin": dataset.origin,
            "dataset_sha256": kinetics_sha,
            "rate_table_sha256": rate_table_sha,
            "snapshot_id": dataset.snapshot.snapshot_id,
            "admitted_manifest_sha256": admitted_sha,
        },
        "periods": [_period_identity(period) for period in periods],
        "initial_population_m3": [float(value) for value in initial],
        "totals_m3": sorted(
            [[str(element), float(value)] for element, value in spec.totals_m3]
        ),
        "wavelength": {
            "count": int(wavelength.size),
            "sha256": _array_sha256(wavelength),
            "start_m": float(wavelength[0]),
            "end_m": float(wavelength[-1]),
            "medium": spec.wavelength_medium.value,
        },
        "photon_energy_convention": spec.photon_energy_convention.value,
        "line_of_sight_m": float(spec.line_of_sight_m),
        "gaussian_sigma_m": _serialize_scalar_or_array(spec.gaussian_sigma_m),
        "lorentz_hwhm_m": _serialize_scalar_or_array(spec.lorentz_hwhm_m),
        "exposures": [
            [float(window.start_s), float(window.end_s)] for window in spec.exposures
        ],
        "sample_times_s": [float(value) for value in spec.sample_times_s],
        "optical_depth": tau_identity,
        "transfer_mode": transfer_mode,
        "parameters": {str(key): float(value) for key, value in sorted(values.items())},
        "baseline_instrument": baseline_payload,
        "baseline_instrument_sha256": baseline_sha,
        "effective_instrument": effective_payload,
        "effective_instrument_sha256": effective_sha,
    }
    five_part_identity = FivePartRunIdentity(
        state_space_sha256=_canonical_sha256({
            "state_ids": payload["state_ids"],
            "process_ids": payload["process_ids"],
            "radiative_ids": payload["radiative_ids"],
            "wavelength": payload["wavelength"],
            "boundary": payload["boundary"],
        }),
        kinetics_state_sha256=_canonical_sha256({
            "kinetics": payload["kinetics"],
            "periods": payload["periods"],
            "initial_population_m3": payload["initial_population_m3"],
            "totals_m3": payload["totals_m3"],
            "selected_processes_sha256": payload["selected_processes_sha256"],
        }),
        radiation_model_sha256=_canonical_sha256({
            "selected_transitions_sha256": payload["selected_transitions_sha256"],
            "photon_energy_convention": payload["photon_energy_convention"],
            "line_of_sight_m": payload["line_of_sight_m"],
            "gaussian_sigma_m": payload["gaussian_sigma_m"],
            "lorentz_hwhm_m": payload["lorentz_hwhm_m"],
            "optical_depth": payload["optical_depth"],
            "transfer_mode": payload["transfer_mode"],
        }),
        numerical_representation_sha256=_canonical_sha256({
            "exposures": payload["exposures"],
            "sample_times_s": payload["sample_times_s"],
            "parameters": payload["parameters"],
            "baseline_instrument_sha256": baseline_sha,
        }),
        instrument_observation_sha256=effective_sha,
        code_sha256=_coupled_cr_code_sha256(),
    )
    payload["five_part_identity"] = five_part_identity.model_dump(mode="json")
    payload["identity_sha256"] = _canonical_sha256(payload)
    return CoupledCRExperimentIdentity(
        payload=payload,
        identity_sha256=str(payload["identity_sha256"]),
        baseline_instrument_sha256=baseline_sha,
        effective_instrument_sha256=effective_sha,
        kinetics_payload_sha256=kinetics_sha,
        rate_table_sha256=rate_table_sha,
        admitted_manifest_sha256=admitted_sha,
        optical_depth_source_kind=str(tau_identity["source_kind"]),
        transfer_mode=transfer_mode,
        five_part_identity=five_part_identity,
    )


def validate_coupled_cr_observation_binding(
    spec: CoupledCRExperimentSpec,
    observation: DiagnosticObservation,
    parameter_specs: tuple[ParameterSpec, ...] | None = None,
) -> None:
    """Require observation coordinates, provenance and instrument identity to match spec."""

    _validate_experiment_spec(spec)
    if parameter_specs is not None:
        _validate_parameter_specs(spec, parameter_specs)
    if observation.observation_kind != "array_pixels":
        raise ValueError("coupled-CR observation binding requires array_pixels kind")
    if observation.data_semantics != "raw_counts":
        raise ValueError("coupled-CR observation binding requires raw_counts semantics")
    if observation.data_origin != "synthetic_simulation":
        raise ValueError(
            "coupled-CR observation binding requires synthetic_simulation origin"
        )
    if observation.evidence_level != "E3":
        raise ValueError("coupled-CR synthetic observation binding requires E3 evidence")
    if observation.wavelength_medium is not spec.wavelength_medium:
        raise ValueError("observation and experiment wavelength media differ")
    instrument = spec.instrument_model
    if instrument is None:
        raise ValueError("experiment spec requires an instrument_model")
    centers = np.asarray(instrument.pixel_centers_m, dtype=np.float64)
    edges = np.asarray(instrument.pixel_edges_m, dtype=np.float64)
    if observation.coordinate_m.shape != centers.shape or not np.allclose(
        observation.coordinate_m, centers, rtol=1e-12, atol=0.0
    ):
        raise ValueError("observation coordinate does not match instrument pixel centers")
    if observation.coordinate_edges_m is None:
        raise ValueError("coupled-CR observation requires coordinate_edges_m")
    if observation.coordinate_edges_m.shape != edges.shape or not np.allclose(
        observation.coordinate_edges_m, edges, rtol=1e-12, atol=0.0
    ):
        raise ValueError("observation edges do not match instrument pixel edges")
    provenance = observation.source_provenance
    expected = {
        "mode": spec.mode,
        "wavelength_medium": spec.wavelength_medium.value,
        "photon_energy_convention": spec.photon_energy_convention.value,
        "experiment_id": spec.experiment_id,
    }
    for key, value in expected.items():
        if provenance.get(key) != value:
            raise ValueError(f"observation provenance {key} does not match experiment spec")
    if provenance.get("instrument_model_sha256") != observation.instrument_config_sha256:
        raise ValueError("observation provenance instrument hash disagrees with observation")
    baseline_sha = _canonical_sha256(_instrument_model_payload(instrument))
    if provenance.get("baseline_instrument_model_sha256") != baseline_sha:
        raise ValueError("observation baseline instrument identity does not match spec")
    if provenance.get("effective_instrument_model_sha256") != (
        observation.instrument_config_sha256
    ):
        raise ValueError("observation effective instrument identity disagrees with provenance")
    identity = coupled_cr_experiment_identity(spec)
    identity_provenance = {
        "kinetics_payload_sha256": identity.kinetics_payload_sha256,
        "kinetics_rate_table_sha256": identity.rate_table_sha256,
        "kinetics_admission_sha256": identity.admitted_manifest_sha256 or "",
        "optical_depth_source_kind": identity.optical_depth_source_kind,
        "transfer_mode": identity.transfer_mode,
        "optical_depth_identity_sha256": _canonical_sha256(
            identity.payload["optical_depth"]
        ),
        "optical_depth_numerical_sha256": str(
            identity.payload["optical_depth"].get("numerical_sha256") or ""
        ),
    }
    for key, value in identity_provenance.items():
        if provenance.get(key) != value:
            raise ValueError(f"observation provenance {key} does not match experiment spec")
    if spec.mode == "transient":
        window = spec.exposures[0]
        try:
            start = float(provenance.get("exposure_start_s", "nan"))
            end = float(provenance.get("exposure_end_s", "nan"))
        except ValueError as error:
            raise ValueError("observation exposure provenance is invalid") from error
        if not (
            isfinite(start) and isfinite(end)
            and abs(start - float(window.start_s)) <= 1e-12
            and abs(end - float(window.end_s)) <= 1e-12
        ):
            raise ValueError("observation exposure window provenance does not match spec")
    if parameter_specs is None:
        return
    free_names = {item.name for item in parameter_specs if item.role == "free"}
    if not (free_names & _INSTRUMENT_PARAMETER_NAMES):
        fixed_instrument = {
            item.name: float(item.value)
            for item in parameter_specs
            if item.role == "fixed" and item.name in _INSTRUMENT_PARAMETER_NAMES
        }
        _, _, base_instrument = apply_coupled_cr_parameters(spec, fixed_instrument)
        effective = _effective_instrument(spec, base_instrument)
        expected_hash = _canonical_sha256(_instrument_model_payload(effective))
        if observation.instrument_config_sha256 != expected_hash:
            raise ValueError(
                "observation instrument config does not match fixed experiment parameters"
            )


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
    effective_instrument = _effective_instrument(spec, instrument)
    return CoupledCRExperimentPrediction(
        expected_counts=np.asarray(observation.expected_linear_counts, dtype=np.float64),
        sampled_counts=np.asarray(observation.counts, dtype=np.float64),
        pixel_centers_m=np.asarray(observation.pixel_centers_m, dtype=np.float64),
        pixel_edges_m=np.asarray(instrument.pixel_edges_m, dtype=np.float64),
        valid_mask=np.asarray(valid, dtype=np.bool_),
        saturated_mask=np.asarray(observation.saturated_mask, dtype=np.bool_),
        bad_pixel_mask=np.asarray(observation.bad_pixel_mask, dtype=np.bool_),
        cosmic_ray_mask=np.asarray(observation.cosmic_ray_mask, dtype=np.bool_),
        instrument_model_sha256=_canonical_sha256(
            _instrument_model_payload(effective_instrument)
        ),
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
    dataset = _dataset_of(spec)
    if dataset.origin != "synthetic":
        raise ValueError(
            "synthetic coupled-CR observations require synthetic kinetics; "
            "external AdmittedKinetics must not be labeled synthetic_simulation"
        )
    prediction = evaluate_coupled_cr_experiment(spec, params, seed=noisy_seed)
    identity = coupled_cr_experiment_identity(spec, params)
    if identity.effective_instrument_sha256 != prediction.instrument_model_sha256:
        raise ValueError("experiment identity and prediction instrument hashes disagree")
    values = (
        prediction.sampled_counts if noisy_seed is not None else prediction.expected_counts
    )
    if noise_model == "noise_free_uniform":
        variance = np.full_like(prediction.expected_counts, variance_floor_counts2)
    else:
        variance = np.maximum(prediction.expected_counts, 0.0) + variance_floor_counts2
    if np.any(variance <= 0.0) or not np.all(np.isfinite(variance)):
        raise ValueError("synthetic observation variance must be positive and finite")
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
        "kinetics_payload_sha256": identity.kinetics_payload_sha256,
        "kinetics_rate_table_sha256": identity.rate_table_sha256,
        "kinetics_admission_sha256": identity.admitted_manifest_sha256 or "",
        "run_identity_sha256": identity.identity_sha256,
        "optical_depth_source_kind": identity.optical_depth_source_kind,
        "optical_depth_identity_sha256": _canonical_sha256(
            identity.payload["optical_depth"]
        ),
        "optical_depth_numerical_sha256": str(
            identity.payload["optical_depth"].get("numerical_sha256") or ""
        ),
        "transfer_mode": identity.transfer_mode,
        "baseline_instrument_model_sha256": identity.baseline_instrument_sha256,
        "effective_instrument_model_sha256": identity.effective_instrument_sha256,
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

    _validate_experiment_spec(spec)
    _validate_parameter_specs(spec, parameter_specs)
    dataset = _dataset_of(spec)
    if spec.instrument_model is None:
        raise ValueError("experiment spec requires an instrument_model")
    fixed_values = {
        item.name: float(item.value) for item in parameter_specs if item.role == "fixed"
    }
    identity = coupled_cr_experiment_identity(spec, fixed_values)
    source_hashes = {
        "atomic_snapshot": _canonical_sha256(dataset.snapshot.model_dump(mode="json")),
        "kinetics_dataset": identity.kinetics_payload_sha256,
        "kinetics_rate_table": identity.rate_table_sha256,
        "experiment_spec": identity.identity_sha256,
        "experiment_identity": identity.identity_sha256,
        "optical_depth": _canonical_sha256(identity.payload["optical_depth"]),
        "instrument_model": identity.baseline_instrument_sha256,
        "instrument_model_effective": identity.effective_instrument_sha256,
        "parameter_specs": _canonical_sha256(
            [item.model_dump(mode="json") for item in parameter_specs]
        ),
    }
    if identity.admitted_manifest_sha256 is not None:
        source_hashes["kinetics_admission"] = identity.admitted_manifest_sha256
    return InferenceProblem(
        problem_id=problem_id,
        forward_model=ForwardModelIdentity(
            model_id=f"coupled_cr_{spec.mode}_{spec.experiment_id}",
            model_family="custom",
            population_model="coupled_cr_state_resolved",
            transfer_mode=identity.transfer_mode,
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

    validate_coupled_cr_observation_binding(spec, observation, parameter_specs)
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
