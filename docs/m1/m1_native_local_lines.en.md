# M1 native local-line features and cross covariance

Executed on 2026-10-04. Local features now come from the two saved native-pixel batches,
adding an observation interface distinct from broad bands. No spectra, noise realizations
or models were regenerated/trained; the previous two regression baselines remain frozen.

Actual outputs are `132×60` local features, `132×60×60` conditional covariance and
`132×30×60` common–local cross blocks. All 132 rows are complete; 66 remain eligible.
Physical groups and pre-frozen partitions are unchanged. Execution of this interface does
not yet demonstrate better excitation-temperature or intrinsic-width predictions.

## 1. Purpose and project position

The 10 nm band baseline predicted density and background amplitude but remained weak for
temperature and intrinsic width. This step retains local integrals and pixel-centre shape
information around each selected line for a separate input-ablation comparison. It is a
detector-feature interface, not a new plasma model or line-intensity/width estimator.

```mermaid
flowchart LR
    A[Bound catalog line positions] --> D[Fixed local windows and linear operator]
    B[Nominal ILSF and native pixel edges] --> D
    C[Saved counts / sigma / masks / exposure] --> E[Local features and full conditional covariance]
    D --> E
    C --> F[Existing common-band features]
    D --> G[Common–local cross covariance]
    C --> G
    F --> H[Next: three-input grouped prediction comparison]
    E --> H
    G --> H
    I[Original truth / physical groups / frozen partitions] --> H
```

Truth is retained for labels and identity checks, not used to calculate windows, background
templates or operators. Excitation temperature remains an M1 selected-upper-level parameter,
not electron temperature.

## 2. Fixed windows and whole native pixels

The catalog preserves the 12 Ar I transitions already used by the source model, in bound
order with stable IDs, wavelength medium and SI metre coordinates. Lines are not reselected
by feature magnitude or prediction error. At catalog wavelength $\lambda_0$:

\[
h=\max(2\,\mathrm{FWHM}_{\mathrm{ILSF,nominal}},\;2\,\max_p\Delta\lambda_p),
\qquad u_p=(\lambda_{p,\mathrm{center}}-\lambda_0)/h.
\]

The main window is $[-h,h]$, core $[-h/4,h/4]$ and sidebands $[-3h,-2h]$ and $[2h,3h]$.
Coefficients are fixed in configuration, not adjusted using intrinsic-width truth,
temperature, density or true response tilt.

Primary `native_centers` integrates entire pixels whose **centres** fall in a requested
interval. This differs from `whole_pixels` containment of both edges; actual support can
extend roughly half a pixel beyond the request. Requested/native edges, region pixel counts
and dependency masks are saved. Counts are already pixel integrals, so they are not multiplied
by pixel width again; division by exposure happens once.

The separate `fractional_uniform` edge ablation splits counts by pixel-overlap fraction,
explicitly assuming uniform within-pixel count density. It adds no subpixel resolution and
does not replace the primary result. Both modes use native pixel centres for shape weights,
not an interpolated fine grid.

## 3. Five linear features per catalog line

Let $r=c/t$ be native pixel rates and $S$ the two sideband sum rows. For one line, use the
dimensionless native background basis:

\[
D_p=\frac{\Delta\lambda_p}{h}[1,u_p],\qquad
\hat\beta=(SD)^{-1}Sr.
\]

This is affine template interpolation defined by two sideband integrals, not fitting true
source continuum. For raw sum/shape row $q$, background prediction is $qD\hat\beta$ and
the contrast is $q[I-D(SD)^{-1}S]r$. A degenerate sideband design or condition number above
`1e8` retains an explicit failure; no arbitrary inverse is used.

| Feature | Raw row $q$ | Interpretation |
|---|---|---|
| `sideband_contrast_rate_counts_s` | Main-window sum | Signed main integral relative to sideband template |
| `core_contrast_rate_counts_s` | Core sum | Core integral relative to the same template |
| `first_scaled_center_moment_rate_counts_s` | Main weights × $u_p$ | Pixel-centre first shape contrast about catalog wavelength |
| `second_scaled_center_moment_rate_counts_s` | Main weights × $u_p^2$ | Pixel-centre second shape contrast about catalog wavelength |
| `sideband_background_window_rate_counts_s` | Main-window template prediction | Two-sideband interpolation into the main window |

