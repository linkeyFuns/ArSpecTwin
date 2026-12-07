# Stage 120: paired noisy recovery on saved CPU expectations

## Purpose and place in the project

Stage 119 closed the declared-velocity source → deterministic counts → independent dual-law recovery chain.
This stage measures recovery scatter, width-law cost differences and nuisance-parameter compensation
after adding the existing detector noise. It is a controlled synthetic development study, not an
experimental accuracy assessment. No atomic process or new noise-free expectation is generated.

```mermaid
flowchart TD
    A[Stage 119 saved full-CPU expected counts] --> B[Fixed seeds: Poisson + read noise + ADC]
    B --> C[18 native observations: counts / weights / mask / exposure]
    C --> D[Constant-wavelength law: six-parameter recovery]
    C --> E[Constant-velocity law: six-parameter recovery]
    D --> F[Retain 36 branches and 108 start slots]
    E --> F
    F --> G[Six preselected endpoints: full CPU comparison]
    F --> H[Read synthetic truth only after all fitting returns]
    G --> I[Status ledger / paired costs / parameter errors / figures]
    H --> I
```

## Declared design and budget

| Item | Setting for this run |
|---|---|
| CPU means | Rows 0, 2 and 4 of the stage-119 observation packet; no fast self-control rows |
| Source velocity sigmas | 8000, 9500 and 11000 m/s, explicitly synthetic |
| Shared source | Excitation temperature 16500 K; upper-column density 1.1×10¹⁰ m⁻²; source background 30000 W m⁻² sr⁻¹ m⁻¹; response tilt 0.04; background slope 0.10 |
| Instrument | Air wavelengths 200–1100 nm; 4096 native pixels; fixed 100 pm Gaussian ILSF; exposure 0.1 s |
| Fitting window | 650–950 nm; inherited 1365 usable pixels and original masks |
| Seeds | 20261005 and 20261006; three replicates per seed at each velocity point |
| Matrix | 18 observations × two width laws = 36 branches, three predeclared starts each |
| Optimization caps | 120 function evaluations and 400 actual forward calls per start; actual calls include numerical Jacobians and final predictions, total cap 43200 |
| New CPU work | Both laws at the first replicate of the first seed at each point; six endpoints maximum |
| New expectations/training | Zero |

No resampling, changed band or support modification occurs. Velocity support is 6000–12000 m/s;
constant-wavelength sigma support is 20–35 pm. The other five supports are inherited unchanged.
The two domains are not asserted to be equivalent; their boundary effects remain explicit.

## Detector sampling and pairing

The existing `sample_m1_detector_counts` supports `off`, `shot_only` and `shot_read`.
This run uses `shot_read`: Poisson counts with saved CPU mean μᵢ, followed by independent
zero-mean read noise of standard deviation 3 counts, then 16-bit ADC clipping and rounding.
The full well and maximum code are both 65535, giving a one-count quantization step here.
The count-domain Poisson approximation and electronics parameters are simulation assumptions,
not a universal instrument calibration. The saved expectation already contains dark counts;
dark is not added again.

PCG64 uses SeedSequence entropy `[seed, source_observation_index, replicate_index]`.
One observation is drawn once and shared by both laws, including weights, masks and exposure.
No independent second draw is generated for the other model. NumPy version and entropy are recorded;
reproduction requires the same algorithm and compatible environment.

Inherited CPU-mean development weights are

\[
s_i^2=\mu_i+\sigma_\mathrm{read}^2+q^2/12,\qquad
Q(\theta)=\sum_{i\in M}[(f_i(\theta)-y_i)/s_i]^2.
\]

The quantization term is an existing approximation, not the exact variance after clipping.
Known-mean weights are development oracle weights for isolating model effects, not directly
available experimental weights. `off` returns the saved mean without ADC sampling and provides
the existing noise-free ablation path.

Saturation of any originally usable pixel blocks the entire draw as `saturation_blocked`.
Counts and all branches remain saved; removing the strongest peak is not an admissible repair.
Original bad pixels remain excluded.

## Recovery separation and numerics

The packet contains only six arrays: native centers, native edges, observed counts, count sigma,
usable mask and exposure. The fitter receives this packet, domains, instrument backend and budget;
it receives no source parameters, seeds, previous estimates or learned prediction.
The existing bounded TRF solver uses linear loss and a two-point numerical Jacobian.
The first four coordinates use log support and the final two use ordinary support coordinates;
initial fractions are 0.25, 0.5 and 0.75. The lowest retained evaluated candidate is selected,
without a global-optimum guarantee.

The synthetic generation manifest is read only after all branches return. Excitation temperature
is not electron temperature. Line-of-sight velocity sigma is not converted to thermal temperature
or asserted to represent purely thermal motion. The third parameters have different units;
common error is evaluated as wavelength sigma at an 800 nm pivot:

\[
\sigma_{\lambda,*}=\sigma_v\lambda_*/c\quad\text{or}\quad\sigma_{\lambda,*}=\sigma_\lambda.
\]

