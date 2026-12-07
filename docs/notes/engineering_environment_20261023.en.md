# Isolated development environment and installation boundary

2026-10-23, stage 170. [中文](engineering_environment_20261023.zh.md).

## Outcome

Created `.venv-engineering-20261023` without replacing the original `.venv`, restoring pytest
metadata and the build backend. The environment is back in editable mode. Wheel resource
layout now supplies the frozen checkout-relative resources needed by the exposure browser;
all 72 focused installed-wheel cases pass. Mypy passes on 313 sources. R1 is complete for
this Windows/Python target. Stages 166–168 then added deterministic rendering and versioned replay
for pixel-ridge, summary-ridge, and branch-ablation. R2 is complete for replaying the frozen saved
artifacts. Stage 170 also verified the current module in a regular wheel install with 31 focused
tests passing; the whole-project and cross-platform checks remain unverified.

## Versions and installation

The interpreter is the same Python 3.13.15. Preserve NumPy 2.5.3, SciPy 1.18.1,
Matplotlib 3.11.1, Pydantic 2.13.5 and other identifiable versions. Restore pytest 8.4.2,
the version previously importable without metadata. Add the already-declared build tools:
setuptools 84.2.1 and wheel 0.48.0; pip is 25.3. No project dependency ranges changed.

The [constraint snapshot](../../reports/engineering_environment_20261023_v0.1.0/constraints.txt)
is local to Windows/Python 3.13, not a portable lockfile. Build-tool versions were recorded
after resolution. Explicit official PyPI installation reports preserve download URLs and
archive SHA256 values. The old environment and default launchers were not switched.

ensurepip initially failed on sandbox temporary-directory permissions. A platform-approved
retry succeeded. Installation, offline wheel building and editable installation also used
platform approval; no system permission changes, publication or Git push occurred.

## Evidence

| Check | Result | Limit |
|---|---|---|
| New-environment pip check | Pass | Metadata/dependencies are consistent |
| Regular wheel build and installed CLI --help | Pass | Not certification of all installed functionality |
| Initial installed-wheel tests | 57 pass, 1 failure, 14 setup errors, 0 skips | Original failure XML retained |
| First driver-layout attempt, browser tests | 8 pass, 7 fail | Revealed a second frozen source-tree dependency |
| Second installed-wheel browser tests | 15 pass in 23.31 s | Driver, pinned module source and workflow are present |
| Second installed-wheel focused regression group | 72 pass in 34.26 s; no failures/errors/skips | Installed under a separate `--prefix` tree |
| Existing editable-mode 72 tests | All pass in 26.81 s | Historical editable run remains separately recorded |
| mypy src | 313 source files pass | Static, not runtime verification |
| Two engineering configuration/HTTP test files, Ruff | Pass | No whole-tree lint rerun |
| Wheel and initial installed Python source | All 313 files match workspace bytes | Does not prove byte-reproducible wheel archives |

Commands run from the project root. Exact commands and exit codes are in the
[machine receipt](../../reports/engineering_environment_20261023_v0.1.0/execution-receipt.json).
The two XML files are `installed-tests.xml` and `editable-tests.xml` in that directory.
Use the new interpreter directly; activation is unnecessary:

```powershell
.\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pip check
.\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m mypy src
.\\.venv-engineering-20261023\\Scripts\\arspec.exe --help
```

## Installation layout diagnosis and repair

At `src/arspectwin/platform/m1_exposure_browser.py:99`, the provenance binding resolves
`Path(__file__).resolve().parents[3] / "workflows/serve_exposure_browser.py"`.
It points at the project root in a checkout, but at the environment's `Lib/workflows`
after normal installation. Browser initialization consequently raises FileNotFoundError.
The planned-job module also binds `src/arspectwin/simulate/m1_exposure_job_bundle.py` and
`workflows/planned_exposure_jobs.py` relative to `parents[3]`. The first packaging-only
attempt fixed browser initialization and exposed these two additional missing resources.

The final change is packaging-only in `pyproject.toml`: ship those original files under the
matching Windows `Lib/...` paths and Python 3.12/3.13 Unix `lib/pythonX.Y/...` paths. The wheel
contains all nine layout members, and the frozen browser module hash stayed
`05fde062084759ed67c69cc8ec09a47fe9e0b4a9239bb584ac1d568f374afbae`. No Python modules,
provenance pins, historical manifests, or research outputs were changed; no links or skips
were introduced.

