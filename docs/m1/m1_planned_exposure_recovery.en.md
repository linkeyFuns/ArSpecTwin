# Stage125: paired width-law recovery of planned exposure observations

## Purpose and executed scope

This stage moves the saved0.4 s observations from spectral display into parameter recovery.
It tests whether declared synthetic parameters can be recovered and how fitting a constant-velocity
source with a constant-wavelength width changes costs, parameters and residuals.

The selected inputs are the completed `row-000` and `row-001` tasks from stages123–124.
Each contains one ideal `off` mean and two `shot_read` observations: six observations, twelve model
branches and thirty-six declared starts. Both laws receive exactly the same counts, weights, masks
and exposure. No new detector draws, source means or third-task execution were performed.

The actual terminal status is `completed`: all twelve branches are interior `converged` solutions;
all four preselected CPU endpoint comparisons pass. This is an executed finite study, not a claim
of a global optimum, confidence intervals or experimental accuracy.

```mermaid
flowchart LR
    A[Exposure plan and task bundle] --> B[Two completed0.4 s observation packets]
    A --> C[Third queued task and3 blocked plans<br/>Retained, not automatically run]
    B --> D[Six-field native packet<br/>Exact copies, unchanged weights]
    D --> E[Constant wavelength<br/>6 branches × 3 starts]
    D --> F[Constant velocity<br/>6 branches × 3 starts]
    E --> G[Parameters / fitted counts / weighted residuals / statuses]
    F --> G
    G --> H[4 preselected ideal-mean endpoints<br/>Full CPU propagation comparisons]
    G --> I[Read synthetic truth after all branches return<br/>Post-fit scoring and bilingual reports]
```

## Inherited physics and the paired comparison

The existing M1 Ar I model remains unchanged: optically thin emission with normalized Boltzmann
relative populations over the **distinct selected upper-level set**, scaled by total upper-level
column density, followed by transition probabilities and photon energies to obtain integrated
line radiances. That column density is not the total plasma particle column density.
Excitation temperature is not electron temperature. This stage adds no collision processes,
electron energy distribution, Stark broadening, radiation trapping or self-absorption.

The two branches differ only in the intrinsic Gaussian width law:

\[
\text{Constant wavelength:}\quad \sigma_{\lambda,j}=\sigma_\lambda,
\qquad
\text{Constant velocity:}\quad \sigma_{\lambda,j}=\lambda_j\sigma_v/c.
\]

Widths are standard deviations, not FWHM. The velocity parameter is the model's line-of-sight
velocity-distribution standard deviation, not mean flow speed; it is not converted to gas temperature.
Air wavelengths use the inherited `air_constant_index_approximation`, not a full dispersive
refractive-index transformation. Both branches share the same fixed nominal instrument, native
pixel integration and background model.

The instrument spans200–1100 nm with4096 pixels;1365 pixels in650–950 nm are used for fitting.
The inherited nominal ILSF has0.10 nm FWHM. Neither ILSF width nor wavelength calibration is fitted.
An analytic linewise Gaussian response handles iterative evaluations; four saved unit-radiance
continuum corner rates preserve the bilinear response-tilt/background-slope term. The continuum
is not rebuilt through full CPU transport on every iteration; dark counts are included once.

## Parameters, supports and budget

Six-dimensional parameters are saved in SI units. The common parameters share bounds and start
rules across the two laws.

| Parameter | Meaning and unit | Lower–upper bound |
|---|---|---|
| Excitation temperature | `excitation_temperature_K`, K | 13925.421746–20888.132619 |
| Upper-level column density | `total_upper_column_density_m2`, m⁻² | 5×10⁹–2×10¹⁰ |
| Constant wavelength width | Gaussian sigma, m | 2×10⁻¹¹–3.5×10⁻¹¹, or20–35 pm |
| Constant velocity width | Line-of-sight velocity sigma, m/s | 6000–12000 |
| Source background amplitude | W·m⁻²·sr⁻¹·m⁻¹ | 15000–45000 |
| Response tilt | Dimensionless | −0.15–0.15 |
| Background slope | Dimensionless | −0.25–0.35 |

The two width rows are alternatives, so each model still has six parameters. Their supports are not
identical priors at every wavelength. Cost differences are conditional on the declared models and
supports, not direct physical-model probabilities.

Starts use the declared support-coordinate fractions0.25,0.50 and0.75, never synthetic truth,
learning predictions or saved fitted solutions. The bounded local least-squares solver uses TRF,
a two-point numerical Jacobian and linear weighted-square loss. Each start has `max_nfev=120` and
at most400 actual forward calls, including Jacobian and endpoint evaluations. The twelve-branch
budget is36 optimization attempts,14400 iterative forward calls, one backend construction and
four endpoint CPU propagations. New detector draws and new source generation have zero budgets.

The objective is

\[
\chi^2(\theta)=\sum_{i\in M}
\left[\frac{\hat\mu_i(\theta,t)-y_i}{s_i}\right]^2.
\]

