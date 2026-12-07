# M1 native counts across instruments: bounded physical-recovery adapter

This stage connects existing physical forward and multistart fitting implementations to frozen
observations. Additions are data adaptation, SI boundaries, instrument admission and artifact
management, not a new plasma process. Six statistical models, original spectra/noise/windows,
physical fitting kernels and atomic snapshots remain unchanged.

## 1. Purpose and scope

Local features improved some width predictions, while temperature and response tilt remained weak.
This stage restores line ratios, instrumental resolution and continuum relations as constraints
on native detector counts. More observation constraints do not guarantee recovery of every parameter.

```mermaid
flowchart LR
    A[132 frozen slots / three native grids] --> B[Fixed test eligibility: 9 observations / 3 groups]
    C[Bound atomic snapshot / lines / instruments] --> D[Line operator and four CPU continuum corners]
    D --> E[Agreement with saved CPU conditions]
    E --> F{Instrument admitted?}
    F -->|No| G[Retain backend_not_admitted; no optimization]
    F -->|Yes| H[Freeze admission manifest]
    B --> H
    I[Declared bounds and three fixed starts] --> J[Bounded native-count WLS]
    H --> J
    J --> K[Six-parameter joint / fixed-shape arms]
    K --> L[All attempts / boundaries / start disagreement]
    L --> M[Target comparisons against six frozen Ridge models]
```

Fits use complete native pixels centred in 650–950 nm, without interpolating or homogenizing
instrument resolution. Native counts retain more information than 30/60/90 compressed features,
and physical fitting uses declared parameter support. Comparisons therefore are not purely
controlled algorithm comparisons. Instruments and these viewed partitions are development data,
not a new blind or unseen-instrument evaluation.

## 2. Parameters and starts

Public SI order and bounds:

| Parameter | Unit | Lower | Upper |
|---|---|---:|---:|
| Excitation temperature | K | 13925.4217458601 | 20888.13261879015 |
| Effective upper-level column scale | m⁻² | 5.0e9 | 2.0e10 |
| Intrinsic Gaussian sigma | m | 2.0e-11 | 3.5e-11 |
| Source background amplitude | W m⁻² sr⁻¹ m⁻¹ | 1.5e4 | 4.5e4 |
| Response tilt | 1 | −0.15 | 0.15 |
| Background slope | 1 | −0.25 | 0.35 |

These are shared simulation-design support, not measured priors or confidence intervals.
Excitation temperature is not electron temperature; effective upper-level column scale is not
the column density of all argon atoms; intrinsic sigma is not FWHM.

Four positive quantities use logarithmic coordinates; two signed shapes remain linear.
Starts depend only on declared bounds and fractions `f = 0.25, 0.5, 0.75`:

$$
p_j(f)=\exp[(1-f)\log l_j+f\log u_j],\quad j=1,\ldots,4;
\qquad p_j(f)=(1-f)l_j+fu_j,\quad j=5,6.
$$

No truth or Ridge initialization, and no changes based on test outcomes. The optimizer's first
coordinate is `log(T_exc / 1 K)`. Conversion `T_eV = k_B T_K / e` occurs only at the legacy atomic
API boundary; estimates, bounds and errors remain in K. This adapter currently requires strictly
positive background amplitude; zero background needs another parameterization, not a log input.

Predeclared arms:

- `joint_shapes`: all six parameters free.
- `fixed_shapes`: response tilt 0 and background slope 0.05 fixed; four positive parameters free.
  Fixed values are declared support midpoints, not observation truth.

Observations, masks, sigma, positive-parameter bounds and three starts are shared. The fixed arm
ablates shape freedom. No independent response prior is applied or transferred from old instruments.

## 3. Reused forward mechanism and CPU admission

Bound M1 atomic APIs compute integrated line radiances. Instrument response multiplies intrinsic
radiance before Gaussian ILSF convolution and native pixel integration, not as a post-pixel tilt.
The line operator retains the first-moment effect of affine response. Continuum and response
include their `r*b` product; four CPU-propagated unit-background corners give a bilinear combination.

```mermaid
flowchart LR
    A[M1 atomic lines / excitation distribution] --> C[Source lines plus continuum]
    B[Background amplitude A / slope b] --> C
    C --> D[Multiply pre-ILSF response 1+r*x]
    D --> E[Nominal Gaussian ILSF]
    E --> F[Native pixel integration / conversion]
    F --> G[Exposure and dark counts: once]
    G --> H[Predicted linear counts]
```

