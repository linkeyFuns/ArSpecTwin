# Same-upper-state branching and background-separation ablation

## Delivery

New modules `src/arspectwin/learn/branch_features.py` and
`src/arspectwin/learn/m1_branch_ablation.py` identify atomic-source-bound branching pairs,
derive response proxies and conditional background descriptors, and execute three learning
arms. Existing simulation, both prior models and artifacts are unchanged. Atomic inputs and
energy conventions are not rewritten. No spectra, noise or experimental data were generated.
The base model is reused; two new arms fit ten alpha candidates in total.

```mermaid
flowchart TD
    A[Bound atomic snapshot + line selection] --> P[Two same-upper pairs]
    D[132 observations / 40 saved summaries] --> L[Positive line integrals]
    P --> R[Branch ratios corrected for A/lambda]
    L --> R
    R --> E[Pair response proxies / geometry-weighted combination]
    E --> B[Approximate observed-background division]
    D --> B
    D --> O[Base: reused 40-feature model]
    E --> C[Branch: 45 features]
    B --> F[Branch + background: 48 features]
    O --> V[Validation-only arm choice]
    C --> V
    F --> V
    V --> H[Freeze / development-holdout report]
```

These are observation descriptors, not new plasma processes, an accelerated forward backend
or independent calibration. Separation adds information for distinguishing response/background;
it does not establish unique, stable, unbiased recovery of both parameters.

## Provenance and physical relationship

Source upper-level IDs identify pairs without manually invented Einstein coefficients.

| Pair | Summary indices | Current energy-radiance ratio |
|---|---:|---:|
| 696.5431 / 826.4522 nm | 0 / 10 | 0.496316015 |
| 706.7218 / 738.3980 nm | 1 / 2 | 0.467096588 |

The existing optically thin, isotropic emission code uses

$$
L_i=\frac{hc}{4\pi}N_u\frac{A_i}{\lambda_i},\qquad
K_{ij}=\frac{L_i}{L_j}=\frac{A_i/\lambda_i}{A_j/\lambda_j}.
$$

Same-upper-state lines share $N_u$, which cancels. Their ideal ratio does not need upper-state
population or an identification of excitation temperature with electron temperature; this differs
from a usual cross-upper-state temperature-sensitive ratio. Ratios match the existing
`transition.wavelength_nm` energy convention in `spectra/atomic.py` and `spectra/lines.py`.
The snapshot/instrument use air wavelengths. This preserves the old convention for simulated
method comparisons, not a claim that air wavelength is physical photon vacuum wavelength.
The existing air/vacuum energy-review item is not resolved. Future convention changes require
regenerating relevant data/features, not silently mixing old models.

This equation is consistent with the current energy-radiance-to-count conversion and flat base
response. Unknown response, quantum efficiency or other count conventions need their own
contracts before using these ratios with experiments. Absorption, overlap, finite windows,
background errors and A-value uncertainties can change observed ratios. A uncertainties and
correlations are not propagated here; these are not fully uncertainty-qualified calibrations.

Inherited source: NIST ASD 5.12, accessed 2026-09-11. Raw SHA-256:
`a98efe5112c01c55deb85c2e3583f5e0e8989b8233f5276480338e49d0c03cb5`.
Processed snapshot SHA-256:
`5a1c04be247515078c503109972ba6b2e819f90a54dbcda4a3b04ffa0788a28f`.
Rights remain unknown and line selection pending human review; release boundaries are unchanged.

## Features and failures

For $R(\lambda)=1+r x(\lambda)$, coordinate $x$ uses instrument response endpoints, currently
200–1100 nm, not the 650–950 nm plotting window. Let $I_i$ be the background-subtracted
pixel-integral rate:

$$
k_{ij}=\frac{I_i/I_j}{K_{ij}},\qquad
\widehat r_{ij}=\frac{1-k_{ij}}{k_{ij}x_j-x_i}.
$$

