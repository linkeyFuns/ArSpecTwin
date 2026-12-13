"""Unified inference problem, observation, and result contracts for V0.6 diagnostics.

Reuses existing WLS, Gaussian-prior MAP, bounded multi-start, and scene observation
contracts rather than creating a duplicate optimization stack. Explicitly separates:

1. Forward model identity and physical provenance (``ForwardModelIdentity``);
2. Native array-pixel or SR430 scan-bin observation (``DiagnosticObservation``);
3. Inference problem definition with transforms, bounds, likelihood, and priors
   (``InferenceProblem`` / ``BoundInferenceProblem``);
4. Solver output with retained multi-start attempts and replay digest (``InferenceResult``);
5. Scientific validation boundary (``ScientificValidationClaim``).
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray
from pydantic import Field, model_validator
from scipy.optimize import minimize

from arspectwin.infer.bounded_fit import (
    BoundedFitAttempt,
    BoundedFitSpec,
    BoundedParameter,
    fit_bounded_wls_multistart,
)
from arspectwin.infer.m1_counts import detector_count_fit_mask
from arspectwin.infer.map import GaussianPrior
from arspectwin.infer.multistart import OptimizationAttemptStatus, fit_map_multistart
from arspectwin.schemas import StrictModel, WavelengthMedium
from arspectwin.simulate.scene import ObservedSceneResult
from arspectwin.simulate.scene_observation import (
    ArraySceneObservation,
    SR430SceneObservation,
)

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]

ParameterTransform = Literal["identity", "log", "log10"]
LikelihoodKind = Literal["gaussian_wls", "gaussian_map", "poisson_mle", "poisson_map"]
OptimizerKind = Literal["trf_wls_multistart", "trf_map_multistart", "lbfgsb_multistart"]
ObservationKind = Literal["array_pixels", "sr430_scan_bins"]
DataSemantics = Literal[
    "raw_counts",
    "dark_subtracted_counts",
    "normalized_intensity",
    "calibrated_radiance",
]
DataOrigin = Literal[
    "synthetic_simulation",
    "experimental_unapproved",
    "experimental_approved",
]
EvidenceLevel = Literal["E0", "E1", "E2", "E3", "E4", "E5", "E6"]


def _readonly_float(values: ArrayLike, *, name: str, ndim: int = 1) -> FloatArray:
    arr = np.asarray(values, dtype=np.float64).copy()
    if arr.ndim != ndim or arr.size == 0:
        raise ValueError(f"{name} must be a non-empty {ndim}-D float array")
    arr.setflags(write=False)
    return arr


def _readonly_bool(values: ArrayLike, *, name: str) -> BoolArray:
    arr = np.asarray(values, dtype=np.bool_).copy()
    if arr.ndim != 1 or arr.size == 0:
        raise ValueError(f"{name} must be a non-empty 1-D boolean array")
    arr.setflags(write=False)
    return arr


def transform_to_optimizer(value: float, transform: ParameterTransform) -> float:
    """Map a physical parameter value to optimizer coordinates."""
    if not math.isfinite(value):
        raise ValueError("parameter value must be finite")
    if transform == "identity":
        return float(value)
    if value <= 0.0:
        raise ValueError(f"{transform} transform requires strictly positive physical value")
    if transform == "log":
        return float(math.log(value))
    return float(math.log10(value))


def transform_from_optimizer(value: float, transform: ParameterTransform) -> float:
    """Map an optimizer coordinate back to physical units."""
    if not math.isfinite(value):
        raise ValueError("transformed parameter value must be finite")
    if transform == "identity":
        return float(value)
    if transform == "log":
        return float(math.exp(value))
    return float(10.0**value)


def transform_physical_derivative(transformed_value: float, transform: ParameterTransform) -> float:
    """Return d(physical) / d(transformed) at the supplied transformed coordinate."""
    if transform == "identity":
        return 1.0
    if transform == "log":
        return float(math.exp(transformed_value))
    return float((10.0**transformed_value) * math.log(10.0))


class ForwardModelIdentity(StrictModel):
    """Explicit identity and scientific boundary of the forward model being inverted."""

    model_id: str = Field(min_length=1)
    model_family: Literal[
        "boltzmann_thin",
        "vacuum_boltzmann",
        "m2_maxwellian_cr",
        "m2_eedf_cr",
        "custom",
    ]
    population_model: str = Field(min_length=1)
    transfer_mode: Literal["optically_thin", "uniform_slab"]
    source_hashes: dict[str, str] = Field(min_length=1)
    review_status: Literal["simulation_assumption_only", "unreviewed", "approved"] = (
        "simulation_assumption_only"
    )


class ParameterSpec(StrictModel):
    """One physical parameter participating in an inference problem (free or fixed)."""

    name: str = Field(min_length=1)
    unit: str = Field(min_length=1)
    role: Literal["free", "fixed"]
    value: float = Field(allow_inf_nan=False)
    lower: float | None = Field(default=None, allow_inf_nan=False)
    upper: float | None = Field(default=None, allow_inf_nan=False)
    transform: ParameterTransform = "identity"
    scale: float = Field(default=1.0, allow_inf_nan=False, gt=0.0)
    prior_mean_transformed: float | None = Field(default=None, allow_inf_nan=False)
    prior_std_transformed: float | None = Field(default=None, allow_inf_nan=False, gt=0.0)

    @model_validator(mode="after")
    def _validate_parameter(self) -> ParameterSpec:
        if self.transform in ("log", "log10") and self.value <= 0.0:
            raise ValueError(f"{self.name}: {self.transform} transform requires positive value")
        if self.role == "free":
            if self.lower is None or self.upper is None:
                raise ValueError(f"{self.name}: free parameter requires finite lower and upper")
            if self.lower >= self.upper:
                raise ValueError(f"{self.name}: lower bound must be strictly below upper bound")
            if self.transform in ("log", "log10") and self.lower <= 0.0:
                raise ValueError(
                    f"{self.name}: {self.transform} transform requires strictly positive bounds"
                )
            if not self.lower <= self.value <= self.upper:
                raise ValueError(f"{self.name}: initial value must lie inside [lower, upper]")
        if (self.prior_mean_transformed is None) != (self.prior_std_transformed is None):
            raise ValueError(f"{self.name}: prior_mean_transformed and prior_std_transformed pair")
        if self.role == "fixed" and self.prior_mean_transformed is not None:
            raise ValueError(f"{self.name}: fixed parameters cannot carry a prior")
        return self

    def optimizer_bounds(self) -> tuple[float, float]:
        if self.role != "free" or self.lower is None or self.upper is None:
            raise ValueError(f"{self.name} is not a free bounded parameter")
        return (
            transform_to_optimizer(self.lower, self.transform),
            transform_to_optimizer(self.upper, self.transform),
        )

    def optimizer_initial(self) -> float:
        return transform_to_optimizer(self.value, self.transform)


class ScientificValidationClaim(StrictModel):
    """Explicit separation between synthetic recovery and experimental validation."""

    claim_scope: Literal[
        "synthetic_recovery_only",
        "experimental_unapproved_diagnostic",
        "experimental_validated",
    ]
    experimental_validation: bool
    evidence_level: EvidenceLevel
    caveats: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _validate_claim(self) -> ScientificValidationClaim:
        if self.claim_scope != "experimental_validated" and self.experimental_validation:
            raise ValueError("experimental_validation=True requires experimental_validated scope")
        if self.experimental_validation and self.evidence_level not in ("E4", "E5", "E6"):
            raise ValueError("experimental validation requires evidence level E4, E5, or E6")
        return self


@dataclass(frozen=True, kw_only=True)
class DiagnosticObservation:
    """Immutable observation preserving native array-pixel or SR430 scan-bin semantics."""

    observation_id: str
    observation_kind: ObservationKind
    wavelength_medium: WavelengthMedium
    coordinate_m: FloatArray
    values: FloatArray
    valid_mask: BoolArray
    data_semantics: DataSemantics
    data_origin: DataOrigin
    evidence_level: EvidenceLevel
    instrument_config_sha256: str
    source_provenance: dict[str, str]
    coordinate_edges_m: FloatArray | None = None
    raw_counts: FloatArray | None = None
    saturated_mask: BoolArray | None = None
    bad_channel_mask: BoolArray | None = None
    variance: FloatArray | None = None
    covariance: FloatArray | None = None
    time_bin_edges_s: FloatArray | None = None
    acquired_windows: tuple[int, ...] | None = None
    live_time_s: FloatArray | None = None
    approval_record_id: str | None = None

    def __post_init__(self) -> None:
        if not self.observation_id.strip():
            raise ValueError("observation_id is required")
        if not self.instrument_config_sha256.startswith("sha256:"):
            raise ValueError("instrument_config_sha256 must carry a sha256: digest")
        coord = _readonly_float(self.coordinate_m, name="coordinate_m")
        vals = _readonly_float(self.values, name="values")
        mask = _readonly_bool(self.valid_mask, name="valid_mask")
        if vals.shape != coord.shape or mask.shape != coord.shape:
            raise ValueError("coordinate_m, values, and valid_mask must share 1-D shape")
        if not np.all(np.isfinite(coord)) or np.any(coord <= 0.0):
            raise ValueError("coordinate_m must be finite and strictly positive")
        if not np.any(mask):
            raise ValueError("valid_mask must select at least one valid channel")
        if not np.all(np.isfinite(vals[mask])):
            raise ValueError("observed values must be finite on all valid channels")

        edges: FloatArray | None = None
        if self.coordinate_edges_m is not None:
            edges = _readonly_float(self.coordinate_edges_m, name="coordinate_edges_m")
            if edges.size != coord.size + 1 or not np.all(np.isfinite(edges)):
                raise ValueError("coordinate_edges_m must have length N+1 and be finite")
            if np.any(np.diff(edges) <= 0.0):
                raise ValueError("coordinate_edges_m must be strictly increasing")
        if self.observation_kind == "array_pixels":
            if edges is None:
                raise ValueError("array_pixels observations require coordinate_edges_m")
            if np.any(coord < edges[:-1]) or np.any(coord > edges[1:]):
                raise ValueError("array_pixels coordinate_m must lie within coordinate_edges_m")

        raw: FloatArray | None = None
        if self.raw_counts is not None:
            raw = _readonly_float(self.raw_counts, name="raw_counts")
            if raw.shape != coord.shape:
                raise ValueError("raw_counts must match coordinate_m shape")
            if not np.all(np.isfinite(raw[mask])) or np.any(raw[mask] < 0.0):
                raise ValueError("raw_counts must be finite and nonnegative on valid channels")
            if self.data_semantics == "raw_counts" and not np.array_equal(raw[mask], vals[mask]):
                raise ValueError(
                    "when data_semantics='raw_counts', raw_counts must match values on valid bins"
                )

        sat = (
            None
            if self.saturated_mask is None
            else _readonly_bool(self.saturated_mask, name="saturated_mask")
        )
        bad = (
            None
            if self.bad_channel_mask is None
            else _readonly_bool(self.bad_channel_mask, name="bad_channel_mask")
        )
        if sat is not None:
            if sat.shape != coord.shape:
                raise ValueError("saturated_mask must match coordinate_m shape")
            if np.any(mask & sat):
                raise ValueError("valid_mask must exclude saturated channels")
        if bad is not None:
            if bad.shape != coord.shape:
                raise ValueError("bad_channel_mask must match coordinate_m shape")
            if np.any(mask & bad):
                raise ValueError("valid_mask must exclude bad channels")

        var: FloatArray | None = None
        if self.variance is not None:
            var = _readonly_float(self.variance, name="variance")
            if var.shape != coord.shape:
                raise ValueError("variance must match coordinate_m shape")
            if not np.all(np.isfinite(var[mask])) or np.any(var[mask] <= 0.0):
                raise ValueError("variance must be finite and strictly positive on valid channels")

        cov: FloatArray | None = None
        if self.covariance is not None:
            cov = _readonly_float(self.covariance, name="covariance", ndim=2)
            n_valid = int(np.count_nonzero(mask))
            if cov.shape not in ((coord.size, coord.size), (n_valid, n_valid)):
                raise ValueError("covariance must have shape (N, N) or (N_valid, N_valid)")
            sub = cov[np.ix_(mask, mask)] if cov.shape == (coord.size, coord.size) else cov
            if not np.all(np.isfinite(sub)) or not np.allclose(sub, sub.T, rtol=1e-10, atol=1e-12):
                raise ValueError("covariance must be finite and symmetric on valid channels")
            try:
                np.linalg.cholesky(sub)
            except np.linalg.LinAlgError as error:
                raise ValueError(
                    "covariance must be positive definite on valid channels"
                ) from error

        time_edges: FloatArray | None = None
        live_time: FloatArray | None = None
        if self.observation_kind == "sr430_scan_bins":
            if self.time_bin_edges_s is None or self.acquired_windows is None or (
                self.live_time_s is None
            ):
                raise ValueError(
                    "sr430_scan_bins observations must retain time_bin_edges_s, "
                    "acquired_windows, and live_time_s (do not coerce to array pixels)"
                )
            time_edges = _readonly_float(self.time_bin_edges_s, name="time_bin_edges_s")
            live_time = _readonly_float(self.live_time_s, name="live_time_s")
            if (
                time_edges.size < 2
                or not np.all(np.isfinite(time_edges))
                or np.any(np.diff(time_edges) <= 0.0)
            ):
                raise ValueError("SR430 time_bin_edges_s must be finite and strictly increasing")
            if len(self.acquired_windows) != coord.size or live_time.shape != coord.shape:
                raise ValueError("SR430 acquired_windows and live_time_s must match setpoints")
            if any(type(w) is not int or w <= 0 for w in self.acquired_windows):
                raise ValueError("SR430 acquired_windows must be positive integers")
            if not np.all(np.isfinite(live_time)) or np.any(live_time <= 0.0):
                raise ValueError("SR430 live_time_s must be finite and strictly positive")
        elif (
            self.time_bin_edges_s is not None
            or self.acquired_windows is not None
            or self.live_time_s is not None
        ):
            raise ValueError("SR430 timing/window fields are only valid for sr430_scan_bins")

        if self.data_origin == "synthetic_simulation" and self.evidence_level in (
            "E4",
            "E5",
            "E6",
        ):
            raise ValueError("synthetic_simulation cannot claim experimental evidence E4-E6")
        if self.data_origin == "experimental_approved" and (
            self.evidence_level not in ("E4", "E5", "E6")
            or not (self.approval_record_id and self.approval_record_id.strip())
        ):
            raise ValueError(
                "experimental_approved requires evidence level E4-E6 and approval_record_id"
            )

        object.__setattr__(self, "coordinate_m", coord)
        object.__setattr__(self, "values", vals)
        object.__setattr__(self, "valid_mask", mask)
        object.__setattr__(self, "coordinate_edges_m", edges)
        object.__setattr__(self, "raw_counts", raw)
        object.__setattr__(self, "saturated_mask", sat)
        object.__setattr__(self, "bad_channel_mask", bad)
        object.__setattr__(self, "variance", var)
        object.__setattr__(self, "covariance", cov)
        object.__setattr__(self, "time_bin_edges_s", time_edges)
        object.__setattr__(self, "live_time_s", live_time)
        object.__setattr__(self, "source_provenance", dict(self.source_provenance))

    def valid_covariance(self) -> FloatArray | None:
        if self.covariance is None:
            return None
        if self.covariance.shape[0] == self.coordinate_m.size:
            return np.asarray(self.covariance[np.ix_(self.valid_mask, self.valid_mask)])
        return np.asarray(self.covariance)

    def digest(self) -> str:
        hasher = hashlib.sha256()
        meta = json.dumps(
            {
                "observation_id": self.observation_id,
                "observation_kind": self.observation_kind,
                "wavelength_medium": self.wavelength_medium.value,
                "data_semantics": self.data_semantics,
                "data_origin": self.data_origin,
                "evidence_level": self.evidence_level,
                "instrument_config_sha256": self.instrument_config_sha256,
                "approval_record_id": self.approval_record_id,
                "acquired_windows": self.acquired_windows,
                "source_provenance": dict(sorted(self.source_provenance.items())),
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        hasher.update(meta.encode("utf-8"))
        for label, arr in (
            ("coordinate_m", self.coordinate_m),
            ("coordinate_edges_m", self.coordinate_edges_m),
            ("values", self.values),
            ("raw_counts", self.raw_counts),
            ("variance", self.variance),
            ("covariance", self.covariance),
            ("time_bin_edges_s", self.time_bin_edges_s),
            ("live_time_s", self.live_time_s),
        ):
            hasher.update(label.encode("utf-8"))
            if arr is None:
                hasher.update(b"\x00")
            else:
                hasher.update(b"\x01")
                hasher.update(np.asarray(arr, dtype="<f8").tobytes())
        for label, mask_arr in (
            ("valid_mask", self.valid_mask),
            ("saturated_mask", self.saturated_mask),
            ("bad_channel_mask", self.bad_channel_mask),
        ):
            hasher.update(label.encode("utf-8"))
            if mask_arr is None:
                hasher.update(b"\x00")
            else:
                hasher.update(b"\x01")
                hasher.update(np.asarray(mask_arr, dtype=np.uint8).tobytes())
        return f"sha256:{hasher.hexdigest()}"


def observation_from_scene(
    observed: ObservedSceneResult[Any],
    *,
    observation_id: str,
    use_sampled: bool = True,
    variance_floor_counts2: float = 1e-6,
    sampled_variance_floor_counts2: float = 1.0,
) -> DiagnosticObservation:
    """Adapt an ObservedSceneResult into a DiagnosticObservation without coercing axes."""
    if not math.isfinite(variance_floor_counts2) or variance_floor_counts2 <= 0.0:
        raise ValueError("variance_floor_counts2 must be positive and finite")
    if not math.isfinite(sampled_variance_floor_counts2) or sampled_variance_floor_counts2 <= 0.0:
        raise ValueError("sampled_variance_floor_counts2 must be positive and finite")
    obs = observed.observation
    provenance = {s.role: s.sha256 for s in observed.spec.sources}
    provenance["emergent_spectrum"] = observed.spectrum.emergent_sha256

    if isinstance(obs, ArraySceneObservation):
        native = obs.native
        model = obs.acquisition.instrument.to_model()
        counts = native.counts if use_sampled else native.expected_linear_counts
        fit_mask = detector_count_fit_mask(
            counts,
            model,
            saturated_mask=native.saturated_mask,
            bad_pixel_mask=native.bad_pixel_mask,
            cosmic_ray_mask=native.cosmic_ray_mask,
        )
        read_var = float(obs.acquisition.instrument.read_noise_std_counts) ** 2
        if use_sampled and obs.acquisition.random_seed is not None:
            # Plug-in shot + read variance with count-space floor (>= 1 count^2) so
            # zero-count sampled pixels do not receive spurious 1e6 weight in WLS/MAP.
            var = np.maximum(np.asarray(counts, dtype=np.float64), 0.0) + read_var
            var = np.maximum(var, sampled_variance_floor_counts2)
        else:
            var = np.maximum(
                np.asarray(obs.conditional_linear_variance_counts2, dtype=np.float64),
                variance_floor_counts2,
            )
        return DiagnosticObservation(
            observation_id=observation_id,
            observation_kind="array_pixels",
            wavelength_medium=observed.spec.wavelength_medium,
            coordinate_m=native.pixel_centers_m,
            coordinate_edges_m=obs.pixel_edges_m,
            values=counts,
            raw_counts=counts,
            valid_mask=fit_mask,
            saturated_mask=native.saturated_mask,
            bad_channel_mask=native.bad_pixel_mask | native.cosmic_ray_mask,
            variance=var,
            data_semantics="raw_counts",
            data_origin="synthetic_simulation",
            evidence_level="E3",
            instrument_config_sha256=obs.configuration_sha256,
            source_provenance=provenance,
        )

    assert isinstance(obs, SR430SceneObservation)
    scan_native = obs.native
    if use_sampled and scan_native.sampled_raw_counts is not None:
        raw_vals = np.asarray(scan_native.sampled_raw_counts, dtype=np.float64)
        var_sr = np.maximum(raw_vals, sampled_variance_floor_counts2)
    else:
        raw_vals = np.asarray(scan_native.expected_raw_counts, dtype=np.float64)
        var_sr = np.maximum(
            np.asarray(scan_native.conditional_poisson_variance_counts2, dtype=np.float64),
            variance_floor_counts2,
        )
    valid_sr = np.isfinite(raw_vals) & (raw_vals >= 0.0)
    return DiagnosticObservation(
        observation_id=observation_id,
        observation_kind="sr430_scan_bins",
        wavelength_medium=observed.spec.wavelength_medium,
        coordinate_m=obs.acquisition.setpoints.center_wavelengths_m,
        values=raw_vals,
        raw_counts=raw_vals,
        valid_mask=valid_sr,
        variance=var_sr,
        time_bin_edges_s=obs.time_bin_edges_s,
        acquired_windows=obs.acquisition.acquired_windows,
        live_time_s=scan_native.live_time_s,
        data_semantics="raw_counts",
        data_origin="synthetic_simulation",
        evidence_level="E3",
        instrument_config_sha256=obs.configuration_sha256,
        source_provenance=provenance,
    )


class InferenceProblem(StrictModel):
    """Serializable specification of a bounded parameter inference problem."""

    schema_version: Literal["1.0.0"] = "1.0.0"
    problem_id: str = Field(min_length=1)
    forward_model: ForwardModelIdentity
    parameters: tuple[ParameterSpec, ...] = Field(min_length=1)
    likelihood: LikelihoodKind
    optimizer: OptimizerKind
    additional_starts_physical: tuple[tuple[float, ...], ...] = ()
    max_evaluations: int = Field(default=400, gt=0)
    relative_solution_tolerance: float = Field(default=1e-4, allow_inf_nan=False, gt=0.0)
    random_seed: int | None = None
    evidence_level: EvidenceLevel = "E3"

    @model_validator(mode="after")
    def _validate_problem(self) -> InferenceProblem:
        names = [p.name for p in self.parameters]
        if len(names) != len(set(names)):
            raise ValueError("parameter names must be unique")
        free = self.free_parameters
        if not free:
            raise ValueError("InferenceProblem requires at least one free parameter")
        for start in self.additional_starts_physical:
            if len(start) != len(free):
                raise ValueError("each additional start must match the free parameter count")
            for val, param in zip(start, free, strict=True):
                assert param.lower is not None and param.upper is not None
                if not math.isfinite(val) or not param.lower <= val <= param.upper:
                    raise ValueError(f"additional start for {param.name} lies outside bounds")
        if self.likelihood in ("gaussian_map", "poisson_map") and not all(
            p.prior_mean_transformed is not None for p in free
        ):
            raise ValueError(f"{self.likelihood} requires Gaussian priors on all free params")
        expected_optimizer: dict[LikelihoodKind, OptimizerKind] = {
            "gaussian_wls": "trf_wls_multistart",
            "gaussian_map": "trf_map_multistart",
            "poisson_mle": "lbfgsb_multistart",
            "poisson_map": "lbfgsb_multistart",
        }
        if self.optimizer != expected_optimizer[self.likelihood]:
            raise ValueError(
                f"likelihood={self.likelihood!r} requires "
                f"optimizer={expected_optimizer[self.likelihood]!r}, got {self.optimizer!r}"
            )
        return self

    @property
    def free_parameters(self) -> tuple[ParameterSpec, ...]:
        return tuple(p for p in self.parameters if p.role == "free")

    @property
    def fixed_parameters(self) -> dict[str, float]:
        return {p.name: p.value for p in self.parameters if p.role == "fixed"}

    def encode_physical(self, physical_free: ArrayLike) -> FloatArray:
        vals = np.asarray(physical_free, dtype=np.float64)
        free = self.free_parameters
        if vals.shape != (len(free),):
            raise ValueError("physical vector does not match free parameter count")
        return np.array(
            [
                transform_to_optimizer(float(v), p.transform)
                for v, p in zip(vals, free, strict=True)
            ],
            dtype=np.float64,
        )

    def decode_transformed(self, transformed_free: ArrayLike) -> FloatArray:
        vals = np.asarray(transformed_free, dtype=np.float64)
        free = self.free_parameters
        if vals.shape != (len(free),):
            raise ValueError("transformed vector does not match free parameter count")
        return np.array(
            [
                transform_from_optimizer(float(v), p.transform)
                for v, p in zip(vals, free, strict=True)
            ],
            dtype=np.float64,
        )

    def physical_mapping(self, transformed_free: ArrayLike) -> dict[str, float]:
        decoded = self.decode_transformed(transformed_free)
        full = dict(self.fixed_parameters)
        for param, val in zip(self.free_parameters, decoded, strict=True):
            full[param.name] = float(val)
        return full

    def optimizer_starts(self) -> tuple[tuple[float, ...], ...]:
        primary = tuple(p.optimizer_initial() for p in self.free_parameters)
        extras = tuple(
            tuple(
                transform_to_optimizer(v, p.transform)
                for v, p in zip(start, self.free_parameters, strict=True)
            )
            for start in self.additional_starts_physical
        )
        return (primary, *extras)

    def to_bounded_fit_spec(self) -> BoundedFitSpec:
        params = tuple(
            BoundedParameter(
                name=p.name,
                lower=p.optimizer_bounds()[0],
                upper=p.optimizer_bounds()[1],
                initial=p.optimizer_initial(),
                scale=p.scale,
            )
            for p in self.free_parameters
        )
        extra_starts = self.optimizer_starts()[1:]
        return BoundedFitSpec(
            parameters=params,
            additional_initial_points=extra_starts,
            max_evaluations=self.max_evaluations,
            relative_solution_tolerance=self.relative_solution_tolerance,
        )

    def gaussian_prior(self) -> GaussianPrior | None:
        free = self.free_parameters
        if not all(p.prior_mean_transformed is not None for p in free):
            return None
        means = np.array([float(p.prior_mean_transformed or 0.0) for p in free], dtype=np.float64)
        stds = np.array([float(p.prior_std_transformed or 1.0) for p in free], dtype=np.float64)
        return GaussianPrior(mean=means, standard_deviation=stds)


@dataclass(frozen=True)
class BoundInferenceProblem:
    """InferenceProblem bound to a DiagnosticObservation and deterministic forward callable.

    ``forward_predictor`` receives a complete ``dict[str, float]`` of physical parameters
    (both free and fixed) and returns the full-channel deterministic prediction array matching
    ``observation.coordinate_m``.
    """

    problem: InferenceProblem
    observation: DiagnosticObservation
    forward_predictor: Callable[[dict[str, float]], ArrayLike]

    def __post_init__(self) -> None:
        obs = self.observation
        like = self.problem.likelihood
        if like in ("poisson_mle", "poisson_map"):
            if obs.data_semantics != "raw_counts" or obs.raw_counts is None:
                raise ValueError(
                    f"{like} requires raw_counts data semantics and raw_counts array; "
                    f"got data_semantics={obs.data_semantics!r}"
                )
        else:
            if obs.variance is None and obs.covariance is None:
                raise ValueError(f"{like} requires positive variance or covariance on observation")
        if obs.data_origin == "synthetic_simulation" and self.problem.evidence_level in (
            "E4",
            "E5",
            "E6",
        ):
            raise ValueError("synthetic observation cannot claim experimental evidence E4-E6")

    def predict_valid_from_transformed(self, transformed_free: FloatArray) -> FloatArray:
        phys = self.problem.physical_mapping(transformed_free)
        full = np.asarray(self.forward_predictor(phys), dtype=np.float64)
        if full.shape != self.observation.coordinate_m.shape or not np.all(
            np.isfinite(full[self.observation.valid_mask])
        ):
            raise ValueError("forward predictor returned invalid shape or nonfinite valid channels")
        return np.asarray(full[self.observation.valid_mask], dtype=np.float64)


@dataclass(frozen=True)
class InferenceResult:
    """Audited result of solving a BoundInferenceProblem."""

    status: Literal["converged", "blocked"]
    reason_code: str | None
    problem_id: str
    forward_model_id: str
    observation_id: str
    observation_kind: ObservationKind
    likelihood: LikelihoodKind
    optimizer: OptimizerKind
    free_parameter_names: tuple[str, ...]
    free_parameter_units: tuple[str, ...]
    estimated_physical: dict[str, float] | None
    estimated_transformed: FloatArray | None
    fixed_parameters: dict[str, float]
    observed_valid: FloatArray
    predicted_valid: FloatArray | None
    residuals_valid: FloatArray | None
    whitened_residuals: FloatArray | None
    objective: float | None
    degrees_of_freedom: int
    reduced_statistic: float | None
    attempts: tuple[BoundedFitAttempt, ...]
    best_solution_on_boundary: bool
    inconsistent_multistart: bool
    maximum_scaled_separation: float | None
    evaluations: int
    local_covariance_transformed: FloatArray | None
    validation_claim: ScientificValidationClaim
    replay_digest: str
    message: str


def _validation_claim_for(
    problem: InferenceProblem,
    observation: DiagnosticObservation,
) -> ScientificValidationClaim:
    if observation.data_origin == "synthetic_simulation":
        caveats = (
            "Synthetic recovery only; does not validate real experimental plasma parameters.",
            f"Forward model review_status={problem.forward_model.review_status}.",
        )
        return ScientificValidationClaim(
            claim_scope="synthetic_recovery_only",
            experimental_validation=False,
            evidence_level=problem.evidence_level,
            caveats=caveats,
        )
    if (
        observation.data_origin == "experimental_approved"
        and problem.forward_model.review_status == "approved"
    ):
        return ScientificValidationClaim(
            claim_scope="experimental_validated",
            experimental_validation=True,
            evidence_level=observation.evidence_level,
            caveats=(f"Bound to approval_record_id={observation.approval_record_id}.",),
        )
    return ScientificValidationClaim(
        claim_scope="experimental_unapproved_diagnostic",
        experimental_validation=False,
        evidence_level=observation.evidence_level,
        caveats=(
            "Not certified for experimental validation: "
            f"data_origin={observation.data_origin}, "
            f"forward_model.review_status={problem.forward_model.review_status}.",
        ),
    )


class _InferenceBudgetExceeded(RuntimeError):
    pass


def _poisson_deviance(observed: FloatArray, expected: FloatArray) -> float:
    """Twice the negative log-likelihood ratio relative to the saturated Poisson model.

    Exact limit: ``mu == 0`` with ``y == 0`` contributes ``0``; ``mu < 0`` or
    ``(mu == 0) & (y > 0)`` is rejected explicitly.
    """
    mu = np.asarray(expected, dtype=np.float64)
    if not np.all(np.isfinite(mu)) or np.any(mu < 0.0):
        raise ValueError("Poisson expected counts must be finite and nonnegative")
    y = observed
    if np.any((mu == 0.0) & (y > 0.0)):
        raise ValueError("Poisson expected counts cannot vanish where observed counts > 0")
    pos = y > 0.0
    term = np.zeros_like(y, dtype=np.float64)
    term[pos] = y[pos] * np.log(y[pos] / mu[pos])
    return float(2.0 * np.sum(mu - y + term))


def _replay_digest(
    problem: InferenceProblem,
    observation: DiagnosticObservation,
    estimated_physical: dict[str, float] | None,
    objective: float | None,
) -> str:
    payload = json.dumps(
        {
            "problem": problem.model_dump(mode="json"),
            "observation_digest": observation.digest(),
            "estimated_physical": estimated_physical,
            "objective": objective,
        },
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return f"sha256:{hashlib.sha256(payload.encode('utf-8')).hexdigest()}"


def solve_inference_problem(bound: BoundInferenceProblem) -> InferenceResult:
    """Solve a BoundInferenceProblem by delegating to existing WLS/MAP or Poisson solvers."""
    problem = bound.problem
    obs = bound.observation
    free = problem.free_parameters
    free_names = tuple(p.name for p in free)
    free_units = tuple(p.unit for p in free)
    claim = _validation_claim_for(problem, obs)
    mask = obs.valid_mask
    y_valid = np.asarray(obs.values[mask], dtype=np.float64)
    dof = int(y_valid.size - len(free))

    def _blocked(
        reason: str,
        message: str,
        *,
        attempts: tuple[BoundedFitAttempt, ...] = (),
        evaluations: int = 0,
    ) -> InferenceResult:
        return InferenceResult(
            status="blocked",
            reason_code=reason,
            problem_id=problem.problem_id,
            forward_model_id=problem.forward_model.model_id,
            observation_id=obs.observation_id,
            observation_kind=obs.observation_kind,
            likelihood=problem.likelihood,
            optimizer=problem.optimizer,
            free_parameter_names=free_names,
            free_parameter_units=free_units,
            estimated_physical=None,
            estimated_transformed=None,
            fixed_parameters=problem.fixed_parameters,
            observed_valid=y_valid,
            predicted_valid=None,
            residuals_valid=None,
            whitened_residuals=None,
            objective=None,
            degrees_of_freedom=dof,
            reduced_statistic=None,
            attempts=attempts,
            best_solution_on_boundary=False,
            inconsistent_multistart=False,
            maximum_scaled_separation=None,
            evaluations=evaluations,
            local_covariance_transformed=None,
            validation_claim=claim,
            replay_digest=_replay_digest(problem, obs, None, None),
            message=message,
        )

    fit_spec = problem.to_bounded_fit_spec()
    lower, upper = fit_spec.bounds
    scales = fit_spec.parameter_scales

    # 1. Gaussian WLS (with optional full covariance Cholesky whitening) via bounded_fit.
    # Objective conventions:
    # - gaussian_wls: chi-square (sum of squared whitened residuals)
    # - gaussian_map: 0.5 * (data_chi_square + prior_chi_square)
    # - poisson_mle / poisson_map: Poisson deviance (+ prior_chi_square for MAP)
    if problem.likelihood == "gaussian_wls":
        cov = obs.valid_covariance()
        chol_wls: FloatArray | None = None
        model_wls: Callable[[FloatArray], FloatArray]
        if cov is not None:
            chol_wls = np.linalg.cholesky(cov)
            y_target = np.linalg.solve(chol_wls, y_valid)
            sigma_target = np.ones_like(y_target)

            def _whitened_wls(theta: FloatArray) -> FloatArray:
                assert chol_wls is not None
                pred = bound.predict_valid_from_transformed(theta)
                return np.asarray(np.linalg.solve(chol_wls, pred), dtype=np.float64)

            model_wls = _whitened_wls
        else:
            assert obs.variance is not None
            y_target = y_valid
            sigma_target = np.sqrt(np.asarray(obs.variance[mask], dtype=np.float64))
            model_wls = bound.predict_valid_from_transformed

        res = fit_bounded_wls_multistart(y_target, sigma_target, model_wls, fit_spec)
        if res.status != "fitted" or res.parameters is None or res.objective is None:
            return _blocked(
                res.reason_code or "optimizer_failed",
                res.message,
                attempts=res.attempts,
                evaluations=res.evaluations,
            )
        theta_hat = np.asarray(res.parameters, dtype=np.float64)
        pred_valid = bound.predict_valid_from_transformed(theta_hat)
        residuals = pred_valid - y_valid
        whitened = (
            np.linalg.solve(chol_wls, residuals)
            if chol_wls is not None
            else residuals / sigma_target
        )
        raw_ms = res.raw_result
        on_boundary = bool(
            getattr(raw_ms, "best_solution_on_boundary", False)
            or np.any(np.isclose(theta_hat, lower, rtol=1e-7, atol=1e-9))
            or np.any(np.isclose(theta_hat, upper, rtol=1e-7, atol=1e-9))
        )
        sep = getattr(raw_ms, "maximum_scaled_solution_separation", None)
        inconsistent = bool(getattr(raw_ms, "inconsistent_solutions", False))
        phys_est = {
            p.name: float(v)
            for p, v in zip(free, problem.decode_transformed(theta_hat), strict=True)
        }
        return InferenceResult(
            status="converged",
            reason_code=None,
            problem_id=problem.problem_id,
            forward_model_id=problem.forward_model.model_id,
            observation_id=obs.observation_id,
            observation_kind=obs.observation_kind,
            likelihood=problem.likelihood,
            optimizer=problem.optimizer,
            free_parameter_names=free_names,
            free_parameter_units=free_units,
            estimated_physical=phys_est,
            estimated_transformed=theta_hat,
            fixed_parameters=problem.fixed_parameters,
            observed_valid=y_valid,
            predicted_valid=pred_valid,
            residuals_valid=residuals,
            whitened_residuals=np.asarray(whitened, dtype=np.float64),
            objective=float(res.objective),
            degrees_of_freedom=dof,
            reduced_statistic=float(res.objective) / dof if dof > 0 else None,
            attempts=res.attempts,
            best_solution_on_boundary=on_boundary,
            inconsistent_multistart=inconsistent,
            maximum_scaled_separation=None if sep is None else float(sep),
            evaluations=res.evaluations,
            local_covariance_transformed=None,
            validation_claim=claim,
            replay_digest=_replay_digest(problem, obs, phys_est, float(res.objective)),
            message=res.message,
        )

    # 2. Gaussian-prior MAP reusing fit_map_multistart.
    if problem.likelihood == "gaussian_map":
        prior = problem.gaussian_prior()
        assert prior is not None
        cov = obs.valid_covariance()
        chol_map: FloatArray | None = None
        model_map: Callable[[FloatArray], FloatArray]
        if cov is not None:
            chol_map = np.linalg.cholesky(cov)
            y_target = np.linalg.solve(chol_map, y_valid)
            sigma_target = np.ones_like(y_target)

            def _whitened_map(theta: FloatArray) -> FloatArray:
                assert chol_map is not None
                pred = bound.predict_valid_from_transformed(theta)
                return np.asarray(np.linalg.solve(chol_map, pred), dtype=np.float64)

            model_map = _whitened_map
        else:
            assert obs.variance is not None
            y_target = y_valid
            sigma_target = np.sqrt(np.asarray(obs.variance[mask], dtype=np.float64))
            model_map = bound.predict_valid_from_transformed

        eval_count = 0
        map_budget_hit = False

        def _budgeted_map(theta: FloatArray) -> FloatArray:
            nonlocal eval_count, map_budget_hit
            if eval_count >= problem.max_evaluations:
                map_budget_hit = True
                raise _InferenceBudgetExceeded("maximum model evaluations exceeded")
            eval_count += 1
            return model_map(theta)

        ms = fit_map_multistart(
            y_target,
            sigma_target,
            _budgeted_map,
            prior,
            initial_points=np.array(fit_spec.initial_points, dtype=np.float64),
            parameter_scales=scales,
            bounds=(lower, upper),
            relative_solution_tolerance=problem.relative_solution_tolerance,
        )
        attempts = tuple(
            BoundedFitAttempt(
                start_index=a.attempt_index,
                initial_parameters=a.initial_parameters,
                status=(
                    "success"
                    if a.status is OptimizationAttemptStatus.SUCCESS
                    else "optimizer_failed"
                    if a.status is OptimizationAttemptStatus.OPTIMIZER_FAILED
                    else "exception"
                ),
                objective=a.objective,
                evaluations=a.evaluations,
                message=a.message,
                error_type=a.error_type,
            )
            for a in ms.attempts
        )
        if map_budget_hit:
            return _blocked(
                "fit_budget_exhausted",
                "maximum model evaluations exceeded",
                attempts=attempts,
                evaluations=eval_count,
            )
        if ms.successful_attempts == 0 or ms.best_parameters is None or ms.best_objective is None:
            return _blocked(
                "optimizer_failed",
                "all MAP fit attempts failed",
                attempts=attempts,
                evaluations=eval_count,
            )
        theta_hat = np.asarray(ms.best_parameters, dtype=np.float64)
        pred_valid = bound.predict_valid_from_transformed(theta_hat)
        residuals = pred_valid - y_valid
        whitened = (
            np.linalg.solve(chol_map, residuals)
            if chol_map is not None
            else residuals / sigma_target
        )
        phys_est = {
            p.name: float(v)
            for p, v in zip(free, problem.decode_transformed(theta_hat), strict=True)
        }
        return InferenceResult(
            status="converged",
            reason_code=None,
            problem_id=problem.problem_id,
            forward_model_id=problem.forward_model.model_id,
            observation_id=obs.observation_id,
            observation_kind=obs.observation_kind,
            likelihood=problem.likelihood,
            optimizer=problem.optimizer,
            free_parameter_names=free_names,
            free_parameter_units=free_units,
            estimated_physical=phys_est,
            estimated_transformed=theta_hat,
            fixed_parameters=problem.fixed_parameters,
            observed_valid=y_valid,
            predicted_valid=pred_valid,
            residuals_valid=residuals,
            whitened_residuals=np.asarray(whitened, dtype=np.float64),
            objective=float(ms.best_objective),
            degrees_of_freedom=dof,
            reduced_statistic=float(whitened @ whitened) / dof if dof > 0 else None,
            attempts=attempts,
            best_solution_on_boundary=ms.best_solution_on_boundary,
            inconsistent_multistart=ms.inconsistent_solutions,
            maximum_scaled_separation=ms.maximum_scaled_solution_separation,
            evaluations=eval_count,
            local_covariance_transformed=None,
            validation_claim=claim,
            replay_digest=_replay_digest(problem, obs, phys_est, float(ms.best_objective)),
            message=f"{ms.successful_attempts} successful MAP attempts",
        )

    # 3. Poisson MLE / Poisson MAP (raw counts only) via bounded L-BFGS-B multi-start.
    assert obs.raw_counts is not None
    raw_valid = np.asarray(obs.raw_counts[mask], dtype=np.float64)
    prior_pois = problem.gaussian_prior() if problem.likelihood == "poisson_map" else None
    eval_count_p = 0
    budget_hit = False

    def _poisson_obj(theta: FloatArray) -> float:
        nonlocal eval_count_p, budget_hit
        if eval_count_p >= problem.max_evaluations:
            budget_hit = True
            raise _InferenceBudgetExceeded("maximum model evaluations exceeded")
        eval_count_p += 1
        mu = bound.predict_valid_from_transformed(theta)
        val = _poisson_deviance(raw_valid, mu)
        if prior_pois is not None:
            pr = (theta - prior_pois.mean) / prior_pois.standard_deviation
            val += float(pr @ pr)
        return val

    attempts_p: list[BoundedFitAttempt] = []
    solutions_p: list[tuple[FloatArray, float]] = []
    bounds_pairs = tuple(zip(lower.tolist(), upper.tolist(), strict=True))
    for idx, init_tuple in enumerate(fit_spec.initial_points):
        start = np.array(init_tuple, dtype=np.float64)
        before = eval_count_p
        try:
            opt = minimize(
                _poisson_obj,
                start,
                method="L-BFGS-B",
                bounds=bounds_pairs,
                options={"maxfun": max(1, problem.max_evaluations - eval_count_p)},
            )
            ok = bool(opt.success and np.isfinite(opt.fun))
            attempts_p.append(
                BoundedFitAttempt(
                    start_index=idx,
                    initial_parameters=start,
                    status="success" if ok else "optimizer_failed",
                    objective=float(opt.fun) if ok else None,
                    evaluations=eval_count_p - before,
                    message=str(opt.message),
                )
            )
            if ok:
                solutions_p.append((np.asarray(opt.x, dtype=np.float64), float(opt.fun)))
        except Exception as error:  # noqa: BLE001
            attempts_p.append(
                BoundedFitAttempt(
                    start_index=idx,
                    initial_parameters=start,
                    status="exception",
                    objective=None,
                    evaluations=eval_count_p - before,
                    message=str(error),
                    error_type=type(error).__name__,
                )
            )
            if budget_hit:
                break

    if budget_hit:
        return _blocked(
            "fit_budget_exhausted",
            "maximum model evaluations exceeded",
            attempts=tuple(attempts_p),
            evaluations=eval_count_p,
        )
    if not solutions_p:
        return _blocked(
            "optimizer_failed",
            "all Poisson fit attempts failed",
            attempts=tuple(attempts_p),
            evaluations=eval_count_p,
        )
    theta_hat, best_obj = min(solutions_p, key=lambda item: item[1])
    max_sep = 0.0
    for i, (left, _) in enumerate(solutions_p):
        for right, _ in solutions_p[i + 1 :]:
            max_sep = max(max_sep, float(np.max(np.abs(left - right) / scales)))
    pred_valid = bound.predict_valid_from_transformed(theta_hat)
    residuals = pred_valid - raw_valid
    data_deviance = _poisson_deviance(raw_valid, pred_valid)
    # Pearson standardized Poisson residuals: (mu - y) / sqrt(mu), 0 where mu == y == 0.
    pearson = np.divide(
        residuals,
        np.sqrt(np.maximum(pred_valid, 0.0)),
        out=np.zeros_like(residuals),
        where=pred_valid > 0.0,
    )
    on_boundary = bool(
        np.any(np.isclose(theta_hat, lower, rtol=1e-6, atol=1e-8))
        or np.any(np.isclose(theta_hat, upper, rtol=1e-6, atol=1e-8))
    )
    phys_est = {
        p.name: float(v)
        for p, v in zip(free, problem.decode_transformed(theta_hat), strict=True)
    }
    return InferenceResult(
        status="converged",
        reason_code=None,
        problem_id=problem.problem_id,
        forward_model_id=problem.forward_model.model_id,
        observation_id=obs.observation_id,
        observation_kind=obs.observation_kind,
        likelihood=problem.likelihood,
        optimizer=problem.optimizer,
        free_parameter_names=free_names,
        free_parameter_units=free_units,
        estimated_physical=phys_est,
        estimated_transformed=theta_hat,
        fixed_parameters=problem.fixed_parameters,
        observed_valid=raw_valid,
        predicted_valid=pred_valid,
        residuals_valid=residuals,
        whitened_residuals=np.asarray(pearson, dtype=np.float64),
        objective=best_obj,
        degrees_of_freedom=dof,
        reduced_statistic=data_deviance / dof if dof > 0 else None,
        attempts=tuple(attempts_p),
        best_solution_on_boundary=on_boundary,
        inconsistent_multistart=max_sep > problem.relative_solution_tolerance,
        maximum_scaled_separation=max_sep,
        evaluations=eval_count_p,
        local_covariance_transformed=None,
        validation_claim=claim,
        replay_digest=_replay_digest(problem, obs, phys_est, best_obj),
        message=f"{len(solutions_p)} successful Poisson attempts",
    )
