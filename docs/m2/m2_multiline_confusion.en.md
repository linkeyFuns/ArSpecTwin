# M2: finite-library temperature confusion of multi-line shapes

Stage160,2026-10-22. [中文](m2_multiline_confusion.zh.md).

## 1. Purpose

[Stage159](m2_escape_scan.en.md) found no passing single-ratio candidate over
the broad escape/density/onset domain. That does not establish that the entire
spectrum lacks temperature information. Different4p feeding pathways may leave
joint relative-intensity constraints. This stage searches the saved648 spectra
for concrete pairs with different Te but similar multi-line shape.

This is a local saved-result analysis, not a new physics model or trained
regressor. Atomic data, cross sections,139 processes, populations, thin branches
and instrument assumptions stay unchanged. Both beta factors and onset remain
nuisances; density is either exactly known or allowed to vary across its saved
values. Unique recovery of Te and beta is not assumed.

```mermaid
flowchart LR
    A[648 saved29-line vectors] --> B[10 distinct-upper representative lines]
    B --> C[Two-line750/811 subset]
    B --> D[All10 lines]
    C --> E[Profile one free common positive brightness]
    D --> E
    E --> F[Different sampledTe only]
    F --> G[Knownne: exact same density]
    F --> H[Unknownne: allow cross-density alternatives]
    G --> I[Nearest alternative and explicit sample coordinates]
    H --> I
    I --> J[Finite-library confusion,not accuracy or continuous identifiability]
```

## 2. Inputs

The same ten distinct4p uppers are represented by AIR lines at750.3869,
751.4652,763.5106,794.8176,810.3693,811.5311,826.4522,840.8210,842.4648,
and912.2967nm. The two-line control is750.3869/811.5311nm, not a claim that
this ratio passed. Its lines are a subset of the ten-line observation.

There are648 samples:two onset arms,nine Te/ne conditions,and6x6 independent
beta combinations. The positive-beta domain has450; the boundary-inclusive
domain has648. Each sample keeps onset,case,Te,ne,both betas and a stable saved
integer ID. The domains are separate rather than silently mixing beta0 into
positive-beta conclusions.

All values are copied untruncated integrated **energy radiances**, not ADC peaks
or photon counts. Same-upper thin branches are fixed proportional copies, so
only one branch represents each upper. Source review status, threshold handling,
keep_first choice and source-rights limits are inherited.

## 3. Eliminate common brightness analytically

For positive line vectors I and J, allow a single positive multiplier alpha on
the alternative. Define

\[
x_l=\ln I_l-\ln J_l,\quad c=\ln\alpha,\quad
d(I,J)=\min_c\max_l|x_l-c|.
\]

The center of the smallest containing interval gives the exact solution:

\[
c_*=(\max_l x_l+\min_l x_l)/2,\qquad
d=(\max_l x_l-\min_l x_l)/2.
\]

After scaling, every I/(alpha J) lies in[exp(-d),exp(d)]. Distance is symmetric
and invariant to independent overall brightness or line ordering. Logs avoid
overflow from direct positive division; logalpha is saved without forcing its
exponentiation. This is a closed-form minimax profile, not numerical fitting.

With two lines,d is half the log-ratio difference. Ten lines have at most nine
relative-shape degrees of freedom after removing brightness; this does not
guarantee independent constraints on Te,ne and the two betas. Adding lines
cannot reduce the distance for the same sample pair, or the nearest distance
of a query over the same candidate domain. Tests check these properties.

Each line's log residual has equal importance, without intensity/noise weights.
Weak lines therefore count as much as bright lines. This is an ideal line-area
shape comparison, not detector measurability or noisy diagnostic performance.

## 4. Different-temperature alternatives

For each query,exclude all same-Te samples even if beta or onset differs. Known
density requires exact same ne; unknown density allows all saved ne values.
Both onset arms and independent betas may change. Ties select the first saved
index. A query without an eligible different-Te candidate raises a coverage
error instead of being certified as separated.

