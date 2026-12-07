# One-factor density and beta spectral responses

2026-10-28 · [中文](one_factor_controls.zh.md)

OF1–OF3 holdsTe2.5eV,zero_onset,instrument/gas/path fixed and doubles density,beta1s4,beta1s2 separately against the savedne10¹⁶m⁻³,beta(0.01,0.1) reference. Three CR/three forwards/zero new rate averages through the existing single-condition entry; no baseline recomputation.

## Conditions and observations

| Control | Only change | Total signal/reference | Normalized-shape relative L2/% | Peak expectation/counts per pixel |
|---|---|---:|---:|---:|
| ne_x2 | ne2×10¹⁶m⁻³ | 2.03151048 | 0.926962 | 1608.2217 |
| beta4_x2 | beta1s4=0.02 | 0.99225922 | 0.474510 | 789.3661 |
| beta2_x2 | beta1s2=0.2 | 0.99966714 | 0.0271483 | 794.1749 |

For reference q,control c,known dark d, letQ=q−d,C=c−d. Signal ratio=ΣC/ΣQ; fixed relative L2=‖C−Q‖/‖Q‖; normalized-shape difference=‖C/ΣC−Q/ΣQ‖/‖Q/ΣQ‖. Pure proportional brightness has zero shape difference. These deterministic metrics are not temperature errors, confidence or gates. No brightness/physical refitting.

```mermaid
flowchart LR
    A[SavedTe2.5 reference] --> B[Only density×2]
    A --> C[Only beta1s4×2]
    A --> D[Only beta1s2×2]
    B --> E[Existing139-process CR/instrument]
    C --> E
    D --> E
    E --> F[Signal/normalized shape/29lines/15populations/two ratios]
```

![One-factor source-line and detector-shape responses](../../reports/m2_one_factor_controls_20261028_v0.1.0/controls.png)

Left: all29 source-branch radiance percentage changes, including source lines outside the detector window. Right: dark-subtracted,sum-normalized pixel differences in percentage points, not counts. Rows use different vertical scales.

## Interpretation

Doubling density doubles108 electron rates while29 spontaneous rates and two resonance returns remain unchanged. Collision/radiation competition therefore changes: total signal is not exactly doubled and shape is not invariant.

Each beta control changes exactly one effective resonance return rate, propagating through coupled populations into other states/lines. Beta1s4 has a larger effect here; this does not establish universal negligibility of beta1s2, a local derivative or unique parameter recovery.

Source-integral line-ratio changes:

| Control | 811.5311/750.3869 change/% | 751.4652/750.3869 change/% |
|---|---:|---:|
| ne_x2 | +0.837995 | −0.368879 |
| beta4_x2 | −0.419510 | +0.191019 |
| beta2_x2 | −0.00147892 | +0.00662775 |

These are source integrated-radiance ratios, not detector peak ratios. The prior joint density/beta1s4 change produced peak1588.7739; density alone gives1608.2217, motivating isolated controls. The reduced neutral-argon model and source-review limits remain unchanged.

## Usage and outputs

From project root:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.build_m2_one_factor_controls reports/<new-control-output>
```

Output must not exist. The workflow writes three JSON requests and invokes`run_m2_noninteger_node.run`, retaining each complete case. A checkpoint records completed cases; the final manifest closes status. Failures preserve existing outputs without overwrite/implicit resume.

The [completed manifest](../../reports/m2_one_factor_controls_20261028_v0.1.0/one-factor.manifest.json) binds314 sources/45 recursive outputs, including three metric rows,87 source-line responses,45 population responses,six line ratios,PNG/SVG,complete case data and bilingual notes. Raw cross-section arrays are not copied.

## Verification

Project-root commands use`.venv-engineering-20261023/Scripts/python.exe -B -X utf8`:

```text
-m pytest tests/test_single_factor_response.py tests/test_noninteger_node.py -q --tb=short --basetemp .pytest-one-factor-20261028 -o cache_dir=.pytest-demo-cache-20261024
reports/m2_one_factor_evidence_20261028_v0.1.0/verify.py
```

22 tests passed in8.30s; three-file Ruff/format and two-implementation mypy passed. Initial unused imports,long line and checkpoint-dictionary inference were corrected. Independent checks confirm exactly one changed coordinate per request,all139 rates in each case and exact matrix reconstruction. Changed-process counts are108/1/1. Independent scalar metric reconstruction differs by at most8.882×10⁻¹⁶ absolutely, reported without a new tolerance.314 sources/45 outputs verified; PNG visually inspected. See the [receipt](../../reports/m2_one_factor_evidence_20261028_v0.1.0/validation.json).

Full execution covers only three doubling controls atTe2.5/zero_onset. Other temperatures/policy/ranges are not claimed equivalent. Web integration,full suite,CI,installed wheel and experimental precision were not tested. No new physical approvals,gates or commit/push.

Next repeat these three controls underclipped_table to compare response direction/magnitude, reusing the existing entry without a full parameter scan. Recommended model: Sol high reasoning.
