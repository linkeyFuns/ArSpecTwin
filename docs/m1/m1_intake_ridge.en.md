# M1 expanded simulation cohort: six trained parameter-recovery baselines

Updated: 2026-10-05. [中文版](m1_intake_ridge.zh.md).

## 1. Delivered capability

Stage 107 actually trains on the stage-106 learning package. Three feature views each use
two nominal-instrument metadata modes. Every arm fits the same six predeclared regularization
candidates: all 36 fits succeeded. The six selected models were saved and frozen before
development-test evaluation.

Actual package: [incremental learning run](../../reports/m1_intake_ridge_20261005_v0.1.0).
Training, evaluation and plotting took 5.54875 s. Preparation, execution and one saved-model
check together took 9.98960 s, excluding development, software tests and documentation.
The plan and result bind 372 sources.

| Item | Actual count |
|---|---:|
| Retained slots / eligible noisy observations | 192 / 96 |
| Physical-condition groups | 29 |
| Train / validation / test groups | 19 / 5 / 5 |
| Train / validation / test eligible observations | 66 / 15 / 15 |
| Candidate fits / selected models / failed candidates | 36 / 6 / 0 |
| Per-model, per-slot prediction-status records | 1,152 |
| Per-model, per-group, per-target error records | 1,044 |
| Records failing existing physical-output checks | 0 |

Passing positivity/range checks does not establish accuracy. Each arm retains all 96 noise-off
references as `excluded_noise_off_reference`, with NaN predictions / blank CSV values. Each arm
predicts six parameters for all 96 eligible observations. References and duplicate links remain.

```mermaid
flowchart TB
    D[Stage-106 saved inputs<br/>192 slots / 29 groups] --> F[Freeze 372 sources and protocol]
    F --> T[Train only<br/>transforms and group-weighted fitting]
    T --> V[Validation only<br/>six alpha candidates per arm]
    V --> M[Save six models and selection freeze]
    M --> E[Separate split predictions<br/>test evaluated only now]
    E --> R[Status CSV / grouped SI errors / three figures]
    M --> C[One saved-model check<br/>transforms / stationarity / predictions]
    C --> Q[No refitting or feature reprojection]
```

## 2. Inputs, transformations and numerical model

The saved observed views have 30 common-band, 60 local-line and 90 combined features.
Count rates were already divided by exposure once; the model does not divide them again.
Signed local features are not clipped. Native spectra, historical features, physical inversions
and historical models are not recomputed.

| Metadata mode | Construction | Common / local / combined transformed dimension |
|---|---|---:|
| `bands_only` | Feature asinh transform plus log(exposure / 1 s) | 31 / 61 / 91 |
| `instrument_aware` | Above, four nominal coordinates, feature-coordinate interactions | 155 / 305 / 455 |

For the local arm, `bands_only` still means no nominal metadata; it does not mean common-band
features only. The four nominal instrument quantities are pixel width, constant ILSF FWHM,
lower and upper wavelength bounds, taken from existing configuration. Widths use logarithms
relative to 1 m; bounds use ratios to 1 m. Coordinates are standardized using training statistics.
Each spectral feature interacts with the four nominal coordinates; exposure has no interaction.

Rate scales are train-group-weighted RMS values. Means/scales after asinh, target means and
standard deviations, and interaction standardization all use train only. Weights are
$w_i=1/(19n_{g(i)})$: equal group weight, then equal observation weight within each group.
The twelve noisy fixed-reference observations across four batches together still get one
training group's total weight.

For transformed predictors $X$ and six standardized targets $Z$, the existing CPU Ridge solves:

$$
\min_B\ \frac12\sum_i w_i\lVert Z_i-X_iB\rVert_2^2
           +\frac{\alpha}{2}\lVert B\rVert_F^2,
\qquad
(X^\mathsf{T}WX+\alpha I)B=X^\mathsf{T}WZ.
$$

The centered intercept is restored from the training target mean and is unpenalized.
The historical candidate list remains `[0.0001, 0.001, 0.01, 0.1, 1.0, 10.0]`; no test-based
candidate extension. Each arm selects alpha by the mean of six validation-target grouped
NRMSEs. There is no train-plus-validation refit.

Labels remain source-bound simulation settings, not physical-inverse estimates. Targets are
excitation temperature K, effective upper-level column scale m⁻², intrinsic Gaussian sigma m,
source-background amplitude W m⁻² sr⁻¹ m⁻¹, and dimensionless response tilt and background slope.
Excitation temperature is not electron temperature; the column scale is not electron density.

## 3. Actual results and interpretation

NRMSE divides a split's equal-group RMSE by the train-group-weighted target standard deviation.
The score averages six target NRMSEs, lower being better. It is neither percent accuracy nor
mean relative parameter error. The training-mean baseline's test score is **0.819759**.

| View | Nominal metadata | Selected alpha | Validation mean NRMSE | Test mean NRMSE |
|---|---|---:|---:|---:|
| Common | None | 1 | 0.624154 | 0.557022 |
| Common | With interactions | 1 | 0.623369 | 0.554350 |
| Local | None | 0.01 | 0.735944 | 0.632996 |
| Local | With interactions | 1 | 0.810273 | 0.598043 |
| Common + local | None | 0.01 | 0.566751 | 0.531012 |
| Common + local | With interactions | 0.001 | 0.633811 | 0.675801 |

The combined/no-metadata arm has the lowest mean score on both current validation and test
partitions. This is a post-freeze comparison, not permission to retune on test. Metadata
interactions are not automatically beneficial: the combined interaction arm scores 0.017763
on train, 0.633811 on validation and 0.675801 on test, a clear training/held-out gap. Its 455
transformed inputs and only nineteen train groups suggest high-dimensional fitting as one
diagnostic hypothesis, not a proven exclusive cause.