Four continuum corners per instrument use the original 200–1100 nm source, 360001-point fine
grid, unchanged generic CPU propagation and truncation setting. One-second bases are saved as
unit-amplitude counts/s; line + continuum + dark are scaled by exposure once. Dark is not doubled,
nor are saved observed counts exposure-divided before count fitting.

Restrictions: Gaussian intrinsic lines, constant Gaussian ILSF, linear detector, flat unit nominal
response and its affine tilt. Non-Gaussian/variable ILSF, non-affine response or nonlinear detectors
are outside the fast backend, not silently approximated.

One admission comparison per instrument and unique saved condition/exposure uses stored fine-CPU
expected counts, subtracting common dark counts and checking the fixed fit geometry:

- Relative signal L2 difference ≤ `1e-3`.
- Active-pixel maximum relative difference ≤ `7e-3`; inherited active threshold is
  `max(1 count, 1e-3 × CPU signal peak)`.
- All statuses/errors retained; any required failure blocks instrument optimization.

Truth is used only for numerical agreement and subsequent target errors, not starts or fixed shapes.
Agreement at saved conditions does not prove the continuous domain, model physics or identifiability.

## 4. Objective, weights and statuses

The mask is fixed geometry intersected with original `feature_mask`. Actual mask/pixel count are
retained; excluded pixels are not zero-filled. Invalid selected counts/sigma cause an explicit failure,
not additional silent pixel deletion. Each start reuses bounded WLS/multistart:

$$
\chi^2(p)=\sum_{i\in\mathcal M}
\left[\frac{\mu_i(p;t,\mathrm{instrument})-y_i}{s_i}\right]^2.
$$

Stored conditional sigma is held fixed. In this simulation it depends on generation-time CPU
expected counts and the existing noise model, not independent estimation of unknown noise from
an experimental observation. WLS is a conditional Gaussian approximation, not exact Poisson/ADC
likelihood, calibration/model uncertainty or posterior coverage.

| Status | Meaning |
|---|---|
| `converged` | Successful best attempt, no active boundary or excessive start separation |
| `boundary_limited` | Best successful solution on a bound; disagreement flag remains separate |
| `inconsistent_solutions` | Interior best solution but substantial scaled separation among starts |
| `fit_failed` / `sample_failed` | Optimization or observation failure, with errors/attempts retained |
| `backend_not_admitted` | Instrument backend did not pass admission; optimization never starts |
| `not_selected` / `excluded_*` | Outside chosen split or originally ineligible; slot remains |

Minimum data chi² among successful attempts determines the best solution. Extra freedom can lower
residuals without improving target accuracy. Existing disagreement scales are one for each log
positive coordinate and domain width for each shape, with maximum separation threshold 0.1.
Starts/endpoints, boundary flags, objectives, exceptions and successful counts remain available.

## 5. Execution record

Completed on 2026-10-04 with `completed` status. Basis construction, checks, optimization, writing
and figures after input loading took `298.333 s`. No noisy observations were regenerated or sampled.
Twelve new CPU unit-continuum corner propagations support 63 comparisons at 21 saved conditions
across three instruments.

| Instrument | Geometry pixels | Checks | Max relative L2 difference | Max active-pixel difference |
|---|---:|---:|---:|---:|
| narrow-8192 | 8192 | 21 | 1.93123e-4 | 1.80108e-3 |
| resolution-2048 | 683 | 21 | 1.34827e-5 | 1.99894e-4 |
| sampling-4096 | 1365 | 21 | 7.93070e-5 | 8.89535e-4 |

All 63 passed inherited `1e-3 / 7e-3` thresholds; admission was frozen before optimization.
Nine observations and two arms give 18 actual fit records and 54 successful optimizer attempts.
Each arm has eight `converged` and one `boundary_limited` result; none exceeds the 0.1 start-disagreement
threshold. Global slot 115, narrow-8192, reaches the background-amplitude lower bound
`1.5e4 W m⁻² sr⁻¹ m⁻¹` in both arms. Success, consistent starts or an interior solution do not prove accuracy.

All `2×132=264` arm-slot records remain: 16 converged, two boundary-limited, 114 not selected and
132 original noise-off exclusions. Boundary results were not deleted before aggregate scoring.

| Method | Six-target aggregate NRMSE | Excitation T RMSE / K | Intrinsic sigma RMSE / pm |
|---|---:|---:|---:|
| Training mean | 0.690701 | 1169.208 | 4.001030 |
| Common Ridge / metadata | 0.735589 | 3788.097 | 5.693114 |
| Combined Ridge / metadata | 0.680753 | 4229.156 | 2.979700 |
| Joint six-parameter physical fit | 0.402848 | 1288.121 | 2.643580 |
| Fixed-shape physical fit | 0.335051 | 1044.375 | 2.552553 |

