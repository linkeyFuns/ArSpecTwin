# Native physical-recovery result browser and exports

Updated: 2026-10-04. Execution-log step 89.

[中文版](m1_native_recovery_browser.zh.md) · [Physical recovery method/results](m1_native_recovery.en.md) · [Project status](../progress.md)

## 1. Delivered capability

A separate loopback, read-only result entrypoint makes the previously saved physical recovery inspectable per observation.
It is not another fitting algorithm and never regenerates observations or optimizes parameters.
The simulation workbench, previous dataset browser, physical kernels and frozen scientific artifacts remain unchanged.

The page retains:

- Each instrument's native edges, observed counts, stored σ, exposure and feature mask.
- Full saved predicted spectra for joint-six and fixed-shape-four parameter arms.
- Dimensionless weighted residuals within valid fitting pixels; saved and displayed residual χ².
- SI parameters, simulated targets, declared bounds, active-parameter boundary labels and fixed-value labels.
- Converged/nonselected/excluded statuses, separate boundary and start-disagreement flags, and original multistart logs.
- All observation slots, source batch/original index, duplicate relationships, frozen split and physical group.
- Frozen statistical comparisons, the two existing error figures, exact original downloads and native-pixel/SI CSVs.

These are development simulations, not experimental diagnosis or a final blind test. Simulated targets aid interpretation;
they are not fitting inputs.

## 2. Start and inspect

From the project root:

```powershell
.venv/Scripts/python -m workflows.serve_native_recovery serve configs/datasets/ar_i_m1_native_recovery_browser_v0.1.0.yaml
```

Chinese: <http://127.0.0.1:8771/index.zh.html>.
English: <http://127.0.0.1:8771/index.en.html>.
Links return to workbench port 8769 and observation browser port 8770; this entrypoint does not start those services.

Suggested reading sequence:

1. Select an instrument and keep “Requested fits”. This filters the selector without deleting any of the 132 retained slots.
2. Inspect the 650–950 nm fit domain, then the 750–753 nm local line range. Use full range to inspect out-of-domain predictions.
3. Compare spectra and weighted residuals before the parameter/quality tables. Overlapping curves do not establish unique or accurate parameters.
4. Choose narrow-8192 global slot 115 and inspect the background-amplitude lower bound and both boundary flags.
5. Use “All retained slots” for non-fitted observations and the boundary/disagreement view to focus on quality issues.
6. Export native pixels or the all-arm/all-slot SI table; expand starts for the original optimizer records.

Reuse an existing port-8771 service if available; do not terminate unknown Python processes to restart this entrypoint.
For another port, save a separate configuration. A running configuration or bound file changing makes the old service refuse cached reads;
scientific results are not silently refreshed.

## 3. Display versus calculation

```mermaid
flowchart TD
  A[Frozen manifest / state / NPZ / logs] --> B[Startup integrity and saved-objective replay]
  B --> C[Pin sources and artifacts by hash]
  C --> D[Recheck bindings per request]
  D --> E[Native observation + two saved predictions]
  D --> F[SI parameters + status + start logs]
  D --> G[Original artifacts / CSV exports]
  E --> H[Display residuals within fitting mask]
  X[Simulation / new CPU propagation / optimizer] -. Not called by this entrypoint .-> A
```

Startup uses the previous stage's read-only validator with saved continuum bases and optimization endpoints.
It does not generate new CPU bases or start an optimizer. The page then reads frozen arrays; CSVs are derived read-only views,
not writes into the scientific output directory.

Wavelengths and calculations remain SI. The nm axis is a display-unit conversion. Count rate is `counts / exposure_s`, dividing exposure once.
CSV always retains raw counts, σ and edges in m; switching the display quantity does not change the export contract.

Spectra are step curves on native pixel edges, without center interpolation to a common grid. Grey marks out-of-domain/feature-excluded regions.
Finite feature-excluded observations remain visible; negative counts are not clipped. NaNs become JSON null and curve gaps, not zeros.

The fitting mask is

\[
M_i=M_{\mathrm{geometry},i}\land M_{\mathrm{feature},i}.
\]

Displayed weighted residuals additionally require finite observations/predictions and positive finite stored σ:

\[
r_i=\frac{\widehat y_i-y_i}{\sigma_i},\qquad
\chi^2_{\mathrm{display}}=\sum_{i\in M_{\mathrm{valid}}}r_i^2.
\]

Out-of-domain pixels do not contribute. Missing/non-fitted positions remain absent rather than appearing to have zero residual.
Stored σ provides conditional weights; this display is not a posterior uncertainty or coverage analysis.

## 4. Actual cohort and quality

| Item | Actual value |
|---|---:|
| Original observation slots | 132 |
| Slots per instrument | 44 |
| Two-arm status records | 264 |
| Requested recovery observations | 9 from 3 viewed test groups |
| Executed fits | 18 |
| Saved starts | 54 |
| Original downloadable artifacts | 20, byte-checked |
| All-slot SI parameter CSV | 1584 rows = 264 × 6 |
| New propagation / optimization / noise draws in this step | 0 / 0 / 0 |

