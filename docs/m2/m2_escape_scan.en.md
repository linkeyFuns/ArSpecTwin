# M2: independent resonance escape scan and nontrivial ratio screening

Stage159, 2026-10-22. [中文](m2_escape_scan.zh.md).

## 1. Purpose

After introducing electron-induced 4s mixing, a metastable can transfer to 1s4 or
1s2 and return to ground through VUV emission. The effective return depends on
net resonance escape. A temperature response at beta=1 therefore does not by
itself establish a robust thermometer when escape is unknown.

This stage keeps the saved139-process,15-state network and its two threshold
policies, changing only two resonance return rates. It asks how the assumptions
affect metastables and red/NIR integrated radiances, whether distinct-upper line
ratios retain one common temperature direction, and how that response compares
with the nuisance envelope from escape, density and threshold treatment.

```mermaid
flowchart LR
    A[18 saved139-process networks] --> B[Validate matrices and sourced betaA]
    B --> C[Independent beta1s4 x beta1s2 grid]
    C --> D[Both beta1: reuse18 saved populations and line areas]
    C --> E[Other630 points: solve populations only]
    E --> F[Analytic line areas; no spectral or detector replay]
    D --> G[45 distinct-upper ratios in each of two domains]
    F --> G
    G --> H[Temperature response, common monotonicity, nuisance envelope]
    H --> I[Report pass or failure without forcing recommendations]
```

## 2. Physics and limits

The two effective rates are independently parameterized as

\[
R_{1s4\to g}=\beta_{1s4}A_{1s4,g},\qquad
R_{1s2\to g}=\beta_{1s2}A_{1s2,g}.
\]

Beta represents an assumed net population return, not detector transmission.
It multiplies only the VUV returns, not red branches, collision rates or atomic
A values. Each transfer removes population from its source and adds it to
ground. Beta0 remains an explicit zero-rate record, not an external sink.

