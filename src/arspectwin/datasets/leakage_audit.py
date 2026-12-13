"""Physical-group holdout verification and cross-split data leakage audit (V06-09).

Independently audits a ``SyntheticSweepDataset`` (or its manifest) for leakage and
holdout integrity checks:
1. ``group_id_overlap``: zero shared ``physical_group_id`` across splits.
2. ``emergent_spectrum_overlap``: zero shared ``emergent_sha256`` across splits.
3. ``parameter_duplicate_overlap``: zero exact or near-duplicate physical parameter vectors
   across splits within ``near_duplicate_rel_tol``.
4. ``observation_digest_overlap``: zero shared ``observation_digest`` or observed-array
   ``observation_payload_digest`` (recomputed from live arrays when available) across splits.
5. ``intra_group_parameter_mismatch`` & ``empty_development_split``: structural split checks.
6. ``holdout_parameter_coverage``: reports per-split parameter bounds and flags whether
   validation / blind-test groups lie inside (interpolation) or outside (extrapolation)
   development bounds.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from arspectwin.datasets.synthetic_sweep import (
    SyntheticSampleRecord,
    SyntheticSweepDataset,
    SyntheticSweepManifest,
    observation_payload_digest,
)
from arspectwin.schemas import DatasetRole

LeakageKind = Literal[
    "group_id_overlap",
    "emergent_spectrum_overlap",
    "parameter_duplicate_overlap",
    "observation_digest_overlap",
    "intra_group_parameter_mismatch",
    "empty_development_split",
]


@dataclass(frozen=True)
class LeakageViolation:
    """One concrete cross-split data leakage or split-integrity finding."""

    kind: LeakageKind
    split_a: DatasetRole
    split_b: DatasetRole
    sample_a: str
    sample_b: str
    detail: str


@dataclass(frozen=True)
class SplitHoldoutCoverage:
    """Parameter min/max range and extrapolation status for one split."""

    split: DatasetRole
    sample_count: int
    group_count: int
    parameter_bounds: dict[str, tuple[float, float]]
    extrapolated_parameters: tuple[str, ...]


@dataclass(frozen=True)
class LeakageAuditReport:
    """Structured outcome of independent cross-split leakage & holdout checks."""

    dataset_id: str
    passed: bool
    near_duplicate_rel_tol: float
    violations: tuple[LeakageViolation, ...]
    coverage_by_split: dict[DatasetRole, SplitHoldoutCoverage]
    summary_note: str


def _max_relative_parameter_distance(
    params_a: dict[str, float],
    params_b: dict[str, float],
    names: tuple[str, ...],
) -> float:
    max_dist = 0.0
    for name in names:
        a = float(params_a[name])
        b = float(params_b[name])
        if not (math.isfinite(a) and math.isfinite(b)):
            raise ValueError(f"non-finite parameter value for {name!r} in leakage audit")
        denom = max(abs(a), abs(b), 1e-30)
        dist = abs(a - b) / denom
        if dist > max_dist:
            max_dist = dist
    return max_dist


def _param_key(params: dict[str, float], names: tuple[str, ...]) -> tuple[float, ...]:
    out: list[float] = []
    for name in names:
        val = float(params[name])
        if not math.isfinite(val):
            raise ValueError(f"non-finite parameter value for {name!r} in leakage audit")
        out.append(val)
    return tuple(out)


def audit_synthetic_dataset_leakage(
    dataset: SyntheticSweepDataset | SyntheticSweepManifest,
    *,
    near_duplicate_rel_tol: float = 1e-9,
) -> LeakageAuditReport:
    """Run independent cross-split leakage and holdout-coverage checks on a sweep dataset."""
    if not math.isfinite(near_duplicate_rel_tol) or near_duplicate_rel_tol < 0.0:
        raise ValueError("near_duplicate_rel_tol must be finite and nonnegative")

    if isinstance(dataset, SyntheticSweepDataset):
        live_dataset: SyntheticSweepDataset | None = dataset
        manifest: SyntheticSweepManifest = dataset.manifest
    else:
        live_dataset = None
        manifest = dataset
    samples = manifest.samples
    names = manifest.parameter_names
    violations: list[LeakageViolation] = []

    # Recompute observed-array payload digests directly from live arrays when available.
    live_payload_digests: dict[str, str] = {}
    if live_dataset is not None:
        for arr_name, arr in (
            ("values", live_dataset.values),
            ("raw_counts", live_dataset.raw_counts),
            ("valid_mask", live_dataset.valid_mask),
            ("variance", live_dataset.variance),
        ):
            if arr.ndim != 2 or arr.shape[0] != len(samples):
                raise ValueError(f"dataset.{arr_name} row count does not match manifest.samples")
        for idx, sample in enumerate(samples):
            live_payload_digests[sample.condition_id] = observation_payload_digest(
                live_dataset.values[idx],
                live_dataset.raw_counts[idx],
                live_dataset.valid_mask[idx],
                live_dataset.variance[idx],
            )
    else:
        for sample in samples:
            live_payload_digests[sample.condition_id] = sample.observation_payload_digest

    by_split: dict[DatasetRole, list[SyntheticSampleRecord]] = {
        role: [] for role in DatasetRole
    }
    group_ref: dict[str, tuple[SyntheticSampleRecord, tuple[float, ...]]] = {}
    for sample in samples:
        key_vec = _param_key(sample.parameters, names)
        prev = group_ref.get(sample.physical_group_id)
        if prev is None:
            group_ref[sample.physical_group_id] = (sample, key_vec)
        elif prev[1] != key_vec:
            violations.append(
                LeakageViolation(
                    kind="intra_group_parameter_mismatch",
                    split_a=prev[0].split,
                    split_b=sample.split,
                    sample_a=prev[0].condition_id,
                    sample_b=sample.condition_id,
                    detail=(
                        f"physical_group_id={sample.physical_group_id!r} has inconsistent "
                        "parameters across samples"
                    ),
                )
            )
        by_split[sample.split].append(sample)

    if not by_split[DatasetRole.DEVELOPMENT]:
        for holdout_role in (DatasetRole.VALIDATION, DatasetRole.BLIND_TEST):
            if by_split[holdout_role]:
                first = by_split[holdout_role][0]
                violations.append(
                    LeakageViolation(
                        kind="empty_development_split",
                        split_a=DatasetRole.DEVELOPMENT,
                        split_b=holdout_role,
                        sample_a="<empty>",
                        sample_b=first.condition_id,
                        detail=(
                            f"development split is empty while {holdout_role.value} has "
                            f"{len(by_split[holdout_role])} sample(s)"
                        ),
                    )
                )

    # Cross-split overlap checks on group ID, emergent digest, observation digests, and parameters.
    roles = tuple(DatasetRole)
    for i, role_a in enumerate(roles):
        for role_b in roles[i + 1 :]:
            list_a = by_split[role_a]
            list_b = by_split[role_b]
            if not list_a or not list_b:
                continue

            groups_a = {s.physical_group_id: s.condition_id for s in list_a}
            for s_b in list_b:
                if s_b.physical_group_id in groups_a:
                    violations.append(
                        LeakageViolation(
                            kind="group_id_overlap",
                            split_a=role_a,
                            split_b=role_b,
                            sample_a=groups_a[s_b.physical_group_id],
                            sample_b=s_b.condition_id,
                            detail=f"shared physical_group_id={s_b.physical_group_id!r}",
                        )
                    )

            spec_a = {s.emergent_sha256: s.condition_id for s in list_a}
            for s_b in list_b:
                if s_b.emergent_sha256 in spec_a:
                    violations.append(
                        LeakageViolation(
                            kind="emergent_spectrum_overlap",
                            split_a=role_a,
                            split_b=role_b,
                            sample_a=spec_a[s_b.emergent_sha256],
                            sample_b=s_b.condition_id,
                            detail=f"shared emergent_sha256={s_b.emergent_sha256}",
                        )
                    )

            obs_a = {s.observation_digest: s.condition_id for s in list_a}
            payload_a = {live_payload_digests[s.condition_id]: s.condition_id for s in list_a}
            for s_b in list_b:
                if s_b.observation_digest in obs_a:
                    violations.append(
                        LeakageViolation(
                            kind="observation_digest_overlap",
                            split_a=role_a,
                            split_b=role_b,
                            sample_a=obs_a[s_b.observation_digest],
                            sample_b=s_b.condition_id,
                            detail=f"shared observation_digest={s_b.observation_digest}",
                        )
                    )
                else:
                    p_dig = live_payload_digests[s_b.condition_id]
                    if p_dig in payload_a:
                        violations.append(
                            LeakageViolation(
                                kind="observation_digest_overlap",
                                split_a=role_a,
                                split_b=role_b,
                                sample_a=payload_a[p_dig],
                                sample_b=s_b.condition_id,
                                detail=f"shared observation_payload_digest={p_dig}",
                            )
                        )

            # Deduplicate by (physical_group_id, parameter_vector) so tampered intra-group
            # parameter values cannot mask a cross-split duplicate.
            unique_a = {(s.physical_group_id, _param_key(s.parameters, names)): s for s in list_a}
            unique_b = {(s.physical_group_id, _param_key(s.parameters, names)): s for s in list_b}
            for s_a in unique_a.values():
                for s_b in unique_b.values():
                    dist = _max_relative_parameter_distance(
                        s_a.parameters, s_b.parameters, names
                    )
                    if dist <= near_duplicate_rel_tol:
                        violations.append(
                            LeakageViolation(
                                kind="parameter_duplicate_overlap",
                                split_a=role_a,
                                split_b=role_b,
                                sample_a=s_a.condition_id,
                                sample_b=s_b.condition_id,
                                detail=(
                                    f"cross-split physical parameter distance {dist:.3e} <= "
                                    f"tol {near_duplicate_rel_tol:.3e}"
                                ),
                            )
                        )

    # Parameter bounds per split and extrapolation flags relative to development.
    dev_bounds: dict[str, tuple[float, float]] = {}
    if by_split[DatasetRole.DEVELOPMENT]:
        for name in names:
            vals = [float(s.parameters[name]) for s in by_split[DatasetRole.DEVELOPMENT]]
            dev_bounds[name] = (min(vals), max(vals))

    coverage: dict[DatasetRole, SplitHoldoutCoverage] = {}
    for role in roles:
        rows = by_split[role]
        bounds: dict[str, tuple[float, float]] = {}
        extrap: list[str] = []
        if rows:
            for name in names:
                vals = [float(s.parameters[name]) for s in rows]
                lo, hi = min(vals), max(vals)
                bounds[name] = (lo, hi)
                if role is not DatasetRole.DEVELOPMENT and name in dev_bounds:
                    dev_lo, dev_hi = dev_bounds[name]
                    if lo < dev_lo or hi > dev_hi:
                        extrap.append(name)
        coverage[role] = SplitHoldoutCoverage(
            split=role,
            sample_count=len(rows),
            group_count=len({s.physical_group_id for s in rows}),
            parameter_bounds=bounds,
            extrapolated_parameters=tuple(extrap),
        )

    passed = len(violations) == 0
    note = (
        f"Leakage audit PASSED across {manifest.group_count} physical groups "
        f"({manifest.sample_count} samples)."
        if passed
        else f"Leakage audit FAILED with {len(violations)} violation(s)."
    )
    return LeakageAuditReport(
        dataset_id=manifest.dataset_id,
        passed=passed,
        near_duplicate_rel_tol=near_duplicate_rel_tol,
        violations=tuple(violations),
        coverage_by_split=coverage,
        summary_note=note,
    )
