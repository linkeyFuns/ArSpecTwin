# M1 batch anomalies and usability export

Updated: 2026-10-05. Capability: M1 · 99. Chinese counterpart: [中文](m1_analysis_usability.zh.md).

## 1. Purpose

The previous stage connected two physical groups to a shared native-spectrum navigator. This
stage adds a status worksheet: inspect flagged records, follow a row into its native panel,
and export the complete inventory for result tracking and batch management. The page does
not rerun forward predictions, fitting, sensitivity calculations or finite paths.

“Usability” answers three limited questions: **is the saved analysis viewable, does a saved
prediction exist, and does the finite change have assessable saved metrics?** It is neither
parameter accuracy nor training eligibility. A boundary-limited fit can remain viewable;
a candidate outside the linearity rule can have a complete saved spectrum. Conversely,
a historical convergence label cannot override a source problem.

```mermaid
flowchart TD
    Q[Frozen queue: groups, profiles, arms, declared slots] --> V[Verify bindings and group identities]
    S[Saved fits, sensitivities and finite-point records] --> J[Read-only status join]
    V --> J
    J --> A[analysis_viewable: source and panel eligibility]
    J --> P[prediction_available: saved prediction exists]
    J --> F[finite_change_assessable: metrics can be assessed]
    A --> U[Bilingual filters → corresponding native panel]
    P --> U
    F --> U
    J --> E[Complete JSON / slot CSV / point CSV + hash manifest]
```

The flags remain separate rather than collapsing into a single success label. Filtering
does not remove failed, infeasible, missing or unregistered records. No physical process,
atomic data, cross-section data or calibration data was added. Existing physical switches,
numerical tolerances and linearity rules are unchanged.

## 2. Actual saved inventory

Actual saved analysis from two distinct validation groups is now joined without refitting:
12 fit slots and 108 point records remain; 84 points have saved predictions, 72 finite
changes are assessable and 55 rows carry inspection flags. Three profiles and two arms
are retained without counting instruments as independent physical conditions.

| Item | Actual count | Interpretation |
|---|---:|---|
| Fit slots | 12 | 2 groups × 3 profiles × 2 arms, all preserved |
| Point records | 108 | Nine originally declared support steps per slot; all have saved statuses here |
| Viewable fit slots | 12 | Group state, sources and child registration satisfy read-only conditions |
| Points with saved predictions | 84 | 72 saved candidates + 12 reused fit baselines |
| Assessable finite changes | 72 | Saved computed candidates satisfying the stated conditions |
| Infeasible points | 24 | Outside original bounds; no candidate spectrum, status and inspection retained |
| Flagged point rows | 55 | Union of reasons, not “55 failed samples” |
| Flagged fit slots | 10 | A slot-level or at least one point-level reason exists |

Historical statuses remain unchanged: eight converged and four boundary-limited fits;
72 computed points, 12 reused baselines and 24 infeasible points. Saved linearity statuses
are 59 within the inherited rule, 13 outside it and 12 baseline points not assessed.
Boundary, infeasibility and outside-rule flags can overlap; summing them is not a failure count.

The result is traceable management and viewing of saved analysis. Inventory counts do not
establish continuous-domain coverage, predictive accuracy, experimental diagnostic accuracy
or confidence intervals. Excitation temperature remains distinct from electron temperature.

## 3. Launch, inspect and export

Run these PowerShell commands from the project root using the installed project `.venv`:

```powershell
.venv/Scripts/python -m workflows.serve_analysis_usability serve configs/datasets/ar_i_m1_analysis_usability_v0.1.0.yaml
```

Chinese: `http://127.0.0.1:8777/index.zh.html`; English: `http://127.0.0.1:8777/index.en.html`.
The existing port-8776 navigator remains independent; the earlier launcher was not modified.

Typical workflow:

1. Select the point or fit-slot inventory, then physical group, instrument and fit arm.
2. Filter inspection flags, unavailable predictions/panels, boundary-limited fits, outside-rule points or baselines.
3. Follow an available spectrum link to the matching native panel and inspect the baseline, candidate status and changes.
4. Use browser Back to return. Selection lives in the URL fragment and survives language switching.
5. Download the complete inventory. Display filters never reduce either CSV export.

The unavailable filter means prediction unavailable at point level and panel unavailable
at fit-slot level. At slot level, the baseline filter selects slots containing a saved baseline;
it does not represent an entire slot as a single baseline point. The denominator in the
visible row count is the complete inventory at the selected level, not the selected group subset.

Check source bindings and the status/CSV round trip without launching a service or writing results:

