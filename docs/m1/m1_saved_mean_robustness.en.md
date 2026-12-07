# Noisy-recovery robustness from saved means

Step 138, 2026-10-08. Chinese: [中文](m1_saved_mean_robustness.zh.md).

## 1. Purpose and method

Step 136 contained only two noisy draws per source point. This step adds an independent bounded
study with eight new draws per point. It does not rerun old tasks or pool the previous two draws
into the new denominator. Old noise-off outputs serve as provenance/reference and stay unchanged.

Fixed: six source points (14,500/16,500/19,000 K × 9,000/11,500 m/s), nominal general spectrometer,
4096 native pixels, 1,365 fit pixels in 650–950 nm, 0.4 s execution exposure, background/response,
both width laws, supports, three start fractions, max_nfev=120 and 400 forward calls per start.

Only detector sampling changes. PCG64 uses root seed 2026100838 and SeedSequence entropy
`[root_seed, 138, global_point_index, new_draw_index]`. Every tuple is unique and uses a different
root/namespace from the old study. Both models fit the same new counts, weights and mask.

```mermaid
flowchart TD
    A[Sealed step-136 sources\nInput, terminal and array hashes] --> B[Metadata-only admission\nUnique ready off row and prior CPU admission]
    B --> C[Saved CPU noise-off counts\nSaved sigma, mask and exposure]
    C --> D[6 points × 8 new draws\nPoisson shot + Gaussian read + ADC]
    D --> E[Observation-only packet\nNo truth, expected spectra or old estimates]
    E --> F[Constant wavelength / velocity widths\nSame data, 3 support starts]
    F --> G[Preselected first new draw per point\nBoth models receive noisy endpoint CPU checks]
    F --> H[Post-fit synthetic scoring\nBias, sample SD, RMSE and cost signs]
    G --> H
    H --> I[Independent sealed output\nCSV, bilingual reports and figures]
```

No new source CPU generation, exposure planning, old off recovery or learning is performed.
The saved off row is suitable because the existing sampler's off branch returns a floating-point
mean copy without ADC rounding. Admission requires unique ready off observations, successful source
generation, both old off endpoint checks, and agreement with the selected ready exposure plan.
Runtime also checks centers/edges, wavelength medium, exposure and observation readiness.

## 2. Declared scale and failure handling

| Item | Declared size / ceiling |
|---|---:|
| New observations | 48 = 6×8 |
| Paired branches | 96 |
| Starts | 288 = 96×3 |
| Iterative forwards | 115,200 = 288×400 |
| Source generation / exposure scaling / learning | 0 |
| Endpoint CPU checks | 12 = 6×2 |
| Backend builds | 1 |

The 12 checked endpoints are fixed before execution: first new draw for each point, both models.
Even 12/12 passes only support declared fast/CPU tolerances for those endpoints, not independent
admission of the other 84 branches or parameter correctness. Fit status, CPU status, finite counts
and declared totals remain distinct.

Saturation retains and blocks the whole observation: no pixel clipping from the fit mask, replacement
seed or compensating draw. Limits, boundaries, failures and unexecuted slots stay in denominators.
Finite limit/boundary estimates remain descriptive diagnostics, not interior-converged successes.
The study runs once, without automatic retry/resume.

## 3. Statistics and interpretation

Within each point/model, `e_T = T_hat − T_source`. For the matched velocity law,
`e_v = sigma_v_hat − sigma_v_source`. Bias is mean error; sample SD uses ddof=1; RMSE is the
square root of mean squared error. Empty finite cohorts have null statistics; one estimate has no
sample SD. Finite/declared counts, status distributions and interior-converged counts accompany them.

Mean ± sample SD shows draw dispersion, not standard error, a confidence interval or a posterior.
Constant-wavelength widths use m; velocity-law widths use m/s and are not subtracted directly.
Velocity errors are reported only for the matched velocity law. Percent display multiplies saved
dimensionless relative errors by 100.

