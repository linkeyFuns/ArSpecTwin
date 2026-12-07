# M2: sourced stepwise cross sections and onset-policy comparison

Stage157, 2026-10-22. [中文版](m2_ngfsrdw_stepwise.zh.md).

## 1. Deliverable and scientific status

Stage155 added resonance-state ground returns but still fed every4p level only from ground;
line strengths therefore shared a common scale factor. Stage156 supplied the stepwise interface.
This stage acquires actual state-resolved4s→4p cross sections and uses a declared subset in new
population and spectral calculations. Different4s feed channels can change relative4p populations.

The source is the official [LXCat NGFSRDW database](https://www.lxcat.net/NGFSRDW), not fitted
experimental data, illustrative rates or software fixtures. Its Ar group assigns metastable4s→4p
data to Srivastava, Stauffer and Sharma, PRA74,012715(2006), and resonance4s→4p data to Gangwar
et al., JAP111,053307(2012). This work uses the actual exports and their source descriptions;
it does not claim a complete reproduction or deep reading of those papers.

These are **sourced numerical, conditional simulations with explicit onset assumptions**, not
physically validated threshold cross sections. Several raw tables contain nonzero samples below
their nominal thresholds and cannot satisfy the frozen strict integration contract unchanged.

```mermaid
flowchart LR
    A[Official exports:39 tables] --> B[State/J/configuration/energy/unit mapping]
    B --> C[34 represented onset intervals]
    B --> D[5 missing onset intervals;1 unlisted pair]
    C --> E[Two explicit onset models]
    E --> F[3 Maxwellian Te values;204 averages]
    F --> G[Existing hash-bound CSV loader;unreviewed]
    G --> H[15 states;127 processes;2x9 new populations]
    H --> I[29 branches;source and8192-pixel spectra]
    J[Saved stage155 baseline] --> K[Population/line/ratio comparisons]
    I --> K
```

## 2. Source inventory and exclusions

Four unmodified files are saved as `data/raw/lxcat_ngfsrdw_ar_1s*_20261022.txt`. The
[source manifest](../../data/manifests/ar_i_ngfsrdw_stage157_v0.1.0.yaml) records their hashes,
stable selection links, temporary export links, selected site process IDs and references.
Local Asia/Shanghai retrieval was October22; the export header says October21. Both are retained.

| Initial state | Exported4p targets | Integrated pairs |
|---|---:|---:|
| 1s5,J=2,metastable | 10 | 10 |
| 1s3,J=0,metastable | 9 | 7 |
| 1s4,J=1,resonance | 10 | 8 |
| 1s2,J=1,resonance | 10 | 9 |
| Total | 39 | 34 |

Six of the40 candidate pairs remain unresolved. 1s3→2p9 was absent from the selected official
inventory, which is not proof of a physically zero rate. The remaining five have first sample
energies above their nominal thresholds and are excluded without filling:

| Pair | Threshold/eV | First sample/eV |
|---|---:|---:|
| 1s2→2p10 | 1.079 | 1.100 |
| 1s3→2p6 | 1.449 | 1.450 |
| 1s3→2p4 | 1.559 | 1.560 |
| 1s4→2p5 | 1.649 | 1.650 |
| 1s4→2p4 | 1.659 | 1.660 |

34/40 is pair-count coverage, not85% physical accuracy. Omitting a process from a truncated
reference network is different from asserting that its real coefficient is zero.

Mapping checks full initial/final Ar labels, shells, Paschen names, J, statistical weights and
anchored NIST energies. Atomic energy tolerance is1e-7eV; nominal-threshold/gap tolerance is
0.002eV. Offsets are retained; energy axes are not shifted. Tables require explicit eV/m2 units,
finite nonnegative values and a strictly increasing energy axis.

## 3. Explicit onset models

Let Δ be the original nominal threshold and E1 the first strictly-above-threshold sample.

- `zero_onset`: discard samples at/belowΔ, insert sigma=0 atΔ and join the original E1 sample
  linearly. This segment is an explicit assumption, not a measurement.
- `clipped_table`: integrate the original linear interpolant only at/aboveΔ, retaining its
  right-hand threshold value. This may retain a jump and is not claimed correct threshold physics.

The models agree above E1. Neither extrapolates outside a table; both exclude missing onset
intervals. Their difference measures only this limited numerical-model choice. It is not a
confidence interval, RDW uncertainty or physical-error bound, and does not cover resonance
structure, experimental cross-section disagreement or all reasonable interpolation choices.

## 4. Rates, inverse processes and populations

For an explicitly assumed Maxwellian with T in eV, directly integrate the analytic energy PDF:

\[
k_{sp}(T)=\sqrt{8e/(\pi m_e)}T^{-3/2}
\int_\Delta^{E_{max}}E\sigma_{sp}(E)e^{-E/T}\,dE.
\]

e is elementary charge; k is in m3/s. Adaptive quadrature is split at every linear cross-section
break, with sigma scaled before integration so absolute numerical tolerance does not swallow
1e-20m2 values. There is no discretized-EEDF renormalization, E/N conversion or high-energy sigma
extrapolation. The Maxwellian probability above Emax is recorded but is not a missing-rate bound.
Quadrature error estimates describe numerical integration only, not source-data uncertainty.

Stage156 detailed balance is retained:

\[
k_{ps}=k_{sp}(g_s/g_p)\exp[(E_p-E_s)/T],\quad R=n_e k.
\]

The exponent uses NIST gaps; integration uses original nominal thresholds. Their approximately
millielectronvolt offsets are recorded. This is a conditional reference mixing atomic/collision
sources, not an independently measured reverse cross section with perfect source consistency.

The59 original processes remain;34 upward and34 paired downward processes produce127 processes
over15 states. Every transfer removes/adds the same ne*k, conserving total modeled Ar atoms.
Te and ne remain prescribed; electron energy balance and ionization balance are not solved.

```mermaid
flowchart LR
    g[Ground] -->|Direct electron excitation| p[Different4p levels]
    g -->|Direct excitation| m[1s5/1s3 metastables]
    m -->|New stepwise feed| p
    p -->|Branch-dependent radiation| m
    p -->|Branch-dependent radiation| r[1s4/1s2 resonance states]
    r -->|Existing assumed beta*A| g
    p -->|New electron deexcitation| m
```

A metastable can now be excited to4p, radiatively transferred to a resonance4s level and returned
to ground. This is an effective metastable-return pathway, not simply an added brightness term.
Different feeding/branching rates can alter line ratios. beta=1 remains an imposed escape reference,
not a solved radiation-transport result.

## 5. Software and preserved contracts

`kinetics/ngfsrdw_stepwise.py` handles mapping, validation and explicit-onset Maxwellian averages.
`workflows/build_m2_ngfsrdw_comparison.py` verifies raw/source/baseline identities, exports rate files
and runs new networks only. Existing `stepwise_input.py`, `stepwise_4s4p.py`, population solver and
checked spectrum adapter are reused without edits.

Saved stage155 fractions, matrices, line radiances and detector spectra are read directly; no baseline
solution is repeated. The14 stage153 ground collision-pair metadata records are restored per case,
retaining Te/ne/gap/weight checks rather than reducing the baseline to an untyped bare matrix.

Rate files remain `source_supported`, `unreviewed` and `declared_subset`. This explicit conditional
workflow uses `require_source_review=False`; the existing default review gate is unchanged. Labels
do not grant fresh human approval, and hashes prove byte identity rather than scientific accuracy.

The observation retains29 air-wavelength branches with photon energies from atomic gaps. Source
range640–1200nm; detector650–1100nm,8192 pixels,0.1nm Gaussian ILSF,0.1s exposure and flat response.
Total Ar1e21m-3 and0.01m path are assumed. Expected counts and deterministic ADC output are distinct;
no random noise is sampled. Optical thinness is imposed, not established.

## 6. Execution and result entry points

```powershell
./.venv/Scripts/python.exe -B -X utf8 -m workflows.build_m2_ngfsrdw_comparison reports/my_ngfsrdw_reference_v0.1.0
```

A new directory is required; overwrite and descendants of sealed result directories are rejected.
`inspect(directory)` checks saved bytes/source hashes without replaying integration or science.

[Saved results](../../reports/m2_ngfsrdw_comparison_20261022_v0.1.0/results.en.md) /
[Coverage](../../reports/m2_ngfsrdw_comparison_20261022_v0.1.0/coverage.csv) /
[Line comparison](../../reports/m2_ngfsrdw_comparison_20261022_v0.1.0/line-radiances.csv).
Actual execution is recorded in the [receipt](../../reports/m2_ngfsrdw_evidence_20261022_v0.1.0/execution-receipt.json).

### 6.1 Actual reference results

One formal run took47.158580s:204 new rate averages,18 new population solutions and18 source/detector
spectra; zero baseline solutions, fits, training or noise draws. Conditions are Te=1/3/5eV crossed
with ne=1e15/1e16/1e17m-3. There are17 output files,75 source bindings,19 NPZ fields,2286 process
rows,522 line-comparison rows and204 rate-diagnostic rows.

The following uses `zero_onset` at ne=1e16m-3. Radiance sums include all29 branches, including
outside-detector branches; they are not detector counts.

| Te/eV | Old ground fraction | New ground fraction | Old metastable sum | New metastable sum | Old/new radiance sum W m-2 sr-1 |
|---|---:|---:|---:|---:|---:|
| 1 | 0.99993558 | 0.99999941 | 6.4425e-5 | 5.9214e-7 | 1.4524e-5 / 1.7106e-4 |
| 3 | 0.82302094 | 0.99938987 | 0.17697904 | 6.1001e-4 | 0.11794042 / 0.69895238 |
| 5 | 0.41399361 | 0.99741410 | 0.58600632 | 0.00258514 | 0.41471955 / 4.37433148 |

Air-wavelength line ratios at Te=3eV,ne=1e16m-3; fixed denominator811.5311nm:

| Numerator/nm | No-stepwise baseline | zero_onset | clipped_table |
|---|---:|---:|---:|
| 696.5431 | 0.0541371 | 0.0248531 | 0.0248245 |
| 750.3869 | 1.0933825 | 0.1036910 | 0.1036545 |
| 763.5106 | 0.3658630 | 0.2694061 | 0.2692944 |

The new feed structure invalidates the earlier common-line-scale interpretation for this reference
network. Magnitudes apply to this truncated network and its assumptions, not measured-discharge
accuracy. Maximum inter-policy line-area difference across9 cases/29 branches is0.926574%; it is
0.138941% at the selected3eV/1e16m-3 condition. Near-overlap in the figure is real, not a missing
arm. Shared RDW biases and omitted mechanisms are not bounded by this difference.

Small spectral response does not mean every coefficient is stable. At1eV, the1s2→2p2
clipped-table rate is about3.739 times the zero-onset rate (273.9% relative difference). The raw
table already has3.12e-18m2 at its1.5eV nominal threshold, followed by a2.5eV sample, so the onset
choice matters strongly. Here the initial resonance state has low population and fast radiative
return, so this coefficient difference does not propagate proportionally to observed lines.
Different conditions, escape factors or mixing may change that sensitivity. The0.927% spectral
difference must not be summarized as validated cross-section or all-rate accuracy.

CSV reconstruction matches every saved matrix element exactly for all18 cases; line CSV values
match NPZ values. Maximum relative column-conservation residual1.34e-16, population residual6.74e-23,
total line-energy integral difference4.44e-16. Maximum uncovered Maxwellian probability1.83e-34; maximum
relative quadrature error estimate3.68e-12. These are not physical-accuracy estimates.

At brighter conditions the maximum expected pixel count is759445.14 versus a16-bit ADC limit65535.
There are32 saturated pixel instances summed over18 spectra, counting arms separately, not32 bad
pixels in one device. Line ratios use unclipped integrated radiances, not saturated ADC peak heights.
The existing exposure-planning interface can subsequently adjust acquisition settings.

Figure panels show4s fractions, line-ratio factors relative to the no-stepwise baseline, expected
pixel spectra under the same instrument, and maximum inter-policy line-area difference per case.
Very low resonance-state fractions reflect fast retained beta*A returns; low instantaneous
population does not prove negligible flux contribution.

### 6.2 Verification and maintenance

20 new tests plus97 relevant existing tests passed:117 tests in24.62s. Ruff/format passed4 files;
strict typing passed2 sources. The first end-to-end run exposed a keyword-only spectrum API call;
the new caller was corrected without changing the frozen API. A frozen atomic test object was
likewise replaced by explicit copy construction.

One bounded independent review found no Critical/Important/Minor issues. For a real1s5→2p10
clipped-table channel at3eV, an independent segment-wise closed-form integral agreed with production
quadrature to about4.44e-16 relative. This checks numerical implementation only, not source physics
or human approval. No full-suite rerun: stage152's historical unattributed failures remain a stated
limitation. Historical preservation hashes and execution details are in the receipt.
All231 previously protected files had identical hashes before and after execution; historical
sources, configurations and results were not rewritten.

## 7. Limits and next step

Not included:4s/4p fine-structure electron mixing, ionization/recombination, walls/heavy-particle
quenching, and solved radiation transport. Complete4s closure remains false. Near-threshold source
quality still needs dedicated evaluation. No default input is promoted; prior models, results and
the M1 code-ready chain are preserved.

Next: add sourced4s-state electron mixing and inverse processes from the same database, then use
channel ablations to assess metastable-population and diagnostic-line-ratio sensitivity before
prioritizing additional data.

LXCat prohibits third-party redistribution and commercial use. Local research calculation does not
change those restrictions. Retain database name, original references and retrieval dates as required
by the [official citation/rights policy](https://nl.lxcat.net/instructions/how_reference.php).
