# Stage 121: exposure comparison and saturation boundary

## Question and scope

Stage 120 found parameter scatter, nuisance bounds and some width-law cost reversals at 0.1 s.
This stage changes only single-exposure duration, measuring potential gains from higher counts
while retaining the saturation penalty of overly long exposure. Source state, 12 Ar I lines,
air wavelengths, 4096 native pixels, fixed 100 pm Gaussian ILSF, fitting window and six-parameter
supports remain unchanged. No noise-free spectrum or 0.1 s fit is regenerated, no model is trained,
and no frozen source or scientific output is modified.

```mermaid
flowchart TD
    A[Stage 119 saved 0.1 s CPU means] --> B[Linear mean scaling; recompute noise weights]
    B --> C[0.2 / 0.5 / 1.0 s: 54 observations]
    C --> D{Any originally usable pixel saturated?}
    D -->|No| E[Two laws share counts: six-parameter multi-start recovery]
    D -->|Yes| F[Retain counts and blocked slots; do not remove strongest peaks]
    E --> G[Six preselected 0.5 s endpoints: full CPU comparison]
    E --> H[Read synthetic truth after all fitting returns]
    I[Stage 120 saved 0.1 s statistics: read-only] --> J[Scatter / bounds / model costs / saturation]
    F --> J
    G --> J
    H --> J
```

## Physics: scale expectations, not realized counts

For a stationary source and instrument, linear response/convolution/pixel integration and zero
electronics nonlinearity curvature,

\[
\mu_i(t)=t\,[k\,P_i+d_i]=\frac{t}{t_0}\mu_i(t_0).
\]

`Pᵢ` is line-plus-source-continuum signal after the same transport, `k` the effective count
conversion and `dᵢ` the dark-count rate. Saved CPU means already contain dark; the whole mean row
is scaled once. These are deterministic pre-ADC expectations, not clipped/rounded observed counts.
Nonzero nonlinearity curvature is explicitly rejected.

Each duration receives a fresh Poisson/read/ADC draw. Read-noise SD remains 3 counts, full well
65535 counts and the 16-bit quantization step one count. Electronics terms are not multiplied
by the exposure ratio. CPU-mean development weights are recomputed:

\[
s_i^2(t)=\mu_i(t)+3^2+1^2/12.
\]

Neither old sigma nor the entire old variance can simply be scaled by the duration ratio.
One longer exposure is not the sum of several shorter readouts; the latter has repeated read noise
and needs a separate model. Source drift, afterglow, time-varying dark current, thermal drift and
cosmic rays are not added here. Existing switches `off`, `shot_only`, `shot_read` remain;
this run uses `shot_read`. Identity scaling at `t=t₀` and the existing noise-off path provide ablations.

## Declared design and saturation control

| Item | Setting |
|---|---|
| CPU source rows | Stage-119 rows 0, 2 and 4, with synthetic velocity sigma 8000/9500/11000 m/s |
| New exposures | 0.2, 0.5 and 1.0 s; 0.1 s baseline statistics reused only |
| Shared source | Excitation temperature 16500 K; upper column 1.1×10¹⁰ m⁻²; background 30000 W m⁻² sr⁻¹ m⁻¹; response tilt 0.04; background slope 0.10 |
| Cohort | Two inherited fixed seeds and three replicates each; six draws per point/duration |
| Matrix | Nine scaled means, 54 new observations, 108 dual-law branches, 324 start slots |
| Caps | ≤54 draws, ≤324 starts and ≤129600 actual predictions including numerical Jacobians/final predictions |
| CPU endpoints | Both laws, first seed/replicate at each point, at 0.5 s only; six maximum |
| Truth/baseline | Parsed after all new fitting returns; never used for initialization |

The strongest saved 0.1 s native means are approximately 10932–11195 counts. Linear scaling
gives 54658–55974 at 0.5 s and 109317–111949 at 1.0 s; the latter exceeds full well.
Thus 1.0 s is a predeclared saturation control, not purported high-precision recoverable data.
Any originally usable saturated pixel blocks the entire observation as `saturation_blocked`,
retaining both model branches and all blocked starts. No strongest-peak removal, band narrowing
or support adjustment is used. A missing estimate is not zero error.

Independent PCG64 streams across durations use SeedSequence entropy
`[seed, source_observation_index, replicate_index, one_based_exposure_index]`.
The laws share each observation, but exposures do not share one photon realization; differences
across durations are not strict paired statistics. Seeds, duration order and software version
are recorded without outcome-dependent replacement.

## Recovery, summaries and figures

The stage-120 truth-free packet and six-parameter multi-start algorithm are reused, not copied
or modified. Fitting reads only the six native observation arrays, supports, instrument and caps.
Scaled means are stored separately and are not supplied as fitting arrays. Starts 0.25/0.5/0.75,
bounded TRF and linear WLS remain unchanged. Velocity support is 6000–12000 m/s and constant
wavelength sigma support 20–35 pm; domains are not asserted equivalent and no global optimum
is guaranteed. Constant velocity uses σλ=σvλ/c; common width errors use an 800 nm wavelength pivot.