For reconstruction, create a same-version Python environment, install pip/setuptools/wheel
under the constraint snapshot, then install `-e ".[dev]"` with `--no-build-isolation -c`
and explicit `https://pypi.org/simple`. Only the current Windows/Python combination was tested.

R1 environment, build, CLI and installed-runtime substeps are complete for this Windows/Python
3.13 target. R2's first slice fixes report order across all three families. Pixel-ridge now has an
independent v2 replay sidecar; the summary/branch parent chains still need new-version integration.
Old protocol hash drift is separate and must not be repaired by re-signing frozen manifests.

## R2 first slice: explicit report ordering

The frozen consumers show that v1 pixel-ridge and summary-ridge render bilingual reports by
iterating `metrics.items()`, while branch ablation iterates `arms.items()` for model order.
Canonical JSON serialization sorts object keys, which differs from the insertion order used when
the old reports were first generated. Existing summary and branch replay therefore fails upstream
at the pixel-ridge report byte comparison with `ValueError("learning report mismatch")`; this is
not a source or array-integrity failure. Since v1 modules are pinned by source records, this slice
does not alter old modules, source records, parent manifests, or saved reports.

Added `src/arspectwin/learn/m1_ordered_reports_v2.py` as a versioned adapter that explicitly orders
`metrics` or configuration-defined `arms` before calling the frozen renderers. Thirteen regressions
cover stability under reversed JSON key order, declared split/arm order, missing-entry rejection,
visible score changes, and exact byte reproduction of the six saved bilingual reports. Results:
13 passed; focused Ruff and single-file mypy passed. See the
[R2 JUnit evidence](../../reports/engineering_environment_20261023_v0.1.0/r2-ordered-reports-v2-final.xml).

The renderer was subsequently connected to an isolated baseline replay sidecar,
`m1-ridge-replay-v2.manifest.json`. It records the replay schema/order, renderer source SHA256,
parent artifact name and exact v1 parent-manifest SHA256, plus the two bilingual report hashes.
Before creation or validation, the parent run is copied to a temporary directory; only the copy's
metric order, two reports, and corresponding output hashes are normalized before calling the
unchanged `validate_m1_ridge`. The original run is never written. The sidecar is created only after
that frozen validator succeeds.

Nineteen focused regressions pass (see the
[R2 ridge JUnit report](../../reports/engineering_environment_20261023_v0.1.0/r2-ridge-replay-v2-final.xml)).
They cover successful create/replay with unchanged parent-file hashes; parent-manifest, sidecar
report and renderer-identity tampering; altered learning-config bytes under the old source pin; and
a changed finite prediction value whose parent output hash was recalculated, still rejected by
the v1 numerical replay. A mutation check temporarily removed renderer-SHA verification and made
its rejection test fail as expected; the guard was restored and the full focused suite passed.
Ruff, format check, single-file mypy and pip check pass. An initial tamper fixture selected a NaN,
which the existing replay intentionally allows; it was corrected to mutate the first finite value,
without changing the validator tolerance.

## R2 third slice: summary-ridge replay across both parent manifests

Added `m1-summary-ridge-replay-v2.manifest.json`, binding the summary parent manifest, its
referenced pixel-ridge baseline manifest, adapter source SHA256, fixed split order, and both
bilingual report hashes. Validation checks the summary source records against the paths derived
from its configuration and checks the baseline identity before replay. It then copies the config,
dataset, baseline, and summary artifact into an isolated temporary project mirror, normalizes only
the mirrored metrics/reports/output hashes, and calls the unchanged `validate_summary_ridge`.
Neither original parent directory is written.

All 24 focused regressions pass (see the
[summary replay JUnit evidence](../../reports/engineering_environment_20261023_v0.1.0/r2-summary-replay-v2-final.xml)).
Five new cases cover successful replay with unchanged summary and baseline file hashes,
summary-parent-manifest and sidecar baseline-identity tampering, changed pinned line-selection
bytes under the old source hash, and a changed finite prediction value with its output hash
recalculated, still refused by the frozen numerical replay. The 24 also include the existing ridge
and deterministic-rendering cases. Ruff, format, single-file
mypy, and pip check pass. No training, forward simulation, or research-data update was performed.

## R2 fourth slice: branch-ablation replay across three parent layers

