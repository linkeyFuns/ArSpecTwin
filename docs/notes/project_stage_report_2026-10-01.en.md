# ArSpecTwin: Project Description and Interim Research Report

Date: 2026-10-01 (Asia/Shanghai)  
Package version: 0.1.0; report version: 1.1  
Audience: project investigators, group-meeting participants and software maintainers  
Status: a report grounded in local code, configurations, artifact manifests and targeted checks; not an experimental acceptance report.

## Reading guide and contents

This report addresses the research question, physical construction, delivered capabilities,
software design, debugging and management, and the next research steps.
An available interface, a passing test, successful synthetic recovery and a valid physical
interpretation are different evidence levels and are identified separately.

1. Research scope, main line and objectives
2. Capability status and milestones
3. Emission mechanisms and population models
4. Intrinsic spectra, backgrounds and instruments
5. Inversion and identifiability
6. Executed simulations and interpretation
7. Learning-data interface
8. Software architecture and construction
9. Debugging, testing and acceptance
10. Data, version and research management
11. Experimental integration boundary
12. Risks and next-stage plan
13. Usage, audit records and references
14. A complete worked observation: inputs to artifacts
15. Physical dependencies, parameter effects and identifiability
16. Array, quality-state and learning-data contracts
17. Software dependencies, configuration and execution lifecycle
18. Debugging decisions, error sources and test mapping
19. Version, data-rights and release management
20. Next-stage design, acceptance examples and glossary

Diagram arrows describe dependencies or flow, not accuracy or completion percentages.
Dashed connections have the meaning specified in each caption, such as an alternative or
conditional future path; they do not universally mean unimplemented code.
Mermaid support is required for editable diagrams; prose supplies their meaning.
The spectrum and recovery figures are existing local artifacts, not newly generated results.
Absolute links work on this machine. Transfer requires legally shareable assets and updated paths.

Chapters 1–13 establish the evidence-grounded report. Chapters 14–20 provide a deeper
illustrated walkthrough and operational reference. A01–A14 are additional editable diagrams;
S01/S02 are bilingual static schematics, available even in readers without Mermaid support.
The four result figures show existing simulations, not schematic predictions.

Numerical conclusions refer to the historical result bundles identified in Section 13.3,
not automatically replaced by later runs. Subsequent platform changes are tracked in the
progress ledger; see the separate
[joint-domain simulation guide](C:/Users/15418/OneDrive/文档/ChatGPT/等离子体模拟平台搭建/docs/m1_joint_design.en.md).

## 1. Research scope, main line and objectives

### 1.1 The research question

ArSpecTwin concerns optical emission spectroscopy (OES) of low-temperature argon plasmas.
The aim is not merely to draw plausible spectra and fit a regressor. It is to establish a
traceable chain from parameters to populations, radiation, instrument response and counts,
and use that chain to explain why parameter recovery succeeds or fails.

The direct observable is detector-pixel counts, not temperature. Given atomic data,
instrument conditions and physical assumptions, which parameter combinations explain the
observations? Is the explanation unique? How much error comes from noise, the instrument
or missing physics? The first-year goal is to establish these identifiability boundaries,
not promise simultaneous unique recovery of electron temperature, electron density,
reduced field, metastable density and instrument parameters from a normalized spectrum.

### 1.2 Scope

| Item | Current scope |
| --- | --- |
| Species | Mainly neutral Ar I, not a general multi-element or molecular full-spectrum platform |
| Lines | Twelve local provisional 4p→4s lines, approximately 696.5431–912.2967 nm |
| Instrument geometry | 200–1100 nm; geometric coverage does not mean all emission in that interval is modeled |
| Common plot window | 650–950 nm, with separate local line/pixel views |
| Population models | M0 supplied populations; M1 effective Boltzmann populations; M2 reduced CR network |
| Computing | NumPy/SciPy CPU plus restricted analytic count backends; no completed GPU/JAX platform claim |
| Present use | Pre-experiment simulation, method development, error/degeneracy studies and data preparation |
| Software status | Research prototype, not an experimentally accepted diagnostic product |

The original plan's month labels M1–M12 are schedule nodes. M0/M1/M2 here are physical-model
levels; these naming schemes must not be confused.

### 1.3 Planned versus delivered main line

The original research chain is traceable atomic data → M0/M1 → instrument digital twin →
reduced CR/M2 → WLS/MAP → identifiability and uncertainty → cross-condition/cross-date
evaluation → paper and reproducibility package. Intelligent inversion is a conditional
extension, not a substitute for the physical baseline.

The most complete delivered branch is currently M1:

```mermaid
flowchart LR
    A[Local atomic snapshot and candidate lines] --> B[M1 upper-level populations]
    B --> C[Intrinsic lines and parameterized background]
    C --> D[Response, ILSF and pixel integration]
    D --> E[Expected counts, noise and masks]
    E --> F[Multistart WLS / response prior]
    F --> G[Errors, degeneracy and offline display]
    E --> H[Truth-labeled learning interface]
    H -.after joint sampling.-> I[Learned inversion baseline]
    A --> J[M2 topology and external-rate interface]
    J -.reviewed physical inputs.-> K[Research-grade M2 evaluation]
```

### 1.4 Intended final deliverables

Deliverables should include installable software, source-identified inputs, frozen
configurations and commands, successful and failed simulation/experiment records,
identifiability boundaries, error and uncertainty figures, methods text and a reproducibility
package. A figure collection, optimizer or low training error is insufficient by itself.

The original plan also proposes at least 30 independent experimental conditions across
three dates, at least three repetitions per condition, and about 20% held out for blind
evaluation. These remain research targets. Ten simulated cases and thirty simulated rows
do not fulfill that experimental design.

## 2. Capability status and milestones

### 2.1 Evidence by capability

| Capability | Present evidence | Not established by that evidence |
| --- | --- | --- |
| Atomic import, IDs, units and provenance | NIST importer and snapshot contracts; local example used | Scientific line-set freeze or redistribution approval |
| M0/M1 intrinsic spectra | Package implementation, tests and local outputs | M1 populations valid for every non-equilibrium discharge |
| General spectrometer | Response, ILSF, pixels, counts and detector modules | Calibration of a real instrument or inclusion of every instrument effect |
| M1 scenarios/stress studies | Temperature, column, width, exposure, background and response analyses | Uniform coverage of the full joint domain |
| Numerical inversion/ablations | Executed six-parameter pairing, multistart, priors and mismatch studies | Convergence implies correctness or global identifiability |
| Jacobian/SVD/Fisher/profile | Basic tools and local, line-selection and width diagnostics | Complete posterior coverage studies for all conditions |
| Learning interface | Thirty exported records with physical-group partition isolation | A trained six-parameter model or established generalization accuracy |
| Reduced CR/M2 | Fifteen-state topology, solver, switches, external inputs and test-only stress checks | Research-grade real-Ar prediction or experimental electron diagnostics |
| Experimental adapters | Read-only intake, preprocessing, calibration context, covariance and trial interfaces | Executed experimental inversion or a passed scientific gate |
| Release infrastructure | Package, CI configuration, rules, ADRs and manifests | Latest workspace passed remote CI or is a frozen release |

File counts do not supply a meaningful completion percentage. Physical inputs, domain
coverage and independent evaluation determine research readiness. M1 has an operational
software research loop; learning is in preparation; M2 and experimental evaluation need
their own physical and scientific admission evidence.

### 2.2 Milestones

```mermaid
flowchart TB
    A[Contracts, M0/M1 and general instrument: implemented] --> B[M1 new cases and paired recovery: artifacts available]
    B --> C[Learning interface: exported]
    C --> D[Next: joint six-parameter sampling and data card]
    D --> E[Later: first learned baseline and matched comparison]
    F[M2 topology and solver: implemented] --> G[Physical-input review and applicability]
    G --> H[M2 gate and research evaluation]
    E --> I[Conditional experiments, cross-date blind tests and reproducibility]
    H --> I
```

The branches do not require stopping M1 development until experiments arrive. Simulation
domains and software can progress while keeping M2/experimental claims within their evidence.

## 3. Emission mechanisms and population models

### 3.1 Origin of the emission

Electron collisions can excite argon from ground or excited states. Upper-level atoms
subsequently emit photons through spontaneous transitions. Populations reflect both
production and losses, potentially including direct/stepwise excitation, de-excitation,
radiative decay, quenching and effective transport loss. A line list alone does not
determine discharge-specific intensities.

