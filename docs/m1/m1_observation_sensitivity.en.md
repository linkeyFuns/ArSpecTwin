# Local sensitivity and parameter compensation in native observations

Updated: 2026-10-04. Concise execution log, step 93.

[中文版本](m1_observation_sensitivity.zh.md) · [Multi-instrument tasks and comparison](m1_multi_observation_workbench.en.md) · [Execution log](../notes/execution_log.en.md)

## 1. Purpose and executed scope

The previous step delivered fits on three independent native detector grids. This step asks
which parameter changes leave distinguishable spectral signatures near those saved fits,
and which can be compensated by other parameters. Optimizer completion does not answer
this question, nor does this analysis measure parameter truth error.

Three existing observations and six existing fitted points were analyzed. There were 126 new
fast predictions from saved bases, zero new full-CPU instrument propagations, zero research
optimizer attempts and zero noise draws. Numerical reporting and the original figures took
4.729 s; explanatory documents and the separate presentation figure are outside that timing.
No refitting, bound expansion or parameter truth access occurred. These calculations do run
on the local CPU: zero CPU propagation means no repetition of the full instrument chain.

```mermaid
flowchart TB
  R[Step 92: frozen three-instrument fits and sources] --> H[Check packet, basis and result hashes]
  H --> Q[Declared support coordinates: four log, two linear]
  Q --> D[Two fixed steps: central or inward boundary differences]
  D --> C{Derivative step check}
  C -->|consistent| J[Native Jacobian weighted by saved sigma]
  C -->|unstable or failed| F[Retain statuses, trial points and failure slots]
  J --> S[SVD, column cosines and retained directions]
  J --> B[Same-point ablation, inward slope and feasible interval]
  S --> O[Independent manifest, NPZ, bilingual reports and figures]
  B --> O
```

## 2. Inputs and physical interpretation

The observations are slots 79 / 45 / 113 for resolution-2048 / sampling-4096 / narrow-8192.
They share one frozen physical group and the validation split, with exposure
0.07326833612039603 s. Their native pixel counts remain 2048 / 4096 / 8192; fitting masks
select 683 / 1365 / 8192 pixels. There is no cross-grid interpolation and no claim of three
independent physical conditions.

| Symbol | Public API name | SI unit and meaning |
|---|---|---|
| (T_{\rm exc}) | `excitation_temperature_K` | K; excitation temperature in the adopted upper-state population parameterization, not electron temperature |
| (N_{\rm upper}) | `total_upper_column_density_m2` | m⁻²; adopted upper-state column scale, not electron density |
| (\sigma) | `intrinsic_gaussian_sigma_m` | m; intrinsic Gaussian standard deviation, not instrument ILSF FWHM |
| (B) | `source_background_amplitude_W_m2_sr_m` | W m⁻² sr⁻¹ m⁻¹; source-side continuum amplitude |
| (r) | `response_tilt_fraction` | dimensionless; declared response-tilt parameter |
| (b) | `background_slope_fraction` | dimensionless; declared background-slope parameter |

The physical model, NIST ASD 5.12 snapshot, line selection and instrument configurations
remain frozen. No physical process or atomic, cross-section, calibration or experimental data
was added. The admitted fast model uses the existing analytic line response and four saved
continuum corners. Its upstream CPU checks cover declared probes, not every point throughout
the continuous parameter support.

## 3. Numerical construction

### 3.1 Dimensionless support coordinates

Mixed physical units would make a raw Jacobian condition number sensitive to unit choice.
The original task bounds (l_j,u_j) provide a declared, result-independent scale:

\[
q_j=\frac{\ln(p_j/l_j)}{\ln(u_j/l_j)},\quad j=1,\ldots,4;
\qquad q_j=\frac{p_j-l_j}{u_j-l_j},\quad j=5,6.
\]

All evaluations must satisfy (0\le q_j\le1). Logarithms act on dimensionless ratios;
physical inputs and outputs remain SI. A change of 0.001 in support coordinates does not
represent a uniform 0.1% change or a common absolute SI change. Conditions, direction
coefficients and retained norms below are conditional on this scaling.

### 3.2 Fixed weights and fixed native masks

For expected counts (\mu_i(q)), saved observations (y_i) and saved standard deviations (s_i),

\[
\epsilon_i=\frac{\mu_i-y_i}{s_i},\qquad
J_{ij}=\frac{1}{s_i}\frac{\partial\mu_i}{\partial q_j},\qquad
\chi^2=\sum_{i\in\mathcal M}\epsilon_i^2.
\]

No noise is drawn and sigma is not recomputed as predictions change. The fixed mask
\(\mathcal M\) intersects observation usability and declared fitting geometry. Excluded native
slots remain in full arrays, with NaN derivative entries; masked rows alone enter matrix
operations. Invalid selected weights or predictions cause explicit failure, not extra deletion.

