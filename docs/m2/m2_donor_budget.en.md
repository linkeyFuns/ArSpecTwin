# Dominant4s donor to811.5311nm: population, flux and product changes

2026-10-26. [中文](m2_donor_budget.zh.md).

**F1–F3 are complete.** This stage traces the previous4p account back to its main4s donor,records its feeding/mixing/outflow structure,and separates donor-population from process-rate changes in the main stepwise link.
Formal postprocessing took3.703s. Saved2.25/2.5/2.75eV cases and both policies were reused,with no new integrals,CR solves,forwards,noise or fits.

## 1. Donor identity and registered topology

Donor ar-i-level-6d4b0125ffa8 is Ar I4s,2[3/2]*,J=2,energy11.54835442eV. The fixed link is stepwise-4s_to_4p:lxcat-7de7e1bf53ee41cc to the811.5311nm upper state. [Identity and method](../../reports/m2_donor_budget_20261026_v0.1.0/donor.json).

Each case has36connected edges:

| Direction | Group | Count |
|---|---|---:|
| In | Ground electron excitation | 1 |
| In | 4p→4s optical cascade | 8 |
| In | 4p→4s collisional deexcitation | 10 |
| In | Downward4s mixing | 3 |
| Out | Ground deexcitation | 1 |
| Out | 4s→4p stepwise excitation | 10 |
| Out | Upward4s mixing | 3 |

No direct resonance-radiation outflow leaves thisJ=2state. Betas may act indirectly through other4s states; beta was not varied here,so its causal effect is untested.

```mermaid
flowchart LR
    G[Ground] -->|Electron excitation| D[4s J=2 donor]
    P[Registered4p states] -->|Optical cascade / deexcitation| D
    D -->|Stepwise excitation| P
    D -->|Upward mixing| S[Other4s states]
    S -->|Downward mixing| D
    D -->|Ground deexcitation| G
```

This is the registered network only. ne=10¹⁶m⁻³,external β1s4=0.01/β1s2=0.1 remain fixed. Rate_s already includes ne for collisions; flux=rate_s*donor fraction in s⁻¹ per totalAr,without brightness scaling.

## 2. Feeding and outflow structure

| Policy | Te / eV | In:ground | In:optical cascade | Out:upward mixing | Out:stepwise |
|---|---:|---:|---:|---:|---:|
| zero_onset | 2.25 | 53.04% | 45.91% | 72.01% | 27.97% |
| zero_onset | 2.50 | 48.51% | 50.53% | 68.20% | 31.77% |
| zero_onset | 2.75 | 44.35% | 54.77% | 64.57% | 35.40% |
| clipped_table | 2.25 | 56.09% | 42.06% | 79.15% | 20.83% |
| clipped_table | 2.50 | 51.66% | 46.70% | 75.66% | 24.32% |
| clipped_table | 2.75 | 47.52% | 51.02% | 72.24% | 27.74% |

Each direction has its own denominator. Remaining inflow is mainly downward mixing plus very small deexcitation; remaining outflow is ground deexcitation. All small terms remain in42group rows.

![Donor accounts](../../reports/m2_donor_budget_20261026_v0.1.0/donor-flows.png)

Left:inflow;right:outflow. Each bar is normalized to100%;absolute flux is not constant. Follow each panel's own legend. The donor receives ground excitation/4p return flows and feeds mixing/stepwise channels,forming a coupled cycle rather than an isolated one-way chain. Mixing transfers particles to other4s states; it is not a loss of total plasma particles or a sensitivity estimate.

## 3. Separating donor-population and rate changes

For F=k*f,k is the saved process rate in s⁻¹ at fixed ne and f is donor fraction. Use the symmetric identity:

```text
ΔF = mean(k)*(f1−f0) + mean(f)*(k1−k0)
       population term       rate term
```

It averages the two algebraic update orders. Signed terms may oppose each other,including nonzero terms at zero net change. No logarithms or shares of near-zero delta are used. Both factors come from coupled saved solutions;the decomposition is not an independent causal intervention.

All values below are s⁻¹ per totalAr:

