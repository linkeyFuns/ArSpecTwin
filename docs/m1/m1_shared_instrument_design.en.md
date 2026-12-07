# M1 shared-condition design and native-instrument batch simulation

This step adds a batch capability: the same physical conditions pass independently through
multiple declared instruments. The preceding native development export changed exposure
within a few physical groups and had five constant targets; it was not suitable as a
six-target joint dataset. The new coordinator freezes a joint six-parameter/exposure table,
then calls the existing CPU forward kernels for each instrument. No physics kernel changes,
new external atomic data, or model training are introduced.

## 1. Purpose and data flow

```mermaid
flowchart TD
    A[Existing source-bound Ar I reference] --> C[SI joint design: six targets + exposure]
    B[Versioned intervals / design and partition seeds] --> C
    C --> D[Freeze truth / physical groups / splits / request hashes before CPU]
    D --> E1[4096 pixels: coarse/fine CPU forward]
    D --> E2[2048 pixels: coarse/fine CPU forward]
    D --> E3[650–950 nm / 8192 pixels: CPU forward]
    E1 --> F[Preserve every slot: noise-off / noisy / failed]
    E2 --> F
    E3 --> F
    F --> G[Dataset with three separate native grids]
    G --> H[Separate pre-frozen group partition map]
    G --> I[Read saved arrays: conditions / spectra / numerical QC figures]
    H --> J[Future cross-instrument features and grouped modelling]
```

Partitions are frozen before numerical outcomes are observed. Instrument, exposure and noise
aliases of one physical condition must not be counted as independent physical samples split
across training, validation and test groups.

## 2. Batch configuration

Entry point: `configs/simulate/ar_i_m1_shared_instrument_design_v0.1.0.yaml`.
Point configuration: `configs/simulate/ar_i_m1_shared_joint_points_v0.1.0.yaml`.

| Item | Current contract |
|---|---|
| Joint points | Four scrambled Sobol points plus one separate fixed reference |
| Physical targets | Excitation temperature, effective upper-state column scale, intrinsic Gaussian sigma, source continuum amplitude, response tilt, continuum slope |
| Instrument variable | Exposure is jointly designed; other declared instrument parameters stay fixed within a profile |
| Instruments | 200–1100 nm / 4096 pixels; 200–1100 nm / 2048 pixels; 650–950 nm / 8192 pixels |
| ILSF | Gaussian FWHM 0.10, 0.25 and 0.10 nm respectively; generic assumptions, not measured calibrations |
| Observations | One noise-off expected observation and one shot/read noisy observation per case |
| Numerical QC | Coarse/fine detector-count relative L2 difference ≤ `1e-3`; not an experimental accuracy threshold |
| Pre-frozen splits | Two joint train points, one validation and one test point; reference separately assigned to train |

These intervals are development assumptions, not a measured plasma population, and do not
establish experimental model validity throughout the domain. YAML contains the exact bounds.

| Quantity | SI unit | Design interval | Mapping |
|---|---|---:|---|
| Excitation temperature | K | 13925.42–20888.13 | Linear |
| Effective upper-state column scale | m⁻² | `5e9`–`2e10` | Log |
| Intrinsic Gaussian sigma | m | `2e-11`–`3.5e-11` | Log |
| Source background spectral-radiance amplitude | W m⁻² sr⁻¹ m⁻¹ | `1.5e4`–`4.5e4` | Log |
| Response tilt fraction | 1 | −0.15–0.15 | Linear |
| Background slope fraction | 1 | −0.25–0.35 | Linear |
| Exposure | s | 0.06–0.16 | Log |

Excitation temperature is the existing M1 excited-state population parameter, not electron
temperature. The column parameter is the effective scale within the selected upper-state
population model, not a direct measurement of total argon column or electron density.
Intrinsic width remains an explicit simulation parameter; no Doppler/Stark inference is added.

## 3. Truth, exposure, noise and grouping

The joint design is stored in SI. At the legacy population API boundary temperature is converted
using `T_exc_eV = T_exc_K * k_B / e`; constants and the SciPy version are recorded. Requested SI
truth and implemented SI truth reconstructed through legacy factors remain traceable and agree
within relative tolerance `1e-12`. The implemented six-parameter truth must match exactly
across instrument profiles.

A physical-group key contains four source identities (reference manifest, atomic snapshot,
line selection and preview configuration) and the exact implemented six parameters. It excludes
instrument, exposure and noise. Nearby parameters are not rounded together; signed zero is
canonicalized as floating-point zero.

Each profile's noise root seed is the first 32 SHA-256 bits of canonical JSON
`{noise_seed, profile_id}`, interpreted big-endian, with collisions rejected. Reordering
profiles therefore does not change their seeds. Each noisy slot also retains the existing
CPU sampler's `[profile_seed, case_index, draw_index]`. Domain-separated deterministic
pseudorandom streams are not claimed to be measured instrument noise.

Joint-point absolute exposures are reconstructed from each instrument's baseline exposure
within the same tolerance. The fixed reference retains each profile's baseline; all three
profiles here use 0.1 s. Different reference exposures are supported and explicitly recorded.

Native exported rows retain `split=development` and `evaluation_ready=false`.
`dataset-partitions.json` separately stores the pre-frozen map for every slot and passes the
physical-group leakage check. A single validation group and a single test group are too few
for a reliable generalization accuracy claim.

## 4. Execution and failure preservation

```text
preparing → prepared → running → completed
                       ├──────→ completed_with_failures
                       └──────→ failed
```