All units are counts/s because $u_p$ is dimensionless. Twelve lines give 60 features.
The first/second quantities are not means/variances of a normalized distribution. The API
does not compute `sqrt(M2/M0)` and call it intrinsic width. Valid negative counts/contrasts
remain signed; small denominators are not deleted to make ratios convenient.

An affine native background $r=D\beta$ cancels in the four contrasts, a defined numerical
test. Real local backgrounds may curve, and sidebands can contain line wings or other lines;
this algebraic property does not establish accurate physical continuum removal. Neighbor
diagnostics only count other **selected line centres** in actual support. Zero does not
prove absence of wings or other contamination.

## 4. Masks, covariance and joint use

The 60 features are $z=Ac/t$, including sideband subtraction and shape weights. With stored
pixel sigma and the inherited conditionally independent native-pixel assumption:

\[
V_{\mathrm{local}}=\frac{1}{t^2}A\operatorname{diag}(\sigma_p^2)A^\mathsf{T},\qquad
C_{\mathrm{common,local}}=\frac{1}{t^2}W\operatorname{diag}(\sigma_p^2)A^\mathsf{T}.
\]

$W$ is the existing common-band operator. Saved blocks form the full 90-dimensional covariance:

\[
V_{90}=\begin{bmatrix}V_{\mathrm{common}}&C_{\mathrm{common,local}}\\
C_{\mathrm{common,local}}^\mathsf{T}&V_{\mathrm{local}}\end{bmatrix}.
\]

This excludes calibration systematics, atomic-constant uncertainty, sideband-model bias and
within-pixel uniform-density approximation error. Positive covariance does not establish
identifiability of the six physical targets.

Missing/saturated dependent pixels produce NaN features and covariance rows/columns with
`incomplete_pixels`; outside-detector support is `out_of_domain`; upstream failures remain
`upstream_failed`. Partial sums are diagnostic only, not completed inputs. Missing main
pixels need not invalidate a background feature depending only on sidebands; dependencies
are recorded separately. Row eligibility still requires original common-feature eligibility
and all local features usable. All slots, duplicate pointers and labels remain retained.

## 5. Actual outputs and figures

| Item | Actual result |
|---|---:|
| Retained / complete / eligible rows | 132 / 132 / 66 |
| Distinct physical groups | 21 |
| Train / validation / test groups | 15 / 3 / 3 |
| Eligible rows by partition | 48 / 9 / 9 |
| Slots / eligible per instrument | 44 / 22 |
| Local / covariance / cross-block shapes | `132×60` / `132×60×60` / `132×30×60` |
| Cross-batch duplicate noise-off references retained | 3 |
| New forward / draws / physical recovery / model training | 0 / 0 / 0 / 0 |

| Instrument | h / nm | Main pixels | Core pixels | Pixels per sideband | Lines with another selected centre in support |
|---|---:|---:|---:|---:|---:|
| narrow-8192 | 0.200000 | 11 | 2–3 | 5–6 | 0 |
| resolution-2048 | 0.878906 | 4 | 1 | 2 | 0 |
| sampling-4096 | 0.439453 | 4 | 1 | 2 | 4 |

For sampling-4096, the 750.3869/751.4652 nm and 810.3693/811.5311 nm pairs put another
selected line centre in a sideband. These four records remain; they are not relabeled pure
background or removed. Both broad-coverage instruments have one-pixel cores; postprocessing
cannot claim new subpixel detail.

Eligible rows give maximum absolute common–local conditional correlations of
`0.841873 / 0.889033 / 0.898844`, in table order. Cross blocks cannot be ignored to treat
the inputs as independent observations. Minimum relative eigenvalues of the joint 90-dimensional
covariance are `3.67859e-4 / 1.05295e-5 / 7.09600e-5`; these eligible rows satisfy the recorded
`1e-12` relative PSD tolerance.

Maximum absolute differences between native and fractional saved expected features are
`30507.22 / 20412.80 / 42031.64 counts/s`, in the same instrument order over all its slots/features.
These are support/edge ablation differences on the same observations, not accuracy against
a high-resolution true spectrum. Near-zero shape quantities also make per-feature percentage
differences unhelpful. Both modes remain saved; windows were not changed after these results.

