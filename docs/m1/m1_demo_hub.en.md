# M1 unified local demo entry

Stage128, 2026-10-07. Chinese counterpart:[中文](m1_demo_hub.zh.md).

## Purpose and deliverables

This stage consolidates scattered viewing entry points into one launch command and one local
address. The overview connects saved spectra, exposure task states and three-point recovery
results for pre-experiment demonstration. It is navigation/startup work, not another physical
calculation. Existing standalone workbenches, scientific sources, inputs and results remain intact.

The entry now supports:

- Navigation from the overview to three viewing pages and back.
- Selection among three saved ideal means, with nominal200–1100 nm and local811 nm native steps.
- Current states for three completed exposure tasks and three retained plan blocks, rather than treating
  historical prepared queued snapshots as current states.
- 9 observations,18 paired branches,SI parameters,saved residuals,54 starts and12 original downloads.
- Metadata-only checking without a listener,browser dispatch or new scientific output.

## Starting and stopping

Run in PowerShell from the project root:

```powershell
.\Start-ArSpecTwin-Demo.ps1
```

Open the printed URL. The OS allocates the port; do not reuse review URLs. Chinese is the default.
Use the page button or start with an English overview:

```powershell
.\Start-ArSpecTwin-Demo.ps1 -Language en
```

Inspect without starting a service:

```powershell
.\Start-ArSpecTwin-Demo.ps1 -CheckOnly
```

If local policy disallows PowerShell scripts, use Python directly without changing execution policy:

```powershell
.venv\Scripts\python.exe -X utf8 -m workflows.serve_demo_hub configs\platform\ar_i_m1_demo_hub_v0.1.0.yaml
```

The Python entry also supports `--check-only`,`--language en` and `--port <port>`. The wrapper
uses the existing `.venv`,without downloads,installs,dependency updates or system changes.
It locates the project itself; its absolute path works from another directory. Actual check-only
execution from the evidence directory passed. It does not dispatch a browser or start a detached
background process. Closing the browser does not stop the service; press Ctrl+C in its terminal.
An occupied requested port causes failure,not reuse,termination or replacement of another service.

## One address,four views

| Path suffix | Contents | Scientific execution capability |
|---|---|---|
| `/index.zh.html` / `/index.en.html` | Overview,counts and navigation | None |
| `/simulation/index.zh.html` / `.en.html` | Saved ideal spectra and local native-pixel view | None |
| `/exposures/index.zh.html` / `.en.html` | All plans,current child states and reasons | None |
| `/recovery/index.zh.html` / `.en.html` | Existing recovery,parameters,residuals and downloads | None |

Every path shares `127.0.0.1:<port>`. There are no multiple service launches or cross-port hops;
navigation and APIs stay same-origin. The recovery page's bilingual top navigation points back
to Chinese views by default; its own contents still support language changes.

```mermaid
flowchart TB
    A[One command:Start-ArSpecTwin-Demo] --> B[One exclusive loopback listener]
    B --> C[Demo overview]
    C --> D[Saved spectra]
    C --> E[Exposure states]
    C --> F[Recovery and downloads]
    D --> G[Existing atlas off arrays]
    E --> H[Existing exposure child states]
    F --> I[Existing results API and assets]
```

## Construction and provenance consistency

The new backend reuses read-only state access from `ExposureBrowser` and saved-atlas reads from
`ResultsBrowser`. It calls no task execution,sampling,recovery,CPU transport or training entry,
and reserves no exposure execution session. New demo pages have no execution controls; POSTs
even to old execution paths receive405.

The versioned config pins both existing browser configurations by exactSHA-256. Initial child
identities are captured before loading and checked afterward; files changed during loading
cannot be rebound as if they were original inputs. Planning-row sets,source points,policy IDs,
task directories and each atlas observation's owning exposure directory must agree. Mismatches
or source drift block reads instead of silently switching to another example.

The recovery page reuses frozen HTML/CSS/JS. Only three URL prefixes,two resource paths and top
navigation are adapted in memory. Frozen files are not edited. The adapter checks occurrence
counts and rejects changed asset contracts rather than blindly replacing text. Parameter,
residual,unit and plotting logic still comes from the existing page and saved outputs.

| New file | Responsibility |
|---|---|
| [PowerShell wrapper](../../scripts/legacy/Start-ArSpecTwin-Demo.ps1) | Project location,argument forwarding,start/check modes |
| [CLI](../../workflows/serve_demo_hub.py) | Lifecycle,language,port and read-only inspection |
| [Backend](../../src/arspectwin/platform/m1_demo_hub.py) | Provenance/task identity,routes,read-only controls and cleanup |
| [UI assets](../../src/arspectwin/platform/m1_demo_hub_assets.py) | Overview,saved simulation preview,state table and bilingual labels |
| [Config](../../configs/platform/ar_i_m1_demo_hub_v0.1.0.yaml) | Exact existing-config identities |

