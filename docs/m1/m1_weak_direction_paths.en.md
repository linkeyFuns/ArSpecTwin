# Finite weak-direction perturbations and native spectral changes

Updated: 2026-10-04. Concise execution log, step 94.

[中文版本](m1_weak_direction_paths.zh.md) · [Previous local sensitivity](m1_observation_sensitivity.en.md) · [Execution log](../notes/execution_log.en.md)

## 1. Purpose and executed scope

The previous step identified weak combinations near saved fitted points. This step tests
whether finite changes along those directions still agree with linear prediction, how small
their spectral effects remain, and which branches are prohibited by the original bounds.
It is a new finite-path analysis, not refitting or profile likelihood.

Each instrument contributes a joint six-parameter path and a fixed-shape four-parameter path.
All six paths use the same nine points declared before execution:

```text
t = −0.1, −0.05, −0.01, −0.002, 0, +0.002, +0.01, +0.05, +0.1
```

All 54 slots survive: 41 new predictions, six reused baselines and seven infeasible points;
no numerical failures occurred. Numerical reports and two figures took 4.932659 s.
There were zero new full-CPU instrument propagations, optimizations or noise draws,
no bound changes and no parameter truth access. Fast calculations and matrix operations
themselves still run on the local CPU.

```mermaid
flowchart TB
  S[Step 93 directions, Jacobians and saved baselines] --> P[Predeclare 9 signed steps per path]
  P --> Q[Compute q0 + t v / no clipping]
  Q --> C{All coordinates inside original support?}
  C -->|no| I[Retain raw coordinates / no prediction / NaN SI and prediction slots]
  C -->|yes and t=0| B[Reuse baseline / no forward call]
  C -->|yes and nonzero t| F[New saved-basis fast prediction]
  F --> E{Successful numerical evaluation?}
  E -->|no| X[Retain coordinates and error / continue other declared points]
  E -->|yes| D[Actual changes, linearity errors and residual objectives]
  B --> D
  D --> O[Independent reports, native NPZ and figures]
  I --> O
  X --> O
```

## 2. Inputs and parameter paths

Inputs remain resolution-2048 slot 79, sampling-4096 slot 45 and narrow-8192 slot 113.
They share one frozen physical group and the validation split. Original exposures, counts,
sigma, masks and detector edges remain unchanged. There is no interpolation, fresh noise,
or new atomic, cross-section, calibration or experimental data. The physical kernels and
the provenance-bound NIST ASD 5.12 snapshot remain frozen.

The six dimensionless support coordinates are inherited: four log-scaled SI parameter
fractions and two linearly scaled response/background shape fractions. For the saved
weakest unit direction (v),

\[
q(t)=q_0+t\widetilde v,\qquad
\widetilde v_j=v_j\text{ for free parameters},\quad
\widetilde v_j=0\text{ for fixed parameters}.
\]

Fixed-shape paths do not move the last two parameters and use their own four-parameter
fitted points. They are not the previous same-point ablations that removed two columns
at a joint fitted point. Baselines, directions and dimensions differ, so path differences
cannot be attributed solely to fixing shapes.

(t=0.1) is a distance of 0.1 along a unit support-coordinate direction, not a 10% temperature
change or a 10% change in all parameters. Feasible coordinates map back to SI; infeasible
coordinates are retained raw, never clipped or decoded as valid physical inputs.
Excitation temperature is not electron temperature; upper-state column scale is not
electron density.

## 3. Actual changes and linear approximation

For saved baseline predictions (\mu_0), new predictions (\mu(t)), saved sigma (s_i)
and the immutable fitting mask (\mathcal M),

\[
d_i(t)=\frac{\mu_i(t)-\mu_{0,i}}{s_i},\qquad
d_{\rm lin}(t)=tJv,\qquad
E(t)=\frac{\|d(t)-d_{\rm lin}(t)\|_2}{\|d_{\rm lin}(t)\|_2}.
\]

The inherited Jacobian is already sigma-weighted. Error (E) compares the entire signed
spectral vector, not only the difference between its two norms. Similar actual and linear
L2 magnitudes can conceal appreciable signature-direction differences.

