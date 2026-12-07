# Electron collision rates: cross-section averaging and Maxwellian references

Step152, 2026-10-21. [中文版](m2_electron_reference.zh.md).

## Deliverable and scope

An independent averaging module now computes excitation rate coefficients from locally
held Puech cross sections: four ground-to-4s and ten ground-to-4p processes. An explicitly
assumed Maxwellian PDF is evaluated at17 electron temperatures,1–5 eV in0.25 eV steps,
producing238 process/temperature rows. Two PDF grids require476 averages; the completed
actual run took4.743846 s.

Real contributor cross sections do not make the assumed distribution a measured or
Boltzmann-solved distribution. These are **Maxwellian reference rates**, not BOLSIG+
output, E/N rates, CR populations or spectra. Defaults, old rate formats, topology and
M2 gates were not changed.

## 1. Definition and units

Neglecting heavy-particle thermal motion relative to electron motion,

\[
k=\int_0^\infty\sigma(E)\sqrt{\frac{2eE}{m_e}}P(E)\,dE,
\qquad\int_0^\infty P(E)\,dE=1.
\]

E is in eV; elementary charge e converts eV to J. Cross sections are in m², speed in
m/s and k in m³/s. The interface accepts an **energy probability density** P in eV⁻¹.
For a conventional EEPF F in eV⁻³ᐟ², convert using P=√E F before calling it.
The [official CRANE rate documentation](https://crane-plasma-chemistry.readthedocs.io/en/latest/rates/RateCoeff_Maxwellian.html)
uses the equivalent EEPF integral. Explicit PDF naming avoids ambiguous EEDF conventions.

The reference PDF is

\[
P_M(E;T_e)=\frac{2}{\sqrt\pi}\frac{\sqrt E}{T_e^{3/2}}
\exp(-E/T_e),\qquad\langle E\rangle=\tfrac32T_e.
\]

Te is in eV: it is neither gas temperature, M1 excitation temperature nor reduced field
E/N. BOLSIG+ solves the electron Boltzmann equation for distributions and transport/rate
coefficients; distributions need not be Maxwellian. This step does not implement or
replace that solver. [Official BOLSIG+ description](https://www.bolsig.laplace.univ-tlse.fr/)

## 2. Data flow and module boundaries

```mermaid
flowchart LR
    X[Local Puech cross sections\nraw hash and contributor identity] --> M[14 excitation processes\nregenerated state mapping]
    A[Step151 atomic candidate\n14 levels / 29 radiative branches] --> M
    P[Explicit energy PDF\nunits, normalization, declared tail] --> K[Independent cross-section average]
    M --> K
    K --> R[Te reference rates and numerical diagnostics]
    R -. future explicit assembly .-> N[First-order excitation rates ne·k]
    N -. not executed .-> C[CR populations and spectrum]
    B[BOLSIG+ external solve and E/N import] --> E[Existing M2 baseline\nunchanged]
```

| New file | Responsibility | Deliberate exclusions |
|---|---|---|
| `src/arspectwin/kinetics/electron_average.py` | Validate PDFs, sample a Maxwellian reference, average one excitation cross section | No E/N mapping, Boltzmann solve or CR solve |
| `workflows/build_m2_electron_reference.py` | Read bound local inputs, map states, run a finite sweep and save evidence | No data publication, old-directory overwrite or default-rate promotion |

The old `RateCoefficientSnapshot` is E/N-based, so no YAML pretending to satisfy that
format is emitted. Future CR integration will convert k to ne·k in s⁻¹ using ne in m⁻³;
that relation has not yet been used to generate populations here.

## 3. Integration and rejection rules

Sigma and PDF use piecewise-linear interpolation on their respective grids. The workflow
joins both sets of knots and the threshold. With u=√E, the integrand becomes
2u²σ(u²)P(u²), a polynomial of degree at most six within each joined interval. Four-point
Gauss–Legendre integrates those **interpolants** exactly up to floating-point rounding.
This does not make contributor data exact or remove PDF interpolation error.

- The PDF grid starts at0 and increases strictly; finite nonnegative values, a description
  and an explicitly declared probability past the grid are required.
- The piecewise-linear PDF mass plus declared omitted mass must equal1 within1e-6.
  A mismatch is rejected, never automatically renormalized.
- Excitation sigma is zero below threshold and at a positive threshold. Missing coverage
  between threshold and the first sample is rejected.
- Sigma is never extended beyond its upper endpoint. Unintegrated probability equals
  declared PDF tail plus represented PDF mass above the sigma limit; values above1e-6 fail.
- An accepted small probability tail is recorded. Without a bound on the missing sigma,
  it **does not bound omitted rate**, nor establish integration over infinite energy.
- Reference PDFs use quadratic energy grids to40Te, with2001/4001 points, without
  changing their normalization.

All14 actual cross sections run from their thresholds to100 eV. At1 eV the PDF grid ends
at40 eV; atTe≥2.5 eV integration reaches100 eV. Unintegrated mass is saved per row. The
largest value is1.06552681×10⁻⁸ at5 eV. A10 eV Maxwellian with100 eV cross sections is a
rejection test, not a rate produced by extrapolation.

## 4. Actual curves and selected values

![Fourteen reference rates and numerical diagnostics](../../reports/m2_electron_reference_20261021_v0.1.0/rate-reference.png)

Top panels show individual4s/4p rates; bottom left shows1/3/5 eV PDFs, and bottom right
shows the grid comparison. Curves are labeled by threshold; full process/state identities
are in the row table. At lowTe, excitation above approximately11.5–13.5 eV samples only
the high-energy tail. IncreasingTe supplies more electrons above threshold. These are
cross-section/distribution effects, not predictions of equal-factor spectral brightening.

| Te / eV | Sum of four ground-to-4s k / m³·s⁻¹ | Sum of ten ground-to-4p k / m³·s⁻¹ |
|---:|---:|---:|
| 1 | 3.86465275×10⁻²⁰ | 7.34841588×10⁻²¹ |
| 3 | 1.43086053×10⁻¹⁶ | 7.25706636×10⁻¹⁷ |
| 5 | 8.40016024×10⁻¹⁶ | 5.10107553×10⁻¹⁶ |

These sums describe selected excitation processes, not all inelastic channels, energy
loss rates or optical intensities. Individual table values range from3.59361192×10⁻²²
to5.09719326×10⁻¹⁶ m³/s.

## 5. Checks and limitations

The largest coarse/fine difference is3.58677039×10⁻⁵ relative. An independent read-only
review compared all238 saved rates against direct SciPy integration of piecewise-linear
sigma times the analytic Maxwellian, finding a maximum relative difference of
1.19557145×10⁻⁵. These comparisons check PDF interpolation and integration, not contributor
uncertainty, non-Maxwellian effects or missing high-energy cross sections.

64 targeted tests passed, including38 new cases and existing parser/rate/solver contracts.
Ruff passed on four files and strict typing on two new sources. Analytic tests cover SI
units, joined grids, thresholds, normalization, tails and output preservation. Independent
review found no Critical/Important issue. One optional nonblocking suggestion remains:
isolate the case where sampled subthreshold sigma is zero but interpolation is nonzero at
a positive threshold; the implementation already rejects it. Full-suite status and the
run record are in the [execution receipt](../../reports/m2_electron_reference_evidence_20261021_v0.1.0/execution-receipt.json).

The initial actual invocation stopped in preflight because raw `Puech database` differed
from the old manifest's `Puech`; no directory was created. A failing regression preceded
support for the exact terminal ` database` display suffix. A different contributor name
still fails, raw SHA-256 matching stays strict, and physical thresholds were not relaxed.
The subsequent actual run completed. All111 historical files pinned before execution
retain their hashes; no step151 output or existing M2 source/config was overwritten.

## 6. Operation, outputs and next step

The actual command was:

```powershell
./.venv/Scripts/python.exe -B -X utf8 -m workflows.build_m2_electron_reference reports/m2_electron_reference_20261021_v0.1.0
```

That destination now exists and cannot be reused; a future run needs a new directory.
Eight saved files comprise JSON, CSV, PDF-grid NPZ, PNG/SVG, bilingual summaries and a
manifest. The NPZ stores17×4001 energy/PDF samples, temperatures and analytic tail masses,
not raw sigma tables. Eight direct input/implementation files are bound, not a claim of
capturing all transitive dependencies. Original source date, redistribution restrictions
and pending-review status are retained; derivative tables receive no automatic permission
to publish.

Project position: the M1 operating chain is prepared. M2 now has a wider radiative
candidate and explicit-assumption excitation rates supported by real cross sections,
but no closed CR reference spectrum yet.

Next, connect ne·k process assembly with the29 radiative branches and expose the4s
return/loss closure parameters and their sources before building a minimal population-to-
spectrum reference case. Do not hide missing closure behind arbitrary defaults or write
this Te table into the old E/N format. BOLSIG+ remains the non-Maxwellian baseline path.

Full-suite qualification: a single repository-wide attempt displayed two failure markers
before it was interrupted. Complete failure tracebacks/node identities were not obtained;
the full suite is not claimed green and the causes are not established. Nine existing
queue/candidate-screen tests selected from progress positions passed separately, but that
does not exclude order-dependent failures. Those modules were not modified.
