# Wavelength-dependent intrinsic Gaussian widths: API, numerics and same-state ablation

Stage117; 2026-10-05. [中文版](m1_velocity_width.zh.md). This extends forward simulation without refitting old observations or changing frozen code/results.

## 1. Capability

The old fast M1 forward model uses one wavelength-domain Gaussian standard deviation for every line. Existing source-spectrum APIs already accept linewise widths. This step adds an explicit width law and a compatible native-pixel operator, preserving the source implementation.

| Switch | Explicit input | Intrinsic standard deviation | Role |
|---|---|---|---|
| `constant_wavelength` | `constant_sigma_m`, m | Same for all lines | Disabled-law ablation reproducing the old model |
| `constant_velocity` | `velocity_sigma_m_s`, m s^-1 | Proportional to line center | First-order Doppler model for a zero-mean Gaussian LOS distribution |

Inputs are mutually exclusive. Both quantities are standard deviations, not FWHM or a Doppler b parameter. There is no bulk line-center shift.

```mermaid
flowchart LR
    A[Pinned atomic snapshot and 12 Ar I lines] --> B[Old M1 integrated radiances]
    C{Intrinsic width switch} --> D[One wavelength sigma]
    C --> E[LOS velocity sigma to linewise wavelength sigmas]
    B --> F[Gaussian source lines]
    D --> F
    E --> F
    F --> G[Pre-ILSF response / fixed Gaussian ILSF / native pixels]
    H[Saved continuum basis] --> I[Lines + continuum + dark counts once]
    G --> I
    I --> J[Same-state differences and two-grid CPU reference]
```

## 2. Physical definition and scope

For a zero-mean Gaussian LOS velocity with standard deviation σ_v, the first-order relation is

\[
\delta\lambda\simeq\lambda_0v/c,\quad
\sigma_{\lambda,j}=\lambda_j\sigma_v/c,\quad
\mathrm{FWHM}_{\lambda,j}=2\sqrt{2\ln2}\,\sigma_{\lambda,j}.
\]

The unit-area line density is

\[
\phi_j(\lambda)=\frac{\exp[-(\lambda-\lambda_j)^2/(2\sigma_{\lambda,j}^2)]}
{\sqrt{2\pi}\sigma_{\lambda,j}}.
\]