NIST ASD supplies wavelengths, levels and transition information, not this apparatus's
excited-state populations. Tabulated relative intensities are not automatically predictions
for the present discharge. See [NIST ASD lines help](https://physics.nist.gov/PhysRefData/ASD/Html/lineshelp.html).

### 3.2 Three different temperature concepts

| Quantity | Meaning | Current use |
| --- | --- | --- |
| Electron temperature/energy scale | Related to the EEDF; its definition must be specified for non-Maxwellian distributions | Not obtained by equating it with M1 excitation temperature |
| Gas/emitter temperature | Heavy-particle motion and some broadening | Not automatically inferred from fitted Gaussian width |
| Excitation temperature | Effective Boltzmann parameterization of selected-level populations | M1 forward/inverse parameter |

A non-equilibrium low-temperature discharge does not guarantee their equality. Choosing
M1 excitation temperature specifies a controlled population shape; it neither proves LTE
nor solves electron energy balance.

### 3.3 M0: a radiation baseline with supplied populations

The upper-state column is

\[
N_u=\int_{\rm LOS}n_u(s)\,ds.
\]

For isotropic spontaneous emission in the optically thin limit,

\[
L_{ul}=\frac{h\nu_{ul}}{4\pi}A_{ul}N_u.
\]

Line radiance is in W m⁻² sr⁻¹; volume density is m⁻³ and column density is m⁻².
Only a uniform sightline approximation permits `N_u=n_u L_LOS`.
The relation follows [NIST's emission-radiance description](https://physics.nist.gov/Pubs/AtSpec/node17.html).
M0 isolates the population-to-radiation calculation without explaining population formation.

### 3.4 M1: a finite selected-level empirical baseline

For unique upper levels S selected from the transitions,

\[
p_u=\frac{g_u\exp[-E_u/(k_BT_{\rm exc})]}
{\sum_{j\in S}g_j\exp[-E_j/(k_BT_{\rm exc})]},\qquad N_u=N_Sp_u.
\]

The legacy interface represents the energy scale `k_B T_exc` in eV under the name
`excitation_temperature_eV`; learning labels explicitly convert it to K. Level energies
and the temperature energy scale must use matching units. Subtracting the maximum log
weight before exponentiation avoids underflow.

The denominator is not the full Ar I partition function. Transitions sharing an upper
level share one population rather than being double-counted. `N_S` is the total column
in the selected upper-level set, not total argon or electron density. Changing S changes
the parameter definition, so line-set comparisons must preserve it.

M1 is useful for testing instruments, inversion, identifiability and data interfaces.
Physical interpretation requires those levels to approximately follow the assumed shape
in the intended conditions. Synthetic self-consistency does not establish this experimentally.

### 3.5 M2: the fifteen-state reduced CR network

The topology comprises one ground reservoir, four 4s states and ten 4p states. The ground
reservoir is a model role, not an ordinary excited-level ID in the atomic snapshot.

```mermaid
flowchart LR
    G[Ground reservoir] -->|Electron excitation| S[Four 4s states]
    G -->|Electron excitation| P[Ten 4p states]
    S -.Switchable stepwise excitation.-> P
    P -->|Spontaneous radiation from A values| S
    P -.Switchable electron de-excitation.-> S
    S -->|Externally evidenced effective relaxation| G
    S -.Switchable electron de-excitation.-> G
```

For each first-order process `i→j`, the matrix subtracts its rate from the source diagonal
and adds it in the target row:

\[
\frac{d\boldsymbol n}{dt}=M\boldsymbol n,\qquad
M\boldsymbol n=0,\qquad\sum_i n_i=n_{\rm Ar,model}.
\]

Electron-impact rates use `r_ij=n_e k_ij(E/N)`. Cross sections σ are m², rate coefficients
k are m³ s⁻¹, and first-order rates r are s⁻¹; they are not interchangeable.
The coefficient `k=<σv>` averages over the electron distribution. Reduced-field tables
use Td, with `1 Td=10^-21 V m²`; E alone is not E/N.

The software interpolates external rate tables rather than solving the electron Boltzmann
equation on every forward call. [BOLSIG+'s official description](https://www.bolsig.laplace.univ-tlse.fr/)
explains its role in deriving distributions and transport/collision coefficients from
cross sections. LXCat inputs require contributor/dataset identity, not only the platform name.

Effective 4s→ground relaxation may represent condition-dependent quenching, diffusion or
wall losses. No default physical values are supplied, and this closure is not a separate
solution of those transport processes. The current neutral network is closed: ionization
open losses are rejected without an explicit ion/source closure. It is not a self-consistent
discharge model and does not solve spatial fields, particle transport or time evolution.

## 4. Intrinsic spectra, backgrounds and instruments

### 4.1 Areas and profiles

\[
L_\lambda(\lambda)=\sum_{ul}L_{ul}V(\lambda-\lambda_{ul};\sigma,\gamma)+B_\lambda(\lambda),
\qquad\int V\,d\lambda=1.
\]

`L_ul` sets area; the normalized profile distributes it. Spectral radiance density is
W m⁻² sr⁻¹ m⁻¹. The core supports Voigt profiles, with Gaussian standard deviation σ and
Lorentz HWHM γ. Gaussian FWHM is `2√(2 ln2)σ`; Lorentz FWHM is `2γ`.
Intrinsic and instrument broadening are distinct, as described in
[NIST's line-shape discussion](https://physics.nist.gov/Pubs/AtSpec/node20.html).

Most present M1 inverse workflows use intrinsic Gaussian lines and fixed Gaussian ILSF.
General forward support for pseudo-Voigt ILSF does not mean the fast inverse backend
supports arbitrary profiles. Present widths are supplied/fitted parameters, not independently
derived Doppler, pressure or Stark components.

### 4.2 Continuum and response tilt

Parameterized smooth source backgrounds and their instrument propagation are now
implemented. Count-space templates remain method comparisons. The source family can be
written `B_λ=A_bg[1+b x_source(λ)]`; tilted response is
`R(λ)=R_0(λ)[1+r x_response(λ)]`, with dimensionless coordinates on the declared domains.

This is a positivity-constrained phenomenological continuum, not self-consistent free-free,
free-bound or molecular emission. Multiplication introduces an `r b` interaction.
Four CPU-propagated corners retain this interaction through a bilinear basis for the
specific affine family and linear instrument propagation, not arbitrary response curves
or nonlinear detectors. Background disable/zero-amplitude and modeled/ignored ablations
exist; background should not be silently removed from the scientific account.

### 4.3 Instrument operation order

The CPU implementation applies response at source wavelength, then ILSF, pixel integration,
exposure and count conversion:

\[
\mu_p=tC\int_{\lambda_{p,-}}^{\lambda_{p,+}}
\int K(\lambda\mid\lambda')R(\lambda')L_\lambda(\lambda')\,d\lambda'\,d\lambda+tD_p.
\]

Exposure t is seconds, C includes collection geometry/conversion, D is dark count rate,
and μ is linear expected counts. Response and broadening generally do not commute.
A wavelength-dependent ILSF is not necessarily a shift-invariant convolution.
Source grids are finer than pixels; each pixel measures an interval integral, not simply
the density at its center.

The generic model exposes pixel edges, response, ILSF FWHM/Lorentz fraction, exposure,
conversion, dark/read noise, full well, ADC, simple nonlinearity, bad pixels and optional
cosmic events. Modeling common instrument components does not establish complete coverage
of real instruments: 2-D imaging, stray light, crosstalk, polarization, order overlap and
full thermal-drift models are not automatically included.

### 4.4 Random observations and masks

The implemented sampling approximation is `y_raw=Poisson(μ)+Normal(0,σ_read²)`, followed
by negative-count treatment, full well, nonlinearity and ADC paths. Poisson sampling uses
the declared effective-count convention. Different real ADC gains, electron conversion
or correlated noise require an appropriate electronics model, not copying this variance law.

Expected μ and sampled/quantized y must remain separate. The latest operating artifact's
noise-off rows are unclipped ideal expectations. This does not mean every call to the
generic spectrometer with no RNG bypasses all detector processing; inspect the artifact's
specific definition. Saturated pixels are excluded from ordinary linear fitting while
their values and masks remain saved.

### 4.5 A wavelength convention requiring dedicated review

Strict photon energy is `hν=hc/λ_vac`. Code inspection found that
`atomic_m1_line_radiance` converts selected `wavelength_nm` directly to metres and passes
it to `line_radiance` for `hc/λ`, while retaining the air/vacuum flag. No separate vacuum
photon-wavelength conversion was observed in this inspected path. The latest instrument
configuration uses air coordinates, so strict handling of this detail is not established.

Future work should separate line/instrument coordinate convention from photon energy,
using an evidenced wavelength conversion or reliable level-energy difference with tests
and provenance. This report records the finding only: no algorithm was changed and no
unexecuted correction magnitude is claimed.

## 5. Inversion and identifiability

### 5.1 The six parameters

The latest joint M1 recovery fits excitation temperature, selected-upper-level total
column density, intrinsic Gaussian σ, source background amplitude, response tilt r and
background slope b. Exposure and ILSF are fixed known inputs in that simulated setting.
Four positive quantities use log parameterization; two shape parameters use finite bounds.
This prevents negative positive-quantity estimates but does not remove degeneracy.

Under independent Gaussian weighting,

\[
\chi^2_{\rm data}=\sum_{p\in\mathcal M}
\left[\frac{f_p(\theta)-y_p}{s_p}\right]^2.
\]

The weak-response arm adds `χ²_prior=(r/0.10)²`, with predefined zero center and width
0.10, saving data/prior/total objectives separately. This is not independent calibration,
and MAP-like penalty optimization is not full posterior sampling. Bounds and termination
behavior are documented by [SciPy least_squares](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.least_squares.html);
online documentation may differ from the installed version, so local versions and calls matter.

### 5.2 Multistart and statuses

Every current case shares three predefined starting points and bounds; starts are not
derived from each case's truth. All attempts are retained before selecting the best objective
and checking boundaries/start agreement. This helps expose failure but does not prove global
optimality. `converged` is a numerical status, not proof of correct parameters or physics.

### 5.3 Structural and practical degeneracy

For pure Gaussian broadening, `σ_obs²=σ_intrinsic²+σ_ILSF²`. Without independent constraints,
line shape usually constrains the combined width rather than both widths independently.
The brightness product `C×N_S`, temperature/response-driven inter-line changes and
background/response tilt can also compensate.

Inspect Jacobians, weighted singular values, Fisher rank/condition number, correlations
and profile scans rather than only fit plots. The local `JᵀΣ⁻¹J` approximation does not
replace nonlinear, boundary or tail analysis. Same-upper-level branches help examine
branching and response but add no independent upper-level temperature lever arm.

### 5.4 CPU and analytic backends

The full CPU chain generates/checks reference spectra. A restricted analytic Gaussian
operator accelerates parameter evaluation and retains affine response acting on intrinsic
lines rather than multiplying a tilt onto final pixels. Background uses CPU-propagated
bases. Unsupported responses, variable/non-Gaussian ILSF and nonlinearity are rejected.
This is restricted numerical acceleration, not a trained neural surrogate.

Recorded CPU agreement is mandatory. The latest ten-case artifact uses relative L2 ≤ 1e-3
and maximum relative difference on peak-support pixels ≤ 7e-3; observed maxima are
approximately 0.000143955 and 0.00115103. These artifact-specific numerical checks are
not universal accuracy guarantees for every backend or model.

## 6. Executed simulations and interpretation

### 6.1 Ten operating cases

The reference uses a 1.5 eV excitation scale, selected-upper-level column 1e10 m⁻²,
intrinsic σ=0.020 nm and exposure 0.1 s. Changes are explicitly simulation assumptions:

| Direction | Settings |
| --- | --- |
| Excitation scale | 1.2, 1.5, 1.8 eV |
| Column density | 5e9, 1e10, 2e10 m⁻² |
| Intrinsic Gaussian σ | 0.015, 0.020, 0.040 nm |
| Regular exposure | 0.05, 0.10, 0.20 s |
| Saturation stress | 0.80 s |

These are a reference plus single-factor cases, not the Cartesian product of all settings.
One ideal reference and two noisy rows per case yield 30 records and 20 noise draws.
The latest configuration uses 8192 pixels and 0.10 nm Gaussian ILSF; it should not be
confused with the original 2048-pixel general configuration.

Source grids cover 200–1100 nm with 180001/360001 points, spaced 0.005/0.0025 nm.
All ten coarse/fine count comparisons pass the declared 1e-3 threshold; maximum relative
L2 is 0.000427608. Nine regular cases are ready. The overexposed case is saturation_limited,
with one flagged saturated pixel in each of its three records.

### 6.2 Existing spectrum overview

![Four simulated operating comparisons](C:/Users/15418/OneDrive/文档/ChatGPT/等离子体模拟平台搭建/reports/pre_experiment_ar_i_m1_operating_sweep_v0.1.0/operating-overview.png)

Figure 1. Temperature, column, width and regular exposure against a fixed reference.
The ordinate is detector counts on a symlog scale. Temperature changes level-dependent
relative strengths; column scales optically thin line emission but not independently set
background; broadening redistributes peak shape; exposure scales signal and dark counts.
Overlap in a broad-band plot does not establish zero difference. Local pixels and
difference spectra are better for inspecting width effects.

### 6.3 Recovery results

Thirty observations in two arms produce 60 fit records and 180 retained start attempts.
This batch converges without boundary hits or inconsistent starts. Each arm's noisy summary
uses 20 observations. The common 804 candidate pixels are intersected with per-row masks;
overexposed observations use 803.

| Noisy median absolute error | No prior | Weak response prior |
| --- | ---: | ---: |
| Excitation temperature, relative | 3.35% | 3.58% |
| Upper-level column, relative | 1.43% | 1.02% |
| Intrinsic σ, relative | 1.43% | 1.43% |
| Background amplitude, relative | 2.56% | 2.53% |
| Response tilt, absolute fraction | 0.03926 | 0.02807 |
| Background slope, absolute fraction | 0.04811 | 0.03344 |

Relative error is undefined for zero truth r, so shape quantities use absolute fraction
differences. The weak prior reduces shape errors but not overall median temperature error.
Short-exposure sample 23 still has +23.26%/+25.09% temperature errors despite convergence.
Two noisy repetitions per case cannot establish stable tail probabilities or interval coverage.

Results from batches with different noise, bounds or line selections must not be ranked
as if matched. Near-truth noise-off recovery supports the prescribed synthetic test only,
not comparably small experimental error.

### 6.4 Reading three supplementary result figures

![Local pixels and noisy observations](C:/Users/15418/OneDrive/文档/ChatGPT/等离子体模拟平台搭建/reports/pre_experiment_ar_i_m1_operating_sweep_v0.1.0/operating-detail.png)

Figure 2: The 749.5–752.5 nm local window. Curves are deterministic pixel counts; points are
the first noisy draw for each case. Four panels vary temperature, column, width and exposure
separately. Width effects are easier to see at the peak, wings and neighboring pixels.
Segments connect discrete pixels, not a recomputed continuous intrinsic profile. A pixel
maximum is not an integrated line area.

![Signed parameter-recovery errors](C:/Users/15418/OneDrive/文档/ChatGPT/等离子体模拟平台搭建/reports/pre_experiment_ar_i_m1_operating_recovery_v0.1.0/operating-recovery-errors.png)

Figure 3: Signed relative errors for four positive parameters. Squares denote ideal
noise-off rows, circles noisy observations, and colors the two arms. Positive means
overestimation and negative underestimation. These are error points, not confidence
intervals or probability densities. Hard temperature cases at short exposure, alongside
near-zero ideal errors, indicate noise sensitivity—not an established experimental distribution.

![Short-exposure sample 22 fit and residuals](C:/Users/15418/OneDrive/文档/ChatGPT/等离子体模拟平台搭建/reports/pre_experiment_ar_i_m1_operating_recovery_v0.1.0/fit-022.png)

Figure 4: Short-exposure sample 22. The upper panel shows a local spectrum; the lower panel
shows `(observation−fit)/sigma` on selected pixels, not all 8192 pixels. Horizontal gaps do
not mean no observations exist there. This illustrates residual inspection; it is not the
previously noted largest-temperature-error sample 23. Even close-fitting curves require
background/cross-band residual, usable-pixel and parameter-error checks. Residual spread
does not by itself establish posterior coverage.

## 7. Learning-data interface

### 7.1 Delivered organization

The interface retains `spectra_counts`, `sigma_counts`, `feature_mask`, `exposure_s`,
SI truth, original temperature-energy vectors, physical groups, source status and separate
numerical baselines. Labels come from configured truth, not backfilled inverse estimates.

| Partition | Cases | Distinct physical groups | Stored records | Default model view |
| --- | ---: | ---: | ---: | ---: |
| Train | 7 | 4 | 21 | 14 |
| Validation | 1 | 1 | 3 | 2 |
| Test | 2 | 2 | 6 | 4 |

Reference and short/long/saturation exposure aliases share six-parameter source truth and
remain together. Noise repetitions also cannot cross partitions. Ten ideal noise-off rows
remain stored but are excluded by default. Views zero-fill masked positions and return
masks; filled zeros are not observations. Exposure should accompany the spectrum as input.
No normalization is fitted; future statistics must use the training partition only.

Temperature labels are K: `T_exc_K=T_exc_eV×e/k_B`, with
`e/k_B=11604.518121550082 K/eV`; constants/library version remain in the manifest.
Other columns use m⁻², m, W m⁻² sr⁻¹ m⁻¹, 1 and 1.

### 7.2 Why training-data completion is not established

Only temperature, column, width and exposure vary in the latest batch. Background amplitude,
response tilt and background slope are constant globally and in training. There are only
seven independent physical groups. This is an `interface_debug` bundle, not a six-parameter
generalization benchmark. Held-out high temperature, low width and high column are limited
single-factor extrapolation checks, not blind tests from an unknown experimental distribution.

Next define a data card with parameter ranges, constraints, design, seeds and failures,
expand joint coverage and repetitions, then compare learned and numerical inversion.
Existing Sobol/LHS and batch modules are reusable infrastructure; their existence does
not mean a large training dataset has already been generated.

## 8. Software architecture and construction

### 8.1 Actual stack

| Tool | Responsibility |
| --- | --- |
| Python/setuptools | Package, editable installation and entry point |
| NumPy | Arrays, linear algebra and RNG |
| SciPy | Profiles, numerical helpers, interpolation, optimization and solver support |
| Pydantic/YAML | Strict validated objects and versioned configuration |
| Typer | `arspec` command-line interface |
| Matplotlib | Scientific spectra and error/comparison figures |
| pytest/Hypothesis | Tests and property-test infrastructure |
| Ruff/Mypy | Static checks, imports and typing |

Primary artifacts are NPZ, JSON manifests, CSV, PNG, bilingual Markdown and offline HTML.
The plan's xarray, HDF5/Zarr, PyMC and JAX candidates are not the current runtime dependency
list. A local `node_modules` directory does not make the physical core JavaScript; use pyproject
to identify package dependencies.

### 8.2 Directory responsibilities

```text
src/arspectwin/
  schemas.py        Data, field/unit and provenance contracts
  atomic/           Imports, stable IDs and line selection
  kinetics/         Rate tables, topology, matrices and closure
  spectra/          Populations, line areas/profiles and pixel integration
  instrument/       Generic instrument, calibration and restricted backends
  simulate/         Designs, batches, scenarios and artifact workflows
  infer/            WLS/MAP, multistart, trials and recovery reports
  identifiability/  Jacobian, SVD, Fisher, profile and focused diagnostics
  datasets/         Learning export, grouping, masks and views
  experiment/       Read-only intake and preprocessing
  review/ gates/    Review identity and scientific admission
  cli.py            Commands and workflow orchestration
configs/            Assumptions, domains, switches and identity bindings
tests/              Formulas, contracts, failures, regression and integration
docs/               Bilingual methods, ADRs, AI usage and progress
reports/            Local research artifacts, not all releasable
```

Many workflow modules combine orchestration, plotting and artifact validation. The design
is a reusable numerical core plus versioned scenario workflows, not perfectly purified layers.

### 8.3 Building one capability

1. Define the scientific question and scope; changing exposure must not silently change response or truth.
2. Define names, units, bounds, switches, failures and provenance contracts.
3. Write numerical/physical tests before the implementation; mark software fixtures test-only.
4. Implement package APIs, configuration and CLI so notebooks and batches share the core.
5. Execute a small complete CPU chain, recording grids, throughput, masks and states.
6. Restrict any fast backend's domain and record CPU tolerance; never silently switch models.
7. Write a new output directory, arrays and manifest, retaining all declared samples; add display and bilingual documentation.
8. Report execution scope, evidence and next step; a new figure or validator does not complete the whole project.

### 8.4 Numerical construction of the CR solver

A closed rate matrix is commonly singular; directly applying `inverse(M) @ source` is
inappropriate. The solver checks rank, identifies a dependent equation using pivoted QR,
replaces it with total-density normalization, equilibrates rows and solves the linear system.
Rank, condition number, residuals and nonnegativity are retained. Materially negative
populations are rejected; tiny numerical negatives have a declared tolerance treatment.
This numerical construction does not establish input-rate physical validity.

## 9. Debugging, testing and acceptance

### 9.1 Different meanings of validation

| Layer | Question answered | Not answered |
| --- | --- | --- |
| Schema/identity | Fields, units, IDs and hashes match | Physical inputs apply to this discharge |
| Unit/property tests | Formulas, positivity, normalization and determinism meet contracts | Real plasma obeys the assumptions |
| Grid/tails/throughput | Discretization/truncation errors meet thresholds | Atomic/kinetic model is complete |
| CPU/fast agreement | Two implementations of a restricted model agree | Fast path applies to any instrument |
| Synthetic recovery/ablation | Recovery and omission bias under prescribed truth | Experimental diagnostic accuracy |
| Independent experimental evaluation | Measured trends, residuals and uncertainty hold | Unconditional generalization outside tested conditions |

Hashes establish identity, executed tests establish checked behavior, and human review/
experiments establish different kinds of evidence.

### 9.2 Debugging sequence

```mermaid
flowchart LR
    A[Abnormal spectrum or recovery] --> B[Units, IDs and wavelength convention]
    B --> C[Populations, areas and branches]
    C --> D[Response order, ILSF and quadrature]
    D --> E[Noise, exposure, ADC and masks]
    E --> F[Objective, scales, bounds and starts]
    F --> G[Degeneracy and missing physics]
```

Locate the earliest incorrect layer before blaming the optimizer.

| Symptom | First checks | Diagnostic method |
| --- | --- | --- |
| Shifted peaks | Air/vacuum, units, wavelength calibration | Compare transition centers and instrument coordinates |
| Large brightness/area discrepancy | nm/m, column/volume density, exposure, C | Single-line integration and exposure scaling |
| Narrow shapes change with grids | Source grid, pixel quadrature and tails | Refine and compare detector counts |
| Longer exposure harms recovery | Full well, quantization, mask | Inspect saturation flags and excluded pixels |
| Small residual, wrong parameters | Response/background compensation, width degeneracy | SVD, profile and controlled mismatch ablation |
| Starting-point disagreement | Local optima, bounds and scales | Retain attempts and compare objectives/solutions |
| No unique CR steady state | Disconnected processes, closure, rank | Inspect process IDs, constraint and residual |
| Old artifact fails to load | Changed inputs, paths or schema | Inspect manifest without overwriting originals |

### 9.3 Test matrix

Tests should cover positive normalized profiles and Gaussian/Lorentz limits, upper-level
branching, pixel areas, response/exposure scaling, Poisson means/variances, saturation/masks,
CR conservation/nonnegativity/residuals, interpolation nodes and rejected extrapolation,
noise-off recovery, multistart failure/status, seeds, source binding, group leakage and tampering.
Every change need not rerun expensive research workflows; targeted checks should cover changes,
with the complete suite run before release.

Do not silently discard failed samples. Model failure, QC failure, optimizer failure,
bound hits, start inconsistency and nonidentifiability differ. Record them separately rather
than filling zeros or reporting only successful means.

### 9.4 CI and checks executed for this report

CI configuration specifies Ubuntu and Python 3.12/3.13 with editable dev installation,
Ruff, Mypy and coverage pytest. A configured workflow does not establish that the latest
workspace passed remote CI.

On 2026-10-01 the report audit executed:

- Four targeted files covering learning data, operating generation/recovery and simulation demo: 29 tests passed in about 14.54 s.
- Read-only validation of the existing learning bundle, including upstream identities and reassembled arrays.
- Inspection of key physical/numerical code, configuration, ADRs and artifact manifests to verify counts, partitions and recovery summaries.

No new ten-case generation, noise, 180-attempt fitting, full repository test run, remote CI
or experimental evaluation occurred. The previous step's passing targeted Ruff/Mypy record
is not presented as a fresh whole-repository check.

## 10. Data, version and research management

### 10.1 Provenance chain

External inputs require source, version, access date, SHA-256, units, applicability and
rights/review status. Rates additionally need contributor dataset, state mapping, solver,
gas/EEDF conditions and input/output hashes. A traceable result must reach original inputs,
not merely say “from NIST.”

Local atomic source: NIST ASD 5.12, accessed 2026-09-11. Source-content hash:
`a98efe5112c01c55deb85c2e3583f5e0e8989b8233f5276480338e49d0c03cb5`.
Processed snapshot binding:
`5a1c04be247515078c503109972ba6b2e819f90a54dbcda4a3b04ffa0788a28f`.
Source and processed hashes identify different objects and must not be interchanged.
Local manifests retain `license_status: unknown` and pending human line review.
This is the project's review status, not a legal assertion about NIST as a whole.

### 10.2 Results and randomness

Keep configuration, inputs, arrays, statuses, seeds and output hashes. Inputs are read-only;
outputs use new directories. Existing builders refuse overwrites. Changed domains, grids
or sources require a new result identity, not replacement arrays under an old manifest.
Noise identity includes base seed, case index and draw index, so reproduction also requires
unchanged case order and inputs.

Hash checks do not replace review. Plausible PNGs do not replace numerical checks.
Software fixtures test contracts and failure paths but remain separate from research data.
AI must not fill missing physical datasets.

### 10.3 Git, decisions and AI collaboration

The inspected Git HEAD is `d13f6ce`, with substantial modified/untracked workspace content.
That commit alone cannot reproduce the current software. Release needs a reviewed,
recoverable freeze. This report does not commit, clean, delete or overwrite that work.

ADRs record topology, data-boundary and admission decisions. Important changes should not
exist only in chat. AI usage records should name tools, date, scope, material categories,
human review and adoption status. AI can help author code/text; it is not evidence for
physical values or scientific correctness.

### 10.4 Engineering debt

- Dependencies use ranges in pyproject; no project-level lock file was found. Freeze a reproducible environment.
- Package version 0.1.0 does not establish a synchronized release of every model/configuration/artifact.
- Large CLI and artifact modules repeat orchestration/output patterns. Later extract common infrastructure without letting broad refactoring displace research progress.
- Standalone license, third-party notices, citation files and release checks need organization; package metadata alone is not release governance.
- Older documents describe earlier states. For example, the old physics note omits the present source-background extension; date and supersession matter.
- SI is the core principle, but nm/eV/Td external and compatibility interfaces remain. Explicit conversion tests are needed; complete elimination of non-SI boundaries is not established.

## 11. Experimental integration boundary

Experiments should not require rewriting the simulator. The existing path is read-only
intake → observations/dark/preprocessing → reviewed calibration context → M1/M2 forward
trials → residuals/covariance → scientific gate. Instrument, observation and physical-input
identities are separate from scientific admission.

Correlated error evaluation uses `Σ=diag(σ_count²)+Σ_cal` and Cholesky whitening.
Calibration covariance providers must state coverage/applicability. A static covariance
snapshot for one reference prediction is not valid automatically at all parameter points.
Debug weighted objectives remain distinguished from scientific authorization: returning
a scalar does not establish an experimental estimate. Passing G2 readiness only allows
evaluation; it does not itself pass the physical model.

Modularity confines future integration largely to data, calibration and condition providers,
reusing spectral, instrument and inversion cores. Simulation and learning preparation can
continue now, with scientific claims governed by the appropriate evidence levels.

## 12. Risks and next-stage plan

### 12.1 Risks and controls

| Risk | Present implication | Control |
| --- | --- | --- |
| M1 non-LTE population approximation | Limited excitation-temperature interpretation | State empirical scope; later compare CR/measured residuals |
| Optically thin/uniform sightline assumptions | Absorption and spatial structure may bias results | Independent checks and sensitivity studies, not optimizer compensation |
| Response/background/temperature compensation | Good fits can have wrong parameters | Independent constraints, starts, identifiability and mismatch ablations |
| Intrinsic/ILSF width degeneracy | Single-spectrum two-width recovery is limited | Fixed or independently evidenced ILSF constraints |
| Inadequate learning-label domain | Three constants and seven groups | Joint sampling, repetitions and group isolation |
| Expected saturation in simulated QC | Not equivalent to observable real QC | Declare simulated/oracle conditions; separately evaluate observation-based QC |
| Air-coordinate photon-energy path | Fine convention not fully resolved | Separate coordinates/energy with evidenced conversions and tests |
| Unfrozen workspace/dependencies | Cross-machine reproduction difficult | Reviewed snapshot, environment lock and release checks |

### 12.2 Ordered next milestones

| Node | Deliverable | Exit condition |
| --- | --- | --- |
| A: Joint six-parameter simulation | Versioned domain, constraints, design, repetitions and data card | Six-target coverage; failures retained; no group leakage; representative CPU checks |
| B: First learned baseline | Simple interpretable regression baseline, train-only scaling, model/prediction manifests | Strict splits; missing/constant-label checks; replayable outputs |
| C: Matched method comparison | Errors, failure rates, timing and residuals versus numerical inversion | Identical observations/masks/metrics; difficult cases retained |
| D: Generalization/mismatch | Instrument/background/noise domain changes and OOD tests | Unsupported domains explicit; numerical fallback when learned model fails |
| E: M2/experiment research branch | Input applicability, process ablations, gates and independent evaluation | Reviewed physical inputs; preregistered criteria; no synthetic placeholder substitution |
| F: Release and paper reproduction | Environment/code freeze, full tests, bilingual methods and commands | Rights review; consistent identities; failures and limitations reported |

These are ordered future nodes, not completed training. Missing experiments do not require
stopping software work on A–D. Check representative points and applicability before expensive
large-batch generation. Introduce surrogate/SBI, full Bayes or GPU only when their value
and acceptance criteria are clear.

## 13. Usage, audit records and references

### 13.1 Environment and commands

For a new supported Python environment, run from the repository root:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\arspec info
```

The local environment already exists; reading this report requires no reinstall.
Read-only validation and targeted tests:

```powershell
.venv\Scripts\arspec simulate validate-m1-learning-dataset reports\pre_experiment_ar_i_m1_learning_dataset_v0.1.0
.venv\Scripts\python -m pytest tests/test_m1_learning_dataset.py tests/test_m1_operating_recovery.py tests/test_m1_operating_sweep.py tests/test_m1_simulation_demo.py -q
```

Generation, recovery and export use `simulate generate-m1-operating-sweep`,
`simulate fit-m1-operating-sweep` and `simulate build-m1-learning-dataset` respectively.
Use their documented configurations and new output directories, not existing ones.
Before release run `python -m ruff check .`, `python -m mypy src` and complete pytest.
These are recommended release steps, not claimed whole-repository results from this audit.

### 13.2 Reading and viewing entries

- [Original implementation plan](C:/Users/15418/OneDrive/文档/ChatGPT/等离子体模拟平台搭建/ArSpecTwin_Codex编程实施规划.md)
- [English knowledge handbook](C:/Users/15418/OneDrive/文档/ChatGPT/等离子体模拟平台搭建/docs/project_knowledge_handbook.en.md)
- [Operating-simulation entry](C:/Users/15418/OneDrive/文档/ChatGPT/等离子体模拟平台搭建/reports/pre_experiment_ar_i_m1_operating_sweep_v0.1.0/index.en.html)
- [Operating-recovery entry](C:/Users/15418/OneDrive/文档/ChatGPT/等离子体模拟平台搭建/reports/pre_experiment_ar_i_m1_operating_recovery_v0.1.0/index.en.html)
- [Learning-interface guide](C:/Users/15418/OneDrive/文档/ChatGPT/等离子体模拟平台搭建/docs/m1_learning_dataset.en.md)
- [Progress ledger](C:/Users/15418/OneDrive/文档/ChatGPT/等离子体模拟平台搭建/docs/progress.md)
- [Repository rules](C:/Users/15418/OneDrive/文档/ChatGPT/等离子体模拟平台搭建/AGENTS.md)

### 13.3 Artifact identities and environment

These are result-manifest hashes, not atomic-input hashes:

| Artifact | Manifest SHA-256 |
| --- | --- |
| Operating sweep | `76b543ac71a759bd94863aef19a79b82c239a954f105a587115d50c857e1beb6` |
| Paired recovery | `ec563cc150032c13816e87742f767c988b227ea805ed10080f133083c0ed90d6` |
| Learning interface | `4baf7cba9c6edd662120f8f9bc1a3d0f588720fa1d211050a8e5cecb79f0424c` |

Inspected local environment: Python 3.13.12, NumPy 2.5.3, SciPy 1.18.1,
Matplotlib 3.11.1, Pydantic 2.13.5, Typer 0.27.2 and PyYAML 6.0.3.
This inventory is not an existing dependency lock and does not promise bitwise agreement
after moving to different versions.

### 13.4 References and their role

Sources were checked on 2026-10-01 for physical background and API interpretation.
No new physical dataset was imported. Project status derives from local code/artifacts,
not inference from external publications.

1. [NIST: Spectral Lines, emission intensities and transition probabilities](https://physics.nist.gov/Pubs/AtSpec/node17.html).
2. [NIST ASD: Spectral Lines Help](https://physics.nist.gov/PhysRefData/ASD/Html/lineshelp.html).
3. [NIST: Spectral Line Shapes, Widths, and Shifts](https://physics.nist.gov/Pubs/AtSpec/node20.html).
4. [BOLSIG+ official description](https://www.bolsig.laplace.univ-tlse.fr/); original method: Hagelaar & Pitchford (2005), [doi:10.1088/0963-0252/14/4/011](https://doi.org/10.1088/0963-0252/14/4/011). Bibliography is inherited from existing project material; the official tool description was checked in this audit.
5. [LXCat official platform](https://lxcat.net/home/); specific contributor/dataset identity is still required.
6. [SciPy: least_squares](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.least_squares.html); online documentation does not lock the local environment.

## 14. A complete worked observation: inputs to artifacts

### 14.1 Static overview of the complete chain

![Physical inputs to the learning interface](C:/Users/15418/OneDrive/文档/ChatGPT/等离子体模拟平台搭建/reports/project_stage_report_diagrams_20261001_v1.1.1/forward-map.en.png)

S01: Responsibilities of six software stages. The inversion-to-learning connection supplies
comparison estimates, not truth labels. The separate lower connection emphasizes that
observations enter the dataset directly; truth is bound independently from the generating
configuration. M2 is a conditional population branch, not the model used for the latest
ten-case operating spectra.

### 14.2 Step-by-step explanation of the saved reference case

This table uses existing reference parameters. It does not create an experimental record.

| Step | Saved reference input or operation | Object to retain or inspect |
| --- | --- | --- |
| 1 | Load atomic snapshot, selection and air-coordinate instrument | Identity, provenance, stable IDs and wavelength medium |
| 2 | Excitation scale 1.5 eV; upper-set column 1e10 m⁻² | Deduplicated upper-level set and populations |
| 3 | σ=2e-11 m; intrinsic Gaussian | Normalized profile separate from integrated line radiance |
| 4 | Background amplitude 30186.57369913959 W m⁻² sr⁻¹ m⁻¹; r=0, b=0.2 | Existing assumptions, not new calibration |
| 5 | CPU response propagation, 0.10 nm ILSF and pixel integration | Coarse/fine-grid expected counts on 8192 pixels |
| 6 | Exposure 0.1 s and dark counts | Linear expectation μ, not sampled ADC values |
| 7 | One ideal reference and two shot_read draws | Counts, sigma, saturation/usable masks, seeds and states |
| 8 | Intersect 804 fixed candidate pixels with observation QC | 804 usable in ordinary cases; 803 in the overexposed case |
| 9 | Two recovery arms, three starts each | All attempts, objective components, estimates, boundary and consistency diagnostics |
| 10 | Convert labels to SI and split by physical group | Observations, generating truth and baseline estimates remain distinct |

Actual E, g and A values must be read from the snapshot, never fabricated to fill a worked
example. The many digits of the background identify the saved artifact, not its physical
calibration precision.

```mermaid
flowchart TB
    A[Configuration and provenance files] --> B{Fields, units and identities acceptable?}
    B -->|Yes| C[Deduplicated upper levels and M1 populations]
    B -->|No| X[Reject build and retain error reason]
    C --> D[Line areas, intrinsic profiles and background]
    D --> E[Full CPU instrument propagation]
    E --> F{Coarse/fine count difference within tolerance?}
    F -->|Yes| G[Ideal reference and noisy observations]
    F -->|No| Y[Retain case slot and grid_qc_failed]
    G --> H[Save full-pixel counts, masks and seeds]
    H --> I[Numerical recovery and truth-labeled interface]
```

A01: Invalid configuration and per-case numerical failure are different states. The former
can reject the request before construction; the latter retains its declared case slot.
This is not a general retry implementation and does not promise automatic tolerance relaxation.

### 14.3 CLI, builder, numerical kernel and writer responsibilities

```mermaid
sequenceDiagram
    participant U as User/CLI
    participant B as Configuration builder
    participant N as Package numerical kernel
    participant W as Artifact writer
    participant V as Read-only validator
    U->>B: Configuration path and new output directory
    B->>B: Validate configuration and bound sources
    B->>N: Arrays, cases and instrument model
    N-->>B: Arrays, states, diagnostics; retain failures
    B->>W: Built object and source identities
    W-->>U: NPZ, CSV, manifest, figures and bilingual entries
    U->>V: Saved result directory
    V-->>U: Identity, array and state checks
```

A02: A responsibility summary, not a claim that every CLI function has identical internals.
`run_*` computes; `build_*` binds configuration/provenance; `write_*` saves artifacts;
`validate_*` performs its defined checks on saved results. Some validators reconstruct arrays
or replay predictions, so they do more than test file existence. They should not silently
perform new optimization or sampling to replace the old results.

## 15. Physical dependencies, parameter effects and identifiability

### 15.1 Inputs and outputs from population mechanisms to observations

```mermaid
flowchart LR
    A[Atomic E, g, A and transition IDs] --> P[Upper-level populations]
    M[M1 excitation scale and selected-set column] --> P
    R[M2 conditions, external rates and closure] -.alternative model.-> P
    P --> L[Integrated line radiance]
    A --> L
    W[Supplied intrinsic width] --> S[Intrinsic spectral density]
    L --> S
    BG[Parameterized source background] --> S
    S --> O[Response, ILSF and pixel integration]
    O --> C[Pixel counts and masks]
```

A03: M1 and M2 are alternative population models, not a chain that passes M1 temperature to
M2 as electron temperature. Arrows indicate dependencies; M1 does not determine atomic A
values, and ILSF is not plasma linewidth. No invented numerical energy axis is drawn:
actual 4s/4p sublevels, energies and mappings belong to the snapshot and topology.

### 15.2 What the six parameters primarily change

| Parameter | Direct effect | Connection to other quantities | Interpretation boundary |
| --- | --- | --- | --- |
| T_exc | Relative populations of different upper levels | Energy-span leverage; possible response-tilt compensation | Effective excitation scale, not T_e |
| N_S | Line-area scale at fixed population shape | Absolute conversion C and line-of-sight assumptions | Column of the selected upper set |
| σ_intrinsic | Profile redistribution at fixed area | Combined with ILSF and pixel sampling | Not directly a gas-temperature measurement |
| A_bg | Source-background spectral-density amplitude | Same response, ILSF and exposure propagation | Phenomenological amplitude, not a separate radiation-mechanism solution |
| r | Relative wavelength dependence of response | Affects lines and background; can compensate T_exc | Simulated nuisance, not calibration evidence |
| b | Wavelength dependence of source background | Multiplication with r gives cross terms | Depends on defined band and coordinate |

```mermaid
flowchart LR
    T[Excitation temperature] --> Q[Cross-line relative intensities]
    R[Response tilt] --> Q
    N[Column density] --> A[Line-brightness scale]
    C[Absolute conversion] --> A
    S[Intrinsic sigma] --> W[Observed combined width]
    I[Instrument ILSF] --> W
    B[Background slope] --> Z[Broadband background shape]
    R --> Z
    Q --> D[Check compensation, not just curve agreement]
    A --> D
    W --> D
    Z --> D
```

A04: Multiple sources feeding one observable indicate a confounding risk, not a measured
parameter-correlation matrix. Independent information on one source can reduce degeneracy.
An optimizer cannot create information when all contributing sources are unconstrained.

### 15.3 Relative intensities, absolute intensities and normalization

For two lines with different upper levels in the fixed selected set, the optically thin M1
model gives

\[
\ln\frac{L_1\lambda_{1,\rm vac}/(A_1g_1)}
{L_2\lambda_{2,\rm vac}/(A_2g_2)}
=-\frac{E_{u1}-E_{u2}}{k_BT_{\rm exc}}.
\]

This is an algebraic consequence of the model, not a newly implemented line-ratio method.
Small energy separation provides weak temperature leverage; a shared upper level instead
tests branching/response. It requires corrected integrated radiances and vacuum photon
wavelengths, not raw peak heights affected by response, background or overlap.
See [NIST's emission relationship](https://physics.nist.gov/Pubs/AtSpec/node17.html).

Normalization removes overall scale information. Known exposure and count conversion can
constrain conditional column density, whereas an uncertain C leaves a `C×N_S` compensation.
Normalization does not resolve it. The learning interface therefore retains counts, exposure
and masks rather than silently dividing every spectrum by its maximum.

## 16. Array, quality-state and learning-data contracts

### 16.1 Axes of the actual saved arrays

These shapes were read from existing NPZ artifacts during this expansion. Axis order matters.

| Artifact and array | Shape | Axes |
| --- | --- | --- |
| Sweep `cpu_expected_counts` | (10, 8192) | Case, detector pixel |
| Sweep `sampled_counts` / `sigma_counts` | (30, 8192) | Sample, pixel |
| Sweep `saturated_mask` / `usable_mask` | (30, 8192) | Observation-specific pixel quality |
| Recovery `fit_masks` | (30, 8192) | Candidate selection intersected with per-observation QC |
| Recovery `fitted_counts` | (30, 2, 8192) | Sample, prior arm, full-pixel prediction |
| Learning `spectra_counts` / `feature_mask` | (30, 804) | Retained sample, candidate feature |
| Learning `targets_SI` | (30, 6) | Sample, generating-truth parameter |
| Learning `baseline_estimates_SI` | (30, 2, 6) | Sample, numerical arm, estimated parameter |
| Learning `feature_wavelength_m` | (804,) | Selected feature coordinates, not a complete uniform band |
| Learning `exposure_s` / `eligible_for_model` | (30,) | Exposure and model eligibility per sample |

```mermaid
flowchart TB
    A[10 CPU cases x 8192 pixels] --> B[One ideal plus two noisy rows per case: 30 rows]
    B --> C[Counts, sigma, saturation and usable masks]
    C --> D[Intersect 804 fixed candidate pixels]
    D --> E[804 or 803 usable positions per observation]
    B --> F[Full-pixel fits: 30 x 2 x 8192]
    D --> G[Saved learning arrays: 30 x 804]
    T[Generating configuration truth] --> L[SI labels: 30 x 6]
    G --> V[Eligibility-filtered partition views]
    L --> V
    F --> R[Separate comparison estimates: 30 x 2 x 6]
```

A05: Eligibility filtering changes model-view row counts, not the thirty retained raw slots.
Thirty rows are not thirty independent physical cases; 804 pixels are not 804 statistically
independent information dimensions.

### 16.2 Precise mask and state meanings

A fit mask combines fixed selection, upstream usability, finite counts and finite positive
sigma. A pixel omitted from fitting may simply be outside the candidate set, not defective.
Failed slots use NaN and explicit states. Zero counts, masked zero and NaN have different meanings.

```mermaid
flowchart TB
    A[Declared case and sample slots] --> B{Source forward model and grid usable?}
    B -->|No| C[Retain source failure and unusable slot]
    B -->|Yes| D{Observation sampling succeeded?}
    D -->|No| E[Retain sample_failed]
    D -->|Yes| F[Compute saturation, bad-pixel and usable masks]
    F --> G{Noise mode allowed by default?}
    G -->|Ideal reference excluded| H[Retain with noise_off_reference]
    G -->|Allowed| I{Enough usable features?}
    I -->|No| J[Retain with insufficient_usable_pixels]
    I -->|Yes| K[Eligible: enters model view]
    K --> L[Recovery failure does not delete observed truth]
```

A06: A layered decision diagram; its text nodes are not all enumeration values in one module.
Current `eligibility_reason` values principally include source_failed, noise_off_reference,
insufficient_usable_pixels and eligible. Detailed source failures remain in upstream
status/error fields. The configured minimum is 32 usable features; an ordinary spectrum has
804, so losing one saturated pixel does not make the entire overexposed row ineligible.
It does not mean that the saturated pixel has been repaired.

### 16.3 Group independence and a leakage counterexample

![Partitions and independent physical groups](C:/Users/15418/OneDrive/文档/ChatGPT/等离子体模拟平台搭建/reports/project_stage_report_diagrams_20261001_v1.1.1/split-map.en.png)

S02: Counts come directly from the existing manifest. This depicts record/physical-group
counts, not training completion. Training on noisy reference repeats and testing on
exposure-long with identical six physical parameters is not an unseen source spectrum.
First partition generating-truth groups, then keep their exposure/noise variants together.
Future instrument-series holdout requires a separate design; the present single-instrument
contract does not establish instrument generalization.

## 17. Software dependencies, configuration and execution lifecycle

### 17.1 Dependency layers versus runtime calls

```mermaid
flowchart TB
    U[CLI, workflows and notebooks] --> O[Construction and report orchestration]
    O --> S[Simulation, inversion and data adaptation]
    S --> P[Population, line and instrument kernels]
    P --> A[Atomic/rate objects and arrays]
    C[Strict schemas and provenance contracts] --> A
    C --> S
    C --> O
    T[Targeted tests] --> P
    T --> S
```

A07: High-level use of lower-level capabilities and contract constraints, not a complete
Python import graph. Notebooks call package APIs rather than holding the sole algorithm.
Plotting must not secretly alter truth. Low-level array functions should avoid user-path
dependencies; loading and identity checks belong at boundaries. Some orchestration remains
coupled, so this is a responsibility model, not a claim of complete architectural decoupling.

### 17.2 Configuration classes and their effects

| Class | Example fields | What a change can affect |
| --- | --- | --- |
| Physics/case | T_exc, N_S, σ, background shape | Population or source-spectrum truth |
| Instrument/acquisition | Response, ILSF, pixels, exposure, electronics | Observation of the same source |
| Inversion/evaluation | Bounds, starts, prior, pixel selection, tolerances | Recovery strategy/comparability, not observed generating truth |
| Learning interface | Case partition, noise-off switch, minimum usable pixels | Model-visible rows and leakage control |

Configuration is part of the research design. Silently changing it after viewing outcomes
does not preserve blind evaluation. Sobol uses powers-of-two sample counts; LHS supports
other positive integers. These are existing sampler constraints, not a promised dataset
size. Independent interval mappings still need conditional/physical constraints:
space-filling design alone does not guarantee physically admissible conditions.

```mermaid
flowchart LR
    A[Atomic snapshot and line-selection identities] --> B[Upstream preview/demo artifact]
    C[Instrument and case configuration] --> B
    B --> D[New operating configuration and results]
    D --> E[Recovery configuration and paired results]
    E --> F[Learning-export configuration]
    D --> G[Source observations and truth]
    F --> H[Learning artifacts and partitions]
    G --> H
    E --> H
```

A08: Dependencies in the latest artifact workflow. Downstream artifacts bind paths and
hashes through manifests, not filename guesses. Changing an upstream input does not upgrade
old downstream results automatically: they retain their original identity. New execution
should create a new identity.

### 17.3 Definition of done for a new capability

A physical process needs an independent switch, physical test and disabled ablation path.
A workflow needs configuration, failure contracts, executable entry, artifact validation
and bilingual instructions. Review dependencies and interface compatibility before integration.
Optimization needs a support domain, CPU comparison and recorded benchmark environment;
speed alone does not establish applicability. Documentation needs factual, link, caption
and version checks, not repeated expensive inversions for a prose-only expansion.

## 18. Debugging decisions, error sources and test mapping

### 18.1 Classify the failure before changing the method

```mermaid
flowchart TB
    A[Unexpected result] --> B{Can the program load and execute?}
    B -->|No| C[Inspect schema, paths, IDs, versions and hashes]
    B -->|Yes| D{Predictions finite with correct shape and units?}
    D -->|No| E[Locate earliest failing numerical/unit layer]
    D -->|Yes| F{Stable under grid/tail refinement?}
    F -->|No| G[Resolve discretization before optimizing]
    F -->|Yes| H{Observation/mask valid for the likelihood?}
    H -->|No| I[Inspect saturation, weights and missing-data contracts]
    H -->|Yes| J{Multistart and boundary diagnostics consistent?}
    J -->|No| K[Inspect scaling, local minima and degeneracy]
    J -->|Yes| L[Consider mismatch/information limits; do not force an accuracy claim]
```

A09: Recommended diagnostic order, not an implemented automatic failure classifier.
Change one evidence-supported factor, retain the original failing case, and use a minimal
test to confirm the cause. If physical inputs are unsuitable, limit the domain and report
the issue; endlessly relaxing tolerances to obtain a green status is not a remedy.

### 18.2 Layers of error sources

```mermaid
flowchart LR
    A[Atomic/rate input uncertainty] --> P[Population and radiation prediction]
    B[Missing physical mechanisms] --> P
    C[Grid and truncation error] --> N[Discrete pixel prediction]
    P --> N
    D[Instrument/calibration uncertainty] --> N
    N --> O[Observation and recovery]
    E[Random noise and quantization] --> O
    F[Optimization and approximate-backend errors] --> O
    O --> G[Parameter bias, spread and non-identifiability]
```

A10: Contributions can correlate; this is not permission to add every term independently
in quadrature. Numerical, noise and controlled-mismatch studies exist, but a complete
probabilistic budget of all sources does not. Full calibration covariance needs appropriate
external input. Current data weights do not include all atomic-A or CR-input uncertainties.
Gaussian WLS also requires applicability assessment under low counts, saturation or correlated noise.

| Check | Minimal test/artifact | First issue to investigate on failure |
| --- | --- | --- |
| Line area and branching | Single-line integral; shared-upper ratio | Units, population binding or A/photon-energy path |
| Intrinsic/ILSF limits | Separate Gaussian/Lorentz limits | Width convention, normalization or backend support |
| Grid and pixels | Final-count difference after refinement | Discrete integration, source resolution, support truncation |
| Counts and exposure | Exposure scaling at fixed source physics | Propagation of dark counts/conversion |
| Noise and QC | Seed replay, mean/variance, saturation masks | Gain assumptions, weights, clipping |
| CR steady state | Rank, conservation, non-negativity, residual | Topology, closure, constraints and scaling |
| Optimization | Noise-off recovery, multistart and states | Objective, bounds, scales and identifiability |
| Learning data | Truth source, group isolation, constant-column check | Label contamination, leakage or parameter coverage |
| Artifacts | Source/output hashes, array/state reconstruction | Version changes, missing files or inconsistency |

### 18.3 Logs, diagnostics and avoiding a verification loop

Runs should record input identities, start/end times, duration, numerical environment, state
counts and failure causes. These management fields still need consistent adoption; not
every existing artifact contains all of them. For debugging, retain minimal reproducing
inputs, traceback, relevant arrays and process identifiers, not only a screenshot of the
last error. Once the necessary read-only check passes, repeated optimization of the same
package is not new progress. Expand the research domain, deliver a new capability or add
an independent comparison instead of indefinitely adding checks to identical examples.

## 19. Version, data-rights and release management

### 19.1 Separate identities for software, input, configuration and output

```mermaid
flowchart TB
    A[Software snapshot and environment] --> R[Result manifest]
    B[Model/topology and selection versions] --> R
    C[External-input snapshots and source hashes] --> R
    D[Instrument, case and recovery configurations] --> R
    E[Seeds and sample/case indices] --> R
    R --> F[NPZ and per-row states]
    R --> G[CSV, figures and bilingual reports]
    R --> H[Downstream identity binding]
```

A11: Software, data, configuration and output identities are distinct. Equal package versions
do not imply equal inputs, seeds or results. Chapter 10 describes package 0.1.0 and the dirty
workspace; HEAD alone does not identify this workspace. The added schematic renderer,
source manifest and output hashes are recorded separately too.

### 19.2 Machine consistency, human review and release are separate gates

```mermaid
flowchart LR
    A[External physical input] --> B[Machine checks: units, mappings, identity]
    B --> C[Identified human applicability/rights review]
    C --> D[Admission for research use]
    D --> E[Frozen protocol and independent evaluation]
    E --> F[Research conclusions]
    C --> G[Separate redistribution permission]
    G --> H[Software/data release package]
```

A12: Machine success does not fill in human approval. Permission for local research does not
necessarily authorize redistribution. LXCat materials require contributor/platform-specific
rights checks; copying restricted cross sections into an appendix would not improve
completeness. AI outputs require the same review discipline and cannot self-authorize
pending scientific material.

### 19.3 Release checklist and recovery strategy

| Category | Before release |
| --- | --- |
| Code | Recoverable reviewed snapshot, full tests, CLI help, public-interface compatibility |
| Environment | Locked dependencies, Python version, platform differences, reproducible installation |
| Inputs | Source, applicability, units, state mapping, rights and human decision |
| Artifacts | No overwrite of old versions; full states, replay configuration, source/output hashes |
| Research | Pre-frozen criteria, retained failures/hard cases/limitations; simulation distinct from experiment |
| Documentation | Bilingual consistency, sample/unit captions, valid links, dated historical states |
| AI use | Task scope, materials, date, human checks and adoption record |

Git need not contain restricted local data. Losing those inputs means source alone cannot
restore the complete research run. Use lawful, secure backups and inventories; separate
source, shareable data and restricted data. Failure artifacts may be research evidence:
retain reasons and identities instead of deleting them for tidiness. Protect interfaces
with fixed-case regression tests when refactoring. Format changes need versions/migration
instructions, not silent reinterpretation of old fields.

## 20. Next-stage design, acceptance examples and glossary

### 20.1 Planned joint sampling to learned baseline

```mermaid
flowchart LR
    A[Freeze domain and constraints beforehand] --> B[Sobol/LHS joint design]
    B --> C[CPU checks at representative points, then batch generation]
    C --> D[All truth, noise repeats and failures]
    D --> E[Frozen physical-group partitions]
    E --> F[Fit scaling on training partition only]
    F --> G[Simple learned baseline]
    G --> H[Choose method on validation partition]
    H --> I[Freeze model before test evaluation]
    I --> J[OOD, mismatch and numerical-baseline comparison]
```

A13: A next-stage plan, not a diagram of completed training. The learning model is not frozen.
Start with a simple interpretable/reproducible baseline to establish information content;
do not promise that a deep network will outperform numerical inversion. Broader sampling
should not fill the dataset with meaningless saturated or unidentifiable cases.

### 20.2 Fair comparison design

```mermaid
flowchart TB
    O[Same frozen observations, masks and exposure] --> N[Numerical inversion]
    O --> L[Frozen learned model]
    T[Generating truth: evaluator only] --> E[Common evaluator]
    N --> E
    L --> E
    E --> A[Bias, absolute errors and hard cases]
    E --> B[Failure rate, support domain and residuals]
    E --> C[Runtime, training cost and environment]
```

A14: Test truth computes errors but must not enter either predictor's input. Internal
algorithms can differ, while data, masks and scientific comparison conditions are explicitly
aligned. Report learning training cost separately from per-observation prediction cost;
comparing prediction milliseconds alone with complete numerical-fitting cost is incomplete.

| Acceptance question | Useful deliverable example | Insufficient claim |
| --- | --- | --- |
| Are six targets covered? | Column ranges, joint design, constraints, constant-column checks | “Many spectra” |
| Is testing independent? | Group-ID inventory, overlap checks, frozen partition | “Random 80:20 split” |
| Is recovery reliable? | Error distributions, tail cases, boundaries/failures and comparisons | “All converged” |
| Is it reproducible? | Software/environment/input identity, configurations, seeds and commands | “It ran on my machine” |
| Is the physical conclusion defensible? | Applicability, independent evaluation and limitations | “The synthetic fit looks good” |
| Is improvement meaningful? | Matched comparison, costs and support domain | “A neural network was added” |

### 20.3 Glossary, common confusions and reading routes

| Term | Meaning here | Common confusion |
| --- | --- | --- |
| OES | Optical-emission measurement | Not a direct electron-temperature reading |
| Population | Particles or density in a level | Not database relative intensity |
| Column density | Line-of-sight integral, m⁻² | Not volume density, m⁻³ |
| Integrated line radiance | Wavelength-integrated line area | Not peak height or pixel counts |
| Spectral density | Radiance per wavelength | m⁻¹/nm⁻¹ conversion involves 1e9 |
| ILSF | Instrument line-spread function | Not intrinsic plasma linewidth |
| WLS / MAP | Weighted residual / prior-informed estimation | A MAP point is not posterior sampling |
| CPU golden | CPU reference for the prescribed model | Not experimental physical truth |
| QC / mask | Quality and usable positions | A masked zero is not zero light |
| Provenance | Source, version, identity and applicability record | File existence is not correct provenance |
| Ablation | Contract-defined disabling/omission comparison | Simultaneously changing many factors defeats attribution |
| OOD | Outside a specified training/model domain | Not one undifferentiated class of all unknown spectra |

Reading routes: physics newcomers—3–5 and 14–15; model users—6–7 and 16; maintainers—8–10
and 17–19; research design/group discussion—1–2, 12 and 20.

### 20.4 Figure reproduction, check scope and completeness statement

`workflows/render_stage_report_diagrams.py` draws the static schematics and reads counts
from the existing learning manifest. It writes separate Chinese/English PNG/SVG figures
and `diagram-manifest.json`, recording renderer, source and output hashes. Run from the
repository root; existing output directories are rejected:

```powershell
.venv\Scripts\python workflows/render_stage_report_diagrams.py --output reports\my_new_stage_diagrams
```

This expansion executed schematic rendering, targeted Ruff checks, visual figure inspection
and read-only inspection of existing NPZ axes/states. It did not rerun physical simulations,
noise draws or parameter optimization and makes no new whole-repository test claim.
The 29 targeted tests in Section 9.4 are the earlier same-day audit record; prose expansion
does not add to that count. Mermaid source remains editable; balanced code fences are not
proof that every reader has successfully rendered every diagram.

“Detailed and complete” means a comprehensive account of the present project's models,
implementation, evidence, interfaces, limitations and next work. It does not mean all
plasma mechanisms are covered, all research stages are finished or software defects are absent.

## Interim conclusion

The project has progressed from single-spectrum previews to a research prototype that
generates operating observations, runs status-preserving inversion, studies errors and
degeneracy, saves traceable artifacts and exposes a learning-data interface. Conditional
M1 simulation is the most mature branch. The next substantive gain should be joint-domain
coverage and the first learned baseline, not repeated handling of the same spectra.
M2 physical inputs, strict wavelength/energy convention, environment/workspace freeze and
independent evaluation remain dedicated tasks. Completing those evidence layers is what
moves the project from runnable software to reproducible, defensible research.
