<!-- insert:model -->
### 1.2 Identify the question before choosing a software layer

Before reading code, state the question. To ask why the 751 nm line becomes stronger, inspect rates, donors and populations. To ask why two peaks merge, inspect widths and pixels. To ask why different parameters fit equally well, inspect the objective and profiles. To ask whether a result is reproducible, inspect requests and identities. A single fitted-spectrum plot cannot answer all four questions.

```mermaid
flowchart TD
  Q["What am I assessing?"] --> P["Physics: why emission occurs"]
  Q --> M["Measurement: how it is observed"]
  Q --> I["Inference: distinguish parameters"]
  Q --> E["Evidence: where results came from"]
  P --> K["Rates / populations / fluxes"]
  M --> D["Response / widths / pixels"]
  I --> S["SSE / compensation / profiles"]
  E --> H["Requests / hashes / logs"]
```

Extended Figure E1. Choose the code layer by question. Arrows indicate a reading route, not mutual proof of correctness.

**Exercise.** For any spectrum, first identify: radiance or counts on the vertical axis; dark subtraction; normalization or brightness fitting; fixed parameters; and the originating request. If any is unknown, inspect records before interpreting peak intensities.

### 1.3 What modularity should accomplish here

Modularity should make the effect of replacing one layer explicit. Changing response should preserve the same populations and integrated line radiances. Changing ne requires new populations rather than multiplying every pixel by a scalar. Despite many files, general utilities residing in feature modules and deep platform inheritance still couple responsibilities. Assess contracts and dependencies rather than the number of modules alone.

This manual describes interfaces through objects, constraints, outputs and failures. That is more informative than a function name: names may be historical, whereas caller-supplied units, assumptions and provenance establish what this invocation computes.

<!-- insert:rates -->
### 2.2.1 Why average sigma v rather than cross section alone?

Cross section sigma is an effective collision area; speed v determines the volume swept per unit time. Their product has units volume/time, and multiplying by electron density gives a frequency for one target. Substituting an average cross section for k omits both speed and distribution weighting.

Substituting the Maxwellian energy distribution gives

$$k(T_e)=\frac{2}{\sqrt{\pi}}\sqrt{\frac{2e}{m_e}}T_e^{-3/2}\int_{E_{\rm th}}^\infty \sigma(E)E e^{-E/T_e}\,dE.$$

The kernel follows from sigma×sqrt(E)×sqrt(E), not an additional empirical fit. It also shows that a near-threshold interval matters through both sigma(E) and E exp(−E/Te), not its cross-section peak alone.

```mermaid
flowchart LR
  A["Energy E and cross section sigma"] --> B["State / unit / threshold checks"]
  B --> C["Explicit onset policy"] --> D["Integrate sigma v P by interval"]
  D --> F["Save k and quadrature diagnostics"]
  B --> G["Missing threshold interval: reject total"]
  F --> H["Detailed-balance reverse rate"] --> J["ne k enters matrix"]
```

Extended Figure E2. Cross section to first-order rate. The rejection branch follows implementation; interpolation or zero-padding must not bypass it.

**Energy interpolation differs from temperature interpolation.** Quadrature interpolates within a represented sigma(E) table. The configured noninteger entry still requires exact saved Te coefficients. That interpolation does not authorize automatic 2.6 eV spectra. A new Te requires controlled rate preparation with provenance.

**Errors have separate layers.** Quadrature error measures integration of a specified interpolant; sampling/interpolation error concerns representation of the actual cross section; data uncertainty concerns the underlying calculation/measurement; model error includes suitability of Maxwellian electrons. A small first term does not remove the others.

<!-- insert:matrix -->
### 2.5.1 Understand the 15-state matrix through a two-state example

This is a teaching model, **not a new scientific reduction of argon to two states**. Let 0→1 have positive first-order rate a and 1→0 have b. Then

$$M=\begin{pmatrix}-a&b\\a&-b\end{pmatrix},\qquad -af_0+bf_1=0,\qquad f_0+f_1=1.$$

Thus

$$f_0=\frac{b}{a+b},\qquad f_1=\frac{a}{a+b}.$$

With a=2 s⁻¹ and b=3 s⁻¹, f₀=0.6 and f₁=0.4. The first row gives −2×0.6+3×0.4=0; each column also sums to zero. This distinguishes flux balance from normalization.

