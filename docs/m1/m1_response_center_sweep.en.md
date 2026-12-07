# Response-constraint center offsets: four cases on the same observations

Step141, 2026-10-08. Chinese: [中文](m1_response_center_sweep.zh.md).

## 1. Purpose and research position

Step139 diagnosed a joint compensation direction involving excitation temperature, response tilt
and continuum slope. Step140 implemented a finite-precision response constraint. Its source-aligned
synthetic center0.04 with sigma0.01 reduced temperature RMSE at all six source points, without
removing every error or boundary. This does not establish that arbitrary constraints are reliable.

This step changes only the constraint center: can a strongly stated but biased response constraint
transfer error to temperature and background parameters? No new draws, source spectra or old-case refits.

```mermaid
flowchart LR
    A[Step138 saved observations\n6 sources × 8 draws] --> L[New center0.02\nsigma0.01]
    A --> H[New center0.06\nsigma0.01]
    B[48 saved unconstrained fits] --> R[Four-case paired comparison]
    C[48 saved aligned-center0.04 fits] --> R
    L --> R
    H --> R
    R --> D[Temperature bias / SD / RMSE\nboundary and failure states]
    R --> E[Paired parameter shifts\nseparate objective components]
```

This is a controlled ablation in the existing M1 simulation–inference loop, not an atomic-model
upgrade or completion of the entire annual research plan.

## 2. Cases and unchanged conditions

| Case | Center | sigma_r | New fitting? | Fits |
|---|---:|---:|---|---:|
| Unconstrained | None | None | No, saved reuse | 48 |
| Low-center offset | 0.02 | 0.01 | Yes | 48 |
| Source-aligned reference | 0.04 | 0.01 | No, saved reuse | 48 |
| High-center offset | 0.06 | 0.01 | Yes | 48 |

There are192 displayed fits but96 new fits. All cases share48 observations, not192 independent
draws. The synthetic source response is0.04. Offsets±0.02 are±2 stated standard deviations;
this design does not estimate a real calibration-error distribution or perform a significance test.

Unchanged: observation bytes, original count sigma and mask, exposure0.4 s, wavelength medium,
six-parameter supports, three support-based starts and numerical tolerances. Nominal instrument:
200–1100 nm,4096 pixels,0.10 nm Gaussian ILSF; fitting window650–950 nm,1365 active pixels.
Six source points pair14500/16500/19000 K with9000/11500 m/s, eight existing draws each.
Weights remain development-time known-source-mean weights, not re-estimated during fitting.

Parameters are excitation temperature, total upper-level column scale, line-of-sight Gaussian
velocity standard deviation, source-continuum amplitude, response tilt and continuum slope.
Excitation temperature is not electron temperature; velocity sigma does not automatically identify
thermal broadening or gas temperature. M1 populations, line broadening, instrument transfer and
pixel integration are unchanged.

## 3. Objective and interpretation limits

Each new center minimizes:

$$
\chi^2_{joint}(p;r_{cal})=
\sum_{i\in mask}\left[\frac{\mu_i(p)-y_i}{\sigma_i}\right]^2
+\left[\frac{r-r_{cal}}{0.01}\right]^2.
$$

Response tilt remains free. The same three starts are used, selecting candidates by that center's
joint objective. Spectrum, constraint and joint costs are saved separately. The existing virtual
residual wrapper strips its last element before spectral arrays are saved; it is not a new detector pixel.

A biased center may move solutions along compensation directions, increase spectral cost, or
change boundary behavior. Joint objectives condition on different external information: their
values must not rank center truth, model probabilities or calibration precision. We compare paired
parameters and synthetic errors rather than substitute fit quality for correctness.

Snapshots retain the frozen interface's `synthetic_oracle` lineage tag, while descriptions and
campaign metadata explicitly identify deliberately biased synthetic controls. The tag does not
mean offset centers are exact truth. Both declare no independent measurement and no estimation
from current OES. Center0.04 is known aligned only in this synthetic design. Sigma0.01 is the
absolute uncertainty of a dimensionless tilt parameter, not1% temperature accuracy or independent
1% uncertainty at every wavelength.

## 4. Software and execution management

A new coordinator wraps the frozen constrained fitter. Preview checks source identity and equal
supports, weights, exposure, starts and budgets; only declared centers change. Low center runs
first, high center second. Preparation creates fresh directories with zero scientific calls.
The run claim is single-use: no overwrite, replay or automatic retries.

