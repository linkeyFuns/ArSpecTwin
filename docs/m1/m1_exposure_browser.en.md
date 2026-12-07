# M1 exposure plans and task browser

Step 124, 2026-10-07. [中文版](m1_exposure_browser.zh.md).

## Delivered capability

An independent loopback page now joins exposure bounds, selected values, planning blocks,
live child states, saved native-pixel spectra and downloads. The immutable bundle manifest
remains a preparation snapshot: its historical `queued` entries are not presented as live status.
The browser serves a registered, hash-bound prepared bundle, not arbitrary directories or parameters.
Frozen workbenches, old forward implementations, width laws and prior scientific outputs are unchanged.

```text
Step 122: saved CPU means → exposure constraints → all planning records
                                              │
Step 123:                           eligible → frozen queued jobs
                                   infeasible → retained planning blocks
                                              │
Step 124: independent browser ← plan and live child-state reads
               │                        │
               │                        └─ completed: saved traces and downloads
               └─ explicit click → durable request → existing run-once API
                                                        │
                                 saved mean scaling + detector sampling
                                             → completion or retained failure
```

Opening, selection, language changes and refresh are read-only. A confirmed run button sends
the only scientific execution request. Active work is polled read-only; polling stops at completion.
Terminal jobs and blocked plans cannot be rerun from the page.

## Start and use

From the project root, select a session directory that does not exist:

```powershell
.venv\Scripts\python.exe -X utf8 workflows\serve_exposure_browser.py configs\platform\ar_i_m1_exposure_browser_v0.1.0.yaml reports\my_exposure_browser_session
```

Open the printed `http://127.0.0.1:<actual-port>/index.zh.html`, or its `/index.en.html` counterpart.
Select a row, inspect its bounds in seconds, and explicitly run it only if queued. Completed rows
show saved counts over the display band and a native-pixel focus near 811 nm. Download NPZ,
manifest, CSV, original task reports or original figure files. The language button changes labels;
event messages retain their event language until a refresh displays a new message.

The default port is exclusively allocated by the OS; `--port 8769` requests a fixed port.
A conflict fails without killing another process or silently replacing that fixed port.
Ctrl+C stops this owned service after active work finishes. New startups require new session directories;
there is no overwrite, automatic request resumption or automatic retry.
The acceptance-review service has been stopped; screenshot URLs are not permanent live endpoints.

## Data flow and interfaces

| Page content | Source | Fresh scientific computation |
|---|---|---|
| Bounds, candidate choice, planning reason | Step 122 saved plan | None |
| Preparation status | Immutable step 123 bundle | None; not live |
| Live state and draw status | Existing child-state inspection API | None |
| Native-pixel traces | Completed observation NPZ | None |
| Explicit execution | Existing step 123 run-once API | One mean scaling and configured draws |
| Durable request log | New session request/state files | Logging only |

The backend remains `saved_linear_cpu_mean_detector`. This instance scales an unrounded,
pre-ADC CPU-derived mean at 0.2 s to 0.4 s and uses the existing detector sampler.
It does not rerun a full CPU transport, reconstruct the source width law, substitute the legacy
constant-wavelength backend, fit inverse parameters or train a model.
SI wavelengths are displayed in nm. Lines only connect existing detector pixels; they are not
an interpolated high-resolution intrinsic spectrum.

New files: [backend](../../src/arspectwin/platform/m1_exposure_browser.py),
[assets](../../src/arspectwin/platform/m1_exposure_browser_assets.py),
[launcher](../../workflows/serve_exposure_browser.py),
[configuration](../../configs/platform/ar_i_m1_exposure_browser_v0.1.0.yaml).

- `GET /api/catalog`: plans, live child states, session request records.
- `GET /api/jobs/row-NNN`: selected row, saved traces, permitted download names.
- `POST /api/runs`: registered row key and durable idempotency key only; no directory argument.
- `GET /download/row-NNN/<allowlisted-name>`: terminal artifacts after inventory/hash checks.

