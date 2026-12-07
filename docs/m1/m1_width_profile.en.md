# Intrinsic-width profiles and same-reference shape compensation

Stage116; 2026-10-05. [中文版](m1_width_profile.zh.md). This separate diagnostic changes no old forward model, fit, bounds, platform page or saved result.

## 1. Question and new capability

The saved task's noisy observation1 has a joint width of21.7566 pm; observation3 hits the20 pm lower bound. Existing local Jacobian/SVD and finite weak-direction checks follow prescribed paths without reoptimizing nuisance parameters at each width. This stage adds a conditional width profile to distinguish observable width effects from compensating parameter changes.

Only saved joint_shapes references are used. Both modes share the same reference point, observed counts, standard deviations, mask, exposure and bounds:

| Path | Held fixed | Optimized |
|---|---|---|
| Frozen slice | Declared width; all other saved values | None |
| saved_shapes | Declared width; saved joint r/b | Excitation temperature, column density, background amplitude |
| free_shapes | Declared width | Those three plus response tilt r and background slope b |

saved_shapes is not legacy fixed_shapes with imposed`[0,0.05]`. It holds each observation's saved joint shapes, giving a same-reference ablation of shape freedom. The legacy fit remains unchanged.

```mermaid
flowchart LR
    A[Completed task and CPU admission] --> B[Freeze sources / width grid / budget]
    B --> C[Read native observations and saved continuum basis]
    C --> D[Hold one width fixed]
    D --> E[Frozen slice]
    D --> F[saved_shapes: optimize 3 nuisance parameters]
    D --> G[free_shapes: optimize 5 nuisance parameters]
    E --> H[Objectives / compensation paths / native differences]
    F --> H
    G --> H
    I[Blocked or failed observations] --> J[Keep every grid slot and status; no imputation]
```

## 2. Definition and limitations

Use the original mask M and fixed saved standard deviations s:

\[
\chi^2(\sigma,\eta)=\sum_{i\in M}\left[\frac{\mu_i(\sigma,\eta)-y_i}{s_i}\right]^2,
\qquad P(\sigma)=\min_{\eta\in\text{original support}}\chi^2(\sigma,\eta).
\]

Each grid point uses two declared starts: saved-reference nuisance values and the original support-coordinate midpoint. The first four quantities retain logarithmic support coordinates; r/b retain linear coordinates. Width is assigned literally in SI and excluded from optimization. No continuation from the previous grid point, truth-valued or learning-based initialization is used.

Every attempt retains endpoint, convergence, actual calls, active bounds and errors. Budget exhaustion retains the best evaluated candidate with an explicit limited status. Numerical failures are not called convergence. The frozen slice is a feasible candidate, ensuring the selected candidate's objective is no worse than that slice. Finite local starts provide numerical upper bounds on global conditional minima, not a global-optimum guarantee.

