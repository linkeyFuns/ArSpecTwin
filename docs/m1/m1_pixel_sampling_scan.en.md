# Pixel density and grid-position effects at fixed optical width

Step147;2026-10-08. [中文版](m1_pixel_sampling_scan.zh.md).

## 1. Research question

The previous step changed optical ILSF width. This step fixes Gaussian optical FWHM0.10 nm
and varies detector sampling: how do native pixel integrals change the apparent profile
and local velocity/instrument-width separation? More pixels are not labelled as higher
optical resolution.

```mermaid
flowchart LR
    A[SavedP3/P4 sources /fixed0.10nm optics] --> B[Same continuous convolved spectrum]
    B --> C[2048 /4096 /8192 /16384 pixels]
    C --> D[Four interior grid positions each]
    D --> E[32 native integral conditions]
    E --> F[Shot weights]
    E --> G[Shot Read ADC weights]
    F --> H[Two-step log-width derivatives]
    G --> H
    H --> I[Remove line amplitudes Then instrument-width direction]
    I --> J[Velocity sensitivity /four-phase envelopes]
    K[Two saved baselines and CPU references] --> E
```

## 2. Controlled design

P3/P4 share excitation temperature16500 K and upper-level column density1.1×10¹⁰ m⁻²,
with LOS velocity sigmas9000/11500 m/s. Exposure0.4 s and response tilt0.04 remain fixed
within each source scan. Effective velocity sigma is not converted to gas/electron
temperature. Air wavelengths and the explicit local constant-index approximation remain.
Curves exclude source continuum and dark.

| Native pixels over200–1100 nm | Interior pixel width/nm | Grid shifts in pixels |
|---:|---:|---|
| 2048 | 0.439453125 | 0 /0.25 /0.50 /0.75 |
| 4096 | 0.2197265625 | 0 /0.25 /0.50 /0.75 |
| 8192 | 0.10986328125 | 0 /0.25 /0.50 /0.75 |
| 16384 | 0.054931640625 | 0 /0.25 /0.50 /0.75 |

Interior edges shift toward longer wavelengths byp times the unshifted pixel step. Band
endpoints remain200/1100 nm: first/last pixel widths become(1+p)Δλ /(1−p)Δλ. Interior
widths stay fixed. Endpoint pixels are outside the650–950 nm analysis band. This is a
controlled synthetic geometry, not a claimed physical detector-shifting mechanism.

Nominal grid shift is not each line's actual pixel phase. CSV records containing pixel,
local width and line-center fraction from the left edge. A center exactly on an edge
belongs to the right pixel.

## 3. Native integration and weighting

\[
\mu_i^{\rm line}=tK\int_{e_i}^{e_{i+1}}[R S * G_{\rm inst}](../../../../../lambda)d\lambda.
\]

Response precedes convolution. Sampling changes neither the continuous spectrum nor
integrated band signal. Operators integrate new native edges without interpolation,
resampling or copying old pixel values. The two identical4096/phase0 baselines reuse
stage146 arrays; their weighted derivative/amplitude columns are converted back to raw
count derivatives before applying the present weights. Baseline spectra/CPU controls are
not recomputed.

All densities use the same per-pixel dark rate0.1 counts/s, read sigma3 counts, full
well65535 counts and16-bit ADC. Total line photons, not per-pixel photons, are fixed.
More pixels divide line counts and add total dark/read contributions. This is not a
ranking of real instrument models.

Shot-only weights:sqrt(μ_line+μ_dark). Full weights addσ_read²+q²/12 to variance, whereq
is the full-range ADC step. These are declared expectation-based variance approximations,
not sampled noise or measured uncertainty. Native centers within650–950 nm form the
mask; no old-grid alignment is imposed.

