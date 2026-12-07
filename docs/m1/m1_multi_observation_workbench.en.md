# Multi-instrument native observation recovery and comparison

Updated: 2026-10-04. Concise execution-log step 92.

[中文版](m1_multi_observation_workbench.zh.md) · [Task workbench](m1_observation_workbench.en.md) · [Truth-free task contract](m1_observation_task.en.md)

## 1. Purpose and scope

Three generic instruments now share packet registration, frozen submission, run-once execution,
native results and downloads. Instrument changes replace only the separate observation packet and
matching preset, not the page, task engine, forward kernel or optimizer. No common-grid interpolation
is introduced. A new read-only comparison tool collects saved paired results while preserving each
instrument's pixels, exposure and quality status.

These instrument configurations remain simulation assumptions, not measured calibrations.
The existing NIST ASD 5.12 snapshot and its source/version/access-date/content-hash records are
retained. No new atomic, cross-section, calibration or experimental data enter this step.

```mermaid
flowchart TB
  S[Frozen native study: grouping/status metadata only] --> A[4096 pixels / observation45 / new packet]
  S --> B[2048 pixels / observation79 / saved packet and result]
  S --> C[8192 pixels / observation113 / new packet]
  A --> PA[Matching 4096 preset]
  C --> PC[Matching 8192 preset]
  PA --> W[Unchanged workbench and task engine / no interpolation]
  PC --> W
  W --> G[Declared-start CPU admission]
  G --> F[Native-grid WLS / execute once]
  F --> R[Separate results and retained failures]
  B -->|Read-only reuse / no refit| R
  R --> D[Read-only native plots / masked residuals / SI estimates]
```

## 2. Instrument and observation mapping

| Instrument | Detector bounds / nm | Native pixels | Assumed ILSF FWHM / nm | Fit pixels, 650–950 nm | Observation | Action |
|---|---:|---:|---:|---:|---:|---|
| resolution-2048 | 200–1100 | 2048 | 0.25 | 683 | 79 | Reuse read-only |
| sampling-4096 | 200–1100 | 4096 | 0.10 | 1365 | 45 | New task, run once |
| narrow-8192 | 650–950 | 8192 | 0.10 | 8192 | 113 | New task, run once |

All three belong to frozen physical group
`sha256:421acbf43c95658e7c7afc6ad6e856c9e1a31c0819fbb86cfae68db486e78fab`
and the validation partition. Selection accesses grouping, profile, split and source-status metadata,
not parameter fields. Slots 44/78/112 are noise-off references and are not substituted for noisy observations.

Each new packet contains exactly six array classes: centers, edges, counts, sigma, usable mask and
exposure, with six source bindings and `simulation_development` provenance. Targets, CPU expected
observations and previous estimates are absent. Original source files may contain other research
fields, but export accesses only the established array whitelist.

Presets share the atomic snapshot, line selection, preview configuration, fit bounds, six SI parameter
bounds, three declared start fractions and both fitting arms. Only instrument, packet path and task
name differ. Bounds are not retuned after inspecting these observations.

## 3. Start and inspect

From the project directory:

```powershell
.venv/Scripts/python -m workflows.serve_observation_workbench serve configs/infer/ar_i_m1_observation_workbench_multi_v0.1.0.yaml
```

Chinese page: <http://127.0.0.1:8773/index.zh.html>; English page:
<http://127.0.0.1:8773/index.en.html>. The new port and workspace leave the previous 8772
configuration untouched. Service availability depends on the local process.

Read-only configuration/source/task inspection:

```powershell
.venv/Scripts/python -m workflows.serve_observation_workbench check configs/infer/ar_i_m1_observation_workbench_multi_v0.1.0.yaml
```

Choose completed tasks in the task selector to see their plots; registration/submission is unnecessary
for viewing. Packet/preset selection controls a future submission, whereas task selection controls
the results panel. They do not automatically follow each other. The saved observation79 task has a
disabled run control; a workspace-local execution flag is not its historical execution record.

