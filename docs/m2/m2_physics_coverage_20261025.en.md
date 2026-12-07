# Physical coverage, applicability and next scientific extension proposal

2026-10-25 · [中文](m2_physics_coverage_20261025.zh.md) · U1–U3

## Conclusion and scope

The project has an integrated **conditional reduced neutral-argon simulation/retrieval chain**:cross-section averaging,15-state steady CR,29optical branches,intrinsic spectra,general instrument and multi-exposure finite-library retrieval.Current configurable simulation requires Te1/2/3/4/5eV,ne1e15–1e17m^-3 and two specified betas.It supports conditional studies of spectra,exposure and parameter compensation.

The recommended next small extension is **direct full-network forward calculation at one noninteger Te**,starting at2.5eV.Fourteen ground-excitation coefficients already exist exactly in the saved17-temperature reference;stepwise/mixing rates and the full network at2.5still need explicit construction.This extends parameter coverage without resolving missing collisions,quenching/walls or radiation transport,and is not yet continuous-temperature inversion.

This review reads code/data declarations/saved outputs and official theory references.Seven saved manifests,self-identities,declared outputs and298merged source records checked.No new rates/CR/spectra/fitting or historical test replay.Focus is the current M2route;M0/M1,E/N and auxiliary instrument APIs clarify boundaries,not a whole-repository or physical-completeness certification.

## 1. Actual integrated model

```mermaid
flowchart LR
    X["Puech / NGFSRDW cross sections"] --> K["Assumed-Maxwellian k(Te)"]
    K --> E["54 electron collision pairs"]
    E --> M["15-state matrix M"]
    A["29 optical A values"] --> M
    B["Two specified beta A losses"] --> M
    M --> F["Fixed-condition steady fractions"]
    F --> R["Specified neutral density and path"]
    R --> V["29 line radiances and profiles"]
    V --> I["Response, ILSF, pixels, detector"]
    I --> Q["Saved ADC / exposures"]
    Q --> O["Ranking / local refinement / compensation"]
```

| Process family | Inventory | Provenance/limits |
|---|---:|---|
| Ground↔14excited states |14forward+14reverse|Puech excitation;Maxwellian detailed-balance reverse|
|4p→4s radiation|29|Bound local NIST snapshot,including detector-outside branches|
|Two4s resonance→ground net radiative returns|2|VUV A values multiplied by specified betas|
|4s↔4p stepwise pairs|34forward+34reverse|NGFSRDW declared subset,not40pairs|
|Electron mixing within four4s states|6forward+6reverse|NGFSRDW sixpairs,explicit duplicate policy|
|Total|**139**|Registered processes,not139nonzero rates at every boundary,not full physical closure|

The current entry combines four matrices:

\[
M=(n_e/10^{16})M_e+M_r+\beta_{1s4}M_4+\beta_{1s2}M_2,
\quad Mf=0,\quad\sum_i f_i=1.
\]

ne is m^-3,M is s^-1.Solver rank/residual/normalization requirements check a fixed-parameter constrained solution;they do not establish unique inverse parameters.Both neutral total and electron density are prescribed,no self-consistent ionization or charge-balance calculation.

[Configuration/matrix combination](../../src/arspectwin/simulate/m2_simulation_demo.py),[139process assembly](../../src/arspectwin/kinetics/temperature_population_grid.py),[steady solver](../../src/arspectwin/kinetics/system.py),[active standalone entry](../../workflows/run_m2_simulation_demo.py).

## 2. Integrated coverage versus available interfaces