| Instrument | Native pixels | Fitted pixels per fitted observation in this cohort |
|---|---:|---:|
| narrow-8192 | 8192 | 8192 |
| resolution-2048 | 2048 | 683 |
| sampling-4096 | 4096 | 1365 |

Each arm retains eight converged and one boundary-limited result. No excessive start disagreement occurs in this cohort;
the independent disagreement field remains available. Both arms at slot 115 reach the background-amplitude lower bound
`15000 W m^-2 sr^-1 m^-1`. The original 132 observations are not 264 independent acquisitions: 264 counts arm × observation records.

`excitation_temperature_K` is excitation temperature, not electron temperature.
`total_upper_column_density_m2` is an effective upper-level column; `intrinsic_gaussian_sigma_m` is Gaussian σ, not FWHM.
The fixed-shape arm sets response tilt to 0 and background slope to 0.05; these are labeled fixed, not recovered targets.
Parameter columns follow declared arm order, without selecting a deployment default by viewed test-error ranking.

## 5. Export/API contract

Configuration explicitly registers alias `m1-native-recovery-development`; it does not discover arbitrary directories.

| GET route | Content |
|---|---|
| `/api/meta` | Read-only flags, identity, binding count and return links |
| `/api/runs/{alias}` | All slots, instruments, parameter definitions, frozen metrics and artifact list |
| `/api/runs/{alias}/profiles/{profile}/samples/{global_index}` | Observation, both predictions, residuals, parameters and logs |
| `/exports/runs/{alias}/profiles/{profile}/samples/{global_index}.csv` | All native counts/edges/masks/predictions/residuals |
| `/exports/{alias}/parameters.csv` | SI long table for every arm/observation/target |
| `/downloads/{alias}/{registered_relative_path}` | Hash-bound original file, unchanged bytes |
| `/figures/{alias}/{registered_png}` | Read-only display of two frozen PNGs |

Observation identity is instrument plus global index. Domain-local rows and repeated case IDs are not global identities.
Spectrum CSV includes the entire native grid, not just the visible crop; masks/status distinguish fitting support, exclusions and nonexecution.
Floats use Python's round-trippable representation; missing values remain empty fields. Parameter CSV retains source batch/index,
split, group, arm, status, fixed flag and simulated target. Missing estimates are not replaced by constants pretending to be recovered values.

The server binds only `127.0.0.1`, rejecting mismatched Host, cross-origin requests, queries, traversal and unregistered files.
POST/PUT/PATCH/DELETE are disabled. Responses carry no-store, CSP and nosniff. A missing/changed/symlink-replaced binding yields 409,
not silent stale display. There is no upload, online fitting, deletion, model switching or remote public deployment route.

## 6. Completion evidence

Actual display/export receipt:
[display-export-audit.json](../../reports/m1_native_recovery_browser_20261004_v0.1.0/display-export-audit.json).

It covers all-slot identity, 18 finite fits' residual objectives, native CSV precision for nine requested observations,
1584 parameter rows, 20 original artifact bytes and all pinned files. Maximum absolute saved/displayed χ² difference is 0 in this cohort;
the inherited `rtol=1e-10, atol=1e-8` is still used/recorded, without promoting zero observed difference to a general accuracy guarantee.
All 244 original recovery source bindings remain unchanged; the viewer additionally binds its code/assets/configuration and original outputs,
for 271 unique files.

Configuration/result check only:

```powershell
.venv/Scripts/python -m workflows.serve_native_recovery check configs/datasets/ar_i_m1_native_recovery_browser_v0.1.0.yaml
```

To retain another receipt, use `check ... --receipt <new JSON path>`. Existing files and frozen scientific directories cannot be targets.
The saved receipt belongs to this implementation. Changed code requires a new identity/receipt rather than borrowing the old acceptance.

Eight new tests passed, covering native data/residuals, missing values and CSVs, bilingual pages/HTTP guards,
source/output/configuration drift, global indexing and display/export audit. Fixtures are explicitly software-only, not physics evidence.
Scoped Ruff and strict Mypy passed. Actual browser acceptance covered three instruments, counts/rates, full/local ranges,
boundary and non-fitted slots, Chinese/English switching, per-profile metrics, expanded starts and a CSV download;
no page console errors were reported during inspection. Downloaded `native-narrow-8192-29.csv` matched service bytes.

The [full Chinese page screenshot](../../reports/m1_native_recovery_browser_20261004_v0.1.0/native-recovery-browser.zh.jpg)
shows actual slot 115. No whole-repository regression, release-wheel acceptance or new third-party rights review was performed.
No new atomic, calibration or experimental data entered the project.

## 7. Overall progress and next capability

Simulation → retained native observations → paired features → grouped statistical comparisons → bounded physical recovery → native browsing/exports
is now connected as a development workflow. Display completion does not resolve six-target diagnostic accuracy;
the previous response-tilt, background-coupling and temperature-error limitations remain unchanged.

Next: a truth-independent observation recovery task interface, accepting native counts, σ, masks, exposure and instrument configuration
through the current SI recovery API. Simulated targets belong only to a separate evaluation layer. First connect saved simulated observations
to task/result flow, preserving a later observation adapter without retuning bounds/starts or refitting this viewed test cohort.
