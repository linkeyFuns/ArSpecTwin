"""Multi-window and multi-band joint diagnosis on the unified inference stack.

A joint collection keeps every member observation, exposure window, band label,
pixel coordinate/edges, valid mask, instrument hash and noise identity intact.
For fitting, valid channels are mapped to a transparent internal channel-index
observation consumed by the existing ``BoundInferenceProblem`` solver. All
evidence remains synthetic E3; overlapping exposure windows are never treated as
independent observations by default.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

import numpy as np
from numpy.typing import NDArray

from arspectwin.atomic_io import replace_with_retry
from arspectwin.identifiability.scene_identifiability import (
    LocalIdentifiabilityReport,
    analyze_local_identifiability,
)
from arspectwin.infer.mismatch_diagnostics import (
    DiagnosticReliabilityAssessment,
    assess_diagnostic_reliability,
)
from arspectwin.infer.uncertainty import UncertaintyBudgetReport, build_uncertainty_budget
from arspectwin.infer.unified_problem import (
    BoundInferenceProblem,
    DiagnosticObservation,
    ForwardModelIdentity,
    InferenceProblem,
    InferenceResult,
    ParameterSpec,
    solve_inference_problem,
)
from arspectwin.simulate.coupled_cr_experiment import (
    COUPLED_CR_PARAMETER_CONTRACT,
    CoupledCRExperimentSpec,
    _validate_parameter_specs,
    coupled_cr_experiment_identity,
    evaluate_coupled_cr_experiment,
    validate_coupled_cr_observation_binding,
)
from arspectwin.simulate.coupled_cr_forward import _canonical_sha256
from arspectwin.simulate.coupled_cr_inversion import (
    _INVERSE_CRIME_NOTICE,
    CoupledCRInversionReport,
    solve_coupled_cr_inversion,
)

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]
ValidationScope = Literal["same_model_synthetic_cycle", "independent_condition_test"]


@dataclass(frozen=True)
class JointObservationMember:
    member_id: str
    spec: CoupledCRExperimentSpec
    observation: DiagnosticObservation
    band_label: str = "full"

    @property
    def window_s(self) -> tuple[float, float] | None:
        if self.spec.mode != "transient":
            return None
        window = self.spec.exposures[0]
        return (float(window.start_s), float(window.end_s))

    @property
    def physical_wavelength_range_m(self) -> tuple[float, float]:
        edges = self.observation.coordinate_edges_m
        if edges is None:
            return (
                float(self.observation.coordinate_m[0]),
                float(self.observation.coordinate_m[-1]),
            )
        return (float(edges[0]), float(edges[-1]))

    @property
    def acquisition_event(self) -> dict[str, Any]:
        return {
            "member_id": self.member_id,
            "band_label": self.band_label,
            "window_s": self.window_s,
            "wavelength_medium": self.observation.wavelength_medium.value,
            "physical_wavelength_range_m": list(self.physical_wavelength_range_m),
            "instrument_config_sha256": self.observation.instrument_config_sha256,
            "observation_digest": self.observation.digest(),
        }

    @property
    def noise_identity(self) -> dict[str, Any]:
        observation = self.observation
        return {
            "observation_id": observation.observation_id,
            "observation_digest": observation.digest(),
            "data_semantics": observation.data_semantics,
            "variance_present": observation.variance is not None,
            "covariance_present": observation.covariance is not None,
            "noise_model": observation.source_provenance.get("noise_model", ""),
            "noisy_seed": observation.source_provenance.get("noisy_seed", ""),
            "instrument_config_sha256": observation.instrument_config_sha256,
        }


def _observation_payload_digest(observation: DiagnosticObservation) -> str:
    """Digest observation content excluding observation_id to block ID-only reuse."""

    hasher = hashlib.sha256()
    meta = json.dumps(
        {
            "observation_kind": observation.observation_kind,
            "wavelength_medium": observation.wavelength_medium.value,
            "data_semantics": observation.data_semantics,
            "data_origin": observation.data_origin,
            "evidence_level": observation.evidence_level,
            "instrument_config_sha256": observation.instrument_config_sha256,
            "acquired_windows": observation.acquired_windows,
            "source_provenance": dict(sorted(observation.source_provenance.items())),
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    hasher.update(meta.encode("utf-8"))
    for label, arr in (
        ("coordinate_m", observation.coordinate_m),
        ("coordinate_edges_m", observation.coordinate_edges_m),
        ("values", observation.values),
        ("raw_counts", observation.raw_counts),
        ("variance", observation.variance),
        ("covariance", observation.covariance),
        ("time_bin_edges_s", observation.time_bin_edges_s),
        ("live_time_s", observation.live_time_s),
    ):
        hasher.update(label.encode("utf-8"))
        if arr is None:
            hasher.update(b"<none>")
        else:
            hasher.update(str(arr.shape).encode("utf-8"))
            hasher.update(str(arr.dtype).encode("utf-8"))
            hasher.update(np.ascontiguousarray(arr).tobytes())
    return "sha256:" + hasher.hexdigest()


@dataclass(frozen=True)
class CoupledCRJointObservationCollection:
    collection_id: str
    members: tuple[JointObservationMember, ...]
    allow_overlapping_windows: bool = False
    temporal_overlap_pairs: tuple[tuple[str, str], ...] = ()
    temporal_overlap_caveat: str = ""
    collection_sha256: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.collection_id, str) or not self.collection_id.strip():
            raise ValueError("joint collection_id is required")
        if not self.members:
            raise ValueError("joint observation collection requires at least one member")
        member_ids: set[str] = set()
        observation_ids: set[str] = set()
        observation_digests: set[str] = set()
        payload_digests: set[str] = set()
        media = set()
        covariance_flags = set()
        for member in self.members:
            if not isinstance(member, JointObservationMember):
                raise TypeError("joint members must be JointObservationMember objects")
            if not member.member_id.strip():
                raise ValueError("joint member_id is required")
            if member.member_id in member_ids:
                raise ValueError(f"duplicate joint member_id: {member.member_id}")
            member_ids.add(member.member_id)
            if not member.band_label.strip():
                raise ValueError("joint member band_label is required")
            validate_coupled_cr_observation_binding(member.spec, member.observation)
            if member.observation.variance is None and member.observation.covariance is None:
                raise ValueError("joint observation members require variance or covariance")
            if (
                member.observation.variance is not None
                and member.observation.covariance is not None
            ):
                cov_valid = member.observation.valid_covariance()
                if cov_valid is None:  # pragma: no cover - validated by observation contract
                    raise ValueError("joint member covariance is missing on valid channels")
                variance_valid = np.asarray(
                    member.observation.variance[member.observation.valid_mask],
                    dtype=np.float64,
                )
                if not np.allclose(
                    np.diag(cov_valid), variance_valid, rtol=1e-10, atol=1e-12
                ):
                    raise ValueError(
                        "joint member variance must match the covariance diagonal"
                    )
            covariance_flags.add(member.observation.covariance is not None)
            digest = member.observation.digest()
            if member.observation.observation_id in observation_ids:
                raise ValueError(
                    f"duplicate joint observation_id: {member.observation.observation_id}"
                )
            if digest in observation_digests:
                raise ValueError("duplicate joint observation payload")
            payload_digest = _observation_payload_digest(member.observation)
            if payload_digest in payload_digests:
                raise ValueError(
                    "duplicate joint observation payload (ID rename does not create a new "
                    "observation)"
                )
            observation_ids.add(member.observation.observation_id)
            observation_digests.add(digest)
            payload_digests.add(payload_digest)
            media.add(member.observation.wavelength_medium)
        if len(media) != 1:
            raise ValueError("joint members must share one wavelength medium")
        if len(covariance_flags) > 1:
            raise ValueError(
                "joint members must declare covariance consistently; mixed explicit and "
                "missing covariance blocks are unsupported"
            )
        overlaps: list[tuple[str, str]] = []
        members = list(self.members)
        for index, first in enumerate(members):
            first_window = first.window_s
            if first_window is None:
                continue
            for second in members[index + 1 :]:
                second_window = second.window_s
                if second_window is None:
                    continue
                if max(first_window[0], second_window[0]) < min(
                    first_window[1], second_window[1]
                ) - 1e-12:
                    overlaps.append((first.member_id, second.member_id))
        if overlaps and not self.allow_overlapping_windows:
            raise ValueError(
                "overlapping exposure windows are not independent observations; "
                "keep disjoint windows or set allow_overlapping_windows=True with an "
                "explicit dependency caveat"
            )
        caveat = ""
        if overlaps:
            caveat = (
                "Overlapping exposure windows share plasma time and are not automatically "
                "independent observations; interpret joint Fisher statistics with explicit "
                "noise-correlation assumptions."
            )
        noise_correlation_semantics = (
            "explicit_block_covariance_synthetic_only"
            if True in covariance_flags
            else "independent_diagonal_variance_synthetic_only"
        )
        payload = {
            "schema": "coupled-cr-joint-collection/1.1.0",
            "native_multi_observation_contract": True,
            "collection_id": self.collection_id,
            "members": [
                {
                    "member_id": member.member_id,
                    "band_label": member.band_label,
                    "window_s": member.window_s,
                    "spec_identity": coupled_cr_experiment_identity(member.spec).identity_sha256,
                    "observation": member.noise_identity,
                    "observation_payload_digest": _observation_payload_digest(
                        member.observation
                    ),
                    "acquisition_event": member.acquisition_event,
                    "valid_channel_count": int(
                        np.count_nonzero(member.observation.valid_mask)
                    ),
                }
                for member in self.members
            ],
            "wavelength_medium": self.members[0].observation.wavelength_medium.value,
            "noise_correlation_semantics": noise_correlation_semantics,
            "allow_overlapping_windows": self.allow_overlapping_windows,
            "temporal_overlap_pairs": [list(pair) for pair in overlaps],
            "temporal_overlap_statistical_limitation": (
                "same_plasma_time_dependence_not_represented_in_block_diagonal_covariance"
                if overlaps else "none"
            ),
        }
        object.__setattr__(self, "temporal_overlap_pairs", tuple(overlaps))
        object.__setattr__(self, "temporal_overlap_caveat", caveat)
        object.__setattr__(self, "collection_sha256", _canonical_sha256(payload))

    @property
    def member_by_id(self) -> dict[str, JointObservationMember]:
        return {member.member_id: member for member in self.members}


@dataclass(frozen=True)
class JointParameterBinding:
    spec: ParameterSpec
    member_ids: tuple[str, ...]
    target_name: str | None = None

    @property
    def resolved_target(self) -> str:
        return self.target_name if self.target_name is not None else self.spec.name


@dataclass(frozen=True)
class CoupledCRJointInversionReport:
    collection: CoupledCRJointObservationCollection
    bindings: tuple[JointParameterBinding, ...]
    observation: DiagnosticObservation
    problem: InferenceProblem
    result: InferenceResult
    identifiability: LocalIdentifiabilityReport
    reliability: DiagnosticReliabilityAssessment
    uncertainty_budget: UncertaintyBudgetReport
    confidence_intervals_1sigma_physical: dict[str, tuple[float, float]] | None
    validation_scope: ValidationScope
    accepted: bool
    inverse_crime_notice: str
    temporal_overlap_pairs: tuple[tuple[str, str], ...] = ()
    temporal_overlap_caveat: str = ""
    synthetic_test_only: Literal[True] = True
    evidence_level: Literal["E3"] = "E3"
    scientific_validation: Literal["not_validated"] = "not_validated"


@dataclass(frozen=True)
class JointDiagnosisComparison:
    joint_report: CoupledCRJointInversionReport
    single_reports: dict[str, CoupledCRInversionReport]
    rank_summary: dict[str, Any]
    recovery_summary: dict[str, Any]
    full_rank_improved_by_joint: bool
    identifiability_improved_by_joint: bool


def _validate_parameter_bindings(
    collection: CoupledCRJointObservationCollection,
    bindings: tuple[JointParameterBinding, ...],
) -> tuple[JointParameterBinding, ...]:
    if not bindings:
        raise ValueError("joint inversion requires at least one parameter binding")
    members = collection.member_by_id
    seen_names: set[str] = set()
    seen_targets: set[tuple[str, str]] = set()
    covered_members: set[str] = set()
    for binding in bindings:
        if not isinstance(binding, JointParameterBinding):
            raise TypeError("bindings must be JointParameterBinding objects")
        if binding.spec.name in seen_names:
            raise ValueError(f"duplicate joint parameter name: {binding.spec.name}")
        seen_names.add(binding.spec.name)
        target = binding.resolved_target
        if target not in COUPLED_CR_PARAMETER_CONTRACT:
            raise ValueError(f"unsupported coupled-CR experiment parameter: {target}")
        if (
            not binding.member_ids
            or len(set(binding.member_ids)) != len(binding.member_ids)
            or not set(binding.member_ids) <= set(members)
        ):
            raise ValueError(
                f"binding {binding.spec.name} references unknown or duplicate member IDs"
            )
        renamed = binding.spec.model_copy(update={"name": target})
        for member_id in binding.member_ids:
            member = members[member_id]
            _validate_parameter_specs(member.spec, (renamed,))
            key = (member_id, target)
            if key in seen_targets:
                raise ValueError(
                    f"multiple joint parameters target {target!r} for member {member_id!r}"
                )
            seen_targets.add(key)
            covered_members.add(member_id)
    missing = set(members) - covered_members
    if missing:
        raise ValueError(f"joint members without explicit parameter bindings: {sorted(missing)}")
    return tuple(bindings)


def _member_parameter_specs(
    collection: CoupledCRJointObservationCollection,
    bindings: tuple[JointParameterBinding, ...],
    member_id: str,
) -> tuple[ParameterSpec, ...]:
    member = collection.member_by_id[member_id]
    specs = tuple(
        binding.spec.model_copy(update={"name": binding.resolved_target})
        for binding in bindings
        if member_id in binding.member_ids
    )
    if not specs:
        raise ValueError(f"joint member {member_id!r} has no parameter binding")
    _validate_parameter_specs(member.spec, specs)
    return specs


def _member_physical_parameters(
    bindings: tuple[JointParameterBinding, ...],
    member_id: str,
    physical: dict[str, float],
) -> dict[str, float]:
    return {
        binding.resolved_target: float(physical[binding.spec.name])
        for binding in bindings
        if member_id in binding.member_ids
    }


def _channel_layout(
    collection: CoupledCRJointObservationCollection,
) -> tuple[dict[str, tuple[int, int]], int]:
    offsets: dict[str, tuple[int, int]] = {}
    start = 0
    for member in collection.members:
        count = int(np.count_nonzero(member.observation.valid_mask))
        if count <= 0:
            raise ValueError(f"joint member {member.member_id!r} has no valid channels")
        offsets[member.member_id] = (start, count)
        start += count
    return offsets, start


def _flatten_joint_observation(
    collection: CoupledCRJointObservationCollection,
) -> DiagnosticObservation:
    offsets, total = _channel_layout(collection)
    values_chunks: list[FloatArray] = []
    raw_chunks: list[FloatArray] = []
    variance_chunks: list[FloatArray] = []
    covariance_blocks: list[FloatArray] = []
    has_covariance = any(
        member.observation.covariance is not None for member in collection.members
    )
    members_meta: list[dict[str, Any]] = []
    for member in collection.members:
        observation = member.observation
        mask = observation.valid_mask
        values = np.asarray(observation.values[mask], dtype=np.float64)
        raw = (
            np.asarray(observation.raw_counts[mask], dtype=np.float64)
            if observation.raw_counts is not None else values.copy()
        )
        if observation.variance is not None:
            variance = np.asarray(observation.variance[mask], dtype=np.float64)
        elif observation.covariance is not None:
            cov = observation.valid_covariance()
            assert cov is not None
            variance = np.diag(cov).copy()
        else:  # pragma: no cover - validated at collection construction
            raise ValueError("joint member lacks noise variance")
        values_chunks.append(values)
        raw_chunks.append(raw)
        variance_chunks.append(variance)
        if has_covariance:
            if observation.covariance is not None:
                cov = observation.valid_covariance()
                assert cov is not None
                covariance_blocks.append(np.asarray(cov, dtype=np.float64))
            else:
                covariance_blocks.append(np.diag(variance))
        start, count = offsets[member.member_id]
        members_meta.append({
            "member_id": member.member_id,
            "observation_id": observation.observation_id,
            "band_label": member.band_label,
            "window_s": member.window_s,
            "offset": start,
            "valid_count": count,
            "noise_identity": member.noise_identity,
        })
    values = np.concatenate(values_chunks)
    raw = np.concatenate(raw_chunks)
    variance = np.concatenate(variance_chunks)
    coordinates = np.arange(1.0, total + 1.0, dtype=np.float64)
    edges = np.arange(0.5, total + 1.5, dtype=np.float64)
    covariance: FloatArray | None = None
    if has_covariance:
        covariance = np.zeros((total, total), dtype=np.float64)
        cursor = 0
        for block in covariance_blocks:
            size = int(block.shape[0])
            covariance[cursor : cursor + size, cursor : cursor + size] = block
            cursor += size
    instrument_sha = _canonical_sha256([
        {
            "member_id": member.member_id,
            "instrument_config_sha256": member.observation.instrument_config_sha256,
            "observation_digest": member.observation.digest(),
        }
        for member in collection.members
    ])
    provenance = {
        "observable": "joint_valid_pixel_channels",
        "representation": "channel_index_not_physical",
        "joint_collection_id": collection.collection_id,
        "collection_sha256": collection.collection_sha256,
        "member_order": json.dumps([member.member_id for member in collection.members]),
        "members": json.dumps(members_meta, sort_keys=True),
        "physical_vs_channel_index_mapping": json.dumps({
            "representation": "channel_index_not_physical",
            "members": [
                {
                    "member_id": member.member_id,
                    "offset": offsets[member.member_id][0],
                    "valid_count": offsets[member.member_id][1],
                    "band_label": member.band_label,
                    "window_s": member.window_s,
                    "physical_wavelength_range_m": list(
                        member.physical_wavelength_range_m
                    ),
                    "observation_id": member.observation.observation_id,
                }
                for member in collection.members
            ],
        }, sort_keys=True),
        "acquisition_events": json.dumps([
            member.acquisition_event for member in collection.members
        ], sort_keys=True),
        "noise_covariance_mode": "block_diagonal" if has_covariance else "diagonal",
        "noise_correlation_semantics": (
            "explicit_block_covariance_synthetic_only"
            if has_covariance
            else "independent_diagonal_variance_synthetic_only"
        ),
        "temporal_overlap_pairs": json.dumps(
            [list(pair) for pair in collection.temporal_overlap_pairs]
        ),
        "temporal_overlap_caveat": collection.temporal_overlap_caveat,
        "synthetic_test_only": "true",
        "inverse_crime_warning": "synthetic_recovery_only_not_experimental_validation",
    }
    return DiagnosticObservation(
        observation_id=f"joint:{collection.collection_id}",
        observation_kind="array_pixels",
        wavelength_medium=collection.members[0].observation.wavelength_medium,
        coordinate_m=coordinates,
        coordinate_edges_m=edges,
        values=values,
        raw_counts=raw,
        valid_mask=np.ones(total, dtype=np.bool_),
        saturated_mask=np.zeros(total, dtype=np.bool_),
        bad_channel_mask=np.zeros(total, dtype=np.bool_),
        variance=variance,
        covariance=covariance,
        data_semantics="raw_counts",
        data_origin="synthetic_simulation",
        evidence_level="E3",
        instrument_config_sha256=instrument_sha,
        source_provenance=provenance,
    )


def make_joint_forward_predictor(
    collection: CoupledCRJointObservationCollection,
    bindings: tuple[JointParameterBinding, ...],
) -> Callable[[dict[str, float]], FloatArray]:
    """Return a predictor stacking each member's valid expected-count channels."""

    validated = _validate_parameter_bindings(collection, bindings)

    def predict(physical: dict[str, float]) -> FloatArray:
        chunks: list[FloatArray] = []
        for member in collection.members:
            member_physical = _member_physical_parameters(
                validated, member.member_id, physical,
            )
            prediction = evaluate_coupled_cr_experiment(member.spec, member_physical)
            chunks.append(
                np.asarray(
                    prediction.expected_counts[member.observation.valid_mask],
                    dtype=np.float64,
                )
            )
        return np.concatenate(chunks)

    return predict


