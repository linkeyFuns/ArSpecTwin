# ArSpecTwin Low-Temperature Plasma Spectroscopy Software Manual

**Document:** 1.0, research prototype　**Date:** 2026-11-15  
**Software:** 0.1.0 (`pyproject.toml`)　[中文](ArSpecTwin_软件说明书.zh.md)

## 1. Purpose and scope

ArSpecTwin is a research platform for optical emission spectroscopy (OES) forward modelling and conditional inverse analysis. It combines atomic data and collision processes to calculate state populations, line radiation, a source spectrum and an instrument-pixel spectrum. Its current principal case is neutral argon (Ar I); an aggregate Ar⁺ and wall-process branch exists as an optional research workflow.

This manual covers intended functionality, present implementation, operation, inputs, outputs and limitations. It is a project snapshot, not a commercial release or a claim of certification against a particular standard. Web, command-line and research workflows do not necessarily expose the same capabilities.

## 2. Intended capabilities and present status

| Capability | Intended use | Current status |
|---|---|---|
| Atomic and collision data | Record levels, transitions, cross sections, units and provenance | Local datasets and source bindings exist; some inputs remain physically unreviewed. [Progress](../progress.md) |
| Electron rates | Average cross sections over an electron energy distribution and construct forward/reverse processes | Maxwellian examples and exact temperature nodes exist; arbitrary self-consistent EEDF is not established |
| CR populations | Assemble a collision–radiative matrix and solve steady populations | Conditional 15-state, 139-process Ar model is used in existing forward workflows |
| Spectra and instrument | Calculate line radiances, line profiles, instrument response and pixel counts | 29-branch generic-instrument examples exist; configurable exposure/noise depends on entry |
| Local interface | Submit simulations, inspect status and download artifacts | Configured noninteger-temperature and integer-temperature pages exist |
| Provenance and results | Retain request, status, results and source identities | Versioned folders and hashes exist; not a universal database or automatic cross-machine migration |
| Inversion | Compare an observation with candidate spectra and rank parameters | Finite-library, discrete-temperature synthetic retrieval exists; not general continuous-Te inversion or validated experimental accuracy |
| Ion/wall processes | Represent ionization, wall losses and neutral return | Optional 16-state research branch with limited synthetic cases; not the default web model or self-consistent spatial/charge transport |
| Experimental integration | Accept calibrated spectra and compare with simulations | Intake contracts and adapter research exist; end-to-end measurement validation remains work for the actual instrument |
| More species and domains | Extend models and diagnostics after review | Future direction; present argon examples do not establish coverage for all OES gases or wavelengths |

Implementation, numerical consistency, physical-data review and experimental accuracy are separate claims.

## 3. Environment and project layout

Python 3.12–3.13 is specified, with NumPy, SciPy, Matplotlib, Pydantic, PyYAML and Typer; see [project configuration](../../pyproject.toml). Commands below target Windows PowerShell and the existing `.venv-engineering-20261023`. The web interface binds to loopback; the integrated example uses ports 8770–8772, with the actual URL printed at startup.

| Location | Contents |
|---|---|
| `src/arspectwin` | Physics, instrument, inversion, data and platform code |
| `configs` | Request, platform and instrument configurations |
| `workflows` | Executable workflows |
| `data` | Local data and provenance; some sources have separate terms |
| `reports` | Versioned runs, numbers, figures and verification records |
| `docs`, `tests` | Bilingual documentation and targeted/regression tests |

Existing environment and source files are prerequisites. A copied result directory alone does not guarantee replay on another machine because manifests may bind absolute paths and historical files. Restricted OpenADAS material was reviewed for personal offline use and is not included in the platform or distribution; see [source record](openadas_personal_review_20261103.en.md).

## 4. Model and limitations

The general chain is **parameters and sources → rate coefficients → CR matrix → steady populations → line radiation → source line profiles → instrument response and pixel integration → optional noise and outputs**. Some workflows reuse saved intermediate results.

