# M1 config-driven new-scenario simulation and recovery

Stage129, 2026-10-07. Chinese version: [中文](m1_scenario_pipeline.zh.md).

## Purpose

Advance a new configuration through saved spectra, exposure planning, observations, paired recovery
and a readable result index without manually wiring research scripts. This is a coordinator, not a
new physical process. It preserves the frozen three-point demonstration and reuses existing CPU
transport, count constraints, detector sampling, width recovery and synthetic scoring kernels.

Existing planned-exposure jobs require an entire earlier exposure-study directory. This coordinator
uses their underlying kernels directly. It neither fabricates that study's manifests nor runs
unnecessary intermediate noise/exposure studies to obtain an old file format. Its method and output
directory are independent.

## One-command execution

Run at the project root; the destination must not exist:

```powershell
.venv\Scripts\python.exe -X utf8 -m workflows.run_scenario_pipeline execute configs\simulate\ar_i_m1_scenario_pipeline_v0.1.0.yaml reports\my_new_scenario_run
```

`execute` prepares and explicitly runs once. No overwriting, implicit resume, retries, replacement
draws or continuation of an older task. Outputs include `review/index.zh.html` and
`review/index.en.html`, offline reports that can be opened in a browser. They are not a new HTTP
service and do not modify the earlier demo homepage. Markdown, PNG/SVG and CSV are also saved.
Opening a report never computes.

Separate preparation, execution and inspection:

```powershell
.venv\Scripts\python.exe -X utf8 -m workflows.run_scenario_pipeline prepare configs\simulate\ar_i_m1_scenario_pipeline_v0.1.0.yaml reports\another_new_run
.venv\Scripts\python.exe -X utf8 -m workflows.run_scenario_pipeline run reports\another_new_run
.venv\Scripts\python.exe -X utf8 -m workflows.run_scenario_pipeline status reports\another_new_run
```

Preparation reads configurations/metadata, checks hashes and declares all planning, observation,
branch, start and budget slots. It does not decode NPZ, build a forward, draw or fit. Terminal
`status` verifies inputs, lifecycle and output inventory/hashes; it is not another scientific run.
Offline HTML does not perform live validation. Use terminal inspection to verify output integrity.

## Configuration and budgets

The [example configuration](../../configs/simulate/ar_i_m1_scenario_pipeline_v0.1.0.yaml) contains:

| Section | Meaning |
|---|---|
| `parent_recovery_directory`, `parent_manifest_sha256` | Exact inherited physical snapshot, instrument, continuum basis, supports and CPU-tolerance provenance |
| `source_state` | Explicit synthetic excitation temperature, upper-state column density, source background, response tilt and background slope |
| `velocity_sigmas_m_s` | Synthetic line-of-sight velocity-distribution sigma, not mean flow or measured data |
| `reference_exposure_s` | CPU expectation's reference duration for linear exposure scaling |
| `policies` | Every exposure policy, candidate duration and rejection reason |
| `execution_policy_id` | The only policy used for sampling/fitting; others are planning-only controls |
| `noisy_replicates`, `noise_mode`, `random_seed` | One ideal off row and declared noisy draws per point; entropy includes point/draw identifiers |
| `max_nfev`, `max_forward_calls_per_attempt` | Per-start numerical budgets |
| Three `maximum_*` fields | Explicit total CPU, optimizer-start and iterative-forward ceilings |

Synthetic sources must be strictly inside the existing velocity-law support. Supports and starts
are not chosen from the new truth. Both laws use the same three support-fraction starts, with their
third coordinate separately expressed in m or m/s. Configuration/parent identities are captured
before loading and rechecked afterward: changes during loading cannot be rebound as original hashes.
Unknown fields such as `resume` are rejected; no alternative source or wider support is selected.

Declared worst-case budget for this example:

| Item | Ceiling |
|---|---:|
| Backend builds | 1 |
| CPU source generation / fast source checks | 2 / 2 |
| Mean scaling rows | 2 |
| Noisy draws | 4 |
| Model branches / optimizer starts | 12 / 36 |
| Iterative forward calls | 14400 |
| Preselected endpoint CPU checks | 4 |
| Total CPU propagations | 6 |

