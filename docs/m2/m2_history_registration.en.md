# Generate a fresh history registry

[中文](m2_history_registration.zh.md) · 2026-10-25 · T1–T3complete.

Provide explicit ID,saved-result directory and label;the command verifies completed state/output inventory/sources and writes relative paths/original manifest contentSHAs.No simulation/retrieval/live-config change.

From project root:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.build_m2_history_registry configs/my_history.json --entry saved-result reports/completed-result "My saved result"
```

Each repeatable --entry accepts ID,DIRECTORY,LABEL.Quote spaces.Results stay inside project reports;output must be a new.json under an existing configs directory.Existing files always reject,no merge/overwrite.Invalid/duplicate IDs,incomplete/drifted sources and unsafe paths exit nonzero.No scan/discovery/automatic resume.

API:`arspectwin.platform.m2_history_registration.build_registry(output, entries)`,entries=(ID,Path,label)sequences.Verify all inputs,exclusively create output,then recheck sources.If post-write concurrent drift is detected,report failure and retain output for inspection;consumer will reject invalid sources.File existence is not success.

Actual[new registry](../../configs/m2_retrieval_history_generated_20261025_v0.1.0.json)contains first-run/current-run.FileSHA`sha256:f3ab768a5e49445d22f23fc6b80d3b9f6231259d3249f16021ead59162c01740`;entries preserve original result contentSHAs,no resigning.Original SavedRetrievalHistory reads both entries and identities.313old protected records/live registry unchanged,zero newfits/physics,no service restart.[Exact CLI/verification](../../reports/m2_history_registration_evidence_20261025_v0.1.0/verification.json).Root runpy exercise_generator.py invocation exited0;file/receipt exist,do not rerun to overwrite.

Root test with existing .venv-engineering-20261023/Scripts/python.exe -B -X utf8:

```text
-m pytest tests/test_m2_history_registration.py -q --tb=short --basetemp .pytest-m2-history-registration-20261025 -o cache_dir=.pytest-demo-cache-20261024
```

10passed/22.06s.Covers consumer roundtrip,relative paths/input immutability,forbidden fitting,overwrite/location/suffix/duplicate/empty/badID/incomplete/drift,and post-write drift retaining output without success.Ruff/format3files and mypy2implementation modules pass;support script Ruff pass.No fullsuite/CI/installed/cross-platform checks.Earlier S tests were not rerun this turn.

To adopt a new registry,verify current service identity/idle,normal stop,then explicitly start serve_m2_history_platform with fresh session and --registry.This turn validates readability only,no hot update/restart;live history still uses original registry.

Self-review:metadata only,original science/consumer interfaces preserved,bounded fresh output,source checks before/after,stdlib relative paths,no false success.No new scientific/quality gates or commit/push.

Next:research coverage/gap review.Original plan/todo T4/T5 checkboxes are stale;progress/reports already record32settings/11,712records/96statistics completed.Do not repeat computation from stale checkboxes.Map actual physical modules/sources and propose the next scientific extension.RecommendSol high.

Existing automation-4 updated with S/Tcomplete/nextread-only coverage review,preserving thread,ACTIVE and hourly Beijing23:00–08:00 schedule.Future actual wake unverified,no duplicate automation.[Delivery receipt](../../reports/m2_history_registration_evidence_20261025_v0.1.0/delivery.json).
