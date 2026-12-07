# M1 one-factor scans and line-window response

Date: 2026-10-03. Capability version: v0.1.0. Scope: bounded presets, saved CPU spectra and detector-window statistics. No new physical process or model training.

## 1. Purpose

A manual batch can change several parameters simultaneously. This endpoint constructs a reference plus two requested cases on the server, changing exactly one factor. Every other factor is 1; response tilt and background slope inherit the source-bound reference. Non-exposure scans do not inherit the manual form's default exposure factor of 1.25.

Presets are interface assumptions, not an experimental distribution, calibration, or new database. Excitation temperature is not electron temperature; the effective upper-level column scale is not total gas density, and intrinsic Gaussian sigma is not automatically gas temperature.

| Axis | Requested factors (reference ×1 added separately) | Other settings |
|---|---|---|
| Excitation temperature | 0.9, 1.1 | Exposure ×1; all other factors ×1 |
| Effective upper-level column scale | 0.5, 1.5 | Exposure ×1; all other factors ×1 |
| Intrinsic Gaussian sigma | 0.75, 1.5 | Exposure ×1; all other factors ×1 |
| Exposure | 0.6, 1.4 | All source-model factors ×1 |

Case order is `reference`, `case_001`, `case_002`. The factor-1 reference is not duplicated as a requested case. Its source configuration is fixed; noisy observations are not shared random samples across different jobs.

## 2. Usage

```powershell
.venv/Scripts/arspec simulate serve-m1-workbench configs/simulate/ar_i_m1_workbench_v0.1.0.yaml
```

Open `http://127.0.0.1:8769/index.en.html`. Choose the scan axis, set the form seed and noisy repeats, then select **Submit preset scan**. Only axis, seed and repeats are used. Other manual fields and existing batch drafts are neither submitted nor cleared.

The [request YAML](../../configs/simulate/ar_i_m1_workbench_scan_request_v0.1.0.yaml) documents the shape of `POST /api/scans`, not a new CLI configuration. Writes still require same-origin checks, exact loopback Host and the current service token. Arbitrary paths, models, labels and custom scan values are forbidden. Repeats must be an integer 0–3; zero retains ideal observations only. The seed must be an integer 0–2³²−1.

After completion:

1. Select case, ideal/noisy observation and wavelength window in the existing pixel viewer.
2. Overlay all saved ideal CPU cases in the new panel. Its wavelength bounds follow the selector above. Switch raw counts/counts per second.
3. Select one of 12 source-bound Ar I centers to inspect every case and saved observation: window sum, rate, reference ratio and QC.
4. Download CSV, static figure and bilingual reports. Explicit saved-model inference remains available; it was not requested for the two scans in this step.

Language navigation preserves an already-loaded job ID but resets drafts and display selections. Current form values are not a historical job configuration. If switching before initial loading finishes, select the job again from the records list.

## 3. Architecture and artifacts

```mermaid
flowchart TD
    A[Axis + seed + repeat count] --> B[Fixed server preset]
    B --> C[Frozen request and case order]
    C --> D[Existing single-worker CPU forward model]
    D --> E[Original outputs: manifest + NPZ + QC]
    E --> F[Independent per-case simulation summary]
    E --> G[Ideal native-pixel overlay]
    E --> H[One read-only scientific gate]
    I[Bound atomic snapshot and line selection] --> H
    H --> J[Window sum / exposure / reference ratio]
    J --> K[scan-response.v0.1.0]
    K --> L[CSV + figure + bilingual MD + source hashes]
    K --> M[Read-only UI]
    E -. Explicit request .-> N[Existing saved-model inference]
```

`m1_parameter_scan.py` owns the request model, preset construction, numerical window function and independent save/read APIs. `m1_workbench.py` handles admission, freezing, dispatch, status and download allowlists; HTML/JS/CSS handles presentation. CPU physics, scientific gates, saved predictors and batch-summary implementations are unchanged.

```text
<job>/scan-response.v0.1.0/
  scan-response.state.json       independent running/completed/failed state and hashes
  scan-response.manifest.json    SI wavelengths, windows, slots and 8 source bindings
  line-windows.csv               36 ideal + 72 observation windows when repeats=1
  scan-comparison.png            ideal spectrum and 12 line-window rate ratios
  scan-response.zh.md
  scan-response.en.md
```

Only a new directory may be created; outputs, predictions and existing diagnostics are never overwritten. Diagnostic failure has its own record and preserves partial files without changing CPU state. A failed CPU job produces a failed diagnostic, not invented spectra. Every failed, masked or nonfinite window is retained with its original upstream status.

Polling checks local state/output integrity without CPU runs, draws, physical modeling or training. Diagnostic creation performs one existing read-only scientific gate and checks bound sources before and after writing. Later readers do not regenerate spectra.

## 4. Numerical interpretation

Centers come from the existing NIST ASD 5.12 snapshot and selected transitions, in air wavelength. Version, access date 2026-09-11, original source hash and local snapshot hash remain in the artifacts. Local atomic snapshot SHA-256:

```text
5a1c04be247515078c503109972ba6b2e819f90a54dbcda4a3b04ffa0788a28f
```

Half-width Δλ = 4.5×10⁻¹⁰ m (0.45 nm) is an explicit software analysis window, not a measured line width. Include whole native pixels whose centers satisfy |λⱼ−λₗ|≤Δλ:

