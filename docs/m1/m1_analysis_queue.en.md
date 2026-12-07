# M1 multi-physical-group queue, budget and coverage inventory

Stage 97; updated 2026-10-05. [中文版](m1_analysis_queue.zh.md).

## 1. Purpose and construction

Stage 96 connected complete analysis for one physical group. This step adds a batch queue:
declare groups and input modes, check provenance, physical identities and operation budgets,
then process sequentially into isolated overviews, status inventories and bilingual reports.
Different instruments or repeated analyses of the same physical group are not independent
conditions. Existing physics, recovery, sensitivity and finite-path modules are unchanged;
no physical process is added.

```mermaid
flowchart TD
  A[Predeclare groups and modes] --> B[Source hashes / group deduplication / budget admission]
  B --> C{Process in declared order}
  C --> D[Complete bundle: read-only reuse]
  C --> E[Saved finite paths: read-only reuse]
  C --> F[Pipeline config: run once in isolated new directory]
  F --> G{Complete counts within reservation?}
  G -->|No| H[Retain failure; block later new compute]
  H --> D
  H --> E
  G -->|Yes| I[Continue next independent group]
  D --> J[Group overviews / status CSV / bilingual batch report]
  E --> J
  I --> J
```

## 2. APIs and input modes

The new `arspectwin.identifiability.m1_analysis_queue` module provides:

| API | Role |
|---|---|
| `prepare_queue(config)` | Read-only input and budget preflight; no queue creation |
| `run_analysis_queue(config, directory)` | Run once sequentially in an exclusive directory |
| `inspect_analysis_queue(directory)` | Check state checksum and read checkpoints |
| `verify_analysis_queue(directory)` | Check sources, inventory, group/slot order and saved counts; no scientific replay |

Each group selects one mode. Paths are relative to the queue configuration:

```yaml
groups:
  - alias: saved_condition
    saved_bundle_directory: ../../reports/a_completed_analysis_bundle
  - alias: legacy_condition
    saved_paths_directory: ../../reports/a_saved_finite_path_package
  - alias: new_condition
    pipeline_config: a_separately_declared_single_group_pipeline.yaml
```

This illustrates modes, not a runnable complete configuration. Legacy finite paths register
directly without recreating old bundles. New configurations use the stage-96 API and produce
isolated `groups/<alias>/bundle/` outputs. Each single-group pipeline still requires a common
physical group and fit protocol across distinct instruments. Duplicate physical identities are
rejected during preflight. Selection uses declared identities, not parameter truth, fit error
or outcome rankings.

## 3. Budget semantics

Budgets are integer operation counts, not seconds, memory limits or machine CPU utilization:

```yaml
budget:
  maximum_new_cpu_propagations: 0
  maximum_new_optimizer_attempts: 0
  maximum_analysis_prediction_evaluations: 0
execution_policy: sequential_continue_independent_no_retry
```

All three limits are zero for this saved-reuse example. New computation requires explicitly
increased limits in a new configuration. Preflight checks the entire conservative work envelope;
exceeding any limit rejects execution before creating a queue.

| Input/stage | Conservative reservation |
|---|---:|
| Saved complete bundle or finite-path package | Zero new compute; historical work not charged |
| New observation task, one instrument/observation, S declared starts | CPU ≤ 4 + 2S; optimizer attempts ≤ 2S |
| Each instrument in a pipeline, both fit arms | Sensitivity fast predictions ≤ 25 + 17 = 42 |
| Each instrument, two arms and K nonzero finite steps | Finite-path fast predictions ≤ 2K |

The CPU envelope includes four continuum-basis corners and at most two arms × S admission
probes. Deduplication, failure and infeasibility may reduce actual counts. Analysis follows the
stage-96 counting scope: sensitivity and finite-path predictions only, excluding comparison's
saved-prediction replay, optimizer objective evaluations and SVD calls.

This is not an OS resource throttle or wall-time guarantee, and it cannot forcibly stop between
every internal scientific-kernel call. Completed groups report actual counts. Incomplete counts
are lower bounds, with budget compliance `null`. Unknown accounting or a breached group envelope
blocks later new computation while saved groups can continue. No automatic retry, bound expansion
or added starts in response to unsatisfactory results. Caught queue/child-pipeline interruptions
stop later groups and retain every slot.

## 4. Commands and outputs

Run from the repository root:

