# M1 unified saved-analysis export and four-group comparison

Updated: 2026-10-05. [中文版本](m1_saved_analysis_export.zh.md).

## 1. Delivered capability

Step 105 turns four saved validation-group analyses into a reusable data interface. No spectra,
fits, derivatives or finite paths are recomputed. The exporter reads native arrays, joins estimates
and states, and calculates endpoint residuals with simple arithmetic. It adds neither a physical
model nor an accuracy evaluation.

The actual [export directory](../../reports/m1_saved_analysis_export_20261005_v0.1.0) is complete.
Export plus one saved arithmetic/hash check took 14.7054 s, excluding implementation and writing.
There are 663 source bindings; frozen source code and historical reports are unchanged.

| Artifact | Actual rows | Purpose |
|---|---:|---|
| Fit summaries | 24 | Four groups × three instruments × two fit arms |
| SI parameters | 144 | Six parameters per fit, including fixed shapes and original bounds |
| Native pixel residuals | 114,688 | Full axes, counts, sigma, masks and exposures |
| Active fit pixel rows | 81,920 | Separate arm records, not additional observations |
| Finite paths | 216 | All declared points, infeasible slots, baselines and linearity states |
| Binary arrays | One NPZ | Full native arrays for programmatic consumers |

The 24 residual sets come from 12 distinct native observations. Joint and fixed arms within a
group/instrument share the observation but have different predictions. CSV rows are not independent
experimental samples. The 144 parameter records comprise 120 free-parameter slots and 24 fixed
shape-parameter slots, not 144 independent fits.

```mermaid
flowchart TB
    Q[Four saved groups<br/>identity / split / arms] --> H[Source hashes and inventory]
    P[Saved path arrays<br/>native pixels / sigma / endpoint] --> H
    O[Saved observation and protocol<br/>exposure / bounds / mask] --> H
    H --> J[Stable slot_id join<br/>no resampling / reweighting / truth reads]
    J --> F[fits.csv<br/>fit and sensitivity states]
    J --> S[parameters-SI.csv<br/>values / units / free or fixed]
    J --> R[native-residuals.csv + NPZ<br/>prediction minus observation]
    J --> W[paths.csv<br/>finite change and limitations]
    F --> D[Schema / bilingual reports / figure]
    S --> D
    R --> D
    W --> D
```

## 2. Inputs and software interface

The input is step 104's [four-group registration](../../reports/m1_validation_followup_20261005_v0.1.0/registration/analysis-queue.manifest.json).
Its saved paths cover the historical two groups, step 103's native batch and step 104's independent
batch. Admission requires finished `saved_paths` inventories, validation splits, four groups and
24 fit slots. Train/test rows and duplicate analyses of the same physical group are not merged.

Implementation is isolated in a [package module](../../src/arspectwin/datasets/m1_saved_analysis_export.py),
[workflow entry](../../workflows/export_saved_analysis.py) and
[declared configuration](../../configs/datasets/ar_i_m1_saved_analysis_export_v0.1.0.yaml).
Frozen forward, optimization, derivative, SVD and historical reporting implementations remain intact.

Public APIs:

- `prepare_saved_export(config_path)`: source, count, identity, split, order, unit and task-binding admission.
- `export_saved_analysis(config_path, directory)`: writes a new directory, with no overwrite or automatic retry.
- `verify_saved_export(directory)`: saved file hashes, inventory and residual arithmetic only; no backend build.

NPZ fields are explicitly selected. Path packages supply saved endpoints, observations, sigma,
masks, axes and parameter candidates; observation packages supply axes, counts, sigma, usable masks
and exposures. `targets_SI`, `source_truth_physical` and `cpu_expected_counts` are not accessed.
Hashing an entire NPZ for provenance does not deserialize its truth arrays.

## 3. Tables, keys and units

Four CSV tables join on stable `slot_id`, derived from physical group, group alias, split,
instrument and arm. `observation_id` identifies shared observations across arms. The NPZ prefixes
`slot0000_…` are explicitly mapped by `fits.csv:array_prefix`; consumers must not guess row order.

