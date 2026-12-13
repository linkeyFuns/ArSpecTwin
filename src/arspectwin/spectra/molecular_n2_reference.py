"""Independent intermediate-coupling triplet 3Pi_u -> 3Pi_g reference spectrum (V07-D04).

Solves the exact 1x1 (J=0), 2x2 (J=1), and 3x3 (J>=2) Hund's case (a) spin-orbit plus
rotational Hamiltonian in the {|Omega=0>, |Omega=1>, |Omega=2>} basis for N2 C 3Pi_u -> B 3Pi_g,
and transforms the exact Wigner 3-j Hund's case (a) electric-dipole amplitudes into the
intermediate-coupling eigenbasis (Budo 1935; Kovacs 1969; Zare 1988).

Scientific purpose:
- Provides an independent physical reference containing F1/F2/F3 spin-orbit triplet splitting
  (A_0(C 3Pi_u) ~ 39.1 cm^-1, A_0(B 3Pi_g) ~ 42.2 cm^-1; Y = A/B ~ 21.5 and 25.9, Lofthus &
  Krupenie 1977 / Roux et al. 1993) plus all 9 main and 18 satellite rotational branches.
- In the exact limit A_upper = A_lower = 0, its summed rotational strengths and spectrum
  collapse identically to the Hund's case (b) spin-summed model in ``molecular_n2_sps.py``.
- Quantifies Hund's case (b) spectral residuals, finite-window / Lorentzian wing truncation,
  and cross-model rotational temperature recovery bias as a function of instrument resolution.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.constants import c as SPEED_OF_LIGHT
from scipy.constants import h as PLANCK_H
from scipy.constants import k as BOLTZMANN_K

from arspectwin.schemas import WavelengthMedium
from arspectwin.spectra.contract_v2 import (
    SpectralGridDeclaration,
    SpectrumV2,
    spectrum_v2,
)
from arspectwin.spectra.coordinates import SpectralDensityUnit, convert_wavelength_medium
from arspectwin.spectra.lines import voigt_profile
from arspectwin.spectra.molecular_n2_sps import (
    MolecularBandSystemCatalog,
    MolecularElectronicState,
    _is_finite_float,
    _voigt_fwhm_m,
    rotational_constants_cm1,
    vibrational_term_cm1,
)
from arspectwin.spectra.photon_energy import PhotonEnergyConvention

FloatArray = NDArray[np.float64]

_H_J_S = float(PLANCK_H)
_C_M_S = float(SPEED_OF_LIGHT)
_KB_J_K = float(BOLTZMANN_K)
_HC_CM_J = _H_J_S * _C_M_S * 100.0

# Published effective v=0 spin-orbit constants for N2 C 3Pi_u and B 3Pi_g (cm^-1),
# Lofthus & Krupenie (1977) JPCRD 6(1), 113-307; Roux, Michaud & Vervloet (1993).
DEFAULT_A0_C3PIU_CM1 = 39.1
DEFAULT_A0_B3PIG_CM1 = 42.2


@dataclass
class _RawTripletSpectrum:
    wavelength_m: FloatArray
    spectral_density_W_m2_sr_m: FloatArray
    wavelength_medium: WavelengthMedium
    photon_energy_convention: PhotonEnergyConvention


@dataclass(frozen=True)
class TripletRovibrationalLine:
    """One intermediate-coupling triplet (J', F_i') -> (J'', F_i'') line."""

    band_id: str
    j_upper: int
    j_lower: int
    f_upper: int  # 1, 2, or 3 (ordered by ascending energy at fixed J)
    f_lower: int
    branch_label: str  # e.g. P1, Q2, R3, P12, ...
    is_satellite: bool
    wavenumber_vac_cm1: float
    wavelength_vac_m: float
    honl_london_factor: float
    rotational_einstein_a_s: float
    upper_energy_cm1: float


@dataclass(frozen=True)
class TripletReferenceSpectrum:
    """Independent intermediate-coupling triplet 3Pi -> 3Pi reference spectrum."""

    catalog_id: str
    spin_orbit_upper_cm1: float
    spin_orbit_lower_cm1: float
    rotational_temperature_K: float
    upper_v0_column_density_m2: float
    rotational_partition_function: float
    tail_population_fraction: float
    band_ids: tuple[str, ...]
    lines: tuple[TripletRovibrationalLine, ...]
    spectrum_v2: SpectrumV2
    total_analytic_line_radiance_W_m2_sr: float
    integrated_window_radiance_W_m2_sr: float
    window_captured_fraction: float
    coupling_model: Literal["exact_3pi_intermediate_coupling_matrix"] = (
        "exact_3pi_intermediate_coupling_matrix"
    )
    evidence_level: Literal["E2"] = "E2"
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False


def triplet_pi_hamiltonian_cm1(
    j_val: int,
    bv_cm1: float,
    dv_cm1: float,
    a_so_cm1: float,
) -> tuple[FloatArray, tuple[int, ...]]:
    """Construct exact Hund's case (a) 3Pi rotational + spin-orbit Hamiltonian [cm^-1].

    Basis ordering: Omega in {0, 1, 2} subject to Omega <= J.
    Centrifugal distortion enters as ``-D_v * (H_rot / B_v)^2`` (exact rotational operator
    square, collapsing identically to ``-D_v [N(N+1) - 1]^2`` when ``A = 0``).
    """
    if type(j_val) is not int or j_val < 0:
        raise ValueError("total angular momentum J must be a nonnegative integer")
    x = float(j_val * (j_val + 1))
    if j_val == 0:
        h_rot = np.array([[x + 1.0]], dtype=np.float64)
        h_so = np.array([[-a_so_cm1]], dtype=np.float64)
        omegas: tuple[int, ...] = (0,)
    elif j_val == 1:
        c01 = -math.sqrt(2.0 * x)
        h_rot = np.array([[x + 1.0, c01], [c01, x + 1.0]], dtype=np.float64)
        h_so = np.array([[-a_so_cm1, 0.0], [0.0, 0.0]], dtype=np.float64)
        omegas = (0, 1)
    else:
        c01 = -math.sqrt(2.0 * x)
        c12 = -math.sqrt(2.0 * (x - 2.0))
        h_rot = np.array(
            [
                [x + 1.0, c01, 0.0],
                [c01, x + 1.0, c12],
                [0.0, c12, x - 3.0],
            ],
            dtype=np.float64,
        )
        h_so = np.diag(np.array([-a_so_cm1, 0.0, a_so_cm1], dtype=np.float64))
        omegas = (0, 1, 2)

    h_tot = h_so + bv_cm1 * h_rot - dv_cm1 * (h_rot @ h_rot)
    return np.asarray(h_tot, dtype=np.float64), omegas


def _wigner3j_delta_omega_zero(j_up: int, j_lo: int, omega: int) -> float:
    """Signed ``(-1)^(J'-Omega) * 3j(J', 1, J''; -Omega, 0, Omega)`` for Delta_Omega = 0."""
    if omega < 0 or omega > j_up or omega > j_lo:
        return 0.0
    if j_lo == j_up - 1:
        return math.sqrt((j_up * j_up - omega * omega) / (j_up * (2 * j_up + 1) * (2 * j_up - 1)))
    if j_lo == j_up:
        if j_up == 0:
            return 0.0
        return -omega / math.sqrt(j_up * (j_up + 1) * (2 * j_up + 1))
    if j_lo == j_up + 1:
        return -math.sqrt(
            ((j_up + 1) ** 2 - omega * omega) / ((j_up + 1) * (2 * j_up + 1) * (2 * j_up + 3))
        )
    return 0.0


def _solve_triplet_manifold(
    state: MolecularElectronicState,
    *,
    v: int,
    a_so_cm1: float,
    max_j: int,
) -> dict[int, tuple[FloatArray, FloatArray, tuple[int, ...]]]:
    bv, dv = rotational_constants_cm1(state, v)
    levels: dict[int, tuple[FloatArray, FloatArray, tuple[int, ...]]] = {}
    for j_val in range(0, max_j + 1):
        h_mat, omegas = triplet_pi_hamiltonian_cm1(j_val, bv, dv, a_so_cm1)
        evals, evecs = np.linalg.eigh(h_mat)
        levels[j_val] = (
            np.asarray(evals, dtype=np.float64),
            np.asarray(evecs, dtype=np.float64),
            omegas,
        )
    return levels


def _f_component_index(j_val: int, eig_idx: int) -> int:
    """Map sorted eigenvalue index at fixed J to spectroscopic F1/F2/F3 component."""
    if j_val == 0:
        return 3
    if j_val == 1:
        return 2 if eig_idx == 0 else 3
    return eig_idx + 1


def generate_n2_sps_triplet_lines(
    catalog: MolecularBandSystemCatalog,
    *,
    spin_orbit_upper_cm1: float = DEFAULT_A0_C3PIU_CM1,
    spin_orbit_lower_cm1: float = DEFAULT_A0_B3PIG_CM1,
    band_ids: tuple[str, ...] | None = None,
    max_j_upper: int = 60,
    min_line_strength: float = 1e-12,
) -> tuple[TripletRovibrationalLine, ...]:
    """Generate all intermediate-coupling main & satellite lines for 3Pi_u -> 3Pi_g."""
    if not _is_finite_float(spin_orbit_upper_cm1) or not _is_finite_float(spin_orbit_lower_cm1):
        raise ValueError("spin-orbit coupling constants must be finite")
    if not _is_finite_float(min_line_strength) or min_line_strength < 0.0:
        raise ValueError("min_line_strength must be finite and nonnegative")
    if type(max_j_upper) is not int or not 10 <= max_j_upper <= 180:
        raise ValueError("max_j_upper must be an integer in [10, 180]")
    selected_bands = catalog.bands
    if band_ids is not None:
        if len(band_ids) == 0:
            raise ValueError("band_ids must not be empty when explicitly specified")
        if len(set(band_ids)) != len(band_ids):
            raise ValueError(f"band_ids must not contain duplicates: {band_ids}")
        by_id = {b.band_id: b for b in catalog.bands}
        unknown = [bid for bid in band_ids if bid not in by_id]
        if unknown:
            raise ValueError(f"unknown N2 SPS band_id(s): {unknown}")
        selected_bands = tuple(by_id[bid] for bid in band_ids)

    up_st = catalog.upper_state
    lo_st = catalog.lower_state
    lines: list[TripletRovibrationalLine] = []

    for band in selected_bands:
        g_up = vibrational_term_cm1(up_st, band.v_upper)
        g_lo = vibrational_term_cm1(lo_st, band.v_lower)
        nu_origin = (up_st.te_cm1 + g_up) - (lo_st.te_cm1 + g_lo)
        up_levels = _solve_triplet_manifold(
            up_st, v=band.v_upper, a_so_cm1=spin_orbit_upper_cm1, max_j=max_j_upper
        )
        lo_levels = _solve_triplet_manifold(
            lo_st, v=band.v_lower, a_so_cm1=spin_orbit_lower_cm1, max_j=max_j_upper + 1
        )
        for j_up in range(0, max_j_upper + 1):
            e_up_vec, u_up, om_up = up_levels[j_up]
            deg_up = float(2 * j_up + 1)
            for idx_up in range(len(om_up)):
                e_up = float(e_up_vec[idx_up])
                f_up = _f_component_index(j_up, idx_up)
                for branch_char, j_lo in (("R", j_up - 1), ("Q", j_up), ("P", j_up + 1)):
                    if j_lo < 0:
                        continue
                    e_lo_vec, u_lo, om_lo = lo_levels[j_lo]
                    for idx_lo in range(len(om_lo)):
                        amp = 0.0
                        for a_pos, om in enumerate(om_up):
                            if om in om_lo:
                                b_pos = om_lo.index(om)
                                amp += (
                                    float(u_up[a_pos, idx_up])
                                    * float(u_lo[b_pos, idx_lo])
                                    * _wigner3j_delta_omega_zero(j_up, j_lo, om)
                                )
                        s_hl = (2.0 * j_up + 1.0) * (2.0 * j_lo + 1.0) * (amp * amp)
                        if s_hl < min_line_strength:
                            continue
                        e_lo = float(e_lo_vec[idx_lo])
                        nu_line = nu_origin + e_up - e_lo
                        if nu_line <= 0.0:
                            continue
                        f_lo = _f_component_index(j_lo, idx_lo)
                        is_sat = f_up != f_lo
                        label = (
                            f"{branch_char}{f_up}"
                            if not is_sat
                            else f"{branch_char}{f_up}{f_lo}"
                        )
                        a_rot = band.einstein_a_s * ((nu_line / nu_origin) ** 3) * (s_hl / deg_up)
                        lines.append(
                            TripletRovibrationalLine(
                                band_id=band.band_id,
                                j_upper=j_up,
                                j_lower=j_lo,
                                f_upper=f_up,
                                f_lower=f_lo,
                                branch_label=label,
                                is_satellite=is_sat,
                                wavenumber_vac_cm1=nu_line,
                                wavelength_vac_m=1.0e-2 / nu_line,
                                honl_london_factor=s_hl,
                                rotational_einstein_a_s=a_rot,
                                upper_energy_cm1=e_up,
                            )
                        )
    return tuple(lines)


def _converged_triplet_partition(
    state: MolecularElectronicState,
    *,
    v: int,
    a_so_cm1: float,
    temperature_K: float,
    max_j_upper: int,
) -> tuple[float, dict[tuple[int, int], float], float]:
    """Sum exact triplet Boltzmann partition function across all (J, F_i) to convergence."""
    bv, dv = rotational_constants_cm1(state, v)
    levels_inc = _solve_triplet_manifold(state, v=v, a_so_cm1=a_so_cm1, max_j=max_j_upper)
    e_min = min(float(np.min(evals)) for evals, _, _ in levels_inc.values())

    weights: dict[tuple[int, int], float] = {}
    q_inc = 0.0
    prev_max = -1e30
    for j_val in range(0, max_j_upper + 1):
        evals, _, omegas = levels_inc[j_val]
        cur_max = float(np.max(evals))
        if j_val > 2 and cur_max <= prev_max:
            raise ValueError(f"triplet rotational manifold inverted at J={j_val} (D_v turnover)")
        prev_max = cur_max
        deg = float(2 * j_val + 1)
        for idx in range(len(omegas)):
            f_comp = _f_component_index(j_val, idx)
            w = deg * math.exp(-_HC_CM_J * (float(evals[idx]) - e_min) / (_KB_J_K * temperature_K))
            weights[(j_val, f_comp)] = w
            q_inc += w

    q_tail = 0.0
    j_ext = max_j_upper + 1
    while j_ext <= 600:
        h_mat, _ = triplet_pi_hamiltonian_cm1(j_ext, bv, dv, a_so_cm1)
        evals = np.linalg.eigvalsh(h_mat)
        cur_max = float(np.max(evals))
        if cur_max <= prev_max:
            break
        prev_max = cur_max
        deg = float(2 * j_ext + 1)
        w_j = sum(
            deg * math.exp(-_HC_CM_J * (float(e_val) - e_min) / (_KB_J_K * temperature_K))
            for e_val in evals.tolist()
        )
        q_tail += w_j
        if w_j < 1e-14 * (q_inc + q_tail):
            break
        j_ext += 1

    q_full = q_inc + q_tail
    return q_full, {key: w / q_full for key, w in weights.items()}, q_tail / q_full


def synthesize_n2_sps_triplet_reference(
    catalog: MolecularBandSystemCatalog,
    *,
    rotational_temperature_K: float,
    upper_v0_column_density_m2: float,
    wavelength_m: ArrayLike,
    wavelength_medium: Literal[WavelengthMedium.VACUUM, WavelengthMedium.AIR],
    gaussian_sigma_m: float,
    lorentz_hwhm_m: float = 0.0,
    spin_orbit_upper_cm1: float = DEFAULT_A0_C3PIU_CM1,
    spin_orbit_lower_cm1: float = DEFAULT_A0_B3PIG_CM1,
    band_ids: tuple[str, ...] | None = None,
    max_j_upper: int = 60,
    max_tail_population_fraction: float = 1e-2,
) -> TripletReferenceSpectrum:
    """Synthesize independent exact 3Pi_u -> 3Pi_g triplet reference SpectrumV2."""
    if (
        not _is_finite_float(rotational_temperature_K)
        or not 50.0 <= rotational_temperature_K <= 15000.0
    ):
        raise ValueError("rotational_temperature_K must be finite and lie in [50, 15000] K")
    if not _is_finite_float(upper_v0_column_density_m2) or upper_v0_column_density_m2 <= 0.0:
        raise ValueError("upper_v0_column_density_m2 must be finite and positive")
    if (
        not _is_finite_float(gaussian_sigma_m)
        or gaussian_sigma_m < 0.0
        or not _is_finite_float(lorentz_hwhm_m)
        or lorentz_hwhm_m < 0.0
        or (gaussian_sigma_m == 0.0 and lorentz_hwhm_m == 0.0)
    ):
        raise ValueError("intrinsic line widths must be finite, nonnegative, and > 0")
    if (
        not _is_finite_float(max_tail_population_fraction)
        or not 0.0 < max_tail_population_fraction <= 1.0
    ):
        raise ValueError("max_tail_population_fraction must be finite and lie in (0, 1]")

    medium = WavelengthMedium(wavelength_medium)
    if medium not in (WavelengthMedium.VACUUM, WavelengthMedium.AIR):
        raise ValueError("wavelength_medium must be VACUUM or AIR")
    wl = np.asarray(wavelength_m, dtype=np.float64)
    if (
        wl.ndim != 1
        or wl.size < 2
        or not np.all(np.isfinite(wl))
        or np.any(wl <= 0.0)
        or np.any(np.diff(wl) <= 0.0)
    ):
        raise ValueError("wavelength_m must be finite, positive, and strictly increasing")

    lines = generate_n2_sps_triplet_lines(
        catalog,
        spin_orbit_upper_cm1=spin_orbit_upper_cm1,
        spin_orbit_lower_cm1=spin_orbit_lower_cm1,
        band_ids=band_ids,
        max_j_upper=max_j_upper,
    )
    if not lines:
        raise ValueError("no N2 SPS triplet rotational lines generated")
    if any(
        catalog_band.v_upper != 0
        for catalog_band in catalog.bands
        if band_ids is None or catalog_band.band_id in band_ids
    ):
        raise ValueError(
            "synthesize_n2_sps_triplet_reference restricts upper_v0_column_density_m2 to v'=0"
        )
    q_rot, pop_frac, tail_frac = _converged_triplet_partition(
        catalog.upper_state,
        v=0,
        a_so_cm1=spin_orbit_upper_cm1,
        temperature_K=rotational_temperature_K,
        max_j_upper=max_j_upper,
    )
    if tail_frac > max_tail_population_fraction:
        raise ValueError(
            f"triplet rotational tail fraction {tail_frac:.3e} exceeds "
            f"max_tail_population_fraction={max_tail_population_fraction:.3e}"
        )

    vac_centers_m = np.asarray([line.wavelength_vac_m for line in lines], dtype=np.float64)
    target_centers_m = convert_wavelength_medium(
        vac_centers_m, source=WavelengthMedium.VACUUM, target=medium
    )
    fwhm_m = _voigt_fwhm_m(gaussian_sigma_m, lorentz_hwhm_m)
    win_pad = max(10.0 * gaussian_sigma_m, 120.0 * lorentz_hwhm_m)
    wl_lo, wl_hi = float(wl[0]) - win_pad, float(wl[-1]) + win_pad
    in_window = (target_centers_m >= wl_lo) & (target_centers_m <= wl_hi)
    if np.any(in_window):
        active_lo = max(float(wl[0]), float(np.min(target_centers_m[in_window])) - 2.0 * fwhm_m)
        active_hi = min(float(wl[-1]), float(np.max(target_centers_m[in_window])) + 2.0 * fwhm_m)
        i_lo = max(0, int(np.searchsorted(wl, active_lo, side="left")) - 1)
        i_hi = min(wl.size - 1, int(np.searchsorted(wl, active_hi, side="right")))
        if i_hi > i_lo:
            local_max_step = float(np.max(np.diff(wl[i_lo : i_hi + 1])))
            rounding_m = 32.0 * np.finfo(np.float64).eps * float(wl[i_hi])
            if local_max_step > fwhm_m / 2.5 + rounding_m:
                raise ValueError(
                    f"wavelength_m grid step ({local_max_step * 1e12:.2f} pm) does not resolve "
                    f"intrinsic Voigt FWHM ({fwhm_m * 1e12:.2f} pm; require step <= FWHM / 2.5)"
                )

    density = np.zeros_like(wl, dtype=np.float64)
    total_analytic_rad = 0.0
    used_bands: list[str] = []
    seen_bands: set[str] = set()

    for line, center_m in zip(lines, target_centers_m.tolist(), strict=True):
        if line.band_id not in seen_bands:
            seen_bands.add(line.band_id)
            used_bands.append(line.band_id)
        n_upper_col = upper_v0_column_density_m2 * pop_frac[(line.j_upper, line.f_upper)]
        photon_j = _H_J_S * _C_M_S / line.wavelength_vac_m
        line_rad = (photon_j / (4.0 * math.pi)) * (n_upper_col * line.rotational_einstein_a_s)
        total_analytic_rad += line_rad
        if center_m < wl_lo or center_m > wl_hi:
            continue
        density += line_rad * voigt_profile(wl, center_m, gaussian_sigma_m, lorentz_hwhm_m)

    raw = _RawTripletSpectrum(
        wavelength_m=wl,
        spectral_density_W_m2_sr_m=density,
        wavelength_medium=medium,
        photon_energy_convention=PhotonEnergyConvention.LEVEL_ENERGY_DIFFERENCE,
    )
    spec_v2 = spectrum_v2(
        raw,
        grid=SpectralGridDeclaration(
            wavelength_medium=medium,
            photon_energy_convention=PhotonEnergyConvention.LEVEL_ENERGY_DIFFERENCE,
            spectral_density_unit=SpectralDensityUnit.PER_METRE,
        ),
    )
    integrated_rad = float(np.trapezoid(density, wl))
    captured = integrated_rad / total_analytic_rad if total_analytic_rad > 0.0 else 0.0

    return TripletReferenceSpectrum(
        catalog_id=catalog.catalog_id,
        spin_orbit_upper_cm1=spin_orbit_upper_cm1,
        spin_orbit_lower_cm1=spin_orbit_lower_cm1,
        rotational_temperature_K=rotational_temperature_K,
        upper_v0_column_density_m2=upper_v0_column_density_m2,
        rotational_partition_function=q_rot,
        tail_population_fraction=tail_frac,
        band_ids=tuple(used_bands),
        lines=lines,
        spectrum_v2=spec_v2,
        total_analytic_line_radiance_W_m2_sr=total_analytic_rad,
        integrated_window_radiance_W_m2_sr=integrated_rad,
        window_captured_fraction=captured,
    )


__all__ = [
    "DEFAULT_A0_B3PIG_CM1",
    "DEFAULT_A0_C3PIU_CM1",
    "TripletReferenceSpectrum",
    "TripletRovibrationalLine",
    "generate_n2_sps_triplet_lines",
    "synthesize_n2_sps_triplet_reference",
    "triplet_pi_hamiltonian_cm1",
]
