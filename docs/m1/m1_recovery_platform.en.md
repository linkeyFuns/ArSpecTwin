# M1 same-native-job physical recovery platform

Stage114; 2026-10-05. This stage exposes the stage113 recovery/pairing capability in the platform. It adds no physical process, changes no existing bounds and retrains no learning model. [中文版本](m1_recovery_platform.zh.md).

## 1. Capability delivered

The previous stage could prepare an observable-only packet from a saved instrument job, run two physical arms and pair saved learning estimates through CLI/package APIs. The fifth platform entry now exposes this chain and displays parameters, native counts and weighted residuals by the original observation ID.

Preparation and fitting remain separate actions. Preparation displays a budget; an additional explicit confirmation runs recovery once. Refresh, language changes, observation/arm selection and download read saved results only.

```mermaid
flowchart LR
    A[Saved native simulation job] -->|Explicit preparation and source admission| B[Prepared task and execution budget]
    B -->|Explicit one-time confirmation| C[Existing two-arm physical recovery]
    C --> D[Per-observation SI estimates / counts / residuals]
    E[Saved learning results for that job] -->|Explicit pairing; no prediction| F[Same-observation SI pairing and exports]
    C --> F
    G[Registered historical recovery] -->|Read-only; no rerun| D
```

## 2. Start and operate

Run from the repository:

```powershell
./Start-ArSpecTwin-Recovery-Platform.ps1
```

When ready, open `http://127.0.0.1:8770/` and select the same-job physical recovery card, or open `http://127.0.0.1:8770/recovery/index.en.html` directly.

The launcher uses the project environment, creates a fresh session directory and does not install dependencies, generate spectra, predict or fit automatically. The same hub owns three services for this session. Occupied ports are not adopted. Old launchers, frozen source and results remain unchanged; they cannot simultaneously occupy the same ports.

1. Select a completed instrument job. The page shows its original ID, instrument profile and observation count without merging jobs.
2. Click **Prepare observations (no fit)**. The worker checks sources, instrument, grid, exposure and status before creating a new task.
3. After preparation, click **Review and confirm execution budget**. The confirmation is inline, not a browser dialog; cancellation performs no fit.
4. Click **Confirm one physical run**. Active work prevents another recovery/prediction/simulation action or normal session shutdown. Force termination and automatic resume are not provided.
5. Select an observation and physical arm after completion. Inspect SI estimates and convergence/boundary/blocked status, with both arms' saved counts and residuals.
6. Optionally select saved learning results for that job and click **Pair and export saved results**. Admission checks the original NPZ hash, ID, row, case, exposure, mask and observable byte fingerprint, without model reevaluation.

Registered historical recoveries are read-only. New task directories and action receipts persist, but a fresh session does not automatically restore the previous in-memory run list or execute unfinished requests. Historical sources must be explicitly registered in configuration. File preservation is not automatic session restoration; that is a subsequent capability.

## 3. Parameter and plot interpretation

| Public parameter | SI unit | Meaning / caveat |
|---|---|---|
| excitation_temperature_K | K | Excitation temperature, not electron temperature |
| total_upper_column_density_m2 | m^-2 | Column density; legacy suffix does not mean area |
| intrinsic_gaussian_sigma_m | m | Intrinsic Gaussian standard deviation, not FWHM |
| source_background_amplitude_W_m2_sr_m | W m^-2 sr^-1 m^-1 | Source continuum spectral-radiance amplitude |
| response_tilt_fraction | 1 | Nominal response tilt |
| background_slope_fraction | 1 | Continuum shape |

`joint_shapes` estimates six parameters. `fixed_shapes` estimates only the first four; the last two are declared constants and marked **Fixed**. These arms do not have equal priors, and pairing is not an accuracy ranking.

Counts retain every native pixel edge, displaying only the declared fit window. Grey is the saved observation, blue the saved `joint_shapes` fit and purple the saved `fixed_shapes` fit. Residuals are:

```text
r_i = (saved_fit_i - observed_counts_i) / sigma_counts_i
```

Residual display requires the original fit mask, finite observation/fit and finite positive sigma. Other pixels remain JSON null gaps; there is no zero filling, interpolation or clipping of signed counts/estimates. The axis display uses nm; calculations and APIs use m. Plotting does not replay the forward model.

Noise-off controls remain present with `excluded_noise_off`/`source_blocked` status and null physical estimates. An ended batch is not a successful fit for every slot. Lower-width-bound solutions retain boundary status without widening bounds or launching additional fits.

## 4. Software and execution management

New module responsibilities, with no algorithm implemented only in the browser:

| File | Responsibility |
|---|---|
| `m1_recovery_browser.py` | Strict requests, registered directories, single worker, idempotency, sealed states/outputs and whitelisted downloads |
| `m1_recovery_view.py` | Bound observable/saved-fit decoding, identity/shape checks and native residual JSON |
| `m1_recovery_assets.py` | Bilingual UI, inline budget confirmation, per-observation SI tables, canvas stairs and pairing |
| `m1_recovery_runtime.py` | Existing hub extension, recovery routes, shared busy gate and loopback session permissions |
| `serve_recovery_platform.py` | Independent CLI entry |