Added `m1-branch-ablation-replay-v2.manifest.json`, binding the branch, summary, and pixel-ridge
baseline parent manifests, adapter source SHA256, configuration-defined arm order, and bilingual
report hashes. Replay validates the original summary/baseline, then copies the config, dataset,
baseline, summary, and branch artifacts into a temporary project mirror. It normalizes baseline and
summary reports there, remaps only the branch config/parent-source paths, reorders branch arms, and
calls the unchanged `validate_branch_ablation`, which recomputes source, model, feature, prediction,
metric, and report consistency. No original branch, summary, or baseline artifact is written.

All 31 focused v2 regressions pass (see the
[branch replay JUnit evidence](../../reports/engineering_environment_20261023_v0.1.0/r2-branch-replay-v2-final.xml)).
Branch cases cover normal replay with unchanged hashes across all three original parent directories;
branch-manifest and sidecar baseline-identity tampering; renderer identity and report-output tampering;
changed pinned line-selection bytes; and changed actual array values after recalculating the output
hash. Inverting the renderer-SHA comparison caused creation-time identity validation to fail; after
restoring the guard, its dedicated tampering test passed and the full group passed (31 passed).
Focused Ruff, format, single-file mypy, pip check, and receipt JSON validation pass.

R2 is complete for versioned replay of saved artifacts. The whole-project suite, cross-platform
runtime, and remote CI were not run. G1–G3 remain unapproved; T4/T5 remain untouched, and no research
computation, commit, or push occurred. The current wheel check is recorded in stage 170 below.

## Stage 170: current v2 module in an ordinary wheel install

The purpose was to confirm that the new adapter is present and executable in a regular distribution,
not only in the source tree. A wheel was built from the current worktree:
`arspectwin-0.1.0-py3-none-any.whl`, SHA256
`d769855055b5aad1b49a2f5650c2de9ed7fec84828437aa5fbca7500e7480502`. Its archive contains
`arspectwin/learn/m1_ordered_reports_v2.py`. After installing it into the separate report-local
`installed-prefix-v5`, `PYTHONPATH` was explicitly set to that prefix's `Lib/site-packages`; the
printed module `__file__` confirmed imports came from the installed wheel.

The focused test command was:

```powershell
$env:PYTHONPATH = (Resolve-Path 'reports/engineering_environment_20261023_v0.1.0/installed-prefix-v5/Lib/site-packages').Path
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_m1_ordered_reports_v2.py -q --tb=short --junitxml=reports/engineering_environment_20261023_v0.1.0/r2-installed-wheel-v2-final.xml --basetemp .pytest-r2-installed-wheel-final-20261023
```

Result: 31 passed, 0 failed, 0 errors in 127.80 seconds. The JUnit report is
[`r2-installed-wheel-v2-final.xml`](../../reports/engineering_environment_20261023_v0.1.0/r2-installed-wheel-v2-final.xml).
An earlier `pip install --prefix` unexpectedly attempted to uninstall the environment's same-named
editable distribution and reported success. After testing, the prior development mode was restored
immediately with offline `pip install --no-index --no-deps -e .`; dependencies were not changed.
The restore report is `editable-restore-after-wheel-v4.json`. Package and adapter imports then resolved
to project `src/`, and `pip check` reported no broken requirements. The wheel-install report and
isolated prefix are retained.

An earlier wheel build failed because the system Temp location was not writable; the build succeeded
after confining pip's temporary directory to this report folder. No dependency, quality gate, or
product source changed for this verification. Only the 31 focused v2 cases were run on Windows/Python
3.13; the whole suite, other platforms, and remote CI were not run. Research T4/T5 and G1–G3 remain unchanged.

## Stage 171: preliminary protocol-hash and cross-batch context audit

This is a read-only trace. It changes no `protocol.json`, `protocol.sha256`, historical shared-design
manifest, source file, or rejection guard. The purpose is to distinguish changed source contents,
changed outer serialization bytes, and a changed physical-context identity before proposing migration.

**Frozen evaluation protocol.** Current `protocol.json` SHA256 is
`d0a946cf0a1c8cdb03d605617b9a372f66d8bad4650883e0bde2208d45a0b5cd`; adjacent `protocol.sha256`
declares `dd28c282d7b77f8d9e3c00f8cb26a78a16efa51ee145e2bc43522596600d2cd2`. All 15 current
`source_records` point to existing files with matching bound hashes, so current evidence does not support
changed source files as the explanation. The present file is compact JSON plus LF, exactly reproduced by
`json.dumps(..., ensure_ascii=False, separators=(',', ':')) + LF` over the parsed object. The frozen
`freeze_evaluation` function writes `indent=2`; rebuilding that format from the current object gives SHA256
`c4ce49f543aa4ffdba0bf62673ed88ecc84e42b9afc867a0d73092990d1ba3f5`, matching neither current bytes nor
the sidecar. CRLF-only drift is excluded, but the sidecar's historical bytes and their relation to current
semantics remain unknown; this cannot yet be called formatting-only.