Beta1 is the complete-net-escape reference. Small beta suppresses that return;
beta0 is a mathematical boundary, not a solved completely trapped radiation
field. Actual escape depends on absorption, line profiles, geometry and spatial
structure. No optical depth or geometry-specific beta(tau) is inferred here.
See [Holstein, Physical Review72,1212(1947)](https://journals.aps.org/pr/abstract/10.1103/PhysRev.72.1212)
for classical resonance trapping. For general escape-probability statistical
equilibrium methodology and geometry dependence, see
[van der Tak et al., A&A468,627–635(2007)](https://www.aanda.org/articles/aa/pdf/2007/23/aa6820-06.pdf).
The latter is methodological background; neither RADEX molecular data nor its
transport implementation is used in this Ar model.

Red/NIR emission still has an imposed, unverified optically thin assumption:

\[
L_{ul}=n_{\rm Ar}\ell f_u A_{ul}(E_u-E_l)e/(4\pi).
\]

Density and path length retain the previous assumptions. Ratios use untruncated
energy radiances, not ADC peaks, photon-count ratios or normalized peak areas.
Same-upper branching ratios cancel population and therefore carry no population
temperature information in this conditional model. Real measurements also need
response correction and deblending.

## 3. Grid

| Axis | Values |
|---|---|
| Te/eV | 1,3,5 |
| ne/m^-3 | 10^15,10^16,10^17 |
| Threshold policy | zero_onset,clipped_table |
| beta1s4 | 0,1e-6,1e-4,1e-2,0.1,1 |
| beta1s2 | Same values, independently combined |

There are648 combinations:18 saved beta=(1,1) populations and line areas are
copied exactly;630 new populations are solved. There are no new rate integrals,
intrinsic broadening, instrument forwards, fits or noise draws. The previous
keep_first duplicate policy is fixed, not rescanned. Both threshold arms change
the existing stepwise and4s mixing treatments together; their difference is not
attributable to one new channel alone.

Separate reports cover `positive_beta_only` (both positive) and
`including_zero_boundary` (including either zero). Samples have no probability
weights and their range is not a confidence interval.

## 4. Ratio screen

Within the declared650–1100nm AIR band, select the largest A times atomic energy
gap branch for each upper state. This is a within-upper branch choice, not a
cross-upper brightness cutoff. Ten upper states form45 unordered pairs. Inverse
ratios only reverse log signs and add no independent information. All29 line
areas remain saved.

Let q include density, onset policy and both escape factors. Define

\[
W=\max_{T_e}[\max_q\ln R(T_e,q)-\min_q\ln R(T_e,q)],\qquad
S=\min_q|\ln[R(5,q)/R(1,q)]|.
\]

Passing requires a common strictly increasing or decreasing direction on all
fixed-q paths at1,3,5eV, S>=ln(1.10), and exp(W)<=1.10. These10% rules are
explicit engineering policies, not accuracy, measurement error or an
identifiability theorem. Sampled monotonicity does not prove behavior between
the three points.

Passing pairs sort first, then lower W/S ranks ahead. Near-zero S gives no
finite score. Density is part of the worst envelope, not assumed known. Rank1
does not mean eligible or recommended. Failure over this broad domain does not
rule out usefulness over a constrained local domain.

## 5. Outputs and figure

Formal directory: `reports/m2_escape_scan_20261022_v0.1.0`.

- `scan.npz`:15 fields for coordinates,15 populations, matrices,29 line areas and reuse flags.
- `scan-cases.csv`:648 conditions with ground/metastable fractions, summed line radiance and residuals.
- `representative-lines.csv`, `ratio-screening.csv`:10 lines and90 domain-specific score rows.
- `escape-reference.json`: policy, counts and physical limits; manifest binds all input/output bytes.
- `escape-map.png/svg`:2x2 figure, plus bilingual result indexes.

Upper left: log metastable sum at Te3eV,ne1e16m^-3,zero_onset. Upper right:
750.39/811.53nm energy-radiance ratio. Beta samples are equally spaced categories,
not a continuous log axis. Lower left: only the top10 positive-beta candidates;
green alone means passing every rule. Lower right: the rank1 candidate's
density/positive-beta envelope at each Te, separately for the two onset arms.
Curves are unweighted scenario medians, not expected predictions; shading is
not a confidence band. Connecting segments are not additional temperature solves.

Run from the project root using the existing environment:

```powershell
.\.venv\Scripts\python.exe -B -X utf8 -m workflows.build_m2_escape_scan reports/m2_escape_scan_new_version
```

Only a new output directory is accepted. Existing paths and children of frozen
results are rejected. `inspect` checks byte identities and flat inventory only,
without replaying physics. Future source changes should remain versioned because
editing a bound source invalidates the saved result's provenance.

## 6. Software and verification

`resonance_reweight.py` validates matrix/process identity and original betaA,
then replaces only two records in place. `ratio_robustness.py` implements the
independent score. `build_m2_escape_scan.py` restores saved networks, runs the
grid and writes provenance and figures. Raw NIST bytes must match the atomic
snapshot's bound hash; matching state IDs alone is insufficient. The identity
beta path returns the original network without modifying saved input arrays.

Tests cover independent factors, zero-rate conservation, invalid baselines,
analytic synthetic scores, same-upper exclusion, extreme numeric overflow,
exact18-case reuse, source mismatch and output preservation. The final101 related
tests pass in14.66s; static/format checks pass for six new code/test files and
strict typing passes for three production sources. Two failing regressions
exposed boolean-to-number coercion in screening config; strict numeric fields
fix it and both cases are included in the final run. Independent review reports
no remaining issues and recomputes90 small-grid score rows with explicit loops,
agreeing exactly on numeric metrics and monotonic directions. The historical
unattributed stage152 full-suite failures remain; no full-suite rerun is made.

### Formal results

One formal run takes6.006899s:648 combinations,630 new populations,18 reused,
zero new rates/source/detector/fits/noise. There are10 outputs plus one manifest,
119 source bindings and15 NPZ fields. Independently rebuilding648 matrices from
old CSV records with only the two resonance rates changed agrees elementwise.
All18 beta1 population and29-line arrays equal the saved baseline exactly.
All292 historically protected file SHA-256 values remain unchanged.

Maximum population relative residual is1.4010e-18, relative column-conservation
residual1.4429e-16, and normalization deviation8.8818e-16. These establish
numerical consistency of the discrete equations, not physical-model accuracy.

**Both domains yield0/45 passing pairs.** Every pair exceeds the nuisance limit;
28 in each domain also lack common monotonicity and22 also lack sufficient
minimum temperature response. Rejection reasons overlap and cannot be summed
as candidate counts.

Top positive-beta pairs, all failing and not recommendations:

| Ratio/nm | Worst nuisance factor exp(W) | Minimum endpoint factor exp(S) | W/S |
|---|---:|---:|---:|
| 750.3869/811.5311 | 2.701605 | 1.959088 | 1.477885 |
| 751.4652/811.5311 | 9.442735 | 2.547610 | 2.400932 |
| 750.3869/912.2967 | 3.788563 | 1.726163 | 2.439980 |

Rank1 decreases with Te along every fixed nuisance path, yet its fixed-Te joint
nuisance envelope exceeds its weakest endpoint temperature factor. Including
beta0 gives2.708649, leaving the conclusion unchanged; failure is not caused
only by the mathematical boundary. The2.70 factor belongs to the joint density,
escape and threshold domain, not to beta or any one source in isolation.

At Te3eV,ne1e16m^-3,zero_onset, three equal-beta examples are:

| beta1s4=beta1s2 | Ground fraction | Metastable sum | Sum of29 line radiances/W m^-2 sr^-1 |
|---|---:|---:|---:|
| 1,reused | 0.999924579 | 7.537926e-5 | 0.212706733 |
| 1e-6 | 0.982268077 | 0.011014222 | 35.0003454 |
| 0,mathematical boundary | 0.701854526 | 0.184724927 | 587.768289 |

Suppressed effective return increases excited-state storage and modifies
stepwise feeding. Large brightness at very small beta indicates that omitted
wall loss, quenching and ionization may matter; these extremes are not validated
discharge predictions. The750.39/811.53 ratio spans0.257961–0.481080 over this
condition's full beta grid.

[Formal results](../../reports/m2_escape_scan_20261022_v0.1.0/results.en.md) /
[Full scores](../../reports/m2_escape_scan_20261022_v0.1.0/ratio-screening.csv) /
[Execution receipt](../../reports/m2_escape_scan_evidence_20261022_v0.1.0/execution-receipt.json).

## 7. Next direction

Use the formal result to decide whether one ratio suffices with unknown escape.
If none passes, do not loosen the rules to force a recommendation. Next test
whether joint multi-line information separates Te from escape, refining only
the temperature/density subdomain that needs it. Add sourced missing processes
or spatial losses afterwards. Missing4p mixing, wall/heavy-particle quenching,
ionization/recombination and radiation transport preclude full physical closure.
Sources remain unreviewed and defaults are not promoted.
