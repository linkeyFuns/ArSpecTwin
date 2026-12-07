# Frozen-model inference for spectra from a new job

Date: 2026-10-03. Scope: inference and six-parameter comparison in the M1 local workbench.
Chinese counterpart: [m1_job_prediction.zh.md](m1_job_prediction.zh.md).

## 1. Purpose

The preceding workbench could submit bounded cases, run CPU forward simulations and display
new spectra. This step connects completed jobs to previously saved models through an independent
adapter. It passes counts, masks and per-observation exposure to frozen predictors, then compares
estimates with configured truth. No physical process, atomic data or calibration data is added.
There is no retraining or automatic addition of new jobs to the learning dataset.

```mermaid
flowchart LR
    A[Completed CPU job] --> B[Full 8192-pixel counts<br/>per-observation exposure and masks]
    B --> C[Label-free SpectrumBatch]
    M[Six fixed saved models<br/>initial source checks and saved-result replay] --> D[Frozen-model inference]
    C --> D
    D --> E[Independent prediction directory<br/>estimates, status and warnings]
    T[Configured simulation truth] --> F[Post-inference six-parameter comparison]
    E --> F
    F --> G[Bilingual workbench and CSV/NPZ/MD]
```

Configured truth is absent from `SpectrumBatch`. The adapter constructs the SI comparison
table only after every model call has finished. Changing the comparison table cannot change
the predictor input. This is an implementation boundary against label leakage, not evidence
of experimental diagnostic capability.

## 2. Modules and fixed model configuration

| File | Responsibility |
|---|---|
| `src/arspectwin/learn/m1_job_prediction.py` | Job adapter, model cache, independent state and outputs |
| `src/arspectwin/learn/saved_prediction.py` | Existing label-free predictor API; unchanged in this step |
| `src/arspectwin/simulate/m1_workbench.py` | Local admission, status, data and download endpoints |
| `src/arspectwin/simulate/templates/m1_workbench.*` | Shared bilingual page and parameter table |
| `configs/learn/ar_i_m1_job_models_v0.1.0.yaml` | Fixed registry without input truth or learning dataset |

The registry fixes `old_pixel`, `new_pixel`, `old_summary`, `new_summary`, `old_branch` and
`new_branch`. The old branch uses `branch_background`; the new branch resolves its saved
selection, `base`. The new branch and new summary may therefore yield identical results and
must not be treated as independent model evidence. The page initially displays the old branch
as a fixed browsing default. It does not dynamically select a model using new-job truth or
replace previously recorded baseline conclusions.

`FrozenJobPredictors` checks/loads models on the worker at first use through existing lineage
and saved-result replay gates. Later jobs reuse memory weights but recheck hashes of transitive
sources and outputs. Changed sources invalidate reuse. HTTP status polling does not retrain
models or repeatedly invoke complete scientific replay.

## 3. Input contract and units

The adapter reads `outputs/m1-operating-sweep.npz` directly: no replacement spectra,
normalization or resampling. Sample order, `sample_case_index` and case/sample identifiers
must align. Exposure is mapped from each observation's case, not replaced by one global value.
Air/vacuum wavelength medium and the instrument configuration hash are passed to the existing
API. That API accepts only the exact full detector axis or saved selected-pixel axis. Here the
full axis is supplied; the model applies its frozen pixel selection internally.

| Target | Public field and SI unit | Interpretation boundary |
|---|---|---|
| Excitation temperature | `excitation_temperature_K`, K | Not electron temperature |
| Effective upper-level column scale | `total_upper_column_density_m2`, m⁻² | Legacy field retained; not total gas density |
| Intrinsic Gaussian standard deviation | `intrinsic_gaussian_sigma_m`, m | Not automatically gas temperature |
| Source background amplitude | `source_background_amplitude_W_m2_sr_m`, W m⁻² sr⁻¹ m⁻¹ | Defined in source radiance space |
| Response tilt | `response_tilt_fraction`, 1 | Simulated instrument-response shape parameter |
| Background slope | `background_slope_fraction`, 1 | Simulated source-background shape parameter |

The legacy upstream first column uses excitation energy-scale eV. The comparison converts it
to kelvin using `e/k_B`. The conversion and Python, NumPy, SciPy and Pydantic versions are
recorded. Core counts remain detector-integrated counts, not count rates. Display wavelengths
may use nm; targets and signed estimate-minus-truth differences use SI. Differences are not
confidence intervals.

## 4. Exclusions, failures and warnings

Every observation and model slot is retained.

- `noise_mode=off`: preserve observation and truth with `excluded_source` and `noise_off`;
  ideal spectra are not treated as eligible observations from the noisy learning domain.
- Upstream `source_failed` / `sample_failed`: retain upstream status, original errors and
  slots, do not request inference, and record explicit `upstream_*` exclusion reasons.
- Noisy `sampled` / `saturation_limited`: request inference; existing mask, usable-pixel,
  saturation, exposure and numerical checks decide the outcome. Saturated rows are not relabeled.