| Domain | Samples | Unordered cross-Te pairs,knownne | Unknownne |
|---|---:|---:|---:|
| Both betas positive | 450 | 22,500 | 67,500 |
| Including zero boundary | 648 | 46,656 | 139,968 |

Each feature set uses both modes/domains,forming eight comparisons. There is one
nearest alternative per query per setting,4,392 rows. Directed nearest records
can share the same pair but do not duplicate unordered-pair counts. Another24
rows record the minimum for Te pairs1/3,1/5,3/5 in all eight settings.

## 5. Threshold interpretation

For epsilon=1%,5%,10%,a query has a close substitute when
d<=ln(1+epsilon). After optimal common scaling,every line then matches within
the multiplicative interval[1/(1+epsilon),1+epsilon]. This is **not ordinary
linear symmetric +/-epsilon**, and not overlap of two independent uncertain
measurements. A1e-14 log tolerance only handles floating-point boundaries.

The reported fraction counts grid samples,not misclassification probability.
Neither onset nor beta has a probability prior; resampling can change fractions.
Only Te1,3,5eV are represented. Separation of these saved classes cannot prove
a continuous inverse or specify temperature error. Same-Te alternatives are
excluded,so uniqueness of beta at fixedTe is not tested. This is not already a
joint Te–beta inversion or a proof of beta identifiability.

If ten lines improve separation,the result motivates local refinement and later
instrument/noise analysis. If close alternatives persist,retain their coordinates
and provenance rather than concealing ambiguity with a more complex estimator
or loosening thresholds to manufacture success.

## 6. Software and outputs

`identifiability/multiline_confusion.py` handles positive-array distances and
candidate filters without CR/instrument calls. The versioned workflow reads
saved lines and writes provenance and comparisons. `fits=0` means no numerical
optimizer calls; a closed-form common-brightness profile is still evaluated.

Formal directory:`reports/m2_multiline_confusion_20261022_v0.1.0`.

- `shape-library.npz`:the original ten line areas,coordinates,two648x648 distance matrices and IDs.
- `samples.csv`:648 conditions; `nearest-alternatives.csv`:4,392 nearest records.
- `tolerance-screen.csv`:eight settings x three thresholds; `temperature-pair-minima.csv`:24 minima.
- `confusion-reference.json`:summary and limits; PNG/SVG figures and bilingual result indexes.
- A manifest binds all source/output bytes; `inspect` checks identity and inventory only.

```powershell
.\.venv\Scripts\python.exe -B -X utf8 -m workflows.build_m2_multiline_confusion reports/m2_multiline_confusion_new_version
```

A new output directory is mandatory; existing paths or children of frozen
results are rejected. The figure shows only positive beta:top left is the
globally closest different-Te pair;top right is the cumulative grid fraction of
nearest distances;bottom panels give ten-line Te-pair minima for known/unknownne.
Diagonal entries are not compared. Figure percentages mean100[exp(d)-1],not
percentage temperature error.

## 7. Verification and actual results

Hand-derived fixtures cover ln2 two-line distance,brightness/permutation
invariance,nondecreasing distance with added lines,extreme positives,same-Te
exclusion,density modes,ties and absent candidates. Integration uses the actual
saved library to check exact line reuse,eight pair counts,4,392 records and
profiled residuals without solving CR.

### Formal execution and checks

One formal analysis takes4.497136s with zero new rate averages,CR populations,
source/detector forwards,numerical fits or noise draws. There are11 outputs plus
one manifest,133 source bindings and13 NPZ fields. All648x10 line areas equal
the parent elementwise. Two independently reconstructed distance matrices from
raw uncentered log intensities agree within1.7764e-15. All4,392 alternatives are
minima in their eligible domains; direct optimal-scale residuals agree within
1.6653e-15 and all24 threshold counts agree. All314 historically protected file
hashes remain unchanged; the figure was visually inspected.

The final113 related tests pass in16.13s,including17 new cases. Static/format
checks pass for four files and strict typing for two production sources. One
independent review reports no remaining Critical/Important/Minor issues and
recomputes4,392 records,eight summaries,24 thresholds and24 temperature-pair
minima from the test artifact. No full-suite rerun; the historical stage152
unattributed failures remain a limitation.

