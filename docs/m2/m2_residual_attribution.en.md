# Local-temperature residuals: line and detector-band contributions

2026-10-26. [中文](m2_residual_attribution.zh.md).

**D1–D3 are complete: profiled residuals concentrate in three integrated lines and two detector bands.**
This analysis reuses C's saved Te=2.5 query, 2.25/2.75 candidates and their saved brightness coefficients. No new rate averages, population solves, spectral forwards, noise or fits. Postprocessing took 6.909 s, excluding implementation, tests and independent verification.

## 1. Scope and method

Conditions remain ne=10¹⁶ m⁻³, external β1s4=0.01 and β1s2=0.1, with the original instrument. Onset policies are separate. Line and pixel domains each retain their own C-stage brightness coefficient; the slightly different coefficients are not interchanged.

```text
r_i = (query_i − dark) − a(candidate_i − dark)
SSE = Σ r_i²
component contribution = r_i²
component share = r_i² / SSE
relative residual = sqrt[SSE / Σ(query_i − dark)²]
```

Positive residual means query exceeds the scaled candidate; negative means the reverse. Dark counts are not multiplied by a. Dark is zero for integrated lines, and 0.020000000000000004 counts/pixel for detector means. Exact-fit shares are conventionally zero; all eight actual accounts have positive SSE.

- Integrated-line account: all 29 branches, with residuals, squares and shares; SSE units (W m⁻² sr⁻¹)².
- Detector account: all 8192 pixels, grouped by center into 18 disjoint25nm bands over650–1100nm. Bands are left-closed/right-open, with the final right edge included; every pixel belongs once. SSE units counts².
- Adjacent contrast: ΔSSE=SSE2.25−SSE2.75, retaining each saved scale. Positive favors2.75eV; negative favors2.25eV.

Bands partition detector coordinates, not physical branches. Broadening, overlap and response weights prevent identifying a pixel-band SSE with an integrated-line SSE. Domain totals are neither added nor compared as equal units. The25nm grouping is a display/accounting choice, not instrument resolution or a quality threshold.

## 2. Dominant integrated lines

Shares below use each candidate's complete29-line SSE as denominator:

| Policy | Te / eV | 811.5311nm | 751.4652nm | 750.3869nm | Combined |
|---|---:|---:|---:|---:|---:|
| zero_onset | 2.25 | 42.99% | 23.75% | 15.42% | 82.16% |
| zero_onset | 2.75 | 35.64% | 24.80% | 20.35% | 80.79% |
| clipped_table | 2.25 | 49.58% | 21.53% | 12.94% | 84.06% |
| clipped_table | 2.75 | 41.48% | 23.00% | 18.14% | 82.62% |

811.5311nm is the largest contributor under both policies. At2.25eV its residual is positive, while751.4652 and750.3869nm are negative; signs reverse at2.75eV. Relative branch proportions still differ after a common brightness correction.
A large share is not evidence of incorrect data or large parameter sensitivity. The present unweighted squared-error measure naturally emphasizes larger absolute residuals.

![Contributions](../../reports/m2_residual_attribution_20261026_v0.1.0/contributions.png)

Left panels show only six lines selected by mean within-candidate share across the two Te candidates; all29 remain in CSV/NPZ. Horizontal categories are sorted by contribution, not equally spaced physical wavelengths. Right panels show all18 detector bands. Each bar is a percentage of its own candidate/domain SSE.

## 3. Detector concentration and opposing contributions

| Policy | Te / eV | 750–775nm | 800–825nm | Combined two | Including825–850nm |
|---|---:|---:|---:|---:|---:|
| zero_onset | 2.25 | 39.87% | 51.86% | 91.72% | 95.11% |
| zero_onset | 2.75 | 46.09% | 44.87% | 90.96% | 95.10% |
| clipped_table | 2.25 | 35.04% | 57.42% | 92.46% | 95.08% |
| clipped_table | 2.75 | 41.92% | 49.81% | 91.73% | 95.10% |

The modest net adjacent-node preference contains opposing regional changes:

