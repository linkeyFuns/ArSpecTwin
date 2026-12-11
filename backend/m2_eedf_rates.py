"""Forward-only M2 excitation-rate diagnostics for explicitly tabulated energy PDFs."""

from __future__ import annotations

import hashlib
import json
from bisect import bisect_right
from dataclasses import replace
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictStr

from arspectwin.atomic.lxcat import LXCatCrossSectionProcess, MappedGroundExcitation
from arspectwin.kinetics.eedf_network import (
    EEDFCRSolution,
    assemble_eedf_cr_network,
    build_eedf_collision_pairs,
    solve_eedf_cr_network,
)
from arspectwin.kinetics.eedf_reverse import EnergyGapConvention
from arspectwin.kinetics.electron_average import EnergyProbabilityDensity
from arspectwin.kinetics.mixing_4s import Mapped4sMixing
from arspectwin.kinetics.ngfsrdw_stepwise import MappedStepwiseCrossSection
from arspectwin.kinetics.temperature_rate_bundle import rate_from_eedf
from arspectwin.schemas import AtomicSnapshot
from backend.m1_simulator import SimulatorInvalidRequestError, SimulatorUnavailableError

MAX_UNCOVERED_PROBABILITY = 1e-6
ChannelFamily = Literal["ground", "stepwise", "mixing"]


class M2EEDFRateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    energy_eV: list[StrictFloat] = Field(min_length=2, max_length=20001)
    probability_per_eV: list[StrictFloat] = Field(min_length=2, max_length=20001)
    omitted_probability: StrictFloat
    description: StrictStr = Field(min_length=1, max_length=500)

    def distribution(self) -> EnergyProbabilityDensity:
        try:
            distribution = EnergyProbabilityDensity(
                tuple(self.energy_eV),
                tuple(self.probability_per_eV),
                self.omitted_probability,
                self.description,
            )
        except ValueError as error:
            raise SimulatorInvalidRequestError(str(error)) from error
        if distribution.omitted_probability > MAX_UNCOVERED_PROBABILITY:
            raise SimulatorInvalidRequestError("uncovered probability exceeds allowed tail")
        return distribution


class M2EEDFDistributionSummary(BaseModel):
    description: str
    point_count: int
    max_energy_eV: float
    represented_probability: float
    omitted_probability: float
    sha256: str


class M2EEDFRateRow(BaseModel):
    family: ChannelFamily
    process_id: str
    lower_level_id: str
    upper_level_id: str
    threshold_eV: float
    rate_coefficient_m3_s: float
    integration_min_eV: float
    integration_max_eV: float
    uncovered_probability: float
    tail_rate_error_bounded: Literal[False] = False


class M2EEDFCRRequest(M2EEDFRateRequest):
    energy_gap_convention: EnergyGapConvention
    electron_density_m3: StrictFloat = Field(gt=0.0)
    neutral_argon_density_m3: StrictFloat = Field(gt=0.0)
    beta_1s4: StrictFloat = Field(ge=0.0, le=1.0)
    beta_1s2: StrictFloat = Field(ge=0.0, le=1.0)


class M2EEDFCRPairRow(BaseModel):
    family: ChannelFamily
    process_id: str
    lower_level_id: str
    upper_level_id: str
    energy_gap_convention: EnergyGapConvention
    energy_gap_eV: float
    atomic_gap_eV: float
    nominal_threshold_eV: float
    lower_degeneracy: int
    upper_degeneracy: int
    forward_rate_m3_s: float
    reverse_rate_m3_s: float
    formula_version: str


class M2EEDFCRSolverSummary(BaseModel):
    state_count: int
    active_process_count: int
    col_conservation_error: float
    normalization_rel_error: float
    relative_residual: float
    min_population_m3: float
    condition_number: float


