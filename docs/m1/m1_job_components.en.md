# M1 job source-line, continuum and dark-count decomposition

This capability creates an independent decomposition beside an existing job. Original
simulation, samples and predictions are not rewritten. Its scope is the current M1 model:
the selected Ar I line set, assumed source continuum and linear dark counts. It explains
the origin of counts in a known forward model, rather than recovering an unknown background.

## 1. Purpose and boundary

A previous detector window sums lines, source background and dark. Halving the column
scale therefore need not halve its total counts. Treating total-count ratios as line-intensity
ratios mixes distinct contributions. Separate transport of existing source terms makes
temperature, column and width scans easier to interpret.

```mermaid
flowchart LR
    A[Source-bound original CPU job] --> G[Read-only scientific gate and frozen inputs]
    G --> L[Aggregate selected-line source]
    G --> B[Existing source continuum]
    L --> I1[Same response, ILSF, pixel integration and exposure]
    B --> I2[Same response, ILSF, pixel integration and exposure]
    I1 --> LC[Line linear expectation L]
    I2 --> BC[Background linear expectation B]
    D[Dark rate times exposure] --> DC[Dark D, once only]
    LC --> S[L + B + D]
    BC --> S
    DC --> S
    S --> Q[Closure against saved CPU linear expectation]
    Q --> O[Independent NPZ, CSV, QC, figure and bilingual notes]
```

All curves concern linear expectation before saturation, noise, readout nonlinearity and
ADC. Separately rounded/saturated ADC components cannot simply be added. This is neither
background fitting nor subtraction from noisy observations. No new noise draws, parameter
fits, learning-set merges or model training are performed by decomposition.

## 2. Physics and numerical method

For pixel i, the same fixed instrument operator is used:

```text
L_i = exposure_s × K_i(selected_line_spectral_density_W_m2_sr_m)
B_i = exposure_s × K_i(source_continuum_spectral_density_W_m2_sr_m)
D_i = exposure_s × dark_rate_counts_s
C_reconstructed,i = L_i + B_i + D_i
```

The operator includes response, instrument line-shape convolution, native-pixel integration
and configured linear count conversion. Line emission still uses `atomic_m1_spectrum`;
background still uses the existing source-continuum shape. No emission process is added,
and the original CPU chain is not replaced by an arbitrary curve.

`propagate_source` exposes `lines_enabled`, `background_enabled` and `dark_enabled`.
Line/background transport switches the other two terms off, and dark is added once.
Software tests cover switches and additive behavior, providing source-term ablation.
Test curves are software-only synthetic functions, not external atomic, cross-section,
calibration or experimental data.

The original coarse/fine source grids are retained. Closure is checked on both; separate
line and continuum coarse/fine relative L2 differences are also checked, so total closure
does not conceal insufficient component resolution. A previously computed background grid
pair is reused only for identical exposure, amplitude, response tilt and background slope;
instrument and grids are fixed within the job. This cache adds no backend or approximation.

| Check | Criterion | Meaning |
|---|---|---|
| Per-pixel closure | `rtol=1e-11`, `atol=1e-8 counts` | `allclose(saved, L+B+D)` |
| Recorded closure | Relative L2, maximum absolute residual, tolerances | Values and pass flag retained |
| Component grid difference | Frozen job `grid_relative_tolerance` | 0.001 for these jobs |
| Native geometry | Pixel axis must match the saved job | No interpolation or resampling |

Core calculations use SI; nm is a display conversion only. The legacy source API's eV
excitation-temperature input remains compatible; public decomposition parameters use K.
Excitation temperature is not electron temperature. The effective upper-level column scale
is not total gas density, and intrinsic Gaussian width is not directly gas temperature.

## 3. Windows and fractions

The same 12 source-bound air-wavelength centers are used with half-width `4.5e-10 m`.
Whole native pixels are summed. Each case/window retains total, line, source-background
and dark counts, plus their per-second values. Rates divide by that case's exposure only;
there is no additional wavelength-step multiplication and these are not radiance units.

```text
selected_lines_fraction = sum(selected_line_counts_in_window)
                         / sum(saved_expected_counts_in_window)
```

“Selected lines” means the entire selected set and may include neighboring line wings.
A window centered on one line is not thereby an isolated transition integral; its fraction
does not measure an upper-level population. Nonpositive denominators or incomplete windows
retain null and status rather than replacing unknown values with zero.

## 4. Software interfaces and usage

The workbench command is unchanged:

```powershell
.venv/Scripts/arspec simulate serve-m1-workbench configs/simulate/ar_i_m1_workbench_v0.1.0.yaml
```

Open `http://127.0.0.1:8769/index.en.html`, select a completed job, and click
“Compute source components (no fitting)”. Only the first independent run is allowed per job;
refreshing the page does not replay it. Case/window controls follow the saved-spectrum
panel; noisy-observation selection does not alter decomposition. Show all components or
zoom into background/dark, using raw counts or counts/s. The table keeps all 12 windows.

| Interface | Purpose |
|---|---|
| `POST /api/jobs/<id>/components`, body `{}` | Explicit admission; no fit or path parameters |
| `GET /api/jobs/<id>/components` | Read completed, checked saved components |
| `components` in `GET /api/jobs/<id>` | Independent state, duration, outputs and QC |
| `/jobs/<id>/source-components.v0.1.0/<allowed file>` | Restricted download |

