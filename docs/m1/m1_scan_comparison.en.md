# M1 four-axis simulation comparison: one entry for saved scans

Date: 2026-10-03. Execution log step 76. [中文版](m1_scan_comparison.zh.md).

## 1. Deliverable and purpose

Saved exposure, excitation-temperature, effective upper-column-scale and intrinsic-Gaussian-width
scans now share one comparison page. Line-window selection, spectral scale and display range
are linked across four cards. Original cases, QC, component status and source-task links remain visible.
This turns existing native spectra into an inspectable simulation deliverable; it adds no physical model.

```mermaid
flowchart LR
    E[Saved exposure scan] --> G[Common reference and provenance checks]
    T[Saved excitation-temperature scan] --> G
    N[Saved column-scale scan] --> G
    W[Saved intrinsic-width scan] --> G
    G --> P[Freeze native pixels and windows]
    C[Existing line / continuum / dark components] --> P
    B[Existing nominal width budget] --> P
    P --> UI[Bilingual four-axis page]
    P --> F[Figure and all-window CSV]
    P --> H[State, sources and content hashes]
```

No new CPU spectral propagation, noise draws, fits or training occur. Missing component reports
are not automatically computed. Core jobs, scans, components and width diagnostics remain independent;
their original directories are not overwritten.

## 2. Usage

From the repository root:

```powershell
.venv/Scripts/arspec simulate serve-m1-workbench configs/simulate/ar_i_m1_workbench_v0.1.0.yaml
```

