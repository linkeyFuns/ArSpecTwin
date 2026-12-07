# M2 4s-state classification and resonance-loss comparison

Stage155, 2026-10-21. [中文版](m2_resonance_losses.zh.md).

## 1. Purpose

Stage154 connected restricted populations to instrument spectra, but4s states returned
to ground only through electron deexcitation. This stage adds two known radiative
decays of the4s resonance states, distinguishes them from the metastable pair, and
computes nine new population/spectrum cases. The observation band,29 existing4p→4s
branches and generic instrument are unchanged. Baseline populations/spectra are read
from saved outputs; no baseline solve, cross-section averaging, fit or noise draw is repeated.

This is a sourced physical-mechanism increment, not complete4s closure or a transport solution.

```mermaid
flowchart LR
    G[Ar I ground] -->|ne*k excitation| P[Ten 4p states]
    G -->|ne*k excitation| R[Two 4s resonance states, J=1]
    G -->|ne*k excitation| M[Two 4s metastables, J=2 and 0]
    P -->|Existing radiative branches| R
    P -->|Existing radiative branches| M
    R -->|New: beta*A ground return| G
    R -->|Existing electron deexcitation| G
    M -->|Existing electron deexcitation| G
    M -. Stepwise feed not yet included .-> P
    R -. Stepwise feed not yet included .-> P
```

The two4p arrows partition the same29-branch inventory by lower state; they are not
two sets of29. The network grows from15 states/57 processes to15 states/59 processes.

## 2. Atomic basis and selection

