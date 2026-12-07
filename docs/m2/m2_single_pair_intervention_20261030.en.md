# Controlled intervention on one4s mixing pair at joint coordinates

2026-10-30 · [中文](m2_single_pair_intervention_20261030.zh.md)

Following the [balance-change accounts](m2_balance_changes_20261030.en.md), this slice tests the lower4s J=2↔J=1 pair with the largest absolute flux change. Intervention on this path noticeably changes each policy's spectrum, but does not eliminate the cross-policy shape difference over this finite range.

## Question, conditions and computation

Fix Tₑ=2.5 eV,nₑ=2×10¹⁶ m⁻³,β=(0.02,0.2), with15 states,139 processes,29 optical branches and the same instrument request. Stable state IDs are `ar-i-level-6d4b0125ffa8` and `ar-i-level-f4ac4537279e`. Multiply only the forward/reverse mixing frequencies by α=0.8 or1.25; the other137 frequencies remain exactly unchanged. The common factor preserves the saved directional ratio; physical validity of detailed balance still depends on the original rate model.

These positive finite interventions are not cross-section error estimates. Reuse both savedα=1 policy baselines; run four new CR solves/four full forwards and zero rate averages,noise frames or parameter fits. Cross-policy comparisons use the sameα. Earlier H2 cases have different density/β and three/six-pair scopes and cannot replace these single-pair cases.

The new [workflow](../../workflows/build_m2_single_pair_intervention.py) reuses existing `scale_4s_mixing_pairs` and `execute_case`; no duplicate solver,emissivity or instrument backend is introduced. Each case saves state/process/NPZ checkpoints and attempt/success counts. Failures preserve completed children and existing directories are rejected.

## Results

Changes below refer to each policy's ownα=1 joint baseline. Known dark counts are subtracted before total-signal and sum-normalized relative-L₂ metrics. Integrated line radiances and pixel metrics remain separate.

| Policy |α|Signal change / %|Shape relative L₂ / %|811.5311 nm line change / %|
|---|---:|---:|---:|---:|
|zero_onset|0.8|+3.284573|2.919750|+6.664542|
|zero_onset|1.25|−3.212164|3.047047|−6.517621|
|clipped_table|0.8|+3.125785|3.083957|+6.927075|
|clipped_table|1.25|−2.908295|3.047705|−6.445095|

No case has saturated pixels. Both policies respond in the same direction: strengthening this pair decreases the811 line here; weakening it increases the line. This finite result is not a monotonicity theorem for arbitrary temperatures/densities.

|Matchedα cross-policy contrast|Shape relative L₂ / %|clipped/zero signal ratio|
|---|---:|---:|
|0.8|7.304779|0.9199482|
|1(saved baseline)|7.478009|0.9213647|
|1.25|7.487805|0.9242573|

The pair has appreciable spectral influence, while jointly perturbing it in both policies leaves approximately7.3%–7.5% shape differences. Sensitivity of this path does not establish that it alone explains the complete policy difference. Residual mismatch is not allocated to other channels or treated as independent causal fractions. No temperature ordering,continuous parameter recovery or global-identifiability claim is made.

## Evidence and execution

The [artifacts](../../reports/m2_single_pair_20261030_v0.1.0) contain four cases,responses,116 line integrals,60 populations and three cross-policy contrasts. The [manifest](../../reports/m2_single_pair_20261030_v0.1.0/single-pair.manifest.json) records467 sources/17 outputs and four successful solves/forwards. [Independent verification](../../reports/m2_single_pair_evidence_20261030_v0.1.0/verification.json) checks all source/output hashes,exactly two changed rates per case,paired scaling,longdouble matrix reconstruction,normalization/stationary residuals,116 line-ratio/upper-population identities,four within-policy pixel shapes and three cross-policy metrics. It does not independently replay detector convolution or repeat any solve.

Working directory: project root; interpreter `.venv-engineering-20261023/Scripts/python.exe`. Final executed commands:

```text
-X utf8 -m pytest tests/test_single_pair_intervention.py tests/test_mixing_perturbation.py tests/test_mixing_perturbation_workflow.py tests/test_single_factor_response.py -q --tb=short --basetemp .pytest-single-pair-20261030-v1 --junitxml reports/m2_single_pair_evidence_20261030_v0.1.0/tests.xml
-X utf8 -m workflows.build_m2_single_pair_intervention reports/m2_single_pair_20261030_v0.1.0
-X utf8 reports/m2_single_pair_evidence_20261030_v0.1.0/verify.py
```

The verifier requires `PYTHONPATH=.;src`. Another scientific run requires a new output directory.48 tests passed in8.22s,including five new selector tests and existing paired scaling,failure retention and signal-metric tests; [XML](../../reports/m2_single_pair_evidence_20261030_v0.1.0/tests.xml) is retained. Ruff/format passed for two new files; workflow mypy passed with the documented `MYPYPATH=src` and `--follow-imports=silent --explicit-package-bases` invocation. Verifier Ruff passed.

Failures: initial mypy omitted the project type-search path and reported import/type errors; documented invocation plus the new plan annotation resolved them. Initial pytest yielded38 passes/10 temp-directory creation errors; project-local basetemp yielded48 passes. Direct verifier execution initially lacked the workflows import path; setting PYTHONPATH resolved it. Static long-line issues were fixed. Failure summaries are retained separately; historical results were not modified.

Self-review covered correctness,reuse,readability,output safety and the four-case budget; no blocking issue found,no independent code review. Full suite/CI/browser/installed-wheel/cross-platform and experimental validation were not performed. No new quality gates or automatic commit/push. Existing34/40 stepwise coverage and prescribedβ closure limits remain.

## Next

Prioritize physical completeness: identify applicability conditions for ionization,recombination and external losses absent from the current15-state closure,using existing sources and interfaces first. Avoid expanding perturbation scans without a defined question. New processes or input-admission rules require a concrete physical design and acceptance draft. This follow-up is not implemented. Recommended model: Sol with high reasoning.