### 3.3 Bound-aware second-order differences

The configuration was fixed before execution at (h=10^{-3},5\times10^{-4}). Interior coordinates use

\[
D_h\mu=\frac{\mu(q+h e_j)-\mu(q-h e_j)}{2h}.
\]

Near an upper bound, an infeasible central stencil is replaced by

\[
D_h\mu=\frac{3\mu(q)-4\mu(q-h e_j)+\mu(q-2h e_j)}{2h}.
\]

Lower bounds use the corresponding forward stencil. Parameters are never evaluated outside
support and then clipped. Both response-tilt stencils at the narrow joint fit are backward;
all other derivatives in this execution use central stencils.

Each column's coarse/fine relative L2 change uses the larger of its fine norm and (10^{-12})
as denominator. The predeclared tolerance is (10^{-3}). All six matrices passed, with maximum
change (2.4022671\times10^{-7}). This is fast-model step consistency, not CPU derivative validation.

## 4. Figures, SVD and compensation metrics

![Local singular values and representative weak directions](../../reports/m1_observation_sensitivity_20261004_v0.1.0/local-sensitivity-summary.png)

Blue curves are joint six-parameter matrices. Purple curves belong to the existing fixed-shape
fits at different points. Dashed grey curves remove the two shape columns at the SAME joint
point, keeping that point's estimated shape values. These are distinct ablations. Right panels
show one unit weakest direction in support coordinates.

