"""Lab 03 (Ch 3): 4-point Gauss-Legendre in u=sqrt(E) vs quad cross-check & tail audit."""

from __future__ import annotations

import numpy as np
from scipy.constants import elementary_charge, m_e
from scipy.integrate import quad

from arspectwin.atomic.lxcat import MappedGroundExcitation
from arspectwin.kinetics.electron_average import average_excitation_rate, maxwellian_reference


def main() -> int:
    # Synthetic piecewise-linear Ar 4s-like excitation table
    e_th = 11.55
    energy = (0.0, e_th, 13.0, 16.0, 22.0, 35.0, 60.0)
    sigma = (0.0, 0.0, 0.4e-21, 1.5e-21, 2.4e-21, 1.8e-21, 1.1e-21)
    process = MappedGroundExcitation(
        process_id="lab03_syn_ground_to_1s5",
        atomic_level_id="ArI_1s5",
        process_group="ground_excitation",
        threshold_eV=e_th,
        energy_eV=energy,
        cross_section_m2=sigma,
        lxcat_target="Ar*(1s5)",
    )

    dist = maxwellian_reference(2.0, max_energy_eV=60.0, points=120)
    avg = average_excitation_rate(process, dist, max_uncovered_probability=1e-6)

    # Independent scipy.integrate.quad cross-check over exact merged breakpoints
    e_xs = np.asarray(energy)
    s_xs = np.asarray(sigma)
    e_pdf = np.asarray(dist.energy_eV)
    p_pdf = np.asarray(dist.probability_per_eV)
    vel_scale = float(np.sqrt(2.0 * elementary_charge / m_e))
    breaks = np.unique(
        np.concatenate(
            (
                [e_th, 60.0],
                e_xs[(e_xs > e_th) & (e_xs < 60.0)],
                e_pdf[(e_pdf > e_th) & (e_pdf < 60.0)],
            )
        )
    )

    def integrand(en: float) -> float:
        return float(
            vel_scale * np.sqrt(en) * np.interp(en, e_xs, s_xs) * np.interp(en, e_pdf, p_pdf)
        )

    quad_rate = sum(
        float(quad(integrand, float(a), float(b), epsabs=0.0, epsrel=1e-13)[0])
        for a, b in zip(breaks[:-1], breaks[1:], strict=True)
    )
    rel_diff = abs(avg.rate_coefficient_m3_s - quad_rate) / quad_rate

    print("[Lab 03] EEDF 4-Point Gauss-Legendre Rate Average Audit")
    print(f"  GL4 rate coefficient:  {avg.rate_coefficient_m3_s:.12e} m^3 s^-1")
    print(f"  quad reference rate:   {quad_rate:.12e} m^3 s^-1")
    print(f"  Relative discrepancy:  {rel_diff:.3e}")
    print(f"  Uncovered tail prob:   {avg.uncovered_probability:.3e}")
    print(f"  tail_rate_error_bounded = {avg.tail_rate_error_bounded}")

    assert rel_diff < 1e-13
    assert avg.tail_rate_error_bounded is False
    print("Lab 03 PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
