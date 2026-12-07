# One-factor responses under two onset policies

2026-10-28 · [中文](onset_policy_controls.zh.md)

PC1–PC3 adds the three missingclipped_table controls atTe2.5eV: density×2,beta1s4×2,beta1s2×2. The three completedzero_onset controls are reused unchanged. Only three new CR/forwards and zero rate averages. Each policy uses its own storedne10¹⁶m⁻³,beta(0.01,0.1) reference; references are not exchanged.

## Results

| Only change | zero signal ratio | clipped signal ratio | zero normalized-shape difference/% | clipped normalized-shape difference/% |
|---|---:|---:|---:|---:|
| Density×2 | 2.03151048 | 2.03932965 | 0.926962 | 1.187541 |
| beta1s4×2 | 0.99225922 | 0.99032012 | 0.474510 | 0.613233 |
| beta1s2×2 | 0.99966714 | 0.99959409 | 0.0271483 | 0.0340626 |

Signal ratio subtracts common dark; normalized shape divides each signal by its own total before relative L2. Definitions follow the [previous step](one_factor_controls.en.md), without brightness fitting. Density increases total signal and each beta slightly decreases it under both policies. The ordering of these finite doubling shape responses is retained, with largerclipped_table values. Policies are not physical truth bounds or confidence intervals.

![Policy comparison](../../reports/m2_onset_controls_20261028_v0.1.0/policy-controls.png)

Rows are parameter controls; bluezero_onset/orangeclipped_table. Left=(signal ratio−1)×100%; right=normalized-shape relative L2×100%. Row axes differ. Percentages are not temperature error or experimental accuracy.

## Not all line-ratio directions persist

Source-integral811.5311/750.3869 changes against each policy reference:

| Control | zero_onset/% | clipped_table/% |
|---|---:|---:|
| Density×2 | +0.837995 | +1.212311 |
| beta1s4×2 | −0.419510 | −0.613049 |
| beta1s2×2 | −0.00147892 | +0.00394882 |

The tinybeta1s2 response flips sign.751.4652/750.3869 retains direction in these cases; all twelve records remain in CSV. Consistent total-signal direction does not imply invariant line ratios. The flip alone does not establish a cross-section/rate error.

These are conditional finite changes at one temperature/start point, not local derivatives, identifiability proof or experimental precision. The reduced neutral-argon model and source-review limits remain unchanged.

## Run/construction

From project root:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.compare_m2_onset_controls reports/<new-policy-output>
```

Output must not exist. The workflow admits the exact registered old manifest and all sources/outputs, constructs matchingclipped_table requests and calls the original single-condition runner. Checkpoints retain completed cases; a final root manifest closes status. Failed directories are preserved without implicit replay.

The [completed manifest](../../reports/m2_onset_controls_20261028_v0.1.0/onset-controls.manifest.json) binds361 sources/44 recursive outputs: complete new case data,three requests,six metric rows,three policy comparisons,twelve ratios,PNG/SVG and bilingual notes. The threezero_onset metric rows are copied field-for-field without recalculation. No new physical model/web layer.

## Verification

Project-root commands use`.venv-engineering-20261023/Scripts/python.exe -B -X utf8`:

```text
-m pytest tests/test_onset_control_comparison.py tests/test_single_factor_response.py -q --tb=short --basetemp .pytest-policy-controls-20261028 -o cache_dir=.pytest-demo-cache-20261024
reports/m2_onset_control_evidence_20261028_v0.1.0/verify.py
```

19 focused tests passed in6.37s; two-file Ruff/format and one-implementation mypy passed. One initial long line was corrected. A direction flip is a reportable result, not a failing quality gate; mismatched coordinates/policy and nonfinite values are rejected.

Independent361-source/44-output,single-coordinate,417-rate and three exact matrix checks passed; changed-process counts remain108/1/1. Independent scalar metrics differ by at most4.441×10⁻¹⁶ absolutely; three reusedzero rows equal the original CSV. PNG visually inspected. See the [receipt](../../reports/m2_onset_control_evidence_20261028_v0.1.0/validation.json).

Scope remainsTe2.5,two policies,three doubling controls. No new web/full-suite/CI/installed-wheel/cross-platform checks, quality gates,physical approvals or commit/push.

Next expose existing noninteger configuration through web submission/result viewing, reusing the runner/artifact contract. Recommended model: Sol high reasoning.