Read-only `validate_protocol` stops at the outer hash guard. Calling current `protocol_context` directly
to compare semantic fields stops upstream in the frozen pixel-ridge validator with
`ValueError("learning report mismatch")`. This report-order failure is not evidence of protocol semantic
mismatch, so the protocol drift is not yet located.

**Cross-batch context.** The shared-design baseline, expansion, and completed follow-up simulation manifests
all store `sha256:d9370074bbe5e51d0321ef69f3f3be8f2d7e7405d9deff97aaca68d3b03814af`. Their four context
source hashes (source-demo manifest, atomic snapshot, line selection, preview config) match field-for-field.
Recomputing each with current `m1_instrument._source_context` gives
`sha256:72a01a38b3a2071e83813497e1e1d4960d3f9778a9187468a2f246ca8515b5d8`. Read-only follow-up
`plan_batch` is rejected at `compare_prior_designs`' exact equality check with
`cross-batch physical context mismatch`. This confirms the guard functions, not physical equivalence or
permission to bypass it. Why the old ID differs from recomputation over the recorded hashes remains unknown.

Current source shows the context ID is a canonical-JSON digest of four role-to-SHA mappings; its relevant
implementation hashes equal the old manifest bindings. A simple current-code change is therefore insufficient
to explain the difference. Historical manifest/source/byte copies, or evidence that a context input was later
corrected without recomputing its ID, must be examined. No speculative guard relaxation is appropriate.

Next: search for historical protocol byte copies and trace the four context values at creation. Only evidence
of a reviewable old-to-new mapping would justify proposing a separate versioned replay. No source or research
artifact changed; no whole suite, T4/T5, or remote CI ran; G1–G3 remain unapproved.

### Stage 172: historical copies and prior-plan records

A read-only search under `reports/` found only the current frozen `protocol.json` and its sidecar; no older
byte copy is available for comparison. Saved batch and follow-up plans dated 2026-10-05 record prior/new/union
physical-group counts of 21/4/25 and 25/4/29, and explicitly name the comparison as
“exact physical identity, not IID independence.” This proves the plans passed cross-batch checking when saved,
but they do not preserve independent snapshots of the four context-source hashes at ID-creation time. They
cannot establish the old ID algorithm or whether inputs were later corrected. The protocol outer-hash and
context-ID causes therefore remain unresolved; historical acceptance does not replace current guard validation.

Within currently searchable workspace evidence, there is no direct protocol byte copy left to compare. Next,
consolidate the evidence chain and inspect permitted older logs/install snapshots for creation-time source values,
without repeating broad scans or changing protected data. If no creation-time snapshot exists, treat this as an
unreproducible historical identity and design an explicit versioned migration/rebuild that preserves the old
version's rejection state. Do not rewrite old hashes or weaken exact physical-context equality into a warning.

### Stage 173: compare retained implementation snapshots

The current source tree, `wheel-source-v2`, and `installed-prefix-v2` through `installed-prefix-v5`
all contain `src/arspectwin/datasets/m1_instrument.py` with SHA256
`e3c66e404f1e7e0fb12969ecae8f13795b485c91338269711b71621f86517feb`. It also matches the old
shared-design manifest's `native_export_implementation` binding. No retained installation snapshot
contains a different implementation that can directly reproduce the old context ID. This does not rule
out an earlier unretained algorithm change or later manual correction of source hashes/context IDs.

Within currently searchable workspace material, the old protocol bytes and the four creation-time
context values are not recoverable. The next safe step is to propose, rather than silently apply, a versioned
migration: keep the old protocol unchanged and rejected; bind a new sidecar to the old raw/declared hashes,
migration schema, replay-adapter source identity, and new report hashes; represent context differences with
explicit field mapping or a new context identity instead of downgrading exact equality to a warning. If a
trusted historical copy appears, use it to substantiate old values. If none exists, label the old identity
unreproducible and replay only an explicitly new version. This is a recommendation, not an implemented gate
or data migration.

