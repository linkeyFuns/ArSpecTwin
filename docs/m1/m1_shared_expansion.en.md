# M1 shared-condition expansion across instruments

This step adds sixteen fresh Sobol joint points to the preceding four-point batch, retaining
the same fixed reference. It adds actual forward conditions and saved spectra, not a new
physical model or repeated fits of historical results. Admission evidence, the new plan,
common-band features and figures have separate, non-overwriting directories.

## 1. Purpose and project position

Shared conditions and common-band features were already connected, but four joint points
mainly exercised interfaces. This step expands coverage inside the same configured assumption
domain for a future grouped baseline. These are not samples from a measured plasma population;
sixteen points do not establish a sufficient generalization benchmark.

```mermaid
flowchart LR
    A[Existing M1 model and atomic snapshot] --> B[Freeze 16 new joint points and reference]
    B --> C[Three native-instrument CPU jobs]
    C --> D[Native counts and all statuses]
    D --> E[30 common bands and conditional covariance]
    B --> F[Cross-batch physical groups and frozen splits]
    F --> G[Next: instrument-aware grouped baseline]
    E --> G
    D --> H[Native local line shape retained for comparison]
    H --> G
```

## 2. Design, physical meaning and partitions

Design seed `20261007`, noise root `20261008` and partition seed `20261009` differ from
the preceding batch. Ranges, atomic sources and all three instrument configurations are
unchanged. Six inverse targets plus exposure form a seven-dimensional design; exposure is
an observation condition, not a seventh plasma target.
Independent conditions here mean distinct implemented physical groups. Sobol is a
low-discrepancy space-filling design, not IID random sampling; multiple instruments of the
same condition do not constitute independent plasma conditions.

| Quantity | Configured interval | Coordinate | Meaning |
|---|---:|---|---|
| Excitation temperature | 13925.4217–20888.1326 K | Linear | M1 upper-state population slope, not electron temperature |
| Total upper-state column scale | `5e9–2e10 m^-2` | Log | Scale for the selected upper-state set, not all argon particles |
| Intrinsic Gaussian sigma | `2e-11–3.5e-11 m` | Log | Standard deviation, not FWHM or attribution to a specific broadening process |
| Source-continuum amplitude | `1.5e4–4.5e4 W m^-2 sr^-1 m^-1` | Log | Explicit simulated source background passed through the instrument |
| Response tilt fraction | −0.15–0.15 | Linear | Defined at each instrument's own response endpoints |
| Continuum slope fraction | −0.25–0.35 | Linear | Dimensionless shape parameter of the existing background template |
| Exposure | 0.06–0.16 s | Log | Shared absolute joint-point exposure; reference uses each baseline's 0.1 s |

Core calculations remain SI. Conversion to the legacy M1 energy representation `k_B T_exc/e`
and implemented values are recorded in the frozen design; this is not an electron-temperature
interpretation. The existing optically thin chain is retained: selected upper populations →
integrated transition radiances → intrinsic Gaussian lines → response/ILSF → pixel integration
→ dark counts and detector sampling. No new physical process or replacement CPU kernel is added.

The new batch has seventeen physical groups: thirteen train, two validation and two test;
the fixed reference belongs to train. Groups use exact implemented physical truth and source
context, not rounded numbers or batch-local aliases such as `joint-0000`. All instruments and
noise observations of a group remain in the same partition.

The same local NIST atomic snapshot and twelve provisional transitions are retained; the new
plan binds their actual source files. Version, access record, content hash and review status
remain inherited, not scientifically approved by generating more conditions. No new external
physical data or release dataset containing that snapshot is produced.

Pre-CPU comparison admitted only the unchanged reference overlap; none of the sixteen new
joint groups overlaps an old joint group. The two inventories therefore contain twenty-one
groups: fifteen train, three validation and three test. This is a summary of separate batches,
not a newly written merged training dataset. Both noise-off references remain stored; noisy
references use fresh profile-domain roots rather than replaying old random realizations.

## 3. Software execution and contracts

| File/module | Responsibility |
|---|---|
| `configs/simulate/ar_i_m1_shared_joint_expansion_v0.1.0.yaml` | Fresh points, seeds, bounds and splits |
| `configs/simulate/ar_i_m1_shared_instrument_expansion_v0.1.0.yaml` | Existing three profiles and frozen plan |
| `workflows/audit_shared_expansion.py` | Pre-CPU cross-batch group/instrument/domain/split check with prepared-state copies |
| Existing `m1_shared_design` / `m1_instrument_job` | Serial run-once CPU jobs preserving failures and every planned slot |
| `configs/datasets/ar_i_m1_common_bands_expansion_v0.1.0.yaml` | Thirty 10 nm bands over 650–950 nm |
| `workflows/report_shared_expansion.py` | Saved-array comparisons, coverage statistics and four figures, without generation or fitting |

