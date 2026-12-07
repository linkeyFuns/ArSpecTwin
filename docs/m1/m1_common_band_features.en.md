# M1 common-band features and covariance across instruments

This step converts the preceding shared batch's native observations into consistently
defined band vectors. It adds an observation-feature interface, not a new forward or inverse
model. No new conditions, noise draws, fits or training occur; native spectra stay unchanged.

## 1. Position in the project

```mermaid
flowchart LR
    A[Shared conditions / frozen groups] --> B[Saved counts on three native grids]
    B --> C[Common SI band edges / native overlap matrix]
    C --> D[Integrated band count rates]
    C --> E[Masks / actual support / native provenance]
    C --> F[Full band covariance]
    B --> G[Whole-pixel boundary ablation]
    D --> H[Future instrument-aware grouped baseline]
    E --> H
    F --> H
    G --> I[Boundary-treatment comparison]
```

Equal dimensions do not make instruments identical. Response, ILSF, sampling and native
noise remain instrument-dependent. Geometry definitions, units, shapes and eligibility rules
are standardized.

## 2. Mathematics and scope

Native pixel $P_p=[e_p,e_{p+1}]$ and common band $B_j=[b_j,b_{j+1}]$ define

\[
W_{jp}=\frac{|B_j\cap P_p|}{|P_p|},\qquad
y_j=\frac{1}{t}\sum_pW_{jp}c_p.
\]

Native counts $c_p$ are already pixel-integrated, not point spectral densities. A complete
pixel has weight one; multiplying counts by pixel width again would integrate twice.
The feature unit is counts/s per integrated band, not counts/(s·m) or spectral radiance.
Fractional boundary splitting assumes **uniform count density inside a native pixel**. It is
exact for constant density but an explicit approximation for unresolved intrapixel peaks.
A single integrated count cannot reconstruct the unknown subpixel distribution.

Disjoint bands covering the same cropped domain conserve the total. Conservation does not
establish the exact high-resolution integral of each band, or recover unresolved lines.

Stored pixel standard deviations and an explicit conditional-independence assumption give

\[
\operatorname{Cov}(y)=\frac{1}{t^2}W\operatorname{diag}(\sigma_p^2)W^\mathsf{T}.
\]

A shared boundary pixel generates off-diagonal covariance. This conditional covariance
excludes calibration, systematic, atomic-data and subpixel-approximation uncertainties.
Noise-off references retain their stored sigma; this does not assert that a noise-off curve
underwent random sampling. Bands narrower than pixels may yield singular covariance; the
interface does not force inversion or label subdivision as independent new information.

## 3. Switches, ablation and failures

| Setting/status | Contract |
|---|---|
| `projection_mode: fractional_overlap` | Fixed common edges with overlap weights; contribution widths and touched native bounds retained |
| `projection_mode: whole_pixels` | Only pixels wholly inside a band; narrower actual support retained as `ready_native_subset` |
| `write_whole_pixel_ablation: true` | Additional whole-pixel comparison for fractional primary mode; never replaces primary inputs |
| Missing/saturated pixel | Every touched feature is invalid; no coverage-fraction extrapolation |
| Band outside detector | `out_of_domain`, preserved slot with NaN feature |
| Upstream case/sample failure | `upstream_failed`, original truth/group/failure relationships retained |
| Negative usable counts | Preserved, not clipped to zero |

A valid feature requires complete contributing-pixel support and detector-domain coverage.
Invalid values and associated covariance rows/columns remain NaN. `partial_rate_counts_s`
and `partial_covariance_counts2_s2` describe remaining usable pixels for diagnostics only,
not imputed model inputs. Eligibility additionally inherits native rules: noise-off references,
duplicates and failures are not promoted by transformation. All 30 slots remain stored.

Native `split=development` is unchanged. Separate `frozen_split` inherits preassigned
train/validation/test membership. Physical groups, configured truth, exposure and profile
identity remain aligned, with `evaluation_ready=false`.

## 4. Software and usage

- `src/arspectwin/learn/common_bands.py`: numerical core independent of atomic data/M1 solvers.
- `src/arspectwin/datasets/m1_common_bands.py`: build/export/load/replay from saved shared plans.
- `configs/datasets/ar_i_m1_common_bands_v0.1.0.yaml`: thirty disjoint 10 nm bands over 650–950 nm.
- `workflows/report_common_band_features.py`: saved-feature/native-array figures and evidence.

