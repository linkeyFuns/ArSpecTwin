# Joint six-parameter M1 simulation: platform guide and data contracts

Date: 2026-10-01. Module: `arspectwin.simulate.m1_joint_design`.

## Purpose

The previous ten-case batch varied excitation temperature, column, intrinsic width and
exposure, while background amplitude, response tilt and background slope were constant.
It supported interface checks and single-factor interpretation, not joint six-target coverage.
This module generates Sobol/LHS designs from explicit SI ranges, reuses full CPU radiation
and instrument calculations, and retains new observations, truth, masks and pre-frozen splits.
It adds no physical process and trains no learned model.

```mermaid
flowchart LR
    A[Seven SI ranges and three independent seeds] --> B[Sobol/LHS joint design]
    B --> C[Freeze physical-group partitions]
    B --> D[Explicit K conversion to existing eV API]
    D --> E[Coarse/fine-grid CPU forward calculation]
    E --> F[Ideal reference and noisy repeats per case]
    F --> G[Counts, weights, masks and failed slots]
    C --> H[Provenance manifest and browsable artifacts]
    G --> H
```

Partitions are frozen before outcomes. Failures do not trigger replacement draws, deletion
or repartitioning.

## Preset domain

All ranges are method-development simulation assumptions, not experimental data, calibration
or a measured plasma distribution. Dimensions are mapped independently; the resulting joint
distribution is not claimed to describe an actual discharge.

| Input | Lower | Upper | Scale |
| --- | ---: | ---: | --- |
| excitation_temperature_K | 13925.4217458601 K | 20888.13261879015 K | Linear; about 1.2–1.8 eV |
| total_upper_column_density_m2 | 5e9 m⁻² | 2e10 m⁻² | Log |
| intrinsic_gaussian_sigma_m | 1.5e-11 m | 4e-11 m | Log |
| source_background_amplitude_W_m2_sr_m | 1.5e4 W m⁻² sr⁻¹ m⁻¹ | 4.5e4 W m⁻² sr⁻¹ m⁻¹ | Log |
| response_tilt_fraction | −0.15 | 0.15 | Linear |
| background_slope_fraction | −0.25 | 0.35 | Linear |
| exposure_s | 0.06 s | 0.16 s | Log |

Temperature is an effective excitation scale, not electron temperature. Column density
belongs to the selected upper-level set. Width, affine response and phenomenological
background retain their existing definitions. Exposure is a known condition, not a seventh
recovery target. Instrument and atomic inputs remain bound to the source demo; no atomic
dataset is invented for this design.

This narrow first joint-check domain contains the reference point and restricts both shape
fractions to (−1,1), avoiding negative response/background in the prescribed model.
It is not an optimized domain; wider ranges and condition-dependent correlations need a
separate design. At most 256 joint points are allowed per run, plus a separate fixed reference.
Sobol requires a power-of-two count. LHS supports other positive counts, with at least one
point in each of the three partitions.

## Execution

From the repository root:

```powershell
.venv\Scripts\arspec simulate generate-m1-joint-design reports\pre_experiment_ar_i_m1_joint_design_v0.1.0 configs\simulate\ar_i_m1_joint_design_v0.1.0.yaml
```

The output directory must not exist; the CLI checks before computation. Existing artifacts
are not overwritten. For another run choose a new directory rather than clearing the old
one and claiming to preserve its failure history.

Read-only saved-result check:

```powershell
.venv\Scripts\arspec simulate validate-m1-joint-design reports\pre_experiment_ar_i_m1_joint_design_v0.1.0
```

The validator reconstructs the space-filling design/partition and checks truth relationships,
arrays, states, masks and hashes. It does not regenerate physical spectra, detector noise
or optimization. Exact design replay depends on the recorded SciPy/constants environment;
an environment upgrade must not silently accept changed designs.

## Data and partitions

The preset has 32 Sobol points plus one separate fixed reference: 33 cases. One ideal row
and three noisy rows per case give 132 declared slots. Actual successful draw counts come
from states. Separate seeds govern design, noisy sampling and partition permutation.

| Split | Joint points | Fixed reference | Total cases | Retained slots | Noisy rows if all succeed |
| --- | ---: | ---: | ---: | ---: | ---: |
| Train | 24 | 1 | 25 | 100 | 75 |
| Validation | 4 | 0 | 4 | 16 | 12 |
| Test | 4 | 0 | 4 | 16 | 12 |

The reference is not disguised as a 33rd Sobol point and is excluded from the coverage plot.
Identical six-parameter source physics cannot cross splits; exposure/noise aliases are not
new physical groups. Failure filtering does not precede a new random split. Ideal rows are
retained numerical/ablation references; future training inclusion needs an explicit interface policy.

Artifacts keep the `m1-operating-sweep` format for reuse by numerical inversion:

| File/field | Content |
| --- | --- |
| m1-operating-sweep.npz | Full-pixel coarse/fine CPU expectations, sampled counts, sigma, saturation/usable/bad masks, indices |
| m1-operating-sweep.manifest.json | Source paths/hashes, atomic provenance, configuration, all case/sample states |
| joint_design.values_SI | (32,7) SI design inputs; six targets followed by exposure |
| joint_design.unit_samples | (32,7) unit-hypercube points |
| joint_design.case_splits | Preassigned reference and joint-point partitions |
| scenario-summary.csv | Six generating parameters, exposure, state and grid difference per case |
| operating-overview.png | Seven-dimensional input coverage and all case states, not an accuracy plot |
| operating-detail.png | Full-band/local expected-count preview of the first eight usable cases |
| index.zh.html / index.en.html | Bilingual offline entries linking arrays, CSV, manifest and summaries |

SI values are converted and expressed through relative baseline factors, with normal
floating-point roundoff. Downstream labels must use actual generating
`case_records.truth_physical`, not inverse estimates. That field explicitly stores excitation
temperature in eV; SI labels convert it back to K by contract. Optional scenario overrides
`response_tilt_fraction` and `background_slope_fraction` preserve old single-factor behavior
when absent. The fixed reference may not override them.

## Failures and check boundaries

Every case uses full CPU coarse/fine-grid final pixel counts. Their L2 difference normalized
by the dark-subtracted signal norm must not exceed 1e-3. Passing establishes only this
discretization check, not experimental physical validity. Model exceptions are `model_failed`,
excessive grid difference `grid_qc_failed`, saturation `saturation_limited`, and observation
exceptions `sample_failed`; all declared slots/reasons remain. Masks exclude saturated
pixels rather than repairing them.

Tests use explicitly algebraic fixtures, not fabricated atomic/experimental data. They cover
seed replay, SI conversion, positive/fraction ranges, partition counts, declared-design
binding, retained failures, CLI and artifact mutation detection. No fast backend is added;
no fast/CPU agreement across the new joint domain is claimed. The stage report's existing
atomic-rights, human-review and wavelength/photon-energy convention boundaries still apply.

## Executed results

The preset was executed and its saved artifacts validated. All 33 cases are `ready` and all
132 observations `sampled`: 33 ideal references, 99 new noisy rows, no model/sampling failures
and no saturated pixels. Arrays have shape (132,8192), with 33 distinct six-parameter truth
vectors and no constant target columns. Coarse/fine source grids contain 180001/360001 points.
Maximum final-count relative L2 difference is 0.000434390999067334, about 0.0434%, below the
0.1% threshold. Splits retain 100/16/16 rows; excluding ideal references gives 75/12/12 noisy rows.

The original numerical artifact remains at `reports/pre_experiment_ar_i_m1_joint_design_v0.1.0`.
The `v0.1.1` presentation revision reuses identical saved arrays with clearer tick spacing and
local-spectrum vertical limits. No spectra, noise or fits were regenerated; the original
was not overwritten. `artifact_derivation` records zero additional computations in the
revision. The top-level count of 99 noise draws refers to the original generation event;
adding both directory counts would incorrectly claim 198 independent new draws.

- [English result entry](C:/Users/15418/OneDrive/文档/ChatGPT/等离子体模拟平台搭建/reports/pre_experiment_ar_i_m1_joint_design_v0.1.1/index.en.html)
- [Domain coverage](C:/Users/15418/OneDrive/文档/ChatGPT/等离子体模拟平台搭建/reports/pre_experiment_ar_i_m1_joint_design_v0.1.1/operating-overview.png)
- [New CPU spectra](C:/Users/15418/OneDrive/文档/ChatGPT/等离子体模拟平台搭建/reports/pre_experiment_ar_i_m1_joint_design_v0.1.1/operating-detail.png)

Original manifest SHA-256:
`ab826f9d7aa5234fea7ab506dd4d20f7a8c48632894c01203f93d0913583bdb3`.
Presentation-revision manifest SHA-256:
`89ee9e34f6b77fd832262215947457bae4d2021bd55349c7e613105dc66850ef`.
Thirty-six targeted tests passed across this module, operating generation/recovery, learning
interface and base sampler. Targeted Ruff, new numerical-module Mypy, old ten-case artifact
compatibility and visual figure inspection also passed. No whole-repository test run,
learned training or new parameter optimization was performed.

## Next work

Adapt these joint observations directly into standard learning views with truth, exposure,
candidate pixels and frozen splits, without requiring optimization of every spectrum before
export. Numerical inversion belongs in a separate comparison layer; any fast backend first
needs CPU agreement checks in the new domain. Then train a simple baseline: fit scalers on
train only, select on validation, and freeze before test error/failure/cost evaluation.
Thirty-two joint points remain a small development batch, not sufficient generalization
evidence or a promise of six-parameter accuracy.
