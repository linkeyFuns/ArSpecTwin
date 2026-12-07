# M1 read-only research overview

Step143, 2026-10-08. Chinese: [中文](m1_research_overview.zh.md).

## 1. Delivery and purpose

An independent local research entry now presents the five saved result families from steps138–142.
Select a study, view saved scalar summaries and original figures, inspect historical computation
counts/budget ceilings, switch language, read original reports and download CSV, JSON, Markdown,
PNG, SVG and sealed manifests. This step delivers traceable access, not new physical computation.
It exposes no fitting, forward, training, array-loading or report-regeneration endpoints. Existing
scenario/task platforms and their launchers remain unchanged.

| Step | Question | Registered final report directory | Figure sets | Original files |
|---:|---|---|---:|---:|
| 138 | Noisy replicated recovery and width mismatch | `m1_saved_mean_robustness_report_20261008_v0.1.0` | 3 | 16 |
| 139 | Local parameter coupling at six source points | `m1_source_point_diagnostics_report_20261008_v0.1.1` | 3 | 15 |
| 140 | Finite-precision synthetic response information | `m1_response_constraint_report_20261008_v0.1.1` | 3 | 14 |
| 141 | Temperature shifts from biased strong centers | `m1_response_center_report_20261008_v0.1.0` | 3 | 14 |
| 142 | Relaxed precision at fixed biased centers | `m1_response_precision_report_20261008_v0.1.0` | 3 | 16 |
| Total | Shared observations and provenance, not independent experiments | Final versions only | 15 | 75 |

The75 files comprise15 PNGs,15 SVGs,23 CSVs,5 summary JSONs,10 bilingual Markdown reports,
2 original step138 HTML reports and5 manifests. HTML is delivered as an original-file download,
not injected into the overview. Repeatedly displayed fits across reports are not independent samples.

## 2. Operation

Run from the project directory:

```powershell
.\Start-ArSpecTwin-Research.ps1
```

Open the printed loopback URL and keep the terminal/service running. Stop with Ctrl+C or close
the service window. The delivery-session URL was `http://127.0.0.1:52723/index.zh.html`; the
port is not a permanent promise. By default the OS selects an unused port.

```powershell
# Registration checks only, no HTTP server
.\Start-ArSpecTwin-Research.ps1 -CheckOnly

# English entry, explicit port; occupied ports fail rather than reuse
.\Start-ArSpecTwin-Research.ps1 -Language en -Port 52723
```

Step142 is selected initially. Sidebar choices select other studies. Language switching changes
presentation only. “Verify and refresh” rechecks disk sources. “Read original report here” shows
original Markdown text; embedded HTML and relative links are text, not executable content.
Expand “Original” for the full report inventory. Scalar tables round display values only; original
CSV/JSON precision is preserved.

## 3. Construction and boundaries

```mermaid
flowchart LR
    C[Versioned registration\n5 types / final directories / manifest hashes] --> V[Read-only adapter\nexact inventory / content seal / study identity]
    R[Sealed step138–142 reports] --> V
    S[867 deduplicated sources\nbyte hashing only] --> V
    V --> M[Publish one successful in-memory snapshot\noriginal bytes and saved scalars]
    M --> A[GET catalogue]
    A --> U[Bilingual overview\nstatus / scalars / historical budget]
    M --> D[Snapshot-identity GET artifacts]
    D --> U
    D --> F[Original figures and downloads]
    V -->|failure| X[Invalidate old snapshot\nno stale catalogue or successful download]
```

- `src/arspectwin/platform/m1_research_overview.py`: strict registration, five exact report
  file sets, source checking, saved-scalar projection, original-byte snapshots and loopback HTTP.
- `src/arspectwin/platform/m1_research_overview_assets.py`: bilingual navigation, text-safe
  rendering, figures/downloads and stale-content removal; no polling or automatic retries.
- `configs/platform/ar_i_m1_research_overview_stage143_v0.1.0.yaml`: final report directories,
  explicit types and five pinned manifest hashes; old registrations/migration indexes unchanged.
- `workflows/serve_research_overview.py` / `Start-ArSpecTwin-Research.ps1`: independent local
  launch/check, no old-directory dependency or automatic package installation.
- `workflows/check_research_overview_delivery.py`: one finite HTTP/original-byte comparison
  for all75 files, writing a fresh receipt directory without scientific re-execution.

The adapter imports no simulation, inference, plotting or NumPy modules. Tables project saved
scalars without recomputing statistics, SVDs, optima or intervals. Step138 velocity and wavelength
width units remain m/s and m respectively. Frozen science manifests reference the old platform
code; editing that code would invalidate provenance. This additive entry preserves it. These five
families are registered here, not merged into the old scenario/task homepage.

