"""Compose the existing 139-process model at a source-validated temperature node."""

from __future__ import annotations

import math
from dataclasses import dataclass

from arspectwin.kinetics.maxwellian_network import (
    MaxwellianReferenceNetwork,
    assemble_maxwellian_network,
)
from arspectwin.kinetics.mixing_4s import add_4s_mixing_pairs
from arspectwin.kinetics.resonance_4s import add_resonance_losses
from arspectwin.kinetics.stepwise_4s4p import add_stepwise_pairs
from arspectwin.kinetics.temperature_rate_bundle import (
    CoverageMode,
    MissingPair,
    TemperatureRateSelection,
    recompute_missing_pairs,
)
from arspectwin.schemas import AtomicSnapshot


@dataclass(frozen=True)
class TemperatureNodeAssembly:
    network: MaxwellianReferenceNetwork
    coverage_mode: CoverageMode
    missing_pairs: tuple[MissingPair, ...]


def assemble_temperature_node(
    atomic: AtomicSnapshot,
    resonance: AtomicSnapshot,
    selection: TemperatureRateSelection,
    *,
    electron_density_m3: float,
    escape_factors: dict[str, float],
) -> MaxwellianReferenceNetwork:
    """Preserve the frozen strict 139-process entry point."""

    if selection.coverage_mode != "strict" or selection.missing_pairs:
        raise ValueError("strict complete selection required by the frozen node entry point")
    return assemble_temperature_node_with_coverage(
        atomic,
        resonance,
        selection,
        electron_density_m3=electron_density_m3,
        escape_factors=escape_factors,
    ).network


def assemble_temperature_node_with_coverage(
    atomic: AtomicSnapshot,
    resonance: AtomicSnapshot,
    selection: TemperatureRateSelection,
    *,
    electron_density_m3: float,
    escape_factors: dict[str, float],
) -> TemperatureNodeAssembly:
    """Assemble supplied processes and retain explicit missing-pair coverage."""

    te = selection.electron_temperature_eV
    if (
        isinstance(te, bool)
        or not math.isfinite(te)
        or te <= 0
        or isinstance(electron_density_m3, bool)
        or not math.isfinite(electron_density_m3)
        or electron_density_m3 <= 0
        or selection.onset_policy not in ("zero_onset", "clipped_table")
        or selection.coverage_mode not in ("strict", "report_missing")
    ):
        raise ValueError("complete exact-Te selection and positive finite ne required")
    actual_missing = recompute_missing_pairs(atomic, selection)
    if actual_missing != selection.missing_pairs:
        raise ValueError("selection missing-pair coverage does not match atomic inventory")
    if selection.coverage_mode == "strict":
        if (
            [len(selection.ground), len(selection.stepwise), len(selection.mixing)]
            != [14, 34, 6]
            or selection.missing_pairs
        ):
            raise ValueError("complete exact-Te14/34/6 selection required")
    elif any(pair.family == "ground" for pair in selection.missing_pairs):
        raise ValueError("ground excitation coverage is required to assemble a network")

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
    if selection.stepwise:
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
    if selection.mixing:
        base = add_4s_mixing_pairs(
            base,
            atomic,
            selection.mixing,
            electron_temperature_eV=te,
            electron_density_m3=electron_density_m3,
            distribution_model="Maxwellian",
            coverage_mode=(
                "complete_4s_pairs"
                if selection.coverage_mode == "strict"
                else "declared_subset"
            ),
            include_excitation=True,
            include_deexcitation=True,
        ).network
    if selection.coverage_mode == "strict" and (
        len(base.active_processes) != 139 or base.disabled_processes
    ):
        raise ValueError("139 active registered processes and zero disabled required")
    return TemperatureNodeAssembly(
        network=base,
        coverage_mode=selection.coverage_mode,
        missing_pairs=actual_missing,
    )
