# Native simulation batch: parameter compensation and finite spectral changes

Updated: 2026-10-05. [中文版本](m1_native_batch_analysis.zh.md).

## 1. Completed capability

The preceding stage fitted both arms of the three instrument observations for native validation
case `joint-0001`. This stage uses those six saved endpoints to calculate local spectral derivatives,
weak parameter combinations and finite spectral/objective changes along the saved directions.
It does not rerun the fits, change bounds, estimate new weights or draw new noise.

All six local derivatives were accepted. Of 54 declared path slots, 33 required new predictions,
six reused the baseline and 15 were infeasible; all slots were retained. Of the 33 nonzero feasible
points, 28 were within the declared 5% linearity-error limit and five were outside. Baselines are not
assessed for this ratio. Actual analysis work was 159 fast predictions against an upper bound of
174, with zero CPU propagations, optimizer starts and noise draws. Analysis execution took 12.24 s,
not the duration of the entire development step.

```mermaid
flowchart LR
    A[Saved new CPU spectra] --> B[Three instruments, two fitted arms<br/>six saved endpoints]
    B --> C[Native provenance adapter<br/>frozen protocol and budget]
    C --> D[Bounded two-step derivatives<br/>local SVD weak directions]
    D --> E[Nine fixed path slots per arm<br/>spectral and objective changes]
    E --> F[Three-group read-only registration<br/>18 fit slots, 162 points]
    F --> G[Next: new independent validation cases<br/>no refitting this group]
```

## 2. Purpose and numerical coordinates

A small residual does not imply that every parameter is strongly constrained. Several parameters
can change together while producing a small pixel-count displacement. A weak direction is a local
compensation combination, not a new physical process. These diagnostics explain saved fits and
identify where a local approximation fails, providing inspectable evidence for subsequent designs.

Parameter order remains `T_exc, N_upper, sigma, B, r, b`: excitation temperature in K, effective
upper-state column density in m⁻², intrinsic Gaussian standard deviation in m, source background
spectral radiance amplitude in W·m⁻²·sr⁻¹·m⁻¹, response tilt and background slope. Excitation temperature
is not electron temperature, and effective upper-state column density is not electron density.
All three instruments remain explicit simulation assumptions, not measured calibrations.

The first four positive parameters are log-mapped between their declared bounds to `[0,1]`; the
last two are linearly mapped. These are analysis coordinates, not a change to the upstream design
sampling coordinates. Weak-vector coefficients are dimensionless support-coordinate coefficients,
not direct K, m or percentage changes:

\[
q_j=\frac{\ln(\theta_j/L_j)}{\ln(U_j/L_j)}\;(j<4),\qquad
q_j=\frac{\theta_j-L_j}{U_j-L_j}\;(j\geq4).
\]

Weighted derivatives use the saved observation sigma and fitting mask:
`J_ij = (1/sigma_i) * df_i/dq_j`. Derivative steps are `0.001, 0.0005`. Interior coordinates use
second-order central differences; boundaries use second-order inward one-sided differences without
extrapolation or clipping. The relative column-change threshold remains `0.001`, relative numerical
rank tolerance `1e-8` and active-bound tolerance `1e-7`, all fixed before execution.

The last right singular vector is the unit weak direction `v`. The joint arm has six free parameters;
the fixed arm has four, with its two shape coordinates unchanged. A separate same-joint-endpoint
four-free local ablation is retained, not confused with the independently fitted fixed-arm endpoint.
The overall vector sign is arbitrary, not causal.

## 3. Actual endpoint results

| Instrument / arm | Local numerical rank | Condition number | Nonzero predictions | Infeasible | Outside 5% limit |
|---|---:|---:|---:|---:|---:|
| sampling-4096 / joint | 6/6 | 89.47 | 8 | 0 | 2 |
| sampling-4096 / fixed | 4/4 | 46.84 | 5 | 3 | 0 |
| resolution-2048 / joint | 6/6 | 96.67 | 4 | 4 | 1 |
| resolution-2048 / fixed | 4/4 | 49.00 | 4 | 4 | 0 |
| narrow-8192 / joint | 6/6 | 89.09 | 8 | 0 | 2 |
| narrow-8192 / fixed | 4/4 | 44.40 | 4 | 4 | 0 |

