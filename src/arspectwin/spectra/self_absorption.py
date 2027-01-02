"""Uniform-slab line self-absorption optical depth for controlled Layer-2 simulations.

Delegates radiative transfer to ``arspectwin.spectra.transfer.propagate_uniform_slab_on_grid``
without modifying ``spectra/transfer.py`` or ``spectra/tau.py`` (which keeps real calibrated tau
derivation explicitly blocked).

Physical formula (Kunze 2009 Sec. 3.3 / Thorne 1988):
    kappa_ul(lambda) = (lambda_0^4 / (8 * pi * c)) * (g_u / g_l) * A_ul
                       * n_l * (1 - (g_l * n_u) / (g_u * n_l)) * phi_lambda(lambda)
    tau(lambda)      = L * sum_ul max(kappa_ul(lambda), 0)

All results are strictly ``simulation_assumption_only``; negative absorption (lasing/gain) is
outside the uniform non-scattering slab model and clamped to zero with an explicit counter.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.constants import c as speed_of_light
from scipy.special import erfcx, ive, wofz
from scipy.special import voigt_profile as scipy_voigt_profile

from arspectwin.schemas import AtomicLevel, Transition, WavelengthMedium
from arspectwin.spectra.lines import voigt_profile
from arspectwin.spectra.transfer import GridUniformSlabTransfer, propagate_uniform_slab_on_grid

FloatArray = NDArray[np.float64]

_GL96_NODES, _GL96_RAW_WEIGHTS = np.polynomial.legendre.leggauss(96)
_GL96_THETA = 0.25 * math.pi * (_GL96_NODES + 1.0)
_GL96_WEIGHTS = 0.25 * math.pi * _GL96_RAW_WEIGHTS
_GL96_TAN = np.tan(_GL96_THETA)
_GL96_SEC2 = 1.0 / np.square(np.cos(_GL96_THETA))


def voigt_slab_escape_factor(
    tau0: ArrayLike,
    sigma_m: ArrayLike,
    gamma_m: ArrayLike,
) -> FloatArray:
    """Return exact line-integrated uniform-slab escape factor Theta(tau0, a).

    Evaluates integral phi_V(lambda) * (1 - exp(-tau0 * phi_V / phi_V0))
    / (tau0 * phi_V / phi_V0) d(lambda) for vectorized Voigt profiles.
    Negative or zero tau0 returns 1.0 (consistent with the non-gain slab contract).
    """
    tau_arr, sigma_arr, gamma_arr = np.broadcast_arrays(
        np.asarray(tau0, dtype=np.float64),
        np.asarray(sigma_m, dtype=np.float64),
        np.asarray(gamma_m, dtype=np.float64),
    )
    if (
        not np.all(np.isfinite(tau_arr))
        or not np.all(np.isfinite(sigma_arr))
        or not np.all(np.isfinite(gamma_arr))
    ):
        raise ValueError("tau0, sigma_m and gamma_m must be finite")
    if np.any(sigma_arr < 0.0) or np.any(gamma_arr < 0.0) or np.any(sigma_arr + gamma_arr <= 0.0):
        raise ValueError("sigma_m and gamma_m must be nonnegative with positive sum")

    out = np.ones(tau_arr.shape, dtype=np.float64)
    if tau_arr.size == 0:
        return out

    tau_flat = tau_arr.ravel()
    sigma_flat = sigma_arr.ravel()
    gamma_flat = gamma_arr.ravel()
    out_flat = out.ravel()

    pos = tau_flat > 0.0
    lorentz = pos & (sigma_flat == 0.0)
    if np.any(lorentz):
        half_tau = 0.5 * tau_flat[lorentz]
        asymp = half_tau >= 1.0e8
        vals = np.empty_like(half_tau)
        if np.any(~asymp):
            ht_lo = half_tau[~asymp]
            vals[~asymp] = ive(0, ht_lo) + ive(1, ht_lo)
        if np.any(asymp):
            ht_hi = half_tau[asymp]
            vals[asymp] = np.sqrt(2.0 / (math.pi * ht_hi)) * (1.0 - 1.0 / (8.0 * ht_hi))
        out_flat[lorentz] = np.clip(vals, 0.0, 1.0)

    small = pos & (sigma_flat > 0.0) & (tau_flat < 1.0e-6)
    if np.any(small):
        s_val = sigma_flat[small]
        g_val = gamma_flat[small]
        phi0 = scipy_voigt_profile(0.0, s_val, g_val)
        phi_conv0 = scipy_voigt_profile(0.0, math.sqrt(2.0) * s_val, 2.0 * g_val)
        out_flat[small] = np.clip(1.0 - 0.5 * tau_flat[small] * phi_conv0 / phi0, 0.0, 1.0)

    general = pos & (sigma_flat > 0.0) & (tau_flat >= 1.0e-6)
    if np.any(general):
        idx_gen = np.flatnonzero(general)
        chunk_size = 2048
        sqrt_pi = math.sqrt(math.pi)
        for start in range(0, idx_gen.size, chunk_size):
            sl = idx_gen[start : start + chunk_size]
            t = tau_flat[sl]
            a = gamma_flat[sl] / (math.sqrt(2.0) * sigma_flat[sl])
            h0 = erfcx(a)
            u_wing = np.sqrt(np.maximum(0.0, t * a / (sqrt_pi * h0)))
            u_scale = np.maximum(np.maximum(1.0, a), u_wing)
            u = u_scale[:, np.newaxis] * _GL96_TAN[np.newaxis, :]
            h = wofz(u + 1j * a[:, np.newaxis]).real
            integrand = (
                -np.expm1(-t[:, np.newaxis] * (h / h0[:, np.newaxis]))
                * u_scale[:, np.newaxis]
                * _GL96_SEC2[np.newaxis, :]
            )
            integral = integrand @ _GL96_WEIGHTS
            theta = (2.0 * h0 / (sqrt_pi * t)) * integral
            out_flat[sl] = np.clip(theta, 0.0, 1.0)

    return out


def _is_ar_i_4s_level(level: AtomicLevel) -> bool:
    if level.species.strip().upper() != "AR I":
        return False
    cfg = (level.configuration or "").strip()
    outer = cfg.split(".")[-1].strip() if "." in cfg else cfg
    return outer == "4s"


def boltzmann_level_densities(
    levels: Sequence[AtomicLevel],
    *,
    species_density_m3: float,
    excitation_temperature_eV: float,
    partition_function: float,
) -> dict[str, float]:
    """Compute per-level Boltzmann number densities n_i = n_tot * g_i * exp(-E_i/T_exc) / Z."""

    if not math.isfinite(species_density_m3) or species_density_m3 < 0.0:
        raise ValueError("species_density_m3 must be finite and non-negative")
    if not math.isfinite(excitation_temperature_eV) or excitation_temperature_eV <= 0.0:
        raise ValueError("excitation_temperature_eV must be finite and positive")
    if not math.isfinite(partition_function) or partition_function <= 0.0:
        raise ValueError("partition_function must be finite and positive")

    return {
        lvl.level_id: float(
            species_density_m3
            * float(lvl.degeneracy)
            * math.exp(-lvl.energy_eV / excitation_temperature_eV)
            / partition_function
        )
        for lvl in levels
    }


def apply_ar_i_4s_density_override(
    level_densities_m3: dict[str, float],
    levels_by_id: dict[str, AtomicLevel],
    *,
    total_4s_density_m3: float,
) -> dict[str, float]:
    """Override Ar I 4s lower-level densities proportionally to statistical weight g_l.

    Used to model magnetron sputtering 4s metastable/resonance accumulation driving
    4p -> 4s self-absorption (e.g. 811.5 nm, 763.5 nm, 750.4 nm).
    """

    if not math.isfinite(total_4s_density_m3) or total_4s_density_m3 < 0.0:
        raise ValueError("total_4s_density_m3 must be finite and non-negative")
    updated = dict(level_densities_m3)
    four_s_levels = [lvl for lvl in levels_by_id.values() if _is_ar_i_4s_level(lvl)]
    if not four_s_levels:
        return updated
    total_g = sum(float(lvl.degeneracy) for lvl in four_s_levels)
    for lvl in four_s_levels:
        updated[lvl.level_id] = float(total_4s_density_m3 * float(lvl.degeneracy) / total_g)
    return updated


@dataclass(frozen=True)
class SelfAbsorptionResult:
    """Optical depth and uniform-slab emergent spectrum under controlled simulation assumptions."""

    transfer: GridUniformSlabTransfer
    line_center_optical_depth: FloatArray
    line_center_transmission: FloatArray
    max_line_center_optical_depth: float
    optically_thick_line_count: int
    inverted_line_count: int
    thin_integrated_radiance_W_m2_sr: float
    emergent_integrated_radiance_W_m2_sr: float
    total_transmission_ratio: float
    simulation_assumption_only: bool = True


def signed_line_center_optical_depth(
    centers_vac_m: FloatArray,
    einstein_a_s: FloatArray,
    lower_m3: FloatArray,
    upper_m3: FloatArray,
    weight_ratio: FloatArray,
    sigma_m: FloatArray,
    gamma_m: FloatArray,
    line_of_sight_m: float,
) -> FloatArray:
    """Return dimensionless isolated line center optical depths, including negative values.

    The population difference is evaluated directly so an empty lower level
    and a populated upper level still yield a finite negative optical depth.
    """
    peak_m_inv = scipy_voigt_profile(0.0, sigma_m, gamma_m)
    return np.asarray(
        centers_vac_m**4 * einstein_a_s * (weight_ratio * lower_m3 - upper_m3)
        * line_of_sight_m * peak_m_inv / (8.0 * math.pi * float(speed_of_light)),
        dtype=np.float64,
    )


def compute_uniform_slab_self_absorption(
    wavelength_m: ArrayLike,
    thin_spectral_density_W_m2_sr_m: ArrayLike,
    transitions: Sequence[Transition],
    levels_by_id: dict[str, AtomicLevel],
    *,
    lower_level_densities_m3: dict[str, float],
    upper_level_densities_m3: dict[str, float],
    gaussian_sigma_m: ArrayLike,
    lorentz_hwhm_m: ArrayLike,
    line_of_sight_m: float,
    wavelength_medium: WavelengthMedium | str,
) -> SelfAbsorptionResult:
    """Compute per-line optical depth tau(lambda) and propagate through a uniform slab."""

    medium = WavelengthMedium(wavelength_medium)
    transition_media = {transition.wavelength_medium for transition in transitions}
    if len(transition_media) > 1:
        raise ValueError("selected transitions must use one wavelength-medium convention")
    if transition_media and next(iter(transition_media)) is not medium:
        raise ValueError("transition and self-absorption wavelength media differ")

    wl = np.asarray(wavelength_m, dtype=np.float64)
    thin = np.asarray(thin_spectral_density_W_m2_sr_m, dtype=np.float64)
    sigmas = np.asarray(gaussian_sigma_m, dtype=np.float64)
    gammas = np.asarray(lorentz_hwhm_m, dtype=np.float64)
    if wl.ndim != 1 or thin.shape != wl.shape:
        raise ValueError("wavelength_m and thin_spectral_density must be matching 1-D arrays")
    if not math.isfinite(line_of_sight_m) or line_of_sight_m <= 0.0:
        raise ValueError("line_of_sight_m must be finite and positive")
    if sigmas.size != len(transitions) or gammas.size != len(transitions):
        raise ValueError("broadening arrays must match transitions length")

    tau_grid = np.zeros_like(wl, dtype=np.float64)
    line_tau0 = np.zeros(len(transitions), dtype=np.float64)
    line_trans = np.ones(len(transitions), dtype=np.float64)
    inverted_count = 0

    prefactor_const = 1.0 / (8.0 * math.pi * float(speed_of_light))

    for idx, (tr, sigma_m, gamma_m) in enumerate(zip(transitions, sigmas, gammas, strict=True)):
        up = levels_by_id[tr.upper_level_id]
        lo = levels_by_id[tr.lower_level_id]
        n_l = float(lower_level_densities_m3.get(tr.lower_level_id, 0.0))
        n_u = float(upper_level_densities_m3.get(tr.upper_level_id, 0.0))
        if n_l <= 0.0:
            continue
        stim_factor = 1.0 - (float(lo.degeneracy) * n_u) / (float(up.degeneracy) * n_l)
        if stim_factor <= 0.0:
            inverted_count += 1
            continue

        center_m = tr.wavelength_nm * 1.0e-9
        # Integrated absorption coefficient K_ul = int kappa_ul d(lambda) [m^0 = dimensionless]
        k_int = (
            prefactor_const
            * (center_m**4)
            * (float(up.degeneracy) / float(lo.degeneracy))
            * tr.einstein_a_s
            * n_l
            * stim_factor
        )
        phi_grid = voigt_profile(wl, center_m, float(sigma_m), float(gamma_m))
        tau_grid += (k_int * line_of_sight_m) * phi_grid

        phi_center = float(
            voigt_profile(
                np.array([center_m], dtype=np.float64), center_m, float(sigma_m), float(gamma_m)
            )[0]
        )
        tau0 = float(k_int * line_of_sight_m * phi_center)
        line_tau0[idx] = tau0
        line_trans[idx] = float(-math.expm1(-tau0) / tau0) if tau0 > 0.0 else 1.0

    transfer = propagate_uniform_slab_on_grid(
        wl,
        thin,
        tau_grid,
        wavelength_medium=medium,
    )
    thin_integral = float(np.trapezoid(thin, wl))
    emergent_integral = float(np.trapezoid(transfer.emergent_spectral_radiance, wl))
    ratio = emergent_integral / thin_integral if thin_integral > 0.0 else 1.0

    return SelfAbsorptionResult(
        transfer=transfer,
        line_center_optical_depth=line_tau0,
        line_center_transmission=line_trans,
        max_line_center_optical_depth=float(np.max(line_tau0)) if line_tau0.size else 0.0,
        optically_thick_line_count=int(np.count_nonzero(line_tau0 > 0.1)),
        inverted_line_count=inverted_count,
        thin_integrated_radiance_W_m2_sr=thin_integral,
        emergent_integrated_radiance_W_m2_sr=emergent_integral,
        total_transmission_ratio=ratio,
    )
