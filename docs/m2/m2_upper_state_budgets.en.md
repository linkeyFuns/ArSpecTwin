# Upper-state populations and process fluxes of three dominant lines

2026-10-26. [中文](m2_upper_state_budgets.zh.md).

**E1–E3 are complete: the three dominant lines have substantially different feeding structures in the current model.**
The811.5311nm upper state receives about46–56%of its inflow from4s stepwise excitation; the751.4652/750.3869nm states receive about99%from direct ground excitation. Their temperature/4s-population responses need not be proportional, explaining within the model why one brightness scale cannot align all three. This account is limited to the15-state/139-process network and fixed ne/betas; it is not a causal perturbation or complete physical validation.

Saved2.25/2.5/2.75eV cases under both onset policies are reused. No new averages,CR solves,spectral forwards,noise or fits. Postprocessing took4.082s.

## 1. Quantities and actual topology

Saved process rate R is in s⁻¹ and already includes ne for collisions. Do not multiply by ne again. With donor fraction f normalized to total argon:

```text
F(i→j) = R(i→j) * f_i                 s⁻¹ per total Ar
volume flux = F(i→j) * n_Ar           m⁻³ s⁻¹
incoming = Σ F(i→u)
outgoing = Σ F(u→j)
net = incoming − outgoing
relative imbalance = net / max(incoming, outgoing)
```

n_Ar=10²¹m⁻³,ne=10¹⁶m⁻³,external β1s4=0.01/β1s2=0.1 remain fixed. Inflow and outflow shares have separate denominators. **Brightness is never applied to particle fluxes.** No external source vector is present. The helper accounts for process edges and supports explicit losses to None; all139actual processes connect within the network.

| Optical line / nm | Upper energy / eV | J | Ground inflows | Stepwise inflows | Optical decay branches |
|---|---:|---:|---:|---:|---:|
| 811.5311 | 13.07571571 | 3 | 1 | 3 | 1 |
| 751.4652 | 13.27303810 | 0 | 1 | 3 | 1 |
| 750.3869 | 13.47988682 | 0 | 1 | 4 | 2 |

These are distinct4p states. Full IDs,configuration,term and lower states are in [targets.json](../../reports/m2_upper_state_budgets_20261026_v0.1.0/targets.json). Collisional deexcitation outflows are also present; reverse stepwise counts match registered forward pairs.4s mixing/resonance decay do not directly connect these4p states but can affect donor populations indirectly. Three/four stepwise links reflect current coverage,not proof of physical zeros for absent channels.

## 2. Different feeding structures

| Policy | Te / eV | 811.5311nm stepwise share | 751.4652nm stepwise share | 750.3869nm stepwise share |
|---|---:|---:|---:|---:|
| zero_onset | 2.25 | 54.94% | 1.20% | 1.07% |
| zero_onset | 2.50 | 55.63% | 1.29% | 1.05% |
| zero_onset | 2.75 | 56.22% | 1.37% | 1.04% |
| clipped_table | 2.25 | 46.38% | 0.86% | 1.00% |
| clipped_table | 2.50 | 47.53% | 0.94% | 0.98% |
| clipped_table | 2.75 | 48.53% | 1.02% | 0.96% |

Remaining inflow is direct ground excitation. The811.5311nm state depends much more strongly on4s donor populations under these conditions.

![Feeding structure](../../reports/m2_upper_state_budgets_20261026_v0.1.0/feeding.png)

Blue denotes ground excitation; orange denotes4s stepwise excitation. Each bar normalizes one upper state's total incoming flux to100%. These are flow shares at saved solutions,not sensitivities obtained by perturbing a channel.

Across18budgets,optical radiation provides99.9619–99.9944%of outgoing flux; collisional deexcitation supplies the rest. For this source-free network with first-order outflows:

```text
f_upper ≈ total incoming / sum(outgoing process rates)
```

Different feeding structures therefore appear in different upper-state/line ratios. Radiative dominance describes included losses only; it does not establish that omitted ionization,heavy-particle or wall processes are negligible.

## 3. Connection to previous residual directions

Reuse C's saved **line-domain** brightness a:

```text
shape ratio = a*f_upper(Te)/f_upper(2.5)
            = a*I_ul(Te)/I_ul(2.5)
```

The equality follows from unchanged A values,energy gaps,argon density and path length for the same branch. This is an observational ratio;a*f is not a newly normalized physical population. The2.5eV value1 is constructed using a=1,not a new recovery result.

| Policy | Te / eV | 811.5311nm ratio | 751.4652nm ratio | 750.3869nm ratio |
|---|---:|---:|---:|---:|
| zero_onset | 2.25 | 0.96070 | 1.07159 | 1.04193 |
| zero_onset | 2.75 | 1.03456 | 0.92936 | 0.95347 |
| clipped_table | 2.25 | 0.95082 | 1.06740 | 1.03788 |
| clipped_table | 2.75 | 1.04384 | 0.93211 | 0.95628 |

