# M1 new-scenario task entry

Stage130, 2026-10-07. [中文版](m1_scenario_browser.zh.md).

## Purpose and scope

Expose the existing stage129 config-driven pipeline through a local page: metadata/budget preview,
explicit preparation, separate confirmed execution, task state and saved reports. This is an
interface capability, not a new physical model or scientific scenario. Existing results are
registered read-only; new tasks use independent directories without rewriting frozen code/results.

```mermaid
flowchart LR
    A[Hash-registered recipe] --> B[Read-only SI parameters and worst-case budget]
    B -->|Explicit preparation: zero science| C[Independent frozen inputs and slots]
    C -->|Run button and confirmation| D[Existing simulation / planning / sampling / paired recovery]
    D --> E[Terminal integrity verification]
    E --> F[Bilingual reports, spectra and SI tables]
    G[Completed stage129 archive] -->|Read-only, no recomputation| F
```

The model remains the nominal general instrument, selected Ar I lines and source background.
200–1100 nm is a nominal display range, not an all-species database accuracy claim. Excitation
temperature is not electron temperature; velocity sigma is not mean flow or gas temperature.
No atomic, cross-section, calibration or experimental data are added.

## Start and use

Run from the project root, using its existing environment:

```powershell
.\Start-ArSpecTwin-Scenarios.ps1
.\Start-ArSpecTwin-Scenarios.ps1 -Language en
.\Start-ArSpecTwin-Scenarios.ps1 -CheckOnly
.\Start-ArSpecTwin-Scenarios.ps1 -SessionDirectory reports/my_new_session -Port 0
```

Open the printed `http://127.0.0.1:<actual port>/index.zh.html` address. By default the OS chooses
the port and the launcher creates a new `reports/m1_scenario_session_<time>_<id>` directory.
It does not open a browser or start science automatically. CheckOnly verifies sources/config/archive
without listening, creating a session or running science. A specified session must not exist or
overlap implementation/configuration trees, the parent study or saved results. No dependency
installation, execution-policy/security changes or system-environment changes occur.
The original three-point read-only `Start-ArSpecTwin-Demo.ps1` remains available.

1. Review parameters and worst-case budget. Preview reads metadata, not NPZ arrays or generated spectra.
2. To see pre-experiment results, open the saved report directly; preparation/execution are unnecessary.
3. Prepare freezes inputs, declared slots and source hashes with zero scientific counters.
4. Run once explicitly and confirm the full computation. Only one active task is admitted.
5. Refresh manually for the owner state and last checkpoint. Verified terminal artifacts become available.

There is no polling, automatic retry/resume or cancellation button. Language changes only display text.
Duplicate keys do not repeat preparation/execution; a key is bound to action and payload, and conflicting
payloads are rejected. An unknown network outcome clears stale results and requires manual refresh.
An explicit repeat of the same action reuses its key; GET refresh never retries computation. A full
browser-page reload loses its in-memory request key, so inspect existing tasks before submitting again.
Missing a response must not be interpreted as non-execution.

## Registration and computation budget

`configs/platform/ar_i_m1_scenario_browser_v0.1.0.yaml` registers one versioned scenario file and one
terminal archive, pinning recipe bytes and archive input/state SHA-256 values. HTTP cannot supply
arbitrary filesystem paths. Scientific recipe changes require a new version and updated registration;
existing bindings must not be silently replaced.

Current recipe: Texc15500 K, total upper column1.05×10^10 m^-2, velocity sigmas8500/10500 m s^-1,
reference exposure0.1 s, one off plus two shot_read slots per point. Two width laws with the same
three starts declare6observation slots,12branches and36starts. Only net-peak-40000 produces
observations; the other policy is a planning-only control. Feasibility is unknown at preparation.

| Work | Worst-case ceiling |
|---|---:|
| Backend builds | 1 |
| Source CPU transports | 2 |
| Source fast predictions | 2 |
| Mean scalings | 2 |
| Noise draws | 4 |
| Optimizer starts | 36 |
| Iterative forwards | 14400 |
| Preselected endpoint CPU transports | 4 |

Total CPU transports are bounded by2+4=6. Counts are not runtime estimates. The interface compares
its declared budget against the actual prepared specification; the frozen coordinator still enforces
all runtime ceilings.

## Lifecycle, failure retention and files

```mermaid
stateDiagram-v2
    [*] --> prepared: Explicit preparation
    [*] --> preparation_failed: Retained entry failure
    prepared --> running: Explicit admission and one-time claim
    running --> completed: Coordinator terminal success
    running --> failed: Coordinator retained failure
    running --> execution_failed: Retained entry exception
    prepared --> failed_integrity: Input or inventory drift
    completed --> failed_integrity: Terminal inventory drift
```

`completed_with_retained_blocks_or_limits` is also displayed unchanged. Infeasible plans, failed
observations and bounded/limited branches are never removed. A runner may have written its claim
while the last scientific checkpoint is still prepared: the owner Future marks the task running
and displays that checkpoint separately. Running tasks are neither runnable nor downloadable.
During active writes, only sealed checkpoint identity is checked; full terminal inventory validation
is not claimed until work completes.

Sessions contain `session.inputs.json`, `records/<task>.json` and `runs/<task>/`. Interface receipts
remain outside scientific directories, recording requests, creation/finish times and entry failures.
Scientific inputs, counters, outputs and manifests use the existing coordinator contract. No old
directory gets extra logs and no terminal file is overwritten. New services do not automatically
load old sessions. After shutdown a prepared task can be explicitly run with the original CLI;
claimed/interrupted work cannot be automatically resumed. Completed archives require explicit
input/state hash registration. Shutdown waits for admitted work rather than silently cancelling it;
forced process termination can leave partial artifacts that must be retained/inspected, not reclaimed.

Boundary: exclusive127.0.0.1 listener; Host/Origin/Sec-Fetch-Site checks; same-origin capability
required for POST; JSON bodies≤2048bytes; fixed report allowlist; rejection of traversal,
symlinks/junctions and source drift. Browsing/preparation/report delivery runs no new science;
report delivery also performs no NPZ decoding. Original offline reports are unchanged snapshots.
The interface checks provenance before/after delivery and hashes actual response bytes. Only
registered reports are allowed their original inline CSS; no execution script is added.

## Verification boundary and next step

Tiny software fixtures/stubs test budget parity, one-time execution, idempotency, active states,
retained failures, source drift and HTTP restrictions. They are not new physical validation.
Actual page review uses stage129 saved results and prepares metadata only, without another scenario
execution. Receipts are stored in `reports/m1_scenario_browser_evidence_20261007_v0.1.0/`.

Executed scope:34Python tests (13new/21coordinator contracts),7frontend tests,strict3-file typing,
Ruff/format and CLI help passed. Actual PowerShell CheckOnly from outside the project passed with
724bindings and zero scientific requests. Actual preparation created one task with8zero counters.
Old900bindings/101scientific files and25stage129files remained byte-identical;3HTTP response bodies
matched originals. Actual bilingual task/saved-spectrum page review checked the interface. Initial
socket error10013 and unavailable full-page screenshot were retained as environment limitations;
approved loopback checks and the page screenshot API resolved them without security changes.
One language-status display fix involved no scientific computation.

The saved6observations/12branches/36starts and4preselected CPU passes are historical stage129
results, not recomputed here. Other noisy endpoints lack independent CPU checks. The n=2 noise
statistics are descriptive, not confidence intervals, global-optimum or experimental-accuracy claims.

Next: constrained scenario-recipe creation/version registration within the existing physical support,
recording parameters, provenance and budgets, then new parameter scans rather than repeated review
of the old scenario.
