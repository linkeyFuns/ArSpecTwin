# M1 unified local entry and owned startup lifecycle

Version v0.1.0. Date 2026-10-05. Execution stage110.

## 1. Delivered capability

One independently reviewable capability connects the simulation workbench, latest frozen-model
browser and saved same-observation diagnostics through a single startup. It adds no physics process
or regression algorithm and changes no historical spectra, regularization strengths or errors.
Model-family labels prevent accidental mixing of older task predictors with the latest models.

```mermaid
flowchart TD
    A[Start-ArSpecTwin-Platform.ps1] --> B[Unified hub 127.0.0.1:8770]
    B --> C[Simulation workbench 8771\nFour nominal instrument profiles]
    B --> D[Prediction browser 8772\nSix stage107 frozen feature models]
    B --> E[Saved diagnostics 8770/diagnostics\nStage108 matched observations]
    C --> F[Independent job storage\nExplicit submissions only]
    D --> G[192 saved observations\nExplicit single-row prediction only]
    E --> H[12 observations / 4 validation groups\n24 saved fits / 864 parameter records]
```

The workbench links to its existing 200-row saved library. The latest learning browser uses a
different 192-row frozen inventory; these counts must not be added as independent physical groups.

## 2. Usage

Run in the project directory:

```powershell
./Start-ArSpecTwin-Platform.ps1
```

After the console reports readiness, open `http://127.0.0.1:8770/`. Initial source hashing and frozen
weight admission take time; entry links remain disabled until metadata loads. No dependency download,
execution-policy modification, automatic simulation, prediction, optimization or training occurs.

The equivalent direct command requires a new output directory:

```powershell
.venv/Scripts/python -X utf8 -m workflows.serve_platform serve configs/platform/ar_i_m1_platform_v0.1.0.yaml reports/m1_platform_manual_session
```

Read-only inventory check without servers:

```powershell
.venv/Scripts/python -X utf8 -m workflows.serve_platform check configs/platform/ar_i_m1_platform_v0.1.0.yaml
```

|Entry|Purpose|Execution boundary|
|---|---|---|
|Simulation workbench|Choose the8192-pixel reference,4096/2048-pixel full-band profiles or650–950 nm profile; browse the library or submit jobs|CPU work is explicit; its job predictors are legacy models|
|Latest prediction browser|Native wavelengths/counts/sigma/masks, saved six-target outputs and frozen model selection|Browsing does not evaluate a model; Predict evaluates one chosen row|
|Joint diagnostics|Saved heatmap, metrics, CSV and bilingual reports|No fitting, error recomputation or NPZ truth access|

Use the hub's Stop button, or idle Ctrl+C. Only this session's three services close; reports and jobs
remain. A stop request returns409 while scientific work remains active, without cancelling it.
Actual testing exercised the service components and owned-stop endpoint. The PowerShell launcher
passed syntax parsing but was not separately run to start another duplicate test session.

## 3. Model versions and scientific meaning

- Latest browser: `stage107_grouped_feature_ridge`, run `ar-i-m1-intake-ridge-v0.1.0`.
- Simulation workbench: `legacy_job_models_not_stage107`; not relabeled as the latest models.
- Diagnostics: `matched_validation_subset`, the exact stage108 saved validation subset.

In displayed model order, α remains1,1,0.01,1,0.01,0.001; transformed feature counts remain
31,155,61,305,91,455. Model SHA-256 and training-manifest hash are visible. Diagnostic scores are
not used for new model selection; this step does not declare a new best model.

Targets retain SI units: excitation temperature K, effective upper-state column density m⁻²,
intrinsic Gaussian standard deviation m, source background amplitude W m⁻² sr⁻¹ m⁻¹, response tilt
and background slope (dimensionless). Legacy `total_upper_column_density_m2` denotes m⁻², not area.
Excitation temperature is not electron temperature; upper-state column density is not electron density.

The page formats saved scores. Joint-shape physics has first-four mean NRMSE0.346760; fixed-shape
physics0.377521. Fixed shape parameters are assumptions, not estimates; its six-target score remains
“not scored.” Twelve observations cover four validation groups; two arms give24 fits, with all17
converged and seven boundary-limited fits retained. These are not stage107 test scores, blind results
or equal-prior algorithm rankings. The saved figure keeps its English scientific labels in both pages;
it was not redrawn or recomputed for localization.