`y`, `s`, `M` and `t` all come from the same saved packet. The inherited development weights are
not updated from fitted values and are not additional unknowns. Their convention is
`s²=μ+9+1/12`. The deterministic `off` mean retains those weights for comparison even though it
has no stochastic sampling variance, so its cost is not a calibrated noise statistic.

## Actual results:2026-10-07

One preparation took7.527 s; one explicit execution took112.304 s, with112.236 s recorded inside
the package. This includes source checks,36 optimization attempts, four full CPU comparisons,
per-branch persistence and plotting; it is not a benchmark. Actual usage was2052 iterative forward
calls and one backend construction, with no new sampling or source generation.

| Source task / draw | Mode | Declaredσv, m/s | Recoveredσv, m/s | Recovered excitation temperature, K | Δχ²:wavelength−velocity |
|---|---|---:|---:|---:|---:|
| row-000 / 0 | off ideal mean | 8000 | 8009.147 | 16500.018 | 10.245815 |
| row-000 / 1 | shot_read | 8000 | 8107.135 | 16402.363 | 8.952512 |
| row-000 / 2 | shot_read | 8000 | 8126.001 | 16306.507 | 16.565578 |
| row-001 / 0 | off ideal mean | 9500 | 9507.747 | 16500.016 | 16.978617 |
| row-001 / 1 | shot_read | 9500 | 9405.080 | 15749.064 | 26.019909 |
| row-001 / 2 | shot_read | 9500 | 9256.690 | 16751.711 | 10.963927 |

Recovered parameters in this table belong to the constant-velocity branch. All twelve branches,
seventy-two SI parameter rows and thirty-six start records are saved separately. The reference
excitation temperature is16500 K; reference velocities come from the original generation manifest,
read only after all fits return. Ideal rows contain no random noise but can retain finite propagation
approximation and local-solver errors; exact bitwise parameter recovery is not required.

The two noisy observations per source have the following descriptive summaries, **without confidence
intervals**:

| Task | Noisy draws | Meanσv, m/s | Sample SD, m/s | Mean deviation from declared source |
|---|---:|---:|---:|---:|
| row-000 | 2 | 8116.568 | 13.340 | +1.457% |
| row-001 | 2 | 9330.885 | 104.927 | −1.780% |

The first group's two estimates are close to each other but both exceed the source value: a small
two-draw SD does not establish unbiasedness or precision. One noisy row in the second group has an
excitation-temperature error of about−4.55%. Close-looking fitted spectra do not imply that every
parameter is stable. No extra draws, seed replacement, pixel removal or start filtering were used
to hide these differences.

All six paired cost differences are positive: the constant-velocity model has the lower WLS cost
for these observations and local supports. This is consistent with the source construction, not
a general model-selection probability or significance claim.

## CPU comparisons and figure interpretation

For each task, `draw=0` was selected in advance. Both fitted-law endpoints received a full CPU
propagation, giving four comparisons. These compare the iterative backend with CPU native counts,
not recovered parameters directly with truth.

| Endpoint | Dark-subtracted relative L2 | Active-pixel maximum relative difference | Status |
|---|---:|---:|---|
| row-000, wavelength | 7.5160×10⁻⁵ | 7.5528×10⁻⁴ | within_tolerance |
| row-000, velocity | 7.4459×10⁻⁵ | 7.7155×10⁻⁴ | within_tolerance |
| row-001, wavelength | 6.9794×10⁻⁵ | 6.7486×10⁻⁴ | within_tolerance |
| row-001, velocity | 6.8893×10⁻⁵ | 6.9385×10⁻⁴ | within_tolerance |

Tolerances are L2≤10⁻³ and active maximum≤7×10⁻³. L2 uses dark-subtracted signals on all native
pixels; active pixels satisfy CPU signal greater than `max(1 count,10⁻³×maximum CPU signal)`.
CPU uses the inherited360001-point source grid. The other eight noisy fitted endpoints were not
individually checked against CPU; the passing scope is not expanded to them.

![Native fits and weighted residuals](../../reports/m1_planned_exposure_recovery_20261007_v0.1.0/planned-recovery-fit.png)

Left panels use the first noisy observation of each task near810.2–812.8 nm. Black shows saved native
counts; blue shows the constant-wavelength fit; dashed orange shows the constant-velocity fit.
Steps are pixel displays, not continuous intrinsic profiles. Near-overlap on this count scale cannot
resolve all model differences. Right panels show `(fit−observation)/saved weight` over the entire
fit band, using the same mask and weights for both laws.

![Paired costs and post-fit parameter errors](../../reports/m1_planned_exposure_recovery_20261007_v0.1.0/planned-recovery-diagnostics.png)

