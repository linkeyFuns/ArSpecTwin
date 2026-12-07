# M1 batch navigation and native-spectrum views

Stage 98; updated 2026-10-05. [中文版](m1_analysis_queue_browser.zh.md).

## 1. Delivery and purpose

Stage 97 established a traceable, group-isolated analysis queue. This step adds one read-only
entry point: choose a physical group, then an instrument, fit arm and finite-path step within
that group. Inspect native spectra, original parameter bounds, saved sensitivity and exports
without starting separate legacy panels or refitting for display.

This is a platform capability, not a new physical process or accuracy improvement. The actual
configuration registers two saved validation groups. Their 2048-, 4096- and 8192-pixel grids
remain separate; no common-grid interpolation is introduced.

```mermaid
flowchart TD
  Q[Stage97: frozen queue state and provenance] --> G[Match group / split / path / saved statuses]
  G --> N[Stage98: batch navigation]
  N --> A[Group421acbf4: isolated native panel]
  N --> B[Groupdd5ce2d4: isolated native panel]
  A --> S[Instrument → fit arm → declared step]
  B --> S
  S --> V[Legacy APIs: spectra / SI parameters / sensitivity / finite paths]
  V --> E[Original-byte CSV and artifact downloads]
  Q --> H[Per-request hashes / 15-second health polling]
  H -->|drift or unavailable| X[Reject read; clear stale panel and downloads]
```

## 2. Launch and use

From the repository root:

```powershell
.venv/Scripts/python -m workflows.serve_analysis_queue_browser serve configs/datasets/ar_i_m1_analysis_queue_browser_v0.1.0.yaml
```

Chinese: `http://127.0.0.1:8776/index.zh.html`; English:
`http://127.0.0.1:8776/index.en.html`. The server binds loopback only. Legacy ports 8774/8775,
their configurations and source code remain independent and unchanged.

1. Read the inventory: independent physical groups are not instrument observation counts.
2. Select a group and check identity/split. The table retains declared processing statuses.
3. Select instrument, joint/fixed-shape arm, step and display window inside the group panel.
4. Read statuses before interpreting curves. Infeasible points show the saved baseline only,
   never a fabricated candidate spectrum.
5. Download point-native CSV, all SI parameters and legacy artifacts inside the panel; download
   queue reports/state CSV outside it. Download filenames gain a group prefix; body bytes do not change.

URL fragments retain `group/profile/arm/point/window`, including language changes. Returning to
a group restores its previous selection. A first switch maps the actual step value rather than
assuming equal indices in different step tables. The old frame stays hidden until a valid
selection message arrives from the current group, same origin and current child window.

## 3. Implementation and interfaces

| File/API | Responsibility |
|---|---|
| `datasets.m1_analysis_queue_browser.AnalysisQueueBrowser` | Queue verification, child registration, source binding and read-only routing |
| `configs/datasets/ar_i_m1_analysis_queue_browser_v0.1.0.yaml` | Explicit queue/group-to-legacy-view configuration |
| `workflows/serve_analysis_queue_browser.py` | Independent `serve/check` entry point |
| `templates/m1_dataset_browser.batch.*` | Bilingual navigation, inventory, health checks and selections |
| `/api/meta`, `/api/health` | Batch metadata/source health, without scientific execution |
| `/groups/<alias>/…` | Whitelisted group-scoped legacy APIs, native CSV and artifacts |
| `/downloads/<name>` | Registered batch reports, plan, state, manifest and coverage CSV |

Paths are relative to the configuration. Duplicate/unknown aliases are rejected. Each child must
point to its queue group's actual finite-path directory and match physical identity, split,
profile/arm slots, fit/sensitivity/path statuses, point counts and individual step/status records.
Unregistered groups remain visible as `analysis_not_registered`; unsuccessful processing remains
`group_not_ready`, without a trusted scientific panel. If the queue's own sources are changed or
unverifiable, the entire queue is rejected instead of showing stale success labels.

Frozen frontend/scientific files are unchanged. An in-memory HTML/JS adapter scopes absolute
routes, hides the child language/execution-workbench link and adds selection/error/height messages.
Legacy plotting, formatting, SI tables and export algorithms are reused. The child retains its
M1·95 provenance label; the outer navigation is M1·98. Child metadata only suppresses the workbench
URL; scientific point/path JSON and CSV remain unchanged.

Write methods, foreign origins, incorrect Host, query parameters, traversal and unregistered
files are rejected. The root cannot be embedded; children allow same-origin framing only. This
is a loopback research prototype, not an internet deployment, authentication or multi-tenant system.

## 4. Saved inventory and interpretation

| Item | Saved inventory |
|---|---:|
| Independent physical groups / instrument profiles | 2 / 3 |
| Fit slots / sensitivity paths | 12 / 12 |
| Converged / boundary-limited fits | 8 / 4 |
| Finite point slots | 108 |
| Computed / baseline reused / infeasible | 72 / 12 / 24 |
| Within / outside declared linearity rule | 59 / 13 |
| Baseline linearity not assessed | 12 |

