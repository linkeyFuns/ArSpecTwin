# Controlled velocity broadening and instrument resolution

Step146; 2026-10-08. [中文版](m1_velocity_instrument_scan.zh.md).

## 1. Delivered result

Six saved source points × three Gaussian instrument FWHMs produce18 new line-only conditions,
54 regional local diagnostics and three PNG/SVG figure sets. The successful execution took
17.972 s:378 analytic predictions,6 independent numerical propagations and1 source backend
build. No optimization, noise sampling or training.

The two widths are no longer exactly structurally degenerate under the velocity law, but
remain highly correlated at this sampling. Removing12 independent line amplitudes yields
full-band absolute column correlations0.991111–0.993301 and normalized singular ratios
0.057970–0.066815. All18 local matrices have rank2. Velocity-width shape sensitivity falls
as instrument width increases. These results do not establish reliable simultaneous recovery
and do not change instrument defaults.

## 2. Physical definition and distinction from the old audit

The old audit assigned the same wavelength sigma to every line. Here the same LOS velocity
sigma gives different wavelength sigmas:

\[
\sigma_{\lambda,j}=\lambda_j\sigma_v/c,\qquad
\sigma_{\rm comb,j}^2=(\lambda_j\sigma_v/c)^2+
\left[W_{\rm inst}/(2\sqrt{2\ln2})\right]^2.
\]