Insufficient ceilings are rejected before destination creation. Counts are not wall-time promises
or benchmarks. Exact inherited data/code hashes are preserved. No new atomic, cross-section,
calibration or experimental data are added.

## Physics and software chain

```mermaid
flowchart TD
    A[Versioned scenario configuration and source hashes] --> B[Prepare all slots and worst-case budget]
    B --> C[Explicit single run]
    C --> D[CPU lines + source continuum + fixed instrument + dark counts]
    D --> E[Fast/CPU admission with inherited tolerances]
    E --> F[All exposure policies and rejection reasons]
    F --> G[Only the declared execution policy]
    G --> H[Scale pre-ADC expectation and rebuild count weights]
    H --> I[Ideal off row + declared shot/read draws]
    I --> J[Six-field native observation packet]
    J --> K[Wavelength/velocity laws: same observations, weights and mask]
    K --> L[Preselected off endpoint CPU checks]
    L --> M[Truth read for scoring only after every fit returns]
    M --> N[Arrays, SI tables, starts, figures and bilingual navigation]
    E -. Rejected .-> O[Retain blocked slots; no sampling or fabricated spectra]
    F -. Infeasible .-> O
    I -. Failed or saturated .-> O
    O --> N
```

Scope is the declared M1 Gaussian source, fixed nominal instrument and linear expectation detector.
The inherited air-wavelength convention and constant-index approximation for velocity width are
retained, not presented as a new exact air-dispersion treatment. Linear scaling includes dark once;
read-noise variance is not scaled by exposure squared. Existing ADC/saturation sampling rules remain.

The exposure target concerns the strongest net-expectation pixel in the fixed fit mask. Every native
pixel, including bad and out-of-fit pixels, participates in full-well protection. Engineering noise
headroom is not an exact saturation probability, confidence level or parameter-precision guarantee.
Source background passes through response, broadening and pixel integration, rather than being an
arbitrary constant added to final detector counts.

Recovery receives native centers, edges, counts, sigma, mask and exposure arrays plus fixed supports
and instrument context. Generation parameters, seeds, CPU means and old fitted estimates are absent
from the optimizer request. Truth enters post-fit error scoring only. Saved residuals use
`(prediction-observation)/saved_sigma`; out-of-fit entries remain NaN, never zero-filled. Off sigma is
a fixed development weight, not the actual random standard deviation of a noise-free off row.

Excitation temperature is not electron temperature. Velocity sigma is neither gas temperature nor
mean flow. Width errors are compared as equivalent wavelength sigma at the declared display pivot;
different native units are never directly subtracted.

## Failure retention and debugging

| Condition | Behavior |
|---|---|
| Source drift, overlapping output, invalid config or insufficient budget | Reject preparation or terminate failed; no replacement source or overwrite |
| Fast/CPU source admission fails | Preserve source metadata/arrays; block corresponding plans, observations and branches |
| Infeasible exposure or no eligible candidate | Preserve all plans/reasons; no undeclared fallback duration |
| Failed or saturated draw | Keep the observation slot, error and available counts; no replacement draws or strongest-pixel deletion |
| Boundary solution, exhausted budget or endpoint CPU rejection | Keep branch/start records and finite diagnostics; never relabel as interior convergence |
| Interruption or execution exception | Checkpoint generated arrays; mark pending slots failed; inspectable terminal state, no automatic replay |

Unexecuted planned observations have null report exposure and NaN packet exposure, explicit
nonexecution markers rather than fabricated durations. Control policies declare plans only, not
observations. Execution-policy observations and paired branches are predeclared and retained when
blocked. Source means and each realized observation are checkpointed before subsequent failures.

