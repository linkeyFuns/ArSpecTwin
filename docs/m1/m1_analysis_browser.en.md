# M1 read-only sensitivity and finite-path panel

Stage 95; updated 2026-10-04. [中文版](m1_analysis_browser.zh.md).

## 1. Delivered capability

A separate local panel links saved stage-93 sensitivity to stage-94 finite-path results.
Instrument, fit arm and declared step select SI parameters, native predictions, actual versus
linear changes and bound violations in one page. No physical process, fit, weak direction or
noise realization is newly calculated. There are no forward, optimizer or bound-retuning controls.
The current package represents one saved physical group, not three independent conditions or
an instrument-accuracy ranking.

```mermaid
flowchart LR
  A[Saved observation and fit] --> B[Stage 93: saved sensitivity]
  B --> C[Stage 94: saved finite paths]
  C --> D[Stage 95: hashes and array checks]
  D --> E[Instrument / arm / step]
  E --> F[SI parameters and original bounds]
  E --> G[Native spectrum / weighted changes / remainder]
  E --> H[All point statuses / CSV / original downloads]
```

## 2. Launch and reading order

From the repository root:

```powershell
.venv/Scripts/python workflows/serve_analysis_browser.py serve configs/datasets/ar_i_m1_analysis_browser_v0.1.0.yaml
```

