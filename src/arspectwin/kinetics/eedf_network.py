"""Explicit 15-state, 139-process CR network assembly for arbitrary EEDF forward/reverse pairs.

Preserves the existing Maxwellian reference and temperature-node entry points untouched.
All forward and reverse rate coefficients (m^3 / s) must be supplied explicitly as paired
channels; no Maxwellian detailed-balance fallback or missing-pair zero-filling is performed.
"""

from __future__ import annotations

import math
from bisect import bisect_right
from dataclasses import dataclass, replace
from typing import TypeVar

import numpy as np

from arspectwin.atomic.lxcat import MappedGroundExcitation
from arspectwin.kinetics.eedf_reverse import (
    KLEIN_ROSSELAND_FORMULA_VERSION,
    EnergyGapConvention,
    ProcessFamily,
    _validate_energy_gap_convention,
    reverse_rate_from_eedf,
)
from arspectwin.kinetics.electron_average import EnergyProbabilityDensity
from arspectwin.kinetics.maxwellian_network import (
    MaxwellianCollisionPair,
    MaxwellianReferenceNetwork,
)
from arspectwin.kinetics.mixing_4s import Mapped4sMixing
from arspectwin.kinetics.ngfsrdw_stepwise import MappedStepwiseCrossSection
from arspectwin.kinetics.radiative import radiative_processes
from arspectwin.kinetics.resonance_4s import add_resonance_losses
from arspectwin.kinetics.system import (
    PopulationConstraint,
    PopulationSolution,
    RateProcess,
    RateSystem,
    assemble_rate_matrix,
    solve_population,
)
from arspectwin.kinetics.temperature_rate_bundle import rate_from_eedf
from arspectwin.schemas import AtomicSnapshot

_COLUMN_CONSERVATION_TOL = 1e-14
_NORMALIZATION_TOL = 1e-10
_RESIDUAL_TOL = 1e-10
_ExcitedChannel = TypeVar("_ExcitedChannel", bound=MappedStepwiseCrossSection | Mapped4sMixing)


class EEDFSourceChannelError(ValueError):
    """A bound excited-state cross-section table cannot support the declared interpolation."""


def zero_onset_eedf_channel(channel: _ExcitedChannel) -> _ExcitedChannel:
    """Prepare the declared NGFSRDW zero-onset interpolation for EEDF integration."""
    table = channel.process
    threshold = table.threshold_eV
    if (
        threshold is None
        or isinstance(threshold, (bool, np.bool_))
        or not math.isfinite(threshold)
        or threshold <= 0.0
        or not channel.threshold_interval_supported
    ):
        raise EEDFSourceChannelError(
            "NGFSRDW source lacks its declared positive threshold interval"
        )
    energy = np.asarray(table.energy_eV, dtype=np.float64)
    sigma = np.asarray(table.cross_section_m2, dtype=np.float64)
    if (
        energy.ndim != 1
        or energy.size < 2
        or sigma.shape != energy.shape
        or not np.all(np.isfinite(energy))
        or not np.all(np.isfinite(sigma))
        or np.any(np.diff(energy) <= 0.0)
        or np.any(sigma < 0.0)
    ):
        raise EEDFSourceChannelError(
            "NGFSRDW cross section must have finite strictly increasing energy_eV"
        )
    first_above = bisect_right(table.energy_eV, threshold)
    return replace(
        channel,
        process=replace(
            table,
            energy_eV=(threshold, *table.energy_eV[first_above:]),
            cross_section_m2=(0.0, *table.cross_section_m2[first_above:]),
        ),
    )


