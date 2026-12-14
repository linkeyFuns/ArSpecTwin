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

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any, Literal

import numpy as np
from numpy.typing import NDArray
from pydantic import BeforeValidator, ConfigDict, Field

from arspectwin.instrument.virtual_twin import InstrumentCapabilityLevel, VirtualInstrumentConfig
from arspectwin.schemas import DatasetRole, StrictModel
from arspectwin.simulate.virtual_observation import observe_steady_spectrum_with_virtual_instrument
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
    capability_level: InstrumentCapabilityLevel
    split: DatasetRole
    physical_parameters: dict[str, _SWEEP_FLOAT]
    random_seed: int | None = Field(strict=True, default=None)
    observation_unit: str = Field(min_length=1)


class VirtualSweepLeakageReport(StrictModel):
    """Independent leakage audit ensuring no physical state crosses dataset splits."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    passed: bool
    group_overlap_pairs: tuple[str, ...]
    emergent_hash_overlap_pairs: tuple[str, ...]
    counts_by_split: dict[str, int]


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
    records: tuple[VirtualSweepRecord, ...],
) -> VirtualSweepLeakageReport:
    """Verify zero cross-split overlap of physical_group_id or emergent_sha256."""
    by_group: dict[str, set[str]] = {}
    by_hash: dict[str, set[str]] = {}
    counts: dict[str, int] = {}
    for rec in records:
        sp = rec.split.value
        counts[sp] = counts.get(sp, 0) + 1
        by_group.setdefault(rec.physical_group_id, set()).add(sp)
        by_hash.setdefault(rec.emergent_sha256, set()).add(sp)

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
    return VirtualSweepLeakageReport(
        passed=len(grp_overlaps) == 0 and len(hash_overlaps) == 0,
        group_overlap_pairs=grp_overlaps,
        emergent_hash_overlap_pairs=hash_overlaps,
        counts_by_split=counts,
    )


def run_two_axis_virtual_sweep(
    *,
    dataset_id: str,
    physical_conditions: tuple[PhysicalSweepCondition, ...],
    instrument_configs: tuple[VirtualInstrumentConfig, ...],
    synthesize_physical_spectrum: Callable[[PhysicalSweepCondition], SpectrumV2],
    split_ratios: tuple[float, float, float] = (0.6, 0.2, 0.2),
    split_seed: int = 20261214,
    base_noise_seed: int | None = None,
) -> VirtualExperimentSweepResult:
    """Execute a two-axis (physics x virtual instruments) sweep with strict source reuse.

    ``synthesize_physical_spectrum`` is invoked exactly once per unique
    ``physical_group_id``; every resulting ``SpectrumV2`` is then observed through all
    ``instrument_configs`` without recomputing plasma physics.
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

    splits = assign_physical_group_splits(
        group_ids, split_ratios=split_ratios, split_seed=split_seed
    )

    records: list[VirtualSweepRecord] = []
    axes: list[FloatArray] = []
    expected_list: list[FloatArray] = []
    sampled_list: list[FloatArray | None] = []
    synthesis_count = 0

    for p_idx, cond in enumerate(physical_conditions):
        emergent = synthesize_physical_spectrum(cond)
        synthesis_count += 1
        split_role = splits[cond.physical_group_id]

        for i_idx, cfg in enumerate(instrument_configs):
            seed = (
                None
                if base_noise_seed is None
                else int(base_noise_seed + p_idx * len(instrument_configs) + i_idx)
            )
            obs = observe_steady_spectrum_with_virtual_instrument(
                emergent, cfg, random_seed=seed
            )
            records.append(
                VirtualSweepRecord(
                    record_id=f"{cond.physical_group_id}__{cfg.config_id}",
                    physical_group_id=cond.physical_group_id,
                    emergent_sha256=obs.source_spectrum_sha256,
                    instrument_config_id=cfg.config_id,
                    instrument_config_sha256=cfg.config_sha256,
                    instrument_kind=cfg.kind,
                    capability_level=obs.output_capability,
                    split=split_role,
                    physical_parameters=dict(cond.parameters),
                    random_seed=seed,
                    observation_unit=obs.observation_unit,
                )
            )
            axes.append(obs.observation_axis_m)
            expected_list.append(obs.expected_observation)
            sampled_list.append(obs.sampled_observation)

    rec_tuple = tuple(records)
    leakage = audit_virtual_sweep_leakage(rec_tuple)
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
    )


__all__ = [
    "PhysicalSweepCondition",
    "VirtualExperimentSweepResult",
    "VirtualSweepLeakageReport",
    "VirtualSweepRecord",
    "assign_physical_group_splits",
    "audit_virtual_sweep_leakage",
    "run_two_axis_virtual_sweep",
]