At2.25eV,profiled811.5311nm remains low while the other two are high; directions reverse at2.75eV,matching D's signed residuals. This links residual patterns to network feeding accounts without proving cross-section errors or performing causal ablations.

![Profiled population ratios](../../reports/m2_upper_state_budgets_verification_20261026_v0.1.0/population-shape-readable.png)

Lines connect three direct samples for reading only. The original shape figure clipped its long vertical label. This guide uses a separate readable PNG/SVG with unchanged curves/data; the original figure and artifact remain untouched. [Renderer provenance](../../reports/m2_upper_state_budgets_verification_20261026_v0.1.0/figure-check.json).

At2.5eV,the leading stepwise donor to811.5311nm is ar-i-level-6d4b0125ffa8:

| Policy | Donor fraction | Process rate / s⁻¹ | Channel flux / s⁻¹ per total Ar | Share of total inflow |
|---|---:|---:|---:|---:|
| zero_onset | 2.638861×10⁻⁵ | 1944.030882 | 0.051300272 | 55.28% |
| clipped_table | 1.892529×10⁻⁵ | 1948.766979 | 0.036880977 | 47.00% |

Similar channel rates multiply different donor populations,producing different fluxes. This motivates tracing the4s donor account; its population difference cannot yet be attributed entirely to mixing,betas or one collision channel.

## 4. Software and evidence

New population_flux_budget.py computes donor flows,directions and separate shares; build_m2_upper_state_budgets.py consumes source-bound A/C/D artifacts; test_population_flux_budget.py verifies behavior. The helper rejects duplicate processes,unknown states,invalid populations and overflow without solving or inventing channels. Normalization/provenance remain caller responsibilities.

[Manifest](../../reports/m2_upper_state_budgets_20261026_v0.1.0/upper-state-budgets.manifest.json):12outputs/322source bindings.

| File | Content |
|---|---|
| process-fluxes.csv | 180connected processes,donors,shares and volume fluxes |
| group-fluxes.csv | 90direction/process-group rows |
| summary.csv | 18upper-state accounts,balances and ratios |
| matrix-checks.csv | Six saved-matrix/population diagnostics |
| targets.json / budgets.npz | Atomic IDs,units,matrices,populations and summaries |
| feeding/population-shape PNG/SVG and bilingual results | Initial outputs; readable label repair linked separately |

Project-root commands use prefix `& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8`:

```text
-m pytest tests/test_population_flux_budget.py tests/test_temperature_node.py -q --tb=short --basetemp .pytest-flux-final-20261026 -o cache_dir=.pytest-demo-cache-20261024
-m workflows.build_m2_upper_state_budgets reports/m2_upper_state_budgets_20261026_v0.1.0
reports/m2_upper_state_budgets_verification_20261026_v0.1.0/verify.py
```

22related tests passed4.06s,including13new flow tests previously passed in5.23s; these are not35unique tests. Three implementation/test files pass Ruff/format,two modules pass mypy using existing MYPYPATH=src and --follow-imports=silent --explicit-package-bases,without ignores/gate changes. Initial absent-module RED,long-line and reused-variable type issues were resolved.

[Independent verification](../../reports/m2_upper_state_budgets_verification_20261026_v0.1.0/verification.json) calls no production flux helper;322sources/12outputs,six matrices,180process rows,90groups and18budgets pass. It recomputes donor products using longdouble and checks IDs,directions,volume conversions,group totals,matrix products and line ratios. Floating-point agreement is not a new physical-accuracy gate. Maximum absolute relative flow imbalance is about2.47×10⁻¹⁵,a numerical-consistency result.
An in-memory mutation using target instead of donor population caused the expected regression failure;source bytes remained unchanged. [Mutation evidence](../../reports/m2_upper_state_budgets_verification_20261026_v0.1.0/mutation.json) is separate from22normal passing tests. Feeding and repaired-shape PNGs were inspected;original clipping is documented. A/C/D sources/outputs remain intact. Full suite,CI and live services unrun;no commit/push.

## 5. Project progress and next proposal

```mermaid
flowchart LR
    A[Direct Te nodes and holdout: complete] --> B[Line/band residuals: complete]
    B --> C[Three 4p upper-state budgets: completed here]
    C --> D[Proposed: dominant 4s donor feeding and losses]
```

The software chain,direct noninteger forwards and residual localization now connect to an internal feeding explanation. Next proposal: trace only the dominant4s donor to811.5311nm,checking its own incoming/outgoing topology,mixing and resonance links,and separating donor-population changes from stepwise-rate changes. Do not presuppose beta/mixing dominance. Saved data suffice;this follow-up was not run here.34/40stepwise coverage,unreviewed sources,external betas and closure gaps remain. RecommendSol high reasoning. Mermaid source was not separately rendered.