### Stage 176: first context-v2 identity slice

Added only `src/arspectwin/learn/context_identity_v2.py` and its focused test. No legacy context or manifest
was touched. The model fixes four source roles/order and hashes a versioned canonical JSON preimage;
`source_ref` is provenance only and excluded from the ID, while absolute paths, traversal, backslashes,
and Windows drive prefixes are rejected. `ContextIdentityV2` requires explicit schema/hash/id/roles,
rejects extra fields, and verifies the supplied ID against role digests. Pydantic exposes the JSON Schema.

Execution directory: project root `C:\Users\15418\OneDrive\文档\ChatGPT\等离子体模拟平台搭建`. Commands:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_context_identity_v2.py -q --tb=short
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m ruff check src/arspectwin/learn/context_identity_v2.py tests/test_context_identity_v2.py
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m mypy src/arspectwin/learn/context_identity_v2.py
```

Results: 5 passed, All checks passed, and no issues found in 1 source file; all exit codes were 0.
Coverage includes a golden digest, mismatched ID, wrong role order, path exclusion, digest sensitivity,
invalid SHA/extra-field rejection, and generated-schema fields. Manual five-axis review: fixed role order
and digest validation; one small module; existing Pydantic/StrictModel only; source references are checked
without filesystem access; constant four-role work. No independent review, mutation test, full suite,
cross-platform run, or batch integration. Protocol replay sidecar, migration I/O, and whole-project quality
remain unverified.

### Stage 177: protocol replay sidecar type model

Added `src/arspectwin/learn/protocol_replay_v2.py` and focused tests; the model validates data only and
does not read, write, or migrate files. Fields cover parent actual/declared SHA, unresolved legacy state,
source-record status, replay state/adapter/inputs/outputs, and UTC timestamp. It rejects extra fields,
invalid SHA, source status/hash inconsistency, duplicate source roles/replay paths, paths outside the
project root, invalid dates, and outputs overwriting the parent protocol/source/input. Pydantic can export
the JSON Schema. The model cannot detect symlinks on actual paths; that belongs at the future I/O boundary.

Execution directory: project root `C:\Users\15418\OneDrive\文档\ChatGPT\等离子体模拟平台搭建`. Commands:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_context_identity_v2.py tests/test_protocol_replay_v2.py -q --tb=short
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m ruff check src/arspectwin/learn/context_identity_v2.py src/arspectwin/learn/protocol_replay_v2.py tests/test_context_identity_v2.py tests/test_protocol_replay_v2.py
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m mypy src/arspectwin/learn/context_identity_v2.py src/arspectwin/learn/protocol_replay_v2.py
```

Results: 11 passed; Ruff All checks passed; mypy no issues found in 2 source files; all exit codes were 0.
Manual five-axis review: state/hash consistency and non-overwrite constraints are explicit; the model is
isolated in `learn`; it uses existing Pydantic only; path checks are syntax-only and do not claim filesystem
safety; fixed-shape validation has no hot-path concern. The tests do not cover full-suite/cross-platform/
filesystem symlink behavior; no independent review or mutation test was done.

### Stage 178: read-only replay-sidecar loader

Added `load_protocol_replay_sidecar` for read-only audit loading of an existing sidecar. Loading verifies current SHA values for
the parent protocol, sources, inputs, and outputs; resolves referenced paths and rejects targets outside the project root;
and rejects output paths resolving to the parent/source/input file. Legacy declared-vs-actual SHA mismatch status is preserved.
The loader does not invoke the frozen validator, write files, or perform migration.

