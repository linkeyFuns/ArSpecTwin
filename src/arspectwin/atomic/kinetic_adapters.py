"""Provisional conversion skeletons for V0.10-F data intake (synthetic profile).

These helpers convert already-tabulated synthetic-fixture profiles and existing
LXCat cross-section records into validated ``KineticProcess`` entries. They do not
parse licensed OPEN-ADAS ``.dat`` files, infer level mappings, or apply new
collision-strength-to-rate formulas. Licensed parsers must populate the tabulated
profiles only after the corresponding written permission and scientific review.
"""

from __future__ import annotations

from itertools import pairwise
from math import isfinite
from typing import Literal

from arspectwin.atomic.kinetic_data import KineticProcess, ProcessKind
from arspectwin.atomic.lxcat import LXCatCollisionType, LXCatCrossSectionProcess

_LXCAT_KIND: dict[LXCatCollisionType, ProcessKind] = {
    LXCatCollisionType.EXCITATION: "excitation",
    LXCatCollisionType.IONIZATION: "ionization",
}


def _require_strictly_increasing(values: tuple[float, ...], label: str) -> None:
    if len(values) < 2:
        raise ValueError(f"{label} requires at least two grid points")
    if any(not isfinite(value) for value in values):
        raise ValueError(f"{label} must be finite")
    if any(left >= right for left, right in pairwise(values)):
        raise ValueError(f"{label} must increase strictly")


def adf04_process(
    *,
    process_id: str,
    from_level_id: str,
    to_level_id: str,
    kind: Literal["excitation", "deexcitation"],
    quantity: Literal["effective_collision_strength", "maxwellian_rate"],
    unit: Literal["1", "m3/s", "cm3/s"],
    temperature_eV: tuple[float, ...],
    values: tuple[float, ...],
    source_id: str,
) -> KineticProcess:
    """Convert a synthetic ADF04 profile without deriving new physical rates."""

    if quantity == "effective_collision_strength" and unit != "1":
        raise ValueError("ADF04 effective collision strength requires unit '1'")
    if quantity == "maxwellian_rate" and unit not in ("m3/s", "cm3/s"):
        raise ValueError("ADF04 rate tables require m3/s or cm3/s")
    temperature = tuple(float(value) for value in temperature_eV)
    _require_strictly_increasing(temperature, "ADF04 temperature grid")
    return KineticProcess(
        process_id=process_id,
        from_level_id=from_level_id,
        to_level_id=to_level_id,
        kind=kind,
        recombination_mechanism=None,
        quantity=quantity,
        unit=unit,
        axis="electron_temperature_eV",
        grid_eV=temperature,
        values=tuple(float(value) for value in values),
        source_id=source_id,
    )


def adf07_ionization_process(
    *,
    process_id: str,
    from_level_id: str,
    to_level_id: str,
    temperature_eV: tuple[float, ...],
    values: tuple[float, ...],
    unit: Literal["m3/s", "cm3/s"] = "cm3/s",
    source_id: str,
) -> KineticProcess:
    """Convert a synthetic ADF07 thermal ionization-coefficient profile."""

    temperature = tuple(float(value) for value in temperature_eV)
    _require_strictly_increasing(temperature, "ADF07 temperature grid")
    return KineticProcess(
        process_id=process_id,
        from_level_id=from_level_id,
        to_level_id=to_level_id,
        kind="ionization",
        recombination_mechanism=None,
        quantity="maxwellian_rate",
        unit=unit,
        axis="electron_temperature_eV",
        grid_eV=temperature,
        values=tuple(float(value) for value in values),
        source_id=source_id,
    )


def adf11_effective_process(
    *,
    process_id: str,
    from_level_id: str,
    to_level_id: str,
    kind: Literal["ionization", "recombination"],
    log_density_cm3: tuple[float, ...],
    log_temperature_eV: tuple[float, ...],
    coefficients_cm3_s: tuple[tuple[float, ...], ...],
    source_id: str,
) -> KineticProcess:
    """Convert a synthetic ADF11 log-grid block (temperature outer, density inner)."""

    density_log = tuple(float(value) for value in log_density_cm3)
    temperature_log = tuple(float(value) for value in log_temperature_eV)
    _require_strictly_increasing(density_log, "ADF11 log10 density grid")
    _require_strictly_increasing(temperature_log, "ADF11 log10 temperature grid")
    if len(coefficients_cm3_s) != len(temperature_log):
        raise ValueError("ADF11 coefficient table must have one row per temperature")
    density_m3 = tuple((10.0 ** value) * 1.0e6 for value in density_log)
    temperature_eV = tuple(10.0 ** value for value in temperature_log)
    if any(not isfinite(value) or value <= 0.0 for value in density_m3):
        raise ValueError("ADF11 density axis overflow after log conversion")
    if any(not isfinite(value) or value <= 0.0 for value in temperature_eV):
        raise ValueError("ADF11 temperature axis overflow after log conversion")
    flat: list[float] = []
    for row in coefficients_cm3_s:
        if len(row) != len(density_log):
            raise ValueError("ADF11 coefficient row length must match density grid")
        flat.extend(float(value) for value in row)
    return KineticProcess(
        process_id=process_id,
        from_level_id=from_level_id,
        to_level_id=to_level_id,
        kind=kind,
        recombination_mechanism="effective" if kind == "recombination" else None,
        quantity="effective_cr_rate",
        unit="cm3/s",
        axis="electron_temperature_eV",
        grid_eV=temperature_eV,
        density_grid_m3=density_m3,
        values=tuple(flat),
        source_id=source_id,
    )


def lxcat_cross_section_process(
    process: LXCatCrossSectionProcess,
    *,
    process_id: str,
    from_level_id: str,
    to_level_id: str,
    source_id: str,
) -> KineticProcess:
    """Bridge a parsed LXCat excitation/ionization cross section to kinetics schema."""

    kind = _LXCAT_KIND.get(process.collision_type)
    if kind is None:
        raise ValueError(
            f"unsupported LXCat collision type for kinetic intake: {process.collision_type}"
        )
    return KineticProcess(
        process_id=process_id,
        from_level_id=from_level_id,
        to_level_id=to_level_id,
        kind=kind,
        recombination_mechanism=None,
        quantity="cross_section",
        unit="m2",
        axis="electron_energy_eV",
        grid_eV=tuple(float(value) for value in process.energy_eV),
        values=tuple(float(value) for value in process.cross_section_m2),
        source_id=source_id,
    )
