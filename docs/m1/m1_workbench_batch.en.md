# Batch-case submission and per-case summaries

Date: 2026-10-03. Scope: bounded batch admission and independent quality/error reports in M1.
Chinese counterpart: [m1_workbench_batch.zh.md](m1_workbench_batch.zh.md).

## 1. Purpose and boundaries

The previous page configured one requested case per job. A batch now contains a fixed reference
and 1–6 requested cases sharing a seed and noisy-repeat count. Cases use the existing CPU forward
model, full-pixel spectra, masks, saved predictors and source checks. No physical process or
external data is added. Single-case admission and existing jobs remain readable. New jobs are
neither automatically merged into the learning set nor used for retraining.

```mermaid
flowchart TD
    A[Current bounded form] --> B[Draft cases<br/>1–6 entries with frozen order]
    B --> C[Fixed reference plus requested cases<br/>shared seed and noisy-repeat count]
    C --> D[One background CPU job]
    D --> E[Full-pixel spectra and case QC]
    D --> F[Independent simulation summary]
    E --> G[Explicit saved-model inference]
    G --> H[Independent prediction summary<br/>per-case, model and target errors]
    F --> I[Page and CSV/bilingual MD]
    H --> I
```

Batch means sequential cases within one job, not a parallel CPU backend. Simulation and inference
still share one executor; busy admission is rejected. Interface limits are not experimental
distributions. Excitation temperature remains a population-model scale, not electron temperature.

## 2. Operation and input contract

The launch command and address remain unchanged:

```powershell
.venv/Scripts/arspec simulate serve-m1-workbench configs/simulate/ar_i_m1_workbench_v0.1.0.yaml
```

At `http://127.0.0.1:8769/index.en.html`:

1. Configure the current case and click “Add current case to batch”.
2. Change parameters and add another case. Adding copies values; later form edits do not alter drafts.
3. Set the shared seed and noisy-repeat count, then click “Submit whole batch”.
4. Inspect job state, case spectra and simulation summary. Request saved-model inference explicitly.
5. After inference, select the saved model above and summary target below to inspect per-case errors.

Removing/clearing draft cases affects only unsubmitted browser state, not jobs or files. Successful
admission clears the draft. Drafts do not persist through reload or language navigation; the frozen
request is authoritative. The shared seed/repeats use form values **at submission**, not values
when each draft case was added.

| Contract | Behavior |
|---|---|
| Requested cases | 1–6 plus one server-added reference: 2–7 total |
| Case fields | Seven existing bounded parameters; no client paths, backend, model, truth or case ID |
| Noisy repeats | 0–3 per case, plus one noise-off observation |
| Seed | Shared 0…2³²−1; existing seed/case-index/draw-index stream branching |
| Order and IDs | `reference`, then ordered `case_001`…`case_006` |
| Duplicate requests | Reject identical normalized requests, not all physically equivalent configurations |
| Resource cap | At most 7×4=28 native observation slots; unchanged 8192-byte request limit |

All slots survive. Reordering cases changes stream indices; a shared seed does not mean the same
noise realization across cases. Single/batch requests use the same scenario builder. Historical
admission reads compare every scenario, order, seed and repeat count, rejecting request tampering
even if an admission checksum has been recomputed.

Example: `configs/simulate/ar_i_m1_workbench_batch_request_v0.1.0.yaml`:

```yaml
cases:
  - temperature_factor: 0.9
    exposure_factor: 1.25
  - temperature_factor: 1.1
    exposure_factor: 1.25
noisy_replicates: 1
random_seed: 202610032
```

This is a simulation request, not atomic, calibration or experimental data. Factors are relative
to the source-bound control. Other fields use existing form defaults; source and response shapes
inherit the reference.

## 3. Contents and statistical definitions

`src/arspectwin/simulate/m1_job_summary.py` reads saved jobs only, without forward calculation,
inference or noise draws. A simulation summary is saved at CPU completion; a separate prediction
summary follows batch inference. Each has independent state, sources, output hashes and errors.
CPU/inference failure does not prevent an available failure summary. Summary failure is recorded
independently and does not change the original job state.

Simulation summaries retain requested parameters, actual case status, exposure, peak expected
counts, grid relative L2, expected/recorded slot counts, sample-status counts and original errors.
Missing computed cases/observations use `not_recorded` and null, retaining planned counts rather
than inventing zero counts, zero failures or generated observations.

Prediction summaries add per-case/model prediction-status counts, warning rows, metric denominator
n, and six SI targets' signed mean error, MAE and RMSE:

