"""V06-05 and V06-06 tests: local identifiability, coupling, and separable uncertainty."""

from __future__ import annotations

import math

import numpy as np
import pytest

from arspectwin.identifiability.scene_identifiability import (
    LOCALITY_CAVEAT,
    analyze_local_identifiability,
)
from arspectwin.infer.scene_recovery import (
    generate_synthetic_observation,
    make_vacuum_ar_i_predictor,
)
from arspectwin.infer.uncertainty import (
    ALL_UNCERTAINTY_CATEGORIES,
    UncertaintySourceRecord,
    build_uncertainty_budget,
    linear_error_propagation,
    monte_carlo_uncertainty_propagation,
)
from arspectwin.infer.unified_problem import (
    BoundInferenceProblem,
    InferenceProblem,
    ParameterSpec,
)
from arspectwin.instrument.config import GeneralSpectrometerConfig
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.scene_observation import ArraySceneAcquisition
from tests.test_v06_synthetic_recovery import _ar_i_source


def _array_cfg(
    *,
    wl_min_nm: float = 750.0,
    wl_max_nm: float = 754.0,
    pixels: int = 160,
    ilsf_fwhm_nm: float = 0.05,
) -> ArraySceneAcquisition:
    return ArraySceneAcquisition(
        instrument=GeneralSpectrometerConfig(
            schema_version="1.0.0",
            model_id=f"v06-ident-fwhm-{ilsf_fwhm_nm:.3f}",
            simulation_assumption_only=True,
            wavelength_medium=WavelengthMedium.VACUUM,
            wavelength_min_nm=wl_min_nm,
            wavelength_max_nm=wl_max_nm,
            pixel_count=pixels,
            ilsf_wavelength_nm=(749.0, 755.0),
            ilsf_fwhm_nm=(ilsf_fwhm_nm, ilsf_fwhm_nm),
            ilsf_lorentz_fraction=(0.0, 0.0),
            response_wavelength_nm=(749.0, 755.0),
            relative_response=(1.0, 1.0),
            exposure_s=0.1,
            conversion_counts_m2_sr_per_joule=2.5e3,
            dark_rate_counts_s=5.0,
            read_noise_std_counts=1.5,
            full_well_counts=1.0e7,
            adc_bits=24,
            nonlinearity_curvature=0.0,
        ),
        random_seed=None,
    )


def test_coupled_density_path_rank_deficiency_and_weakest_direction() -> None:
    """In optically thin emission, (n_Ar, L) has rank 1 and weakest vector (+1/sqrt2, -1/sqrt2)."""
    src = _ar_i_source(
        population_mode="boltzmann_neutral_gas",
        texc=0.85,
        n_ar=1.0e20,
        los_m=0.05,
        sigma_pm=20.0,
    )
    acq = _array_cfg()
    obs = generate_synthetic_observation(src, acq, observation_id="ident-degen", use_sampled=False)
    identity, predictor = make_vacuum_ar_i_predictor(src, acq)
    params = (
        ParameterSpec(
            name="neutral_argon_density_m3", unit="m^-3", role="free",
            value=1.0e20, lower=1.0e18, upper=1.0e22, transform="log", scale=0.5,
        ),
        ParameterSpec(
            name="line_of_sight_m", unit="m", role="free",
            value=0.05, lower=1.0e-3, upper=1.0, transform="log", scale=0.5,
        ),
        ParameterSpec(name="excitation_temperature_eV", unit="eV", role="fixed", value=0.85),
        ParameterSpec(name="intrinsic_gaussian_sigma_pm", unit="pm", role="fixed", value=20.0),
    )
    prob = InferenceProblem(
        problem_id="v06-ident-degen",
        forward_model=identity,
        parameters=params,
        likelihood="gaussian_wls",
        optimizer="trf_wls_multistart",
    )
    bound = BoundInferenceProblem(prob, obs, predictor)
    report = analyze_local_identifiability(bound)

    assert report.effective_rank == 1
    assert report.is_locally_full_rank is False
    assert math.isinf(report.condition_number)
    assert report.local_std_physical_delta is None
    assert report.locality_caveat == LOCALITY_CAVEAT
    # Weakest right singular vector in log(n_Ar), log(L) must satisfy v_n + v_L == 0!
    v_n = report.weakest_direction["neutral_argon_density_m3"]
    v_l = report.weakest_direction["line_of_sight_m"]
    assert abs(v_n + v_l) < 1e-4
    assert abs(abs(v_n) - math.sqrt(0.5)) < 1e-3

    # Rank-deficient model must be rejected by linear propagation and marked unknown in budget.
    with pytest.raises(ValueError, match="full-rank"):
        linear_error_propagation(report, np.diag(obs.variance[obs.valid_mask]))  # type: ignore[index]
    budget = build_uncertainty_budget(bound, identifiability=report)
    assert budget.sources["observation_statistical_noise"].status == "unknown"
    assert budget.sources["observation_statistical_noise"].parameter_std_physical is None