| Policy | 800–825nm ΔSSE | 750–775nm ΔSSE | 825–850nm ΔSSE | Full detector netΔSSE |
|---|---:|---:|---:|---:|
| zero_onset | +367.323580 | −115.384121 | −17.546763 | +246.092017 |
| clipped_table | +359.987445 | −171.492408 | −20.881497 | +177.114326 |

Units are counts². Other bands complete the net difference; all94 line/band contrasts are saved. The2.75eV ranking benefits mainly from800–825nm, whereas750–775nm and825–850nm favor2.25eV. This is accounting under the present weighting/candidates/scales, not justification for dropping inconvenient lines, selecting bands after seeing the answer, or claiming statistical separation.

![Signed residuals](../../reports/m2_residual_attribution_20261026_v0.1.0/signed-residuals.png)

Signed curves retain under/overprediction direction; squared-error shares discard it. Read both together.

## 4. Implementation and actual verification

Three new files; C's frozen implementation/data/outputs remain unchanged:

- src/arspectwin/identifiability/spectral_residual_attribution.py: supplied-scale residuals and disjoint wavelength accounting, without fitting.
- workflows/build_m2_residual_attribution.py: completed-parent provenance/output checks, matching-condition extraction, raw tables/figures and bound outputs.
- tests/test_spectral_residual_attribution.py: dark handling, sign, additivity, zero residual, boundary ownership and invalid input.

[Manifest](../../reports/m2_residual_attribution_20261026_v0.1.0/residual-attribution.manifest.json):12outputs/306source bindings;116line,32768pixel,72band,94contrast and8summary rows,plus NPZ,twoPNG/twoSVG and bilingual results. Pixel rows are exactly4cases×8192=32768.

Project-root commands use prefix `& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8`:

```text
-m pytest tests/test_spectral_residual_attribution.py tests/test_deterministic_spectrum_distance.py -q --tb=short --basetemp .pytest-residual-final-20261026 -o cache_dir=.pytest-demo-cache-20261024
-m workflows.build_m2_residual_attribution reports/m2_residual_attribution_20261026_v0.1.0
reports/m2_residual_attribution_verification_20261026_v0.1.0/verify.py
```

38related tests passed in8.24s:24new attribution cases and14existing distance tests. Initial RED was the absent new module; tests then passed. Three files passed Ruff/format; two implementation modules passed mypy with existing `MYPYPATH=src`, `--follow-imports=silent --explicit-package-bases`. Initial long strings/dictionary-list type annotations were fixed without ignores or new gates.
Self-review removed the last-edge assignment only in memory; the boundary test failed as expected and detected the defect. Source bytes remained unchanged. [Mutation evidence](../../reports/m2_residual_attribution_verification_20261026_v0.1.0/mutation.json) is separate from the38normal passing tests.

[Independent verification](../../reports/m2_residual_attribution_verification_20261026_v0.1.0/verification.json) passed all source/output hashes,eight residual accounts,18-band pixel coverage and94contrasts. It calls no production attribution helper, independently computes longdouble residuals and squared sums,checks individual residuals against a derived floating-point roundoff envelope,and reconciles saved C scores. Algebra-consistency tolerances are not research-accuracy requirements. C lineage/output hashes match unchanged.
Both PNGs were visually inspected. Full repository tests,CI,live services,physical causality,experimental accuracy and line-selection efficacy are unverified. No commit/push.

## 5. Project position and next recommendation

```mermaid
flowchart LR
    A[15-state CR / 29-line forwards: operating] --> B[Direct noninteger Te nodes: complete]
    B --> C[2.5 holdout / adjacent-node comparison: complete]
    C --> D[Line and band residual accounts: completed here]
    D --> E[Proposed: three dominant upper-state population/flux budgets]
```

The project has advanced from observing adjacent-temperature confusion to locating which branches/bands dominate it. The physical process causing the mismatch remains unidentified.
Next recommendation: use saved process rates,populations and matrices to construct incoming/outgoing budgets for the three dominant upper levels at2.25/2.5/2.75eV. Compare ground/stepwise excitation,mixing and radiation only where the actual topology connects those states,without presupposing dominance. This needs no new integrals or CR but was not performed here. It does not imply that missing physics is resolved. RecommendSol high reasoning. Mermaid source was not separately rendered; PNG/SVG figures are actual outputs.
