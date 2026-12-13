"""V07-D07 tests: 8-axis model mismatch robustness, coverage failure, and rejection."""

from __future__ import annotations

import math
from datetime import date
from pathlib import Path

import numpy as np

from arspectwin.identifiability.scene_identifiability import analyze_local_identifiability
from arspectwin.infer.mismatch_diagnostics import assess_diagnostic_reliability
from arspectwin.infer.unified_problem import (
    BoundInferenceProblem,
    DiagnosticObservation,
    ForwardModelIdentity,
    InferenceProblem,
    ParameterSpec,
    solve_inference_problem,
)
from arspectwin.kinetics.transient_cr import (
    TransientPlasmaDrive,
    build_maxwellian_transient_provider,
    solve_transient_cr,
)
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.simulate.m2_forward import M2SourceInput, calculate_m2_source
from arspectwin.spectra.lines import voigt_profile
from arspectwin.spectra.molecular_n2_reference import synthesize_n2_sps_triplet_reference
from arspectwin.spectra.molecular_n2_sps import load_n2_sps_catalog, synthesize_n2_sps_spectrum
from tests.test_v06_m2_eedf_scenes import _synthetic_15_state_inputs

_CATALOG_PATH = Path("configs/models/n2_sps_v0_minimal_v0.1.0.yaml")


def _three_line_ar_snapshot(a_scale_line2: float = 1.0) -> AtomicSnapshot:
    """Three optically thin Ar I lines spanning 1.2 eV in upper energy (Boltzmann thermometer)."""
    return AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id=f"v07d-mismatch-3line-a{a_scale_line2:.2f}",
        sources=(
            SourceRecord(
                source_id="src-3line",
                source_version="1.0",
                access_date=date(2026, 12, 13),
                source_hash="sha256:" + "1" * 64,
                license_status=LicenseStatus.REVIEWED,
            ),
        ),
        levels=(
            AtomicLevel(
                level_id="g0", species="Ar I", display_name="g0",
                energy_eV=0.0, degeneracy=1, source_id="src-3line",
            ),
            AtomicLevel(
                level_id="u1", species="Ar I", display_name="u1",
                energy_eV=13.0, degeneracy=5, source_id="src-3line",
            ),
            AtomicLevel(
                level_id="u2", species="Ar I", display_name="u2",
                energy_eV=13.6, degeneracy=3, source_id="src-3line",
            ),
            AtomicLevel(
                level_id="u3", species="Ar I", display_name="u3",
                energy_eV=14.3, degeneracy=5, source_id="src-3line",
            ),
        ),
        transitions=(
            Transition(
                transition_id="line-1", upper_level_id="u1", lower_level_id="g0",
                wavelength_nm=750.4, wavelength_medium=WavelengthMedium.AIR,
                einstein_a_s=4.0e7, source_id="src-3line",
            ),
            Transition(
                transition_id="line-2", upper_level_id="u2", lower_level_id="g0",
                wavelength_nm=752.0, wavelength_medium=WavelengthMedium.AIR,
                einstein_a_s=3.0e7 * a_scale_line2, source_id="src-3line",
            ),
            Transition(
                transition_id="line-3", upper_level_id="u3", lower_level_id="g0",
                wavelength_nm=753.6, wavelength_medium=WavelengthMedium.AIR,
                einstein_a_s=5.0e7, source_id="src-3line",
            ),
        ),
    )


