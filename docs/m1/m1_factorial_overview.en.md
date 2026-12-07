# M1 complete response-comparison research overview

Step 145, 2026-10-08. Chinese version: [中文](m1_factorial_overview.zh.md).

## 1. Delivered scope and purpose

The complete seven-case center/precision results are now registered in an additive read-only
overview. The five step-138–142 families remain, with step 144 added: six studies, 18 PNG/SVG
figure sets and 93 original report files.

This step delivers browsing, comparisons and downloads, not new physical calculations.
Fitting, forward propagation, noise generation, training, spectral array decoding and scientific
plot regeneration are all zero. “48 new fits in that historical study” refers to step 144,
not to 48 fits executed by the current overview.

| New view | Saved content | All-point rows | Rows for one selected point |
|---|---|---:|---:|
| Seven-case pooled summary | Center, precision, current reuse flags, errors and states | 7 | 7, unfiltered |
| Pointwise statistics | Excitation T, velocity SD, bias, sample SD, RMSE and states | 42 | 7 |
| Fixed-center precision contrasts | Weak minus same-center strong, explicit references | 3 | 3, unfiltered |
| Fixed-precision center contrasts | Offset minus same-precision aligned reference | 4 | 4, unfiltered |
| Pointwise interactions | Strong/weak center shifts and weak-minus-strong mean interaction | 12 | 2 |

Tables project saved scalar statistics, without estimating them again in the browser. The
selector only filters point rows; pooled comparisons, sample counts, figures and original CSVs
do not change. Seven cases display 336 fits of the same 48 observations.

## 2. Launching and using the page

Run the new entry from the project directory. The old research launcher stays unchanged:

```powershell
.\Start-ArSpecTwin-Research-Complete.ps1

# Verify registration/sources without starting a server
.\Start-ArSpecTwin-Research-Complete.ps1 -CheckOnly

# English entry; an occupied requested port is rejected
.\Start-ArSpecTwin-Research-Complete.ps1 -Language en -Port 50439
```

The default port is assigned by the OS. Startup first prints a verification notice and then
the actual URL. Keep the terminal running; close it or use Ctrl+C to stop. This review used
`http://127.0.0.1:50439/index.zh.html`, not a permanent-port promise. No automatic environment
installation or public-network exposure occurs.

Step 144 is selected by default. Read the seven-case summary, then choose P1–P6 with the
source selector. Saved table indices 0–5 map to P1–P6. Wide tables scroll horizontally to
show RMSE and states on the right. Switching language or study resets the selector to all
points, without catalog reads or computation. Only manual verification/refresh rechecks disk
sources. The report-reader button displays the original Markdown as text, without executing
embedded HTML. Expand “Original files” for the complete download inventory.

![Actual complete overview](../../reports/m1_factorial_overview_evidence_20261008_v0.1.0/overview.zh.jpg)

![Actual P2 source filter](../../reports/m1_factorial_overview_evidence_20261008_v0.1.0/source-point-P2.zh.jpg)

## 3. Construction and file management

```mermaid
flowchart LR
    A[Five sealed step-143 families\nOld registration + manifest hashes] --> L[Reuse frozen inventory/seal loader]
    B[Sealed seven-case step-144 report\nPinned final manifest] --> N[New grid and saved-field adapter]
    L --> V[Unified source verification\n880 file hashes / per-refresh path checks]
    N --> V
    V --> S[Publish verified original-byte snapshot\nFailure invalidates all 93 file links]
    S --> UI[Bilingual page\nPoint filters / explicit references]
    S --> D[Original figures, CSV, JSON and MD downloads]
```

New platform modules are `m1_factorial_overview.py` and `m1_factorial_overview_assets.py`;
new workflows are `serve_factorial_overview.py` and `check_factorial_overview_delivery.py`.
The versioned registration is `configs/platform/ar_i_m1_factorial_overview_stage145_v0.1.0.yaml`.
It pins both the old registration and the final step-144 manifest; drafts or modification times
are not used to select reports.

The frozen five-family loader retains its exact inventory, content seals, study identities and
saved-table projections. The new adapter additionally checks the three-by-two grid plus the
unconstrained reference, reuse flags, 48 observations/48 new/288 reused fits, and complete
saved table lengths. The new service is separate; old modules, global schemas, launchers,
migration index, science results and scientific figures are unchanged.

