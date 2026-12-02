# Batch six-parameter recovery of new operating spectra

## Purpose

Connect the previous ten new operating cases and 30 observations to existing M1 joint inversion,
comparing no-prior and weak-response-prior arms. No spectra were regenerated, no noise redrawn,
and the old nine observations were not refitted. Forward generation, noise, observation QC,
inversion and reporting remain separate modules.

Configuration: `configs/infer/ar_i_m1_operating_recovery_v0.1.0.yaml`.
Six recovered quantities are excitation temperature, total upper-level column density, intrinsic
Gaussian sigma, source-background amplitude, response tilt r and background slope b. Exposure and
instrument ILSF are known/fixed. Excitation temperature is not electron temperature.

## Fit design

Both arms use identical observations, sigma_counts, usable pixels, bounds and starts.

- `no_prior`: weighted count residuals only.
- `weak_response_prior`: add `(r / 0.10)²`. Mean zero and width 0.10 are locked configuration
  assumptions, not derived from individual truths or estimates.

Positive parameters are logarithmically encoded; shape fractions are linear. Every initial-point
attempt is retained, with data/prior/total objectives recorded separately. The same three starts
are used for every case. Bounds are 0.9–2.1 eV, 2.5e9–3e10 m⁻², 0.008–0.060 nm,
1e3–3e5 W m⁻² sr⁻¹ m⁻¹, r in −0.3–0.3 and b in −0.6–0.6. They cover the predefined cases;
this is not fully blind testing, and studies with different bounds/noise batches must not be
ranked directly.

The existing 804 geometry-selected line/background pixels are intersected with each upstream usable
mask. The overexposed observations exclude one saturated pixel, leaving 803 identical pixels for both
arms; other samples use 804. Upstream masks include simulated expected full-well exceedances, so this
is recovery under simulation-QC assumptions. Excluded pixels, observations and CPU expectations remain
stored; clipped peaks are not treated as ordinary linear counts.

Before fitting, existing analytic line operators and CPU-propagated bilinear-background bases are
checked against each saved CPU spectrum. Dark-subtracted whole-signal relative L2 must be ≤1e-3 and
peak-supported maximum relative difference ≤7e-3. Failed cases retain every sample/arm slot with a
reason. Known exposure scales the entire linear count model, including dark counts, and is not a
free parameter. No physical process or performance backend was added.

## Executed results

Sixty fits and all 180 optimization attempts were completed. All attempts succeeded; all fits were
`converged`, with no boundary hits, inconsistent starts or dropped samples. All ten cases passed CPU
agreement: maximum relative L2 0.000143955 and peak-supported relative difference 0.00115103.

Medians below cover only the 20 noisy observations; both arms have 20/20 estimates. Noise-off rows
are stored separately.

| Parameter error | No prior | Weak response prior |
| --- | ---: | ---: |
| Excitation temperature: median absolute relative error | 3.35% | 3.58% |
| Upper-level column: median absolute relative error | 1.43% | 1.02% |
| Intrinsic Gaussian sigma: median absolute relative error | 1.43% | 1.43% |
| Source-background amplitude: median absolute relative error | 2.56% | 2.53% |
| Response tilt: median absolute fraction error | 0.03926 | 0.02807 |
| Background slope: median absolute fraction error | 0.04811 | 0.03344 |

The weak prior reduces response/background shape errors but does not improve the overall median
temperature error. Short-exposure sample 23 has temperature errors +23.26% and +25.09%, despite both
fits converging. Maximum noise-off temperature relative error is 9.53e-7 for this batch, indicating
close truth recovery in that ablation, not noisy accuracy. Two noisy repeats per case cannot establish
tail-error probabilities or confidence coverage. The workflow is complete; uniformly accurate
inversion is not established.

Executed checks: seven interface tests passed, covering exposure scaling, identical masks,
retained failures, CPU-mismatch blocking, start inventories, split objectives, mutation detection
and exception isolation. A related targeted run including response priors, joint recovery and
operating generation passed 36 tests (including this interface's earlier six tests). The actual
bundle passed read-only validation; relevant code passed Ruff/Mypy and the error overview was
visually inspected. This fit batch was not rerun.

## Commands and outputs

```powershell
.venv\Scripts\arspec simulate fit-m1-operating-sweep reports\pre_experiment_ar_i_m1_operating_recovery_v0.1.0 configs\infer\ar_i_m1_operating_recovery_v0.1.0.yaml
.venv\Scripts\arspec simulate validate-m1-operating-recovery reports\pre_experiment_ar_i_m1_operating_recovery_v0.1.0
```

Existing directories are never overwritten. Validation reads source/output hashes, original
observations/masks, CPU checks, split objectives, truth errors and best-start/attempt inventories
without refitting or sampling.

- `index.zh.html` / `index.en.html`: offline entries.
- `operating-recovery-errors.png`: signed errors for four positive parameters; squares are noise-off,
  circles noisy and crosses boundary-limited or inconsistent solutions.
- `fit-004.png`, `fit-016.png`, `fit-022.png`, `fit-028.png`: fixed temperature, width, short-exposure
  and overexposure examples.
- `fit-summary.csv`: all six parameters, errors, statuses, pixel counts, objectives and diagnostics.
- `m1-operating-recovery.npz`: CPU/analytic expectations, all observations/weights, common candidate
  mask, per-sample fitting masks and full-pixel fit curves of shape `(30, 2, 8192)`.
- `m1-operating-recovery.manifest.json`: all samples, cases, CPU audits, fits, 180 attempts, grouped
  summaries and source/output hashes.
- `m1-operating-recovery.zh.md` / `m1-operating-recovery.en.md`: bilingual summaries.

Unavailable fits retain NaN slots and explicit statuses. Summaries include total, estimated and
missing counts, not just successful averages. Atomic source version/access-date/hash and pending
rights-review information remain bound upstream. Local derived outputs are excluded from releases.

## Next

Connect operating simulation/recovery outputs to a standard dataset interface. Split training/test
data by case rather than noisy repeat, retaining traceable inputs, labels, masks and failures for
intelligent inversion. Keep current numerical inversion as the comparison baseline.
