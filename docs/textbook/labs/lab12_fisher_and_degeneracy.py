"""Lab 12 (Ch 12): Finite-difference step sweep, 2/3/6-param SVD/Fisher, and profile_wls."""

from __future__ import annotations

import numpy as np

from arspectwin.identifiability.local import (
    finite_difference_jacobian,
    fisher_diagnostics,
    standardized_sensitivity,
    svd_diagnostics,
)
from arspectwin.identifiability.profile import profile_wls


def main() -> int:
    wl_lines = np.array([696.5431, 750.3869, 763.5106, 811.5311, 826.4522, 912.2967]) * 1e-9
    e_up = np.array([13.327857, 13.479887, 13.171778, 13.075715, 13.327857, 12.907015])
    g_up = np.array([3.0, 1.0, 5.0, 7.0, 3.0, 3.0])
    a_ul = np.array([6.4e6, 4.45e7, 2.45e7, 3.31e7, 1.53e7, 1.89e7])
    wl_grid = np.concatenate([w + np.linspace(-0.25e-9, 0.25e-9, 17) for w in wl_lines])
    xi = (wl_grid - 0.5 * (wl_grid[0] + wl_grid[-1])) / (0.5 * (wl_grid[-1] - wl_grid[0]))

    def forward_6p(u: np.ndarray) -> np.ndarray:
        t_ev, n_tot, sig_nm, b0 = np.exp(u[:4])
        s_r, s_b = float(u[4]), float(u[5])
        weights = g_up * np.exp(-e_up / t_ev)
        n_u = n_tot * weights / np.sum(weights)
        lines = np.zeros_like(wl_grid)
        sig_m = sig_nm * 1e-9
        for w0, nu, a in zip(wl_lines, n_u, a_ul, strict=True):
            lines += (nu * a * 1e-18) * np.exp(-0.5 * ((wl_grid - w0) / sig_m) ** 2)
        return (1.0 + s_r * xi) * (lines + b0 * (1.0 + s_b * xi))

    u0 = np.array([np.log(1.2), np.log(4e14), np.log(0.06), np.log(120.0), 0.0, 0.0])
    y0 = forward_6p(u0)
    sigma_y = np.sqrt(np.maximum(y0, 1.0) + 36.0)

    # 1. Step-size sweep (1e-2, 1e-5, 1e-9, 1e-13) vs reference step 1e-6
    j_ref = finite_difference_jacobian(forward_6p, u0, relative_steps=1e-6)
    step_errs: dict[float, float] = {}
    for step in (1e-2, 1e-5, 1e-9, 1e-13):
        j_s = finite_difference_jacobian(forward_6p, u0, relative_steps=step)
        step_errs[step] = float(np.linalg.norm(j_s - j_ref) / np.linalg.norm(j_ref))

    # 2. 2-param, 3-param, and 6-param SVD & Fisher diagnostics
    w_jac6 = standardized_sensitivity(j_ref, np.ones(6), sigma_y)
    svd2 = svd_diagnostics(w_jac6[:, :2])
    svd3 = svd_diagnostics(w_jac6[:, :3])
    svd6 = svd_diagnostics(w_jac6)
    fish6 = fisher_diagnostics(w_jac6)
    assert fish6.parameter_standard_deviations is not None

    # 3. Rank-deficient model: covariance strictly None (vs deceptive pinv)
    def degenerate_model(theta: np.ndarray) -> np.ndarray:
        return (theta[0] + theta[1]) * np.ones(10, dtype=np.float64)

    jac_deg = finite_difference_jacobian(degenerate_model, np.array([1.0, 2.0]))
    fish_deg = fisher_diagnostics(jac_deg)

    # 4. 1-D profile_wls scan on ln T_exc (2-param model) vs Fisher parabola
    def forward_2p(p2: np.ndarray) -> np.ndarray:
        full = u0.copy()
        full[:2] = p2
        return forward_6p(full)

    fish2 = fisher_diagnostics(w_jac6[:, :2])
    assert fish2.parameter_standard_deviations is not None
    sig_t2 = float(fish2.parameter_standard_deviations[0])
    scan_vals = u0[0] + np.array([-2.0, -1.0, 0.0, 1.0, 2.0]) * sig_t2
    prof = profile_wls(y0, sigma_y, forward_2p, u0[:2], parameter_index=0, grid=scan_vals)
    dchi2_prof = prof.chi_square - float(np.min(prof.chi_square))
    dchi2_fim = ((scan_vals - u0[0]) / sig_t2) ** 2

    print("[Lab 12] Jacobian Step Sweep, 2/3/6-Param Fisher & Profile WLS Audit")
    print(f"  FD step rel err vs 1e-6: { {k: f'{v:.2e}' for k, v in step_errs.items()} }")
    print(
        f"  Condition numbers: 2p={svd2.condition_number:.1f}, "
        f"3p={svd3.condition_number:.1f}, 6p={svd6.condition_number:.1f}"
    )
    print(f"  6p weakest right singular vector v_6: {np.round(svd6.right_singular_vectors[-1], 3)}")
    print(f"  Degenerate rank={fish_deg.numerical_rank}/2, covariance={fish_deg.covariance}")
    print(f"  Profile dchi2={np.round(dchi2_prof, 3)} vs Fisher parabola={np.round(dchi2_fim, 3)}")

    assert step_errs[1e-5] < step_errs[1e-2]
    assert svd6.condition_number > svd2.condition_number
    assert fish_deg.covariance is None
    assert np.allclose(dchi2_prof, dchi2_fim, rtol=0.15, atol=0.1)
    print("Lab 12 PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
