# M1 native-instrument dataset contract and export

Updated: 2026-10-04. Execution-log step 80.

## 1. Delivered capability

Four saved simulation jobs from step 79 are now organized into a readable dataset. Each
instrument retains its native pixel count; observations are concatenated only within the same
instrument domain. No new propagation, noise sampling, interpolation, inference or training
is performed. This step specifies how saved simulation outputs become data inputs; it adds no
physical process.

Implementation: `src/arspectwin/datasets/m1_instrument.py`. CLI commands provide explicit export
and read-only checking; Python APIs provide all-slot and explicitly selected model-eligible
views. Existing forward kernels, jobs, scans and model artifacts are not rewritten.

```mermaid
flowchart LR
  A[Four frozen jobs<br/>Saved counts, statuses and provenance] --> B[Check source and job artifacts]
  B --> C[4096-pixel domain<br/>6 observations]
  B --> D[2048-pixel domain<br/>6 observations]
  B --> E[8192-pixel domain<br/>12 observations]
  C --> F[Shared index<br/>SI truth, exposure, physical groups, duplicates]
  D --> F
  E --> F
  F --> G[All-slot audit views<br/>24 records]
  F --> H[Explicit model-eligible views<br/>11 noisy, nonduplicate records]
  F --> I[Future partition audit<br/>Groups cannot cross partitions]
```

## 2. Executed export

Configuration: `configs/datasets/ar_i_m1_instrument_development_v0.1.0.yaml`.
Artifacts: `reports/m1_instrument_dataset_20261004_v0.1.0`.

| Domain | Band / nm, air wavelengths | Native pixels | All-observation shape | Eligible observations | Physical groups |
|---|---|---:|---|---:|---:|
| sampling-4096 | 200–1100 | 4096 | 6 × 4096 | 3 | 1 |
| resolution-2048 | 200–1100 | 2048 | 6 × 2048 | 3 | 1 |
| narrow-8192 | 650–950 | 8192 | 12 × 8192 | 5 | 3 |

All four jobs are `completed`. All 12 cases and 24 observation slots are retained, and all
observation statuses are `sampled`. There are 3 distinct physical groups, 2 duplicate records
and 84 deduplicated file bindings. Exposures are 0.06, 0.10 and 0.14 s. Only the narrow-band
column-scale scan changes a member of the six-parameter vector. Excitation temperature,
intrinsic width, background amplitude, response tilt and background slope are constant here.

The batch is explicitly `instrument_interface_development`; every row has
`split=development`, and `evaluation_ready=false`. Eleven model-eligible rows indicate
interface eligibility, not trained samples, an independent test set or adequate six-target
coverage.

## 3. Data contract

Each NPZ is readable with `numpy.load(..., allow_pickle=False)`:

```text
m1_instrument_dataset_20261004_v0.1.0/
├─ instrument-dataset.state.json       # Write state, errors, timing and artifact hashes
├─ instrument-dataset.manifest.json    # Config, provenance, domains, truth, records, hashes
├─ sample-index.csv                   # Global and original-job identities, exclusion reasons
├─ instrument-dataset.zh.md
├─ instrument-dataset.en.md
└─ domains/
   ├─ sampling-4096.npz
   ├─ resolution-2048.npz
   └─ narrow-8192.npz
```

For N observations and P pixels in one domain:

| Field | Shape | Convention |
|---|---|---|
| `pixel_centers_m` / `pixel_edges_m` | P / P+1 | Native centers and edges in m, without resampling |
| `spectra_counts` | N × P | Original saved counts; negative noisy values are allowed; no clipping or background subtraction |
| `cpu_expected_counts` | N × P | Saved case expectation repeated by observation, not recomputed |
| `sigma_counts` | N × P | Original count uncertainty; nonfinite values remain explicit |
| `usable_mask` / `saturated_mask` | N × P | Original saved usable/saturated masks |
| `bad_pixel_mask` | P | Instrument bad-pixel mask |
| `feature_mask` | N × P | Usable pixels with finite counts and sigma, sigma > 0; negative counts are not failures |
| `targets_SI` | N × 6 | Configured truth, with the order and units below |
| `source_truth_physical` | N × 6 | Original six values; the first remains the source interface's eV temperature energy scale |
| `exposure_s` | N | Actual exposure in s, separate from the six labels |
| `sample_indices` / `source_physical_groups` | N | Global row identities / cross-instrument physical-group IDs |
| `eligible_for_model` | N | Explicit eligibility; original rows are never deleted |

