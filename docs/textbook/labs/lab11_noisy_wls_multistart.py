"""Lab 11 (Ch 11): Count-domain WLS multi-start inversion and solution consistency audit."""

from __future__ import annotations

import numpy as np

from arspectwin.infer.multistart import fit_wls_multistart


def main() -> int:
    # Controlled synthetic 4-line Boltzmann + flat background count-domain observation
    wl_lines = np.array([696.5431, 750.3869, 763.5106, 811.5311]) * 1e-9
    e_up = np.array([13.327857, 13.479887, 13.171778, 13.075715])
    g_up = np.array([3.0, 1.0, 5.0, 7.0])
    a_ul = np.array([6.4e6, 4.45e7, 2.45e7, 3.31e7])
    wl_grid = np.concatenate([w + np.linspace(-0.25e-9, 0.25e-9, 25) for w in wl_lines])

    def forward_log_encoded(u: np.ndarray) -> np.ndarray:
        t_ev = float(np.exp(u[0]))
        n_tot = float(np.exp(u[1]))
        sig_m = float(np.exp(u[2])) * 1e-9
        bg = float(np.exp(u[3]))
        weights = g_up * np.exp(-e_up / t_ev)
        n_u = n_tot * weights / np.sum(weights)
        spec = np.full_like(wl_grid, bg)
        for w0, nu, a in zip(wl_lines, n_u, a_ul, strict=True):
            spec += (nu * a * 1e-18) * np.exp(-0.5 * ((wl_grid - w0) / sig_m) ** 2)
        return spec

    truth_phys = np.array([1.25, 1.2e15, 0.055, 100.0])
    truth_u = np.log(truth_phys)
    rng = np.random.default_rng(20261207)
    mu_true = forward_log_encoded(truth_u)
    read_std = 6.0
    observed = rng.poisson(mu_true).astype(np.float64) + rng.normal(
        0.0, read_std, size=mu_true.shape
    )
    sigma = np.sqrt(np.maximum(observed, 1.0) + read_std**2)

    starts = np.array(
        [
            np.log([0.8, 0.6e15, 0.04, 70.0]),
            np.log([1.6, 2.0e15, 0.07, 140.0]),
            np.log([2.2, 0.8e15, 0.09, 60.0]),
        ]
    )
    lower = np.log([0.3, 1e13, 0.01, 5.0])
    upper = np.log([5.0, 1e17, 0.30, 2000.0])
    result = fit_wls_multistart(
        observed,
        sigma,
        forward_log_encoded,
        initial_points=starts,
        parameter_scales=np.ones(4),
        bounds=(lower, upper),
        relative_solution_tolerance=1e-2,
    )
    assert result.best_parameters is not None
    recovered_phys = np.exp(result.best_parameters)
    rel_err = np.abs(recovered_phys - truth_phys) / truth_phys

    print("[Lab 11] Multi-Start Count-Domain WLS Inversion (simulation_assumption_only)")
    print(f"  Successful starts:       {result.successful_attempts}/{len(result.attempts)}")
    print(f"  Best solution on bound:  {result.best_solution_on_boundary}")
    print(
        f"  Inconsistent solutions:  {result.inconsistent_solutions} "
        f"(max sep={result.maximum_scaled_solution_separation:.3e})"
    )
    print(f"  Truth (Te, N, sig, bg):  {truth_phys}")
    print(f"  Fit   (Te, N, sig, bg):  {np.round(recovered_phys, 4)}")
    print(f"  Relative error:          {np.round(rel_err, 4)}")

    assert result.successful_attempts == 3
    assert result.inconsistent_solutions is False
    assert float(rel_err[0]) < 0.05
    print("Lab 11 PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