The 15-state case contains the ground state, four 4s and ten 4p states. Electron temperature, density, escape factors and onset policy are inputs. `zero_onset` and `clipped_table` are alternative threshold-handling assumptions, not bounds on physical truth. Escape factors are prescribed; zero is a mathematical boundary, not a radiation-transport solution. Missing stepwise processes and unreviewed inputs remain limitations. Small solver residuals measure numerical consistency rather than experimental accuracy.

The optional 16-state branch distinguishes closed total-nuclei and open-supply wall closures. Electron density remains prescribed; it is not a self-consistent quasineutral, energy and spatial-transport solution. See [wall boundary guide](../m2/m2_wall_boundary_20261103.en.md).

## 5. Quick start: configured local platform

From the project root in PowerShell:

```powershell
.\Start-ArSpecTwin-Configured.ps1 -CheckOnly
.\Start-ArSpecTwin-Configured.ps1
```

The first command prints a launch plan only. The second creates a new session and starts local services. Historical source checks can take minutes. Open the printed hub URL, then select the configured spectrum page, or append `/configured/index.en.html` (`/configured/index.zh.html` for Chinese). Browsing does not submit a calculation.

1. Select Te = 2.25, 2.5 or 2.75 eV.
2. Enter electron density, both escape factors and the onset policy.
3. Explicitly submit, then wait for completion or failure.
4. Inspect the request, diagnostics and spectrum and download registered artifacts.
5. After work finishes, stop the session using the hub control.

These are saved exact-rate nodes, not continuous interpolation. The example instrument covers 650–1100 nm with 8192 pixels and 0.1 s exposure; its output is deterministic expected counts. See [startup guide](configured_startup.en.md) and [configured calculation guide](configured_web.en.md) for the actual validation scope. Recorded historical service URLs and process IDs may no longer be live.

## 6. Inputs and units

| Input | Meaning | Existing examples |
|---|---|---|
| `temperature_eV` | Electron temperature, eV | Integer demo 1, 2, 3, 4, 5; configured noninteger entry 2.25, 2.5, 2.75; not a continuous range |
| `electron_density_m3` | Electron density, m⁻³ | 10¹⁵–10¹⁷ m⁻³ in these examples |
| `beta_1s4`, `beta_1s2` | Prescribed dimensionless escape factors | 0–1 |
| `onset_policy` | Cross-section onset handling | `zero_onset` or `clipped_table` |
| `exposures_s` | Exposure duration(s), s | Integer demo: 1–8 positive finite values; configured noninteger web example: fixed 0.1 s |
| `noise_seed` | Random seed | Nonnegative integer in integer demo; noninteger web example returns deterministic expectation |

The integer demonstration uses source wavelengths 640–1200 nm and a 650–1100 nm, 8192-pixel instrument with Gaussian FWHM 0.1 nm, dark counts, read noise and 16-bit quantization settings. These are model assumptions rather than calibration of a particular spectrometer. See [integer simulation guide](../m2/m2_simulation_demo.en.md).

## 7. Command-line operation

Use a fresh output directory for each run. The integer demonstration can run the existing configuration or a separately copied and edited JSON request:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.run_m2_simulation_demo configs/m2_simulation_demo.json reports/my_m2_run_001
```

The noninteger workflow reuses saved rate coefficients and combines them with explicit density, escape factors and policy:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.run_m2_noninteger_node configs/simulate/ar_i_noninteger_node_example_v0.1.0.json reports/my_noninteger_run_001
```

See [noninteger node guide](noninteger_node.en.md) for the JSON contract, actual run examples and limitations. Rejecting existing output directories protects earlier artifacts; failed runs must not be presented as completed results.

## 8. Understanding outputs

Inspect task status and request snapshot before interpreting plots.

