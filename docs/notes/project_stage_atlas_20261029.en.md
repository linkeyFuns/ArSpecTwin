# ArSpecTwin: Stage Outcomes and Detailed Illustrated Project Manual

**Third edition · 2026-10-29 · Asia/Shanghai · Stage atlas + complete technical manual**

[中文](project_stage_atlas_20261029.zh.md) · [Previous expanded edition](project_structure_manual_expanded_20261029.en.md) · [Source inspection](../assets/project_stage_atlas_20261029/source_checks.json) · [Delivery checks](../assets/project_stage_atlas_20261029/delivery_checks.json)

This edition first explains what each stage achieved, its evidence and its handoff, then retains the complete physical/software/learning manual. It is more than a redrawn execution log. Fourteen capability milestones organize the account. Engineering, observation interfaces and source review overlap: **these are not14disjoint calendar periods, and14/14does not mean overall project completion**.

The annual plan uses M1–M12for months; M0/M1/M2are physical models; R01–R14are reading identifiers. Planned versions and annual milestones remain targets rather than acceptance inferred from names or file existence. No new scientific batches, fits, neural training, project services or quality gates are introduced.

## How to read this edition

1. Read the PartI map/table to locate the research mainline.
2. FollowR01–R14for goals, methods, outcomes, evidence, meaning, limitations and handoffs.
3. Use [PartII](#technical-manual) for equations, units, objects and operation; it retains the previous expanded technical account.
4. Use the [historical heading index](../assets/project_stage_atlas_20261029/history_index.csv) for execution detail. It preserves168original progress headings with their order/line numbers. A heading is not an independent experiment; repeated summaries do not add samples.

Stage references, implementation locations and saved figures were checked for existence and byte identity, with representative documents/values read. Eligibility for the first132-rowM1model, M2refinement80/40/31and the joint summary were additionally read from original artifacts. **All ancestry and historical tests were not rerun.** Blue indicates implementation or saved records, amber conditional limits and grey future work, not human physical approval.

<a id="stage-overview"></a>
## Part I. Stage-outcome atlas

### A. How capabilities accumulate

```mermaid
flowchart TB
  F["R01-R04: contracts / radiation / instrument / data"] --> M["R05-R06: M1 fits and learning baselines"]
  F --> C["R08-R09: CR software to sourced model"]
  C --> I["R10: fiveTe library and profiles"]
  I --> D["R11: local nodes and mechanisms"]
  D --> J["R14: usable platform and joint conditions"]
  E["R07: observation and review interfaces"] -.-> I
  S["R12: coverage and candidate isolation"] --> D
  Q["R13: engineering / migration / recovery"] --> F
  Q --> J
  J -.-> N["Existing next: matched clipped_table joint"]
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  classDef partial fill:#fff3df,stroke:#946928,color:#453315;
  classDef planned fill:#f2f2f2,stroke:#6b7280,color:#333;
  class F,M,C,I,D,J,Q done;
  class E,S partial;
  class N planned;
```

Stage Figure G1. Capability dependencies/handoffs, not dates inferred from arrows. R13supports multiple stages. R07interfaces do not establish completed measured evaluation.

### B. Stage table and navigation

| Stage | Outcome theme | Current state |
|---|---|---|
| [R01](#r01) | Research scope, package foundation and data contracts | Contracts/infrastructure implemented; formal code baseline incomplete |
| [R02](#r02) | Atomic radiation and M0/M1 intrinsic spectra | Radiation/M1 reference implemented with limited physical interpretation |
| [R03](#r03) | Generic instrument, detector counts and numerical propagation | Generic measurement chain implemented; device calibration remains separate |
| [R04](#r04) | Batch design, datasets and learning inputs | Synthetic contracts/cohort intake exist; measured dataset completion not established |
| [R05](#r05) | M1 physical fitting, instrument mismatch and identifiability | Controlled M1 studies completed; no extrapolation to measured M2 accuracy |
| [R06](#r06) | Learning baselines, frozen prediction and same-observation comparisons | Learning/prediction/replay paths implemented; generalization bounded |
| [R07](#r07) | Observation, calibration and human-review interfaces | Interfaces/review boundaries implemented; measured evaluation not claimed complete |
| [R08](#r08) | M2 topology, external rates and synthetic software ablations | CR framework/synthetic checks exist; external execution/formal admission separate |
| [R09](#r09) | Sourced Maxwellian rates and the139-process model | Sourced conditional research chain connected; not complete discharge closure |
| [R10](#r10) | Five-temperature library, finite retrieval and parameter profiles | Finite-library/local diagnostics completed; global recovery unestablished |
| [R11](#r11) | Noninteger temperatures, residuals and mechanism interventions | Finite-node/mechanism studies exist with stated conditional scope |
| [R12](#r12) | Physical coverage, missing-channel candidates and source review | Coverage/isolation decisions explicit; candidate gaps remain open |
| [R13](#r13) | Engineering, migration and evidence-recovery support track | Selected fixes completed; current comprehensive acceptance/version baseline absent |
| [R14](#r14) | Usable platform, single factors and joint-condition consolidation | Usable chain/zero_onset joint complete; matched-policy joint pending |

<a id="r01"></a>
## R01 · Research scope, package foundation and data contracts

**Current state：Contracts/infrastructure implemented; formal code baseline incomplete

**Question addressed.** Define inputs, outputs and research scope before combining physical quantities and sources. The outcome is a shared contract for later modules, not completed temperature diagnosis.

```mermaid
flowchart TB
  A["Scope and units"]
  B["Schemas / stable IDs / sources"]
  C["Package and check configuration"]
  D["Shared contracts for later chains"]
  A --> B --> C --> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D done;
```

Stage Figure R01：The package, schemas, configuration and decision records support multiple later chains. New inputs can be checked for fields, units, states and provenance rather than interpreted differently by each workflow.

**Construction.** Use a src package, strict Pydantic models, unit-bearing configuration, stable atomic IDs, provenance/rights fields and pytest/Ruff/mypy/CI declarations. The original plan separately uses M0/M1/M2 for physical models and M1–M12 for months; R identifiers avoid that ambiguity.

**Research meaning.** Making implicit assumptions inspectable is the start of reproducibility. Contract validation establishes structural constraints, not the physical correctness of values or sources.

**Limits.** The package remains0.1.0 with no Git commit baseline. A CI file is not evidence of a current complete CI pass. Planned future versions are targets, not release history.

**Handoff.** Supplies common contracts toR02–R14. A reviewable version baseline remains separate; document versions cannot replace Git history.

**Implementation or guide.** [src/arspectwin/schemas.py](../../src/arspectwin/schemas.py)

**Evidence entries.** [ArSpecTwin_Codex编程实施规划.md](../history/ArSpecTwin_Codex编程实施规划.md) · [pyproject.toml](../../pyproject.toml) · [src/arspectwin/schemas.py](../../src/arspectwin/schemas.py) · [.github/workflows/ci.yml](../../.github/workflows/ci.yml)

These point to implementations/historical records; their science/tests were not individually rerun here.


<a id="r02"></a>
## R02 · Atomic radiation and M0/M1 intrinsic spectra

**Current state：Radiation/M1 reference implemented with limited physical interpretation

**Question addressed.** Establish the numerical path from upper-state populations to lines before modelling population production, separating radiation/instrument errors from kinetics.

```mermaid
flowchart TB
  A["Levels / A / supplied columns"]
  B["M0 or M1 population allocation"]
  C["Line radiance and Voigt"]
  D["Inspectable spectrum and integrals"]
  A --> B --> C --> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D done;
```

Stage Figure R02：Implemented column-to-radiance conversion, finite-set populations, intrinsic profiles, shared-upper-state branches and pixel integration provide controlled references for areas, units, widths, selection and noise.

**Construction.** M0 supplies upper-state columns; M1 allocates columns by effective Boltzmann weights over distinct selected upper states. A values and photon energy determine integrated radiance, then normalized Voigt profiles and pixel integration follow. The early example selects12 ArI lines and does not treat NIST relative intensity as device prediction.

**Research meaning.** It predicts light for specified emitters without establishing actual discharge populations. M2 later changes population generation while retaining radiation/measurement concepts.

**Limits.** M1 excitation scale is not electron temperature, and selected-upper-state column is not total argon column. Current M2 has29 branches;12 is not the universal project line count.

**Handoff.** Provides interpretable sources forR03/R05 and unit/profile references forR09 CR emission.

**Implementation or guide.** [src/arspectwin/spectra/atomic.py](../../src/arspectwin/spectra/atomic.py)

**Evidence entries.** [src/arspectwin/spectra/lines.py](../../src/arspectwin/spectra/lines.py) · [src/arspectwin/spectra/atomic.py](../../src/arspectwin/spectra/atomic.py) · [docs/forward_physics_model.en.md](forward_physics_model.en.md) · [docs/project_stage_report_2026-10-01.en.md](project_stage_report_2026-10-01.en.md)

These point to implementations/historical records; their science/tests were not individually rerun here.


<a id="r03"></a>
## R03 · Generic instrument, detector counts and numerical propagation

**Current state：Generic measurement chain implemented; device calibration remains separate

**Question addressed.** Convert emission to spectrometer pixels and distinguish intrinsic width, instrument spreading, sampling and electronics.

```mermaid
flowchart TB
  A["Source and instrument contract"]
  B["Response / ILSF / integration"]
  C["Exposure / noise / electronics"]
  D["Separate expected and sampled counts"]
  A --> B --> C --> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D done;
```

Stage Figure R03：Implemented expectations/electronics, throughput accounting and sampling/resolution comparisons. Current representative M2 uses650–1100nm/8192pixels; a200–1100nm generic geometry also exists.

**Construction.** Apply response, wavelength-dependent ILSF, edge integration, exposure/conversion and dark in order; support noise, full well, ADC, nonlinearity and masks. Restricted analytic/linewise backends use CPU references and domain checks; speed does not expand applicability.

**Research meaning.** One emission can have different peaks/distinguishability under different instruments, allowing later inference to model measurement effects explicitly.

**Limits.** Generic response/conversion are assumptions, not device calibration. No-rng expectations are not random draws; expected and ADC counts differ. Geometry does not establish complete species/line coverage.

**Handoff.** Supplies repeatable observations with exposure/mask identities toR04 data andR05/R06 inference.

**Implementation or guide.** [src/arspectwin/instrument/general.py](../../src/arspectwin/instrument/general.py)

**Evidence entries.** [src/arspectwin/instrument/general.py](../../src/arspectwin/instrument/general.py) · [src/arspectwin/instrument/throughput.py](../../src/arspectwin/instrument/throughput.py) · [docs/pixel_integration_local_quadrature.en.md](pixel_integration_local_quadrature.en.md) · [docs/m1_instrument_profiles.en.md](../m1/m1_instrument_profiles.en.md)

These point to implementations/historical records; their science/tests were not individually rerun here.


<a id="r04"></a>
## R04 · Batch design, datasets and learning inputs

**Current state：Synthetic contracts/cohort intake exist; measured dataset completion not established

**Question addressed.** Move from individual spectra to auditable datasets without losing seeds, physical groups, truth or failures.

```mermaid
flowchart TB
  A["Domains and deterministic seeds"]
  B["Batch / QC / retained failures"]
  C["Counts / masks / truth / groups"]
  D["Frozen learning/evaluation input"]
  A --> B --> C --> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D done;
```

Stage Figure R04：The first M1 learning baseline used132 records and804candidate pixels:75train,12validation,12test and33excluded ideal references. These describe one historical cohort, not all project samples. Later cohorts and incremental intake exist.

**Construction.** Use domains/batch contracts, deterministic child seeds, per-caseQC and retained failures; connect counts, masks, exposure, truth and physical groups. Native-grid, common-band and local-line features later support instruments without arbitrary resampling disguising differences.

**Research meaning.** Eligibility and grouping make scores interpretable. Repeated exposures are not independent conditions; partitions must not change silently after test inspection.

**Limits.** Files/rows do not count independent experiments. Generator truth is not automatically a measured label; planned full-dataset sizes are not achieved counts.

**Handoff.** Provides frozen groups/features toR06 and matched observations forR05 physical recovery.

**Implementation or guide.** [src/arspectwin/datasets/m1_learning.py](../../src/arspectwin/datasets/m1_learning.py)

**Evidence entries.** [src/arspectwin/simulate/batch.py](../../src/arspectwin/simulate/batch.py) · [docs/m1_learning_dataset.en.md](../m1/m1_learning_dataset.en.md) · [docs/m1_joint_learning_dataset.en.md](../m1/m1_joint_learning_dataset.en.md) · [docs/m1_ridge_baseline.en.md](../m1/m1_ridge_baseline.en.md)

These point to implementations/historical records; their science/tests were not individually rerun here.


<a id="r05"></a>
## R05 · M1 physical fitting, instrument mismatch and identifiability

**Current state：Controlled M1 studies completed; no extrapolation to measured M2 accuracy

**Question addressed.** Understand parameter recovery within controlled M1 simulations, separating noise, response bias, background and width compensation.

```mermaid
flowchart TB
  A["Matched saved observations"]
  B["Multistart fits and controls"]
  C["Response / width / background tradeoffs"]
  D["Success and failure boundaries"]
  A --> B --> C --> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D done;
```

Stage Figure R05：Steps138–142 saved five studies. Step144 completed three centres×two precisions plus an unconstrained reference on the same48noisy observations:336fits,48new and288reused. Centre bias and precision effects can be distinguished.

**Construction.** Use bounded/multistart fitting, weights, response constraints, local Jacobian/SVD and finite paths. Compare known/joint widths, exposures, and response-centre/precision choices using matched saved observations to isolate factors.

**Research meaning.** Fit behaviour becomes attributable rather than a single optimal temperature. A strong constraint at a wrong centre can consistently bias estimates; smaller formal error need not improve accuracy.

**Limits.** Results concern M1 effective parameters/simulated instruments, not measured M2 electron-temperature accuracy.336fits are not336experiments, and finite noise/local geometry do not certify population confidence.

**Handoff.** Provides physical comparisons forR06 and methodological lessons forR10 M2 compensation.

**Implementation or guide.** [src/arspectwin/infer/m1_response_factorial_completion.py](../../src/arspectwin/infer/m1_response_factorial_completion.py)

**Evidence entries.** [docs/m1_response_factorial_completion.en.md](../m1/m1_response_factorial_completion.en.md) · [docs/m1_research_overview.en.md](../m1/m1_research_overview.en.md) · [src/arspectwin/identifiability/m1_width_profile.py](../../src/arspectwin/identifiability/m1_width_profile.py)

These point to implementations/historical records; their science/tests were not individually rerun here.

![R05 saved outcome](../../reports/m1_response_factorial_report_20261008_v0.1.0/seven-case-point-statistics.png)

Saved outcome figure R05：Seven response-constraint cases. Read temperature bias, spread andRMSE by source/group/metric. Source truth is for post-fit synthetic scoring, not optimizer input. Different statistics are not interchangeable accuracy labels.


<a id="r06"></a>
## R06 · Learning baselines, frozen prediction and same-observation comparisons

**Current state：Learning/prediction/replay paths implemented; generalization bounded

**Question addressed.** Assess simple learning models in the synthetic domain while separating training, selection, evaluation and later prediction.

```mermaid
flowchart TB
  A["Frozen groups and eligibility"]
  B["Train transform / validation selection"]
  C["Save parameters and provenance"]
  D["New-observation prediction and metrics"]
  A --> B --> C --> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D done;
```

Stage Figure R06：Saved models predict without retraining, retaining per-sample results, grouped errors and nonphysical flags. Six targets include M1 excitation scale, selected columns, width, background and response-shape quantities, with inspectable partition rules.

**Construction.** The initial ridge uses train-only transforms of count rates plus masks/exposure, validation-selected regularization, and saved parameters/provenance. Summary/common-band/local-line inputs, saved-job prediction, matched learning/physics diagnostics and versioned replay followed.

**Research meaning.** The outcome is a controlled reproducible inference baseline, enabling speed/error comparison and failure-domain inspection without equating complexity with scientific value.

**Limits.** Ridge is not a neural network. Six M1 targets are not simultaneous Te/ne/beta recovery. Generalization to untested devices, measurements or generators is unestablished; nonphysical predictions must not be silently clipped away.

**Handoff.** Complements R05 on matched observations; measured evaluation and M2 inference retain separate contracts.

**Implementation or guide.** [src/arspectwin/learn/m1_ridge.py](../../src/arspectwin/learn/m1_ridge.py)

**Evidence entries.** [docs/m1_ridge_baseline.en.md](../m1/m1_ridge_baseline.en.md) · [docs/m1_summary_ridge.en.md](../m1/m1_summary_ridge.en.md) · [docs/m1_native_job_bridge.en.md](../m1/m1_native_job_bridge.en.md) · [src/arspectwin/learn/m1_ridge.py](../../src/arspectwin/learn/m1_ridge.py)

These point to implementations/historical records; their science/tests were not individually rerun here.

![R06 saved outcome](../../reports/pre_experiment_ar_i_m1_ridge_baseline_v0.1.0/prediction-parity.png)

Saved outcome figure R06：Saved parity for the initial six-target model. Identify units and partition before reading deviations; differing axis scales prevent visual width alone from ranking targets. This represents its historical cohort only.


<a id="r07"></a>
## R07 · Observation, calibration and human-review interfaces

**Current state：Interfaces/review boundaries implemented; measured evaluation not claimed complete

**Question addressed.** Prepare explicit measurement interfaces for units, wavelength medium, calibration, masks and partitions without presenting placeholders as observations.

```mermaid
flowchart TB
  A["Measurement/calibration requirements"]
  B["Intake / units / provenance"]
  C["Observation and instrument context"]
  D["Independent evaluation; separate approval"]
  A --> B --> C --> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D done;
```

Stage Figure R07：Contracts span intake audit, observations, preprocessing, instrument context, objectives and trial ledgers. Early calibration requests prepared five empty table types and missing fields; those are acquisition requirements, not measurements.

**Construction.** Use EXP-AR manifests, file roles/digests, confined read-only paths, SI tables and cross-references. Observation adapters retain counts/dark, wavelength, response/ILSF, uncertainties and masks. Human decisions remain separate and bind exact input identities.

**Research meaning.** Simulation and later measurements can connect through explicit boundaries rather than turning the physical core into an unconstrainedCSV reader.

**Limits.** An interface is not evidence of measured accuracy. Complete fields do not replace identified approval, rights or calibrated response. These boundaries do not block authorized conditional simulations.

**Handoff.** Provides future ingestion/evaluation/gate interfaces while current simulation proceeds throughR09–R14.

**Implementation or guide.** [src/arspectwin/experiment/observation.py](../../src/arspectwin/experiment/observation.py)

**Evidence entries.** [docs/experimental_data_intake.md](experimental_data_intake.md) · [src/arspectwin/experiment/observation.py](../../src/arspectwin/experiment/observation.py) · [docs/decisions/ADR-0007-physical-input-human-review-boundary.md](../decisions/ADR-0007-physical-input-human-review-boundary.md) · [docs/decisions/ADR-0014-experimental-likelihood-boundary.md](../decisions/ADR-0014-experimental-likelihood-boundary.md)

These point to implementations/historical records; their science/tests were not individually rerun here.


<a id="r08"></a>
## R08 · M2 topology, external rates and synthetic software ablations

**Current state：CR framework/synthetic checks exist; external execution/formal admission separate

**Question addressed.** Make CR solution and artifacts testable before admitting applicable physical inputs, explicitly identifying fixture-only plots.

```mermaid
flowchart TB
  A["15states and hypothetical fixture rates"]
  B["Matrix / normalization / switches"]
  C["54attempts form27comparisons"]
  D["Software ablation; separate physics review"]
  A --> B --> C --> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D done;
```

Stage Figure R08：A test-only overview retains54attempts/27condition pairs with further rate-group/pixel analyses. BOLSIG+ requests can be prepared, but prepared_not_executed is not execution; readiness audits can correctly return blocked.

**Construction.** Implement15-state topology, switches, E/N import with no extrapolation, effective-relaxation contracts, column matrices and constrained solves. Hypothetical-rate fixtures test ablation and failure/saturation/zero-baseline retention without fabricating external solver results.

**Research meaning.** Evidence concerns switches, matrices, persistence and error contracts. The later sourced Maxwellian path adds physical inputs; its plots do not have the same evidentiary status as fixtures.

**Limits.** Fixtures include extreme test densities and fixed hypothetical rates. Identical E/N panels reflect setup, not argon field insensitivity. Solver success does not pass physical admission.

**Handoff.** Supplies generic matrix/emission interfaces toR09 while retaining external-input and human-review routes.

**Implementation or guide.** [src/arspectwin/kinetics/system.py](../../src/arspectwin/kinetics/system.py)

**Evidence entries.** [docs/m2_forward_ablation_overview.en.md](../m2/m2_forward_ablation_overview.en.md) · [src/arspectwin/kinetics/reduced.py](../../src/arspectwin/kinetics/reduced.py) · [src/arspectwin/kinetics/bolsig.py](../../src/arspectwin/kinetics/bolsig.py) · [docs/decisions/ADR-0006-m2-g2-readiness-gate.md](../decisions/ADR-0006-m2-g2-readiness-gate.md)

These point to implementations/historical records; their science/tests were not individually rerun here.

![R08 saved outcome](../../reports/synthetic_m2_forward_overview_v0.1.1/m2-ablation-overview.png)

Saved outcome figure R08：Software-only full-grid ablation, not physical argon prediction. E/N panels and extreme densities are fixture choices. Included to distinguish software readiness from later sourced physics, not to combine with temperature results.


<a id="r09"></a>
## R09 · Sourced Maxwellian rates and the139-process model

**Current state：Sourced conditional research chain connected; not complete discharge closure

**Question addressed.** Advance beyond hypothetical-rate demonstrations to a conditional neutral-argon network with traceable collision and radiative terms.

```mermaid
flowchart TB
  A["Puech / NGFSRDW / NIST"]
  B["Maxwell averages and reverse rates"]
  C["15states /139processes /2policies"]
  D["29lines and pixel reference"]
  A --> B --> C --> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D done;
```

Stage Figure R09：Representative network:15states and139registered processes, comprising28ground-electron,29optical,2resonance,68stepwise and12mixing terms; populations produce29radiances and8192pixel references.

**Construction.** Map Puech ground and NGFSRDW excited-state data, average an explicit Maxwellian and derive reverse rates. Compose29optical branches, two betaA returns,34stepwise pairs and six mixing pairs with duplicate/onset policies.

**Research meaning.** Spectra can now be connected to processes/donors rather than supplied populations alone. Traceable sources/units support inspection without automatically approving physical inputs.

**Limits.** 34is not complete40-pair coverage;139registered terms need not all be nonzero at boundaries. Fields, ions, walls and full radiation transport remain unsolved; betas are supplied.

**Handoff.** Supplies the conditional model forR10 temperature studies and process-level diagnostics/gap review inR11/R12.

**Implementation or guide.** [src/arspectwin/kinetics/temperature_node.py](../../src/arspectwin/kinetics/temperature_node.py)

**Evidence entries.** [docs/m2_physics_coverage_20261025.en.md](../m2/m2_physics_coverage_20261025.en.md) · [src/arspectwin/kinetics/temperature_node.py](../../src/arspectwin/kinetics/temperature_node.py) · [src/arspectwin/simulate/m2_population_spectrum_checked.py](../../src/arspectwin/simulate/m2_population_spectrum_checked.py) · [docs/project_structure_manual_expanded_20261029.en.md](project_structure_manual_expanded_20261029.en.md)

These point to implementations/historical records; their science/tests were not individually rerun here.


<a id="r10"></a>
## R10 · Five-temperature library, finite retrieval and parameter profiles

**Current state：Finite-library/local diagnostics completed; global recovery unestablished

**Question addressed.** Test confusion as temperature spacing narrows, separating temperature ranking from ne/beta recovery.

```mermaid
flowchart TB
  A["648reused and432new conditions"]
  B["1080population/line library"]
  C["Retrieval and800local attempts"]
  D["Profiles reveal compensation and bounds"]
  A --> B --> C --> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D done;
```

Stage Figure R10：Library: fiveTe, three densities, two policies and independent6×6beta grids,1080population/29-line conditions. Refinement saves80observations/800attempts;31of40noisy selected solutions hit bounds. Profiles contain8cases/456nodes/1824attempts.

**Construction.** Reuse648Te1/3/5conditions and add432Te2/4CRconditions.160new averages cover excited-state records, reusing28exact ground coefficients. Follow with multiline contrasts, exposure/brightness retrieval, fixed-Te refinement, rawSSE profiles and ideal known-beta controls.

**Research meaning.** Numerical diagnostics show that lowSSE or correct first-rankedTe does not establish all-parameter accuracy. More lines can help within the examined library/rules, without universal claims.

**Limits.** 1080counts population/line conditions, not1080new full-detector spectra. Finite ranking is not continuousTe estimation; local profiles are not global minima/confidence intervals; truth beta is confined to ideal controls.

**Handoff.** MotivatesR11 noninteger holdouts and provides domains/compensation context forR14.

**Implementation or guide.** [src/arspectwin/infer/m2_continuous_refinement.py](../../src/arspectwin/infer/m2_continuous_refinement.py)

**Evidence entries.** [docs/m2_temperature_population_grid.en.md](../m2/m2_temperature_population_grid.en.md) · [tasks/plan.md](../../tasks/plan.md) · [reports/m2_continuous_refinement_20261023_v0.1.0/results.en.md](../../reports/m2_continuous_refinement_20261023_v0.1.0/results.en.md) · [reports/m2_parameter_profiles_20261024_v0.1.0/](../../reports/m2_parameter_profiles_20261024_v0.1.0) · [reports/m2_fixed_beta_control_20261024_v0.1.0/results.en.md](../../reports/m2_fixed_beta_control_20261024_v0.1.0/results.en.md)

These point to implementations/historical records; their science/tests were not individually rerun here.

![R10 saved outcome](../../reports/m2_parameter_profiles_20261024_v0.1.0/residual-heldout-18.png)

Saved outcome figure R10：Another heldout profile. Read each row'sTe/input/exposure before weightedSSE and axis ranges. It is not the heldout-10observation, and similar shapes do not imply equal errors or confidence.


<a id="r11"></a>
## R11 · Noninteger temperatures, residuals and mechanism interventions

**Current state：Finite-node/mechanism studies exist with stated conditional scope

**Question addressed.** Compute actual noninteger-temperature forwards, then trace discrepancies to bands, levels and donors rather than selecting only integer templates.

```mermaid
flowchart TB
  A["Exact2.25/2.5/2.75rates"]
  B["Six savedTe/policy views"]
  C["Residual / level / donor ledgers"]
  D["24mixing interventions and ranking"]
  A --> B --> C --> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D done;
```

Stage Figure R11：For2.5eV against old nodes, fixed brightness favours2eV and free brightness3eV; nearby nodes change these to2.25and2.75.24mixing interventions show811changes of about+10.42%to+12.00%or−8.63%to−10.04%at2.5eV, with750/751changes≤0.277%.

**Construction.** Average excited-state rates explicitly at2.5and2.25/2.75eV while reusing exact ground records. Save sixTe/policy views with fixed model/instrument. Follow with holdouts, pixel/window accounting, upper/donor budgets and paired mixing-rate interventions with new steady states.

**Research meaning.** Discrepancies can be traced pixel→line→upper state→donor and coupled responses probed by intervention: progress from generating curves to explaining mechanisms.

**Limits.** Mixing factors0.8/1.25are interventions, not cross-section error bars. Flux share is not causal elasticity and a window is not exclusively one transition. Exact noninteger nodes do not provide arbitrary continuousTe.

**Handoff.** Identifies data priorities forR12 and supplies configurable direct forwards/mechanism views forR14.

**Implementation or guide.** [src/arspectwin/kinetics/population_flux_budget.py](../../src/arspectwin/kinetics/population_flux_budget.py)

**Evidence entries.** [docs/m2_te2p5_forward.en.md](../m2/m2_te2p5_forward.en.md) · [docs/m2_local_temperature_nodes.en.md](../m2/m2_local_temperature_nodes.en.md) · [docs/m2_feature_windows.en.md](../m2/m2_feature_windows.en.md) · [docs/m2_mixing_perturbation_results.en.md](../m2/m2_mixing_perturbation_results.en.md)

These point to implementations/historical records; their science/tests were not individually rerun here.

![R11 saved outcome](../../reports/m2_mixing_analysis_20261027_v0.1.0/spectra.png)

Saved outcome figure R11：Saved expected spectra for mixing factors0.8/1/1.25, faceted by policy and intervention scope. Absolute amplitude is retained; changes follow a new coupled steady state rather than editing a peak.


<a id="r12"></a>
## R12 · Physical coverage, missing-channel candidates and source review

**Current state：Coverage/isolation decisions explicit; candidate gaps remain open

**Question addressed.** Separate admitted pairs, genuine gaps and candidates, rather than equating downloadable data with applicable input.

```mermaid
flowchart TB
  A["40-pair inventory and sources"]
  B["34included /6gaps"]
  C["Candidate isolation and energy checks"]
  D["Continue baseline; no unapproved promotion"]
  A --> B --> C --> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D done;
```

Stage Figure R12：34stepwise pairs and six gaps are explicit, with a weak radiative candidate. BSR62339has211samples, but nominal1.772eV differs from local1.64944538eV by0.12255462eV; energy review has not admitted it into the default139processes.

**Construction.** Inventory40stepwise and40radiative pairs, separating absent, threshold-incomplete, unapprovedA and represented data. Inspect primary sources, retain retrieval/energy evidence, isolate weak-branch studies and BSR candidates without forcing alignment by shifting raw energies.

**Research meaning.** A justified decision not to admit a candidate is itself an outcome. Keeping gaps unknown prevents later contrasts being contaminated by silent zero filling or energy shifts.

**Limits.** Research-use consent is not physical approval; covered-interval integrals are not total rates; sensitivity at candidateA=1000s⁻¹does not establish thatA. The bounded source review is closed and should not repeatedly block existing simulation.

**Handoff.** New compatibility evidence or identified decisions can enable additive one-channel contrasts; current conditional modelling remains usable.

**Implementation or guide.** [src/arspectwin/kinetics/ngfsrdw_stepwise.py](../../src/arspectwin/kinetics/ngfsrdw_stepwise.py)

**Evidence entries.** [docs/m2_physical_scope_20261027.en.md](../m2/m2_physical_scope_20261027.en.md) · [docs/m2_bsr_acquisition.en.md](../m2/m2_bsr_acquisition.en.md) · [docs/m2_bsr_energy_alignment.en.md](../m2/m2_bsr_energy_alignment.en.md) · [docs/m2_751_compatibility.en.md](../m2/m2_751_compatibility.en.md)

These point to implementations/historical records; their science/tests were not individually rerun here.

![R12 saved outcome](../../reports/m2_physical_scope_20261027_v0.1.0/stepwise-coverage.png)

Saved outcome figure R12：4s–4p coverage matrix. Colours encode data/model status rather than rate magnitude. Unadmitted pairs are not physically zero; read candidate records with the matrix.


<a id="r13"></a>
## R13 · Engineering, migration and evidence-recovery support track

**Current state：Selected fixes completed; current comprehensive acceptance/version baseline absent

**Question addressed.** Fix actual runtime/replay/maintenance obstacles without creating an unbounded second project. This track overlaps scientific stages rather than occurring only afterR12.

```mermaid
flowchart TB
  A["Reproduced engineering failures"]
  B["Isolated repair and versioned successors"]
  C["Scoped install / replay /HTTP evidence"]
  D["Preserved history and explicit limits"]
  A --> B --> C --> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D done;
```

Stage Figure R13：EnvironmentR1 and selected frozen replayR2 completed. A historical wheel passed72targeted installed tests and313source files passed mypy then. Current source count is371; these are not current full-suite passes. Entry/inheritance/no-Git costs are documented.

**Construction.** Inspect metadata,CI,HTTP fixtures, ordering and provenance; prepare an isolated environment and versioned replay while preserving failures. Migration/platform acceptance exercises startup, interfaces, download and stop, preserving old launchers and invalidated history.

**Research meaning.** The outcome is recoverability and scoped evidence, not more engineering steps. Retain provenance/failure contracts, avoid runtime layers per analysis and use one current navigation over history.

**Limits.** An old2293-case suite had30failures/1error; targeted repairs do not establish complete closure. Ranges/local constraints are not a cross-platform lock, and Git has no commit baseline. No automatic commits/pushes/frozen cleanup.

**Handoff.** Maintain against concrete research/delivery risk without inventing gates or indefinite remediation tracks.

**Implementation or guide.** [docs/engineering_environment_20261023.en.md](engineering_environment_20261023.en.md)

**Evidence entries.** [docs/engineering_audit_20261023.en.md](engineering_audit_20261023.en.md) · [docs/engineering_environment_20261023.en.md](engineering_environment_20261023.en.md) · [docs/workspace_migration.en.md](workspace_migration.en.md) · [docs/project_structure_manual_expanded_20261029.en.md](project_structure_manual_expanded_20261029.en.md)

These point to implementations/historical records; their science/tests were not individually rerun here.


<a id="r14"></a>
## R14 · Usable platform, single factors and joint-condition consolidation

**Current state：Usable chain/zero_onset joint complete; matched-policy joint pending

**Question addressed.** Let the project owner inspect spectra and configure finite nodes before experiments, using bounded contrasts to explain joint ne/beta effects instead of further framework growth.

```mermaid
flowchart TB
  A["Exact-node jobs and12saved cases"]
  B["Both-policy single factors"]
  C["zero_onset jointCRcondition"]
  D["Near2xbrightness / close shape; next policy"]
  A --> B --> C --> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D done;
```

Stage Figure R14：Historical integrated evidence covers three services,13pages/resources,9rejections,11downloads and normal stop; the gallery has12cases across policies. Joint ne=2e16,beta=(0.02,0.2)gives signal ratio1.999587693,normalized-shape difference0.00687450%,and29-line product-reference difference0.764229%.

**Construction.** Expose the existing forward through jobs, repair W4 namespace/token/reply ownership, and export a static gallery. Double ne/beta4/beta2 separately under both policies, then jointly at2.5eV/zero_onset. Compare actual CR to a linewise single-factor product without treating that reference as physics.

**Research meaning.** The project supports operation, data access and an explicit compensation example: near doubled amplitude but nearly unchanged shape. Normalization can remove useful information; development should return to bounded physical contrasts.

**Limits.** This is oneTe/policy joint example, not a global nonidentifiability theorem. Complete browser result view, interactive PowerShell stop and current liveness retain limitations; no service is started here. Initial outerv0.1.0is stale; finalv0.1.1reuses only a valid child.

**Handoff.** Existing next step is matched clipped_table joint coordinates to check policy dependence. It is unexecuted, without a broader scan or automatic gate changes.

**Implementation or guide.** [workflows/build_m2_joint_condition.py](../../workflows/build_m2_joint_condition.py)

**Evidence entries.** [docs/configured_startup.en.md](configured_startup.en.md) · [docs/example_gallery.en.md](example_gallery.en.md) · [docs/one_factor_controls.en.md](one_factor_controls.en.md) · [docs/onset_policy_controls.en.md](onset_policy_controls.en.md) · [docs/joint_condition.en.md](joint_condition.en.md)

These point to implementations/historical records; their science/tests were not individually rerun here.

![R14 saved outcome](../../reports/m2_joint_condition_20261028_v0.1.1/coupling.png)

Saved outcome figure R14：Joint/product-reference and saved two-factor comparisons. Upper line-domain errors and lower population changes have different baselines/meanings. The product does not replace CR and population changes are not errors.


<a id="stage-synthesis"></a>
## C. Assessing overall progress

### C.1 Four evidence levels are not interchangeable

```mermaid
flowchart TB
  A["Implementation: callable modules"] --> B["Numerical/runtime evidence for given inputs"]
  B --> C["Conditional research within explicit networks"]
  C -.-> D["Applicability review and independent observations"]
  D -.-> E["Generalizable diagnostic/research conclusions"]
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  classDef partial fill:#fff3df,stroke:#946928,color:#453315;
  classDef planned fill:#f2f2f2,stroke:#6b7280,color:#333;
  class A,B,C done;
  class D partial;
  class E planned;
```

Stage Figure G2. Dashed transitions require independent work. M1synthetic recovery and M2contrasts support methods without replacing applicability/evaluation.

### C.2 Comparison with the original annual plan

| Planned months | Actual corresponding outcomes | Remaining distinction |
|---|---|---|
| M1–M3contracts/M0/M1/instrument | SubstantialR01–R06implementation/studies | Planned versions are not releases; calibration separate |
| M4–M5minimalCR | R08software andR09sourced conditional chain | Process count does not prove approval/full closure |
| M6batches/gate | R04synthetic data,R10finite library | Planned full scale/formalG2not declared satisfied |
| M7–M8identifiability | R05/R10/R11local/finite studies | Not all-domain/global uniqueness |
| M9uncertainty | Weights,nuisance and profile tools | No evidence sufficient for complete posterior/coverage/SBC |
| M10–M11freeze/blind evaluation | Frozen synthetic groups/independent batches | Not completed real cross-date blind evaluation |
| M12paper/reproduction package | Numerous reports and provenance/execution evidence | File count is not paper/third-party acceptance |

This comparison changes neither the plan nor its gates. Simulation/platform capabilities are advanced while approval, independent observations and final evaluation have different remaining requirements; a single completion percentage would obscure them.

### C.3 Current mainline and later branches

```mermaid
flowchart TB
  A["Current usable modelling and joint compensation"] --> B["Existing next: matched clipped_table joint"]
  B --> C["Compare policy dependence within scope"]
  C -.-> D["ExtendTe/domain only for a clear question"]
  E["New compatible physical evidence"] -.-> F["Review and versioned single-channel contrast"]
  F -.-> C
  G["Measured observations supplied later"] -.-> H["Existing contracts and independent plan"]
  H -.-> I["Model discrepancy and recoverability evaluation"]
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  classDef planned fill:#f2f2f2,stroke:#6b7280,color:#333;
  class A done;
  class B,C,D,E,F,G,H,I planned;
```

Stage Figure G3. These next steps were not executed here. Sol high is recommended for physical contrasts; Luna can suit bounded editing/indexing. Quota, files and figures are not reasons to invent research batches.

### C.4 New inspection versus historical evidence

New work read/located14stage accounts, recorded71source-file byte identities, read original M1/refinement/joint values, rendered stage diagrams, and checked links/bilingual correspondence/preservation. No pytest, full suite,CI,package acceptance,project startup or scientific calculation was run.

See the [heading index](../assets/project_stage_atlas_20261029/history_index.csv), [structured stages](../assets/project_stage_atlas_20261029/stages.json) and [delivery checks](../assets/project_stage_atlas_20261029/delivery_checks.json). The168index entries are not every conversation step absent from progress. R14also relies on current top records and dedicated guides.

<a id="technical-manual"></a>
## Part II. Complete physical, software and learning manual

The second-edition technical content, equations and diagrams are retained below. Original “this inspection” statements refer to their base/expanded records. Third-edition stage inspection is scoped in PartI; historical tests are not relabelled as new runs.

---


**Project-owner learning and inspection edition · 2026-10-29 · Asia/Shanghai · Expanded edition 2.0**  
[中文](project_stage_atlas_20261029.zh.md) · [Artifact inspection](../assets/project_structure_manual_20261029/artifact_checks.json) · [File identities](../assets/project_structure_manual_20261029/inventory.json)

The project can generate spectra from a specified neutral-argon kinetic model while retaining source records, and investigate how electron temperature, density and resonance escape factors affect brightness and spectral shape. It is currently a **research prototype with explicit conditions**. Its computational and provenance infrastructure is substantial; complete discharge closure, diagnosis under arbitrary conditions and measured-accuracy certification have not been established.

Keep four statements separate: **implementation exists; execution or test evidence exists; physical applicability is supported; human approval is complete**. A correctly hashed cross-section file may still use an incompatible energy convention. A CR solution with a very small numerical residual may still omit important discharge processes.


<a id="expanded"></a>
## Using the expanded edition

This standalone edition retains the base manual and adds worked examples, object contracts, an actual line calculation and figure-reading guidance. The [base edition](project_structure_manual_20261029.en.md) and evidence remain unchanged. Original references to “this inspection” mean the base inspection on 2026-10-29; extended figures/checks belong to this edition. Historical tests are not relabelled as new executions.

Additions are inserted by topic: 1.2–1.3 questions/modularity; 2.2.1 rate kernel, 2.5.1–2.5.2 matrix example, 2.7.1 units, 2.8.1–2.8.2 sampling; 3.2.1 reuse; 4.1.1 objects, 4.3.1 jobs; 5.3.1 actual751 branch; 6.1.1 distances, 6.2.1 figures, 6.5–6.6 attribution; 7.3.1 operation; 8.2.1 validation; 9.1–9.2 management; 11.2 learning rounds.

There are **21 Mermaid explanatory diagrams and eight saved scientific figures**. Base figures retain 1–10; additions use E1–E19 so teaching schematics are distinguished from results. Each saved figure states its conditions and interpretation limits. All explanatory diagrams have standalone SVG exports in the [extended evidence/index](#expanded-evidence).

Expansion reads saved arrays, checks algebra and donor flows for one line, and verifies documentation links/equations/figures/values. No new rate averages, CR solves, spectral propagation, parameter scans or platform functions were added. See [learning values](../assets/project_structure_manual_expanded_20261029/learning_values.json) and [delivery checks](../assets/project_structure_manual_expanded_20261029/delivery_checks.json).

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
flowchart TB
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

<a id="s2"></a>
## 2. Physical model and applicability

This chapter connects the equations, physical quantities and implementation.

### 2.1 States, identities and process inventory

The representative Maxwellian network has one ground state, four 4s states and ten 4p states: 15 states in total. Labels such as `1s2` and `1s4` are argon Paschen notation, not literal electron orbitals with principal quantum number 1. Stable `level_id` values connect tables; displayed labels are mapped to them rather than matched only by approximate wavelengths or energies.

```mermaid
flowchart TB
  G["Ground: 1 state"] --> GS["Ground-4s: 4 forward/reverse pairs"] --> S["4s: 4 states"]
  G --> GP["Ground-4p: 10 forward/reverse pairs"] --> P["4p: 10 states"]
  S --> C["Stepwise: 34 forward/reverse pairs"] --> P
  P --> R["Optical radiation: 29 branches"] --> S
  S --> B["Resonance return: 2 beta A processes"] --> G
  S --- M["Within 4s: 6 mixing pairs"]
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

### 2.2.1 Why average sigma v rather than cross section alone?

Cross section sigma is an effective collision area; speed v determines the volume swept per unit time. Their product has units volume/time, and multiplying by electron density gives a frequency for one target. Substituting an average cross section for k omits both speed and distribution weighting.

Substituting the Maxwellian energy distribution gives

$$k(T_e)=\frac{2}{\sqrt{\pi}}\sqrt{\frac{2e}{m_e}}T_e^{-3/2}\int_{E_{\rm th}}^\infty \sigma(E)E e^{-E/T_e}\,dE.$$

The kernel follows from sigma×sqrt(E)×sqrt(E), not an additional empirical fit. It also shows that a near-threshold interval matters through both sigma(E) and E exp(−E/Te), not its cross-section peak alone.

```mermaid
flowchart TB
  A["Energy E and cross section sigma"] --> B["State / unit / threshold checks"]
  B --> C["Explicit onset policy"] --> D["Integrate sigma v P by interval"]
  D --> F["Save k and quadrature diagnostics"]
  B --> G["Missing threshold interval: reject total"]
  F --> H["Detailed-balance reverse rate"] --> J["ne k enters matrix"]
```

Extended Figure E2. Cross section to first-order rate. The rejection branch follows implementation; interpolation or zero-padding must not bypass it.

**Energy interpolation differs from temperature interpolation.** Quadrature interpolates within a represented sigma(E) table. The configured noninteger entry still requires exact saved Te coefficients. That interpolation does not authorize automatic 2.6 eV spectra. A new Te requires controlled rate preparation with provenance.

**Errors have separate layers.** Quadrature error measures integration of a specified interpolant; sampling/interpolation error concerns representation of the actual cross section; data uncertainty concerns the underlying calculation/measurement; model error includes suitability of Maxwellian electrons. A small first term does not remove the others.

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

### 2.7.1 Track units through the computation

```mermaid
flowchart TB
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

### 2.8 From spectral density to detector counts

```mermaid
flowchart TB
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

![Saved source, detector, branches and populations](../../reports/m2_te2p5_forward_20261025_v0.1.1/te2p5.png)

Extended Figure E6. Saved Te=2.5 eV baseline, ne=10¹⁶ m⁻³, beta=(0.01,0.1), both onset policies. Read source spectral density, expected detector counts, branch-area fractions and population fractions in that order. Source display is per nm while the array is per metre. Population y is logarithmic; connected state order is not an energy axis. This baseline differs from Chapter 5's joint ne/beta, so peak differences are not solely plotting effects.

### 2.8.2 Expectation, one noisy sample and repeat observations

The expectation mu describes the average tendency of repeated identical observations; one noise draw is a random realization. Poisson variance depends on the mean and read noise adds another component, often increasing relative fluctuations of weak lines. Although sampling components exist, the current configured entry passes no rng and saves deterministic expectations.

Ideal unsaturated signal scales with exposure t. Read noise, quantization, saturation, masks and usable-pixel selection need not scale in the same way. Joint short/long observations therefore differ from simply multiplying a short observation. Read exposure studies under their respective contracts.

### 2.9 Physics not closed in the representative chain

This chain does not self-consistently solve fields/EEDF, ionic charge balance, complete ionization/recombination, spatial transport, wall losses, all heavy-particle quenching, molecular bands or continuum emission. General support for source/loss terms does not mean those mechanisms are present in the current 139 processes. Observed branches use thin emission, with beta for two resonance returns; this is not a full-spectrum self-absorption solution.

<a id="s3"></a>
## 3. Data sources, transformations and confidence

This chapter explains where numbers come from and what remains a scientific judgement.

```mermaid
flowchart TB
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

### 4.1.1 Connecting the main interface objects

```mermaid
flowchart TB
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

### 4.2 Reusable core versus research orchestration

Population solution, profiles and instrument arithmetic form reusable core functionality. `build_m2_joint_condition.py` orchestrates one fixed research question: register parents, run/reuse a condition and compare outputs. A `reports/.../verify.py` is usually a historical verification script; do not rerun it blindly because it may write into its original evidence directory.

Current workflows import `digest`, `pin` and `merge_sources` from `learn.m1_frozen_predictor`, and JSON utilities from `platform.m1_native_jobs`. Reuse avoids copies, but general provenance utilities reside in specific M1 feature modules. If a real maintenance need arises, a bounded versioned extraction is clearer than adding more wrappers; frozen snapshots must remain valid.

### 4.3 Platform structure and historical entries

Recommended path: [Start-ArSpecTwin-Configured.ps1](../../scripts/legacy/Start-ArSpecTwin-Configured.ps1) → [serve_m2_configured_integrated](../../workflows/serve_m2_configured_integrated.py) → `IntegratedConfiguredRuntime`. It retains the Hub, simulation and prediction local services with saved nodes, comparisons, residuals, mechanisms, mixing and configured jobs.

Runtime inheritance spans `M2PlatformRuntime → Compatible → Parallel → Comparison → Inversion → Retrieval → History → Mechanism → Mixing → Node → NodeComparison → PixelResidual → Configured → IntegratedConfigured`. These are abbreviated class relationships read from the AST, not separate processes per layer. Exact files are in the [inventory](../assets/project_structure_manual_20261029/inventory.json).

Incremental inheritance protects frozen results but raises method-shadowing risk. W4 found new `m2_allowed` intercepting valid old tokens and `m2_reply` masking earlier response wrappers. The integrated layer dispatches by original request namespace. Older `serve_m2_configured`, Research-Demo and other launchers retain historical roles; they are not equally recommended complete-platform entries. [Integration guide](configured_startup.en.md)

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

### 5.3.1 Connecting actual numbers for the 751.4652 nm branch

This uses the saved joint condition without a new CR solve or forward. Full extraction and arithmetic are in [learning_values.json](../assets/project_structure_manual_expanded_20261029/learning_values.json).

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

### 6.2 Temperature ranking, profiles and recoverability

The five-temperature library covers Te=1/2/3/4/5 eV and 1080 conditions. A nearest library item is selected from finite candidates. For the noninteger 2.5 eV holdout, fixed brightness favoured 2 eV in the old library and free brightness favoured 3 eV. Neither recovers continuous 2.5 eV. [Holdout notes](../m2/m2_te2p5_holdout.en.md)

Fixed-Te continuous refinement uses log₁₀ne, log₁₀beta1s4 and log₁₀beta1s2. Saved work contains 80 observations and 800 attempts; historical records identify selected parameters on bounds in 31 of 40 noisy solutions. This requires examining constraints, compensation and information content rather than trusting an optimizer's success flag alone.

Parameter profiles fix one parameter while optimizing the others. The P stage saves eight observations, 456 nodes and 1824 attempts. Linear delta SSE must reference the actual candidate minimum or another explicitly named baseline. Distances on a logarithmic plotting axis are not delta SSE. Flat portions suggest weak distinguishability within the examined range, but finite local starts do not establish a global profile. [Profile artifacts](../../reports/m2_parameter_profiles_20261024_v0.1.0)

Known/free-beta density controls reuse eight observations. Truth beta is fixed only for the ideal known-beta control to ask whether extra information alleviates compensation. This is not blind retrieval performance. [Conditional control](../../reports/m2_fixed_beta_control_20261024_v0.1.0/results.en.md)

### 6.2.1 Reading temperature contrasts, profiles and conditional controls

![Five-temperature fixed/free brightness comparison](../../reports/m2_te2p5_holdout_20261026_v0.1.0/distances.png)

Extended Figure E11. Query truth is Te=2.5 eV; x contains finite candidates 1/2/3/4/5 eV and y is relative residual on a log scale. Rows separate line and pixel domains; columns separate policies. Fixed/profiled treat brightness differently. Lines guide reading, not a computed continuous-Te response. Identify the candidate set before its lowest point; do not interpolate the drawn valley into an estimate.

![Local profiles of original weighted SSE](../../reports/m2_parameter_profiles_20261024_v0.1.0/residual-heldout-10.png)

Extended Figure E12. Saved heldout-10 profiles fix log ne, log beta4 and log beta2 by column, locally optimizing the others from finite starts. Four rows separate mean/noisy and joint/single exposure; selected Te is in each title and need not match across rows. The log y axis is original weighted SSE. Noisy rows can span a very narrow range: visually steep does not guarantee a large absolute difference. Dotted/dashed references are saved comparisons/truth coordinates, not confidence limits.

![Parameter compensation along the profiles](../../reports/m2_parameter_profiles_20261024_v0.1.0/compensation-heldout-10.png)

Extended Figure E13. Companion to the SSE profiles. The x parameter is fixed and y shows other coordinates adjusting. Some density panels use log10(ne/10¹⁶), betas use log10beta; read legends first. Kinks/boundaries can reflect constraints or switching local solutions, not a plasma phase transition. Pair this with SSE: large parameter changes at similar scores demonstrate compensation under those conditions.

![Free versus ideal known-beta density controls](../../reports/m2_fixed_beta_control_20261024_v0.1.0/density-control-heldout-10.png)

Extended Figure E14. Betas adjust on the left; truth betas supply ideal extra information on the right. Each y subtracts its own sampled minimum, and linear scales differ between panels. Plot heights across columns do not establish absolute fit superiority; inspect scientific-notation scales. With noise, even known betas need not place the minimum at true density, especially if selected fixed Te is wrong. The result shows information changing the profile, not guaranteed accurate retrieval from known beta.

```mermaid
flowchart TB
  A["Read fixed Te / exposure / policy"] --> B["Original SSE: actual difference"]
  B --> C["Subtract stated minimum"]
  C --> D["Inspect compensation and bounds"]
  D --> E["Finite-domain distinguishability"]
  E --> F["No automatic confidence or uniqueness"]
```

Extended Figure E15. Without a justified statistical model and global-search conditions, an arbitrary delta-SSE value cannot become a confidence interval.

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

### 6.5 Avoiding skipped steps from pixels to mechanisms

![Window contributions to neighbouring-temperature ranking](../../reports/m2_feature_windows_20261028_v0.1.0/ranking-contributions.png)

Extended Figure E16. Horizontal values are SSE(2.25)−SSE(2.75): positive favours 2.75, negative 2.25. Fixed/free brightness occupy columns and policies rows. Panel scales differ. Under free brightness the 811 and 750 windows push in opposing directions; their sum plus the complement determines ranking. `other` includes all remaining pixels and cannot be discarded because it lacks a line label.

The interpretation chain is: residuals locate observed differences; window SSE quantifies scoring contribution; line propagation/attribution associates branches; upper-state budgets describe present supply; controlled rate changes followed by new steady-state solutions investigate interventions. Each step asks a different question. A large 811 contribution does not by itself identify an erroneous cross section.

### 6.6 Sensitivity, identifiability and accuracy

- **Sensitivity:** whether output changes as a parameter varies. The change may be mostly amplitude removable by free brightness.
- **Identifiability:** whether parameter combinations can be distinguished, accounting for compensation, noise, domains and constraints.
- **Accuracy:** agreement of outputs or recovered parameters with independent truth, whose origin and evaluation conditions must be specified.

A sensitive parameter can remain unrecoverable independently because another compensates. An imperfect model can also recover its own synthetic parameters well. Sensitivity curves, synthetic recovery and measured accuracy are separate evidence.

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

### 11.3 Source-reading order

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


<a id="expanded-evidence"></a>
## Appendix D. Extended checks and complete diagram index

This edition inherits the base implementation inspection and rechecks protected-file identities. The new751 example derives algebraically from saved joint-condition CSV/NPZ and the atomic snapshot, without solving populations again. Sources, reconstructed values and identities of six newly referenced figures are in [learning_values.json](../assets/project_structure_manual_expanded_20261029/learning_values.json); commands and unrun checks are in [delivery_checks.json](../assets/project_structure_manual_expanded_20261029/delivery_checks.json).

Expansion commands run from the project root:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 docs/assets/project_structure_manual_expanded_20261029/prepare.py
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 docs/assets/project_structure_manual_expanded_20261029/build_manual.py
# Existing Node and local browser: document rendering only, no project platform
node docs/assets/project_structure_manual_expanded_20261029/render_diagrams.cjs
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 docs/assets/project_structure_manual_expanded_20261029/check_manual.py
```

Historical tests, platform startup, installed packages and scientific accuracy were not reaccepted during expansion. Chapter8 commands record the base inspection; do not blindly rerun scripts in frozen evidence directories. Diagram parsing/rendering and visual-inspection scope are recorded separately from scientific approval.

Two checker issues are retained: [initial diagram matching](../assets/project_structure_manual_expanded_20261029/diagram_attempt1.json) found zero because Windows line endings were not handled; normalization and an explicit21-diagram/language assertion corrected it. [Initial teaching check](../assets/project_structure_manual_expanded_20261029/delivery_attempt1.json) incorrectly demanded exactly zero binary-float residual; exact rational arithmetic now verifies the teaching identity while retaining floating roundoff. Neither initial result counts as acceptance and no project scientific tolerance changed. Overlapping labels in the inherited level diagram were replaced with process boxes only in this edition; long chains use vertical layouts. See [visual_review.json](../assets/project_structure_manual_expanded_20261029/visual_review.json).

All explanatory diagrams appear below in document order as scalable SVGs for readers without Mermaid support:

| Order | Source type | SVG |
|---:|---|---|
| 1 | `flowchart TB` | [SVG](../assets/project_structure_manual_expanded_20261029/diagram-en-01.svg) |
| 2 | `flowchart TD` | [SVG](../assets/project_structure_manual_expanded_20261029/diagram-en-02.svg) |
| 3 | `flowchart TB` | [SVG](../assets/project_structure_manual_expanded_20261029/diagram-en-03.svg) |
| 4 | `flowchart TB` | [SVG](../assets/project_structure_manual_expanded_20261029/diagram-en-04.svg) |
| 5 | `flowchart LR` | [SVG](../assets/project_structure_manual_expanded_20261029/diagram-en-05.svg) |
| 6 | `flowchart TB` | [SVG](../assets/project_structure_manual_expanded_20261029/diagram-en-06.svg) |
| 7 | `flowchart TB` | [SVG](../assets/project_structure_manual_expanded_20261029/diagram-en-07.svg) |
| 8 | `flowchart TD` | [SVG](../assets/project_structure_manual_expanded_20261029/diagram-en-08.svg) |
| 9 | `flowchart TB` | [SVG](../assets/project_structure_manual_expanded_20261029/diagram-en-09.svg) |
| 10 | `flowchart TD` | [SVG](../assets/project_structure_manual_expanded_20261029/diagram-en-10.svg) |
| 11 | `flowchart TD` | [SVG](../assets/project_structure_manual_expanded_20261029/diagram-en-11.svg) |
| 12 | `flowchart TB` | [SVG](../assets/project_structure_manual_expanded_20261029/diagram-en-12.svg) |
| 13 | `stateDiagram-v2` | [SVG](../assets/project_structure_manual_expanded_20261029/diagram-en-13.svg) |
| 14 | `sequenceDiagram` | [SVG](../assets/project_structure_manual_expanded_20261029/diagram-en-14.svg) |
| 15 | `flowchart TD` | [SVG](../assets/project_structure_manual_expanded_20261029/diagram-en-15.svg) |
| 16 | `flowchart TB` | [SVG](../assets/project_structure_manual_expanded_20261029/diagram-en-16.svg) |
| 17 | `flowchart BT` | [SVG](../assets/project_structure_manual_expanded_20261029/diagram-en-17.svg) |
| 18 | `flowchart TD` | [SVG](../assets/project_structure_manual_expanded_20261029/diagram-en-18.svg) |
| 19 | `flowchart TD` | [SVG](../assets/project_structure_manual_expanded_20261029/diagram-en-19.svg) |
| 20 | `flowchart LR` | [SVG](../assets/project_structure_manual_expanded_20261029/diagram-en-20.svg) |
| 21 | `flowchart LR` | [SVG](../assets/project_structure_manual_expanded_20261029/diagram-en-21.svg) |

<a id="atlas-diagrams"></a>
## Third-edition explanatory diagram index

There are38explanatory diagrams:1isG1,2–15areR01–R14,16–17areG2/G3,and18–38are the retained21technical diagrams. Saved scientific images have15placements/14unique files; repeated references are not independent results. SVGs are scalable.

| # | SVG |
|---:|---|
| 1 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-01.svg) |
| 2 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-02.svg) |
| 3 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-03.svg) |
| 4 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-04.svg) |
| 5 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-05.svg) |
| 6 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-06.svg) |
| 7 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-07.svg) |
| 8 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-08.svg) |
| 9 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-09.svg) |
| 10 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-10.svg) |
| 11 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-11.svg) |
| 12 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-12.svg) |
| 13 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-13.svg) |
| 14 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-14.svg) |
| 15 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-15.svg) |
| 16 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-16.svg) |
| 17 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-17.svg) |
| 18 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-18.svg) |
| 19 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-19.svg) |
| 20 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-20.svg) |
| 21 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-21.svg) |
| 22 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-22.svg) |
| 23 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-23.svg) |
| 24 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-24.svg) |
| 25 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-25.svg) |
| 26 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-26.svg) |
| 27 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-27.svg) |
| 28 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-28.svg) |
| 29 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-29.svg) |
| 30 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-30.svg) |
| 31 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-31.svg) |
| 32 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-32.svg) |
| 33 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-33.svg) |
| 34 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-34.svg) |
| 35 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-35.svg) |
| 36 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-36.svg) |
| 37 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-37.svg) |
| 38 | [SVG](../assets/project_stage_atlas_20261029/diagram-en-38.svg) |