Execution directory: project root `C:\Users\15418\OneDrive\文档\ChatGPT\等离子体模拟平台搭建`. Verification commands:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_context_identity_v2.py tests/test_protocol_replay_v2.py -q --tb=short --basetemp .pytest-protocol-replay-readonly-final3-20261023
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m ruff check src/arspectwin/learn/context_identity_v2.py src/arspectwin/learn/protocol_replay_v2.py tests/test_context_identity_v2.py tests/test_protocol_replay_v2.py
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m mypy src/arspectwin/learn/context_identity_v2.py src/arspectwin/learn/protocol_replay_v2.py
```

Results: 16 passed (2.83 seconds); Ruff All checks passed; mypy no issues found in 2 source files; exit code 0. The current
Windows account cannot create a real symlink (WinError 1314), so the resolved-escape branch is covered with a test double.
Real Windows symlink behavior, the full suite, and cross-platform verification remain untested.

### Stage 179: read-only protocol-replay audit report API

Added `ProtocolReplayAuditReport` and `inspect_protocol_replay_sidecar`. The API calls the stage-178 loader and returns the
sidecar path relative to the project root, parent actual/declared SHA, legacy and replay states, matched/missing/mismatched
source counts and role lists, and the count of currently verified files. `audit_completed` means the declared states and file
bindings were checked; missing/mismatched sources remain visible and it does not establish historical protocol or
scientific-result validity. The report is
in memory and writes no file. No real v2 sidecar was found in the repository, so no real-source audit was run.

Execution directory: project root `C:\Users\15418\OneDrive\文档\ChatGPT\等离子体模拟平台搭建`. Verification commands:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_context_identity_v2.py tests/test_protocol_replay_v2.py -q --tb=short --basetemp .pytest-protocol-audit-final2-20261023
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m ruff check src/arspectwin/learn/context_identity_v2.py src/arspectwin/learn/protocol_replay_v2.py tests/test_context_identity_v2.py tests/test_protocol_replay_v2.py
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m mypy src/arspectwin/learn/context_identity_v2.py src/arspectwin/learn/protocol_replay_v2.py
```

Results: 18 passed (2.89 seconds); Ruff All checks passed; mypy no issues found in 2 source files; exit code 0. The new audit
test first produced the expected RED import failure, then passed after implementation. No full suite, CLI acceptance, real-sidecar
audit, or cross-platform test was run.

### Stage 180: read-only protocol replay CLI

Added the `audit protocol-replay` command to `src/arspectwin/cli.py`. It calls the stage-179 read-only API and prints JSON to
stdout; there is no output-file option, and validation errors go to stderr with exit code 1. Example:
`arspec audit protocol-replay reports/replay/sidecar.json --project-root .`. CLI tests cover a valid sidecar, changed parent
hash rejection, and resolved referenced-path escape rejection. The success test compares the pre/post file set and bytes to
confirm no writes.

Execution directory: project root `C:\Users\15418\OneDrive\文档\ChatGPT\等离子体模拟平台搭建`. Verification commands:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_context_identity_v2.py tests/test_protocol_replay_v2.py -q --tb=short --basetemp .pytest-protocol-cli-final2-20261023
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m ruff check src/arspectwin/cli.py src/arspectwin/learn/protocol_replay_v2.py tests/test_context_identity_v2.py tests/test_protocol_replay_v2.py
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m mypy src/arspectwin/cli.py src/arspectwin/learn/protocol_replay_v2.py
```

Results: 21 passed (7.50 seconds); Ruff All checks passed; mypy no issues found in 2 source files; exit code 0. The RED run
first failed because the command did not exist; it passed after adding the command. Ruff also caught import ordering and the
Typer option declaration, both fixed and rechecked. Manual five-axis review found no blocker: CLI-only wiring, reuse of
existing path/hash validation, and stdout JSON avoids side effects. No full suite, real-sidecar, or cross-platform test ran.
The help command `& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m arspectwin.cli audit protocol-replay --help`
was also run successfully (exit code 0).

### Stage 183: wheel data-file integrity and installed CLI

Reproduced and fixed `workflows/build_local_code_wheel.py` omitting `pyproject.toml` data files from staging. New `wheel_data_files` reads the declarations; build inputs include those source files and the exact wheel-member allowlist includes all nine install destinations and source hashes. The regression test checks all nine members and their source files. No project dependency or quality gate changed.

Execution directory: project root. RED command `& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_local_code_wheel.py::test_declared_wheel_data_files_are_in_build_inventory -q --tb=short --basetemp .pytest-wheel-inputs-red-20261023` resulted in 1 expected failure (missing new function). GREEN/final commands:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_local_code_wheel.py tests/test_context_identity_v2.py tests/test_protocol_replay_v2.py -q --tb=short --basetemp .pytest-wheel-context-final2-20261023
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m ruff check workflows/build_local_code_wheel.py tests/test_local_code_wheel.py src/arspectwin/cli.py src/arspectwin/learn/context_identity_v2.py src/arspectwin/learn/protocol_replay_v2.py tests/test_context_identity_v2.py tests/test_protocol_replay_v2.py
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m mypy src/arspectwin/learn/context_identity_v2.py src/arspectwin/learn/protocol_replay_v2.py src/arspectwin/cli.py
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pip check
```