Actual startup binds900 deduplicated file identities;101 prior task/input/recovery/atlas files
remain byte-identical. Startup and overview metadata succeeded with `np.load` forbidden. Arrays
are decoded only for simulation/recovery details; decoding saved NPZ rows is not a new forward
calculation. Existing physical-data sources,versions,access dates,hashes and license restrictions
remain inherited. No external physical data was added.

## Interpreting spectra and states

The three simulation choices are `obs-000`,`obs-003`,`obs-006`:saved0.4 s `off` ideal means.
Each has4096 pixels/4097 edges and1365 usable pixels within the650–950 nm fit band. Full-band
plots draw steps at native edges; local views do not interpolate a new high-resolution spectrum.
Axes displaynm,while API wavelengths and edges remain in meters. The `air` medium comes from
saved observation metadata. Spectra contain only declared lines and background,not all species.

The exposure table reads current child files while retaining blocked/failed rows. All three
tasks are currently completed; the three60000-count-target controls retain `infeasible_interval`.
The original prepared queued snapshots are not overwritten.

Six CPU passes are historical preselected ideal-endpoint records,not new calculations. Other
endpoints do not become independently CPU-checked through navigation. Excitation temperature
is not electron temperature; velocity sigma is not mean flow speed or gas temperature. Each
noisy group contains two draws;SD remains descriptive. Navigation completion establishes no
model probability,confidence interval or experimental-accuracy claim.

## Debugging and executed checks

27 scoped Python tests passed (14 new,13 related),48.38 s;7 frontend tests passed. Strict types
for three production sources,Ruff,formatting and CLI help passed. Frontend cases cover same-origin
navigation,GET-only reads,language changes,stale asynchronous responses,clearing old plots/tables/
navigation on source failure,and retained queued/blocked rows.

The confined environment initially could not write the system test-temporary location or connect
to fixture loopback sockets. A new project-local temporary directory and approved local check
execution were used. The confined PowerShell check timed out;the subsequent check-only run passed.
No system permissions,execution policy or scientific model were changed for testing. Permission
failures are not interpreted as physical-model failures.

The actual HTTP audit covered8 bilingual view paths,3 exact ideal-observation comparisons,
recovery SI velocity and12 downloads. Centers,edges,counts and masks for all three ideal rows
matched saved arrays elementwise;12 download hashes matched;10 unsafe,cross-origin,out-of-range
or unknown requests were rejected. Actual Chinese overview,point selection,exposure states,
mounted recovery and English overview were inspected and screenshots saved. The owned review
service was stopped,resources closed,and new scientific calls remained zero.

The entry uses loopback,exclusive ownership,same-origin checks,fixed routes and allowlisted
downloads. It is not public hosting or multiuser authorization. Source/API failure clears stale
plots,tables and navigation in new pages;the reused recovery page clears old results/downloads.
No old scientific result is shown again without successful verification. No automatic retries
or background polling timers are introduced.

- [Scoped software checks](../../reports/m1_demo_hub_evidence_20261007_v0.1.0/software-checks.json)
- [Actual HTTP audit](../../reports/m1_demo_hub_evidence_20261007_v0.1.0/http-receipt.json)
- [Wrapper check](../../reports/m1_demo_hub_evidence_20261007_v0.1.0/wrapper-receipt.json)
- [Owned service shutdown](../../reports/m1_demo_hub_evidence_20261007_v0.1.0/execution-receipt.json)
- [Chinese overview](../../reports/m1_demo_hub_evidence_20261007_v0.1.0/overview.zh.jpg)
- [Native spectra](../../reports/m1_demo_hub_evidence_20261007_v0.1.0/simulation-plots.zh.jpg)
- [Previous recovery-browser guide](m1_recovery_results_browser.en.md)

## Overall progress and next capability

The M1 nominal-instrument simulation chain is connected and its saved outputs now have one local
viewing entry. This is usability-layer completion,not completion of the one-year research plan
or another scientific verification cycle.

Next,advance a configuration-driven complete simulation–recovery workflow so new scenarios
explicitly traverse the chain and enter result navigation with fewer manual config/script joins.
Existing three-point outputs stay a read-only demo baseline;new scenarios use independent outputs
and declared computation budgets rather than recomputing old results.
