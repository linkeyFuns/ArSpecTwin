# Stage 122: modular exposure-planning interface

## Purpose and position in the project

Stage 121 compared recovery scatter and overexposure at 0.1/0.2/0.5/1.0 s. This stage converts
exposure from a manually chosen scalar into candidate configuration computed from saved means
and explicit policy. It does not regenerate spectra, redraw noise, refit or train.

The existing `m1_exposure_tradeoff` uses line-to-pixel transfers for discrete exposure scans,
line purity and SNR rules. This interface does not replace it: it returns feasible durations,
a selected declared candidate and explicit rejection reasons for a count/headroom policy.

```mermaid
flowchart LR
    A[Saved linear pre-ADC means and instrument model] --> C[Package exposure planner]
    B[Net count target / well fraction / noise margin / candidates] --> C
    C --> D[Continuous feasible interval]
    C --> E[Every candidate and reason code]
    D --> F{Eligible candidate exists?}
    E --> F
    F -->|Yes| G[Select longest declared eligible candidate]
    F -->|No| H[Explicit conflict or unsupported candidates; no relaxation]
    G --> I[Next stage: produce pending simulation configuration]
```

This is count-constraint planning, not parameter-error minimization or optimal experimental design.
Meeting the target does not guarantee weak-line information, six-parameter confidence intervals,
model discrimination or accuracy.

## Input contract and physical assumptions

The package API is `plan_exposure_from_expected_counts` in
[exposure_plan.py](../../src/arspectwin/instrument/exposure_plan.py).

| Input | Meaning and restriction |
|---|---|
| `expected_linear_counts` | Deterministic, unclipped, unrounded pre-ADC means for every native pixel, including dark |
| `reference_exposure_s` | Exposure belonging to those means; not necessarily the model configuration's original duration |
| `model` | Same generic source/instrument state; electronics nonlinearity curvature must be zero |
| `signal_target_mask` | Nonempty, aligned boolean mask explicitly excluding bad pixels |
| `policy` | Unit-named count target, well fraction, noise multiplier, exposure limits and ordered candidate list |

Signal/dark rates, response, ILSF, integration and effective conversion remain stationary. Thus
the stage-121 scaling `μᵢ(t)=μᵢ(t₀)t/t₀` applies. Realized observations must not be passed as means;
the pure array API cannot detect their category, so the caller owns this requirement. The saved-file
adapter reads only the sealed `linear-scaled-means.npz/scaled_expected_counts` item, not noisy
observations, fitted arrays or synthetic truth.

The signal mask affects only the lower target. Upper-limit protection always includes every
native pixel, including out-of-window and bad pixels. Strongest peaks cannot be removed to make
an exposure appear feasible. No blooming/crosstalk or bad-pixel-response process is added.

## Constraints and numerical method

For saved means `μᵢ₀`, reference exposure `t₀` and configured dark rate `d`,

\[
r_i=\mu_{i0}/t_0,\qquad s_i=(\mu_{i0}-dt_0)/t_0.
\]

Total rate `rᵢ` protects the detector; dark-subtracted signal rate `sᵢ` serves the target. Means
materially below configured dark are rejected. Only roundoff-sized negative differences are
clipped to zero, using 32 float64 machine epsilons times the relevant value scale. Signal still
includes source continuum; this API does not isolate pure line signal.

Let `s*` be the largest signal rate in the target mask and `r*` the largest total rate on the entire
detector. For net-count target `Nmin`,

\[
t_\mathrm{low}=\max(t_\mathrm{hardware,min},N_\mathrm{min}/s_*).
\]

“Hardware” denotes caller-declared time limits; this example is software policy, not confirmed
device capability. With `s*=0`, status is `no_signal` and no finite target lower limit exists.

The existing Poisson-count/read/quantization variance convention is reused without an added
electron-gain model:

\[
R=\sigma_\mathrm{read}^2+q^2/12,\quad q=F/(2^b-1),\quad
\mu+z\sqrt{\mu+R}\le fF.
\]

`F` is model full well in counts, `b` ADC bits, `f∈(0,1)` policy fraction and `z≥0` an optional
noise-margin multiplier. Read/quantization variance does not grow with exposure ratio. Setting
`z=0` ablates the margin to the pure-mean limit. `z=3` is not an exact “three-sigma saturation
probability”: the existing approximate variance and engineering margin are used, not tail probabilities.

A stable positive root avoids cancellation in the direct quadratic-root expression:

\[
x=\frac{2(fF+R)}{\sqrt{z^2+4(fF+R)}+z},\quad
\mu_\mathrm{cap}=\max(0,fF-zx),\quad
t_\mathrm{high}=\min(t_\mathrm{hardware,max},\mu_\mathrm{cap}/r_*).
\]

If fixed-noise headroom at zero exposure already exceeds the limit, status is
`read_noise_margin_exceeds_headroom`. Lower > upper gives `infeasible_interval`. A feasible
interval with no eligible listed duration gives `no_supported_candidate`. No endpoint rounding,
automatic candidate insertion, target relaxation or zero-error substitution is performed.

