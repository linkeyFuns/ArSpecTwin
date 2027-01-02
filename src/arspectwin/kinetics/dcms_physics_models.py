"""Opt-in L1 physics-driven electron energy-loss and magnetized transport models for DCMS.

Strict L0-L6 boundary: this L1 module imports only standard libraries, scientific
Python packages, L0 ``arspectwin.atomic`` / ``arspectwin.schemas``, and sibling L1
``arspectwin.kinetics`` modules. It never imports ``spectra`` or ``simulate``.

No restricted LXCat cross-section table is embedded in source code; callers must
supply a verified local file path (or an explicit synthetic table for tests).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np
from scipy.constants import Boltzmann, atomic_mass, c, elementary_charge, epsilon_0, h, m_e
from scipy.optimize import brentq
from scipy.special import erfc

from arspectwin.atomic.io import load_cross_section_snapshot, parse_yaml_mapping
from arspectwin.atomic.lxcat import LXCatCollisionType
from arspectwin.kinetics.bohm_reference import cold_ion_bohm_speed

ARGON_ATOMIC_MASS_U = 39.948
ARGON_MASS_KG = ARGON_ATOMIC_MASS_U * float(atomic_mass)
DEFAULT_PUECH_MANIFEST = Path("data/manifests/lxcat_puech_ar_complete_20260911.yaml")
DEFAULT_PUECH_RAW = Path("data/raw/lxcat_puech_ar_complete_20260911.txt")
DEFAULT_ION_NEUTRAL_CROSS_SECTION_M2 = 5.0e-19
PUECH_REFERENCE = (
    "V. Puech and L. Torchin, J. Phys. D: Appl. Phys. 19, 2309 (1986), "
    "elastic momentum-transfer cross section (LXCat Puech, corrected 2012-11-27)."
)
CrossFieldTransportModel = Literal["bohm_diffusion_v1", "classical_collisional_v1"]


@dataclass(frozen=True)
class ElasticCrossSectionTable:
    """Verified momentum-transfer cross-section table sigma_m(E) in SI units."""

    energy_eV: tuple[float, ...]
    sigma_m2: tuple[float, ...]
    source_sha256: str
    reference: str


@dataclass(frozen=True)
class ElasticLossResult:
    """Maxwellian or bi-Maxwellian elastic energy-loss diagnostics."""

    momentum_rate_m3_s: float
    loss_coefficient_W_m3: float
    lieberman_approx_loss_W_m3: float
    tail_fraction_above_emax: float
    grid_refinement_rel_diff: float
    energy_min_eV: float
    energy_max_eV: float


@dataclass(frozen=True)
class FloatingSheathResult:
    """Zero-net-current floating-sheath electron wall-energy diagnostics."""

    sheath_potential_eV: float
    mean_kinetic_energy_eV: float
    total_wall_energy_eV: float
    secondary_yield_input: float
    secondary_yield_effective: float
    secondary_yield_critical: float
    space_charge_limited: bool
    net_current_relative_residual: float


@dataclass(frozen=True)
class CylinderMagnetizedLossResult:
    """Heuristic magnetized cylindrical ion wall-loss diagnostics."""

    nu_wall_s: float
    volume_m3: float
    axial_area_m2: float
    radial_area_m2: float
    bohm_speed_m_s: float
    ion_mean_free_path_m: float
    h_axial: float
    h_radial_unmagnetized: float
    magnetization_factor: float
    bohm_diffusion_m2_s: float | None
    hall_electron: float | None
    hall_ion: float | None
    cross_field_transport_model: CrossFieldTransportModel


def _check_positive_finite(name: str, value: float) -> float:
    if isinstance(value, (bool, np.bool_)) or not math.isfinite(value) or value <= 0.0:
        raise ValueError(f"{name} must be finite and positive, got {value!r}")
    return float(value)


def _check_nonnegative_finite(name: str, value: float) -> float:
    if isinstance(value, (bool, np.bool_)) or not math.isfinite(value) or value < 0.0:
        raise ValueError(f"{name} must be finite and non-negative, got {value!r}")
    return float(value)


def _validate_bi_maxwellian(
    te_eV: float,
    hot_electron_fraction: float,
    hot_electron_temperature_eV: float | None,
) -> tuple[float, float, float]:
    tb = _check_positive_finite("te_eV", te_eV)
    fh = _check_nonnegative_finite("hot_electron_fraction", hot_electron_fraction)
    if fh >= 1.0:
        raise ValueError("hot_electron_fraction must lie in [0, 1)")
    if fh > 0.0:
        if hot_electron_temperature_eV is None:
            raise ValueError(
                "hot_electron_temperature_eV is required when hot_electron_fraction > 0"
            )
        th = _check_positive_finite("hot_electron_temperature_eV", hot_electron_temperature_eV)
        if th <= tb:
            raise ValueError("hot_electron_temperature_eV must exceed bulk te_eV")
    else:
        if hot_electron_temperature_eV is not None:
            raise ValueError("hot_electron_temperature_eV requires hot_electron_fraction > 0")
        th = tb
    return tb, fh, th


def load_local_puech_elastic_cross_section(
    manifest_path: Path = DEFAULT_PUECH_MANIFEST,
    raw_path: Path = DEFAULT_PUECH_RAW,
) -> ElasticCrossSectionTable:
    """Load and SHA-256 verify the local Puech Ar elastic momentum-transfer cross section."""
    if not manifest_path.is_file():
        raise FileNotFoundError(
            f"Puech manifest not found: {manifest_path} "
            "(restricted LXCat data must be supplied locally)"
        )
    if not raw_path.is_file():
        raise FileNotFoundError(
            f"Puech raw LXCat cross-section file not found: {raw_path} "
            "(restricted LXCat data is not bundled in source)"
        )
    manifest = parse_yaml_mapping(manifest_path.read_bytes(), "Puech LXCat manifest")
    raw_artifact = manifest.get("raw_artifact")
    if not isinstance(raw_artifact, dict) or not isinstance(raw_artifact.get("sha256"), str):
        raise ValueError(f"missing raw_artifact.sha256 in {manifest_path}")
    expected_sha = str(raw_artifact["sha256"])
    loaded = load_cross_section_snapshot(raw_path, expected_sha256=expected_sha)
    elastic_blocks = [
        proc
        for proc in loaded.dataset.processes
        if proc.collision_type is LXCatCollisionType.ELASTIC
    ]
    if len(elastic_blocks) != 1:
        raise ValueError(
            f"expected exactly 1 ELASTIC block in {raw_path}, found {len(elastic_blocks)}"
        )
    block = elastic_blocks[0]
    return ElasticCrossSectionTable(
        energy_eV=block.energy_eV,
        sigma_m2=block.cross_section_m2,
        source_sha256=loaded.file_hash,
        reference=PUECH_REFERENCE,
    )


def _maxwellian_tail_fraction(emax_eV: float, te_eV: float) -> float:
    x = emax_eV / te_eV
    if x <= 0.0:
        return 1.0
    tail = erfc(math.sqrt(x)) + 2.0 * math.sqrt(x / math.pi) * math.exp(-x)
    return float(max(0.0, min(1.0, tail)))


def _build_integration_grid(
    energy_eV: np.ndarray,
    te_eV: float,
    *,
    points_per_interval: int,
) -> np.ndarray:
    lo = float(energy_eV[0])
    hi = float(energy_eV[-1])
    segments: list[np.ndarray] = []
    # Include the original table knots exactly and refine each interval.
    for a, b in zip(energy_eV[:-1], energy_eV[1:], strict=True):
        if a > 0.0 and b / a > 1.5:
            segments.append(np.geomspace(float(a), float(b), points_per_interval, endpoint=False))
        else:
            segments.append(np.linspace(float(a), float(b), points_per_interval, endpoint=False))
    # Also ensure dense coverage around the thermal peak (0.05..20 Te).
    peak_hi = min(hi, 20.0 * te_eV)
    if peak_hi > lo:
        thermal = np.geomspace(max(lo, 1.0e-6 * te_eV), peak_hi, points_per_interval * 8)
    else:
        thermal = np.empty(0, dtype=np.float64)
    merged = np.unique(np.concatenate([*segments, thermal, np.array([hi], dtype=np.float64)]))
    return merged


def _integrate_single_maxwellian_elastic(
    energy_eV: np.ndarray,
    sigma_m2: np.ndarray,
    te_eV: float,
    tg_eV: float,
    ion_mass_kg: float,
    *,
    points_per_interval: int,
) -> tuple[float, float, float]:
    grid = _build_integration_grid(energy_eV, te_eV, points_per_interval=points_per_interval)
    sigma = np.interp(grid, energy_eV, sigma_m2)
    f_eedf = (2.0 / math.sqrt(math.pi)) * np.sqrt(grid) * (te_eV ** -1.5) * np.exp(-grid / te_eV)
    speed = np.sqrt(2.0 * float(elementary_charge) * grid / float(m_e))
    k_m = float(np.trapezoid(speed * sigma * f_eedf, grid))
    mass_ratio = 2.0 * float(m_e) / ion_mass_kg
    c_exact = float(
        mass_ratio
        * float(elementary_charge)
        * (1.0 - tg_eV / te_eV)
        * np.trapezoid(grid * speed * sigma * f_eedf, grid)
    )
    c_lieb = float(mass_ratio * 1.5 * float(elementary_charge) * (te_eV - tg_eV) * k_m)
    return k_m, c_exact, c_lieb


def compute_maxwellian_elastic_loss_coefficient(
    energy_eV: np.ndarray | tuple[float, ...],
    sigma_m2: np.ndarray | tuple[float, ...],
    te_eV: float,
    gas_temperature_K: float,
    *,
    ion_mass_kg: float = ARGON_MASS_KG,
    hot_electron_fraction: float = 0.0,
    hot_electron_temperature_eV: float | None = None,
) -> ElasticLossResult:
    """Compute exact Maxwellian / bi-Maxwellian elastic momentum-transfer energy loss.

    Uses the two-term Boltzmann / Fokker-Planck kernel for each Maxwellian component:
    C_el(Te, Tg) = (2 m_e / M) * e * (1 - Tg_eV / Te) * integral E v(E) sigma_m(E) f_M(E; Te) dE
    in units of W m^3 (power density is n_e * n_g * C_el). Zero identically at Te == Tg.
    No extrapolation beyond E_max.
    """
    tb, fh, th = _validate_bi_maxwellian(te_eV, hot_electron_fraction, hot_electron_temperature_eV)
    tg_k = _check_positive_finite("gas_temperature_K", gas_temperature_K)
    mass = _check_positive_finite("ion_mass_kg", ion_mass_kg)
    e_arr = np.asarray(energy_eV, dtype=np.float64)
    s_arr = np.asarray(sigma_m2, dtype=np.float64)
    if e_arr.ndim != 1 or s_arr.ndim != 1 or e_arr.size != s_arr.size or e_arr.size < 2:
        raise ValueError("elastic cross-section arrays must be 1-D equal length >= 2")
    if not np.all(np.isfinite(e_arr)) or not np.all(np.isfinite(s_arr)):
        raise ValueError("elastic cross-section arrays must be finite")
    if np.any(e_arr < 0.0) or np.any(np.diff(e_arr) <= 0.0):
        raise ValueError("elastic energy grid must be non-negative and strictly increasing")
    if np.any(s_arr < 0.0):
        raise ValueError("elastic cross section must be non-negative")

    tg_eV = tg_k * float(Boltzmann) / float(elementary_charge)
    emax = float(e_arr[-1])

    def _eval(pts: int) -> tuple[float, float, float, float]:
        kb, cb, lb = _integrate_single_maxwellian_elastic(
            e_arr, s_arr, tb, tg_eV, mass, points_per_interval=pts
        )
        tail = _maxwellian_tail_fraction(emax, tb)
        if fh > 0.0:
            kh, ch, lh = _integrate_single_maxwellian_elastic(
                e_arr, s_arr, th, tg_eV, mass, points_per_interval=pts
            )
            kb = (1.0 - fh) * kb + fh * kh
            cb = (1.0 - fh) * cb + fh * ch
            lb = (1.0 - fh) * lb + fh * lh
            tail = (1.0 - fh) * tail + fh * _maxwellian_tail_fraction(emax, th)
        return kb, cb, lb, tail

    k_c, c_c, l_c, tail = _eval(16)
    k_f, c_f, l_f, _ = _eval(32)
    denom = max(abs(c_f), 1.0e-300)
    rel_diff = abs(c_f - c_c) / denom
    if abs(k_f) > 0.0:
        rel_diff = max(rel_diff, abs(k_f - k_c) / abs(k_f))
    return ElasticLossResult(
        momentum_rate_m3_s=k_f,
        loss_coefficient_W_m3=c_f,
        lieberman_approx_loss_W_m3=l_f,
        tail_fraction_above_emax=tail,
        grid_refinement_rel_diff=rel_diff,
        energy_min_eV=float(e_arr[0]),
        energy_max_eV=emax,
    )


def compute_floating_sheath_wall_energy(
    te_eV: float,
    *,
    ion_mass_kg: float = ARGON_MASS_KG,
    secondary_yield: float = 0.0,
    hot_electron_fraction: float = 0.0,
    hot_electron_temperature_eV: float | None = None,
    kinetic_factor: float = 2.0,
) -> FloatingSheathResult:
    """Compute floating-sheath potential and escaping electron wall energy (eV).

    Follows Lieberman & Lichtenberg Eq. (6.2.17) and Hobbs & Wesson (1967)
    space-charge limitation: gamma_crit = 1 - 8.3 sqrt(m_e / M). Note that plugging
    gamma_crit into the non-SCL formula yields V_s / Te ≈ 1.197 (upper-bound
    approximation to the Hobbs & Wesson SCL limit ~1.02 Te).
    """
    tb, fh, th = _validate_bi_maxwellian(te_eV, hot_electron_fraction, hot_electron_temperature_eV)
    mass = _check_positive_finite("ion_mass_kg", ion_mass_kg)
    gamma_in = _check_nonnegative_finite("secondary_yield", secondary_yield)
    k_fac = _check_nonnegative_finite("kinetic_factor", kinetic_factor)

    gamma_crit = float(1.0 - 8.3 * math.sqrt(float(m_e) / mass))
    limited = gamma_in >= gamma_crit
    gamma_eff = gamma_crit if limited else gamma_in

    if fh == 0.0:
        v_s = 0.5 * tb * math.log((mass / (2.0 * math.pi * float(m_e))) * (1.0 - gamma_eff) ** 2)
        mean_k = k_fac * tb
        rhs = math.sqrt(2.0 * math.pi * float(m_e) / mass) / (1.0 - gamma_eff)
        lhs = math.exp(-v_s / tb)
        res = abs(lhs - rhs) / max(rhs, 1.0e-300)
    else:
        te_bohm_eff = 1.0 / ((1.0 - fh) / tb + fh / th)
        rhs = (
            math.sqrt(2.0 * math.pi * float(m_e) / mass)
            * math.sqrt(te_bohm_eff)
            / (1.0 - gamma_eff)
        )

        def flux_balance(vs: float) -> float:
            gb = (1.0 - fh) * math.sqrt(tb) * math.exp(-vs / tb)
            gh = fh * math.sqrt(th) * math.exp(-vs / th)
            return gb + gh - rhs

        lo = 0.0
        hi = 25.0 * th
        while flux_balance(hi) > 0.0 and hi < 200.0 * th:
            hi *= 2.0
        if flux_balance(lo) <= 0.0:
            raise ValueError(
                f"bi-Maxwellian floating sheath has no positive root at Te_b={tb}, Te_h={th}, "
                f"f_hot={fh}, gamma={gamma_eff}"
            )
        v_s = float(brentq(flux_balance, lo, hi, xtol=1.0e-12, maxiter=200))
        gb = (1.0 - fh) * math.sqrt(tb) * math.exp(-v_s / tb)
        gh = fh * math.sqrt(th) * math.exp(-v_s / th)
        mean_k = k_fac * (tb * gb + th * gh) / (gb + gh)
        res = abs(flux_balance(v_s)) / max(rhs, 1.0e-300)

    return FloatingSheathResult(
        sheath_potential_eV=float(v_s),
        mean_kinetic_energy_eV=float(mean_k),
        total_wall_energy_eV=float(mean_k + v_s),
        secondary_yield_input=gamma_in,
        secondary_yield_effective=gamma_eff,
        secondary_yield_critical=gamma_crit,
        space_charge_limited=limited,
        net_current_relative_residual=float(res),
    )


def compute_cylinder_bohm_magnetized_loss(
    *,
    radius_m: float,
    length_m: float,
    te_eV: float,
    neutral_density_m3: float,
    magnetic_field_T: float = 0.0,
    cross_field_transport_model: CrossFieldTransportModel = "bohm_diffusion_v1",
    ion_neutral_cross_section_m2: float = DEFAULT_ION_NEUTRAL_CROSS_SECTION_M2,
    axial_confinement_factor: float = 1.0,
    charge: int = 1,
    ion_mass_kg: float = ARGON_MASS_KG,
    electron_neutral_momentum_rate_m3_s: float | None = None,
) -> CylinderMagnetizedLossResult:
    """Compute heuristic magnetized cylindrical ion wall-loss frequency nu_wall (s^-1).

    Uses Lieberman & Lichtenberg (2005) finite-cylinder edge-to-center factors
    h_L = 0.86 / sqrt(3 + L / (2 lambda_i)), h_R0 = 0.80 / sqrt(4 + R / lambda_i).
    Cross-field reduction applies either Bohm diffusion (D_B = Te[eV] / (16 B),
    Gudmundsson 2020 PSST 29, 113001) or classical collisional reduction 1/(1 + Omega_e Omega_i).
    """
    r_m = _check_positive_finite("radius_m", radius_m)
    l_m = _check_positive_finite("length_m", length_m)
    te = _check_positive_finite("te_eV", te_eV)
    n_g = _check_positive_finite("neutral_density_m3", neutral_density_m3)
    b_t = _check_nonnegative_finite("magnetic_field_T", magnetic_field_T)
    sigma_in = _check_positive_finite("ion_neutral_cross_section_m2", ion_neutral_cross_section_m2)
    axial_fac = _check_positive_finite("axial_confinement_factor", axial_confinement_factor)
    mass = _check_positive_finite("ion_mass_kg", ion_mass_kg)
    if isinstance(charge, (bool, np.bool_)) or charge < 1:
        raise ValueError("charge must be an integer >= 1")
    if axial_fac > 1.0:
        raise ValueError("axial_confinement_factor must lie in (0, 1]")

    volume = math.pi * r_m * r_m * l_m
    area_axial = 2.0 * math.pi * r_m * r_m
    area_radial = 2.0 * math.pi * r_m * l_m
    u_bohm = cold_ion_bohm_speed(te, mass)
    lambda_i = 1.0 / (n_g * sigma_in)
    h_l = 0.86 / math.sqrt(3.0 + l_m / (2.0 * lambda_i))
    h_r0 = 0.80 / math.sqrt(4.0 + r_m / lambda_i)

    d_bohm: float | None = None
    hall_e: float | None = None
    hall_i: float | None = None
    if b_t == 0.0:
        f_mag = 1.0
    elif cross_field_transport_model == "bohm_diffusion_v1":
        d_bohm = te / (16.0 * b_t)
        f_mag = min(1.0, (d_bohm / r_m) / (h_r0 * u_bohm))
    elif cross_field_transport_model == "classical_collisional_v1":
        if electron_neutral_momentum_rate_m3_s is None:
            raise ValueError(
                "classical_collisional_v1 requires electron_neutral_momentum_rate_m3_s"
            )
        k_m = _check_positive_finite(
            "electron_neutral_momentum_rate_m3_s", electron_neutral_momentum_rate_m3_s
        )
        omega_ce = float(elementary_charge) * b_t / float(m_e)
        nu_m = n_g * k_m
        hall_e = omega_ce / nu_m
        omega_ci = float(charge) * float(elementary_charge) * b_t / mass
        # Thermal/Bohm ion-neutral collision frequency estimate.
        v_ion_eff = math.sqrt(u_bohm * u_bohm + 8.0 * float(Boltzmann) * 400.0 / (math.pi * mass))
        nu_in = n_g * sigma_in * v_ion_eff
        hall_i = omega_ci / nu_in
        f_mag = 1.0 / (1.0 + hall_e * hall_i)
    else:
        raise ValueError(
            f"unsupported cross_field_transport_model: {cross_field_transport_model!r}"
        )

    nu_wall = (
        math.sqrt(float(charge))
        * u_bohm
        * (axial_fac * h_l * area_axial + f_mag * h_r0 * area_radial)
        / volume
    )
    return CylinderMagnetizedLossResult(
        nu_wall_s=float(nu_wall),
        volume_m3=float(volume),
        axial_area_m2=float(area_axial),
        radial_area_m2=float(area_radial),
        bohm_speed_m_s=float(u_bohm),
        ion_mean_free_path_m=float(lambda_i),
        h_axial=float(h_l),
        h_radial_unmagnetized=float(h_r0),
        magnetization_factor=float(f_mag),
        bohm_diffusion_m2_s=d_bohm,
        hall_electron=hall_e,
        hall_ion=hall_i,
        cross_field_transport_model=cross_field_transport_model,
    )


def compute_kramers_free_free_coefficient(
    te_eV: float,
    *,
    gaunt_ff: float = 1.0,
    hot_electron_fraction: float = 0.0,
    hot_electron_temperature_eV: float | None = None,
) -> float:
    """Return total wavelength-integrated free-free bremsstrahlung coefficient (W m^3).

    Power density is n_e * sum_i(Z_i^2 * n_i) * C_ff. Derived from the exact
    wavelength integral of the continuum expression in docs/PHYSICS_MODELS.md
    (Rybicki & Lightman 1979 Eq. 5.14b / Kunze 2009 Section 6.2).
    """
    tb, fh, th = _validate_bi_maxwellian(te_eV, hot_electron_fraction, hot_electron_temperature_eV)
    g_ff = _check_positive_finite("gaunt_ff", gaunt_ff)
    e = float(elementary_charge)
    coulomb_denom = 3.0 * float(m_e) * float(c) ** 2 * (4.0 * math.pi * float(epsilon_0)) ** 3
    prefactor = (
        4.0
        * math.pi
        * (8.0 * e**6 / coulomb_denom)
        * math.sqrt(2.0 * math.pi / (3.0 * float(m_e)))
        / (float(h) * float(c))
    )

    def _single(te: float) -> float:
        return prefactor * g_ff * math.sqrt(e * te)

    c_b = _single(tb)
    if fh > 0.0:
        return float((1.0 - fh) * c_b + fh * _single(th))
    return float(c_b)


def compute_thermal_recombination_capture_eV(
    te_eV: float,
    *,
    hot_electron_fraction: float = 0.0,
    hot_electron_temperature_eV: float | None = None,
) -> float:
    """Return mean thermal electron kinetic energy (3/2 <Te>) lost per RR/DR capture (eV)."""
    tb, fh, th = _validate_bi_maxwellian(te_eV, hot_electron_fraction, hot_electron_temperature_eV)
    return float(1.5 * ((1.0 - fh) * tb + fh * th))
