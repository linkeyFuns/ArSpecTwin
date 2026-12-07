# Neutral-particle closure audit and absolute source/loss interface

2026-10-30 · [中文](m2_particle_closure_20261030.zh.md)

This slice audits the139-process model's particle boundary and adds absolute-density source/loss accounts to the physical kernel. It adds no unconfirmed ionization/recombination coefficients or new physical plasma cases.

## 1. Current closure

The15 neutral states are ground,four4s and ten4p states. Both saved joint cases contain139 internal neutral transfers and no boundary losses with `to_state=None`; column sums contain floating-point discrepancies only. The [machine audit](../../reports/m2_particle_closure_20261030_v0.1.0/audit.json) binds468 sources. Zero external sources are enforced in `heldout_density.py` and `resonance_reweight.py`; `run_m2_noninteger_node.py` uses `PopulationConstraint(1.0)` to solve fractions.

Resonance return and effective4s→ground relaxation are internal neutral transfers,not necessarily removal from the control volume. Ionization can be a loss from an Ar I-only network,but the argon nucleus enters the ion reservoir. Recombination supplies neutral states and is distinct from electron deexcitation.

The author-hosted original [Bogaerts,Gijbels and Vlček paper (1998,DOI10.1063/1.368009)](https://medialibrary.uantwerpen.be/oldcontent/container2642/files/jap98collisional.pdf),SectionII,includes ionization,recombination and metastable diffusion/wall processes. It supports explicitly considering these mechanisms in CR modeling. Its discharge and electron distribution differ from this project; parameters are not transferred and universal importance is not claimed.

## 2. Equations,units and boundaries

Let nᵢ be absolute state density(m⁻³),rᵢⱼ the transfer frequency including prescribed collider density(s⁻¹),Sᵢ an external source(m⁻³ s⁻¹),andνᵢ the loss frequency across the represented boundary(s⁻¹):

$$\frac{\mathrm dn_i}{\mathrm dt}=\sum_{j\ne i}r_{ji}n_j-\sum_{j\ne i}r_{ij}n_i+S_i-\nu_i n_i.$$

Internal transfers cancel in the sum:

$$\frac{\mathrm dN_{\mathrm{Ar\,I}}}{\mathrm dt}=\sum_iS_i-\sum_i\nu_i n_i.$$

N denotes the summed represented neutral volume density,not column density or total neutral-plus-ion argon nuclei. Zero total change is necessary for stationarity but individual states must also balance.

Electron-impact ionization hasνᵢ=nₑkᵢ with kᵢ in m³ s⁻¹. With prescribed electron/Ar⁺ densities,radiative recombination hasSᵢ=αᵢnₑnAr⁺ withαᵢ in m³ s⁻¹; electron three-body recombination hasSᵢ=bᵢnₑ²nAr⁺ withbᵢ in m⁶ s⁻¹. These are input contracts,no coefficients are supplied. If electron/ion densities evolve,the source is no longer fixed and their equations must be coupled.

## 3. Code and use

[particle_balance](../../src/arspectwin/kinetics/particle_balance.py) accepts state IDs,absolute densities,RateProcess inventory and an optional external source vector. Existing assembly validation checks states/process identities/rates/sources. Outputs retain each state's internal inflow/outflow,external source,explicit boundary loss and time derivative; totals include density,source,loss,boundary net and summation discrepancy. Equal positive source/loss remain separately visible.

The interface does not solve,normalize or infer stationarity,and cannot identify whether a loss represents ionization,walls or pumping. Callers supply provenance,applicability and collider densities. Zero rates and omitted processes remain different. Existing `solve_population(system)` already solves full-rank open linear systems,so no duplicate solver was added. A closed rankN−1 system with total-density constraint is a different usage; normalization cannot replace source/loss balance. The existing constrained solver returns residual diagnostics; callers adding nonzero sources must inspect original-equation residuals rather than only the population sum.

Previous flux accounts use fractions and units per total model particle per second. The new interface explicitly requires absolute m⁻³. Saved plasma cases contain fractions; this slice audits topology/matrices without inventing a gas density and relabeling fraction accounts as absolute reaction rates.

## 4. Validation

A software-only analytic two-state case usesa→b at2 s⁻¹,b→a at1 s⁻¹,b loss at3 s⁻¹,and source(a)=12 m⁻³ s⁻¹. The existing open solver givesa=8,b=4 m⁻³;both derivatives vanish and total source/loss equal12 m⁻³ s⁻¹. This validates mathematics/units with no argon-discharge interpretation.

Additional tests cover nonstationarity,positive-source growth in a closed network,multiple losses,negative/nonfinite/shape errors and product overflow. Executed from project root:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -X utf8 -m pytest tests/test_particle_balance.py tests/test_kinetics.py tests/test_population_flux_budget.py -q --tb=short --basetemp .pytest-particle-balance-20261030-v1
```

31 passed in3.82s;new-module/test Ruff and format checks and module mypy passed. Audit-script Ruff passed;an initial long line was fixed before executing the audit. The [audit script](../../reports/m2_particle_closure_20261030_v0.1.0/audit.py) exited0 with `PYTHONPATH=.;src`;its output uses create-new mode. No scientific CR/forward/averaging rerun occurred. Agent Skills incremental implementation and five-axis self-review were used,no independent code review. Full suite/CI/web/installed-wheel/cross-platform and experimental checks were not run. Original solver,frozen artifacts,quality gates and Git history remain unchanged.

## 5. Next physical input

Prioritize source-grounded ground-state ionization data: threshold/energy-axis/applicability→Maxwellian averaging/units→neutral-loss and ion-source pairing→prescribed versus coupled charged densities→supply/recombination/transport closure. This slice establishes interfaces/boundaries,not physical validation of ionization or recombination.

Any input-admission or quality-gate changes require a concrete draft first. Recommended model: Sol with high reasoning;complete ionization-input/closure design checks before choosing a calculation scope.
