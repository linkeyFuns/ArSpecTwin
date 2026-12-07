# M1 simulation-preparation delivery: startup, outputs and interfaces

Execution dates: 2026-10-03–2026-10-04; execution log step 77. [中文版](m1_preparation.zh.md).

## 1. Start, then inspect results

In PowerShell at the repository root:

```powershell
./Start-ArSpecTwin.ps1
```

Open the [Chinese workbench](http://127.0.0.1:8769/index.zh.html) or
[four-axis comparison](http://127.0.0.1:8769/scan-comparison/index.zh.html).
English entries are `/index.en.html` and `/scan-comparison/index.en.html`.
The script locates the existing `.venv` and configuration relative to itself, so an absolute script
invocation also works from another working directory. It downloads nothing, changes no execution
policy, opens no external listening interface and resumes no old jobs.

If PowerShell policy blocks scripts, do not weaken it. Use the equivalent root-directory command:

```powershell
.venv/Scripts/python -X utf8 -m arspectwin.cli simulate prepare-m1 configs/simulate/ar_i_m1_preparation_v0.1.0.yaml
```

First startup runs the existing service in the foreground; keep the terminal open. Ctrl+C stops
admission and waits for active CPU work. A matching running service is reused without starting a
second one or interrupting its work. An unverified occupied port causes an error, not process termination
or port reassignment. This is one-command startup, not a Windows desktop installer.

## 2. Preparation checks

```mermaid
flowchart TD
    A[Existing environment and configuration] --> B[Read-only readiness checks]
    B -->|Missing files / source drift| C[Record blocked reasons; fabricate nothing]
    B -->|ready_to_start| D[Exclusive bind probe and loopback identity]
    D -->|Available port| E[Existing foreground workbench]
    D -->|Matching identity| F[Reuse service; retain active work]
    D -->|Unverified listener| G[Stop startup; terminate no process]
    E --> H[View saved results / explicitly submit simulation]
    F --> H
```

Eight checks cover runtime, strict configuration, source demo, entry implementation, UI assets, library,
saved model files and comparison. File-tree checking verifies recorded byte hashes only. It does not
propagate spectra, load arrays for physical acceptance, fit or train. Model-file readiness is not
prediction replay; explicit inference retains its original independent checks.

Service identity freezes workbench configuration, request template and ordered entry-module/UI hashes
at creation. Editing a file does not make an old service appear restarted. Probing sends a bounded
GET to the configured numeric-loopback `/api/meta`, never a write request or task token.
Windows may time out before refusing a connection to an empty port, so availability is checked by
exclusive bind before HTTP identity. A race before the final bind fails normally, without taking a port by force.

Check only, without starting:

```powershell
./Start-ArSpecTwin.ps1 -CheckOnly
./Start-ArSpecTwin.ps1 -CheckOnly -ReportPath reports/my_preparation_check_v0.1.0.json
```

Reports require a new file outside scientific source/job/library/model directories. Failed checks retain
reasons; sources are rechecked before writing. A report is a timestamped local snapshot, not a guarantee
of future availability. Failed/corrupt historical jobs remain visible; non-required historical failures
do not block other saved views or trigger reruns.

## 3. File and output inventory

Paths below are repository-relative. The service whitelist is not a repository-wide file browser.

| Item | Location / entry | Purpose |
|---|---|---|
| One-command starter | `Start-ArSpecTwin.ps1` | Existing project Python, not another environment |
| Preparation config | `configs/simulate/ar_i_m1_preparation_v0.1.0.yaml` | Binds workbench and requires saved comparison |
| Workbench config | `configs/simulate/ar_i_m1_workbench_v0.1.0.yaml` | Fixed loopback port, source, jobs, library and model registry |
| Source demo | `reports/pre_experiment_ar_i_m1_simulation_demo_v0.1.0/` | Saved M1 sources and instrument assumptions, not measured calibration |
| Historical / new jobs | `reports/pre_experiment_ar_i_m1_workbench_jobs_v0.1.0/web-…/` | Frozen requests, durable states, native counts and sidecars |
| Four-axis comparison | `scan-comparison.v0.1.0/` under jobs root | 12 cases, 24 records, 432 windows; [guide](m1_scan_comparison.en.md) |
| Expanded saved library | `reports/pre_experiment_ar_i_m1_expanded_portal_v0.1.0/` | Read-only page for 200 saved observations |
| Model registry | `configs/learn/ar_i_m1_job_models_v0.1.0.yaml` | Three model families, six old/new instances; no automatic selection/training |
| Execution history | `docs/progress.md`, `docs/execution_log.en.md` | Executed work and evidence, not new credit for old checks |
| This step's evidence | `reports/m1_preparation_delivery_20261003_v0.1.2/` | Readiness, code wheel and isolated installation checks; earlier trials retained |

The current snapshot has eight ready checks, 331 bound input files and six completed historical jobs.
Completed workflow status does not replace case QC; the original comparison retains physical explanations and counts.

## 4. Reproduce a new simulation, not an old job

Normal use: start the workbench, explicitly choose a single-axis preset or batch cases, set seed/repeats
and submit. Startup only views saved results; submission initiates CPU work. Fixed terms and controls
are in the [scan guide](m1_parameter_scan.en.md) and [batch guide](m1_workbench_batch.en.md).

A file-driven rehearsal may use the existing request with a new, nonexistent output directory:

```powershell
.venv/Scripts/arspec simulate submit-m1-job configs/simulate/ar_i_m1_simulation_job_v0.1.0.yaml reports/my_m1_reproduction_v0.1.0
.venv/Scripts/arspec simulate inspect-m1-job reports/my_m1_reproduction_v0.1.0
.venv/Scripts/arspec simulate run-m1-job reports/my_m1_reproduction_v0.1.0
```

These are explicit examples for later user execution; none of these generation commands ran in this step.
Submission freezes configuration/sources, execution runs once, and terminal states are not rerun.
Repeated seeds are not independent statistical evidence. Failures and partial outputs remain.
Do not delete old directories or change their sources to rerun; revise configuration and select a new directory.
Core units remain SI, while nm is a display unit. Excitation temperature is not electron temperature.

## 5. Code wheel and environment boundary

`workflows/build_local_code_wheel.py` uses already-installed setuptools≥75/wheel in a new staging directory.
It downloads no build tools and copies no virtual environments, reports, atomic snapshots, model weights
or experiments. Exact code and nine HTML/CSS/JS resource bytes are required; unexpected, missing,
changed or duplicate members are rejected. Failed state and staging remain; existing builds are not overwritten.

An actual `arspectwin-0.1.0-py3-none-any.whl` was built with 164 Python files, nine UI files and five standard
distribution metadata members. Builder: Python 3.12.14, setuptools 84.0.0, wheel 0.48.0.
Project Python 3.13.12 installed it offline into an independent `--target` directory. CLI/resource imports
were confirmed to originate there, not from the editable checkout. This smoke check still uses already
installed third-party dependencies; it does not establish offline operation on a dependency-free machine.

Final wheel SHA-256: `f33c93bb743a840c43bc08969939a4319e84cae2d19582fd46d89d370eac2c27`.

Build command (the selected Python must already have the tools; output must be new):

```powershell
<Python with setuptools and wheel> workflows/build_local_code_wheel.py <new-build-directory>
```

The wheel excludes root launcher, configurations and scientific results; supply them separately for use.
Existing physical/model manifests bind absolute source locations, so arbitrary relocation is not claimed
reproducible. This is local project preparation and an internal installation snapshot, not a portable
scientific-data bundle or release approval. External-data license/selection statuses remain unchanged;
generic simulated instrumentation is not calibration. A legacy license-metadata deprecation warning
remained; the license text and rights were not altered.

## 6. Experimental-data integration points

Experiment inputs remain separate from simulation results. Existing interfaces do not require rewriting
the simulation algorithms:

| Layer | Existing module / file | Inputs and boundary |
|---|---|---|
| Intake | `experiment/intake.py`; `configs/experiments/README.md` | Raw/dark/mask/calibration CSV; per-file source/version/date/hash/rights and separate human review |
| Empty CSV headers | `configs/experiments/templates/` | Column names only, no invented measurement values; wavelengths in m, exposure in s |
| Observations/preprocessing | `experiment/observation.py`, `experiment/preprocess.py` | Full pixel axis, masks, dark treatment and negative counts retained; no invented variances |
| Calibrated context | `instrument/experimental.py` | Measured wavelength, ILSF, response and electronics identities; no generic-calibration fallback |
| Forward/comparison | `infer/experimental_m1.py`, `infer/experimental.py` | Explicit parameters and source bindings; full-pixel predictions and reason-coded states |

Exact fields follow the [existing intake protocol](../notes/experimental_data_intake.md) and strict schemas.
Preparation adds no nominal measurement values. Example interface commands, not executed here:

```powershell
.venv/Scripts/arspec experiment validate-intake <manifest.yaml> <data-root> --report-path <new-intake-report.json>
.venv/Scripts/arspec experiment inspect-observations <manifest.yaml> <intake-report.json> <data-root>
```

Machine-valid is not human-approved. Saved simulation-model predictions do not automatically become
experimental parameter diagnostics.

## 7. Executed checks and next milestone

76 targeted tests passed: 27 new preparation/packaging cases and 49 related cases. They cover read-only
inspection, drift, failure inventory, exclusive reports, port identity, empty Windows ports, bounded GET,
nine resource declarations and exact wheel-member/byte constraints. Scoped Ruff and core Mypy passed.
Actual foreground startup, matching-service reuse, isolated installation and CLI checks were completed.
This is not a whole-suite or public-service security certification.

Overall: M1 algorithms and separate reports now form a startable, viewable, traceable, installation-checked
simulation-preparation workflow. Next: expose modular simulated-instrument configuration in the platform,
making wavelength range, pixel count and resolution configurable while isolating results/models by
instrument identity, instead of replaying the same spectra.