Preparation freezes truth, requests and source hashes and queues jobs without evaluating
spectra. Execution uses an exclusive one-shot claim, runs existing CPU jobs serially and
exports native-grid data. A failed job does not suppress the remaining planned profiles.
Its export reconstructs planned labels, NaN arrays and false masks without trusting partial
outputs. Case-level QC failures likewise keep their original slots and explicit statuses.
Coordinator errors or interruption preserve completed and unstarted jobs in a terminal state;
there is no automatic retry or overwrite. CLI exit code 2 indicates `completed_with_failures`.

Source/request drift is rejected before the CPU claim. Terminal artifacts have a complete
file/hash inventory. Figures are written outside the frozen plan directory.

```powershell
.venv/Scripts/arspec simulate prepare-m1-shared-design reports/pre_experiment_ar_i_m1_shared_instrument_design_v0.1.0 configs/simulate/ar_i_m1_shared_instrument_design_v0.1.0.yaml
.venv/Scripts/arspec simulate run-m1-shared-design reports/pre_experiment_ar_i_m1_shared_instrument_design_v0.1.0
.venv/Scripts/arspec simulate validate-m1-shared-design reports/pre_experiment_ar_i_m1_shared_instrument_design_v0.1.0
.venv/Scripts/python workflows/report_shared_instrument_design.py reports/pre_experiment_ar_i_m1_shared_instrument_design_v0.1.0 reports/m1_shared_instrument_design_20261004_v0.1.0
```

These directories contain retained artifacts; a new run requires a new directory. Validation
replays design algebra and saved-file relationships only. Plotting reads stored arrays and
adds no forward propagation, noise draws or fits.

## 5. Interpreting the figures

Condition-chart shading is the declared interval; dots are implemented truth. Four joint
points are not dense coverage. Each spectrum row is one instrument, with 650–950 nm at left
and 749.5–752.5 nm at right; matching colors identify matching physical cases. The ordinate
is saved expected counts divided by exposure, including dark counts and without background
subtraction. Native pixel dots are retained in the local plot; no interpolation is applied.
Different pixel widths and ILSFs change counts per pixel even for identical physical truth.
QC bars measure numerical coarse/fine differences, not atomic-data or experimental accuracy.

## 6. Actual execution (2026-10-04)

The coordinator completed in **446.58 s**. Each instrument evaluated five conditions:
15 new case evaluations and 15 noisy draws, with all 30 observation slots retained and
`sampled`. Arrays including noise-off references have shapes `10×4096`, `10×2048` and
`10×8192`; no shared-grid resampling was applied. Each profile has five eligible noisy rows,
15 in total; noise-off rows remain stored but are excluded from this eligibility view by default.
There are five physical groups and no constant targets. Frozen group counts are three train,
one validation and one test.

| Profile | Local job duration / s | Maximum coarse/fine relative L2 | Maximum expected pixel counts | Ready cases |
|---|---:|---:|---:|---:|
| sampling-4096 | 125.69 | `2.34703e-4` | 16245.43 | 5/5 |
| resolution-2048 | 189.87 | `4.01329e-5` | 20526.14 | 5/5 |
| narrow-8192 | 129.19 | `5.73725e-4` | 6266.47 | 5/5 |

Each completed case retains coarse and fine expected-count arrays from the existing source
grids. The coordinator's coarse/fine evaluation-count field explicitly records the **planned**
value 30; terminal state and outputs separately establish that all 15 cases completed. This
does not count parent saved-curve integrity replay as new conditions, nor mean 30 independent
physical acquisitions. No new fits, optimizer searches or model training occurred.

![Shared condition coverage](../../reports/m1_shared_instrument_design_20261004_v0.1.0/condition-coverage.png)

![Saved native-pixel spectra](../../reports/m1_shared_instrument_design_20261004_v0.1.0/native-spectra.png)

![Recorded numerical QC](../../reports/m1_shared_instrument_design_20261004_v0.1.0/grid-qc.png)

Artifacts: [frozen plan state](../../reports/pre_experiment_ar_i_m1_shared_instrument_design_v0.1.0/shared-design.state.json),
[native dataset guide](../../reports/pre_experiment_ar_i_m1_shared_instrument_design_v0.1.0/dataset/instrument-dataset.en.md),
[group partition map](../../reports/pre_experiment_ar_i_m1_shared_instrument_design_v0.1.0/dataset-partitions.json),
[figure evidence manifest](../../reports/m1_shared_instrument_design_20261004_v0.1.0/shared-design-summary.manifest.json).

The terminal plan inventories 60 files. Figure evidence has 90 deduplicated file bindings
whose hashes match before/after plotting. Dataset manifest SHA-256:
`cf2cb9c983def81dafb6787f685f77d35e399f54443b55775d87f34d92b2bc2c`.
The existing 12-line Ar I selection from NIST ASD 5.12 is reused with recorded access date and
content hashes. Machine-parsing/selection-review and license statuses remain unchanged;
no third-party data were added and no public-release or experimental-diagnostic claim is made.

63 distinct targeted tests passed: a 62-test combination (12 shared design, 14 instrument jobs,
25 native dataset, 11 joint design), plus one saved-array figure test. Scoped Ruff covers the
new module, CLI, tests and workflow. Strict Mypy covers the new module/workflow with
`MYPYPATH=src`. Contracts include shared truth, exposure reconstruction, order-independent
seeds, group leakage, failed-profile slots, source drift, exclusive claims, interruption,
export failure, terminal artifact drift and plotting without reevaluation. Algebraic software
fixtures are not atomic-physics validation; the actual CPU batch has separate retained evidence.
No full-repository test or rebuilt release-package claim is made.

## 7. Next capability

Build a common-band feature interface using this shared truth while retaining native arrays
as the reference, and expand independent physical conditions. Grouped baselines should report
within-instrument and cross-instrument errors separately, without treating exposure/noise
replicates as extra physical cases. Existing models and historical data remain isolated.
