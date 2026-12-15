"""Two-axis batch virtual experiment sweep with physical-state reuse & leakage guard (V08-E).

Sweeps two independent dimensions:
1. Physical plasma states (each identified by a unique ``physical_group_id``);
2. Virtual instrument configurations (:class:`VirtualInstrumentConfig`: FWHM, band,
   response curve, exposure, sampling, noise, instrument kind).

Guarantees:
- Each unique physical state is synthesized **exactly once** and reused across all
  instrument configurations (``physical_synthesis_count == len(physical_states)``);
- Every observation record carries BOTH ``physical_group_id`` + ``emergent_sha256`` AND
  ``instrument_config_id`` + ``instrument_config_sha256``;
- Dataset splits (``development``, ``validation``, ``blind_test``) are assigned strictly by
  ``physical_group_id`` so different instrument observations of the same plasma state can
  NEVER leak across training and independent test splits.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Annotated, Any, Literal

import numpy as np
from numpy.typing import NDArray
from pydantic import BeforeValidator, ConfigDict, Field

from arspectwin.datasets.leakage_audit import _max_relative_parameter_distance
from arspectwin.datasets.synthetic_sweep import _arrays_payload_digest
from arspectwin.instrument.virtual_twin import InstrumentCapabilityLevel, VirtualInstrumentConfig
from arspectwin.kinetics.transient_cr import TransientCRSolution
from arspectwin.schemas import AtomicSnapshot, DatasetRole, StrictModel
from arspectwin.simulate.virtual_observation import (
    observe_steady_spectrum_with_virtual_instrument,
    observe_transient_solution_with_virtual_instrument,
)
from arspectwin.spectra.contract_v2 import SpectrumV2

FloatArray = NDArray[np.float64]


def _no_bool(value: Any) -> Any:
    if isinstance(value, bool):
        raise ValueError("boolean values are not valid numeric sweep parameters")
    return value


_SWEEP_FLOAT = Annotated[float, BeforeValidator(_no_bool)]


class PhysicalSweepCondition(StrictModel):
    """One unique physical plasma state along axis 1 of a batch virtual experiment."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    physical_group_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    parameters: dict[str, _SWEEP_FLOAT] = Field(min_length=1)


class VirtualSweepRecord(StrictModel):
    """Metadata record for one ``(physical_state, virtual_instrument)`` observation."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    record_id: str = Field(min_length=1)
    physical_group_id: str = Field(min_length=1)
    emergent_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    instrument_config_id: str = Field(min_length=1)
    instrument_config_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    instrument_kind: str = Field(min_length=1)
    instrument_group_id: str | None = None
    capability_level: InstrumentCapabilityLevel
    split: DatasetRole
    physical_parameters: dict[str, _SWEEP_FLOAT]
    random_seed: int | None = Field(strict=True, default=None)
    observation_unit: str = Field(min_length=1)
    expected_payload_sha256: str | None = Field(default=None, pattern=r"^sha256:[0-9a-f]{64}$")
    sampled_payload_sha256: str | None = Field(default=None, pattern=r"^sha256:[0-9a-f]{64}$")


class VirtualSweepLeakageReport(StrictModel):
    """Independent leakage audit ensuring no physical state crosses dataset splits."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    passed: bool
    group_overlap_pairs: tuple[str, ...]
    emergent_hash_overlap_pairs: tuple[str, ...]
    counts_by_split: dict[str, int]
    observation_overlap_pairs: tuple[str, ...] = ()
    near_duplicate_pairs: tuple[str, ...] = ()
    inconsistent_group_ids: tuple[str, ...] = ()
    empty_development: bool = False
    requires_development: bool = True


