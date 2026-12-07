# M1 saved native simulation jobs to latest frozen feature models

Version: v0.1.0. Date: 2026-10-05. Execution stage:111.

## 1. Capability delivered

The simulation workbench can save new native-pixel spectra, whereas the stage109 latest-model
browser primarily uses the frozen192-observation learning inventory. The workbench's historical
job predictor is not the six feature models trained in stage107. This left a real interface gap.

This stage adds an independent CLI/package bridge: admit completed simulation jobs, project their
native counts into the exact30-common/60-local/90-combined training features, explicitly evaluate
the six frozen models, and save independent results. No new physical process, changed historical
algorithm, fitted alpha, updated weight or modified frozen inventory is involved.

```mermaid
flowchart TD
    A[Completed native simulation job] --> B[State, source and configuration hash admission]
    B --> C[Counts / sigma / mask / exposure / native grid]
    C --> D[Frozen CPU operators in training lineage]
    D --> E[Common30 / local60 / combined90]
    E --> F{Complete noisy observation?}
    F -->|Yes| G[Explicit six-model evaluation]
    F -->|No| H[Retained slot, reason and null parameters; no evaluation]
    G --> I[SI estimates, warnings, covariance and per-observation receipt]
    H --> I
    I --> J[New output directory; original job unchanged]
```

The label-free numerical boundary contains no simulation target truth. Job admission still parses
saved requests/manifests for identity and provenance; this is not a claim that no file containing
configured values is ever accessed. Only whitelisted observables and instrument metadata enter
projection and prediction.

## 2. Scope and usage

Only the exact three nominal stage107 instrument profiles are admitted. These values come from
existing simulation configurations and are assumptions, not measured calibration.

| profile_id | Wavelength range | Native pixels | Nominal Gaussian ILSF FWHM |
|---|---|---:|---:|
| sampling-4096 | 200–1100 nm | 4096 | 0.10 nm |
| resolution-2048 | 200–1100 nm | 2048 | 0.25 nm |
| narrow-8192 | 650–950 nm | 8192 | 0.10 nm |

Wavelength medium, configuration content hash, pixel edges and centres must match exactly.
No interpolation or automatic calibration is performed; even a one-ULP grid change is rejected.
The historical full-range8192-pixel reference backend is outside this model inventory: the shared
pixel count does not make it compatible with the narrow-range8192 profile.

From the repository root, choose an output directory that does not exist:

```powershell
.venv/Scripts/python -X utf8 -m workflows.predict_native_jobs `
  configs/learn/ar_i_m1_native_job_bridge_v0.1.0.yaml `
  reports/m1_native_bridge_manual_session `
  --job reports/pre_experiment_ar_i_m1_instrument_sampling4096_jobs_v0.1.0/web-cb6df3e78fe865ecf9cf