Ar I ground has J=0. The four4s states, ordered by snapshot energy, are below; labels
can be checked against the [NIST Ar I level table](https://physics.nist.gov/PhysRefData/Handbook/Tables/argontable5.htm).

| Upper energy / eV | J | Role | Added E1 ground decay |
|---:|---:|---|---|
| 11.54835442 | 2 | Metastable | None |
| 11.62359272 | 1 | Resonance | 106.6660 nm, A=1.320×10⁸ s⁻¹ |
| 11.72316039 | 0 | Metastable | None |
| 11.82807116 | 1 | Resonance | 104.8220 nm, A=5.32×10⁸ s⁻¹ |

E1 selection requires opposite parity and ΔJ=0,±1, excluding J=0↔0; see the
[NIST ASD line help](https://physics.nist.gov/PhysRefData/ASD/Html/lineshelp.html).
The J=2/0 pair must not be assigned analogous allowed E1 ground losses. Omitting these
channels does not assert the absence of forbidden, multiphoton or collisional losses.

Both added wavelengths are vacuum UV. Values come from lines21/22 of the existing
NIST ASD5.12 export, retrieved2026-09-11, with the raw hash bound by the atomic snapshot.
Observed/Ritz wavelengths, A, accuracy codes AA/A+, probability referenceT7574 and line
referenceL2131 are retained; no numerical uncertainties are invented. This stage
cross-checked the two lines/A values against the [official persistent-line table](https://physics.nist.gov/PhysRefData/Handbook/Tables/argontable3.htm).
Online wavelength digits do not replace the local export and no raw data were downloaded.

Tests exposed a frozen importer's vacuum-column mismatch: it constructs a column using
the enum text`vacuum`, whereas the export uses`vac`. A dedicated reader handles the
literal VUV headers without altering the importer, raw bytes or historical results.
It checks the raw hash first and matches configuration, term, J, energy and statistical
weight against the existing upper levels, rather than guessing by nearby energy.

## 3. Explicit beta*A model

For resonance state r and ground g, the added net return rate is:

\[
R_{r\to g}=\beta_r A_{rg},\qquad0\le\beta_r\le1,
\]

\[
M_{rr}\leftarrow M_{rr}-\beta_r A_{rg},\qquad
M_{gr}\leftarrow M_{gr}+\beta_r A_{rg}.
\]

This is an effective escape-factor parameterization adopted by this model. Beta is a
supplied assumption, not inferred from ne, path length or spectra. Beta1 is the imposed
optically thin escape reference. Beta0 disables net resonance radiation as a mathematical
comparison; it is not a solved trapping limit. Absorption/transport in actual discharges
requires a more specific model and applicability conditions.

Both state-resolved betas are mandatory. Missing/extra entries, negative or above-unity
values, NaN/Inf and booleans are rejected. The [reference config](../../configs/models/ar_i_4s_resonance_stage155_v0.1.0.yaml)
sets both to1. A is not multiplied by ne. Atoms return to ground rather than leaving
the system, preserving total-atom conservation. Existing electron deexcitation remains;
no small default metastable loss is inserted.

The separate`resonance-atomic.yaml` contains ground, two upper levels and two vacuum
branches. It is a kinetic input, not merged into the air-wavelength observation snapshot.

| Purpose | Inventory |
|---|---|
| 4p→4s kinetics/observations | Existing29 air-wavelength candidate branches |
| 4s resonance→ground kinetics | Two new vacuum-UV branches with explicit beta*A |
| Observation instrument | Unchanged650–1100 nm,8192-pixel generic reference |

The emitted observation spectrum is still the original branch inventory, not a
full radiative-energy budget including VUV emission.

## 4. Why intensities change but ratios do not

In the current restricted network, each4p state p is fed only by ground electron
excitation and lost through ground deexcitation plus4p→4s radiation:

\[
\frac{n_p}{n_g}=\frac{n_e k_{g\to p}}
 {n_e k_{p\to g}+\sum_s A_{ps}}.
\]

Adding4s resonance loss does not alter this ratio. It changes the normalized ground
fraction, so every4p population and all29 line radiances share the same scaling:

\[
\frac{I_{ul}^{\mathrm{new}}}{I_{ul}^{\mathrm{base}}}
=\frac{f_g^{\mathrm{new}}}{f_g^{\mathrm{base}}}.
\]

Ratios between lines therefore remain invariant. This is a structural limitation of
this restricted network, not a claim that resonance losses never affect experimental
line ratios. After introducing stepwise4s→4p feed or other mechanisms, recheck it.
Quantized ADC ratios and dark-contaminated pixel ratios are not analytic line ratios.

An independent population check does not call the matrix solver again. It computes
4p/ground ratios, then each4s ratio from direct ground excitation plus cascade feed
divided by electron deexcitation plus beta*A, finally normalizing the total to1.
This checks the new matrix directions/losses without replaying baseline solves.

## 5. Actual run

The nine saved conditions are Te=1,3,5 eV × ne=10¹⁵,10¹⁶,10¹⁷ m⁻³. The actual run
took17.100757 s: nine new population solves, nine source and nine instrument forwards;
zero baseline solves, new rate averages, fits or noise draws. Spectra retain stage154's
assumed total Ar density10²¹ m⁻³, path0.01 m and illustrative widths. These are not
measurements; observation optical thinness has not been verified by an optical-depth calculation.

At ne=10¹⁶ m⁻³:

| Te / eV | Baseline ground fraction | New ground fraction | Common29-line intensity factor |
|---:|---:|---:|---:|
| 1 | 0.999870563 | 0.999935575 | 1.00006502 |
| 3 | 0.710519504 | 0.823020936 | 1.15833687 |
| 5 | 0.301448547 | 0.413993606 | 1.37334749 |

At Te=3 eV and ne=10¹⁶ m⁻³:

| Energy / eV and role | Baseline fraction | New fraction |
|---|---:|---:|
| 11.54835442, metastable J=2 | 0.128614223 | 0.148978596 |
| 11.62359272, resonance J=1 | 0.0841753473 | 2.88001505×10⁻⁹ |
| 11.72316039, metastable J=0 | 0.0241729736 | 0.0280004466 |
| 11.82807116, resonance J=1 | 0.0525179376 | 1.48455135×10⁻⁹ |

Resonance fractions fall strongly in the complete-escape reference. Metastable fractions
increase slightly because their ratios to ground remain unchanged while ground rises.
This does not establish adequate metastable physics: at Te5 eV their summed fraction
remains about0.586, indicating the significance of omitted losses/couplings.

| Numerical check | Maximum or range |
|---|---:|
| Matrix rank | 14=N−1 in all9 cases |
| Matrix versus independent cascade relative difference | 9.54791801×10⁻¹⁵ |
| Normalized column-sum residual | 2.33731084×10⁻²³ |
| Solver relative residual | 4.73959308×10⁻²³ |
| Relative line-ratio change, reference811.5311 nm | 1.77635684×10⁻¹⁴ |
| Common line-scale invariant error | 9.10382880×10⁻¹⁵ |
| Ground/line intensity gain across9 cases | 1.00006502–1.37334754 |
| Maximum expected pixel count / ADC | 42341.3893 /42341 |
| Saturated pixels | 0 |

These numbers measure numerical/structural consistency, not physical accuracy or measured uncertainty.

![4s population and spectral comparison](../../reports/m2_resonance_comparison_20261021_v0.1.0/comparison.png)

Upper left compares the four4s states in snapshot energy order, not Paschen1s numbering.
Upper right shows the common ground/line gain; the three ne curves nearly overlap.
Lower left compares expected pixel spectra with the same instrument; curves partly
overlap. Lower right shows line-ratio factors relative to a fixed line near1.
Connecting lines join computed points; no intermediate Te cases were calculated.

## 6. Software, verification and use

The new [core module](../../src/arspectwin/kinetics/resonance_4s.py) handles classification,
same-source VUV extraction and process attachment. The [workflow](../../workflows/build_m2_resonance_comparison.py)
checks sealed baseline identities, runs the mechanism comparison and saves artifacts.
It reuses the checked observation-spectrum adapter rather than implementing another
instrument. Repeated attachment is rejected by unique process identities.

From the workspace root, select a directory that does not exist:

```powershell
./.venv/Scripts/python.exe -B -X utf8 -m workflows.build_m2_resonance_comparison reports/my_resonance_comparison_v0.1.0
```

`--baseline`,`--atomic`,`--raw`,`--config` select explicit inputs; saved parents are not
overwritten. The normal run uses all nine cases. Module-level`case_indices` supports
selecting saved cases in tests without interpolation.

Standalone callers of`add_resonance_losses` must supply a trusted
`extract_resonance_snapshot` result. Assembly validates source tags, exact levels and
parameter ranges, but **source tags alone cannot prove that a caller has not edited A**.
The production workflow is protected by re-extraction from hash-checked bytes before
assembly. Review recorded this standalone trust boundary as nonblocking; no standalone
raw-byte authenticity claim is made for the bare assembly API.

87 scoped tests passed in17.44 s, including24 new cases covering units, conservation,
beta0/0.5, missing/out-of-range inputs, repeat attachment, level/source mismatches,
raw-byte drift, population changes, ratio invariance, protected outputs and tamper
detection. Ruff/format passed on four code/test files; strict typing passed on two
production sources. Read-only review found no Critical/Important issues; the standalone
trust boundary above is documented.

The final [bundle](../../reports/m2_resonance_comparison_20261021_v0.1.0/results.en.md) has12 files,
54 source bindings and19 NPZ fields. Independent reconstruction from531 process rows
matches all9 matrices elementwise;135 population and261 line rows match arrays. The
plot was inspected. All182 pre-execution protected hashes remain unchanged. The
[execution receipt](../../reports/m2_resonance_comparison_evidence_20261021_v0.1.0/execution-receipt.json)
records these checks. Historical unattributed whole-suite failures remain a qualification;
this stage neither reran the whole suite nor claims whole-suite success.

## 7. Overall progress and next work

M1's code-ready chain is retained. M2 advances from a restricted forward chain to its
first sourced4s radiative-loss increment. This is not complete4s kinetics and does not
replace BOLSIG+/E/N interfaces or defaults. Existing effective4s-return inputs remain;
do not silently double-count resonance radiation by combining this process with an
aggregate loss that already includes it. NIST/LXCat rights restrictions remain, with no
new authorization to distribute raw data or derived results.

Next, add explicit4s→4p stepwise excitation/inverse-process assembly and check independently
sourced cross sections, EEDF applicability and statistical weights. That provides a
physical4s feed path capable of changing line ratios. Do not present invented cross
sections as physical inputs. Escape, wall and quenching mechanisms remain independently
connectable rather than being hidden behind unknown default constants.