def make_joint_inference_problem(
    collection: CoupledCRJointObservationCollection,
    bindings: tuple[JointParameterBinding, ...],
    *,
    problem_id: str,
    additional_starts_physical: tuple[tuple[float, ...], ...] = (),
    max_evaluations: int = 400,
    relative_solution_tolerance: float = 1e-4,
    random_seed: int | None = None,
) -> InferenceProblem:
    validated = _validate_parameter_bindings(collection, bindings)
    member_identities = []
    transfer_modes = []
    for member in collection.members:
        identity = coupled_cr_experiment_identity(member.spec)
        member_identities.append({
            "member_id": member.member_id,
            "band_label": member.band_label,
            "window_s": member.window_s,
            "spec_identity": identity.identity_sha256,
            "observation_digest": member.observation.digest(),
            "instrument_config_sha256": member.observation.instrument_config_sha256,
        })
        transfer_modes.append(identity.transfer_mode)
    transfer_mode: Literal["optically_thin", "uniform_slab"] = (
        "uniform_slab" if "uniform_slab" in transfer_modes else "optically_thin"
    )
    bindings_payload = [
        {
            "name": binding.spec.name,
            "target_name": binding.resolved_target,
            "unit": binding.spec.unit,
            "role": binding.spec.role,
            "value": binding.spec.value,
            "member_ids": list(binding.member_ids),
        }
        for binding in validated
    ]
    source_hashes = {
        "joint_collection": collection.collection_sha256,
        "joint_members": _canonical_sha256(member_identities),
        "parameter_bindings": _canonical_sha256(bindings_payload),
    }
    return InferenceProblem(
        problem_id=problem_id,
        forward_model=ForwardModelIdentity(
            model_id=f"coupled_cr_joint_{collection.collection_id}",
            model_family="custom",
            population_model="coupled_cr_state_resolved",
            transfer_mode=transfer_mode,
            source_hashes=source_hashes,
            review_status="simulation_assumption_only",
        ),
        parameters=tuple(binding.spec for binding in validated),
        likelihood="gaussian_wls",
        optimizer="trf_wls_multistart",
        additional_starts_physical=additional_starts_physical,
        max_evaluations=max_evaluations,
        relative_solution_tolerance=relative_solution_tolerance,
        random_seed=random_seed,
        evidence_level="E3",
    )


