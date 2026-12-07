# Independent recovery under two intrinsic-width laws

Stage118; 2026-10-05. [中文版](m1_width_law_recovery.zh.md). This stage connects the previous velocity-width forward interface to bounded parameter recovery and executes a same-observation comparison. Existing tasks, frozen code and results remain unchanged.

## 1. From a forward comparison to parameter recovery

Stage117 held source parameters fixed and changed only the width law. Its velocity values followed a matching convention at800 nm; they were not fitted. Here, both models independently fit all six parameters so that line strengths, source background and response shape can adjust.

The aim is a reusable recovery interface and a record of hypothesis-dependent spectra, residuals and parameter shifts, not a forced declaration of a “true model” for old simulated observations. Both branches integrate native detector pixels; observations are not interpolated.

```mermaid
flowchart LR
    A[Saved4096-pixel observations/weights/masks/exposures] --> B{Independent recovery branches}
    B --> C[Constant wavelength sigma: m]
    B --> D[Constant LOS velocity sigma: m/s]
    E[Fixed100 pm instrument ILSF] --> C
    E --> D
    C --> F[Three declared starts/bounded six-parameter optimization]
    D --> F
    F --> G[Retain all attempts/bounds/failures/call counts]
    G --> H[CPU line-spectrum checks at selected endpoints]
    H --> I[Native counts/residuals/parameter shifts/line-width plots]
    J[Read-only old tasks/source hashes] --> G
```

## 2. Physical model and parameter meanings

Intrinsic profiles, atomic line strengths and the instrument operator follow the [width-law guide](m1_velocity_width.en.md). No new physical process is added in this stage.

The two intrinsic Gaussian standard-deviation laws are

\[
\sigma_{\lambda,j}=\sigma_{\lambda,0},\qquad
\sigma_{\lambda,j}=\lambda_j\sigma_v/c.
\]

The velocity law is a first-order Doppler approximation for a zero-mean Gaussian line-of-sight distribution; no bulk shift is fitted. For the fixed Gaussian ILSF,

\[
s_j^2=\sigma_{\lambda,j}^2+\sigma_{\mathrm{inst}}^2.
\]

The100 pm ILSF value is FWHM, whereas fitted wavelength or velocity widths are standard deviations. These quantities are not interchangeable. Response acts on the source before convolution and pixel integration. Continuum uses saved corner bases checked by the original task; dark counts are added once.

The six-coordinate domains are below. The first four support coordinates are logarithmic and the last two linear. Values are declared computational supports for this simulation study, not measured ranges.

| Parameter | Unit/meaning | Lower | Upper |
|---|---|---:|---:|
| Excitation temperature T_exc | K; effective upper-level population parameter | 13925.4217 | 20888.1326 |
| Effective upper-level column N_upper | m^-2; scale of selected upper-level populations | 5×10^9 | 2×10^10 |
| Constant-wavelength σ_lambda | m; common line standard deviation | 2×10^-11 | 3.5×10^-11 |
| Constant-velocity σ_v | m s^-1; replaces the third coordinate above | 6000 | 12000 |
| Source background amplitude B | W m^-2 sr^-1 m^-1 | 15000 | 45000 |
| Response tilt r | Dimensionless | -0.15 | 0.15 |
| Background slope b | Dimensionless | -0.25 | 0.35 |

The velocity domain is declared independently: old metre bounds are neither renamed nor automatically converted at a selected line. Each result includes mode-specific parameter names and units. At800 nm this velocity support corresponds to about16.01–32.02 pm, for illustration only. The two domains are not equivalent; a residual difference cannot be attributed exclusively to the law.

Excitation temperature is not electron temperature. Velocity width is not a heavy-particle thermal temperature and is not converted using an emitter mass. The6000–12000 m/s support is a development comparison domain, not a claim about typical purely thermal speeds in low-temperature plasma. N_upper is not an independently measured total argon density.

The task inherits air wavelengths and explicitly uses `air_constant_index_approximation`, neglecting refractive-index dispersion without silently converting to vacuum wavelengths. The atomic snapshot remains NIST ASD5.12, accessed2026-09-11, SHA-256 `5a1c04be247515078c503109972ba6b2e819f90a54dbcda4a3b04ffa0788a28f`. Source/version/date/hash provenance is inherited. This machine-parsed snapshot still requires human review; its license status remains unknown, not approved for external release.