\[
e_{ij}=\widehat\theta_{ij}-\theta_{ij},\quad
\overline e_j=\frac{1}{n}\sum_i e_{ij},\quad
\mathrm{MAE}_j=\frac{1}{n}\sum_i|e_{ij}|,\quad
\mathrm{RMSE}_j=\sqrt{\frac{1}{n}\sum_i e_{ij}^2}.
\]

Only `predicted`/`predicted_with_warnings` rows with wholly finite estimates/truth enter metrics.
Ideal, upstream-failed, numerical-failed and `predicted_nonphysical` slots remain in counts and
original outputs, but not averages. An additional count records finite-value rejections. For no
eligible rows, n=0 and metrics are null/em dash, not zero. Finite warned estimates remain included
with a separate warning count.

With one noisy row per case, n=1 RMSE is one absolute error, not an error bar, noise variance or
confidence interval. There is no cross-case aggregate “global accuracy”, truth-based model
selection, or claim these development cases are independent of training. Estimates are neither
clipped nor replaced by configured truth.

## 4. Artifacts, interfaces and management

```text
web-<server-generated-id>/
├─ request / job state / outputs/               Original CPU request and scientific outputs
├─ predictions.v0.1.0/                         Existing frozen-model inference
├─ batch-summary.simulation.v0.1.0/
│  ├─ summary.state.json / job-summary.manifest.json
│  ├─ cases.csv / metrics.csv
│  └─ job-summary.zh.md / job-summary.en.md
└─ batch-summary.predicted.v0.1.0/               Same layout, adding prediction errors
```

Neither `outputs/` nor prediction files are changed. Summary directories refuse overwrite; state
replacement is atomic. Simulation-stage `metrics.csv` has only a header because inference has
not run, not because all errors equal zero. Bindings include job state, frozen input, operating
configuration, scientific manifest and summary code; prediction summaries additionally bind
inference inputs/state/manifest/arrays. Page reads check saved state/output hashes, not repeated
complete model gates.

| Interface | Scope |
|---|---|
| `POST /api/batches` | Bounded payload with existing exact Host, same-origin Origin and launch token |
| `GET /api/jobs/<id>/summary` | Latest complete summary; retains simulation summary if prediction summary fails and displays independent failure state |
| `GET /jobs/<id>/<summary-directory>/<file>` | State/manifest allowlist, never arbitrary directory serving |
| `submit_batch` | Package API returning the original job ID; execution remains background |
| `save_job_summary` | Package API reading sources and writing an explicitly new summary directory |

Historical single-case jobs are not automatically rewritten. The CLI can explicitly add a new
independent summary:

```powershell
.venv/Scripts/arspec simulate summarize-m1-job <job-directory> <new-summary-directory>
.venv/Scripts/arspec simulate summarize-m1-job <job-directory> <new-summary-directory> --prediction-directory <saved-prediction-directory>
```

Worker activity keeps page polling through the short CPU-completed/summary-writing interval;
polling stops at terminal completion. History is not rerun automatically. There is no cancel,
preempt, resume or scheduler. Browser drafts are not durable jobs. Hashes check integrity, not
identity against maliciously re-signed manifests.

## 5. Progress and next step

Actual page job: `web-11049401f0f6348e4aa7`, matching the example. Three cases, six 8192-pixel
observations and three new noise draws took 80.166 s of CPU execution. All cases/samples were
ready/sampled, without failures or saturation; maximum grid relative L2 was 0.000405982123,
below 0.001. Initial model loading/gates plus inference took 87.822 s. Saved shape 6×6×6:
18 noisy estimates and 18 ideal exclusions, with no prediction warnings, failures or nonphysical
estimates. Two summary snapshots were saved; metrics CSV has 3×6×6=108 rows. Fixed old-branch
excitation-temperature signed errors: reference +691.592 K, low-temperature request +1296.237 K,
high-temperature request −811.038 K. Each case has n=1.

Sixty-three targeted tests and scoped static checks passed. Actual duplicate-draft rejection,
order, two-stage summaries, case/model/target and bilingual interactions were checked. Previous
job/prediction manifest hashes are unchanged. UI evidence:
[full Chinese workbench](../../reports/workbench_batch_ui_qa_20261003_v0.1.0/completed.zh.jpg).
The panel below shows the fixed old-branch excitation-temperature summary; in narrow windows,
scroll inside the table to see RMSE/warning columns.

![Per-case quality and error summary](../../reports/workbench_batch_ui_qa_20261003_v0.1.0/summary-panel.zh.v1.1.jpg)

Actual batch/inference/test evidence is recorded in [progress.md](../progress.md); structural tests
are not physical-accuracy or experimental-diagnostic validation. The operational workflow now
supports batches and per-case quality/error reports. Next: parameter-scan presets and line-response
comparisons connecting excitation temperature, upper-column scale, width and exposure changes
to spectral changes through these batch/report interfaces.