All finite estimates, including bounded/limited ones, enter descriptive statistics with explicit
interior, boundary, missing and CPU-status counts. Velocity bias, sample SD (`ddof=1`) and RMSE
follow stage 120. Excitation-temperature SD is not electron-temperature uncertainty. Paired cost
is `Q_wavelength−Q_velocity`, not a model probability. Only six observations per group are used;
lower scatter does not establish population coverage or confidence intervals.

Three figure families show:

1. Velocity/excitation-temperature scatter, boundaries and unavailable estimates. Connecting lines
   are visual guides, not fitted exposure-response curves.
2. Width-law cost differences by duration. Horizontal offsets avoid overlap; saturated groups have
   no cost points.
3. Pre-ADC means, sampled counts and count rates around the strongest native peak, showing clipping
   and apparent-rate distortion.

Actual numbers are in the [English results](../../reports/m1_velocity_exposure_20261005_v0.1.0/velocity-exposure.en.md)
and [Chinese results](../../reports/m1_velocity_exposure_20261005_v0.1.0/velocity-exposure.zh.md).
The 54 draws produced 36 eligible observations at 0.2/0.5 s, 72 interior converged branches and
216 converged optimizer starts. All 18 one-second observations remain saturation-blocked;
missing estimates have no error statistic. At 0.5 s, velocity sample SDs for the
8000/9500/11000 m/s groups are 132.688/130.979/181.175 m/s, below the saved 0.1 s values
297.795/284.449/228.480 m/s. However, excitation-temperature SD at 11000 m/s increases from
492.271 to 993.721 K. Improvement is not monotonic for every parameter, there are only six draws
per group, and one of six 8000 m/s observations at 0.5 s still favors the mismatched law by cost.

Frozen scientific figures are unchanged. A separate saved-array-only
[readable saturation figure](../../reports/m1_velocity_exposure_figures_20261005_v0.1.1/velocity-exposure-saturation.png)
moves the legend away from the peak. Its layout was manually inspected without new draws,
fits or CPU transport; the earlier rendering receipt's pending-review status is not rewritten.

The six selected 0.5 s endpoints use full CPU transport on a 360001-point, 2.5 pm grid, with
unchanged relative-L2 ≤10⁻³ and active-max-relative ≤7×10⁻³ tolerances. All six pass, with maxima
7.55053×10⁻⁵ and 7.75578×10⁻⁴ respectively. The other 66 finite endpoints remain
independently unchecked; this is not domain-wide validation or experimental accuracy.

## Interfaces and management

```powershell
.venv/Scripts/python.exe -X utf8 -m workflows.run_velocity_exposure prepare configs/simulate/ar_i_m1_velocity_exposure_v0.1.0.yaml <new-directory>
.venv/Scripts/python.exe -X utf8 -m workflows.run_velocity_exposure run <that-directory>
.venv/Scripts/python.exe -X utf8 -m workflows.run_velocity_exposure status <that-directory>
```

Preparation binds sources, design, budgets and all slots without science. Exclusive once-only
execution rejects overwrite/resume. Scaling, sampling and fitting failures receive retained
statuses; checkpoints persist by row/branch and source hashes are checked before/after execution.
New files are the [runner](../../src/arspectwin/infer/m1_velocity_exposure_run.py),
[saved-result renderer](../../src/arspectwin/infer/m1_velocity_exposure_figures.py) and
[configuration](../../configs/simulate/ar_i_m1_velocity_exposure_v0.1.0.yaml).
Platform entry points and historical modules remain unchanged.

Artifacts include separate scaled means/weights and manifest, the six-field observation packet,
fits/residuals/start/CPU arrays, four CSVs, three PNG/SVG families and bilingual reports.
The [evidence directory](../../reports/m1_velocity_exposure_evidence_20261005_v0.1.0) retains test-first,
scoped checks, once-only execution and delivery-audit receipts. Flat test spectra are analytic
software functions, not invented atomic or experimental data.

Scoped checks executed 67 passing tests (17 new and 50 related), strict typing, static checks and
CLI help. The once-only science run used 12242 optimization predictions, 216 optimizer starts,
54 noise draws and six CPU endpoints in 320.545 s. The 324.183 s outer execution includes
persistence and figures and is not a performance benchmark. Delivery auditing checked 743
source bindings and 23 scientific outputs, preserving the parent's 718 bindings and 21 outputs.
Neither the full repository suite nor independent CPU checks for every endpoint were executed.

Next is a modular exposure planner returning candidate intervals and rejection reason codes
from expected-count targets and full-well headroom. It will use explicit software policy, not
promote this particular 0.5 s setting into a universal instrument/source recommendation.

The existing NIST ASD 5.12 snapshot, accessed 2026-09-11, retains SHA-256
`5a1c04be247515078c503109972ba6b2e819f90a54dbcda4a3b04ffa0788a28f`.
Provenance, pending human review and unknown-license boundaries remain unchanged; no new atomic,
cross-section, calibration or experimental data are introduced.
