# Ground ionization: local source,Maxwellian rates and closure design

2026-10-31 · [中文](m2_ground_ionization_20261031.zh.md)

This slice advances the [particle-boundary interface](m2_particle_closure_20261030.en.md) to source-grounded ionization-rate inputs:local source checks,a dedicated average,12 reference integrals and independent analytic verification. No frozen CR integration,population or spectrum calculation occurred.

## 1. Source and threshold

The existing [manifest](../../data/manifests/lxcat_puech_ar_complete_20260911.yaml) binds the Puech complete Ar set downloaded2026-09-11. The124298-byte TXT matches SHA256 `8d46eb21c505edba1c30010cd5bfe99f8d456b94f589d57d59effd9b38bec918`. Among42 processes is exactly one ionization process:`lxcat-cb3f2db771db9778`,target `Ar -> +ionized Ar`,SPECIES `e / Ar`,58 points over15–200 eV,with explicit eV/m² units. Human review remains pending.

Contributor threshold is15.8 eV;[NIST ASD](https://physics.nist.gov/cgi-bin/ASD/ie.pl?spectra=argon&units=1) gives15.7596119 eV for ground Ar I ionization. The0.0403881 eV difference is retained without shifting contributor energies. There is no15.8 eV sample;the first positive sample is16 eV and interpolation at threshold is nonzero. The previous excitation average requires a zero at threshold and cannot accept this table directly;IONIZATION must not be relabeled EXCITATION to bypass validation.

The [official LXCat review,Pitchford et al.2016,DOI10.1002/ppap.201600098](https://nl.lxcat.net/notes/index.php?download=lxcat_team24) describes contributor ownership/maintenance and differing database content. The local recommended citation is “Puech database,www.lxcat.net,retrieved on September11,2026.” Raw arrays were not copied,published or redistributed. The manifest's Puech/Torchin1986 citation is inherited metadata;its original full text was not independently obtained here.

## 2. Kernel and definition

[average_ionization_maxwellian](../../src/arspectwin/kinetics/ionization_average.py) preserves the ionization type,explicit units and declared incident threshold. `zero_onset` inserts zero there and retains higher samples;`clipped_table` retains the original interpolant at/above threshold. Neither policy supplies a physical error bound,fills missing intervals,shifts thresholds or extrapolates beyond200 eV.

For a Maxwellian energy PDF:

$$k(T_e)=\sqrt{\frac{8e}{\pi m_e}}T_e^{-3/2}\int_{E_{\mathrm{th}}}^{E_{\max}}\sigma(E)E\exp(-E/T_e)\,\mathrm dE.$$

E,Tₑ are in eV,σ in m² andk in m³/s;e converts eV to joules in the velocity factor. Adaptive integration is performed on each linear-table interval after scalingσ. Outputs include numerical quadrature estimates and Maxwellian probability beyond200 eV;neither establishes physical accuracy or a missing-rate bound. The default probability-tail rule follows the existing interface convention,no new project quality gate.

No inverse recombination coefficient is inferred. Ionization creates an additional free electron;three-body recombination involves another collider and cannot use the bound-bound excitation/deexcitation detailed-balance adapter.

## 3. Reference results

All rates retain the contributor15.8 eV threshold.ν=nₑk is a per-ground-atom frequency,not a volumetric source;the latter also requires absolute ground density.

|Tₑ/eV|zero_onset k/(m³s⁻¹)|clipped_table k/(m³s⁻¹)|zero_onsetν atnₑ=2×10¹⁶ m⁻³ /s⁻¹|
|---:|---:|---:|---:|
|1|2.1644002×10⁻²¹|2.1972014×10⁻²¹|4.3288004×10⁻⁵|
|2|9.2991213×10⁻¹⁸|9.3314375×10⁻¹⁸|0.18598243|
|2.5|5.2867277×10⁻¹⁷|5.2980282×10⁻¹⁷|1.0573455|
|3|1.7274533×10⁻¹⁶|1.7299290×10⁻¹⁶|3.4549066|
|4|7.9280360×10⁻¹⁶|7.9340686×10⁻¹⁶|15.856072|
|5|2.0470232×10⁻¹⁵|2.0479774×10⁻¹⁵|40.940464|

These are ground-state ionization rates under prescribed Maxwellians. Excited-state ionization,ion populations,transport,electron-energy closure and experimental rates are absent. No spectral response or discharge confinement time follows from this table alone.

## 4. Closure choices

For the neutral subsystem,dNArI/dt=ΣS−Σνn. Positive ionization losses without supply cannot support nonzero stationary neutrals through the previous normalization constraint. The closed CR path cannot accept that loss unchanged.

|Option|Explicit assumption|Additional input/implementation|
|---|---|---|
|Open neutrals|Prescribednₑ and absolute neutral source,no total-neutral normalization|State-resolved supply/loss;verify full-rank stationary problem|
|Neutrals+Ar⁺ reservoir|Ionization transfers nuclei into ions;prescribed/couplednₑ must be explicit|Ion return/recombination and other boundaries;irreversible-only ionization produces an absorbing state|
|Fixed ground reservoir|External maintenance of ground density;conditional excited populations|Replace ground equation and report required supply;ground-only ionization is not an excited-spectrum correction at fixed ground density|

Recommended next:optional neutral-ion paired assembly and nucleus-balance interface,using test rates to verify conservation/absorbing behavior. A real nonzero steady state still needs source-grounded return/supply parameters. This is the next-slice recommendation,not implemented or promoted into the main model.

## 5. Execution and evidence

Project root,interpreter `.venv-engineering-20261023/Scripts/python.exe`:

```text
-X utf8 -m pytest tests/test_ionization_average.py tests/test_electron_rate_average.py tests/test_lxcat_parser.py -q --tb=short --basetemp .pytest-ionization-20261031-v1 --junitxml reports/m2_ground_ionization_evidence_20261031_v0.1.0/tests.xml
-X utf8 -m workflows.build_m2_ground_ionization reports/m2_ground_ionization_20261031_v0.1.0
```

45 tests passed in6.39s,including13 new tests. Three-file Ruff/format and two-implementation mypy passed with `MYPYPATH=src --follow-imports=silent --explicit-package-bases`. Initial Ruff loop-variable capture was replaced by explicit quadrature arguments before production averaging. Existing output directories are rejected;12 production averages,zeroCR/forwards;all production code edits preceded averaging.

[Rates](../../reports/m2_ground_ionization_20261031_v0.1.0/rates.csv),[source summary](../../reports/m2_ground_ionization_20261031_v0.1.0/source-summary.json) and[manifest](../../reports/m2_ground_ionization_20261031_v0.1.0/ground-ionization.manifest.json) bind6 sources/2 outputs. Independent verification evaluates exact linear-segment Maxwellian moments in longdouble,without the new averager or extra quadrature. Maximum relative difference is3.997×10⁻¹⁵ across12 rates;both density conversions match.[Evidence](../../reports/m2_ground_ionization_evidence_20261031_v0.1.0/verification.json) and environment versions are saved. The original parser is reused,so independent parsing is not claimed.

Agent Skills incremental implementation and five-axis self-review completed;no independent code review. Full suite/CI/web/installed-wheel/cross-platform/experimental checks unrun. No human physical approval,default promotion,new quality gates or automatic commit/push. Recommended next model:Sol with high reasoning for paired assembly/conservation.