The fixed `targets_SI` order is:

| Index | Name | Unit | Meaning |
|---:|---|---|---|
| 0 | `excitation_temperature_K` | K | M1 excitation temperature, not electron temperature |
| 1 | `total_upper_column_density_m2` | m⁻² | M1 effective total upper-state column parameter, not electron density |
| 2 | `intrinsic_gaussian_sigma_m` | m | Intrinsic Gaussian standard deviation, not FWHM |
| 3 | `source_background_amplitude_W_m2_sr_m` | W m⁻² sr⁻¹ m⁻¹ | Source background spectral-radiance amplitude |
| 4 | `response_tilt_fraction` | 1 | Dimensionless response tilt |
| 5 | `background_slope_fraction` | 1 | Dimensionless background slope |

Conversion is `T_exc[K] = T_exc[eV] × e / k_B`; the actual 1.5 eV reference becomes
17406.777182325124 K. The manifest records constants, the conversion factor and SciPy version.
Labels are configured truth, not estimates fitted to these spectra. Domain metadata retain
instrument identity, wavelength medium, bounds, pixel width, ILSF and configuration hash.
All three instruments remain generic simulation assumptions with
`simulation_assumption_only=true`.

## 4. Groups, duplicates and eligibility

The physical-group identity includes hashes of the frozen source demo, atomic snapshot,
line selection and preview configuration, plus the exact six source parameters. It excludes
instrument identity, exposure and noise seed. The same truth across instruments and exposures
belongs to one group. Values are not approximately rounded; only signed zero is canonicalized.
The current contract requires one common source context and wavelength medium.

Realization identity additionally includes instrument domain, exposure, noise mode and seed
entropy for noisy draws. A repeated identity must have exactly equal saved counts, sigma and
masks, or export fails. This detects deterministic duplicates, not statistical dependence.

The actual narrow-band column scan reused the exposure scan's reference:

| Global row | First row | Noise mode | Default eligibility reason |
|---:|---:|---|---|
| 18 | 12 | off | `noise_off_reference`, with duplicate identity also retained |
| 19 | 13 | shot_read | `duplicate_observation` |

Defaults exclude noise-off references and exact duplicates, requiring at least 32 usable
feature pixels. Reason precedence is upstream failure, noise-off reference, duplicate,
insufficient usable pixels, then eligible. Exclusion affects the eligibility field and explicit
views only; CSV, manifest and NPZ retain every row. `include_noise_off` and
`exclude_exact_duplicates` change eligibility policy without changing spectra.

`check_group_partitions(records, assignments)` audits a future explicit map: exact inventory,
known partition names and no physical group crossing train/validation/test/development.
This export does not create splits. The audit does not guarantee adequate parameter coverage;
that remains a separate design task.

## 5. Failure preservation and safe reading

Only terminal jobs are accepted; queued/running jobs are rejected without automatic execution
or resumption. Failed cases/observations in completed jobs retain their status, errors and
slots and are ineligible. A completely failed job contributes planned slots and labels from
its frozen request and bound reference truth. Counts, sigma and expectations are NaN, masks
are false, and `planned_only=true`. Unchecked partial results are not treated as completed
data. Source drift blocks export even for failed jobs.

