# M1 instrument-bound one-factor scans and native-pixel windows

Date: 2026-10-04. Execution-log step 79. 中文：[多仪器扫描](m1_instrument_scans.zh.md).

## 1. Purpose

The preceding stage introduced selectable simulation instruments and independent CPU jobs.
This stage connects four one-factor presets to those instruments and adds line-window statistics
on each detector's native pixels. It adds instrument-bound orchestration and diagnostics;
the existing atomic emission, source continuum, ILSF convolution, pixel integration and detector
sampling functions remain unchanged. No external physical data, new physical process or training
is introduced.

| Axis | Requested factors | Fixed quantities | Interpretation |
|---|---|---|---|
| Excitation temperature | 0.9, 1.1 | Other source parameters, instrument, exposure | Changes the M1 population shape; not electron temperature |
| Effective upper-level column scale | 0.5, 1.5 | Temperature, width, continuum, instrument, exposure | Model line-strength scale; not total gas density |
| Intrinsic Gaussian width | 0.75, 1.5 | Temperature, column scale, continuum, instrument, exposure | Source Gaussian standard deviation; not a measured linewidth |
| Exposure | 0.6, 1.4 | All source parameters and instrument model | Linear counts change, ideal count rates should remain invariant |

A fixed factor-1 reference is included automatically, giving three cases per scan. Presets only
read the seed and noisy-replicate count, not manual source controls or batch drafts. Ratios use
the ideal CPU reference from the same job and instrument, never another detector or an old model.

## 2. Calculation path and boundaries

```mermaid
flowchart TB
    A[Instrument + one-factor preset] --> B[Frozen request / source hashes / instrument identity]
    B --> C[Shared single CPU worker]
    C --> D[Unchanged forward chain / native detector counts]
    D --> E[Completed NPZ and CPU manifest]
    E --> F[Independent window sidecar]
    G[Source-bound Ar I selection] --> F
    H[Pixel edges of the loaded simulation configuration] --> F
    F --> I[All-slot CSV / figure / bilingual notes / state]
    F --> J[UI table and effective window bounds]
    D -.retained failure.-> K[Explicit job or case failure status]
    F -.retained failure.-> L[Diagnostic failure and partial artifacts]
```

The loaded configuration is a simulation YAML, not experimental calibration. New instruments
still declare `simulation_assumption_only: true`: 200–1100 nm with 4096/2048 pixels, or
650–950 nm with 8192 pixels, using air wavelengths. The original source-bound 8192-pixel entry
remains available. The source is still the existing 12 selected Ar I lines, not a complete plasma
line database simply because a detector has a broad band.

The sidecar only reads completed arrays. It does not propagate, draw fresh noise, fit, interpolate
or subtract background. Simulation and diagnostic states are independent; CPU completion does
not guarantee diagnostic completion, and a sidecar failure does not rewrite the CPU result.
Refreshing or changing language does not recalculate windows. Historical jobs are not backfilled.

## 3. Mathematical definition

For line center $\lambda_\ell$ and requested half-width
$h=4.5\times10^{-10}\,\mathrm m$, select native pixel centers $x_i$:

$$I_\ell=\{i:|x_i-\lambda_\ell|\leq h\}.$$

For a complete usable window and positive exposure:

$$S_{k\ell}=\sum_{i\in I_\ell}C_{ki},\qquad
Q_{k\ell}=S_{k\ell}/t_k,\qquad
R_{k\ell}=Q_{k\ell}/Q^{\rm CPU}_{\rm reference,\ell}.$$

$S$ is a count sum, $Q$ a count rate (counts/s), and $R$ dimensionless. No trapezoidal
integration of counts is needed: each detector count already represents its pixel interval.
Windows contain selected lines, source continuum and dark counts, not isolated-line radiance.
Figures using counts/s/nm divide by native pixel width only; no common-grid resampling is used.

For native edges $e_i$, the effective whole-pixel interval is
$[e_{\min I_\ell},e_{\max I_\ell+1}]$, generally different from the requested
$[\lambda_\ell-h,\lambda_\ell+h]$. CSV stores both intervals and table hover text exposes
effective edges. Identical “±0.45 nm” labels do not imply identical integration intervals
across instruments.

Ideal rows use pre-saturation linear expectations and the bad-pixel mask; observation rows use
the stored usable mask including saturation/bad-pixel constraints. Outside, masked, invalid
exposure, nonfinite and upstream-failed windows retain slots and reasons, with nulls rather
than zeros. Finite negative observations are not clipped. Ratios without a valid positive
reference are null with `invalid_reference`. Noisy draws are records, not confidence intervals.

## 4. Interfaces and artifact management

`src/arspectwin/simulate/m1_instrument_scan.py` reuses the original window-sum function,
checks instrument edges, the frozen preset and actual line selection, and aligns cases/samples.

| Interface | Purpose |
|---|---|
| `native_window_records` | Compute whole-native-pixel windows and effective edges/ratio status |
| `save_instrument_scan` | Create a run-once sidecar; retain completed or failed state; no overwrite |
| `inspect_instrument_scan` | Read-only state identity, checksum and artifact-inventory checks |
| `read_instrument_scan` | Return a completed diagnostic manifest |
| `validate_instrument_scan` | Replay saved windows, CSV and notes without new spectra or draws |

Submit at `/instruments/<profile_id>/api/scans`, query and download within the same namespace.
Browser input is limited to declared presets/parameters, never arbitrary physical-data paths.
The original entry keeps its original diagnostic backend. The service identity now binds the
new module; code changes require a restart before admitting fresh jobs.

