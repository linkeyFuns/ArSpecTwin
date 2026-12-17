"""Controlled optically thin Ar I + N2 SPS multi-species superposition scene (V07-D05).

Composes optically thin atomic Ar I emission (reusing ``atomic_cr_spectrum``) and molecular
N2 Second Positive System (C 3Pi_u -> B 3Pi_g) emission (reusing ``synthesize_n2_sps_spectrum``
or ``synthesize_n2_sps_triplet_reference``) onto a single shared ``SpectrumV2`` grid with
identical wavelength medium, photon-energy convention, spectral density unit, and provenance.

Scientific scope & explicit non-claims:
- ``coupling_regime`` is strictly ``"independent_prescribed_populations_superposition"``:
  species populations are prescribed independently and combined linearly in the optically thin
  limit (no shared Ar-N2 collisional energy transfer, Penning excitation, or self-absorption).
- Outputs carry ``simulation_assumption_only=True``, ``experimental_validation=False``, and
  feed directly into existing ``observe_exit_spectrum`` (both array pixels and SR430 bins).
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray

from arspectwin.atomic.io import normalize_sha256
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.simulate.scene_observation import (
    SceneAcquisition,
    SceneObservation,
    observe_exit_spectrum,
)
from arspectwin.spectra.contract_v2 import (
    SpectralGridDeclaration,
    SpectrumV2,
    spectrum_v2,
)
from arspectwin.spectra.coordinates import SpectralDensityUnit, convert_wavelength_medium
from arspectwin.spectra.cr import atomic_cr_spectrum
from arspectwin.spectra.molecular_n2_reference import synthesize_n2_sps_triplet_reference
from arspectwin.spectra.molecular_n2_sps import (
    MolecularBandSystemCatalog,
    load_n2_sps_catalog,
    recommended_n2_rotational_cutoff,
    synthesize_n2_sps_spectrum,
)
from arspectwin.spectra.photon_energy import PhotonEnergyConvention

FloatArray = NDArray[np.float64]

MULTI_SPECIES_MISSING_PHYSICS: tuple[str, ...] = (
    "ar_metastable_to_n2_c3piu_excitation_transfer",
    "self_consistent_ar_n2_electron_kinetics",
    "coupled_self_absorption_radiation_transport",
    "n2_first_positive_and_first_negative_systems",
)


def _is_finite_float(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


@dataclass
class _RawCombinedSpectrum:
    wavelength_m: FloatArray
    spectral_density_W_m2_sr_m: FloatArray
    wavelength_medium: WavelengthMedium
    photon_energy_convention: PhotonEnergyConvention


@dataclass(frozen=True, kw_only=True)
class ArN2MixedSceneInput:
    """Explicit optically thin prescribed-population Ar I + N2 SPS scene specification."""

    ar_snapshot: AtomicSnapshot
    ar_snapshot_sha256: str
    ar_populations_m3: Mapping[str, float]
    line_of_sight_m: float
    n2_catalog: MolecularBandSystemCatalog
    n2_catalog_sha256: str
    n2_rotational_temperature_K: float
    n2_upper_v0_column_density_m2: float
    wavelength_m: ArrayLike
    wavelength_medium: Literal[WavelengthMedium.AIR, WavelengthMedium.VACUUM]
    ar_gaussian_sigma_m: float
    n2_gaussian_sigma_m: float
    ar_lorentz_hwhm_m: float = 0.0
    n2_lorentz_hwhm_m: float = 0.0
    n2_band_ids: tuple[str, ...] | None = None
    n2_max_rotational_quantum: int = 55
    n2_use_triplet_reference: bool = False
    blend_window_nm: float = 0.25
    coupling_regime: Literal["independent_prescribed_populations_superposition"] = (
        "independent_prescribed_populations_superposition"
    )
    transfer_mode: Literal["optically_thin"] = "optically_thin"

    def __post_init__(self) -> None:
        if self.coupling_regime != "independent_prescribed_populations_superposition":
            raise ValueError(
                "only independent_prescribed_populations_superposition is supported; "
                "self-consistent Ar-N2 collisional kinetics is not implemented"
            )
        if self.transfer_mode != "optically_thin":
            raise ValueError("Ar I + N2 SPS multi-species scene supports optically_thin only")
        normalize_sha256(self.ar_snapshot_sha256)
        normalize_sha256(self.n2_catalog_sha256)
        if not _is_finite_float(self.line_of_sight_m) or self.line_of_sight_m <= 0.0:
            raise ValueError("line_of_sight_m must be finite and positive")
        if not _is_finite_float(self.blend_window_nm) or self.blend_window_nm <= 0.0:
            raise ValueError("blend_window_nm must be finite and positive")
        if not self.ar_populations_m3:
            raise ValueError("ar_populations_m3 must supply at least one Ar I level population")
        for lvl_id, val in self.ar_populations_m3.items():
            if not _is_finite_float(val) or val < 0.0:
                raise ValueError(f"invalid Ar population for {lvl_id!r}: {val}")


@dataclass(frozen=True)
class SpeciesBlendFeature:
    """Detected spectral overlap between an active Ar I line and N2 SPS band structure."""

    ar_transition_id: str
    ar_wavelength_nm: float
    n2_band_id: str
    nearest_n2_line_wavelength_nm: float
    separation_nm: float
    ar_peak_density_W_m2_sr_m: float
    n2_density_at_ar_center_W_m2_sr_m: float
    n2_to_ar_center_ratio: float | None


@dataclass(frozen=True)
class ArN2MixedSceneResult:
    """Immutable optically thin Ar I + N2 SPS superposition spectrum and provenance ledger."""

    wavelength_medium: WavelengthMedium
    photon_energy_convention: PhotonEnergyConvention
    coupling_regime: Literal["independent_prescribed_populations_superposition"]
    n2_coupling_model: Literal["hund_case_b_spin_summed", "exact_3pi_intermediate_coupling_matrix"]
    species_provenance: dict[str, str]
    ar_i_spectrum_v2: SpectrumV2
    n2_sps_spectrum_v2: SpectrumV2
    combined_spectrum_v2: SpectrumV2
    combined_sha256: str
    ar_i_integrated_radiance_W_m2_sr: float
    n2_sps_integrated_radiance_W_m2_sr: float
    combined_integrated_radiance_W_m2_sr: float
    blended_features: tuple[SpeciesBlendFeature, ...]
    missing_physics: tuple[str, ...] = MULTI_SPECIES_MISSING_PHYSICS
    evidence_level: Literal["E2", "E3"] = "E3"
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False


@dataclass(frozen=True)
class ObservedArN2MixedScene:
    """Combined Ar I + N2 SPS exit spectrum observed by a native array or SR430 instrument."""

    scene: ArN2MixedSceneResult
    observation: SceneObservation
    ar_only_observation: SceneObservation
    n2_only_observation: SceneObservation


def synthesize_ar_n2_mixed_scene(scene_input: ArN2MixedSceneInput) -> ArN2MixedSceneResult:
    """Synthesize optically thin Ar I + N2 SPS superposition on one shared SpectrumV2 grid."""
    medium = WavelengthMedium(scene_input.wavelength_medium)
    if medium not in (WavelengthMedium.AIR, WavelengthMedium.VACUUM):
        raise ValueError("wavelength_medium must be AIR or VACUUM")

    wl = np.asarray(scene_input.wavelength_m, dtype=np.float64)
    if (
        wl.ndim != 1
        or wl.size < 2
        or not np.all(np.isfinite(wl))
        or np.any(wl <= 0.0)
        or np.any(np.diff(wl) <= 0.0)
    ):
        raise ValueError("wavelength_m must be finite, positive, and strictly increasing")

    # Enforce identical photon energy convention (LEVEL_ENERGY_DIFFERENCE) across BOTH species.
    convention = PhotonEnergyConvention.LEVEL_ENERGY_DIFFERENCE

    # 1. Optically thin Ar I component via existing atomic_cr_spectrum.
    ar_level_ids = {lvl.level_id for lvl in scene_input.ar_snapshot.levels}
    unknown_lvls = [lid for lid in scene_input.ar_populations_m3 if lid not in ar_level_ids]
    if unknown_lvls:
        raise ValueError(f"unknown Ar I level IDs in ar_populations_m3: {unknown_lvls}")
    full_ar_pop = {
        lvl.level_id: float(scene_input.ar_populations_m3.get(lvl.level_id, 0.0))
        for lvl in scene_input.ar_snapshot.levels
    }
    ar_raw = atomic_cr_spectrum(
        scene_input.ar_snapshot,
        scene_input.ar_snapshot.transitions,
        wl,
        population_by_level_m3=full_ar_pop,
        line_of_sight_m=scene_input.line_of_sight_m,
        gaussian_sigma_m=scene_input.ar_gaussian_sigma_m,
        lorentz_hwhm_m=scene_input.ar_lorentz_hwhm_m,
        wavelength_medium=medium,
        photon_energy_convention=convention,
    )
    grid_decl = SpectralGridDeclaration(
        wavelength_medium=medium,
        photon_energy_convention=convention,
        spectral_density_unit=SpectralDensityUnit.PER_METRE,
    )
    ar_v2 = spectrum_v2(
        _RawCombinedSpectrum(
            wavelength_m=np.asarray(ar_raw.wavelength_m, dtype=np.float64),
            spectral_density_W_m2_sr_m=np.asarray(
                ar_raw.spectral_density_W_m2_sr_m, dtype=np.float64
            ),
            wavelength_medium=ar_raw.wavelength_medium,
            photon_energy_convention=ar_raw.photon_energy_convention,
        ),
        grid=grid_decl,
    )

    # 2. Optically thin N2 SPS component on the exact same grid & medium.
    if scene_input.n2_use_triplet_reference:
        n2_trip = synthesize_n2_sps_triplet_reference(
            scene_input.n2_catalog,
            rotational_temperature_K=scene_input.n2_rotational_temperature_K,
            upper_v0_column_density_m2=scene_input.n2_upper_v0_column_density_m2,
            wavelength_m=wl,
            wavelength_medium=medium,
            gaussian_sigma_m=scene_input.n2_gaussian_sigma_m,
            lorentz_hwhm_m=scene_input.n2_lorentz_hwhm_m,
            band_ids=scene_input.n2_band_ids,
            max_j_upper=scene_input.n2_max_rotational_quantum,
        )
        n2_v2 = n2_trip.spectrum_v2
        n2_model_label: Literal[
            "hund_case_b_spin_summed", "exact_3pi_intermediate_coupling_matrix"
        ] = "exact_3pi_intermediate_coupling_matrix"
        n2_line_vac_m = np.asarray(
            [ln.wavelength_vac_m for ln in n2_trip.lines], dtype=np.float64
        )
        n2_line_bands = tuple(ln.band_id for ln in n2_trip.lines)
    else:
        n2_cb = synthesize_n2_sps_spectrum(
            scene_input.n2_catalog,
            rotational_temperature_K=scene_input.n2_rotational_temperature_K,
            upper_v0_column_density_m2=scene_input.n2_upper_v0_column_density_m2,
            wavelength_m=wl,
            wavelength_medium=medium,
            gaussian_sigma_m=scene_input.n2_gaussian_sigma_m,
            lorentz_hwhm_m=scene_input.n2_lorentz_hwhm_m,
            band_ids=scene_input.n2_band_ids,
            max_n_upper=scene_input.n2_max_rotational_quantum,
            catalog_sha256=scene_input.n2_catalog_sha256,
        )
        n2_v2 = n2_cb.spectrum_v2
        n2_model_label = "hund_case_b_spin_summed"
        n2_line_vac_m = np.asarray(
            [ln.wavelength_vac_m for ln in n2_cb.lines], dtype=np.float64
        )
        n2_line_bands = tuple(ln.band_id for ln in n2_cb.lines)

    # Assert exact grid, medium, photon-energy, and unit identity before superposition.
    if n2_v2.grid != ar_v2.grid or not np.array_equal(n2_v2.wavelength_m, ar_v2.wavelength_m):
        raise ValueError("Ar I and N2 SPS grids or spectral contracts do not match")

    combined_density = np.asarray(
        ar_v2.spectral_density + n2_v2.spectral_density, dtype=np.float64
    )
    combined_v2 = spectrum_v2(
        _RawCombinedSpectrum(
            wavelength_m=wl,
            spectral_density_W_m2_sr_m=combined_density,
            wavelength_medium=medium,
            photon_energy_convention=convention,
        ),
        grid=grid_decl,
    )

    # 3. Line-blending audit between active Ar I lines and N2 SPS rotational lines in target medium.
    n2_line_target_nm = (
        convert_wavelength_medium(n2_line_vac_m, source=WavelengthMedium.VACUUM, target=medium)
        * 1e9
    )
    blended: list[SpeciesBlendFeature] = []
    wl_min_nm = float(wl[0]) * 1e9
    wl_max_nm = float(wl[-1]) * 1e9
    for tr in scene_input.ar_snapshot.transitions:
        if full_ar_pop.get(tr.upper_level_id, 0.0) <= 0.0:
            continue
        ar_nm = float(
            convert_wavelength_medium(
                np.array([tr.wavelength_nm * 1e-9], dtype=np.float64),
                source=tr.wavelength_medium,
                target=medium,
            )[0]
            * 1e9
        )
        if not (wl_min_nm <= ar_nm <= wl_max_nm):
            continue
        diffs = np.abs(n2_line_target_nm - ar_nm)
        nearest_idx = int(np.argmin(diffs))
        sep_nm = float(diffs[nearest_idx])
        if sep_nm <= scene_input.blend_window_nm:
            ar_center = float(np.interp(ar_nm * 1e-9, wl, ar_v2.spectral_density))
            n2_center = float(np.interp(ar_nm * 1e-9, wl, n2_v2.spectral_density))
            ratio = (
                float(n2_center / ar_center)
                if ar_center > 0.0 and math.isfinite(n2_center / ar_center)
                else None
            )
            blended.append(
                SpeciesBlendFeature(
                    ar_transition_id=tr.transition_id,
                    ar_wavelength_nm=ar_nm,
                    n2_band_id=n2_line_bands[nearest_idx],
                    nearest_n2_line_wavelength_nm=float(n2_line_target_nm[nearest_idx]),
                    separation_nm=sep_nm,
                    ar_peak_density_W_m2_sr_m=ar_center,
                    n2_density_at_ar_center_W_m2_sr_m=n2_center,
                    n2_to_ar_center_ratio=ratio,
                )
            )

    ar_int = float(np.trapezoid(ar_v2.spectral_density, wl))
    n2_int = float(np.trapezoid(n2_v2.spectral_density, wl))
    comb_int = float(np.trapezoid(combined_v2.spectral_density, wl))

    provenance = {
        "ar_i_snapshot": normalize_sha256(scene_input.ar_snapshot_sha256),
        "n2_sps_catalog": normalize_sha256(scene_input.n2_catalog_sha256),
    }
    hasher = hashlib.sha256()
    hasher.update(
        json.dumps(
            {
                "wavelength_medium": medium.value,
                "photon_energy_convention": convention.value,
                "coupling_regime": scene_input.coupling_regime,
                "n2_coupling_model": n2_model_label,
                "provenance": provenance,
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    )
    hasher.update(np.ascontiguousarray(wl, dtype="<f8").tobytes())
    hasher.update(np.ascontiguousarray(combined_v2.spectral_density, dtype="<f8").tobytes())

    return ArN2MixedSceneResult(
        wavelength_medium=medium,
        photon_energy_convention=convention,
        coupling_regime=scene_input.coupling_regime,
        n2_coupling_model=n2_model_label,
        species_provenance=provenance,
        ar_i_spectrum_v2=ar_v2,
        n2_sps_spectrum_v2=n2_v2,
        combined_spectrum_v2=combined_v2,
        combined_sha256=f"sha256:{hasher.hexdigest()}",
        ar_i_integrated_radiance_W_m2_sr=ar_int,
        n2_sps_integrated_radiance_W_m2_sr=n2_int,
        combined_integrated_radiance_W_m2_sr=comb_int,
        blended_features=tuple(blended),
    )


def observe_ar_n2_mixed_scene(
    scene: ArN2MixedSceneResult,
    acquisition: SceneAcquisition,
) -> ObservedArN2MixedScene:
    """Observe the combined Ar I + N2 SPS SpectrumV2 (and per-species views) natively."""
    obs_comb = observe_exit_spectrum(scene.combined_spectrum_v2, acquisition)
    obs_ar = observe_exit_spectrum(scene.ar_i_spectrum_v2, acquisition)
    obs_n2 = observe_exit_spectrum(scene.n2_sps_spectrum_v2, acquisition)
    return ObservedArN2MixedScene(
        scene=scene,
        observation=obs_comb,
        ar_only_observation=obs_ar,
        n2_only_observation=obs_n2,
    )


def uv_ar_i_illustration_snapshot() -> tuple[AtomicSnapshot, str]:
    """Portable synthetic UV Ar I 2-line fixture near the N2 SPS (0,1) 357.69 nm band head."""
    def _canonical_sha256(payload: object) -> str:
        raw = json.dumps(
            payload, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
        return f"sha256:{hashlib.sha256(raw).hexdigest()}"

    src_hash = _canonical_sha256(
        {"fixture": "v07d-uv-ar-i-superposition-illustration", "lines_nm": [357.66, 360.65]}
    )
    snap = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="v07d-uv-ar-i-superposition-illustration",
        sources=(
            SourceRecord(
                source_id="src-ar-uv-synthetic-illustration",
                source_version="synthetic-illustration-only",
                access_date=date(2026, 12, 13),
                source_hash=src_hash,
                license_status=LicenseStatus.UNKNOWN,
            ),
        ),
        levels=(
            AtomicLevel(
                level_id="ar-i-4s-lo",
                species="Ar I",
                display_name="4s[3/2]2",
                energy_eV=11.548,
                degeneracy=5,
                source_id="src-ar-uv-synthetic-illustration",
            ),
            AtomicLevel(
                level_id="ar-i-5p-blend",
                species="Ar I",
                display_name="5p-blend (357.66 nm)",
                energy_eV=15.014,
                degeneracy=5,
                source_id="src-ar-uv-synthetic-illustration",
            ),
            AtomicLevel(
                level_id="ar-i-5p-isolated",
                species="Ar I",
                display_name="5p-isolated (360.65 nm)",
                energy_eV=14.986,
                degeneracy=3,
                source_id="src-ar-uv-synthetic-illustration",
            ),
        ),
        transitions=(
            Transition(
                transition_id="ar-i-357.66nm",
                upper_level_id="ar-i-5p-blend",
                lower_level_id="ar-i-4s-lo",
                wavelength_nm=357.66,
                wavelength_medium=WavelengthMedium.AIR,
                einstein_a_s=2.5e6,
                source_id="src-ar-uv-synthetic-illustration",
            ),
            Transition(
                transition_id="ar-i-360.65nm",
                upper_level_id="ar-i-5p-isolated",
                lower_level_id="ar-i-4s-lo",
                wavelength_nm=360.65,
                wavelength_medium=WavelengthMedium.AIR,
                einstein_a_s=1.8e6,
                source_id="src-ar-uv-synthetic-illustration",
            ),
        ),
    )
    return snap, _canonical_sha256(snap.model_dump(mode="json"))


def synthesize_ar_n2_independent_source(
    n2_catalog_path: Path,
    *,
    n2_rotational_temperature_K: float,
    n2_upper_v0_column_density_m2: float,
    ar_blend_population_m3: float,
    ar_isolated_population_m3: float,
    grid_m: NDArray[np.float64],
    medium: Literal[WavelengthMedium.AIR, WavelengthMedium.VACUUM],
    line_of_sight_m: float,
    ar_sigma_m: float,
    n2_sigma_m: float,
    lorentz_hwhm_m: float = 0.0,
    band_ids: tuple[str, ...] | None = None,
    max_rotational_quantum: int | None = None,
    n2_use_triplet_reference: bool = False,
) -> ArN2MixedSceneResult:
    """Synthesize the 2-line UV Ar I + N2 SPS independent superposition source."""
    n2_cat, n2_sha = load_n2_sps_catalog(n2_catalog_path)
    ar_snap, ar_sha = uv_ar_i_illustration_snapshot()
    return synthesize_ar_n2_mixed_scene(
        ArN2MixedSceneInput(
            ar_snapshot=ar_snap,
            ar_snapshot_sha256=ar_sha,
            ar_populations_m3={
                "ar-i-5p-blend": ar_blend_population_m3,
                "ar-i-5p-isolated": ar_isolated_population_m3,
            },
            line_of_sight_m=line_of_sight_m,
            n2_catalog=n2_cat,
            n2_catalog_sha256=n2_sha,
            n2_rotational_temperature_K=n2_rotational_temperature_K,
            n2_upper_v0_column_density_m2=n2_upper_v0_column_density_m2,
            wavelength_m=grid_m,
            wavelength_medium=medium,
            ar_gaussian_sigma_m=ar_sigma_m,
            ar_lorentz_hwhm_m=lorentz_hwhm_m,
            n2_gaussian_sigma_m=n2_sigma_m,
            n2_lorentz_hwhm_m=lorentz_hwhm_m,
            n2_band_ids=band_ids,
            n2_max_rotational_quantum=(
                max_rotational_quantum
                if max_rotational_quantum is not None
                else recommended_n2_rotational_cutoff(n2_rotational_temperature_K)
            ),
            n2_use_triplet_reference=n2_use_triplet_reference,
        )
    )


__all__ = [
    "ArN2MixedSceneInput",
    "ArN2MixedSceneResult",
    "MULTI_SPECIES_MISSING_PHYSICS",
    "ObservedArN2MixedScene",
    "SpeciesBlendFeature",
    "observe_ar_n2_mixed_scene",
    "synthesize_ar_n2_independent_source",
    "synthesize_ar_n2_mixed_scene",
    "uv_ar_i_illustration_snapshot",
]
