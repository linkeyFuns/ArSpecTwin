# Precision ablation of biased response constraints

Step142, 2026-10-08. Chinese: [中文](m1_response_precision_sweep.zh.md).

## 1. Research question

Step141 shifted the synthetic response center from its known0.04 value to0.02 or0.06 at sigma_r=0.01,
using the same48 saved noisy observations. Mean temperature shifts versus saved aligned results
were-247.60/+253.68 K. Overall absolute errors increased, but not every source point deteriorated,
and spectral fit costs remained similar. Center and strength therefore need explicit management;
convergence or a close spectral fit does not establish correct parameters.

This step retains both biased centers and relaxes declared sigma_r from0.01 to0.03. Test how
center-induced shifts and dispersion change together. The OES does not estimate calibration
precision here, and neither weaker-is-better nor strong-is-harmful is assumed.

```mermaid
flowchart LR
    A[Same48 saved observations\noriginal weights / exposure / supports] --> L[New center0.02\nsigma0.03]
    A --> H[New center0.06\nsigma0.03]
    S[Four saved cases\nunconstrained / aligned0.04\ntwo biased sigma0.01 cases] --> R[Six-case saved-only report]
    L --> R
    H --> R
    R --> P[Weak minus same-center strong\n96 pairs]
    R --> Q[Weak minus saved aligned\n96 pairs]
    P --> D[Systematic shifts / SD / RMSE\nretained boundaries and failures]
    Q --> D
```

## 2. Ablation and physical meaning

| Case | Response center | Declared sigma_r | This step |
|---|---:|---:|---|
| Unconstrained | None | None | Reuse48 saved fits |
| Source-aligned reference | 0.04 | 0.01 | Reuse48 saved fits |
| Low-center strong | 0.02 | 0.01 | Reuse48 saved fits |
| Low-center weak | 0.02 | 0.03 | New48 fits |
| High-center strong | 0.06 | 0.01 | Reuse48 saved fits |
| High-center weak | 0.06 | 0.03 | New48 fits |

There are288 displayed fits, only96 new, sharing48 observations rather than288 independent draws.
Center offsets remain±0.02. Sigma0.03 is a preselected ablation scale, not measured uncertainty,
post-fit standard error or3% uncertainty at every wavelength. It is an absolute dimensionless tilt
standard deviation, not3% temperature precision.

$$
\chi^2_{joint}(p;r_{cal},\sigma_r)=
\sum_{i\in mask}\left[\frac{\mu_i(p)-y_i}{\sigma_i}\right]^2
+\left[\frac{r-r_{cal}}{\sigma_r}\right]^2.
$$

For fixed response displacement, tripling sigma reduces the quadratic constraint weight to1/9.
Response tilt remains fitted, not fixed. Weakening may reduce wrong-center influence and may also
release temperature/response/continuum-slope compensation, increasing noise-driven dispersion.
The weight ratio alone cannot predict the resulting error change.

Spectral weights are fixed known-source-mean development weights, not a full Poisson likelihood.
Different sigmas represent different information. All normalization terms needed for comparing
information models are not retained; joint costs must not estimate true sigma, model probability
or calibration truth. Candidates within each case use its joint cost; spectrum, constraint and joint
components are separate. Pulls use each case's actual sigma, not a copied0.01 denominator.

Weak-versus-saved-aligned comparisons change both center and precision, so do not isolate net
center effects. No center0.04/sigma0.03 case was added. To assess center dependence, compute
`T_hat(0.06)-T_hat(0.02)` for each observation within each sigma, then compare those finite contrasts
at0.01 and0.03. Four-case pairing avoids mixing precisions within a center contrast, but is not a
local derivative, accuracy score or population sensitivity.

The existing six-parameter M1 model is unchanged: excitation temperature, total upper-level column
scale, line-of-sight Gaussian velocity sigma, source-continuum amplitude, response tilt and continuum
slope. Excitation temperature is not electron temperature; velocity sigma does not automatically
identify thermal Doppler broadening or gas temperature. No populations, line physics, instrument
transfer or pixel-integration upgrade is made.

Instrument/data remain nominal200–1100 nm,4096 pixels,0.10 nm Gaussian ILSF,650–950 nm fitting
window with1365 active pixels and0.4 s exposure. Six source points pair14500/16500/19000 K with
9000/11500 m/s, eight existing draws each. Original bytes, count sigma/mask, wavelength medium,
supports and three starts are unchanged.

## 3. Modular implementation and provenance

The new precision coordinator reads the sealed step141 four-case result and checks each weak
case against its same-center strong declaration. Only a declared precision relaxation is allowed;
unexpected changes in center/order, supports, context, weights, exposure, budget, tolerances or
source identity are rejected before new output allocation.

Execution directly reuses the frozen two-arm protocol and constrained fitter, without editing or
copying the old execution kernel. New INPUTS seal the strong saved result and weak declarations;
unconstrained/aligned references retain identity. Shared protocol filenames remain `center-sweep.*`;
the precision-specific directory and sweep_id distinguish the study, not filenames alone.