```mermaid
flowchart LR
  A["State 0: f0"] -->|"a = 2 per second"| B["State 1: f1"]
  B -->|"b = 3 per second"| A
  A --- C["Column 0: minus a / plus a"]
  B --- D["Column 1: plus b / minus b"]
```

Extended Figure E3. A process changes its donor's column, not an arbitrary symmetric location. These a and b values are pedagogical, not actual rate averages.

The 15-state system applies the same rule to more edges. Multiple processes may share i→j and accumulate in one matrix element, while remaining separate in the process table for attribution. One matrix element or one line cannot reconstruct all mechanisms feeding an upper state.

### 2.5.2 Small residuals do not imply unique parameters

Multiplying both a and b by the same positive number leaves the two-state fractions unchanged: steady state constrains their ratio. This explains why a solved equation and unique inferred parameters are different questions. It does not prove the same exact symmetry in the 139-process model, which also contains fixed A values and other branches. Actual contrasts and profiles are needed.

Scaling all rates would change the relaxation timescale in this teaching system. The current primary entry solves steady state, not time evolution. Computational runtime and matrix condition number are not plasma relaxation times.

<!-- insert:units -->
### 2.7.1 Track units through the computation

```mermaid
flowchart LR
  F["f_u: dimensionless"] --> N["Times nAr: per cubic metre"]
  N --> C["Times L: per square metre"]
  C --> R["Times A and photon energy / 4pi"]
  R --> I["Integrated line radiance"] --> S["Normalized profile: per metre density"]
  S --> P["Response / spread / pixel integral"] --> K["Exposure and conversion: counts"]
```

Extended Figure E4. Frequent mistakes occur at volume-to-column conversion and spectral-density-to-pixel integration. Apply nAr and L once. Pixel integration already includes wavelength width; do not multiply pixel width again.

For a uniform source Nu=nAr L fu has units m⁻². Nu A deltaE is emitted power per area, and division by 4pi gives radiance per solid angle. The normalized profile V has units m⁻¹, distributing area into spectral density whose integral returns the area.

Changing spectral-density display from per metre to per nanometre multiplies the vertical value by 10⁻⁹ and the wavelength coordinate by 10⁹, preserving area. Relabelling metres as nanometres without conversion introduces a billionfold error. Internal wavelengths are metres; display functions often multiply by 10⁹. Inspect both coordinate and density units.

**Area versus height.** Equal radiance spread over a broader profile has a smaller peak but the same total area. Real finite source windows, kernel support and detector bounds can lose energy. The detector sum therefore need not equal full-source area in every configuration.

<!-- insert:sampling -->
### 2.8.1 Three widths and two grids

```mermaid
flowchart TD
  A["Atomic centre and area"] --> B["Intrinsic width: sigma / gamma"]
  B --> C["Fine source grid: 0.002 nm"]
  C --> D["Instrument FWHM: 0.1 nm"]
  D --> E["Pixel edges: about 0.05493 nm"]
  E --> F["8192 integrated pixel values"]
```

Extended Figure E5. Source spacing is numerical representation, instrument FWHM describes spreading, and pixel width controls sampling. They interact but are different quantities.

For a Gaussian, FWHM=2sqrt(2ln2)sigma. Intrinsic sigma=0.02 nm gives FWHM≈0.0470964 nm. On an infinite continuous grid, with both profiles Gaussian and pixel integration omitted, their convolution has FWHM≈sqrt(0.0470964²+0.1²)=0.1105354 nm. Pixel width is 450/8192≈0.05493164 nm.

These are teaching calculations from existing configuration, not fitted widths of the saved discrete peak. Approximately two pixels do not certify instrument resolving power. Assess source spacing, pixel phase, integration and existing grid checks rather than a pixel-count rule alone.

![Saved source, detector, branches and populations](../reports/m2_te2p5_forward_20261025_v0.1.1/te2p5.png)

Extended Figure E6. Saved Te=2.5 eV baseline, ne=10¹⁶ m⁻³, beta=(0.01,0.1), both onset policies. Read source spectral density, expected detector counts, branch-area fractions and population fractions in that order. Source display is per nm while the array is per metre. Population y is logarithmic; connected state order is not an energy axis. This baseline differs from Chapter 5's joint ne/beta, so peak differences are not solely plotting effects.

### 2.8.2 Expectation, one noisy sample and repeat observations

