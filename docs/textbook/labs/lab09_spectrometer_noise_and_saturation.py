"""Lab 09 (Ch 9): Spectrometer SNR regimes, pseudo-Voigt tail audit, and fast-backend contract."""

from __future__ import annotations

import numpy as np

from arspectwin.instrument.fast_lines import GaussianLineInstrumentOperator
from arspectwin.instrument.general import (
    GeneralSpectrometerModel,
    build_generic_silicon_oes_model,
    simulate_general_spectrometer,
)
from arspectwin.instrument.ilsf_accuracy import (
    pseudo_voigt_ilsf_truncated_mass_fraction,
    support_for_pseudo_voigt_mass_limit,
)
from arspectwin.schemas import WavelengthMedium
from arspectwin.spectra.lines import voigt_profile


def main() -> int:
    wl0_m = 811.5311e-9
    sig_int = 0.015e-9
    rad_val = 2.0e-1
    grid_m = np.linspace(808e-9, 815e-9, 7001)
    src = rad_val * voigt_profile(grid_m, wl0_m, sig_int, 0.0)

    # 1. Short (read-noise), medium (shot-noise), and long (saturated) exposure sweep
    print("[Lab 09] Array Spectrometer Digital Twin & Backend Contract Audit")
    rng = np.random.default_rng(20261207)
    sat_counts: list[int] = []
    for label, exp_s in (("short (read)", 5e-4), ("medium (shot)", 0.2), ("long (sat)", 80.0)):
        mdl = build_generic_silicon_oes_model(
            exposure_s=exp_s,
            conversion_counts_m2_sr_per_joule=5.0e4,
            ilsf_fwhm_m=0.12e-9,
            dark_rate_counts_s=10.0,
            read_noise_std_counts=8.0,
            full_well_counts=65535.0,
            wavelength_min_m=808e-9,
            wavelength_max_m=815e-9,
            pixel_count=280,
        )
        obs = simulate_general_spectrometer(grid_m, src, mdl, rng=rng)
        peak_mu = float(np.max(obs.expected_linear_counts))
        peak_snr = peak_mu / float(np.sqrt(peak_mu + 8.0**2))
        n_sat = int(np.count_nonzero(obs.saturated_mask))
        sat_counts.append(n_sat)
        print(
            f"  Exposure {label:13s}: peak_mu={peak_mu:9.1f}, "
            f"SNR={peak_snr:6.1f}, sat_pix={n_sat}"
        )

    # 2. Pseudo-Voigt truncated mass & SpectralThroughputAudit.ilsf_retained_fraction comparison
    loss_gauss = pseudo_voigt_ilsf_truncated_mass_fraction(12.0, 0.0)
    loss_pv25 = pseudo_voigt_ilsf_truncated_mass_fraction(12.0, 0.25)
    needed_support = support_for_pseudo_voigt_mass_limit(12.0, 0.25, 1e-3)

    model = build_generic_silicon_oes_model(
        exposure_s=0.1,
        conversion_counts_m2_sr_per_joule=5.0e4,
        ilsf_fwhm_m=0.12e-9,
        dark_rate_counts_s=10.0,
        read_noise_std_counts=8.0,
        full_well_counts=65535.0,
        wavelength_min_m=808e-9,
        wavelength_max_m=815e-9,
        pixel_count=280,
    )
    pv_model = GeneralSpectrometerModel(
        model_id="pv-test",
        wavelength_medium=WavelengthMedium.AIR,
        pixel_edges_m=model.pixel_edges_m,
        ilsf_wavelength_m=model.ilsf_wavelength_m,
        ilsf_fwhm_m=model.ilsf_fwhm_m,
        ilsf_lorentz_fraction=np.array([0.25, 0.25]),
        response_wavelength_m=model.response_wavelength_m,
        response=model.response,
        exposure_s=model.exposure_s,
        conversion_counts_m2_sr_per_joule=model.conversion_counts_m2_sr_per_joule,
        dark_rate_counts_s=model.dark_rate_counts_s,
        read_noise_std_counts=model.read_noise_std_counts,
        full_well_counts=model.full_well_counts,
        adc_bits=model.adc_bits,
    )
    obs_pv_fixed = simulate_general_spectrometer(grid_m, src, pv_model)
    obs_pv_limit = simulate_general_spectrometer(
        grid_m, src, pv_model, max_ilsf_truncated_mass_fraction=1e-3
    )
    ret_fixed = obs_pv_fixed.spectral_throughput_audit.ilsf_retained_fraction
    ret_limit = obs_pv_limit.spectral_throughput_audit.ilsf_retained_fraction
    assert ret_fixed is not None and ret_limit is not None

    # 3. Full numeric vs analytic GaussianLineInstrumentOperator + Lorentz rejection
    obs_flat = simulate_general_spectrometer(grid_m, src, model)
    fast_op = GaussianLineInstrumentOperator.from_model(model, np.array([wl0_m]))
    fast_counts = fast_op.expected_linear_counts(np.array([rad_val]), sig_int)
    rel_l2 = float(
        np.linalg.norm(fast_counts - obs_flat.expected_linear_counts)
        / np.linalg.norm(obs_flat.expected_linear_counts)
    )
    rejected_lorentz = False
    try:
        GaussianLineInstrumentOperator.from_model(pv_model, np.array([wl0_m]))
    except ValueError:
        rejected_lorentz = True

    print(f"  Tail loss @ S=12: eta=0 -> {loss_gauss:.2e}, eta=0.25 -> {loss_pv25:.4%}")
    print(f"  Support for <=0.1% loss: {needed_support:.2f} FWHM")
    print(
        f"  ILSF retained fraction (eta=0.25): "
        f"S=12 -> {ret_fixed:.5f}, lim=1e-3 -> {ret_limit:.5f}"
    )
    print(f"  Numeric vs Analytic rel L2={rel_l2:.3e} | Lorentz rejected={rejected_lorentz}")

    assert sat_counts[0] == 0 and sat_counts[2] > 0
    assert ret_limit > ret_fixed
    assert rel_l2 < 1e-3
    assert rejected_lorentz is True
    print("Lab 09 PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