## 3. Recovery method and budgets

Minimize the original masked weighted residual sum of squares:

\[
\chi^2(p)=\sum_{k\in M}\left[\frac{f_k(p)-y_k}{s_k}\right]^2.
\]

y, s and M are saved simulated counts, saved standard deviations and the original fit mask. Weights are not recomputed from the new prediction. Each eligible observation retains1365 fit pixels over650–950 nm. The original instrument covers200–1100 nm with4096 pixels and mean spacing219.727 pm; exposures are0.1 and0.125 s.

Each branch starts at uniform six-dimensional support fractions0.25,0.50,0.75. Positive coordinates use geometric interpolation and shape coordinates linear interpolation. Initialization reads no truth, learned prediction or saved fit. The saved joint fit is only a post-fit residual and parameter-shift reference.

SciPy `least_squares` uses bounded local TRF optimization, a two-point numerical Jacobian and linear loss; `ftol/xtol/gtol=1e-8`, `max_nfev=120` per attempt. Its `nfev` excludes extra numerical-Jacobian calls, so a separate400 actual-prediction cap per attempt includes numerical derivatives and the final endpoint prediction. See the [official SciPy documentation](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.least_squares.html) for method/counting conventions. Installed SciPy is1.18.1.

The lowest-cost retained candidate is selected and every start is preserved. A support coordinate within10^-4 of a boundary yields `boundary_limited`; maximum separation over0.1 between converged starts is recorded as inconsistent. Budget exhaustion, iteration limits and numerical failures have separate statuses. Already evaluated candidates may be retained diagnostically, never relabelled as converged. Agreement among three starts does not guarantee the global optimum; no confidence interval is computed.

## 4. Executed results

Four original observations×two laws retain8 branches and24 attempt slots. Original joint slots0 and2 have no saved estimate;4 branches and12 attempts remain `source_blocked`, without removal or invented fits. Observations1 and3 execute12 optimizer attempts, all meeting optimizer convergence criteria. Final branch statuses:3 interior convergences and1 intrinsic-width lower-bound result.

| Observation index | Law | Recovered intrinsic width | T_exc / K | χ² | Branch status |
|---:|---|---:|---:|---:|---|
| 1 | Constant wavelength | 21.756604 pm | 16037.842 | 1333.396968 | converged |
| 1 | Constant velocity | 8182.789900 m/s | 16049.679 | 1333.106451 | converged |
| 3 | Constant wavelength | 20.000000 pm | 16339.934 | 1315.623053 | boundary_limited |
| 3 | Constant velocity | 7524.593008 m/s | 16351.817 | 1311.409836 | converged |

Independent constant-wavelength starts reproduce old costs and boundary behavior: cost differences from the saved reference are approximately-7.73×10^-11 and0. Tiny last-digit endpoint differences are within optimization termination precision, not meaningful scientific shifts.

Velocity branches reduce χ² by0.290517 and4.213216 relative to the saved constant-width fit. Excitation temperatures increase by about11.84 and11.88 K; effective upper columns decrease by about0.06152% and0.18113%. These quantify assumption sensitivity for the same observations and fixed instrument, not errors relative to physical truth. Maximum support separation between converged starts in each branch is at most2.954×10^-5.

For observation3, an interior velocity solution does not prove that the width restriction has been eliminated. This law permits short-wavelength lines below20 pm and longer-wavelength lines above it, using a different domain. The old20 pm boundary result remains intact.

### 4.1 Native counts and residuals

![Native-pixel fits and saved-weight residuals](../../reports/m1_width_law_recovery_20261005_v0.1.0/width-law-recovery-fit.png)

Left panels show750–753 nm. Steps represent original detector pixels, not a continuous intrinsic profile. Right panels show `(fit−observation)/saved sigma` over650–950 nm. Most predictions overlap: differences are modest relative to noise in this example. Visual overlap alone does not establish physical equivalence.

### 4.2 Parameter shifts

![Six-parameter comparison](../../reports/m1_width_law_recovery_20261005_v0.1.0/width-law-recovery-parameters.png)

Except for the width panel, bar heights are changes from the saved joint fit, not error bars. The width panel gives absolute equivalent sigma at800 nm solely for unit comparison. Grey markers are old-width references, not constraints, confidence limits or initialization.