def _boltzmann_spectrum(
    snap: AtomicSnapshot,
    wl_nm: np.ndarray,
    *,
    t_exc_eV: float,
    scale: float,
    gaussian_sigma_nm: float,
    lorentz_hwhm_nm: float = 0.0,
    wavelength_shift_nm: float = 0.0,
    response_slope_per_nm: float = 0.0,
    unknown_blend_amp: float = 0.0,
) -> np.ndarray:
    levels = {lvl.level_id: lvl for lvl in snap.levels}
    out = np.zeros_like(wl_nm, dtype=np.float64)
    wl_m = wl_nm * 1e-9
    for tr in snap.transitions:
        up = levels[tr.upper_level_id]
        amp = scale * up.degeneracy * tr.einstein_a_s * math.exp(-(up.energy_eV - 13.0) / t_exc_eV)
        prof = voigt_profile(
            wl_m,
            (tr.wavelength_nm + wavelength_shift_nm) * 1e-9,
            gaussian_sigma_nm * 1e-9,
            lorentz_hwhm_nm * 1e-9,
        )
        out += amp * prof * 1e-9  # per nm scaling
    if unknown_blend_amp > 0.0:
        out += unknown_blend_amp * voigt_profile(
            wl_m, 752.12e-9, gaussian_sigma_nm * 1e-9, 0.0
        ) * 1e-9
    if response_slope_per_nm != 0.0:
        tilt = 1.0 + response_slope_per_nm * (wl_nm - 752.0)
        out = out * tilt
    return out + 20.0  # fixed known dark baseline


def _invert_3line(
    wl_nm: np.ndarray,
    y_obs: np.ndarray,
    sigma: np.ndarray,
    snap_model: AtomicSnapshot,
    *,
    model_sigma_nm: float = 0.08,
    problem_id: str,
):
    wl_m = wl_nm * 1e-9
    step_m = float(wl_m[1] - wl_m[0])
    edges_m = np.concatenate([wl_m - 0.5 * step_m, [wl_m[-1] + 0.5 * step_m]])
    obs = DiagnosticObservation(
        observation_id=f"obs-{problem_id}",
        observation_kind="array_pixels",
        wavelength_medium=WavelengthMedium.AIR,
        coordinate_m=wl_m,
        coordinate_edges_m=edges_m,
        values=y_obs,
        valid_mask=np.ones(wl_m.size, dtype=np.bool_),
        variance=sigma**2,
        data_semantics="calibrated_radiance",
        data_origin="synthetic_simulation",
        evidence_level="E3",
        instrument_config_sha256="sha256:" + "a" * 64,
        source_provenance={"model": "sha256:" + "b" * 64},
    )
    prob = InferenceProblem(
        problem_id=problem_id,
        forward_model=ForwardModelIdentity(
            model_id="ar-3line-gaussian",
            model_family="custom",
            population_model="boltzmann_3line",
            transfer_mode="optically_thin",
            source_hashes={"model": "sha256:" + "b" * 64},
        ),
        parameters=(
            ParameterSpec(
                name="t_exc_eV", unit="eV", role="free",
                value=1.0, lower=0.3, upper=5.0, scale=0.3,
            ),
            ParameterSpec(
                name="scale", unit="counts", role="free",
                value=1.0e-5, lower=1.0e-8, upper=1.0e-2, transform="log10", scale=0.5,
            ),
        ),
        likelihood="gaussian_wls",
        optimizer="trf_wls_multistart",
    )
    bound = BoundInferenceProblem(
        prob,
        obs,
        lambda p: _boltzmann_spectrum(
            snap_model,
            wl_nm,
            t_exc_eV=p["t_exc_eV"],
            scale=p["scale"],
            gaussian_sigma_nm=model_sigma_nm,
        ),
    )
    res = solve_inference_problem(bound)
    ident = analyze_local_identifiability(bound, evaluation_physical=res.estimated_physical)
    assess = assess_diagnostic_reliability(
        res, is_locally_full_rank=ident.is_data_locally_full_rank
    )
    return res, ident, assess


