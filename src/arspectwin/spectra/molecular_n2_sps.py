"""Minimal verifiable N2 Second Positive System (C 3Pi_u -> B 3Pi_g) emission model (V0.7-C).

Implements optically thin rovibrational band emission for the directly verified ``v' = 0``
progression ``(0,0)``, ``(0,1)``, ``(0,2)`` of ``14N2`` Second Positive System (SPS) under
the Hund's case (b) spin-summed approximation:

- Vibrational term: ``G(v) = omega_e (v + 1/2) - omega_e x_e (v + 1/2)^2`` [cm^-1].
- Rotational term: ``F_v(N) = B_v [N(N+1) - Lambda^2] - D_v [N(N+1) - Lambda^2]^2`` [cm^-1],
  with ``B_v = B_e - alpha_e (v + 1/2)`` and ``N >= Lambda = 1``.
- Honl-London rotational line strengths for ``Delta Lambda = 0, Lambda = 1`` (Herzberg 1950,
  Vol. I, p. 208): strictly satisfy ``sum_{P,Q,R} S(N', N'') = 2 N' + 1`` for all ``N' >= 1``.
- Unresolved Lambda-doublet nuclear spin weights for homonuclear ``14N2 (I = 1)`` Pi states:
  each rotational level ``N`` contains both symmetric (weight 6) and antisymmetric (weight 3)
  Lambda-doublet parity components, yielding uniform summed nuclear weight across ``N``.
- Normalizes rotational populations against the converged full rotational partition function
  ``Q_rot`` (never re-inflating truncated high-``N`` population back onto low-``N`` band
  heads), enforces wavelength-grid resolution over active lines, and enforces a tail
  truncation gate.
- Emits canonical ``SpectrumV2`` (``PER_METRE``, explicit ``VACUUM`` or ``AIR`` medium with
  Peck-Reeder conversion and integral conservation audit) compatible with existing
  ``observe_exit_spectrum`` (both array and SR430).

Limitations explicitly declared on every catalog and spectrum:
- Omits spin-orbit triplet splitting (F1/F2/F3, A ~ 39.1 / 42.2 cm^-1) and Lambda-doubling;
  independent 3Pi triplet benchmarking shows <5% T_rot bias only for ILSF FWHM >= 0.25 nm,
  not resolved triplet fine structure.
- Only ``v' = 0`` bands are registered in the minimal catalog; vibrational temperature ``T_vib``
  is not constrained until ``v' >= 1`` bands are independently verified from primary tables.
"""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np
import yaml
from numpy.typing import ArrayLike, NDArray
from pydantic import ConfigDict, Field, model_validator
from scipy.constants import c as SPEED_OF_LIGHT
from scipy.constants import h as PLANCK_H
from scipy.constants import k as BOLTZMANN_K

from arspectwin.schemas import StrictModel, WavelengthMedium
from arspectwin.spectra.contract_v2 import (
    SpectralGridDeclaration,
    SpectrumV2,
    spectrum_v2,
)
from arspectwin.spectra.coordinates import SpectralDensityUnit, convert_wavelength_medium
from arspectwin.spectra.lines import voigt_profile
from arspectwin.spectra.photon_energy import PhotonEnergyConvention

FloatArray = NDArray[np.float64]
BranchKind = Literal["P", "Q", "R"]

_H_J_S = float(PLANCK_H)
_C_M_S = float(SPEED_OF_LIGHT)
_KB_J_K = float(BOLTZMANN_K)
_HC_CM_J = _H_J_S * _C_M_S * 100.0  # J per cm^-1
_SHA256_PATTERN = re.compile(r"^sha256:[0-9a-f]{64}$")