Shared path components are checked once **within a refresh** to avoid repeated source walks
across reports. Every source file is still individually hashed. The next refresh creates a
fresh checking set. Symlinks, junctions, workspace escapes, conflicting hashes, extra files
and broken seals remain rejected. The actual combined catalog has 880 unique sources and
1021 source path components; report inventories and byte hashes are separately checked.

A successful audit publishes an in-memory original-byte snapshot. Startup and manual refresh
check disk sources; figures/downloads use the last successful snapshot. This is neither live
monitoring nor an atomic filesystem transaction. Failed refresh immediately clears the complete
overview snapshot, invalidating old links. Downloads before refresh are not claimed to be the
current edited disk content. Creation manifests retain pending_visual_review; later review
receipts remain separate.

The service binds only 127.0.0.1, with exclusive ports and same-origin GET. Mutation and run
endpoints are rejected. Original HTML is download-only, never injected into the page. Saved
fields and reports use literal text nodes, not executable file instructions.

## 4. Checks and evidence limits

The final 15 backend contracts passed in 26.98 s, including one actual loopback HTTP contract.
Six frontend DOM/network contracts passed; an English-label clarification received only a
single targeted follow-up. Strict typing of four new source files and Ruff on five code/test
files passed. Coverage includes saved projections, references, null/limited states, zero
decodes, complete grids, registrations, failure invalidation, read-only routes and renewed
junction checks on each refresh.

Initially nine temporary fixtures were blocked by the sandbox temp location; an absolute-path
fallback lacked its parent directory. A fresh ASCII relative workspace basetemp resolved this.
Four scalar contracts had already passed. Initial type/naming/style issues were repaired before
actual delivery. Read-only old-loader startup timing was 69.276 s in the sandbox, not a science
failure or a same-environment performance benchmark. The changed additive audit was checked
with the step-scoped backend contracts; no repository-wide suite was replayed.

Actual HTTP audit: 4.965 s, all 93/93 files matched originals, catalog metadata and integrity
headers; originals were unchanged before/after and 880 unique sources verified. There are 18
figure sets, 31 CSVs, six summary JSONs, 12 bilingual Markdown files, two original HTML files
and six manifests, totaling 93 files. These are not independent experiment counts.

Actual browser review covered the default seven-case summary, P2 filtering to 7/3/4/2 rows,
explicit strong/weak references, language switching and original English text reading. All
three new PNGs loaded at nonzero native dimensions, and two page screenshots were saved.
The old 15 figures were not all visually re-reviewed. No browser save-to-disk download action
was repeated; original-file delivery is supported by the independent 93-file HTTP audit,
not misrepresented as browser file saving.

The initial sandbox-hosted service timed out from the app browser. It was stopped and relaunched
with approved host-accessible loopback access, still bound only to 127.0.0.1. Network/security
settings were not changed. Transient unmarked tabs were cleaned up; a fresh deliverable-marked
tab was retained. The inherited sandbox Python-location warning remained with successful
commands and no installation or environment changes.

[HTTP receipt](../../reports/m1_factorial_overview_evidence_20261008_v0.1.0/execution-receipt.json) /
[Browser and software-check record](../../reports/m1_factorial_overview_evidence_20261008_v0.1.0/browser-review.json) /
[Saved catalog snapshot](../../reports/m1_factorial_overview_evidence_20261008_v0.1.0/catalog-snapshot.json).

## 5. Research interpretation and next step

The page separates precision contrasts at a fixed center from center contrasts at a fixed
precision. At center 0.04, relaxing precision raises saved mean absolute T error from 398.756
to 452.145 K; weaker center dependence does not imply better temperature accuracy. T remains
excitation temperature, response information remains declared synthetic control, and SD, RMSE
and interactions are not experimental precision or confidence intervals. This delivery step
changes no scientific conclusion, default constraint or physical model.

Overall, simulation/inversion, controlled noisy research, local coupling diagnostics, complete
response-constraint contrasts and traceable delivery are connected. The entire one-year plan
is not complete. Next: return to controlled simulation, scan instrument line width at fixed
source settings, compare convolved spectra and the identifiability of plasma velocity width
against instrument broadening, and deliver new spectral comparisons. Not executed in this step;
the current center/precision campaign will not be replayed.