Every candidate reports net-signal peak, total expected peak, margin-inclusive peak and all
applicable reasons: `below_minimum_exposure`, `above_maximum_exposure`, `signal_target_not_met`,
`headroom_exceeded`, `expected_full_well_exceeded`, `nonfinite_prediction`. Only candidates
with no rejection reason qualify; the longest is selected, without a global-optimality claim.

## Executed results

The saved 0.2 s scaled-mean rows 0/1/2 correspond to original CPU observations 0/2/4. The original
4096-pixel instrument and 650–950 nm target mask are used; full-detector protection spans
200–1100 nm. Both policies differ only in count target:

- Net peak ≥40000 counts, plus a 60000-count infeasible control.
- Well fraction 0.8, noise margin three standard deviations, declared range 0.001–1.0 s.
- Candidates 0.05/0.1/0.2/0.3/0.4/0.5/1.0 s: software policy, not new calibration data.

| Source point | Lower for 40000, s | Headroom upper, s | Selected, s | Lower for 60000, s | Control status |
|---|---:|---:|---:|---:|---|
| 0: synthetic velocity sigma 8000 m/s | 0.357307 | 0.462225 | 0.4 | 0.535960 | `infeasible_interval` |
| 1: 9500 m/s | 0.361444 | 0.467577 | 0.4 | 0.542166 | `infeasible_interval` |
| 2: 11000 m/s | 0.365910 | 0.473354 | 0.4 | 0.548865 | `infeasible_interval` |

Six plans retain 42 candidate records. Only the three 0.4 s candidates under the 40000 target
qualify. Stage 121's unsaturated 0.5 s observations can coexist with rejection under this more
conservative 80%-plus-noise-margin policy. No 0.4 s recovery was executed; the previous 0.5 s
inference statistics must not be transferred to it.

Planning took 7.720 s including hashing/persistence, not an algorithm speed benchmark. Only
one NPZ item was parsed; six scientific entry points were guarded and new production transport,
draws, fits and training were zero. The parent's 743 source bindings and 23 scientific outputs
remain unchanged. This run has 770 input bindings. See the
[English report](../../reports/m1_exposure_plan_20261007_v0.1.0/exposure-plan.en.md),
[candidate CSV](../../reports/m1_exposure_plan_20261007_v0.1.0/exposure-candidates.csv) and
[full manifest](../../reports/m1_exposure_plan_20261007_v0.1.0/exposure-plan.manifest.json).

## Usage and failure management

```powershell
.venv/Scripts/python.exe -X utf8 -m workflows.plan_saved_exposures configs/simulate/ar_i_m1_saved_exposure_plan_v0.1.0.yaml <new-output-directory>
```

The adapter is [m1_saved_exposure_plan.py](../../src/arspectwin/simulate/m1_saved_exposure_plan.py);
policy is declared in [ar_i_m1_saved_exposure_plan_v0.1.0.yaml](../../configs/simulate/ar_i_m1_saved_exposure_plan_v0.1.0.yaml).
The pure API is independent of these source points; the file adapter specifically handles sealed
stage-121 artifacts. Output overwrite is rejected. Duplicate indices/policies, invalid configuration
and pre-execution hash conflicts are rejected before creating the output directory. Individual
invalid means/failed source rows retain `planning_failed` / `source_blocked` slots and error types
for every policy. Post-run bindings are checked; changes mark the entire artifact
`source_integrity_failed`, unusable as a downstream configuration.

Output comprises three hash-bound reports/CSV plus a JSON manifest recording source reference
durations, instrument lineage, every policy and row status. Platform settings are not changed and
downstream simulation is not automatically executed. Matching candidates to real hardware time
steps remains a caller-facing responsibility.

## Checks, limitations and next step

Pure-API and adapter tests preceded implementation and produced expected missing-module
collection failures. The scoped run passed 54 tests: 37 new and 17 related exposure-scaling tests
(12.58 s). Strict typing initially caught a NumPy boolean return; an explicit `bool` repair was
checked statically without repeating the passing numerical tests. Strict Mypy on three new
sources, Ruff, formatting and CLI help pass. Coverage includes the analytic limit, zero-margin
ablation, dark counts, whole-detector protection, no signal/candidate, conflicts, retained failures
and overwrite protection. Initial failures/repairs remain in the
[evidence directory](../../reports/m1_exposure_plan_evidence_20261007_v0.1.0).

The full repository suite, GUI wiring, 0.4 s recovery accuracy, weak-line SNR and saturation
probabilities are not claimed validated. Physical provenance still inherits NIST ASD 5.12,
accessed 2026-09-11, snapshot SHA-256
`5a1c04be247515078c503109972ba6b2e819f90a54dbcda4a3b04ffa0788a28f`.
Pending human review and unknown-license boundaries remain unchanged; no new atomic,
cross-section, calibration or experimental data are introduced.

Next: turn eligible plans into source-bound pending simulation configurations, connected to the
existing simulation task entry, so users can inspect configuration/count expectations before an
explicit run. Infeasible policies must not produce executable tasks.