```mermaid
erDiagram
    FIT ||--|{ PARAMETER : "slot_id / parameter_index"
    FIT ||--|{ NATIVE_PIXEL : "slot_id / pixel_index"
    FIT ||--|{ PATH_POINT : "slot_id / point_index"
    FIT {
        string slot_id
        string source_physical_group
        string observation_id
        string profile_id
        string arm
        string fit_status
    }
    PARAMETER {
        string parameter_name
        string unit_SI
        float estimated_value_SI
        boolean is_free
    }
    NATIVE_PIXEL {
        float pixel_center_m
        float exposure_s
        boolean fit_mask
        float weighted_residual
    }
    PATH_POINT {
        float support_step
        string point_status
        string linearity_status
    }
```

| Parameter | SI unit | Meaning |
|---|---|---|
| `excitation_temperature_K` | K | Excitation temperature, not electron temperature |
| `total_upper_column_density_m2` | m⁻² | Effective upper-state column, not electron density |
| `intrinsic_gaussian_sigma_m` | m | Intrinsic Gaussian standard deviation, not FWHM |
| `source_background_amplitude_W_m2_sr_m` | W·m⁻²·sr⁻¹·m⁻¹ | Source continuum spectral radiance amplitude |
| `response_tilt_fraction` | 1 | Response tilt parameter |
| `background_slope_fraction` | 1 | Source-background slope parameter |

The `m2` spelling in two legacy identifiers denotes inverse square metres. Names are retained for
compatibility; each row's `unit_SI` and the schema resolve ambiguity. Consumers must use units rather
than infer them. Joint arms free all six parameters; fixed arms free the first four. Both fixed
shapes remain exported with `is_free=False`.

Missing values are empty CSV cells or NPZ NaNs. Failed fits retain their slots and error states
without fabricated parameters or residuals. Existing output directories are rejected; write failures
retain partial files and a `failed` state. Source drift or array/unit mismatches block output before
directory creation, rather than being hidden by dropping rows.

## 4. Residual definition and comparison scope

For each native pixel:

$$r_i = \widehat{y}_i-y_i.$$

Weighted residuals are computed only inside the original fit mask:

$$z_i=r_i/\sigma_i,\qquad
\chi^2=\sum_{i\in M}z_i^2,\qquad
\mathrm{RMS}_z=\sqrt{\chi^2/|M|}.$$

Outside-mask weighted residuals are missing, not zero. Full axes, observations, sigma, predictions
and raw residuals remain available. The endpoint objective is checked against the saved fit at
`rtol=1e-10, atol=1e-9`. This is an arithmetic tolerance, not a new physical-model accuracy claim.

sampling-4096 and resolution-2048 retain all 4096/2048 pixels but fit 1365/683 pixels respectively;
narrow-8192 fits 8192 pixels. There is no common-grid interpolation or noise re-estimation. Each
group keeps its exposure and fixed sigma. RMS near one indicates residual scale relative to saved
sigma, not reduced chi-square, parameter accuracy or complete physical-model validity.

## 5. Actual four-group comparison

| Validation group | Exposure / s | Converged / boundary | Nonzero feasible / baseline / infeasible | Nonzero within / outside 5% | Max linearity error |
|---|---:|---:|---:|---:|---:|
| validation-421acbf4 | 0.0732683 | 5 / 1 | 41 / 6 / 7 | 32 / 9 | 11.8897% |
| validation-dd5ce2d4 | 0.140221 | 3 / 3 | 31 / 6 / 17 | 27 / 4 | 6.5160% |
| validation-2a33355e | 0.156862 | 3 / 3 | 33 / 6 / 15 | 28 / 5 | 7.1937% |
| validation-independent-104 | 0.146408 | 6 / 0 | 48 / 6 / 0 | 36 / 12 | 13.0721% |

