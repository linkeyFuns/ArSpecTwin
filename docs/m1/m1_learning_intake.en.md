# M1 incremental simulation-batch learning intake

Updated: 2026-10-05. [中文版本](m1_learning_intake.zh.md).

## 1. Delivered capability

Step 106 connects the two latest simulation batches to the existing learning-feature interface.
Historical features contained 132 rows and 21 physical groups. This step extracts existing features
for 60 additional spectra and joins them to saved history. It does not regenerate spectra,
repeat physical inversion, reproject historical features or train a model.

The actual [intake package](../../reports/m1_learning_intake_20261005_v0.1.0) is complete.
Four-stage execution took 18.7014 s; preparation, execution and one saved check totalled 26.5734 s,
excluding implementation/documentation. The plan binds 323 sources; the completed package binds 341.

| Item | Before | Added | After |
|---|---:|---:|---:|
| Retained spectrum slots | 132 | 60 | 192 |
| Currently eligible noisy rows | 66 | 30 | 96 |
| Logical physical-group union | 21 | 8 | 29 |
| Common-band input | 30 dimensions | Unchanged definition | 30 |
| Local-line input | 60 dimensions | Unchanged definition | 60 |
| Combined input | 90 dimensions | Unchanged definition | 90 |

The 192 rows comprise 96 noise-off spectra and 96 shot/read-noise realizations. Noise-off rows remain
for diagnostics but are ineligible for the current baseline. Three instruments observing one
condition do not create three independent physical groups.

```mermaid
flowchart TB
    O[Saved common/local features<br/>132 rows / 21 groups] --> J[Saved identity join]
    S1[Step 101 saved simulation<br/>30 spectra] --> C1[30 common bands]
    S2[Step 104 saved simulation<br/>30 spectra] --> C2[30 common bands]
    C1 --> L[Only 60 new rows<br/>12 lines × 5 local features]
    C2 --> L
    L --> J
    J --> D[192 rows / 29 groups<br/>original splits / duplicates / eligibility]
    D --> X1[30-dimensional common input]
    D --> X2[60-dimensional local input]
    D --> X3[90-dimensional combined input + covariance]
    X1 --> N[Next: separately frozen baseline training]
    X2 --> N
    X3 --> N
```

## 2. Incremental implementation

A new [dataset module](../../src/arspectwin/datasets/m1_learning_intake.py) and
[run-once workflow](../../workflows/run_learning_intake.py) handle reading, joining and handoffs.
Common-band projection, local-line extraction, duplicate detection, group weights and input
whitelisting reuse existing algorithms. Frozen code, configurations, reports, models and browser
services are unchanged.

Before feature computation, the workflow freezes configurations, sources, destinations, stage
order, sample/group counts and group partitions. Historical local/common source order must match
exactly. New band edges, local-window parameters, selected-line catalog, wavelength medium and
covariance conventions must equal historical protocols. No inversion outcomes or test errors
select windows.

Historical packages undergo state, inventory-hash and source checks, then saved arrays are loaded
without numerical reconstruction. The standard new local-feature loader replays the two new
common-band projections as existing source checks; it does not touch historical 132-row projections
or run CPU propagation. Actual common projection builds were 1 + 1 + 2; the new local build ran once.
Historical common/local reproject counts were zero. No model or normalization statistics were fitted.

Source drift blocks the execution claim. Existing destinations are rejected. Stage failures retain
completed results, the current error and unexecuted stages without automatic retry/resume. Software
tests preserve failed slots rather than removing them.

## 3. Observables and labels are separate

Predictor inputs are observed count-rate features, exposure and nominal instrument metadata.
All three feature views share eligibility, observation identities, simulation labels and splits
for the next paired comparison.

Common features retain the 30 disjoint 10 nm bands over 650–950 nm, using fractional native-pixel
overlap without interpolating spectra onto a common pixel grid. Local features retain 12 source-bound
Ar I lines and five signed linear contrast/moment features per line. Nominal ILSF and pixel width
determine windows; truths and prediction errors do not.

Count rates still include source background, response, ILSF and exposure-normalized dark counts;
they are not recovered spectral radiance. Sidebands can contain neighbouring lines. Negative
contrasts and signed moments remain, without clipping to an apparent pure line intensity.

![New 60-row local features](../../reports/m1_learning_intake_20261005_v0.1.0/local-new/local-feature-overview.png)

The horizontal axis retains observation slots; the dashed line separates batches. Colour uses
display-only `asinh(rate / 1 counts s⁻¹)`, not learned normalization or model performance. Blue
negative values are not missing data. Three of five feature kinds are shown; all 60 local features
remain in the arrays.

![Existing nominal windows across instruments](../../reports/m1_learning_intake_20261005_v0.1.0/local-new/local-windows.png)

Window figures read saved new-batch reference expectations for geometry diagnostics. Expectations,
expected features and fractional-window ablations are not final predictor inputs. Pixel density
and response differ across instruments; figure ordinates are not radiance rankings.

Labels are stored separately as `targets_SI`, taken from source-bound simulation conditions, never
step 105's fitted parameters. Six targets retain SI conventions: excitation temperature K,
effective upper-state column m⁻², intrinsic Gaussian standard deviation m, source continuum
amplitude W·m⁻²·sr⁻¹·m⁻¹, response tilt and background slope (dimensionless). Excitation temperature
is not electron temperature; upper-state column is not electron density.