The expectation mu describes the average tendency of repeated identical observations; one noise draw is a random realization. Poisson variance depends on the mean and read noise adds another component, often increasing relative fluctuations of weak lines. Although sampling components exist, the current configured entry passes no rng and saves deterministic expectations.

Ideal unsaturated signal scales with exposure t. Read noise, quantization, saturation, masks and usable-pixel selection need not scale in the same way. Joint short/long observations therefore differ from simply multiplying a short observation. Read exposure studies under their respective contracts.

<!-- insert:data -->
### 3.2.1 Exact-coordinate reuse versus visually similar results

```mermaid
flowchart TD
  A["Result proposed for reuse"] --> B{"Same Te / ne / beta / policy?"}
  B -->|"No"| C["Not the same physical condition"]
  B -->|"Yes"| D{"Same instrument / state order?"}
  D -->|"No"| E["Separate contracts or map explicitly"]
  D -->|"Yes"| F{"Manifest / outputs / sources valid?"}
  F -->|"No"| G["Retain discrepancy and investigate"]
  F -->|"Yes"| H["Register explicit reuse"]
```

Extended Figure E7. Equal 8192-pixel lengths can conceal different boundaries. Equal policy names can still reference different source versions. Shape similarity does not establish identity.

**Two digests.** Raw-file SHA-256 hashes bytes, so line endings or serialization order may change it. Manifest content identity generally hashes canonicalized content while excluding the identity field itself. The preimages differ; these are not interchangeable simply because both use SHA. Read the exact `digest` contract.

**A source binding is not a backup.** Recording a path and hash does not copy the source into an artifact. Missing migrated paths still obstruct replay. Storage loss, licensing and archiving matter. Use established migration handling rather than relaxing checks.

<!-- insert:contracts -->
### 4.1.1 Connecting the main interface objects

```mermaid
flowchart LR
  A["NonintegerNodeConfig: coordinates"] --> B["TemperatureRateSelection: exact rates"]
  B --> C["RateSystem: M / source / state_ids"]
  C --> D["PopulationSolution: values and diagnostics"]
  D --> F["PopulationSpectrumResult: source / lines / observation"]
  E["PopulationSpectrumRequest: emission and instrument assumptions"] --> F
```

Extended Figure E8. Main Python contracts. `PopulationSpectrumRequest` is not computed from populations; it supplies independent assumptions to the spectrum adapter together with the solution. Arrows show the reading/data connection through that adapter.

| Object | Main members | Inspection point |
|---|---|---|
| `NonintegerNodeConfig` | Te, ne, two betas, onset, schema | User coordinates, not arbitrary instrument settings |
| `TemperatureRateSelection` | Exact Te, policy, ground/stepwise/mixing | Both 14/34/6 counts and state mapping |
| `RateSystem` | state_ids, matrix_s, source_m3_s | Index order as well as shape |
| `PopulationSolution` | population_m3, residual, rank, condition_number | Fractions in this call; diagnostics are not physical confidence |
| `PopulationSpectrumRequest` | nAr, L, source grid, widths, instrument | Parent assumptions, not uniquely derived from ne |
| `PopulationSpectrumResult` | Lines, photon energies, source, observation, diagnostics | Source/pixel and expected/electronics quantities |

**Three Python reading aids.** Pydantic validates external dictionaries; dataclasses organize internal results; NumPy arrays carry numerical operations. `frozen=True` restricts attribute reassignment but does not necessarily stop in-place array mutation. Correct shape does not guarantee correct state order. Both deserve separate inspection.

`Path` represents a location, `read_json` reads content, `pin` records identity, `model_validate` checks a contract, and `solve_population` computes populations. Distinguishing these actions makes workflow control much easier to read.

<!-- insert:queue -->
### 4.3.1 Web-job lifecycle

```mermaid
stateDiagram-v2
  [*] --> queued: Admit and save configuration
  queued --> running: One worker executes
  running --> completed: Outputs and sources verified
  running --> failed: Execution or verification error
  completed --> [*]: Registered results available
  failed --> [*]: Error record retained
```

Extended Figure E9. State names match saved job records. Pre-admission failure does not create a completed job. Busy/closed queues reject submission. Nonexistent automatic retry or cancellation states are not added.

Three concurrency concepts differ: HTTP can handle different read requests; source checking can inspect files in parallel; the scientific queue still has one worker. A thread pool does not imply concurrent batches of CR jobs. One-job operation limits contention but is not a durable scheduling system.