def test_resolution_and_band_comparison_on_local_identifiability() -> None:
    """Compare fine vs coarse ILSF resolution and wide (3-line) vs narrow (1-line) bands."""
    src = _ar_i_source(texc=0.85, upper_col=5.0e12, sigma_pm=25.0)
    params = (
        ParameterSpec(
            name="excitation_temperature_eV", unit="eV", role="free",
            value=0.85, lower=0.25, upper=3.0, transform="log", scale=0.3,
        ),
        ParameterSpec(
            name="total_upper_column_density_m2", unit="m^-2", role="free",
            value=5.0e12, lower=1.0e10, upper=1.0e15, transform="log", scale=0.5,
        ),
        ParameterSpec(
            name="intrinsic_gaussian_sigma_pm", unit="pm", role="free",
            value=25.0, lower=5.0, upper=80.0, transform="log", scale=0.3,
        ),
    )

    def _run_ident(acq: ArraySceneAcquisition, label: str):
        obs = generate_synthetic_observation(src, acq, observation_id=label, use_sampled=False)
        identity, predictor = make_vacuum_ar_i_predictor(src, acq)
        prob = InferenceProblem(
            problem_id=label,
            forward_model=identity,
            parameters=params,
            likelihood="gaussian_wls",
            optimizer="trf_wls_multistart",
        )
        return analyze_local_identifiability(BoundInferenceProblem(prob, obs, predictor))

    fine = _run_ident(_array_cfg(ilsf_fwhm_nm=0.05), "fine-ilsf")
    coarse = _run_ident(_array_cfg(ilsf_fwhm_nm=0.20), "coarse-ilsf")
    narrow_one_line = _run_ident(
        _array_cfg(wl_min_nm=750.0, wl_max_nm=751.2, pixels=60, ilsf_fwhm_nm=0.05),
        "narrow-one-line",
    )

    assert fine.is_locally_full_rank and coarse.is_locally_full_rank
    assert fine.local_std_physical_delta is not None
    assert coarse.local_std_physical_delta is not None
    # Finer ILSF gives much smaller local uncertainty on intrinsic Gaussian width!
    assert (
        fine.local_std_physical_delta["intrinsic_gaussian_sigma_pm"]
        < coarse.local_std_physical_delta["intrinsic_gaussian_sigma_pm"]
    )
    # Single-line narrow band loses T_exc sensitivity (rank drops or condition number explodes)!
    assert (
        not narrow_one_line.is_locally_full_rank
        or narrow_one_line.condition_number > 10.0 * fine.condition_number
    )


