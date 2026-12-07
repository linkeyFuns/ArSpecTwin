# ArSpecTwin: Project Structure and Implementation Manual

**Project-owner learning and inspection edition · 2026-10-29 · Asia/Shanghai · Document version 1.0**  
[中文](project_structure_manual_20261029.zh.md) · [Artifact inspection](../assets/project_structure_manual_20261029/artifact_checks.json) · [File identities](../assets/project_structure_manual_20261029/inventory.json)

The project can generate spectra from a specified neutral-argon kinetic model while retaining source records, and investigate how electron temperature, density and resonance escape factors affect brightness and spectral shape. It is currently a **research prototype with explicit conditions**. Its computational and provenance infrastructure is substantial; complete discharge closure, diagnosis under arbitrary conditions and measured-accuracy certification have not been established.

Keep four statements separate: **implementation exists; execution or test evidence exists; physical applicability is supported; human approval is complete**. A correctly hashed cross-section file may still use an incompatible energy convention. A CR solution with a very small numerical residual may still omit important discharge processes.

## Reading guide

1. [Goals and the overall map](#s1)
2. [Physical model and applicability](#s2)
3. [Data sources, transformations and confidence](#s3)
4. [Directories and software modules](#s4)
5. [Following a real calculation](#s5)
6. [Research analyses and interpretation](#s6)
7. [Installation, operation and use](#s7)
8. [Testing, debugging and scientific validation](#s8)
9. [Versioning, artifacts and project management](#s9)
10. [Progress, findings and next steps](#s10)
11. [Inspection checklist and learning route](#s11)
12. [Appendices: symbols, terminology, evidence and references](#appendix)

Read Chapters 1, 2, 5 and 6 first to understand how physical quantities become a spectrum. Read Chapters 4, 7, 8 and 9 with the source files open. For a project assessment, focus on Chapters 3, 10 and 11.

### Inspection scope and snapshot

- This inspection read the global engineering instructions, [Chinese engineering plan](../../tasks/engineering_audit_20261023.md), [English plan](../../tasks/engineering_audit_20261023.en.md), [progress](../progress.md), [Chinese log](execution_log.zh.md), [English log](execution_log.en.md), current entry points and representative implementations/tests. `AGENTS.md` files inside unrelated test fixtures are not project-root instructions.
- Package metadata declares `arspectwin 0.1.0` and Python `>=3.12,<3.14`. [pyproject.toml](../../pyproject.toml)
- `git rev-parse --verify HEAD` yielded no commit; `git ls-files` returned 0 tracked files. **There is no Git commit identifier to cite.** This manual uses its inspection date and a file SHA-256 inventory. The workspace cannot be described as clean on that basis.
- Counts: 371 Python files under `src`, 172 under `workflows`, and 309 under `tests`. These are file counts, not test-case counts or a claim of line-by-line inspection.
- Detailed inspection covers the current noninteger-temperature forward chain, related spectral distances and parameter analyses, configured-platform integration, provenance of two saved artifacts and reconstruction of one CR matrix. M1, learning and observation interfaces are covered through representative modules and historical evidence.
- No new cross-section averages, CR solves, spectral forwards or fits were performed. The complete platform, full test suite, CI and installed-package acceptance were not run. New checks and historical tests are separated in Chapter 8.

<a id="s1"></a>
## 1. Goals and the overall map

This chapter explains the research question and why a plotted spectrum alone is insufficient.

Optical emission spectroscopy (OES) measures light after instrument effects. Electron temperature, electron density and excited-state populations are quantities used to interpret that measurement. Peak height cannot simply be read as temperature. ArSpecTwin separates three concerns:

| Layer | Question | Current observable products |
|---|---|---|
| Forward model | What observation follows from specified parameters and assumptions? | Populations, line radiances, intrinsic spectra, expected pixel counts |
| Analysis and inference | Can different parameters be distinguished through those observations? | Library rankings, local fits, SSE profiles, shape distances and mechanism ledgers |
| Platform and evidence | How are calculations operated, reproduced and traced? | Forms, job records, registered downloads, manifests and bilingual reports |

```mermaid
flowchart LR
  D["Atomic and collision sources"] --> K["Rates and CR populations"]
  K --> S["Lines and source spectrum"] --> I["Instrument and pixel counts"]
  I --> A["Parameter comparison and inference"] --> E["Interpretation and evidence"]
  U["User configuration and platform"] --> K
  E --> U
  X["Later independent observation evaluation"] -.-> A
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  classDef partial fill:#fff3df,stroke:#946928,color:#453315;
  classDef planned fill:#f2f2f2,stroke:#6b7280,color:#333;
  class D,K,S,I,U,E done;
  class A partial;
  class X planned;
```

Figure 1. Solid arrows show current calls or data relationships; dashed arrows indicate future connections. Blue means implemented, amber means partial research capability/evidence, and grey means planned. Subsequent flowcharts use these meanings. Colour does not indicate scientific approval.

**Example use.** To ask whether doubling electron density simply doubles the spectrum, first fix Te, both beta values and the instrument. Compare that single-factor change, then let beta change as well and examine compensation. The platform provides operation and access, CR computes populations, and distance functions quantify the comparison. Interpretation requires all these conditions to be explicit.

### 1.1 M0, M1 and M2 describe different population models

| Path | Population input | Parameter meaning | Intended use |
|---|---|---|---|
| M0 | Supplied upper-state column densities | Emitting populations integrated along the line of sight | Radiation, units and integrated-area reference |
| M1 | Effective Boltzmann allocation over selected upper states | Effective excitation temperature and total selected-upper-state column density | Controlled instrument, fitting and learning baseline |
| Earlier M2 external-rate path | External rate tables and reduced topology | E/N, ne and externally supported effective relaxation | External-data ingestion and interface studies |
| Current M2 Maxwellian path | Rates at specified Te and reduced CR network | Maxwellian energy scale Te, ne and two betas | Current temperature, density, compensation and mechanism studies |

M1 `excitation_temperature_eV` is not M2 electron temperature. Its finite selected-state normalization is not a partition function over all neutral argon. See [atomic_m1_line_radiance](../../src/arspectwin/spectra/atomic.py).

For a set S of distinct selected upper states, M1 uses

$$p_u=\frac{g_u e^{-E_u/\Theta_{\rm exc}}}{\sum_{j\in S}g_j e^{-E_j/\Theta_{\rm exc}}},\qquad N_u=N_Sp_u.$$

Theta_exc is an effective excitation energy scale in eV; NS is the selected-set column density in m⁻². Branches sharing an upper state share Nu. Changing the selected set changes NS's definition. M0 supplies Nu directly; M2 instead solves f from rates and converts it to a column density using nArL.

<a id="s2"></a>
## 2. Physical model and applicability

This chapter connects the equations, physical quantities and implementation.

### 2.1 States, identities and process inventory

The representative Maxwellian network has one ground state, four 4s states and ten 4p states: 15 states in total. Labels such as `1s2` and `1s4` are argon Paschen notation, not literal electron orbitals with principal quantum number 1. Stable `level_id` values connect tables; displayed labels are mapped to them rather than matched only by approximate wavelengths or energies.

```mermaid
flowchart BT
  G["Ground: 1 state"] -->|"Electron excitation / deexcitation"| S["4s: 4 states"]
  G -->|"Electron excitation / deexcitation"| P["4p: 10 states"]
  S -->|"34 stepwise pairs"| P
  P -->|"29 optical radiative branches"| S
  S -->|"Two resonance beta A returns"| G
  S --- M["6 mixing pairs within 4s"]
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class G,S,P,M done;
```

Figure 2. Network schematic, not drawn to an energy scale. Excitation/deexcitation labels represent paired processes; all 139 directed edges are not drawn. The 4s set contains two metastable and two resonance states. The two betas modify only the specified resonance-to-ground radiative returns.

Counting the representative saved `processes.csv` during this inspection gives:

| Process | Directed processes | Construction |
|---|---:|---|
| Ground ↔ 4s | 8 | Four upward averages and detailed-balance reverse rates |
| Ground ↔ 4p | 20 | Ten upward averages and reverse rates |
| Optical 4p → 4s radiation | 29 | Atomic A values |
| Resonance 4s → ground | 2 | Specified beta × A |
| Stepwise 4s ↔ 4p collisions | 68 | 34 forward/reverse pairs |
| Mixing within 4s | 12 | Six forward/reverse pairs |
| **Total** | **139** | 108 electron-collision and 31 radiation-related processes |

There are 4×10=40 possible 4s–4p pairs; the model uses 34 upward channels, not complete 40-pair coverage. The 29 optical branches and 34 collision pairs are different inventories. See [assemble_temperature_node](../../src/arspectwin/kinetics/temperature_node.py) and [inspection counts](../assets/project_structure_manual_20261029/artifact_checks.json).

### 2.2 From electron energy distribution to rate coefficient

Let electron energy E and the temperature energy scale Te both be expressed in eV. The assumed Maxwellian energy probability density is

$$
P(E;T_e)=\frac{2}{\sqrt{\pi}}\frac{\sqrt E}{T_e^{3/2}}e^{-E/T_e},\qquad
\int_0^\infty P(E;T_e)\,dE=1.
$$

P has units eV⁻¹. Te is not kelvin and is not derived automatically from E/N. A kelvin representation requires Boltzmann's constant in the energy scale. Mean electron energy for this assumed distribution is 3Te/2, so a table's mean-energy column cannot simply be substituted for Te.

For excitation cross section sigma(E),

$$
k_{ij}(T_e)=\int_{E_{\rm th}}^\infty \sigma_{ij}(E)
\sqrt{\frac{2eE}{m_e}}P(E;T_e)\,dE.
$$

Here e converts eV to joules and mₑ is electron mass. Units are m²×m/s×eV⁻¹×eV=m³/s. The implementation integrates only represented energies; the formal infinite limit does not imply known cross sections up to infinity.

- Ground path: [maxwellian_reference / average_excitation_rate](../../src/arspectwin/kinetics/electron_average.py). The finite distribution is not silently renormalized; interpolation intervals are integrated using a variable substitution and four-point Gauss–Legendre quadrature.
- Excited-state path: [average_ngfsrdw_maxwellian](../../src/arspectwin/kinetics/ngfsrdw_stepwise.py). Piecewise-linear cross sections are integrated interval by interval after scaling to avoid absolute quadrature tolerances overwhelming small m² values.
- An unrepresented threshold-to-first-sample interval rejects a total-rate calculation. An accepted omitted high-energy probability is not an equal numerical bound on omitted reaction rate.
- The [official BOLSIG+ description](https://www.bolsig.laplace.univ-tlse.fr/) covers a different route: solve the electron Boltzmann equation to obtain a distribution and rates. Current configured nodes select rates at prescribed Maxwellian Te; submission does not run that external solver.

### 2.3 Why onset policy changes the spectrum

`zero_onset` removes samples at or below threshold, inserts sigma=0 at threshold, and joins the samples above it.  
`clipped_table` retains the original table's interpolated value at threshold and integrates the represented part at and above threshold.

Neither fills an unrepresented threshold interval nor automatically aligns energy zeros between databases. At low Te, the low-energy region has substantial Maxwellian weight, so onset representation affects k, populations and shape. Comparing these policies examines a modelling choice; the two results do not define a confidence interval.

**Inspection question:** can high-energy data be padded with zeros to produce a total rate? The current primary chain rejects that substitution. A covered-interval contribution can be reported separately, while the total remains unknown until a physically supported completion is accepted.

### 2.4 Detailed balance, density and first-order rates

For the assumed Maxwellian distribution and matched statistical weights,

$$
k_{ji}=k_{ij}\frac{g_i}{g_j}\exp\left(\frac{E_j-E_i}{T_e}\right).
$$

g is statistical weight. The reverse coefficient is inferred from the assumptions, not independently measured. Log-domain evaluation reduces intermediate overflow; invalid or nonpositive results are rejected. See [maxwellian_deexcitation_coefficient](../../src/arspectwin/kinetics/maxwellian_network.py).

The CR matrix uses first-order rates:

$$r_{ij}=n_e k_{ij}\quad[\mathrm{s}^{-1}].$$

For illustration, k=10⁻¹⁴ m³/s and ne=10¹⁶ m⁻³ give r=100 s⁻¹; this is a dimensional example, not a sampled process value. Donor flux is rᵢⱼ fᵢ for normalized fractions, or rᵢⱼ nᵢ for densities. Multiplying a rate r by ne again would count electron density twice.

### 2.5 Steady-state CR solution

A collisional-radiative (CR) model sums population inflows and outflows. The implementation uses a column population vector:

$$\frac{d\boldsymbol n}{dt}=M\boldsymbol n+\boldsymbol s.$$

For i→j, add r to Mⱼᵢ and subtract it from Mᵢᵢ. A closed neutral network should have zero column sums. The representative study uses zero external source and solves for normalized fractions:

$$M\boldsymbol f=0,\qquad\sum_i f_i=1,\qquad f_i\ge0.$$

The essential assembly statements are:

```python
matrix[source_index, source_index] -= process.rate_s
matrix[target_index, source_index] += process.rate_s
```

[assemble_rate_matrix / solve_population](../../src/arspectwin/kinetics/system.py) check state/process identities, finite nonnegative rates and rank. One normalization constraint requires original rank N−1. QR identifies a dependent equation to replace; row equilibration precedes a linear solve. Materially negative populations are rejected, while small negatives inside the existing tolerance are clipped to zero. This is not an unconditional repair of an invalid solution.

A naming trap: the generic return field is `PopulationSolution.population_m3`, but this chain calls `PopulationConstraint(1.0)` and interprets its values as **dimensionless fractions**. Physical nᵢ=nAr fᵢ is introduced during radiance scaling. Read the caller as well as a field's suffix to determine units.

### 2.6 Meaning of the two betas

beta1s4 and beta1s2 are externally specified dimensionless escape factors; the code uses beta A for their corresponding resonance returns. See [add_resonance_losses](../../src/arspectwin/kinetics/resonance_4s.py).

Reducing beta slows that return and can affect other lines through coupled populations. The code does not derive beta from pressure, vessel geometry or optical depth, and does not solve spatial emission/absorption transport. Adjustable betas are conditional modelling freedoms; their independent recoverability does not follow. Direct-node configurations allow beta=0 as a mathematical boundary. A log₁₀beta optimization path cannot represent zero.

### 2.7 From populations to lines and intrinsic spectra

For a uniform, isotropic, optically thin observed branch, the current mapping is

$$
I_{ul}=\frac{n_{\rm Ar}L f_u A_{ul}\Delta E_{ul}}{4\pi},\qquad
\Delta E_{ul}=(E_u-E_l)e.
$$

I is integrated line radiance in W m⁻² sr⁻¹, nAr is the model neutral-argon density, and L is line-of-sight length. NIST supports the optically thin homogeneous-source relationship; it does not establish that the project's target discharge meets its assumptions. [NIST emission intensities](https://physics.nist.gov/Pubs/AtSpec/node17.html)

The current [M2 adapter](../../src/arspectwin/simulate/m2_population_spectrum.py) computes photon energy from atomic level differences and retains the snapshot's air/vacuum convention for profile coordinates. Air wavelength cannot be used as vacuum wavelength in hc/lambda without a refractive-index treatment. This adapter requires matching atomic and instrument media; it does not automatically convert mismatched inputs. Earlier M1 uses wavelengths in `line_radiance`; a precise cross-path comparison should inspect that difference rather than assume identical photon-energy implementations.

The intrinsic spectrum sums normalized profiles:

$$I_\lambda(\lambda)=\sum_{ul}I_{ul}V(\lambda-\lambda_{ul};\sigma,\gamma).$$

Sigma is Gaussian standard deviation, gamma is Lorentzian half-width at half-maximum, and the integral of V is 1. V has units m⁻¹, so spectral radiance has one additional inverse-length factor. The Voigt profile is the Gaussian–Lorentzian convolution; see the [SciPy definition](https://docs.scipy.org/doc/scipy/reference/generated/scipy.special.voigt_profile.html). Widths are explicit inputs here. The representative sigma=0.02 nm, gamma=0 does not infer gas temperature or Stark electron density. [NIST line-shape background](https://physics.nist.gov/Pubs/AtSpec/node20.html)

The [checked adapter](../../src/arspectwin/simulate/m2_population_spectrum_checked.py) checks each finite-grid branch area, including zero-population branches, preventing signed errors from cancelling in the total. Passing area checks does not bound all profile-shape errors.

### 2.8 From spectral density to detector counts

```mermaid
flowchart LR
  A["Integrated line radiance"] --> B["Normalized intrinsic profiles"] --> C["Response R"]
  C --> D["Instrument spread K"] --> E["Pixel-edge integration"]
  E --> F["Exposure / conversion / dark"] --> G["Linear expected counts"]
  G --> H["Optional sampling and electronics"]
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D,E,F,G,H done;
```

Figure 3. Order matches [simulate_general_spectrometer](../../src/arspectwin/instrument/general.py). Current study products save G. Implementation of H does not mean every saved example sampled noise.

$$
\mu_p=tC\int_{\lambda_{p,-}}^{\lambda_{p,+}}
\int K(\lambda\mid\lambda')R(\lambda')I_\lambda(\lambda')\,d\lambda' d\lambda+tD.
$$

R is relative response, K the input-wavelength-dependent pseudo-Voigt instrument line-spread function (ILSF), C an effective count-conversion coefficient, t exposure and D dark count rate. Response precedes spreading. Pixels integrate over edges rather than sampling only their centres. See `variable_pseudo_voigt_ilsf` in [general.py](../../src/arspectwin/instrument/general.py) and `integrate_pixels` in [lines.py](../../src/arspectwin/spectra/lines.py).

The general layer implements Poisson count noise, Gaussian read noise, cosmic events, full-well saturation, nonlinearity, ADC quantization and bad pixels. With no `rng`, random noise is not sampled, but `counts` may still undergo deterministic electronics. `expected_linear_counts` is the linear expectation before those electronics. Configured-node products save the latter, not ADC counts.

### 2.9 Physics not closed in the representative chain

This chain does not self-consistently solve fields/EEDF, ionic charge balance, complete ionization/recombination, spatial transport, wall losses, all heavy-particle quenching, molecular bands or continuum emission. General support for source/loss terms does not mean those mechanisms are present in the current 139 processes. Observed branches use thin emission, with beta for two resonance returns; this is not a full-spectrum self-absorption solution.

<a id="s3"></a>
## 3. Data sources, transformations and confidence

This chapter explains where numbers come from and what remains a scientific judgement.

```mermaid
flowchart LR
  R["Original files and use records"] --> M["State / unit / threshold mapping"]
  M --> K["Saved averaged rates"] --> C["Conditional CR and spectra"]
  C --> P["Analysis and display"]
  M --> Q["Isolated candidates and gaps"]
  Q -.-> H["Independent physical review"]
  H -.-> K
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  classDef partial fill:#fff3df,stroke:#946928,color:#453315;
  class R,M,K,C,P done;
  class Q,H partial;
```

Figure 4. Candidates cannot bypass mapping/review into defaults. Conditional research labels such as `unreviewed` must remain; machine checks cannot change them into approval.

| Data | Source and local location | Units / transformation | Consumer, status and limitation |
|---|---|---|---|
| Levels, optical transitions, A values | NIST export; [29-line candidate snapshot](../../reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml) | eV, nm, s⁻¹; stable IDs and state binding | Atomic loader/spectra; candidate snapshot is not formal scientific approval |
| Resonance-return A | Local NIST export filtered by `extract_resonance_snapshot` | s⁻¹; two resonance states | `resonance_4s.py`; beta specified separately |
| Ground cross sections and averages | Source records in [electron reference](../../reports/m2_electron_reference_20261021_v0.1.0) | m², eV and m³/s | 14 upward channels; exact-Te reuse without new configured-run averaging |
| Stepwise and mixing rates | NGFSRDW/LXCat mapping; [rate selection](../../src/arspectwin/kinetics/temperature_rate_bundle.py) | 34+6 upward records plus paired reverse rates per policy | Sources/policy must match; not complete 40-stepwise coverage |
| Te=2.5 rates | [rates.json](../../reports/m2_te2p5_forward_20261025_v0.1.1/rates.json) | 94 paired records: 14 shared ground + 40 per policy | Exact saved node, not interpolation to a new Te |
| Te=2.25/2.75 rates | [rates.json](../../reports/m2_local_temperature_nodes_20261026_v0.1.1/rates.json) | 188 records | Separately registered; resonance IDs read from verified centre records |
| Instrument, nAr and L | [Example request](../../reports/m2_joint_condition_20261028_v0.1.1/joint/request.snapshot.json) | SI plus explicit nm settings | `simulation_assumption_only=true`, not instrument calibration |
| BSR 62339 candidate | [Acquisition](../m2/m2_bsr_acquisition.en.md), [energy analysis](../m2/m2_bsr_energy_alignment.en.md) | Original energy/cross-section table, isolated locally | Energy-gap discrepancy remains; excluded from current 139 processes |
| Observations/calibration | [ExperimentalObservation](../../src/arspectwin/experiment/observation.py) | Counts, dark, wavelengths, ILSF, response and masks | Contract exists; no new measured-data evaluation here |

### 3.1 Keep data layers distinct

`data/raw` holds original sources, `configs` explicit assumptions, `reports` versioned calculations and evidence, and `docs` interpretation. Cross sections are not rate coefficients; rates are not populations; line radiance is not pixel counts. Each transformation should retain the identity of its inputs and choices.

**Unknown is different from zero.** Missing A values or total k must not be hidden by converting null to zero. A qualitative weak contribution is not exactly zero. The zero inserted by `zero_onset` is an explicit endpoint policy, not permission to fill an entire missing interval with zeros.

### 3.2 Conditions for completed-result reuse

Check completed status, error field, canonical content digest, full output inventory and bytes, source bindings, request coordinates, state/line order, instrument contract and onset policy. A matching directory name or Te alone is insufficient.

[SavedTemperatureNodes](../../src/arspectwin/platform/m2_saved_nodes.py) registers centre/neighbour nodes; [verified_result](../../src/arspectwin/platform/m2_configured_jobs.py) checks configured outputs; [checked_parent](../../workflows/build_m2_te2p5_holdout.py) admits parents and sources. SHA-256 establishes byte identity, not cross-section accuracy, model completeness or adequate rights.

### 3.3 Research permission and human review

[ADR-0007](../decisions/ADR-0007-physical-input-human-review-boundary.md) separates machine consistency from human physical approval. Conditional products can generate spectra while retaining `human_review_granted=false` and `default_promoted=false`. The earlier ADR's missing-stepwise-source description belongs to its formal admission path at that time; later conditional use of 34 channels cannot retroactively pass that gate.

The user previously accepted LXCat terms for research-only acquisition. That does not approve an energy shift or default physical input. This inspection timed out fetching the terms page and did not revalidate current terms online. Following saved records, contributor-owned raw arrays are not redistributed and database/original-author attribution is retained. See [saved acquisition notes](../m2/m2_bsr_acquisition.en.md) and the [terms entry](https://us.lxcat.net/instructions/how_reference.php).

<a id="s4"></a>
## 4. Directories and software modules

This chapter provides a source-reading map and distinguishes reusable computation from study orchestration.

```text
project/
├─ pyproject.toml                 package, dependencies and checks
├─ Start-ArSpecTwin-Configured.ps1 recommended configured-platform entry
├─ src/arspectwin/
│  ├─ schemas.py / atomic/        contracts and atomic snapshots
│  ├─ kinetics/                  rates, networks and populations
│  ├─ spectra/ / instrument/      radiation profiles and detector
│  ├─ simulate/                  forward composition and artifacts
│  ├─ infer/ / identifiability/   fitting, distances and diagnostics
│  ├─ learn/ / datasets/          learning baselines and partitions
│  ├─ experiment/ / review/       observations and human review
│  ├─ gates/                     existing readiness checks
│  └─ platform/                  local services, pages and jobs
├─ workflows/                    study/service orchestration
├─ configs/                      models, instruments and conditions
├─ tests/                        software and source integration
├─ data/raw/                     restricted local originals
├─ reports/ / outputs/           results and evidence
├─ migrations/                   migration records and archives
├─ tasks/                        research plans and engineering records
└─ docs/                         operation, physics, decisions and logs
```

```mermaid
flowchart TD
  U["Entry points / workflows"] --> V["Configuration and source admission"]
  V --> K["kinetics"] --> S["simulate + spectra"] --> I["instrument"]
  I --> R["Result files"] --> A["infer + identifiability"]
  R --> P["platform readers / downloads"]
  P --> J["Job queue"] --> U
  D["atomic + schemas"] --> K
  D --> S
  R --> L["datasets + learn"]
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class U,V,K,S,I,R,A,P,J,D,L done;
```

Figure 5. Conceptual calls/data flow, not a claim that all directories have strict one-way dependencies. For example, the saved-node reader lives under platform but also supplies scientific admission to a forward workflow. This coupling is documented, not changed here.

### 4.1 Important module contracts

| Module / identifier | Input → processing → output | Upstream/downstream and limitation |
|---|---|---|
| [schemas.py](../../src/arspectwin/schemas.py), `StrictModel` | Dictionary → Pydantic fields/extra-field checks → typed object | Shared contracts; types do not prove physics |
| [atomic/io.py](../../src/arspectwin/atomic/io.py), `load_atomic_snapshot` | YAML → snapshot/source loading → atomic object | Feeds kinetics and spectra |
| [temperature_rate_bundle.py](../../src/arspectwin/kinetics/temperature_rate_bundle.py), `select_rate_records` | Records, exact Te, policy → validated selection → 14/34/6 groups | No arbitrary-Te interpolation promise |
| [temperature_node.py](../../src/arspectwin/kinetics/temperature_node.py), `assemble_temperature_node` | Atomic data, rates, ne, betas → composition → 139 processes/matrix | No new averaging or population solve here |
| [system.py](../../src/arspectwin/kinetics/system.py), `solve_population` | Matrix/source/constraint → steady linear solve → population/diagnostics | Generic solver; fractions interpreted by this caller |
| [m2_population_spectrum_checked.py](../../src/arspectwin/simulate/m2_population_spectrum_checked.py) | Fractions/request → branch-area checks and frozen adapter → spectrum/observation | Additive successor preserving old source |
| [general.py](../../src/arspectwin/instrument/general.py), `simulate_general_spectrometer` | Source/instrument → response/ILSF/pixels/electronics → observation | General structure with assumption-specific instances |
| [noninteger_node.py](../../src/arspectwin/simulate/noninteger_node.py) | Six-field request → bounds/exact-Te checks → configured network | Only 2.25/2.5/2.75 eV |
| [run_m2_noninteger_node.py](../../workflows/run_m2_noninteger_node.py), `run` | Config/new directory → admission/one solve/forward/save → ten files plus manifest | Workspace workflow, not a standalone distribution API |
| [deterministic_spectrum_distance.py](../../src/arspectwin/identifiability/deterministic_spectrum_distance.py) | Two saved spectra → dark subtraction/brightness projection → distances | No physical fit or interpolation |
| [m2_continuous_refinement.py](../../src/arspectwin/infer/m2_continuous_refinement.py) | Fixed Te, observation, seeds → bounded local fit → best visited point/status | Failure retained; no global guarantee |
| [m2_configured_jobs.py](../../src/arspectwin/platform/m2_configured_jobs.py) | Web request → one worker/subprocess/provenance → state/downloads | No automatic retry or restart import of old job lists |
| [m2_configured_integration.py](../../src/arspectwin/platform/m2_configured_integration.py) | Original route → explicit authorization/reply owner → composed handler | Repair must retain original namespace |

### 4.2 Reusable core versus research orchestration

Population solution, profiles and instrument arithmetic form reusable core functionality. `build_m2_joint_condition.py` orchestrates one fixed research question: register parents, run/reuse a condition and compare outputs. A `reports/.../verify.py` is usually a historical verification script; do not rerun it blindly because it may write into its original evidence directory.

Current workflows import `digest`, `pin` and `merge_sources` from `learn.m1_frozen_predictor`, and JSON utilities from `platform.m1_native_jobs`. Reuse avoids copies, but general provenance utilities reside in specific M1 feature modules. If a real maintenance need arises, a bounded versioned extraction is clearer than adding more wrappers; frozen snapshots must remain valid.

### 4.3 Platform structure and historical entries

Recommended path: [Start-ArSpecTwin-Configured.ps1](../../scripts/legacy/Start-ArSpecTwin-Configured.ps1) → [serve_m2_configured_integrated](../../workflows/serve_m2_configured_integrated.py) → `IntegratedConfiguredRuntime`. It retains the Hub, simulation and prediction local services with saved nodes, comparisons, residuals, mechanisms, mixing and configured jobs.

Runtime inheritance spans `M2PlatformRuntime → Compatible → Parallel → Comparison → Inversion → Retrieval → History → Mechanism → Mixing → Node → NodeComparison → PixelResidual → Configured → IntegratedConfigured`. These are abbreviated class relationships read from the AST, not separate processes per layer. Exact files are in the [inventory](../assets/project_structure_manual_20261029/inventory.json).

Incremental inheritance protects frozen results but raises method-shadowing risk. W4 found new `m2_allowed` intercepting valid old tokens and `m2_reply` masking earlier response wrappers. The integrated layer dispatches by original request namespace. Older `serve_m2_configured`, Research-Demo and other launchers retain historical roles; they are not equally recommended complete-platform entries. [Integration guide](configured_startup.en.md)

### 4.4 Learning models and observation interfaces

`learn` contains M1 ridge regression, features, frozen evaluation and replay. `RidgeModel.features` includes count-rate transformation, imputation, masks and exposure; transformation parameters come from training data. A directory named learn does not establish a completed neural network. Errors for synthetic M1 targets are not M2 electron-temperature accuracy. [m1_ridge.py](../../src/arspectwin/learn/m1_ridge.py)

`fit_ridge` solves for coefficients Z using centred/scaled training features X and targets Y:

$$\min_Z\ \|XZ-Y\|_F^2+\alpha\|Z\|_F^2.$$

Alpha is regularization strength; the centred intercept is unpenalized. A smaller dual matrix is solved without a deep-learning framework. Training determines preprocessing; validation selects alpha. Frozen groups and independent evaluation guard against leaking the same physical conditions across partitions, whose exact definitions must be checked in their dataset manifests. This differs from M2 physical-library retrieval and local CR fitting.

`ExperimentalObservation` retains counts, dark, wavelengths, response, ILSF, uncertainties, masks, human-review state and file identities. This is more specific than an arbitrary two-column CSV. The contract was inspected; no observation ingestion was performed.

<a id="s5"></a>
## 5. Following a real calculation

This chapter connects configuration, functions and artifacts into a complete readable chain.

### 5.1 Selected example

Use the [joint condition v0.1.1](../../reports/m2_joint_condition_20261028_v0.1.1/results.en.md), containing a valid `joint/` child. This inspection rechecked 426 outer source bindings/20 outputs and the gallery's 402 sources/five outputs without recomputing spectra.

```json
{
  "schema_version": "1.0.0",
  "temperature_eV": 2.5,
  "electron_density_m3": 2e16,
  "beta_1s4": 0.02,
  "beta_1s2": 0.2,
  "onset_policy": "zero_onset"
}
```

| Fixed condition | Value | Interpretation |
|---|---:|---|
| nAr / L | 10²¹ m⁻³ / 0.01 m | Assumed column-density scaling |
| Source spectrum | 640–1200 nm, 0.002 nm step | 280001 points, including detector-external branch |
| Detector | Air wavelengths 650–1100 nm, 8192 pixels | Approximately 0.05493 nm pixel width |
| Intrinsic widths | sigma=0.02 nm, gamma=0 | Prescribed, not gas-temperature inference |
| Instrument | Gaussian FWHM=0.1 nm, response=1 | Distinct from intrinsic sigma |
| Exposure / dark rate | 0.1 s / 0.2 counts/s | Approximately 0.02 dark counts/pixel |
| Conversion / electronics | C=10⁶ counts·m²·sr/J; full well 65535; 16 bit | Conditional scale, not absolute calibration |
| Read noise | Parameter 3 counts; no rng | No random read-noise draw in this example |

### 5.2 Request-to-artifact execution

```mermaid
sequenceDiagram
  participant U as Request
  participant W as run_m2_noninteger_node
  participant N as SavedTemperatureNodes
  participant K as kinetics
  participant S as spectrum+instrument
  participant F as New artifact directory
  U->>W: JSON configuration / fresh output
  W->>N: Validate parents, sources and exact Te
  N-->>W: Saved rates and spectrum request
  W->>K: Assemble 139 processes
  K-->>W: 15x15 matrix
  W->>K: Normalized steady-state solve
  K-->>W: 15 fractions
  W->>S: Fractions, 29 lines and instrument contract
  S-->>W: Source spectrum / 8192 pixel expectations
  W->>F: CSV, NPZ, diagnostics, figures and reports
  W->>N: Recheck sources
  W->>F: completed or failed manifest
```

Figure 6. Normal configured-node execution. The final JC revision recovered by copying a verified child, so its outer rebuild did not repeat the solve/forward steps. The whole phase still included one actual CR solve and one forward.

| Step | Code | Data and failure boundary |
|---|---|---|
| 1 Validate | `NonintegerNodeConfig.model_validate` | Exact nodes, ne∈[10¹⁵,10¹⁷], beta∈[0,1]; reject extras/nonfinite values |
| 2 Admit | `SavedTemperatureNodes` | Centre/neighbour selection; reject source drift rather than continuing |
| 3 Select rates | `select_rate_records` | 14/34/6 groups; reject absent or mismatched policy records |
| 4 Assemble | `assemble_configured_node` | ne and beta mapped by stable resonance IDs; no reintegration |
| 5 Solve | `solve_population(..., PopulationConstraint(1.0))` | Fractions/residuals with existing rank/negativity rules |
| 6 Emit | Checked → original spectrum adapter | 29 line radiances; all line centres covered; 1148.8109 nm branch lies outside detector |
| 7 Detect | `simulate_general_spectrometer` | 280001 source samples → 8192 pixels; no random draws |
| 8 Save | `run` CSV/NPZ/figures/JSON | Fresh directory; refuse overwrite/frozen ancestors; preserve failure state |
| 9 Analyse | `build_m2_joint_condition` | Compare matching baseline and saved factors; not another physical solver |

### 5.3 Reading the outputs

| File | Content / shape | Inspection purpose |
|---|---|---|
| `request.snapshot.json` | Config, parent, resonance IDs, full spectral contract | Was only the intended parameter changed? |
| `processes.csv` | 139 directed rates in s⁻¹ | Density scaling and changed beta returns |
| `population.csv` | 15 fractions | Nonnegativity, total and donor changes |
| `lines.csv` | 29 wavelengths/radiances in W m⁻² sr⁻¹ | Branch/upper-state comparison rather than peak alone |
| `spectra.npz` | M(15,15), f(15), I(29), source(280001), pixels(8192) | Independent inspection of matrices and figures |
| `diagnostics.json` | Residuals, column conservation, branch areas, peak | Numerical consistency, not physical error bars |
| `simulation.png/svg` | Saved baseline versus configured spectrum | Quick view, not a replacement for arrays |
| `results.zh.md/en.md` | Short reports | Reading entry |
| `configured-node.manifest.json` | Status, sources, output digests and counters | Completeness and continuing source validity |

The outer study additionally saves `metrics.csv`, `line-comparison.csv`, `population-comparison.csv`, `summary.json` and coupling figures. Two report languages do not imply two scientific solves.

![Saved joint-condition spectrum](../../reports/m2_joint_condition_20261028_v0.1.1/joint/simulation.png)

Figure 7. Reused saved artifact; no new plot or solve. The vertical axis is linear expected counts; flat response and collection conversion are assumptions.

### 5.4 Independent checks performed here

Accumulating all 139 process rows reconstructed a matrix exactly equal to the saved array. Population sum is 1.0000000000000002; minimum fraction is approximately 9.81582×10⁻¹⁰; peak is 1588.3248398666 counts/pixel. [Inspection JSON](../assets/project_structure_manual_20261029/artifact_checks.json)

Saved diagnostics report relative population residual 3.57267×10⁻²⁴, relative column-conservation residual 3.49898×10⁻¹⁷ and maximum branch-area difference 1.33227×10⁻¹⁵. Those diagnostics were read, not regenerated by a new solve here. Small floating-point residuals show that the supplied equations were solved consistently, not that all important physics is included.

<a id="s6"></a>
## 6. Research analyses and interpretation

This chapter distinguishes comparison metrics and their supported conclusions.

### 6.1 Three different comparisons

Let y be the dark-subtracted reference and x the candidate:

$$B=\frac{\sum_p x_p}{\sum_p y_p},\qquad
D_{\rm fixed}=\frac{\|x-y\|_2}{\|y\|_2},\qquad
D_{\rm shape}=\frac{\|x/\sum x-y/\sum y\|_2}{\|y/\sum y\|_2}.$$

B is integrated signal ratio. Dfixed includes amplitude and shape; Dshape normalizes by the sum first. A small Dshape does not imply close raw counts and is not the same as the following least-squares brightness-profiled residual. [signal_response](../../src/arspectwin/identifiability/single_factor_response.py)

Saved-spectrum free brightness uses

$$a_* = \max(0,\frac{x^Ty}{x^Tx}),\quad
\mathrm{SSE}_{\rm fixed}=\sum_p(y_p-x_p)^2,\quad
\mathrm{SSE}_{\rm profiled}=\sum_p(y_p-a_*x_p)^2.$$

Dark is not multiplied by a. Unweighted pixel SSE has units counts²; relative L2 is √SSE/‖y‖. For line-radiance arrays, both units and domain differ, so raw line and pixel SSE cannot share a combined ranking. [compare_saved_spectra](../../src/arspectwin/identifiability/deterministic_spectrum_distance.py)

Continuous refinement instead uses variance-weighted Σ(y−ax)²/v and a detector-headroom cap on brightness. Its a need not equal the unweighted unconstrained projection. Residual scaling for optimizer stopping does not change the stored original weighted SSE. [refine_profiled_counts](../../src/arspectwin/infer/m2_continuous_refinement.py)

### 6.2 Temperature ranking, profiles and recoverability

The five-temperature library covers Te=1/2/3/4/5 eV and 1080 conditions. A nearest library item is selected from finite candidates. For the noninteger 2.5 eV holdout, fixed brightness favoured 2 eV in the old library and free brightness favoured 3 eV. Neither recovers continuous 2.5 eV. [Holdout notes](../m2/m2_te2p5_holdout.en.md)

Fixed-Te continuous refinement uses log₁₀ne, log₁₀beta1s4 and log₁₀beta1s2. Saved work contains 80 observations and 800 attempts; historical records identify selected parameters on bounds in 31 of 40 noisy solutions. This requires examining constraints, compensation and information content rather than trusting an optimizer's success flag alone.

Parameter profiles fix one parameter while optimizing the others. The P stage saves eight observations, 456 nodes and 1824 attempts. Linear delta SSE must reference the actual candidate minimum or another explicitly named baseline. Distances on a logarithmic plotting axis are not delta SSE. Flat portions suggest weak distinguishability within the examined range, but finite local starts do not establish a global profile. [Profile artifacts](../../reports/m2_parameter_profiles_20261024_v0.1.0)

Known/free-beta density controls reuse eight observations. Truth beta is fixed only for the ideal known-beta control to ask whether extra information alleviates compensation. This is not blind retrieval performance. [Conditional control](../../reports/m2_fixed_beta_control_20261024_v0.1.0/results.en.md)

### 6.3 Interpreting the joint condition

| Comparison at Te=2.5, zero_onset | Signal ratio | Dshape / % |
|---|---:|---:|
| ne and both betas doubled / original baseline | 1.999587693 | 0.00687450 |
| Same joint condition / saved ne and beta1s4 doubling | 0.999335029 | 0.05423154 |

The first row shows approximately doubled amplitude with close normalized shape. Allowing arbitrary brightness removes amplitude information and can make the conditions hard to distinguish. This is finite-coordinate compensation, not a universal exact invariance over ne and beta.

The linewise single-factor product reference is

$$I_{\rm product}=I_0\prod_{q\in\{n_e,\beta_4,\beta_2\}}\frac{I_q}{I_0}.$$

[multiplicative_line_reference](../../src/arspectwin/identifiability/factor_interaction.py) requires positive line baselines; it never floors a zero denominator. Across 29 source branches, joint CR differs from this reference by 0.764229% relative L2 and at most 1.937898% per-line relative difference. These quantify finite-change nonmultiplicativity, not predictive accuracy, experimental error or confidence bounds. Source branches include an out-of-detector line, so this is not a pixel error.

![Saved coupling analysis](../../reports/m2_joint_condition_20261028_v0.1.1/coupling.png)

Figure 8. Same admitted artifact. Keep brightness, normalized shape and the line-product reference distinct when reading it.

### 6.4 Mechanism accounting versus causal intervention

The project includes residual-to-line/upper-state/donor ledgers and controlled 4s-mixing perturbations. A ledger rᵢⱼ fᵢ states where steady-state flow comes from. Changing k and solving again tests the coupled response to intervention. Since f also changes, a large flux share does not imply that doubling that rate doubles the line.

Existing 750/751/811 nm windows and their full complement partition SSE and explain why different bands prefer different temperatures. See [feature windows](../m2/m2_feature_windows.en.md), [donor budget](../m2/m2_donor_budget.en.md) and [mixing perturbations](../m2/m2_mixing_perturbation_results.en.md).

<a id="s7"></a>
## 7. Installation, operation and use

This chapter covers viewing spectra, running one condition and preserving existing artifacts.

### 7.1 Environment and migration boundary

The prepared development environment is `.venv-engineering-20261023`; invoking its interpreter directly does not require activation. Dependencies include NumPy, SciPy, Matplotlib, Pydantic, PyYAML and Typer; development tools are pytest, Ruff and mypy. [Historical environment guide](engineering_environment_20261023.en.md)

For a **new environment**, these are conventional installation steps derived from metadata. They were not executed here and do not certify complete operation on a clean machine:

```powershell
py -3.13 -m venv .venv-new
& .\.venv-new\Scripts\python.exe -m pip install -e '.[dev]'
```

The current launcher expects the prepared interpreter; creating `.venv-new` does not switch it. Some provenance records contain absolute paths, and local originals are not all distributed. Copying the folder or successfully installing a wheel does not establish cross-machine replay. Existing migration/identity tools require separate acceptance; rewriting old paths in place does not preserve an original artifact.

### 7.2 Start by viewing saved results

The PNG, CSV and JSON in Chapter 5 can be read without services. The [Chinese gallery](../../reports/m2_example_gallery_20261028_v0.1.0/index.zh.html) and [English gallery](../../reports/m2_example_gallery_20261028_v0.1.0/index.en.html) contain six cases per policy. The in-app browser previously rejected `file://`; interactive opening is not guaranteed in every reader. A restricted localhost preview was previously accepted, but that preview is not running now. [Gallery guide](example_gallery.en.md)

### 7.3 Recommended complete-platform entry

From the project root:

```powershell
.\Start-ArSpecTwin-Configured.ps1 -CheckOnly
.\Start-ArSpecTwin-Configured.ps1
```

The first prints a plan without creating a session, starting services or calculating spectra. Only this preflight was rerun here. The second has historical W4 complete-runtime evidence but was not run here. Provenance admission checks many historical files; one saved startup took approximately 263 s, not a response-time promise.

Use the terminal's actual service address; the default Hub is `http://127.0.0.1:8770/`. Recommended page suffixes:

| Suffix | Purpose |
|---|---|
| `/configured/index.zh.html` | Submit ne/beta at exact noninteger nodes |
| `/configured/index.en.html` | English form for the same contract |
| `/nodes/2.5/zero_onset/index.zh.html` | Saved node, comparisons and residuals |
| `/m2/index.zh.html` | Earlier integer-temperature simulation entry |

After work ends, stop through Hub session controls. Active work and shutdown are mutually exclusive. Failures retain state and `run.log` without automatic retry. Do not delete old sessions to reuse output names or kill unknown port owners. Historical evidence for the actual long-lived PowerShell child branch and interactive Ctrl+C remains limited; HTTP stop and Python-runtime closure have evidence.

### 7.4 Single-condition command line

The next command performs a **new scientific calculation** and was not executed for this manual. It uses an existing config and requires a fresh output directory:

```powershell
$env:PYTHONPATH = (Get-Location).Path
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 `
  -m workflows.run_m2_noninteger_node `
  configs/simulate/ar_i_joint_condition_v0.1.0.json `
  reports/my_new_joint_condition
```

Save changed parameters in a new config rather than editing a historically bound one. This entry accepts only Te=2.25/2.5/2.75 eV; 2.6 is rejected rather than interpolated. The instrument contract is inherited from admitted parents; the six-field form does not expose arbitrary instruments.

Read NPZ with pickle disabled:

```python
from pathlib import Path
import numpy as np
path = Path("reports/m2_joint_condition_20261028_v0.1.1/joint/spectra.npz")
with np.load(path, allow_pickle=False) as z:
    wavelength_nm = z["pixel_centers_m"] * 1e9
    expected_counts = z["expected_linear_counts"]
```

This extracts arrays, not scientific approval or provenance admission. Formal reuse should first use the existing verification entry.

<a id="s8"></a>
## 8. Testing, debugging and scientific validation

This chapter distinguishes kinds of evidence and provides a diagnostic route.

### 8.1 What each check establishes

| Check | Supported conclusion | Cannot replace |
|---|---|---|
| Unit tests | Functions, input rejection and basic behaviours satisfy assertions | Full data chain and physical applicability |
| Workflow/source integration | Real contracts, outputs and rejection paths compose correctly | Every environment/configuration |
| HTTP/browser | Pages, submission, download and shutdown worked in that session | Current liveness and arbitrary browser support |
| Conservation/matrix reconstruction/independent formulas | Implementation matches recorded equations/arrays | Completeness of important physics |
| Ruff/mypy | Certain source/type issues are checked | Runtime/scientific correctness |
| Human physical review | Specific inputs/assumptions are suitable in a stated domain | Approval for unreviewed inputs |
| Independent observation evaluation | Agreement for specified instruments/conditions | All parameter domains/discharges |

### 8.2 New checks versus historical tests

New inspection commands were run from the project root; final status is in [delivery checks](../assets/project_structure_manual_20261029/delivery_checks.json):

```powershell
$env:PYTHONPATH = (Get-Location).Path
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 `
  docs/assets/project_structure_manual_20261029/inspect_project.py
.\Start-ArSpecTwin-Configured.ps1 -CheckOnly
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 `
  docs/assets/project_structure_manual_20261029/check_manual.py
```

Current artifact checks admitted the joint outer 426 sources/20 outputs and gallery 402 sources/five outputs, and exactly reconstructed the 139-process matrix. Link, diagram, bilingual and preservation results are recorded separately. No full pytest suite or new scientific workflow was run here.

All 16 Mermaid diagrams across both languages were parsed with Mermaid 10.9.3 and rendered locally in Edge, with SVG exports. Both overview screenshots were visually inspected. The initial restricted-environment browser startup failure is retained in [diagram_attempt1.json](../assets/project_structure_manual_20261029/diagram_attempt1.json); rendering passed after platform approval. Layout compatibility in every Markdown reader was not tested.

The following figures come from reading saved JUnit XML, not rerunning the tests:

| Historical evidence | Cases | Failures / errors | XML time / s | Scope |
|---|---:|---:|---:|---|
| [JC](../../reports/m2_joint_condition_evidence_20261028_v0.1.0/tests.xml) | 24 | 0 / 0 | 4.077 | Joint reference/configured node |
| [EX](../../reports/m2_example_gallery_evidence_20261028_v0.1.0/tests.final.xml) | 28 | 0 / 0 | 5.040 | Gallery and related comparisons |
| [W4](../../reports/m2_configured_startup_evidence_20261028_v0.1.0/tests.final.xml) | 45 | 0 / 0 | 47.559 | Integrated entry and interfaces |
| [Older full suite](../../reports/m2_temperature_rates_evidence_20261022_v0.1.0/project-suite.xml) | 2293 | 30 / 1 | 4666.094 | Historical run, not current acceptance |

Earlier reports' 5.41/6.36/49.60 s use a different timing scope from XML `time`. They are not treated as identical measurements. The old full suite did not fully pass. Later focused fixes do not establish closure of every historical failure.

A focused test example used historically, not run here:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest `
  tests/test_factor_interaction.py tests/test_noninteger_node.py -q --tb=short
```

CI also runs `ruff check .`, `mypy src` and coverage-enabled pytest. Frozen code under reports/migrations affects repository-wide static checks. Bulk-formatting history or excluding it does not by itself resolve the underlying quality issue. [CI configuration](../../.github/workflows/ci.yml)

### 8.3 Troubleshooting

| Symptom | Possible cause | Inspect | Response |
|---|---|---|---|
| Provenance rejection | Changed bytes, migrated paths, wrong version | Manifest/source bindings | Explain drift; do not re-sign old hashes to hide it |
| Rejected Te | Not one of three exact nodes | `NonintegerNodeConfig` | Use an existing node or separately prepare new rates |
| Unexpected matrix rank | Disconnected network/inapplicable constraint | Processes, matrix, solver | Inspect topology; do not add arbitrary diagonal terms |
| Branch-area failure | Truncation or coarse sampling | Checked spectrum adapter | Prepare a valid new grid and verify it; no silent renormalization |
| Large amplitude difference | Different nAr/L/C/t or units | Request snapshots | Match observation contracts before interpreting physics |
| Close shapes, different parameters | Removed brightness information/compensation | Raw/normalized spectra, profiles | Report amplitude and shape; avoid one-number conclusions |
| Valid token receives 403 | Old entry or namespace ownership conflict | W4 integration | Use integrated entry; do not disable authorization |
| Long startup | Source checks/filesystem delay | Session state/logs | Read state; historical timing is not a fixed timeout |
| Failed job/stop rejection | Work active or subprocess error | Job state/run.log | Retain failure; stop only the owned completed session |

### 8.4 A real recovery: why v0.1.1 can reuse a child

JC's first batch continued after Ruff found a long line, and its scientific child completed. Correcting the new orchestrator then invalidated the v0.1.0 outer source binding. The `joint/` child's manifest did not bind that outer script and remained source-valid.

Recovery preserved the original outer artifact and reason, validated the child manifest, coordinates and complete inventory, then copied it byte-for-byte into v0.1.1 with fresh outer provenance. Recovery used zero solves/forwards, while the whole phase used one each. The initial outer manifest is not currently validated. Nor should its request file, still referenced by the valid child, be deleted. [Recovery evidence](../../reports/m2_joint_condition_evidence_20261028_v0.1.0/recovery.json)

Sequential PowerShell statements do not always stop on an external program's nonzero exit. Explicitly check `$LASTEXITCODE` between quality checks and scientific execution. This documents a real operational lesson; business scripts were not changed here.

<a id="s9"></a>
## 9. Versioning, artifacts and project management

This chapter explains multiple versions and which results can be used.

```mermaid
flowchart TD
  A["Plan and research question"] --> B["Code and request snapshot"]
  D["Original-source identities"] --> B
  B --> C["Run manifest"]
  C --> R["Arrays / tables / figures"]
  C --> F["Failure and recovery records"]
  R --> V["Verification and test evidence"] --> G["Bilingual interpretation and log"]
  F --> G
  H["Human scientific decision"] -.-> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  classDef partial fill:#fff3df,stroke:#946928,color:#453315;
  class A,B,D,C,R,F,V,G done;
  class H partial;
```

Figure 9. Plans state the question; manifests record execution; tests state what was checked; reports explain justified conclusions. None substitutes for another.

| State | Valid current parent? | Treatment |
|---|---|---|
| Completed, identities/sources still match | Yes, when coordinates/contracts also match | Preserve and register explicit reuse |
| Failed/incomplete | No | Retain error, separate recovery |
| Correct content digest but changed sources | Not as currently source-valid | Investigate drift; do not rewrite historical signing |
| Invalid outer, independently valid child | Only within validated child contract | New version and explicit layer distinction |
| Machine-valid, human-unreviewed | Conditional research with labels | Do not promote into approved defaults |

Original-data identity, units, requests, errors and input/output bindings are necessary. Additional costs come from frozen/executable source coexistence, repeated ancestry checking, similar reports, incremental runtime layers and many historical entries. More management is not automatically better. Reduce the number of entry points and concepts readers must hold while retaining evidence that answers how a result was produced.

With no Git commit baseline, a manifest digest identifies a result but cannot supply commit diffs, branch history or collaboration rollback. Creating an initial commit requires separate explicit user authorization and was not done here.

<a id="s10"></a>
## 10. Progress, findings and next steps

This chapter states the achieved capabilities and separates research needs from maintenance suggestions.

### 10.1 Evidence-based progress

| Work item | Implementation/evidence | Remaining work / dependency |
|---|---|---|
| Atomic/collision sources | Stable IDs, source records, mappings and saved rates | Applicability/approval; do not zero-fill gaps |
| Current M2 forward | 15 states/139 processes/29 lines; adjustable ne/beta at exact noninteger Te | Wider Te requires valid new rates, not just an expanded form |
| Instrument forward | Response, ILSF, pixels, counts and electronics | Instrument calibration and assumption testing |
| Library/local inference | Five-Te library, noisy retrieval, local ne/beta refinement and profiles | Uniqueness and independent performance unestablished |
| Mechanisms | Residuals, line/donor budgets, mixing interventions, window SSE | Limited to examined channels/conditions |
| Factors/joint conditions | Both-policy single factors; zero_onset joint complete | Existing next step: matched clipped_table joint |
| Platform | Configured jobs, saved nodes/comparisons/downloads; W4 evidence | Not started here; historical complete browser-result view remains partial |
| Learning/observation contracts | M1 ridge/frozen evaluation and observation/calibration contracts | Does not establish completed M2 intelligent inference or measured accuracy |
| Engineering | Isolated environment and selected versioned replays | No Git baseline or new all-repository acceptance |

### 10.2 Inspection findings and recommendations

Priorities below support reading/action order. They are not new quality gates or security-severity scores.

| ID | Observed evidence | Impact | Recommendation |
|---|---|---|---|
| F1, high | Zero tracked files/no HEAD; inventory | Workspace/artifact identity substitutes imperfectly for code history | Separately authorize a reviewable baseline; document versions do not replace Git |
| F2, high | Older physics/handbook describe E/N/12 lines; status header says JC while later text says web integration next | Readers may confuse current model and progress | Use this dated manual; later establish one current index and label historical documents |
| F3, medium | CLI 4340 lines, platform 69 Python files, deep inheritance and actual W4 shadowing | Harder to predict effects on earlier behaviour | Pause new runtime layers; if needed clarify route dispatch with bounded tests |
| F4, medium | General hash/JSON utilities reside in M1 learn/platform; scientific admission coupled to platform directory | Misleading names and unclear reuse boundaries | Consolidate only when a real change requires it; avoid a rename-only migration project |
| F5, medium | Dependency ranges plus local constraints, no cross-platform lock; Ruff py311 versus minimum Python3.12 | Rebuild/check target ambiguity | Propose a concrete environment plan when release/collaboration needs it; no new gate now |
| F6, medium | Older full suite has 30 failures/1 error; later evidence focused | Whole-project acceptance cannot be claimed | At a defined milestone, test stable source comprehensively |
| F7, medium | `population_m3` carries fractions here; M1/M2 photon-energy paths differ | Unit/convention confusion across modules | State call contracts; audit precision-sensitive cross-path comparisons |
| F8, medium | Absolute source paths and dependencies on saved reports/local raw | Wheel installation does not imply complete portability | Accept migration separately with source identity and rights constraints |

The inspection does not justify deleting the provenance system. A better contraction preserves scientific core, one recommended entry and necessary source records, while avoiding a new service layer for every analysis. File size provides inspection signals, not proof that every module is redundant.

### 10.3 Existing plan versus new suggestions

```mermaid
flowchart LR
  A["Saved spectra and temperature library"] --> B["Local diagnostics and single factors"]
  B --> C["Completed zero_onset joint"]
  C -.-> D["Existing next: matched clipped_table"]
  D -.-> E["Decide whether to extend the domain"]
  S["Isolated physical candidates"] -.-> R["Compatibility evidence and human review"]
  R -.-> E
  M["Manual maintenance suggestions"] -.-> U["Separate baseline / entry-point decision"]
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  classDef partial fill:#fff3df,stroke:#946928,color:#453315;
  classDef planned fill:#f2f2f2,stroke:#6b7280,color:#333;
  class A,B,C done;
  class S partial;
  class D,E,R,M,U planned;
```

Figure 10. Solid arrows show completed progression; dashed arrows are future work. The **existing plan** fixes Te=2.5, ne=2×10¹⁶ and beta=(0.02,0.2), adds a clipped_table joint condition using valid single-factor parents, and checks policy dependence. It was not executed here. The **new management suggestion** is to clarify entry points and a version baseline; no new remediation batch is launched.

Recommended next scientific model: Sol with high reasoning. Luna can suit bounded bilingual formatting or an already specified index update. This is task-fit advice, not a benchmark or automatic model switch.

<a id="s11"></a>
## 11. Inspection checklist and learning route

Use these questions personally; do not mark them complete merely because documentation exists.

| What to inspect | Where | How to judge |
|---|---|---|
| Which model path ran? | Request, entry, temperature_node | Separate Maxwell Te, old E/N and M1 excitation scale |
| Stable state matching? | Atomic snapshot, rates, process table | IDs, direction, gaps and weights agree |
| Density applied once? | Assembly/process rates | k in m³/s, r in s⁻¹, donor factor separate |
| Unknowns converted to zero? | Gap/candidate reports | Null retained; onset policy does not fill missing intervals |
| Correct process coverage? | 139 rows/groups | 28+29+2+68+12; distinguish 34 from 40 |
| Fractions confused with densities? | Constraint/radiance scaling | First sum f=1, then nAr f |
| Wavelength/energy/width conventions? | Snapshot/request/adapter | Match media, convert energy, distinguish sigma/FWHM/gamma |
| Which count quantity? | NPZ key, rng, electronics | Expected versus sampled/ADC |
| Only one factor changed? | Two request snapshots | Te/policy/instrument and other coordinates match |
| Parameters recoverable? | Raw SSE/profiles/bounds/multiple starts | More than the best residual; local limitations explicit |
| Valid result reuse? | Manifest/sources/outputs/request | Full identity and contract, not file existence |
| Clear recommended entry? | Chapter 7/configured_startup | Integrated entry; historical roles separate |
| Tests actually run? | JUnit/commands/delivery checks | New versus historical and static versus runtime |
| Scientific approval exists? | Separate review decision | completed/checked does not imply approved |
| Unhelpful complexity? | Inheritance/entries/reports | Does a structure remove a real burden or move it? |

### 11.1 Six learning activities

1. **Read the diagrams and request.** After Chapters 1–2, locate Te, ne, nAr, L, betas and widths in the example. Explain where each acts.
2. **Assemble one process by hand.** Read `RateProcess` and matrix assembly; draw two states and one transition. Explain column conservation and why normalization is needed.
3. **Trace one emission path.** Follow `solve_population` to `radiance=column*a_values*energy/(4*pi)`. Explain fractions, volume density, column density and integrated radiance.
4. **Compare source and detector.** Read saved spectra and `simulate_general_spectrometer`. Distinguish intrinsic sigma, instrument FWHM, pixel width and noise.
5. **Explain compensation.** Compare joint and single-factor outputs, then read the two distance helpers. Explain why close fits do not ensure unique parameters.
6. **Check result identity.** Read a manifest and the JC recovery case, and run only launcher preflight. Explain invalid outer provenance versus valid-child reuse, and identify commands that create new calculations.

### 11.2 Source-reading order

[noninteger_node.py](../../src/arspectwin/simulate/noninteger_node.py) → [temperature_node.py](../../src/arspectwin/kinetics/temperature_node.py) → [system.py](../../src/arspectwin/kinetics/system.py) → [m2_population_spectrum.py](../../src/arspectwin/simulate/m2_population_spectrum.py) → [checked adapter](../../src/arspectwin/simulate/m2_population_spectrum_checked.py) → [general.py](../../src/arspectwin/instrument/general.py) → [run workflow](../../workflows/run_m2_noninteger_node.py) → [distance metrics](../../src/arspectwin/identifiability/deterministic_spectrum_distance.py) → [configured jobs](../../src/arspectwin/platform/m2_configured_jobs.py).

Read this chain before the 4340-line CLI. Do not start by reading every historical workflow alphabetically.

<a id="appendix"></a>
## Appendix A. Symbols and terminology

| Symbol / term | Meaning | Unit or caveat |
|---|---|---|
| Te | Maxwellian electron-temperature energy scale | eV; distinct from M1 excitation scale |
| E/N | Reduced electric field | Td; not solved to obtain EEDF in this node path |
| ne / nAr | Electron / model-neutral density | m⁻³; different quantities |
| sigma(E) / k / r | Cross section / binary coefficient / first-order rate | m² / m³·s⁻¹ / s⁻¹ |
| f / n / N | Fraction / volume density / column density | 1 / m⁻³ / m⁻² |
| A / beta | Spontaneous rate / specified escape factor | s⁻¹ / 1 |
| Iul / I_lambda | Integrated / spectral radiance | W·m⁻²·sr⁻¹ / additional m⁻¹ |
| sigma / gamma / FWHM | Gaussian standard deviation / Lorentz HWHM / full width | Sigma also denotes cross section; context matters |
| SSE / delta SSE | Squared residual sum / difference from stated baseline | counts² unweighted; dimensionless if variance-weighted |
| EEDF / CR / ILSF | Energy distribution / collisional-radiative / instrument spread | Input, kinetics and measurement layers |
| Schema / manifest | Data contract / execution inventory | Structure versus identity/execution |
| Source binding / hash | Source reference / byte digest | Not physical correctness or licensing |
| Frozen / replay | Preserved historical object / reproducibility operation | Distinguish verification from re-execution |
| Fixture / regression | Controlled test preparation / protection of earlier behaviour | Software testing concepts |
| ADR | Architecture decision record | Decision rationale in its historical context |
| Local optimum | Locally selected solution | No global or uniqueness guarantee |

## Appendix B. Evidence, versions and limits

New files are under `docs/project_structure_manual_20261029.*.md` and `docs/assets/project_structure_manual_20261029/`. Historical manuals, original plan/todo, physical source and frozen reports were not rewritten for this documentation task.

Key content identities: joint v0.1.1 `sha256:f0fd8b7273df087f68bfbe22ad7518c8204abf507f07c60b4f3d10e55e1f41b3`; gallery `sha256:e367473b994299e7ebc146ba03c4f25bb5addc3ce20325728d206b7e2732df43`. These canonical manifest content identities differ conceptually from the raw file SHA input.

New evidence: [plan](../assets/project_structure_manual_20261029/plan.md), [inspection script](../assets/project_structure_manual_20261029/inspect_project.py), [inventory](../assets/project_structure_manual_20261029/inventory.json), [artifact checks](../assets/project_structure_manual_20261029/artifact_checks.json), and [delivery checks](../assets/project_structure_manual_20261029/delivery_checks.json). Commands run from project root; scripts perform no new scientific solves and write only into this new evidence area.

If a Markdown reader lacks Mermaid support, these scalable vector exports provide the same diagrams without introducing additional model content:

| Figure | Standalone SVG |
|---|---|
| 1, overall map | [SVG](../assets/project_structure_manual_20261029/diagram-en-01.svg) |
| 2, state network | [SVG](../assets/project_structure_manual_20261029/diagram-en-02.svg) |
| 3, instrument chain | [SVG](../assets/project_structure_manual_20261029/diagram-en-03.svg) |
| 4, data flow | [SVG](../assets/project_structure_manual_20261029/diagram-en-04.svg) |
| 5, module dependencies | [SVG](../assets/project_structure_manual_20261029/diagram-en-05.svg) |
| 6, execution sequence | [SVG](../assets/project_structure_manual_20261029/diagram-en-06.svg) |
| 9, evidence and versions | [SVG](../assets/project_structure_manual_20261029/diagram-en-07.svg) |
| 10, progress route | [SVG](../assets/project_structure_manual_20261029/diagram-en-08.svg) |

Unconfirmed: current full-suite status, complete clean installation/migration, all live pages, interactive shutdown, applicability of all candidate physical inputs and universal parameter recoverability. This is a scoped inspection and learning manual, not a line-by-line security audit or new scientific certification.

## Appendix C. External references and historical documents

These official pages were read on 2026-10-29. They support the stated definitions; reading a page does not import its data:

1. [NIST Spectral Lines](https://physics.nist.gov/Pubs/AtSpec/node17.html): transition rates and thin homogeneous-source emission radiance.
2. [NIST Spectral Line Shapes](https://physics.nist.gov/Pubs/AtSpec/node20.html): physical broadening versus finite instrument resolution.
3. [BOLSIG+ official description](https://www.bolsig.laplace.univ-tlse.fr/): electron Boltzmann distribution/rate route, distinguished from prescribed Maxwellian assumptions.
4. [SciPy voigt_profile](https://docs.scipy.org/doc/scipy/reference/generated/scipy.special.voigt_profile.html): sigma, gamma and the mathematical definition. Online documentation version does not identify the local installed version.
5. [LXCat use/citation entry](https://us.lxcat.net/instructions/how_reference.php): retrieval timed out here. Saved local records supply the stated use boundary; no successful live terms verification is claimed.

The [earlier physics description](forward_physics_model.en.md) and [knowledge handbook](project_knowledge_handbook.en.md) remain useful but are dated 2026-09-22. Their stage descriptions do not supersede the current Maxwellian 139-process implementation. Historical text is preserved; the code/artifact references in this manual establish the current account.