See[NIST line shapes](https://physics.nist.gov/Pubs/AtSpec/node20.html) for Gaussian
Doppler profiles and instrumental/intrinsic broadening distinction. No natural/pressure/
Stark/non-Gaussian extension is added. Accessed2026-10-08.

## 4. Meaning of local information indicators

Central log-velocity/log-ILSF derivatives use steps0.001/0.0005. Weights remain fixed
within a condition. Twelve independent line amplitudes are projected out. With ILSF
fixed, the remaining velocity norm isg_known. Allowing local ILSF perturbation removes
that direction too:

\[
g_{\rm unknown}=g_{\rm known}\sqrt{1-\rho^2}.
\]

ρ is weighted projected column correlation. This is local orthogonal-projection geometry,
not measured inversion-error statistics. Larger norms mean stronger independent velocity
shape changes under this model and weighting. No fits or intervals. Continuum, wavelength
calibration and ILSF-shape uncertainty are omitted.

Four-phase min–max describes a discrete design envelope, not a noise confidence interval
or worst-case guarantee over all continuous phases. Actual line phases differ between
densities and are recorded rather than hidden behind a single pixel-count curve.

## 5. Executed results and figure interpretation

One successful32-condition run took30.794 s:630 new analytic predictions,7 new preselected
numerical convolutions,2 reused baseline conditions and2 reused CPU controls,1 source
backend build and1 parent archive decode. Thirty new plus two reused conditions form the
design. No fitting, random noise or training.

The table uses full shot/read/ADC weights andg_unknown after removing independent
amplitudes and local ILSF direction. Ranges are over four declared grid positions.

| Pixels | P3 sensitivity range | P3 phase max/min | P4 sensitivity range | P4 phase max/min |
|---:|---:|---:|---:|---:|
| 2048 | 3.453–7.609 | 2.203 | 5.803–10.265 | 1.769 |
| 4096 | 5.511–10.002 | 1.815 | 8.297–15.044 | 1.813 |
| 8192 | 11.576–12.923 | 1.116 | 17.349–18.344 | 1.057 |
| 16384 | 15.141–15.164 | 1.001496 | 21.543–21.552 | 1.000419 |

Coarse sampling makes local sensitivity dependent on grid placement. At16384 pixels the
relative four-position span is about0.150% forP3 and0.042% forP4. These are results for this
optical width, two sources and four positions, not a general sufficient-sampling threshold.
Phase spread is not strictly monotone:P4's ratio rises slightly from2048 to4096. Both
sources' four-phase minimum sensitivities rise across this declared density sequence.

![Pixel profiles](../../reports/m1_pixel_sampling_scan_20261008_v0.1.0/pixel-integrated-profiles.png)

Black dashed curves are the same continuous convolved profiles. Top compares pixel density;
bottom compares grid positions at2048 pixels. Stairs show counts divided by actual pixel
width, not interpolation-based reconstruction. Counts/nm exceeding65535 does not mean a
pixel exceeds full well; the saturation gate uses actual counts. Columns show local windows
around696.543/912.297 nm.

![Local sampling information](../../reports/m1_pixel_sampling_scan_20261008_v0.1.0/phase-width-information.png)

Colors/numbers areg_unknown with a shared scale. Grid shift on the horizontal axis is not
each line's actual phase. Compare weights for the same source/position to see read/ADC
sensitivity cost, not independent random observations.

![Density and weighting](../../reports/m1_pixel_sampling_scan_20261008_v0.1.0/density-noise-envelopes.png)

Solid/dashed curves are four-phase minimum/maximum, shading a declared-grid envelope.
Connecting discrete densities is a visual guide, not intermediate simulations. Full-noise
sampling gains did not reverse within this tested range. This does not establish unlimited
improvement or a universal16384-pixel optimum. Defaults remain unchanged.

## 6. Numerical and software delivery

Nine controls(7 new+2 reused) pass unchanged relativeL2≤0.001 and active-pixel relative
error≤0.007. Observed maxima0.000172235 /0.002489614. The other23 conditions are not
independently propagated. All64 weighted local matrices have rank2; maximum two-step
column change2.837×10⁻⁶ passes the inherited1% gate. Maximum line-area relative error
4.443×10⁻¹⁶; no32 line-only conditions saturate. Frozen subnormal-tail handling retains
raw arrays without clipping.

Twenty new contracts passed once in5.86 s, covering geometry/actual line positions/weight
scaling/reuse design/metadata-only preparation/state inventory/overwrite and replay refusal.
Final strict typing for5 sources and lint for6 code/test files passed. Initial style/type
repairs preceded preparation. A later read-only audit script needed import-type routing
repairs, not scientific changes. An initial inline audit command was rejected by PowerShell
quoting before execution; the subsequent finite saved-file audit succeeded, without replay.

Seventeen artifacts:3PNG/SVG sets,4CSV,bilingual results,arrays,inputs,manifest,state and
run claim. Delivery checked238 array fields' shapes/finiteness,809 source bindings and
file hashes. Both reused spectra/CPU controls exactly match stage146 saved arrays.
The audit opened the new and parent archives once each, with no forward calls, fits or
figure regeneration. Three PNGs directly reviewed, not browser review/human approval.

Active entry:`workflows/run_pixel_sampling_scan.py`; configuration:
`configs/simulate/ar_i_m1_pixel_sampling_stage147_v0.1.0.yaml`. Use
`prepare <config> <fresh-directory>` then`run <directory>`; completed directories cannot
rerun. `status <directory>` is metadata/inventory only.
`workflows/check_pixel_sampling_delivery.py <directory>` performs the finite saved audit.

[English results](../../reports/m1_pixel_sampling_scan_20261008_v0.1.0/results.en.md) /
[中文结果](../../reports/m1_pixel_sampling_scan_20261008_v0.1.0/results.zh.md) /
[Conditions](../../reports/m1_pixel_sampling_scan_20261008_v0.1.0/conditions.csv) /
[Actual line phases](../../reports/m1_pixel_sampling_scan_20261008_v0.1.0/line-pixel-phases.csv) /
[Sensitivity](../../reports/m1_pixel_sampling_scan_20261008_v0.1.0/width-diagnostics.csv) /
[Phase envelopes](../../reports/m1_pixel_sampling_scan_20261008_v0.1.0/phase-envelopes.csv).

[Separate execution/delivery receipt](../../reports/m1_pixel_sampling_evidence_20261008_v0.1.0/execution-receipt.json)
records the single scientific run, reuse scope, finite checks and figure review without
rewriting scientific artifacts.

## 7. Overall progress and next step

Stage146 changed instrument width; this step changes native density/grid position at fixed
optical width. Controlled data now separate these effects. Existing source/instrument forward
models, paired recovery, noisy robustness, response comparisons and read-only delivery remain.
The annual plan is not wholly complete.

Next build a bounded dual-width recovery interface using the saved noiseless spectra to
compare known ILSF with jointly estimated ILSF. Declare positive bounds, starts and budgets;
retain coupling/instability states. Test recovery on these saved synthetic spectra without
changing platform defaults or repeating this grid scan. Not yet executed.