| Module/config | Role |
|---|---|
| `infer/m1_response_precision_sweep.py` | Precision-only validation, provenance and zero-call preparation |
| `workflows/run_response_precision_sweep.py` | Preview, prepare, run once, read-only status |
| Frozen `m1_response_center_sweep` | Arm dispatch, ceilings, accounting, failure stop and sealing |
| Frozen `m1_response_constraint_recovery` | Native six-parameter multi-start recovery and selected CPU checks |
| `infer/m1_response_precision_report.py` | Six-case scalar summaries, correct pull sigmas and two comparator types |
| `workflows/render_response_precision_sweep.py` | Separate report-generation entry |
| Campaign/two fit configs/two snapshots | Fixed centers, declared0.03 sigma, old identities and complete budget |

```mermaid
flowchart TD
    A[Check strong-case identity\ncenters unchanged] --> B[Fresh preparation\n0 decodes / science calls]
    B --> C[Single-use claim\nno overwrite / replay / automatic retry]
    C --> L[Low-center weak\n48 fits × 3 starts]
    L --> Q{Task failed?}
    Q -- No --> H[High-center weak\n48 fits × 3 starts]
    Q -- Yes --> U[Later arm untouched\nall declared slots retained]
    H --> S[Seal new science\ncounters / child states / inventory]
    U --> S
    S --> R[Saved-scalar reporting\n0 fitting / forwards / decodes]
    R --> F[Six-case figures\nseparate review receipt]
```

Total ceilings: two backends, two original-packet loads,288 starts,115200 actual optimization forwards
and12 selected CPU propagations. Each start has `max_nfev=120`,400 forward-call ceiling including
numerical Jacobians and endpoint evaluation. Source draw0 endpoints are selected beforehand,
not picked afterward; no independent checks are claimed for other endpoints.

Task failure stops later arms. Boundary/limited fits remain distinct from interior success; failed
and unexecuted slots remain in denominators. Parent counters aggregate completed children;
live child states are completed-slot checkpoint lower bounds. Complete inventory verification is
at stable states. Byte hashing is not array decoding or repeated forward validation.

Snapshots explicitly declare biased synthetic controls, no independent measurement and no center
estimated from current OES. The frozen `synthetic_oracle` tag denotes design lineage, not exact
offset centers. Hashes establish identity, not physics, independence or calibration quality.
Requests do not use old estimates as starts, other source vectors or scoring targets; truth is used
after recovery for synthetic scoring. Response design information is explicitly allowed input.

## 4. Actual results and delivery

The campaign ran once:548.526 s overall,248.855 s low and254.468 s high. Status:
`completed_with_retained_blocks_or_limits`, no task error. Actual forwards16206/115200, all288
starts optimizer-converged. New96 finite fits:94 interior and two retained temperature boundaries.
Two backends/two original-packet loads; zero new noise, source generation, old-case refits or training.

All12 selected CPU endpoints met unchanged tolerances: relative L2~6.130e-5–7.170e-5, active
maximum~5.802e-4–7.331e-4. Other84 new endpoints were not independently propagated. Agreement
does not validate precision relaxation or center correctness.

| Center | sigma_r | Mean absolute T error / K | Mean signed error / K | Boundaries |
|---|---:|---:|---:|---:|
| Saved unconstrained | None | 562.57 | 190.80 | 1 |
| Saved aligned0.04 | 0.01 | 398.76 | 53.67 | 1 |
| Saved strong0.02 | 0.01 | 424.35 | -193.94 | 1 |
| New weak0.02 | 0.03 | 437.76 | -53.98 | 1 |
| Saved strong0.06 | 0.01 | 477.72 | 307.34 | 0 |
| New weak0.06 | 0.03 | 487.91 | 259.02 | 1 |

Versus same-center strong fits, low weak shifts mean T+139.96 K and raises mean absolute error
13.40 K;25 lower/22 higher/one tied absolute error. High weak shifts-48.32 K and raises mean
absolute error10.19 K;23 lower/25 higher/no ties. Absolute pooled signed means decrease, but mean
absolute errors do not improve. Pooled signed means permit inter-source cancellation and cannot
replace source-level biases.

Each weak arm increases SD at five of six points, decreasing it only at16500 K/11500 m/s. Low
weak reduces two RMSEs and increases four; high weak reduces one and increases five. Reduced
center dependence coexists with increased dispersion at most sources; a smaller pooled bias does
not establish better recovery.

| Source T / K | sigma_v / m/s | Low weak RMSE / K | Weak-minus-strong RMSE / K | High weak RMSE / K | Weak-minus-strong RMSE / K |
|---:|---:|---:|---:|---:|---:|
| 14500 | 9000 | 358.77 | +50.00 | 523.17 | +25.55 |
| 14500 | 11500 | 367.60 | +17.62 | 376.23 | +4.16 |
| 16500 | 9000 | 675.77 | +71.67 | 755.99 | +48.68 |
| 16500 | 11500 | 342.52 | -19.64 | 565.18 | -81.46 |
| 19000 | 9000 | 547.60 | +43.40 | 765.32 | +25.24 |
| 19000 | 11500 | 794.23 | -38.21 | 610.23 | +89.57 |