## 4. Meaning of “verified”

Startup and every catalogue GET verify registered manifest hashes, canonical content seals,
absolute directory identities, exact inventories, output bytes and867 deduplicated source hashes.
Files/directories must be inside this workspace. Symlinks, junctions, unknown families, duplicates
and arbitrary filesystem routes are rejected.

Successful refresh publishes an in-memory original-byte snapshot. Artifact URLs carry its
identity. Figures/downloads return that snapshot, not files reread ad hoc from possibly edited disk.
Every artifact GET deliberately does not rescan all sources. This is snapshot delivery, not a watcher:

1. Until refresh, external disk edits do not alter bytes delivered by existing snapshot links.
2. A failed manual refresh clears the snapshot and makes old artifact requests fail.
3. Repair sources and refresh explicitly; registration edits require an explicit service restart.
4. UI delivery failure clears tables, images and links; language switching cannot restore stale data.

The server binds only127.0.0.1 with exclusive socket ownership, checking Host, Origin and cross-site
request context. POST/PUT/DELETE/PATCH fail; there are no run, prepare or upload endpoints.
Strict content security and `textContent` prevent report text from becoming injected HTML.
This is not public hosting or an authentication service.

`rendered_pending_visual_review` is an immutable sealing-stage status, not current study failure
or a live review result. Historical visual receipts remain separate; this step does not rewrite seals.

## 5. Actual verification and limitations

End-to-end checks followed UI → catalogue → sealed data → response → UI:

- 13 offline backend contracts and1 actual loopback HTTP contract passed (14 total), covering
  same-origin gates, read-only requests, registered-byte delivery and unknown-route rejection.
- 6 frontend software contracts passed: GET-only access, language/report handling, literal text,
  stale-content removal on source/image failure, language switching during pending refresh and
  rejection of untrusted artifact URLs. These fixtures are not physics or live-browser evidence.
- Strict typing passed for4 new Python modules; Ruff passed for5 Python code/test files.
- Actual service delivered all75 files with hashes matching original files and pinned records.
  All75 original report files and the registration were unchanged before/after delivery. The finite
  HTTP audit took6.784 s; it did not replay any scientific study.
- Actual browser navigation selected all5 studies; all15 PNGs loaded with nonzero original
  dimensions. Language switching and the step142 English report reader worked. The actual CSV
  download into local Downloads matched its sealed SHA-256. HTTP success was not substituted
  for browser evidence; original scientific figures were not rerendered or all re-reviewed visually.

The first HTTP fixture failed because the sandbox blocked local connections (10013); it passed
after approved loopback checking. A sandbox-started server was unreachable by the browser, so
an approved loopback-only service was used. No firewall/security settings changed. Initial page
syntax/type issues were repaired before browser acceptance. The inherited Python-location warning
did not prevent successful execution; no packages/environment changes were made. Browser CSV
delivery waited unusually long and was not repeated.

Evidence:

- [HTTP execution receipt](../../reports/m1_research_overview_evidence_20261008_v0.1.0/execution-receipt.json)
- [Catalogue snapshot](../../reports/m1_research_overview_evidence_20261008_v0.1.0/catalog-snapshot.json)
- [Separate browser-review record](../../reports/m1_research_overview_evidence_20261008_v0.1.0/browser-review.json)

![Chinese overview acceptance screenshot](../../reports/m1_research_overview_evidence_20261008_v0.1.0/overview.zh.png)

These checks establish software/delivery behavior, not improved physical accuracy. Research
interpretations remain limited to the six declared source points, saved synthetic observations and
controlled conditions; T is excitation rather than electron temperature. SD/RMSE/costs/center
contrasts are not experimental precision, confidence intervals or model probabilities.

## 6. Overall progress and next step

The working chain now connects an independent local workspace, simulation/inversion closure,
finite batches, noisy robustness, local coupling, center/precision ablations and traceable result
browsing. This is a completed controlled capability, not completion of the entire annual plan.

Next return to research: add the missing source-aligned center0.04 / sigma0.03 weak-constraint
case, using the same48 observations and only48 new fits. Reuse all six saved cases without new
noise. Complete three centers × two precision levels plus an unconstrained reference, allowing
same-precision center contrasts and same-center precision comparisons against an aligned case.
Retain limits/failures, separate objective components and produce bilingual reports. This step is
not yet executed; no improvement or default-precision change is presumed.
