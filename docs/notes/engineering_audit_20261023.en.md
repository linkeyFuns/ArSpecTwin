# ArSpecTwin engineering audit and first remediation

2026-10-23. [中文](engineering_audit_20261023.zh.md) ·
[Separate plan](../../tasks/engineering_audit_20261023.en.md) ·
[Machine evidence](../../reports/engineering_audit_20261023_v0.1.0/execution-receipt.json).

## Conclusion and scope

The project is a traceable research forward-model prototype, not yet a reproducibly
buildable, release-ready engineering baseline. The main problems are not too few tests:
they concern missing Git history, an incomplete environment, serialization-sensitive
replay, and routine checks mixed with frozen artifacts and local data.

This slice repairs CI event declaration, Git test-output hygiene, and the Windows
header-rejection test client. No production physics, scientific artifacts, hashes or
numerical limits changed; no new formal research computation batch was run.

The audit examined 313 source files, 123 workflows, configuration and test evidence;
there are now 252 test files. AST checks found no bare `except` or imports from
`workflows` into `src`. This is not exhaustive line-by-line review, a vulnerability
scan, clean-checkout testing or
multi-platform certification.

The previous process session is unavailable, but its complete JUnit file records:

| Metric | Actual |
|---|---:|
| Collected | 2293 |
| Passed | 2262 |
| Failures | 30 |
| Setup errors | 1 |
| Skipped | 0 |
| XML time | 4666.094 s, about 77.8 minutes |

Source: `reports/m2_temperature_rates_evidence_20261022_v0.1.0/project-suite.xml`.
Collection preceded T3 tests and development continued in the same directory during the
run. This is not stable current-source acceptance. The 78-minute suite was not rerun;
its unavailable process exit code is not invented.

## Findings

| ID / priority | Observed fact | Impact and action |
|---|---|---|
| E01/P1 | CI key `'True'` instead of `on` | Invalid trigger declaration; repaired with regression coverage |
| E02/P1 | No commits, zero tracked files | No commit baseline/diff/revert; no unauthorized add/commit/push |
| E03/P1 | pytest 8.4.2 imports without distribution metadata; setuptools/wheel modules absent | pip check/build fail; confirm a new isolated environment rather than overwrite the existing venv |
| E04/P1 | Report iterates metrics insertion order rather than fixed splits | JSON reordering breaks replay; one baseline's bilingual text matches exactly after fixed ordering; frozen source unchanged |
| E05/P1 | Old protocol bytes differ from the declared hash, not a CRLF issue | Rejection is correct; trace migration and create reviewed new versions, never re-sign old hashes |
| E06/P1 | Cross-batch context mismatch blocks 9 tests | Field-level cause unresolved; do not assert equivalent physics or bypass context checks |
| E07/P1 | Source edits overlapped the whole suite; package implementation drift observed | Evidence risk; native bridge passes 10/10 with stable source, not proof of every original failure's cause |
| E08/P2 | Windows invalid-POST test independently fails with WinError 10053 | Header rejection with an unread body obscures the HTTP response; client fixture repaired, server unchanged |
| E09/P2 | 863 Ruff diagnostics: 802 reports, 60 migrations, 1 workflow | Archives/fuzz fixtures are mixed into lint; no blanket formatting or false pass by exclusion |
| E10/P2 | CLI has 4285 lines; two other modules have 1104/1012 | Maintenance risk; incremental responsibility extraction, no newly imposed 1000-line gate |
| E11/P2 | Dependency ranges only, no lock; Ruff py311 vs minimum Python 3.12 | Reproduction/toolchain policy unresolved; no automatic locking, upgrades or rule changes |
| E12/P2 | At least 33 test files directly reference reports; some require undistributed raw inputs | Local and clean-CI behavior differ; propose explicit software/source-integration layers, not silent skips |

Priorities are triage labels, not new gates or vulnerability scores.

The 31 old anomalies group into 14 report mismatches, 5 protocol mismatches, 9 cross-batch
context mismatches, 1 package-source failure plus 1 setup error, and 1 HTTP connection
failure. Only the examined baseline's order defect was proven exactly; the 14 dependent
paths were not independently replayed. Protocol byte mismatch is verified, not fully traced.