Changing width redistributes, rather than changes, the supplied integrated radiance. See the [NIST line-shape reference](https://physics.nist.gov/Pubs/AtSpec/node20.html) for Gaussian thermal Doppler broadening and the [NIST metre definition](https://www.nist.gov/si-redefinition/meter) for the exact SI speed of light. The run records the existing SciPy constant's version, access date, implementation hash and value-content hash.

Excitation temperature controls effective upper-state populations; velocity standard deviation controls shape. Only under a separately declared purely thermal emitter model and particle mass could σ_v²=k_B T_emitter/m be used to discuss a kinetic emitter temperature. No such conversion is performed here. This is neither electron-temperature inference nor a velocity computed from excitation temperature.

The implementation requires `σ_v/c≤10^-3` as an explicit first-order approximation domain, not an experimental bound or universal accuracy guarantee. Relativistic profiles, non-Gaussian velocity distributions, bulk shifts, natural/collisional/Stark Lorentz widths and self-absorption are outside scope.

The saved task uses air wavelengths. `air_constant_index_approximation` must be explicitly selected; it neglects refractive-index dispersion. Vacuum input uses `vacuum`; atomic/instrument/law medium inconsistencies are rejected. The existing M1 line-radiance wavelength convention remains unchanged, rather than silently replacing air data with vacuum data.

## 3. Native-pixel operator

Each line now has combined Gaussian variance `s_j²=σ_λ,j²+σ_inst²`. The fast contract still requires constant Gaussian ILSF, affine response and a linear detector. Response is applied before convolution, not as a tilt of output pixels.

For `R(λ)=R_j+R′(λ−λ_j)`, a pixel receives, per unit integrated radiance,

\[
R_j[\Phi(z_{\rm hi})-\Phi(z_{\rm lo})]
+R'\frac{\sigma_{\lambda,j}^2}{s_j}
[\varphi(z_{\rm lo})-\varphi(z_{\rm hi})].
\]

The second term retains the pre-ILSF first moment. The new operator replaces the scalar intrinsic width by a linewise vector. Upper-tail survival differences avoid cancellation of CDFs rounded to one. Dark counts are added once after summing lines. The total prediction then adds the unchanged saved continuum-rate basis; no new continuum corners are propagated.

## 4. Same-state comparison

The inherited task has4096pixels over200–1100nm,12selected Ar I lines, a650–950nm fit window with1365active pixels per eligible observation, and a nominal100pm Gaussian ILSF FWHM. Source state, response, continuum, exposure, observations, sigmas and masks are unchanged.

At the predeclared800nm pivot, set `σ_v=c σ_saved/800nm` so both laws have the same pivot width. The pivot is a comparison convention, not a new atomic line, measured velocity or fitted result.

| Observation index | Saved / constant sigma | Matching velocity sigma | Velocity-law line-sigma range | Weighted model-change L2 |
|---:|---:|---:|---:|---:|
| 1 | 21.7566pm | 8153.082m s^-1 | 18.9430–24.8106pm | 1.594655 |
| 3 | 20pm | 7494.811m s^-1 | 17.4136–22.8074pm | 1.498630 |

These velocities match old simulation widths and are not measurements of neutral thermal speeds. Some derived line sigmas fall below the old20pm fitting bound; that follows the new law. No new inference uses the old support and no old bound is widened.

Constant mode reproduces saved predictions at`rtol=10^-12, atol=10^-10counts`. Velocity mode's maximum pixel changes are1.1106/1.0198original sigma units. L2 is the norm over all fit pixels, not per-pixel RMS, confidence or detection significance.

Fixed-state χ² changes are−0.2803/−4.1890 relative to the saved reference. Parameters have not been refitted, and the observations were produced by the old simulation chain. These numbers do not establish model preference, velocity identifiability or physical accuracy.

![Width laws and unit-area source profiles](../../reports/m1_velocity_width_comparison_20261005_v0.1.0/velocity-width-laws.png)

Blue is constant wavelength width; orange is constant velocity. The laws match at800nm. Unit-area profiles get taller when narrower and lower when wider. The two constant-width profiles overlap by construction. Connecting line-width markers is a reading aid, not interpolation of detector observations.

![Native pixel counts](../../reports/m1_velocity_width_comparison_20261005_v0.1.0/velocity-width-native.png)

These are original pixel stairs near696.5431/912.2967nm. Pixel spacing is about219.727pm; count curves are close, so the following plot magnifies their differences. Gray is the saved noisy observation; no new noise is generated.

![Weighted changes relative to saved reference](../../reports/m1_velocity_width_comparison_20261005_v0.1.0/velocity-width-differences.png)

The ordinate is `(new prediction−saved reference prediction)/original sigma`, not a residual to the observation. Only original pixel centers are connected; no resampling occurs.

## 5. CPU reference, tests and execution scope

Two source grids were fixed before execution:180001/360001points,5/2.5pm steps. Each of four eligible cases uses two full CPU **line-source** propagations, totaling8. These compare pre-saturation expected counts with response, ILSF, pixel integration and dark counts. No new full CPU line-plus-continuum propagation is claimed; the continuum retains its previous CPU provenance/admission.

| Check | Actual maximum | Declared tolerance |
|---|---:|---:|
| Fast line counts vs fine CPU, relative L2 | 8.0405×10^-5 | 10^-3 |
| Same, active maximum relative difference | 2.1297×10^-3 | 7×10^-3 |
| Coarse/fine grids, relative L2 | 2.3942×10^-4 | 10^-3 |
| Coarse/fine, active maximum relative difference | 6.5747×10^-3 | 7×10^-3 |

Active pixels satisfy`CPU line signal>max(1count, peak×10^-3)`. The inherited ILSF truncation-mass setting is10^-3. Fine-grid source area errors are at most2.22×10^-16 for these cases, not a universal error bound. The coarse/fine maximum-relative result is near tolerance; narrower lines, finer detectors and new instruments require their own admission checks.

Eight declared slots remain:4compared and4source_blocked. Execution uses4fast line predictions,1saved-corner builder and26bounded NPZ item reads. Guards cover28forbidden fit/noise/learning/legacy-forward aliases and19CPU aliases; only the explicitly budgeted comparison CPU entry is enabled. Forbidden calls and truth-array reads are zero.10.289s is this execution-plus-figure time, not a benchmark.

49new tests plus34related tests:83passed in16.58s. Ruff checks ten files; strict Mypy checks six sources; CLI help passes. Coverage includes width scaling, area/variance, disabled-law equivalence, dark-once accumulation, affine first moments, independent CPU geometric probes, medium consistency, invalid inputs, source drift and retained failure states. No full-repository suite was run.

Tests preceded implementation. The initial scoped command referenced a nonexistent old test file and exited4 without running tests. That command was corrected; the [initial receipt](../../reports/m1_velocity_width_evidence_20261005_v0.1.0/software-checks-initial-command.json) remains, and the [final receipt](../../reports/m1_velocity_width_evidence_20261005_v0.1.0/software-checks.json) records83passes. No tolerance relaxation or scientific rerun followed.

## 6. API, artifacts and future integration

```python
from arspectwin.spectra.gaussian_width_law import GaussianWidthLaw

law = GaussianWidthLaw(
    mode="constant_velocity",
    velocity_sigma_m_s=1000.0,  # Explicit simulation input, not an experimental default.
    wavelength_coordinate="vacuum",  # Saved air task requires the explicit air approximation.
)
sigmas_m = law.line_sigmas_m(line_centers_m)
```

`M1WidthSourceState` provides named SI fields. `predict_counts_SI(state, law, exposure_s)` separates source state from width law; it does not silently reinterpret the third coordinate of an old parameter array as m s^-1. Kelvin excitation temperature is converted to eV only at the legacy atomic API boundary. Algorithms remain in package modules:

- [Width law](../../src/arspectwin/spectra/gaussian_width_law.py), [linewise pixel operator](../../src/arspectwin/instrument/linewise_gaussian.py), [named forward API](../../src/arspectwin/infer/m1_width_law_forward.py).
- [Same-state comparison](../../src/arspectwin/simulate/m1_velocity_width_comparison.py), [saved-only figures](../../src/arspectwin/simulate/m1_velocity_width_figures.py), [declared configuration](../../configs/simulate/ar_i_m1_velocity_width_comparison_v0.1.0.yaml).

```powershell
.venv/Scripts/python.exe -X utf8 -m workflows.run_velocity_width_comparison run configs/simulate/ar_i_m1_velocity_width_comparison_v0.1.0.yaml reports/my_new_velocity_comparison
.venv/Scripts/python.exe -X utf8 -m workflows.run_velocity_width_comparison status reports/my_new_velocity_comparison
```

Run requires a new output directory; overwrite, automatic resume and old-task mutation are disallowed. Status only checks saved files. Case topology, grids, call budgets and657source bindings are frozen before science. Failed rows keep status/partial values; unexecuted rows retain nulls. The atomic snapshot preserves NIST ASD5.12,2026-09-11access and source/content hashes. Pending human parsing review and unknown data-license status are not superseded by these numerical passes. This is an internal research prototype, with no newly imported third-party code/physical data and no release-license approval claim.

Artifacts: [Chinese result](../../reports/m1_velocity_width_comparison_20261005_v0.1.0/velocity-width.zh.md) / [English result](../../reports/m1_velocity_width_comparison_20261005_v0.1.0/velocity-width.en.md), [48linewise SI rows](../../reports/m1_velocity_width_comparison_20261005_v0.1.0/velocity-width-lines-SI.csv), [execution receipt](../../reports/m1_velocity_width_evidence_20261005_v0.1.0/execution-receipt.json).

## 7. Overall progress and next step

The platform chain is unchanged. Forward simulation now has two explicit, ablatable intrinsic-width laws, admitted against CPU for these four eligible states. Velocity recovery and a second free instrument width are not introduced; this is not a new temperature diagnostic.

Next, integrate the named velocity-width API into an independent recovery experiment under fixed ILSF. Compare recovered parameters, residuals and shifts across the two width hypotheses. Declare velocity-unit bounds/starts rather than reusing old wavelength-unit bounds, retain failures, and provide bilingual documentation and figures.