Each arm also retains one zero-step baseline. Maximum relative derivative-column change was about
`3.0203e-7`; all six passed the original rule. Local full rank does not establish global
identifiability, experimental precision or confidence intervals. Condition numbers depend on
coordinates, masks and weights and are not model-independent instrument rankings.

The joint weak directions mainly combine excitation temperature, response tilt and background
slope. For sampling-4096 the vector is approximately
`[0.6430, -0.04988, -0.002634, 0.000836, 0.6820, -0.3450]`.
This is compensation at the saved endpoint and weights, not parameter correlation or proof of a
unique physical mechanism.

![Local information and compensation](../../reports/m1_native_batch_analysis_20261005_v0.1.0/sensitivity/local-sensitivity-summary.png)

Both resolution endpoints are at the excitation-temperature upper bound, making their four
positive steps infeasible. The narrow fixed endpoint is at the background-amplitude lower bound,
also excluding its four positive steps. The sampling fixed endpoint is not boundary-limited but
is close to the temperature upper bound: its positive interval ends at approximately `0.009524`,
excluding `0.01, 0.05, 0.1`. Infeasible points retain original coordinates, violated-bound metadata
and NaN prediction slots. They are neither clipped nor relabelled as failed fits.

## 4. Finite changes versus the local approximation

Evaluate `q(t)=q0+t*v` at the predeclared steps
`[-0.1,-0.05,-0.01,-0.002,0,0.002,0.01,0.05,0.1]`.
Only feasible nonzero points invoke the existing prediction backend; the zero-step prediction is
reused. Actual weighted change is `(f(q(t))-f(q0))/sigma`, and its local tangent is `t*J*v`.
Linearity error is the L2 norm of their difference divided by the tangent's L2 norm, with a 5%
limit. Zero steps are not assessed; near-zero denominators do not yield fabricated valid ratios.
Actual Δχ² and linear-residual Δχ² are both saved. Other parameters are not reoptimized along this
straight path, so it is not profile likelihood and does not define parameter confidence intervals.

The maximum finite error was 7.1937%. All five out-of-limit points were joint-arm steps at
`|t|=0.1`. Every feasible sampled point at `|t|≤0.05` was within the limit; this is not a continuous
interval guarantee.

For example, sampling joint `t=-0.1` changes excitation temperature from 18695.35 to 18214.26 K,
response tilt from −0.09656 to −0.11702 and background slope from −0.10097 to −0.08027; the remaining
parameters also change along the saved direction. Weighted spectral-change L2 is 0.33395, RMS per
valid pixel 0.009039 and Δχ² 0.12466, yet relative linearity error is 7.1937%. Small spectral change
and small relative tangent error are different properties. The former is not a parameter-error
acceptance criterion, and the latter is not a discrepancy against the CPU golden model.

![Finite paths and bounds](../../reports/m1_native_batch_analysis_20261005_v0.1.0/paths/weak-path-linearity.png)

![Objective and native spectral changes](../../reports/m1_native_batch_analysis_figures_20261005_v0.1.0/native-objectives-and-spectral-changes.png)

The supplementary figure reads saved arrays only and has independent layout; frozen numerical
reports and their historical-format figures were not overwritten or recomputed.

## 5. Implementation, budget and failures

The new [native analysis adapter](../../src/arspectwin/identifiability/m1_native_batch_analysis.py)
checks the native comparison method, four output hashes, actual bound task results, group, split
and both arm records. It does not fabricate the historical result_manifest_sha256 field.
Existing derivative, SVD, path and arithmetic-verification implementations are reused unchanged.
The result method denotes the actual numerical algorithm; adapter_method and
source_comparison_method additionally preserve genuine provenance.

| Work | Pre-execution upper bound | Actual |
|---|---:|---:|
| Derivative predictions | 126 | 126 |
| Nonzero path predictions | 48 | 33 |
| Total analysis predictions | 174 | 159 |
| New CPU / optimizer / noise | 0/0/0 | 0/0/0 |