| Artifact | Interpretation |
|---|---|
| `*.manifest.json`, task state | Completion/failure and bound source/output identities |
| Request snapshot/config | Parameters and instrument context used for this run |
| `population.csv` | State populations; distinguish normalized fractions from absolute densities |
| `lines.csv` | Integrated line radiances and transitions |
| `spectra.npz` | Source/pixel spectra and other arrays defined by the particular task; consult its guide for keys and units |
| `frames.csv` | Per-frame exposure, peak and saturation summary in the integer multi-exposure demo |
| PNG/SVG and result text | Presentation and export; verify scientific conclusions against numerical data and configuration |

Historical figures must be checked against the current [project figure style](../scientific_figure_style_20261030.zh.md) before reuse or delivery. Preserve original data and outputs; create new versions for revisions.

## 9. Saved comparisons and retrieval

Saved five-temperature spectra, noninteger nodes, mechanism and mixing comparisons, residuals and example pages are available through the relevant recorded interfaces. A running session's task list is not necessarily repopulated automatically after restart; saved files remain in their task directories.

Finite-library retrieval ranks candidates under its specified model and observation assumptions. Temperature rank does not establish unique recovery of electron density and both escape factors. In the saved 2.5 eV holdout comparison, fixed brightness and freely adjusted overall brightness can select different nearest nodes; this is not continuous temperature measurement. See [holdout](../m2/m2_te2p5_holdout.en.md) and [retrieval guide](../m2/m2_retrieval_platform.en.md).

Real spectra require an explicit wavelength axis, intensity units, instrument response, exposure, dark/background treatment, saturation/bad-pixel mask and noise or uncertainty before selecting an adapter and comparison method. [Experimental intake](experimental_data_intake.md) documents preparatory interfaces; synthetic performance must not be reported as experimental performance.

## 10. Planned work

- Review collision inputs, missing channels, threshold and escape assumptions, recombination and wall inputs; validate the applicability of optional ion closures.
- Calibrate actual wavelength, line-spread function, response, exposure and uncertainty; complete traceable experimental data comparisons.
- Expand inversion only with stated domains and investigate noise, model mismatch, parameter correlation and identifiability on independent data.
- Consolidate stable entry points, reopening of saved results, installation, portability, full-system testing and maintenance.
- Extend species and wavelength ranges after the required data, physical modelling and validation are available.

These are directions, not claims that the capabilities are already delivered.

## 11. Troubleshooting

| Symptom | Action |
|---|---|
| Missing environment or compatibility inventory | Check the project directory and prepared environment against [startup guide](configured_startup.en.md). |
| Slow startup | Source validation and archive indexing can take minutes; inspect session state and logs. |
| Port occupied | Identify the current service and its owner; do not take over or terminate an unknown process. |
| Output directory already exists | Select a new directory; preserve previous and failed runs. |
| Input rejected | Check the entry's temperature nodes, units, finite values, beta range and policy string. |
| Source hash mismatch | Inspect the recorded role and source; do not replace the expected hash merely to pass validation. |
| Truncated or saturated spectrum | Check source versus detector range, exposure, full well and saturation masks. |
| Previous task absent from list | Some lists are process-local; use the relevant saved-results/history workflow and task directory. |
| Similar shapes for different parameters | Inspect residuals, parameter profiles and assumptions; candidate rank alone does not establish uniqueness. |

## 12. Verification and maintenance

This manual was assembled from project configuration, implementation entry points and recorded project evidence. Historical test counts and scientific results are reports from their corresponding stages; writing this manual did not rerun the full test suite or calculations. For later changes, record actual commands, environment, results and untested scope. Preserve original inputs, failed artifacts, historical versions and user data.

Key references: [integer simulation](../m2/m2_simulation_demo.en.md), [configured startup](configured_startup.en.md), [noninteger nodes](noninteger_node.en.md), [2.5 eV forward](../m2/m2_te2p5_forward.en.md), [2.5 eV holdout](../m2/m2_te2p5_holdout.en.md), [wall boundary](../m2/m2_wall_boundary_20261103.en.md), [project progress](../progress.md), and [experimental intake](experimental_data_intake.md). Maintain Chinese and English editions together and identify version, date, evidence and verification limits.