Five added features are two log corrected ratios, two pair response proxies and one combined
proxy. Fixed $(x_j-x_i)^2$ weights favor greater wavelength leverage; these are geometric,
not rigorous inverse-variance uncertainty weights. Nonpositive/nonfinite integrals invalidate
their features. Near-singular denominators, nonfinite proxies or $|\widehat r|\ge1$ invalidate
response features without clipping. Finite log ratios may remain valid. Raw pair estimates
are saved for audit. No accepted pair means the combination is invalid, handled by train-only
missing-value imputation.

Background separation is conditional on the combined response proxy:

$$
q^{corr}(\lambda)=\frac{c(\lambda)/t-d_{dark}}{1+\widehat r x(\lambda)}.
$$

Dark rate comes from the bound assumed instrument, currently 0.1 counts/s, not a measurement.
Fit $q^{corr}=a_0+a_1x_s+a_2x_s^2$ away from lines, with source coordinate from the bound
preview domain, also 200–1100 nm here. Three features are log detector intercept,
$a_1/a_0$ and $a_2/a_0$. Missing response, nonpositive factors, insufficient background,
rank failure or nonpositive intercept retain explicit statuses.

For an ideal affine product with flat base response and no convolution, correct $r$ allows
$a_1/a_0$ to recover background slope; a numerical test verifies this ideal relation.
The actual forward model multiplies response before ILSF, whereas this descriptor divides
observed pixels. It is not exact deconvolution or a new exact backend and remains affected
by convolution, noise and background estimation. Nonlinear detectors or nonflat base-response
configs are explicitly rejected. Current source and response coordinates are identical, so
background shape $(1+r x)(1+b x)$ alone is unchanged by exchanging $r,b$. Branch information
adds response constraints but its noisy proxies do not automatically remove all coupling.

## Ablation and switches

| Arm | Features / masked-input channels | New fits | Contract |
|---|---:|---:|---|
| `base` | 40 / 80 | 0 | Identity-validated reused summary model |
| `branch` | 45 / 90 | 5 | Base plus five branching descriptors |
| `branch_background` | 48 / 96 | 5 | Plus three conditional background descriptors |

Disable both config flags to retain only base; enable branching alone for two arms; enable
both for the complete sequence. Background on with branching off is rejected because it
depends on the response proxy. This is not an independent two-factor four-cell experiment.
Branch-minus-base observes the added branching descriptors; combined-minus-branch observes
conditional background gain. Each new arm uses train-only transforms and the same five-alpha
validation selection. No validation refit or test-driven winner change occurs.

## Executed result

Inherited noisy rows: 75/12/12; independent groups: 25/4/4. All 132 source slots remain.
Every arm selected alpha=10. Base was not retrained; ten new candidate fits were executed.

| Arm | Validation mean normalized RMSE | Previously viewed test score |
|---|---:|---:|
| Base summary | 0.425937 | 0.439113 |
| Branch | 0.441036 | 0.424327 |
| Branch + background | 0.425532 | 0.395869 |

Validation selected the combined arm, but it beats base by only about 0.000405.
With four independent cases in each holdout, this does not establish statistically significant
or stable superiority. Branch-only test improvement is more optimistic than validation;
the predeclared validation decision is retained. The already-viewed test remains development
diagnosis, not a new blind test. Scores normalize RMSE by train deviations, not percent error.

| Test target | Base RMSE | Combined RMSE | Combined R² |
|---|---:|---:|---:|
| Excitation temperature K | 1025.60 | 975.819 | 0.777755 |
| Selected upper-state total column m⁻² | 8.69359×10⁸ | 9.39210×10⁸ | 0.705157 |
| Intrinsic Gaussian sigma m | 2.95417×10⁻¹² | 2.89110×10⁻¹² | 0.642309 |
| Background amplitude W m⁻² sr⁻¹ m⁻¹ | 1799.00 | 874.684 | 0.971080 |
| Response tilt | 0.0619091 | 0.0586718 | 0.481223 |
| Background slope | 0.105536 | 0.0887841 | -0.435738 |

