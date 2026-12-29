# ruff: noqa: E501
"""Layer-6 physical intrinsic line broadening adapter for CR research spectra.

Reuses ``arspectwin.spectra.broadening`` without altering default ``thin_gaussian_v1``.
Supports:
- Thermal Doppler broadening (Gaussian sigma_D from gas_temperature_K, Ar mass 39.948 u).
- Total radiative lifetime natural Lorentz HWHM:
  gamma_nat,ul = lambda_0^2 * (sum_k A_uk + sum_j A_lj) / (4 * pi * c)
  (strictly >= single-transition lower bound lambda_0^2 * A_ul / (4 * pi * c)).
- Optional van der Waals pressure broadening (Ar-Ar neutral impact approximation using CR
  neutral Ar I density and gas_temperature_K).
- Optional semi-empirical electron-impact Stark broadening (explicitly tagged
  ``semi_empirical_scaling``).
- Optional manual Lorentz HWHM.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy.constants import c as speed_of_light

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.schemas import AtomicLevel, Transition, WavelengthMedium
from arspectwin.spectra.broadening import (
    parse_outer_orbital_l,
    stark_lorentz_hwhm_m,
    thermal_doppler_sigma_m,
    van_der_waals_lorentz_hwhm_m,
)
from arspectwin.spectra.lines import voigt_profile

FloatArray = NDArray[np.float64]


def _canonical_species_label(species: str) -> str | None:
    norm = species.strip().upper().replace(" ", "")
    if norm == "ARI":
        return "Ar I"
    if norm == "ARII":
        return "Ar II"
    return None


def _voigt_fwhm_estimate(sigma_m: float, gamma_m: float) -> float:
    """Olivero-Longbothum (1977) accurate Voigt FWHM approximation."""
    fg = 2.0 * math.sqrt(2.0 * math.log(2.0)) * sigma_m
    fl = 2.0 * gamma_m
    return 0.5346 * fl + math.sqrt(0.2166 * fl * fl + fg * fg)


@dataclass(frozen=True)
class CRLineBroadening:
    transition_ids: tuple[str, ...]
    sigma_m: FloatArray
    gamma_m: FloatArray
    summary: dict[str, Any]


def compute_cr_physical_broadening(
    dataset: AtomicKineticDataset,
    transitions: Sequence[Transition],
    centers_vac_m: FloatArray,
    *,
    gas_temperature_K: float,
    neutral_ar_density_m3: float,
    electron_density_m3: float,
    electron_temperature_eV: float,
    include_natural: bool = True,
    include_van_der_waals: bool = True,
    include_stark: bool = False,
    extra_lorentz_hwhm_nm: float = 0.0,
) -> CRLineBroadening:
    """Compute per-transition Gaussian sigma and Lorentz HWHM in vacuum metres."""
    if not math.isfinite(gas_temperature_K) or gas_temperature_K <= 0.0:
        raise ValueError("gas_temperature_K must be finite and positive")
    if not math.isfinite(extra_lorentz_hwhm_nm) or extra_lorentz_hwhm_nm < 0.0:
        raise ValueError("extra_lorentz_hwhm_nm must be finite and non-negative")

    n = len(transitions)
    levels: dict[str, AtomicLevel] = {lv.level_id: lv for lv in dataset.snapshot.levels}
    # Total radiative decay rate Gamma_k = sum_{j < k} A_{k->j} across the full model.
    total_decay_s: dict[str, float] = defaultdict(float)
    for tr in dataset.snapshot.transitions:
        total_decay_s[tr.upper_level_id] += float(tr.einstein_a_s)

    sigma_m = thermal_doppler_sigma_m(centers_vac_m, gas_temperature_K)
    gamma_nat = np.zeros(n, dtype=np.float64)
    gamma_vdw = np.zeros(n, dtype=np.float64)
    gamma_stark = np.zeros(n, dtype=np.float64)
    gamma_manual = np.full(n, extra_lorentz_hwhm_nm * 1e-9, dtype=np.float64)
    fallback_config_count = 0

    if include_natural and n > 0:
        decay_sum = np.array(
            [total_decay_s[t.upper_level_id] + total_decay_s[t.lower_level_id] for t in transitions],
            dtype=np.float64,
        )
        gamma_nat = (centers_vac_m * centers_vac_m) * decay_sum / (4.0 * math.pi * float(speed_of_light))

    if (include_van_der_waals or include_stark) and n > 0:
        indices_by_sp: dict[str, list[int]] = defaultdict(list)
        for i, tr in enumerate(transitions):
            lv_u = levels[tr.upper_level_id]
            lv_l = levels[tr.lower_level_id]
            if not lv_u.configuration or not lv_l.configuration:
                fallback_config_count += 1
            sp = _canonical_species_label(lv_u.species)
            if sp is not None:
                indices_by_sp[sp].append(i)
        for sp, idxs in indices_by_sp.items():
            idx_arr = np.asarray(idxs, dtype=np.int64)
            wl_sub = centers_vac_m[idx_arr]
            e_u = np.array([levels[transitions[i].upper_level_id].energy_eV for i in idxs], dtype=np.float64)
            e_l = np.array([levels[transitions[i].lower_level_id].energy_eV for i in idxs], dtype=np.float64)
            if include_van_der_waals and neutral_ar_density_m3 > 0.0:
                l_u = np.array(
                    [parse_outer_orbital_l(levels[transitions[i].upper_level_id].configuration) for i in idxs],
                    dtype=np.int64,
                )
                l_l = np.array(
                    [parse_outer_orbital_l(levels[transitions[i].lower_level_id].configuration) for i in idxs],
                    dtype=np.int64,
                )
                gamma_vdw[idx_arr] = van_der_waals_lorentz_hwhm_m(
                    wl_sub, e_u, e_l, l_u, l_l,
                    neutral_argon_density_m3=neutral_ar_density_m3,
                    gas_temperature_K=gas_temperature_K,
                    species=sp,
                )
            if include_stark and electron_density_m3 > 0.0:
                gamma_stark[idx_arr] = stark_lorentz_hwhm_m(
                    wl_sub, e_u,
                    electron_density_m3=electron_density_m3,
                    electron_temperature_eV=electron_temperature_eV,
                    species=sp,
                )

    gamma_tot = gamma_nat + gamma_vdw + gamma_stark + gamma_manual
    summary = {
        "policy": "physical_voigt_v1",
        "wavelength_medium": WavelengthMedium.VACUUM.value,
        "gas_temperature_K": float(gas_temperature_K),
        "neutral_ar_density_m3": float(neutral_ar_density_m3),
        "electron_density_m3": float(electron_density_m3),
        "include_natural": bool(include_natural),
        "natural_width_model": "total_radiative_lifetime_hwhm" if include_natural else "disabled",
        "include_van_der_waals": bool(include_van_der_waals),
        "include_stark": bool(include_stark),
        "stark_model_tag": "semi_empirical_scaling" if include_stark else "disabled",
        "extra_lorentz_hwhm_nm": float(extra_lorentz_hwhm_nm),
        "fallback_configuration_count": int(fallback_config_count),
        "median_doppler_sigma_nm": float(np.median(sigma_m) * 1e9) if n else 0.0,
        "median_natural_hwhm_nm": float(np.median(gamma_nat) * 1e9) if n else 0.0,
        "median_vdw_hwhm_nm": float(np.median(gamma_vdw) * 1e9) if n else 0.0,
        "median_stark_hwhm_nm": float(np.median(gamma_stark) * 1e9) if n else 0.0,
        "median_total_lorentz_hwhm_nm": float(np.median(gamma_tot) * 1e9) if n else 0.0,
        "min_voigt_fwhm_nm": (
            min(_voigt_fwhm_estimate(float(s), float(g)) for s, g in zip(sigma_m, gamma_tot, strict=True)) * 1e9
            if n else 0.0
        ),
    }
    return CRLineBroadening(
        transition_ids=tuple(t.transition_id for t in transitions),
        sigma_m=sigma_m,
        gamma_m=gamma_tot,
        summary=summary,
    )


def voigt_support_radius_m(sigma_m: float, gamma_m: float) -> float:
    """Support half-width capturing Gaussian core and Lorentz wings cleanly."""
    return max(8.0 * sigma_m, 50.0 * gamma_m)


def render_voigt_line(
    wavelength_m: FloatArray, center_m: float, sigma_m: float, gamma_m: float,
) -> FloatArray:
    """Evaluate area-normalized Voigt line profile in m^-1."""
    return np.asarray(voigt_profile(wavelength_m, center_m, sigma_m, gamma_m), dtype=np.float64)
