# Implementation plan: Te2/4eV extension and adjacent-temperature confusion

Date:2026-10-22. Current status:T1/T2/T3 and checkpointsA/B/C complete;T4 unrun.
T2 delivered160new averages/28ground reuses;T3 delivered432newCR+648exact old reuses;see
[T3 results and verification limits](../docs/m2/m2_temperature_population_grid.en.md).
The original slicing/acceptance plan is retained below.
[中文](plan.md) · [Tasks](todo.en.md) ·
[Read-only evidence](../reports/m2_temperature_extension_plan_20261022_v0.1.0/source-audit.json).

## Objective and scope

Extend the stage160 temperature axis from1/3/5 to1/2/3/4/5eV,then compare adjacent
temperatures. Retain15 states,139 processes,two onset policies,three densities
and independent6x6 beta axes. Keep source review/rights,physical omissions and
defaults unchanged. Add versioned files rather than editing frozen source bytes.
No learner,additional mechanisms,commit,push,cleanup or historical relocation.
Learning mode is off.

## T1: verified inputs

The stage160 manifest,11 outputs and133 source bindings pass byte checks;
335 historically protected file hashes are unchanged. Stage159 populations
have shape(2,9,6,6,15),line areas(2,9,6,6,29),representing648 old conditions.

| Rate family | Verified source | Treatment atTe2/4 | New integrals |
|---|---|---|---:|
| Ground to14 excited states | LXCat Puech;stage15217-temperature table | Exact read of28 saved fine coefficients | 0 |
| 4s to4p stepwise | NGFSRDW39 exported processes,34 supported onset intervals | 34 x2Te x2onset | 136 |
| 4s electron mixing | NGFSRDW,six state pairs | 6 x2Te x2onset,keep_first | 24 |
| Inverse collisions | Existing Maxwellian detailed balance,NIST gaps/g | Derive at each newTe | 0 cross-section integrals |

The earlier general suggestion to reintegrate all new-temperature ground rates
is refined by this audit:exactTe2/4 results already exist with the same atomic
binding. Avoiding redundant work does not relax a quality check.

The Puech table covers1–5eV at0.25eV spacing. Its28 Te2/4 rows use the saved
4001-point PDF results;their maximum2001/4001 grid difference is1.9833714724e-5,
a retained diagnostic rather than a newly imposed acceptance threshold.
Units m3/s,Maxwellian energy PDF and fine-grid selection remain unchanged.

Five stepwise tables still lack onset intervals and one state pair is unlisted;
do not extrapolate or fill zero. The shortest supported upper energies are400eV
for stepwise and500eV for mixing. Maximum uncovered Maxwellian probabilities at
Te4 are4.21854e-43 and6.54375e-54,respectively,below the existing1e-6 limit;
this is not a missing-rate error bound. Keep zero_onset and clipped_table.
Retain raw bytes for the conflicting5eV1s3-to1s2 rows;fix keep_first in this run
without repeating the keep_last ablation.

### CR and observables

Each newTe has3ne x2onset x6x6beta=216 cases;two temperatures require432 new
populations. ne=1e15/1e16/1e17m^-3;each beta axis is0,1e-6,1e-4,1e-2,0.1,1,
independently combined. Beta0 remains a mathematical boundary,not transport.

139 processes comprise28 ground collision directions,29 red/NIR radiative
branches,two resonance betaA returns,68 stepwise directions and12 mixing
directions. Recalculate inverse coefficients at the newTe;reuse k across ne,
then multiply by ne once. Twelve beta1 network solutions are already part of
the432,not additional solves.

Calculate29 untruncated energy-radiance areas analytically per population.
Retain nAr,path length,atomic branches and AIR convention. No source broadening,
detector propagation,ADC clipping,fitting or noise. Merge432 new and648 old into
1080 samples;750 have both betas positive. This is not1080 new physics solves.

## Reuse contract