Final input whitelists exclude CPU-expected features, partial-support diagnostics and fractional
ablations. Reading expectations for upstream diagnostics/provenance does not make them noisy
predictor inputs.

## 4. Original splits, repeated references and weights

| Frozen split | Physical groups | Eligible noisy rows | Use in this step |
|---|---:|---:|---|
| train | 19 | 66 | Training batch and group weights; no training |
| validation | 5 | 15 | Saved validation batch; no hyperparameter selection |
| test | 5 | 15 | Saved test batch; no model evaluation |
| Total | 29 | 96 | No repartitioning |

One physical group must retain the same partition and six-target truth across every source,
instrument and realization. The fixed train reference appears in four batches, yielding 12 noisy
reference observations but only one physical group. Nine cross-source duplicate relationships
are noise-off references. Rows remain with links to prior slots; they are not removed from 192 or
subtracted again from the 96 already-noisy eligible rows.

Training weights retain equal physical-group weight followed by equal within-group observation
weight:

$$w_i=\frac{1}{G\,n_{g(i)}}.$$

Here $G=19$ and $n_g$ counts eligible training observations in group $g$. Only eligible train rows
have nonzero weights; total weight is one and each group contributes $1/19$. Repeated references
do not receive four times the condition weight. Validation/test do not determine these weights
or normalization statistics. Count rates are already divided by exposure once; downstream models
must not divide them again.

## 5. Covariance and programmatic access

Combined inputs retain the full `192×90×90` conditional covariance, including common/local blocks
from shared pixels. With independent native pixels, stored-sigma variance matrix $D$, common
operator $W$ and local operator $L$:

$$C_{\mathrm{common,local}}=WDL^\mathsf{T}/t^2.$$

Units are counts²/s². This is conditional on stored sigma and independent pixels; it excludes
calibration, model bias and subpixel-assignment uncertainty and is not a parameter posterior.

[Schema](../../reports/m1_learning_intake_20261005_v0.1.0/learning-input-schema.json),
[CSV row index](../../reports/m1_learning_intake_20261005_v0.1.0/learning-row-index.csv),
[typed JSON index](../../reports/m1_learning_intake_20261005_v0.1.0/learning-row-index.json) and
[learning NPZ](../../reports/m1_learning_intake_20261005_v0.1.0/learning-inputs.npz) are ready.
JSON retains integers, booleans and missing-value types; CSV is for inspection.

```python
from workflows.run_learning_intake import load_learning_inputs

data = load_learning_inputs("reports/m1_learning_intake_20261005_v0.1.0")
# Observed count rates, exposure, nominal SI metadata, simulation labels, group identities.
train = data.batch("common_plus_local", "train")
validation = data.batch("common_plus_local", "validation")
# Test is retained for evaluation after model and selection rules are frozen.
```

```powershell
# Actual directory is already complete; future intake needs fresh destinations/configuration.
.venv/Scripts/python -X utf8 -m workflows.run_learning_intake prepare configs/datasets/ar_i_m1_learning_intake_v0.1.0.yaml reports/m1_learning_intake_20261005_v0.1.0
.venv/Scripts/python -X utf8 -m workflows.run_learning_intake run reports/m1_learning_intake_20261005_v0.1.0
# Existing package: read-only status/load checks.
.venv/Scripts/python -X utf8 -m workflows.run_learning_intake status reports/m1_learning_intake_20261005_v0.1.0
.venv/Scripts/python -X utf8 -m workflows.run_learning_intake verify reports/m1_learning_intake_20261005_v0.1.0
```

## 6. Executed checks and next step

Test-first execution observed a missing-module ImportError; implementation then corrected a
missing provenance role in a drift-error branch. Final tests: **45 passed in 83.40 s**, comprising
12 new intake contracts and 33 existing common/local numerical tests. Ruff passed three new files;
strict Mypy passed two new source files. No full-repository test claim is made.

Actual guards patched 16 loaded scientific-function aliases and backend prediction. Prohibited
forward/inverse/learning calls were zero in every phase; expectation/ablation/inverse-estimate
array accesses were zero during final joining and saved verification. New CPU propagation, noise,
inverse optimization and model training counts are zero. Historical 132-row common/local features,
labels and partitions remain bitwise identical; training group-weight arithmetic passed. One saved
load/identity/weight check ran without reprojection. Both new figures were visually inspected.
[Actual execution receipt](../../reports/m1_learning_intake_evidence_20261005_v0.1.0/execution-and-verification-receipt.json).

Two initial script-launch forms failed before preparation or computation. Actual execution used
workspace `runpy.run_path`; no scientific task was repeated. Historical instrumentation limitations
remain unchanged.

Next, train **six ridge baselines: three feature inputs × two instrument-metadata modes** using this
package. Fit transforms only on train, select predeclared regularization candidates on validation,
then save models/selection before evaluating test. Deliver per-target grouped errors, training-mean
comparison, failed-candidate records and bilingual plots. Historical 21-group baselines remain
frozen; the new intake is not evidence of improved model performance.
