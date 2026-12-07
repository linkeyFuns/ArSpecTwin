# Paired noise-free M1 recovery from joint-perturbation spectra

This step uses the **expected counts** from nine saved full-CPU forward scenarios as deterministic synthetic inputs and the analytic Gaussian backend's counts at the same parameters as a self-consistent control. Both are fitted by the existing three-parameter, log-space, multi-start WLS: excitation temperature, total upper-level column density, and intrinsic Gaussian width. Each pair uses exactly the same non-saturated, non-bad line-window mask, fixed diagonal weights calculated from the CPU expected counts, bounds, and three starts. See [`ar_i_m1_joint_recovery_bias_v0.1.0.yaml`](../../configs/infer/ar_i_m1_joint_recovery_bias_v0.1.0.yaml). Its bounds, starts, and window are numerical-study assumptions, not a measured operating range.

```powershell
.venv\Scripts\arspec simulate recover-m1-joint-bias `
  reports\my_backend_audit `
  configs\infer\ar_i_m1_joint_recovery_bias_v0.1.0.yaml `
  reports\my_joint_recovery
.venv\Scripts\arspec simulate validate-m1-joint-recovery reports\my_joint_recovery
```

The artifact records relative-to-truth parameter errors for both observations and `(CPU-input fit − fast-self fit)/scenario truth`. In this deterministic design the latter measures the **recovery shift** induced by backend disagreement; it is not a statistical bias estimate and includes no random noise, calibration error, or atomic-data uncertainty. Every optimizer start retains success, failure, or exception status. Unavailable sources, insufficient pixels, and fit failures retain explicit scenario rows with NaN estimates. The non-overwriting artifact checks source and output hashes.

In the local 12-line generic-instrument run, both fits completed for all 9 scenarios, with 54/54 successful starts, 73 fit pixels per scenario, and no best boundary solutions or cross-start inconsistency. Fast-self relative parameter errors were around `10⁻¹⁴` numerically. For full-CPU inputs, the relative recovery shift was at most `3.21×10⁻⁸` for excitation temperature and `6.18×10⁻¹⁰` for column density, but `0.429%–0.641%` for intrinsic width. Thus the small count disagreement projects mainly onto the weaker width direction under these assumptions. The full-CPU spectra are themselves finite-grid, grid-checked numerical references. These results are not real-instrument bias, experimental identifiability, or confidence intervals. Excitation temperature is not electron temperature. The local atomic snapshot remains rights-pending, so output stays under ignored `reports/` paths.