| Layer | Integrated current route | Separate available API | Current limitation |
|---|---|---|---|
|Distribution/rates|Maxwellian averaging and atomic-gap/weight reverse rates|General energy-PDF average;external BOLSIG+E/N import|No runtime electron-Boltzmann solve;Maxwellian reverse formula cannot simply be used for arbitrary distributions|
|Te|Full route1/2/3/4/5eV|Ground reference1–5eV/0.25step;explicit distribution averages|17ground nodes do not supply17complete CRnetworks;demo rejects2.5eV|
|ne/beta|Continuous ne/two betas at fixedTe;local refinement|Profiles/ideal known-beta control|Beta not computed from optical depth/geometry;local optimum not global|
|CR|15neutral states/139processes|OldE/N topology accepts external effective4s returns|No integrated wall/heavy-quenching,4p mixing,higher-state cascades,ionization/recombination/ion closure in this139-process route|
|Radiation|29optical source branches;twoVUV kinetic losses|Atomic import/line selection|VUV loss channels are not validated VUV observation spectra;no self-absorption/full transfer|
|Intrinsic profiles|NormalizedVoigt;demo common sigma0.02nm,LorentzHWHM0|Width parameters/otherM1analyses|CurrentM2entry does not calculate per-line thermal/pressure/Stark contributions from conditions|
|Instrument|Response→ILSF→pixels→exposure/dark,noise/fullwell/ADC|Wavelength-dependent curves,nonlinearity,bad pixels/cosmic events|CurrentM2exposure scaling/retrieval require linear detector;generic options are not all enabled here|
|Band|CurrentM2air650–1100nm/8192pixels,source640–1200nm|GenericOESconfig can specify200–1100nm|Changing axis cannot supply missing blue/UV atomic data,molecular bands or processes;source is argon red/NIR|
|Absolute intensity|SpecifiednAr1e21m^-3,L0.01m and count conversion|Calibration/response/experimental interfaces|These are simulation assumptions;free brightness does not calibrate absolute density|
|Inverse model|1080templates,shared nonnegative brightness,observed mask/variance;fixedTe local refinement|SeparateM1learning paths|CurrentM2uses physics templates/optimization;SSE is not probability,exact low-count likelihood or CI|
|Time/space/species|Homogeneous sightline,steady neutralargon|Existing matrices are reusable foundations|No current time/space discharge solution,ArII,mixtures,molecular bands/continuum|

Coordinates keep snapshot air/vacuum conventions;photon energies use upper-minus-lower energies,not hc divided by an air wavelength.[Spectrum adapter](../../src/arspectwin/simulate/m2_population_spectrum.py),[branch checks](../../src/arspectwin/simulate/m2_population_spectrum_checked.py),[instrument](../../src/arspectwin/instrument/general.py),[retrieval](../../src/arspectwin/infer/m2_multiexposure_library.py).