![Fixed-reference local windows and native sampling](../../reports/m1_native_local_line_figures_20261004_v0.1.0/local-windows.png)

The fourth catalog line and first-source noise-off reference are pre-fixed. Blue shading:
main; orange: core; grey: sidebands; dashed line: catalog wavelength. Background uses the
native region weights. Panels have separate local vertical scales and uninterpolated curves;
peak heights are not cross-instrument source-radiance comparisons. The lower right sideband
shows the neighbor contribution. Original export axes included whole-spectrum extrema and
compressed the local peak; that figure remains intact. The locally scaled display is separate
and does not rewrite data.

![Signed local features for every retained slot](../../reports/m1_native_local_lines_20261004_v0.1.0/local-feature-overview.png)

The overview shows main/core/second contrasts. Colors use asinh relative to fixed 1 counts/s
for display, not training standardization or prediction error. All 132 slots appear; the
dashed line separates source batches. Grey means missing, not zero; no actual row is missing
here. Negative values can reflect noise or sideband/neighbor contributions and were not clipped.

## 6. APIs, evidence and reproduction

Numerics: [native_local_lines.py](../../src/arspectwin/learn/native_local_lines.py).
Export/replay: [m1_local_lines.py](../../src/arspectwin/datasets/m1_local_lines.py).
Read-only display/diagnostics: [m1_local_line_report.py](../../src/arspectwin/datasets/m1_local_line_report.py).
Algorithms live in package APIs; workflows only call them. A notebook is not the sole implementation.

Actual outputs: [artifact guide](../../reports/m1_native_local_lines_20261004_v0.1.0/local-lines.en.md),
[full arrays](../../reports/m1_native_local_lines_20261004_v0.1.0/local-lines.npz),
[every row/status](../../reports/m1_native_local_lines_20261004_v0.1.0/sample-index.csv).
Per-instrument geometry contains primary/ablation operators, requested/native bounds, region
weights, pixel counts, neighbor diagnostics and masks. `local_cpu_expected_rate_counts_s` is
explicitly an expectation diagnostic, not noisy training input. `view(eligible_only=False)`
defaults to all slots; eligibility filtering must be requested.

The data bind 178 sources; the separate display report binds 191. Source hashes remain unchanged.
Dataset manifest SHA-256: `63b9693825cd9f2b200dd1522cd08b78300b713248737e91814edddde1f852cd`.
Display manifest SHA-256: `76a1f1844d2d8d36251e124fc33eccb2964de62bb816855f7066045f1674ddc3`.

```powershell
# Read-only replay from saved native pixels; no new spectra or training.
.venv/Scripts/python -m workflows.export_native_local_lines validate reports/m1_native_local_lines_20261004_v0.1.0

# New exports require nonexistent directories; already executed this step.
.venv/Scripts/python -m workflows.export_native_local_lines export configs/datasets/ar_i_m1_native_local_lines_v0.1.0.yaml reports/another_new_local_dataset

# Display reads saved arrays without reprojecting; also requires a separate new directory.
.venv/Scripts/python -m workflows.report_native_local_lines reports/m1_native_local_lines_20261004_v0.1.0 reports/another_new_local_figure_report
```

Forty-one distinct targeted tests passed: 17 numerical, seven file/switch/failure-preservation,
two read-only display and 15 inherited group-module regressions. Fixtures are explicitly
algebraic observations/catalogs, not invented atomic or experimental data. Scoped Ruff and
strict Mypy pass. Actual feature replay passed and both displays were inspected. No
whole-repository test or release-wheel rebuild/validation is claimed. The atomic source remains
NIST ASD 5.12, accessed 2026-09-11 with its existing content hash, rights unknown and line
selection pending human review. No new external physical source or redistribution approval entered.

## 7. Overall progress and next capability

Multi-instrument simulation now feeds both common-band and local-feature branches with actual
arrays, while earlier models remain frozen. Local shape still includes instrument broadening,
sampling and background; it is not automatically intrinsic width.

Next, compare grouped predictions using common-only, local-only and combined inputs. Retain
equal-group weights and train-only transforms, pre-fix candidates and target-wise metrics,
and preserve each branch and failure. Test whether excitation temperature and intrinsic
standard deviation improve rather than assume they will. Already viewed development
partitions remain development, not newly unseen final scientific evaluation.
