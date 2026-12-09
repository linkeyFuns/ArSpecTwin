"""Forward-only M2 excitation-rate diagnostics for explicitly tabulated energy PDFs."""

from __future__ import annotations

import hashlib
import json
from bisect import bisect_right
from dataclasses import replace
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictStr

from arspectwin.atomic.lxcat import LXCatCrossSectionProcess, MappedGroundExcitation
from arspectwin.kinetics.electron_average import EnergyProbabilityDensity
from arspectwin.kinetics.mixing_4s import Mapped4sMixing
from arspectwin.kinetics.ngfsrdw_stepwise import MappedStepwiseCrossSection
from arspectwin.kinetics.temperature_rate_bundle import rate_from_eedf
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
