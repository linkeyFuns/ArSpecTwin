"""Physical emission-line broadening models for neutral Ar I and singly ionized Ar II.

All inputs and outputs use strict SI units (metres, kelvin, m^-3, eV, s^-1).
These models are additive Layer-2 physical utilities and do not alter legacy M1/M2
fixed-width defaults.

References and boundaries:
- Thermal Doppler broadening: Kunze (2009) *Introduction to Plasma Spectroscopy* Sec. 9.2;
  Maxwellian emitter velocity distribution with IUPAC argon atomic weight 39.948 u.
- Natural (radiative) broadening: Kunze (2009) Sec. 9.1; single-transition lower bound
  ``gamma_nat = lambda_0^2 * A_ul / (4 * pi * c)``.
- van der Waals pressure broadening (Ar-Ar neutral impact approximation): Lindholm-Foley
  theory, Kunze (2009) Eq. 9.57 / Konjevic (1999) *Phys. Rep.* 316, 339; neutral argon
  static dipole polarizability ``alpha_Ar = 1.6411e-30 m^3`` (NIST CCCBDB).
- Electron-impact Stark broadening: semi-empirical order-of-magnitude scaling following
  Griem (1974) / Konjevic et al. (2002) *J. Phys. Chem. Ref. Data* 31, 819. Explicitly
  tagged as ``semi_empirical_scaling`` rather than line-by-line experimental Stark tables.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.constants import atomic_mass, e, epsilon_0, hbar, physical_constants
from scipy.constants import c as speed_of_light
from scipy.constants import k as boltzmann_k

from arspectwin.schemas import AtomicLevel, Transition, WavelengthMedium

FloatArray = NDArray[np.float64]

# Fundamental constants and atomic reference values (SI).
ARGON_ATOMIC_MASS_U = 39.948
ARGON_MASS_KG = ARGON_ATOMIC_MASS_U * float(atomic_mass)
BOHR_RADIUS_M = float(physical_constants["Bohr radius"][0])
HYDROGEN_IONIZATION_EV = 13.59843449
AR_I_IONIZATION_EV = 15.7596119
AR_II_IONIZATION_EV = 27.62967
# Neutral Ar static dipole polarizability in SI volume units (m^3), NIST CCCBDB /
# Schwerdtfeger & Nagle (2019), 1.6411 A^3 = 1.6411e-30 m^3.
AR_STATIC_POLARIZABILITY_M3 = 1.6411e-30

# Semi-empirical Stark reference HWHM at n_e = 1e22 m^-3, T_e = 1.0 eV.
STARK_REF_NE_M3 = 1.0e22
STARK_REF_TE_EV = 1.0
STARK_AR_I_4P_HWHM_M = 5.0e-11
STARK_AR_II_4P_HWHM_M = 1.5e-11
STARK_AR_I_4P_NSTAR_REF = 2.30
STARK_AR_II_4P_NSTAR_REF = 2.58

_SUBSHELL_L: dict[str, int] = {"s": 0, "p": 1, "d": 2, "f": 3, "g": 4, "h": 5}
_OUTER_SUBSHELL_RE = re.compile(r"(\d+)([spdfgh])$", re.IGNORECASE)


def _species_ionization_and_charge(
    species: str,
    *,
    ionization_energy_eV: float | None = None,
    core_charge: float | None = None,
) -> tuple[float, float]:
    if ionization_energy_eV is not None or core_charge is not None:
        if ionization_energy_eV is None or core_charge is None:
            raise ValueError(
                "explicit species broadening requires both ionization_energy_eV and core_charge"
            )
        if not math.isfinite(ionization_energy_eV) or ionization_energy_eV <= 0.0:
            raise ValueError("ionization_energy_eV must be finite and positive")
        if not math.isfinite(core_charge) or core_charge <= 0.0:
            raise ValueError("core_charge must be finite and positive")
        return float(ionization_energy_eV), float(core_charge)
    normalized = species.strip().upper()
    if normalized == "AR I":
        return AR_I_IONIZATION_EV, 1.0
    if normalized == "AR II":
        return AR_II_IONIZATION_EV, 2.0
    raise ValueError(
        f"unsupported argon species for broadening: {species!r} requires explicit "
        "ionization_energy_eV and core_charge"
    )


def parse_outer_orbital_l(configuration: str | None) -> int:
    """Extract outer active-electron orbital quantum number l from a NIST configuration string."""

    text = (configuration or "").strip()
    token = text.split(".")[-1].strip() if "." in text else text
    match = _OUTER_SUBSHELL_RE.search(token)
    if match is None:
        return 1
    return _SUBSHELL_L.get(match.group(2).lower(), 1)


def effective_principal_quantum_number(
    energy_eV: float,
    *,
    species: str = "Ar I",
    ionization_energy_eV: float | None = None,
    core_charge: float | None = None,
) -> float:
    """Return hydrogenic effective principal quantum number n* = Z_c * sqrt(E_H / (E_ion - E))."""

    if not math.isfinite(energy_eV) or energy_eV < 0.0:
        raise ValueError("energy_eV must be finite and non-negative")
    e_ion, z_core = _species_ionization_and_charge(
        species,
        ionization_energy_eV=ionization_energy_eV,
        core_charge=core_charge,
    )
    binding = max(e_ion - energy_eV, 0.05)
    return float(z_core * math.sqrt(HYDROGEN_IONIZATION_EV / binding))


def mean_square_radius_m2(
    energy_eV: float,
    orbital_l: int,
    *,
    species: str = "Ar I",
    ionization_energy_eV: float | None = None,
    core_charge: float | None = None,
) -> float:
    """Hydrogenic mean-square orbital radius <R^2> in m^2 (Kunze 2009 Eq. 9.58)."""

    _, z_core = _species_ionization_and_charge(
        species,
        ionization_energy_eV=ionization_energy_eV,
        core_charge=core_charge,
    )
    n_star = effective_principal_quantum_number(
        energy_eV,
        species=species,
        ionization_energy_eV=ionization_energy_eV,
        core_charge=core_charge,
    )
    factor = max(5.0 * n_star * n_star + 1.0 - 3.0 * orbital_l * (orbital_l + 1), 1.0)
    return float(0.5 * (BOHR_RADIUS_M**2) / (z_core**2) * (n_star**2) * factor)


def thermal_doppler_sigma_m(
    wavelength_m: ArrayLike,
    gas_temperature_K: float,
    *,
    emitter_mass_kg: float = ARGON_MASS_KG,
) -> FloatArray:
    """Thermal Doppler Gaussian standard deviation sigma_D in metres."""

    wl = np.asarray(wavelength_m, dtype=np.float64)
    if not np.all(np.isfinite(wl)) or np.any(wl <= 0.0):
        raise ValueError("wavelength_m must be finite and positive")
    if not math.isfinite(gas_temperature_K) or gas_temperature_K <= 0.0:
        raise ValueError("gas_temperature_K must be finite and positive")
    if not math.isfinite(emitter_mass_kg) or emitter_mass_kg <= 0.0:
        raise ValueError("emitter_mass_kg must be finite and positive")
    factor = math.sqrt(
        float(boltzmann_k) * gas_temperature_K / (emitter_mass_kg * float(speed_of_light) ** 2)
    )
    return np.asarray(wl * factor, dtype=np.float64)


def natural_lorentz_hwhm_m(
    wavelength_m: ArrayLike,
    einstein_a_s: ArrayLike,
) -> FloatArray:
    """Single-transition natural (radiative) Lorentz HWHM in metres: lambda^2 * A / (4*pi*c)."""

    wl = np.asarray(wavelength_m, dtype=np.float64)
    a_val = np.asarray(einstein_a_s, dtype=np.float64)
    if not np.all(np.isfinite(wl)) or np.any(wl <= 0.0):
        raise ValueError("wavelength_m must be finite and positive")
    if not np.all(np.isfinite(a_val)) or np.any(a_val < 0.0):
        raise ValueError("einstein_a_s must be finite and non-negative")
    return np.asarray((wl * wl) * a_val / (4.0 * math.pi * float(speed_of_light)), dtype=np.float64)


def van_der_waals_lorentz_hwhm_m(
    wavelength_m: ArrayLike,
    upper_energy_eV: ArrayLike,
    lower_energy_eV: ArrayLike,
    upper_orbital_l: ArrayLike,
    lower_orbital_l: ArrayLike,
    *,
    neutral_argon_density_m3: float,
    gas_temperature_K: float,
    species: str = "Ar I",
    emitter_mass_kg: float | None = None,
    perturber_mass_kg: float | None = None,
    perturber_density_m3: float | None = None,
    perturber_static_polarizability_m3: float | None = None,
    ionization_energy_eV: float | None = None,
    core_charge: float | None = None,
) -> FloatArray:
    """van der Waals pressure broadening Lorentz HWHM in metres (Lindholm-Foley impact limit)."""

    wl = np.asarray(wavelength_m, dtype=np.float64)
    e_u = np.asarray(upper_energy_eV, dtype=np.float64)
    e_l = np.asarray(lower_energy_eV, dtype=np.float64)
    l_u = np.asarray(upper_orbital_l, dtype=np.int64)
    l_l = np.asarray(lower_orbital_l, dtype=np.int64)
    if not np.all(np.isfinite(wl)) or np.any(wl <= 0.0):
        raise ValueError("wavelength_m must be finite and positive")
    density = (
        float(neutral_argon_density_m3)
        if perturber_density_m3 is None
        else float(perturber_density_m3)
    )
    if not math.isfinite(density) or density < 0.0:
        raise ValueError("perturber density must be finite and non-negative")
    if not math.isfinite(gas_temperature_K) or gas_temperature_K <= 0.0:
        raise ValueError("gas_temperature_K must be finite and positive")
    if density == 0.0:
        return np.zeros_like(wl, dtype=np.float64)
    if emitter_mass_kg is not None and (
        not math.isfinite(emitter_mass_kg) or emitter_mass_kg <= 0.0
    ):
        raise ValueError("emitter_mass_kg must be finite and positive")
    if perturber_mass_kg is not None and (
        not math.isfinite(perturber_mass_kg) or perturber_mass_kg <= 0.0
    ):
        raise ValueError("perturber_mass_kg must be finite and positive")
    polarizability = (
        AR_STATIC_POLARIZABILITY_M3
        if perturber_static_polarizability_m3 is None
        else float(perturber_static_polarizability_m3)
    )
    if not math.isfinite(polarizability) or polarizability <= 0.0:
        raise ValueError("perturber_static_polarizability_m3 must be finite and positive")

    if emitter_mass_kg is None and perturber_mass_kg is None:
        reduced_mass = 0.5 * ARGON_MASS_KG
    else:
        emitter = ARGON_MASS_KG if emitter_mass_kg is None else emitter_mass_kg
        perturber = ARGON_MASS_KG if perturber_mass_kg is None else perturber_mass_kg
        reduced_mass = emitter * perturber / (emitter + perturber)
    v_bar = math.sqrt(8.0 * float(boltzmann_k) * gas_temperature_K / (math.pi * reduced_mass))
    coulomb_e2 = float(e) ** 2 / (4.0 * math.pi * float(epsilon_0))

    delta_r2 = np.empty_like(wl, dtype=np.float64)
    for idx in range(wl.size):
        ru2 = mean_square_radius_m2(
            float(e_u[idx]),
            int(l_u[idx]),
            species=species,
            ionization_energy_eV=ionization_energy_eV,
            core_charge=core_charge,
        )
        rl2 = mean_square_radius_m2(
            float(e_l[idx]),
            int(l_l[idx]),
            species=species,
            ionization_energy_eV=ionization_energy_eV,
            core_charge=core_charge,
        )
        delta_r2[idx] = abs(ru2 - rl2)

    delta_c6 = coulomb_e2 * polarizability * delta_r2
    delta_omega = 8.18 * np.power(delta_c6 / float(hbar), 0.4) * (v_bar**0.6) * density
    return np.asarray(
        (wl * wl) * delta_omega / (4.0 * math.pi * float(speed_of_light)),
        dtype=np.float64,
    )


def stark_lorentz_hwhm_m(
    wavelength_m: ArrayLike,
    upper_energy_eV: ArrayLike,
    *,
    electron_density_m3: float,
    electron_temperature_eV: float,
    species: str = "Ar I",
    ionization_energy_eV: float | None = None,
    core_charge: float | None = None,
    reference_hwhm_m: float | None = None,
    reference_nstar: float | None = None,
    reference_electron_density_m3: float = STARK_REF_NE_M3,
    reference_electron_temperature_eV: float = STARK_REF_TE_EV,
    temperature_exponent: float | None = None,
) -> FloatArray:
    """Semi-empirical electron-impact Stark broadening Lorentz HWHM in metres.

    Follows Griem (1974) / Konjevic et al. (2002) linear n_e scaling with weak T_e
    dependence and hydrogenic (n*_u)^4 upper-level scaling. Tagged explicitly as
    ``semi_empirical_scaling`` and not a substitute for line-specific Stark tables.
    Ar I/II defaults are retained for legacy callers; arbitrary species or line-specific
    data must be supplied explicitly by the caller.
    """

    wl = np.asarray(wavelength_m, dtype=np.float64)
    e_u = np.asarray(upper_energy_eV, dtype=np.float64)
    if not np.all(np.isfinite(wl)) or np.any(wl <= 0.0):
        raise ValueError("wavelength_m must be finite and positive")
    if not math.isfinite(electron_density_m3) or electron_density_m3 < 0.0:
        raise ValueError("electron_density_m3 must be finite and non-negative")
    if not math.isfinite(electron_temperature_eV) or electron_temperature_eV <= 0.0:
        raise ValueError("electron_temperature_eV must be finite and positive")
    if not math.isfinite(reference_electron_density_m3) or reference_electron_density_m3 <= 0.0:
        raise ValueError("reference_electron_density_m3 must be finite and positive")
    if (
        not math.isfinite(reference_electron_temperature_eV)
        or reference_electron_temperature_eV <= 0.0
    ):
        raise ValueError("reference_electron_temperature_eV must be finite and positive")
    if electron_density_m3 == 0.0:
        return np.zeros_like(wl, dtype=np.float64)

    explicit = any(
        value is not None
        for value in (
            ionization_energy_eV,
            core_charge,
            reference_hwhm_m,
            reference_nstar,
            temperature_exponent,
        )
    )
    if explicit:
        if (
            ionization_energy_eV is None
            or core_charge is None
            or reference_hwhm_m is None
            or reference_nstar is None
            or temperature_exponent is None
        ):
            raise ValueError(
                "explicit Stark parameters require ionization_energy_eV, core_charge, "
                "reference_hwhm_m, reference_nstar and temperature_exponent"
            )
        w0 = float(reference_hwhm_m)
        n_ref = float(reference_nstar)
        temp_exponent = float(temperature_exponent)
        if not math.isfinite(w0) or w0 <= 0.0:
            raise ValueError("reference_hwhm_m must be finite and positive")
        if not math.isfinite(n_ref) or n_ref <= 0.0:
            raise ValueError("reference_nstar must be finite and positive")
        if not math.isfinite(temp_exponent):
            raise ValueError("temperature_exponent must be finite")
    else:
        normalized = species.strip().upper()
        if normalized == "AR I":
            w0 = STARK_AR_I_4P_HWHM_M
            n_ref = STARK_AR_I_4P_NSTAR_REF
            temp_exponent = 0.25
        elif normalized == "AR II":
            w0 = STARK_AR_II_4P_HWHM_M
            n_ref = STARK_AR_II_4P_NSTAR_REF
            temp_exponent = -0.25
        else:
            raise ValueError(
                f"unsupported species for Stark broadening without explicit data: {species!r}"
            )

    n_stars = np.array(
        [
            effective_principal_quantum_number(
                float(val),
                species=species,
                ionization_energy_eV=ionization_energy_eV,
                core_charge=core_charge,
            )
            for val in e_u
        ],
        dtype=np.float64,
    )
    level_scale = np.clip((n_stars / n_ref) ** 4, 0.1, 100.0)
    ne_scale = electron_density_m3 / reference_electron_density_m3
    te_scale = (electron_temperature_eV / reference_electron_temperature_eV) ** temp_exponent
    return np.asarray(w0 * level_scale * ne_scale * te_scale, dtype=np.float64)


@dataclass(frozen=True)
class PhysicalBroadeningBreakdown:
    """Per-line physical broadening components in SI metres."""

    gaussian_sigma_m: FloatArray
    natural_hwhm_m: FloatArray
    van_der_waals_hwhm_m: FloatArray
    stark_hwhm_m: FloatArray
    manual_lorentz_hwhm_m: FloatArray
    total_lorentz_hwhm_m: FloatArray
    wavelength_medium: WavelengthMedium
    stark_model_tag: str = "semi_empirical_scaling"


def compute_physical_broadening(
    transitions: Sequence[Transition],
    levels_by_id: dict[str, AtomicLevel],
    *,
    wavelength_medium: WavelengthMedium | str,
    species: str,
    gas_temperature_K: float,
    neutral_argon_density_m3: float,
    electron_density_m3: float,
    electron_temperature_eV: float,
    include_natural: bool = True,
    include_van_der_waals: bool = True,
    include_stark: bool = True,
    extra_lorentz_hwhm_m: float = 0.0,
) -> PhysicalBroadeningBreakdown:
    """Compute per-line Gaussian and Lorentzian broadening components for argon transitions.

    Requires an explicit ``wavelength_medium`` matching the selected transitions and
    evaluates the broadening formulas directly at ``tr.wavelength_nm`` in that medium.
    """

    medium = WavelengthMedium(wavelength_medium)
    if not transitions:
        raise ValueError("at least one transition is required")
    transition_media = {tr.wavelength_medium for tr in transitions}
    if len(transition_media) > 1:
        raise ValueError("selected transitions must use one wavelength-medium convention")
    if next(iter(transition_media)) is not medium:
        raise ValueError("transition and broadening wavelength media differ")
    if not math.isfinite(extra_lorentz_hwhm_m) or extra_lorentz_hwhm_m < 0.0:
        raise ValueError("extra_lorentz_hwhm_m must be finite and non-negative")

    wl_m = np.array([tr.wavelength_nm * 1.0e-9 for tr in transitions], dtype=np.float64)
    a_s = np.array([tr.einstein_a_s for tr in transitions], dtype=np.float64)
    e_u = np.array(
        [levels_by_id[tr.upper_level_id].energy_eV for tr in transitions], dtype=np.float64
    )
    e_l = np.array(
        [levels_by_id[tr.lower_level_id].energy_eV for tr in transitions], dtype=np.float64
    )
    l_u = np.array(
        [
            parse_outer_orbital_l(levels_by_id[tr.upper_level_id].configuration)
            for tr in transitions
        ],
        dtype=np.int64,
    )
    l_l = np.array(
        [
            parse_outer_orbital_l(levels_by_id[tr.lower_level_id].configuration)
            for tr in transitions
        ],
        dtype=np.int64,
    )

    sigma_d = thermal_doppler_sigma_m(wl_m, gas_temperature_K)
    gamma_nat = natural_lorentz_hwhm_m(wl_m, a_s) if include_natural else np.zeros_like(wl_m)
    gamma_vdw = (
        van_der_waals_lorentz_hwhm_m(
            wl_m,
            e_u,
            e_l,
            l_u,
            l_l,
            neutral_argon_density_m3=neutral_argon_density_m3,
            gas_temperature_K=gas_temperature_K,
            species=species,
        )
        if include_van_der_waals
        else np.zeros_like(wl_m)
    )
    gamma_stark = (
        stark_lorentz_hwhm_m(
            wl_m,
            e_u,
            electron_density_m3=electron_density_m3,
            electron_temperature_eV=electron_temperature_eV,
            species=species,
        )
        if include_stark
        else np.zeros_like(wl_m)
    )
    gamma_manual = np.full_like(wl_m, extra_lorentz_hwhm_m, dtype=np.float64)
    gamma_total = np.asarray(
        gamma_nat + gamma_vdw + gamma_stark + gamma_manual,
        dtype=np.float64,
    )
    return PhysicalBroadeningBreakdown(
        gaussian_sigma_m=sigma_d,
        natural_hwhm_m=gamma_nat,
        van_der_waals_hwhm_m=gamma_vdw,
        stark_hwhm_m=gamma_stark,
        manual_lorentz_hwhm_m=gamma_manual,
        total_lorentz_hwhm_m=gamma_total,
        wavelength_medium=medium,
    )


@dataclass(frozen=True)
class StarkLineParameters:
    """Explicit line-specific Stark scaling parameters from typed catalog data."""

    reference_hwhm_m: float
    reference_nstar: float
    reference_electron_density_m3: float
    reference_electron_temperature_eV: float
    temperature_exponent: float


def compute_species_physical_broadening(
    transitions: Sequence[Transition],
    levels_by_id: dict[str, AtomicLevel],
    *,
    wavelength_medium: WavelengthMedium | str,
    species: str,
    gas_temperature_K: float,
    emitter_mass_kg: float,
    ionization_energy_eV: float,
    core_charge: float,
    electron_density_m3: float,
    electron_temperature_eV: float,
    perturber_density_m3: float = 0.0,
    perturber_mass_kg: float | None = None,
    perturber_static_polarizability_m3: float | None = None,
    include_natural: bool = True,
    include_van_der_waals: bool = False,
    include_stark: bool = False,
    extra_lorentz_hwhm_m: float = 0.0,
    stark_parameters: Sequence[StarkLineParameters | None] | None = None,
) -> PhysicalBroadeningBreakdown:
    """Species-parameterized physical broadening built from the existing formulas.

    Unlike the legacy Ar wrapper, every species-specific constant must be supplied by
    typed catalog data.  Missing Stark data for a line or van der Waals collision pair
    data fails closed instead of reusing Argon constants.
    """

    medium = WavelengthMedium(wavelength_medium)
    if not transitions:
        raise ValueError("at least one transition is required")
    transition_media = {tr.wavelength_medium for tr in transitions}
    if len(transition_media) > 1:
        raise ValueError("selected transitions must use one wavelength-medium convention")
    if next(iter(transition_media)) is not medium:
        raise ValueError("transition and broadening wavelength media differ")
    if not math.isfinite(extra_lorentz_hwhm_m) or extra_lorentz_hwhm_m < 0.0:
        raise ValueError("extra_lorentz_hwhm_m must be finite and non-negative")
    if not math.isfinite(emitter_mass_kg) or emitter_mass_kg <= 0.0:
        raise ValueError("emitter_mass_kg must be finite and positive")
    if perturber_mass_kg is not None and (
        not math.isfinite(perturber_mass_kg) or perturber_mass_kg <= 0.0
    ):
        raise ValueError("perturber_mass_kg must be finite and positive")
    if not math.isfinite(gas_temperature_K) or gas_temperature_K <= 0.0:
        raise ValueError("gas_temperature_K must be finite and positive")

    wl_m = np.array([tr.wavelength_nm * 1.0e-9 for tr in transitions], dtype=np.float64)
    a_s = np.array([tr.einstein_a_s for tr in transitions], dtype=np.float64)
    e_u = np.array(
        [levels_by_id[tr.upper_level_id].energy_eV for tr in transitions], dtype=np.float64
    )
    e_l = np.array(
        [levels_by_id[tr.lower_level_id].energy_eV for tr in transitions], dtype=np.float64
    )
    l_u = np.array(
        [
            parse_outer_orbital_l(levels_by_id[tr.upper_level_id].configuration)
            for tr in transitions
        ],
        dtype=np.int64,
    )
    l_l = np.array(
        [
            parse_outer_orbital_l(levels_by_id[tr.lower_level_id].configuration)
            for tr in transitions
        ],
        dtype=np.int64,
    )

    sigma_d = thermal_doppler_sigma_m(wl_m, gas_temperature_K, emitter_mass_kg=emitter_mass_kg)
    gamma_nat = natural_lorentz_hwhm_m(wl_m, a_s) if include_natural else np.zeros_like(wl_m)
    if include_van_der_waals:
        if perturber_static_polarizability_m3 is None:
            raise ValueError(
                "van der Waals broadening requires explicit perturber_static_polarizability_m3"
            )
        if perturber_mass_kg is None:
            raise ValueError("van der Waals broadening requires explicit perturber_mass_kg")
        for transition in transitions:
            for level_id in (transition.upper_level_id, transition.lower_level_id):
                level = levels_by_id[level_id]
                if not (level.configuration or "").strip():
                    raise ValueError(
                        "van der Waals broadening requires explicit outer configuration for "
                        f"state {level_id!r} (transition {transition.transition_id!r})"
                    )
        gamma_vdw = van_der_waals_lorentz_hwhm_m(
            wl_m,
            e_u,
            e_l,
            l_u,
            l_l,
            neutral_argon_density_m3=perturber_density_m3,
            gas_temperature_K=gas_temperature_K,
            species=species,
            emitter_mass_kg=emitter_mass_kg,
            perturber_mass_kg=perturber_mass_kg,
            perturber_density_m3=perturber_density_m3,
            perturber_static_polarizability_m3=perturber_static_polarizability_m3,
            ionization_energy_eV=ionization_energy_eV,
            core_charge=core_charge,
        )
    else:
        gamma_vdw = np.zeros_like(wl_m)
    if include_stark:
        if stark_parameters is None or len(stark_parameters) != len(transitions):
            raise ValueError(
                "Stark broadening requires one explicit line parameter record per transition"
            )
        gamma_parts = []
        for tr, params in zip(transitions, stark_parameters, strict=True):
            if params is None:
                raise ValueError(
                    f"Stark broadening lacks explicit line data for transition {tr.transition_id!r}"
                )
            gamma_parts.append(
                float(
                    stark_lorentz_hwhm_m(
                        np.array([tr.wavelength_nm * 1.0e-9], dtype=np.float64),
                        np.array([levels_by_id[tr.upper_level_id].energy_eV], dtype=np.float64),
                        electron_density_m3=electron_density_m3,
                        electron_temperature_eV=electron_temperature_eV,
                        species=species,
                        ionization_energy_eV=ionization_energy_eV,
                        core_charge=core_charge,
                        reference_hwhm_m=params.reference_hwhm_m,
                        reference_nstar=params.reference_nstar,
                        reference_electron_density_m3=params.reference_electron_density_m3,
                        reference_electron_temperature_eV=params.reference_electron_temperature_eV,
                        temperature_exponent=params.temperature_exponent,
                    )[0]
                )
            )
        gamma_stark = np.asarray(gamma_parts, dtype=np.float64)
    else:
        gamma_stark = np.zeros_like(wl_m)
    gamma_manual = np.full_like(wl_m, extra_lorentz_hwhm_m, dtype=np.float64)
    gamma_total = np.asarray(
        gamma_nat + gamma_vdw + gamma_stark + gamma_manual,
        dtype=np.float64,
    )
    return PhysicalBroadeningBreakdown(
        gaussian_sigma_m=sigma_d,
        natural_hwhm_m=gamma_nat,
        van_der_waals_hwhm_m=gamma_vdw,
        stark_hwhm_m=gamma_stark,
        manual_lorentz_hwhm_m=gamma_manual,
        total_lorentz_hwhm_m=gamma_total,
        wavelength_medium=medium,
        stark_model_tag="line_specific_semi_empirical_scaling",
    )