Totals: 17 ordinary converged and seven boundary-limited fits; 153 nonzero computed points,
24 baselines and 39 infeasible points. Of the 153 nonzero points, 123 are within the original 5%
limit and 30 exceed it. Infeasible points explicitly carry `unavailable` linearity; baselines carry
`not_assessed`. Neither means zero error.

![Four-group endpoint residual RMS](../../reports/m1_saved_analysis_export_20261005_v0.1.0/four-group-residual-rms.png)

Blue circles denote joint arms, purple triangles fixed arms, and orange rings boundary-limited
fits. All panels share the y-axis. The line at one is a scale reference, not a new acceptance limit.
Groups do not have identical parameter truths; these numbers must not be ranked as accuracy scores.

Two direct observations from the saved comparison:

1. Group two's fixed-shape arm reaches the excitation-temperature upper bound on all three
   instruments. Group three also includes temperature upper-bound and source-background lower-bound
   limitations. Near-unit RMS does not remove these restrictions.
2. Group four has six ordinary converged fits and all path points are feasible, yet 12 nonzero
   points exceed the linear approximation limit. Convergence, interior feasibility and finite-change
   linearity therefore require separate states.

No parameter range, fixed shape, step, threshold or starting point is adjusted from these findings.
Paths follow saved weakest support-coordinate directions without reoptimization; they are not
profile likelihoods or confidence intervals.

## 6. Executed checks and audit boundaries

Tests preceded implementation: the missing module initially caused an observed ImportError.
Fourteen new export contracts plus 43 existing queue/native-analysis regressions passed: **57 tests,
9.15 s**. Ruff passed on three new files; strict Mypy passed on two new source files. No full-repository
test claim is made.

Actual runtime guards patched 17 loaded scientific-function aliases, including the previously
missed `task._build_backend`, and prohibited backend prediction, SVD and optimizer entries. Export
read 312 NPZ fields; saved verification read 192. Both phases recorded zero prohibited scientific
calls and truth-array accesses. New CPU propagations, optimizer starts, noise draws and analysis
predictions are all zero. [Execution and verification receipt](../../reports/m1_saved_analysis_export_evidence_20261005_v0.1.0/execution-and-verification-receipt.json).

This evidence covers the current read-only export; it does not retroactively measure step 104's
backend builds. The prior instrumentation limitation and original receipt remain unchanged. There
was no refit to fill missing counters. The new figure was visually inspected.

## 7. Usage and next capability

```powershell
# The shown actual directory is already complete; export requires a fresh destination.
.venv/Scripts/python -X utf8 -m workflows.export_saved_analysis export configs/datasets/ar_i_m1_saved_analysis_export_v0.1.0.yaml reports/m1_saved_analysis_export_20261005_v0.1.0
# Existing package: read-only check.
.venv/Scripts/python -X utf8 -m workflows.export_saved_analysis verify reports/m1_saved_analysis_export_20261005_v0.1.0
```

[中文结果报告](../../reports/m1_saved_analysis_export_20261005_v0.1.0/saved-analysis-export.zh.md) /
[English result report](../../reports/m1_saved_analysis_export_20261005_v0.1.0/saved-analysis-export.en.md),
[SI CSV](../../reports/m1_saved_analysis_export_20261005_v0.1.0/parameters-SI.csv),
[native residual CSV](../../reports/m1_saved_analysis_export_20261005_v0.1.0/native-residuals.csv),
[NPZ](../../reports/m1_saved_analysis_export_20261005_v0.1.0/native-residuals.npz) and
[schema](../../reports/m1_saved_analysis_export_20261005_v0.1.0/export-schema.json) are ready.
The residual CSV is about 34 MB; bulk consumers should prefer the approximately 4.1 MB compressed NPZ.

This step makes existing analyses linkable and programmatically consumable. The declared simulation
logical union remains 29 physical groups; no simulation groups were added. Next, a separately frozen
plan will connect the step 101/104 simulation batches to existing learning-data APIs, preserving
physical groups, train/validation/test assignments and repeated fixed references. Learning labels
must come from source-bound simulation truth, never from fitted estimates presented as truth.
Training/evaluation will be executed separately, with no test-based tuning.