def test_six_spectral_mismatch_axes_detect_unreliable_diagnostics_vs_clean_control() -> None:
    snap_true = _three_line_ar_snapshot(a_scale_line2=1.0)
    wl_nm = np.linspace(749.5, 754.5, 161)
    true_te = 1.4
    true_scale = 2.0e-5
    rng = np.random.default_rng(20261213)

    # 0. Matched clean control with realistic shot/Gaussian noise -> reliable!
    y_clean = _boltzmann_spectrum(
        snap_true, wl_nm, t_exc_eV=true_te, scale=true_scale, gaussian_sigma_nm=0.08
    )
    sigma = np.sqrt(np.maximum(y_clean, 20.0))
    y_noisy = y_clean + rng.normal(0.0, sigma)
    res_ok, ident_ok, assess_ok = _invert_3line(
        wl_nm, y_noisy, sigma, snap_true, problem_id="matched-control"
    )
    assert res_ok.estimated_physical is not None
    assert assess_ok.verdict == "reliable_under_model_assumptions"
    assert abs(res_ok.estimated_physical["t_exc_eV"] - true_te) / true_te < 0.03

    # 1. Different grid (4x oversampled pixel-averaged truth vs point-evaluated coarse grid):
    #    Numerical discretization error stays small relative to noise when pixel < FWHM / 2.
    fine_offsets = np.linspace(-0.5, 0.5, 9) * (wl_nm[1] - wl_nm[0])
    y_grid_avg = np.mean(
        [
            _boltzmann_spectrum(
                snap_true, wl_nm + off, t_exc_eV=true_te, scale=true_scale, gaussian_sigma_nm=0.08
            )
            for off in fine_offsets
        ],
        axis=0,
    )
    res_grid, _, assess_grid = _invert_3line(
        wl_nm, y_grid_avg + rng.normal(0.0, sigma), sigma, snap_true, problem_id="grid-mismatch"
    )
    assert res_grid.estimated_physical is not None
    assert abs(res_grid.estimated_physical["t_exc_eV"] - true_te) / true_te < 0.05
    assert assess_grid.reduced_statistic is not None and assess_grid.reduced_statistic < 2.0

    # 2. Different line shape (Voigt truth with Lorentz wings vs pure Gaussian) -> REJECTED!
    y_voigt = _boltzmann_spectrum(
        snap_true, wl_nm, t_exc_eV=true_te, scale=true_scale,
        gaussian_sigma_nm=0.06, lorentz_hwhm_nm=0.04,
    )
    _, _, assess_voigt = _invert_3line(
        wl_nm, y_voigt, sigma, snap_true, problem_id="lineshape-voigt-vs-gauss"
    )
    assert assess_voigt.verdict == "rejected_unreliable_diagnostic"
    assert "chi2_model_mismatch_exceeds_noise" in assess_voigt.rejection_reasons

    # 3. Unmodeled wavelength shift (+0.035 nm) -> REJECTED with coherent derivative residuals!
    y_shift = _boltzmann_spectrum(
        snap_true, wl_nm, t_exc_eV=true_te, scale=true_scale,
        gaussian_sigma_nm=0.08, wavelength_shift_nm=0.035,
    )
    _, _, assess_shift = _invert_3line(
        wl_nm, y_shift, sigma, snap_true, problem_id="wavelength-shift"
    )
    assert assess_shift.verdict == "rejected_unreliable_diagnostic"
    assert "coherent_residual_structure_mismatch" in assess_shift.rejection_reasons

    # 4. Unmodeled spectral response tilt (+12%/nm) -> biases T_exc AND breaks nominal coverage!
    y_tilt = _boltzmann_spectrum(
        snap_true, wl_nm, t_exc_eV=true_te, scale=true_scale,
        gaussian_sigma_nm=0.08, response_slope_per_nm=0.12,
    )
    res_tilt, ident_tilt, assess_tilt = _invert_3line(
        wl_nm, y_tilt, sigma, snap_true, problem_id="response-tilt"
    )
    assert res_tilt.estimated_physical is not None
    assert ident_tilt.local_std_physical_delta is not None
    t_bias_tilt = abs(res_tilt.estimated_physical["t_exc_eV"] - true_te)
    t_std_local = ident_tilt.local_std_physical_delta["t_exc_eV"]
    assert t_bias_tilt > 3.0 * t_std_local  # Nominal 3-sigma Fisher interval FAILS to cover truth!
    # Because E_u scales almost linearly with lambda here, response tilt is partially absorbed into
    # T_exc (stealth/collinear bias), triggering at least caution even when global chi2 is modest!
    assert assess_tilt.verdict in ("caution_elevated_residuals", "rejected_unreliable_diagnostic")

    # 5. Unknown blended contaminant line near 752.12 nm -> REJECTED with localized outlier code!
    y_blend = _boltzmann_spectrum(
        snap_true, wl_nm, t_exc_eV=true_te, scale=true_scale,
        gaussian_sigma_nm=0.08, unknown_blend_amp=1.2e3,
    )
    _, _, assess_blend = _invert_3line(
        wl_nm, y_blend, sigma, snap_true, problem_id="unknown-blend"
    )
    assert assess_blend.verdict == "rejected_unreliable_diagnostic"
    assert "localized_outlier_or_unknown_blend" in assess_blend.rejection_reasons

    # 6. Atomic data Einstein-A perturbation (+25% on line 2) -> rejected by 3-line inconsistency!
    snap_perturbed = _three_line_ar_snapshot(a_scale_line2=1.25)
    y_atom = _boltzmann_spectrum(
        snap_perturbed, wl_nm, t_exc_eV=true_te, scale=true_scale, gaussian_sigma_nm=0.08
    )
    res_atom, _, assess_atom = _invert_3line(
        wl_nm, y_atom, sigma, snap_true, problem_id="atomic-a-perturbed"
    )
    assert res_atom.estimated_physical is not None
    assert assess_atom.verdict == "rejected_unreliable_diagnostic"
    assert "chi2_model_mismatch_exceeds_noise" in assess_atom.rejection_reasons


