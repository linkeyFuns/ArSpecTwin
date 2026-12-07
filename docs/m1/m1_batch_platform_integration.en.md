# Integrating saved batch simulations into the local platform

Step 137, 2026-10-08. Chinese version: [中文](m1_batch_platform_integration.zh.md).

## 1. Delivered capability

The temperature × velocity-width outputs from step 136 are now registered in the default local
scenario platform: 2 preparable recipes, 5 read-only terminal archives and 1 read-only comparison.
The 3 new archives cover 14,500, 16,500 and 19,000 K, each with source velocity sigmas of 9,000
and 11,500 m/s. The previous step-129 and step-133 outputs remain available.

Purpose: make completed simulations accessible as navigable, comparable and downloadable platform
results. Method: an independent saved-report adapter verifies sealed JSON, hashes and child identity,
serves original bytes, and maps the report's existing relative child links to registered archives.
No scientific kernel, atomic data, instrument, optimizer, seed or scientific output was changed.
Browsing never invokes simulation, sampling, fitting or report rendering.

## 2. Opening and using the result

Current service: [中文平台](http://127.0.0.1:55531/index.zh.html) /
[English platform](http://127.0.0.1:55531/index.en.html). These addresses require the current service.
Start with the top read-only batch comparison. Preparation is not needed to view results.

| Surface | Purpose | Source |
|---|---|---|
| Six-point table | Source temperature/width, exposure, infeasible controls and off estimates | Saved comparison-summary.json |
| Four figure sets | Native spectra, recovery errors, paired costs, temperature response | Sealed PNG/SVG |
| Recovery disclosure | Separate 6 off and 12 noisy matched-velocity endpoints | Saved scalar fit records; no NPZ decoding |
| Paired-cost disclosure | Preserve all 18 signed differences and statuses | Original saved pairs |
| Actual/ceiling disclosure | Distinguish original batch counters from ceilings | Saved terminal batch summary |
| Downloads | Bilingual HTML/Markdown, 4 CSVs, JSON, manifest, PNG/SVG | Original file bytes |
| Five archive cards | Saved parameters, exposures, counters and individual reports | Frozen task inputs/states |

After shutdown, start a fresh session from the project root:

```powershell
.venv/Scripts/python.exe -X utf8 -m workflows.serve_migrated_workspace scenarios --session-directory reports/my_next_batch_view_session
```

Use the printed port; the session directory must not already exist. Add `--language en` if desired.
`Start-ArSpecTwin-Migrated.ps1` uses the same default profile. The older
`Start-ArSpecTwin-Scenarios.ps1` remains a historical v0.1.0 entry, not the new catalogue.
Do not change execution policy or firewall settings to open the platform.

The first restricted-environment service on port 65285 was inaccessible to the browser and was
stopped. Its empty v0.1.0 session remains. The approved loopback-only service uses port 55531 and
a fresh v0.1.1 session, not an automatic resume.

## 3. Interpretation of the displayed science

These are step-136 results, not new step-137 calculations: 6 source points, 18 native 4096-pixel
observations, 36 interior-converged branches and 108 converged starts. Actual iterative forwards:
6,305 / 43,200 ceiling. CPU: 6 generation + 12 preselected endpoints = 18; 12/12 off endpoints
passed declared tolerances. All 6 primary exposures are 0.4 s; all 6 higher-target controls retain
infeasible intervals. Comparison figures use a common 0.1 s reference exposure, not execution exposure.

Velocity-relative scalar errors are multiplied by 100 for percent display only; CSV/SI values stay
unchanged. Constant-wavelength fitted widths have units of m; matched-velocity widths use m/s.
The page's recovery diagnostic focuses on the latter, while all 36 paired-model rows remain in the
all-model CSV and original report.

Excitation temperature is not electron temperature; velocity sigma is not mean flow or directly gas
temperature. There are only two noisy draws per point. Maximum noisy temperature error is about
1,439.8 K, and one of 18 paired differences is negative. Convergence, off precision and positive
cost differences do not guarantee noisy accuracy, model probabilities or confidence intervals.
`not_independently_checked` means noisy endpoints lack an independent CPU check; the off 12/12
denominator must not be extended to them. The temperature-response display mask is not the
1,365-pixel 650–950 nm recovery mask.

## 4. Software construction and boundaries

```mermaid
flowchart TD
    A[Step-136 finite science\n3 tasks, 6 source points] --> B[Sealed JSON, arrays and reports\nNo replay or rewriting]
    B --> C[SavedComparison platform adapter\nInventory, source and child-identity checks]
    D[New v0.1.2 registration\n5 archives + 1 comparison] --> C
    C --> E[GET catalogue\nScalar tables, counters and figure links]
    C --> F[Exact URL allowlist\nOriginal reports and relative child links]
    E --> G[Bilingual interface\nBrowsing science 0, array decodes 0]
    F --> G
    H[Explicit fresh task prepare / run] -. Existing separate interface .-> G
```

Registration: [ar_i_m1_scenario_browser_v0.1.2.yaml](../../configs/platform/ar_i_m1_scenario_browser_v0.1.2.yaml).
Only the mutable local entry profile's scenario path/hash changed. The immutable migration index
and historical v0.1.0/v0.1.1 registrations were not rewritten. The valid comparison is v0.1.1;
the retained step-136 v0.1.0 plotting draft is not registered as a current-source deliverable.

A comparison explicitly binds its manifest hash and three archive keys. Its complete child set must
match terminal archive registrations, and each input identity must match the report's source bindings.
`/saved-reports/…` is not a general directory server: only exact registered URLs and allowlisted files
are admitted. Traversal, unknown files, links/junctions, duplicate identities and drift are rejected.
Finite aliases preserve the original HTML's relative layout without rewriting its bytes.

Refresh is manual, with no polling, retry or resume. Source errors clear stale cards, images and
downloads. Archives/comparisons have no run control; run accepts only this session's prepared tasks.

## 5. Debugging and acceptance

Final coverage passed for 33 focused Python cases. The initial run had 29 passes and 4 failures:
3 were restricted loopback WinError10013 and passed under approved local access; 1 incorrectly
expected ValueError for an existing directory. The correct FileExistsError expectation and nested
overlap rejection now pass. Platform protections were not relaxed. Eleven frontend tests, strict
typing for four code files and Ruff passed.

Software fixtures/stubs check registration, original bytes, denominators, percentages, negative costs,
language switching, no implicit POST, drift clearing, non-executable archives, and path/source limits.
They are not new physical runs. A circular import between the new adapter and batch modules was
fixed by delaying the saved-report inspector import until entry initialization; frozen scientific
batch/report modules were left unchanged. The full scientific validation suite was not replayed.

Actual browser observations confirmed the Chinese six-point table, five archives and all four loaded
figures; English switching and the original English report's table/four loaded figures were checked.
One child-report click subsequently timed out in browser control and is not claimed as completed UI
verification. Original child-relative links are separately checked by GET byte comparisons.

Repeatable finite GET-only delivery check:

```powershell
.venv/Scripts/python.exe -X utf8 -m workflows.check_saved_batch_platform http://127.0.0.1:55531 reports/my_fresh_delivery_check --session-directory reports/m1_batch_platform_session_20261008_v0.1.1
```

The checker accepts only explicit loopback HTTP, rejects redirects, compares 18 comparison files
and six bilingual child-report links with original bytes, and records before/after scientific batch,
comparison and old-archive state hashes. A fresh output directory is required. The local Python
location warning remains in restricted checks; successful exits do not imply environment changes.

Actual delivery passed: 18 comparison files + 3 Chinese/3 English child reports = 24 original-byte
transfers. All 104 initially enumerated bindings stayed unchanged (82 batch files, 18 comparison
files, 2 old archive states, registration and session input). This checks the enumerated files,
not a separate comprehensive audit of the entire project directory. Session runs/records remain
empty; scientific calls, array decodes and rerenders are zero. Evidence:
[delivery-receipt.json](../../reports/m1_batch_platform_evidence_20261008_v0.1.0/delivery-receipt.json).
The immutable migration index and old v0.1.1 configuration still match their previous hashes.
The older service on 58784 was closed; saved results and session files were not deleted.

## 6. Overall progress and next work

Mainline: independent current workspace → single-scenario forward/recovery loop → actual finite
temperature/width batch → saved comparisons → unified read-only platform. This is not completion
of the entire research programme.

Next: finite noisy-recovery robustness. Keep source points and instrument fixed, declare repeat counts,
seeds and budgets for independent new tasks, increase bounded noisy repeats, and summarize temperature/
width bias, dispersion and paired-cost sign-change frequency. Seal new results separately; do not
rerun the three existing children or interpret their two draws as statistical confidence. Experimental
data remains an independently modular future input, not a prerequisite for this simulated work.