Results: 34 passed (10.23 seconds); Ruff All checks passed; no mypy issues in application source; `pip check` reports no broken requirements. Full wheel evidence is at `reports/engineering_environment_20261023_v0.1.0/context-identity-cli-install-smoke-v2-20261023/wheel/code-wheel.state.json`: completed, SHA `sha256:119fa17f5e9487c87c8ac09f1aa5c3cbe3f57635238466d6b19a989f1dde2872`, 337 payloads verified, `scientific_data_included=false`. Staged install import path matches the installed copy and `arspec audit context-identity --help` exited 0.

Exceptions/limits: Windows sandbox returned `WinError 5` for `os.replace` and pip temp paths under default Temp; build/install output was placed in this task's dedicated project report folder and pip temp was scoped there. `pip --root` uninstalls the current editable package, so it was restored with `pip install --no-deps --no-build-isolation --editable .`; `pip show` confirms the editable location and `pip check` passes. Standalone mypy on the build helper reports missing setuptools stubs; no new stub dependency was installed, and mypy was run on app source only. Setuptools also emitted an existing future deprecation warning for table-form `project.license`; metadata was not changed. Full suite and real-sidecar audit not run. Temporary install prefixes and staging copies remain under the report subdirectory; platform safety review rejected recursive cleanup of multiple directories, so they were not deleted. The wheel and state receipt are retained.

### Stage 182: read-only context identity audit CLI

Added `arspec audit context-identity <sidecar> --project-root <root>`. On success, stdout JSON lists roles with explicitly verified refs separately from roles whose refs were not supplied, while retaining `legacy_relation=not_proven`; input/path/hash errors go to stderr and exit 1. The success test confirms no file additions or content changes.

Execution directory: project root `C:\Users\15418\OneDrive\文档\ChatGPT\等离子体模拟平台搭建`. Final verification commands:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_context_identity_v2.py tests/test_protocol_replay_v2.py -q --tb=short --basetemp .pytest-context-audit-final-20261023
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m ruff check src/arspectwin/learn/context_identity_v2.py src/arspectwin/learn/protocol_replay_v2.py src/arspectwin/cli.py tests/test_context_identity_v2.py tests/test_protocol_replay_v2.py
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m mypy src/arspectwin/learn/context_identity_v2.py src/arspectwin/learn/protocol_replay_v2.py src/arspectwin/cli.py
```

Result: final pytest 27 passed (27.13 seconds); Ruff All checks passed; mypy no issues found in 3 source files; CLI help exited 0; all final commands exited 0. Review rerun found and corrected the new CLI import's required position before `learn.m1_*` imports. Tests cover hash-tamper and resolved path-escape rejection. Full suite, real sidecar, and real Windows symlink remain unverified.

### Stage 181: read-only context-v2 sidecar source validation

Added `ContextIdentitySidecarV2` and `load_context_identity_sidecar`. The sidecar preserves the legacy context ID and fixes
`legacy_relation` to `not_proven`; the loader revalidates the four-role v2 identity and resolves every role with a
`source_ref`, confirming project-root containment and current SHA. A role without `source_ref` remains valid by contract, but
its source file is not claimed as rechecked. No writes, sidecar creation, historical-equivalence inference, or migration occur.
Tests cover valid four-source loading, changed-file-hash rejection, and resolved-path escape rejection.

Execution directory: project root `C:\Users\15418\OneDrive\文档\ChatGPT\等离子体模拟平台搭建`. Verification commands:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_context_identity_v2.py tests/test_protocol_replay_v2.py -q --tb=short --basetemp .pytest-context-sidecar-final-20261023
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m ruff check src/arspectwin/learn/context_identity_v2.py src/arspectwin/learn/protocol_replay_v2.py src/arspectwin/cli.py tests/test_context_identity_v2.py tests/test_protocol_replay_v2.py
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m mypy src/arspectwin/learn/context_identity_v2.py src/arspectwin/learn/protocol_replay_v2.py src/arspectwin/cli.py
```

Results: 24 passed (34.37 seconds); Ruff All checks passed; mypy no issues found in 3 source files; exit code 0. Importing the
new model first produced the expected RED. Ruff caught a missing test `Path` import/order issue, fixed before final verification.
Escape is tested with a resolved-path stub, not real Windows symlink privileges; no full suite or real-data sidecar was tested.

