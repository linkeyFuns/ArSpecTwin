# M1 saved-session reference archive and read-only recovery

Stage115; 2026-10-05. [中文版](m1_session_archive.zh.md). This capability registers and displays saved results after platform restart. It adds no physical process, training or fitting. “Archive” means a provenance-bound reference index, not an independent copy of the data.

## 1. Purpose and placement

The platform already supports simulation jobs, learning predictions, physical recovery and same-observation pairing. A new session does not retain the previous in-memory lists. A sixth hub entry now registers historical files from allowed directories and exposes saved states, parameters, curves and downloads without repeating computation.

```mermaid
flowchart LR
    A[Saved simulation jobs] -->|Check sources and outputs| D[Reference manifest and JSON snapshots]
    B[Saved learning predictions] -->|Link original job identity| D
    C[Saved physical recovery / SI pairing] -->|Keep fixed / boundary / failed / null states| D
    S[Stopped historical sessions] -->|Bounded directory scan| D
    D --> E[Independent new platform session]
    E --> F[Read-only catalog and observation selection]
    F --> G[Verify hashes on selection; display saved results]
    G --> H[Whitelisted original-file downloads]
```

This path does not call simulators, optimizers or model predictors. Historical tasks are separate from the current session's new tasks and cannot be rerun or resumed through history. The previous five action pages retain their behavior; computation still requires explicit submission on the relevant page.

## 2. Launch and operation

From the project directory:

```powershell
./Start-ArSpecTwin-Archive-Platform.ps1
```

Once ready, open `http://127.0.0.1:8770/` and choose saved sessions/results. Direct Chinese route: `http://127.0.0.1:8770/archive/index.zh.html`; English route: `/archive/index.en.html`. The launcher uses the project environment and creates a fresh `reports/m1_archive_platform_session_DATE_TIME_ID/` directory. It installs nothing and initiates no scientific computation. The same three services bind only to loopback; occupied ports are not taken over. Use the existing owned-session normal stop action; files remain saved.

1. Filter records by simulation, learning, physical recovery or session; All shows the entire registered catalog.
2. Select a saved record. Catalog status is a registration-time snapshot. Selection rechecks that record's sources, snapshot and outputs. A failed check clears previous content rather than leaving stale results visible.
3. Select an original observation ID where available. Physical and learning rows retain independent method names, SI units, fixed flags and warnings. Failed/excluded rows are not imputed.
4. View saved native counts and masked residuals if present. Records without saved curves do not replay a model to generate replacements; their static figures remain downloadable where available.
5. Downloads accept only registered file names. Language changes render locally. Refresh rereads the existing catalog; it does not scan new directories, register new files or start computation.

Build and reopen a standalone reference archive:

```powershell
.venv/Scripts/python.exe -X utf8 -m workflows.session_archive build configs/platform/ar_i_m1_session_archive_v0.1.0.yaml reports/my_saved_archive
.venv/Scripts/python.exe -X utf8 -m workflows.session_archive catalog reports/my_saved_archive
.venv/Scripts/python.exe -X utf8 -m workflows.session_archive serve configs/platform/ar_i_m1_archive_platform_v0.1.0.yaml reports/my_new_session --archive-directory reports/my_saved_archive
```

Example output directories must not exist. Use new names when repeating; do not overwrite receipts. The default launcher builds an index inside each new session. `--archive-directory` reopens an existing index without rerunning historical adapters.

## 3. Registration and safety boundaries

See the [archive configuration](../../configs/platform/ar_i_m1_session_archive_v0.1.0.yaml) and [platform extension configuration](../../configs/platform/ar_i_m1_archive_platform_v0.1.0.yaml). Relative paths are based on the configuration directory. Lexical `.`/`..` segments are normalized before identity/de-duplication; symlinks and Windows junctions are rejected separately instead of being followed to bypass source boundaries.

| Field | Actual scope |
|---|---|
| job_roots | Six explicit instrument-job parents; one-level scan excluding requests |
| session_roots | Two explicit saved platform sessions; known runs directories inspected only for terminal sessions |
| session_search_root | One level under reports, restricted to three known launcher prefixes |
| learning_directories / recovery_directories | Explicit standalone prediction/recovery directories |
| max_entries | 128 in this configuration; overflow fails rather than truncating silently |

This does not scan arbitrary reports or disks. Manually created sessions without a recognized launcher prefix require explicit `session_roots` in a new configuration. The demonstration's first_session/second_session directories also fall into that category. Active/incomplete work is retained as blocked, never resumed. Missing sources, invalid states and adapter errors remain registered errors rather than disappearing.

The manifest records configuration/producer bindings, per-entry source files, original job/session locations, JSON snapshot hashes, saved statuses and registration statuses. It has a content hash. Reopening checks canonical entry identity, kind and configured directory authorization. Detail/curve/download selection validates the complete selected-source ledger. Catalog reads verify only the manifest/producer ledger and explicitly state `on_selection_not_catalog`; this is not continuous health monitoring of all historical files.

