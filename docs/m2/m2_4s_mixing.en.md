# M2:4s electron mixing, paired-channel ablation and source conflicts

Stage158,2026-10-22. [中文](m2_4s_mixing.zh.md).

## Purpose and scope

Add state-resolved electron transfers among four4s levels to the saved stage157 stepwise network.
This is the bounded extension the user confirmed, not a new platform or interface restructure.
Determine how mixing changes metastable return and diagnostic ratios, then identify influential
channels through paired removal. Preserve historical inputs, source code and results.

```mermaid
flowchart LR
    A[6 official upward4s tables] --> B[State/J/g/energy/threshold mapping]
    A --> C[Conflicting duplicate at5eV;default reject]
    B --> D[Two explicit onset models;Maxwellian averages]
    C --> D
    D --> E[6 upward and6 inverse transfers]
    F[Saved127-process stage157 baseline] --> G[139 processes;15 states]
    E --> G
    G --> H[Full populations;source/detector spectra]
    G --> I[Six paired removals;populations/line areas]
    G --> J[Keep-first/keep-last sensitivity;populations/line areas]
```

## Sources and mechanisms

The official [LXCat NGFSRDW database](https://www.lxcat.net/NGFSRDW) attributes Ar4s
fine-structure excitation data to Gangwar et al.,JAP111,053307(2012). These are actual exported
RDW theoretical cross sections, not measured or project-fitted rates. The
[manifest](../../data/manifests/ar_i_4s_mixing_stage158_v0.1.0.yaml) retains raw hashes, selection and
export links, site process numbers and references. Local retrieval date October22 and server
export-header date October21 are both preserved.

| Upward pair | Nominal threshold/eV | Lower/upper g |
|---|---:|---:|
| 1s5→1s4 | 0.075 | 5/3 |
| 1s5→1s3 | 0.175 | 5/1 |
| 1s5→1s2 | 0.280 | 5/3 |
| 1s4→1s3 | 0.100 | 3/1 |
| 1s4→1s2 | 0.205 | 3/3 |
| 1s3→1s2 | 0.105 | 1/3 |

Mixing here means state-resolved inelastic electron transfer, not forcibly distributing the total4s
population by statistical weights. Upward processes retain energy thresholds. Maxwellian inverse
rates use NIST gaps and each4s level's g:

\[
R_{ij}=n_e k_{ij},\quad k_{ji}=k_{ij}(g_i/g_j)\exp[(E_j-E_i)/T_e].
\]

Integration retains original nominal thresholds; offsets from atomic gaps are recorded. Transfers
remove/add identical ne*k terms and are not external particle losses. Metastables can transfer to
resonance4s levels, which return rapidly to ground through the retained assumed beta*A losses.
This competes with the stepwise4p/cascade return and need not rescale all lines uniformly.

Four4s levels yield six energy-ordered pairs and twelve directional processes:127→139 processes,
with15 states unchanged. Complete six-pair inventory is not complete physical4s closure. The
stepwise model still has34/40 pairs;4p mixing,walls/heavy-particle quenching,ionization/recombination
and solved radiation transport remain absent.

## Two explicit numerical choices

Retain both stage157 onset models: `zero_onset` inserts zero at nominal threshold and joins the first
strictly-above sample; `clipped_table` integrates the original interpolant only above threshold,
retaining its right limit. Raw bytes are unchanged; no table extrapolation. Their difference is
limited model-choice sensitivity, not RDW accuracy, a confidence interval or physical-error bound.

The1s3→1s2 table also contains two different values at5eV:6.340000e-20 and6.344250e-20m2.
The frozen parser correctly rejects this non-increasing grid. A new independent reader defaults
to `reject`; the explicit primary reference uses `keep_first`, with `keep_last` as sensitivity.
Only adjacent equal-energy rows can be selected: no sorting or averaging. Original line numbers,
both values and choices are audited. Neither choice corrects or certifies the source.

## Interpreting ablations

Each onset arm uses its corresponding saved baseline with identical Te/ne,atomic inputs,
assumed beta=1 and instrument settings. The baseline populations are never re-solved.
The retained stepwise rates and added mixing rates both follow the named onset strategy in each
arm. Cross-arm differences are therefore joint model changes,not effects attributable solely to
mixing thresholds. Within-arm mixing on/off,paired removal and duplicate-row comparisons hold
all other coefficients fixed.

Remove one upward/inverse pair at a time while retaining the other five and all127 baseline
processes. Compare metastable sum,line areas and ratios to fixed811.5311nm against full mixing.
These are six separate finite model changes, not additive contributions,derivatives or uncertainty.

Only full models generate broadened source and detector spectra. Ablations and duplicate-row
sensitivity compute populations and integrated optically-thin line areas:

\[
L_{ul}=n_{Ar}f_u A_{ul}(E_u-E_l)e\ell/(4\pi).
\]

Full-model areas are cross-checked against the frozen checked spectrum adapter. The additional
models avoid repeated broadening/detector propagation. Ratios use unclipped line areas,not saturated
ADC peaks. The generic instrument and absolute scale remain assumed,not calibrated.

## Interfaces and maintenance

`kinetics/mixing_4s.py` provides a conflict-rejecting reader, anchored mapper, explicit coefficient
records and paired assembly. `read_mixing_export` returns a strict dataset plus conflicts;
`map_4s_mixing` rejects reverse,wrong-J/shell,duplicate or threshold-mismatched input;
`add_4s_mixing_pairs` supplies independent direction switches and subset/complete-six-pair contracts.
Available baseline matrix/process,Te/ne,gap/weight and radiation identities are checked. The bare
coefficient API does not certify scientific provenance.

`workflows/build_m2_4s_mixing.py` binds raw and saved inputs,restores14 ground collision-pair
metadata records and runs the two arms,ablations and duplicate sensitivity. Source remains
unreviewed;default promotion and human approval remain false. No historical bytes are overwritten.
Scoped tests only;historical unattributed full-suite failures remain a limitation.

```powershell
./.venv/Scripts/python.exe -B -X utf8 -m workflows.build_m2_4s_mixing reports/my_4s_mixing_v0.1.0
```

Fresh output required. `inspect(directory)` checks saved byte/source identities without science
replay. [LXCat citation/redistribution restrictions](https://nl.lxcat.net/instructions/how_reference.php)
are unchanged.

## Actual results and figure

[Saved results](../../reports/m2_4s_mixing_20261022_v0.1.0/results.en.md) /
[Ablations](../../reports/m2_4s_mixing_20261022_v0.1.0/ablations.csv) /
[Duplicate sensitivity](../../reports/m2_4s_mixing_20261022_v0.1.0/duplicate-sensitivity.csv) /
[Receipt](../../reports/m2_4s_mixing_evidence_20261022_v0.1.0/execution-receipt.json).

One formal run52.673646s:72 averages (6pairs×3Te×2onsets×2duplicate choices),144 new population
solutions:18 full,108 paired removals and18 duplicate choices. Only18 full solutions generate
source/detector spectra;126 additional solutions use line areas only. Zero baseline solutions,
fits,training or noise draws. Te=1/3/5eV crossed with ne=1e15/1e16/1e17m-3.

At ne=1e16m-3,the primary `zero_onset` results are:

| Te/eV | Old/new metastable sum | Old/new29-branch radiance W m-2 sr-1 | Old/new750.39/811.53nm ratio |
|---|---:|---:|---:|
| 1 | 5.92135e-7 / 1.12978e-8 | 1.71065e-4 / 1.75527e-5 | 0.041829 / 0.784517 |
| 3 | 6.10006e-4 / 7.53793e-5 | 0.698952 / 0.212707 | 0.103691 / 0.481080 |
| 5 | 0.00258514 / 0.000624849 | 4.374331 / 1.825135 | 0.103015 / 0.288839 |

The metastable reservoir available to feed4p is depleted through resonance-state returns. Total
line radiance can decrease while selected ratios increase. A larger ratio does not imply a brighter
absolute numerator line. These outcomes depend on the imposed beta=1/truncated network and do not
establish experimental accuracy. Radiance sums include outside-detector branches,not detector counts.

At3eV/1e16m-3,the paired-removal effects relative to full mixing are:

| Removed pair | Max ratio change,zero onset | Clipped table | Metastable-sum change,zero onset |
|---|---:|---:|---:|
| 1s5↔1s4 | 37.12% | 44.61% | +97.86% |
| 1s5↔1s3 | 0.287% | 0.177% | +0.111% |
| 1s5↔1s2 | 22.40% | 15.00% | +47.72% |
| 1s4↔1s3 | 5.856% | 5.405% | +4.204% |
| 1s4↔1s2 | about1.33e-7% | about2.05e-7% | about+5.09e-8% |
| 1s3↔1s2 | 17.41% | 15.73% | +12.58% |

Across9 cases,the largest1s5↔1s4 paired-removal ratio changes are51.05% and56.58% in the two
arms. Importance within this reference is not universal discharge dominance. Small resonance-to-
resonance sensitivity does not mean a zero coefficient;both states return rapidly here. Removal
effects are neither additive nor linear sensitivity coefficients.

The conflicting5eV first/last-row choice changes line areas by at most2.416e-6 relative,or0.0002416%,
in this grid. This local insensitivity is not a policy to silently accept arbitrary source conflicts.

The joint onset-model line-area difference reaches19.2873%,versus0.9266% before4s mixing was
included. Prior spectral insensitivity does not necessarily survive added mechanisms. Maximum
single-channel rate difference from onset handling is about105.18% at1eV. The19.29% is still not a
physical-error bound,and combines retained stepwise/new mixing onset changes rather than isolating
one mechanism.

Figure:upper-left compares4s fractions;blue is explicitly only the zero-onset no-mixing baseline.
Upper-right compares each full model against its corresponding onset baseline. Lower-left shows
zero-onset expected pixel spectra. Lower-right is the zero-onset paired-removal heatmap,with saved
case indices rather than time;darker indicates a larger finite change,not higher confidence.

## Verification and next priority

Final130 scoped tests passed28.76s;Ruff/format4files and strict typing2sources passed. The first
run had129 passes/1 failure because a frozen stage157 test's broad filename glob also read the new
mixing downloads. Only the three newly downloaded files were renamed into a distinct prefix;
raw bytes and frozen tests were unchanged. The failing regression plus13 core tests then passed,
followed by the complete scoped130-test pass. No historical file was moved or deleted.

Focused review found no blocker;one minor baseline-label ambiguity was verified and fixed before
the formal run.17 outputs,98 source bindings,27 NPZ fields.2502 process rows reconstruct18 full
matrices exactly;removing both stored directions reconstructs108 ablation matrices exactly.
270 population rows and522 line rows match arrays. Maximum relative conservation1.34e-16 and
population residual6.98e-23 are numerical checks,not physical accuracy.
All263 previously protected historical files have identical hashes before and after execution;
the evidence directory retains the detailed inventory.

Across18 full spectra,11 saturated-pixel instances occur;maximum expected count265032.72 exceeds
the16-bit ADC limit. Saturation and unclipped expectations are saved separately;ratios/ablations
do not use clipped peak heights.

Next priority:a joint resonance escape-factor beta/onset sensitivity map,holding current sourced
collision data fixed to determine how return pathways and diagnostic ratios change under explicit
assumptions. This tests the beta=1 reference interpretation before treating it as robust.4p mixing
and other omitted mechanisms remain on the subsequent list;complete six-pair inventory is not
project completion or complete physical closure.