1. Parent manifests,output bytes and source hashes must agree,including atomic,
   NIST,Puech,NGFSRDW and frozen implementation. Reject mismatches rather than
   silently regenerating an incompatible baseline.
2. Match exactTe1/3/5,ne,onset and both betas by coordinates,not incidental case
   numbering. Do not interpolate rates,populations,matrices or spectra.
3. Preserve state order,139-process semantics,ground weight,atomic gaps/A,
   keep_first and thin-emission observation. Matrices may be reconstructed from
   saved records without solving old populations again.
4. Copy all648 old population,matrix and29-line arrays elementwise with explicit
   origin/parent-index mapping. Read the28 savedTe2/4 ground coefficients exactly.
5. Keep ten representative transition IDs/uppers/order and the750/811 subset.
   The fixed old coarse subset should reproduce stage160 shape comparisons under
   identical candidate domains,using existing numerical comparison tolerances.

## Ordered slices and acceptance

### T2: sourcedTe2/4 coefficient bundle

Depends onT1. Approximately3–5 new files per slice:planned
`kinetics/temperature_rate_bundle.py`,tests,small config and rate-artifact workflow.
Do not edit existing parsers,integrators or source manifests.

- Exactly28 ground rows reused;136+24 new averages counted. Positive finite
  coefficients,units and state/process mapping match;retain integration ranges,
  onset policies,quadrature estimates and uncovered probabilities.
- Reject altered hashes,missing temperature rows,duplicate keys,ambiguous states,
  missing onset intervals and wrong units. No fabricated zero or Te/E-N mixing.
- Derive reverse coefficients from the same g/gap at newTe;old rates and source
  review status remain unchanged.

Verify with red/green tests,real parsing/integration and independent synthetic
cross-section fixtures. Start with a small real-input case before160 formal averages.

### T3: newCR populations and merged library

Depends onT2. Add a versioned `workflows/build_m2_temperature_extension.py`,
request configuration and workflow tests. Reuse existing ground,resonance,
stepwise/mixing assembly and population solution APIs.

- Every new case has15 states/139 processes and satisfies existing conservation,
  positivity,normalization and residual checks. Verify process/matrix/line-area
  identity independently. Singular or incomplete cases fail with diagnostics;
  no artificial weak-loss regularization.
-1080 coordinates map uniquely;648 old arrays are exact copies with provenance.
  Count432 new solves;no old solves,source broadening,detector or random work.
- Exclusive outputs reject existing or frozen-child paths and changed sources.
  Failures never overwrite historical artifacts.

Verify matrices from process records,forward/reverse relations,column sums,Mf,
sum(f),29 analytic areas and exact old/new index mapping. Full spectral replay
is not required for this integrated-area observable.

### T4: adjacent-temperature shape comparison

Depends onT3. Add a versioned analysis and tests,reusing
`profiled_shape_distances` and `nearest_temperature_alternatives` unchanged.
For each pair1/2,2/3,3/4,4/5eV,select only its samples before searching.
Do not allow distantTe as substitutes in an adjacent-pair result. Exclude sameTe;
knownne requires exact equality. Both onset and beta factors may vary. Positive
and boundary domains are separate;the two-line observation is a strict ten-line subset.

Retain

\[
d(I,J)=\tfrac12[\max_l(\ln I_l-\ln J_l)-\min_l(\ln I_l-\ln J_l)].
\]

Each pair contains300 positive-beta queries or432 boundary-inclusive queries.
Four temperature pairs x2features x2density modes x2domains gives32 settings,
11,712 directed nearest records,32 pair minima and96 threshold rows. Middle
temperatures occur in two separate pair analyses;do not pool those rows as
1080 unique queries or interpret their fractions as error probabilities.
Unordered crossTe pairs per adjacent pair:positive known/unknownne7500/22500,
boundary15552/46656.