| New file/interface | Responsibility |
|---|---|
| `infer/m1_response_center_sweep.py` | Two-arm validation, budget, sequencing and sealed provenance/state |
| `workflows/run_response_center_sweep.py` | Preview, prepare, run once and read-only status |
| `infer/m1_response_center_report.py` | Four-case plots and statistics from saved scalars |
| `workflows/render_response_center_sweep.py` | Separate report generation/inspection |
| `configs/infer/ar_i_m1_response_center_sweep_stage141_v0.1.0.yaml` | Overall declaration, saved-reference identity and ceilings |
| Two response snapshots and two recovery configs | Arm centers, identical precision and budgets |

```mermaid
flowchart TD
    P[Read-only validation\nold reference / arms / code pinned] --> Q[Fresh preparation\n48 reused observations / 96 new slots]
    Q --> K[Single-use run claim]
    K --> L[48 low-center fits\n6 preselected CPU endpoints]
    L --> S{Task failed?}
    S -- No --> H[48 high-center fits\n6 preselected CPU endpoints]
    S -- Yes --> U[Later arm not executed\nall declared slots retained]
    H --> F[Seal16 science files\ncounters / child states / hashes]
    U --> F
    F --> R[Separate saved-only report\n0 fits / forwards / array decodes]
```

Each arm uses one backend and one observation-packet load,48 fits×3 starts. Each start has
`max_nfev=120` and400 actual forward-call ceiling, including numerical Jacobians and endpoint
evaluation. Total ceilings:288 starts,115200 optimization forwards and12 selected CPU propagations.
Draw0 at every source is selected before fitting, not picked afterward for favorable agreement.

Task failure stops later arms. Boundary/limited fits are retained and differ from crashes or
interior success. Failed/unexecuted slots remain in declared denominators. Parent counters aggregate
completed children; live child states are checkpoint lower bounds. A temporarily unchanged parent
counter does not imply zero ongoing computation. Full inventories are checked at stable states.

Preparation pins810 sources, including step138 observations/science and the six step140 reference
files. Hashes establish identity, not physical accuracy, measurement independence or quality.
Fit requests do not use saved estimates as starts, other source vectors or scoring targets. Truth
is used after recovery for synthetic scoring; response information is explicitly declared design input.

## 5. Results and delivery

Authoritative outputs: [Chinese results](../../reports/m1_response_center_report_20261008_v0.1.0/results.zh.md),
[English results](../../reports/m1_response_center_report_20261008_v0.1.0/results.en.md),
[receipt](../../reports/m1_response_center_evidence_20261008_v0.1.0/execution-receipt.json).
The campaign ran once:539.251 s overall;245.988 s low arm and248.970 s high arm. Status:
`completed_with_retained_blocks_or_limits`, no task error. Actual optimization forwards15886/115200;
all288 starts optimizer-converged. New fits:96 finite,95 interior and one retained temperature boundary.
Two backends, two original-packet loads; no new noise, source generation, saved unconstrained or aligned refits.

All12 preselected CPU endpoints met unchanged tolerances: relative L2 approximately6.130e-5–7.171e-5,
active maximum relative difference5.801e-4–7.331e-4. The other84 new endpoints were not independently propagated.

| Case | Mean absolute T error / K | Mean T shift from saved0.04 / K | Lower/higher/tied absolute error | Boundaries |
|---|---:|---:|---|---:|
| Saved unconstrained | 562.57 | — | — | 1 |
| New center0.02 | 424.35 | -247.60 | 20/27/1 | 1 |
| Saved center0.04 | 398.76 | 0 | Reference | 1 |
| New center0.06 | 477.72 | +253.68 | 17/31/0 | 0 |

Mean absolute errors increase25.60 and78.96 K versus aligned0.04, but remain below this saved
unconstrained set. This does not show that biased constraints always underperform unconstrained
fits: dispersion reduction and center-induced systematic shifts coexist.

| Source T / K | Source sigma_v / m/s | Unconstrained RMSE / K | 0.02 RMSE / K | 0.04 RMSE / K | 0.06 RMSE / K |
|---:|---:|---:|---:|---:|---:|
| 14500 | 9000 | 612.55 | 308.76 | 364.47 | 497.62 |
| 14500 | 11500 | 442.33 | 349.99 | 319.89 | 372.06 |
| 16500 | 9000 | 928.67 | 604.11 | 608.56 | 707.32 |
| 16500 | 11500 | 505.89 | 362.16 | 457.80 | 646.64 |
| 19000 | 9000 | 916.81 | 504.20 | 539.94 | 740.08 |
| 19000 | 11500 | 829.46 | 832.43 | 622.85 | 520.66 |