JSON objects are unordered collections; report order should follow the fixed `SPLITS`,
not member insertion order. [RFC 8259](https://www.rfc-editor.org/info/rfc8259/).
Changing the frozen algorithm changes its byte identity, so this slice diagnoses
without directly editing `m1_ridge.py` or old manifests.

## Applied remediation

### CI

Only `'True'` became `'on'`. push/pull_request, Python 3.12/3.13, and all four installation/
Ruff/mypy/pytest commands remain unchanged; no failure suppression or test filters.
GitHub defines event triggers with `on`. [Official syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#on).
Quoting avoids YAML 1.1 boolean conversion. Remote Actions and branch protection are unverified.

### Git temporary-output hygiene

Root patterns `/.pytest-*/` and `/.pytest_tmp*/` cover stage/step/response outputs. None
of the 105 initial temporary directories were deleted or moved. reports/migrations were
not newly excluded. Git ignore affects Ruff discovery, so before/after diagnostic
identities were compared: all 863 path/rule/line/column records match exactly. No
research-code checks, test selection or Ruff rules were reduced.

### Header-rejection fixture

The server rejects origin/capability/content-type/transfer-encoding/length at headers,
before reading body bytes. The original test also sent a body; closing with unread data
can abort the Windows connection and hide the HTTP rejection. The test now sends only
headers for early rejection, requires 403/409, and fails if `submit` is reached. Valid
JSON still sends the full body and requires 202. Connection aborts are not accepted as
success; production authentication/limits are unchanged. This does not promise different server
behavior for arbitrary malicious bodies or repair that raw transport boundary.

## Verification

Commands run at project root with `.venv/Scripts/python.exe`:

```powershell
.\.venv\Scripts\python.exe -B -X utf8 -m pytest tests/test_m1_exposure_browser.py tests/test_engineering_configuration.py -q --tb=short --junitxml=reports/engineering_audit_20261023_v0.1.0/remediation-tests.xml --basetemp .pytest-engineering-fixed-20261023
.\.venv\Scripts\python.exe -B -X utf8 -m ruff check tests/test_engineering_configuration.py tests/test_m1_exposure_browser.py
.\.venv\Scripts\python.exe -B -X utf8 -m ruff format --check tests/test_engineering_configuration.py tests/test_m1_exposure_browser.py
.\.venv\Scripts\python.exe -B -X utf8 -m mypy src
.\.venv\Scripts\python.exe -B -X utf8 -m ruff check . --output-format=json --output-file reports/engineering_audit_20261023_v0.1.0/project-ruff-final.json
```

19 related tests pass in 15.75 s, including 15 existing browser cases and 4 new configuration
cases. Only test formatting followed; behavior was unchanged. All 4 configuration cases
and the independent HTTP case were observed failing before repair. Changed-test Ruff/
format and 313-source mypy pass. Whole-tree Ruff exits 1 with 863 diagnostics unchanged.
The native bridge's 10 passes are an isolated reproduction, not all source-drift failures fixed.
No new whole-suite/coverage run or unrelated physical simulation.

pip check exits 1 because pytest metadata is absent. Initial wheel diagnosis was blocked
by platform temporary-directory permissions. After platform approval, an offline retry
without dependency installation fails with `Cannot import setuptools.build_meta`.
Packaging is not passing. No pip upgrade, dependency reinstall, permission workaround,
automatic cleanup or wheel publication occurred.

355 protected hashes remain unchanged; T3's 158 source bindings/eight outputs validate;
six T3 delivery hashes match. This protects scientific results, not whole-project acceptance.

## Proposals requiring confirmation

Recommended order: new isolated environment/reproducible installation -> versioned report/
migration replay repair -> test layers -> common artifact utilities/CLI extraction -> T4.
The original research plan is not overwritten or canceled.

| Proposal | Intended change | Status |
|---|---|---|
| G1 | Separate active-code lint from frozen-archive integrity; retain 863 diagnostics | Unapproved; CI commands/rules unchanged |
| G2 | Explicit portable-software and source-integration jobs, both reported; no silent skips | Unapproved; no new markers/default selection changes |
| G3 | Source fingerprint before/after the whole suite; invalidate changed runs, no automatic rerun | Unapproved; no new gate |

Confirm versions and sources before creating a new environment; do not overwrite `.venv`.
An initial Git commit requires separate user authorization. No add/commit/push, data deletion
or historical cleanup was performed.