A single line still determines only combined variance. Distinct wavelengths provide distinct
velocity coefficients in an ideal model, not a guarantee of good finite-pixel numerical
separation. [NIST line shapes](https://physics.nist.gov/Pubs/AtSpec/node20.html) describes
Gaussian Doppler profiles and distinguishes instrumental and intrinsic broadening. This
study directly specifies effective Gaussian LOS velocity sigma, without a thermal conversion;
it is not electron or gas temperature. Excitation temperature controls the existing effective
M1 populations. Air wavelengths retain the explicit local constant-index approximation,
ignoring index dispersion. No pressure/Stark/non-Gaussian velocity/self-absorption extension
is introduced. Source accessed2026-10-08.

```mermaid
flowchart LR
    A[Six saved source points /12 Ar I lines] --> B[Existing M1 radiances]
    A --> C[Velocity sigma to linewise wavelength sigma]
    B --> D[Affine response before convolution]
    C --> D
    E[Three instrument FWHMs] --> F[Gaussian convolution]
    D --> F
    F --> G[Exact native pixel integrals]
    G --> H[18 line-only spectra]
    G --> I[Two-step log-width derivatives / amplitude projection]
    D --> J[Six preselected numerical controls]
    J --> K[Unchanged error thresholds]
    H --> L[Saved arrays / figures / bilingual report]
    I --> L
    K --> L
```

## 3. Controlled design

| Points | Excitation temperature/K | LOS velocity sigma/(m/s) |
|---|---:|---:|
| P1 / P2 | 14500 | 9000 /11500 |
| P3 / P4 | 16500 | 9000 /11500 |
| P5 / P6 | 19000 | 9000 /11500 |

Column density1.1×10¹⁰ m⁻², response tilt0.04, exposure0.4 s. Saved continuum parameters
remain in provenance but are not applied. Gaussian instrument FWHMs0.05/0.10/0.25 nm,
zero Lorentz fraction. Detector200–1100 nm,4096 pixels, uniform width0.2197265625 nm.
Diagnostics use650–950 nm and the650–780 /780–950 nm subdivisions.

**Curves exclude continuum and dark; these are not complete observations.** Dark is included
only in the local weighting expectation, with shot/read/ADC terms. These are synthetic oracle
weights, not measured uncertainty. Changed ILSFs build new line operators, not a reused
old-instrument continuum cache. Source-backend construction reads the existing basis but
never uses it to compute this study's continuum or total observations.

## 4. Reading the figures

![Isolated profiles](../../reports/m1_velocity_instrument_scan_20261008_v0.1.2/intrinsic-convolved-lines.png)

Black dashed: response-weighted intrinsic isolated line. Blue/orange/purple: Gaussian
instrument FWHMs0.05/0.10/0.25 nm. Axes are offset from air line center and density per nm,
not pixel counts. Broadening lowers the peak and spreads the density without changing
integrated line signal. Columns show the actual selected extremes696.543/912.297 nm;
rows showP3/P4.

![Native pixels](../../reports/m1_velocity_instrument_scan_20261008_v0.1.2/native-line-spectra.png)

Counts integrate over each pixel interval. Narrow-looking peaks in a broad-band plot do not
establish adequate continuous-profile sampling.

![Width coupling](../../reports/m1_velocity_instrument_scan_20261008_v0.1.2/width-coupling.png)

Correlation near1 means the two width perturbations change pixels in similar directions.
A small normalized singular ratio means near-degenerate column geometry, not posterior
correlation or absolute uncertainty. Lines between the three discrete conditions are visual
guides; intermediate instrument widths were not simulated.

| Instrument FWHM/nm | Projected log-velocity column norm range |
|---:|---:|
| 0.05 | 149.31–179.61 |
| 0.10 | 65.95–95.56 |
| 0.25 | 22.51–35.97 |

The norms use fixed exposure and the current synthetic weights. Regions also differ in
photon budget, line composition and pixel count; effects cannot be attributed solely to
wavelength span. Independent amplitudes are removed, but continuum, wavelength calibration
and ILSF-shape nuisance are omitted. This is not full multivariate recovery; no intervals.

## 5. Numerical checks and retained execution history

- Two central log steps0.001/0.0005; all18 pass the1% column-change gate, maximum
  1.599×10⁻⁶. Both derivative levels are saved.
- Maximum relative response-weighted line-area error4.446×10⁻¹⁶; no line-only saturation.
- Six preselectedP3/P4×ILSF numerical controls pass unchanged relativeL2≤0.001 and
  active-pixel relative error≤0.007. Observed maxima0.00016622 /0.00469153.
  The other12 conditions were not independently propagated.
- Nine initial mathematical contracts passed6.77 s. Four targeted lifecycle/input contracts
  passed3.96 s, including one updated input recheck; nine tail-comparison contracts passed
  3.11 s. Twenty-one distinct contracts are covered, not a full-repository regression.
  Strict typing for the three finalv2 source files and lint passed.
- Initialv0.1.0 was preparation only. After type-annotation repairs,v0.1.1 stopped on its
  first CPU comparison:147 analytic predictions,1 numerical propagation,2.110 s.
  A far-tail analytic value near−1.3×10⁻³¹¹ counts violated the old strict nonnegative
  comparator. Its failed directory and frozen source remain; no in-place rerun.
- v0.1.2 uses a separate comparison interface admitting analytic negative tails only up to
  1024×the smallest normal float,2.278×10⁻³⁰⁵ counts. CPU reference remains strictly
  nonnegative; ordinary-scale negatives are rejected. No raw-array clipping, peak-floor
  change or error-tolerance relaxation. Across18 spectra,21 pixels retain underflow tails;
  minimum−1.321×10⁻³¹¹ counts. Each condition records count and magnitude. The new
  version completed one execution.

## 6. Interfaces and artifacts

Use`workflows/run_velocity_instrument_scan_v2.py` with
`configs/simulate/ar_i_m1_velocity_instrument_stage146_v0.1.0.yaml`:
`prepare <config> <fresh-directory>`, then`run <directory>`. `status <directory>` checks
saved files without scientific replay. Completed runs cannot execute again. Thev1 module
is retained for failed-run provenance, not the active entry point.

[English results](../../reports/m1_velocity_instrument_scan_20261008_v0.1.2/results.en.md) /
[中文结果](../../reports/m1_velocity_instrument_scan_20261008_v0.1.2/results.zh.md) /
[18 conditions](../../reports/m1_velocity_instrument_scan_20261008_v0.1.2/rows.csv) /
[54 diagnostics](../../reports/m1_velocity_instrument_scan_20261008_v0.1.2/diagnostics.csv) /
[Arrays](../../reports/m1_velocity_instrument_scan_20261008_v0.1.2/velocity-instrument.npz).

State binds inputs, outputs, sources and counters. Scientific artifacts remain unchanged
after creation; visual review is separate. No read-only web registration in this step.
Old science, platform entry points and migration index remain unchanged.

[Separate execution / delivery receipt](../../reports/m1_velocity_instrument_evidence_20261008_v0.1.0/execution-receipt.json)
records successful/failed/prepared history, finite checks and direct figure inspection,
not browser review or human approval.

## 7. Overall progress and next step

Existing chain: source/instrument simulation → paired recovery → noisy robustness → complete
response-constraint comparison → traceable read-only delivery. This adds controlled velocity /
instrument width / native-pixel shape research, not repeated response fits or completion of
the entire annual plan.

Next, hold source and instrument FWHM fixed and vary native pixel density and line-center
phase relative to pixel edges, separating optical resolution from detector sampling. Keep
integrated line-photon budget fixed and explicitly retain per-pixel read-noise differences;
more pixels are not automatically higher physical resolution. Start with bounded forward /
local-information comparisons before deciding on joint width recovery. Not yet executed.
