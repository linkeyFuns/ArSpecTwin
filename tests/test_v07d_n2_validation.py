"""V07-D04 tests: independent triplet 3Pi -> 3Pi N2 SPS validation & applicability domain."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest

from arspectwin.infer.unified_problem import (
    BoundInferenceProblem,
    DiagnosticObservation,
    ForwardModelIdentity,
    InferenceProblem,
    ParameterSpec,
    solve_inference_problem,
)
from arspectwin.schemas import WavelengthMedium
from arspectwin.spectra.molecular_n2_reference import (
    DEFAULT_A0_B3PIG_CM1,
    DEFAULT_A0_C3PIU_CM1,
    generate_n2_sps_triplet_lines,
    synthesize_n2_sps_triplet_reference,
)
from arspectwin.spectra.molecular_n2_sps import (
    load_n2_sps_catalog,
    synthesize_n2_sps_spectrum,
)

_CATALOG_PATH = Path("configs/models/n2_sps_v0_minimal_v0.1.0.yaml")


def test_triplet_sum_rule_and_exact_zero_spin_orbit_collapse_to_case_b() -> None:
    catalog, cat_sha = load_n2_sps_catalog(_CATALOG_PATH)

    # 1. Verify catalog provenance audit notes are explicitly populated.
    assert "de_cm1" in catalog.upper_state.constant_provenance_notes
    assert "de_cm1" in catalog.lower_state.constant_provenance_notes
    assert all(
        b.table_provenance_note and "Table 9" in b.table_provenance_note
        for b in catalog.bands
    )

    # 2. Verify exact sum rule sum_{J'', F''} S = 2 J' + 1 for every upper level at physical A_0.
    lines_phys = generate_n2_sps_triplet_lines(
        catalog,
        spin_orbit_upper_cm1=DEFAULT_A0_C3PIU_CM1,
        spin_orbit_lower_cm1=DEFAULT_A0_B3PIG_CM1,
        band_ids=("n2-sps-0-0",),
        max_j_upper=25,
        min_line_strength=0.0,
    )
    sum_by_upper: dict[tuple[int, int], float] = {}
    for ln in lines_phys:
        key = (ln.j_upper, ln.f_upper)
        sum_by_upper[key] = sum_by_upper.get(key, 0.0) + ln.honl_london_factor
    for (j_up, _f_up), s_tot in sum_by_upper.items():
        assert s_tot == pytest.approx(2.0 * j_up + 1.0, rel=1e-11, abs=1e-11)
    # Physical intermediate coupling generates genuine satellite branches (F' != F'').
    assert any(ln.is_satellite for ln in lines_phys)

    # 3. Exact collapse when A_upper = A_lower = 0: triplet spectrum matches Hund case (b)!
    wl_m = np.linspace(334.0e-9, 338.0e-9, 1201)
    sigma_m = 0.015e-9
    spec_case_b = synthesize_n2_sps_spectrum(
        catalog,
        rotational_temperature_K=650.0,
        upper_v0_column_density_m2=1.0e14,
        wavelength_m=wl_m,
        wavelength_medium=WavelengthMedium.AIR,
        gaussian_sigma_m=sigma_m,
        band_ids=("n2-sps-0-0",),
        max_n_upper=55,
        catalog_sha256=cat_sha,
    )
    spec_trip_a0 = synthesize_n2_sps_triplet_reference(
        catalog,
        rotational_temperature_K=650.0,
        upper_v0_column_density_m2=1.0e14,
        wavelength_m=wl_m,
        wavelength_medium=WavelengthMedium.AIR,
        gaussian_sigma_m=sigma_m,
        spin_orbit_upper_cm1=0.0,
        spin_orbit_lower_cm1=0.0,
        band_ids=("n2-sps-0-0",),
        max_j_upper=56,
    )
    # Partition function ratio is exact spin multiplicity 3 at A=0!
    assert spec_trip_a0.rotational_partition_function == pytest.approx(
        3.0 * spec_case_b.rotational_partition_function, rel=1e-6
    )
    # Full spectral radiance agrees to < 1e-4 relative L2 (only tiny high-J boundary cutoff diff).
    y_b = spec_case_b.spectrum_v2.spectral_density
    y_t0 = spec_trip_a0.spectrum_v2.spectral_density
    rel_l2 = float(np.linalg.norm(y_t0 - y_b) / np.linalg.norm(y_b))
    assert rel_l2 < 1e-4


def test_lorentzian_wing_truncation_and_air_vacuum_window_conservation() -> None:
    catalog, _ = load_n2_sps_catalog(_CATALOG_PATH)
    wl_narrow = np.linspace(335.5e-9, 337.6e-9, 601)
    wl_wide = np.linspace(330.0e-9, 342.0e-9, 3001)

    # Pure Gaussian captures >99.9% inside wide window, whereas Lorentz wing loses measurable flux
    # inside a narrow window!
    ref_gauss = synthesize_n2_sps_triplet_reference(
        catalog,
        rotational_temperature_K=600.0,
        upper_v0_column_density_m2=1.0e14,
        wavelength_m=wl_wide,
        wavelength_medium=WavelengthMedium.AIR,
        gaussian_sigma_m=0.04e-9,
        lorentz_hwhm_m=0.0,
        band_ids=("n2-sps-0-0",),
        max_j_upper=55,
    )
    ref_lorentz_narrow = synthesize_n2_sps_triplet_reference(
        catalog,
        rotational_temperature_K=600.0,
        upper_v0_column_density_m2=1.0e14,
        wavelength_m=wl_narrow,
        wavelength_medium=WavelengthMedium.AIR,
        gaussian_sigma_m=0.005e-9,
        lorentz_hwhm_m=0.08e-9,
        band_ids=("n2-sps-0-0",),
        max_j_upper=55,
    )
    assert ref_gauss.window_captured_fraction > 0.999
    assert ref_lorentz_narrow.window_captured_fraction < 0.97

    # Air vs Vacuum integral conservation on matched physical domain.
    ref_vac = synthesize_n2_sps_triplet_reference(
        catalog,
        rotational_temperature_K=600.0,
        upper_v0_column_density_m2=1.0e14,
        wavelength_m=np.linspace(330.1e-9, 342.1e-9, 3001),
        wavelength_medium=WavelengthMedium.VACUUM,
        gaussian_sigma_m=0.04e-9,
        band_ids=("n2-sps-0-0",),
        max_j_upper=55,
    )
    assert ref_vac.integrated_window_radiance_W_m2_sr == pytest.approx(
        ref_gauss.integrated_window_radiance_W_m2_sr, rel=5e-4
    )


def test_cross_model_trot_bias_across_resolution_defines_applicability_domain() -> None:
    """Generate truth with exact triplet 3Pi model, invert with Hund case (b) across FWHM."""
    catalog, cat_sha = load_n2_sps_catalog(_CATALOG_PATH)
    true_trot = 650.0
    true_col = 2.0e14
    wl_m = np.linspace(333.5e-9, 338.2e-9, 471)  # 0.01 nm step

    fwhm_to_sigma = 1.0 / (2.0 * math.sqrt(2.0 * math.log(2.0)))
    results: dict[float, tuple[float, float, float]] = {}

    for fwhm_nm in (0.04, 0.25):
        sigma_m = fwhm_nm * 1e-9 * fwhm_to_sigma
        ref = synthesize_n2_sps_triplet_reference(
            catalog,
            rotational_temperature_K=true_trot,
            upper_v0_column_density_m2=true_col,
            wavelength_m=wl_m,
            wavelength_medium=WavelengthMedium.AIR,
            gaussian_sigma_m=sigma_m,
            band_ids=("n2-sps-0-0",),
            max_j_upper=55,
        )
        y_truth = ref.spectrum_v2.spectral_density
        y_case_b = synthesize_n2_sps_spectrum(
            catalog,
            rotational_temperature_K=true_trot,
            upper_v0_column_density_m2=true_col,
            wavelength_m=wl_m,
            wavelength_medium=WavelengthMedium.AIR,
            gaussian_sigma_m=sigma_m,
            band_ids=("n2-sps-0-0",),
            max_n_upper=55,
            catalog_sha256=cat_sha,
        ).spectrum_v2.spectral_density
        spectral_rel_l2 = float(np.linalg.norm(y_truth - y_case_b) / np.linalg.norm(y_truth))

        # Invert triplet truth using Hund case (b) minimal model with 1% peak noise variance floor.
        peak_val = float(np.max(y_truth))
        sigma_noise = np.maximum(0.01 * peak_val, 0.01 * y_truth)
        edges = np.empty(wl_m.size + 1, dtype=np.float64)
        step = float(wl_m[1] - wl_m[0])
        edges[:-1] = wl_m - 0.5 * step
        edges[-1] = wl_m[-1] + 0.5 * step
        obs = DiagnosticObservation(
            observation_id=f"n2-triplet-fwhm-{fwhm_nm:.2f}nm",
            observation_kind="array_pixels",
            wavelength_medium=WavelengthMedium.AIR,
            coordinate_m=wl_m,
            coordinate_edges_m=edges,
            values=y_truth,
            valid_mask=np.ones(wl_m.size, dtype=np.bool_),
            variance=sigma_noise**2,
            data_semantics="calibrated_radiance",
            data_origin="synthetic_simulation",
            evidence_level="E3",
            instrument_config_sha256="sha256:" + "a" * 64,
            source_provenance={"n2_catalog": cat_sha},
        )
        problem = InferenceProblem(
            problem_id=f"n2-cross-model-{fwhm_nm:.2f}nm",
            forward_model=ForwardModelIdentity(
                model_id="n2_sps_hund_case_b_v0",
                model_family="custom",
                population_model="rotational_boltzmann_case_b",
                transfer_mode="optically_thin",
                source_hashes={"n2_catalog": cat_sha},
                review_status="simulation_assumption_only",
            ),
            parameters=(
                ParameterSpec(
                    name="t_rot_K",
                    unit="K",
                    role="free",
                    value=450.0,
                    lower=200.0,
                    upper=2500.0,
                    transform="identity",
                    scale=100.0,
                ),
                ParameterSpec(
                    name="col_m2",
                    unit="m^-2",
                    role="free",
                    value=1.0e14,
                    lower=1.0e12,
                    upper=1.0e17,
                    transform="log10",
                    scale=0.5,
                ),
            ),
            likelihood="gaussian_wls",
            optimizer="trf_wls_multistart",
        )

        def _predict(phys: dict[str, float], _sig: float = sigma_m) -> np.ndarray:
            return synthesize_n2_sps_spectrum(
                catalog,
                rotational_temperature_K=phys["t_rot_K"],
                upper_v0_column_density_m2=phys["col_m2"],
                wavelength_m=wl_m,
                wavelength_medium=WavelengthMedium.AIR,
                gaussian_sigma_m=_sig,
                band_ids=("n2-sps-0-0",),
                max_n_upper=55,
                catalog_sha256=cat_sha,
            ).spectrum_v2.spectral_density

        fit = solve_inference_problem(BoundInferenceProblem(problem, obs, _predict))
        assert fit.status == "converged" and fit.estimated_physical is not None
        assert fit.reduced_statistic is not None
        t_hat = fit.estimated_physical["t_rot_K"]
        results[fwhm_nm] = (
            spectral_rel_l2,
            abs(t_hat - true_trot) / true_trot,
            fit.reduced_statistic,
        )

    # At fine resolution (0.04 nm), triplet fine structure causes LARGE mismatch & chi^2.
    fine_l2, _fine_t_err, fine_rchi2 = results[0.04]
    # At medium resolution (0.25 nm), Hund case (b) tracks the triplet envelope cleanly.
    med_l2, med_t_err, med_rchi2 = results[0.25]

    assert fine_l2 > 3.0 * med_l2
    assert fine_rchi2 > 5.0 * med_rchi2
    assert med_t_err < 0.05  # < 5% cross-model T_rot bias at 0.25 nm FWHM!

    # Input & resolution guards on independent triplet reference generator.
    with pytest.raises(ValueError, match="empty"):
        generate_n2_sps_triplet_lines(catalog, band_ids=())
    with pytest.raises(ValueError, match="duplicates"):
        generate_n2_sps_triplet_lines(catalog, band_ids=("n2-sps-0-0", "n2-sps-0-0"))
    with pytest.raises(ValueError, match="does not resolve"):
        synthesize_n2_sps_triplet_reference(
            catalog,
            rotational_temperature_K=650.0,
            upper_v0_column_density_m2=1e14,
            wavelength_m=np.linspace(334.0e-9, 338.0e-9, 25),  # 0.17 nm step >> 0.02 nm FWHM!
            wavelength_medium=WavelengthMedium.AIR,
            gaussian_sigma_m=0.008e-9,
            band_ids=("n2-sps-0-0",),
        )