- All nearest substitutes belong to their declaredTe pair and ne/beta domain.
  Missing candidates raise coverage errors;ties use original saved order.
  Retain both conditions,log brightness scale and worst-residual line.
- Retain1%,5%,10% template policies d<=ln(1+epsilon),existing1e-14 boundary
  tolerance,residual/distance agreement and nondecreasing distance when adding
  lines in a fixed candidate domain. Confusion is an allowed scientific result.
- Report pair minima and close-substitute counts. Disclose equal log importance,
  ideal line areas,no noise and1eV spacing;do not claim temperature accuracy,
  continuous invertibility or unique beta recovery.

### T5: evidence and bilingual delivery

Depends onT2–T4;split reporting work into slices of at most approximately5 files.
Retain formal counts,hashes and versions;update Chinese/English methods/results
and concise logs. Apply the five-axis `code-review-and-quality` review and resolve
Critical/Required findings. Report unrun checks and historical failures rather
than calling a focused pass a full-suite pass. No commit,push,default promotion
or unrelated cleanup. Use conventional scientific plotting with existing blue/
orange styling,not generated imagery for numerical results.

## Existing constraints and verification commands

Working directory:project root
`C:/Users/15418/OneDrive/文档/ChatGPT/等离子体模拟平台搭建`.
Interpreter:`.venv/Scripts/python.exe`. CI declaresPython3.12/3.13.
The following are **planned,not executed in this planning turn**:

```powershell
.\.venv\Scripts\python.exe -B -X utf8 -m ruff check .
.\.venv\Scripts\python.exe -B -X utf8 -m mypy src
.\.venv\Scripts\python.exe -B -X utf8 -m pytest --cov=arspectwin --cov-report=term-missing
```

Each slice starts with its new focused pytest tests,then affected electron_average,
ngfsrdw_stepwise,mixing_4s,stepwise_4s4p,maxwellian_network,resonance and multiline
tests. Announce exact newly added test filenames when they exist;do not present
uncreated tests as executed. Apply Ruff,format checking and strict typing to
changed/new sources including workflows. No separate build command is configured;
do not invent a passing build. Any needed packaging/install command is reported separately.

| Existing condition | Retained value/behavior |
|---|---|
| CR relative residual | <=1e-10 |
| Absolute normalization deviation | <=1e-10;nonnegative |
| Relative column conservation | <=1e-14 |
| Uncovered Maxwellian probability | <=1e-6;not a rate-error bound |
| NGFSRDW quadrature | epsabs1e-12,epsrel1e-10 on scaled kernel |
| Ground state mapping | 0.01eV;record nominal threshold offset |
| Shape-test comparison | Existing approximately2e-14 absolute log tolerance |
| Template screen | 1%,5%,10%;not an accuracy gate |

No new coverage floor,performance requirement,accuracy claim or zero-confusion
acceptance criterion. Any proposed gate change must show old/new values,basis
and impact and wait for user approval before code changes.

Historical stage152 full-suite failure status remains,not current-run evidence.
Any project-wide failure must be reported by name,exit code and attribution
status without disabling tests,loosening limits or fixing unrelated systems in
this task. CI triggering itself has not been validated in this planning turn.

## Checkpoints and risks

- A,afterT1:deliver audit and plan;new integrals/CR remain unrun. Proceed in
  authorized slices;any quality-gate change waits for explicit approval.
- B,afterT2:verify independently readable sourced coefficients and reverse rates.
- C,afterT3:verify432new/648reused arrays before shape analysis.
- D,afterT4/T5:report close-substitute examples and unverified limits,not only improved metrics.

Sources remain unreviewed with no commercial/redistribution authorization.
Maxwellian is assumed,not a measured EEDF. Wall/heavy-particle quenching,
ionization/recombination,complete4p mixing and spatial radiation transport remain
missing. Small beta can make omitted losses important. Rollback means leaving
new entries unused while preserving old inputs/code/results,not destructive
reversion. No new dependency,migration or external service is required.
