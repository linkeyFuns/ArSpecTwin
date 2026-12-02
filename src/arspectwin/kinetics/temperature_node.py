"""Compose the existing 139-process model at a source-validated temperature node."""

import math

from arspectwin.kinetics.maxwellian_network import (
    MaxwellianReferenceNetwork,
    assemble_maxwellian_network,
)
from arspectwin.kinetics.mixing_4s import add_4s_mixing_pairs
from arspectwin.kinetics.resonance_4s import add_resonance_losses
from arspectwin.kinetics.stepwise_4s4p import add_stepwise_pairs
from arspectwin.kinetics.temperature_rate_bundle import TemperatureRateSelection
from arspectwin.schemas import AtomicSnapshot


def assemble_temperature_node(
    atomic: AtomicSnapshot,
    resonance: AtomicSnapshot,
    selection: TemperatureRateSelection,
    *,
    electron_density_m3: float,
    escape_factors: dict[str, float],
) -> MaxwellianReferenceNetwork:
    """No interpolation, averaging or solving; the caller verifies source identities.

    Unlike the frozen Te2/4 extension adapter, this composition does not impose
    an old artifact's temperature inventory. Physical rates must be selected and
    validated at their exact Te before calling it.
    """
    te = selection.electron_temperature_eV
    if (
        isinstance(te, bool)
        or not math.isfinite(te)
        or te <= 0
        or isinstance(electron_density_m3, bool)
        or not math.isfinite(electron_density_m3)
        or electron_density_m3 <= 0
        or selection.onset_policy not in ("zero_onset", "clipped_table")
        or [len(selection.ground), len(selection.stepwise), len(selection.mixing)] != [14, 34, 6]
    ):
        raise ValueError("complete exact-Te14/34/6 selection and positive finite ne required")
    base = assemble_maxwellian_network(
        atomic,
        selection.ground,
        electron_temperature_eV=te,
        electron_density_m3=electron_density_m3,
        ground_state_id="ar-i-ground",
        ground_degeneracy=1,
        distribution_model="Maxwellian",
        include_deexcitation=True,
        include_radiation=True,
    )
    base = add_resonance_losses(
        base, atomic, resonance, ground_state_id="ar-i-ground", escape_factors=escape_factors
    )
    base = add_stepwise_pairs(
        base,
        atomic,
        selection.stepwise,
        electron_temperature_eV=te,
        electron_density_m3=electron_density_m3,
        distribution_model="Maxwellian",
        coverage_mode="declared_subset",
        include_excitation=True,
        include_deexcitation=True,
    ).network
    base = add_4s_mixing_pairs(
        base,
        atomic,
        selection.mixing,
        electron_temperature_eV=te,
        electron_density_m3=electron_density_m3,
        distribution_model="Maxwellian",
        coverage_mode="complete_4s_pairs",
        include_excitation=True,
        include_deexcitation=True,
    ).network
    if len(base.active_processes) != 139 or base.disabled_processes:
        raise ValueError("139 active registered processes and zero disabled required")
    return base