def solve_tabulated_eedf_cr(
    distribution: EnergyProbabilityDensity,
    atomic: AtomicSnapshot,
    resonance: AtomicSnapshot,
    ground: tuple[MappedGroundExcitation, ...],
    stepwise: tuple[MappedStepwiseCrossSection, ...],
    mixing: tuple[Mapped4sMixing, ...],
    *,
    energy_gap_convention: EnergyGapConvention,
    electron_density_m3: float,
    neutral_argon_density_m3: float,
    escape_factors: dict[str, float],
    max_uncovered_probability: float = 1e-6,
    source_sha256_by_family: dict[ProcessFamily, str] | None = None,
) -> EEDFCRSolution:
    """Construct and solve the fixed 15-state network for an explicit energy PDF."""
    pairs = build_eedf_collision_pairs(
        distribution, atomic, ground,
        tuple(zero_onset_eedf_channel(ch) for ch in stepwise),
        tuple(zero_onset_eedf_channel(ch) for ch in mixing),
        energy_gap_convention=energy_gap_convention,
        max_uncovered_probability=max_uncovered_probability,
        source_sha256_by_family=source_sha256_by_family,
    )
    network = assemble_eedf_cr_network(
        atomic, resonance, pairs,
        electron_density_m3=electron_density_m3,
        escape_factors=escape_factors,
        energy_gap_convention=energy_gap_convention,
    )
    return solve_eedf_cr_network(network, neutral_argon_density_m3=neutral_argon_density_m3)


@dataclass(frozen=True)
class EEDFCollisionPair:
    """Explicitly paired forward and reverse EEDF electron-impact rate coefficients."""

    family: ProcessFamily
    process_id: str
    lower_level_id: str
    upper_level_id: str
    forward_rate_m3_s: float
    reverse_rate_m3_s: float
    energy_gap_convention: EnergyGapConvention
    energy_gap_eV: float
    atomic_gap_eV: float
    nominal_threshold_eV: float
    lower_degeneracy: int
    upper_degeneracy: int
    formula_version: str = KLEIN_ROSSELAND_FORMULA_VERSION


@dataclass(frozen=True)
class EEDFCRNetwork:
    """Assembled 15-state, 139-process EEDF collisional-radiative network."""

    system: RateSystem
    active_processes: tuple[RateProcess, ...]
    collision_pairs: tuple[EEDFCollisionPair, ...]
    energy_gap_convention: EnergyGapConvention
    column_conservation_error: float
    formula_version: str = KLEIN_ROSSELAND_FORMULA_VERSION
    review_status: str = "unreviewed"
    simulation_assumption_only: bool = True


@dataclass(frozen=True)
class EEDFCRSolution:
    """Steady-state solution and conservation diagnostics for an EEDF CR network."""

    network: EEDFCRNetwork
    population: PopulationSolution
    neutral_argon_density_m3: float
    normalization_rel_error: float
    min_population_m3: float


def build_eedf_collision_pairs(
    distribution: EnergyProbabilityDensity,
    atomic: AtomicSnapshot,
    ground: tuple[MappedGroundExcitation, ...],
    stepwise: tuple[MappedStepwiseCrossSection, ...],
    mixing: tuple[Mapped4sMixing, ...],
    *,
    energy_gap_convention: EnergyGapConvention,
    max_uncovered_probability: float = 1e-6,
    source_sha256_by_family: dict[ProcessFamily, str] | None = None,
) -> tuple[EEDFCollisionPair, ...]:
    """Compute paired forward and Klein-Rosseland reverse EEDF rates for 14/34/6 channels."""

    convention = _validate_energy_gap_convention(energy_gap_convention)
    if (len(ground), len(stepwise), len(mixing)) != (14, 34, 6):
        raise ValueError("expected 14 ground, 34 stepwise, and 6 mixing channels")
    sha_map = source_sha256_by_family or {}
    pairs: list[EEDFCollisionPair] = []

    channels: list[
        tuple[
            ProcessFamily,
            MappedGroundExcitation | MappedStepwiseCrossSection | Mapped4sMixing,
        ]
    ] = [
        *[("ground", ch) for ch in ground],
        *[("stepwise", ch) for ch in stepwise],
        *[("mixing", ch) for ch in mixing],
    ]
    for family, channel in channels:
        fwd = rate_from_eedf(
            channel,
            distribution,
            max_uncovered_probability=max_uncovered_probability,
        )
        rev = reverse_rate_from_eedf(
            channel,
            atomic,
            distribution,
            energy_gap_convention=convention,
            max_uncovered_probability=max_uncovered_probability,
            source_cross_section_sha256=sha_map.get(family),
        )
        pairs.append(
            EEDFCollisionPair(
                family=family,
                process_id=rev.process_id,
                lower_level_id=rev.lower_level_id,
                upper_level_id=rev.upper_level_id,
                forward_rate_m3_s=fwd.rate_coefficient_m3_s,
                reverse_rate_m3_s=rev.rate_coefficient_m3_s,
                energy_gap_convention=convention,
                energy_gap_eV=rev.energy_gap_eV,
                atomic_gap_eV=rev.atomic_gap_eV,
                nominal_threshold_eV=rev.nominal_threshold_eV,
                lower_degeneracy=rev.lower_degeneracy,
                upper_degeneracy=rev.upper_degeneracy,
            )
        )
    return tuple(pairs)