Web jobs invoke the existing workflow in a child process, sharing the same scientific entry as the command line. The parent stores config, request digest and job state; the child stores scientific results and manifest. Successful execution alone is insufficient: output inventory, sources and submitted coordinates are checked before completion. Failures are retained without retry, and restarts do not automatically reimport old jobs.

**Why locks matter.** Locks coordinate submission, updates and shutdown. Writing an HTTP response does not establish that the handler lock has been released. Historical W4 tests misread that interval. Debug concurrent behaviour using actual event order, not only frontend receipt time.

<!-- insert:line -->
### 5.3.1 Connecting actual numbers for the 751.4652 nm branch

This uses the saved joint condition without a new CR solve or forward. Full extraction and arithmetic are in [learning_values.json](assets/project_structure_manual_expanded_20261029/learning_values.json).

| Item | Saved value |
|---|---:|
| Transition ID | `ar-i-transition-0c28293ac979` |
| Upper ID | `ar-i-level-cb6d4c21a2b3` |
| Lower ID, 1s4 | `ar-i-level-f4ac4537279e` |
| Upper / lower energy | 13.2730381 / 11.62359272 eV |
| Gap | 1.64944538 eV |
| A | 4.0×10⁷ s⁻¹ |
| Upper fraction fu | 1.7529608672×10⁻⁹ |
| nAr L fu | 1.7529608672×10¹⁰ m⁻² |
| Reconstructed line radiance | 0.0147458795110 W m⁻² sr⁻¹ |

Substituting nAr=10²¹, L=0.01, fu, A and deltaE into Chapter 2 reproduces `lines.csv`. Reconstruction is algebraic inspection of one saved branch, not a new population calculation or new human approval of the atomic A value.

The saved network feeds this upper state as follows. Flow is r times donor fraction in s⁻¹ for the normalized system:

| Donor | r / s⁻¹ | Donor fraction | Flow / s⁻¹ | Share of modelled inflow |
|---|---:|---:|---:|---:|
| Ground | 0.0692274 | 0.9999707744 | 0.06922538 | 98.71455% |
| 1s5 | 31.5304 | 2.6387279×10⁻⁵ | 0.0008320013 | 1.18642% |
| 1s3 | 24.3308 | 2.5233398×10⁻⁶ | 0.0000613950 | 0.08755% |
| 1s2 | 825.4971 | 9.7509056×10⁻⁹ | 0.0000080493 | 0.01148% |

The final donor has the largest r but smallest inflow because its fraction is tiny. Rates, A values or peaks alone cannot establish mechanism importance. Shares divide by the included network's total inflow. The omitted 1s4-to-this-upper-state channel remains missing, not exactly zero. This table describes this joint coordinate, not every baseline or temperature.

<!-- insert:distance -->
### 6.1.1 Two pixels distinguish brightness from shape

Take pedagogical dark-subtracted y=(1,2), not a measured or production observation. If x=(2,4), signal ratio is 2, fixed relative L2 is 1, normalized-shape distance is 0, and brightness a=0.5 gives zero SSE. Raw amplitude differs substantially despite identical shape.

For x=(2,1), sums match so B=1, but fixed SSE=2 and relative L2=sqrt(2/5)≈0.63246. Free a=0.8 leaves SSE=1.8: a scalar cannot repair the shape. Sum normalization and least-squares brightness profiling are different operations.

```mermaid
flowchart TD
  A["Same query and candidate"] --> B["Retain absolute brightness"]
  A --> C["Normalize each sum"]
  A --> D["Profile brightness by least squares"]
  B --> E["Amplitude and shape contribute"]
  C --> F["Compare unit-sum shapes"]
  D --> G["Minimum residual under specified weights"]
```

Extended Figure E10. Name each path. Weighted fitting depends on v and headroom can cap a. Not every normalized error is the same metric.

Signed residuals show where a candidate is high or low. Squaring removes sign to produce SSE. Use the curve to locate error and SSE to accumulate it. The smallest full-spectrum SSE need not win in each band.

<!-- insert:profiles -->
### 6.2.1 Reading temperature contrasts, profiles and conditional controls

![Five-temperature fixed/free brightness comparison](../reports/m2_te2p5_holdout_20261026_v0.1.0/distances.png)