A new task uses: select matching packet/preset → register → freeze → verify zero counters → explicitly
run once. Do not repeat that sequence for these completed examples. Failures and interrupted tasks
remain preserved and are not automatically retried.

## 4. Native-grid isolation

Submission requires exact center/edge and air/vacuum-medium agreement with the instrument;
tolerance interpolation is not accepted. Tests cover the 3×3 pairing matrix: all three matching
pairs pass and all six cross-instrument pairs reject. Actual packets use the same checks.
Incorrect pairing is rejected before basis construction, CPU propagation or optimization.

The workspace allows one executor. Both new tasks are frozen first; the 8192 task runs only after
the 4096 task ends. During basis construction, counters may show the last saved zero checkpoint,
not live CPU activity. Source drift, invalid weights, blocked inputs, backend denial and failed slots
retain explicit status rather than being removed.

## 5. Actual execution

The read-only report contains full values, original task paths and provenance. Task completion
and fit quality are interpreted separately.

Both new tasks completed, each with two arms, six successful optimizer attempts, ten full-CPU
propagations (four basis corners plus six declared probes) and zero new noise draws. The 4096/8192
durations are 191.875/191.174 s, totaling 383.050 s of new execution. Observation79 is not recomputed.

| Instrument | Arm | Quality status | χ² | χ² / valid pixel | Excitation temperature / K | Intrinsic σ / pm |
|---|---|---|---:|---:|---:|---:|
| resolution-2048 | joint_shapes | converged | 686.404599 | 1.004985 | 17605.85 | 24.25791 |
| resolution-2048 | fixed_shapes | converged | 749.704467 | 1.097664 | 17104.55 | 24.04759 |
| sampling-4096 | joint_shapes | converged | 1420.125326 | 1.040385 | 20859.51 | 29.14302 |
| sampling-4096 | fixed_shapes | converged | 1471.697289 | 1.078167 | 19144.90 | 29.11247 |
| narrow-8192 | joint_shapes | boundary_limited | 8659.171644 | 1.057028 | 19999.58 | 30.40226 |
| narrow-8192 | fixed_shapes | converged | 8715.664011 | 1.063924 | 17370.70 | 30.39185 |

The narrow joint arm reaches the declared response-tilt upper bound 0.15
(saved value 0.14999999999979605); bounds are not expanded and no refit occurs. The sampling joint
temperature is approximately 28.62 K below its upper bound; absence of a boundary flag does not
establish reliability. None of the six arms has excessive start disagreement, which is not proof of
identifiability.

Each new task passes six CPU admission comparisons before optimization. Maximum signal relative
L2 / active relative difference is 7.43357e-5 / 7.22686e-4 for 4096 and 1.81726e-4 / 1.39143e-3 for
8192, with unchanged 1e-3 / 7e-3 tolerances. These finite declared probes do not establish agreement
at every point of continuous parameter support.

[Full English numerical report](../../reports/m1_multi_observation_comparison_20261004_v0.1.0/comparison.en.md)
 / [Chinese numerical report](../../reports/m1_multi_observation_comparison_20261004_v0.1.0/comparison.zh.md)
 / [269-input binding and full result manifest](../../reports/m1_multi_observation_comparison_20261004_v0.1.0/comparison.manifest.json).

![Native spectra and saved fits/residuals](../../reports/m1_multi_observation_comparison_20261004_v0.1.0/native-instrument-comparison.png)

## 6. Plot and residual interpretation

Each plot row represents one instrument: observed/saved fitted spectra on the left and masked
standardized residuals on the right. Curves follow native pixel boundaries without resampling.
All rows display 650–950 nm while preserving their full native arrays. Full-band pixels outside
this fitting domain do not contribute to the fit objective.

The left axis is count rate per native pixel, obtained by dividing once by saved exposure; it does
not apply the response again. Pixel intervals differ, so these are not per-nanometer spectral densities.
Peak height is not a sensitivity ranking. Pixel width and ILSF both vary across these configurations;
this is not a one-factor pixel-count ablation.