Mutations require loopback Host, same Origin, a session capability and bounded, non-chunked JSON.
Traversal, arbitrary downloads and symlink/junction paths are rejected. Duplicate identical requests
return the original durable record; key/payload conflicts are rejected. Only one run is accepted at a time.
An uncertain POST outcome is queried by request key, never automatically reposted.
Source/artifact failure clears stale plots/downloads and disables execution. Failed jobs and draw
slots remain explicit. The capability is local development access control, not a scientific data
signature or multi-user authentication. Do not publish this server to the Internet.

## Actual browser execution

The `row-001` run button was clicked once. The browser tool reported an interruption at the JS
confirmation; the click was not retried. Subsequent UI inspection and the durable request record
showed that this single request had completed.

| Row | Final state | Exposure / interpretation |
|---|---|---|
| row-000 | completed | 0.4 s; prior step 123 result, not rerun or modified |
| row-001 | completed | 0.4 s; one explicit browser request in this step |
| row-002 | queued | Not executed; state bytes unchanged |
| row-003 / 004 / 005 | plan_blocked | Lower exposure bound exceeds upper bound; records retained |

The new task produced **3 × 4096** native counts: one ideal `off` mean and two fresh `shot_read`
observations. All three were ready, with 1365 usable target pixels each. Expected peak:
**44266.931 counts**, native index 2783 at air wavelength 811.608887 nm.
The noisy counts at that same pixel were **44465 / 44354 counts**. Task duration was 7.007 s,
including source admission, persistence and original plots; this is not a performance benchmark.
Actual additional work: one mean scaling, two noise draws, zero full CPU transports/fits/training.
The third queued task is intentionally left available, not classified as a failed plan.

![Actual English result page](../../reports/m1_exposure_browser_evidence_20261007_v0.1.0/browser.en.jpg)

[Actual Chinese page](../../reports/m1_exposure_browser_evidence_20261007_v0.1.0/browser.zh.jpg).

## Verification and interpretation limits

29 scoped Python tests passed: 15 new browser contracts and 14 existing task tests.
Six frontend DOM/network fixture tests passed. Strict typing of the three new sources,
Ruff, formatting and launcher help passed. Actual HTTP NPZ/CSV bytes matched original hashes;
three unsafe/nonterminal download routes were rejected. Both languages and both native-pixel
plots were inspected. No full-repository test pass or three-job execution is claimed.

The browser startup binds 801 deduplicated immutable sources. Queued child state files are
intentionally not frozen as science inputs. The prior 19 bundle/request/input files and all 16
files of completed row-000 were byte-preserved; row-001 has its own 16 recorded file hashes.

Evidence: [software checks](../../reports/m1_exposure_browser_evidence_20261007_v0.1.0/software-checks.json),
[execution receipt](../../reports/m1_exposure_browser_evidence_20261007_v0.1.0/execution-receipt.json),
[HTTP downloads](../../reports/m1_exposure_browser_evidence_20261007_v0.1.0/download-receipt.json).

The 40000-count target applies to the strongest net target pixel, not every line's SNR.
The declared 80%-full-well and three-noise-scale headroom is an engineering rule, not an exact
saturation probability or inverse-precision assessment. `off` has no sampling noise; its saved
`sigma_counts` is fixed development weighting, not its true sampling standard deviation.
Instrument parameters remain simulation assumptions. No new external atomic, cross-section,
calibration or experimental data were introduced. Excitation temperature is not electron temperature.

## Overall progress and next capability

Saved forward means → exposure planning → frozen tasks → explicit execution → observations/spectra
→ browser viewing/downloads now form a working chain. Other platform routes are unchanged;
the exposure page is currently a separate entry point.

Next: connect planned-exposure outputs to two-width-law recovery of the **same observations**,
using existing inversion APIs with explicit parameters, weights, masks and computation budgets.
Persist recovery state/residuals and expose them read-only. This advances the simulation study
rather than adding another display-only validation cycle.
