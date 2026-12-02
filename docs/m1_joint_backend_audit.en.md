# M1 joint-perturbation fast-backend versus full-CPU audit

The existing M1 count-space optimizer reevaluates a nonlinear forward model at every candidate. It does **not** extrapolate a fixed Jacobian across parameter updates, so an additional “large-step full-forward trigger” would duplicate current behavior. This audit instead checks the restricted analytic Gaussian line-to-pixel backend actually used by count recovery against the nine saved full-CPU joint-perturbation scenarios.

```powershell
.venv\Scripts\arspec simulate audit-m1-joint-backend `
  reports\my_joint_sweep reports\my_backend_audit
.venv\Scripts\arspec simulate validate-m1-joint-backend reports\my_backend_audit
```

The audit checks the CPU artifact and hashes of its atomic snapshot, line selection, and instrument assumptions, as well as transition order. For every successful scenario it recomputes integrated line radiances and analytic Gaussian pixel integrals. It compares **dark-subtracted expected signals** and stores both expected-count arrays. Metrics are relative L2 signal difference `‖fast−CPU‖₂/‖CPU‖₂` and the maximum per-pixel relative difference where CPU signal exceeds `max(1 count, 0.001×peak)`. Preset software-agreement tolerances are `10⁻³` and `7×10⁻³`; these are numerical engineering thresholds, not experimental accuracy. Every row retains a status for pass, outside tolerance, unavailable CPU source, unsupported backend, or numerical failure. The fast backend is restricted to flat response, constant Gaussian ILSF, zero detector nonlinearity, and zero intrinsic Lorentz width; unsupported cases are explicit.

All nine local joint scenarios met both tolerances. Relative L2 differences were `3.376×10⁻⁵–3.386×10⁻⁵`; peak-supported maximum relative differences were `4.312×10⁻⁴–4.342×10⁻⁴`. Thus the fast backend reproduces the saved full-CPU expected spectra over this line set, generic instrument, and two joint-step amplitudes. This does not establish agreement under non-flat response, non-Gaussian ILSF, other parameter regions, or a real instrument. The hash-bound artifacts stay in ignored local `reports/` paths because the local atomic snapshot's redistribution rights remain pending.