`Δχ² = χ²_constant_wavelength − χ²_constant_velocity` uses the same data, mask and weights.
Negative differences favour the wavelength-law residual cost in that particular draw. Negative,
positive, zero, missing, finite and jointly interior-converged pair counts are retained. Sign
frequency is not a model probability, general classifier accuracy or confidence-guaranteed error
rate. Eight new draws are not pooled with the earlier two to claim ten repeats.

Saved expectation-derived sigma is a development oracle weighting assumption, not an experimental
weight-estimation solution. The original sampler retains lower ADC clipping/quantization; a new
Gaussian approximation does not replace count sampling. Excitation temperature is not electron
temperature; velocity sigma is not mean flow or directly gas temperature.

## 4. Modules and debugging

- `infer/m1_saved_mean_robustness.py`: provenance/admission, budget preview, preparation, run-once
  execution, per-draw/per-branch scalar checkpoints and terminal records.
- `infer/m1_saved_mean_robustness_report.py`: saved-scalar statistics, three PNG/SVG figure sets,
  four CSVs, JSON and bilingual HTML/Markdown; no NPZ decoding or fitting.
- `workflows/run_saved_mean_robustness.py`: preview / prepare / run / status.
- `workflows/render_saved_mean_robustness.py`: independent saved-result report output.

The frozen sample_saved_expectation, recover_noise_packet and build_runtime are reused unchanged.
Recovery receives only its observation packet, domains, wavelength range and computation limits.
Truth, seeds and prior estimates are not supplied to the fitting request; scoring joins truth after
the recovery stage returns.

Realized observation arrays are persisted per draw. Fit scalars are checkpointed per branch; full
fit arrays are flushed at termination/interruption to avoid rewriting large arrays per branch.
This does not enable resume. All terminal states reject another run. Sources, inputs, states and
file inventories are hash-checked; outputs require fresh independent directories.

Eleven coordinator contracts passed in 146.54 s; two report contracts passed in 26.47 s. Tiny
32-pixel software fixtures/stubs are not new physical evidence. Coverage includes array-free
preparation, exact saved mean/sigma/mask, independent entropy, ceilings, drift, no replay, backend
failure, whole-draw saturation, failed denominators, units, sample SD and science-free reports.
Strict typing for four new code files and Ruff are used for code acceptance.

## 5. Reproducible entry

[Stage-138 configuration](../../configs/infer/ar_i_m1_saved_mean_robustness_stage138_v0.1.0.yaml).
Science output: `reports/m1_saved_mean_robustness_20261008_v0.1.0`.

```powershell
.venv/Scripts/python.exe -X utf8 -m workflows.run_saved_mean_robustness status reports/m1_saved_mean_robustness_20261008_v0.1.0
```

New configurations explicitly bind the source batch input/state hashes. Preview the full budget,
prepare a fresh directory, and run once explicitly. Do not rerun this terminal directory or add
documentation inside it; reports and evidence use separate directories.

## 6. Actual execution results

The task ran once to `completed_with_retained_blocks_or_limits`, with no exception or budget
violation. All 48 new observations are ready. Of 96 branches, 94 are interior-converged and two
are boundary-limited; all have finite estimates. Boundary results are not relabeled as ordinary
convergence. Actual duration: 542.804 s, approximately 9 min 3 s.

| Counter | Actual / ceiling |
|---|---:|
| Backend builds | 1 / 1 |
| Source CPU generation | 0 / 0 |
| Source fast generation | 0 / 0 |
| Exposure mean rescaling | 0 / 0 |
| New noise draws | 48 / 48 |
| Optimizer starts | 288 / 288 |
| Optimization forward calls | 16,871 / 115,200 |
| Noisy endpoint CPU propagations | 12 / 12 |

The table covers the constant-velocity model matching the source width law. Every row describes
eight new finite estimates, including boundary estimates as diagnostics; interior counts are
separate. These are synthetic-error statistics, not experimentally established accuracy.

