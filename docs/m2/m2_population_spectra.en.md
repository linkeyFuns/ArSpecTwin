# M2 populations to intrinsic and instrument-pixel spectra

Stage154, 2026-10-21. [中文版](m2_population_spectra.zh.md).

## 1. Delivery and project position

This stage converts the nine saved restricted-Maxwellian population cases from stage153
to intrinsic emission spectra, then to pixel counts through the existing generic
spectrometer. It does not substitute arbitrary line strengths for CR populations.
No populations or rate coefficients are recomputed, fitted or randomly sampled.
The final result is the per-branch-checked v0.2.0 bundle.

```mermaid
flowchart LR
    A[Local measured electron-collision cross sections] --> B[152: explicit Maxwellian rate averages]
    B --> C[153: 15 states, 57 processes, restricted steady fractions]
    D[29 same-source NIST candidate radiative branches] --> C
    C --> E[154: line radiances and intrinsic spectra]
    D --> E
    E --> F[154: generic instrument and 8192 pixels]
    G[Next: independently sourced 4s loss mechanisms] -. improve physical completeness .-> C
```

The M1 code-ready chain is unchanged. M2 now has a connected restricted forward path
supported by atomic and cross-section inputs. Connectivity is not a complete physical
argon-discharge model: 4s resonance radiation, trapping, wall/quenching losses, stepwise
excitation and ionization/recombination remain omitted. Existing BOLSIG+/E/N formats,
topology, defaults and gates have not been replaced.

## 2. Fractions to line-integrated radiance

For an upper-to-lower radiative branch, assume a uniform line of sight, isotropic
emission and optically thin transport:

\[
I_{ul}=\frac{f_u n_{\mathrm{Ar}} L A_{ul}\Delta E_{ul}}{4\pi},
\qquad\Delta E_{ul}=(E_u-E_l)e.
\]

