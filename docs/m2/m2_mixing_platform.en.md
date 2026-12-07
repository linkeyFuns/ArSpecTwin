# Saved4s-mixing views: I1–I3 platform integration

2026-10-27. [中文版](m2_mixing_platform.zh.md). Follows the [H2/H3 findings](m2_mixing_perturbation_results.en.md). I1reader,I2views/routes and I3full-session HTTP/actual browser acceptance are complete.The local service is left running.

## Use and scope

New-session [Chinese entry](http://127.0.0.1:8770/mixing/index.zh.html)/[English](http://127.0.0.1:8770/mixing/index.en.html),while the local service runs.The previous mechanism page links to controlled mixing;the new view returns to mechanisms/home.Home entry count is unchanged.

1. Choose zero_onset/clipped_table.Language changes preserve the current policy.
2. Read three-lineTe=2.5 integral responses and finite secants.Six-pair/donor-three scopes remain separate;wavelengths retain four decimals.
3. Compare same-alpha2.25/2.75 raw SSE,linear deltaSSE and preference.Line/pixel tables and fixed/profiled rows remain separate.
4. Jump to saved spectra/profiled-only figures.The original combined ordering overview is collapsed,with its scale-compression limitation explained.
5. Expand versions for20 registered exports:H2manifest/summary/request,all12H3 outputs plus manifest,two independent verification records,and the separate profiled PNG/SVG.All24 raw computation cases remain in the local H2 directory;this view does not add every per-case download.

Existing mechanism typography,navy/gray-white palette and tables are reused.Wide tables scroll;captions/column headers,alternate image text,skip and section links are provided.No new browser script/dependency.

## Scientific interpretation

This reads saved results.Fixed ne/beta/query/candidates and restricted-model limitations appear at the top.Multipliers/secants are not real uncertainty,exact derivatives or significance.Preference is not identification accuracy.Known dark stays fixed under brightness scaling;SSE is not added across domains.

Saved figures include both policies/two scopes.Policy navigation selects numeric tables and does not relabel the entire image as a single policy.The650–1100nm window is the existing red/NIR example;unreviewed inputs,coverage and closure limits remain.No H2/H3 outputs or statistics are recomputed.

## Implementation and protection

| New file | Purpose |
|---|---|
| `src/arspectwin/platform/m2_saved_mixing.py` | Fixed H2/H3 identities/verification hashes,full source/output admission,selected tables and deep-copy views |
| `src/arspectwin/platform/m2_mixing_assets.py` | Existing CSS/tables,escaped bilingual HTML,navigation and image/export links |
| `src/arspectwin/platform/m2_mixing_runtime.py` | Read-only routes on a new mechanism runtime;response-layer link on old mechanism pages |
| `workflows/serve_m2_mixing_platform.py` | New-session CLI |
| `tests/test_m2_mixing_platform.py` | Drift/copy isolation,bilingual escaping,actual loopback HTTP,delegation/rejections |

460 source records bind full H2/H3 inventories,not just20 exports.Independent verification must bind the exact manifest.Supplement images require registered hashes and the verification directory.Reads accept registered tokens only.Existing Host/Origin/Sec-Fetch-Site checks remain:403bad origins,404unknown pages,405writes,409unregistered files/drift.Legacy routes delegate;frozen mechanism/physics source unchanged.

Dynamic handlers retain the existing local `# type: ignore[misc]` pattern.No new global ignores/gates.Exclusive bindings/new session directory,no unknown-process stops,automation recreation or commit/push.

## Evidence and actual commands

Project-root prefix:`& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8`.

```text
-m pytest tests/test_m2_mixing_platform.py -q --tb=short --basetemp .pytest-mixing-platform-final-20261027 -o cache_dir=.pytest-demo-cache-20261024
-m workflows.serve_m2_mixing_platform reports/m2_archive_compatibility_20261024_v0.1.0 reports/m2_mixing_platform_session_20261027_v0.1.0
reports/m2_mixing_platform_evidence_20261027_v0.1.0/verify_http.py
```

I1/I2:11final tests passed11.87s,five-file Ruff/format,four-source mypy pass(existing `MYPYPATH=src`/`--follow-imports=silent --explicit-package-bases`).Initial missing-module RED;string-to-Path supplement bug fixed and six reader tests passed.Long-string/format issues corrected.Final image-HTML edit only split equivalent literals;behavior tests not repeated.H numeric tests not replayed.

[Preflight](../../reports/m2_mixing_platform_evidence_20261027_v0.1.0/preflight.json) records free8770/8771/8772,460sources/new-source pins.No old service stopped.The [in-memory mutation](../../reports/m2_mixing_platform_evidence_20261027_v0.1.0/mutation.json) removes the GET guard and produces the expected failing HTTP regression;production bytes unchanged,separate from11normal passes.

I3:[actual HTTP evidence](../../reports/m2_mixing_platform_evidence_20261027_v0.1.0/http.json) passes13pages,20byte-identical downloads,10rejections,zero new jobs and460sources/new-source checks.Incremental per-request status/size/time/hash records are retained.The `runtime` envelope binds the exact new session;no stop token saved.The verifier exited successfully,without science replay.

[Browser evidence](../../reports/m2_mixing_platform_evidence_20261027_v0.1.0/browser.json) covers actual policy switching,English preserving clipped_table,Chinese return,figure-anchor display and expanded20-export directory,with AX text/screenshots.The hidden Webview initially timed out;the same browser's visible panel worked.A missing variable binding was recovered through the created tab ID,no browser switch/service stop.The initial capture showed the figure area;separate `page.zh` captures the delivered header,without modifying original captures.

![Actual Chinese header](../../reports/m2_mixing_platform_evidence_20261027_v0.1.0/page.zh.jpg)

![Spectrum in the actual page](../../reports/m2_mixing_platform_evidence_20261027_v0.1.0/figures.zh.jpg)

## Limits and next step

Saved-only,no new CR/forward/fitting work.Session reservation to readiness took137.75s,excluding earlier admission.Latency remains;checks were not disabled/cached away.Full suite/CI,mobile viewport,complete keyboard/screenreader audit,console logs and visual inspection of the expanded original overview were not run.This does not establish acceptance across all devices/accessibility scenarios.

I1–I3 scope complete,with working pages.Next proposal returns to research:consolidate known coverage/model applicability for the next decision,without new scans/gates.That separate work was not started here.Recommended model:Sol high reasoning.