Versus0.04, low center reduces all six SDs but only four RMSEs. High center increases all six SDs
yet reduces RMSE at19000 K/11500 m/s. Dispersion and signed bias must be assessed separately;
one favorable metric cannot establish a better center. Each point still has eight existing draws,
without confidence intervals or a center-truth score.

Paired parameter changes have opposite directions: low-center mean r shift-0.01842 and continuum
slope shift+0.01945; high-center shifts+0.01849 and-0.01905. They occur together with temperature
shifts, consistent with prior local compensation diagnostics, not a general mechanism proof for
more complex plasmas or all instrument conditions.

Spectral chi-square changes versus0.04 range-1.868 to+2.268 for low center and-1.693 to+2.427
for high center. Overall spectral costs remain in similar ranges of approximately1268–1515.
Similar fit costs can accompany hundreds of kelvin in paired temperature shifts; fit quality alone
does not establish correct calibration. No probability or significance inference is made.

Low center retains observation13 (14500 K/11500 m/s,draw5) at the original13925.421746 K lower
bound. High center releases it while increasing overall mean absolute error. Boundary release is not
an accuracy validation.

Science:16 files/810 bindings. Report:14 files/830 bindings. Original sources and sealed results
were checked unchanged by execution/report entry points. All three PNGs were reviewed for headers,
legends, units, markers and legibility; no layout regeneration. The creation manifest remains
`rendered_pending_visual_review`; the subsequent review is recorded in a separate receipt.

![Center and mean temperature bias](../../reports/m1_response_center_report_20261008_v0.1.0/temperature-bias-by-center.png)

![Paired parameter shifts](../../reports/m1_response_center_report_20261008_v0.1.0/paired-parameter-shifts.png)

Delivery comprises14 files: three PNG/SVG sets, four CSVs, JSON, bilingual MD and manifest.
CSVs retain192 saved fits,24 source/case summaries,96 new-versus-saved-aligned pairs and separate
objective components. Reporting performs no NPZ decoding, optimization, backend calls or noise
generation. Byte hashing is not array decoding.

Bias is mean signed temperature error; SD uses ddof=1; RMSE combines bias and dispersion. Finite
boundary estimates enter descriptive statistics with their status separately retained. Absolute-error
changes within1e-6 K are numerical ties. Eight-draw SD is not a mean-error bar or confidence interval;
improvement counts are not population probabilities or promised experimental precision. Parameter
shifts are nonlinear paired differences, not causal derivatives or universal sensitivities. CPU checks
test backend agreement, not center correctness.

## 6. Debugging and verification scope

Five unique focused software contracts ultimately passed: three coordinator contracts cover
zero-call preparation, counting only new arms, no replay and stopping after first-arm failure;
two saved-scalar report contracts cover zero scientific calls/array decoding and paired statistics.
Initial coordinator tests exposed reuse of the child's state filename. The new coordinator's own
checkpoint fixed it; all three then passed in99.88 s. A report fixture mixed joint-cost fields into
the unconstrained case. Reporting now explicitly leaves its constraint/joint costs empty; the saved
report contract passed, and the repaired scalar contract passed in4.46 s.

Coordinator/workflow strict typing passed; report/workflow strict typing passed; Ruff passed on
five new code/test files. Only focused contracts ran, not repeated whole-suite validation. Software
fixtures are not plasma-accuracy evidence. Frozen kernels, old science directories, supports and
tolerances were not changed. The existing Python-location warning remains but commands succeed;
no installs or system changes. Science runs once; layout review does not trigger refits or CPU replays.

## 7. Status interface and next decision

```powershell
.venv/Scripts/python.exe -X utf8 -m workflows.run_response_center_sweep status reports/m1_response_center_sweep_20261008_v0.1.0
```

Mainline: independent local platform → simulation/inference loop → finite batch → noisy robustness
→ local coupling diagnostics → finite-precision response constraints → center-offset comparison.
Next, retain offset centers0.02/0.06 and relax sigma_r from0.01 to0.03, reusing the strong-constraint
results and the same48 observations. Test the trade-off between reduced center-induced shifts
and increased dispersion. Only two weak-constraint arms would be new, with budgets/directories
declared beforehand; this next step has not run. Relaxation is not presumed beneficial, and repeated
checks are not a substitute for a new question. The report is delivered by offline links, not yet
registered on the platform homepage.