| Source excitation T / K | Source velocity sigma / m/s | Finite / interior / declared | T bias / K | T sample SD / K | T RMSE / K | Velocity bias / m/s | Velocity sample SD / m/s | Negative / finite pairs |
|---:|---:|---|---:|---:|---:|---:|---:|---|
| 14,500 | 9,000 | 8 / 8 / 8 | 461.8 | 430.2 | 612.5 | 103.4 | 108.3 | 0 / 8 |
| 14,500 | 11,500 | 8 / 7 / 8 | −93.0 | 462.3 | 442.3 | 98.3 | 128.0 | 0 / 8 |
| 16,500 | 9,000 | 8 / 8 / 8 | 209.4 | 967.2 | 928.7 | −64.8 | 156.7 | 0 / 8 |
| 16,500 | 11,500 | 8 / 8 / 8 | 379.7 | 357.4 | 505.9 | 8.5 | 168.5 | 1 / 8 |
| 19,000 | 9,000 | 8 / 8 / 8 | 540.4 | 791.8 | 916.8 | 28.4 | 246.4 | 0 / 8 |
| 19,000 | 11,500 | 8 / 8 / 8 | −353.5 | 802.1 | 829.5 | −21.2 | 139.3 | 0 / 8 |

The matching model's largest single absolute temperature error is 1,795.085 K; the largest absolute
relative velocity-sigma error is 3.7962%. Temperature errors are similar under the two width laws.
This suggests that switching width laws alone does not explain the instability, but does not
identify a particular coupling direction; local sensitivity diagnostics are needed next.

Both limited results occur at 14,500 K / 11,500 m/s, `draw_index=5` (the sixth new draw).
Both models reach the temperature support lower bound, 13,925.421746 K, with
`boundary_indices=[0]`. Neither the domain nor the draw was replaced to remove this status.
Of 48 pairs, 47 are positive, one negative, and none missing; 47 pairs are jointly interior-converged.
The negative value is at 16,500 K / 11,500 m/s, `draw_index=4`, Δχ²=−2.537218.
The observed 1/48 frequency is not a model-misclassification probability.

All 12 preselected noisy CPU endpoints pass; the other 84 branches remain explicitly not
independently checked. All 782 scientific source bindings match at termination, including all
82 old batch files. The old batch was neither rerun nor modified. Science has 11 sealed files;
the independent report has 16. Reporting uses saved scalars only: zero scientific calls and zero
array decodes. All three PNGs were visually checked; browser HTML layout was not reviewed.
The report manifest retains its creation-time `rendered_pending_visual_review` status, with the
later figure review recorded in a separate receipt rather than modifying a sealed artifact.

Full 12-group statistics, 96 replicate rows and 48 pairs are available in the
[English result report](../../reports/m1_saved_mean_robustness_report_20261008_v0.1.0/results.en.md),
[Chinese result report](../../reports/m1_saved_mean_robustness_report_20261008_v0.1.0/results.zh.md),
[offline English HTML](../../reports/m1_saved_mean_robustness_report_20261008_v0.1.0/index.en.html), and
[execution receipt](../../reports/m1_saved_mean_robustness_evidence_20261008_v0.1.0/execution-receipt.json).

![Replicate temperature and matching velocity errors](../../reports/m1_saved_mean_robustness_report_20261008_v0.1.0/recovery-scatter.png)

The upper panel compares temperature errors under both models. The lower panel shows relative
width errors for the matching velocity model only. Small horizontal offsets distinguish draws,
not a physical coordinate.

![Paired cost differences](../../reports/m1_saved_mean_robustness_report_20261008_v0.1.0/model-costs.png)

![Mean and sample dispersion of finite errors](../../reports/m1_saved_mean_robustness_report_20261008_v0.1.0/bias-and-dispersion.png)

Error bars in the last figure are mean ± sample SD, showing draw dispersion rather than confidence
intervals.

## 7. Mainline progress and next work

The mainline advances from visible batch outputs to independent budgeted noisy repeats with
preselected noisy endpoint CPU checks. Next, diagnose local temperature/column-density/background/
response identifiability: compute budgeted, scaled pixel Jacobians at the six source points using
the original weights and mask, inspect column correlations and singular vectors, and locate the
lines/pixels carrying temperature information. Use these results to prioritize independent response
constraints, background constraints or exposure ablations. Do not rerun this cohort or treat local
linear diagnostics as a proof of global identifiability.