```

Repeat `--job` for distinct jobs. All six models are used by default; to select one, append:

```text
--model common_plus_local__instrument_aware
```

| Feature input | Without instrument interactions | With instrument interactions |
|---|---|---|
| Common bands | common_only__bands_only | common_only__instrument_aware |
| Native local lines | local_only__bands_only | local_only__instrument_aware |
| Combined | common_plus_local__bands_only | common_plus_local__instrument_aware |

Duplicate jobs/model IDs, unknown models, overwriting output and writing into protected source
directories are rejected. Completed runs containing failed slots exit1 with artifacts retained;
aborted runs preserve failure state and the accepted prefix. Admission failure is distinct from
prediction failure.

Package entry: `NativeJobBridge(config_path).run(job_directories, output, model_ids=None)`.
The underlying `NativeObservation` is reusable by later adapters, but its current source type is
restricted to `simulation_development`. General experimental-data admission is not delivered here.

## 3. Numerical and physical boundary

### 3.1 Input selection

The job NPZ whitelist is `pixel_centers_m`, `sampled_counts`, `sigma_counts`, `usable_mask` and
`sample_case_index`. Expected counts, native truth and model labels are not read from NPZ.
Job arrays do not store pixel edges or per-row exposure. Edges are recovered from the hash-bound
instrument configuration; exposure is matched through the stored case index/ID and case record,
not replaced with a configuration default or estimated from intensity.

The frozen native-dataset pixel rule is preserved:

```text
usable_mask AND finite(counts) AND finite(sigma_counts) AND sigma_counts > 0
```

Negative counts are not clipped. Missing values are not zero-imputed, and truth cannot repair a
mask or adjust a feature window.

### 3.2 Exactly one exposure normalization

With integrated pixel counts \(c\), exposure \(t\), frozen common operator \(W\) and local operator \(A\):

\[
r_{\mathrm{common}}=Wc/t,\qquad r_{\mathrm{local}}=Ac/t.
\]

Both outputs have units counts/s. The local operator preserves the existing sideband comparisons
and signed moments; no new line selection, window tuning or sideband-regression solve is performed.
The model receives rates and does not divide by exposure again. Frozen transformations,
instrument interactions and standardization remain unchanged.

Fractional-overlap common bands retain the uniform-within-pixel count-allocation assumption.
A shared feature length does not unify instrument response or resolution and is not deconvolution.
Only the primary protocols are accepted: `fractional_overlap` common bands and `native_centers`
local features. Whole-pixel and fractional-local ablations cannot substitute for primary inputs.

### 3.3 Full conditional feature covariance

Under the retained independent pixel-variance approximation and fixed operators,
\(D=\operatorname{diag}(\sigma_i^2)\):

\[
\Sigma_r=\frac{1}{t^2}
\begin{bmatrix}
WDW^\mathsf{T} & WDA^\mathsf{T}\\
ADW^\mathsf{T} & ADA^\mathsf{T}
\end{bmatrix}.
\]

The full90×90 matrix, including common/local cross blocks, is saved in counts²/s². Invalid
feature rows/columns remain NaN. This is not a six-parameter posterior, excludes calibration and
atomic-data uncertainty, and is not automatically used to refit the existing Ridge models.

### 3.4 Shared six-model eligibility

All30 common and60 local features must be valid, and the sample must be noisy. This preserves
stage106 paired eligibility even for a common-only model. Noise-off references are projected and
saved as `excluded_noise_off`; each model produces `excluded_source` without evaluating weights.

Upstream failure, invalid exposure, contract mismatch, incomplete features and numerical failure
have explicit states. If job admission cannot establish a trustworthy sample inventory, retain
`failed_admission` with `sample_count: null`, rather than inventing failed sample counts.
A prediction-boundary exception saves its current failed receipt and aborts; if evaluation may
have happened before the exception, its count is null rather than falsely reported as zero.

## 4. Actual execution

Three existing completed jobs were processed; no new simulation data were generated:

| Instrument | Saved job | Retained observations |
|---|---|---:|
| sampling-4096 | web-cb6df3e78fe865ecf9cf | 4 |
| resolution-2048 | web-87fa64cb917dc0a5c697 | 6 |
| narrow-8192 | web-e78260577cd77b6495f4 | 6 |

All16 observations remain:8 eligible noisy and8 noise-off references. There were16 per-observation
projections,48 model evaluations and96 observation/model result records:38 ordinary predictions,
10 predictions with warnings and48 excluded records. Eight results flag feature values outside
training ranges and six flag exposure outside training range; flags overlap, so their total is not
14 distinct results. Warnings neither delete nor clip estimates and do not establish reliability.

Actual package:
[Chinese summary](../../reports/m1_native_job_bridge_20261005_v0.1.0/bridge.zh.md),
[English summary](../../reports/m1_native_job_bridge_20261005_v0.1.0/bridge.en.md),
[SI parameter CSV](../../reports/m1_native_job_bridge_20261005_v0.1.0/predictions-SI.csv),
[Per-model JSON](../../reports/m1_native_job_bridge_20261005_v0.1.0/predictions.json),
[Observation index](../../reports/m1_native_job_bridge_20261005_v0.1.0/observation-index.json).

| File | Contents |
|---|---|
| features.npz | 16×30/60/90 rates;16×90×90 covariance; masks, feature states, exposure and eligibility |
| predictions-SI.csv | 576 parameter rows:16 observations×6 models×6 parameters; excluded rows have empty values/status |
| requests/observation-XXXXXX.json | 16 durable per-observation receipts with combined features, masks and model results |
| bridge.inputs.json | 445 unique source bindings, model/feature contracts and input policy |
| bridge.state.json | Completed/failed state, counts and errors |
| bridge.manifest.json | Source bindings and hashes of24 outputs; the manifest does not hash itself |

The targets remain in SI: excitation temperatureK, effective upper-level column densitym⁻²,
intrinsic Gaussian standard deviationm, source-background spectral-radiance amplitude
W·m⁻²·sr⁻¹·m⁻¹, and dimensionless response tilt/background slope. Excitation temperature is not
electron temperature. The legacy field `total_upper_column_density_m2` means m⁻², not an area.

This is interface execution and numerical consistency, not a new blind accuracy evaluation.
Observation slots, result records and model evaluations are not added to independent physical
group counts; the training inventory is not expanded automatically.

## 5. Evidence and limits

Tests preceded implementation. Final scoped checks passed45 Python tests:20 new projection/job/
failure-preservation contracts and25 existing prediction contracts, in7.12s. Ruff checked four
files and strict Mypy checked three source files. CLI help was executed; actual batch processing
used the same package API. No separate full CLI batch or full repository suite was run.
The initial test-import formatting failure and pre-fix check record remain preserved.

One frozen eligible observation per instrument was reprojected and compared with stage107 saved
CPU features, then evaluated with all six models against saved CPU predictions:18 consistency
evaluations. Reference predictions were not recomputed.

| Quantity | Normalized absolute tolerance | Maximum observed difference |
|---|---:|---:|
| Feature difference / frozen training rate scale | 1e-12 | 6.32815e-16 |
| Parameter difference / frozen training target scale | 1e-10 | 3.04928e-15 |

These are implementation-consistency tolerances, not physical error bounds. Guards covered24
scientific aliases, including the cached backend. Admission/consistency/job phases recorded zero
forbidden scientific calls, forbidden NPZ reads and legacy predictor loads. The18 consistency and
48 job evaluations are separate; new full CPU propagation, training and inverse fitting were zero.
123.463s includes hash admission and consistency checks, not a throughput benchmark.

[Guard receipt](../../reports/m1_native_job_bridge_evidence_20261005_v0.1.0/execution-receipt.json),
[Software checks](../../reports/m1_native_job_bridge_evidence_20261005_v0.1.0/software-checks.json).

No external physical data were added. Existing machine-parsed line-selection review and atomic
data license gates remain in force. Historical guard/shutdown limitations are not retroactively
claimed fixed by this stage.

## 6. Overall position and next step

The main line already includes simulation, features, frozen learning models, saved physical
recovery, matched-observation diagnostics and a unified platform. This stage adds the functional
package/CLI path from saved simulation jobs to latest models. Stage110 workbench UI still uses its
historical predictor; it has not been automatically rewired and performs no background predictions.

Next: add a versioned platform action and result browser. Explicitly select completed jobs, invoke
this bridge, and display SI values, training-range warnings, exclusion reasons and downloads.
Browsing remains read-only; prediction requires an explicit action. Preserve provenance and failed
slots without changing the frozen stage110 implementation.
