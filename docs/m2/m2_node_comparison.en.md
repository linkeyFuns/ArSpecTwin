# Saved holdout comparison: brightness and temperature ranking

2026-10-28 · [中文](m2_node_comparison.zh.md)

NC1–NC3 exposes saved holdout comparisons in the existing direct-node pages, connecting visible spectra with amplitude mismatch, remaining shape mismatch and changes in temperature ranking. It reads56 saved scores without new CR solves, forwards, optimization or scans.

## 1. Page and score contract

The upper page continues to browse six direct forwards. The comparison below always uses the same-policy saved2.5eV query, even when the upper spectrum is2.25 or2.75eV. Language and policy follow the upper selection.

```mermaid
flowchart LR
    A[Verified three-temperature/two-policy parents] --> B[Saved56-row score CSV]
    B --> C[Two policies/two domains/two modes/seven candidates]
    C --> D[Fixed brightness:a=1]
    C --> E[Free brightness:saved nonnegative projection]
    D --> F[Rank/raw SSE/linear delta SSE/relative L2]
    E --> F
    F --> G[Bilingual comparison in existing node pages]
```

Candidates are1,2,2.25,2.75,3,4,5eV, excluding the query itself. Density, beta factors, instrument and within-group onset policy match. Four tables and a winner summary separate29-line radiance/8192-pixel comparisons under fixed/free brightness. Line SSE has units(W m⁻² sr⁻¹)²; pixel SSE usescounts². Their values are not added or compared across domains.

For query signal q and candidate c, fixed mode uses a=1; free mode uses the stored a=max(0,cᵀq/cᵀc). Raw SSE=Σ(ac−q)²; linear delta SSE subtracts the minimum within the same domain/policy/mode. Relative L2=‖ac−q‖/‖q‖. Pixel signals subtract the common0.02 dark counts before scaling; dark counts must not scale. This step reads saved scores: only subtraction/percentage display is new, not fitting a.

## 2. Interpreting the stored result

| Policy | Domain | Fixed winner | Relative L2 | Free winner | Saved a | Relative L2 |
|---|---|---:|---:|---:|---:|---:|
| zero_onset | Pixels | 2.25eV | 48.9412% | 2.75eV | 0.569553 | 4.1130% |
| clipped_table | Pixels | 2.25eV | 48.7636% | 2.75eV | 0.571289 | 4.5344% |

Line-domain rankings change the same way, but their scores remain separate. Fixed mode compares amplitude and shape; free mode absorbs overall brightness into one scale and emphasizes the remaining shape. Selecting2.75 does not recover the query truth2.5, which is absent from the candidates. This targeted synthetic comparison was designed after the earlier result; it is not independent blind accuracy, a confidence interval or experimental precision.

The current view shows stored relative residual norms and the original comparison plot. Signed per-pixel residual curves are not yet implemented.

## 3. Launch and implementation

From the project root, replace`<new-session>` with a nonexistent directory. Original port ownership/source checks apply. Full startup remains slow; the prior296-second measurement is historical and was not rerun here.

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.serve_m2_node_comparison reports/m2_archive_compatibility_20261024_v0.1.0 <new-session>
```

Existing routes such as`/nodes/2.5/zero_onset/index.en.html` gain a comparison anchor. Four registered exports under`/node-comparison/download/` expose the original56-row CSV, saved comparison NPZ and PNG/SVG. The ten node downloads remain available.

`m2_saved_node_comparison.py` admits eight complete ranking groups and derives display delta SSE;`m2_node_comparison_assets.py` renders the section;`m2_node_comparison_runtime.py` inserts it into frozen node responses and guards downloads;`serve_m2_node_comparison.py` is the explicit launcher. The member`node_comparison` avoids the inherited`comparison` field. N-stage source/tests and historical identities are preserved.

Unknown page404; unregistered artifact/drift409; invalid Host/Origin/Sec-Fetch-Site403; writes405. Legacy routes delegate. Exports must be registered and verified parent outputs.

## 4. Verification and limitations

Project-root commands use`.venv-engineering-20261023/Scripts/python.exe -B -X utf8`:

```text
-m pytest tests/test_m2_node_comparison.py tests/test_m2_node_platform.py -q --tb=short --basetemp .pytest-node-comparison-final-20261028 -o cache_dir=.pytest-demo-cache-20261024 --junitxml=reports/m2_node_comparison_evidence_20261028_v0.1.0/pytest.xml
reports/m2_node_comparison_evidence_20261028_v0.1.0/verify_http.py
```

36 focused tests passed in25.03s; five-file Ruff/format and four-implementation mypy passed. Initial static checks identified the inherited-name collision and two long lines, now fixed. The first behavior run had15 passes/two failures because a Chinese text-count assertion included prose; restricting it to four delta-SSE headers fixed the assertion without weakening product rejections.

Original-data integration uses real readers and layered node/comparison HTTP handlers, checking stored scores, downloads, rejection paths and unchanged source fingerprints. The [validation receipt](../../reports/m2_node_comparison_evidence_20261028_v0.1.0/validation.json) records final results. Complete multi-service startup, browser visual/mobile/accessibility, full suite, CI, wheel installation and other platforms were not tested. Prior complete-startup evidence remains historical.

No new quality gates, physical approvals, scans or commit/push. Next use saved NPZ arrays for signed pixel residuals explaining local2.25/2.75eV differences before/after brightness compensation. Recommended model: Sol high reasoning.