def test_n2_triplet_mismatch_and_transient_misfit_by_steady_state_are_rejected() -> None:
    # Axis 7: N2 exact triplet 3Pi truth at 0.04 nm FWHM inverted with Hund case (b) -> REJECTED!
    cat, cat_sha = load_n2_sps_catalog(_CATALOG_PATH)
    wl_m = np.linspace(333.8e-9, 338.0e-9, 421)
    sig_fine = 0.04e-9 / (2.0 * math.sqrt(2.0 * math.log(2.0)))
    y_trip = synthesize_n2_sps_triplet_reference(
        cat,
        rotational_temperature_K=650.0,
        upper_v0_column_density_m2=2.0e14,
        wavelength_m=wl_m,
        wavelength_medium=WavelengthMedium.AIR,
        gaussian_sigma_m=sig_fine,
        band_ids=("n2-sps-0-0",),
        max_j_upper=55,
    ).spectrum_v2.spectral_density
    s_n2 = np.maximum(0.01 * float(np.max(y_trip)), 0.01 * y_trip)
    step = float(wl_m[1] - wl_m[0])
    edges = np.concatenate([wl_m - 0.5 * step, [wl_m[-1] + 0.5 * step]])
    obs_n2 = DiagnosticObservation(
        observation_id="n2-triplet-fine",
        observation_kind="array_pixels",
        wavelength_medium=WavelengthMedium.AIR,
        coordinate_m=wl_m,
        coordinate_edges_m=edges,
        values=y_trip,
        valid_mask=np.ones(wl_m.size, dtype=np.bool_),
        variance=s_n2**2,
        data_semantics="calibrated_radiance",
        data_origin="synthetic_simulation",
        evidence_level="E3",
        instrument_config_sha256="sha256:" + "a" * 64,
        source_provenance={"n2": cat_sha},
    )
    prob_n2 = InferenceProblem(
        problem_id="n2-fine-mismatch",
        forward_model=ForwardModelIdentity(
            model_id="n2-case-b",
            model_family="custom",
            population_model="rot_boltzmann",
            transfer_mode="optically_thin",
            source_hashes={"n2": cat_sha},
        ),
        parameters=(
            ParameterSpec(name="t", unit="K", role="free", value=500.0, lower=200.0, upper=2500.0),
            ParameterSpec(
                name="c", unit="m^-2", role="free", value=1e14,
                lower=1e12, upper=1e17, transform="log10",
            ),
        ),
        likelihood="gaussian_wls",
        optimizer="trf_wls_multistart",
    )
    res_n2 = solve_inference_problem(
        BoundInferenceProblem(
            prob_n2,
            obs_n2,
            lambda p: synthesize_n2_sps_spectrum(
                cat,
                rotational_temperature_K=p["t"],
                upper_v0_column_density_m2=p["c"],
                wavelength_m=wl_m,
                wavelength_medium=WavelengthMedium.AIR,
                gaussian_sigma_m=sig_fine,
                band_ids=("n2-sps-0-0",),
                max_n_upper=55,
                catalog_sha256=cat_sha,
            ).spectrum_v2.spectral_density,
        )
    )
    assess_n2 = assess_diagnostic_reliability(res_n2)
    assert assess_n2.verdict == "rejected_unreliable_diagnostic"
    assert "chi2_model_mismatch_exceeds_noise" in assess_n2.rejection_reasons

    # Axis 8: HiPIMS transient source (afterglow with lingering 4s metastables & lagged 4p)
    #         misanalyzed with steady-state Maxwellian M2 CR -> severe T_e bias & REJECTED!
    atomic, resonance, ground, stepwise, mixing = _synthetic_15_state_inputs()
    provider = build_maxwellian_transient_provider(
        atomic=atomic,
        resonance=resonance,
        resonance_1s4_id="ar-i-1s4",
        resonance_1s2_id="ar-i-1s2",
        ground_mapped=ground,
        stepwise_mapped=stepwise,
        mixing_mapped=mixing,
        temperature_grid_eV=(1.0, 2.0, 3.0, 4.0, 5.0),
        beta_1s4=0.01,
        beta_1s2=0.1,
    )
    n_tot = 1.0e21
    y0 = np.zeros(len(provider.state_ids), dtype=np.float64)
    y0[0] = n_tot
    drive = TransientPlasmaDrive(
        time_s=(0.0, 2.0e-6, 4.0e-6, 6.0e-6, 20.0e-6),
        electron_temperature_eV=(1.0, 1.0, 4.5, 1.2, 1.0),
        electron_density_m3=(1.0e14, 1.0e14, 1.0e18, 2.0e16, 1.0e16),
        neutral_argon_density_m3=n_tot,
        line_of_sight_m=0.05,
    )
    sol = solve_transient_cr(
        provider, drive, initial_populations_m3=y0,
        eval_times_s=np.linspace(0.0, 20.0e-6, 101), rtol=1e-8, atol_rel=1e-16,
    )
    # Sample early afterglow at t = 6.2 us (instantaneous T_e ~ 1.19 eV, but high residual 4s!).
    t_probe = 6.2e-6
    te_inst, ne_inst = drive.evaluate(t_probe)
    pop_transient = sol.evaluate_at(t_probe)
    # Compare observable 4p line intensities (normalized) against steady-state CR at true (Te, ne).
    idx_4p = [i for i, sid in enumerate(sol.state_ids) if "2p" in sid or "4p" in sid]
    y_4p_trans = pop_transient[idx_4p]
    ss_at_true = calculate_m2_source(
        M2SourceInput(
            atomic=atomic, resonance=resonance,
            resonance_1s4_id="ar-i-1s4", resonance_1s2_id="ar-i-1s2",
            ground_mapped=ground, stepwise_mapped=stepwise, mixing_mapped=mixing,
            electron_temperature_eV=te_inst, electron_density_m3=ne_inst,
            neutral_argon_density_m3=n_tot, line_of_sight_m=0.05,
            beta_1s4=0.01, beta_1s2=0.1, onset_policy="zero_onset",
            wavelength_medium=WavelengthMedium.AIR,
            source_bounds_m=(748.0e-9, 800.0e-9), sampling_fwhm_m=0.15e-9,
            intrinsic_gaussian_sigma_pm=20.0, source_grid_points=201,
        )
    )
    y_4p_ss_true = np.asarray(
        [ss_at_true.solution.population_m3[i] for i in idx_4p], dtype=np.float64
    )
    # Transient 4p population in early afterglow exceeds steady-state QSS by > 5x due to 4s lag!
    assert float(np.sum(y_4p_trans)) > 5.0 * float(np.sum(y_4p_ss_true))

    # Fit transient 4p vector using steady-state M2 CR (free T_e, fixed n_e=ne_inst):
    n_4p = len(idx_4p)
    wl_dummy = np.linspace(750.0e-9, 760.0e-9, n_4p)
    step_d = float(wl_dummy[1] - wl_dummy[0])
    edges_d = np.concatenate([wl_dummy - 0.5 * step_d, [wl_dummy[-1] + 0.5 * step_d]])
    sig_4p = np.maximum(0.02 * y_4p_trans, 1e-6 * float(np.max(y_4p_trans)))
    obs_tr = DiagnosticObservation(
        observation_id="transient-afterglow-4p",
        observation_kind="array_pixels",
        wavelength_medium=WavelengthMedium.AIR,
        coordinate_m=wl_dummy,
        coordinate_edges_m=edges_d,
        values=y_4p_trans,
        valid_mask=np.ones(n_4p, dtype=np.bool_),
        variance=sig_4p**2,
        data_semantics="calibrated_radiance",
        data_origin="synthetic_simulation",
        evidence_level="E3",
        instrument_config_sha256="sha256:" + "a" * 64,
        source_provenance={"m2": "sha256:" + "b" * 64},
    )
    prob_tr = InferenceProblem(
        problem_id="transient-misfit-by-ss",
        forward_model=ForwardModelIdentity(
            model_id="m2-steady-state-cr",
            model_family="m2_maxwellian_cr",
            population_model="steady_state_cr",
            transfer_mode="optically_thin",
            source_hashes={"m2": "sha256:" + "b" * 64},
        ),
        parameters=(
            ParameterSpec(
                name="te_eV", unit="eV", role="free", value=1.8, lower=1.0, upper=5.0, scale=0.5
            ),
            ParameterSpec(
                name="amp", unit="1", role="free", value=1.0, lower=0.01, upper=1e4,
                transform="log10", scale=0.5,
            ),
        ),
        likelihood="gaussian_wls",
        optimizer="trf_wls_multistart",
    )

    def _ss_4p_predictor(phys: dict[str, float]) -> np.ndarray:
        mat = provider.rate_matrix_s(phys["te_eV"], ne_inst)
        # Solve stationary nullspace M * f = 0, sum(f) = n_tot.
        aug = mat.copy()
        aug[-1, :] = 1.0
        rhs = np.zeros(aug.shape[0], dtype=np.float64)
        rhs[-1] = n_tot
        pop = np.linalg.solve(aug, rhs)
        return np.asarray(phys["amp"] * pop[idx_4p], dtype=np.float64)

    res_tr = solve_inference_problem(BoundInferenceProblem(prob_tr, obs_tr, _ss_4p_predictor))
    assess_tr = assess_diagnostic_reliability(res_tr)
    assert res_tr.estimated_physical is not None
    # Steady-state model misestimates T_e or gets rejected due to non-QSS 4p relative distribution!
    te_bias = abs(res_tr.estimated_physical["te_eV"] - te_inst) / te_inst
    assert te_bias > 0.15 or assess_tr.verdict == "rejected_unreliable_diagnostic"

    # Non-finite whitened residuals and underdetermined/zero DOF must NEVER pass as reliable!
    from dataclasses import replace

    bad_nan = replace(
        res_tr,
        whitened_residuals=np.array([0.1, float("nan"), 0.2], dtype=np.float64),
    )
    a_nan = assess_diagnostic_reliability(bad_nan)
    assert a_nan.verdict == "rejected_unreliable_diagnostic"
    assert "nonfinite_or_empty_residuals_or_statistic" in a_nan.rejection_reasons

    bad_neg_dof = replace(res_tr, degrees_of_freedom=-1, reduced_statistic=None)
    a_neg = assess_diagnostic_reliability(bad_neg_dof)
    assert a_neg.verdict == "rejected_unreliable_diagnostic"
    assert "underdetermined_negative_dof" in a_neg.rejection_reasons

    zero_dof = replace(
        res_tr,
        degrees_of_freedom=0,
        reduced_statistic=None,
        whitened_residuals=np.array([0.1, -0.1], dtype=np.float64),
        best_solution_on_boundary=False,
        inconsistent_multistart=False,
    )
    a_zero = assess_diagnostic_reliability(zero_dof)
    assert a_zero.verdict == "caution_elevated_residuals"
    assert "zero_dof_gof_untestable" in a_zero.caution_reasons