Admission binds immutable designs, requests and sources. Mutable lifecycle states are copied
as checkpoints, not bound live files expected to remain prepared/queued. Completion checks
checkpoint identity/hashes against the terminal design, without rewriting admission history.
Native exports retain distinct pixel grids, truth, exposure, masks, reasons and noise identities.
Noise-off controls are not model-eligible, and projection does not promote them. Native labels
remain `development`; separate `frozen_split` is not a scientific evaluation-ready claim.

Common features are integrated detector count rates, not radiance or resolution-homogenized
spectra. Given already pixel-integrated native counts $c_p$:

$$
y_j=t^{-1}\sum_p W_{jp}c_p,\qquad
\operatorname{Cov}(y)=t^{-2}W\operatorname{diag}(\sigma_p^2)W^T.
$$

$W_{jp}$ is overlap length divided by native pixel width. Fractional boundaries retain the
uniform intrapixel-count-density approximation; whole-pixel ablation stores different actual
support. Conditional covariance includes shared-pixel correlation but excludes calibration,
atomic, systematic and subpixel-approximation uncertainty. Failed slots preserve NaN, status
and truth; partial sums are not completed model inputs. See the
[common-band interface](m1_common_band_features.en.md) for the full numerical contract.

## 4. Usage and reproduction

```powershell
# Existing destinations cannot be rerun/overwritten; a new execution needs new output paths.
.venv/Scripts/arspec simulate prepare-m1-shared-design reports/pre_experiment_ar_i_m1_shared_instrument_expansion_v0.1.0 configs/simulate/ar_i_m1_shared_instrument_expansion_v0.1.0.yaml
.venv/Scripts/python workflows/audit_shared_expansion.py reports/pre_experiment_ar_i_m1_shared_instrument_design_v0.1.0 reports/pre_experiment_ar_i_m1_shared_instrument_expansion_v0.1.0 reports/m1_shared_expansion_admission_20261004_v0.1.0
.venv/Scripts/arspec simulate run-m1-shared-design reports/pre_experiment_ar_i_m1_shared_instrument_expansion_v0.1.0
.venv/Scripts/arspec simulate export-m1-common-bands reports/m1_common_band_expansion_20261004_v0.1.0 configs/datasets/ar_i_m1_common_bands_expansion_v0.1.0.yaml
.venv/Scripts/python -m workflows.report_shared_expansion reports/pre_experiment_ar_i_m1_shared_instrument_design_v0.1.0 reports/pre_experiment_ar_i_m1_shared_instrument_expansion_v0.1.0 reports/m1_common_band_expansion_20261004_v0.1.0 reports/m1_shared_expansion_admission_20261004_v0.1.0 reports/m1_shared_expansion_20261004_v0.1.0
```

Three instrument jobs run serially. Terminal jobs cannot restart. Job/write failures preserve
the scene and status rather than being cleaned up and relabelled successful. Feature export
and reporting consume saved arrays; each adds zero forward evaluations, noise draws and fits.
Count-conservation tolerance remains `1e-12`; CPU coarse/fine source-grid relative L2 tolerance
remains `1e-3`. Fixed references compare saved expected and noise-off counts at zero tolerance
within each unchanged instrument/exposure. These are numerical/identity checks, not physical
experimental accuracy.

## 5. Actual completion record

Actual execution completed on 2026-10-04 in `1457.41 s` (about 24.29 minutes). All three
jobs completed; all fifty-one cases are ready and all 102 observations sampled. Model/QC
failures and saturated pixels are zero. Fifty-one fresh noisy realizations and fifty-one
noise-off controls were saved. No fits or training occurred.

| Profile | Native array shape | Cases/observations | CPU job duration | Maximum coarse/fine relative L2 difference |
|---|---:|---:|---:|---:|
| sampling-4096 | `34×4096` | 17 / 34 | 416.18 s | `2.34365e-4` |
| resolution-2048 | `34×2048` | 17 / 34 | 626.24 s | `3.98706e-5` |
| narrow-8192 | `34×8192` | 17 / 34 | 412.07 s | `5.75613e-4` |

Each profile has seventeen eligible noisy rows. Common features are `102×30`, conditional
covariance `102×30×30`; all 102 slots have complete features and fifty-one retain eligibility.
All six targets and exposure vary. This remains seventeen physical groups, not 102 independent
physical conditions.

