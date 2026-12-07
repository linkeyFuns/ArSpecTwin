# Covered-table contribution of 1s4→2p5 and saved supply scales

2026-10-27 · R751-1–3 · [中文](m2_751_covered_rate.zh.md)

Three covered-interval Maxwellian contributions and six saved-baseline comparisons completed in 2.48 s. **The covered contribution is 1.310–1.428×10⁻¹³ m³/s: 0.82–1.36 times included stepwise supply, or 1.09–1.19% of all modeled supply at fixed saved populations.** This supports prioritizing source verification for the missing channel. It is not a computed 751 nm radiance change, error bound or physical lower bound.

## Method adjustment and existing constraints

The original 31-point table spans 1.650–1000 eV, with nominal threshold 1.649 eV and atomic gap 1.64944538 eV. These fields remain distinct. The original `average_ngfsrdw_maxwellian` rejects a first sample above threshold before either onset policy is applied. The [existing plan](../../tasks/plan.md) forbids zero filling and extrapolation; that rule remains enforced.

Consequently, the proposed two complete averages were not run. This increment computes only the original table's covered interval and records six original-integrator rejections. The two policy names refer to existing baseline supply scales, **not two repaired total coefficients** for this table.

The raw validity check and atomic mapping bind `lxcat-277a3e5d5e18d0ce`, 1s4/J1→2p5/J0. Raw arrays, threshold, production integrator and 34 admitted stepwise pairs are unchanged. Original linear segments are integrated only from their first to last sample:

```text
k_covered(T) = (2/√π) √(2e/m_e) T^(−3/2)
               × integral[1.650..1000eV] sigma_table(E) E exp(−E/T) dE
E,T in eV; sigma in m²; output in m³/s.
```

Here e converts eV to J. Sigma scaling and quadrature settings follow the existing implementation. No threshold node or out-of-table cross section is added. The product is `covered_interval_diagnostic`, not a production `PairedRate`; `eligible_for_temperature_rate_selection=false`. Gap, tail and total-rate fields remain null.

The uncovered gap's Maxwellian energy probability is 1.744–2.063×10⁻⁴. It is not a missing-rate bound because cross section and speed enter the rate. Tiny tail probability likewise supplies no independent tail-rate bound. Quadrature error describes numerical integration only; source cross-section uncertainty is unverified.

## Results

The covered contribution is shared across both baseline policies:

|Te/eV|Covered contribution,m³/s|Quadrature absolute-error estimate,m³/s|
|---:|---:|---:|
|2.25|1.3100799×10⁻¹³|1.45×10⁻²⁷|
|2.50|1.3736559×10⁻¹³|1.53×10⁻²⁷|
|2.75|1.4283217×10⁻¹³|1.59×10⁻²⁷|

Multiplying by saved `ne f_1s4` gives a fixed-population diagnostic flux:

|Baseline policy|Te/eV|Covered flux / included stepwise|Covered flux / all modeled inflow|
|---|---:|---:|---:|
|zero_onset|2.25|0.9073|1.0861%|
|zero_onset|2.50|0.8570|1.1017%|
|zero_onset|2.75|0.8184|1.1218%|
|clipped_table|2.25|1.3570|1.1622%|
|clipped_table|2.50|1.2554|1.1761%|
|clipped_table|2.75|1.1770|1.1949%|

The curves differ because their saved populations and reference supplies differ, not because this table has two onset fills.

![Covered contribution relative to saved supply](../../reports/m2_751_covered_rate_20261027_v0.1.0/covered-comparison.png)

This channel is comparable to existing stepwise supply within the original-table, fixed-population diagnostic. A real channel changes forward and reverse processes, donor and upper populations through feedback. None of that feedback was solved here. The right column is not a 751 nm intensity increment, and the diagnostic does not establish the original cross sections as physical truth.

## Artifacts and actual checks

- [Covered JSON](../../reports/m2_751_covered_rate_20261027_v0.1.0/covered.json) / [CSV](../../reports/m2_751_covered_rate_20261027_v0.1.0/covered.csv):three partial integrals,probability diagnostics and unknown fields.
- [Comparison JSON](../../reports/m2_751_covered_rate_20261027_v0.1.0/comparisons.json) / [CSV](../../reports/m2_751_covered_rate_20261027_v0.1.0/comparisons.csv):six fixed-population comparisons,`feedback_solved=false`.
- [Strict rejections](../../reports/m2_751_covered_rate_20261027_v0.1.0/strict-rejections.json):six checks preserving original admission behavior.
- [Request](../../reports/m2_751_covered_rate_20261027_v0.1.0/request.snapshot.json):identities,energy limits,31-point metadata and no-array-copy declaration.
- [Manifest](../../reports/m2_751_covered_rate_20261027_v0.1.0/751-covered.manifest.json):354sources/eight outputs,three partial integrals,zero complete averages/CR/forwards.
- [Independent verification](../../reports/m2_751_covered_verification_20261027_v0.1.0/verification.json):analytic linear-segment integrals using incomplete-gamma moments,without calling the new quadrature function.

Commands ran from the project root with `.venv-engineering-20261023/Scripts/python.exe -B -X utf8`; interpreter arguments follow. Pytest and the workflow used root `PYTHONPATH`; mypy used `MYPYPATH=src`.

```powershell
-m pytest tests/test_751_covered_rate.py tests/test_ngfsrdw_stepwise.py::test_average_rejects_missing_interval_tail_or_invalid_controls tests/test_ngfsrdw_stepwise.py::test_clipped_constant_sigma_matches_independent_maxwellian_integral tests/test_ngfsrdw_stepwise.py::test_zero_onset_changes_only_threshold_to_first_above_sample -q
-m ruff check workflows/build_m2_751_covered_rate.py tests/test_751_covered_rate.py reports/m2_751_covered_verification_20261027_v0.1.0/verify.py
-m ruff format --check workflows/build_m2_751_covered_rate.py tests/test_751_covered_rate.py reports/m2_751_covered_verification_20261027_v0.1.0/verify.py
-m mypy --follow-imports=silent --explicit-package-bases workflows/build_m2_751_covered_rate.py
workflows/build_m2_751_covered_rate.py reports/m2_751_covered_rate_20261027_v0.1.0
reports/m2_751_covered_verification_20261027_v0.1.0/verify.py
```

17 focused tests passed in 4.89 s; three-file Ruff/format and one-workflow mypy passed. Independent checks passed for 354 sources, eight outputs, three analytic integrals, six rejections and six comparisons. The maximum analytic/quadrature relative difference is 1.47×10⁻¹⁵: numerical agreement rather than scientific accuracy. The PNG was visually inspected. Initial 10 RED failures preceded implementation. No production rejection rule, gate or ignored test was changed.

No 34-channel replay, complete new average, CR, spectrum, reverse coefficient, fitting, full suite or CI ran. No approval, input promotion, commit or push was performed.

## Progress and next step

The formerly unquantified supply gap now has an actual covered-table diagnostic supporting priority source verification, while its total coefficient remains unknown.

Next verify provider information: rounding of threshold and grid, unexported 1.649–1.650 eV samples, physical onset behavior and uncertainty. If suitable starting data are obtained, use the existing strict integrator, detailed balance and six-baseline CR comparison. If a new onset model is needed, prepare a separate review draft before changing any rule or raw table. No external message was sent and no new search or model was started this increment. Recommended model: Sol high reasoning.
