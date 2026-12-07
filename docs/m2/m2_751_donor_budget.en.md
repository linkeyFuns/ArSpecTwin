# 751 nm donor ledger and conditional scales for the missing channel

2026-10-27 · D751-1–3 · [中文](m2_751_donor_budget.zh.md)

Six saved cases atTe2.25/2.5/2.75eV and both existing onset policies were decomposed in2.69s of postprocessing. **Ground excitation accounts for98.63–99.14% of modeled inflow; included stepwise supply accounts for0.86–1.37%.** Within that included stepwise component,1s5 contributes91.01–92.44%. The missing1s4→2p5 channel remains unknown; these percentages do not establish the true total stepwise contribution.

## Scope and method

Following the conditional weak-loss result, this increment examines supply to2p5. [Previous result](m2_weak_radiative_branch.en.md). It reads the original six139-process baselines, not populations from the weak-branch intervention. Fixed ne10¹⁶m⁻³, β1s4=.01 and β1s2=.1 are retained. No new averaging, CR, spectra, fitting, brightness compensation, interpolation or scan ran.

For donor i:

```text
F_i = r_i f_i = ne k_i f_i
f_i: normalized population fraction per total Ar
r_i: first-order rate, s^-1; k_i: coefficient, m3/s
F_i: transfer frequency per total Ar, s^-1, not absolute density flux
Included-stepwise share = F_i / sum(included stepwise inflow)
All-modeled-incoming share = F_i / sum(all modeled inflow)
```

The [new workflow](../../workflows/build_m2_751_donor_budget.py) reuses `population_flux_budget`, requires four identified donors and one explicit missing pair, and rejects duplicate links, undeclared absence or invalid density. For the absent pair, modeled flux is zero because no process is present; its physical rate/flux and shares stay null. No physical ground-truth flux is asserted for any row. The saved811 dominant-donor records are reused and cross-checked against their original upper-state ledger.

## Results

|Policy|Te/eV|Included stepwise / all modeled inflow|1s5 / included stepwise|1s3 / included stepwise|1s2 / included stepwise|
|---|---:|---:|---:|---:|---:|
|zero_onset|2.25|1.1971%|92.1601%|6.8634%|0.9765%|
|zero_onset|2.50|1.2855%|92.2962%|6.8109%|0.8929%|
|zero_onset|2.75|1.3707%|92.4444%|6.7299%|0.8257%|
|clipped_table|2.25|0.8564%|91.0069%|7.4503%|1.5428%|
|clipped_table|2.50|0.9369%|91.3024%|7.3247%|1.3729%|
|clipped_table|2.75|1.0152%|91.5807%|7.1793%|1.2400%|

The modeled1s2 first-order excitation rate is approximately407–493s⁻¹, larger than1s5's15–16s⁻¹, but its population is much smaller. Rates alone do not rank donor supply.

![Two distinct denominators for751 upper-state supply](../../reports/m2_751_donor_budget_20261027_v0.1.0/751-donors.png)

Top panels normalize all modeled inflow; bottom panels expand only included stepwise supply. A100% stack represents modeled channels only; missing1s4 is not assigned a known zero physical share.

For comparison, saved811 upper-state stepwise shares atTe2.5eV are approximately55.63% under zero_onset and47.53% under clipped_table. Its dominant donor is also1s5. These lines depend differently on the existing stepwise network. [Reused811 records](../../reports/m2_751_donor_budget_20261027_v0.1.0/reference-811.csv).

## Conditional missing-rate comparators

The1s4→2p5 export still has nominal threshold1.649eV and first sample1.650eV. Without estimating missing cross sections, fix the saved1s4 population and calculate:

```text
k_equal_stepwise = existing stepwise inflow / (ne f_1s4)
k_equal_total = all modeled inflow / (ne f_1s4)
```