| Profile | Maximum total-count conservation relative difference | Maximum single-band whole-pixel ablation difference | Maximum off-diagonal correlation |
|---|---:|---:|---:|
| sampling-4096 | `5.86e-16` | 3.3232% | 0.007001 |
| resolution-2048 | `5.96e-16` | 12.9128% | 0.024179 |
| narrow-8192 | `6.34e-16` | 0.3919% | 0.001369 |

Conservation uses an independent native-crop total. Ablation covers all seventeen saved
expected cases: omitting boundary pixels changes support, not measured error or per-band
true-spectrum accuracy. All three cross-batch fixed references match expected and noise-off
counts exactly, maximum difference zero; fresh noisy references are not required to match.

| Inventory | Preceding batch | New batch | Combined inventory, no merged dataset written |
|---|---:|---:|---:|
| Stored observation slots | 30 | 102 | 132 |
| Eligible noisy rows | 15 | 51 | 66 |
| Physical groups | 5 | 17 | 21, fixed reference shared once |
| Train/validation/test groups | 3 / 1 / 1 | 13 / 2 / 2 | 15 / 3 / 3 |

Three repeated cross-batch reference noise-off slots remain stored, without silent deduplication.
Future merged training must explicitly handle duplicate relationships and within-group weights,
avoiding excessive reference-group weighting merely because it has more observations.

The new terminal plan inventory has sixty files. Feature export binds ninety-two inputs,
completion figures 168; every source hash is unchanged before/after plotting. Feature-manifest
SHA-256: `6eb687d869e0d4d4aff3c0fccb66bfef47bdf4275c120305d09d4c441b51bd29`.
Completion-manifest SHA-256: `05a1d057fd6162abc3ef9a01f87e833fd706fce8c439890c132b640668504b8b`.

[Feature artifacts and arrays](../../reports/m1_common_band_expansion_20261004_v0.1.0/common-bands.en.md) ·
[Completion evidence](../../reports/m1_shared_expansion_20261004_v0.1.0/expansion-summary.manifest.json) ·
[Pre-CPU admission](../../reports/m1_shared_expansion_admission_20261004_v0.1.0/expansion-admission.manifest.json).

![All old/new points in declared-domain coordinates](../../reports/m1_shared_expansion_20261004_v0.1.0/condition-coverage.png)

![Broad and local native-sampling spectrum previews](../../reports/m1_shared_expansion_20261004_v0.1.0/native-spectra.png)

![Saved numerical QC for all fifty-one cases](../../reports/m1_shared_expansion_20261004_v0.1.0/grid-qc.png)

![Common-band expected features for the fixed preview subset](../../reports/m1_shared_expansion_20261004_v0.1.0/common-band-features.png)

## 6. Software verification scope

Seventeen distinct targeted tests passed: nine admission tests and eight coverage/reference/
completion tests. They cover declared linear/log coordinates, truth/exposure mismatch,
alias-only matching rejection, all-slot preservation for a failed instrument, prepared-state
tampering, overwrite/path overlap refusal and prohibited forward calls during plotting.
Fixtures are explicitly algebraic software data, not atomic constants or physical-accuracy
evidence.

The completion workflow and both test files pass Ruff. Both workflows pass strict Mypy with
`MYPYPATH=src` and `--explicit-package-bases` for the workflow namespace. The already frozen
pre-CPU admission workflow retains one 104-character explanatory string: it was not rewritten
because admission binds its source hash. Ruff waives only `E501` for that file; other rules
pass. Unwaived full-rule success for that file is not claimed. Full-repository tests and a
rebuilt release package are not claimed.

## 7. Reading figures and next capability

Coverage uses declared linear/log coordinates, not sample-minmax normalization. Open old points
appear on the left, new points on the right, colors show frozen splits and a square marks the
train reference. All design points are displayed. QC covers all planned cases; missing values
remain missing. Broad/local spectra and common-band previews use fixed `reference/J0/J4/J8/J12`
indices declared in report code before whole-batch completion, not selected by peak, error or
success. Full arrays/manifests retain every other case.

This completed expansion now supports a grouped instrument-aware regression
baseline: freeze targets, metrics and train-group-only preprocessing before fitting/comparison.
Broad-band targets such as excitation temperature and local-shape targets such as intrinsic
width need separate assessment. Ten-nanometre aggregation is not presumed sufficient for all
six targets, and the three instruments of one group must not be randomly split across train/test.