History has no automatic polling. Write requests receive405; nonlocal/non-same-origin requests are denied. Unknown IDs, download names and paths are rejected. Original files and bound producer code must remain present and unchanged. Moving the project, deleting sources or editing frozen code breaks these guarantees. This is neither a portable backup, an authenticated signature nor protection against a malicious local user.

## 4. Unchanged physical semantics

Native pixel grids are preserved without interpolation or fresh noise. Stair plots read saved counts. Residuals read saved `(fit−obs)/sigma` values inside the original mask. Plot axes show nm; APIs use m. Null means no valid result, not zero.

`excitation_temperature_K` is excitation temperature, not electron temperature. `total_upper_column_density_m2` uses m^-2; its legacy suffix does not mean area. `intrinsic_gaussian_sigma_m` is a standard deviation, not FWHM. Tilt/background-slope entries in fixed_shapes are imposed constants, not fitted estimates. Learning/physical pairing is not an equal-prior accuracy ranking.

The unchanged stage114 task retains4 observations and8 physical slots:2 converged,2 width-boundary solutions and4 noise-off source blocks. Its same-observation SI table retains192 rows. Row3 hits the20 pm width lower bound; history does not widen bounds or solve again. Legacy `native-fit.png` is a static plot of the first eligible observation, not the selected observation or a four-observation overview.

## 5. Actual execution and evidence

Successful index: [v0.1.1 archive state](../../reports/m1_session_archive_20261005_v0.1.1/archive.state.json). Fourteen records were registered:7 simulation,2 learning (one standalone/one session run),3 recovery (two standalone/one session run),2 stopped sessions. Saved states:9 completed,1 failed_preparation,1 completed_with_failures,1 paired,2 stopped. All passed registration-time source checks.

Two fresh platform sessions actually opened the same index sequentially, with a normal stop between them. Catalogs matched; the second session did not rerun adapters. Actual UI checks covered type filtering, record/observation selection, original failure expansion, language switching, learning rows and simulation preview. The second session displayed the same row3 with48 SI parameter rows and saved counts/residuals. Each platform session had1035 source bindings; all three owned service threads closed normally.

Live guards covered42 related aliases, including the cached backend entry. Archive build/reopen/browsing decoded no NPZ arrays and triggered no simulation, noise sampling, training, prediction, fitting or automatic resume. Each inherited platform startup read399 existing observable-inventory NPZ items; startup is therefore not claimed to decode zero arrays. Forbidden truth/expected-array paths were not accessed. New prediction/recovery run directories remained empty.

54 scoped Python tests passed (13 new/41 existing,29.17 s), as did16 Node frontend tests, Ruff on six files, strict Mypy on five sources, CLI help and PowerShell syntax. Actual HTTP checked catalog/four details/three curves/five downloads:13 successful reads and4 denied requests. Parameters, curves and download hashes matched saved files; the archive stayed unchanged. Full-repository tests, GUI download clicks and a separate official-launcher execution are not claimed.

The first v0.1.0 archive failed to reopen because Windows relative paths were not normalized. Its failed receipt and byte-identical producer snapshot remain preserved. A failing regression was added before the fix; success uses a new v0.1.1 output. The old manifest was not re-signed; its producer binding no longer matches current code, so it is not a working delivery archive. That attempt started no platform, decoded no arrays and executed no science.

- [Execution/restart receipt](../../reports/m1_session_archive_evidence_20261005_v0.1.1/execution-receipt.json)
- [Software checks](../../reports/m1_session_archive_evidence_20261005_v0.1.1/software-checks.json)
- [UI observations](../../reports/m1_session_archive_evidence_20261005_v0.1.1/ui-observations.json) / [HTTP exports](../../reports/m1_session_archive_evidence_20261005_v0.1.1/http-exports.json)
- [Retained failure record](../../reports/m1_session_archive_evidence_20261005_v0.1.1/retained-failure.json)
- [First-session Chinese screenshot](../../reports/m1_session_archive_evidence_20261005_v0.1.1/archive-first.zh.jpg) / [Second-session English screenshot](../../reports/m1_session_archive_evidence_20261005_v0.1.1/archive-second.en.jpg)

## 6. Overall progress and next capability

The development chain now connects simulation→saved jobs→learning/physical recovery→same-observation pairing→read-only retrieval after shutdown. This stage establishes operational continuity, not additional physical-accuracy evidence or new scientific samples.

Next, return to the simulation research line: a separate budgeted identifiability diagnostic for the saved intrinsic-width boundary result, distinguishing resolution limits from response/background coupling and producing interpretable comparison spectra. Do not widen frozen bounds, add more equivalent platform pages or equate convergence with accurate recovery.