def solve_joint_coupled_cr_inversion(
    collection: CoupledCRJointObservationCollection,
    bindings: tuple[JointParameterBinding, ...],
    *,
    problem_id: str,
    additional_starts_physical: tuple[tuple[float, ...], ...] = (),
    max_evaluations: int = 400,
    relative_solution_tolerance: float = 1e-4,
    random_seed: int | None = None,
    validation_scope: ValidationScope = "same_model_synthetic_cycle",
    relative_steps: float = 1e-4,
    relative_threshold: float = 1e-8,
) -> CoupledCRJointInversionReport:
    if validation_scope not in _INVERSE_CRIME_NOTICE:
        raise ValueError("validation_scope must be same_model_synthetic_cycle or independent")
    validated = _validate_parameter_bindings(collection, bindings)
    for member in collection.members:
        member_specs = _member_parameter_specs(collection, validated, member.member_id)
        validate_coupled_cr_observation_binding(
            member.spec, member.observation, member_specs,
        )
    flattened = _flatten_joint_observation(collection)
    problem = make_joint_inference_problem(
        collection,
        validated,
        problem_id=problem_id,
        additional_starts_physical=additional_starts_physical,
        max_evaluations=max_evaluations,
        relative_solution_tolerance=relative_solution_tolerance,
        random_seed=random_seed,
    )
    predictor = make_joint_forward_predictor(collection, validated)
    bound = BoundInferenceProblem(
        problem=problem, observation=flattened, forward_predictor=predictor,
    )
    result = solve_inference_problem(bound)
    free = problem.free_parameters
    if result.status == "converged" and result.estimated_physical is not None:
        evaluation = {item.name: float(result.estimated_physical[item.name]) for item in free}
    else:
        evaluation = {item.name: float(item.value) for item in free}
    identifiability = analyze_local_identifiability(
        bound,
        evaluation_physical=evaluation,
        relative_steps=relative_steps,
        relative_threshold=relative_threshold,
    )
    reliability = assess_diagnostic_reliability(
        result, is_locally_full_rank=identifiability.is_locally_full_rank,
    )
    uncertainty_budget = build_uncertainty_budget(
        bound, evaluation_physical=evaluation, identifiability=identifiability,
    )
    accepted = (
        result.status == "converged"
        and reliability.verdict == "reliable_under_model_assumptions"
        and identifiability.is_locally_full_rank
        and result.estimated_physical is not None
    )
    intervals: dict[str, tuple[float, float]] | None = None
    standard = identifiability.data_local_std_physical_delta
    if accepted and standard is not None and result.estimated_physical is not None:
        intervals = {
            name: (
                float(result.estimated_physical[name] - standard[name]),
                float(result.estimated_physical[name] + standard[name]),
            )
            for name in standard
        }
    return CoupledCRJointInversionReport(
        collection=collection,
        bindings=validated,
        observation=flattened,
        problem=problem,
        result=result,
        identifiability=identifiability,
        reliability=reliability,
        uncertainty_budget=uncertainty_budget,
        confidence_intervals_1sigma_physical=intervals,
        validation_scope=validation_scope,
        accepted=bool(accepted),
        inverse_crime_notice=_INVERSE_CRIME_NOTICE[validation_scope],
        temporal_overlap_pairs=collection.temporal_overlap_pairs,
        temporal_overlap_caveat=collection.temporal_overlap_caveat,
    )


