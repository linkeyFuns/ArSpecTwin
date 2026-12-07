# Neutral–ion paired assembly and argon-nucleus conservation

2026-11-03 · [中文](m2_neutral_ion_20261103.zh.md)

Following the [ground-ionization reference rates](m2_ground_ionization_20261031.en.md), this slice implements an optional neutral–ion reservoir and particle accounts. Two saved joint cases now have16-state/140-process assemblies. The original15-state/139-process forward model is preserved; no new scientific populations or spectra were calculated.

## Physical relation and interface

For neutral state i, prescribed electron density nₑ and coefficient kᵢ give νᵢ=nₑkᵢ. One directed i→ion process subtracts νᵢnᵢ from the neutral state and adds the same amount to the ion pool; it is not represented by two duplicated reactions.

$$\dot n_i\big|_{\mathrm{ion}}=-\nu_i n_i,\qquad
\dot n_{\mathrm{ion}}\big|_{\mathrm{ion}}=\sum_i\nu_i n_i.$$

An explicitly supplied ion-return frequency ρᵢ produces the opposite transfer ρᵢnion. Internal transfers conserve

$$\frac{\mathrm d}{\mathrm dt}\left(\sum_i n_i+n_{\mathrm{ion}}\right)=0.$$

This counts one argon nucleus per represented state, not electrons or total charged particles. Neutral density alone need not be conserved. The base must contain only internal neutral transfers; existing external losses are rejected. Molecular multi-nucleus ions require a different model. The ion ID denotes an aggregate pool, not a resolved spectroscopic level; no Ar II lines are added.

[neutral_ion.py](../../src/arspectwin/kinetics/neutral_ion.py) provides:

|Object|Contract and purpose|
|---|---|
|`IonizationChannel`|Stable process/neutral IDs, k in m³s⁻¹, source reference|
|`IonReturnChannel`|Stable process/target-neutral IDs, explicit ρ in s⁻¹, source reference|
|`assemble_neutral_ion_network`|Reuse existing processes/assembler; append pool and transfers; retain channel inputs|
|`neutral_ion_balance`|Absolute densities in m⁻³; separate event rates, neutral/ion derivatives and nucleus derivative in m⁻³s⁻¹|

Reference strings do not substitute for file hashes or physical approval. Duplicate IDs, unknown neutrals, pool-ID collisions, invalid values and frequency overflow/underflow are rejected. Missing returns remain absent. nₑ is prescribed independently of ions. No default return or inverse recombination is inferred. With a source-grounded radiative coefficient αᵢ and fixed nₑ, callers may supply ρᵢ=nₑαᵢ; three-body recombination requires its additional collider and corresponding units. No real return coefficients are provided here.

## Why stationarity needs an explicit return boundary

A software-only two-neutral-state fixture has g→e at2 s⁻¹, e→g at1 s⁻¹, g→ion at1 s⁻¹ and total test density10 m⁻³. With no return, its stationary state is(g,e,ion)=(0,0,10). This checks the mathematical absorbing-state behavior, not a self-consistent discharge.

An explicit test return ion→g at3 s⁻¹ yields the analytic stationary populations(3,6,1) m⁻³ and equal3 m⁻³s⁻¹ ionization/return rates. This return exists only in the fixture. Nonstationary tests also show equal neutral loss and ion gain; zero nucleus derivative does not establish statewise stationarity.

The existing solver is unchanged. A suitable total-nuclei constraint differs from the original total-neutral normalization. Disconnected paths or multiple absorbing classes can produce nonunique steady states; the simple fixture does not establish general uniqueness.

## Saved-case assemblies

Reuse both joint cases at Tₑ=2.5 eV, nₑ=2×10¹⁶ m⁻³, β=(0.02,0.2), plus the exact policy/temperature rows in the previous12-row rate table. Each retains139 processes and adds ground→`ar-ii-aggregate-pool`:16 states/140 processes, zero returns.

|Policy|ν/s⁻¹|Initial event rate per nucleus/s⁻¹ from saved neutral fractions and zero ions|
|---|---:|---:|
|zero_onset|1.057345533|1.057314631|
|clipped_table|1.059605635|1.059583148|

The last column is νfground at an initial reference, not an absolute volumetric rate, time integration or new steady state. No total gas density is invented. Matrix changes are −ν on the ground diagonal and +ν in the ion-row/ground-column; the ion column is zero. Maximum absolute column-sum discrepancy is approximately7.89×10⁻⁹ s⁻¹ from summing large radiative frequencies; independent column-scaled discrepancy is at most1.11×10⁻¹⁶. Floating-point column sums are not claimed to be bitwise zero.

[Artifacts](../../reports/m2_neutral_ion_assembly_20261103_v0.1.0) contain two matrices,280 process rows and a summary. The [manifest](../../reports/m2_neutral_ion_assembly_20261103_v0.1.0/neutral-ion.manifest.json) binds474 sources/3 outputs. Parent identities/coordinates are checked before use and sources rechecked at completion; existing outputs are rejected. Source-review limits remain inherited; no physical approval or default promotion.

## Validation, failures and limits

From project root with `.venv-engineering-20261023/Scripts/python.exe`:

```text
-X utf8 -m pytest tests/test_neutral_ion.py tests/test_particle_balance.py tests/test_kinetics.py -q --tb=short --basetemp .pytest-neutral-ion-20261103-v1 --junitxml reports/m2_neutral_ion_20261103_v0.1.0/tests.xml
-X utf8 -m workflows.build_m2_neutral_ion_assembly reports/m2_neutral_ion_assembly_20261103_v0.1.0
```

32 passed in17.97s, including14 new tests. Three-file Ruff/format and two-implementation mypy passed with `MYPYPATH=src --follow-imports=silent --explicit-package-bases`. Initial static issues concerned heterogeneous channel-tuple typing, array-dictionary typing and long lines; fixed before artifact creation without weaker rules. A rerun needs a new output directory.

[Independent verification](../../reports/m2_neutral_ion_20261103_v0.1.0/verification.json) checks source/output hashes,278 retained processes,two added transfers,frequency conversion,fsum matrix reconstruction,nucleus bookkeeping and absent returns. It performs no population solve. Verifier Ruff passed; execution exited0 with `PYTHONPATH=.;src`.

Agent Skills incremental implementation and five-axis self-review found no blocking issue; no independent review. Zero new averages,scientific stationary solves or spectrum forwards; analytic test solves validate software only. Electron/charge/energy self-consistency,real return mechanisms,full suite/CI/web/installed-wheel/cross-platform and experiment remain unverified. No quality-gate changes or commit/push.

Next prioritize source-grounded Ar⁺→neutral return/recombination inputs and applicability, distinguishing volumetric recombination from wall neutralization/reinjection. Missing returns remain unspecified rather than choosing a convenient stationary constant. Recommended model: Sol with high reasoning for physical-source and closure design work.
