"""V0.7-C tests: N2 Second Positive System minimal rovibrational band model & diagnostics."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest
from scipy.constants import c as SPEED_OF_LIGHT
from scipy.constants import h as PLANCK_H

from arspectwin.identifiability.scene_identifiability import analyze_local_identifiability
from arspectwin.infer.unified_problem import (
    BoundInferenceProblem,
    DiagnosticObservation,
    ForwardModelIdentity,
    InferenceProblem,
    ParameterSpec,
    solve_inference_problem,
)
from arspectwin.instrument.acquisition import ScanAxis, TimeBinSpec
from arspectwin.instrument.config import GeneralSpectrometerConfig
from arspectwin.instrument.sr430 import SR430Configuration, SR430SyntheticCalibration
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.scene_observation import (
    ArraySceneAcquisition,
    ArraySceneObservation,
    SR430SceneAcquisition,
    SR430SceneObservation,
    observe_exit_spectrum,
)
from arspectwin.spectra.molecular_n2_sps import (
    generate_n2_sps_rotational_lines,
    honl_london_pi_to_pi_case_b,
    load_n2_sps_catalog,
    synthesize_n2_sps_spectrum,
)

CATALOG_PATH = (
    Path(__file__).resolve().parents[1]
    / "configs"
    / "models"
    / "n2_sps_v0_minimal_v0.1.0.yaml"
)


def test_n2_sps_catalog_honl_london_sum_rule_and_band_heads() -> None:
    catalog, sha = load_n2_sps_catalog(CATALOG_PATH)
    assert sha.startswith("sha256:")
    assert catalog.species == "N2"
    assert catalog.isotopologue == "14N2"
    assert catalog.coupling_approximation == "hund_case_b_spin_summed"
    assert catalog.nuclear_spin_statistics == "14N2_I1_unresolved_lambda_doublet_uniform_weight"
    assert catalog.simulation_assumption_only is True
    assert catalog.experimental_validation is False
    assert len(catalog.bands) == 3

    # Exact Honl-London rotational sum rule: S_P(N') + S_Q(N') + S_R(N') == 2 N' + 1.
    for n_up in range(1, 81):
        total = (
            honl_london_pi_to_pi_case_b(n_up, "P", lambda_val=1)
            + honl_london_pi_to_pi_case_b(n_up, "Q", lambda_val=1)
            + honl_london_pi_to_pi_case_b(n_up, "R", lambda_val=1)
        )
        assert total == pytest.approx(2.0 * n_up + 1.0, rel=1e-14, abs=1e-14)

    # Check P-branch band heads in AIR against Lofthus & Krupenie (1977) measured P1 heads.
    wl_air = np.linspace(330.0e-9, 385.0e-9, 11001)
    mol = synthesize_n2_sps_spectrum(
        catalog,
        rotational_temperature_K=600.0,
        upper_v0_column_density_m2=1.0e13,
        wavelength_m=wl_air,
        wavelength_medium=WavelengthMedium.AIR,
        gaussian_sigma_m=10.0e-12,
        max_n_upper=60,
        catalog_sha256=sha,
    )
    assert mol.tail_population_fraction < 1e-6
    assert mol.spectrum_v2.conservation.conserved is True
    for band in catalog.bands:
        pred_head = mol.band_head_wavelengths_nm[band.band_id]
        # Hund case (b) spin-summed head lies within ~0.03 nm of measured P1 triplet sub-head.
        assert abs(pred_head - band.reference_air_head_nm) < 0.03


def test_n2_sps_radiance_conservation_medium_equivalence_and_dual_instruments() -> None:
    catalog, sha = load_n2_sps_catalog(CATALOG_PATH)
    t_rot = 600.0
    n_col = 2.0e13
    sigma_m = 8.0e-12

    # Fine grids spanning the entire (0,0) band in VACUUM and AIR.
    wl_vac = np.linspace(328.0e-9, 338.5e-9, 10501)
    wl_air = np.linspace(327.9e-9, 338.4e-9, 10501)
    spec_vac = synthesize_n2_sps_spectrum(
        catalog,
        rotational_temperature_K=t_rot,
        upper_v0_column_density_m2=n_col,
        wavelength_m=wl_vac,
        wavelength_medium=WavelengthMedium.VACUUM,
        gaussian_sigma_m=sigma_m,
        band_ids=("n2-sps-0-0",),
        max_n_upper=60,
        catalog_sha256=sha,
    )
    spec_air = synthesize_n2_sps_spectrum(
        catalog,
        rotational_temperature_K=t_rot,
        upper_v0_column_density_m2=n_col,
        wavelength_m=wl_air,
        wavelength_medium=WavelengthMedium.AIR,
        gaussian_sigma_m=sigma_m,
        band_ids=("n2-sps-0-0",),
        max_n_upper=60,
        catalog_sha256=sha,
    )
    int_vac = float(
        np.trapezoid(spec_vac.spectrum_v2.spectral_density, spec_vac.spectrum_v2.wavelength_m)
    )
    int_air = float(
        np.trapezoid(spec_air.spectrum_v2.spectral_density, spec_air.spectrum_v2.wavelength_m)
    )
    # Analytic integrated band radiance across all (0,0) rotational lines.
    hc = float(PLANCK_H * SPEED_OF_LIGHT)
    approx_band_radiance = (
        (hc / (337.2e-9)) / (4.0 * math.pi) * n_col * catalog.bands[0].einstein_a_s
    )
    assert int_vac == pytest.approx(int_air, rel=1e-4)
    assert int_vac == pytest.approx(approx_band_radiance, rel=2e-2)

    # Higher rotational temperature broadens the violet-degraded rotational tail (lower peak/area).
    spec_hot = synthesize_n2_sps_spectrum(
        catalog,
        rotational_temperature_K=1500.0,
        upper_v0_column_density_m2=n_col,
        wavelength_m=wl_air,
        wavelength_medium=WavelengthMedium.AIR,
        gaussian_sigma_m=sigma_m,
        band_ids=("n2-sps-0-0",),
        max_n_upper=80,
    )
    peak_cold = float(np.max(spec_air.spectrum_v2.spectral_density))
    peak_hot = float(np.max(spec_hot.spectrum_v2.spectral_density))
    assert peak_hot < peak_cold

    # Feed the SAME N2 SPS SpectrumV2 into BOTH existing Array and SR430 observation operators!
    arr_obs = observe_exit_spectrum(
        spec_air.spectrum_v2,
        ArraySceneAcquisition(
            instrument=GeneralSpectrometerConfig(
                schema_version="1.0.0",
                model_id="v07-n2-array",
                simulation_assumption_only=True,
                wavelength_medium=WavelengthMedium.AIR,
                wavelength_min_nm=332.0,
                wavelength_max_nm=338.0,
                pixel_count=120,
                ilsf_wavelength_nm=(327.0, 339.0),
                ilsf_fwhm_nm=(0.15, 0.15),
                ilsf_lorentz_fraction=(0.0, 0.0),
                response_wavelength_nm=(327.0, 339.0),
                relative_response=(1.0, 1.0),
                exposure_s=0.1,
                conversion_counts_m2_sr_per_joule=2.0e3,
                dark_rate_counts_s=5.0,
                read_noise_std_counts=1.5,
                full_well_counts=1.0e8,
                adc_bits=24,
                nonlinearity_curvature=0.0,
            ),
            random_seed=7,
        ),
    )
    assert isinstance(arr_obs, ArraySceneObservation)
    assert float(np.max(arr_obs.native.expected_linear_counts)) > 100.0

    sr_cfg = SR430Configuration(
        instrument_id="v07-n2-sr430",
        grating=2,
        entrance_slit_m=50e-6,
        exit_slit_m=100e-6,
        counting_settings_id="v07-pmt",
    )
    sr_cal = SR430SyntheticCalibration(
        configuration=sr_cfg,
        response_axis=ScanAxis(np.array([327.0, 339.0]) * 1e-9, WavelengthMedium.AIR),
        quantum_efficiency=(0.25, 0.25),
        collection_etendue_m2_sr=1.0e-13,
        monochromator_passband_m=0.15e-9,
        monochromator_transmission=0.30,
        wavelength_offset_m=0.0,
        dark_rate_counts_s=5.0,
        maximum_linear_rate_counts_s=1.0e9,
    )
    sr_obs = observe_exit_spectrum(
        spec_air.spectrum_v2,
        SR430SceneAcquisition(
            setpoints=ScanAxis(np.array([335.5, 336.5, 337.1]) * 1e-9, WavelengthMedium.AIR),
            time_bins=TimeBinSpec(bin_width_s=0.01, bin_count=5, time_zero_s=0.0),
            acquired_windows=(10, 10, 10),
            configuration=sr_cfg,
            calibration=sr_cal,
            synthetic_test_only=True,
            random_seed=11,
        ),
    )
    assert isinstance(sr_obs, SR430SceneObservation)
    sr_counts = sr_obs.native.expected_raw_counts
    assert float(sr_counts[-1]) > float(sr_counts[0])


def test_n2_sps_synthetic_trot_recovery_closed_loop_and_guards() -> None:
    catalog, sha = load_n2_sps_catalog(CATALOG_PATH)
    wl_air = np.linspace(331.0e-9, 338.5e-9, 3001)
    inst = GeneralSpectrometerConfig(
        schema_version="1.0.0",
        model_id="v07-n2-trot-array",
        simulation_assumption_only=True,
        wavelength_medium=WavelengthMedium.AIR,
        wavelength_min_nm=332.5,
        wavelength_max_nm=338.0,
        pixel_count=110,
        ilsf_wavelength_nm=(330.0, 339.5),
        ilsf_fwhm_nm=(0.15, 0.15),
        ilsf_lorentz_fraction=(0.0, 0.0),
        response_wavelength_nm=(330.0, 339.5),
        relative_response=(1.0, 1.0),
        exposure_s=0.1,
        conversion_counts_m2_sr_per_joule=2.5e3,
        dark_rate_counts_s=5.0,
        read_noise_std_counts=1.5,
        full_well_counts=1.0e8,
        adc_bits=24,
        nonlinearity_curvature=0.0,
    )

    def _predict(params: dict[str, float]) -> np.ndarray:
        mol = synthesize_n2_sps_spectrum(
            catalog,
            rotational_temperature_K=params["rotational_temperature_K"],
            upper_v0_column_density_m2=params["upper_v0_column_density_m2"],
            wavelength_m=wl_air,
            wavelength_medium=WavelengthMedium.AIR,
            gaussian_sigma_m=8.0e-12,
            band_ids=("n2-sps-0-0",),
            max_n_upper=55,
            catalog_sha256=sha,
        )
        obs_arr = observe_exit_spectrum(
            mol.spectrum_v2, ArraySceneAcquisition(instrument=inst, random_seed=None)
        )
        assert isinstance(obs_arr, ArraySceneObservation)
        return obs_arr.native.expected_linear_counts

    truth = {"rotational_temperature_K": 650.0, "upper_v0_column_density_m2": 5.0e14}
    mol_true = synthesize_n2_sps_spectrum(
        catalog,
        rotational_temperature_K=truth["rotational_temperature_K"],
        upper_v0_column_density_m2=truth["upper_v0_column_density_m2"],
        wavelength_m=wl_air,
        wavelength_medium=WavelengthMedium.AIR,
        gaussian_sigma_m=8.0e-12,
        band_ids=("n2-sps-0-0",),
        max_n_upper=55,
        catalog_sha256=sha,
    )
    obs_true = observe_exit_spectrum(
        mol_true.spectrum_v2, ArraySceneAcquisition(instrument=inst, random_seed=20261213)
    )
    assert isinstance(obs_true, ArraySceneObservation)
    sampled = obs_true.native.counts

    diag_obs = DiagnosticObservation(
        observation_id="n2-sps-trot-synth",
        observation_kind="array_pixels",
        data_origin="synthetic_controlled",
        data_semantics="raw_counts",
        wavelength_medium=WavelengthMedium.AIR,
        coordinate_m=obs_true.native.pixel_centers_m,
        values=sampled,
        valid_mask=np.ones_like(sampled, dtype=np.bool_),
        variance=np.maximum(obs_true.conditional_linear_variance_counts2, 1.0),
        raw_counts=sampled,
        coordinate_edges_m=obs_true.pixel_edges_m,
        instrument_config_sha256=obs_true.configuration_sha256,
        evidence_level="E3",
        source_provenance={"n2_sps_catalog": sha},
    )
    identity = ForwardModelIdentity(
        model_id="n2-sps-v0-hund-case-b",
        model_family="custom",
        population_model="rotational_boltzmann_v0",
        transfer_mode="optically_thin",
        source_hashes={"n2_sps_catalog": sha},
        review_status="unreviewed",
    )
    fit_params = (
        ParameterSpec(
            name="rotational_temperature_K",
            unit="K",
            role="free",
            value=420.0,
            lower=150.0,
            upper=3000.0,
            transform="log",
            scale=0.3,
        ),
        ParameterSpec(
            name="upper_v0_column_density_m2",
            unit="m^-2",
            role="free",
            value=2.0e14,
            lower=1.0e11,
            upper=1.0e17,
            transform="log",
            scale=0.5,
        ),
    )
    prob = InferenceProblem(
        problem_id="n2-sps-trot-recovery",
        forward_model=identity,
        parameters=fit_params,
        likelihood="gaussian_wls",
        optimizer="trf_wls_multistart",
        max_evaluations=120,
    )
    bound = BoundInferenceProblem(prob, diag_obs, _predict)
    res = solve_inference_problem(bound)
    assert res.status == "converged"
    assert res.estimated_physical is not None
    assert res.validation_claim.experimental_validation is False
    assert (
        abs(res.estimated_physical["rotational_temperature_K"] - truth["rotational_temperature_K"])
        / truth["rotational_temperature_K"]
        < 0.03
    )
    assert (
        abs(
            res.estimated_physical["upper_v0_column_density_m2"]
            - truth["upper_v0_column_density_m2"]
        )
        / truth["upper_v0_column_density_m2"]
        < 0.03
    )

    ident = analyze_local_identifiability(bound, evaluation_physical=res.estimated_physical)
    assert ident.is_data_locally_full_rank is True
    assert ident.data_effective_rank == 2
    assert ident.data_local_std_physical_delta is not None
    trot_std = ident.data_local_std_physical_delta["rotational_temperature_K"]
    trot_err = abs(
        res.estimated_physical["rotational_temperature_K"] - truth["rotational_temperature_K"]
    )
    assert trot_err <= 3.5 * trot_std

    # Negative guards (C3 duplicate/empty band_ids, R4 coarse grid & high-T tail, S4 Voigt).
    with pytest.raises(ValueError, match="unknown N2 SPS band_id"):
        generate_n2_sps_rotational_lines(catalog, band_ids=("n2-sps-9-9",))
    with pytest.raises(ValueError, match="must not be empty"):
        generate_n2_sps_rotational_lines(catalog, band_ids=())
    with pytest.raises(ValueError, match="must not contain duplicates"):
        generate_n2_sps_rotational_lines(catalog, band_ids=("n2-sps-0-0", "n2-sps-0-0"))
    with pytest.raises(ValueError, match="rotational_temperature_K"):
        synthesize_n2_sps_spectrum(
            catalog,
            rotational_temperature_K=10.0,
            upper_v0_column_density_m2=1e12,
            wavelength_m=wl_air,
            wavelength_medium=WavelengthMedium.AIR,
            gaussian_sigma_m=8e-12,
        )
    # R4: Coarse grid (100 pm step vs 11.8 pm FWHM) must be rejected.
    with pytest.raises(ValueError, match="does not resolve intrinsic Voigt FWHM"):
        synthesize_n2_sps_spectrum(
            catalog,
            rotational_temperature_K=600.0,
            upper_v0_column_density_m2=1e13,
            wavelength_m=np.linspace(332.0e-9, 338.0e-9, 61),
            wavelength_medium=WavelengthMedium.AIR,
            gaussian_sigma_m=5.0e-12,
            band_ids=("n2-sps-0-0",),
        )
    # R4: High T with truncated max_n_upper=60 fails tail gate; max_n_upper=150 passes.
    with pytest.raises(ValueError, match="rotational truncation tail fraction"):
        synthesize_n2_sps_spectrum(
            catalog,
            rotational_temperature_K=6000.0,
            upper_v0_column_density_m2=1e13,
            wavelength_m=wl_air,
            wavelength_medium=WavelengthMedium.AIR,
            gaussian_sigma_m=8.0e-12,
            band_ids=("n2-sps-0-0",),
            max_n_upper=60,
        )
    hot_ok = synthesize_n2_sps_spectrum(
        catalog,
        rotational_temperature_K=6000.0,
        upper_v0_column_density_m2=1e13,
        wavelength_m=wl_air,
        wavelength_medium=WavelengthMedium.AIR,
        gaussian_sigma_m=8.0e-12,
        band_ids=("n2-sps-0-0",),
        max_n_upper=150,
    )
    assert hot_ok.tail_population_fraction < 1e-2
    # S4: Non-zero Lorentzian Voigt profile conserves integrated band radiance.
    voigt_spec = synthesize_n2_sps_spectrum(
        catalog,
        rotational_temperature_K=600.0,
        upper_v0_column_density_m2=1e13,
        wavelength_m=np.linspace(328.0e-9, 338.5e-9, 5251),
        wavelength_medium=WavelengthMedium.AIR,
        gaussian_sigma_m=6.0e-12,
        lorentz_hwhm_m=4.0e-12,
        band_ids=("n2-sps-0-0",),
        max_n_upper=60,
    )
    assert voigt_spec.spectrum_v2.conservation.conserved is True
    assert float(np.max(voigt_spec.spectrum_v2.spectral_density)) > 0.0
    # S3: Invalid catalog_sha256 format rejected.
    with pytest.raises(ValueError, match="catalog_sha256"):
        synthesize_n2_sps_spectrum(
            catalog,
            rotational_temperature_K=600.0,
            upper_v0_column_density_m2=1e13,
            wavelength_m=wl_air,
            wavelength_medium=WavelengthMedium.AIR,
            gaussian_sigma_m=8.0e-12,
            band_ids=("n2-sps-0-0",),
            catalog_sha256="not-a-hash",
        )