```powershell
.venv/Scripts/python -m workflows.serve_analysis_usability check configs/datasets/ar_i_m1_analysis_usability_v0.1.0.yaml
```

Export to a new, nonexistent directory outside registered sources. This example name is
not the already saved stage export; do not overwrite that evidence:

```powershell
.venv/Scripts/python -m workflows.serve_analysis_usability export configs/datasets/ar_i_m1_analysis_usability_v0.1.0.yaml --directory reports/my_new_usability_snapshot
```

The four outputs are `usability.json`, `usability-slots.csv`, `usability-points.csv` and
`usability-export.manifest.json`. Require a manifest with `status=completed`; partial CSVs
alone do not establish a successful export. Optional `check --receipt` also requires a new
file and cannot replace existing evidence.

Actual saved outputs:

- [Fit-slot CSV: 12 rows](../../reports/m1_analysis_usability_export_20261005_v0.1.0/usability-slots.csv)
- [Point CSV: 108 rows](../../reports/m1_analysis_usability_export_20261005_v0.1.0/usability-points.csv)
- [Complete status JSON](../../reports/m1_analysis_usability_export_20261005_v0.1.0/usability.json)
- [Export manifest and source bindings](../../reports/m1_analysis_usability_export_20261005_v0.1.0/usability-export.manifest.json)

## 4. Field interpretation

| Field | Type and condition | What it does not mean |
|---|---|---|
| `queue_sources_verified` | Boolean; inventory returned only after full source-chain verification | Not every group calculation succeeded |
| `source_status` | `verified` / `group_error` / `group_not_ready` / `analysis_not_registered` | Historical convergence cannot override a source issue |
| `analysis_viewable` | True only for a verified source | Not reliable parameter recovery |
| `prediction_available` | Viewable source, no slot/point error, completed or completed-with-failures path, and computed/reused-baseline point | Not a linearity pass |
| `prediction_kind` | `saved_candidate` / `saved_baseline` / `not_available` | A baseline is not a new prediction |
| `finite_change_assessable` | Available computed candidate, accepted sensitivity and saved within/outside-rule metric | Not uncertainty quantification |
| `passes_linearity_rule` | True/false when assessable; otherwise JSON `null` and empty CSV field | Not-assessed is not a failed assessment |
| `is_anomaly` | At least one inspection reason | Not automatic exclusion or training eligibility |
| `reason_codes` | All reasons retained as a list | Not a single success code hiding mixed issues |
| `inspection_path` | Registered same-origin panel path; replace CSV `{lang}` with `zh` or `en` | Not arbitrary local-file access |

Normal baseline non-assessment is not itself anomalous, although a baseline inherits
its slot's boundary or other flags. A source-verified infeasible point can open the native
panel to inspect the original fit and bound violation, while `prediction_available=false`.
No nonexistent candidate spectrum is plotted. Source-ineligible groups have no inspection link.

Reasons cover unready/unregistered/errored sources, boundary/non-converged fits, unaccepted
sensitivity, non-normal path completion, slot errors, unavailable records, saved point failure
or infeasibility, point errors, outside-rule metrics and missing linearity metrics. Full codes
are retained in JSON and CSV. A usable point in a `completed_with_failures` path still carries
the path-not-normally-completed inspection reason.

### Missing-record inventory

| `record_kind` | Preservation rule |
|---|---|
| `saved` | Copy saved status and support step; create no new physical values |
| `planned_unavailable` | Known plan size but missing point record; keep index, leave step/status null |
| `unknown_inventory_marker` | Unknown total: one whole-slot marker with null index/step, not a physical calculation point |

A known zero-point plan retains its fit slot but produces no point rows. Partial completion
keeps saved records and marks missing planned positions. Therefore point-table row count
can include markers in other batches and cannot always be read as computed-spectrum count.
All 108 actual rows here are `saved`, with no markers.

### CSV and raw JSON

CSV uses UTF-8 BOM. Booleans are `True` / `False`, null is empty, and reason/source-error
lists are JSON strings. Support steps are not display-rounded. Text beginning with
`= + - @`, tab or carriage return receives a leading apostrophe in CSV to reduce spreadsheet
formula execution risk; numeric negative steps remain numeric. JSON retains raw error
text, so the CSV protection prefix should not be treated as part of the original error.
Simulation truth and parameter estimates are not inputs to this status table.

## 5. Implementation and safety boundaries

The new [m1_analysis_usability.py](../../src/arspectwin/datasets/m1_analysis_usability.py)
subclasses the frozen batch browser, reusing physical-group/split identity, slot order,
point-status checks and scoped child routes. The independent
[serve_analysis_usability.py](../../workflows/serve_analysis_usability.py) exposes three commands.
The page, CSS, JavaScript and configuration are new files. Scientific algorithms, old panel
source and frozen reports are unchanged.

