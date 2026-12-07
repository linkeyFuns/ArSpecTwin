# M2 process balance changes for joint parameters and onset policies

2026-10-30 · [中文](m2_balance_changes_20261030.zh.md)

This slice strengthens physical-kernel diagnostics: a reusable same-topology endpoint comparison accounts for process flux changes. Four saved cases supply three contrasts. No CR physics or solve was added. Accounting explains changes within the existing model; it does not establish completeness or scientific suitability of the physical inputs.

## Principle and interface

For a directed process i→j, normalized flux is F=r fᵢ. The single-particle transfer frequency r has units s⁻¹ and fᵢ is the donor fraction under the same total-population reference. F is therefore per total model particle per second, not a volumetric reaction rate in m⁻³ s⁻¹.

The exact endpoint identity is

$$\Delta F=\overline f_i\,\Delta r+\overline r\,\Delta f_i.$$

Bars denote arithmetic endpoint means. The terms describe rate and donor-population changes. They can cancel; no fractions of a near-zero net change are formed and no independent causal interpretation is assigned.

The new [compare_population_balances](../../src/arspectwin/kinetics/population_balance_change.py) reuses existing single-process decomposition and validation. Inputs are stable state IDs, two population vectors and two RateProcess inventories. Process IDs are aligned; missing processes or changes of endpoints/group/type are rejected, while input reordering is allowed. Outputs contain process components and each state's endpoint net balances, net change and floating-point decomposition discrepancy.

Explicit losses are included; external source vectors are excluded. Nonstationary endpoints retain their net imbalance. Normalization, the common physical reference and provenance remain the caller's responsibility. Missing channels cannot be inferred from the accounts.

## Saved contrasts

Tₑ=2.5 eV; each policy baseline has nₑ=10¹⁶ m⁻³ and β=(0.01,0.1), with joint coordinates nₑ=2×10¹⁶ m⁻³ and β=(0.02,0.2). All four cases have15 states/139 processes. Contrasts are baseline→joint within each policy and zero_onset→clipped_table at the joint coordinates. Inputs and earlier spectral metrics are documented in the [matched-policy comparison](../notes/joint_policy_comparison_20261030.en.md).

| Population ratios | zero_onset joint/baseline | clipped_table joint/baseline |
|---|---:|---:|
| Four4s states |0.9999184–1.0000002|0.9998897–1.0000040|
| Ten4p states |1.9993906–1.9998790|1.9992540–1.9998605|

The4s donors remain nearly unchanged while emitting4p populations nearly double together. This supplies the population-level explanation of the earlier approximately doubled brightness with almost unchanged normalized shape. Scaling is approximate: fixed spontaneous rates and density-dependent collisions do not share one global multiplier, so exact scaling symmetry is not established.

Across policies at joint coordinates, four4s ratios are0.7171750,1.0637686,0.7798609,0.9544364, ordered as the lower4s J=2/1 and higher4s J=0/1 states; stable IDs are in CSV. Ten4p ratios span approximately0.8456353–0.9990619, inconsistent with one common brightness factor. This is compatible with the previous7.478009% normalized-shape difference.

The largest absolute net process-flux change is lower4s J=2→J=1 upward mixing. Its rate-change component is+0.1786653194 and donor-population component−0.1145670652, giving+0.0640982542 per total model particle per second. This demonstrates cancellation directly. Absolute-flux ranking is not a ranking of causal influence on a particular spectral line; the latter requires controlled intervention.

## Artifacts and reuse

The [result directory](../../reports/m2_balance_changes_20261030_v0.1.0) contains417 process-change rows,45 state-balance rows,45 population-ratio rows and a summary. The [manifest](../../reports/m2_balance_changes_20261030_v0.1.0/balance-changes.manifest.json) binds469 sources and four outputs. Parent manifests/output hashes are checked before reading and sources rechecked before completion. Existing output directories are rejected. Historical artifacts and raw cross-section arrays were not copied or altered.

Executed successfully from the project root:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -X utf8 -m workflows.build_m2_balance_changes reports/m2_balance_changes_20261030_v0.1.0
```

Use a new directory for another run. All four139-process matrices reconstruct their saved matrices elementwise exactly. Signed process sums are checked against matrix-vector products at both endpoints. Maximum decomposition discrepancies for the three contrasts are1.54×10⁻¹⁶,1.31×10⁻¹⁶,7.99×10⁻¹⁷ s⁻¹; maximum endpoint residual is8.05×10⁻¹⁶ s⁻¹. The1e−12 arithmetic comparison tolerance is not a new scientific quality gate.

## Validation and limits

Executed with the isolated interpreter above: `python -X utf8 -m pytest tests/test_population_balance_change.py tests/test_rate_population_change.py tests/test_population_flux_budget.py -q --tb=short`:33 passed in7.48s. Coverage includes analytic two-state balance, reordered processes, missing/topology-change rejection, explicit losses, nonstationary balances, invalid populations and overflow on a process disconnected from the first state. Ruff and format checks passed for all three new files; mypy passed for the new kernel/workflow. Initial workflow mypy failed on loop-variable type reuse and was fixed before running the workflow. Exploratory encoding/field-access errors did not affect artifacts.

Self-review followed code-review-and-quality across correctness, readability, architecture, path/output boundaries and scale; no blocking issue found, no independent review. Full suite, CI, cross-platform, web and installed-wheel checks were not run. No experimental validation, rate averages, CR solves, spectrum forwards or automatic commit/push occurred.

Next priority: design one small controlled intervention on the identified4s mixing path to test its contribution to cross-policy upper-state differences. This slice supplies endpoint accounts only; that intervention has not run. Recommended model: Sol with high reasoning for physical intervention design and numerical implementation.
