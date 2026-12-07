# Saved mechanism pages: G2/G3 delivery

Date: 2026-10-26. [中文版](m2_mechanism_platform.zh.md). This record follows the [G1 reader](m2_saved_mechanisms.en.md); earlier acceptance records remain historical.

## Delivered behavior

G1–G3 are complete. Saved D residual attribution, E upper-state budgets and F dominant 4s-donor accounts are available through the unified local platform. Viewing these pages does not launch science jobs.

- [Chinese entry](http://127.0.0.1:8770/mechanisms/index.zh.html) / [English entry](http://127.0.0.1:8770/mechanisms/index.en.html), while the local service is running.
- Select 811.5311, 751.4652 or 750.3869 nm; language changes preserve the selected line. Home, history and retrieval pages link to the new view.
- Each line has four residual rows and six upper-state rows across two onset policies. Only 811 has six donor rows and seven rate–population decompositions.
- The other two lines explicitly state that their donors have not been studied separately. This does not imply absent physical processes.
- Five existing figures are recommended for 811; donor figures are hidden for the other lines. Expanding “Versions and original files” exposes all 39 registered files and the D/E/F content identities.
- Tables have captions/column headers, images have alternate text, and a skip link reaches the content. Wide tables scroll horizontally.

```mermaid
flowchart LR
    D[Saved residual attribution D] --> R[Read-only associations and provenance G1]
    E[Saved upper-state budgets E] --> R
    F[Saved dominant donor F] --> R
    R --> UI[Bilingual line pages G2]
    UI --> P[Residual → upper state → studied donor]
    UI --> A[Registered figures and files]
    UI --> V[Actual HTTP and browser acceptance G3]
```

## Scientific scope

The view retains D/E/F conditions: candidate Te=2.25/2.5/2.75 eV, query Te=2.5 eV, ne=1e16 m^-3, escape factors 0.01/0.1, and zero_onset/clipped_table policies. Residuals use the saved profiled brightness; physical flux budgets are not brightness-scaled.

The three dominant lines account for approximately 81–84% of saved line-domain SSE. Stepwise feeding is substantial for the 811 upper level, and included 4s mixing dominates its main donor's outflow. These are fixed-network accounts, not causal ablations, unique parameter recovery, confidence intervals or experimental accuracy. Unreviewed source physics, missing processes and prior coverage limitations remain. No full-temperature-grid expansion or new quality threshold was introduced.

## Implementation and compatibility

| New file | Responsibility |
|---|---|
| `src/arspectwin/platform/m2_mechanism_assets.py` | Escaped bilingual HTML/CSS, line navigation, tables and download links |
| `src/arspectwin/platform/m2_mechanism_runtime.py` | History-runtime extension, read-only routes, provenance checks and delegation of older routes |
| `workflows/serve_m2_mechanism_platform.py` | New-session startup using the existing compatibility package/registry |
| `tests/test_m2_mechanism_platform.py` | Rendering, escaping, actual loopback HTTP, rejection paths and source drift |

Existing Host/Origin/Sec-Fetch-Site checks remain. Unknown lines return404; unregistered downloads/source drift409; writes to new routes405; invalid origins403. Downloads accept registered tokens only. The response layer changes the hub entry count to11 without editing frozen app.js.

Existing strict checks remain. Dynamic handler inheritance follows the existing local `# type: ignore[misc]` pattern; no global ignore or relaxed gate was added. No new browser script/dependency was needed. Rechecking 352 protected records plus three new runtime-source pins confirmed unchanged bytes, preserving frozen A/C/D/E/F and G1 sources.

## Executed verification

All commands ran at the project root, using prefix `& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8`.

| Check | Actual command/evidence | Result and limit |
|---|---|---|
| Targeted tests | `-m pytest tests/test_m2_mechanism_platform.py tests/test_m2_saved_mechanisms.py -q --tb=short --basetemp .pytest-mechanism-platform-final2-20261026 -o cache_dir=.pytest-demo-cache-20261024` | 16 passed in19.57s; not the full suite |
| Static checks | `-m ruff check` and `-m ruff format --check`, followed by the four new code files above | Four files passed; final test-file change was formatting only |
| Types | `MYPYPATH=src`, `-m mypy --follow-imports=silent --explicit-package-bases`, followed by the three implementation files | Three files passed |
| Initial full-session HTTP | [verify_http.py](../../reports/m2_mechanism_platform_evidence_20261026_v0.1.0/verify_http.py) | 13 pages,39 byte-identical downloads and10 rejection assertions completed; subsequent metadata parsing raised KeyError, so this script did not exit successfully |
| Supplemental metadata/provenance | [verify_metadata.py](../../reports/m2_mechanism_platform_evidence_20261026_v0.1.0/verify_metadata.py) | Correct `runtime` envelope, exact running session, zero science jobs,352 protected plus3 new code records passed; no download replay |
| Actual browser | [browser.json](../../reports/m2_mechanism_platform_evidence_20261026_v0.1.0/browser.json), saved AX text/screenshots | 811 language switch,751 English unstudied notice,750 Chinese notice,expanded downloads and return to811 checked |
| Mutation sensitivity | [mutation.json](../../reports/m2_mechanism_platform_evidence_20261026_v0.1.0/mutation.json) | Removing the GET origin guard in memory produced the expected failing test; production bytes remained unchanged and mutant failure is separate from normal passes |

The first loopback run exposed `:g` truncating811.5311 to811.531. Four-decimal routes fixed that failure. The full-session verifier later treated the `/api/meta` envelope as the runtime itself; its [original error](../../reports/m2_mechanism_platform_evidence_20261026_v0.1.0/http.failure.json) is retained and the supplement completed the remaining checks. Individual first-phase response hashes/durations were not persisted before that failure; they have not been reconstructed. The [phase record](../../reports/m2_mechanism_platform_evidence_20261026_v0.1.0/http.initial-phase.json) states that completed assertions are established by execution reaching the later metadata access.

The [HTTP summary](../../reports/m2_mechanism_platform_evidence_20261026_v0.1.0/http.json) is `passed_with_retained_initial_schema_error`. Browser captures contain JPEG bytes: initial .png-named captures are retained, with byte-identical .jpg delivery copies and no image processing.

![Actual Chinese view](../../reports/m2_mechanism_platform_evidence_20261026_v0.1.0/overview.zh.jpg)

![751 English unstudied notice](../../reports/m2_mechanism_platform_evidence_20261026_v0.1.0/donor-not-studied.en.jpg)

## Session, limitations and next step

Session: `reports/m2_mechanism_platform_check_20261026_v0.1.0`. Ports8770/8771/8772 were free before startup; no older service was stopped. Executed startup command:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.serve_m2_mechanism_platform reports/m2_archive_compatibility_20261024_v0.1.0 reports/m2_mechanism_platform_check_20261026_v0.1.0
```

This is an execution record; do not repeat it into an existing live session. Future restarts need a new session directory and ownership/port checks. Session reservation to readiness took250.97s, excluding earlier admission. Startup latency remains a limitation. The local service is left running at delivery; no new M2/retrieval/native-prediction jobs or automatic scientific execution occurred. No commit/push/publication.

The full suite,CI,mobile viewport,complete keyboard/screenreader audit,console-log inspection and visual review of every lazy-loaded image were not run. Self-review covered route precision,donor scope,escaping/download boundaries,legacy delegation and provenance; no blocking issue was found within this slice, with the above limits retained.

Overall, the platform now connects simulated spectral differences to their dominant lines,upper-state accounts and the studied donor. Recommended next work returns to physics: first specify a bounded controlled perturbation of4s mixing to distinguish flow share from spectral sensitivity. That new calculation was not implemented here; no new gate is implied. Recommended model: Sol with high reasoning.