These are saved results, not new predictions. Group421acbf4 has five converged/one boundary-limited
fits; groupdd5ce2d4 has three/three. Both are validation groups, not a blind-test benchmark.

`ready` means saved sources and display contracts match, not that all fits are reliable.
`boundary_limited` remains explicit; `infeasible` retains candidate support coordinates and empty
trial predictions. At zero step relative linearity error is undefined and remains `not_assessed`.
The 5% rule concerns the local path's linear approximation, not parameter accuracy or confidence
intervals. Excitation temperature `T_exc` is never interpreted as electron temperature.

`coverage.csv` is a saved-status index and must be joined to group processing status, errors and
source verification in batch JSON. No historical converged label becomes training eligibility,
and no pooled group accuracy is computed.

## 5. Testing, debugging and evidence

Software fixture tests preceded implementation. Fixture axes are explicitly software-only, not
atomic/instrument data. Final results: 21 new Python tests plus 45 neighboring regressions, 66
passed; four frontend DOM tests passed; scoped Ruff and strict Mypy for two source files passed.

Tests cover identity/registration/status/count mismatch, retained failed/unregistered groups,
108 software point views/CSV equality, global source drift including another group's files,
read-only HTTP, same-origin frames, actual-step mapping, forged-message rejection, stale-view cleanup
and rejection of late child messages after failure.

Actual browser QA followed the computer-use skill. It exercised both saved groups, three profiles,
both arms, negative/zero/positive steps, full native windows and language-preserved selection.
A transient old-frame display during group switching was found, fixed and covered by a frontend
regression. One visible-result wait encountered asynchronous read latency; the subsequently
observed page showed the correct arm/point statuses. A timeout was not represented as a passed test.

![Final actual Chinese batch overview](../../reports/m1_analysis_queue_browser_evidence_20261005_v0.1.0/batch-overview.final.zh.jpg)

[Full actual page: second group, 8192 pixels, fixed shapes, t=-0.1](../../reports/m1_analysis_queue_browser_evidence_20261005_v0.1.0/batch-page.zh.jpg).
Also see the [final full page: first group, 8192 pixels, fixed shapes, t=-0.1](../../reports/m1_analysis_queue_browser_evidence_20261005_v0.1.0/batch-page.final.zh.jpg).
These are browser screenshots, not illustrative spectra.

Actual byte audit passed: 108 point views, 108 native CSV exports (516,096 pixel rows), two
parameter exports (648 SI rows), 12 group artifacts and six queue downloads. All ten monitored
execution entrypoints, including predictions, CPU probes, optimization, orchestration,
sensitivity/path runners and SVD, had zero calls. Declared new prediction/CPU/optimizer/noise
counts are also zero. All 618 file bindings were checked. Identity at the full export audit:
`sha256:eb94908aa3f69dab0605dbdd4c6f81db28143697ffd60f9db3eb312afd6ba90b`.
Both legacy child identities and the queue manifest hash remain unchanged.

Afterward only the outer frontend's disabled-state/late-message gate and its regression changed;
Python API/export source did not change. Six representative final point/native/parameter routes
matched legacy bytes, and all ten guarded call counts remained zero. The full 108-point audit
was not repeated. Final identity:
`sha256:eb965ef81d3efbff6edd96e40cfc893fcf4306b522b46068aa558fd7cbe67f14`.
The scoped revision and previous full-audit hash are recorded in
[final-revision-receipt.json](../../reports/m1_analysis_queue_browser_evidence_20261005_v0.1.0/final-revision-receipt.json).

`audit_analysis_queue_browser` checks original-byte equality of point JSON, native CSV, SI
parameter CSV and legacy artifacts; it does not rerun scientific accuracy checks. Actual evidence:
[display-export-audit.json](../../reports/m1_analysis_queue_browser_evidence_20261005_v0.1.0/display-export-audit.json)
and [ui-receipt.json](../../reports/m1_analysis_queue_browser_evidence_20261005_v0.1.0/ui-receipt.json).
Final reload/capture evidence:
[final-browser-receipt.json](../../reports/m1_analysis_queue_browser_evidence_20261005_v0.1.0/final-browser-receipt.json).

Every read checks bound files; the page additionally polls health every 15 seconds. Detection
includes polling interval/request latency, not instant monitoring or a filesystem transaction
lock. Checking all 618 bindings adds visible initial-read and repeated-export audit overhead;
this step does not introduce a cache that weakens hash checks. Drift clears the frame/downloads,
and failed rechecks remain disabled; reloading cannot
legitimize changed inputs as the original frozen source.

## 6. Overall progress and next step

Simulation → native inversion → sensitivity → finite paths → single-group orchestration →
multi-group queue → interactive batch viewing are connected. This delivers the previous stage's
navigation plan, not new physics conclusions or experimental accuracy certification.

Next: read-only batch anomaly filtering and usability export. Join group processing/source
eligibility with fit/path statuses in an independently interpretable view/CSV, retain every
original slot, and prevent historical convergence labels from being mistaken for current
usability. Reuse saved results; do not refit to build filtering controls.