| Comparison | Population term | Rate term | Net change |
|---|---:|---:|---:|
| zero:2.25→2.50eV | +0.022743309 | +0.003674597 | +0.026417907 |
| zero:2.50→2.75eV | +0.036925553 | +0.006061590 | +0.042987143 |
| clipped:2.25→2.50eV | +0.016734510 | +0.002611084 | +0.019345594 |
| clipped:2.50→2.75eV | +0.027701568 | +0.004386666 | +0.032088234 |
| 2.25eV:zero→clipped | −0.007408646 | +0.000061664 | −0.007346983 |
| 2.50eV:zero→clipped | −0.014526600 | +0.000107306 | −0.014419295 |
| 2.75eV:zero→clipped | −0.025486954 | +0.000168750 | −0.025318204 |

Displayed values are rounded;verification uses full-precision CSV. Both terms increase the flux in the four temperature comparisons,with larger population terms. Policy comparisons have negative population terms partly offset by small positive rate terms.

![Link changes](../../reports/m2_donor_budget_20261026_v0.1.0/link-changes.png)

Blue is population,orange rate,and black diamonds the net sum. A diamond need not end at either individual bar. Small positive policy terms remain in raw data.

At2.5eV,changing zero_onset to clipped_table increases this link's rate by about0.244%,decreases donor population by28.282%,and decreases flux by28.108%. The symmetric population term dominates this particular link difference. The donor fraction is a coupled-network outcome;these28%cannot be assigned entirely to mixing,one cross section or beta.

## 4. Implementation and verification

Frozen population_flux_budget is reused. New rate_population_change.py provides pure algebra;build_m2_donor_budget.py creates saved-case reports;test_rate_population_change.py covers symmetry,cancellation,zero factors and invalid/overflowing values. On continuation,the three source hashes matched F1's checkpoint exactly;E was not rerun.

[Completed manifest](../../reports/m2_donor_budget_20261026_v0.1.0/donor-budget.manifest.json) binds338sources/12outputs:

| File | Actual content |
|---|---|
| process-fluxes.csv | 216connected donor processes |
| group-fluxes.csv | 42directional groups |
| summary.csv | Six populations,balances and matrix components |
| dominant-link.csv | Six rate/donor/flux records for one fixed link |
| link-changes.csv | Seven symmetric decompositions |
| donor.json | Atomic identity,link,units and method |
| Two PNG/SVG pairs and bilingual results | Saved figures and summaries |

At project root use prefix `& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8`:

```text
-m workflows.build_m2_donor_budget reports/m2_donor_budget_20261026_v0.1.0
reports/m2_donor_budget_verification_20261026_v0.1.0/verify.py
```

F1's24tests/3.25s(11decomposition+13flux),three-file Ruff/format and two-module mypy results are carried forward by matching source hashes;they were not rerun this continuation. Original test command:`-m pytest tests/test_rate_population_change.py tests/test_population_flux_budget.py -q --tb=short --basetemp .pytest-donor-final-20261026 -o cache_dir=.pytest-demo-cache-20261024`. Existing MYPYPATH=src and --follow-imports=silent --explicit-package-bases remain. The new independent verifier passed Ruff/format and runs with project-root PYTHONPATH.

[Independent verification](../../reports/m2_donor_budget_verification_20261026_v0.1.0/verification.json) calls neither production flux nor decomposition helpers. It uses longdouble for216donor products,42group sums,six matrix components,E-identical link fluxes and seven two-order-average decompositions.338source/12output hashes pass;maximum absolute relative flow imbalance is about1.89×10⁻¹⁶. Floating-point tolerances check algebra,not physical accuracy.
An in-memory reversal of delta-population sign caused the expected test failure;[mutation evidence](../../reports/m2_donor_budget_verification_20261026_v0.1.0/mutation.json)is separate. Production bytes stayed unchanged. Both PNGs inspected;A/C/D/E code/artifacts unchanged. Full suite,CI,live services and causal perturbations unrun;no commit/push.

## 5. Stage completion and next proposal

The saved explanation chain now connects spectral residuals→three4p upper states→dominant4s donor:residual location,different feeding structures,donor recycling/mixing outflow and two-factor link changes are all reproducible. This completes F's authorized scope.34/40stepwise coverage,unreviewed sources,external betas and ionization/recombination,heavy-particle/wall closure gaps remain.
Next proposal:integrate D/E/F saved diagnostics into a read-only platform result page,allowing users to navigate from dominant lines to upper-state and donor budgets. Page integration was not performed here. RecommendSol medium-high reasoning,or high for historical provenance compatibility.
