# Research simulation platform: reproducible demonstration

2026-10-28 · [中文](research_demo.zh.md)

This tour joins existing spectra, temperature rankings, signed residuals and mechanism explanations. The launcher calls the latest existing runtime without another platform class. Browsing saved views submits no new rate averaging, CR solve, forward or fit. Interpret assumptions/provenance through the original reports.

## 1. Start

From project-root PowerShell, inspect paths/arguments:

```powershell
& .\Start-ArSpecTwin-Research-Demo.ps1 -CheckOnly
```

`planned_only` checks local interpreter/inventory/new-session paths. It does not verify the full source chain, bind ports or start services. Then launch:

```powershell
& .\Start-ArSpecTwin-Research-Demo.ps1
```

This uses`.venv-engineering-20261023/Scripts/python.exe` and`workflows.serve_m2_pixel_residuals`, choosing a fresh timestamp/random session directory. It installs nothing, opens no browser, stops no other process and resumes no old task. The historical unified launcher remains byte-preserved; use this launcher for the current tour.

Wait for`ArSpecTwin platform: http://127.0.0.1:.../`. Complete provenance verification can take minutes; the earlier related entry took296s. This run's measurement is in the [receipt](../../reports/research_demo_evidence_20261028_v0.1.0/validation.json). Avoid starting duplicate instances while waiting.

`BASE` below is the printed current address. Port8770 is typical, but use the actual output and do not treat an unrelated occupied service as this session.

## 2. Tour

```mermaid
flowchart LR
    A[New session/source checks] --> B[Saved2.25/2.5/2.75eV spectra]
    B --> C[2.5query/fixed-free brightness ranking]
    C --> D[Signed full/zoom residuals]
    D --> E[811/751/750mechanisms]
    E --> F[Local window-SSE report]
```

| Step | Route/action | Show |
|---|---|---|
| Spectra | `BASE/nodes/2.5/zero_onset/index.en.html` | Te2.5,ne10¹⁶m⁻³,beta(0.01,0.1),650–1100nm/8192 detector pixels; stored expected counts |
| Nodes | Select2.25/2.75, then return2.5 | Both amplitude and ratios vary; read each selected vertical scale |
| Ranking | Temperature/brightness comparison anchor | Query stays2.5 and excludes itself; fixed winner2.25, free winner2.75 |
| Residuals | Signed residual plots anchor | Positive candidate high, negative low; dark never scales; mode axes differ |
| Policy/language | Chooseclipped_table, then中文 | Temperature/policy persist; the comparison query remains2.5 |
| Mechanisms | `BASE/mechanisms/811.5311/index.en.html`, then751/750tabs | Existing upper-state/donor accounting; score contribution is not causal proof |
| Intervention | `BASE/mixing/index.en.html` | Saved4s-mixing results, without submitting a new calculation |
| Window accounting | [Local report](../m2/m2_feature_windows.en.md) |811 favors2.75 while750 favors2.25; cancellation creates the net advantage |

Chinese direct entry is`BASE/nodes/2.5/zero_onset/index.zh.html`; mechanism Chinese routes use`index.zh.html`. Downloads retain registered tokens; raw data is not a public web directory.

## 3. Suggested explanation

“The platform displays saved direct-forward spectra and compares neighboring temperatures. Fixed brightness and a free overall scale can favor different candidates. Pixel residuals and regional SSE identify where mismatch remains. The query is2.5eV but excluded from the candidate set, so selecting2.75 does not recover its truth. Mechanism reports add process budgets and controlled-intervention evidence; a residual plot alone cannot identify a rate as wrong.”

[Current project](../project_status.en.md) · [Nodes](../m2/m2_node_platform.en.md) · [Ranking](../m2/m2_node_comparison.en.md) · [Residuals](../m2/m2_pixel_residuals.en.md) · [Mechanisms](../m2/m2_mechanism_platform.en.md) · [Window accounting](../m2/m2_feature_windows.en.md)

## 4. Stop/troubleshoot

- Stop normally withCtrl+C in the launch terminal and wait for state/owned services to close; finish active work first. Do not kill unrelated Python processes.
- Occupied ports: exclusive binding retains ownership rules for8770/8771/8772. Identify and normally close your own previous session or postpone; do not take over another process.
- Source drift/409: inspect the error and new session state; do not rewrite historical hashes. Stop and inspect source changes.
- Missing environment/inventory: preflight fails while preserving files. Restore the prepared environment using existing notes; this launcher does not install/upgrade.
- Existing session: choose a new directory or omit`-SessionDirectory`; no overwrite/implicit resume.
- Slow startup: complete source/archive verification remains costly. `-CheckOnly` is not successful full startup. Keep source guards enabled.

Offline reports/figures remain available: [example spectrum](../../reports/m2_te2p5_forward_20261025_v0.1.1/te2p5.png),[zoom residuals](../../reports/m2_pixel_residuals_20261028_v0.1.0/residuals-zoom.png),[ranking SVG](../../reports/m2_feature_windows_20261028_v0.1.0/ranking-contributions.svg).

## 5. Verification scope

Three real PowerShell planning/rejection tests passed; historical scripts remain unchanged. The [receipt](../../reports/research_demo_evidence_20261028_v0.1.0/validation.json) records complete Python-runtime startup/pages/closure. Interactive terminalCtrl+C, other Windows versions, full suite/CI/installed wheel are not claimed tested; owned Python-runtime closure is checked separately. No new scientific jobs/gates or commit/push.

After this tour, return to a concrete model-development requirement. Candidate physical data retains its prior source boundary; do not automatically grow another residual-accounting branch. Recommended model: Sol high; Luna suits bounded operating text.


Actual results: DM1–DM3 complete: a thin Research-Demo PowerShell launcher calls the existing latest runtime, with CheckOnly, fresh sessions and failure preservation; frozen launcher unchanged.3 real PowerShell tests passed in8.87s; syntax and test Ruff/format passed. Complete Python runtime ready in181.19s, nine tour pages passed and owned shutdown completed with no scientific jobs. Browser Chinese page/policy selection confirmed; English click encountered bounded-session closure, so browser validation is partial while English HTTP passed. Bilingual tour/troubleshooting/offline links complete. InteractiveCtrl+C/mobile/full suite/CI/installed wheel not validated; no new runtime layer/physics/gates or commit/push. Next inspect/connect existing parameterized forward ne/beta usage, implementing only actual gaps. Sol high.
