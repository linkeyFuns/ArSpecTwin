"""Lab 07 (Ch 7): Uniform-slab self-absorption, expm1 stability, and electron-ion continuum."""

from __future__ import annotations

import numpy as np

from arspectwin.schemas import WavelengthMedium
from arspectwin.spectra.continuum import electron_ion_continuum_spectrum
from arspectwin.spectra.lines import voigt_profile
from arspectwin.spectra.transfer import propagate_uniform_slab, propagate_uniform_slab_on_grid


def main() -> int:
    # 1. Catastrophic cancellation check at ultra-small optical depth tau = 1e-12
    tau_tiny = np.array([0.0, 1e-12, 1e-6, 1.0, 3.0], dtype=np.float64)
    thin = np.ones_like(tau_tiny)
    emerged = propagate_uniform_slab(thin, tau_tiny)
    expected_small = 1.0 - 0.5 * 1e-12
    err_tiny = abs(float(emerged[1]) - expected_small)

    # 2. Explicit optical_depth=None rejection contract
    grid_m = np.linspace(811.45e-9, 811.61e-9, 801)
    phi = voigt_profile(grid_m, 811.5311e-9, 1.5e-12, 0.3e-12)
    none_rejected = False
    try:
        propagate_uniform_slab_on_grid(grid_m, phi, None, wavelength_medium="air")
    except ValueError:
        none_rejected = True

    # 3. Line-core attenuation at tau0 = 2.5
    phi_norm = phi / float(np.max(phi))
    slab = propagate_uniform_slab_on_grid(
        grid_m,
        phi,
        2.5 * phi_norm,
        wavelength_medium="air",
    )
    thin_area = float(np.trapezoid(phi, grid_m))
    emerged_area = float(np.trapezoid(slab.emergent_spectral_radiance, grid_m))
    transmission = emerged_area / thin_area

    # 4. Electron-ion free-free + Biberman free-bound continuum at HiPIMS-like parameters
    wl_cont = np.linspace(250e-9, 1000e-9, 300)
    cont = electron_ion_continuum_spectrum(
        wl_cont,
        wavelength_medium=WavelengthMedium.VACUUM,
        electron_density_m3=1.0e19,
        ion_density_m3=1.0e19,
        electron_temperature_eV=3.0,
        line_of_sight_m=0.1,
    )

    print("[Lab 07] Self-Absorption & Electron-Ion Continuum Audit (simulation_assumption_only)")
    print(f"  expm1 stability at tau=1e-12: emerged={emerged[1]:.15f}, err={err_tiny:.3e}")
    print(f"  optical_depth=None rejected:  {none_rejected}")
    print(f"  tau0=2.5 line transmission:   {transmission:.4f} (emerged/thin area)")
    print(
        f"  Continuum integral (250-1000 nm): ff={cont.integrated_free_free_W_m2_sr:.4e}, "
        f"fb={cont.integrated_free_bound_W_m2_sr:.4e} W m^-2 sr^-1"
    )

    assert err_tiny < 1e-15
    assert none_rejected is True
    assert 0.4 < transmission < 0.7
    assert cont.integrated_total_W_m2_sr > 0.0
    print("Lab 07 PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