Extended Figure E11. Query truth is Te=2.5 eV; x contains finite candidates 1/2/3/4/5 eV and y is relative residual on a log scale. Rows separate line and pixel domains; columns separate policies. Fixed/profiled treat brightness differently. Lines guide reading, not a computed continuous-Te response. Identify the candidate set before its lowest point; do not interpolate the drawn valley into an estimate.

![Local profiles of original weighted SSE](../reports/m2_parameter_profiles_20261024_v0.1.0/residual-heldout-10.png)

Extended Figure E12. Saved heldout-10 profiles fix log ne, log beta4 and log beta2 by column, locally optimizing the others from finite starts. Four rows separate mean/noisy and joint/single exposure; selected Te is in each title and need not match across rows. The log y axis is original weighted SSE. Noisy rows can span a very narrow range: visually steep does not guarantee a large absolute difference. Dotted/dashed references are saved comparisons/truth coordinates, not confidence limits.

![Parameter compensation along the profiles](../reports/m2_parameter_profiles_20261024_v0.1.0/compensation-heldout-10.png)

Extended Figure E13. Companion to the SSE profiles. The x parameter is fixed and y shows other coordinates adjusting. Some density panels use log10(ne/10¹⁶), betas use log10beta; read legends first. Kinks/boundaries can reflect constraints or switching local solutions, not a plasma phase transition. Pair this with SSE: large parameter changes at similar scores demonstrate compensation under those conditions.

![Free versus ideal known-beta density controls](../reports/m2_fixed_beta_control_20261024_v0.1.0/density-control-heldout-10.png)

Extended Figure E14. Betas adjust on the left; truth betas supply ideal extra information on the right. Each y subtracts its own sampled minimum, and linear scales differ between panels. Plot heights across columns do not establish absolute fit superiority; inspect scientific-notation scales. With noise, even known betas need not place the minimum at true density, especially if selected fixed Te is wrong. The result shows information changing the profile, not guaranteed accurate retrieval from known beta.

```mermaid
flowchart LR
  A["Read fixed Te / exposure / policy"] --> B["Original SSE: actual difference"]
  B --> C["Subtract stated minimum"]
  C --> D["Inspect compensation and bounds"]
  D --> E["Finite-domain distinguishability"]
  E --> F["No automatic confidence or uniqueness"]
```

Extended Figure E15. Without a justified statistical model and global-search conditions, an arbitrary delta-SSE value cannot become a confidence interval.

<!-- insert:windows -->
### 6.5 Avoiding skipped steps from pixels to mechanisms

![Window contributions to neighbouring-temperature ranking](../reports/m2_feature_windows_20261028_v0.1.0/ranking-contributions.png)

Extended Figure E16. Horizontal values are SSE(2.25)−SSE(2.75): positive favours 2.75, negative 2.25. Fixed/free brightness occupy columns and policies rows. Panel scales differ. Under free brightness the 811 and 750 windows push in opposing directions; their sum plus the complement determines ranking. `other` includes all remaining pixels and cannot be discarded because it lacks a line label.

The interpretation chain is: residuals locate observed differences; window SSE quantifies scoring contribution; line propagation/attribution associates branches; upper-state budgets describe present supply; controlled rate changes followed by new steady-state solutions investigate interventions. Each step asks a different question. A large 811 contribution does not by itself identify an erroneous cross section.

### 6.6 Sensitivity, identifiability and accuracy

- **Sensitivity:** whether output changes as a parameter varies. The change may be mostly amplitude removable by free brightness.
- **Identifiability:** whether parameter combinations can be distinguished, accounting for compensation, noise, domains and constraints.
- **Accuracy:** agreement of outputs or recovered parameters with independent truth, whose origin and evaluation conditions must be specified.

A sensitive parameter can remain unrecoverable independently because another compensates. An imperfect model can also recover its own synthetic parameters well. Sensitivity curves, synthetic recovery and measured accuracy are separate evidence.

<!-- insert:operation -->
### 7.3.1 First independent operation

| Order | Action | Expected observation | First check if different |
|---|---|---|---|
| 1 | Open saved figure/request | Existing result identified | Path/version |
| 2 | Run CheckOnly | planned_only; no scientific job | Interpreter/compatibility manifest |
| 3 | Start recommended entry when needed | Actual service address printed | Session state; do not take unknown ports |
| 4 | Read a saved node | Coordinates/pixels/provenance agree | Old entry versus current routes |
| 5 | Save new config and submit once | Request saved; queued then running | Bounds/busy protection |
| 6 | Read completed result | Matching request, diagnostics, 11 downloads | Log/manifest/sources |
| 7 | Stop normally | Owned session closes; records remain | Active jobs/locks |

