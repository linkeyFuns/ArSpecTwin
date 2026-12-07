# M1 intrinsic width and instrument-resolution response

This capability connects a pure-width scan and saved source components into an independent
report: source integrated radiance, whole-detector line rate, native-window peak/sum and
the nominal Gaussian width budget under the assumed instrument. It explains why a lower
peak is not equivalent to less total emission, without another fit.

## 1. Three widths must remain distinct

```mermaid
flowchart LR
    S[Configured intrinsic Gaussian sigma] --> G[Normalized source profile]
    R[Existing M1 integrated line radiance] --> G
    G --> C[Existing CPU instrument convolution]
    I[Assumed ILSF] --> C
    C --> P[Native-pixel integration]
    P --> D[Saved expected line counts]
    D --> M[Native peak, window sum, whole-detector sum]
    S --> B[Nominal Gaussian convolution budget]
    I --> B
    X[Pixel spacing] --> A[FWHM per pixel display warning]
    B --> A
    M --> O[Independent report; no measured FWHM]
    A --> O
```

| Quantity | Origin | Interpretation | Does not represent |
|---|---|---|---|
| Intrinsic sigma/FWHM | Simulation inputs | Emission-source profile width | Electron temperature or automatic gas temperature |
| Nominal convolution FWHM | Stationary Gaussian budget | Intrinsic/assumed-ILSF convolution, pre-pixel | A pixel-measured width |
| Window peak-pixel rate | Native saved components | Largest single-pixel rate and its changes | Continuous peak height or integrated source radiance |

There is no half-height crossing interpolation, profile fitting, deconvolution or intrinsic
width recovery. Lines connecting native pixels do not add high-resolution spectral information.

## 2. Nominal Gaussian budget

The current M1 source is Gaussian with zero Lorentz half-width. If the ILSF is also
stationary Gaussian:

```text
f = 2 sqrt(2 ln 2)
FWHM_intrinsic = f × sigma_intrinsic
sigma_ilsf = FWHM_ilsf / f
FWHM_nominal = f × sqrt(sigma_intrinsic² + sigma_ilsf²)
pixels_per_nominal_fwhm = FWHM_nominal / local_pixel_width
fixed_ilsf_log_sensitivity = sigma_intrinsic² / (sigma_intrinsic² + sigma_ilsf²)
```

The last quantity is a fixed-ILSF log-width response coefficient, not Fisher information,
a confidence interval, inverse error or identifiability decision. Pixel box integration is
not treated as another Gaussian and its width is not added directly to FWHM. CPU spectra
retain their original response, convolution, pixel integration and electronics chain.

An ILSF with Lorentz content retains `not_applicable_non_gaussian`; varying Gaussian ILSF
width retains `not_applicable_nonstationary_ilsf`, without applying the quadrature formula.
Local response and count conversion can also affect the CPU shape, so the applicable budget
is still labeled nominal.

`gaussian_width_budget` exposes analytical `ilsf_enabled=False` ablation: nominal width
returns to intrinsic width and sensitivity to one. Saved CPU curves are not rerun or changed.
No emission/broadening process is added. Normalized synthetic Gaussian tests distinguish
peak changes from integrated signal changes.

## 3. Integral, window and peak

The existing `atomic_m1_line_radiance` computes selected-source integrated radiance from
the original atomic/selection sources and temperature/column inputs, in `W m^-2 sr^-1`.
Changing normalized profile width alone does not change it because temperature and column
are fixed. This is not experimentally recovered radiance from observations.

Detector metrics read saved `line_counts`, without source propagation, new draws or fits:

```text
whole_detector_line_rate = sum(all native line_counts) / exposure_s
window_line_rate = sum(whole native pixels in the selected window) / exposure_s
peak_pixel_rate = max(native line_counts in that window) / exposure_s
```

These exclude continuum/dark and use `counts s^-1`; there is no extra wavelength-step
factor. Finite-detector/window sums are not complete source integrals. Response, boundaries,
window truncation and pixel phase may influence the values. Half-width remains `4.5e-10 m`;
windows contain the aggregate selected-line contribution, not necessarily an isolated line.
Corresponding source-transition radiance is also retained, but is not substituted for
detector-window counts.

The two-pixel threshold is a software display guard when nominal FWHM spans fewer than
two pixel widths. It is neither a universal Nyquist claim nor a statement that more than
two pixels uniquely recover intrinsic width. This report performs no width inversion.

## 4. Software workflow and interfaces

```mermaid
sequenceDiagram
    participant U as Workbench
    participant C as Single CPU worker
    participant F as Saved files
    U->>C: Submit pure width preset scan
    C->>F: Original CPU job and window responses
    U->>C: Explicit source decomposition
    C->>F: Independent components and closure QC
    U->>C: Explicit width response, body {}
    C->>F: Read components/sources, save independent report
    U->>F: Poll and display saved results without physics replay
```

The new “Build width response (no fitting)” button requires a completed pure-width preset
and completed source decomposition. Other axes, joint cases and unfinished jobs are refused.
The line-window-center selector controls three-case tables; PNG keeps the approximately
751.4652 nm window.

| Interface | Purpose |
|---|---|
| `POST /api/jobs/<id>/width-response`, body `{}` | One independent run; no fit/path parameters |
| `GET /api/jobs/<id>/width-response` | Read integrity-checked saved results |
| `width_response` in job status | Independent state, duration, QC and artifact index |

Existing loopback same-origin/token/body checks and the single worker remain. Busy/duplicate
requests yield 409; invalid bodies are refused. `width-response.v0.1.0/` stores frozen inputs,
state, manifest, `width-cases.csv`, `width-windows.csv`, PNG and bilingual job notes. Window
CSV keeps native QC separate from budget applicability. Core, components and models are untouched.