[Chinese page](http://127.0.0.1:8774/index.zh.html) /
[English page](http://127.0.0.1:8774/index.en.html). Binding is restricted to `127.0.0.1`.
The old observation workbench is separate; its navigation link does not check availability.
The old launcher was not changed: `Start-ArSpecTwin.ps1` does not start this service.
Stop the service with Ctrl+C in its terminal.

1. Start with the joint arm and `t=-0.1`; inspect baseline and trial predictions.
2. If the spectra nearly overlap, inspect weighted actual and linear vectors plus signed remainder.
3. Read the SI table to see simultaneous parameter compensation.
4. Click each declared step to examine how approximation error changes with amplitude.
5. Switch to the fixed-shape arm. Its baseline is its own fit, not the joint-point ablation.
6. Inspect positive infeasible points and their unclipped `q>1` coordinates.

Language switching preserves profile, arm, point and display window via the URL `#` fragment,
not filesystem-query parameters. The configuration registers one saved result root; the panel
does not discover directories or automatically admit later results.

## 3. Saved inventory

| Item | Saved count / state |
|---|---:|
| Instruments | Three native grids: 2048, 4096, 8192 pixels |
| Paths | Three profiles × joint / fixed shapes = 6 |
| Declared slots | Nine per path; 54 total |
| Point status | Computed 41; baseline reused 6; infeasible 7 |
| Upstream fit status | Converged 5; boundary limited 1 |
| Sensitivity status | Accepted 6 |
| Path status | Completed 6; not all points are feasible |
| Nonzero computed-point linearity | Within rule 32; outside rule 9 |
| Baseline linearity | Not assessed 6 |
| New forward / CPU propagation / fit / noise draws in this panel | All zero |

The 2048/4096 full windows cover 200–1100 nm; the narrow 8192 window covers 650–950 nm.
The registered package still uses the existing Ar I 650–950 nm line collection. A full window
denotes instrument support, not inclusion of every atomic line from 200–1100 nm.
All original fits use the nominal 650–950 nm window with 683/1365/8192 native fit pixels.
The displayed fit window follows the actual masked pixel edges; endpoints may differ slightly
from nominal limits.

The 4096 joint path has infeasible `+0.01/+0.05/+0.1` points at the excitation-temperature upper
bound. The 8192 joint path has infeasible `+0.002/+0.01/+0.05/+0.1` points at the response-tilt
upper bound. Coordinates are retained, not clipped; no out-of-support prediction is displayed.
Excitation temperature is not electron temperature; the column scale is not electron density.

## 4. Scientific interpretation

The native spectrum displays saved expected counts `μ₀` and `μₜ`, not newly sampled noisy data.
Every native pixel is drawn as an edge-following step: no interpolation, common-grid conversion
or decimation. Display wavelengths convert m to nm; APIs and CSV retain SI units.

The actual weighted change is `δ=(μₜ−μ₀)/σ`, the linear vector is `tJv`, and the signed remainder
is `δ−tJv`. Weights, masks, Jacobians and directions are saved inputs. The panel performs only
view arithmetic: trial SI minus baseline SI, and saved actual minus saved linear vectors.
It does not rerun finite differences, SVD or threshold classification.

Saved relative error is `||δ−tJv||₂/||tJv||₂`; the current declared threshold is 5%.
At `t=0` it is undefined and displayed as “not assessed”, not “0% accuracy”. Saved actual and
linear `Δχ²` keep their signs and boundary first-order contributions.

Infeasible trial SI values and predictions are unavailable: table dashes, JSON `null`, empty CSV
fields. A numerical prediction failure can still have saved feasible candidate SI parameters;
those values, its error object and slot remain visible, while prediction metrics are unavailable.
Unavailable paths without native edges never receive inferred edges or fabricated curves.
These latter contracts were exercised with explicitly software-only fixtures; the current saved
scientific package has no numerical-failure points.

Fixed-parameter coordinate remapping can introduce floating-point roundoff differences, e.g.
`−1.39e−17`. Raw differences are retained, not interpreted as physical changes or blanket-zeroed.
Derivative-column cosines are vector angles, not parameter correlations. Numerical full rank
does not establish reliable confidence intervals.

## 5. Implementation and read-only contract

[Package module](../../src/arspectwin/datasets/m1_analysis_browser.py),
[workflow](../../workflows/serve_analysis_browser.py),
[configuration](../../configs/datasets/ar_i_m1_analysis_browser_v0.1.0.yaml),
[targeted tests](../../tests/test_m1_analysis_browser.py). Assets are package-native HTML/CSS/JS.

| GET route | Response |
|---|---|
| `/api/meta` | Identity, provenance, counts and independent statuses |
| `/api/profiles/{profile}/arms/{arm}` | Path and saved sensitivity |
| `/api/profiles/{profile}/arms/{arm}/points/{index}` | Declared slot, native arrays, SI parameters |
| `/exports/{profile}/{arm}/points/{index}.csv` | All native pixels for the point |
| `/exports/parameters.csv` | All 324 parameter rows |
| `/downloads/{name}` | Six explicitly allowed original artifacts |
| `/figures/{name}` | Two saved PNGs for separate local viewing |

Profiles/arms must be registered; indices must be canonical nonnegative integers in the declared
range. Arbitrary files, extra queries, traversal and unknown artifacts are rejected. Write methods
return 405. Same-origin loopback Host/Origin checks, no-store, CSP and nosniff are enforced.
This is not a multi-user authentication system or public-network deployment; do not expose it.

The original 283 sources, manifest and five outputs plus seven new module/config/workflow/test/
asset files yield 296 unique bindings. Every response rechecks hashes, including cached-array
views and exports. Changed/missing bindings return 409; the UI hides old plots and removes
download URLs. Restore a consistent version and restart; no scientific result is recalculated.
Hashes establish content identity/drift, not cryptographically signed provenance authenticity.

Source manifest SHA256:
`5b96d27be04c9949ff0abfd39cf33f8947bdeefdf5f71d9baa45014dbb1e1243`.
Final panel identity SHA256:
`44747d9ae559f8f730451878fa9f25d22a3a00483153d53485bef655ae9a26bc`.
Documentation and screenshots are not scientific-input bindings; documentation updates do not
regenerate frozen numerical files.

## 6. Executed checks and actual UI

**74 targeted tests passed:** 19 new panel tests and 55 sensitivity/path regressions. Ruff passed
for three new Python files and strict Mypy for two source files. Fixture numbers are not atomic,
calibration or experimental data. The actual 54 saved views and 54 native CSVs were checked:
258,048 pixel rows and 324 parameter rows. All six original downloads match saved hashes.
An actual 54-view read with forward construction/prediction, task execution, fitting and SVD
forbidden passed; all six monitored entrypoint call counts were zero.

Browser checks exercised all three profiles, both arms, positive infeasibility, zero step, language
state retention, full-window selection, stale-result disabling and service restoration. The actual
parameter download is byte-identical to the API export; SHA256:
`e7a6fbee20fbb2ed928b4326ea3f960b5e73aa265d33d0275d4575fb084bf249`.
The download wait was long and is not a model-performance measurement. Not all screen sizes or
browser implementations have been compatibility-certified.

![Restored English panel with fixed shapes](../../reports/m1_analysis_browser_evidence_20261004_v0.1.0/restored-fixed.en.png)

![Native baseline and trial spectra](../../reports/m1_analysis_browser_evidence_20261004_v0.1.0/narrow-native-spectrum.zh.png)

![Full instrument window without resampling or extending the line collection](../../reports/m1_analysis_browser_evidence_20261004_v0.1.0/resolution-full-native.zh.png)

Evidence: [display/export audit](../../reports/m1_analysis_browser_evidence_20261004_v0.1.0/display-export-audit.json),
[verification receipt](../../reports/m1_analysis_browser_evidence_20261004_v0.1.0/verification-receipt.json).
Further physics: [sensitivity guide](m1_observation_sensitivity.en.md),
[finite-path guide](m1_weak_direction_paths.en.md).

Routine content check:

```powershell
.venv/Scripts/python workflows/serve_analysis_browser.py check configs/datasets/ar_i_m1_analysis_browser_v0.1.0.yaml
```

Only an explicit `--receipt` triggers the complete display/export audit and writes a new receipt;
its destination must not exist and must be outside the frozen result root. Do not overwrite
existing evidence.

## 7. Overall progress and next capability

Simulation, generic instruments, frozen native data, multi-instrument fits, local identifiability,
finite spectral changes and interactive inspection are connected. This is an executable,
interpretable M1 development chain retaining provenance and failure states, not a certification
of physical accuracy for all low-temperature plasmas.

Next: a separate observation-task → sensitivity → finite-path → bilingual-report orchestration
entrypoint. Later tasks should produce registrable analysis packages without manual stage-by-stage
operation. Existing kernels and frozen tasks remain unchanged; the same six fits will not simply
be repeated.
