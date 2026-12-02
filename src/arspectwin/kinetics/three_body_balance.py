"""Maxwellian continuum detailed balance for an explicitly specified channel."""

import math

from scipy.constants import elementary_charge, h, m_e


def three_body_from_ionization(
    ionization_coefficient_m3_s: float,
    temperature_eV: float,
    *,
    ionization_energy_eV: float,
    neutral_statistical_weight: int,
    ion_statistical_weight: int,
) -> float:
    """Return electron-assisted three-body coefficient in m^6/s, not radiative RR.

    beta=k*g_n/(2*g_ion)*(h^2/(2*pi*m_e*e*Te))^(3/2)*exp(chi/Te).
    The factor 2 accounts for free-electron spin. The electron gas must be dilute,
    nondegenerate and Maxwellian. k,chi and weights must describe the SAME channel
    and ionic-state convention. A documented effective ionic manifold is a model
    assumption, not an automatic choice of ground-ion or aggregate degeneracy.
    This routine neither checks physical provenance nor infers unresolved state
    branching, radiative recombination, wall returns or a valid total CR closure.
    For prescribed ne, the associated ion-return frequency is beta*ne^2.
    """
    scalars = (ionization_coefficient_m3_s, temperature_eV, ionization_energy_eV)
    if (
        any(isinstance(v, bool) or not math.isfinite(v) for v in scalars)
        or ionization_coefficient_m3_s < 0
        or temperature_eV <= 0
        or ionization_energy_eV <= 0
        or any(
            isinstance(g, bool) or not isinstance(g, int) or g <= 0
            for g in (neutral_statistical_weight, ion_statistical_weight)
        )
    ):
        raise ValueError(
            "finite nonnegative k,positive Te/energy and explicit integer weights required"
        )
    if ionization_coefficient_m3_s == 0:
        return 0.0
    log_beta = (
        math.log(ionization_coefficient_m3_s)
        + math.log(neutral_statistical_weight)
        - math.log(2)
        - math.log(ion_statistical_weight)
        + 1.5
        * (
            2 * math.log(h)
            - math.log(2 * math.pi * m_e * elementary_charge)
            - math.log(temperature_eV)
        )
        + ionization_energy_eV / temperature_eV
    )
    if not math.isfinite(log_beta):
        raise ValueError("three-body coefficient outside finite range")
    try:
        beta = math.exp(log_beta)
    except OverflowError as exc:
        raise ValueError("three-body coefficient overflow") from exc
    if beta == 0 or not math.isfinite(beta):
        raise ValueError("three-body coefficient underflow or overflow")
    return beta