def _rank_summary(identifiability: LocalIdentifiabilityReport) -> dict[str, Any]:
    condition = float(identifiability.condition_number)
    return {
        "is_data_locally_full_rank": identifiability.is_data_locally_full_rank,
        "is_locally_full_rank": identifiability.is_locally_full_rank,
        "data_effective_rank": identifiability.data_effective_rank,
        "effective_rank": identifiability.effective_rank,
        "condition_number_finite": isfinite(condition),
        "condition_number": condition if isfinite(condition) else None,
        "strong_correlations": [
            list(item) for item in identifiability.strong_correlations
        ],
    }


def compare_joint_and_single_diagnosis(
    collection: CoupledCRJointObservationCollection,
    bindings: tuple[JointParameterBinding, ...],
    *,
    problem_id: str,
    additional_starts_physical: tuple[tuple[float, ...], ...] = (),
    max_evaluations: int = 400,
    relative_solution_tolerance: float = 1e-4,
    random_seed: int | None = None,
    validation_scope: ValidationScope = "same_model_synthetic_cycle",
    relative_steps: float = 1e-4,
    relative_threshold: float = 1e-8,
) -> JointDiagnosisComparison:
    """Solve the joint problem and compare it with each single-member diagnosis."""

    validated = _validate_parameter_bindings(collection, bindings)
    joint = solve_joint_coupled_cr_inversion(
        collection,
        validated,
        problem_id=problem_id,
        additional_starts_physical=additional_starts_physical,
        max_evaluations=max_evaluations,
        relative_solution_tolerance=relative_solution_tolerance,
        random_seed=random_seed,
        validation_scope=validation_scope,
        relative_steps=relative_steps,
        relative_threshold=relative_threshold,
    )
    single_reports: dict[str, CoupledCRInversionReport] = {}
    for member in collection.members:
        member_specs = _member_parameter_specs(collection, validated, member.member_id)
        if not any(item.role == "free" for item in member_specs):
            raise ValueError(
                f"joint member {member.member_id!r} has no free parameter for single comparison"
            )
        single_reports[member.member_id] = solve_coupled_cr_inversion(
            member.spec,
            problem_id=f"{problem_id}-{member.member_id}",
            parameter_specs=member_specs,
            observation=member.observation,
            max_evaluations=max_evaluations,
            relative_solution_tolerance=relative_solution_tolerance,
            random_seed=random_seed,
            validation_scope=validation_scope,
            relative_steps=relative_steps,
            relative_threshold=relative_threshold,
        )
    rank_summary: dict[str, Any] = {
        "joint": _rank_summary(joint.identifiability),
        "single": {
            member_id: _rank_summary(report.identifiability)
            for member_id, report in single_reports.items()
        },
    }
    recovery_summary: dict[str, Any] = {}
    for binding in validated:
        name = binding.spec.name
        target = binding.resolved_target
        joint_estimate = (
            None if joint.result.estimated_physical is None
            else joint.result.estimated_physical.get(name)
        )
        joint_interval = (
            None if joint.confidence_intervals_1sigma_physical is None
            else joint.confidence_intervals_1sigma_physical.get(name)
        )
        single_entries: dict[str, Any] = {}
        for member_id in binding.member_ids:
            report = single_reports[member_id]
            estimate = (
                None if report.result.estimated_physical is None
                else report.result.estimated_physical.get(target)
            )
            interval = (
                None if report.confidence_intervals_1sigma_physical is None
                else report.confidence_intervals_1sigma_physical.get(target)
            )
            single_entries[member_id] = {
                "estimated_physical": estimate,
                "confidence_interval_1sigma": (
                    None if interval is None else [float(interval[0]), float(interval[1])]
                ),
                "accepted": report.accepted,
                "verdict": report.reliability.verdict,
            }
        recovery_summary[name] = {
            "target_name": target,
            "member_ids": list(binding.member_ids),
            "joint": {
                "estimated_physical": joint_estimate,
                "confidence_interval_1sigma": (
                    None if joint_interval is None
                    else [float(joint_interval[0]), float(joint_interval[1])]
                ),
                "accepted": joint.accepted,
                "verdict": joint.reliability.verdict,
            },
            "single": single_entries,
        }
    joint_full = joint.identifiability.is_data_locally_full_rank
    any_single_not_full = any(
        not report.identifiability.is_data_locally_full_rank
        for report in single_reports.values()
    )
    any_single_not_accepted = any(
        not report.accepted for report in single_reports.values()
    )
    joint_full = joint.identifiability.is_data_locally_full_rank
    return JointDiagnosisComparison(
        joint_report=joint,
        single_reports=single_reports,
        rank_summary=rank_summary,
        recovery_summary=recovery_summary,
        full_rank_improved_by_joint=bool(joint_full and any_single_not_full),
        identifiability_improved_by_joint=bool(
            joint_full and (any_single_not_full or any_single_not_accepted)
        ),
    )