def test_uncertainty_budget_linear_propagation_and_monte_carlo_crosscheck() -> None:
    src = _ar_i_source(texc=0.85, upper_col=5.0e12, sigma_pm=25.0)
    acq = _array_cfg(ilsf_fwhm_nm=0.05)
    obs = generate_synthetic_observation(src, acq, observation_id="v06-uq-array", use_sampled=False)
    identity, predictor = make_vacuum_ar_i_predictor(src, acq)
    params = (
        ParameterSpec(
            name="excitation_temperature_eV", unit="eV", role="free",
            value=0.85, lower=0.25, upper=3.0, transform="log", scale=0.3,
        ),
        ParameterSpec(
            name="total_upper_column_density_m2", unit="m^-2", role="free",
            value=5.0e12, lower=1.0e10, upper=1.0e15, transform="log", scale=0.5,
        ),
        ParameterSpec(name="intrinsic_gaussian_sigma_pm", unit="pm", role="fixed", value=25.0),
    )
    prob = InferenceProblem(
        problem_id="v06-uq-2param",
        forward_model=identity,
        parameters=params,
        likelihood="gaussian_wls",
        optimizer="trf_wls_multistart",
    )
    bound = BoundInferenceProblem(prob, obs, predictor)
    ident = analyze_local_identifiability(bound)
    assert ident.is_locally_full_rank and ident.local_std_physical_delta is not None

    # 1. Six-category separable budget marks unmodeled sources 'unknown' (no fabricated numbers).
    budget = build_uncertainty_budget(bound, identifiability=ident)
    assert set(budget.sources.keys()) == set(ALL_UNCERTAINTY_CATEGORIES)
    assert budget.complete_scientific_uncertainty_quantified is False
    assert budget.sources["observation_statistical_noise"].status == "quantified"
    assert budget.sources["parameter_correlation"].status == "quantified"
    for unknown_cat in (
        "instrument_calibration_error",
        "atomic_data_uncertainty",
        "numerical_discretization_error",
        "model_approximation_error",
    ):
        assert budget.sources[unknown_cat].status == "unknown"  # type: ignore[index]
        assert budget.sources[unknown_cat].parameter_std_physical is None  # type: ignore[index]

    # Reject fabricated numbers on status='unknown'.
    with pytest.raises(ValueError, match="must not carry fabricated"):
        UncertaintySourceRecord(
            category="atomic_data_uncertainty",
            status="unknown",
            parameter_std_physical={"excitation_temperature_eV": 0.05},
            summary_note="invalid fabricated percentage",
        )

    # 2. Linear error propagation matches local Fisher covariance for Sigma_y = diag(var).
    assert obs.variance is not None
    diag_cov = np.diag(obs.variance[obs.valid_mask])
    lin = linear_error_propagation(ident, diag_cov)
    for name in ident.parameter_names:
        assert lin.std_physical_delta[name] == pytest.approx(
            ident.local_std_physical_delta[name], rel=1e-10
        )

    # Adding correlated calibration error (2% global gain variance) increases N_upper std.
    mu_valid = obs.values[obs.valid_mask]
    gain_cov = (0.02**2) * np.outer(mu_valid, mu_valid)
    lin_cal = linear_error_propagation(ident, diag_cov + gain_cov)
    assert (
        lin_cal.std_physical_delta["total_upper_column_density_m2"]
        > lin.std_physical_delta["total_upper_column_density_m2"]
    )

    # 3. Seeded Monte Carlo cross-check agrees in scale with local Fisher stds!
    mc = monte_carlo_uncertainty_propagation(
        bound,
        nominal_physical={
            "excitation_temperature_eV": 0.85,
            "total_upper_column_density_m2": 5.0e12,
        },
        n_draws=12,
        random_seed=20261213,
        noise_model="gaussian_variance",
    )
    assert mc.converged_draws == 12
    for name in ident.parameter_names:
        fisher_std = ident.local_std_physical_delta[name]
        # With 12 draws, empirical std lies comfortably within [0.3x, 3.0x] of local Fisher std.
        assert 0.3 * fisher_std < mc.std_physical[name] < 3.0 * fisher_std

    # 4. Reject mismatched category override in build_uncertainty_budget.
    bad_rec = UncertaintySourceRecord(
        category="model_approximation_error",
        status="unknown",
        summary_note="wrong category",
    )
    with pytest.raises(ValueError, match="category"):
        build_uncertainty_budget(bound, identifiability=ident, calibration_record=bad_rec)


