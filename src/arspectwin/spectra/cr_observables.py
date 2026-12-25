# ruff: noqa: E501
"""Core line-identity registry and band/radiance observables for CR research models."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.spectra.lines import line_radiance

KEY_LINES: dict[str, dict[str, Any]] = {
    "ArI_811p75": {
        "transition_id": "rad:ArI:T07->ArI:T02",
        "species": "ArI",
        "vacuum_nm": 811.7542,
        "air_approx_nm": 811.53,
    },
    "ArI_750p59": {
        "transition_id": "rad:ArI:T15->ArI:T05",
        "species": "ArI",
        "vacuum_nm": 750.5934,
        "air_approx_nm": 750.39,
    },
    "ArII_480p74": {
        "transition_id": "rad:ArII:T24->ArII:T08",
        "species": "ArII",
        "vacuum_nm": 480.7363,
        "air_approx_nm": 480.60,
    },
    "ArII_434p93": {
        "transition_id": "rad:ArII:T27->ArII:T08",
        "species": "ArII",
        "vacuum_nm": 434.9286,
        "air_approx_nm": 434.81,
    },
}


def thin_line_radiances(
    dataset: AtomicKineticDataset,
    population_by_level_m3: Mapping[str, float],
    *,
    line_of_sight_m: float,
) -> dict[str, float]:
    """Optically thin line radiances using the existing spectra.line_radiance primitive."""
    transitions = list(dataset.snapshot.transitions)
    if not transitions:
        return {}
    upper_column = np.asarray(
        [float(population_by_level_m3[t.upper_level_id]) * line_of_sight_m for t in transitions],
        dtype=np.float64,
    )
    a_values = np.asarray([float(t.einstein_a_s) for t in transitions], dtype=np.float64)
    wavelengths_m = np.asarray([float(t.wavelength_nm) * 1e-9 for t in transitions], dtype=np.float64)
    radiance = line_radiance(upper_column, a_values, wavelengths_m)
    return {t.transition_id: float(value) for t, value in zip(transitions, radiance, strict=True)}


def band_radiance_sum(
    dataset: AtomicKineticDataset,
    line_radiance_by_id: Mapping[str, float],
    *,
    min_nm: float,
    max_nm: float,
) -> float:
    return float(
        sum(
            float(line_radiance_by_id.get(t.transition_id, 0.0))
            for t in dataset.snapshot.transitions
            if min_nm <= float(t.wavelength_nm) <= max_nm
        )
    )


def key_line_radiances(
    dataset: AtomicKineticDataset,
    line_radiance_by_id: Mapping[str, float],
) -> dict[str, float]:
    values, missing, _reasons = key_line_radiances_checked(dataset, line_radiance_by_id)
    if missing:
        raise ValueError(f"key-line transitions missing or invalid: {missing}")
    return values


def key_line_radiances_checked(
    dataset: AtomicKineticDataset,
    line_radiance_by_id: Mapping[str, float],
) -> tuple[dict[str, float], list[str], dict[str, str]]:
    """Return present key-line radiances and explicit missing/invalid markers."""
    levels = {level.level_id: level for level in dataset.snapshot.levels}
    transitions = {t.transition_id: t for t in dataset.snapshot.transitions}
    values: dict[str, float] = {}
    missing: list[str] = []
    reasons: dict[str, str] = {}
    for name, spec in KEY_LINES.items():
        tid = str(spec["transition_id"])
        transition = transitions.get(tid)
        if transition is None:
            missing.append(name)
            reasons[name] = f"missing_transition:{tid}"
            continue
        if transition.upper_level_id not in levels:
            missing.append(name)
            reasons[name] = f"missing_upper_level:{transition.upper_level_id}"
            continue
        species = levels[transition.upper_level_id].species
        if str(species) != str(spec["species"]):
            missing.append(name)
            reasons[name] = f"species_mismatch:{species}!={spec['species']}"
            continue
        if str(transition.wavelength_medium.value) != "vacuum":
            missing.append(name)
            reasons[name] = f"wavelength_medium_not_vacuum:{transition.wavelength_medium.value}"
            continue
        if abs(float(transition.wavelength_nm) - float(spec["vacuum_nm"])) > 1e-3:
            missing.append(name)
            reasons[name] = f"vacuum_wavelength_mismatch:{transition.wavelength_nm}!={spec['vacuum_nm']}"
            continue
        radiance = line_radiance_by_id.get(tid)
        if radiance is None or not np.isfinite(float(radiance)) or float(radiance) < 0.0:
            missing.append(name)
            reasons[name] = f"missing_or_invalid_radiance:{tid}"
            continue
        values[name] = float(radiance)
    return values, missing, reasons