```powershell
.venv/Scripts/python workflows/run_analysis_queue.py plan configs/identifiability/ar_i_m1_analysis_queue_v0.1.0.yaml
.venv/Scripts/python workflows/run_analysis_queue.py run configs/identifiability/ar_i_m1_analysis_queue_v0.1.0.yaml reports/m1_analysis_queue_20261005_v0.1.0
.venv/Scripts/python workflows/run_analysis_queue.py status reports/m1_analysis_queue_20261005_v0.1.0
.venv/Scripts/python workflows/run_analysis_queue.py verify reports/m1_analysis_queue_20261005_v0.1.0
```

The example directory has already run; its run command must refuse reuse. New batches require
new configurations/directories. `run` exits 0 on success or 2 after saving failure, interruption
or results containing failures. CLI preflight prints configuration/reservation summaries; full
bindings are available through the Python result and immutable plan.

```text
analysis-queue/
├─ analysis-queue.plan.json          # All group declarations, budget and input hashes
├─ queue.claim.json                  # Run-once claim; no automatic resume
├─ analysis-queue.state.json         # Groups, all fit slots, errors, counts and coverage
├─ groups/<alias>/overview.{zh,en}.md # Separate reports with contiguous stage tables
├─ groups/<alias>/bundle/            # New pipeline executions only
├─ coverage.csv                     # Group / split / instrument / arm / saved-state index
├─ analysis-queue.zh.md / .en.md     # Bilingual batch report
└─ analysis-queue.manifest.json      # Source and output-inventory hashes
```

Failed/unexecuted groups and all predeclared fit slots survive. Unknown point counts are not
certified as zero: totals sum known counts with `point_counts_complete`. Source drift retains
original hashes and verification refuses it. CSV is a saved-state index, not training data or
an eligibility-filtered dataset. Join `group_alias` to JSON group-processing states, errors and
source verification; historical CSV `converged` does not establish current trust after a group
source failure. Forced process termination/power loss may leave only checkpoints, not completion.

## 5. Actual execution and acceptance

Two existing validation physical groups were predeclared, without refits or new weak directions:

| Saved physical group | Input | Fit states | Finite-path slots |
|---|---|---|---|
| 421acbf4… (original 79/45/113) | Stage-94 finite paths | Five converged, one boundary-limited | 41 computed, six baselines, seven infeasible |
| dd5ce2d4… (original 93/59/127) | Stage-96 complete bundle | Three converged, three boundary-limited | 31 computed, six baselines, 17 infeasible |
| Total | Two groups, three instrument profiles | 12 slots: eight converged, four boundary-limited | 108 slots: 72 computed, 12 baselines, 24 infeasible |

Twelve sensitivity points are accepted and 12 paths completed. Of 72 saved computed points,
59 satisfy the inherited linearity rule and 13 exceed it; 12 baselines are not assessed. These
are not new predictions, instrument accuracy rankings, confidence intervals or entire-domain
coverage. Both groups remain validation data, not a new blinded test set.

Actual queue processing took 7.611 s, excluding preflight and terminal report/inventory writing.
New CPU, optimizer, analysis-prediction and noise counts are all zero and complete. Verification
passed for 593 source bindings and nine output files. Ten forbidden scientific entrypoints were
called zero times during actual execution/verification; both original source-manifest hashes
remain unchanged. Twenty-six new tests plus 100 neighboring regressions passed, 126 in total;
scoped Ruff and strict Mypy passed. New-computation queue branches are software-tested; actual
execution here exercises the two saved-result modes only. No new physical conditions were run.
See stage 96 for actual scientific-kernel execution evidence.

[English batch report](../../reports/m1_analysis_queue_20261005_v0.1.0/analysis-queue.en.md) ·
[Status-index CSV](../../reports/m1_analysis_queue_20261005_v0.1.0/coverage.csv) ·
[Verification receipt](../../reports/m1_analysis_queue_evidence_20261005_v0.1.0/verification-receipt.json).

The previous table-layout issue is repaired in a separate
[group overview](../../reports/m1_analysis_queue_20261005_v0.1.0/groups/validation-dd5ce2d4/overview.en.md):
all stage rows remain contiguous, with links after the table. Old frozen reports, source code
and scientific results are not rewritten.

## 6. Overall progress and next capability

```mermaid
flowchart LR
  A[Simulation and native observations] --> B[Multi-instrument recovery]
  B --> C[Local sensitivity and finite paths]
  C --> D[Stage 96: single-group orchestration]
  D --> E[Stage 97: group queue / budget / inventory]
  E --> F[Next: batch navigation and group viewing]
```

The simulation workflow now has single-group automated analysis and budgeted multi-group
organization. This step delivers batch management and traceability, not new physical-accuracy
claims. Next: batch-result navigation linking physical group, instrument, fit arm and step to
existing native-spectrum panels and exports, without refitting for UI construction. Excitation
temperature is not electron temperature.