def test_correlated_covariance_linear_propagation_and_map_data_rank_and_bounds() -> None:
    """Regression for C1 (correlated GLS propagation & PSD), C3 (MAP data rank), and R6 (bounds)."""
    x = np.linspace(0.0, 2.0, 12)

    def lin_pred(phys: dict[str, float]) -> np.ndarray:
        return phys["a"] * np.exp(-0.5 * x) + phys["b"] * np.exp(-1.5 * x)

    y_clean = lin_pred({"a": 20.0, "b": 10.0})
    # Correlated SPD covariance matrix (tridiagonal with off-diagonal 0.4).
    cov = np.diag(np.full(x.size, 2.0)) + 0.4 * (
        np.diag(np.ones(x.size - 1), k=1) + np.diag(np.ones(x.size - 1), k=-1)
    )
    from arspectwin.infer.unified_problem import DiagnosticObservation, ForwardModelIdentity

    edges = np.linspace(750e-9, 752e-9, x.size + 1)
    centers = 0.5 * (edges[:-1] + edges[1:])
    obs_corr = DiagnosticObservation(
        observation_id="obs-corr-c1",
        observation_kind="array_pixels",
        wavelength_medium=WavelengthMedium.VACUUM,
        coordinate_m=centers,
        coordinate_edges_m=edges,
        values=y_clean,
        raw_counts=y_clean,
        valid_mask=np.ones(x.size, dtype=np.bool_),
        covariance=cov,
        data_semantics="raw_counts",
        data_origin="synthetic_simulation",
        evidence_level="E3",
        instrument_config_sha256="sha256:" + "1" * 64,
        source_provenance={"test": "sha256:" + "2" * 64},
    )
    fid = ForwardModelIdentity(
        model_id="corr-test",
        model_family="custom",
        population_model="linear_test",
        transfer_mode="optically_thin",
        source_hashes={"test": "sha256:" + "2" * 64},
    )
    params = (
        ParameterSpec(name="a", unit="1", role="free", value=20.0, lower=20.0, upper=40.0),
        ParameterSpec(name="b", unit="1", role="free", value=10.0, lower=1.0, upper=10.0),
    )
    prob = InferenceProblem(
        problem_id="corr-c1-r6",
        forward_model=fid,
        parameters=params,
        likelihood="gaussian_wls",
        optimizer="trf_wls_multistart",
    )
    bound = BoundInferenceProblem(prob, obs_corr, lin_pred)
    # Evaluation right at lower (a=20) and upper (b=10) bounds must succeed (R6)!
    ident = analyze_local_identifiability(bound)
    assert ident.is_data_locally_full_rank and ident.fisher.covariance is not None
    # Exact GLS propagation of cov MUST recover Fisher covariance identically (C1)!
    lin_exact = linear_error_propagation(ident, cov)
    np.testing.assert_allclose(
        lin_exact.covariance_transformed, ident.fisher.covariance, rtol=1e-10
    )
    # Non-PSD symmetric matrix must be rejected!
    indef = cov.copy()
    indef[0, 0] = -10.0
    with pytest.raises(ValueError, match="positive semidefinite"):
        linear_error_propagation(ident, indef)

    # C3: MAP on rank-deficient (c + d) must keep is_data_locally_full_rank=False!
    def degen_pred(phys: dict[str, float]) -> np.ndarray:
        return np.full(x.size, phys["c"] + phys["d"])

    obs_d = DiagnosticObservation(
        observation_id="obs-map-c3",
        observation_kind="array_pixels",
        wavelength_medium=WavelengthMedium.VACUUM,
        coordinate_m=centers,
        coordinate_edges_m=edges,
        values=np.full(x.size, 30.0),
        raw_counts=np.full(x.size, 30.0),
        valid_mask=np.ones(x.size, dtype=np.bool_),
        variance=np.ones(x.size),
        data_semantics="raw_counts",
        data_origin="synthetic_simulation",
        evidence_level="E3",
        instrument_config_sha256="sha256:" + "1" * 64,
        source_provenance={"test": "sha256:" + "2" * 64},
    )
    map_params = (
        ParameterSpec(
            name="c", unit="1", role="free", value=15.0, lower=0.0, upper=50.0,
            prior_mean_transformed=15.0, prior_std_transformed=5.0,
        ),
        ParameterSpec(
            name="d", unit="1", role="free", value=15.0, lower=0.0, upper=50.0,
            prior_mean_transformed=15.0, prior_std_transformed=5.0,
        ),
    )
    prob_map = InferenceProblem(
        problem_id="map-degen-c3",
        forward_model=fid,
        parameters=map_params,
        likelihood="gaussian_map",
        optimizer="trf_map_multistart",
    )
    bound_map = BoundInferenceProblem(prob_map, obs_d, degen_pred)
    ident_map = analyze_local_identifiability(bound_map)
    assert ident_map.includes_prior is True
    assert ident_map.is_locally_full_rank is True
    assert ident_map.is_data_locally_full_rank is False
    assert ident_map.data_effective_rank == 1
    budget_map = build_uncertainty_budget(bound_map, identifiability=ident_map)
    assert budget_map.sources["observation_statistical_noise"].status == "unknown"
    assert budget_map.sources["observation_statistical_noise"].parameter_std_physical is None

    # R6: Underdetermined system (1 valid channel, 2 free parameters) has inf condition number.
    mask_one = np.zeros(x.size, dtype=np.bool_)
    mask_one[0] = True
    obs_one = DiagnosticObservation(
        observation_id="obs-underdet",
        observation_kind="array_pixels",
        wavelength_medium=WavelengthMedium.VACUUM,
        coordinate_m=centers,
        coordinate_edges_m=edges,
        values=y_clean,
        raw_counts=y_clean,
        valid_mask=mask_one,
        variance=np.ones(x.size),
        data_semantics="raw_counts",
        data_origin="synthetic_simulation",
        evidence_level="E3",
        instrument_config_sha256="sha256:" + "1" * 64,
        source_provenance={"test": "sha256:" + "2" * 64},
    )
    ident_under = analyze_local_identifiability(BoundInferenceProblem(prob, obs_one, lin_pred))
    assert ident_under.is_locally_full_rank is False
    assert math.isinf(ident_under.condition_number)
    # Weakest vector must lie in null space of the 1x2 Jacobian: J @ v == 0.
    v_null = np.array([ident_under.weakest_direction["a"], ident_under.weakest_direction["b"]])
    assert float(np.linalg.norm(ident_under.weighted_jacobian @ v_null)) < 1e-10

