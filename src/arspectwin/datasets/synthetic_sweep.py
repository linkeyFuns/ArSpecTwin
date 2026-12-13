"""Versioned, hash-bound multi-condition synthetic sweep datasets (V06-08).

Reuses unified scene synthesis and observation (``synthesize_scene``, ``observe_scene``,
``observation_from_scene``) to build deterministic, reproducible synthetic datasets across
physical parameter sweeps. Key guarantees:

- Synthesizes each unique ``physical_group_id`` once so replicates share an immutable
  ``SceneSpectrum`` and carry its exact ``emergent_sha256``.
- Preserves native ``array_pixels`` vs ``sr430_scan_bins`` coordinates, timing, and masks
  (never coerces SR430 scan bins into array pixels).
- Assigns splits (``development``, ``validation``, ``blind_test``) strictly by
  ``physical_group_id`` so replicates of one plasma condition never cross splits.
- Persists versioned bundles atomically (``manifest.json`` + ``dataset.npz``) via
  ``replace_with_retry`` without overwriting existing directories, and independently
  verifies both manifest and array content hashes on reload.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray
from pydantic import ConfigDict, Field, model_validator

from arspectwin.atomic_io import replace_with_retry
from arspectwin.infer.unified_problem import ObservationKind, observation_from_scene
from arspectwin.schemas import DatasetRole, StrictModel, WavelengthMedium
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
    SceneAcquisition,
    SR430SceneAcquisition,
)

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]

DATASET_SCHEMA_VERSION: Literal["1.0.0"] = "1.0.0"

_ALLOWED_VACUUM_SWEEP_FIELDS: frozenset[str] = frozenset(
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
_ALLOWED_M2_SWEEP_FIELDS: frozenset[str] = frozenset(
    {
        "electron_temperature_eV",
        "electron_density_m3",
        "neutral_argon_density_m3",
        "line_of_sight_m",
        "beta_1s4",
        "beta_1s2",
        "intrinsic_gaussian_sigma_pm",
        "intrinsic_lorentz_hwhm_pm",
    }
)


class SyntheticConditionPoint(StrictModel):
    """One synthetic observation sample belonging to an explicit physical group."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    condition_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    physical_group_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    parameters: dict[str, float] = Field(min_length=1)
    replicate_index: int = Field(default=0, ge=0)
    random_seed: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _validate_finite_params(self) -> SyntheticConditionPoint:
        for key, value in self.parameters.items():
            if not key.strip() or not math.isfinite(value):
                raise ValueError(f"{self.condition_id}: parameter {key!r} must be finite")
        return self