The existing single local CPU executor is reused; another active task yields 409. Writes
retain same-origin, Host, ephemeral workbench token and bounded-body checks. Invalid inputs
are rejected and duplicate outputs are not overwritten. Polling reads saved data, without
physics replay or prediction-model loading.

```text
source-components.v0.1.0/
├── components.inputs.json       # Frozen inputs and source hashes
├── components.state.json        # queued/running/completed/failed
├── components.manifest.json     # Method, component QC, provenance, versions, hashes
├── components.npz               # Complete native arrays, masks, saved total, residual
├── component-cases.csv          # SI truth, closure, grid checks and error states
├── component-windows.csv        # All contributions for each case × 12 windows
├── source-components.png        # Local curves and multi-case window fractions
└── components.zh.md / .en.md    # Bilingual per-job artifact notes
```

Original scientific state/outputs are unchanged. Original failed cases retain
`upstream_failed`; component numerical failures retain `numerical_failed`. Workflow
`completed` means recording/export completed: `all_cases_ready` must also be checked.
Workflow exceptions retain `failed`, error and partial artifacts. Unavailable array entries
remain NaN, converted to null in JSON. Source hashes are checked before/after computation;
modified outputs are rejected on read. Internal claim files cannot be downloaded.

## 5. Provenance and actual execution

The original NIST ASD 5.12 local snapshot accessed 2026-09-11 and selection file are retained,
with source content hashes in the original manifest and new bindings. Software versions
and calculation-module hashes are recorded independently. No new external physical data
are imported. License/selection-review states remain those of the original job; numerical
closure does not turn data into reviewed release material.

### Actual execution (2026-10-03)

| Job | Execution | Duration | Outcome |
|---|---|---:|---|
| `web-6d7af19ab24826ad8ff0` | Components for the saved temperature scan | 30.139 s | All 3 cases and 36 windows ready |
| `web-139d49513da2f7d3a181` | UI-submitted column 1/0.5/1.5 CPU scan | 84.911 s | 3 cases, 6 complete 8192-pixel observations, 108 response-window slots |
| Same | Independent source decomposition | 30.444 s | All 3 cases and 36 component windows ready |

The new column scan uses seed `202610035`, one noisy draw per case (3 total), all other
parameters at reference and exposures 0.1 s. No failures or saturated pixels. Maximum
total-spectrum coarse/fine relative L2 is 0.000412970219. Both decompositions retain
180001/360001-point grids, make 8 component CPU propagations and reuse 2 identical
background grid pairs each. Decomposition adds zero draws/fits. Together: 6 decomposed
cases and 72 component windows; do not double-count these with observation-window slots.

Across six cases, maximum fine-grid closure relative L2 is `1.0250648796e-15`, maximum
absolute residual `1.4551915228e-11 counts`; coarse-grid maximum absolute residual is
`1.8189894035e-11 counts`. Component grid checks pass too: maximum line relative L2
`0.000421157846`, continuum `4.0821700092e-6`, both below frozen tolerance 0.001.
These are numerical consistency results for executed cases, not physical-accuracy or
extra-significant-digit claims.

Column-scan line arrays scale by 0.5/1.5 against reference, with 1.5-factor relative L2
residual `1.93e-16`; background and dark arrays are identical pixel by pixel. Actual
751.4652 nm window results (9 native pixels) are:

| Column factor | Selected lines / counts s⁻¹ | Continuum / counts s⁻¹ | Dark / counts s⁻¹ | Total / counts s⁻¹ | Line fraction |
|---:|---:|---:|---:|---:|---:|
| 1.0 | 21747.6108 | 3119.3474 | 0.9000 | 24867.8582 | 0.874527 |
| 0.5 | 10873.8054 | 3119.3474 | 0.9000 | 13994.0528 | 0.777030 |
| 1.5 | 32621.4163 | 3119.3474 | 0.9000 | 35741.6636 | 0.912700 |

Total-rate ratios are 0.5627366/1.4372634, not 0.5/1.5, because continuum and dark remain
fixed. In the temperature scan, selected-line rates at 751.4652 nm are
21747.6108/21564.1426/21897.3710, versus 132647.1522/133464.7033/131972.8684 at
811.5311 nm: direction depends on the line while continuum stays fixed. This is not a
common brightening or a direct electron-temperature diagnosis.

Original temperature core/scan manifest hashes remain `c191bca9…`/`8573b3bc…` without
rewrite; new column core/scan hashes are `4dabc390…`/`c70ef888…`. Temperature/column
component manifest hashes are `3d3cdcc8…`/`1b52dc08…`; complete SHA-256 values remain
in each state/input record. Earlier batch core/prediction snapshots remain
`cdeb7460…`/`f181fcf8…`.

88 targeted tests pass (11 new component tests, 77 related regressions); scoped Ruff and
Mypy pass. Coverage includes switches, closure, dark once, scaling, failure isolation,
source drift, exports/reads, tampering, token and admission bounds. Actual bilingual UI,
case/detail/rate/background-zoom controls were checked; browser warning/error logs are
empty, and screenshots plus both scientific figures were visually reviewed. UI evidence
is in `reports/workbench_components_ui_qa_20261003_v0.1.0/`. This is targeted software/
numerical verification, not whole-repository, security or experimental-accuracy certification.

## 6. Next capability

The next independently reviewable capability is width scanning versus instrument broadening,
using this decomposition to distinguish peak/window-fraction changes from integrated
contribution changes. Instrument-dominated observed width must not be treated as intrinsic
width. This step does not modify saved models or add per-transition fitting/background recovery.