```text
S(case,line) = Σ counts[j]                       window sum
R(case,line) = S(case,line) / exposure_s          counts s^-1
Q(case,line) = R(case,line) / R(reference,line)   dimensionless
```

Pixel counts already represent pixel integration: no additional trapezoidal wavelength integral, multiplication by pixel width, or interpolation is applied. Calculations and stored wavelengths use SI; the display converts wavelengths to nm.

Window sums include source background and dark and can contain neighboring line wings. No background fit/subtraction is performed. They are not isolated transition radiance, photon counts, upper-level populations, or temperature estimates. Ideal count-rate collapse in an exposure scan checks the current linear detector assumptions; noisy/ADC observations need not agree pointwise. Ideal CPU expectation is not saturation-truncated ADC data.

| Window status | Handling |
|---|---|
| ready | Retain finite counts/rates, including negative values; no clipping |
| outside_detector | No covered window; null values |
| incomplete_window | Boundary truncation or unusable pixels; null, not a partial sum |
| nonfinite_window / nonfinite_sum | Nonfinite pixels or sum; null values |
| invalid_exposure | Nonfinite/nonpositive exposure; null values |
| upstream_failed | Retain failed upstream status and null values |

Q is calculated only for a valid positive reference rate. Null is displayed as “—” and blank CSV fields, not zero. Pixel/usable counts are retained. A single noisy draw is not uncertainty; the table does not estimate confidence intervals.

## 5. Executed exposure example

Chinese-page job `web-0018726c973cbf1dd3ac`, seed 202610033, repeats=1: three cases, six full 8192-pixel observations and three new draws; CPU 82.617 s. All cases/observations ready/sampled, no saturation/failures. Maximum coarse/fine relative L2 0.000405566312 < the existing 0.001 threshold.

| Case | Exposure / s | Ideal spectrum peak / counts | 751.4652 nm window sum | Window rate / counts s⁻¹ |
|---|---:|---:|---:|---:|
| reference | 0.10 | 9373.5523 | 2486.7858 | 24867.8582 |
| case_001 | 0.06 | 5624.1314 | 1492.0715 | 24867.8582 |
| case_002 | 0.14 | 13122.9732 | 3481.5001 | 24867.8582 |

This window covers nine native pixels. Whole-spectrum count-rate relative L2 differences are 1.48×10⁻¹⁶ and 8.01×10⁻¹⁷. Maximum deviation of the 36 ideal window ratios from 1 is 3.33×10⁻¹⁶. All 108 window slots are ready. This verifies this example's exposure linearity, not all parameters or experimental accuracy.

Core manifest: `9ee8e52e9c881aa554763258d3cf338475aef514a82ce285e239683c27d5a6cf`; window manifest: `76cfe33f21f62a80ed77c98aff688c3838703363e5842001c81615585bca0e99`.

## 6. Executed excitation-temperature example

English-page job `web-6d7af19ab24826ad8ff0`, seed 202610034, repeats=1.
Excitation temperatures: 17406.7772, 15666.0995 and 19147.4549 K; exposure is 0.1 s
in all three cases and other source parameters are unchanged. CPU: 83.920 s; six full
8192-pixel observations and 108 window slots, all ready/sampled without saturation/failures.
Maximum grid relative L2: 0.000405982123 < 0.001.

| Case | Excitation-temperature factor | 751.4652 nm rate / reference | 811.5311 nm rate / reference |
|---|---:|---:|---:|
| reference | 1.0 | 1.0000000 | 1.0000000 |
| case_001 | 0.9 | 0.9926223 | 1.0060340 |
| case_002 | 1.1 | 1.0060222 | 0.9950234 |

The two windows respond in different directions, not a common brightness multiplier.
Across 12 windows, the lower-temperature request has ideal ratios 0.979190–1.017061;
the higher-temperature request has ratios 0.986214–1.017337. Lower/higher refers only to
the excitation-temperature model parameter, not a measured electron temperature.
Relative populations in the finite upper-level set are propagated through the same
instrument model. Background-containing window ratios are not direct population ratios
or a temperature-calibration curve.

Core manifest: `84dcfeb211dd32981296fdc76f693ff462835ca672500d8ac9daf5e4d7c68b84`;
window manifest: `6aa350a327b920b9fa3b2c27976ee572fef3720b2454e69405bab98ec783447e`.
Both jobs together retain six case records (including two separate references), 12 observations,
six new draws and 216 window slots. Column and width preset construction passed contract
tests; their CPU scans were not executed in this step. Previous job/prediction manifest hashes
remain `cdeb7460…` / `f181fcf8…`, without overwriting.

## 7. Checks and next step

77 targeted tests passed: 14 scan/numerical/independent-save contracts plus 63 related batch, summary, prediction, workbench, CPU job and operating-sweep regressions. Tests ran before implementation and initially failed because the new module did not yet exist. Small numerical/export fixtures are software fixtures, not atomic, calibration or experimental data.

Scoped Ruff and Mypy on the new module/workbench passed. Actual browser checks cover bilingual scan submission, wavelength/axis/line selection, window tables and static figure; screenshots are under `reports/workbench_scan_ui_qa_20261003_v0.1.0`. This is not a whole-repository test, security audit or model-accuracy evaluation.

Overall node: single-job loop → batch/independent summaries → one-factor scans/response comparison. Next: separate source-line/background contributions so column and width changes are easier to interpret, without inferring plasma parameters directly from total window counts.