Six preselected endpoints receive full CPU line-plus-source-continuum transport checks on a
360001-point, 2.5 pm grid. Inherited tolerances are relative L2 ≤10⁻³ and active-signal maximum
relative error ≤7×10⁻³. The other 30 endpoints retain `not_independently_checked` and cannot be
described as independently CPU-validated. Restricted backend applicability still applies;
this is not a domain-wide accuracy or grid-convergence certification.

## Statistics and interpretation

Velocity bias is the mean finite-estimate error; sample SD uses `ddof=1`; RMSE is the square root
of mean squared error. Bounded and other nonconverged finite estimates remain in these descriptive
statistics. Interior, boundary, failure and CPU statuses are reported separately. Missing estimates
remain in the declared denominator.

Paired difference is `Q_wavelength − Q_velocity`. A positive value means lower velocity-law cost
for that draw only. These are not established nested models and have different supports.
No Wilks test, model probability or confidence interval is computed. Six draws per point do not
support reliable population coverage claims.

All 18 observations were retained. The 36 recovery branches yielded 28 interior and eight bounded
solutions; all 108 starts converged. Matched-law velocity sample SDs at 8000, 9500 and 11000 m/s
were 297.795, 284.449 and 228.480 m/s; biases were +47.473, −9.212 and −110.177 m/s.
These statistics include limited solutions. The eight bounded branches correspond to four shared
draws: two response-tilt bounds, one background-slope bound and one excitation-temperature bound.
No intrinsic width hit a bound. Optimizer convergence does not establish identifiability.

The velocity law had lower paired cost in 6/6, 6/6 and 3/6 observations respectively. Three ranking
reversals at 11000 m/s show that the known generating law need not attain the smallest fitted cost
on an individual noisy draw. Excitation-temperature sample SDs were approximately 1176, 1889 and
492 K, much larger than noise-free closure residual errors. This motivates changing signal level
in the next exposure comparison, rather than rerunning the same seed matrix.

Actual values and figures are in the [English results](../../reports/m1_velocity_noise_20261005_v0.1.0/velocity-noise.en.md)
and [Chinese results](../../reports/m1_velocity_noise_20261005_v0.1.0/velocity-noise.zh.md).
Horizontal scatter offsets are purely visual; open markers retain limited or check-failed estimates.
The third parameter panel always shows wavelength-width error at 800 nm, never a subtraction
between metres and metres per second.

## Interfaces, artifacts and management

```powershell
.venv/Scripts/python.exe -X utf8 -m workflows.run_velocity_noise prepare configs/simulate/ar_i_m1_velocity_noise_v0.1.0.yaml <new-output-directory>
.venv/Scripts/python.exe -X utf8 -m workflows.run_velocity_noise run <that-directory>
.venv/Scripts/python.exe -X utf8 -m workflows.run_velocity_noise status <that-directory>
```

`prepare_noise` binds sources, configuration, matrix, start slots and caps without science.
`run_noise` claims exclusive once-only execution. Exceptions, unattempted starts and missing
estimates receive explicit statuses. Counts, residuals, start predictions, CPU endpoints and
checkpoints persist after each branch. Unchecked CPU arrays contain NaN with a matching status;
NaN is not zero error. Outputs include four CSVs, native NPZs, input/sampling/result/state manifests,
three PNG/SVG families and bilingual summaries.

New package files are the [runner](../../src/arspectwin/infer/m1_velocity_noise_run.py) and
[saved-result renderer](../../src/arspectwin/infer/m1_velocity_noise_figures.py), with the
[fixed-seed configuration](../../configs/simulate/ar_i_m1_velocity_noise_v0.1.0.yaml).
Existing CLI code, frozen sources, scientific outputs and platform buttons remain unchanged;
this stage exposes package APIs and an independent workflow entry point.

Scoped checks, guarded once-only execution and saved-array arithmetic auditing are in the
[evidence directory](../../reports/m1_velocity_noise_evidence_20261005_v0.1.0).
Tests cover switches, seeds, shared pairs, source drift, saturation, summary denominators,
selected CPU work and partial exception retention. No full-repository or GUI end-to-end claim is made.

Execution used 6856 optimization predictions, 18 noise draws and six selected CPU propagations;
preparation counters were all zero. The 79-test scoped regression passed. A subsequent terminal
CPU-error-status repair passed the 17 new tests and static checks without repeating slow related
simulation cases. Once-only science took 226.470 s including CPU checks, persistence and figures,
not a performance benchmark. Saved-array auditing checked weights, masks, residual costs,
selected attempts, bias/SD/RMSE and paired differences without drawing, fitting or propagating
again. All 695 stage-119 source bindings and 19 scientific files remained unchanged.

Next: predeclare a small exposure comparison using the same saved means under the existing linear
instrument assumption, testing whether higher counts reduce velocity/excitation-temperature
scatter, nuisance boundaries and unstable width-law cost rankings.

The existing NIST ASD 5.12 snapshot, accessed 2026-09-11, retains SHA-256
`5a1c04be247515078c503109972ba6b2e819f90a54dbcda4a3b04ffa0788a28f`.
Provenance, pending human review and unknown-license status remain unchanged. No new atomic,
cross-section, calibration or experimental data are introduced or released.
