# M1 line-to-pixel decomposition (simulation)

This module projects each selected Ar I line through the same linear generic-spectrometer forward chain and stores a matrix from integrated line radiance to expected detector signal counts. It separates excitation-temperature line response from instrumental broadening and pixel mixing; it does not diagnose an experimental plasma.

M1 Boltzmann populations are normalized once over the complete selected upper-level set. Each column is the pixel response to one unit-integrated-radiance line, multiplied by its jointly normalized M1 radiance. The column sum must reconstruct the original M1 preview's dark-subtracted linear expected signal. Line radiances are then recomputed at 0.9 and 1.1 times nominal excitation temperature with the instrument held fixed, giving a finite-difference log elasticity per eligible pixel. **Excitation temperature is not electron temperature.**

Every pixel retains a `supported`, `saturated`, `invalid_signal`, `no_signal`, or `below_support_floor` status. Dominant-line fraction and temperature elasticity are defined only for unsaturated pixels above the relative signal floor. Zero signal is not a numerical failure. Non-overwriting outputs comprise an NPZ matrix, per-pixel CSV, per-line CSV, PNG, and a SHA-256 input/output manifest.

The local run used the existing source-bound 12-line snapshot, a 90,001-point source grid, and the 2,048-pixel assumption-only instrument. It produced 59 supported, zero saturated, zero invalid, 1,777 no-signal, and 212 below-floor pixels; relative L1 reconstruction error was `1.95e-16`. These are configuration-specific simulation outputs, not experimental identifiability or accuracy claims. Atomic-source redistribution rights remain unreviewed, so the local result directory is Git-ignored.

Run:

```powershell
.venv\Scripts\arspec simulate decompose-m1-lines configs\simulate\ar_i_m1_pre_experiment_preview_grid_checked_v0.1.1.yaml data\processed\ar_i_4p4s_650_950_nist_asd_5.12_20260911.yaml configs\models\ar_i_m0_line_selection_v0.1.0.yaml configs\instruments\generic_silicon_oes_v1.yaml reports\pre_experiment_ar_i_m1_line_pixel_transfer_v0.1.1
```

Local figure: [`m1-line-pixel-transfer.png`](../../reports/pre_experiment_ar_i_m1_line_pixel_transfer_v0.1.1/m1-line-pixel-transfer.png). Future measured-data use still requires source review and measured response, ILSF, dark signal, and detector masks; this synthetic transfer matrix does not replace calibration.