The fraction f is relative to the total argon density, not the ground-state density.
Density is in m⁻³, path length in m, A in s⁻¹, and stored level energies in eV;
e=1.602176634×10⁻¹⁹ J/eV. I has units W·m⁻²·sr⁻¹ and is integrated across the
whole line, not a peak height. The upper-population/A/photon-energy structure is
described in the line-intensity section of the
[official CHIANTI guide](https://www.chiantidatabase.org/cug.html).
No CHIANTI atomic data are imported here.

Profile centers retain the atomic snapshot's air wavelengths. The instrument must use
the same medium. Photon energies separately use atomic upper-minus-lower level energies,
not vacuum hc divided by an air wavelength. NIST exposes wavelength-medium options and
level quantities separately in its [ASD line interface](https://physics.nist.gov/PhysRefData/ASD/lines_form.html).
This convention is confined to the new adapter; historical modules/results are not rewritten.

Intrinsic spectral density is a sum of integrated line radiances times unit-area Voigt profiles:

\[
I_\lambda(\lambda)=\sum_{ul}I_{ul}\phi_{ul}(\lambda),
\qquad\int\phi_{ul}(\lambda)d\lambda=1.
\]

Internally wavelength is in m and density in W·m⁻²·sr⁻¹·m⁻¹. Multiplication by10⁻⁹
converts density to per nm for plotting. Pixel counts integrate a wavelength interval;
they are not directly comparable to spectral density per nm.

Optically thin transport is **imposed, not verified**. The inherited model has total4s
fractions about0.289/0.699 at Te=3/5 eV and ne=10¹⁶ m⁻³, illustrating the importance
of omitted losses. Absorption coefficients and optical depth have not been calculated
for the assumed density/path. No physical absolute-intensity accuracy is claimed.

## 3. Explicit reference configuration

Configuration: [stage154 YAML](../../configs/simulate/ar_i_m2_population_spectrum_stage154_v0.1.0.yaml).

| Quantity | Reference value and meaning |
|---|---|
| Saved population cases | Te=1,3,5 eV × ne=10¹⁵,10¹⁶,10¹⁷ m⁻³: nine cases |
| Total argon density | 10²¹ m⁻³; assumed absolute scale, not a measurement or ground density |
| Uniform path | 0.01 m; no spatially resolved integration |
| Intrinsic widths | Gaussian sigma0.02 nm; Lorentz HWHM0 |
| Source range/grid | Air wavelength640–1200 nm, step0.002 nm, 280001 points |
| Per-branch area tolerance | Relative error≤10⁻⁵; reject, do not renormalize |
| Detector range/pixels | 650–1100 nm, 8192 pixels; a red/NIR example |
| Instrument line shape | Gaussian FWHM0.1 nm, Lorentz fraction0 |
| Relative response | Flat1; response/ILSF curves cover640–1200 nm |
| Exposure/conversion | 0.1 s; 10⁶ counts·m²·sr/J |
| Dark | 0.2 counts/s/pixel, expected baseline0.02 counts/pixel |
| Read noise | Declared standard deviation3 counts; no noise draw in this run |
| Detector | Full well65535 counts, 16-bit ADC, zero nonlinearity, no bad pixels |

These are replaceable generic-instrument assumptions, not measured calibration.
The650–1100 nm window represents the current Ar I candidate inventory, not all common
OES species or the entire UV/visible/NIR domain. A constant width in nm is not a Doppler
width inferred from gas temperature or a validated pressure/Stark model.

All29 branches contribute to the intrinsic source. There are28 centers inside the
detector band; the1148.8109 nm branch remains in the source and kinetics. A radiative
loss must not be removed simply because the detector cannot observe its center.
Center membership and retained profile area are different quantities; convolution and
pixel integration determine the actual retained signal.

## 4. Instrument propagation and sampling protection

```mermaid
flowchart LR
    A[Analytic integrated line radiances] --> B[Unit-area profile sum]
    B --> C[Relative spectral response]
    C --> D[Instrument line shape]
    D --> E[Native pixel-interval integration]
    E --> F[Exposure and conversion]
    F --> G[Expected dark added: linear mean]
    G --> H[Saturation, nonlinearity and ADC quantization]
```

The new adapter reuses the existing profile/instrument implementations. Expected linear
counts and ADC outputs are stored separately. ADC quantization changes values even
without random noise; a weak signal rounded to zero is not absence of source emission.

The first v0.1.0 implementation checked only the summed spectral area. Review reproduced
a coarse-grid two-line counterexample: one branch's overestimate cancels another's
underestimate. The final checked adapter independently integrates each **unit profile**
before calling the instrument path. It checks zero-population branches too, making
sampling acceptance independent of a particular fraction vector. The original summed
check is retained. No missing area is repaired and no profile is renormalized.
Area agreement is a necessary check, not a bound on all profile-shape or pixel errors.

The first adapter, workflow and v0.1.0 result remain byte-identical for provenance.
The successor workflow is stored separately and binds both adapters; use the checked
entry point for new cases. A sparse detector with no pixel centers in a local plot zoom
now receives an explanatory note rather than failing an otherwise valid calculation.

## 5. Saved numerical results

Final bundle: [v0.2.0 results](../../reports/m2_population_spectra_20261021_v0.2.0/results.en.md).
One successor run took28.176400 s: nine source and nine instrument forwards; zero new
CR solves, rate averages, fits or random noise draws. The initial version took24.360868 s.
These are two versions of the same nine physical cases, not18 distinct conditions;
together they used18 source/instrument forwards for generation and the validation revision.

| Metric | Saved value |
|---|---|
| Source array | 9×280001 |
| Expected-count / ADC arrays | Each9×8192 |
| Integrated line-radiance array | 9×29 |
| Maximum summed-area relative difference | 2.22044605×10⁻¹⁶ |
| Maximum unit-branch-area relative difference | 1.33226763×10⁻¹⁵;29 checked branches/case |
| Detector-band spectral retention | 0.9993949065–0.9995605338 |
| Maximum pixel expectation / ADC | 30830.8062901 /30831 |
| Saturated pixels | 0 |
| Version comparison | All15 NPZ fields elementwise identical |

Roundoff-level area differences indicate numerical integration agreement on this grid,
not physical intensity accuracy. Near-unity band retention reflects this candidate
inventory's emission distribution, not near100% optical/detector efficiency.

At ne=10¹⁶ m⁻³:

| Te / eV | All29-line radiance / W·m⁻²·sr⁻¹ | Expected band signal counts, excluding dark |
|---|---:|---:|
| 1 | 1.45226237×10⁻⁵ | 1.45162415 |
| 3 | 0.101818756 | 10176.9581 |
| 5 | 0.301977143 | 30179.4419 |

These values describe only the restricted model and declared scale. Their Te trend
must not be presented as a general law for actual discharges.

![Intrinsic and instrument-pixel reference spectra](../../reports/m2_population_spectra_20261021_v0.2.0/spectra.png)

Reading the figure: upper left contains all29 source branches; upper right contains
expected pixel counts in the finite detector window, in different units. Lower left
separately peak-normalizes source and pixel signal near912.2967 nm to compare broadening,
not energy conservation. Lower right compares analytic integrated radiances of a fixed
set of nine strong branches, not peak heights. Shared line positions and large intensity
ratios cause overlapping upper-panel curves; all three temperatures were calculated.

## 6. Files, verification and provenance

| File/module | Responsibility |
|---|---|
| `src/arspectwin/simulate/m2_population_spectrum.py` | Frozen initial state/fraction, medium, energy and scale adapter |
| `src/arspectwin/simulate/m2_population_spectrum_checked.py` | Recommended per-branch check before calling the frozen adapter |
| `workflows/build_m2_reference_spectra_checked.py` | Sealed parent loading, identity checks, cases and provenance |
| `request.snapshot.json`, `spectrum-reference.json` | Request, per-case diagnostics, omitted physics and rights flags |
| `spectra.npz` | 15 fields: grids, spectra, means, ADC, masks, line areas, energies, densities and identities |
| `line-radiances.csv` | 261 rows: upper/lower states, wavelength, photon energy, band flag and line radiance |
| `pixel-spectra.csv` | 73728 rows: wavelength, expectation, ADC, saturation and bad-pixel flags |
| PNG/SVG and bilingual result pages | Offline viewing |
| `population-spectrum.manifest.json` | Final10-file inventory,40 source bindings, counters and status |

57 targeted tests passed in27.71 s. Ruff/format checks passed on seven new/updated code
and test files; strict typing passed on four production files. Coverage includes an
independent radiance formula, density/path scaling, medium mismatch, expected/ADC
separation, zero signal, underresolution, Lorentz tails, parent drift, sealed-directory
protection, sparse zooms and the two-line cancellation regression. The Important review
finding is resolved in the successor; follow-up read-only review found no new blocker.

Post-save checks cover15 array fields,261 line rows and73728 pixel rows. An independent
calculation using saved populations and atomic energy gaps checks each analytic line
radiance. The PNG was inspected. All149 pre-execution protected files retain their hashes.
An initial test run hit sandbox temporary-directory permissions; a subsequent nested
test path lacked its parent. A new single-level workspace temporary directory resolved
the fixture setup, after which57 tests passed. Scientific inputs were not relaxed.

The stage152 whole-suite attempt's two unattributed failures remain a historical
qualification. Only this stated targeted scope is claimed passing; no whole-suite rerun
or whole-suite success is claimed. The [execution receipt](../../reports/m2_population_spectra_evidence_20261021_v0.1.0/execution-receipt.json)
records hashes, both runs, verification scope and the review-driven revision.

Inherited NIST/LXCat source and rights restrictions remain. In particular, this step
does not authorize redistribution of raw Puech cross sections or automatically approve
release of derived results. No download, dependency installation or raw-data change occurred.

## 7. Use and next work

From the workspace root, choose a directory that does not yet exist:

```powershell
./.venv/Scripts/python.exe -B -X utf8 -m workflows.build_m2_reference_spectra_checked reports/my_m2_spectra_v0.1.0
```

Existing outputs are not overwritten; parent identities are checked. Select a different
explicit configuration through`--config`. For changed kinetics, generate a new population
bundle and select it through`--network`; an old spectrum is not a calculation of new physics.

Next, improve population physics: add independently sourced4s resonance-state radiative
losses, distinguish metastable from resonance states, and compare populations/line ratios
before and after the addition. Keep escape-factor, wall-loss and quenching inputs explicit;
do not insert tiny defaults for unknown constants. Resonance radiation alone will not be
called complete4s closure. Experimental-data interfaces remain available for later integration.