@dataclass(frozen=True)
class TransientSweepSource:
    """Bound trajectory and atomic model reused across gated acquisitions."""

    solution: TransientCRSolution
    atomic: AtomicSnapshot
    intrinsic_gaussian_sigma_m: float = 2e-12
    intrinsic_lorentz_hwhm_m: float = 0.0

    @property
    def source_sha256(self) -> str:
        trajectory = _arrays_payload_digest({
            "time_s": self.solution.time_s, "populations_m3": self.solution.populations_m3,
            "profile_and_path_m": np.asarray([
                self.intrinsic_gaussian_sigma_m, self.intrinsic_lorentz_hwhm_m,
                self.solution.line_of_sight_m,
            ]),
        })
        digest = hashlib.sha256(self.atomic.model_dump_json().encode("utf-8"))
        digest.update(trajectory.encode("ascii"))
        digest.update("\0".join(self.solution.state_ids).encode("utf-8"))
        return f"sha256:{digest.hexdigest()}"


VirtualSweepSynthesis = Callable[[PhysicalSweepCondition], SpectrumV2 | TransientSweepSource]


@dataclass(frozen=True)
class VirtualExperimentSweepResult:
    """In-memory batch result containing records, aligned observation arrays, and leakage audit."""

    dataset_id: str
    physical_synthesis_count: int
    instrument_config_count: int
    total_observations: int
    records: tuple[VirtualSweepRecord, ...]
    observation_axes_m: tuple[FloatArray, ...]
    expected_observations: tuple[FloatArray, ...]
    sampled_observations: tuple[FloatArray | None, ...]
    leakage_audit: VirtualSweepLeakageReport
    time_bin_edges_s: tuple[FloatArray | None, ...] = ()
    evidence_level: Literal["E3"] = "E3"
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False


def assign_physical_group_splits(
    group_ids: tuple[str, ...],
    *,
    split_ratios: tuple[float, float, float] = (0.6, 0.2, 0.2),
    split_seed: int = 20261214,
) -> dict[str, DatasetRole]:
    """Deterministically assign unique physical groups to development/validation/blind_test."""
    unique = tuple(dict.fromkeys(group_ids))
    if not unique:
        raise ValueError("at least one physical_group_id is required")
    r_dev, r_val, r_test = split_ratios
    if any(r < 0.0 for r in split_ratios) or not np.isclose(r_dev + r_val + r_test, 1.0):
        raise ValueError("split_ratios must be nonnegative and sum to 1.0")

    rng = np.random.default_rng(split_seed)
    order = rng.permutation(len(unique)).tolist()
    n = len(unique)
    roles = (DatasetRole.DEVELOPMENT, DatasetRole.VALIDATION, DatasetRole.BLIND_TEST)
    nonzero_roles = [role for role, ratio in zip(roles, split_ratios, strict=True) if ratio > 0.0]
    if not nonzero_roles:
        raise ValueError("at least one split ratio must be strictly positive")
    counts = [int(math.floor(n * r)) for r in split_ratios]
    rem = n - sum(counts)
    # Assign remainder to largest fractional parts among strictly positive ratios
    fracs = sorted(
        [(n * r - counts[i], i) for i, r in enumerate(split_ratios) if r > 0.0],
        reverse=True,
    )
    for _, idx_r in fracs[:rem]:
        counts[idx_r] += 1
    assignments: dict[str, DatasetRole] = {}
    cursor = 0
    for role, cnt in zip(roles, counts, strict=True):
        for idx in order[cursor : cursor + cnt]:
            assignments[unique[idx]] = role
        cursor += cnt
    return assignments