### Positive beta: joint shape adds separation

Percentages below mean100[exp(d)-1],not temperature error. Each setting has450 queries.

| Observation | Density | Closest cross-Te mismatch/% | Substitutes at1% | At5% | At10% |
|---|---|---:|---:|---:|---:|
| Two750/811 lines | Known | 0.0018315 | 189/450 | 321/450 | 348/450 |
| Two750/811 lines | Unknown | 0.0018315 | 269/450 | 326/450 | 355/450 |
| Ten lines | Known | 18.931438 | 0/450 | 0/450 | 0/450 |
| Ten lines | Unknown | 18.888731 | 0/450 | 0/450 | 0/450 |

With unknownne and the5% template rule,two lines give326/450 close substitutes
(72.44% of grid queries),while ten give none. Free brightness has already been
removed,so the improvement reflects relative4p populations in this model,not
absolute intensity. The72.44% is not an actual misclassification probability.

Ten-line temperature-pair minimum mismatches are:

| Te pair/eV | Knownne/% | Unknownne/% |
|---|---:|---:|
| 1 / 3 | 18.931438 | 18.888731 |
| 1 / 5 | 44.204985 | 43.886029 |
| 3 / 5 | 22.616770 | 20.332185 |

The1–3eV pair is closest among these three classes. Even exact known density
does not eliminate the nearly matching two-line examples.

### Explicit sample examples

The closest positive-beta two-line samples are314 and520,both atne1e17m^-3,
with Te5 and3eV. Sample314 uses zero_onset,beta1s4=0.1,beta1s2=1e-4;
sample520 uses clipped_table,beta1s4=1e-4,beta1s2=0.1. Their profiled distance
is only1.831490e-5:a concrete cross-temperature near-copy,not an inference
solely from a sensitivity curve.

The closest positive-beta ten-line pair with unknownne is89 and483:

| ID | Te/eV | ne/m^-3 | Onset | beta1s4 | beta1s2 |
|---:|---:|---:|---|---:|---:|
| 89 | 1 | 1e17 | zero_onset | 1e-4 | 1 |
| 483 | 3 | 1e16 | clipped_table | 1e-4 | 1e-2 |

Their d=0.173017837 and optimal logalpha=-6.723529494. Simultaneously matching
all lines still requires at least a1.188887 multiplicative tolerance factor.
One maximum absolute log residual occurs at811.5311nm. Not every line differs
by18.89%; a single-line discrepancy is not substituted for the full-vector test.

Including beta0 leaves ten-line minima unchanged and all screens at0/648.
The two-line5% count is470/648 in both density modes,coincidentally equal here;
unknown-density minimum mismatch becomes0.00095944%. The ten-line improvement
is therefore not manufactured by omitting beta0,which remains a mathematical
boundary rather than a radiation-transport prediction.

## 8. Progress and next step

The project has progressed from sourced stepwise/4s-mixing forward models and
wide-domain single-ratio screening to discrete multi-line temperature separation.
No learner or duplicate launcher was added,and this is not claimed as a complete
inverse model. Nearer temperatures,weak-line measurability,response errors and
missing physics remain relevant.

Next add sourced cross-section averages and CR forwards atTe2 and4eV,refining
1/3/5 to1/2/3/4/5. Reintegrate rates at the new temperatures and reuse old
points rather than interpolating new spectra. Retain beta,ne and onset choices
initially to test adjacent-temperature substitutes,then select local refinement
or the instrument/noise layer. Sources remain unreviewed,defaults unpromoted,
and neither complete closure nor actual accuracy is established.

[Formal results](../../reports/m2_multiline_confusion_20261022_v0.1.0/results.en.md) /
[Nearest alternatives](../../reports/m2_multiline_confusion_20261022_v0.1.0/nearest-alternatives.csv) /
[Execution receipt](../../reports/m2_multiline_confusion_evidence_20261022_v0.1.0/execution-receipt.json).
