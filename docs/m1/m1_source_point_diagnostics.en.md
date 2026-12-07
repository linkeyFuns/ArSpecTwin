# Local identifiability at six source points

Step 139, 2026-10-08. Chinese: [中文](m1_source_point_diagnostics.zh.md).

## 1. Question and scope

The previous cohort has 48 new noisy observations, matching-model temperature sample SDs of
357–967 K, and one draw reaching the temperature lower bound in both models. Instead of more
random draws, inspect whether temperature-induced spectral changes can be approximately absorbed
by column density, width, background or response changes at the same six synthetic source points.

Use the source-matching constant-velocity model, original 4096 pixels, 650–950 nm fit interval,
saved sigma/mask, 0.4 s exposure and supports. Diagnostics are at source parameters, not at the
48 noisy endpoints; they describe local structure, not the cause of every estimate or global
uniqueness. No model, support, old noise task or experimental interface is changed.

```mermaid
flowchart LR
    A[Sealed step138 source\nSix source points and admitted off references] --> B[Reuse packet\nsigma, mask, geometry, exposure]
    B --> C[Frozen fast forward\nTwo-step support Jacobian]
    C --> D[Step stability and saved CPU baseline check]
    D --> E[Tangent cosines and SVD]
    D --> F[Temperature tangent\nRemove nuisance compensation]
    F --> G[Exact response/background constraint cases]
    F --> H[Disjoint nearest-line windows and complement]
    E --> I[Independent sealed output and bilingual figures]
    G --> I
    H --> I
```

## 2. Coordinates, derivatives and budget

The order is `[T_exc, N_upper, sigma_v, B, r, b]`. The first four positive parameters use
log-normalized original supports; the two shape parameters use linear supports:

$$q_j=\frac{\ln(p_j/p_{j,lo})}{\ln(p_{j,hi}/p_{j,lo})}\quad(j=0,1,2,3),
\qquad q_j=\frac{p_j-p_{j,lo}}{p_{j,hi}-p_{j,lo}}\quad(j=4,5).$$

On the saved fit mask, use fixed saved sigma to construct
$J_{ij}=(1/\sigma_i)\partial\mu_i/\partial q_j$. Weights match the existing fitter; no variance
re-estimation or parameter-dependent variance derivative is introduced. This is the local geometry
of fixed-weight least squares, not all Fisher information from a full Poisson likelihood.

Declared support steps are 0.001 and 0.0005. Reuse bound-aware second-order central/one-sided
stencils within supports. Per point: one baseline plus two steps × six parameters × two perturbations,
or 25 predictions. Six points: 150 fast forwards, one backend, three source packet decodes. The
backend reuses saved continuum corners without CPU reintegration. Optimizer, CPU, noise and
training calls are zero.

Every column's relative two-step norm change must be ≤0.01, and the baseline fast spectrum must
match the saved CPU mean within the original tolerances. Failed/unstable points remain in the
declared denominator. No automatic step reduction, tolerance relaxation, point replacement or replay.

## 3. Coupling diagnostics

Column cosine measures similarity of weighted spectral change directions. Near ±1 indicates
nearly parallel local directions; it is not a posterior parameter correlation or global proof.