The predeclared rule is (E\le0.05). This is a numerical 5% linear-approximation rule,
not diagnostic accuracy, statistical significance, confidence or physical-data acceptance.
The rule was not widened after observing results. Baselines and linear norms no larger
than (10^{-12}) have no reported relative error or passing status, rather than replacing
an undefined (0/0) with accuracy.

Actual native L2 and RMS (L2 divided by square root of selected pixel count) are saved,
along with residual-objective changes:

\[
\epsilon_0=\frac{\mu_0-y}{s},\qquad
\Delta\chi^2_{\rm actual}=\left\|\frac{\mu(t)-y}{s}\right\|_2^2-\|\epsilon_0\|_2^2,
\]

\[
\Delta\chi^2_{\rm lin}=\|\epsilon_0+tJv\|_2^2-\|\epsilon_0\|_2^2.
\]

The second expression is a linear-residual approximation, not a full nonlinear Hessian.
It retains (2t\epsilon_0^TJv), important at boundaries; reducing it to symmetric
(t^2\|Jv\|^2) would lose that term. Negative objective changes are allowed, not clipped.
Observations, weights and masks stay fixed. Other parameters are not reoptimized at each
point, and no profile confidence interval is computed.

## 4. Executed three-instrument results

![Finite paths and linearity errors](../../reports/m1_weak_direction_paths_20261004_v0.1.0/weak-path-linearity.png)

Blue is joint, purple is the existing fixed-shape fit. Left solid lines show actual weighted
model changes; dashed lines show linear prediction. Right panels compare vector linearity
error with the predeclared 5% dotted rule. Orange crosses are infeasible-slot markers placed
at zero for visibility, NOT zero change or zero error. Connecting lines only guide the eye
between declared discrete points.

| Instrument | Arm | New predictions | Nonzero steps satisfying 5% rule | Outside rule | Infeasible |
|---|---|---:|---|---|---|
| resolution-2048 | joint | 8 | ±0.002, ±0.01 | ±0.05, ±0.1 | none |
| resolution-2048 | fixed shapes | 8 | ±0.002, ±0.01, ±0.05 | ±0.1 | none |
| sampling-4096 | joint | 5 | −0.01, −0.002, +0.002 | −0.1, −0.05 | +0.01, +0.05, +0.1 |
| sampling-4096 | fixed shapes | 8 | all eight nonzero points | none | none |
| narrow-8192 | joint | 4 | −0.05, −0.01, −0.002 | −0.1 | all four positive points |
| narrow-8192 | fixed shapes | 8 | all eight nonzero points | none | none |

Of 41 new predictions, 32 meet the rule and nine do not; six baselines are unassessed for
relative error. This is a grid-based finding, not a continuous validity radius or verification
of intervening points. Three positive sampling points exceed the temperature bound;
four positive narrow points exceed the response-tilt bound. Five upstream converged fits
and one boundary-limited fit remain unchanged.

| Joint arm, (t=-0.1) | Actual weighted L2 | Relative linearity error | Actual delta chi-square | Linear-residual delta |
|---|---:|---:|---:|---:|
| resolution-2048 | 0.240607 | 11.8869% | 0.0524185 | 0.0562551 |
| sampling-4096 | 0.226583 | 10.5794% | 0.0491762 | 0.0500791 |
| narrow-8192 | 0.225390 | 8.30700% | 0.157155 | 0.164002 |

The vector approximation exceeds the rule, yet actual weighted displacement remains small:
on these paths and under the current fast model/weights, finite parameter changes still
produce a weak aggregate response. This does not establish measured parameter error,
define statistical intervals from delta chi-square, or rank general instrument accuracy.

![Objectives and native signature changes](../../reports/m1_weak_direction_paths_20261004_v0.1.0/weak-path-native-changes.png)

Left panels compare actual and linear-residual objective changes. The narrow joint branch
is negative-only because of the original support. Right panels use the display point
(t=-0.1), declared before execution, for joint signed weighted changes and linear prediction.
Each uses its own native detector edges, without interpolation. These are differences
between predictions divided by common saved sigma, not raw spectra or fitted residuals.
The display step was not selected after inspecting maximum errors.

## 5. Concrete parameter example

At the narrow joint negative point (t=-0.1):

