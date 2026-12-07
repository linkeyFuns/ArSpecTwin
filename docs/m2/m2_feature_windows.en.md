# Feature-window SSE: what changes neighboring-temperature ranking

2026-10-28 · [中文](m2_feature_windows.zh.md)

FW1–FW3 quantifies how regions near750/751/811nm favor different candidates and cancel. It reuses eight RP residuals and the existing D-stage profiled line/25nm attribution. New work covers narrow-window fixed/free brightness accounting. No additional platform runtime layer, forwards or fits.

## 1. Partition and score contract

Each window is nominal air wavelength±0.4nm, left-inclusive/right-exclusive:

| Label | Range/nm | Pixels |
|---|---|---:|
| near750.3869 | [749.9869,750.7869) | 15 |
| near751.4652 | [751.0652,751.8652) | 14 |
| near811.5311 | [811.1311,811.9311) | 15 |
| other | All remaining pixels, including detector endpoint | 8148 |

The partition is disjoint and complete. Width defines accounting, not resolution, a quality gate or physical line separation. Pixel-window SSE contains instrument-propagated mismatch and is not a transition-exclusive causal quantity. D-stage integrated-line scores have different units and brightness factors; keep them separate.

For region g, SSE_g=Σ_g r_i² and its fraction uses that candidate's full SSE. Define delta_g=SSE_g(2.25)−SSE_g(2.75): positive favors2.75eV; negative favors2.25eV. Contributions sum to the original full-score difference without line selection, reweighting or refitting a.

```mermaid
flowchart LR
    A[Eight saved RP pixel residuals] --> B[Disjoint750/751/811 windows and full complement]
    B --> C[Within-candidate SSE shares]
    B --> D[Regional2.25 minus2.75 differences]
    D --> E[Cancellation produces net ranking]
    E -.navigation/comparison, not causal proof.-> F[Existing upper-state/donor/mixing explanations]
    G[Existing D line/25nm results] --> F
```

## 2. Observed saved-data results

Free-brightness differences, incounts²:

| Policy | 750window | 751window | 811window | Other | Full net |
|---|---:|---:|---:|---:|---:|
| zero_onset | −131.004770 | +22.081785 | +358.926655 | −3.911653 | +246.092017 |
| clipped_table | −152.717398 | −11.909581 | +363.136657 | −21.395352 | +177.114326 |

Both policies favor2.75eV near811 and2.25eV near750. The751 contribution changes sign with policy. The net advantage follows cancellation. The largest individual residual pixel near811 is not a substitute for this regional sum-of-squares comparison.

Under fixed brightness all four regions favor2.25eV, with full differences−674530.621132 and−538539.579304counts². Regional competition emerges after amplitude compensation. Candidate fractions use different candidate-specific denominators, so share and net ranking contribution are different quantities.

![Within-candidate shares](../../reports/m2_feature_windows_20261028_v0.1.0/feature-shares.png)

![Regional ranking contributions](../../reports/m2_feature_windows_20261028_v0.1.0/ranking-contributions.png)

Blue denotes2.25eV and orange2.75eV; ranking bars use the beneficiary's color. Fixed/free quantities have different scales: read each axis. Both PNGs were visually inspected; SVGs are available for presentation layouts.

## 3. Connecting existing mechanism explanations

| Accounted region | Existing entry | Distinction |
|---|---|---|
| near811 | [Donor budget](m2_donor_budget.en.md),[controlled4s mixing](m2_mixing_perturbation_results.en.md) | Accounting locates score influence; donor/controlled interventions investigate mechanisms |
| near751 | [751donor ledger](m2_751_donor_budget.en.md),[source compatibility](m2_751_compatibility.en.md) | Existing missing-channel/source limits remain; a regional score cannot infer an unknown rate |
| near750 | [Upper-state budgets](m2_upper_state_budgets.en.md),[mechanism platform](m2_mechanism_platform.en.md) | Shape preference does not prove a process parameter wrong |

The existing mechanism service provides`/mechanisms/750.3869/index.en.html`,`/mechanisms/751.4652/index.en.html`,`/mechanisms/811.5311/index.en.html`. This delivery links reports and explanations without restarting services or adding a page layer.

Four D-stage profiled pixel cases have identical a/SSE to RP; twelve three-line integrated contributions are copied unchanged. D uses the opposite signed-residual convention; only its squared-error scores are reused here.

## 4. Artifacts and verification

The [completed manifest](../../reports/m2_feature_windows_20261028_v0.1.0/feature-windows.manifest.json) binds335 sources/11 outputs:32 partitions,16 ranking contributions,eight closure rows,four legacy pixel checks,twelve reused line records,two PNG/SVG pairs and bilingual results.

The implementation reuses`partition_wavelength_bands`; the new helper only groups seven contiguous segments into three windows plus complement.35 related tests passed in6.08s; three-file Ruff/format and two-implementation mypy passed.

Project-root commands use`.venv-engineering-20261023/Scripts/python.exe -B -X utf8`:

```text
-m pytest tests/test_feature_window_attribution.py tests/test_spectral_residual_attribution.py -q --tb=short --basetemp .pytest-feature-window-20261028 -o cache_dir=.pytest-demo-cache-20261024
-m workflows.build_m2_feature_window_attribution reports/m2_feature_windows_20261028_v0.1.0
reports/m2_feature_window_evidence_20261028_v0.1.0/verify.py
```

Independent Python pixel/bisect reconstruction, without the new partition helper, exactly matches32 SSEs/16 differences and covers8192 pixels in each case. Maximum observed`math.fsum` relative difference is4.3793×10⁻¹⁶. Summed-region versus original full NumPy SSE differs by at most2.3283×10⁻¹⁰counts² from summation order. Differences are retained; the complement is not rewritten to force closure, and no tolerance gate is added. See the [validation receipt](../../reports/m2_feature_window_evidence_20261028_v0.1.0/validation.json).

This is scientific accounting/figure delivery: no platform-source changes or new HTTP/browser/full-suite/CI/installed-wheel validation. No new physical approvals, quality gates or commit/push.

Close this residual-explanation branch here. Next assemble a reproducible demonstration joining existing spectra, rankings, residuals and mechanism entries, reusing launch scripts. Recommended model: Sol high; Luna suits bounded bilingual operating text.
