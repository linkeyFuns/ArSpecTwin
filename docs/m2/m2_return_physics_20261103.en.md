# Ar⁺ return mechanisms and three-body continuum detailed balance

2026-11-03 · [中文](m2_return_physics_20261103.zh.md)

Following [neutral–ion assembly](m2_neutral_ion_20261103.en.md), this slice reviews return mechanisms and implements a conditional mathematical kernel. Physical return channels remain unspecified; no candidate coefficient was inserted into the16-state model and no scientific populations/spectra were generated.

## 1. Sources and limits

|Source|Actually read/located|Implication and limit|
|---|---|---|
|[Bogaerts et al.1998,author-hosted paper](https://medialibrary.uantwerpen.be/oldcontent/container2642/files/jap98collisional.pdf)|Printed126–127:three-body inverse,ion statistical weights,radiative recombination/photoionization|Three-body and ionization can be related with explicit assumptions;this does not give radiative recombination|
|[Lymberopoulos/Economou1993,author-hosted paper](https://www.chee.uh.edu/sites/chbe/files/faculty/economou/35_jap_metastables_93.pdf)|Printed3670–3671:ion drift/diffusion,surface boundaries,electron surface coefficient|Wall transport/boundaries are needed;velocity-like surface coefficients are not volumetric recombination coefficients|
|[PlasmaPy official Saha documentation](https://docs.plasmapy.org/en/stable/api/plasmapy.formulary.ionization.Saha.html)|Formula,weights,equilibrium applicability|Checks the constant/weight convention;library not installed/called,no Saha equilibrium imposed on the discharge|
|[OPEN-ADAS ADF11](https://open.adas.ac.uk/adf11)|Effective CR coefficients depend on electron density/temperature,stage-to-stage or metastable-resolved|Compatibility must be checked before allocating effective coefficients to explicit states|
|[acd89_ar.dat metadata](https://open.adas.ac.uk/element/detail/adf11/acd89/acd89_ar.dat)|1–50000 eV,10¹⁰–10¹⁵ cm⁻³|Density range10¹⁶–10²¹ m⁻³ overlaps current10¹⁶–2×10¹⁶;raw tables,charge blocks and units not parsed/adopted|
|[ADF48 description](https://open.adas.ac.uk/adf48) and [Ar index](https://open.adas.ac.uk/element/ar)|Partial final-state-resolved radiative rates;no matchingADF48 entry seen in the inspectedAr0/Ar1 index segment|This is a bounded index search,not proof that no such data exist elsewhere|

The MDPI original-paper endpoint returned429 and a ScienceDirect recombination-paper endpoint403. No retries,abstract-as-full-text claims,ADAS table downloads,new terms acceptance,external inquiries or publication.

The1998 paper uses an effective ion weight6 for the atomic ground state and4 or2 for different excited series. These are explicit model choices,not proof that the project's total Puech ionization table matches that convention. The current aggregate ion pool has no resolved-state/term mapping;neither4 nor6 is selected automatically.

## 2. Distinct mechanisms

Radiative recombination:e+Ar⁺→Arᵢ+hν,with volumetric rateαᵢnₑnion andαᵢ in m³s⁻¹. It needs photoionization/inverse or recombination data,final-state/cascade treatment and potentially reabsorption assumptions.

Electron-assisted three-body recombination:e+e+Ar⁺→Arᵢ+e,ratebᵢnₑ²nion withbᵢ in m⁶s⁻¹. Compatible Maxwellian channels/weights permit an ionization inverse. Previous statements that recombination had not been inferred describe implementation status;the precise restriction is against using bound-bound deexcitation code or deriving radiative recombination from ionization.

Wall neutralization requires ion transport to the boundary and possible neutral return. A volume-averaged return frequency requires area/volume,edge density/flux,recycling fraction and state distribution. Neutralization does not imply immediate full reinjection into the same control volume,and is distinct from volumetricαnₑ.

## 3. Formula and kernel

The equilibrium consistency relation is

$$\frac{n_{\mathrm{ion}}n_e}{n_i}=\frac{2g_{\mathrm{ion}}}{g_i}
\left(\frac{2\pi m_e eT_e}{h^2}\right)^{3/2}\exp(-\chi_i/T_e).$$

Balancing the corresponding inverse event rates defines

$$b_i=k_i\frac{g_i}{2g_{\mathrm{ion}}}
\left(\frac{h^2}{2\pi m_e eT_e}\right)^{3/2}\exp(\chi_i/T_e).$$

Tₑ,χ are in eV;e converts to joules,h is Planck's constant andmₑ is electron mass. The bracket contributes m³,convertingk/m³s⁻¹ intob/m⁶s⁻¹. The factor2 accounts for free-electron spin. At prescribednₑ,the return frequency isρᵢ=bᵢnₑ².

Equilibrium checks rate consistency;it does not force the resulting CR populations into Saha equilibrium. The electron gas is dilute,nondegenerate and Maxwellian;k,χ and weights must describe the same channel/ionic-state or effective-manifold convention. The source paper also discusses differential-cross-section approximations;this is a Maxwellian rate-level construction,not a replication of its non-Maxwellian Monte Carlo model.

[three_body_from_ionization](../../src/arspectwin/kinetics/three_body_balance.py) requires explicitk,Tₑ,χ,gi,gion,with no default threshold/weights. Logarithmic evaluation avoids intermediate exponential overflow;invalid inputs or unrepresentable positive results are rejected. Exactk=0 remains zero;missing inputs must not be replaced with zero. The routine does not verify physical provenance,infer branching or alter assembly/default returns.

## 4. Why physical return values remain absent

Puech ground ionization is unresolved over ionic final states;its15.8 eV threshold also differs slightly from the NIST ground threshold. Ionic-state/term,weight and energy conventions must be established before applying the inverse. Radiative recombination,high-Rydberg capture/cascades and wall recycling still lack mapped inputs/conditions.

ACD overlaps current parameters but represents effective CR coefficients,not primitive4s/4p branching. It may be investigated with matchedSCD as an isolated charge-stage contrast;feeding it into the explicit network requires checking elimination/cascade double counting. No actualACD table values were read,interpolated or fitted here.

## 5. Validation and delivery

Project root,interpreter `.venv-engineering-20261023/Scripts/python.exe`:

```text
-X utf8 -m pytest tests/test_three_body_balance.py tests/test_neutral_ion.py tests/test_ionization_average.py -q --tb=short --basetemp .pytest-three-body-20261103-v1 --junitxml reports/m2_return_physics_review_20261103_v0.1.0/tests.xml
```

39 passed in4.34s,including12 new tests:independentSaha expression/inverse event balance,explicit weights,intermediate overflow avoidance,exact zero,invalid inputs and final overflow rejection. Module/test Ruff and module mypy passed. NoPlasmaPy installation was needed. Mathematical inverse balance does not validate actualAr⁺recombination. Five-axis self-review only,no independent review.

Zero scientific rate generation/CR solves/forwards;physical return inventory remains empty. Full suite/CI/web/installed-wheel/cross-platform/experiment and actual state mapping unverified;no new gates or commit/push. The [evidence directory](../../reports/m2_return_physics_review_20261103_v0.1.0) retains testXML,source-review records and scope.

Next inspect the first charge-transfer block,temperature/density grids and effective-coefficient definitions of matchedACD/SCD tables for an isolated charge-state comparison. State-resolved integration separately needsADF04/08 or photoionization data;branches must not be invented. Recommended model:Sol with high reasoning.