def _joint_json_value(value: Any) -> Any:
    from dataclasses import asdict, is_dataclass

    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, dict):
        return {str(key): _joint_json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_joint_json_value(item) for item in value]
    if hasattr(value, "model_dump"):
        return _joint_json_value(value.model_dump(mode="json"))
    if is_dataclass(value) and not isinstance(value, type):
        return _joint_json_value(asdict(value))
    return value


def write_joint_diagnosis_archive(
    comparison: JointDiagnosisComparison,
    output_directory: str | Path,
) -> tuple[Path, str]:
    """Write a complete synthetic joint-diagnosis archive with checksummed arrays."""

    import contextlib

    from arspectwin.atomic.io import file_sha256

    directory = Path(output_directory).resolve()
    if directory.exists():
        raise FileExistsError(f"refusing to overwrite existing archive: {directory}")
    directory.mkdir(parents=True, exist_ok=False)
    arrays_path = directory / "joint-diagnosis.npz"
    manifest_path = directory / "joint-diagnosis.manifest.json"
    joint = comparison.joint_report
    result = joint.result
    observation = joint.observation
    arrays: dict[str, Any] = {
        "coordinate_m": np.asarray(observation.coordinate_m, dtype=np.float64),
        "values": np.asarray(observation.values, dtype=np.float64),
        "valid_mask": np.asarray(observation.valid_mask, dtype=np.bool_),
        "variance": (
            np.asarray(observation.variance, dtype=np.float64)
            if observation.variance is not None else np.zeros(0, dtype=np.float64)
        ),
        "covariance": (
            np.asarray(observation.covariance, dtype=np.float64)
            if observation.covariance is not None else np.zeros((0, 0), dtype=np.float64)
        ),
        "predicted_valid": (
            np.asarray(result.predicted_valid, dtype=np.float64)
            if result.predicted_valid is not None else np.zeros(0, dtype=np.float64)
        ),
        "residuals_valid": (
            np.asarray(result.residuals_valid, dtype=np.float64)
            if result.residuals_valid is not None else np.zeros(0, dtype=np.float64)
        ),
        "whitened_residuals": (
            np.asarray(result.whitened_residuals, dtype=np.float64)
            if result.whitened_residuals is not None else np.zeros(0, dtype=np.float64)
        ),
    }
    tmp_arrays_path = directory / f".joint-diagnosis.{uuid4().hex}.tmp.npz"
    tmp_manifest_path = directory / f".joint-diagnosis.{uuid4().hex}.tmp.json"
    try:
        np.savez_compressed(tmp_arrays_path, **arrays)
        array_hashes = {
            key: "sha256:" + hashlib.sha256(
                np.ascontiguousarray(value).tobytes()
            ).hexdigest()
            for key, value in arrays.items()
        }
        payload: dict[str, Any] = {
            "schema_version": "coupled-cr-joint-diagnosis/1.0.0",
            "status": "synthetic_joint_recovery_only",
            "synthetic_test_only": True,
            "evidence_level": "E3",
            "scientific_validation": "not_validated",
            "experimental_validation": False,
            "production_model_release": "not_released",
            "validation_scope": joint.validation_scope,
            "inverse_crime_notice": joint.inverse_crime_notice,
            "accepted": joint.accepted,
            "rejection_reasons": list(joint.reliability.rejection_reasons),
            "collection": {
                "collection_id": joint.collection.collection_id,
                "collection_sha256": joint.collection.collection_sha256,
                "members": [
                    {
                        "member_id": member.member_id,
                        "band_label": member.band_label,
                        "acquisition_event": member.acquisition_event,
                        "observation_id": member.observation.observation_id,
                        "observation_digest": member.observation.digest(),
                    }
                    for member in joint.collection.members
                ],
                "temporal_overlap_pairs": [
                    list(pair) for pair in joint.temporal_overlap_pairs
                ],
                "temporal_overlap_caveat": joint.temporal_overlap_caveat,
            },
            "bindings": [
                {
                    "name": binding.spec.name,
                    "target_name": binding.resolved_target,
                    "unit": binding.spec.unit,
                    "role": binding.spec.role,
                    "value": binding.spec.value,
                    "member_ids": list(binding.member_ids),
                }
                for binding in joint.bindings
            ],
            "problem": joint.problem.model_dump(mode="json"),
            "observation": {
                "observation_id": observation.observation_id,
                "digest": observation.digest(),
                "source_provenance": dict(sorted(observation.source_provenance.items())),
                "array_sha256": array_hashes,
            },
            "result": _joint_json_value(result),
            "parameter_correlations": [
                list(item) for item in joint.identifiability.strong_correlations
            ],
            "identifiability": {
                "parameter_names": list(joint.identifiability.parameter_names),
                "parameter_units": list(joint.identifiability.parameter_units),
                "data_effective_rank": joint.identifiability.data_effective_rank,
                "effective_rank": joint.identifiability.effective_rank,
                "is_data_locally_full_rank": joint.identifiability.is_data_locally_full_rank,
                "is_locally_full_rank": joint.identifiability.is_locally_full_rank,
                "condition_number": (
                    float(joint.identifiability.condition_number)
                    if isfinite(float(joint.identifiability.condition_number)) else None
                ),
                "strong_correlations": [
                    list(item) for item in joint.identifiability.strong_correlations
                ],
                "locality_caveat": joint.identifiability.locality_caveat,
            },
            "reliability": {
                "verdict": joint.reliability.verdict,
                "rejection_reasons": list(joint.reliability.rejection_reasons),
            },
            "uncertainty_budget": {
                "complete_scientific_uncertainty_quantified": (
                    joint.uncertainty_budget.complete_scientific_uncertainty_quantified
                ),
                "sources": {
                    key: str(value.status)
                    for key, value in joint.uncertainty_budget.sources.items()
                },
            },
            "confidence_intervals_1sigma_physical": (
                None if joint.confidence_intervals_1sigma_physical is None
                else {
                    name: [float(lo), float(hi)]
                    for name, (lo, hi) in joint.confidence_intervals_1sigma_physical.items()
                }
            ),
            "comparison": {
                "rank_summary": comparison.rank_summary,
                "recovery_summary": comparison.recovery_summary,
                "full_rank_improved_by_joint": comparison.full_rank_improved_by_joint,
                "identifiability_improved_by_joint": (
                    comparison.identifiability_improved_by_joint
                ),
                "single_rejection_reasons": {
                    member_id: list(report.reliability.rejection_reasons)
                    for member_id, report in comparison.single_reports.items()
                },
            },
            "arrays_file_sha256": file_sha256(tmp_arrays_path),
        }
        replace_with_retry(tmp_arrays_path, arrays_path)
        tmp_manifest_path.write_bytes(
            (json.dumps(
                payload, ensure_ascii=False, allow_nan=False, indent=2,
            ) + "\n").encode("utf-8")
        )
        replace_with_retry(tmp_manifest_path, manifest_path)
    except Exception:
        for item in (arrays_path, manifest_path, tmp_arrays_path, tmp_manifest_path):
            with contextlib.suppress(OSError):
                item.unlink(missing_ok=True)
        with contextlib.suppress(OSError):
            directory.rmdir()
        raise
    return manifest_path, file_sha256(manifest_path)