![Six-model target errors](../../reports/m1_intake_ridge_20261005_v0.1.0/target-errors.png)

Columns are targets and rows are arms; colors/numbers show dimensionless NRMSE, not SI target
values. Test has five physical groups observed by three instruments: fifteen observations,
not fifteen independent conditions.

| Test target | Train-mean NRMSE | Combined / no metadata NRMSE | Interpretation |
|---|---:|---:|---|
| Excitation temperature | 0.603899 | 0.944361 | Worse; all six temperature arms lose to the mean baseline |
| Upper-level column scale | 1.347645 | 0.093730 | Local information yields low errors on this cohort |
| Intrinsic Gaussian sigma | 0.930493 | 1.086705 | Worse in this arm; low aggregate score does not establish reliable width recovery |
| Background amplitude | 1.016496 | 0.085906 | Common bands are useful for current background recovery |
| Response tilt | 0.570202 | 0.713862 | Worse in this arm |
| Background slope | 0.449817 | 0.261509 | Better here, still inspect individual groups |

For combined/no metadata, temperature RMSE is 1,878.41 K and intrinsic sigma RMSE is
5.02659 pm. These are equal-group errors on five simulated test conditions, not experimental
accuracy. Complete SI MAE/RMSE, R² and instrument-profile blocks are in the result manifest.
R² and NRMSE use different denominators and are not interchangeable scales.

![No metadata parity](../../reports/m1_intake_ridge_20261005_v0.1.0/parity.bands_only.png)

![Metadata-interaction parity](../../reports/m1_intake_ridge_20261005_v0.1.0/parity.instrument_aware.png)

Dashed lines denote prediction = truth. Column scale and background amplitude follow the line
more closely than temperature and width. Multiple points at a shared truth are instrument
observations of one condition, not additional independent parameter draws.

## 4. Implementation, preservation and executed checks

New [training workflow](../../workflows/run_intake_ridge.py),
[presentation module](../../src/arspectwin/learn/m1_intake_ridge_report.py) and
[configuration](../../configs/learn/ar_i_m1_intake_ridge_v0.1.0.yaml) use the stage-106 hash-only
loader and existing fitting, transformation, selection, state and grouped-metric algorithms.
The older twenty-one-group baseline, reports, configurations and physical modules are unchanged.

The plan binds configuration, source code, tests, the intake package and its upstream sources.
Drift blocks before the execution claim; output roots cannot be overwritten. Exceptions retain
partial products and explicit errors, without automatic retries. All failed candidates would
remain in ordered selection history. All views share eligibility and partitions. CPU expectations,
fractional-window ablations and inverse estimates are excluded from inputs. Full conditional
covariance and cross blocks are retained, not used for inverse-covariance weighting or posterior
parameter intervals in this Ridge baseline.

```powershell
# This actual destination is completed; do not repeat prepare/train.
.venv/Scripts/python -X utf8 -m workflows.run_intake_ridge prepare configs/learn/ar_i_m1_intake_ridge_v0.1.0.yaml reports/m1_intake_ridge_20261005_v0.1.0
.venv/Scripts/python -X utf8 -m workflows.run_intake_ridge train reports/m1_intake_ridge_20261005_v0.1.0
# Read-only state; verify numerically replays saved models, without fitting.
.venv/Scripts/python -X utf8 -m workflows.run_intake_ridge status reports/m1_intake_ridge_20261005_v0.1.0
.venv/Scripts/python -X utf8 -m workflows.run_intake_ridge verify reports/m1_intake_ridge_20261005_v0.1.0
```

Tests first established the missing entry point. Implementation corrected a software-fixture
error that passed raw local arrays without assembled metadata. Final **23 tests passed in
30.00 s**: eight new contracts and fifteen existing Ridge numerical tests. Ruff passed on three
new files and strict Mypy on two source files. Fixture plotting produced three Matplotlib
pending-deprecation warnings for color settings, without failures. No full-suite claim.
[Software check record](../../reports/m1_intake_ridge_evidence_20261005_v0.1.0/software-checks.json).

The actual guard covers nineteen loaded scientific aliases and the native prediction entry
point. Forbidden forward, physical-inverse and feature-reprojection calls were zero; diagnostic
array reads were zero. Training made 36 fits and 37 train-transform calls, including one mean
baseline initialization. Frozen evaluation made eighteen arm/split prediction calls. One saved
check made seven train-transform replays, eighteen prediction replays and zero fits. Maximum
normal-equation relative residual was 3.75337×10⁻¹⁵ against a 10⁻¹⁰ limit; prediction replay uses
the recorded 10⁻¹⁰ train-scale-normalized absolute tolerance. All three figures were visually
inspected. [Actual receipt](../../reports/m1_intake_ridge_evidence_20261005_v0.1.0/execution-and-verification-receipt.json).

## 5. Mainline status and next capability

The mainline now connects saved simulated observations, incremental features, six actual
trained models and grouped parameter errors. Input strategies can be compared, but temperature,
width and response tilt still have recovery limitations. A lower aggregate score is not proof
of mature intelligent inversion. Test is an existing, previously used development partition;
this step's isolation does not make it a new blind test. All three instruments occur in train,
so no unseen-instrument generalization is claimed.

Next, join the frozen learned predictions with stage-105 saved physical-recovery analysis using
source/observation identity and target units. Compare only explicitly matched observations;
retain unmatched and failed slots. Different-condition averages are not paired evidence.
Do not rerun inversion, change these alphas or repartition. The combined diagnostic package
will distinguish evidenced recovery from hypotheses involving parameter coupling, feature
compression and instrument effects.