```python
from arspectwin.learn.common_bands import make_band_geometry, extract_common_bands

# Edges in m; exposure in s; counts/sigma pixel-integrated; mask boolean.
geometry = make_band_geometry(pixel_edges_m, common_band_edges_m)
features = extract_common_bands(geometry, counts, sigma_counts, usable_mask, exposure_s)
# features.rate_counts_s / features.valid / features.covariance_counts2_s2
```

Future experimental adapters can call this core; input sigma, masks and conditional pixel
independence remain the caller's responsibility. The current file export accepts saved,
source-bound shared simulation plans.

```powershell
.venv/Scripts/arspec simulate export-m1-common-bands reports/m1_common_band_dataset_20261004_v0.1.0 configs/datasets/ar_i_m1_common_bands_v0.1.0.yaml
.venv/Scripts/arspec simulate validate-m1-common-bands reports/m1_common_band_dataset_20261004_v0.1.0
.venv/Scripts/python workflows/report_common_band_features.py reports/m1_common_band_dataset_20261004_v0.1.0 reports/m1_common_band_features_20261004_v0.1.0
```

Existing destinations cannot be overwritten; another execution requires a new directory.
Write failures preserve state/errors/partial artifacts. Replay projects saved arrays and
compares values, types and shapes exactly, without regenerating spectra or noise.
`load_common_band_dataset(...).view()` defaults to all-slot copies; `eligible_only=True`
explicitly selects model eligibility, without zero-filling or modifying stored values.
Each profile retains full weights, support geometry and native-file hashes.

## 5. Actual artifacts (2026-10-04)

Features have shape `30×30`; conditional covariance has shape `30×30×30`. All slots have
complete features; 15 noisy rows retain eligibility. There are still five physical groups:
three train, one validation and one test. These are not thirty new physical conditions.

| Profile | Stored/eligible rows | Maximum total-count conservation relative difference | Maximum single-band whole-pixel difference | Maximum off-diagonal correlation |
|---|---:|---:|---:|---:|
| sampling-4096 | 10 / 5 | `5.66e-16` | 3.3209% | 0.007287 |
| resolution-2048 | 10 / 5 | `3.31e-16` | 13.0507% | 0.025250 |
| narrow-8192 | 10 / 5 | `2.08e-16` | 0.3912% | 0.001307 |

Conservation independently crops native counts to 650–950 nm, with predeclared tolerance
`1e-12`. Ablation statistics are the maximum `|whole−fractional|/|fractional|` across five
saved expected cases. Crossing pixels are omitted, changing support: this is neither a
measured calibration error nor an estimate of fractional projection's true-spectrum error.
Correlation statistics use all saved observations; the figure shows only the reference,
with its unit diagonal hidden.

![Saved common-band expected features](../../reports/m1_common_band_features_20261004_v0.1.0/common-band-features.png)

![Boundary ablation; panels have different vertical scales](../../reports/m1_common_band_features_20261004_v0.1.0/boundary-ablation.png)

![Off-diagonal shared-pixel correlations](../../reports/m1_common_band_features_20261004_v0.1.0/band-correlation.png)

Responses, ILSFs and sampling still differ. In particular the legacy response-tilt API
defines the fraction at each instrument's own response endpoints: narrow/full-band profiles
do not acquire the same absolute-wavelength slope from the same coefficient. This definition
is preserved, not retrospectively altered or normalized away. Ten-nanometre aggregation also
loses local line shape; it cannot be presumed sufficient to identify all six targets alone.

Feature export has 92 deduplicated input bindings; figure evidence has 102, unchanged before/
after plotting. Feature manifest SHA-256:
`ef84d6e5635387d7feff953ff4e348ce27758dc96dc3790accccfba439292ca1`.
[Artifacts and arrays](../../reports/m1_common_band_dataset_20261004_v0.1.0/common-bands.en.md) ·
[Figure evidence](../../reports/m1_common_band_features_20261004_v0.1.0/common-band-report.manifest.json).

39 distinct targeted tests passed: 16 analytic numerical tests, ten export/figure tests and
13 shared-design regressions. Coverage includes cross-grid constant-density integration,
covariance conservation, negative counts, invalid support, failed jobs, inherited labels/
splits, config/source/array drift including rehashed tampering, overwrite refusal and write
failure preservation. Scoped Ruff and strict new-module/workflow Mypy (`MYPYPATH=src`) passed.
Algebraic fixtures are not atomic/experimental data. No full-repository, experimental-accuracy
or rebuilt-release claim is made.

## 6. Overall progress and next capability

Shared conditions, native datasets and common-band inputs now connect across instruments;
boundary handling and covariance are explicit. Next expand independent joint conditions and
add an instrument-aware grouped baseline. Six-target assessment should also consider local
native line-shape features; numerical count conservation is not proof of identifiability.