def audit_virtual_sweep_leakage(
    records: tuple[VirtualSweepRecord, ...], *, near_duplicate_rel_tol: float = 1e-9,
    require_development: bool = True,
) -> VirtualSweepLeakageReport:
    """Verify source, parameter and observed-array independence across splits."""
    if not math.isfinite(near_duplicate_rel_tol) or near_duplicate_rel_tol < 0:
        raise ValueError("near_duplicate_rel_tol must be finite and nonnegative")
    by_group: dict[str, set[str]] = {}
    by_hash: dict[str, set[str]] = {}
    by_observation: dict[str, set[str]] = {}
    representatives: dict[str, VirtualSweepRecord] = {}
    inconsistent: set[str] = set()
    counts: dict[str, int] = {}
    for rec in records:
        sp = rec.split.value
        counts[sp] = counts.get(sp, 0) + 1
        by_group.setdefault(rec.physical_group_id, set()).add(sp)
        by_hash.setdefault(rec.emergent_sha256, set()).add(sp)
        for digest in (rec.expected_payload_sha256, rec.sampled_payload_sha256):
            if digest is not None:
                by_observation.setdefault(digest, set()).add(sp)
        initial = representatives.setdefault(rec.physical_group_id, rec)
        if (
            initial.physical_parameters != rec.physical_parameters
            or initial.emergent_sha256 != rec.emergent_sha256
        ):
            inconsistent.add(rec.physical_group_id)

    grp_overlaps = tuple(
        f"{gid}:{','.join(sorted(splits))}"
        for gid, splits in sorted(by_group.items())
        if len(splits) > 1
    )
    hash_overlaps = tuple(
        f"{h[:19]}:{','.join(sorted(splits))}"
        for h, splits in sorted(by_hash.items())
        if len(splits) > 1
    )
    observation_overlaps = tuple(
        f"{digest}:{','.join(sorted(splits))}"
        for digest, splits in sorted(by_observation.items()) if len(splits) > 1
    )
    unique = sorted(representatives.values(), key=lambda rec: rec.physical_group_id)
    near_duplicates = tuple(
        f"{a.physical_group_id}:{b.physical_group_id}"
        for idx, a in enumerate(unique) for b in unique[idx + 1:]
        if a.split != b.split and a.physical_parameters.keys() == b.physical_parameters.keys()
        and _max_relative_parameter_distance(
            a.physical_parameters, b.physical_parameters, tuple(a.physical_parameters),
        ) <= near_duplicate_rel_tol
    )
    empty_development = not counts.get(DatasetRole.DEVELOPMENT.value, 0)
    return VirtualSweepLeakageReport(
        passed=bool(records) and not any((
            grp_overlaps, hash_overlaps, observation_overlaps, near_duplicates, inconsistent,
            require_development and empty_development,
        )),
        group_overlap_pairs=grp_overlaps,
        emergent_hash_overlap_pairs=hash_overlaps,
        counts_by_split=counts,
        observation_overlap_pairs=observation_overlaps,
        near_duplicate_pairs=near_duplicates,
        inconsistent_group_ids=tuple(sorted(inconsistent)),
        empty_development=empty_development,
        requires_development=require_development,
    )


def virtual_observation_payload_sha256(
    axis_m: FloatArray, values: FloatArray, edges_s: FloatArray | None,
) -> str:
    arrays = {"wavelength_m": axis_m, "observation": values}
    if edges_s is not None:
        arrays["time_bin_edges_s"] = edges_s
    return _arrays_payload_digest(arrays)