The standard decomposition (J=U\,\mathrm{diag}(s_k)V^T) orders singular values from largest to
smallest; the smallest mode gives the weakest local linear response. See the
[official NumPy SVD definition](https://numpy.org/doc/stable/reference/generated/numpy.linalg.svd.html).
A direction's overall sign is arbitrary; degeneracy permits alternative bases. Numerical rank
uses (s_k>10^{-8}s_1), and condition is (s_1/s_K). Rank-deficient conditions are null rather
than finite uncertainty estimates obtained through a pseudoinverse.

| Instrument | Joint rank | Joint condition | Four free / same joint point | Existing fixed-fit condition | Joint minimum singular value |
|---|---:|---:|---:|---:|---:|
| resolution-2048 | 6/6 | 138.957 | 119.147 | 121.198 | 2.37229 |
| sampling-4096 | 6/6 | 143.467 | 66.0686 | 60.9163 | 2.23769 |
| narrow-8192 | 6/6 | 108.408 | 47.1326 | 41.2615 | 2.23321 |

All six matrices have full numerical rank at their respective dimensions. This does not establish
acceptable practical uncertainty. Removing shape freedom at the same point lowers condition,
showing its participation in weak combinations; fixing shapes incorrectly can still introduce
bias. These examples cannot rank general instrument accuracy.

![Saved derivative-column cosines](../../reports/m1_observation_sensitivity_visuals_20261004_v0.1.0/spectral-signature-cosines.png)

The heatmap is (c_{jk}=J_j^T J_k/(\|J_j\|\|J_k\|)): near +1 indicates similar signatures for
same-sign perturbations, near −1 opposite signatures. Zero columns have undefined, null
cosines. This is not an estimated parameter correlation matrix. The legible figure is stored
separately; frozen numerical outputs and original images were not modified.

For multi-parameter compensation, each column is projected onto the span of other nonzero
columns. The saved ratio is \(\|(I-P_{-j})J_j\|/\|J_j\|\). A small ratio means other local
linear directions cover much of that signature. It is a norm fraction, not an information
percentage, prediction accuracy or confidence level.

| Instrument | (r,b) column cosine | Retained (r) norm fraction | Retained (b) norm fraction | Intrinsic-width column norm |
|---|---:|---:|---:|---:|
| resolution-2048 | 0.90813 | 0.08274 | 0.08831 | 2.74483 |
| sampling-4096 | 0.89843 | 0.08499 | 0.09322 | 15.71142 |
| narrow-8192 | 0.83616 | 0.10350 | 0.12214 | 36.30292 |

All three joint weakest directions mainly combine excitation temperature, response tilt and
background slope; the 2048 direction also has a visible intrinsic-width contribution.
The direct temperature/tilt cosine is small, yet compensation involving multiple columns
still creates a weak mode. Pairwise heatmaps alone therefore miss part of the geometry.
These statements are local to the fitted points, fixed weights and declared model.

## 5. Boundary interpretation

| Instrument | Joint weak coefficients: (T_{\rm exc},r,b) | Feasible (t) for (q+t v\in[0,1]^6) |
|---|---|---|
| resolution-2048 | 0.55001 / 0.70748 / −0.40030 | [−0.67032, 0.65619] |
| sampling-4096 | 0.63143 / 0.68892 / −0.35277 | [−1.10806, 0.00535564] |
| narrow-8192 | 0.59445 / 0.72223 / −0.35025 | [−1.26830, 9.41235e−13] |

These intervals only enforce the parameter box. They do not guarantee linear behavior
throughout the interval and are not confidence intervals. The 4096 joint temperature coordinate
is 0.9966183, without an upstream boundary flag but with little positive weak-direction room.
The 8192 response coordinate is 0.9999999999993202, making the positive weak branch almost
infeasible. Symmetric error bars would conceal this restriction.

The saved gradient is (g=J^T\epsilon=\nabla_q(\chi^2/2)). At an upper bound the inward
slope is (-g_j). For narrow response tilt this is +0.7901123: decreasing (r), with other
parameters fixed in the local limit, raises the residual objective. This is consistent with
the saved constrained fit, not proof of global optimality or finite-step behavior.
The original upper bound (r\le0.15) remains unchanged.

## 6. Software, artifacts and executed checks

The implementation is `src/arspectwin/identifiability/m1_observation_sensitivity.py`, reading
existing tasks without changing forward physics, task engines, optimizers or pages. The CLI
is `workflows/report_observation_sensitivity.py`.

Replay the present result with no forward evaluations:

```powershell
.venv/Scripts/python -m workflows.report_observation_sensitivity validate reports/m1_observation_sensitivity_20261004_v0.1.0
```

For genuinely new frozen comparisons, declare an independent configuration and a new empty
directory. Reports cannot overwrite existing outputs or write inside frozen input/source
directories. Do not repeat `report` on these six points to overwrite the executed example.
Python interfaces are `run_saved_sensitivity(config_path, new_directory)` and
`validate_saved_sensitivity(saved_directory)`. A separate figure renderer reads saved
diagnostics only and performs no new differentiation.

Artifacts:

- [English numerical report](../../reports/m1_observation_sensitivity_20261004_v0.1.0/local-sensitivity.en.md) / [中文数值报告](../../reports/m1_observation_sensitivity_20261004_v0.1.0/local-sensitivity.zh.md).
- [Frozen diagnostic manifest](../../reports/m1_observation_sensitivity_20261004_v0.1.0/local-sensitivity.manifest.json): 273 bindings, six statuses, singular values, gradients, ablations and feasible intervals.
- [Native arrays](../../reports/m1_observation_sensitivity_20261004_v0.1.0/local-sensitivity.npz): two Jacobians per point, masks, sigma, observations, 126 evaluation coordinates and complete predictions; about 7.48 MB.
- [Separate figure provenance](../../reports/m1_observation_sensitivity_visuals_20261004_v0.1.0/figure.manifest.json): 275 bindings, zero new forward evaluations, originals preserved.
- [Execution and verification receipt](../../reports/m1_observation_sensitivity_evidence_20261004_v0.1.0/verification-receipt.json).

Twenty-nine new tests and seven SI-interface regressions passed: 36 distinct targeted tests,
not a whole-repository rerun. Coverage includes analytic differences, both bounds, unperturbed
fixed shapes, invalid weights, zero columns/exact compensation, failed prediction slots,
unstable steps, baseline mismatches, source protection and saved-metric tampering. Scoped
Ruff and strict Mypy passed for the new module and two workflows. Algebraic test functions
are numerical examples, not fabricated physics or observations.

Actual reporting forbade CPU basis reconstruction, task CPU probes and research fits;
replay additionally forbade fast predictions. Baseline predicted counts match saved results
exactly; original objectives agree at rtol=1e−10, atol=1e−8. Replay reconstructs differences,
step checks, SVD/projections, same-point ablation, gradients and feasible intervals from
saved predictions. All 269 upstream source bindings and the comparison manifest identity
remain unchanged. Both delivered figures were inspected for readability.

`accepted` means this numerical derivative passed. Five upstream `converged` records and
one `boundary_limited` record remain untouched. Missing fits, unavailable backends,
numerical failures and unstable steps have explicit retained paths without success metrics;
partial coordinates, NaN failure slots and completed stencils survive interruptions by exceptions.

## 7. Overall position and next capability

The working chain now covers simulation/instrument transport → frozen native data →
multi-instrument tasks → native fits/residuals → local compensation interpretation.
Local full rank is not presented as global identifiability or diagnostic accuracy. A fuller
nonlinear analysis requires a separate design; profile likelihood, for example, reoptimizes
other parameters and was not performed here. See the
[original Raue et al. 2009 abstract](https://pubmed.ncbi.nlm.nih.gov/19505944/).

Next: predeclare finite perturbations along the saved weak directions, compare native
prediction changes with their linear approximation, and retain one-sided feasibility and
infeasible points explicitly. This distinguishes local linear weakness from actual spectral
similarity over finite changes, using saved bases without profile optimization or refitting.