def summarize_distribution(distribution: EnergyProbabilityDensity) -> M2EEDFDistributionSummary:
    canonical = json.dumps(
        {
            "energy_eV": distribution.energy_eV,
            "probability_per_eV": distribution.probability_per_eV,
            "omitted_probability": distribution.omitted_probability,
        },
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return M2EEDFDistributionSummary(
        description=distribution.description,
        point_count=len(distribution.energy_eV),
        max_energy_eV=distribution.energy_eV[-1],
        represented_probability=distribution.represented_probability,
        omitted_probability=distribution.omitted_probability,
        sha256=f"sha256:{hashlib.sha256(canonical.encode('utf-8')).hexdigest()}",
    )


def _zero_onset(
    channel: MappedStepwiseCrossSection | Mapped4sMixing,
) -> MappedStepwiseCrossSection | Mapped4sMixing:
    """Present the existing NGFSRDW zero-onset interpolant to the EEDF integrator."""
    table = channel.process
    threshold = table.threshold_eV
    if threshold is None or not channel.threshold_interval_supported:
        raise SimulatorUnavailableError("NGFSRDW source lacks its declared threshold interval")
    first_above = bisect_right(table.energy_eV, threshold)
    return replace(
        channel,
        process=replace(
            table,
            energy_eV=(threshold, *table.energy_eV[first_above:]),
            cross_section_m2=(0.0, *table.cross_section_m2[first_above:]),
        ),
    )


def diagnose_forward_rates(
    distribution: EnergyProbabilityDensity,
    ground: tuple[MappedGroundExcitation, ...],
    stepwise: tuple[MappedStepwiseCrossSection, ...],
    mixing: tuple[Mapped4sMixing, ...],
) -> list[M2EEDFRateRow]:
    if (len(ground), len(stepwise), len(mixing)) != (14, 34, 6):
        raise SimulatorUnavailableError("expected 14 ground, 34 stepwise and 6 mixing channels")

    def row(
        family: ChannelFamily,
        channel: MappedGroundExcitation | MappedStepwiseCrossSection | Mapped4sMixing,
    ) -> M2EEDFRateRow:
        table: LXCatCrossSectionProcess | MappedGroundExcitation
        if isinstance(channel, MappedGroundExcitation):
            table = channel
            lower_id, upper_id = "ar-i-ground", channel.atomic_level_id
        else:
            table = channel.process
            lower_id, upper_id = channel.lower_level_id, channel.upper_level_id
        threshold = table.threshold_eV
        if threshold is None:
            raise SimulatorUnavailableError("excitation source lacks its declared threshold")
        try:
            average = rate_from_eedf(
                channel, distribution, max_uncovered_probability=MAX_UNCOVERED_PROBABILITY
            )
        except ValueError as error:
            message = str(error)
            if message.startswith("uncovered probability"):
                raise SimulatorInvalidRequestError(
                    f"{family} {table.process_id}: {message}"
                ) from error
            raise SimulatorUnavailableError(
                f"cannot average the {family} source {table.process_id}: {message}"
            ) from error
        return M2EEDFRateRow(
            family=family,
            process_id=table.process_id,
            lower_level_id=lower_id,
            upper_level_id=upper_id,
            threshold_eV=threshold,
            rate_coefficient_m3_s=average.rate_coefficient_m3_s,
            integration_min_eV=average.integration_min_eV,
            integration_max_eV=average.integration_max_eV,
            uncovered_probability=average.uncovered_probability,
        )

    return [
        *(row("ground", channel) for channel in ground),
        *(row("stepwise", _zero_onset(channel)) for channel in stepwise),
        *(row("mixing", _zero_onset(channel)) for channel in mixing),
    ]


def solve_eedf_cr_channels(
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
) -> tuple[EEDFCRSolution, list[M2EEDFCRPairRow], M2EEDFCRSolverSummary]:
    if (len(ground), len(stepwise), len(mixing)) != (14, 34, 6):
        raise SimulatorUnavailableError("expected 14 ground, 34 stepwise and 6 mixing channels")
    step_zero = tuple(
        ch
        for ch in (_zero_onset(c) for c in stepwise)
        if isinstance(ch, MappedStepwiseCrossSection)
    )
    mix_zero = tuple(
        ch for ch in (_zero_onset(c) for c in mixing) if isinstance(ch, Mapped4sMixing)
    )
    try:
        pairs = build_eedf_collision_pairs(
            distribution,
            atomic,
            ground,
            step_zero,
            mix_zero,
            energy_gap_convention=energy_gap_convention,
            max_uncovered_probability=MAX_UNCOVERED_PROBABILITY,
        )
        network = assemble_eedf_cr_network(
            atomic,
            resonance,
            pairs,
            electron_density_m3=electron_density_m3,
            escape_factors=escape_factors,
            energy_gap_convention=energy_gap_convention,
        )
        solution = solve_eedf_cr_network(
            network,
            neutral_argon_density_m3=neutral_argon_density_m3,
        )
    except ValueError as error:
        message = str(error)
        if message.startswith("uncovered probability"):
            raise SimulatorInvalidRequestError(message) from error
        raise SimulatorInvalidRequestError(message) from error

    rows = [
        M2EEDFCRPairRow(
            family=p.family,
            process_id=p.process_id,
            lower_level_id=p.lower_level_id,
            upper_level_id=p.upper_level_id,
            energy_gap_convention=p.energy_gap_convention,
            energy_gap_eV=p.energy_gap_eV,
            atomic_gap_eV=p.atomic_gap_eV,
            nominal_threshold_eV=p.nominal_threshold_eV,
            lower_degeneracy=p.lower_degeneracy,
            upper_degeneracy=p.upper_degeneracy,
            forward_rate_m3_s=p.forward_rate_m3_s,
            reverse_rate_m3_s=p.reverse_rate_m3_s,
            formula_version=p.formula_version,
        )
        for p in pairs
    ]
    solver = M2EEDFCRSolverSummary(
        state_count=len(network.system.state_ids),
        active_process_count=len(network.active_processes),
        col_conservation_error=network.column_conservation_error,
        normalization_rel_error=solution.normalization_rel_error,
        relative_residual=solution.population.relative_residual,
        min_population_m3=solution.min_population_m3,
        condition_number=solution.population.condition_number,
    )
    return solution, rows, solver
