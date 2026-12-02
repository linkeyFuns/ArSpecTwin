"""Opt-in cold-ion Bohm speed; no default mass or automatic wall closure."""

import math

ELEMENTARY_CHARGE_J_PER_EV = 1.602176634e-19


def cold_ion_bohm_speed(temperature_eV: float, ion_mass_kg: float) -> float:
    """Return sqrt(e Te / m) for the simple singly charged electropositive case.

    This reference does not account for finite ion temperature, collisions,
    magnetic fields, multiple ion species or a self-consistent sheath.
    """
    if any(
        isinstance(x, bool) or not math.isfinite(x) or x <= 0 for x in (temperature_eV, ion_mass_kg)
    ):
        raise ValueError("positive finite electron temperature and ion mass required")
    speed = math.sqrt(ELEMENTARY_CHARGE_J_PER_EV * temperature_eV / ion_mass_kg)
    if not math.isfinite(speed) or speed <= 0:
        raise ValueError("finite positive reference speed required")
    return speed