Configurations are `configs/platform/ar_i_m1_recovery_platform_v0.1.0.yaml` and `ar_i_m1_recovery_browser_v0.1.0.yaml`. Physical execution still uses the stage113 bridge and earlier truth-free bounded recovery; three nominal instrument presets and the 650–950 nm fit window are unchanged.

```mermaid
stateDiagram-v2
    [*] --> preparing: Explicit preparation
    preparing --> prepared: Packet and task sealed
    preparing --> failed_preparation: Failure retained
    prepared --> running: Inline one-time confirmation
    running --> completed_with_failures: All slot results saved
    running --> failed_execution: Error retained; no automatic rerun
    completed_with_failures --> pairing: Explicit saved-learning pairing
    pairing --> paired: SI exports sealed
    pairing --> failed_pairing: Error retained; no physical rerun
```

APIs accept registered job/result keys and bounded JSON, not arbitrary paths or truth fields. Reads trigger no science. Mutations require loopback Host, same-origin Origin and this session's capability token. A reused key with a different request is rejected. For uncertain responses, refresh to inspect and explicitly resend the original request if needed, never automatically generate a replacement. Terminal/failed tasks are not automatically retried.

Reads check source bindings and terminal output inventories; failed reads clear stale display. Downloads use a fixed filename whitelist, not arbitrary filesystem access. Hash checks can make initial result loading slow at the current data size; this is not a new fit.

## 5. Executed evidence

The independent [stage114 session](../../reports/m1_recovery_platform_20261005_v0.1.0) created recovery `0744baf72b2745de8efec5208f0ec57b` from saved 4096-pixel job `web-cb6df3e78fe865ecf9cf`. Actual browser actions completed preparation, inline cancellation, one explicit run, pairing and bilingual switching. The UI showed noisy row1 convergence, noisy row3 boundaries/fixed entries and noise-off row0 null/blocked status. This is not a GUI acceptance run for every instrument profile.

| Executed evidence | Result |
|---|---|
| Retained native observations | 4: two noisy ready, two noise-off blocked |
| Physical arm slots | 8: two converged, two boundary-limited, four source-blocked |
| Masked fit pixels | 1365 per noisy row; all 4096 native pixels retained |
| Explicit science | 16 full CPU calls, 12 optimizer attempts, four fit slots, one backend build |
| New noise / training / prediction | All zero; pairing added zero CPU/optimizer calls |
| Same-job SI pairing | 192 rows; 48 per observation in the UI, retaining nulls/fixed flags |
| Saved-parameter consistency | Eight slot states and 24 non-null SI values compared with stage113; maximum relative difference zero, JSON-only, not an accuracy/generalization result |
| Source bindings | Recovery630, pairing700, platform1026; earlier bindings unchanged |

The live guard covered36 aliases, including the cached backend. Startup, browsing, preparation and post-run reading/pairing made zero CPU/optimizer calls. New simulation jobs, training, learning prediction, noise draws and target/expected-array decoding were forbidden with zero recorded violations. Reading saved observable/fit arrays is allowed and is not a model evaluation.

41 scoped Python tests passed in27.91 s, including13 new tests;13 Node frontend tests passed. Ruff checked7 files; strict Mypy checked5 source files; CLI help and PowerShell syntax passed. Actual HTTP verified11 exported file hashes, two noisy rows' native curves/residual masks and three denied routes, with state unchanged. No browser download-button action, full-repository suite or separate official PowerShell launcher execution is claimed.

The physical task took460.548 s. The guarded session lasted1632.221 s including human UI actions, hash reads and waiting; neither is a performance benchmark. Normal stop was accepted and all three owned service threads closed, retaining results. Pausing page polling produced one client-aborted pending HTTP read (WinError10053). It did not change terminal task status or add science; this warning is retained in session notes, not classified as a warning-free run.

Evidence: [execution counters](../../reports/m1_recovery_platform_evidence_20261005_v0.1.0/execution-receipt.json), [software checks](../../reports/m1_recovery_platform_evidence_20261005_v0.1.0/software-checks.json), [actual UI observations](../../reports/m1_recovery_platform_evidence_20261005_v0.1.0/ui-observations.json), [HTTP export checks](../../reports/m1_recovery_platform_evidence_20261005_v0.1.0/http-exports.json). Inline confirmation was actually exercised for this new entry; earlier unverified browser dialogs are not retroactively reclassified.

![Saved native counts and two-arm weighted residuals for row3; actual partial-page screenshot](../../reports/m1_recovery_platform_evidence_20261005_v0.1.0/recovery-curves.zh.jpg)

Additional partial-page screenshots: [Chinese boundaries/fixed entries](../../reports/m1_recovery_platform_evidence_20261005_v0.1.0/recovery-result.zh.jpg), [English parameters/counts](../../reports/m1_recovery_platform_evidence_20261005_v0.1.0/recovery-result.en.jpg). The inherited downloadable `native-fit.png` still shows only the first eligible observation, not a four-row overview.

## 6. Next capability

This stage delivers the recovery operation channel only. Next is traceable session archiving/registration, allowing a fresh session to find saved simulation, learning and physical results without recomputation. Physical-model and identifiability improvements then remain a separate scientific track. Convergence, boundary checks and start agreement do not establish six-parameter accuracy or electron-temperature recovery.