The score retains previous equal-group RMSE / train group SD, averaged over six targets; it is
not percent accuracy. The fixed arm's two final targets are predeclared constants, not recovered
parameters. Their errors remain in the aggregate for ablation, not to select fixed shapes using
this viewed test. All six frozen Ridge comparisons are in the manifest; only two main references
are listed above.

| Method | Excitation T | Column | Intrinsic sigma | Background | Response tilt | Background slope |
|---|---:|---:|---:|---:|---:|---:|
| Joint NRMSE | 0.658786 | 0.040023 | 0.551026 | 0.171825 | 0.697024 | 0.298406 |
| Fixed NRMSE | 0.534127 | 0.011224 | 0.532053 | 0.215907 | 0.219455 | 0.497538 |

Joint temperature error is much lower than current Ridge, but still slightly above the train mean.
Response tilt remains worse than the mean. Joint background-amplitude RMSE
`1424.88 W m⁻² sr⁻¹ m⁻¹` exceeds common metadata Ridge's `623.94`. The joint arm lowers data chi²
in all nine pairs yet does not beat fixed shapes on every target. This is why freedom is ablated:
lower residuals alone are not better diagnosis.

Instrument-specific joint errors:

| Instrument | Excitation T RMSE / K | Intrinsic sigma RMSE / pm |
|---|---:|---:|
| narrow-8192 | 1802.685 | 0.429320 |
| resolution-2048 | 1224.568 | 4.510566 |
| sampling-4096 | 478.047 | 0.660324 |

Width errors are larger for the sparsely sampled, broader-ILSF instrument in these three conditions.
This is not a complete identifiability analysis or proof that one instrument is universally best.

![Target comparisons](../../reports/m1_native_recovery_20261004_v0.1.0/target-comparison.png)

The ordinate is normalized RMSE, not physical-title-unit RMSE. Blue/green are frozen common/combined
metadata Ridge, red/purple joint/fixed physical fits; dashed gray is the training mean.
[Physical truth-fit parity](../../reports/m1_native_recovery_20261004_v0.1.0/physical-parity.png)
uses physical units; the two fixed shapes produce horizontal lines.

Artifacts: `reports/m1_native_recovery_20261004_v0.1.0`; 244 source bindings, all hashes unchanged.
Manifest hash: `sha256:a48b66ae3fa5fe6afc9fe07b262abfbc081668c3b842a027f85c4013e60ee83b`.
Previous six models, common/local data and native CPU observations remain unchanged.

23 distinct targeted tests passed: seven new SI/mask/start/failure/admission tests, four new file
workflow tests and twelve original joint-fit/continuum physical-numerical regressions. Scoped Ruff
and strict Mypy passed. Actual snapshots, CPU admission, all saved attempt objectives, best estimates,
boundary/disagreement flags, predictions, errors and bilingual summaries passed read-only replay,
without optimizer or CPU-basis reruns. Both figures inspected. No full-repository test, release wheel,
new data-rights review, statistical significance or experimental accuracy claim.

## 6. Code and commands

New `infer/m1_native_forward.py` supplies SI/exposure and saved-basis reconstruction;
`infer/m1_native_recovery.py` supplies fixed starts, agreement metrics and masked fitting;
`infer/m1_native_recovery_run.py` supplies provenance, freeze, paired execution and read-only replay.
Workflows call package APIs. Existing joint-response-background, multistart, WLS, affine-line and
bilinear-continuum kernels remain unchanged.

```powershell
.venv/Scripts/python -m workflows.run_native_recovery run configs/infer/ar_i_m1_native_recovery_v0.1.0.yaml <new-output-directory>
.venv/Scripts/python -m workflows.run_native_recovery validate reports/m1_native_recovery_20261004_v0.1.0
```

Order: freeze native inputs → construct/check instrument operators → freeze admission → fit two
arms. Replay reconstructs saved bases, verifies inputs, then re-evaluates saved endpoints, objectives,
statuses and errors; no corner CPU propagation or optimization. Existing outputs cannot be overwritten;
partial failure retains prior artifacts and an explicit error state.

## 7. Next

Connect frozen physical recovery to existing platform result browsing/export: native observed/fitted
curves, parameters, residuals and boundary/disagreement flags. Future observations enter through an
adapter without truth initialization; instruments, noise weights and provenance remain replaceable.
Do not tune starts or parameter support on this viewed batch.