Open the [Chinese page](http://127.0.0.1:8769/scan-comparison/index.zh.html) or
[English page](http://127.0.0.1:8769/scan-comparison/index.en.html). The workbench header also links
to the comparison. The service is loopback-only, not a public deployment.

- Line selection changes all four window tables; 12 saved Ar I lines are available.
- Counts per second / raw counts changes spectral ordinate; tables explicitly remain rates.
- Detail covers 749.5–752.5 nm; overview covers 650–950 nm. Both use native pixels.
- Curves connect existing pixels without interpolated samples or profile fitting. Selecting a line
  does not recenter the fixed detail plot.
- Missing component values mean no saved report, not zero emission.

Interactive HTML reads JSON through HTTP; opening it directly via `file://` is not the supported path.
PNG, CSV and bilingual Markdown remain available offline. Legends retain numeric representation;
0.14 s may appear as `0.13999999999999999 s`, a floating-point text representation, not a different exposure.

## 3. What each parameter changes

| Axis | Saved factors (reference / low / high) | Changed term | Fixed terms and interpretation |
|---|---|---|---|
| Exposure | 1 / 0.6 / 1.4 | Integration time | Source, instrument and profile fixed; linear expected rates agree, not a universal noisy/saturated-observation invariant |
| Excitation temperature | 1 / 0.9 / 1.1 | Existing M1 population weights | Column scale, width, continuum and exposure fixed; different upper levels can respond in different directions |
| Upper-column scale | 1 / 0.5 / 1.5 | Effective column scale for selected lines | Temperature, profile, continuum and exposure fixed; line components scale, background-inclusive windows generally do not |
| Intrinsic Gaussian width | 1 / 0.75 / 1.5 | Normalized source-profile width | Source integral, temperature, column and exposure fixed; peaks can change while integrals remain fixed; finite windows can truncate profiles |

Excitation temperature is not electron temperature. Effective upper-column scale is not total gas density.
Factor ranges and panel ordinate scales differ; these plots do not directly rank parameter sensitivity.
They describe the existing M1 model and assumed instrument, not experimental diagnostics or new accuracy certification.

Total windows include all selected lines entering the window, source continuum and dark counts.
Line components come only from completed source decomposition, not noisy-spectrum background subtraction;
they are not isolated-transition integrated radiances. Native peaks are maximum saved line-component
pixel rates, not continuum peaks or fitted amplitudes.

## 4. Actual results

`configs/simulate/ar_i_m1_scan_comparison_v0.1.0.yaml` explicitly pins these jobs, never an implicit latest job:

| Axis | Original task ID |
|---|---|
| Exposure | `web-0018726c973cbf1dd3ac` |
| Excitation temperature | `web-6d7af19ab24826ad8ff0` |
| Column scale | `web-139d49513da2f7d3a181` |
| Intrinsic width | `web-34825b1681877dfa5c2f` |

Actual construction took **3.113 s**: four scans, 12 ready cases, 24 preserved observation records,
432 ready window slots. Of these, 144 windows belong to CPU-ideal records and 288 to saved noisy records.
The 24 records are not new draws or independent confidence intervals. Page curves show saved CPU
linear expectations. Each spectrum contains 8192 pixels. The four reference CPU-count arrays are bit-identical.

At 751.4652 nm (air), with window half-width 0.45 nm:

| Scan | Low total rate / reference | High total rate / reference | Line-component ratio (low / high) | Native line-peak ratio (low / high) |
|---|---:|---:|---|---|
| Exposure | 1.000000 | 1.000000 | Components not requested | Width report not requested |
| Excitation temperature | 0.992622 | 1.006022 | 0.991564 / 1.006886 | Width report not requested |
| Column scale | 0.562737 | 1.437263 | 0.500000 / 1.500000 | Width report not requested |
| Intrinsic width | 1.000000 | 1.000000 | 1.000000 / 1.000000 | 1.025229 / 0.936183 |

Reference total rate is 24867.8582 counts/s. Fixed background explains the difference between column
component ratios and total-window ratios. Increasing intrinsic width by 50% lowers this native line peak
by approximately 6.38%, not the integrated emission. The excitation-temperature response at 811.5311 nm
is opposite to this window, as observed during actual page switching.

The width card retains the nominal-FWHM-below-two-pixels warning. Nominal width is a pre-pixel
Gaussian budget, not measured FWHM or intrinsic-width recovery. The two-pixel display guard is not an
identifiability criterion.

Output: `reports/pre_experiment_ar_i_m1_workbench_jobs_v0.1.0/scan-comparison.v0.1.0/`.

![Saved four-axis window response](../../reports/pre_experiment_ar_i_m1_workbench_jobs_v0.1.0/scan-comparison.v0.1.0/scan-comparison.png)

## 5. Implementation, freezing and failures

`src/arspectwin/simulate/m1_scan_comparison.py` separates calculation from page templates.
Strict configuration requires exactly four directories. Each scan must match its admitted one-factor
preset. Before comparing, the loader checks baseline physical parameters, exposure, electronics,
atomic/curve hashes, pixel centers, bad-pixel masks, line identities and window definitions.
Incompatible results are rejected, not resampled or adjusted.

Recorded reference tolerance is `rtol=1e-12`, `atol=1e-8 counts`, for numerical agreement only.
Actual reference arrays are bit-identical, stronger than that tolerance but not a physical accuracy metric.
Ratios require allowed QC and a positive reference. Zero references, failures and nonfinite values retain
status with JSON `null`. Saturated cases retain their status; pre-ADC linear expectation is not an unsaturated observation.

Build commands (the target must not exist; the actual output already exists and needs no rerun):

```powershell
.venv/Scripts/arspec simulate build-m1-scan-comparison reports/pre_experiment_ar_i_m1_workbench_jobs_v0.1.0/scan-comparison.v0.1.0 configs/simulate/ar_i_m1_scan_comparison_v0.1.0.yaml
.venv/Scripts/arspec simulate validate-m1-scan-comparison reports/pre_experiment_ar_i_m1_workbench_jobs_v0.1.0/scan-comparison.v0.1.0
```

The CLI freezes a request and saves independent running/completed/failed state. Failed directories and
partial files remain. Outputs cannot equal, contain or be nested in input jobs. The artifact records
**96 source bindings** and output hashes; reads reject source drift or modified content.
Comparison-manifest SHA-256:
`60c4c6548428b423ec62eed523c5e323b5b14842bfc5e52776222ddf02415dfc`.
Original atomic source/version/access date/hash and pending license/selection-review states are retained.
No third-party physical data were imported here.

`GET /api/scan-comparison` is read-only. File routes expose manifest-listed comparison outputs, not arbitrary
repository files. No client-selected comparison paths, automatic tasks or model training are admitted.

## 6. Executed checks and next step

Behavior tests preceded implementation. **118 targeted tests passed**, comprising 16 new and 102 related
tests: incompatible contexts, source drift, failure/zero/saturation retention, component separation,
durable state, overwrite rejection and bounded read-only serving. Scoped Ruff, Mypy and both JavaScript
syntax checks passed. This is not a whole-suite, security or physical-accuracy audit.

Actual UI checks covered the workbench entry, 751.4652/811.5311 nm selection, counts/rates, detail/overview
and bilingual result loading. Chinese lower-card and English-header screenshots plus the scientific PNG
were viewed. Browser warning/error logs were empty. Proof images are in
`reports/workbench_scan_comparison_ui_qa_20261003_v0.1.0/`.

Overall status: M1 simulation execution, persistence, scans, components and resolution response now
form a usable linked workflow. Next is simulation-preparation delivery packaging: one-command startup,
output-directory inventory, explicit reproduction examples and experimental-data interface documentation,
reusing frozen results instead of regenerating the same spectra.
