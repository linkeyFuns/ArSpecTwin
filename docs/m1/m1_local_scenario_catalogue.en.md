# Local scenario catalogue and saved-result integration

Step 134, 2026-10-08. Chinese version: [中文](m1_local_scenario_catalogue.zh.md).

## 1. Outcome

The new step133 result is registered as a read-only archive alongside the step129 case. Cards now
show saved source parameters, exposure outcomes, duration, selected CPU-pass denominators and eight
actual/ceiling counters, with bilingual reports, SI tables and start-record navigation.

Purpose: make the new simulation result locatable and readable within the platform. Method:
versioned registration pins scientific input and terminal-state hashes; sealed JSON metadata supplies
cards, and the existing artifact allowlist serves original report bytes. No physical-kernel changes,
simulation, sampling, fitting or training. The actual UI session has no preparation records or runs.

## 2. Opening the catalogue

The currently running page is [Chinese catalogue](http://127.0.0.1:58784/index.zh.html); the address
is valid only while this service runs. After shutdown, start a fresh session from the project root:

```powershell
.venv/Scripts/python.exe -X utf8 -m workflows.serve_migrated_workspace scenarios --session-directory reports/my_next_local_catalogue_session
```

The session directory must not exist. Use the printed port, not a fixed number. Add `--language en`
for English. Startup, refresh, language switching and archive viewing do not run science. To view
results, use Saved results directly; no preparation or run action is needed. Ctrl+C closes your service.

`Start-ArSpecTwin-Migrated.ps1` also selects the new registration. If PS1 execution is restricted,
use the Python command without changing security settings. The old `Start-ArSpecTwin-Scenarios.ps1`
retains its v0.1.0 historical registration; it is not the new catalogue entry.

## 3. Records and interpretation

| Quantity | New local case: step133 | Previous case: step129 |
|---|---:|---:|
| Archive key | local-stage133-completed | previous-stage129-completed |
| Excitation temperature / K | 16,500 | 15,500 |
| Total upper column / m⁻² | 1.10×10¹⁰ | 1.05×10¹⁰ |
| Velocity sigma / m·s⁻¹ | 9,000 / 11,500 | 8,500 / 10,500 |
| Saved observations / branches | 6 / 12 | 6 / 12 |
| Actual optimization forwards / ceiling | 1,912 / 14,400 | 2,032 / 14,400 |
| Passed / selected off CPU endpoints | 4 / 4 | 4 / 4 |
| Saved duration / s | 167.475 | 146.964 |

Old counts and timing are saved outcomes, not new measurements. Timing is not a controlled benchmark;
the cases also change several source parameters, so this table does not isolate a single physical effect.

Worst-case ceilings preview future work, whereas actual/ceiling tables read each result's terminal
counters. Selected CPU counts apply only to predeclared off endpoints, not every noisy endpoint.
Exposure details retain every policy: both primary40k plans selected0.4s; both60k controls remained
infeasible, with no selected exposure and execution=false. Rejected rows are not hidden.

Excitation temperature is not electron temperature; velocity sigma is not mean flow or gas
temperature. Two noisy draws remain descriptive, without confidence intervals or model probabilities.
See the [scientific execution report](m1_local_scenario_execution.en.md) for noisy temperature errors.

## 4. Registration and interfaces

[Catalogue v0.1.1](../../configs/platform/ar_i_m1_scenario_browser_v0.1.1.yaml) registers two recipes and
two terminal archives. The [local entry profile](../../configs/platform/local_workspace_entries_v0.1.0.json)
pins workspace identity, the base migration-index hash and each entry configuration hash/path.
Only fixed demo/scenarios workflows are supported, with configurations bounded to local
configs/platform; escapes, links and drift are rejected.

```mermaid
flowchart TD
    A[Original migration index and v0.1.0\nRetained unchanged] --> B[Versioned local entry profile\nWorkspace identity and hashes]
    B --> C[Catalogue v0.1.1\n2 recipes and 2 terminal archives]
    C --> D[Source, input, state and full-inventory checks]
    D --> E[Source, exposure and actual/ceiling cards]
    D --> F[Original bilingual reports, figures and SI tables]
    E -. No computation .-> G[0 actual session tasks]
    F -. No rewriting .-> H[50 scientific files retain their hashes]
```

Saved metadata is exposed only after source and inventory checks. Integrity failures remove stale
metadata and links rather than retaining cached success. Archives have no run buttons and cannot
be submitted to the run endpoint. Future work still requires explicit preparation and confirmation.

New development registration does not rewrite the migration index, original v0.1.0 configuration,
or scientific inputs/states/inventories. This step changes platform display and entry selection,
not physical kernels. Add future results through a new registration version and its profile hash;
never alter scientific task states or append explanatory files inside sealed task directories.

## 5. Acceptance and screenshots

24 focused Python contracts passed:22 non-HTTP tests in the sandbox and2 HTTP tests in the approved
local-loopback check. Nine frontend tests, strict typing for3 sources and Ruff passed. Software
fixtures/stub runners are not scientific cases; the full scientific suite was not replayed.

Actual catalogue checks cover750 local sources,2 recipes,2 archives and0 session tasks. Six HTTP
report/figure/table responses returned200 and matched saved-byte hashes. All50 new/old scientific
files matched the step133 evidence. The base migration index was unchanged. Read-only demo checks
still passed900 source bindings.

![Local completed-result overview](../../reports/m1_local_catalogue_evidence_20261008_v0.1.0/catalogue.overview.zh.jpg)

Chinese and English catalogues were observed, new source/exposure details expanded, and the new
English report link opened. [Exposure screenshot](../../reports/m1_local_catalogue_evidence_20261008_v0.1.0/catalogue.zh.jpg) /
[English screenshot](../../reports/m1_local_catalogue_evidence_20261008_v0.1.0/catalogue.en.jpg).
A subsequent report-image-loading inspection timed out in browser auto-review and did not complete;
no security check was bypassed and that inspection is not claimed as passed. Original scientific
render receipts remain unchanged. Scope is recorded in the
[integration receipt](../../reports/m1_local_catalogue_evidence_20261008_v0.1.0/catalogue-receipt.json).

Initial temporary-directory permission failures, sandbox loopback10013 restrictions and the later
approval timeout are retained. The first two were addressed through a fresh workspace-local test
directory and an approved loopback check, without security-policy changes or dependency installation.

## 6. Progress and next step

Local independence, an actual new scientific run and platform integration of new/old results are
complete. Saved spectra and recovery results can be viewed before experiments; these interface
checks do not establish new physical accuracy.

Next: explicitly budgeted multi-recipe batch plans. Register a finite set of temperature/width
combinations, expose aggregate CPU/fit budgets before preparation, preserve run-once independent
subtasks, and summarize cross-scenario spectra/errors. First implement the batch interface and plan;
do not repeat audits of these archives.