def assemble_eedf_cr_network(
    atomic: AtomicSnapshot,
    resonance: AtomicSnapshot,
    pairs: tuple[EEDFCollisionPair, ...],
    *,
    electron_density_m3: float,
    escape_factors: dict[str, float],
    energy_gap_convention: EnergyGapConvention,
    ground_state_id: str = "ar-i-ground",
) -> EEDFCRNetwork:
    """Assemble the 15-state, 139-process CR matrix from explicit forward/reverse pairs."""

    convention = _validate_energy_gap_convention(energy_gap_convention)
    if (
        isinstance(electron_density_m3, bool)
        or not math.isfinite(electron_density_m3)
        or electron_density_m3 <= 0.0
    ):
        raise ValueError("positive finite electron_density_m3 required")
    if not ground_state_id.strip():
        raise ValueError("non-empty ground_state_id required")

    levels = {level.level_id: level for level in atomic.levels}
    if len(levels) != 14 or ground_state_id in levels:
        raise ValueError("atomic snapshot must contain 14 excited states excluding ground")
    roles: dict[str, str] = {}
    for level in atomic.levels:
        cfg = level.configuration or ""
        role = "4s" if ".4s" in cfg else "4p" if ".4p" in cfg else None
        if role is None or not math.isfinite(level.energy_eV) or level.energy_eV <= 0.0:
            raise ValueError("positive finite 4s/4p energies relative to ground=0 required")
        roles[level.level_id] = role

    if len(pairs) != 54:
        raise ValueError(f"expected 54 paired EEDF channels (14/34/6), got {len(pairs)}")
    ground_pairs = [p for p in pairs if p.family == "ground"]
    stepwise_pairs = [p for p in pairs if p.family == "stepwise"]
    mixing_pairs = [p for p in pairs if p.family == "mixing"]
    if (len(ground_pairs), len(stepwise_pairs), len(mixing_pairs)) != (14, 34, 6):
        raise ValueError("expected exact 14 ground, 34 stepwise, and 6 mixing collision pairs")

    if len({p.upper_level_id for p in ground_pairs}) != 14 or {
        p.upper_level_id for p in ground_pairs
    } != set(levels):
        raise ValueError("ground collision pairs must cover all 14 excited states uniquely")
    if len({(p.family, p.process_id) for p in pairs}) != 54:
        raise ValueError("duplicate process_id within collision pairs")
    if len({(p.lower_level_id, p.upper_level_id) for p in stepwise_pairs}) != 34:
        raise ValueError("duplicate state pair in stepwise collision pairs")
    if len({(p.lower_level_id, p.upper_level_id) for p in mixing_pairs}) != 6:
        raise ValueError("duplicate state pair in mixing collision pairs")

    active: list[RateProcess] = []
    for pair in pairs:
        if pair.energy_gap_convention != convention:
            raise ValueError("collision pair energy_gap_convention mismatch")
        if (
            not math.isfinite(pair.forward_rate_m3_s)
            or pair.forward_rate_m3_s < 0.0
            or not math.isfinite(pair.reverse_rate_m3_s)
            or pair.reverse_rate_m3_s < 0.0
        ):
            raise ValueError(f"non-finite or negative rate coefficient in {pair.process_id}")
        if pair.family == "ground":
            if pair.lower_level_id != ground_state_id or pair.upper_level_id not in levels:
                raise ValueError(f"invalid ground pair states in {pair.process_id}")
            fwd_group = f"electron_ground_to_{roles[pair.upper_level_id]}"
            rev_group = f"electron_{roles[pair.upper_level_id]}_to_ground"
        elif pair.family == "stepwise":
            if (
                roles.get(pair.lower_level_id) != "4s"
                or roles.get(pair.upper_level_id) != "4p"
            ):
                raise ValueError(f"stepwise pair must connect 4s -> 4p: {pair.process_id}")
            fwd_group = "electron_stepwise_4s_to_4p"
            rev_group = "electron_stepwise_4p_to_4s"
        else:
            if (
                roles.get(pair.lower_level_id) != "4s"
                or roles.get(pair.upper_level_id) != "4s"
                or pair.lower_level_id == pair.upper_level_id
            ):
                raise ValueError(f"mixing pair must connect distinct 4s states: {pair.process_id}")
            fwd_group = "electron_mixing_4s_up"
            rev_group = "electron_mixing_4s_down"

        active.append(
            RateProcess(
                process_id=f"eedf-{pair.family}-excitation:{pair.process_id}",
                from_state=pair.lower_level_id,
                to_state=pair.upper_level_id,
                rate_s=electron_density_m3 * pair.forward_rate_m3_s,
                process_group=fwd_group,
                process_type="eedf_forward",
            )
        )
        active.append(
            RateProcess(
                process_id=f"eedf-{pair.family}-deexcitation:{pair.process_id}",
                from_state=pair.upper_level_id,
                to_state=pair.lower_level_id,
                rate_s=electron_density_m3 * pair.reverse_rate_m3_s,
                process_group=rev_group,
                process_type=pair.formula_version,
            )
        )

    for transition in atomic.transitions:
        if (
            roles.get(transition.upper_level_id) != "4p"
            or roles.get(transition.lower_level_id) != "4s"
        ):
            raise ValueError("radiative inventory must contain only 4p -> 4s branches")
    active.extend(radiative_processes(atomic))

    state_ids = (ground_state_id, *(level.level_id for level in atomic.levels))
    base_system = assemble_rate_matrix(state_ids, tuple(active))
    placeholder_pairs: tuple[MaxwellianCollisionPair, ...] = ()
    base_network = MaxwellianReferenceNetwork(
        system=base_system,
        active_processes=tuple(active),
        disabled_processes=(),
        collision_pairs=placeholder_pairs,
    )
    with_res = add_resonance_losses(
        base_network,
        atomic,
        resonance,
        ground_state_id=ground_state_id,
        escape_factors=escape_factors,
    )
    if len(with_res.active_processes) != 139:
        raise ValueError(f"expected 139 active processes, got {len(with_res.active_processes)}")
    col_scale = np.maximum(1.0, np.max(np.abs(with_res.system.matrix_s), axis=0))
    col_err = float(np.max(np.abs(with_res.system.matrix_s.sum(axis=0)) / col_scale))
    if not math.isfinite(col_err) or col_err > _COLUMN_CONSERVATION_TOL:
        raise ValueError(f"rate matrix column conservation violated: {col_err:.3e}")

    return EEDFCRNetwork(
        system=with_res.system,
        active_processes=with_res.active_processes,
        collision_pairs=pairs,
        energy_gap_convention=convention,
        column_conservation_error=col_err,
    )


