# Simulation-task retrieval: usage and acceptance

[中文](m2_retrieval_platform.zh.md) · 2026-10-25 · R1–R3 complete.

New modules:`m2_retrieval_jobs.py`,`m2_retrieval_assets.py`,`m2_retrieval_runtime.py`,workflow`serve_m2_retrieval_platform.py`.Frozen production/scientific files unchanged;one old HTTP rejection test omits unread body.Real unified service,bilingual browser and HTTP downloads verified.The first run exposed a stale task-option label;two JS lines synchronize it with polled status.The original source/result are retained and corrected session v0.1.1 is independent.

Live:[Chinese retrieval](http://127.0.0.1:8770/retrieval/index.zh.html) · [English](http://127.0.0.1:8770/retrieval/index.en.html).Session`reports/m2_retrieval_platform_check_20261025_v0.1.1`,exec11684 retained.OldH and firstR stopped normally;firstR process exit0,artifacts retained.

Queue accepts only `{"source_id":"saved-1"}` or current-session completed simulation IDs.saved-1 registers job-5591806c90634336/result.No arbitrary paths.Source/fixed spectrum contract checks precede the original Q CLI subprocess;input identity,result SHA,sources/output/state must match before completion.One serial task,durable failure/no automatic retry,ten allowlisted downloads,no traversal.Both saved/current completed sources have successful software fixtures.

GET `/api/retrieval/catalog`,GET `/api/retrieval/jobs/{id}`,GET `/api/retrieval/jobs/{id}/artifacts/{name}`;POST `/api/retrieval/jobs`requires localHost/Origin and `X-ArSpec-Retrieval` capability,JSON up to16384bytes.Retrieval blocks other platform writes/stop while busy;other platform work/stopping blocks submission.

Bilingual `/retrieval/index.zh.html` and `.en.html` show source selection,async state,SI parameters,per-Te minimum rawSSE,residuals/downloads.Home and simulation page navigation added.Dynamic values use textContent.Preserve finite-library/discrete-Te/density-beta compensation warnings,reuse styles,no external dependencies.Desktop bilingual output,automatic completed label and both exposure plots verified;mobile and console diagnostics unverified.

## Usage

1. Open retrieval from the simulation page or direct links above.
2. Select a completed task.`saved-1`is the registered two-exposure example.Current-session completed simulations are also selectable;this branch has software fixture verification,no extra real forward was generated for testing.
3. Click Run retrieval;completion updates automatically without manual refresh.
4. Inspect SI parameters,five-Te minima,count fits/standardized residuals and ten artifact downloads.All ten have actual HTTP byte checks.

Corrected task`retrieval-3cb8dbda32174a3b`:internal retrieval5.457s,1080templates,366measurements/183pixels.TopTe3eV,ne1e16m^-3,betas0.01/1,SSE252.2343111910213.All scores/arrays match Q.Syntheticne2e16 and secondbeta0.1 are not recovered;no unique-recovery/experimental precision claim.The5.457s excludes queue/provenance/page overhead.Corrected startup took about141s(state timestamps140.758s)from preparing to running while checking inherited sources;this is startup overhead,not retrieval computation.

![Actual page with fitted spectra and residuals](../../reports/m2_retrieval_platform_evidence_20261025_v0.1.0/corrected.residuals.zh.png)

Commands ran at project root,prefix `& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8`:

- `-m pytest tests/test_m2_retrieval_jobs.py tests/test_m2_retrieval_runtime.py tests/test_m2_platform.py tests/test_m2_demo_observations.py -q --tb=short --basetemp .pytest-m2-retrieval-ui-final-20261025 -o cache_dir=.pytest-demo-cache-20261024`:45passed/73.03s.
- `-m mypy src/arspectwin/platform/m2_retrieval_jobs.py src/arspectwin/platform/m2_retrieval_assets.py src/arspectwin/platform/m2_retrieval_runtime.py workflows/serve_m2_retrieval_platform.py`:4modules pass.
- Targeted Ruff check --fix and format:above4modules,two new tests,test_m2_platform.py;diagnostics cleared,7files formatted.This turn also passed7-file format --check.
- After JS fix:`-m pytest tests/test_m2_retrieval_runtime.py -q --tb=short --basetemp .pytest-m2-retrieval-ui-label-20261025 -o cache_dir=.pytest-demo-cache-20261024`:13passed/20.41s.Modified asset Ruff/format --check/mypy pass.The earlier45tests were not newly rerun or summed into58new tests.

Coverage:202/status/download,405readonly,403auth,409bad inputs/drift/busy/stop,unknown jobs/traversal,contract mismatch,durable failures,wrong result identity and original observation adapter.Fixtures run no science.First10queue failures were fixture source-parent/output overlap;fixed layout gave10passes.Firstcombined43passed/1failed was old Windows10053 during pre-body rejection;header-stage testing retains explicit409,valid full-body202 remains.NewJS self-review corrected async selected-job changes and refreshed globalbusy state;real browser still pending.

The previous slice stopped on unavailable quota query.This turn confirmed availability at21% five-hour usage.No reset-credit redemption/purchase.No commit/push.Fullsuite/CI/installed package not run.

## Real verification and provenance

First browser submission:6.247s,revealed stale queued option despite completed details.Saved AX/screenshot,original UI bytes/full result,then normal stop,two-line fix and new v0.1.1.Second submission verifies changed automatic display only;it is not purposeless replay.Total2160template fits across two versions,zero newCR/full forward/rate averages/noise.

`http.json`verified298original protected records.`source_change.json`identifies the only intentional change and retained original UI.`http.corrected.json`checks297unchanged original records plus old/newUI identities,total299;8pages/scripts200,10downloads equal their own on-disk bytes,403/405/409rejections,one explicit retrieval per session and zero new simulation jobs.Arrays,all candidate/temperature CSV and parameters.json match Q;timing/provenance metadata are not forced identical.Result manifest279sources/9outputs verifies;4new implementation files are session-bound.

Run verifier from project root to keep workflows importable:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -c "import runpy,sys; sys.argv=['verify_http.py','--session','reports/m2_retrieval_platform_check_20261025_v0.1.1','--receipt','http.corrected.json','--protected','protected.corrected.json']; runpy.run_path('reports/m2_retrieval_platform_evidence_20261025_v0.1.0/verify_http.py',run_name='__main__')"
```

Already executed/exit0;receipt exists,do not repeat.Script harness initially needed project-root invocation and list-JSON parsing fixes,no business/scientific algorithm change.A browser scroll locator became detached;fresh state/coordinate scrolling recovered without computation changes.[HTTP](../../reports/m2_retrieval_platform_evidence_20261025_v0.1.0/http.corrected.json) · [Browser](../../reports/m2_retrieval_platform_evidence_20261025_v0.1.0/browser.json) · [Source change](../../reports/m2_retrieval_platform_evidence_20261025_v0.1.0/source_change.json).

## Startup and next work

Actual command:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.serve_m2_retrieval_platform reports/m2_archive_compatibility_20261024_v0.1.0 reports/m2_retrieval_platform_check_20261025_v0.1.1
```

Already running;do not rerun into this directory.Before replacement verify live/api/meta exact output_directory/idle,then normal stop and fresh version;no force kill/unknown port adoption.Corrected service is retained for viewing,its real shutdown not repeated;H/firstR shutdowns have actual evidence.

Remaining product limitation:task lists are process-local;files survive but this page cannot yet reopen previous-session retrievals.Next recommendation:read-only saved retrieval history,so opening results does not require fitting again.Recommended Sol high.No new quality/scientific gates.

Existing automation-4 now records Rcomplete/current session/Sread-only history,with original thread,ACTIVE state and hourly Beijing23:00–08:00 schedule preserved.Future actual wakes unverified.[Delivery receipt](../../reports/m2_retrieval_platform_evidence_20261025_v0.1.0/delivery.json).Older checkpoint.json/continuation.json are historical,not current incomplete status.
