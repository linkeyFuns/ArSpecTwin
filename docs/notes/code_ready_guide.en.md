# Code-preparation edition: from configuration to spectra and recovery

Stage149,2026-10-20. [中文版](code_ready_guide.zh.md).

## 1. Start here

From PowerShell in the project root:

```powershell
./Run-ArSpecTwin.ps1
```

The default checks local runtime, configuration identities, the parent research context and
two saved output inventories. Success returns `ready_for_local_use` and selected report
paths. No server, browser, installation, spectrum generation, noise or fitting. This does
not replace execution preparation's full parameter-support and derived-budget checks.

Existing algorithms are reused. This is not another forward model or a merger of every
historical study into one inference problem.

| Operation | Command | New computation? |
|---|---|---|
| Local readiness | `./Run-ArSpecTwin.ps1` | No |
| Saved scenario status/report path | `./Run-ArSpecTwin.ps1 -Action status` | No |
| Stage148 saved dual-width result | `./Run-ArSpecTwin.ps1 -Action status -Kind dual_width` | No |
| Execute configured scenario | `./Run-ArSpecTwin.ps1 -Action execute -OutputDirectory reports/my_first_run` | Yes; directory must not exist |

`-Language en` selects an English report without changing physics or redrawing. Invoke the
script by absolute path from another working directory if needed:relative Config and
OutputDirectory values inside the script resolve against the project root. Historical
Start scripts remain available for their respective services/studies.

## 2. What the two workflows answer

```mermaid
flowchart TD
    A[Run-ArSpecTwin entry] --> B[Default read-only check]
    A --> C[Explicit execute Fresh directory]
    A --> D[Saved status]
    B --> E[Runtime Configuration Parent context Output integrity]
    C --> F[Existing scenario preparation]
    F --> G[CPU source versus fast operator]
    G --> H[Exposure selection and declared noise]
    H --> I[Constant wavelength versus constant velocity recovery]
    I --> J[Native spectra Figures CSV Bilingual offline reports]
    D --> K[Scenario Six-parameter results]
    D --> L[Stage148 Two widths and independent strengths]
```

The stage129 scenario pipeline generates M1 lines/background from declared excited-state
population assumptions, propagates a fixed instrument, plans exposure, samples declared
noise and compares constant-wavelength/constant-velocity recovery. It has six parameters
including excitation temperature; instrument width is not a newly fitted parameter there.

Stage148 instead profiles independent line strengths on saved noiseless line-only means
to study source/instrument width separation. It does not estimate excitation temperature
or include source continuum. A common entry makes these results accessible; it does **not**
produce a validated all-parameter joint inference model.

The nominal instrument spans200–1100 nm; selected Ar I lines and primary fit windows are
650–950 nm. This is not a complete all-species emission database. Excitation temperature
is not electron temperature; velocity sigma is neither mean flow nor directly gas temperature.
The individual method guides retain their detailed physical scope.

## 3. View existing spectra without computing

- [Chinese offline scenario index](../../reports/m1_scenario_pipeline_20261007_v0.1.0/review/index.zh.html)
- [English offline scenario index](../../reports/m1_scenario_pipeline_20261007_v0.1.0/review/index.en.html)
- [Chinese dual-width methods and figures](../m1/m1_dual_width_recovery.zh.md)
- [English dual-width methods and figures](../m1/m1_dual_width_recovery.en.md)

Scenario `review/native-spectra.png` shows means/noisy counts,`paired-fits.png` shows paired
fits and `recovery-diagnostics.png` shows recovery diagnostics. SVG copies are available.
Offline HTML does not continuously validate files; terminal status checks state/input/output
hashes without recomputing spectra. `saved_counters` are historical, not work repeated now.

## 4. Change parameters and generate a simulation

The new [entry configuration](../../configs/simulate/ar_i_m1_code_ready_v0.1.0.yaml) binds a
scenario configuration and SHA-256 plus two saved directories and their state hashes.
Physical parameters remain in the [existing scenario configuration](../../configs/simulate/ar_i_m1_scenario_pipeline_v0.1.0.yaml).

Do not edit files already used by frozen studies. Copy both configurations into new versions
under `configs/simulate/`, retaining resolvable relative paths, then:

1. Change `pipeline_id` and desired parameters in the new scenario file.
2. Set the new entry file's `scenario_config` to that scenario filename.
3. Obtain `Get-FileHash -Algorithm SHA256 <new-scenario.yaml>`, lowercase the digest and
   prefix it with `sha256:` in `scenario_config_sha256`. This deliberately records your
   edited configuration; do not rewrite parent/output hashes merely to bypass an error.
4. Check the new entry and explicitly run into a fresh directory:

```powershell
./Run-ArSpecTwin.ps1 -Config configs/simulate/my_code_ready.yaml
./Run-ArSpecTwin.ps1 -Action execute -Config configs/simulate/my_code_ready.yaml -OutputDirectory reports/my_new_run
./Run-ArSpecTwin.ps1 -Action status -OutputDirectory reports/my_new_run
```

