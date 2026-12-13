"""V07-D05 tests: controlled optically thin Ar I + N2 SPS multi-species superposition."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pytest

from arspectwin.instrument.acquisition import ScanAxis, TimeBinSpec
from arspectwin.instrument.config import GeneralSpectrometerConfig
from arspectwin.instrument.sr430 import SR430Configuration, SR430SyntheticCalibration
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.simulate.multispecies_scene import (
    ArN2MixedSceneInput,
    observe_ar_n2_mixed_scene,
    synthesize_ar_n2_mixed_scene,
)
from arspectwin.simulate.scene_observation import (
    ArraySceneAcquisition,
    ArraySceneObservation,
    SR430SceneAcquisition,
    SR430SceneObservation,
)
from arspectwin.spectra.molecular_n2_sps import load_n2_sps_catalog

_CATALOG_PATH = Path("configs/models/n2_sps_v0_minimal_v0.1.0.yaml")


def _uv_ar_i_fixture() -> tuple[AtomicSnapshot, str]:
    """Minimal optically thin UV Ar I fixture near N2 SPS (0,1) 357.69 nm band head."""
    snap = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="v07d-uv-ar-i-blend-fixture",
        sources=(
            SourceRecord(
                source_id="src-ar-uv-test",
                source_version="test-1.0",
                access_date=date(2026, 12, 13),
                source_hash="sha256:" + "1" * 64,
                license_status=LicenseStatus.REVIEWED,
            ),
        ),
        levels=(
            AtomicLevel(
                level_id="ar-i-4s-lo",
                species="Ar I",
                display_name="4s[3/2]2",
                energy_eV=11.548,
                degeneracy=5,
                source_id="src-ar-uv-test",
            ),
            AtomicLevel(
                level_id="ar-i-5p-blend",
                species="Ar I",
                display_name="5p-blend",
                energy_eV=15.014,
                degeneracy=5,
                source_id="src-ar-uv-test",
            ),
            AtomicLevel(
                level_id="ar-i-5p-clean",
                species="Ar I",
                display_name="5p-clean",
                energy_eV=14.986,
                degeneracy=3,
                source_id="src-ar-uv-test",
            ),
        ),
        transitions=(
            # Blended directly onto N2 SPS (0,1) 357.69 nm band head!
            Transition(
                transition_id="ar-i-357.66nm-blended",
                upper_level_id="ar-i-5p-blend",
                lower_level_id="ar-i-4s-lo",
                wavelength_nm=357.66,
                wavelength_medium=WavelengthMedium.AIR,
                einstein_a_s=2.5e6,
                source_id="src-ar-uv-test",
            ),
            # Isolated UV Ar I line well redward of the violet-degraded (0,1) band head.
            Transition(
                transition_id="ar-i-360.65nm-isolated",
                upper_level_id="ar-i-5p-clean",
                lower_level_id="ar-i-4s-lo",
                wavelength_nm=360.65,
                wavelength_medium=WavelengthMedium.AIR,
                einstein_a_s=1.8e6,
                source_id="src-ar-uv-test",
            ),
        ),
    )
    return snap, "sha256:" + "a" * 64


def test_ar_n2_superposition_additivity_dual_instruments_and_blend_audit() -> None:
    ar_snap, ar_sha = _uv_ar_i_fixture()
    n2_cat, n2_sha = load_n2_sps_catalog(_CATALOG_PATH)

    wl_m = np.linspace(352.0e-9, 362.0e-9, 2001)  # 5 pm step
    scene_in = ArN2MixedSceneInput(
        ar_snapshot=ar_snap,
        ar_snapshot_sha256=ar_sha,
        ar_populations_m3={"ar-i-5p-blend": 1.0e14, "ar-i-5p-clean": 1.2e14},
        line_of_sight_m=0.05,
        n2_catalog=n2_cat,
        n2_catalog_sha256=n2_sha,
        n2_rotational_temperature_K=650.0,
        n2_upper_v0_column_density_m2=1.5e14,
        wavelength_m=wl_m,
        wavelength_medium=WavelengthMedium.AIR,
        ar_gaussian_sigma_m=0.025e-9,
        n2_gaussian_sigma_m=0.025e-9,
        n2_band_ids=("n2-sps-0-1",),
        blend_window_nm=0.20,
    )
    res = synthesize_ar_n2_mixed_scene(scene_in)

    # 1. Exact scientific scope & additivity audit.
    assert res.coupling_regime == "independent_prescribed_populations_superposition"
    assert res.simulation_assumption_only is True
    assert res.experimental_validation is False
    assert "ar_metastable_to_n2_c3piu_excitation_transfer" in res.missing_physics
    np.testing.assert_allclose(
        res.combined_spectrum_v2.spectral_density,
        res.ar_i_spectrum_v2.spectral_density + res.n2_sps_spectrum_v2.spectral_density,
        rtol=1e-13,
        atol=0.0,
    )
    assert res.combined_integrated_radiance_W_m2_sr == pytest.approx(
        res.ar_i_integrated_radiance_W_m2_sr + res.n2_sps_integrated_radiance_W_m2_sr,
        rel=1e-12,
    )

    # 2. Blend audit flags the 357.66 nm Ar I line overlapping N2 (0,1) but NOT the 360.65 nm line!
    blended_ids = {feat.ar_transition_id for feat in res.blended_features}
    assert "ar-i-357.66nm-blended" in blended_ids
    assert "ar-i-360.65nm-isolated" not in blended_ids
    feat_357 = next(
        f for f in res.blended_features if f.ar_transition_id == "ar-i-357.66nm-blended"
    )
    assert feat_357.n2_band_id == "n2-sps-0-1"
    assert feat_357.n2_to_ar_center_ratio is not None and feat_357.n2_to_ar_center_ratio > 0.05

    # 3. Same combined SpectrumV2 feeds BOTH Array and SR430 native observations cleanly.
    array_cfg = GeneralSpectrometerConfig(
        schema_version="1.0.0",
        model_id="v07d-uv-array",
        wavelength_medium=WavelengthMedium.AIR,
        pixel_count=80,
        wavelength_min_nm=353.0,
        wavelength_max_nm=361.0,
        ilsf_wavelength_nm=(351.0, 363.0),
        ilsf_fwhm_nm=(0.25, 0.25),
        ilsf_lorentz_fraction=(0.0, 0.0),
        response_wavelength_nm=(351.0, 363.0),
        relative_response=(1.0, 1.0),
        conversion_counts_m2_sr_per_joule=1.0e5,
        exposure_s=0.1,
        dark_rate_counts_s=0.0,
        read_noise_std_counts=1.0,
        full_well_counts=1.0e9,
        nonlinearity_curvature=0.0,
        adc_bits=16,
        simulation_assumption_only=True,
    )
    obs_arr = observe_ar_n2_mixed_scene(res, ArraySceneAcquisition(instrument=array_cfg))
    assert isinstance(obs_arr.observation, ArraySceneObservation)
    assert isinstance(obs_arr.ar_only_observation, ArraySceneObservation)
    assert isinstance(obs_arr.n2_only_observation, ArraySceneObservation)
    np.testing.assert_allclose(
        obs_arr.observation.native.expected_linear_counts,
        obs_arr.ar_only_observation.native.expected_linear_counts
        + obs_arr.n2_only_observation.native.expected_linear_counts,
        rtol=1e-12,
        atol=1e-12,
    )

    sr_cfg = SR430Configuration(
        instrument_id="v07d-uv-sr430",
        grating=2,
        entrance_slit_m=50e-6,
        exit_slit_m=100e-6,
        counting_settings_id="v07d-uv-pmt",
    )
    sr_cal = SR430SyntheticCalibration(
        configuration=sr_cfg,
        response_axis=ScanAxis(np.array([352.0, 362.0]) * 1e-9, WavelengthMedium.AIR),
        quantum_efficiency=(0.25, 0.25),
        collection_etendue_m2_sr=1.0e-11,
        monochromator_passband_m=0.20e-9,
        monochromator_transmission=0.30,
        wavelength_offset_m=0.0,
        dark_rate_counts_s=0.0,
        maximum_linear_rate_counts_s=1.0e12,
    )
    sr_acq = SR430SceneAcquisition(
        setpoints=ScanAxis(np.array([357.66, 360.65]) * 1e-9, WavelengthMedium.AIR),
        time_bins=TimeBinSpec(bin_width_s=1.0e-4, bin_count=10, time_zero_s=0.0),
        acquired_windows=(100, 100),
        configuration=sr_cfg,
        calibration=sr_cal,
        synthetic_test_only=True,
    )
    obs_sr = observe_ar_n2_mixed_scene(res, sr_acq)
    assert isinstance(obs_sr.observation, SR430SceneObservation)
    assert isinstance(obs_sr.ar_only_observation, SR430SceneObservation)
    assert isinstance(obs_sr.n2_only_observation, SR430SceneObservation)
    np.testing.assert_allclose(
        obs_sr.observation.native.expected_raw_counts,
        obs_sr.ar_only_observation.native.expected_raw_counts
        + obs_sr.n2_only_observation.native.expected_raw_counts,
        rtol=1e-12,
        atol=1e-12,
    )
    # On the blended setpoint (357.66 nm) BOTH Ar and N2 contribute; on 360.65 nm N2 is ~0.
    assert obs_sr.n2_only_observation.native.expected_raw_counts[0] > 0.0
    assert (
        obs_sr.n2_only_observation.native.expected_raw_counts[1]
        < 1e-6 * obs_sr.ar_only_observation.native.expected_raw_counts[1]
    )


def test_ar_n2_scene_rejects_unimplemented_coupled_kinetics_or_absorption() -> None:
    ar_snap, ar_sha = _uv_ar_i_fixture()
    n2_cat, n2_sha = load_n2_sps_catalog(_CATALOG_PATH)
    wl_m = np.linspace(355.0e-9, 360.0e-9, 501)

    with pytest.raises(ValueError, match="self-consistent Ar-N2 collisional kinetics"):
        ArN2MixedSceneInput(
            ar_snapshot=ar_snap,
            ar_snapshot_sha256=ar_sha,
            ar_populations_m3={"ar-i-5p-blend": 1.0e14},
            line_of_sight_m=0.05,
            n2_catalog=n2_cat,
            n2_catalog_sha256=n2_sha,
            n2_rotational_temperature_K=650.0,
            n2_upper_v0_column_density_m2=1.0e14,
            wavelength_m=wl_m,
            wavelength_medium=WavelengthMedium.AIR,
            ar_gaussian_sigma_m=0.025e-9,
            n2_gaussian_sigma_m=0.025e-9,
            coupling_regime="coupled_ar_n2_kinetics",  # type: ignore[arg-type]
        )

    with pytest.raises(ValueError, match="optically_thin only"):
        ArN2MixedSceneInput(
            ar_snapshot=ar_snap,
            ar_snapshot_sha256=ar_sha,
            ar_populations_m3={"ar-i-5p-blend": 1.0e14},
            line_of_sight_m=0.05,
            n2_catalog=n2_cat,
            n2_catalog_sha256=n2_sha,
            n2_rotational_temperature_K=650.0,
            n2_upper_v0_column_density_m2=1.0e14,
            wavelength_m=wl_m,
            wavelength_medium=WavelengthMedium.AIR,
            ar_gaussian_sigma_m=0.025e-9,
            n2_gaussian_sigma_m=0.025e-9,
            transfer_mode="uniform_slab",  # type: ignore[arg-type]
        )
