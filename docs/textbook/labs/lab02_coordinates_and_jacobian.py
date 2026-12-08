"""Lab 02 (Ch 2): Peck-Reeder air/vacuum round-trip, spectral Jacobian, and photon-energy audit."""

from __future__ import annotations

import numpy as np
from scipy.constants import c, e, h

from arspectwin.spectra.coordinates import (
    SpectralDensityUnit,
    convert_spectral_density,
    convert_wavelength_medium,
    wavelength_medium_jacobian,
)
from arspectwin.spectra.lines import voigt_profile


def main() -> int:
    # 1. Peck-Reeder round-trip precision over 200-1100 nm
    wl_air_m = np.linspace(200e-9, 1100e-9, 500)
    wl_vac_m = convert_wavelength_medium(wl_air_m, source="air", target="vacuum")
    wl_air_rt = convert_wavelength_medium(wl_vac_m, source="vacuum", target="air")
    max_rt_err = float(np.max(np.abs(wl_air_rt - wl_air_m) / wl_air_m))

    # 2. Spectral density integral conservation across wavelength -> frequency (vacuum)
    wl0_vac_m = float(
        convert_wavelength_medium(np.array([811.5311e-9]), source="air", target="vacuum")[0]
    )
    grid_vac_m = np.linspace(wl0_vac_m - 0.5e-9, wl0_vac_m + 0.5e-9, 4001)
    i_lambda = 12.5 * voigt_profile(grid_vac_m, wl0_vac_m, 2.0e-12, 0.5e-12)
    nu_hz, i_nu = convert_spectral_density(
        grid_vac_m,
        i_lambda,
        source=SpectralDensityUnit.PER_METRE,
        target=SpectralDensityUnit.PER_HERTZ,
    )
    order = np.argsort(nu_hz)
    integral_lambda = float(np.trapezoid(i_lambda, grid_vac_m))
    integral_nu = float(np.trapezoid(i_nu[order], nu_hz[order]))
    rel_conservation_err = abs(integral_nu - integral_lambda) / integral_lambda

    # 3. Dual photon-energy discrepancy for Ar I 811.5311 nm (air)
    delta_e_level_j = (13.075715 - 11.548354) * float(e)
    delta_e_tab_air_j = float(h) * float(c) / 811.5311e-9
    rel_energy_diff = (delta_e_tab_air_j - delta_e_level_j) / delta_e_level_j

    jac_811 = float(
        wavelength_medium_jacobian(np.array([wl0_vac_m]), source="air", target="vacuum")[0]
    )

    print("[Lab 02] Spectral Coordinates & Jacobian Audit")
    print(f"  Air<->Vac max relative round-trip error: {max_rt_err:.3e}")
    print(f"  811.5311 nm (air) -> {wl0_vac_m * 1e9:.6f} nm (vac), |d(air)/d(vac)|={jac_811:.8f}")
    print(f"  Integral(I_lambda dlambda) = {integral_lambda:.8f} W m^-2 sr^-1")
    print(
        f"  Integral(I_nu dnu)         = {integral_nu:.8f} W m^-2 sr^-1 "
        f"(rel diff={rel_conservation_err:.3e})"
    )
    print(f"  hc/lambda_air vs level dE relative diff: {rel_energy_diff:+.4e}")

    assert max_rt_err < 1e-14
    assert rel_conservation_err < 1e-6
    assert 2.5e-4 < abs(rel_energy_diff) < 3.0e-4
    print("Lab 02 PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