New read routes are `/api/usability`, `/exports/usability-slots.csv` and
`/exports/usability-points.csv`; existing metadata, health and whitelisted group routes
remain available. The service binds only to `127.0.0.1` and rejects write methods, foreign
Origin, wrong Host, unregistered groups, query strings and path traversal.

Each request verifies all 626 file bindings. Any drift fails the complete response closed,
rather than returning partly stale data as currently verified. A 15-second frontend health
check clears rows/links and disables filters after failure; manual reload is also available.
This is not an instantaneous filesystem lock: displayed content has a detection window
until the next health check, and full hashing has read overhead. Verification was not weakened
with a source-check cache.

Export creates three contents from one checked view, checks sources before/after writing,
and records output hashes plus 626 source bindings. The directory must be new; symlinked
paths and overwriting sources are rejected. On post-write error, partial files remain,
`export-status.json` is written if possible, and failure is raised. Only the completed manifest
establishes successful export. A snapshot records verification at export time; later offline
use still requires the completion manifest, output hashes and any required source checks.

The scoped panel retains its old `M1 · 95` label as provenance for the frozen native viewer,
not as a different computation. The new layer manages statuses without resampling spectra
or recalculating old scientific exports.

## 6. Executed checks and evidence

- Nineteen new Python tests passed. Twenty-one neighboring batch-browser and twenty-six queue tests also passed: 66 distinct tests.
  These were not one final invocation: 17 new plus 47 neighboring tests ran first, then export tests were added and all 19 new tests ran.
- Three new frontend DOM tests plus four prior-stage frontend tests passed, seven in total.
  Scoped Ruff and strict Mypy for the two new Python source files passed.
- Tests cover separate flags, baseline/boundary/infeasible/outside-rule behavior, source errors,
  partial/missing/unknown inventory, CSV nulls and formula protection, row preservation,
  drift rejection, read-only HTTP boundaries, export hashes and preservation of partial failures.
- The actual saved batch passed 12-slot/108-point order and status-export round trips and
  produced a complete snapshot. This checks export consistency, not physical accuracy.
- During actual audit/export, ten scientific entrypoints including task fitting, forward
  prediction, sensitivity, paths and SVD were forbidden; all call counts were zero. This
  instrumentation is not claimed to cover every later browser-service request.
- The actual in-app browser showed 55 flagged, 13 outside-rule, 12 baseline and 24 unavailable
  point rows. Combined selection showed 27 points / 3 fit slots. Language switching retained
  choices, and an infeasible row opened its baseline/bound-violation state. Complete download
  links remained. No browser download or deliberate mutation of real source files was performed;
  software tests cover those drift/failure paths.

The [actual verification receipt](../../reports/m1_analysis_usability_evidence_20261005_v0.1.0/verification-receipt.json)
and [browser receipt](../../reports/m1_analysis_usability_evidence_20261005_v0.1.0/ui-receipt.json) record the scope.

```text
Stage identity: sha256:bf177d5db77ac2d7af3408e1003c44724c280d2b800388c1a951d864e76223f3
Parent browser: sha256:eb965ef81d3efbff6edd96e40cfc893fcf4306b522b46068aa558fd7cbe67f14
Queue manifest: sha256:96981cf12a97d1c53a4e3cbcea1213e4c124ebd5aaf40b67074ddc710eff60ac
Slot CSV: sha256:38c48f3b9ff198827a901b7574bd4804b74e5bf6a93bc6edc7b38215da7ad580
Point CSV: sha256:10604b485f25968947ff7c44262da00c986f1f28989ae0b629db5e59f06e8736
```

### Actual English page

![Actual batch usability page](../../reports/m1_analysis_usability_evidence_20261005_v0.1.0/batch-usability.en.jpg)

This is an actual local-service screenshot, not a design mockup. The table has an independent
scroll area; the screenshot shows its currently visible rows.

## 7. Overall progress and next step

The main chain now connects spectrum simulation, generic instrument observations,
multi-instrument data, physical recovery, local sensitivity, finite paths, single-group
orchestration, multi-group budget management, native batch viewing and complete status
filter/export. This management-layer capability does not turn the M1 prototype into a
complete model of all plasma processes or expand its established accuracy conclusions.

Next: one read-only analysis launcher that verifies saved sources and service identity,
then reuses or starts the correct page. This reduces manual script/port selection without
automatically starting computation; simulation/task workbenches remain separate. Bilingual
guides and concise history logs continue, with earlier evidence preserved.