Combined mean test error falls about 9.85%, mainly through background amplitude.
Temperature, width and response improve modestly; column regresses. Background-slope R²
remains negative. Reliable recovery of every parameter is not established. Adding descriptors
also changes the ridge inductive bias. Conditional ablation effects on this batch do not
quantify universal independent physical contributions of each feature.

Fourteen of 264 raw pair proxies exceeded physical fraction bounds; raw estimates remain
stored and their features are masked. Another valid pair permits combination: all 132 combined
and background proxies are available. Each arm retains 132 prediction slots: 99 noisy predictions
and 33 excluded ideal references. No finite learned prediction was nonphysical. Proxy failures
and prediction failures are separate levels. Local extraction/ten fits took about 0.026 s,
excluding source loading, validation, plots and writing.

![Three-arm comparison: lower is better](C:/Users/15418/OneDrive/文档/ChatGPT/等离子体模拟平台搭建/reports/pre_experiment_ar_i_m1_branch_ablation_v0.1.0/ablation-comparison.png)

## Usage, models and management

```powershell
.venv/Scripts/arspec simulate ablate-m1-branch-features reports/pre_experiment_ar_i_m1_branch_ablation_v0.1.0 configs/learn/ar_i_m1_branch_ablation_v0.1.0.yaml
.venv/Scripts/arspec simulate validate-m1-branch-ablation reports/pre_experiment_ar_i_m1_branch_ablation_v0.1.0
```

Destination must not exist; re-execution or switch changes require a new version directory.

| File | Contract |
|---|---|
| `model-base/branch/branch_background.npz` | Three transforms/coefficients; base is an exact reused copy |
| `branch-ablation.npz` | Base/new features, masks, raw proxies, pair/row reasons, all arm predictions, axes, truth, eligibility |
| `predictions.csv` | 132 original-index rows per arm with case/split/status |
| `ablation-comparison.png/svg` | Validation/test target-wise comparisons; PNG inspected |
| `prediction-parity.png/svg` | Validation-selected arm's six-target parity |
| `m1-branch-ablation.zh/en.md` | Separate execution reports |
| `m1-branch-ablation.manifest.json` | Identities, pairs, ten fit records, reused grid and metrics |

Read-only validation checks atomic matching, summary identities, feature extraction, train
statistics, normal-equation residuals and all arm predictions/metrics without retraining or
physical generation. Prediction absolute tolerance after train-target-deviation normalization
is $10^{-10}$; normal-equation relative tolerance is $10^{-10}$. Sources bind both new modules,
shared summary module, recipe, three summary files, snapshot, selection, instrument and preview.
Old model-chain validation remains valid. Unselected grid values are execution records,
not checked through repeated training of every candidate.

Thirty-four targeted tests passed; both modules passed Mypy and Ruff, actual ablation and
read-only replay succeeded. No whole-repository suite ran. New tests use existing local atomic
identities for algebraic population cancellation, ideal response recovery, failure flags and
ideal affine background products, plus rejection of rehashed changed features in copied local
artifacts. Environments without these local inputs skip dependent tests rather than inventing
replacement physical data. Executed manifest SHA-256:
`79f956ca1f252e39a82cd3292765118349d5f54e9985de7f60aa4ed1b3d68959`.

## Next capability and mainline

The mainline now includes CPU simulation, joint sampling, standard learning views, pixel and
summary baselines, and structure-informed feature ablation. Next build a unified batch
prediction entry: read spectra, QC, extract features, predict parameters and export a report,
using saved models rather than retraining for presentation. Preserve model versions and the
weak validation-ranking warning. Ranking stability belongs to later independent-case expansion
and grouped evaluation, not continued optimization around the same viewed test.