Original/component failures retain `upstream_failed`; numerical exceptions retain
`numerical_failed`. Bad pixels, nonfinite values and incomplete windows retain status/null.
Zero signals may have zero counts, but ratios to zero reference are null. Workflow completion
is distinct from quality. Sources are checked before/after execution; output hashes are checked
on read. Internal claim files cannot be downloaded.

## 5. Provenance, checks and scope

The original NIST ASD 5.12 local snapshot accessed 2026-09-11 and 12 selected Ar I lines
are retained. Versions, access dates, hashes, license and selection-review states remain
recorded. No new external atomic, cross-section, calibration or experimental data are added.
Instrument parameters are simulation assumptions, not independent measured constraints.
Inherited component bindings are checked against original hashes before freezing new report
inputs, rejecting drifted source versions.

14 new tests plus 88 related regressions pass: 102 targeted checks. Scoped Ruff/Mypy and
frontend JS syntax checks pass. New tests cover quadrature/ILSF-off ablation, sensitivity
derivative, normalized peak/total behavior, invalid inputs, bad/NaN/zero values, HTTP bounds,
integrity, source drift, failure isolation and non-overwrite. Synthetic functions/export mocks
are software fixtures, not external physical data. This is not whole-repository, security or
experimental-accuracy certification.

### 5.1 Actual execution on 2026-10-03

Submitted `web-34825b1681877dfa5c2f` from the Chinese workbench, seed `202610036`, one noisy
replicate per case. Only intrinsic sigma changes: reference/0.75/1.5 factors, fixed 0.1 s
exposure, all other inputs inherited. CPU execution took 92.822 s, retaining three cases,
six full 8192-pixel observations, three new noise draws and 108 scan-response windows.
All were `ready`/`sampled`, without saturation or failure. Maximum total-spectrum coarse/fine
relative L2 difference was `4.2760812632e-4`, below the recorded `0.001` threshold.

Explicit decomposition then took 23.650 s: three cases and 36 component windows, all ready;
eight CPU component propagations and two exact-context background-grid pair reuses, with
180001/360001-point source grids. Maximum fine-closure relative L2 was `1.2182195223e-15`.
Maximum component grid differences were `4.4323989301e-4` for lines and `4.0821700092e-6`
for continuum, both below `0.001`. No new draws or fits in decomposition. These are numerical
consistency checks, not physical accuracy or experimental errors.

The width report took 0.855 s and froze 56 source bindings. Three cases, 36 native windows
and 36 width budgets were ready; all 36 budgets retained sampling warnings. The report
performed no additional CPU spectral propagation, noise draws or fitting.

Example: the 751.4652 nm (air) window has 0.45 nm half-width and nine native pixels:

| Case | Intrinsic sigma / nm | Nominal convolution FWHM / nm | FWHM / pixel width | Peak-pixel rate / reference | Window line rate / reference |
|---|---:|---:|---:|---:|---:|
| reference | 0.020 | 0.110535 | 1.006118 | 1.000000 | 1.000000 |
| case_001 | 0.015 | 0.106055 | 0.965336 | 1.025229 | 1.000000 |
| case_002 | 0.030 | 0.122436 | 1.114443 | 0.936183 | 1.000000 |

Window line rate is approximately `21747.6108334 counts s^-1`; the corresponding source
transition integral is `2.1747610833e-4 W m^-2 sr^-1`. Their units and meanings differ.
The selected-source total integral is `0.00441001884925 W m^-2 sr^-1` in all three cases;
whole-detector line rate is approximately `441001.884925 counts s^-1`. Maximum rate-ratio
deviation from one is `4.44e-16` for the whole detector and `9.10e-15` across 36 windows.
These small residuals are not actual instrument accuracy.

Increasing sigma by 50% lowers the 751.4652 nm native peak-pixel rate by approximately
6.38%, without lowering the integral. Assumed ILSF FWHM is 0.1 nm and pixel width approximately
0.109863 nm; nominal convolution FWHM spans only 0.965–1.114 pixel widths. The report warns
against reading intrinsic width directly from this sampling. This is neither width inversion
nor measured-resolution certification for general spectrometers.

### 5.2 Artifacts and UI evidence

Actual artifacts are in
[`width-response.v0.1.0`](../../reports/pre_experiment_ar_i_m1_workbench_jobs_v0.1.0/web-34825b1681877dfa5c2f/width-response.v0.1.0/width-response.en.md).
Core/scan/component/width manifest SHA-256 prefixes are
`a649827b…`/`ae2c3bc0…`/`1c13e9f2…`/`8c4e35d1…`; full hashes are retained in frozen manifests.
Earlier column components `1b52dc08…`, temperature components `3d3cdcc8…` and batch prediction
`f181fcf8…` remain unchanged. Existing physical modules, models and historical jobs are not rewritten.

Checked actual Chinese submission/completion, 751.4652/811.5311 nm table switching, English
result loading, sampling warnings and download links. New tables have no horizontal overflow
in the tested bilingual viewport; browser warning/error logs are empty. Saved scientific plot
and actual screenshots were inspected. This does not cover every browser or screen size.

- [Chinese page screenshot](../../reports/workbench_width_ui_qa_20261003_v0.1.0/width-panel.zh.jpg)
- [English page screenshot](../../reports/workbench_width_ui_qa_20261003_v0.1.0/width-panel.en.jpg)
- [Saved width-response figure](../../reports/pre_experiment_ar_i_m1_workbench_jobs_v0.1.0/web-34825b1681877dfa5c2f/width-response.v0.1.0/width-response.png)

## 6. Next capability

Next, organize the four executed exposure/temperature/column/width scans into one simulation
comparison entry, documenting changed source terms, fixed conditions and interpretation limits.
Reuse saved results without regenerating identical spectra or automatically training/selecting models.