class SyntheticSweepSpec(StrictModel):
    """Declarative specification for a versioned, group-split synthetic sweep dataset."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    schema_version: Literal["1.0.0"] = DATASET_SCHEMA_VERSION
    dataset_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    model_family: Literal["vacuum_boltzmann", "m2_maxwellian_cr"]
    observation_kind: ObservationKind
    conditions: tuple[SyntheticConditionPoint, ...] = Field(min_length=1)
    split_ratios: tuple[float, float, float] = (0.7, 0.15, 0.15)
    split_seed: int = Field(default=20261213, ge=0)
    use_sampled_counts: bool = True
    evidence_level: Literal["E3"] = "E3"
    simulation_assumption_only: Literal[True] = True

    @model_validator(mode="after")
    def _validate_sweep(self) -> SyntheticSweepSpec:
        cids = [c.condition_id for c in self.conditions]
        if len(cids) != len(set(cids)):
            raise ValueError("condition_id values must be unique across the sweep")
        pairs = [(c.physical_group_id, c.replicate_index) for c in self.conditions]
        if len(pairs) != len(set(pairs)):
            raise ValueError("(physical_group_id, replicate_index) pairs must be unique")

        param_keys = tuple(sorted(self.conditions[0].parameters.keys()))
        group_params: dict[str, dict[str, float]] = {}
        group_seeds: dict[str, set[int]] = {}
        for cond in self.conditions:
            if tuple(sorted(cond.parameters.keys())) != param_keys:
                raise ValueError("all conditions must declare the exact same parameter keys")
            prev = group_params.get(cond.physical_group_id)
            if prev is None:
                group_params[cond.physical_group_id] = dict(cond.parameters)
            elif prev != cond.parameters:
                raise ValueError(
                    f"physical_group_id={cond.physical_group_id!r} has inconsistent parameters"
                )
            if self.use_sampled_counts:
                if cond.random_seed is None:
                    raise ValueError(
                        f"{cond.condition_id}: random_seed is required when use_sampled_counts=True"
                    )
                seen_seeds = group_seeds.setdefault(cond.physical_group_id, set())
                if cond.random_seed in seen_seeds:
                    raise ValueError(
                        f"physical_group_id={cond.physical_group_id!r} reuses "
                        f"random_seed={cond.random_seed} across replicates"
                    )
                seen_seeds.add(cond.random_seed)

        if any(not math.isfinite(r) or r < 0.0 for r in self.split_ratios):
            raise ValueError("split_ratios must be finite and nonnegative")
        if not math.isclose(sum(self.split_ratios), 1.0, rel_tol=1e-9, abs_tol=1e-9):
            raise ValueError("split_ratios (development, validation, blind_test) must sum to 1.0")
        if self.split_ratios[0] <= 0.0:
            raise ValueError("development split ratio must be strictly positive")
        return self


class SyntheticSampleRecord(StrictModel):
    """Manifest metadata for one sample in a versioned synthetic sweep dataset."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    sample_index: int = Field(ge=0)
    condition_id: str = Field(min_length=1)
    physical_group_id: str = Field(min_length=1)
    split: DatasetRole
    replicate_index: int = Field(ge=0)
    random_seed: int | None
    parameters: dict[str, float] = Field(min_length=1)
    emergent_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    observation_digest: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    observation_payload_digest: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    valid_channel_count: int = Field(ge=1)
    saturated_channel_count: int = Field(ge=0)

    @model_validator(mode="after")
    def _validate_finite_params(self) -> SyntheticSampleRecord:
        for key, value in self.parameters.items():
            if not key.strip() or not math.isfinite(value):
                raise ValueError(f"{self.condition_id}: parameter {key!r} must be finite")
        return self