```text
<instrument-jobs-directory>/<job_id>/
├── request.yaml / job.inputs.manifest.json / job.state.json
├── web-submission.manifest.json
├── outputs/                     # Saved CPU forward results
└── scan-response.v0.1.0/         # Independent diagnostic state
    ├── scan-response.state.json
    ├── scan-response.manifest.json
    ├── line-windows.csv
    ├── scan-comparison.png
    ├── scan-response.zh.md
    └── scan-response.en.md
```

Core/public fields use m and s; only the display converts to nm. Atomic source/version/access
date/hash provenance is inherited from frozen snapshots. Diagnostics also bind the snapshot,
line selection, instrument, NPZ, job state and relevant implementation files. CSV columns have
deterministic order and byte-based output, avoiding canonical-JSON key-order drift and duplicate
Windows carriage returns.

## 5. Operation

Run `./Start-ArSpecTwin.ps1` in the project, select an instrument and scan axis, and submit the
preset. Once complete, select a case/observation, overview/local band, counts/count rate and
line window. CSV, comparison figure and bilingual notes are downloadable.

An independent read-only replay command is available:

```text
.venv/Scripts/arspec simulate validate-m1-instrument-scan RESPONSE_DIRECTORY
```

`RESPONSE_DIRECTORY` is `scan-response.v0.1.0` under the job, not its CPU output directory.
Successful replay does not modify job state. This is an on-demand diagnostic tool, not an
automatic repeated-validation loop.

## 6. Actual runs and recorded checks

All four jobs were submitted through the local UI and completed; historical spectra were not rerun:

| Instrument | Axis | Job ID | CPU time / s | Maximum coarse/fine relative L2 |
|---|---|---|---:|---:|
| sampling-4096 | Exposure | `web-42124517c0d79905b40b` | 66.50 | 2.26093×10⁻⁴ |
| resolution-2048 | Exposure | `web-87fa64cb917dc0a5c697` | 97.31 | 3.72622×10⁻⁵ |
| narrow-8192 | Exposure | `web-d0e1840038c82cf1e307` | 69.41 | 5.69676×10⁻⁴ |
| narrow-8192 | Column scale | `web-e78260577cd77b6495f4` | 65.08 | 5.74066×10⁻⁴ |

There are 12 new cases, 24 saved observations and 12 noisy draws, all cases `ready` and all
observations `sampled`. Each scan retains 12 lines × (3 ideal rows + 6 observations) = 108
windows; all 432 slots are `ready`, none discarded (144 ideal, 288 observation windows).
The coarse/fine threshold is 10⁻³. Exposure scans have maximum absolute ideal count-rate ratio
errors of 4.44×10⁻¹⁶, 2.22×10⁻¹⁶ and 2.22×10⁻¹⁶, below the recorded 10⁻¹² tolerance.
Noisy observations are not expected to match pointwise.

For the 751.4652 nm line, requested bounds are 751.0152–751.9152 nm:

| Instrument | Whole pixels | Effective lower edge / nm | Effective upper edge / nm |
|---|---:|---:|---:|
| sampling-4096 | 4 | 751.074218750 | 751.953125000 |
| resolution-2048 | 2 | 751.074218750 | 751.953125000 |
| narrow-8192 | 25 | 751.000976563 | 751.916503906 |

The first two happen to span the same interval here, but ILSF and accumulated per-pixel dark
counts differ, so responses need not match. Narrow-band column factors 0.5/1.5 give total-window
rate ratios 0.5586642/1.4413358, because continuum/dark stay fixed. This is not a density-recovery
error; no inference was performed.

![Native-pixel comparison of four saved scans](../../reports/m1_instrument_scans_20261004_v0.1.0/instrument-scans.png)

A compares native count-rate densities for one source; B shows requested and effective window
bounds; C shows the narrow-band column scan; D shows line-window ratios. Lines between D's points
are visual guides, not response interpolation between transitions. No peak normalization or fit.

Evidence is under `reports/m1_instrument_scans_20261004_v0.1.0`. `summary.manifest.json` has
21 input/workflow bindings; each scan keeps its own complete provenance and output hashes.
`preparation.manifest.json` records nine ready checks, 339 source bindings and per-instrument
job inventories: six original jobs retained, plus three preceding and four new instrument jobs.
All four sidecars were replayed read-only; statistics and summary added zero propagation,
noise draws or fits. The CLI replay was also executed once.

133 targeted tests passed: 13 new window/scan tests, 14 preceding profile tests and 106 related
tests. Coverage includes all four preset routes, native edges, exposure invariance, masks,
nonfinite/upstream failures, zero reference, negative observations, stable CSV replay, namespace
isolation, run-once preservation and independent diagnostic failure. Numerical fixtures are
explicitly synthetic, not atomic/calibration evidence. Scoped Ruff, three-module Mypy, report
workflow Mypy and JavaScript syntax checks passed. Actual UI checks include both languages,
instrument switching and scan details; this is not a whole-repository or experimental-accuracy audit.

## 7. Scope and next step

The original entry and all three new instruments support four presets. New instruments do not
borrow old models; component decomposition, specialized linewidth diagnostics and cross-instrument
prediction are not adapted yet. Total-window counts do not replace these analyses. Interface
fixtures cover all four axes; actual scan examples are documented separately. Software checks
do not establish experimental diagnostic accuracy.

Next: an instrument-organized simulation dataset interface/export with native coordinates, SI
truth, exposures, masks, statuses and provenance. Define grid/domain input contracts and source
groups before train/evaluation splits. These small same-source examples will not be presented
as evidence of cross-instrument generalization.
