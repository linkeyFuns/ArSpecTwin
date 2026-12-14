"""V08-F Virtual instrument sensitivity analysis (6 executable Fisher/bias studies).

Quantifies how virtual instrument parameters impact plasma OES diagnostic accuracy and
local Fisher identifiability across six concrete cases:
1. Resolution (ILSF FWHM) sweep on close-line blending & Fisher condition number;
2. Uncalibrated response-curve tilt sweep on excitation temperature (T_exc) recovery bias;
3. Temporal gate-width sweep on pulsed transient peak attenuation & decay contrast loss;
4. Noise-level sweep (exposure / read noise) on Fisher CRLB precision;
5. Joint plasma + nuisance instrument parameter Fisher coupling (variance inflation factor);
6. Spectral band comparison (narrow single-line vs multi-line band) on Fisher D-optimality.

Explicit boundary: all outputs carry ``synthetic_experiment_design_only=True`` and
``real_instrument_operating_recommendation=False``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from arspectwin.instrument.virtual_twin import (
    SpectralCurveSpec,
    TrackedParameter,
    VirtualInstrumentConfig,
)
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.virtual_observation import observe_steady_spectrum_with_virtual_instrument
from arspectwin.spectra.contract_v2 import (
    SpectralGridDeclaration,
    SpectrumV2,
    spectrum_v2,
)
from arspectwin.spectra.coordinates import SpectralDensityUnit
from arspectwin.spectra.photon_energy import PhotonEnergyConvention

FloatArray = NDArray[np.float64]


@dataclass
class _SyntheticLineSpec:
    wavelength_m: FloatArray
    spectral_density_W_m2_sr_m: FloatArray
    wavelength_medium: WavelengthMedium
    photon_energy_convention: PhotonEnergyConvention


@dataclass(frozen=True)
class ResolutionBlendingPoint:
    fwhm_nm: float
    valley_to_peak_ratio: float
    lines_resolved: bool
    fisher_condition_number: float
    amplitude_ratio_rel_std: float
    synthetic_experiment_design_only: Literal[True] = True
    real_instrument_operating_recommendation: Literal[False] = False


@dataclass(frozen=True)
class ResponseTiltBiasPoint:
    true_response_end: float
    true_texc_eV: float
    estimated_texc_eV_assuming_flat: float
    relative_bias: float
    synthetic_experiment_design_only: Literal[True] = True
    real_instrument_operating_recommendation: Literal[False] = False


@dataclass(frozen=True)
class GateWidthLossPoint:
    gate_width_s: float
    peak_gate_average_fraction: float
    decay_contrast_ratio: float
    synthetic_experiment_design_only: Literal[True] = True
    real_instrument_operating_recommendation: Literal[False] = False


@dataclass(frozen=True)
class NoisePrecisionPoint:
    exposure_s: float
    read_noise_std_counts: float
    peak_snr: float
    texc_crlb_rel_std: float
    synthetic_experiment_design_only: Literal[True] = True
    real_instrument_operating_recommendation: Literal[False] = False


@dataclass(frozen=True)
class InstrumentCouplingSummary:
    fixed_instrument_texc_rel_std: float
    marginalized_nuisance_texc_rel_std: float
    variance_inflation_factor: float
    max_plasma_instrument_abs_corr: float
    synthetic_experiment_design_only: Literal[True] = True
    real_instrument_operating_recommendation: Literal[False] = False


@dataclass(frozen=True)
class BandInformationPoint:
    band_label: str
    band_min_nm: float
    band_max_nm: float
    effective_rank: int
    log_det_fisher: float
    texc_crlb_rel_std: float
    synthetic_experiment_design_only: Literal[True] = True
    real_instrument_operating_recommendation: Literal[False] = False


def _build_boltzmann_multiplet_spectrum(
    wavelength_nm: FloatArray,
    *,
    line_centers_nm: tuple[float, ...],
    upper_energies_eV: tuple[float, ...],
    gA_weights: tuple[float, ...],
    texc_eV: float,
    scale: float,
    intrinsic_sigma_nm: float = 0.008,
) -> SpectrumV2:
    wl_m = wavelength_nm * 1e-9
    rad = np.zeros_like(wl_m)
    sigma_m = intrinsic_sigma_nm * 1e-9
    norm = 1.0 / (sigma_m * math.sqrt(2.0 * math.pi))
    for lam0_nm, e_up, ga in zip(line_centers_nm, upper_energies_eV, gA_weights, strict=True):
        amp = scale * ga * math.exp(-e_up / texc_eV)
        rad += amp * norm * np.exp(-0.5 * ((wl_m - lam0_nm * 1e-9) / sigma_m) ** 2)
    return spectrum_v2(
        _SyntheticLineSpec(
            wavelength_m=wl_m,
            spectral_density_W_m2_sr_m=rad,
            wavelength_medium=WavelengthMedium.VACUUM,
            photon_energy_convention=PhotonEnergyConvention.LEVEL_ENERGY_DIFFERENCE,
        ),
        grid=SpectralGridDeclaration(
            wavelength_medium=WavelengthMedium.VACUUM,
            photon_energy_convention=PhotonEnergyConvention.LEVEL_ENERGY_DIFFERENCE,
            spectral_density_unit=SpectralDensityUnit.PER_METRE,
        ),
    )


def _array_cfg(
    *,
    config_id: str,
    band_min_nm: float,
    band_max_nm: float,
    fwhm_nm: float,
    n_channels: int = 160,
    response_end: float = 1.0,
    exposure_s: float = 0.05,
    read_noise: float = 2.0,
) -> VirtualInstrumentConfig:
    return VirtualInstrumentConfig(
        config_id=config_id,
        label=config_id,
        mode="parametric",
        kind="array_spectrometer",
        wavelength_medium=WavelengthMedium.VACUUM,
        band_min_nm=band_min_nm,
        band_max_nm=band_max_nm,
        n_channels=n_channels,
        ilsf_fwhm_nm=TrackedParameter(value=fwhm_nm, unit="nm", source="user_defined"),
        relative_response=SpectralCurveSpec(
            wavelength_nm=(min(band_min_nm - 10.0, 700.0), max(band_max_nm + 10.0, 850.0)),
            values=(1.0, response_end),
            source="user_defined",
        ),
        conversion_counts_m2_sr_per_joule=TrackedParameter(
            value=2.0e4, unit="counts m^2 sr / J", source="user_defined"
        ),
        exposure_s=TrackedParameter(value=exposure_s, unit="s", source="user_defined"),
        dark_rate_counts_s=TrackedParameter(value=5.0, unit="counts/s", source="user_defined"),
        read_noise_std_counts=TrackedParameter(
            value=read_noise, unit="counts", source="user_defined"
        ),
        full_well_counts=TrackedParameter(value=1.0e6, unit="counts", source="user_defined"),
        adc_bits=16,
    )


def analyze_resolution_blending_sensitivity(
    fwhm_values_nm: tuple[float, ...] = (0.05, 0.15, 0.35, 0.70),
    *,
    line_separation_nm: float = 0.25,
) -> tuple[ResolutionBlendingPoint, ...]:
    """Case 1: Quantify close-line blending & Fisher conditioning across ILSF FWHM."""
    lam1 = 750.39
    lam2 = lam1 + line_separation_nm
    wl_nm = np.linspace(lam1 - 4.0, lam2 + 4.0, 2401)
    # Hoist instrument-independent physical source spectra outside the FWHM loop
    s1 = _build_boltzmann_multiplet_spectrum(
        wl_nm, line_centers_nm=(lam1,), upper_energies_eV=(0.0,), gA_weights=(1.0,),
        texc_eV=1.0, scale=1.0,
    )
    s2 = _build_boltzmann_multiplet_spectrum(
        wl_nm, line_centers_nm=(lam2,), upper_energies_eV=(0.0,), gA_weights=(1.0,),
        texc_eV=1.0, scale=1.0,
    )
    s12 = _build_boltzmann_multiplet_spectrum(
        wl_nm, line_centers_nm=(lam1, lam2), upper_energies_eV=(0.0, 0.0),
        gA_weights=(1.0, 0.8), texc_eV=1.0, scale=1.0,
    )
    results: list[ResolutionBlendingPoint] = []

    for fwhm in fwhm_values_nm:
        cfg = _array_cfg(
            config_id=f"res-{fwhm:.3f}",
            band_min_nm=lam1 - 1.2,
            band_max_nm=lam2 + 1.2,
            fwhm_nm=fwhm,
            n_channels=140,
        )
        y1 = observe_steady_spectrum_with_virtual_instrument(s1, cfg).expected_observation
        y2 = observe_steady_spectrum_with_virtual_instrument(s2, cfg).expected_observation
        obs12 = observe_steady_spectrum_with_virtual_instrument(s12, cfg)
        y12 = obs12.expected_observation
        dark = float(cfg.dark_rate_counts_s.value or 0.0) * float(cfg.exposure_s.value or 0.05)
        sig1 = np.maximum(y1 - dark, 0.0)
        sig2 = np.maximum(y2 - dark, 0.0)
        sig12 = np.maximum(y12 - dark, 0.0)

        ax_nm = obs12.observation_axis_m * 1e9
        mid_mask = (ax_nm >= lam1) & (ax_nm <= lam2)
        valley = float(np.min(sig12[mid_mask])) if np.any(mid_mask) else float(np.max(sig12))
        peak = max(float(np.max(sig12)), 1e-12)
        v2p = valley / peak

        var = np.maximum(y12, 1.0) + float(cfg.read_noise_std_counts.value or 2.0) ** 2
        jac = np.column_stack([sig1, sig2])
        fim = (jac.T / var) @ jac
        svals = np.linalg.svd(fim, compute_uv=False)
        cond = float(svals[0] / max(svals[-1], 1e-30))
        cov = np.linalg.pinv(fim)
        # Delta-method relative std of ratio r = A2 / A1 at (A1=1.0, A2=0.8)
        g = np.array([-0.8, 1.0])
        rel_std = math.sqrt(max(float(g @ cov @ g), 0.0)) / 0.8

        results.append(
            ResolutionBlendingPoint(
                fwhm_nm=fwhm,
                valley_to_peak_ratio=v2p,
                lines_resolved=v2p < 0.80,
                fisher_condition_number=cond,
                amplitude_ratio_rel_std=rel_std,
            )
        )
    return tuple(results)


def analyze_response_tilt_temperature_bias(
    response_end_values: tuple[float, ...] = (1.0, 0.8, 0.6, 0.4),
    *,
    true_texc_eV: float = 1.2,
) -> tuple[ResponseTiltBiasPoint, ...]:
    """Case 2: Quantify T_exc recovery bias when uncalibrated spectral response tilt is ignored."""
    # Two well-separated Ar-like lines with Delta E_up = 1.6 eV -> strong Boltzmann lever arm
    lam_lo, lam_hi = 710.0, 840.0
    e_lo, e_hi = 13.1, 14.7
    wl_nm = np.linspace(705.0, 845.0, 3501)
    src = _build_boltzmann_multiplet_spectrum(
        wl_nm,
        line_centers_nm=(lam_lo, lam_hi),
        upper_energies_eV=(e_lo, e_hi),
        gA_weights=(1.0, 2.5),
        texc_eV=true_texc_eV,
        scale=1.0e5,
    )
    results: list[ResponseTiltBiasPoint] = []
    for resp_end in response_end_values:
        cfg = _array_cfg(
            config_id=f"tilt-{resp_end:.2f}",
            band_min_nm=707.0,
            band_max_nm=843.0,
            fwhm_nm=0.25,
            n_channels=280,
            response_end=resp_end,
        )
        obs = observe_steady_spectrum_with_virtual_instrument(src, cfg)
        ax_nm = obs.observation_axis_m * 1e9
        dark = float(cfg.dark_rate_counts_s.value or 0.0) * float(cfg.exposure_s.value or 0.05)
        net = np.maximum(obs.expected_observation - dark, 0.0)
        flux_lo = float(np.sum(net[np.abs(ax_nm - lam_lo) < 2.0]))
        flux_hi = float(np.sum(net[np.abs(ax_nm - lam_hi) < 2.0]))
        # Boltzmann two-line estimator assuming flat response (R_hi / R_lo = 1):
        # I_hi / I_lo = (gA_hi / gA_lo) * exp(-(E_hi - E_lo) / T_exc)
        ratio_obs = max(flux_hi, 1e-30) / max(flux_lo, 1e-30)
        ln_term = math.log(ratio_obs / 2.5)
        if ln_term >= -1e-9:
            raise ValueError(
                f"response_end={resp_end} inverted the two-line Boltzmann ratio "
                "(no finite positive T_exc exists under flat-response assumption)"
            )
        t_est = -(e_hi - e_lo) / ln_term
        results.append(
            ResponseTiltBiasPoint(
                true_response_end=resp_end,
                true_texc_eV=true_texc_eV,
                estimated_texc_eV_assuming_flat=t_est,
                relative_bias=(t_est - true_texc_eV) / true_texc_eV,
            )
        )
    return tuple(results)


def analyze_temporal_gate_width_information_loss(
    gate_widths_s: tuple[float, ...] = (10e-6, 50e-6, 100e-6, 300e-6),
    *,
    pulse_tau_decay_s: float = 40e-6,
) -> tuple[GateWidthLossPoint, ...]:
    """Case 3: Quantify transient peak smearing & peak-to-afterglow contrast loss vs gate width."""
    # Fast HiPIMS emission pulse on top of a slower metastable-fed afterglow tail
    t_rise = 5e-6
    t_dense = np.linspace(0.0, 800e-6, 16001)
    fast_pulse = (1.0 - np.exp(-t_dense / t_rise)) * np.exp(-t_dense / pulse_tau_decay_s)
    slow_afterglow = 0.08 * np.exp(-t_dense / 600e-6)
    pulse = fast_pulse + slow_afterglow
    true_peak = float(np.max(pulse))
    t_peak = float(t_dense[int(np.argmax(pulse))])

    out: list[GateWidthLossPoint] = []
    for dt in gate_widths_s:
        if not math.isfinite(dt) or not (0.0 < dt <= 550e-6):
            raise ValueError(f"gate_width_s={dt} must lie in (0, 550e-6] s")
        # Gate 0 centered near peak [max(0, t_peak - dt/2), max(0, t_peak - dt/2) + dt]
        g0_lo = max(0.0, t_peak - 0.5 * dt)
        g0_hi = g0_lo + dt
        m0 = (t_dense >= g0_lo) & (t_dense <= g0_hi)
        g0_mean = float(np.mean(pulse[m0]))
        # Gate 1 in the late afterglow [250 us, 250 us + dt]
        g1_lo = 250e-6
        g1_hi = g1_lo + dt
        m1 = (t_dense >= g1_lo) & (t_dense <= g1_hi)
        g1_mean = float(np.mean(pulse[m1])) if np.any(m1) else 0.0
        out.append(
            GateWidthLossPoint(
                gate_width_s=dt,
                peak_gate_average_fraction=g0_mean / max(true_peak, 1e-30),
                decay_contrast_ratio=g0_mean / max(g1_mean, 1e-30),
            )
        )
    return tuple(out)


def analyze_noise_level_precision_sensitivity(
    exposure_values_s: tuple[float, ...] = (0.005, 0.02, 0.10),
    read_noise_values: tuple[float, ...] = (2.0, 15.0),
) -> tuple[NoisePrecisionPoint, ...]:
    """Case 4: Quantify Fisher CRLB T_exc precision vs exposure and read noise."""
    wl_nm = np.linspace(705.0, 845.0, 2801)
    t0 = 1.2
    eps = 1e-3
    s0 = _build_boltzmann_multiplet_spectrum(
        wl_nm, line_centers_nm=(710.0, 770.0, 840.0),
        upper_energies_eV=(13.1, 13.8, 14.7), gA_weights=(1.0, 1.5, 2.5),
        texc_eV=t0, scale=1.0e5,
    )
    sp = _build_boltzmann_multiplet_spectrum(
        wl_nm, line_centers_nm=(710.0, 770.0, 840.0),
        upper_energies_eV=(13.1, 13.8, 14.7), gA_weights=(1.0, 1.5, 2.5),
        texc_eV=t0 * (1.0 + eps), scale=1.0e5,
    )
    sm = _build_boltzmann_multiplet_spectrum(
        wl_nm, line_centers_nm=(710.0, 770.0, 840.0),
        upper_energies_eV=(13.1, 13.8, 14.7), gA_weights=(1.0, 1.5, 2.5),
        texc_eV=t0 * (1.0 - eps), scale=1.0e5,
    )
    ss = _build_boltzmann_multiplet_spectrum(
        wl_nm, line_centers_nm=(710.0, 770.0, 840.0),
        upper_energies_eV=(13.1, 13.8, 14.7), gA_weights=(1.0, 1.5, 2.5),
        texc_eV=t0, scale=1.0e5 * (1.0 + eps),
    )

    out: list[NoisePrecisionPoint] = []
    for exp_s in exposure_values_s:
        for rn in read_noise_values:
            cfg = _array_cfg(
                config_id=f"noise-{exp_s:.3f}-{rn:.1f}",
                band_min_nm=707.0,
                band_max_nm=843.0,
                fwhm_nm=0.30,
                n_channels=200,
                exposure_s=exp_s,
                read_noise=rn,
            )
            y0 = observe_steady_spectrum_with_virtual_instrument(s0, cfg).expected_observation
            yp = observe_steady_spectrum_with_virtual_instrument(sp, cfg).expected_observation
            ym = observe_steady_spectrum_with_virtual_instrument(sm, cfg).expected_observation
            ys = observe_steady_spectrum_with_virtual_instrument(ss, cfg).expected_observation
            d_t = (yp - ym) / (2.0 * eps)  # d y / d(ln T_exc)
            d_s = (ys - y0) / eps  # d y / d(ln scale)
            var = np.maximum(y0, 1.0) + rn * rn
            jac = np.column_stack([d_t, d_s])
            fim = (jac.T / var) @ jac
            cov = np.linalg.inv(fim)
            rel_std = math.sqrt(max(float(cov[0, 0]), 0.0))
            peak_idx = int(np.argmax(y0))
            snr = float(y0[peak_idx] / math.sqrt(var[peak_idx]))
            out.append(
                NoisePrecisionPoint(
                    exposure_s=exp_s,
                    read_noise_std_counts=rn,
                    peak_snr=snr,
                    texc_crlb_rel_std=rel_std,
                )
            )
    return tuple(out)


def analyze_instrument_plasma_parameter_coupling() -> InstrumentCouplingSummary:
    """Case 5: Quantify plasma-T_exc variance inflation from unknown response slope & FWHM."""
    wl_nm = np.linspace(705.0, 845.0, 2801)
    t0 = 1.2
    eps = 1e-3
    s0 = _build_boltzmann_multiplet_spectrum(
        wl_nm, line_centers_nm=(710.0, 770.0, 840.0),
        upper_energies_eV=(13.1, 13.8, 14.7), gA_weights=(1.0, 1.5, 2.5),
        texc_eV=t0, scale=1.0e5,
    )
    sp = _build_boltzmann_multiplet_spectrum(
        wl_nm, line_centers_nm=(710.0, 770.0, 840.0),
        upper_energies_eV=(13.1, 13.8, 14.7), gA_weights=(1.0, 1.5, 2.5),
        texc_eV=t0 * (1.0 + eps), scale=1.0e5,
    )
    sm = _build_boltzmann_multiplet_spectrum(
        wl_nm, line_centers_nm=(710.0, 770.0, 840.0),
        upper_energies_eV=(13.1, 13.8, 14.7), gA_weights=(1.0, 1.5, 2.5),
        texc_eV=t0 * (1.0 - eps), scale=1.0e5,
    )
    ss = _build_boltzmann_multiplet_spectrum(
        wl_nm, line_centers_nm=(710.0, 770.0, 840.0),
        upper_energies_eV=(13.1, 13.8, 14.7), gA_weights=(1.0, 1.5, 2.5),
        texc_eV=t0, scale=1.0e5 * (1.0 + eps),
    )

    cfg0 = _array_cfg(
        config_id="cpl-0", band_min_nm=707.0, band_max_nm=843.0, fwhm_nm=0.30, n_channels=200
    )
    cfg_r = _array_cfg(
        config_id="cpl-r",
        band_min_nm=707.0,
        band_max_nm=843.0,
        fwhm_nm=0.30,
        n_channels=200,
        response_end=1.0 + eps,
    )
    cfg_w = _array_cfg(
        config_id="cpl-w",
        band_min_nm=707.0,
        band_max_nm=843.0,
        fwhm_nm=0.30 * (1.0 + eps),
        n_channels=200,
    )

    y0 = observe_steady_spectrum_with_virtual_instrument(s0, cfg0).expected_observation
    # Dimensionless log-parameter Jacobian columns: (ln T_exc, ln scale, response_end, ln FWHM)
    d_t = (
        observe_steady_spectrum_with_virtual_instrument(sp, cfg0).expected_observation
        - observe_steady_spectrum_with_virtual_instrument(sm, cfg0).expected_observation
    ) / (2.0 * eps)
    d_s = (
        observe_steady_spectrum_with_virtual_instrument(ss, cfg0).expected_observation - y0
    ) / eps
    d_r = (
        observe_steady_spectrum_with_virtual_instrument(s0, cfg_r).expected_observation - y0
    ) / eps
    d_w = (
        observe_steady_spectrum_with_virtual_instrument(s0, cfg_w).expected_observation - y0
    ) / eps

    var = np.maximum(y0, 1.0) + 4.0
    j_fixed = np.column_stack([d_t, d_s])
    cov_fixed = np.linalg.inv((j_fixed.T / var) @ j_fixed)
    std_fixed = math.sqrt(max(float(cov_fixed[0, 0]), 0.0))

    j_full = np.column_stack([d_t, d_s, d_r, d_w])
    cov_full = np.linalg.inv((j_full.T / var) @ j_full)
    std_marg = math.sqrt(max(float(cov_full[0, 0]), 0.0))

    # Correlation between T_exc (idx 0) and instrument nuisances (idx 2, 3)
    corrs = [
        abs(float(cov_full[0, k])) / max(math.sqrt(float(cov_full[0, 0] * cov_full[k, k])), 1e-30)
        for k in (2, 3)
    ]
    return InstrumentCouplingSummary(
        fixed_instrument_texc_rel_std=std_fixed,
        marginalized_nuisance_texc_rel_std=std_marg,
        variance_inflation_factor=(std_marg / max(std_fixed, 1e-30)) ** 2,
        max_plasma_instrument_abs_corr=max(corrs),
    )


def analyze_band_information_comparison() -> tuple[BandInformationPoint, ...]:
    """Case 6: Compare narrow single-line band vs multi-line wide band on Fisher information."""
    wl_nm = np.linspace(705.0, 845.0, 2801)
    t0 = 1.2
    eps = 1e-3
    s0 = _build_boltzmann_multiplet_spectrum(
        wl_nm, line_centers_nm=(710.0, 770.0, 840.0),
        upper_energies_eV=(13.1, 13.8, 14.7), gA_weights=(1.0, 1.5, 2.5),
        texc_eV=t0, scale=1.0e5,
    )
    sp = _build_boltzmann_multiplet_spectrum(
        wl_nm, line_centers_nm=(710.0, 770.0, 840.0),
        upper_energies_eV=(13.1, 13.8, 14.7), gA_weights=(1.0, 1.5, 2.5),
        texc_eV=t0 * (1.0 + eps), scale=1.0e5,
    )
    sm = _build_boltzmann_multiplet_spectrum(
        wl_nm, line_centers_nm=(710.0, 770.0, 840.0),
        upper_energies_eV=(13.1, 13.8, 14.7), gA_weights=(1.0, 1.5, 2.5),
        texc_eV=t0 * (1.0 - eps), scale=1.0e5,
    )
    ss = _build_boltzmann_multiplet_spectrum(
        wl_nm, line_centers_nm=(710.0, 770.0, 840.0),
        upper_energies_eV=(13.1, 13.8, 14.7), gA_weights=(1.0, 1.5, 2.5),
        texc_eV=t0, scale=1.0e5 * (1.0 + eps),
    )

    bands = (
        ("single_line_707_713", 707.0, 713.0, 60),
        ("two_line_707_775", 707.0, 775.0, 140),
        ("three_line_707_843", 707.0, 843.0, 200),
    )
    out: list[BandInformationPoint] = []
    for label, lo, hi, n_ch in bands:
        cfg = _array_cfg(
            config_id=label, band_min_nm=lo, band_max_nm=hi, fwhm_nm=0.30, n_channels=n_ch
        )
        y0 = observe_steady_spectrum_with_virtual_instrument(s0, cfg).expected_observation
        d_t = (
            observe_steady_spectrum_with_virtual_instrument(sp, cfg).expected_observation
            - observe_steady_spectrum_with_virtual_instrument(sm, cfg).expected_observation
        ) / (2.0 * eps * t0)
        d_s = (
            observe_steady_spectrum_with_virtual_instrument(ss, cfg).expected_observation - y0
        ) / (eps * 1.0e5)
        var = np.maximum(y0, 1.0) + 4.0
        # Normalized dimensionless Jacobian wrt (ln T_exc, ln scale)
        jac = np.column_stack([d_t * t0, d_s * 1.0e5])
        fim = (jac.T / var) @ jac
        svals = np.linalg.svd(fim, compute_uv=False)
        eff_rank = int(np.sum(svals > 1e-8 * max(float(svals[0]), 1e-30)))
        sign, logdet = np.linalg.slogdet(fim + 1e-18 * np.eye(2))
        cov = np.linalg.pinv(fim)
        rel_std = math.sqrt(max(float(cov[0, 0]), 0.0)) if eff_rank == 2 else float("inf")
        out.append(
            BandInformationPoint(
                band_label=label,
                band_min_nm=lo,
                band_max_nm=hi,
                effective_rank=eff_rank,
                log_det_fisher=float(logdet) if sign > 0 else -1e9,
                texc_crlb_rel_std=rel_std,
            )
        )
    return tuple(out)


__all__ = [
    "BandInformationPoint",
    "GateWidthLossPoint",
    "InstrumentCouplingSummary",
    "NoisePrecisionPoint",
    "ResolutionBlendingPoint",
    "ResponseTiltBiasPoint",
    "analyze_band_information_comparison",
    "analyze_instrument_plasma_parameter_coupling",
    "analyze_noise_level_precision_sensitivity",
    "analyze_resolution_blending_sensitivity",
    "analyze_response_tilt_temperature_bias",
    "analyze_temporal_gate_width_information_loss",
]