\[
r_i=(\widehat y_i-y_i)/\sigma_i,\qquad
\chi^2=\sum_{i\in M}r_i^2,\qquad
\mathrm{RMS}_r=\sqrt{\chi^2/m}.
\]

M contains finite valid pixels within the fitting mask and m is its size. Chi-square per valid pixel
is a residual diagnostic, not the reduced statistic χ²/(m−k), nor parameter accuracy across different
noise/resolution models. Three observations from one physical group do not establish instrument rankings.

Temperature means excitation temperature, not electron temperature. Intrinsic width means Gaussian
sigma, not FWHM. The fixed-shape arm optimizes four parameters and retains response tilt/background
slope at 0/0.05, marked fixed. Convergence, start agreement, absence of bounds or smaller residuals
do not independently establish reliable physical parameters.

## 7. Read-only implementation and reuse

The new [comparison module](../../src/arspectwin/infer/m1_observation_comparison.py) calls saved
workbench state/result/spectrum APIs, not a CPU forward solver or optimizer. It requires a common
source study, group and split, distinct instruments and one observation per task. Protocol mismatch,
saved-objective mismatch or source drift prevents a success report. Failure status, messages and
missing estimates remain intact rather than replaced by zero or another fitting arm.

Output must be a new separate directory, outside protected sources, packets, code and task workspaces.
The manifest binds inputs/code/output hashes. Do not execute again into an existing output directory.

```powershell
.venv/Scripts/python -m workflows.report_observation_comparison configs/infer/ar_i_m1_observation_workbench_multi_v0.1.0.yaml reports/another_new_comparison_directory saved-resolution-79 web-f05fe625a8be4adee34a web-47baec24addc0e0e47d7
```

## 8. Verification scope and next step

Targeted checks cover native pairing, residual RMS, failure preservation, saved-objective mismatch
and protocol rejection, alongside existing workbench registration, run-once behavior, exclusive leases,
same-origin restrictions and read-only saved tasks. Earlier studies are not all rerun or newly validated.

Sixteen new tests and eight workbench regressions passed: 24 distinct targeted tests. Scoped Ruff
and strict Mypy pass. Each new actual task underwent one read-only replay with CPU propagation
and optimization forbidden; report generation additionally forbade new forward-basis construction.
The actual minimal packets also passed the read-only 3×3 pairing check. Computer-use-guided page
checks cover both languages, the 4096 full-range count-rate view and the 8192 boundary marker,
without refitting. Screenshots are retained separately.

Read-only HTTP audit covers six saved objectives with zero maximum absolute difference
(rtol 1e-10, atol 1e-8), 42 byte-identical artifact downloads and exact saved/native API JSON agreement.
The original study's 244 sources, observation17/79 task sources (198/199) and old workbench's
223-file identity remain unchanged. The new platform binds 233 files; each new task binds 200
sources; the comparison manifest binds 269 inputs.

[Zero-calculation freeze receipt](../../reports/m1_multi_observation_evidence_20261004_v0.1.0/freeze-receipt.json)
 / [Actual native pairing](../../reports/m1_multi_observation_evidence_20261004_v0.1.0/native-pairing-receipt.json)
 / [Completed Chinese page](../../reports/m1_multi_observation_evidence_20261004_v0.1.0/completed-narrow.zh.png)
 / [Completed English page](../../reports/m1_multi_observation_evidence_20261004_v0.1.0/completed-narrow.en.png)
 / [Read-only integrity audit](../../reports/m1_multi_observation_evidence_20261004_v0.1.0/platform-integrity-audit.json).

Overall: simulation/instrument chains, frozen data, research recovery, truth-free observation tasks and
the UI are connected. This step completes shared three-instrument operation and saved-result comparison,
not a new physical process or diagnostic-accuracy acceptance. Next is a read-only local sensitivity /
identifiability report from saved fast-forward bases, identifying distinguishable versus confused
parameter directions without repeating completed fits.