def run_two_axis_virtual_sweep(
    *,
    dataset_id: str,
    physical_conditions: tuple[PhysicalSweepCondition, ...],
    instrument_configs: tuple[VirtualInstrumentConfig, ...],
    synthesize_physical_spectrum: VirtualSweepSynthesis,
    split_ratios: tuple[float, float, float] = (0.6, 0.2, 0.2),
    split_seed: int = 20261214,
    base_noise_seed: int | None = None,
    instrument_groups: Mapping[str, str] | None = None,
    near_duplicate_rel_tol: float = 1e-9,
    cohort_role: DatasetRole | None = None,
) -> VirtualExperimentSweepResult:
    """Execute a two-axis (physics x virtual instruments) sweep with strict source reuse.

    ``synthesize_physical_spectrum`` is invoked exactly once per unique
    ``physical_group_id``. The resulting steady spectrum or transient trajectory is reused
    across ``instrument_configs``.
    """
    if not physical_conditions:
        raise ValueError("physical_conditions must be non-empty")
    if not instrument_configs:
        raise ValueError("instrument_configs must be non-empty")
    group_ids = tuple(c.physical_group_id for c in physical_conditions)
    if len(group_ids) != len(set(group_ids)):
        raise ValueError("physical_conditions must have unique physical_group_id values")
    cfg_ids = tuple(cfg.config_id for cfg in instrument_configs)
    if len(cfg_ids) != len(set(cfg_ids)):
        raise ValueError("instrument_configs must have unique config_id values")
    groups = {key: key for key in cfg_ids} if instrument_groups is None else instrument_groups
    if set(groups) != set(cfg_ids) or any(not val.strip() for val in groups.values()):
        raise ValueError("instrument_groups must assign every instrument config to one group")

    splits = (
        assign_physical_group_splits(group_ids, split_ratios=split_ratios, split_seed=split_seed)
        if cohort_role is None else dict.fromkeys(group_ids, cohort_role)
    )

    records: list[VirtualSweepRecord] = []
    axes: list[FloatArray] = []
    expected_list: list[FloatArray] = []
    sampled_list: list[FloatArray | None] = []
    time_edges: list[FloatArray | None] = []
    synthesis_count = 0

    for p_idx, cond in enumerate(physical_conditions):
        emergent = synthesize_physical_spectrum(cond)
        transient_sha = None
        if isinstance(emergent, TransientSweepSource):
            transient_sha = emergent.source_sha256
        synthesis_count += 1
        split_role = splits[cond.physical_group_id]

        for i_idx, cfg in enumerate(instrument_configs):
            seed = (
                None
                if base_noise_seed is None
                else int(base_noise_seed + p_idx * len(instrument_configs) + i_idx)
            )
            if isinstance(emergent, TransientSweepSource):
                obs = observe_transient_solution_with_virtual_instrument(
                    emergent.solution, emergent.atomic, config=cfg, random_seed=seed,
                    line_of_sight_m=emergent.solution.line_of_sight_m,
                    intrinsic_gaussian_sigma_m=emergent.intrinsic_gaussian_sigma_m,
                    intrinsic_lorentz_hwhm_m=emergent.intrinsic_lorentz_hwhm_m,
                )
            else:
                obs = observe_steady_spectrum_with_virtual_instrument(
                    emergent, cfg, random_seed=seed,
                )
            scan = obs.native_transient_sr430
            edges_s = scan.time_bin_edges_s if scan is not None else None
            expected_payload = virtual_observation_payload_sha256(
                obs.observation_axis_m, obs.expected_observation, edges_s,
            )
            sampled_payload = None if obs.sampled_observation is None else (
                virtual_observation_payload_sha256(obs.observation_axis_m, obs.sampled_observation,
                                                   edges_s)
            )
            records.append(
                VirtualSweepRecord(
                    record_id=f"{cond.physical_group_id}__{cfg.config_id}",
                    physical_group_id=cond.physical_group_id,
                    emergent_sha256=transient_sha or obs.source_spectrum_sha256,
                    instrument_config_id=cfg.config_id,
                    instrument_config_sha256=cfg.config_sha256,
                    instrument_kind=cfg.kind,
                    instrument_group_id=groups[cfg.config_id],
                    capability_level=obs.output_capability,
                    split=split_role,
                    physical_parameters=dict(cond.parameters),
                    random_seed=seed,
                    observation_unit=obs.observation_unit,
                    expected_payload_sha256=expected_payload,
                    sampled_payload_sha256=sampled_payload,
                )
            )
            axes.append(obs.observation_axis_m)
            expected_list.append(obs.expected_observation)
            sampled_list.append(obs.sampled_observation)
            time_edges.append(edges_s)

    rec_tuple = tuple(records)
    leakage = audit_virtual_sweep_leakage(
        rec_tuple, near_duplicate_rel_tol=near_duplicate_rel_tol,
        require_development=cohort_role in (None, DatasetRole.DEVELOPMENT),
    )
    return VirtualExperimentSweepResult(
        dataset_id=dataset_id,
        physical_synthesis_count=synthesis_count,
        instrument_config_count=len(instrument_configs),
        total_observations=len(rec_tuple),
        records=rec_tuple,
        observation_axes_m=tuple(axes),
        expected_observations=tuple(expected_list),
        sampled_observations=tuple(sampled_list),
        leakage_audit=leakage,
        time_bin_edges_s=tuple(time_edges),
    )


__all__ = [
    "PhysicalSweepCondition",
    "TransientSweepSource",
    "VirtualExperimentSweepResult",
    "VirtualSweepLeakageReport",
    "VirtualSweepRecord",
    "assign_physical_group_splits",
    "audit_virtual_sweep_leakage",
    "run_two_axis_virtual_sweep",
]