All48 four-case center-contrast pairs are finite. Mean `T_hat(0.06)-T_hat(0.02)` changes from
501.28 K strong to313.00 K weak,37.56% smaller in absolute mean contrast. All six source-level
mean contrasts shrink. This is a finite comparison at two centers/precisions under original supports,
not population sensitivity,37.56% temperature-accuracy gain or a continuous derivative. It needs
no new aligned0.04/sigma0.03 fit, but provides no recovery errors for that uncomputed case.

Both new boundaries are observation13 (14500 K/11500 m/s,draw5), T=13925.421746 K. Low keeps
the boundary; high goes from zero strong boundaries to one weak boundary. No support expansion
or rerun removed it. Synthetic scoring does not change instrument/default precision or establish
either0.03 or0.01 as universally best.

Science16files/833bindings; report16files/854bindings. Step138–141 bound files/results were
checked unchanged by execution/report entry points. Three PNGs were reviewed for headers, legends,
units, precision/center labels and boundaries; no layout regeneration. The creation manifest remains
`rendered_pending_visual_review`; subsequent review is a separate receipt.

[Chinese results](../../reports/m1_response_precision_report_20261008_v0.1.0/results.zh.md) /
[English results](../../reports/m1_response_precision_report_20261008_v0.1.0/results.en.md) /
[receipt](../../reports/m1_response_precision_evidence_20261008_v0.1.0/execution-receipt.json).

Delivery: three PNG/SVG sets, six CSVs, JSON, bilingual MD and manifest,16 files. CSVs retain288
fits,36 source/case statistics,192 explicitly referenced pair differences, objective components and
12 source-level precision changes. The192 pairs reuse96 new fits against two references, not192 new fits.
The sixth CSV retains48 four-case within-precision center contrasts, including boundaries/missing states.

![Same-precision center contrasts](../../reports/m1_response_precision_report_20261008_v0.1.0/precision-temperature-shifts.png)

![Six-case dispersion and RMSE](../../reports/m1_response_precision_report_20261008_v0.1.0/six-case-temperature-statistics.png)

Reporting consumes saved scalars: no NPZ decoding, backend construction, fitting or noise sampling.
First-figure segments connect two tested precisions only, not continuous sensitivities or guarantees
at intermediate sigmas. Bias is mean signed error; SD uses ddof=1, not mean-error bars or CIs;
RMSE includes bias and dispersion. Finite boundaries enter descriptive statistics with explicit
status. Changes within1e-6 K are numerical ties. Eight-draw counts/statistics are not population
probabilities or experimental precision promises. Parameter shifts are nonlinear solution differences,
not causal derivatives. CPU passes establish selected backend agreement, not correct centers/precision.

## 5. Debugging and verification

Four unique focused contracts passed once: coordinator two in102.42 s; saved-scalar report/statistics
two in72.78 s. Covered zero-decode preparation, new-only accounting, no replay, strong files unchanged,
rejection of changed centers/unrelaxed precision, zero-science six-case reports, correct0.03 pull
denominator, distinct comparator types and retained finite boundaries/missing slots. Strict typing
passed for four new code files; Ruff passed for five new code/test files. No whole-suite reruns.
After adding within-precision center contrasts and their figure, one scalar contract was extended
with known60→30 K /50% contraction assertions and checked once (one pass,4.39 s); no actual refits.
The initial saved-report contract covered the15-file version before center-contrast CSV. The final
16-file report was accepted through actual saved-scalar rendering/inventory checks and three-figure
review; a repeat of the entire report software contract is not claimed.

Initial actual-config validation rejected a missing high-center `center_offset` before task allocation
or science. After repair, preparation proceeded; actual science remains one run. Report strict typing
required explicit container annotations and helper import, repaired before rendering. Frozen kernels,
supports and scientific tolerances were unchanged. The existing Python-location warning remains
with successful commands; no packages or system settings changed. Fixtures are not plasma-accuracy evidence.

## 6. Status and mainline

```powershell
.venv/Scripts/python.exe -X utf8 -m workflows.run_response_precision_sweep status reports/m1_response_precision_sweep_20261008_v0.1.0
```

Mainline: independent local platform → simulation/inference loop → finite batch → noisy robustness
→ local coupling → finite-precision constraints → center-bias comparison → precision relaxation.
Next, add a read-only research-results overview integrating step138–142 robustness, local diagnostics,
response constraints, center offsets and precision relaxation into unified navigation/view/download.
Existing SavedComparison recognizes only the old batch schema: new directories cannot simply be
inserted into that registration. Add an independent adapter and versioned registration while retaining
frozen science/platform sources. Browsing must not fit, forward-evaluate, decode arrays or redraw
reports. This next step has not run; current reports remain direct links, not platform-homepage registrations.