| Parameter | Saved baseline | Finite point | Change, SI |
|---|---:|---:|---:|
| Excitation temperature / K | 19999.57569 | 19523.29454 | −476.28115 |
| Upper-state column / m⁻² | 8.420607456e9 | 8.477256952e9 | +5.664949527e7 |
| Intrinsic Gaussian sigma / m | 3.040225799e−11 | 3.040180001e−11 | −4.579818278e−16 |
| Source continuum amplitude / W m⁻² sr⁻¹ m⁻¹ | 36586.48448 | 36587.21208 | +0.72760 |
| Response tilt (r) | 0.15000 | 0.12833306 | −0.02166694 |
| Background slope (b) | 0.08346435 | 0.10447946 | +0.02101511 |

All six parameters move together, rather than temperature alone. A roughly 476 K decrease,
lower response tilt and higher background slope partially compensate spectrally. Actual
weighted L2 is 0.22539 and the objective rises by about 0.15716. But vector disagreement
with linear prediction is 8.307%, so an infinitesimal weak direction is not an exact
compensation at arbitrary amplitude.

## 6. Software, artifacts and executed checks

New implementation: `src/arspectwin/identifiability/m1_weak_direction_paths.py`; CLI:
`workflows/report_weak_direction_paths.py`. Existing sensitivity code, physical kernels,
tasks and pages were not edited. The protocol was frozen in
`configs/identifiability/ar_i_m1_weak_direction_paths_v0.1.0.yaml` before execution.

Replay only the saved result:

```powershell
.venv/Scripts/python -m workflows.report_weak_direction_paths validate reports/m1_weak_direction_paths_20261004_v0.1.0
```

Python entrypoints are `run_saved_weak_paths(config_path, new_directory)` and
`validate_saved_weak_paths(saved_directory)`. The numerical `evaluate_weak_path` API supports
declared path tests. Output must be a new empty directory, never an existing report or a
frozen source directory.

Artifacts:

- [English pointwise report](../../reports/m1_weak_direction_paths_20261004_v0.1.0/weak-direction-paths.en.md) / [中文数值报告](../../reports/m1_weak_direction_paths_20261004_v0.1.0/weak-direction-paths.zh.md).
- [Frozen manifest](../../reports/m1_weak_direction_paths_20261004_v0.1.0/weak-direction-paths.manifest.json): 283 source bindings, protocol, 54 statuses, metrics and original fit quality.
- [Native NPZ](../../reports/m1_weak_direction_paths_20261004_v0.1.0/weak-direction-paths.npz): about 8.30 MB; raw candidate coordinates, SI parameters, predictions, actual/linear changes, native edges, masks, weights and observations.
- [Execution receipt](../../reports/m1_weak_direction_paths_evidence_20261004_v0.1.0/verification-receipt.json).

Twenty-six new tests and 29 previous sensitivity regressions passed: 55 targeted tests.
Scoped Ruff and strict Mypy passed. Coverage includes analytic linear paths, quadratic
remainders, unchanged fixed shapes, unclipped boundaries, invalid weights, baseline reuse,
continued failures, zero tangent norm, unavailable paths and coordinate/metric/tangent/SI/
baseline/infeasible-status tampering. Algebraic examples are not new physical or experimental
data. No whole-repository rerun is claimed.

Actual fast-call instrumentation recorded 41 predictions. CPU basis construction, CPU probes
and research fits were forbidden, with zero forbidden calls. Saved replay also forbade fast
predictions while rebuilding candidate coordinates, feasibility, tangents, SI mapping, native
changes, objectives and linearity metrics; it passed. The 273 upstream sources and manifest
identity remain unchanged; 283 current bindings pass checks. Both figures were inspected.
Existing CPU admission checks are not relabeled as pointwise finite-path CPU validation.

Failed points retain coordinates, NaN prediction slots and errors, with no dropped rows or
automatic retries. Unavailable paths retain all nine slots without success metrics. Fit
completion, path completion and the numerical linearity rule are distinct statuses.

## 7. Overall position and next capability

The working chain now includes simulation/instrument transport, frozen native data,
three-instrument fitting, local sensitivity and finite weak-direction spectral interpretation.
It remains provenance-bound simulation research code; these results are not experimental
diagnostic accuracy.

Next: an independent read-only analysis panel linking instrument, joint/fixed arm and declared
step to SI changes, native spectral differences, linear deviations and bound status. It will
load existing saved results without changing the old workbench, invoking forward/optimizer
work or retuning parameters, making the completed analysis directly usable.