class SyntheticSweepManifest(StrictModel):
    """Disk manifest binding provenance, split assignments, and array checksums."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    schema_version: Literal["1.0.0"] = DATASET_SCHEMA_VERSION
    dataset_id: str = Field(min_length=1)
    model_family: Literal["vacuum_boltzmann", "m2_maxwellian_cr"]
    observation_kind: ObservationKind
    wavelength_medium: WavelengthMedium
    parameter_names: tuple[str, ...] = Field(min_length=1)
    sample_count: int = Field(gt=0)
    group_count: int = Field(gt=0)
    channel_count: int = Field(gt=0)
    split_ratios: tuple[float, float, float]
    split_seed: int = Field(ge=0)
    use_sampled_counts: bool
    instrument_config_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    source_hashes: dict[str, str] = Field(min_length=1)
    samples: tuple[SyntheticSampleRecord, ...] = Field(min_length=1)
    dataset_npz_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    dataset_digest: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    evidence_level: Literal["E3"] = "E3"
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False

    @model_validator(mode="after")
    def _validate_invariants(self) -> SyntheticSweepManifest:
        if any(not math.isfinite(r) or r < 0.0 for r in self.split_ratios):
            raise ValueError("split_ratios must be finite and nonnegative")
        if not math.isclose(sum(self.split_ratios), 1.0, rel_tol=1e-9, abs_tol=1e-9):
            raise ValueError("split_ratios must sum to 1.0")
        if len(self.samples) != self.sample_count:
            raise ValueError("manifest sample_count does not match len(samples)")
        if len(set(self.parameter_names)) != len(self.parameter_names):
            raise ValueError("manifest parameter_names must be unique")
        unique_groups = {s.physical_group_id for s in self.samples}
        if len(unique_groups) != self.group_count:
            raise ValueError("manifest group_count does not match unique physical_group_id count")
        expected_keys = set(self.parameter_names)
        for idx, sample in enumerate(self.samples):
            if sample.sample_index != idx:
                raise ValueError(
                    f"manifest sample {sample.condition_id!r} has sample_index="
                    f"{sample.sample_index}, expected {idx}"
                )
            if set(sample.parameters.keys()) != expected_keys:
                raise ValueError(
                    f"manifest sample {sample.condition_id!r} parameter keys do not match "
                    "parameter_names"
                )
        return self


@dataclass(frozen=True)
class SyntheticSweepDataset:
    """In-memory versioned synthetic sweep dataset with immutable arrays and manifest."""

    manifest: SyntheticSweepManifest
    coordinate_m: FloatArray
    values: FloatArray
    raw_counts: FloatArray
    valid_mask: BoolArray
    variance: FloatArray
    parameter_matrix: FloatArray
    coordinate_edges_m: FloatArray | None = None
    time_bin_edges_s: FloatArray | None = None
    live_time_s: FloatArray | None = None
    acquired_windows: tuple[int, ...] | None = None


def _assign_group_splits(
    group_ids: tuple[str, ...],
    split_ratios: tuple[float, float, float],
    split_seed: int,
) -> dict[str, DatasetRole]:
    """Deterministically assign unique physical groups to development/validation/blind_test."""
    ordered = sorted(group_ids)
    n_groups = len(ordered)
    rng = np.random.default_rng(split_seed)
    perm = [ordered[int(i)] for i in rng.permutation(n_groups)]

    r_dev, r_val, r_test = split_ratios
    n_val = int(round(n_groups * r_val)) if r_val > 0.0 else 0
    n_test = int(round(n_groups * r_test)) if r_test > 0.0 else 0
    if r_val > 0.0 and n_val == 0 and n_groups >= 2:
        n_val = 1
    if r_test > 0.0 and n_test == 0 and n_groups >= 3:
        n_test = 1
    while n_val + n_test >= n_groups and (n_val > 0 or n_test > 0):
        if n_test >= n_val and n_test > 0:
            n_test -= 1
        elif n_val > 0:
            n_val -= 1
    n_dev = n_groups - n_val - n_test
    if n_dev < 1:
        raise ValueError("at least one physical group must remain in development split")

    assignment: dict[str, DatasetRole] = {}
    for gid in perm[:n_dev]:
        assignment[gid] = DatasetRole.DEVELOPMENT
    for gid in perm[n_dev : n_dev + n_val]:
        assignment[gid] = DatasetRole.VALIDATION
    for gid in perm[n_dev + n_val :]:
        assignment[gid] = DatasetRole.BLIND_TEST
    return assignment


def _apply_sweep_parameters(
    base_source: VacuumPlasmaSourceInput | M2SourceInput,
    parameters: dict[str, float],
) -> VacuumPlasmaSourceInput | M2SourceInput:
    if isinstance(base_source, VacuumPlasmaSourceInput):
        unknown = set(parameters) - _ALLOWED_VACUUM_SWEEP_FIELDS
        if unknown:
            raise ValueError(f"unsupported vacuum sweep parameter(s): {sorted(unknown)}")
        data = base_source.parameters.model_dump()
        data.update(parameters)
        return replace(base_source, parameters=BroadbandForwardParameters.model_validate(data))

    unknown_m2 = set(parameters) - _ALLOWED_M2_SWEEP_FIELDS
    if unknown_m2:
        raise ValueError(f"unsupported M2 sweep parameter(s): {sorted(unknown_m2)}")
    return replace(
        base_source,
        electron_temperature_eV=parameters.get(
            "electron_temperature_eV", base_source.electron_temperature_eV
        ),
        electron_density_m3=parameters.get(
            "electron_density_m3", base_source.electron_density_m3
        ),
        neutral_argon_density_m3=parameters.get(
            "neutral_argon_density_m3", base_source.neutral_argon_density_m3
        ),
        line_of_sight_m=parameters.get("line_of_sight_m", base_source.line_of_sight_m),
        beta_1s4=parameters.get("beta_1s4", base_source.beta_1s4),
        beta_1s2=parameters.get("beta_1s2", base_source.beta_1s2),
        intrinsic_gaussian_sigma_pm=parameters.get(
            "intrinsic_gaussian_sigma_pm", base_source.intrinsic_gaussian_sigma_pm
        ),
        intrinsic_lorentz_hwhm_pm=parameters.get(
            "intrinsic_lorentz_hwhm_pm", base_source.intrinsic_lorentz_hwhm_pm
        ),
    )


def _canonical_array_bytes(arr: np.ndarray) -> tuple[str, bytes]:
    """Encode array in canonical little-endian representation independent of host byte order."""
    if arr.dtype == np.bool_:
        canon = np.ascontiguousarray(arr, dtype="|b1")
        return "|b1", canon.tobytes()
    if np.issubdtype(arr.dtype, np.integer):
        canon = np.ascontiguousarray(arr, dtype="<i8")
        return "<i8", canon.tobytes()
    if np.issubdtype(arr.dtype, np.floating):
        canon = np.ascontiguousarray(arr, dtype="<f8")
        return "<f8", canon.tobytes()
    raise ValueError(f"unsupported array dtype in synthetic sweep bundle: {arr.dtype}")


def _arrays_payload_digest(arrays: dict[str, np.ndarray]) -> str:
    hasher = hashlib.sha256()
    for key in sorted(arrays):
        arr = arrays[key]
        dtype_tag, payload = _canonical_array_bytes(arr)
        header = json.dumps(
            {
                "key": key,
                "dtype": dtype_tag,
                "shape": list(arr.shape),
                "nbytes": len(payload),
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        hasher.update(f"{len(header)}:".encode("ascii"))
        hasher.update(header)
        hasher.update(b"\x00")
        hasher.update(payload)
        hasher.update(b"\x00")
    return f"sha256:{hasher.hexdigest()}"


def observation_payload_digest(
    values: FloatArray,
    raw_counts: FloatArray,
    valid_mask: BoolArray,
    variance: FloatArray,
) -> str:
    """Hash observed sample arrays without ``observation_id`` to detect cross-split copies."""
    return _arrays_payload_digest(
        {
            "values": np.asarray(values, dtype=np.float64),
            "raw_counts": np.asarray(raw_counts, dtype=np.float64),
            "valid_mask": np.asarray(valid_mask, dtype=np.bool_),
            "variance": np.asarray(variance, dtype=np.float64),
        }
    )


def _compute_dataset_digest(
    *,
    schema_version: str,
    dataset_id: str,
    model_family: str,
    observation_kind: str,
    wavelength_medium: WavelengthMedium,
    parameter_names: tuple[str, ...],
    sample_count: int,
    group_count: int,
    channel_count: int,
    split_ratios: tuple[float, float, float],
    split_seed: int,
    use_sampled_counts: bool,
    instrument_config_sha256: str,
    source_hashes: dict[str, str],
    samples: tuple[SyntheticSampleRecord, ...],
    npz_sha256: str,
    evidence_level: str,
    simulation_assumption_only: bool,
    experimental_validation: bool,
) -> str:
    payload = json.dumps(
        {
            "schema_version": schema_version,
            "dataset_id": dataset_id,
            "model_family": model_family,
            "observation_kind": observation_kind,
            "wavelength_medium": wavelength_medium.value,
            "parameter_names": list(parameter_names),
            "sample_count": sample_count,
            "group_count": group_count,
            "channel_count": channel_count,
            "split_ratios": list(split_ratios),
            "split_seed": split_seed,
            "use_sampled_counts": use_sampled_counts,
            "instrument_config_sha256": instrument_config_sha256,
            "source_hashes": dict(sorted(source_hashes.items())),
            "samples": [s.model_dump(mode="json") for s in samples],
            "dataset_npz_sha256": npz_sha256,
            "evidence_level": evidence_level,
            "simulation_assumption_only": simulation_assumption_only,
            "experimental_validation": experimental_validation,
        },
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return f"sha256:{hashlib.sha256(payload.encode('utf-8')).hexdigest()}"


def _manifest_expected_digest(manifest: SyntheticSweepManifest) -> str:
    return _compute_dataset_digest(
        schema_version=manifest.schema_version,
        dataset_id=manifest.dataset_id,
        model_family=manifest.model_family,
        observation_kind=manifest.observation_kind,
        wavelength_medium=manifest.wavelength_medium,
        parameter_names=manifest.parameter_names,
        sample_count=manifest.sample_count,
        group_count=manifest.group_count,
        channel_count=manifest.channel_count,
        split_ratios=manifest.split_ratios,
        split_seed=manifest.split_seed,
        use_sampled_counts=manifest.use_sampled_counts,
        instrument_config_sha256=manifest.instrument_config_sha256,
        source_hashes=manifest.source_hashes,
        samples=manifest.samples,
        npz_sha256=manifest.dataset_npz_sha256,
        evidence_level=manifest.evidence_level,
        simulation_assumption_only=manifest.simulation_assumption_only,
        experimental_validation=manifest.experimental_validation,
    )


def build_synthetic_sweep_dataset(
    spec: SyntheticSweepSpec,
    base_source: VacuumPlasmaSourceInput | M2SourceInput,
    acquisition: SceneAcquisition,
    *,
    extra_sources: tuple[SceneSource, ...] = (),
) -> SyntheticSweepDataset:
    """Synthesize a multi-condition, group-split synthetic dataset using unified scene APIs."""
    if spec.model_family == "vacuum_boltzmann" and not isinstance(
        base_source, VacuumPlasmaSourceInput
    ):
        raise ValueError("model_family='vacuum_boltzmann' requires VacuumPlasmaSourceInput")
    if spec.model_family == "m2_maxwellian_cr" and not isinstance(base_source, M2SourceInput):
        raise ValueError("model_family='m2_maxwellian_cr' requires M2SourceInput")
    is_array = isinstance(acquisition, ArraySceneAcquisition)
    if is_array != (spec.observation_kind == "array_pixels"):
        raise ValueError("spec.observation_kind does not match supplied SceneAcquisition")

    param_names = tuple(sorted(spec.conditions[0].parameters.keys()))
    unique_groups = tuple(dict.fromkeys(c.physical_group_id for c in spec.conditions))
    group_splits = _assign_group_splits(unique_groups, spec.split_ratios, spec.split_seed)

    obs_mode: Literal["array_expected_counts", "sr430_scan_expected_counts"] = (
        "array_expected_counts" if is_array else "sr430_scan_expected_counts"
    )
    if isinstance(base_source, VacuumPlasmaSourceInput):
        sources = vacuum_plasma_sources(base_source)
        medium = WavelengthMedium.VACUUM
        transfer: Literal["optically_thin", "uniform_slab"] = (
            "optically_thin"
            if base_source.parameters.self_absorption_mode == "none"
            else "uniform_slab"
        )
    else:
        sources = m2_scene_sources(base_source, extra_sources=extra_sources)
        medium = base_source.wavelength_medium
        transfer = "optically_thin"

    # Synthesize each unique physical group ONCE, then observe per replicate.
    group_spectra: dict[str, Any] = {}
    group_specs: dict[str, SceneSpec] = {}
    for g_idx, gid in enumerate(unique_groups):
        rep_cond = next(c for c in spec.conditions if c.physical_group_id == gid)
        src_for_group = _apply_sweep_parameters(base_source, rep_cond.parameters)
        scene_spec = SceneSpec(
            run_id=f"68{g_idx:010x}",
            sources=sources,
            wavelength_medium=medium,
            transfer=transfer,
            observation=obs_mode,
            evidence="simulation_assumption_only",
        )
        if isinstance(src_for_group, VacuumPlasmaSourceInput):
            group_spectra[gid] = synthesize_scene(scene_spec, src_for_group)
        else:
            group_spectra[gid] = synthesize_scene(scene_spec, src_for_group)
        group_specs[gid] = scene_spec

    # Derive seed-independent instrument configuration hash from the already-synthesized group 0.
    first_gid = unique_groups[0]
    det_acq = replace(acquisition, random_seed=None)
    det_observed = observe_scene(
        group_specs[first_gid].model_copy(update={"run_id": "68ffff000001"}),
        group_spectra[first_gid],
        det_acq,
    )
    instrument_sha = det_observed.observation.configuration_sha256

    values_rows: list[FloatArray] = []
    raw_rows: list[FloatArray] = []
    mask_rows: list[BoolArray] = []
    var_rows: list[FloatArray] = []
    param_rows: list[list[float]] = []
    sample_records: list[SyntheticSampleRecord] = []

    coord_ref: FloatArray | None = None
    edges_ref: FloatArray | None = None
    time_edges_ref: FloatArray | None = None
    live_time_ref: FloatArray | None = None
    acquired_windows_ref: tuple[int, ...] | None = None

    for idx, cond in enumerate(spec.conditions):
        gid = cond.physical_group_id
        spectrum = group_spectra[gid]
        scene_spec = group_specs[gid].model_copy(update={"run_id": f"68a{idx:09x}"})
        sample_acq = replace(
            acquisition,
            random_seed=cond.random_seed if spec.use_sampled_counts else None,
        )
        observed = observe_scene(scene_spec, spectrum, sample_acq)
        diag_obs = observation_from_scene(
            observed,
            observation_id=f"{spec.dataset_id}:{cond.condition_id}",
            use_sampled=spec.use_sampled_counts,
        )
        if diag_obs.raw_counts is None or diag_obs.variance is None:
            raise ValueError(
                f"{cond.condition_id}: observed scene must expose raw_counts and variance"
            )
        if coord_ref is None:
            coord_ref = diag_obs.coordinate_m.copy()
            edges_ref = (
                None if diag_obs.coordinate_edges_m is None else diag_obs.coordinate_edges_m.copy()
            )
            time_edges_ref = (
                None if diag_obs.time_bin_edges_s is None else diag_obs.time_bin_edges_s.copy()
            )
            live_time_ref = (
                None if diag_obs.live_time_s is None else diag_obs.live_time_s.copy()
            )
            acquired_windows_ref = (
                None
                if not isinstance(acquisition, SR430SceneAcquisition)
                else acquisition.acquired_windows
            )
        elif diag_obs.coordinate_m.shape != coord_ref.shape:
            raise ValueError(
                f"{cond.condition_id}: channel count mismatch across sweep observations"
            )

        values_rows.append(diag_obs.values)
        raw_rows.append(diag_obs.raw_counts)
        mask_rows.append(diag_obs.valid_mask)
        var_rows.append(diag_obs.variance)
        param_rows.append([float(cond.parameters[name]) for name in param_names])

        sat_count = (
            int(np.count_nonzero(diag_obs.saturated_mask))
            if diag_obs.saturated_mask is not None
            else 0
        )
        payload_digest = observation_payload_digest(
            diag_obs.values,
            diag_obs.raw_counts,
            diag_obs.valid_mask,
            diag_obs.variance,
        )
        sample_records.append(
            SyntheticSampleRecord(
                sample_index=idx,
                condition_id=cond.condition_id,
                physical_group_id=gid,
                split=group_splits[gid],
                replicate_index=cond.replicate_index,
                random_seed=cond.random_seed if spec.use_sampled_counts else None,
                parameters=dict(cond.parameters),
                emergent_sha256=spectrum.emergent_sha256,
                observation_digest=diag_obs.digest(),
                observation_payload_digest=payload_digest,
                valid_channel_count=int(np.count_nonzero(diag_obs.valid_mask)),
                saturated_channel_count=sat_count,
            )
        )

    if coord_ref is None:
        raise ValueError("synthetic sweep produced zero observations")

    values_mat = np.asarray(values_rows, dtype=np.float64)
    raw_mat = np.asarray(raw_rows, dtype=np.float64)
    mask_mat = np.asarray(mask_rows, dtype=np.bool_)
    var_mat = np.asarray(var_rows, dtype=np.float64)
    param_mat = np.asarray(param_rows, dtype=np.float64)

    for arr in (coord_ref, values_mat, raw_mat, mask_mat, var_mat, param_mat):
        arr.setflags(write=False)
    if edges_ref is not None:
        edges_ref.setflags(write=False)
    if time_edges_ref is not None:
        time_edges_ref.setflags(write=False)
    if live_time_ref is not None:
        live_time_ref.setflags(write=False)

    array_map: dict[str, np.ndarray] = {
        "coordinate_m": coord_ref,
        "values": values_mat,
        "raw_counts": raw_mat,
        "valid_mask": mask_mat,
        "variance": var_mat,
        "parameter_matrix": param_mat,
    }
    if edges_ref is not None:
        array_map["coordinate_edges_m"] = edges_ref
    if time_edges_ref is not None:
        array_map["time_bin_edges_s"] = time_edges_ref
    if live_time_ref is not None:
        array_map["live_time_s"] = live_time_ref
    if acquired_windows_ref is not None:
        array_map["acquired_windows"] = np.asarray(acquired_windows_ref, dtype=np.int64)

    npz_digest = _arrays_payload_digest(array_map)
    source_hashes = {s.role: s.sha256 for s in sources}
    samples_tuple = tuple(sample_records)
    ds_digest = _compute_dataset_digest(
        schema_version=spec.schema_version,
        dataset_id=spec.dataset_id,
        model_family=spec.model_family,
        observation_kind=spec.observation_kind,
        wavelength_medium=medium,
        parameter_names=param_names,
        sample_count=len(samples_tuple),
        group_count=len(unique_groups),
        channel_count=int(coord_ref.size),
        split_ratios=spec.split_ratios,
        split_seed=spec.split_seed,
        use_sampled_counts=spec.use_sampled_counts,
        instrument_config_sha256=instrument_sha,
        source_hashes=source_hashes,
        samples=samples_tuple,
        npz_sha256=npz_digest,
        evidence_level="E3",
        simulation_assumption_only=True,
        experimental_validation=False,
    )
    manifest = SyntheticSweepManifest(
        dataset_id=spec.dataset_id,
        model_family=spec.model_family,
        observation_kind=spec.observation_kind,
        wavelength_medium=medium,
        parameter_names=param_names,
        sample_count=len(samples_tuple),
        group_count=len(unique_groups),
        channel_count=int(coord_ref.size),
        split_ratios=spec.split_ratios,
        split_seed=spec.split_seed,
        use_sampled_counts=spec.use_sampled_counts,
        instrument_config_sha256=instrument_sha,
        source_hashes=source_hashes,
        samples=samples_tuple,
        dataset_npz_sha256=npz_digest,
        dataset_digest=ds_digest,
    )
    return SyntheticSweepDataset(
        manifest=manifest,
        coordinate_m=coord_ref,
        values=values_mat,
        raw_counts=raw_mat,
        valid_mask=mask_mat,
        variance=var_mat,
        parameter_matrix=param_mat,
        coordinate_edges_m=edges_ref,
        time_bin_edges_s=time_edges_ref,
        live_time_s=live_time_ref,
        acquired_windows=acquired_windows_ref,
    )


def write_synthetic_sweep_dataset(dataset: SyntheticSweepDataset, destination: Path) -> Path:
    """Atomically persist a versioned dataset bundle without overwriting existing outputs."""
    dest = Path(destination)
    if dest.exists() and any(dest.iterdir()):
        raise FileExistsError(f"refusing to overwrite non-empty dataset directory: {dest}")
    dest.mkdir(parents=True, exist_ok=True)

    arrays: dict[str, np.ndarray] = {
        "coordinate_m": dataset.coordinate_m,
        "values": dataset.values,
        "raw_counts": dataset.raw_counts,
        "valid_mask": dataset.valid_mask,
        "variance": dataset.variance,
        "parameter_matrix": dataset.parameter_matrix,
    }
    if dataset.coordinate_edges_m is not None:
        arrays["coordinate_edges_m"] = dataset.coordinate_edges_m
    if dataset.time_bin_edges_s is not None:
        arrays["time_bin_edges_s"] = dataset.time_bin_edges_s
    if dataset.live_time_s is not None:
        arrays["live_time_s"] = dataset.live_time_s
    if dataset.acquired_windows is not None:
        arrays["acquired_windows"] = np.asarray(dataset.acquired_windows, dtype=np.int64)

    npz_path = dest / "dataset.npz"
    npz_tmp = dest / "dataset.tmp.npz"
    with npz_tmp.open("wb") as handle:
        np.savez(handle, **arrays)  # type: ignore[arg-type]
    replace_with_retry(npz_tmp, npz_path)

    manifest_path = dest / "manifest.json"
    manifest_tmp = dest / "manifest.tmp.json"
    manifest_tmp.write_text(
        json.dumps(
            dataset.manifest.model_dump(mode="json"),
            indent=2,
            sort_keys=True,
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
    )
    replace_with_retry(manifest_tmp, manifest_path)
    return dest


def load_and_verify_synthetic_sweep_dataset(directory: Path) -> SyntheticSweepDataset:
    """Reload a persisted synthetic sweep dataset and independently verify hashes & invariants."""
    root = Path(directory)
    manifest_path = root / "manifest.json"
    npz_path = root / "dataset.npz"
    if not manifest_path.is_file() or not npz_path.is_file():
        raise FileNotFoundError(f"dataset bundle missing manifest.json or dataset.npz: {root}")

    manifest = SyntheticSweepManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    expected_ds_digest = _manifest_expected_digest(manifest)
    if manifest.dataset_digest != expected_ds_digest:
        raise ValueError(
            "manifest.json dataset_digest mismatch (manifest tampered or inconsistent)"
        )

    with np.load(npz_path, allow_pickle=False) as loaded:
        raw_arrays = {key: loaded[key].copy() for key in loaded.files}

    actual_npz_sha = _arrays_payload_digest(raw_arrays)
    if actual_npz_sha != manifest.dataset_npz_sha256:
        raise ValueError("dataset.npz content hash mismatch against manifest.json")

    required_keys = (
        "coordinate_m",
        "values",
        "raw_counts",
        "valid_mask",
        "variance",
        "parameter_matrix",
    )
    missing_keys = [key for key in required_keys if key not in raw_arrays]
    if missing_keys:
        raise ValueError(f"dataset.npz missing required array(s): {missing_keys}")

    expected_shape = (manifest.sample_count, manifest.channel_count)
    for key in ("values", "raw_counts", "valid_mask", "variance"):
        if raw_arrays[key].shape != expected_shape:
            raise ValueError(f"{key} shape {raw_arrays[key].shape} != expected {expected_shape}")
    if raw_arrays["coordinate_m"].shape != (manifest.channel_count,):
        raise ValueError("coordinate_m shape mismatch against manifest channel_count")
    if raw_arrays["parameter_matrix"].shape != (
        manifest.sample_count,
        len(manifest.parameter_names),
    ):
        raise ValueError("parameter_matrix shape mismatch against manifest")

    if manifest.observation_kind == "array_pixels":
        if "coordinate_edges_m" not in raw_arrays:
            raise ValueError("array_pixels dataset.npz must contain coordinate_edges_m")
        if raw_arrays["coordinate_edges_m"].shape != (manifest.channel_count + 1,):
            raise ValueError("coordinate_edges_m shape mismatch against channel_count + 1")
        for forbidden in ("time_bin_edges_s", "live_time_s", "acquired_windows"):
            if forbidden in raw_arrays:
                raise ValueError(f"array_pixels dataset.npz must not contain {forbidden}")
    else:
        if "coordinate_edges_m" in raw_arrays:
            raise ValueError("sr430_scan_bins dataset.npz must not contain coordinate_edges_m")
        for req_sr in ("time_bin_edges_s", "live_time_s", "acquired_windows"):
            if req_sr not in raw_arrays:
                raise ValueError(f"sr430_scan_bins dataset.npz must contain {req_sr}")
        tb_arr = raw_arrays["time_bin_edges_s"]
        if tb_arr.ndim != 1 or tb_arr.size < 2:
            raise ValueError("time_bin_edges_s must be a 1-D array with at least 2 edges")
        if raw_arrays["live_time_s"].shape != (manifest.channel_count,):
            raise ValueError("live_time_s shape mismatch against channel_count")
        acq_arr = raw_arrays["acquired_windows"]
        if (
            acq_arr.ndim != 1
            or acq_arr.shape != (manifest.channel_count,)
            or not np.issubdtype(acq_arr.dtype, np.integer)
            or np.any(acq_arr <= 0)
        ):
            raise ValueError("acquired_windows must be a 1-D positive integer array")

    expected_param_mat = np.asarray(
        [
            [float(sample.parameters[name]) for name in manifest.parameter_names]
            for sample in manifest.samples
        ],
        dtype=np.float64,
    )
    if not np.allclose(raw_arrays["parameter_matrix"], expected_param_mat, rtol=1e-15, atol=0.0):
        raise ValueError("parameter_matrix does not match manifest sample parameters")

    for idx, sample in enumerate(manifest.samples):
        actual_payload = observation_payload_digest(
            raw_arrays["values"][idx],
            raw_arrays["raw_counts"][idx],
            raw_arrays["valid_mask"][idx],
            raw_arrays["variance"][idx],
        )
        if actual_payload != sample.observation_payload_digest:
            raise ValueError(
                f"sample {sample.condition_id!r} observation_payload_digest mismatch against arrays"
            )

    for arr in raw_arrays.values():
        arr.setflags(write=False)

    acquired_windows = (
        tuple(int(v) for v in raw_arrays["acquired_windows"].tolist())
        if "acquired_windows" in raw_arrays
        else None
    )
    return SyntheticSweepDataset(
        manifest=manifest,
        coordinate_m=raw_arrays["coordinate_m"],
        values=raw_arrays["values"],
        raw_counts=raw_arrays["raw_counts"],
        valid_mask=raw_arrays["valid_mask"],
        variance=raw_arrays["variance"],
        parameter_matrix=raw_arrays["parameter_matrix"],
        coordinate_edges_m=raw_arrays.get("coordinate_edges_m"),
        time_bin_edges_s=raw_arrays.get("time_bin_edges_s"),
        live_time_s=raw_arrays.get("live_time_s"),
        acquired_windows=acquired_windows,
    )
