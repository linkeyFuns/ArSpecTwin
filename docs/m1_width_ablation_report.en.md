# File-backed M1 ILSF-width ablation report

This step connects the M1 line–continuum inverse kernel to previously saved full-CPU synthetic spectra. The report retains two states per scenario: `fixed_ilsf` fixes the nominal instrument width while fitting excitation temperature, total upper-state column density, intrinsic width, and source-continuum amplitude; `no_constraint` explicitly marks the two widths as not independently identifiable and **does not** run a five-parameter fit. Generic instrument assumptions are not relabeled as external calibration, so this report has no independent-constraint result.

## Inputs and replay

The local run uses 8192 pixels and nominal Gaussian ILSF FWHM 0.10 nm. Full-CPU truths come from source-continuum artifacts at 0.10, 0.09, and 0.11 nm. Each of the three existing M1 scenarios has two states, for 18 rows. Absolute source-continuum radiance comes from one common reference artifact and is fixed across ILSF cases. The runner rejects unintended changes to atomic snapshot, line set, scenarios, fit masks, continuum slope, or other instrument parameters. Each input file has a recorded SHA-256, and validation recomputes the result.

```powershell
.venv\Scripts\arspec simulate recover-m1-width-ablation <new-output-dir> <nominal-source-dir> <amplitude-reference-source-dir> <truth-source-dir> [more-truth-source-dirs...]
.venv\Scripts\arspec simulate validate-m1-width-ablation <output-dir>
```

The artifact is `reports/pre_experiment_ar_i_m1_width_ablation_v0.1.0/`. Its NPZ holds pixel centers, fixed fit masks, noiseless full-CPU expected counts, and parameter estimates. The manifest holds row status, relative error, every multistart attempt, input paths, and hashes. Output directories cannot be overwritten. Unavailable source, insufficient pixels, invalid expected counts, expected saturation, failed fits, and boundary solutions remain explicit rather than disappearing from summaries.

## Local result

All three fixed-width control fits are interior. When true ILSF FWHM is 0.09 or 0.11 nm but inversion fixes 0.10 nm, all six fixed-width fits are boundary-limited. All nine `no_constraint` rows are `not_identifiable`, with no estimates or optimizer attempts. Against the preceding independent systematic-mismatch artifact, fixed-width statuses and intrinsic-width errors match scenario by scenario; the maximum absolute difference among the nine saved weighted residual sums of squares is `0`. This is code-path consistency, not new evidence of physical accuracy. Boundary widths are not stable unconstrained bias estimates.

## Optional third state (code interface complete)

The file runner now supports `independent_constraint`, enabled only when all six CLI options are supplied:

```powershell
.venv\Scripts\arspec simulate recover-m1-width-ablation <new-output-dir> <nominal-source-dir> <amplitude-reference-source-dir> <truth-source-dir> --constraint-snapshot <reviewed-snapshot.yaml> --constraint-source <original-calibration-file> --ilsf-lower-nm <lower-bound> --ilsf-upper-nm <upper-bound> --lower-endpoint-source <lower-bound-source-dir> --upper-endpoint-source <upper-bound-source-dir>
```

The snapshot must document source, version, access date, original-file SHA-256, rights review, reviewer, instrument ID, wavelength medium and coverage, independently measured FWHM, and standard uncertainty. The two endpoint `source` artifacts must use the same atomic/scenario/pixel/continuum settings and full CPU spectra, changing only ILSF width to the respective fit bounds. If either endpoint continuum template differs from the nominal one by more than `1e-8` relative L2 on the fit mask, this fixed-template method refuses the fit; a width-dependent continuum model would be needed. Unavailable endpoint sources retain an explicit status.

Three-state reports use manifest `1.1.0`, recording data and independent-constraint chi-square, all input hashes, and both bounds. The validator replays that result. Existing two-state `1.0.0` reports remain replayable. No genuine third-state result has been produced: there is no independently reviewed instrument calibration in this repository. The test's “approved” snapshot is explicitly a synthetic software contract, not physical calibration.