Write states are `writing → completed` or `writing → failed`. Partial failures preserve the
error and existing artifacts; they are neither silently cleaned nor overwritten. Subsequent
repairs require a new destination. Both public writer and CLI reject overlap with source jobs
or source-demo directories.

`view()` defaults to copies of every slot. `raw_counts` preserves original values;
`spectra_counts` in the safe view zero-fills unusable pixels and returns `feature_mask`.
The stored NPZ is unchanged. `sigma_counts` remains original: apply the mask before weighted
calculations. `rate_counts_s` divides safe counts by actual exposure only; it is not background
subtraction, peak normalization or cross-instrument response correction. Different pixel
domains cannot directly form one model input, and old single-grid models are not invoked.

## 6. Executable usage

From the repository root, using an output directory that does not exist:

```powershell
.venv/Scripts/arspec simulate export-m1-instrument-dataset reports/my-native-dataset configs/datasets/ar_i_m1_instrument_development_v0.1.0.yaml
.venv/Scripts/arspec simulate validate-m1-instrument-dataset reports/my-native-dataset
```

Read the actual export:

```python
from arspectwin.datasets.m1_instrument import load_instrument_dataset

dataset = load_instrument_dataset("reports/m1_instrument_dataset_20261004_v0.1.0")
all_rows = dataset.view("narrow-8192")                      # (12, 8192)
model_rows = dataset.view("narrow-8192", eligible_only=True) # (5, 8192)
x = model_rows.spectra_counts
mask = model_rows.feature_mask
y = model_rows.targets_SI
exposure_s = model_rows.exposure_s
# Do not concatenate different native grids; future feature adaptation is a separate module.
```

Loading checks state, sources, output hashes and the exact configuration-to-array/CSV/notes
projection read-only. Floating arrays require identical dtype, shape and values, including NaN
locations; there is no tolerance-based new backend calculation. This proves projection
consistency, not the source model's experimental accuracy.

## 7. Executed checks and provenance boundary

86 targeted tests passed: 25 new contract tests and 61 related instrument, scan, existing
dataset and durable-job tests. Coverage includes distinct grids, SI conversion, exact groups,
duplicates, masks/negative observations, failed jobs, write failures, source drift, rehashed
tampering, run-once writing, directory overlap, future partition leakage and CLI. Software
fixtures are not atomic or calibration evidence. Scoped Ruff and new-module Mypy passed.

The actual export, CLI read-only replay, Python loader and both views were executed, yielding
the shapes above and duplicate mappings 18→12 and 19→13. Recorded new propagation, noise draws
and fits are all zero. No whole-repository rerun, model training or new package release occurred.

Inherited provenance: NIST ASD 5.12, accessed 2026-09-11, source ID
`nist-asd-5.12-Ar-I-2026-09-11`, content hash
`sha256:a98efe5112c01c55deb85c2e3583f5e0e8989b8233f5276480338e49d0c03cb5`.
The original `license_status=unknown` and
`provisional_machine_parsed_pending_human_review` remain unchanged. `verified_file_bound`
means file bindings were checked, not that atomic selection review, licensing or experimental
calibration is complete. No new external physical data were introduced.

## 8. Overall position and next step

```mermaid
flowchart LR
  A[CPU forward and generic instrument<br/>Existing] --> B[Workbench and durable jobs<br/>Existing]
  B --> C[Multi-instrument scans and windows<br/>Complete]
  C --> D[Native-grid data contract<br/>Complete in this step]
  D --> E[Dataset browsing and downloads<br/>Next]
  E --> F[Parameter coverage and group design<br/>Later]
  F --> G[Cross-instrument features and baseline<br/>Later]
```

The workflow now connects simulation execution, saved results, scan analysis and dataset
reading. This step delivers the platform data layer, not parameter coverage, physical review
or cross-instrument generalization. Next, add a separate read-only dataset browser/download
entry showing instrument-specific samples, truth, exposure and eligibility reasons, retaining
old-model isolation. More complete operating-condition coverage follows without repeating
these four saved scans.
