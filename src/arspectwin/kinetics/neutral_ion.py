"""Optional single-argon-nucleus neutral/ion reservoir with prescribed electrons."""

import math
from dataclasses import dataclass

from numpy.typing import ArrayLike

from arspectwin.kinetics.particle_balance import particle_balance
from arspectwin.kinetics.system import RateProcess, RateSystem, assemble_rate_matrix


@dataclass(frozen=True)
class IonizationChannel:
    process_id: str
    neutral_state_id: str
    coefficient_m3_s: float
    source_reference: str

    def __post_init__(self) -> None:
        _validate_record(
            self.process_id, self.neutral_state_id, self.coefficient_m3_s, self.source_reference
        )


@dataclass(frozen=True)
class IonReturnChannel:
    process_id: str
    neutral_state_id: str
    frequency_s: float
    source_reference: str

    def __post_init__(self) -> None:
        _validate_record(
            self.process_id, self.neutral_state_id, self.frequency_s, self.source_reference
        )


def _validate_record(process: str, state: str, value: float, reference: str) -> None:
    if (
        not process.strip()
        or not state.strip()
        or not reference.strip()
        or isinstance(value, bool)
        or not math.isfinite(value)
        or value < 0
    ):
        raise ValueError(
            "identities,source reference and finite nonnegative coefficient/rate required"
        )


@dataclass(frozen=True)
class NeutralIonNetwork:
    neutral_state_ids: tuple[str, ...]
    ion_state_id: str
    electron_density_m3: float
    ionization_channels: tuple[IonizationChannel, ...]
    return_channels: tuple[IonReturnChannel, ...]
    processes: tuple[RateProcess, ...]
    system: RateSystem


@dataclass(frozen=True)
class NeutralIonBalance:
    ionization_events_m3_s: float
    ion_return_events_m3_s: float
    neutral_derivative_m3_s: float
    ion_derivative_m3_s: float
    nuclei_derivative_m3_s: float
    accounting_error_m3_s: float


def assemble_neutral_ion_network(
    neutral_state_ids: tuple[str, ...],
    neutral_processes: tuple[RateProcess, ...],
    *,
    ion_state_id: str,
    electron_density_m3: float,
    ionization_channels: tuple[IonizationChannel, ...],
    return_channels: tuple[IonReturnChannel, ...] = (),
) -> NeutralIonNetwork:
    """Add n_e*k neutral→ion transfers and explicitly supplied ion→neutral rates.

    Every represented state contains one Ar nucleus. Base processes must be
    internal neutral transfers; open sources/losses and molecular ions require a
    different closure. The ion ID denotes an aggregate pool, not a resolved level.
    n_e is prescribed independently of the ion population. Source-reference text
    is provenance supplied by the caller, not automatic physical approval.
    Missing return channels stay absent; recombination is never inferred from k.
    """
    assemble_rate_matrix(neutral_state_ids, neutral_processes)
    if (
        not ion_state_id.strip()
        or ion_state_id in neutral_state_ids
        or any(p.to_state is None for p in neutral_processes)
        or isinstance(electron_density_m3, bool)
        or not math.isfinite(electron_density_m3)
        or electron_density_m3 < 0
        or not ionization_channels
    ):
        raise ValueError(
            "closed neutral base,new ion ID,nonnegative prescribed ne and channels required"
        )
    referenced = {c.neutral_state_id for c in ionization_channels}
    referenced.update(c.neutral_state_id for c in return_channels)
    if not referenced <= set(neutral_state_ids):
        raise ValueError("ionization/return channels must reference declared neutral states")
    transfers = []
    for c in ionization_channels:
        frequency = c.coefficient_m3_s * electron_density_m3
        if not math.isfinite(frequency) or (
            c.coefficient_m3_s > 0 and electron_density_m3 > 0 and frequency == 0
        ):
            raise ValueError("ionization frequency overflow/underflow")
        transfers.append(
            RateProcess(
                c.process_id,
                c.neutral_state_id,
                ion_state_id,
                frequency,
                "neutral_to_ion",
                "prescribed_electron_ionization",
            )
        )
    transfers.extend(
        RateProcess(
            c.process_id,
            ion_state_id,
            c.neutral_state_id,
            c.frequency_s,
            "ion_to_neutral",
            "explicit_ion_return",
        )
        for c in return_channels
    )
    processes = (*neutral_processes, *transfers)
    system = assemble_rate_matrix((*neutral_state_ids, ion_state_id), processes)
    return NeutralIonNetwork(
        neutral_state_ids,
        ion_state_id,
        electron_density_m3,
        ionization_channels,
        return_channels,
        processes,
        system,
    )


def neutral_ion_balance(network: NeutralIonNetwork, density_m3: ArrayLike) -> NeutralIonBalance:
    """Absolute event/particle rates; no electron,charge or energy balance solve."""
    budget = particle_balance(network.system.state_ids, density_m3, network.processes)
    ion = budget.states[-1]
    # Only ionization/return transfers touch the appended pool.
    neutral_net = math.fsum(s.derivative_m3_s for s in budget.states[:-1])
    return NeutralIonBalance(
        ion.internal_in_m3_s,
        ion.internal_out_m3_s,
        neutral_net,
        ion.derivative_m3_s,
        budget.total_derivative_m3_s,
        budget.accounting_error_m3_s,
    )
