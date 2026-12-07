"""Lab 05 (Ch 5): Singular CR rate-matrix conditioning (naive vs QR + row equilibration)."""

from __future__ import annotations

import numpy as np

from arspectwin.kinetics.system import (
    PopulationConstraint,
    RateProcess,
    assemble_rate_matrix,
    solve_population,
)


def main() -> int:
    # Build a stiff 4-state synthetic Ar-like closed network (g, 1s5, 1s4, 2p9) spanning 10^8 s^-1
    states = ("g", "1s5", "1s4", "2p9")
    processes = (
        RateProcess("g_to_1s5", "g", "1s5", 1.2e1, "ground", "exc"),
        RateProcess("1s5_to_g", "1s5", "g", 4.0e3, "ground", "deexc"),
        RateProcess("g_to_1s4", "g", "1s4", 8.0e0, "ground", "exc"),
        RateProcess("1s4_to_g_coll", "1s4", "g", 3.5e3, "ground", "deexc"),
        RateProcess("1s4_to_g_res", "1s4", "g", 1.2e6, "resonance", "rad"),
        RateProcess("1s5_to_1s4", "1s5", "1s4", 1.5e4, "mixing", "coll"),
        RateProcess("1s4_to_1s5", "1s4", "1s5", 2.0e4, "mixing", "coll"),
        RateProcess("1s5_to_2p9", "1s5", "2p9", 5.0e3, "stepwise", "exc"),
        RateProcess("2p9_to_1s5_coll", "2p9", "1s5", 8.0e3, "stepwise", "deexc"),
        RateProcess("2p9_to_1s5_rad", "2p9", "1s5", 3.31e7, "optical", "rad"),
    )
    system = assemble_rate_matrix(states, processes)

    # Verify column conservation: sum(M, axis=0) == 0
    col_sum_max = float(np.max(np.abs(np.sum(system.matrix_s, axis=0))))

    # Naive unscaled last-row replacement
    m_naive = system.matrix_s.copy()
    m_naive[-1, :] = 1.0
    cond_naive = float(np.linalg.cond(m_naive))

    # Production solver: column-pivoted QR dependent-row selection + L2 row equilibration
    sol = solve_population(system, PopulationConstraint(total_density_m3=1.0))

    print("[Lab 05] Singular Rate Matrix Equilibration Benchmark")
    print(f"  Max |column sum(M)|:      {col_sum_max:.3e} (exact conservation)")
    print(f"  Naive condition number:   {cond_naive:.3e}")
    print(f"  QR+Equilibrated cond:     {sol.condition_number:.3e}")
    print(f"  Condition improvement:    {cond_naive / sol.condition_number:.1f}x")
    print(f"  Relative steady residual: {sol.relative_residual:.3e}")
    for st, pop in zip(states, sol.population_m3, strict=True):
        print(f"    f({st:>3s}) = {pop:.6e}")

    assert col_sum_max < 1e-12
    assert sol.condition_number < cond_naive
    assert sol.relative_residual < 1e-12
    assert np.isclose(float(np.sum(sol.population_m3)), 1.0, rtol=1e-12)
    print("Lab 05 PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
