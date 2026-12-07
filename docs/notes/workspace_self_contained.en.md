# Self-contained local project migration

Stage132, 2026-10-08. The goal is to operate, view saved results and prepare new work without
depending on `C:/Users/15418/OneDrive/文档/ChatGPT/等离子体体模拟`.

## 1. Workspace and method

Current workspace: `C:/Users/15418/OneDrive/文档/ChatGPT/等离子体模拟平台搭建`.

Stage131 copied bytes but retained original-root runtime bindings. This stage imports directory
identities, paths, provenance bindings, dependency hashes, valid content digests and file sizes into
the local workspace. Numerical kernels are unchanged; no simulation, sampling, fitting or training
is replayed. Historical completed/failed statuses retain the recorded original outcomes, not new
execution. Imported metadata hashes are new identities, never claimed to be the original hashes.

A verified pre-import ZIP snapshot precedes publication. A file-hash dependency graph is resolved
before changing corpus files; concurrent changes are refused. Import indexes record original/local
SHA-256 values. Evidence is outside scientific task directories, preserving their exact inventories.

The first version localized 1,160 metadata files. A separate repair version also handles byte-size
constraints, retaining both snapshots. NPZ/NPY numerical arrays and images are not regenerated.
Invalid historical content digests are not unconditionally promoted to passing ones. Original
evidence remains recoverable from the initial snapshot.

## 2. Operation

The default migration entry now reads local configurations and the local import index, not the
stage131 legacy-links file. From the current root:

Step134 adds a separate local entry profile. Default scenarios now selects catalogue v0.1.1 with
both completed cases, without rewriting the migration index or v0.1.0 configuration. See the
[local catalogue guide](../m1/m1_local_scenario_catalogue.en.md); the following commands remain valid.

```powershell
.venv/Scripts/python.exe -X utf8 -m workflows.serve_migrated_workspace demo --check-only
.venv/Scripts/python.exe -X utf8 -m workflows.serve_migrated_workspace scenarios --check-only
.venv/Scripts/python.exe -X utf8 -m workflows.serve_migrated_workspace demo
```

The first two commands check without a listener or scientific execution. The third prints the local
demo address. A separate scenario session uses:

```powershell
.venv/Scripts/python.exe -X utf8 -m workflows.serve_migrated_workspace scenarios --session-directory reports/m1_local_session_fresh
```

The session directory must not exist. Preparation and execution remain separate explicit actions;
there is no opening-triggered science, automatic resume or retry. Add `--language en` for English.
Ctrl+C closes the owned service. Existing relative-path configurations/workflows use local reports
and data. Legacy Windows PowerShell may still restrict PS1 wrappers; execution policy is unchanged.

## 3. Runtime and version history

The local editable import path, activation scripts, installed-source metadata and console launchers
were localized. Launchers were generated offline without installing/upgrading packages or network
access. pytest/pip/arspec entries received actual checks. The environment still depends on installed
local Python 3.13.12, an operating-system dependency rather than an original-project dependency;
this Windows environment is not claimed portable unchanged to arbitrary operating systems.

`original-history.bundle` preserves 50 commits and complete reachable Git history. Destination Git
metadata was not overwritten, merged or committed automatically. Working files and uncommitted
research content are protected by snapshots/indexes; Git history does not replace file backups.

Old node_modules junctions, test/type/bytecode/install-smoke caches and packaging-wheel caches are
not required research inputs and were not retained as runtime dependencies. Revoked AGENTS.md was
not restored as project instructions. The installed-Python warning and legacy PowerShell restriction
remain recorded; system permissions were not changed to hide them.

## 4. Acceptance and original-directory disposal

The isolation check passed while refusing original-root opens, file-status queries and directory
enumeration, without renaming the original. It checked the local demo/scenario entry, six-model/192-observation
learning registry, imported recipe/prepared task, fresh recipe/preparation and one saved 4096-pixel
spectrum. Array decoding is not a new simulation. The authoritative result is the
[isolation receipt](../../migrations/20261008_full_v0.1.1/standalone-check.json).

| Acceptance item | Actual result |
|---|---|
| Original-root access attempts | 0 |
| Demo / scenario bindings | 900 / 724 local bindings passed |
| Saved registry/coefficients/inputs | 6 models, 192 observations; no labels, training or prediction |
| Saved spectrum | 4096 pixels/count values |
| Fresh independent task | prepared, all eight counters zero |
| Binary arrays/images/PDF | 849 files byte-matched the initial snapshot |
| Scientific core Python | 267 files byte-matched the initial snapshot |
| New scientific execution | 0 |

Fifteen scoped migration/entry tests passed; four related sources passed strict typing/static checks.
This is not a full scientific replay or execution of every historical audit script. The initial
terminal-inventory size failure is retained; the repair does not relax scientific validators.
An additional [frozen-model load check](../../migrations/20261008_full_v0.1.1/saved-learning-check.json)
actually loaded all six models and 192 saved input rows with the original root denied, not merely
their registry counts.

Passing these checks means the accepted project paths work with the original unavailable. Back up
this workspace and the archives before deciding to discard the original. This task does not delete
it. Unrelated private files and external chat/automation working-directory settings are outside scope.

## 5. Archives and recovery

- [Pre-import research-file snapshot](../../migrations/20261008_full_v0.1.0/pre-import-corpus.zip)
- [Initial import index](../../migrations/20261008_full_v0.1.0/import-index.json)
- [Repaired import index](../../migrations/20261008_full_v0.1.1/import-index.json)
- [Original runtime launchers](../../migrations/20261008_full_v0.1.0/pre-runtime-relocation.zip)
- [Complete original Git history](../../migrations/20261008_full_v0.1.1/original-history.bundle)

ZIP members are workspace-relative and can be extracted to a fresh directory to inspect original
bytes; do not overwrite the active workspace. Clone the Git bundle into a separate directory for
history recovery. Original absolute paths inside snapshots are historical evidence, not current
configurations. Active operation uses the repaired index and local files.

Next: explicitly execute the independent local prepared task once for new spectra, exposure planning,
paired-width recovery and bilingual reports. Migration is not a new scientific case or accuracy claim.