def validate_joint_diagnosis_archive(manifest_path: str | Path) -> dict[str, Any]:
    """Verify joint-diagnosis archive evidence boundary and array integrity."""

    from arspectwin.atomic.io import file_sha256

    path = Path(manifest_path).resolve()
    def _reject_constant(token: str) -> Any:
        raise ValueError(f"non-standard JSON constant is not allowed: {token}")

    payload = json.loads(
        path.read_text(encoding="utf-8"), parse_constant=_reject_constant,
    )
    if not isinstance(payload, dict):
        raise ValueError("joint archive manifest must be a JSON object")
    if payload.get("status") != "synthetic_joint_recovery_only":
        raise ValueError("joint archive status must be synthetic_joint_recovery_only")
    if (
        payload.get("synthetic_test_only") is not True
        or payload.get("evidence_level") != "E3"
        or payload.get("experimental_validation") is not False
        or payload.get("scientific_validation") != "not_validated"
        or payload.get("production_model_release") != "not_released"
    ):
        raise ValueError("joint archive must remain synthetic E3 without validation claims")
    arrays_path = path.parent / "joint-diagnosis.npz"
    if file_sha256(arrays_path) != payload.get("arrays_file_sha256"):
        raise ValueError("joint archive arrays file hash mismatch")
    required_sections = (
        "schema_version", "collection", "bindings", "problem", "observation",
        "result", "identifiability", "reliability", "uncertainty_budget",
        "comparison", "rejection_reasons",
    )
    for section in required_sections:
        if section not in payload:
            raise ValueError(f"joint archive manifest missing section: {section}")
    if payload.get("schema_version") != "coupled-cr-joint-diagnosis/1.0.0":
        raise ValueError("unsupported joint archive schema version")
    accepted = payload.get("accepted")
    reasons = payload.get("rejection_reasons")
    if not isinstance(accepted, bool) or not isinstance(reasons, list) or not all(
        isinstance(item, str) and item.strip() for item in reasons
    ):
        raise ValueError("joint archive accepted/rejection_reasons are invalid")
    if not all(
        isinstance(payload.get(section), dict)
        for section in (
            "collection", "problem", "observation", "result",
            "identifiability", "reliability", "uncertainty_budget", "comparison",
        )
    ) or not isinstance(payload.get("bindings"), list):
        raise ValueError("joint archive evidence sections are invalid")
    reliability = payload["reliability"]
    verdict = reliability.get("verdict")
    reliability_reasons = reliability.get("rejection_reasons")
    if not isinstance(verdict, str) or not isinstance(reliability_reasons, list) or not all(
        isinstance(item, str) and item.strip() for item in reliability_reasons
    ):
        raise ValueError("joint archive reliability payload is invalid")
    if reasons != reliability_reasons:
        raise ValueError("joint archive rejection reasons disagree with reliability verdict")
    if verdict == "rejected_unreliable_diagnostic":
        if accepted or not reasons:
            raise ValueError(
                "rejected joint diagnosis must be unaccepted with rejection reasons"
            )
    elif verdict == "caution_elevated_residuals":
        if accepted or reasons:
            raise ValueError("caution joint diagnosis must carry no rejection reasons")
    elif verdict == "reliable_under_model_assumptions":
        if reasons:
            raise ValueError("reliable joint diagnosis must not carry rejection reasons")
    else:
        raise ValueError("joint archive reliability verdict is unsupported")
    expected = payload.get("observation", {}).get("array_sha256", {})
    if not isinstance(expected, dict) or not expected:
        raise ValueError("joint archive must declare array hashes")
    with np.load(arrays_path) as data:
        if set(data.files) != set(expected):
            raise ValueError("joint archive array set does not match manifest")
        for key in data.files:
            digest = "sha256:" + hashlib.sha256(
                np.ascontiguousarray(data[key]).tobytes()
            ).hexdigest()
            if expected.get(key) != digest:
                raise ValueError(f"joint archive array hash mismatch: {key}")
    return payload