|Policy|Te/eV|k matching existing stepwise,m³/s|k matching all modeled inflow,m³/s|
|---|---:|---:|---:|
|zero_onset|2.25|1.4439×10⁻¹³|1.2062×10⁻¹¹|
|zero_onset|2.50|1.6028×10⁻¹³|1.2468×10⁻¹¹|
|zero_onset|2.75|1.7453×10⁻¹³|1.2733×10⁻¹¹|
|clipped_table|2.25|9.6541×10⁻¹⁴|1.1273×10⁻¹¹|
|clipped_table|2.50|1.0942×10⁻¹³|1.1680×10⁻¹¹|
|clipped_table|2.75|1.2135×10⁻¹³|1.1953×10⁻¹¹|

A future coefficient at the left-hand scale would match current stepwise supply at fixed populations. It would not double751 radiance: included stepwise is only about1% of modeled supply, and a new coupled channel changes populations and reverse flows. The right-hand scale is neither a predicted coefficient nor a physical upper bound.

These are mathematical comparators, not quality gates, admission criteria, confidence intervals, sensitivity solves or recommended rates. A zero missing-donor population produces null comparators rather than infinity.

## Deliverables and verification

- [Donor JSON](../../reports/m2_751_donor_budget_20261027_v0.1.0/donors.json) / [CSV](../../reports/m2_751_donor_budget_20261027_v0.1.0/donors.csv):24 rows,18 included/six missing.
- [Summary JSON](../../reports/m2_751_donor_budget_20261027_v0.1.0/summary.json) / [CSV](../../reports/m2_751_donor_budget_20261027_v0.1.0/summary.csv):six cases/12 comparators.
- [Gap record](../../reports/m2_751_donor_budget_20261027_v0.1.0/gap.json):original exclusion/fixed conditions/unknown fields.
- [Manifest](../../reports/m2_751_donor_budget_20261027_v0.1.0/751-donors.manifest.json):342 source bindings/eight outputs/zero new solves.
- [Independent verification](../../reports/m2_751_donor_verification_20261027_v0.1.0/verification.json):direct original-table products, denominators, nulls, comparators and811 reuse.

Commands ran from the project root with `.venv-engineering-20261023/Scripts/python.exe -B -X utf8`. Below are interpreter arguments. Pytest/workflow used project-root `PYTHONPATH`; mypy used `MYPYPATH=src`.

```powershell
-m pytest tests/test_751_donor_budget.py tests/test_population_flux_budget.py -q
-m ruff check workflows/build_m2_751_donor_budget.py tests/test_751_donor_budget.py reports/m2_751_donor_verification_20261027_v0.1.0/verify.py
-m ruff format --check workflows/build_m2_751_donor_budget.py tests/test_751_donor_budget.py reports/m2_751_donor_verification_20261027_v0.1.0/verify.py
-m mypy --follow-imports=silent --explicit-package-bases workflows/build_m2_751_donor_budget.py
workflows/build_m2_751_donor_budget.py reports/m2_751_donor_budget_20261027_v0.1.0
reports/m2_751_donor_verification_20261027_v0.1.0/verify.py
```

Final20 tests passed in5.20s; three-file Ruff/format and one-workflow mypy passed. Independent checks passed342sources/eight outputs,24 donor rows,18 products,six null rows,12 comparators andsix reused811 records. The figure was visually inspected. Initial seven RED failures preceded implementation; one mypy list annotation was fixed without ignores/relaxed gates. A read-only guessed811 filename was resolved to actual `dominant-link.csv`; no source file changed.

No new averaging,CR,spectrum,fitting,full suite or CI ran. Physical inputs,frozen sources and approvals remain unchanged. No commit/push.

## Progress and next step

Both751 supply and conditional weak-loss sides now have quantitative evidence. Software traceability and accounting do not establish coverage of excluded physical channels.

Next proposal: evaluate the existing1s4→2p5 cross-section table in an isolated research copy,keeping its uncovered threshold interval explicit and retaining the two existing onset assumptions. Compare rate magnitudes against these reference scales before deciding on a full coupled CR comparison. That averaging/channel insertion has not run; production admission rules remain unchanged. Recommended model:Sol high reasoning for threshold assumptions and detailed balance.