The upper-left panel shows paired costs; upper-right compares recovered velocities with post-fit
source references. Lower-left shows signed excitation-temperature errors; lower-right shows the
equivalent wavelength-sigma error at800 nm. That common display coordinate must not relabel a
constant-wavelength parameter as velocity. CSV fields distinguish estimate units from common-error
units: velocity estimates use m/s, while pivot-width errors use m. No confidence bars are drawn.
Both PNG/SVG figures are rendered from saved results only; titles, legends and labels were inspected.

## Modules, source binding and failure management

New files are an independent [recovery adapter](../../src/arspectwin/infer/m1_planned_exposure_recovery.py),
[saved-result renderer](../../src/arspectwin/infer/m1_planned_exposure_recovery_figures.py) and
[CLI](../../workflows/run_planned_exposure_recovery.py). Existing frozen package sources and workbenches
were not modified. The numerical core reuses the existing paired forward operators, local solver
and observation-packet API.

Preparation reads metadata and verifies hashes, without array decoding, backend construction or fits.
All sixteen files in each selected terminal job are bound; instrument snapshots must agree with each
other and with the saved-continuum instrument. There are820 deduplicated source bindings covering
terminal inputs, inherited atomic provenance, versioned configurations and package sources.
The queued third task's mutable state is not frozen as a scientific input; this execution receipt
separately verifies that its bytes remain unchanged.

```text
planned-recovery.inputs.json      Scope, provenance, supports, slots and budgets
planned-recovery.state.json       Atomic status/counters/output-hash inventory
runner.claim.json                Exclusive run marker; no automatic retry/resume
observations/                    Six-field packet, unchanged values and blocked rows
recovery-request.json            Truth-free fitter request
planned-recovery.manifest.json   Branches, starts, CPU checks and post-fit scores
planned-recovery.npz             Saved observations/fits/residuals/selected CPU counts
parameters-SI.csv / attempts.csv / paired-costs.csv
planned-recovery-fit.* / planned-recovery-diagnostics.*
planned-recovery.zh.md / planned-recovery.en.md / render-receipt.json
```

The lifecycle is `prepared → running → completed / completed_with_retained_blocks_or_limits / failed`.
Source drift blocks calculations; existing directories cannot be overwritten; terminal runs cannot
be repeated. Source failures, numerical errors, forward budgets, boundaries, inconsistent starts
and CPU tolerance failures retain explicit statuses instead of discarding slots. Forced process
termination can leave `running`; it is not automatically interpreted as completion.

## Usage, evidence and project position

Reproduction requires a separate new directory, never overwriting the delivered run:

```powershell
.venv/Scripts/python.exe -X utf8 workflows/run_planned_exposure_recovery.py prepare configs/infer/ar_i_m1_planned_exposure_recovery_v0.1.0.yaml <new-directory>
.venv/Scripts/python.exe -X utf8 workflows/run_planned_exposure_recovery.py run <new-directory>
.venv/Scripts/python.exe -X utf8 workflows/run_planned_exposure_recovery.py status <directory>
```

An absent-implementation failure was recorded before implementation. Sixteen new and forty-six
related tests passed:62 tests in29.57 s. Strict Mypy checks passed for three new sources, together
with Ruff, formatting and CLI help. The lifecycle software stub emits two empty-legend warnings
because it generates no physical scores; actual result figures contain saved scores and were
inspected. No full-repository test claim or repeated production calculation is made.

Execution guards verified six-field elementwise preservation, no decoding of reference means,
expected spectra or previous-fit arrays by the fitter, and truth reads only after every branch
returns. Nineteen immutable bundle/request/input files, sixteen files from each completed job,
and the queued third task's state—fifty-two protected files—remain byte-identical.
No new external physical data were introduced. Inherited atomic provenance remains NIST ASD5.12,
accessed2026-09-11, SHA-256
`5a1c04be247515078c503109972ba6b2e819f90a54dbcda4a3b04ffa0788a28f`;
human physical review and license-confirmation limitations remain unchanged.

Delivered files:

- [English saved-result report](../../reports/m1_planned_exposure_recovery_20261007_v0.1.0/planned-recovery.en.md)
- [SI parameter table](../../reports/m1_planned_exposure_recovery_20261007_v0.1.0/parameters-SI.csv)
- [Start/status table](../../reports/m1_planned_exposure_recovery_20261007_v0.1.0/attempts.csv)
- [Paired-cost table](../../reports/m1_planned_exposure_recovery_20261007_v0.1.0/paired-costs.csv)
- [Single-execution evidence](../../reports/m1_planned_exposure_recovery_evidence_20261007_v0.1.0/execution-receipt.json)
- [62 scoped checks](../../reports/m1_planned_exposure_recovery_evidence_20261007_v0.1.0/software-checks.json)

The main chain now connects saved CPU forward modelling → exposure planning → executable tasks →
native observations → paired-model recovery → parameter/residual reports. This is an independent
API/CLI/report capability; no recovery button was inserted into the frozen browser.
Next: explicitly execute the remaining0.4 s task at the third velocity point, recover only its new
observations, then combine the three points in a read-only atlas. The twelve completed branches
will not be refitted, and unrelated validation loops will not be added.