This is a learning route, not a claim that steps 3–7 were rerun for expansion. Reading saved results usually needs no recalculation. Before a new run, choose an independent directory and state the changed parameter and question it tests.

<!-- insert:tests -->
### 8.2.1 Why test counts alone are insufficient

```mermaid
flowchart BT
  A["Function mathematics and rejection tests"] --> B["Module composition and real contracts"]
  B --> C["HTTP / browser / shutdown"]
  D["Independent matrix and formulas"] --> B
  E["Source applicability and human decisions"] --> F["Scope of scientific conclusions"]
  C --> G["Verified software behaviour"]
  G --> F
```

Extended Figure E17. Software evidence and physical applicability jointly support specific conclusions. A function test cannot certify the complete model's domain.

A useful test catches a plausible error: swapping donor and destination columns should fail conservation/reconstruction; multiplying dark by fitted brightness should fail a nonzero-dark distance case; changing source bytes should cause admission rejection. Comparing a function's output with itself offers weak independent evidence.

For debugging, fix input identity, entry point, environment and full error first. Reproduce minimally, then classify data, numerical, concurrency or interface causes. Do not respond to unexpected results by changing optimizer, relaxing tolerances or rerunning all history. For documentation, links, equations, diagrams and preservation are appropriate checks. Expensive physical/full-suite reruns rarely determine whether an explanation is accurate.

<!-- insert:management -->
### 9.1 Assessing the evidence behind one result

```mermaid
flowchart TD
  A["A figure or CSV"] --> B["Matching request and manifest"]
  B --> C["Execution status and error"] --> D["Complete outputs and source identities"]
  D --> E["Numerical and independent checks"] --> F["Applicability and human review"]
  F --> G["Specific defensible statement"]
```

Extended Figure E18. Each step can add evidence or reveal a limit. File counts cannot replace the chain from artifact to conclusion.

When reading, fill in: “Under [coordinates/policy/instrument], using [sources/model scope], [calculation] was performed, [checks] passed, [observation] followed, and [extrapolation] remains unsupported.” If a field cannot be filled, consult its record rather than writing a generic verified label.

### 9.2 Complexity to retain or reduce

| Retain | Why | Contraction opportunity |
|---|---|---|
| Original sources, units and stable IDs | Establish physical comparability | Avoid repeated manual copies of one explanation |
| Request snapshots/failures | Establish actual execution | One current navigation for historical versions |
| Fresh outputs/overwrite rejection | Protect scientific evidence | No new runtime layer for each figure |
| Risk-appropriate rejection/recovery tests | Prevent silent invalid results | Do not repeat tests merely to increase count |
| Matching bilingual contracts/conclusions | Consistent collaboration | Share structures and numeric sources |

Simplification should reduce the objects and operations that users must understand, not merely split one file into several that must be read together. Expansion here adds learning material, not product functionality.

<!-- insert:learning -->
### 11.2 Four readings from user to maintainer

```mermaid
flowchart LR
  A["First: diagrams and questions"] --> B["Second: equations and units"]
  B --> C["Third: objects and calls"]
  C --> D["Fourth: evidence and failures"]
  D --> E["Explain / operate / inspect"]
```

Extended Figure E19. This is a learning sequence, not a day-by-day duration promise. Use one example each time rather than every historical directory.

| Reading | Material | Action | Understanding gained |
|---|---|---|---|
| 1 | Overall map, E1, saved spectra | Write each vertical-axis unit | What the project outputs |
| 2 | Rate integral, two-state matrix, 751 example | Calculate a column and radiance | Where numbers come from |
| 3 | Object contracts, run workflow, job states | Trace one field through input/output | How to read/change a bounded implementation |
| 4 | Profiles, errors, reuse/recovery | Judge a proposed parent artifact | Evidence limits and maintenance |

You should then explain why Te differs from excitation temperature; why rates need donor populations; why close normalized spectra do not imply equal parameters; why a correct hash can accompany unsuitable data; and why a passing test does not validate the complete platform or physical model.

If a question remains unclear, return to its diagram and example rather than first learning all Python syntax or reading every script. The shortest source chain follows below.