### 4.3 Linewise width pattern

![Recovered line standard deviations](../../reports/m1_width_law_recovery_20261005_v0.1.0/width-law-recovery-widths.png)

Blue is constant wavelength, orange is the recovered constant-velocity pattern; ranges are about19.01–24.90 pm and17.48–22.90 pm. Grey dashed lines show old fits. This is the assumed relation evaluated across12 lines, not12 independent line-width measurements.

## 5. Scope of numerical checks

Execution uses859 full fast predictions, including numerical Jacobians and attempt endpoints, plus4 endpoint line predictions and4 CPU line propagations. One builder reuses saved continuum corners. Preparation decodes zero arrays and performs zero forward/optimizer calls. Guards cover29 restricted aliases and20 CPU aliases, allowing only the new optimizer and endpoint CPU entry. There are24 NPZ item reads:9 old observation/basis/prediction items and15 new plotting items. No truth/target parameters, new noise, training or learned predictions are read or generated.

CPU checks use360001 source points over200–1100 nm,2.5 pm spacing, and an ILSF truncated-mass cap of10^-3. Maximum line-spectrum relativeL2 discrepancy is8.0405×10^-5 and maximum active-pixel relative discrepancy is2.1242×10^-3, below declared10^-3 and7×10^-3 tolerances. Matching dark counts are removed for the comparison.

This admits four selected line-spectrum endpoints, not the entire six-dimensional domain. It adds no full CPU continuum propagation or coarse/fine convergence sweep. Previous grid and saved-background checks remain inherited evidence without extending their conclusions.

The scoped suite passes90 tests (25 new,65 related,15.00 s), Ruff over6 files, strict Mypy over4 source files and CLI help. It is not a full-repository suite. Scientific execution takes23.027 s including persistence and plotting, not a throughput benchmark. There are675 input bindings,48 SI parameter rows,24 attempt rows and3 PNG/SVG families; all3 PNGs were manually inspected. See the [execution receipt](../../reports/m1_width_law_recovery_evidence_20261005_v0.1.0/execution-receipt.json) and [software receipt](../../reports/m1_width_law_recovery_evidence_20261005_v0.1.0/software-checks.json).

## 6. Interfaces, artifacts and use

Algorithms live in `arspectwin.infer.m1_width_law_recovery`, task contracts in `m1_width_law_recovery_run`, and figures read saved arrays only. No algorithm exists exclusively in a notebook. Configuration is `configs/infer/ar_i_m1_width_law_recovery_v0.1.0.yaml`. CLI commands separate preparation, one execution and read-only status; existing outputs cannot be overwritten or resumed.

```powershell
# Read the completed study without recomputation
.venv/Scripts/python.exe -X utf8 -m workflows.run_width_law_recovery status reports/m1_width_law_recovery_20261005_v0.1.0

# Only for explicitly requested new computation: use a nonexistent independent directory
.venv/Scripts/python.exe -X utf8 -m workflows.run_width_law_recovery prepare configs/infer/ar_i_m1_width_law_recovery_v0.1.0.yaml reports/width-law-recovery-new
.venv/Scripts/python.exe -X utf8 -m workflows.run_width_law_recovery run reports/width-law-recovery-new
```

The [result directory](../../reports/m1_width_law_recovery_20261005_v0.1.0) contains source/budget inputs, hash-bound state, detailed JSON,15-key NPZ, SI parameter/attempt CSVs, bilingual short reports and3 PNG/SVG families. Package and CLI paths are exercised; no new browser button or frozen-platform modification is claimed.

## 7. Overall progress and next step

The simulation track advances from switchable forward laws to named SI recovery with independent supports, bounded multistarts, endpoint CPU checks and visual comparison. Existing simulation/learning/recovery/archive platform entries remain usable. This capability is an independent research module, not yet a front-end integration.

Next: a controlled known-velocity simulation/recovery loop. Declare source parameters and a small velocity grid, generate explicitly labelled synthetic inputs with CPU line propagation, and compare recovery under matched/mismatched width laws with a fixed instrument. Separate generation metadata from recovery inputs; use truth only for post-fit scoring. Start with a small deterministic matrix, then consider noise and sampling extensions. This advances from old-observation sensitivity to recovery under a known generating model, without repeating this study's fits.