| Scenario field | Units/meaning | Caution |
|---|---|---|
| `excitation_temperature_K` | K;M1 excited-population parameter | Not electron temperature |
| `total_upper_column_density_m2` | m⁻²;total column of the model upper-level set | Not electron volume density |
| `velocity_sigmas_m_s` | m/s;synthetic LOS velocity sigmas,max4 points | Positive increasing,within existing support |
| `source_background_amplitude_W_m2_sr_m` | W·m⁻²·sr⁻¹·m⁻¹;source background spectral radiance | Propagated through instrument,not output count offset |
| `response_tilt_fraction`,`background_slope_fraction` | Dimensionless tilts | Existing functions/pivots apply |
| `reference_exposure_s` | s;reference mean exposure | Not necessarily selected exposure |
| `policies`,`execution_policy_id` | Exposure constraints and one execution policy | Infeasible policies retained,no automatic substitution |
| `noisy_replicates`,`noise_mode`,`random_seed` | Repetition count,noise mode,seed | Each point also has one off mean |
| `max_nfev`,`max_forward_calls_per_attempt`,three `maximum_*` | Per-start and total call ceilings | Not wall-clock guarantees |

The default has two velocity points,each with two noisy observations plus one off mean:
6 observations,12 model branches,36 starts. Declared CPU ceiling6,optimization-forward
ceiling14400. Check reports declared ceilings; full preparation validates parameter support
and derived budgets. New execution does not depend on saved demo assets, but still needs
the legitimate parent physical context, atomic snapshot, instrument and support provenance.

## 5. Outputs, failures and debugging

The output contains `scenario-pipeline.inputs.json`,`.state.json`,`.manifest.json`,NPZ,
native observation packets under `observations/`,and figures/bilingual reports under
`review/`. Parameter/start CSVs retain SI units. Process termination is not proof every fit
succeeded; read the state.

| Condition | Behavior |
|---|---|
| Existing output or a child inside either bound frozen example | Refuse before writing;no overwrite/resume or change to old inventories |
| Configuration hash mismatch | Check the intended new version;no automatic rebinding |
| Missing/changed parent,atomic or instrument input | Restore correct provenance;do not fabricate values or loosen checks |
| Infeasible exposure or failed CPU comparison | Retain blocked slots;no substitute observations or reseeding |
| Boundaries,limited starts or partial failures | Preserve states/results;not all-converged success |
| `failed` | Python CLI exits1;inspect saved error/state,no retry |
| Entry/configuration blocked | Python CLI exits2;PowerShell throws and shows JSON reason |

Malformed YAML or saved-state structure also returns `blocked` without repairing originals.
Output protection compares configured example paths without requiring assets to exist,so
saved demonstrations do not become scientific dependencies of new scenario execution.

Execution is one synchronous task returning JSON when finished. No new background queue,
percentage progress or automatic recovery. Query quiescent/terminal directories:concurrent
reads during active writes can encounter incomplete inventories.

Equivalent Python entry;relative arguments resolve against its calling working directory:

```powershell
./.venv/Scripts/python.exe -B -X utf8 -m workflows.run_code_ready check
./.venv/Scripts/python.exe -B -X utf8 -m workflows.run_code_ready execute --directory reports/my_other_run
./.venv/Scripts/python.exe -B -X utf8 -m workflows.run_code_ready status --kind dual_width --language en
```

## 6. Runtime and data boundaries

Observed local runtime:Python3.13.15,NumPy2.5.3,SciPy1.18.1,Matplotlib3.11.1,Pydantic2.13.5,
PyYAML6.0.3,Typer0.27.2,ArSpecTwin0.1.0. Supported Python:`>=3.12,<3.14`;dependency constraints
remain in [pyproject.toml](../../pyproject.toml). This is an environment record,not a complete
dependency lock or a cross-machine compatibility test.

Use the existing `.venv/Scripts/python.exe` locally without reinstalling. On a different
machine,create a separate environment and install declared dependencies;copied virtual
environments are not a general installation method. The code wheel excludes scientific
snapshots/configurations/results and is not an automatically redistributable data bundle.
Existing provenance/right declarations remain applicable.

Boundaries remain modular:

- The [native observation packet](../../src/arspectwin/infer/m1_observation_inputs.py) carries
  `pixel_centers_m`,`pixel_edges_m`,`observed_counts`,`sigma_counts`,`usable_mask`,`exposure_s`.
  True parameters,expected spectra and previous estimates do not enter optimizer packets.
- That packet currently permits only `simulation_development/software_fixture` source tags.
  Do not relabel experimental CSVs as simulation packets. Experiments use the separate
  [intake protocol](experimental_data_intake.md),[manifest/header templates](../../configs/experiments/README.md)
  and existing experimental-context adapters.
- Original modules still own generation,inference and display. The entry adds no experimental
  authorization,calibration/variance bypass or empirical-validation claim.

## 7. Checks and next work

Targeted tests use miniature software fixtures with the actual coordination/preparation/
saved-state/packet logic. Expensive physical generation/fitting is explicitly substituted;
these are not scientific datasets. Final actual read-only entry checks,PowerShell invocation,
saved-output protection and software checks are recorded in the [delivery receipt](../../reports/code_ready_evidence_20261020_v0.1.0/execution-receipt.json).
No historical scientific replay,default changes or dependency installation. No full-suite
regression or release certification is claimed.

Overall:this consolidates existing algorithms/research scripts into common local operations
and paired usage instructions. Next:an internal code-preparation delivery inventory and
lightweight examples separating code,configuration,data dependencies and saved outputs.
No repeated width/pixel scan or M2 model rewrite in this entry.
