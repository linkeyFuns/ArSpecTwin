# M1 unified read-only analysis launcher

Updated: 2026-10-05. Capability: M1 · 100. Chinese counterpart: [中文](m1_analysis_launcher.zh.md).

## 1. Purpose and commands

This independent launcher connects the existing batch filters, complete inventory downloads
and native-spectrum viewer to one entrypoint. It checks saved sources and the local service,
then reuses a matching service or starts the read-only viewer in the background. It does not
generate spectra, submit observation tasks, fit parameters or calculate sensitivity.

From the project root:

```powershell
./Start-ArSpecTwin-Analysis.ps1
```

The command prints a concise status, binding count and page URL, then returns. A newly
started viewer runs in the background. Default Chinese:
`http://127.0.0.1:8777/index.zh.html`; English: `http://127.0.0.1:8777/index.en.html`.
It uses the existing project `.venv`, without dependency installation or data downloads.

| Command | Behavior |
|---|---|
| `./Start-ArSpecTwin-Analysis.ps1 -CheckOnly` | Verify sources/service without writing, spawning or opening a browser |
| `./Start-ArSpecTwin-Analysis.ps1 -OpenBrowser` | Request system-browser dispatch after successful service verification |
| `./Start-ArSpecTwin-Analysis.ps1 -Language en -OpenBrowser` | Request the English page |
| `./Start-ArSpecTwin-Analysis.ps1 -CheckOnly -Json` | Full machine-readable inspection, including bindings |
| `./Start-ArSpecTwin-Analysis.ps1 -Port 8780` | Explicit user-selected loopback port, not automatic conflict fallback |
| `./Start-ArSpecTwin-Analysis.ps1 -SessionDirectory reports/my_new_analysis_session` | New startup uses the specified new log directory |

Example directories must not exist. Reuse creates no session, even when a session path was
supplied. `-CheckOnly` cannot be combined with `-OpenBrowser` or `-SessionDirectory`.
The wrapper locates the project independently of current working directory and restores
that directory afterward. The original `Start-ArSpecTwin.ps1` and simulation/task workbenches
remain separate; they are not replaced.

Browser dispatch acceptance is not proof that the page loaded. Copy the URL manually if
needed. Actual verification did not dispatch the system browser; mocked tests cover that branch.

## 2. Startup decisions

```mermaid
flowchart TD
    C[Saved results + independent launcher configuration] --> V[Verify source, viewer and launcher files]
    V -->|failure| B[blocked: no spawn, browser or file changes]
    V -->|pass| P[Inspect explicit loopback port]
    P -->|matching identity and read-only contract| R[reused: existing service]
    P -->|other or unverifiable listener| X[blocked: report conflict, kill nothing]
    P -->|available, not permanently reserved| N[New session and preflight receipt]
    N --> S[Spawn frozen read-only viewer in background]
    S --> H[Bounded readiness: health and metadata handshake]
    H -->|pass| D[started: result receipt and URL]
    H -->|failure or timeout| F[start_failed: preserve logs, no auto kill/retry]
```

Reuse requires `sources_unchanged` health, matching viewer/queue identities and manifest
hash, binding count, read-only method/policy and four integer-zero new-computation counters.
Missing fields are not zero, and booleans are not integers. An HTTP listener alone is insufficient.

Only fixed GET requests to `/api/health` and `/api/meta` are sent, directly to numeric loopback
without proxies, redirects or scientific task submissions. Error responses, oversized payloads,
non-object JSON and unverifiable listeners block startup. The launcher neither kills other
programs nor changes ports automatically.

Port availability is inspected using a brief exclusive bind and immediate release, not a
lasting reservation. Another process can subsequently win the port. The child must complete
a new handshake; conflicts and exits retain failure evidence. Readiness probing does not bind
the port again, avoiding interference with the child's own bind.

Defaults are 10 s per read and 45 s startup readiness, with configuration maxima of 15 s
and 60 s. These are I/O timeouts/software deadlines, not strict real-time guarantees for OS
scheduling or adversarial trickle responses. Preflight source-verification time is outside
the readiness interval. Full hashing has real read overhead; startup is not instantaneous.

## 3. Identities and statuses

The previous viewer's 626 bindings and identity remain unchanged. The launcher additionally
binds its configuration, module, workflow, PowerShell wrapper and tests: 631 bindings total.
Launcher and viewer identities are distinct. Updating the launcher does not turn saved spectra
into new physical results; service reuse is checked against the frozen viewer identity.

Sources are rechecked before spawn. The child reconstructs the saved viewer and verifies
the expected launcher/viewer identities supplied by its parent. Sources are checked again
after readiness. Running services retain the previous viewer's per-request checks and page
health polling; the launcher adds no scheduled or continuous monitoring task.

| Status | Meaning |
|---|---|
| `ready_running` | Check mode: matching service can be reused |
| `ready_to_start` | Check mode: sources acceptable and no listener at probe time; no lasting reservation |
| `reused` | Start mode: service reused, no process/session created |
| `started` | New process passed readiness and startup receipt was saved |
| `blocked` | Source, port or session target rejected before startup begins |
| `start_failed` | Failure/timeout after session creation; partial logs and explicit failure retained |
| `receipt_failed` | Final receipt could not be saved; process may already exist, so do not blindly retry |