New implementation: [coordinator](../../src/arspectwin/simulate/m1_scenario_pipeline.py),
[saved-report layer](../../src/arspectwin/simulate/m1_scenario_pipeline_report.py),
[CLI](../../workflows/run_scenario_pipeline.py) and [tests](../../tests/test_m1_scenario_pipeline.py).
No notebook-only algorithms. The renderer reads saved arrays and uses original native edges for
steps, with no new transport, sampling or fitting. Its index is independent of the earlier HTTP
demo; no web execution buttons or background scientific jobs were added.

74 scoped tests passed (21 new coordinator contracts, 53 related numerical/planning checks),47.78s.
Strict typing of three production files, Ruff, formatting and CLI help passed. Tiny numerical arrays
are software fixtures, not invented atomic or experimental data. The stage evidence directory holds
actual execution, array comparisons and manual layout review; no full-suite or old-study replay.

## Actual execution in this stage

New source configuration: excitation temperature15500K, upper-state column density1.05×10¹⁰m⁻²,
velocity sigmas8500/10500m/s. Both CPU reference sources passed fast-backend admission. The execution
policy selected0.4s at both points; both60000counts control plans were `infeasible_interval`, with no
control observations or fabricated results.

Six new observations: one ideal off row and two shot_read rows per point;4096native pixels and
1365usable in650–950nm each. All12paired branches/36starts converged in the interior. Actual calls:
1backend build,2generation CPU propagations,2fast source checks,2mean scalings,4noisy draws,
2032iterative forwards and4preselected off endpoint CPU checks. All4endpoints passed; maximum L2
7.3141×10⁻⁵ and active maximum7.3846×10⁻⁴, within declared10⁻³/7×10⁻³. The other8noisy endpoints
were not independently CPU-checked.

| Synthetic velocity sigma / m/s | Off estimate / m/s | Noisy draw1 / m/s | Noisy draw2 / m/s | Noisy mean / sample SD, m/s |
|---:|---:|---:|---:|---:|
| 8500 | 8508.616 | 8769.573 | 8590.876 | 8680.224 / 126.357 |
| 10500 | 10507.029 | 10502.937 | 10381.920 | 10442.428 / 85.572 |

Each noisy group has n=2: means/SD describe these saved draws only, not confidence intervals or
population-bias evidence. Six positive paired cost differences do not establish model probabilities
or significance. Execution146.964s includes science, checks, persistence and rendering, excludes
preparation and is not a benchmark.

Saved72SI-parameter rows,36start rows,6paired-cost rows,4planning rows, three PNG/SVG figure pairs and
bilingual MD/HTML. Three actual PNGs were manually inspected without title/axis/legend overlap.
HTML links were checked for local file existence; actual browser UI testing is not claimed.
200–1100nm is the nominal detector band; only this example's declared Ar I lines and source background
are included, not a complete species-emission library. Native steps do not increase spectral resolution.

The run binds694sources;900prior demo bindings and101prior science files were byte-preserved.
All six packet/result fields were elementwise identical; residual sign and out-of-fit NaN were
checked. The old three-point baseline was not replayed. The renderer's pending-manual-review receipt
remains unchanged; manual review evidence is separate, preserving the scientific archive.

- [English result report](../../reports/m1_scenario_pipeline_20261007_v0.1.0/review/results.en.md)
- [English offline index](../../reports/m1_scenario_pipeline_20261007_v0.1.0/review/index.en.html)
- [Chinese offline index](../../reports/m1_scenario_pipeline_20261007_v0.1.0/review/index.zh.html)
- [Execution and native-array checks](../../reports/m1_scenario_pipeline_evidence_20261007_v0.1.0/execution-receipt.json)
- [Scoped software checks](../../reports/m1_scenario_pipeline_evidence_20261007_v0.1.0/software-checks.json)

## Overall progress and next step

The existing kernels now support an entire new-scenario run, rather than only viewing the older
three points. Actual selected exposures and recovery values are recorded in the independent result
manifest and execution receipt. Synthetic errors are not experimental accuracy.

Next: connect a platform new-workflow task entry with explicit execution, budget preview, status and
new-report navigation. The scientific layer will reuse this coordinator; UI wiring must not replay
this stage's completed scenarios.