The run-once workflow saves a plan and hash before creating an exclusive claim. Source drift
blocks execution before that claim. Exceptions retain completed stages, errors and artifacts,
without treating unknown work as zero or retrying automatically. Missing fits, unavailable
backends, numerical failures and infeasible points retain explicit slots.

[CLI implementation](../../workflows/run_native_batch_analysis.py):

```powershell
# Already executed for this root; existing plans/results reject overwrites or reruns.
.venv/Scripts/python -m workflows.run_native_batch_analysis prepare configs/identifiability/ar_i_m1_native_batch_sensitivity_v0.1.0.yaml configs/identifiability/ar_i_m1_native_batch_paths_v0.1.0.yaml reports/m1_native_batch_analysis_20261005_v0.1.0
.venv/Scripts/python -m workflows.run_native_batch_analysis run reports/m1_native_batch_analysis_20261005_v0.1.0
# Routine read-only status:
.venv/Scripts/python -m workflows.run_native_batch_analysis status reports/m1_native_batch_analysis_20261005_v0.1.0
```

## 6. Evidence and saved registration

98 scoped tests passed: 17 new adapter/budget/failure/source-drift/run-once contracts and 81 existing
derivative, path and queue regressions. Ruff passed four code/test files and strict Mypy passed
three source files. No full-repository test claim is made; algebraic fixtures are not physical data.

Actual execution instrumented all 159 predictions and six saved-backend rebuilds, requiring saved
continuum corners each time. CPU probes, CPU basis construction, fitting and task execution were
prohibited with zero forbidden calls. Accesses to `targets_SI, source_truth_physical,
cpu_expected_counts` were prohibited with zero attempts. One subsequent hash/arithmetic verification
passed with prediction calls prohibited and no new scientific computation.

Artifacts:

- [Frozen plan](../../reports/m1_native_batch_analysis_20261005_v0.1.0/analysis.plan.json) and [execution state](../../reports/m1_native_batch_analysis_20261005_v0.1.0/analysis.state.json).
- [English sensitivity report](../../reports/m1_native_batch_analysis_20261005_v0.1.0/sensitivity/local-sensitivity.en.md) / [Chinese sensitivity report](../../reports/m1_native_batch_analysis_20261005_v0.1.0/sensitivity/local-sensitivity.zh.md), with 343 source bindings.
- [English finite-path report](../../reports/m1_native_batch_analysis_20261005_v0.1.0/paths/weak-direction-paths.en.md) / [Chinese finite-path report](../../reports/m1_native_batch_analysis_20261005_v0.1.0/paths/weak-direction-paths.zh.md), with 353 bindings.
- [Path NPZ](../../reports/m1_native_batch_analysis_20261005_v0.1.0/paths/weak-direction-paths.npz): 8.305 MB of actual SI candidates, predictions, changes, masks, weights and failed slots.
- [Verification receipt](../../reports/m1_native_batch_analysis_evidence_20261005_v0.1.0/verification-receipt.json).
- [English three-group overview](../../reports/m1_saved_three_group_queue_20261005_v0.1.0/analysis-queue.en.md) / [Chinese overview](../../reports/m1_saved_three_group_queue_20261005_v0.1.0/analysis-queue.zh.md).

The saved-only queue reuses two earlier groups plus this new group without invoking predictions,
fits or simulation. It registers three independent validation groups, 18 fit slots and 162 points:
11 converged and seven boundary-limited fits; 105 nonzero predictions, 18 baselines and 39 infeasible
points, with 735 source bindings. This is registered analysis coverage, not the project's entire
simulation count or pooled accuracy. Existing web/launcher configurations have not been switched
to this inventory; running services are unchanged. The new reports and figures are directly usable.

## 7. Overall position and next work

The new group now spans CPU spectra → truth-free observation inputs → actual paired fitting →
compensation/finite-change explanation → saved group registration. No new atomic, cross-section,
calibration or experimental data were introduced. These paths check the admitted fast model itself;
there is no new CPU benchmark for each path point and no claim of global CPU agreement, statistical
precision or physical completeness.

Next: predeclare another independent validation batch, generate new spectra under the existing
parameter ranges and three instrument configurations, then run the same paired-fit/finite-change
protocol. Reuse historical groups, without repeating this verification, narrowing ranges from old
outcomes or selecting winners retrospectively.