The construction follows the fixed-parameter/nuisance-optimization idea in [Raue et al. (2009)](https://academic.oup.com/bioinformatics/article/25/15/1923/213246), without importing their model or code. No likelihood confidence threshold is transferred here. Fixed weights, a sparse grid, active bounds and backend approximation limit statistical interpretation. This stage computes no confidence interval or global identifiable/nonidentifiable binary verdict.

Plot Δχ² is relative to the saved joint reference, not forcibly zeroed at each curve's minimum. The manifest separately records difference from each mode's best declared grid point. Baseline differences near`−6.8e-13` remain recorded floating-point differences, not clipped zeros or scientific improvements.

## 3. Physics and resolution context

The inherited Ar I multiline spectrum, nominal Gaussian instrument response, continuum and linear detector chain remain unchanged. Excitation temperature is not electron temperature; column density uses m^-2; intrinsic sigma is a Gaussian standard deviation, not FWHM. No process, atomic/calibration data or noise realization is added.

The instrument covers200–1100 nm with4096 native pixels. The650–950 nm fit domain contains1365 pixels per eligible observation. Pixel spacing is219.727 pm; nominal ILSF FWHM is100 pm. Exposures remain0.1 s and0.125 s.

Under the inherited constant-Gaussian-width model:

\[
\sigma_{\rm comb}^2=\sigma_{\rm int}^2+
\left[\frac{\mathrm{FWHM}_{\rm ILSF}}{2\sqrt{2\ln2}}\right]^2.
\]

Increasing intrinsic sigma from20 to35 pm changes this combined Gaussian FWHM from110.535 to129.587 pm. It excludes subsequent rectangular pixel integration and is not a detector-level effective FWHM. Coarse sampling alone does not imply zero width information: known line centers, neighboring-bin proportions, multiple lines, signal levels and pixel phase can matter.

ILSF remains fixed. This is a conditional width diagnostic, not instrument calibration or independent estimation of both widths. The existing [Gaussian dual-width degeneracy](m1_ilsf_width_identifiability.en.md) remains applicable; no second width is released.

## 4. Budget and actual execution

The predeclared grid is`20,22.5,25,27.5,30,32.5,35 pm`, within unchanged20–35 pm bounds. Four observations×two modes×seven widths retain56 slots. Two noise-off source observations remain blocked, preserving28 null slots. The two noisy observations produce28 valid profile points and56 local optimization attempts, all with converged endpoints.

Each attempt has`max_nfev=80` plus an actual256-forward-call cap. [SciPy's documentation](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.least_squares.html) distinguishes optimizer counts from numerical-Jacobian calls, so wrappers count differencing and endpoint evaluations. Budget:≤56 attempts/14368 fast calls; actual1633. One backend build explicitly uses saved corners. Preparation decodes no arrays and performs no prediction or optimization.

No full CPU instrument propagation, fresh noise, training, learning evaluation or legacy-task fit occurs. Fast evaluations still run on the local CPU; zero full-chain propagation is not zero CPU work. Recorded CPU admission tolerances remain relative L2`1e-3` and active maximum relative difference`7e-3`. There is no new pointwise CPU check of the profile grid or global agreement claim. Reference predictions agree with saved endpoints at`rtol=1e-12, atol=1e-10 counts`.

653 provenance bindings cover saved task/data and new code. Guards record37 forbidden aliases,3 legacy optimizer aliases and5 builder aliases, including the cached entry. Forbidden calls/truth/expected-array reads are zero. The41 NPZ-item reads comprise6 original observable items,1 saved basis,2 saved result items and32 new plotting items.30.857 s is execution/plotting wall time, not a benchmark.

## 5. Results: shape compensation is not the dominant explanation here

All differences below use each observation's original joint reference:

| Original index | Saved width/status |22.5 pm, free_shapes |35 pm, frozen |35 pm, saved_shapes |35 pm, free_shapes |
|---:|---|---:|---:|---:|---:|
|1 (second row)|21.7566 pm/converged|0.690675|309.653044|309.017241|308.967347|
|3 (fourth row)|20 pm/boundary_limited|10.064382|481.134937|479.802010|479.432917|

Observation1's best declared grid point is22.5 pm, but remains0.691 worse than its original21.7566 pm reference; it is not a new optimum estimate. Observation3 still prefers20 pm within the declared grid. Increasing it to22.5 pm raises the profiled objective by10.064 even with all permitted nuisance parameters free.

At35 pm, free_shapes improves over the frozen slice by only0.686/1.702. Releasing r/b beyond saved_shapes adds only0.050/0.369. The large-width spectral differences are not eliminated. This supports a limited conclusion: under these fixed instrument assumptions, weights and bounds, response/background compensation is not the dominant width-profile degeneracy for these observations. It does not generalize to other conditions or exclude noise/instrument mismatch as a cause of the boundary result.

![Discrete profiles](../../reports/m1_width_profile_20261005_v0.1.0/width-profile-objectives.png)

Nearly overlapping blue/orange/gray curves are the result, not missing data. Nuisance adjustment only slightly reduces the width penalty. Lines connect declared points for readability, not computed intermediate widths. The right panel only explores upward from the lower bound and cannot locate an optimum below20 pm.

![Nuisance paths](../../reports/m1_width_profile_20261005_v0.1.0/width-profile-nuisance.png)

Parameters can nevertheless move: observation3's35 pm free_shapes candidate shifts excitation temperature from16339.9 to16865.7 K, r from−0.05147 to−0.01551 and b from0.21186 to0.17321 while the fit still deteriorates strongly. Those paths are not confidence intervals or real plasma changes.

![Native counts and spectral differences](../../reports/m1_width_profile_20261005_v0.1.0/width-profile-native-differences.png)

Left:750–753 nm native pixel stairs. Right:35 pm candidate minus saved reference, divided by original sigma—not candidate-minus-observation residuals. Connecting original pixel centers does not resample/interpolate the underlying data.

## 6. Software, execution and checks

- [Numerical core](../../src/arspectwin/identifiability/m1_width_profile.py): bounded coordinates, two starts, actual-call budget and preserved candidate/failure states.
- [Run-once provenance manager](../../src/arspectwin/identifiability/m1_width_profile_run.py): prepare/run/inspect, exclusive claim, per-slot saving, native arrays and CSV.
- [Saved-only figures](../../src/arspectwin/identifiability/m1_width_profile_figures.py): JSON/NPZ reads, three PNG/SVG families, no model calls.
- [Workflow](../../workflows/run_width_profile.py) and [predeclared configuration](../../configs/identifiability/ar_i_m1_width_profile_v0.1.0.yaml).

```powershell
.venv/Scripts/python.exe -X utf8 -m workflows.run_width_profile prepare configs/identifiability/ar_i_m1_width_profile_v0.1.0.yaml reports/my_new_width_profile
.venv/Scripts/python.exe -X utf8 -m workflows.run_width_profile run reports/my_new_width_profile
.venv/Scripts/python.exe -X utf8 -m workflows.run_width_profile status reports/my_new_width_profile
```

Completed directories cannot run again. Examples require fresh names. Status verifies state/output hashes without optimization. Interrupted/failed studies never auto-resume. Original observations/fits are not overwritten. Source drift before scientific execution leaves a failure manifest and every unexecuted slot.

Tests preceded implementation:24 new numerical/management tests plus64 related regressions,88 passed in8.70 s. Coverage includes exact compensation, ablation, literal widths, masks, bound rejection, failure retention, actual differencing budgets, drift and run-once behavior. Ruff on six files, strict Mypy on four sources and CLI help passed; no full-repository suite is claimed.

Artifacts: [Chinese result](../../reports/m1_width_profile_20261005_v0.1.0/width-profile.zh.md)/[English result](../../reports/m1_width_profile_20261005_v0.1.0/width-profile.en.md), [SI point table](../../reports/m1_width_profile_20261005_v0.1.0/width-profile-SI.csv), [state](../../reports/m1_width_profile_20261005_v0.1.0/width-profile.state.json), [execution receipt](../../reports/m1_width_profile_evidence_20261005_v0.1.0/execution-receipt.json), [software checks](../../reports/m1_width_profile_evidence_20261005_v0.1.0/software-checks.json).

## 7. Overall progress and next capability

The platform chain is operational. This stage adds an explanatory research capability rather than another browsing/replay check. The software remains a nominal-instrument simulation prototype, without electron-temperature or independently estimated dual-width claims.

Next: a switchable wavelength-dependent intrinsic-broadening interface, comparing velocity-domain Gaussian broadening against the current constant-wavelength width by ablation. First inspect existing broadening implementations; use separate modules, physical tests and explicit scope without modifying this frozen study or inventing calibration values.