NIST distinguishes intrinsic broadening from instrumental resolution;fixed sigma is not a measured gas temperature.[NIST line shapes](https://physics.nist.gov/Pubs/AtSpec/node20.html).BOLSIG+solves electron distributions/transport/reaction coefficients from cross sections;importing its output does not make this project's EEDF self-consistent.[Official BOLSIG+](https://www.bolsig.laplace.univ-tlse.fr/).

## 3. Data and physical-review boundaries

1. Stepwise34/40pairs:five tables lack onset coverage and1s3→2p9is unlisted.Current omission is not physical zero or85%accuracy.[Local manifest](../../data/manifests/ar_i_ngfsrdw_stage157_v0.1.0.yaml).
2. zero_onset/clipped_table are explicit near-threshold treatments;their spread is conditional sensitivity,not a true error bar/CI.
3. Mixing has conflicting rows at **collision energy**5eV.Current keep_first and historical keep_last sensitivity do not correct the original data;this is not limited to Te5eV.[Mixing manifest](../../data/manifests/ar_i_4s_mixing_stage158_v0.1.0.yaml).
4. Both NGFSRDW manifests retain review_status=unreviewed and threshold_model_physically_validated=false.Import/numerical convergence/hashes do not promote those statuses.
5. Omitted PDF probability checks do not rigorously bound cross-section-weighted rate errors.[Average implementation](../../src/arspectwin/kinetics/electron_average.py).

The15-state model is truncated;the NIST ArIlevel table contains higher configurations.[NIST levels](https://physics.nist.gov/PhysRefData/Handbook/Tables/argontable5.htm).CHIANTI's guide distinguishes Maxwellian-averaged coefficients from integrations for general distributions;only this methodological boundary is cited,no CHIANTI atomic data imported.[Guide§6.10](https://www.chiantidatabase.org/cug.html).

## 4. Existing results and current read-only evidence

| Completed study | Saved inventory | Supported interpretation |
|---|---|---|
|Te2/4extension|160historical averages/28ground reuses;432newCR+648old=1080|Five fixed-temperature conditional grid exists|
|AdjacentTe,originalT4/T5|32settings/11,712nearest alternatives/96threshold rows|Ideal integrated-line replaceability,not noisy classification accuracy|
|Pixel library|1080templates/29response bases;64historical retrievals/69,120fits|Chosen instrument/parameter-grid templates and ranking|
|Continuous ne/beta refinement|80groups/800local attempts;31/40noisy selections onbounds|Temperature ranking and nuisance recovery are different claims|
|Profiles|8groups/456nodes/1824attempts|Compensation/weak constraints at fixedTe/search domain,not global structural nonidentifiability proof|
|Known-beta control|8groups/152comparisons/304fixed candidates|True-beta ideal control changes density sensitivity,not blind performance|

This turn verified7saved manifests/outputs/298sources and recountedCSVrows,no new integrations or solves.Stale originalT4/T5checkboxes cannot override saved completed artifacts.[Audit](../../reports/m2_physics_coverage_20261025_v0.1.0/audit.json).Historical test results remain historical.

Stage152“not yet CR”,stage155“no stepwise yet”and the2026-09-22[physics note](../notes/forward_physics_model.en.md)describe their own stages.The present139-process route includes later increments.This report indexes current status without rewriting historically bound documents/code.

## 5. Alternative scientific extensions

| Route | Purpose/foundation | Dependency/limit | Recommendation |
|---|---|---|---|
|A:direct nonintegerTe forward|Existing cross sections/averager/matrix/instrument;start2.5eV|Retain Maxwellian/model omissions;interpolation is not physical validation|**Preferred minimal slice**|
|B:missing stepwise/threshold data|Address34/40coverage and threshold choices|Traceable state-resolved,energy-covered,unit-defined data;no neighbor filling|Separate data-research route|
|C:effective4sloss/escape closure|Introduce pressure/gas/walls or geometry|Explicit physical model/inputs,no arbitrary constants or calling beta a transfer solution|Design after target-condition choice|
|D:non-Maxwellian/ions/time-space|Broader distributions/species/dynamics|Rework forward/reverse rates,closure,sources and validation|Separate scope,not mixed intoA|

### Minimal A proposal: one Te2.5eV point first

- **A1 rates:**reuse14exact saved ground fine rows(this audit confirms them).Directly average34stepwise+6mixing processes under both existing onset policies:planned80new averages.Derive reverse rates at newTe,do not copy oldTe reverse rates.Retain keep_first,six missing stepwise pairs and unreviewed status.
- **A2 network/forward:**new versioned entry,139registered processes,initialne1e16m^-3,betas0.01/0.1,original instrument assumptions,two-policy comparison.Reuse existing units/conservation/rank/residual/profile-integral/CPUchecks.Defaultfive-node route and old artifacts remain intact.
- **A3 deliverables:**rawrates/matrices/fractions/29lines/pixel arrays and bilingual figures.Reuse old2/3eVcontrols only after exact density/beta/path/width/instrument identity checks.If querying the oldfive-temperature library,report its existing-node ranking;do not require a2.5eVanswer absent from that library.

Observable acceptance:the supported point produces source-bound complete conditional artifacts;bad provenance/units/mapping,undeclared onset policy and unsupported conditions reject.Keep existing numerical checks;do not force“smooth-looking curves”or one successful retrieval into an accuracy gate.Any new error/resolution threshold requires a defined,evidenced draft and confirmation.

**Proposal only,not implemented/executed.** No claim of continuousTe simulation/inversion/new closure.RecommendAfirst.If the priority is physical ne/beta recovery in an actual discharge,discussB/Cinputs rather than adding optimization attempts.RecommendedSol high.

## 6. Commands and unverified work

Once from project root:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -c "import runpy; runpy.run_path('reports/m2_physics_coverage_20261025_v0.1.0/audit.py',run_name='__main__')"
```

Exit0:7reports/298sources,31of40boundary selections,14savedTe2.5ground rows checked/recounted.ScriptRuff pass.No business-code changes,pytest/fullsuite/CI/newphysics runs.No service/originalplan/todo/oldnotes/review-flag/quality-gate changes,no commit/push.