- Finite nonphysical estimates: preserve values and mark `predicted_nonphysical`; never clip.
- Unavailable estimates: NPZ retains NaN, JSON uses null, and the page displays an em dash,
  not a numerical zero.
- Global contract, source or loading failure: independently mark prediction failed and retain
  partial files. Do not change a completed CPU job or its scientific outputs into failed.

QC warnings are not uncertainty. Training-range warnings do not establish extrapolation skill.

## 5. Lifecycle and artifact management

```mermaid
stateDiagram-v2
    [*] --> not_requested
    not_requested --> queued: Explicit empty inference request
    queued --> running: Exclusive runner claim
    running --> completed: Six-model results saved
    running --> failed: Errors and partial artifacts retained
```

Simulation and inference share one background executor. Busy admission is rejected while
status remains readable. Inference does not start automatically, retry automatically or overwrite
an existing prediction. A hard process stop may leave running state; restart only lists records.
For a new prediction version, explicitly use a new CLI output directory and retain the old one.
The workbench does not yet provide retry or prediction-version selection controls.

The default sidecar `predictions.v0.1.0/` is **outside** the immutable `outputs/` inventory:

```text
web-<server-generated-id>/
├─ job.inputs.manifest.json / job.state.json     Original job, unchanged
├─ outputs/                                    Original nine scientific files, unchanged
└─ predictions.v0.1.0/
   ├─ prediction.inputs.json / prediction.state.json
   ├─ runner.claim.json                        Exclusive runner; not HTTP-downloadable
   ├─ job-predictions.manifest.json
   ├─ job-predictions.npz                       n × 6 models × 6 targets
   ├─ predictions.csv                          One row per sample/model
   └─ job-predictions.zh.md / job-predictions.en.md
```

The manifest records job sources, fixed model paths/hashes, resolved arms, units, per-slot
status, runtime versions and source/output hashes. State replacement is atomic and content
checked; exclusive directory creation and a runner claim prevent concurrent execution. The
reader checks the saved snapshot, not fresh inference. Hash checks are not cryptographic
authentication against maliciously re-signed manifests. Historical web admission records UI
hashes at submission time; they do not bundle an executable old UI environment.

## 6. Operation

Start the workbench:

```powershell
.venv/Scripts/arspec simulate serve-m1-workbench configs/simulate/ar_i_m1_workbench_v0.1.0.yaml
```

Open `http://127.0.0.1:8769/index.en.html`, select a completed job and click “Run saved-model
inference (no training)”. After completion, switch model, case and observation. Ideal rows show
configured values but no estimates. CSV, NPZ and language-specific Markdown links are provided.

The CLI accepts an explicitly new directory:

```powershell
.venv/Scripts/arspec simulate predict-m1-job <completed-job-directory> configs/learn/ar_i_m1_job_models_v0.1.0.yaml <new-prediction-directory>
.venv/Scripts/arspec simulate inspect-m1-job-prediction <prediction-directory>
```

`POST /api/jobs/<id>/predict` accepts only `{}`: client model paths, weights, learning datasets
and truth cannot be submitted. Exact loopback Host, same-origin Origin, a per-launch write token
and body limits remain in force. `GET /api/jobs/<id>/predictions` exposes only completed saved
results. Downloads remain path/hash allowlisted. The registry is trusted local configuration;
`model_registry: null` disables page inference admission.

## 7. Progress and next step

The Chinese page actually ran inference once for `web-24601828f113a7fdacfa`. Saved shape:
4×6×6, retaining 24 sample/model slots with 12 noisy estimates and 12 ideal exclusions.
No failed or nonphysical estimate. The old-branch reference has `training_mean_imputation`
for one invalid feature imputed using the frozen model's training mean; this is not a
training-range warning. Initial checking/loading plus inference took 87.398 s. Forty-nine
targeted tests and scoped static checks passed; actual bilingual model switching and exclusion
display were checked. The CPU manifest hash is unchanged. For the requested row, the fixed
old-branch display estimates excitation temperature 16344.654 K versus configured approximately
18277.116 K, and background slope 0.0786653 versus 0.2. Errors are displayed without correction.

UI evidence: [full Chinese workbench screenshot](../../reports/workbench_prediction_ui_qa_20261003_v0.1.0/completed.zh.v1.1.jpg).
The panel below retains model, sample status and six targets. In a narrow window, the signed
difference column can be viewed by scrolling inside the table, not the entire page.

![Saved-model parameter comparison](../../reports/workbench_prediction_ui_qa_20261003_v0.1.0/parameter-panel.zh.jpg)

The M1 configuration → job → forward model → spectrum → saved estimate → comparison workflow
is now connected. Execution evidence is recorded in [progress.md](../progress.md); structural
tests are not presented as physical accuracy validation. Next: source-bound configurable batch
jobs, allowing multiple cases in one submission through the existing spectrum/inference APIs,
with per-case status and a batch summary rather than retraining or replaying old checks.