For `J=U diag(s) Vᵀ`, singular values are descending. Rank uses `s_k > 1e-10 s_0`; the smallest
right singular vector is a representative weak change combination. SVD and condition numbers
depend on coordinate scaling and the declared supports. See the convention in
[NumPy's SVD documentation](https://numpy.org/doc/stable/reference/generated/numpy.linalg.svd.html)
and the local linear approximation caveat in
[SciPy's curve_fit documentation](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.curve_fit.html).
These support numerical concepts, not validation of the plasma model.

## 4. Temperature compensation and ideal constraint cases

Let `t=J[:,0]`; nuisance columns form `J_n`. Normalize nonzero nuisance columns, obtain an
orthonormal column-space basis `Q_n` by SVD, and compute

$$t_\perp=t-Q_n(Q_n^Tt),\qquad f_{norm}=\frac{\|t_\perp\|}{\|t\|},
\qquad f_{energy}=f_{norm}^2.$$

Retained energy is a local fixed-weight information-geometric fraction, not relative accuracy,
success rate, probability or confidence level. All cases use the same point and Jacobian.

| Case | Parameters allowed to compensate temperature |
|---|---|
| All free | N_upper, sigma_v, B, r, b |
| Response fixed | N_upper, sigma_v, B, b |
| Background fixed | N_upper, sigma_v, r; both B and b fixed |
| Response/background fixed | N_upper, sigma_v |

Fixed means a perfectly accurate independent constraint, not an implemented calibration. This
is an optimistic same-point local benefit. Finite-precision constraints and nonlinear noisy
recovery require a separate follow-up.

## 5. Spectral-region attribution

Assign each active pixel within 1.0 nm of a selected line center to the nearest center. Overlaps
are not counted twice; ties use the first original line. Other active pixels form the complement.
Sum squared components of the all-free projected temperature tangent per region. Pixel counts
sum to the fit count; energy shares sum to one when total energy is nonzero.

This partitions pixels, not physical photons. Neighboring lines, convolution, continuum and
nuisance projection can all affect a region. Shares are not independent per-line Fisher measurements
or validation of a new line selection.

## 6. Software and checks

- `identifiability/m1_source_point_diagnostics.py`: array-free preparation, one-shot execution,
  counters and failure retention; existing bounded_jacobians, step_check, matrix_diagnostics and
  the frozen constant-velocity forward are reused.
- `identifiability/m1_source_point_diagnostics_report.py`: saved scalars only, three PNG/SVG sets,
  five CSVs, JSON and bilingual Markdown; zero report forwards or array decodes.
- Two workflows expose preview/prepare/run/status and independent report rendering.

Six unique focused contracts pass in the final aggregate. Initial run: five passed, one failed
because a 32-pixel stub retained 300 counts at 0.1 s instead of scaling to selected 0.4 s. After
fixing the fixture, that case (including saved-only reporting) passes separately. No science kernel
or tolerance changed. Coverage includes analytic projection, norm/energy distinction, rank deficiency,
region denominators, array-free preparation, budgets, drift, no replay, weight/mask reuse, retained
failure/not-executed rows and zero-science reporting. Stubs are not physical accuracy evidence.
Strict typing of four new code files and Ruff pass.

Sources, configuration, modules, input, state and complete inventories are sealed. No resume or
overwrite. Reports and later visual-review evidence are separate from sealed science.

## 7. Actual execution results

One execution reaches `completed`; all six points are `accepted`. Actuals: 150/150 fast forwards,
1/1 backend, 3/3 source packet decodes; duration 21.258 s. There are zero fitting, noise or CPU
calls. Each point uses 25 predictions and 1,365 fit pixels. Maximum relative two-step column
change is approximately 2.4023×10⁻⁷, below 0.01. Saved-CPU baseline relative L2 is
6.176×10⁻⁵–7.088×10⁻⁵; active maximum relative differences are approximately
5.895×10⁻⁴–7.207×10⁻⁴, within original tolerances. Baseline agreement is not a CPU derivative
check: Jacobians come from the fast operator, without separately calculating CPU Jacobians.

| Source T / K | Source sigma_v / m/s | Rank | Condition | All-free energy / % | Response fixed / % | Background fixed / % | Both fixed / % |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 14,500 | 9,000 | 6 | 99.544 | 43.626 | 99.870 | 98.035 | 99.902 |
| 14,500 | 11,500 | 6 | 99.560 | 43.639 | 99.868 | 98.029 | 99.901 |
| 16,500 | 9,000 | 6 | 102.307 | 44.137 | 99.867 | 98.053 | 99.899 |
| 16,500 | 11,500 | 6 | 102.323 | 44.149 | 99.865 | 98.046 | 99.897 |
| 19,000 | 9,000 | 6 | 106.452 | 44.623 | 99.864 | 98.069 | 99.895 |
| 19,000 | 11,500 | 6 | 106.466 | 44.636 | 99.861 | 98.062 | 99.893 |

This is not a claim that six parameters are unidentifiable: all points have numerical rank six
at the declared threshold, but have weaker joint directions. In support coordinates, the weakest
vector is dominated by temperature (about 0.473–0.599), response tilt (0.708–0.778) and background
slope (−0.410 to −0.372), with smaller other components. These are neither physical-unit changes
nor probabilities. Temperature/column-density tangent cosine is only about 0.031–0.032, and
temperature/response cosine approximately −0.10. Pairwise heatmaps alone miss joint compensation;
projection and SVD provide complementary information.

Define `L_T = T_source × ln(T_hi/T_lo) / ||t_perp||`: the local temperature increment giving unit
weighted spectral-change norm with optimal linear nuisance compensation. It is not a measured
sample SD or confidence interval.

| Source T / K | Source sigma_v / m/s | All-free L_T / K | Ideal response-fixed L_T / K |
|---:|---:|---:|---:|
| 14,500 | 9,000 | 482.7 | 319.0 |
| 14,500 | 11,500 | 482.8 | 319.1 |
| 16,500 | 9,000 | 619.9 | 412.1 |
| 16,500 | 11,500 | 620.0 | 412.2 |
| 19,000 | 9,000 | 815.6 | 545.2 |
| 19,000 | 11,500 | 815.7 | 545.4 |

Even ideal response fixing leaves a 319–545 K scale, not zero noise sensitivity. Its ratio to the
all-free scale is approximately 0.661–0.669, a locally predicted benefit to test in the next cohort
comparison. The 14,500 K point is only about 575 K above its support lower bound, comparable to
the local scale. Preserve boundary statuses rather than enlarging supports for cleaner plots.

For all-free projected temperature energy, the 826.452 nm window carries about 33.90–34.26%,
and 750.387 nm about 29.47–30.00%: combined approximately 63.6–63.9%. The 794.818 and 811.531 nm
windows each carry approximately 11.5–11.9%. All 13 regions (12 windows plus complement) sum to
1,365 pixels and unit energy share within floating-point precision. This is conditional on the
current model, point, weights and window rule, not justification to discard other lines or claim
a universally optimal line set.

Science contains five sealed files and 796 source bindings verified at termination, including all
11 step138 science files and all 82 old batch files; neither old task was rerun or modified.
The final independent report v0.1.1 has 15 files: three figure sets, five CSVs, JSON, bilingual MD
and manifest; zero new science or array decoding. All three final PNGs are legible. Draft v0.1.0
is retained after its bar-chart legend obscured bar tops. v0.1.1 fixes only legend layout and adds
the CSV helper source pin, without repeating 150 forwards. The draft is not a current-source
delivery. Creation-time pending-review status remains sealed; later review is separately receipted.

[English results](../../reports/m1_source_point_diagnostics_report_20261008_v0.1.1/results.en.md),
[Chinese results](../../reports/m1_source_point_diagnostics_report_20261008_v0.1.1/results.zh.md),
[execution receipt](../../reports/m1_source_point_diagnostics_evidence_20261008_v0.1.0/execution-receipt.json).
Reports are independent offline outputs, not yet registered on the step137 platform homepage.

![Weighted parameter tangent cosines](../../reports/m1_source_point_diagnostics_report_20261008_v0.1.1/parameter-coupling.png)

![Temperature energy retained under ideal same-point constraints](../../reports/m1_source_point_diagnostics_report_20261008_v0.1.1/temperature-information.png)

![Regional attribution of projected temperature signal](../../reports/m1_source_point_diagnostics_report_20261008_v0.1.1/line-region-information.png)

## 8. Entry and next work

[Configuration](../../configs/identifiability/ar_i_m1_source_point_diagnostics_stage139_v0.1.0.yaml).

```powershell
.venv/Scripts/python.exe -X utf8 -m workflows.run_source_point_diagnostics status reports/m1_source_point_diagnostics_20261008_v0.1.0
```

Next, prioritize an independent-response-constraint recovery interface with explicit value, precision,
provenance and synthetic-oracle status. Use the same 48 saved noisy observations for matching-model
paired recovery and compare errors/dispersion/boundary counts with saved unconstrained results.
Do not redraw noise, refit the old baseline or mix differing cost functions. This has not run and
needs a new declared budget/output. Finite calibration precision cannot be inferred from ideal fixing.