Loopback identity checks establish workflow consistency, not cryptographic authentication
against hostile local programs. `started` records a handshake-time state, not perpetual
uptime. There is no automatic recovery, retry or shutdown operation. A saved PID is historical
and can later be reused by the OS; do not kill a process solely from an old receipt PID.

## 4. Startup evidence and failure preservation

Default new sessions live under `reports/m1_analysis_launch_sessions/<UTC_time_random_suffix>/`:

```text
new-session/
├── preflight.json       Preflight, source bindings, port and identities
├── stdout.log           Background service output
├── stderr.log           Background service errors
└── launch-result.json   Success/failure, PID, handshake and completion time
```

Both JSON receipts are exclusively created rather than overwriting old sessions, with a
canonical-content `content_sha256`. Session directories must be new, nonsymlinked, outside
registered queue/group results, and must not contain a bound source file. Partial files
remain after write errors. If the final receipt cannot be written, the command reports a
distinct nonzero failure. Source-preflight failures create no session; use `-Json` for their
explicit report. They are not new scientific samples.

Windows children use `CREATE_NO_WINDOW` and a new process group. Arguments are vectors,
not shell strings; stdin is closed and outputs are independently redirected. Returning from
the launching command does not intentionally stop the viewer. Readiness timeout also does
not automatically kill a late-starting process: inspect logs and current identity before retrying.

Actual startup evidence:
[preflight](../../reports/m1_analysis_launcher_start_20261005_v0.1.0/preflight.json) and
[startup result](../../reports/m1_analysis_launcher_start_20261005_v0.1.0/launch-result.json).
They refer to a temporary verification port whose service was cleaned up by the harness,
not the current user-facing URL.

## 5. Implementation and executed checks

Core: [m1_analysis_launcher.py](../../src/arspectwin/datasets/m1_analysis_launcher.py).
CLI: [launch_analysis.py](../../workflows/launch_analysis.py).
Configuration: [ar_i_m1_analysis_launcher_v0.1.0.yaml](../../configs/datasets/ar_i_m1_analysis_launcher_v0.1.0.yaml).

`inspect_analysis_launcher` and `start_analysis_launcher` provide package APIs for later
platform integration. Workflow `check`/`start` correspond to the wrapper; `serve` is the
read-only child entrypoint. Existing CLI/viewer/scientific code and frozen reports are unchanged;
no external physical data or dependency was added.

New launcher tests and prior-stage usability regressions ran, with scoped Ruff and strict
Mypy for both new Python source files passing. Tests cover reuse, conflicting/nonresponsive
listeners, response bounds/types, missing fields, drift, session-target rules, hidden-child
arguments, failure logs, timeout/child exit, explicit browser dispatch and CLI restrictions.
Fixture services and numbers are software placeholders, not physical/calibration data.

All 38 final new tests passed, alongside 19 prior-stage regressions: 57 distinct Python tests.
These ran in stages: the initial 36 new tests plus 19 regressions, then two browser-dispatch
failure cases were added and all 38 new tests ran. No comprehensive physical-model rerun
was performed. The actual Windows wrapper check used this machine's `pwsh`, not every
PowerShell version.

Actual checks exercised default inspection/reuse, a new hidden process on a temporary
loopback port and its reuse, plus PowerShell inspection from a different working directory.
The harness cleaned up only its owned temporary child handle; the original 8777 service
was not stopped. Ten scientific entrypoints were forbidden in parent inspection/start/reuse,
all with zero calls. Detached child and wrapper subprocesses were not instrumented by those
patches; parent counts are not whole-process monitoring. Actual source files were not deliberately
mutated, and the previous spectrum export audit or physical-accuracy validation was not rerun.

The [execution/scope receipt](../../reports/m1_analysis_launcher_evidence_20261005_v0.1.0/verification-receipt.json)
records identities, states, owned-child cleanup and log hashes. Final test counts and identity
are recorded in the adjacent evidence and project progress.

```text
Launcher: sha256:022b7fdf88b483202de568b5fcabc14f037545b257dcce75debbeb761ba82318
Frozen viewer: sha256:bf177d5db77ac2d7af3408e1003c44724c280d2b800388c1a951d864e76223f3
Bindings: 631 = 626 frozen source/viewer + 5 independent launcher files
Actual temporary port: 61893; child PID: 18316; cleaned up after verification
Current default URL: http://127.0.0.1:8777/index.zh.html
```

## 6. Overall progress and next step

The existing chain covers simulation, instrument observations, recovery, local/finite analysis,
batch management, filtering/native viewing and complete export. This step adds a practical
independent startup entrypoint, without expanding model applicability or accuracy conclusions.

Next: expand a predeclared multi-condition simulation batch. Freeze conditions and analysis
budgets first, then generate new spectra with existing modules and register them in the
analysis queue. Keep old batches frozen, do not count instruments as physical conditions,
do not select conditions or change bounds using observed fit-truth results, and do not
redistribute unlicensed external databases.