def solve_eedf_cr_network(
    network: EEDFCRNetwork,
    *,
    neutral_argon_density_m3: float,
) -> EEDFCRSolution:
    """Solve the closed steady-state EEDF CR network and enforce conservation/residual gates."""

    if (
        isinstance(neutral_argon_density_m3, bool)
        or not math.isfinite(neutral_argon_density_m3)
        or neutral_argon_density_m3 <= 0.0
    ):
        raise ValueError("positive finite neutral_argon_density_m3 required")

    solution = solve_population(
        network.system,
        PopulationConstraint(total_density_m3=neutral_argon_density_m3),
    )
    min_pop = float(np.min(solution.population_m3))
    if min_pop < 0.0:
        raise ValueError(f"negative steady-state population encountered: {min_pop:.3e}")
    norm_err = float(
        abs(np.sum(solution.population_m3) - neutral_argon_density_m3) / neutral_argon_density_m3
    )
    if norm_err > _NORMALIZATION_TOL:
        raise ValueError(
            f"population normalization error {norm_err:.3e} exceeds {_NORMALIZATION_TOL}"
        )
    if solution.relative_residual > _RESIDUAL_TOL:
        raise ValueError(
            f"steady-state relative residual {solution.relative_residual:.3e} "
            f"exceeds {_RESIDUAL_TOL}"
        )

    return EEDFCRSolution(
        network=network,
        population=solution,
        neutral_argon_density_m3=neutral_argon_density_m3,
        normalization_rel_error=norm_err,
        min_population_m3=min_pop,
    )