def _is_finite_float(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _voigt_fwhm_m(gaussian_sigma_m: float, lorentz_hwhm_m: float) -> float:
    """Olivero-Longbothum Voigt FWHM approximation (exact in pure Gaussian & Lorentz limits)."""
    fg = 2.0 * math.sqrt(2.0 * math.log(2.0)) * gaussian_sigma_m
    fl = 2.0 * lorentz_hwhm_m
    return 0.5346 * fl + math.sqrt(0.2166 * fl * fl + fg * fg)


def recommended_n2_rotational_cutoff(rotational_temperature_K: float) -> int:
    """Scale rotational quantum cutoff N_max / J_max with T_rot so tail_frac stays < 1e-3."""
    return int(
        min(
            130,
            max(55, math.ceil(2.6 * math.sqrt(max(rotational_temperature_K, 150.0) / 2.6)) + 16),
        )
    )


class MolecularReferenceEntry(StrictModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(min_length=1)
    citation: str = Field(min_length=1)
    doi: str | None = None
    url: str | None = None


class MolecularLicenseProvenance(StrictModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["public_peer_reviewed_physical_constants"]
    redistribution_note: str = Field(min_length=1)
    primary_references: tuple[MolecularReferenceEntry, ...] = Field(min_length=1)


class MolecularElectronicState(StrictModel):
    """Dunham-like low-order rovibrational constants for one diatomic electronic state."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    state_id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    lambda_quantum_number: int = Field(ge=0)
    spin_multiplicity: int = Field(ge=1)
    te_cm1: float = Field(ge=0.0)
    omega_e_cm1: float = Field(gt=0.0)
    omega_e_xe_cm1: float = Field(ge=0.0)
    be_cm1: float = Field(gt=0.0)
    alpha_e_cm1: float = Field(ge=0.0)
    de_cm1: float = Field(ge=0.0)
    reference_id: str = Field(min_length=1)
    constant_provenance_notes: dict[str, str] = Field(default_factory=dict)


class MolecularVibrationalBand(StrictModel):
    """One verified vibrational band transition (v' -> v'') with Einstein A coefficient."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    band_id: str = Field(min_length=1)
    v_upper: int = Field(ge=0)
    v_lower: int = Field(ge=0)
    einstein_a_s: float = Field(gt=0.0)
    reference_air_head_nm: float = Field(gt=0.0)
    reference_id: str = Field(min_length=1)
    table_provenance_note: str | None = None


class MolecularBandSystemCatalog(StrictModel):
    """Versioned, reference-bound spectroscopic catalog for N2 Second Positive System."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    schema_version: Literal["1.0.0"]
    catalog_id: str = Field(min_length=1)
    species: Literal["N2"]
    isotopologue: Literal["14N2"]
    band_system: str = Field(min_length=1)
    coupling_approximation: Literal["hund_case_b_spin_summed"]
    nuclear_spin_statistics: Literal["14N2_I1_unresolved_lambda_doublet_uniform_weight"]
    evidence_level: Literal["E2"] = "E2"
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False
    license_and_provenance: MolecularLicenseProvenance
    applicability_and_limitations: tuple[str, ...] = Field(min_length=1)
    upper_state: MolecularElectronicState
    lower_state: MolecularElectronicState
    bands: tuple[MolecularVibrationalBand, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_references_and_bands(self) -> MolecularBandSystemCatalog:
        ref_ids = {ref.id for ref in self.license_and_provenance.primary_references}
        if self.upper_state.reference_id not in ref_ids:
            raise ValueError(f"unknown upper_state reference_id: {self.upper_state.reference_id}")
        if self.lower_state.reference_id not in ref_ids:
            raise ValueError(f"unknown lower_state reference_id: {self.lower_state.reference_id}")
        if self.upper_state.lambda_quantum_number != self.lower_state.lambda_quantum_number:
            raise ValueError(
                "Hund case (b) Delta_Lambda=0 catalog requires matching Lambda quantum numbers"
            )
        seen_ids: set[str] = set()
        seen_pairs: set[tuple[int, int]] = set()
        for band in self.bands:
            if band.reference_id not in ref_ids:
                raise ValueError(f"unknown band reference_id: {band.reference_id}")
            if band.band_id in seen_ids or (band.v_upper, band.v_lower) in seen_pairs:
                raise ValueError(f"duplicate vibrational band entry: {band.band_id}")
            seen_ids.add(band.band_id)
            seen_pairs.add((band.v_upper, band.v_lower))
        return self


@dataclass(frozen=True)
class MolecularRovibrationalLine:
    """One traceable P/Q/R rovibrational transition generated from a verified band catalog."""

    transition_id: str
    band_id: str
    upper_level_id: str
    lower_level_id: str
    v_upper: int
    v_lower: int
    n_upper: int
    n_lower: int
    branch: BranchKind
    wavenumber_vac_cm1: float
    wavelength_vac_m: float
    honl_london_factor: float
    rotational_einstein_a_s: float
    upper_rotational_energy_cm1: float


@dataclass
class _RawMolecularSpectrum:
    """Internal adapter matching ``contract_v2._SpectrumSource`` for canonical SpectrumV2."""

    wavelength_m: FloatArray
    spectral_density_W_m2_sr_m: FloatArray
    wavelength_medium: WavelengthMedium
    photon_energy_convention: PhotonEnergyConvention


@dataclass(frozen=True)
class MolecularBandSpectrum:
    """Optically thin N2 SPS emission spectrum packaged as immutable ``SpectrumV2``.

    ``band_head_wavelengths_nm`` reports each band's longest-wavelength (P-branch) head in nm
    using the exact ``wavelength_medium`` declared on ``spectrum_v2.grid``.
    """

    catalog_id: str
    catalog_sha256: str | None
    rotational_temperature_K: float
    upper_v0_column_density_m2: float
    rotational_partition_function: float
    tail_population_fraction: float
    band_ids: tuple[str, ...]
    band_head_wavelengths_nm: dict[str, float]
    lines: tuple[MolecularRovibrationalLine, ...]
    spectrum_v2: SpectrumV2
    coupling_approximation: Literal["hund_case_b_spin_summed"] = "hund_case_b_spin_summed"
    evidence_level: Literal["E2"] = "E2"
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False


def load_n2_sps_catalog(path: Path) -> tuple[MolecularBandSystemCatalog, str]:
    """Load and SHA-256 hash a versioned N2 SPS spectroscopic constants YAML catalog."""
    file_path = Path(path)
    raw_bytes = file_path.read_bytes()
    digest = f"sha256:{hashlib.sha256(raw_bytes).hexdigest()}"
    data = yaml.safe_load(raw_bytes.decode("utf-8"))
    catalog = MolecularBandSystemCatalog.model_validate(data)
    return catalog, digest


def vibrational_term_cm1(state: MolecularElectronicState, v: int) -> float:
    """Harmonic + first anharmonic vibrational term energy ``G(v)`` in cm^-1."""
    if type(v) is not int or v < 0:
        raise ValueError("vibrational quantum number v must be a nonnegative integer")
    u = v + 0.5
    return float(state.omega_e_cm1 * u - state.omega_e_xe_cm1 * (u**2))


def rotational_constants_cm1(state: MolecularElectronicState, v: int) -> tuple[float, float]:
    """Return ``(B_v, D_v)`` in cm^-1 for vibrational level ``v``."""
    if type(v) is not int or v < 0:
        raise ValueError("vibrational quantum number v must be a nonnegative integer")
    bv = float(state.be_cm1 - state.alpha_e_cm1 * (v + 0.5))
    if bv <= 0.0:
        raise ValueError(f"rotational constant B_{v} became non-positive ({bv})")
    return bv, float(state.de_cm1)


def rotational_term_cm1(state: MolecularElectronicState, v: int, n_rot: int) -> float:
    """Symmetric-top rotational energy ``F_v(N)`` in cm^-1 (``N >= Lambda``)."""
    lam = state.lambda_quantum_number
    if type(n_rot) is not int or n_rot < lam:
        raise ValueError(f"rotational quantum number N={n_rot} must be an integer >= Lambda={lam}")
    bv, dv = rotational_constants_cm1(state, v)
    x = float(n_rot * (n_rot + 1) - lam * lam)
    return float(bv * x - dv * (x**2))


def honl_london_pi_to_pi_case_b(
    n_upper: int,
    branch: BranchKind,
    *,
    lambda_val: int = 1,
) -> float:
    """Hund's case (b) spin-summed Honl-London factor for ``Delta Lambda = 0`` (Herzberg p. 208).

    Strictly satisfies the rotational sum rule ``S_P(N') + S_Q(N') + S_R(N') == 2 N' + 1``
    for every integer ``N' >= lambda_val >= 0``.
    """
    if type(lambda_val) is not int or lambda_val < 0:
        raise ValueError("lambda_val must be a nonnegative integer")
    if type(n_upper) is not int or n_upper < lambda_val:
        raise ValueError(f"n_upper={n_upper} must be an integer >= lambda_val={lambda_val}")
    lam2 = float(lambda_val * lambda_val)
    n_f = float(n_upper)
    if branch == "R":
        if n_upper <= lambda_val:
            return 0.0
        return float((n_f * n_f - lam2) / n_f)
    if branch == "Q":
        if n_upper == 0:
            return 0.0
        return float((2.0 * n_f + 1.0) * lam2 / (n_f * (n_f + 1.0)))
    if branch == "P":
        return float(((n_f + 1.0) ** 2 - lam2) / (n_f + 1.0))
    raise ValueError(f"unsupported rotational branch: {branch!r}")


def generate_n2_sps_rotational_lines(
    catalog: MolecularBandSystemCatalog,
    *,
    band_ids: tuple[str, ...] | None = None,
    max_n_upper: int = 60,
) -> tuple[MolecularRovibrationalLine, ...]:
    """Expand verified vibrational bands into traceable P/Q/R rovibrational lines."""
    lam = catalog.upper_state.lambda_quantum_number
    if type(max_n_upper) is not int or max_n_upper < max(lam + 2, 10) or max_n_upper > 200:
        raise ValueError("max_n_upper must be an integer in [max(Lambda+2, 10), 200]")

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

    lines: list[MolecularRovibrationalLine] = []
    up_st = catalog.upper_state
    lo_st = catalog.lower_state

    for band in selected_bands:
        g_up = vibrational_term_cm1(up_st, band.v_upper)
        g_lo = vibrational_term_cm1(lo_st, band.v_lower)
        nu_origin = (up_st.te_cm1 + g_up) - (lo_st.te_cm1 + g_lo)
        if nu_origin <= 0.0:
            raise ValueError(f"non-positive vibrational band origin for {band.band_id}")
        prev_f_up = -1.0
        for n_up in range(lam, max_n_upper + 1):
            f_up = rotational_term_cm1(up_st, band.v_upper, n_up)
            if f_up <= prev_f_up:
                raise ValueError(
                    f"upper rotational energy F_v(N) inverted at N={n_up} (centrifugal D_v limit)"
                )
            prev_f_up = f_up
            deg_up = float(2 * n_up + 1)
            for branch, n_lo in (("R", n_up - 1), ("Q", n_up), ("P", n_up + 1)):
                if n_lo < lam:
                    continue
                s_hl = honl_london_pi_to_pi_case_b(n_up, branch, lambda_val=lam)  # type: ignore[arg-type]
                if s_hl <= 0.0:
                    continue
                f_lo = rotational_term_cm1(lo_st, band.v_lower, n_lo)
                nu_line = nu_origin + f_up - f_lo
                if nu_line <= 0.0:
                    continue
                wl_vac_m = 1.0e-2 / nu_line
                a_rot = band.einstein_a_s * ((nu_line / nu_origin) ** 3) * (s_hl / deg_up)
                lines.append(
                    MolecularRovibrationalLine(
                        transition_id=f"{band.band_id}-{branch}{n_lo}",
                        band_id=band.band_id,
                        upper_level_id=f"{up_st.state_id}-v{band.v_upper}-N{n_up}",
                        lower_level_id=f"{lo_st.state_id}-v{band.v_lower}-N{n_lo}",
                        v_upper=band.v_upper,
                        v_lower=band.v_lower,
                        n_upper=n_up,
                        n_lower=n_lo,
                        branch=branch,  # type: ignore[arg-type]
                        wavenumber_vac_cm1=nu_line,
                        wavelength_vac_m=wl_vac_m,
                        honl_london_factor=s_hl,
                        rotational_einstein_a_s=a_rot,
                        upper_rotational_energy_cm1=f_up,
                    )
                )
    return tuple(lines)


def _converged_rotational_partition(
    state: MolecularElectronicState,
    *,
    v: int,
    temperature_K: float,
    max_n_upper: int,
) -> tuple[float, dict[int, float], float]:
    """Sum rotational Boltzmann weights to convergence (stopping before D_v turnover)."""
    lam = state.lambda_quantum_number
    e_min = rotational_term_cm1(state, v, lam)
    included_weights: dict[int, float] = {}
    q_included = 0.0
    prev_e = -1.0
    for n in range(lam, max_n_upper + 1):
        e_n = rotational_term_cm1(state, v, n)
        if e_n <= prev_e:
            raise ValueError(
                f"rotational energy F_{v}(N) inverted at N={n} (centrifugal distortion turnover)"
            )
        prev_e = e_n
        w = (2.0 * n + 1.0) * math.exp(-_HC_CM_J * (e_n - e_min) / (_KB_J_K * temperature_K))
        included_weights[n] = w
        q_included += w

    # Continue summing beyond max_n_upper until converged (< 1e-12 relative) or D_v turnover.
    q_tail = 0.0
    n_ext = max_n_upper + 1
    while n_ext <= 1000:
        e_n = rotational_term_cm1(state, v, n_ext)
        if e_n <= prev_e:
            break
        prev_e = e_n
        w = (2.0 * n_ext + 1.0) * math.exp(-_HC_CM_J * (e_n - e_min) / (_KB_J_K * temperature_K))
        q_tail += w
        if w < 1e-14 * (q_included + q_tail):
            break
        n_ext += 1

    q_full = q_included + q_tail
    tail_frac = q_tail / q_full
    # Normalize against full converged Q_rot so missing tail never inflates low-N lines.
    pop_frac_by_n = {n: w / q_full for n, w in included_weights.items()}
    return q_full, pop_frac_by_n, tail_frac


def synthesize_n2_sps_spectrum(
    catalog: MolecularBandSystemCatalog,
    *,
    rotational_temperature_K: float,
    upper_v0_column_density_m2: float,
    wavelength_m: ArrayLike,
    wavelength_medium: Literal[WavelengthMedium.VACUUM, WavelengthMedium.AIR],
    gaussian_sigma_m: float,
    lorentz_hwhm_m: float = 0.0,
    band_ids: tuple[str, ...] | None = None,
    max_n_upper: int = 60,
    max_tail_population_fraction: float = 1e-2,
    catalog_sha256: str | None = None,
) -> MolecularBandSpectrum:
    """Synthesize optically thin N2 SPS ``v'=0`` emission on an explicit wavelength grid."""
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
    if catalog_sha256 is not None and not _SHA256_PATTERN.fullmatch(catalog_sha256):
        raise ValueError("catalog_sha256 must match 'sha256:<64 hex chars>' when provided")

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
        raise ValueError("wavelength_m must be a finite, positive, strictly increasing 1-D array")

    lines = generate_n2_sps_rotational_lines(catalog, band_ids=band_ids, max_n_upper=max_n_upper)
    if not lines:
        raise ValueError("no N2 SPS rotational lines generated")
    if any(line.v_upper != 0 for line in lines):
        raise ValueError(
            "synthesize_n2_sps_spectrum currently restricts upper_v0_column_density_m2 to v'=0"
        )

    q_rot, pop_frac_by_n, tail_frac = _converged_rotational_partition(
        catalog.upper_state,
        v=0,
        temperature_K=rotational_temperature_K,
        max_n_upper=max_n_upper,
    )
    if tail_frac > max_tail_population_fraction:
        raise ValueError(
            f"rotational truncation tail fraction {tail_frac:.3e} at T_rot="
            f"{rotational_temperature_K:.1f} K exceeds max_tail_population_fraction="
            f"{max_tail_population_fraction:.3e}; increase max_n_upper beyond {max_n_upper}"
        )

    # Convert vacuum line centers to target medium once; photon energy uses exact vacuum wavelength.
    vac_centers_m = np.asarray([line.wavelength_vac_m for line in lines], dtype=np.float64)
    target_centers_m = convert_wavelength_medium(
        vac_centers_m, source=WavelengthMedium.VACUUM, target=medium
    )

    # Resolution guard: wavelength grid must resolve the intrinsic Voigt FWHM over active lines.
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
    band_head_nm: dict[str, float] = {}
    used_band_ids: list[str] = []
    for line, center_m in zip(lines, target_centers_m.tolist(), strict=True):
        if line.band_id not in band_head_nm:
            used_band_ids.append(line.band_id)
            band_head_nm[line.band_id] = center_m * 1e9
        elif center_m * 1e9 > band_head_nm[line.band_id]:
            # Violet-degraded SPS bands have their head at the longest wavelength (P branch).
            band_head_nm[line.band_id] = center_m * 1e9

        if center_m < wl_lo or center_m > wl_hi:
            continue
        n_upper_col = upper_v0_column_density_m2 * pop_frac_by_n[line.n_upper]
        photon_energy_j = _H_J_S * _C_M_S / line.wavelength_vac_m
        line_radiance_w_m2_sr = (photon_energy_j / (4.0 * math.pi)) * (
            n_upper_col * line.rotational_einstein_a_s
        )
        profile = voigt_profile(wl, center_m, gaussian_sigma_m, lorentz_hwhm_m)
        density += line_radiance_w_m2_sr * profile

    raw = _RawMolecularSpectrum(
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
    return MolecularBandSpectrum(
        catalog_id=catalog.catalog_id,
        catalog_sha256=catalog_sha256,
        rotational_temperature_K=rotational_temperature_K,
        upper_v0_column_density_m2=upper_v0_column_density_m2,
        rotational_partition_function=q_rot,
        tail_population_fraction=tail_frac,
        band_ids=tuple(used_band_ids),
        band_head_wavelengths_nm=band_head_nm,
        lines=lines,
        spectrum_v2=spec_v2,
    )
