# Unified platform: parallel source-check entry

[中文](m2_parallel_source_checks.zh.md) · [Historical compatibility](m2_archive_compatibility.en.md)

This entry retains F2b-G1 and uses at most8parallel workers for compatibility, registry and
platform-metadata source checks. Every record still calls original `check_sources([record])`,
including link and full-file SHA-256 checks. Each request checks again, with no reuse based on
timestamps, sizes or earlier passing requests. Results are consumed in input order, retaining
the first failing record in that order. The pool closes at the end of each invocation.

## Use

From the project root, with a new session directory:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.serve_m2_parallel_platform reports/m2_archive_compatibility_20261024_v0.1.0 reports/my_new_parallel_session
```

The existing verified compatibility inventory is reused; the new runtime/workflow are separately
bound in the new session. Frozen sources, compatibility inventory and original
`Start-ArSpecTwin-M2-Unified.ps1` remain unchanged for serial reproduction.
Physical models, M2 forms, downloads and ports are unchanged. Wait for the console URL on8770;
normal stop works as before. Original serial work remains during initial indexing/startup;
no startup speedup is claimed.

## Measurements and scope

For the same957source records:serial5.8259s,parallel calls of the same original checker2.1097s.
This is one function-level run with uncontrolled filesystem caches, not a universal page speedup.
[Raw measurement](../../reports/m2_source_check_profile_20261024_v0.1.0/timing.json).

Existing layered checks remain. Only independent file checks are scheduled differently.
Some inherited internal M2 routes still perform serial checks, so benefits vary by endpoint.
No new performance threshold or weaker provenance/request admission standard was introduced.

Tests cover original checks for every record,same-length tampering with restoredmtime,missing
files,first-failure ordering,original link rejection and realHTTP drift rejection/unauthorized403.
Runtime changes are confined to new module/workflow/tests;frozen artifacts are untouched.

Actual project-root test command:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_m2_parallel_runtime.py tests/test_m2_archive_compatibility.py tests/test_m2_platform.py -q --tb=short --basetemp .pytest-m2-parallel-final-20261024 -o cache_dir=.pytest-demo-cache-20261024
```

23passed in25.96s;Ruff/format3files,mypy2new modules passed.
Real HTTP/shutdown evidence is in the [evidence directory](../../reports/m2_parallel_platform_evidence_20261024_v0.1.0);
use its saved results for the exact conclusion. No scientific replay or expanded compatibility
for4legacy entries. Fullsuite,CI and installation checks were not run.

## Actual HTTP observations

Same3-worker concurrent-read pattern as the previous run;one request per endpoint,uncontrolled
filesystem caches/background load.

| Endpoint | Previous serial version/s | Parallel version/s |
|---|---:|---:|
| Platform metadata | 18.465 | 11.069 |
| Archive catalog | 6.065 | 4.367 |
| Diagnostic CSV download | 12.021 | 9.913 |
| M2 job catalog | 13.731 | 14.666 |

The first three observed shorter times;M2catalog did not improve.No universal speedup claim.
Home returned200 with navigation/provenance notice;download bytes match,badOrigin403/invalidTe409,
jobs remain0.Archive14entries/4blocked.New runtime/workflow session bindings independently checked.
The test session stopped normally:HTTP200,exit0,stopped/three ports released.
No browserLCP or new visual interaction check in this slice;HTTP time is not complete browser load time.
