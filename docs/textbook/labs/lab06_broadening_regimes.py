"""Lab 06 (Ch 6): Branching ratios, DCMS/HiPIMS/1-atm broadening, and Voigt truncation audit."""

from __future__ import annotations

from datetime import date

import numpy as np

from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthKind,
    WavelengthMedium,
)
from arspectwin.spectra.atomic import atomic_m1_line_radiance
from arspectwin.spectra.broadening import compute_physical_broadening
from arspectwin.spectra.lines import voigt_profile


def main() -> int:
    # 1. Same-upper-level (2p2) branching ratio invariance across T_exc and N_upper
    src = SourceRecord(
        source_id="nist_lab06",
        source_version="5.12",
        access_date=date(2026, 12, 7),
        source_hash="sha256:" + "6" * 64,
        license_status=LicenseStatus.UNKNOWN,
    )
    levels = (
        AtomicLevel(
            level_id="1s5",
            species="Ar I",
            display_name="1s5",
            energy_eV=11.548354,
            degeneracy=5,
            configuration="3p5.4s",
            source_id="nist_lab06",
        ),
        AtomicLevel(
            level_id="1s2",
            species="Ar I",
            display_name="1s2",
            energy_eV=11.828071,
            degeneracy=3,
            configuration="3p5.4s",
            source_id="nist_lab06",
        ),
        AtomicLevel(
            level_id="2p2",
            species="Ar I",
            display_name="2p2",
            energy_eV=13.327857,
            degeneracy=3,
            configuration="3p5.4p",
            source_id="nist_lab06",
        ),
        AtomicLevel(
            level_id="2p9",
            species="Ar I",
            display_name="2p9",
            energy_eV=13.075715,
            degeneracy=7,
            configuration="3p5.4p",
            source_id="nist_lab06",
        ),
    )
    transitions = (
        Transition(
            transition_id="696p54",
            upper_level_id="2p2",
            lower_level_id="1s5",
            wavelength_nm=696.5431,
            wavelength_medium=WavelengthMedium.AIR,
            wavelength_kind=WavelengthKind.OBSERVED,
            einstein_a_s=6.40e6,
            source_id="nist_lab06",
        ),
        Transition(
            transition_id="826p45",
            upper_level_id="2p2",
            lower_level_id="1s2",
            wavelength_nm=826.4522,
            wavelength_medium=WavelengthMedium.AIR,
            wavelength_kind=WavelengthKind.OBSERVED,
            einstein_a_s=1.53e7,
            source_id="nist_lab06",
        ),
        Transition(
            transition_id="811p53",
            upper_level_id="2p9",
            lower_level_id="1s5",
            wavelength_nm=811.5311,
            wavelength_medium=WavelengthMedium.AIR,
            wavelength_kind=WavelengthKind.OBSERVED,
            einstein_a_s=3.31e7,
            source_id="nist_lab06",
        ),
    )
    snap = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="lab06_snap",
        sources=(src,),
        levels=levels,
        transitions=transitions,
    )
    levels_by_id = {lvl.level_id: lvl for lvl in levels}

    r1 = atomic_m1_line_radiance(
        snap, transitions[:2], excitation_temperature_eV=0.8, total_upper_column_density_m2=1e13
    )
    r2 = atomic_m1_line_radiance(
        snap, transitions[:2], excitation_temperature_eV=3.5, total_upper_column_density_m2=5e15
    )
    ratio_1 = float(r1.integrated_line_radiance_W_m2_sr[1] / r1.integrated_line_radiance_W_m2_sr[0])
    ratio_2 = float(r2.integrated_line_radiance_W_m2_sr[1] / r2.integrated_line_radiance_W_m2_sr[0])

    # 2. Five-mechanism broadening across DCMS, HiPIMS peak, and 1-atm reference
    regimes = (
        ("DCMS", 400.0, 1.0e20, 5.0e16, 2.5),
        ("HiPIMS peak", 700.0, 5.0e19, 1.5e19, 3.5),
        ("1-atm ref", 1000.0, 7.24e24, 1.0e18, 1.0),
    )
    print("[Lab 06] Branching Ratio, Broadening Regimes & Voigt Truncation Audit")
    print(
        f"  2p2 energy branching ratio (826/696): "
        f"T=0.8 eV -> {ratio_1:.6f}, T=3.5 eV -> {ratio_2:.6f}"
    )
    for name, tg_k, n_ar, ne, te in regimes:
        br = compute_physical_broadening(
            (transitions[2],),
            levels_by_id,
            wavelength_medium=WavelengthMedium.AIR,
            gas_temperature_K=tg_k,
            neutral_argon_density_m3=n_ar,
            electron_density_m3=ne,
            electron_temperature_eV=te,
            species="Ar I",
        )
        assert br.stark_model_tag == "semi_empirical_scaling"
        print(
            f"  {name:11s}: sig_D={br.gaussian_sigma_m[0] * 1e12:.3f} pm | "
            f"g_nat={br.natural_hwhm_m[0] * 1e12:.4f} pm | "
            f"g_vdW={br.van_der_waals_hwhm_m[0] * 1e12:.4f} pm | "
            f"g_Stark={br.stark_hwhm_m[0] * 1e12:.4f} pm"
        )

    # 3. Voigt truncation windows (+/-5 sigma, +/-20 sigma, +/-500 gamma) & edge rejections
    wl0 = 811.5311e-9
    sig, gam = 1.0e-12, 0.5e-12
    areas = {}
    for label, half_w in (("+-5sig", 5 * sig), ("+-20sig", 20 * sig), ("+-500gam", 500 * gam)):
        g = wl0 + np.linspace(-half_w, half_w, 4001)
        areas[label] = float(np.trapezoid(voigt_profile(g, wl0, sig, gam), g))
    print(
        f"  Voigt area: +-5sig={areas['+-5sig']:.4f}, "
        f"+-20sig={areas['+-20sig']:.4f}, +-500gam={areas['+-500gam']:.6f}"
    )

    # Pure Gaussian, pure Lorentzian, and double-zero rejection
    g_test = wl0 + np.linspace(-20e-12, 20e-12, 401)
    assert np.all(np.isfinite(voigt_profile(g_test, wl0, sig, 0.0)))
    assert np.all(np.isfinite(voigt_profile(g_test, wl0, 0.0, gam)))
    zero_rejected = False
    try:
        voigt_profile(g_test, wl0, 0.0, 0.0)
    except ValueError:
        zero_rejected = True

    assert abs(ratio_1 - ratio_2) < 1e-12
    assert areas["+-500gam"] > areas["+-20sig"] > areas["+-5sig"]
    assert zero_rejected is True
    print("Lab 06 PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
