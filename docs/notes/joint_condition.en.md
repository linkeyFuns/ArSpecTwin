# Joint condition: near-preserved spectral shape and parameter coupling

[中文](joint_condition.zh.md) · [Final results](../../reports/m2_joint_condition_20261028_v0.1.1/results.en.md)

This step moves from isolated controls to one new combined condition: fixed Te2.5eV,zero_onset,with density and both escape factors doubled from the reference. Existing single-factor and two-factor results are reused. The entire step performs one new CR solve and one spectrum forward,with zero new cross-section averaging.

## Coordinates and observations

| Condition | ne / m⁻³ | beta1s4 | beta1s2 |
|---|---:|---:|---:|
| Original reference | 1e16 | .01 | .1 |
| Saved two-factor condition | 2e16 | .02 | .1 |
| New joint condition | 2e16 | .02 | .2 |

The original instrument,argon density,path and atomic snapshot are retained. Detector:650–1100nm,8192pixels,0.1s. Curves are deterministic expected counts.

| Comparison | Total-signal ratio | Normalized-shape relative L2 / % |
|---|---:|---:|
| Joint / original reference | 1.999587693 | .00687450 |
| Joint / saved two-factor | .999335029 | .05423154 |

The joint peak is1588.324840counts/pixel; reference794.287273. Signal is the sum after subtracting known common dark counts. Existing `signal_response` metrics are used without brightness refitting.

![Joint condition and matched reference](../../reports/m2_joint_condition_20261028_v0.1.1/joint/simulation.png)

Brightness nearly doubles while normalized shape stays close to the reference. Isolated density,beta1s4 and beta1s2 contrasts have shape differences approximately .926962%,.474510% and .0271483%,all larger than this joint difference. This selected condition demonstrates compensation: close shapes do not imply equal parameters. It is not a domain-wide uniqueness or non-identifiability proof.

## Why solve the joint CR system

For each source branch,combine baseline radiance L0 and single-factor radiances Ln,L4,L2 as:

`Lproduct = L0 × (Ln/L0) × (L4/L0) × (L2/L0)`.

This reference treats finite single-factor ratios as independently multiplicative. It is compared against the newly solved joint CR radiance,not promoted to a physical model or default predictor. A zero baseline denominator is explicitly rejected without a numerical floor.

- Relative L2 across29 source branches: **.764229%**.
- Maximum single-branch absolute relative difference,using joint radiance as denominator: **1.937898%**.

All29 source integrals are included,including source branches outside the detector window. This is not a pixel-peak error. It describes finite-change nonmultiplicativity,not an accuracy gate or statistical-significance test.

![Line-reference comparison and conditional population changes](../../reports/m2_joint_condition_20261028_v0.1.1/coupling.png)

The upper panel uses source-branch order with sampled air-wavelength labels; the ordinate is signed `(product−joint)/joint` percent. The lower panel changes only beta1s2 on the saved density+beta1s4 condition,using stable state IDs. The1s2 population(`ar-i-level-47becb4d3762`)falls49.9862%,while total signal falls only about .06650%. State populations and observable spectral responses are distinct quantities.

## Process verification and implementation

Relative to the saved two-factor case,Te,ne and beta1s4 are identical. Of139 process-table entries,only the1s2 resonance return changes,exactly by a factor of two. All108 electron rates,29 spontaneous rates and the other resonance return stay unchanged. The reconstructed15×15 matrix equals the saved NPZ matrix elementwise; all15 population-comparison rows match source arrays.

The new `factor_interaction.py` defines the explicit multiplicative comparison only. `build_m2_joint_condition.py` reuses the existing forward and assembles analyses. Its `--reuse-completed` mode validates exact coordinates,provenance and the complete child manifest before copying a completed child and regenerating analyses; no implicit recomputation or overwriting.

[Request JSON](../../configs/simulate/ar_i_joint_condition_v0.1.0.json) · [Final v0.1.1 directory](../../reports/m2_joint_condition_20261028_v0.1.1). Outputs include15-state populations,29 lines,source/detector arrays,139 processes,two signal comparisons,line-product comparisons,PNG/SVG and bilingual results.

## Evidence,recovery and limits

[Evidence](../../reports/m2_joint_condition_evidence_20261028_v0.1.0) preserves commands and scope:

- 24 focused tests passed in5.41s; final three-file Ruff/format and two-implementation mypy passed.
- 426 source bindings,20 outputs,the139-process matrix,29 scalar line formulas and15 population rows passed verification; scientific plots inspected visually.
- 69 earlier historical record identities unchanged. Source-review status and physical omissions are retained; no new quality gates or commit/push.
- The initial launch command failed to stop after Ruff reported a long line,so calculation finished first. This step's new orchestration script was then corrected. The v0.1.0 outer provenance is stale after that change and is retained without acceptance or re-signing. Its original forward child remains intact and verifiable.
- v0.1.1 reuses that child byte for byte with identical content identity and zero new solves. Entire step:oneCR/one forward/zero new averages. See `recovery.json` and `verification.json`.

Only the stated zero_onset condition was newly computed. No numerical generalization to clipped_table or other temperatures is made. Web startup,full suite,CI and installed-wheel checks were not run. Suggested next: match the same joint coordinates underclipped_table,using saved controls,to assess policy dependence of compensation and nonmultiplicativity.