## 4. Implementation and management

New modules: [inventory and HTTP hub](../../src/arspectwin/platform/m1_portal.py),
[bilingual assets](../../src/arspectwin/platform/m1_portal_assets.py),
[service lifecycle](../../src/arspectwin/platform/m1_runtime.py),
[exclusive sockets](../../src/arspectwin/platform/m1_sockets.py) and
[workflow](../../workflows/serve_platform.py). Scientific algorithms remain existing package APIs.

[Platform configuration](../../configs/platform/ar_i_m1_platform_v0.1.0.yaml) is separate from legacy
configs. Four independent job folders live under `reports/m1_platform_jobs_v0.1.0`; old jobs are not
migrated or replayed. Each launcher invocation creates a new timestamped session, refusing overwrite.

Session files:

- `platform.inputs.json`: source bindings for inventories, workbench/library, code and startup entries.
- `platform.state.json`: preparation/running/stopped/failed status, actual ports, errors and receipt count.
- `predictions/browser.inputs.json` and static assets: independent latest-model service admission.
- `predictions/requests`: explicit prediction receipts, including failures and exclusions.

Servers bind127.0.0.1 only. All three use exclusive sockets, including Windows SO_EXCLUSIVEADDRUSE.
All ports must bind before accepting requests. No existing process is searched for, reused or killed.
An unrelated listener already occupied8769; it was untouched, and8770/8771/8772 were used. Other
historical browsers may use those ports; collisions fail safely, so they cannot run on the same ports.

The hub has GET navigation and only one capability-token-protected stop POST: no training, fitting,
prediction or job routes. Host/Origin checks constrain requests; only six registered diagnostic files
can be downloaded, not arbitrary paths. Stop gates new service POST requests and checks unfinished
futures across the four-profile shared executor. Listener joins are bounded. Failed startup preserves
its state and closes resources created by that session.

## 5. Executed evidence and scope

Actual [session state](../../reports/m1_platform_20261005_v0.1.0/platform.state.json).
The live check admitted four simulation profiles, the192-observation/six-model catalogue, bilingual
navigation and diagnostics, heatmap and three CSV routes. GUI inspection covered the Chinese hub,
English switch, English diagnostic heatmap, Chinese diagnostics, simulation workbench and latest
browser native spectrum. No simulation, prediction or browser-download button was clicked.

Final [guard receipt](../../reports/m1_platform_evidence_20261005_v0.1.0/execution-receipt.json):
182.466 seconds including GUI work, not startup latency or algorithm throughput. All999 session
bindings stayed unchanged; the navigation registry itself has951 bindings. Guards covered24 scientific
aliases, including the cached backend, model predict calls, solvers, legacy loader and NPZ field reads.
Forbidden scientific calls, label/expected-value reads and legacy model loads were zero. The91 NPZ
field accesses were existing browser/model inputs, not truth access or training. New simulation jobs
and prediction requests were zero. Owned stop ended all three listener threads, exit code0, without
force-killing any process. This does not retroactively repair stage109's historical harness shutdown.

Software checks:11 new Python inventory/lifecycle contracts plus25 existing browser/model contracts;
six Node tests across two frontend groups; Ruff and strict Mypy for new code; launcher syntax parsing.
Final outputs and return codes are in
[software-checks.json](../../reports/m1_platform_evidence_20261005_v0.1.0/software-checks.json).
The full repository suite and historical scientific computations were not rerun.

## 6. Mainline and next step

The usable chain is simulation/saved spectra → frozen learning predictions → same-observation physics
diagnostics → unified entry. This stage improves operation and provenance, not model accuracy.

Next is an independently scoped native-observation adapter for the latest models: read saved simulation
counts, exposure, mask, wavelength medium and nominal instrument; project to the exact stage107 ordered
feature contract; explicitly invoke frozen weights. Keep configured truth out of prediction inputs,
without retraining or automatic learning-inventory expansion. Start with saved simulation jobs; later
experimental input reuses the same boundary. This bridge is not implemented in the current workbench.
