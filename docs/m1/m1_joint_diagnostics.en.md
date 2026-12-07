# M1 same-observation diagnostics: frozen learning and physical recovery

Updated: 2026-10-05. [中文版](m1_joint_diagnostics.zh.md).

## 1. Delivery and comparison scope

Stage 108 joins stage-107 frozen learned predictions to stage-105 saved physical estimates by
actual observation identity. No model training, prediction, physical inversion or simulation is
rerun. The purpose is an inspectable, reusable answer to what each path recovers on the same
spectrum, not another validation loop.

Actual [diagnostic package](../../reports/m1_joint_diagnostics_20261005_v0.1.0): all twenty-four
physical fit slots match exactly to twelve noisy observations, four validation conditions and
three instruments. Joint and fixed arms share each observation; twenty-four fits are not
twenty-four independent observations. The result binds 935 sources. Writing/plotting took
1.92880 s; preparation, export and one saved-error check together took 9.91634 s, excluding
development, software tests and documentation.

| Product / status | Count |
|---|---:|
| Exactly matched physical fit slots | 24 / 24 |
| Distinct matched observations / physical groups | 12 / 4 |
| Paired records: 24 fits × 6 learned models × 6 parameters | 864 |
| Free-parameter comparisons / fixed-assumption diagnostics | 720 / 144 |
| Retained learning slots | 192 |
| Matched eligible noisy slots | 12 |
| Eligible noisy slots absent from physical inventory | 84 |
| Retained ineligible noise-off references | 96 |
| Converged / boundary-limited physical fits | 17 / 7 |

The eighty-four unpaired eligible slots are sixty-six train, fifteen test and the three instrument
observations of the remaining validation condition. Lack of a physical fit is not simulation or
learning failure, and is not deletion. All 192 slots remain in the coverage table.

```mermaid
flowchart TB
    L[Frozen learning results<br/>192 slots / 6 models] --> A[Source, unit and inventory admission]
    P[Saved physical export<br/>24 fits / 144 SI parameters] --> A
    N[Native observations and task copies] --> I[Axes, counts, sigma, mask, exposure<br/>medium and instrument hash]
    A --> I
    I --> M[24 exact fit matches<br/>12 noisy observations / 4 validation groups]
    M --> E[864 paired parameter records<br/>truth, errors, bounds and parameter roles]
    L --> C[192-slot coverage<br/>12 paired / 84 no inventory / 96 ineligible]
    E --> S[Complete-common-subset metrics<br/>first four free targets as headline]
    E --> F[Two fixed shape parameters<br/>assumption diagnostics, not recovery]
    S --> R[Error figure, CSV, JSON, NPZ and bilingual notes]
```

## 2. Identity beyond filenames and condition IDs

Global learning index, source-local sample index and domain row are different. An older
validation observation is global 79, source sample 49 and resolution-domain row 15. New-batch
IDs use `profile-joint-...` rather than global numbers. Filename suffixes must not determine joins.

Candidate lookup uses physical group, original partition, profile and exposure, then verifies
source records, domain indexes and native contents. Fingerprints bind dtype, shape and exact
bytes of these fields:

| Field | Unit / meaning |
|---|---|
| `pixel_centers_m`, `pixel_edges_m` | Metres; complete original pixel axes |
| `observed_counts` | Saved counts; no exposure division, clipping or interpolation |
| `sigma_counts` | Saved count sigma; no re-estimation |
| `usable_mask` | Original usable-pixel boolean mask |
| `exposure_s` | Seconds; original exposure |
| Wavelength medium and instrument SHA-256 | Distinguish air/vacuum and same-name/different-config instruments |

Physical-export axes, counts, sigma and exposure must exactly equal the task observation copy.
The original packet manifest must match the frozen task's hash. Fit masks cannot exceed usable
pixels. Learner-native `feature_mask` supplies the usable mask at this boundary.

Identity uses exact bytes, without approximate tolerance. Different counts/sigma yield
`native_identity_mismatch`; no condition candidate yields `no_learning_candidate`; multiple
exact eligible candidates yield `ambiguous_eligible_identity`, without arbitrary selection.
Exact-but-ineligible observations have a separate status. All twenty-four actual slots are
`matched_exact`.

## 3. Truth, estimates and fixed assumptions are separate

Simulation labels are read only from `targets_SI` in stage-107 frozen `predictions.npz` for
retrospective error diagnostics; they enter no new fitting. Native `source_truth_physical`,
native `targets_SI`, expected spectra and ablation arrays are not accessed. Stage 105's original
no-truth/no-parameter-accuracy export policy and receipt remain unchanged; this is a separate
capability explicitly admitting frozen simulation labels.

Physical values come from stage-105 `parameters-SI.csv`; learned values are stage-107 saved
predictions, with no model `predict` call. Normalization uses saved `target_scale_SI` from
successful models, which must agree. No normalization statistics are fitted. The original
six-target SI schema remains exact.

Joint recovery frees six parameters; fixed recovery frees only temperature, column scale,
intrinsic sigma and background amplitude. Fixed response tilt/background slope errors remain
as `fixed_assumption_diagnostic_only`: they measure assumption mismatch, not recovered shape
parameters. The headline comparison consequently averages only the first four common free
targets. Excitation temperature is not electron temperature; column scale is not electron
density; intrinsic sigma is not FWHM.

## 4. Error arithmetic, common cohort and actual findings

For every matched parameter:

$$e_{\rm ML}=\widehat\theta_{\rm ML}-\theta_{\rm truth},\qquad
e_{\rm phys}=\widehat\theta_{\rm phys}-\theta_{\rm truth}.$$

Tables retain signed SI errors and the absolute-error difference normalized by the frozen train
standard deviation $s_\theta$:

$$\Delta_\theta=(|e_{\rm ML}|-|e_{\rm phys}|)/s_\theta.$$

Positive delta means larger learned absolute error, not a statistically significant test.
The common cohort requires both completed finite physical arms, all six finite learned outputs
and the mean baseline on the same observation. Boundary fits remain and are flagged. Failures
or ambiguous identities remain in records, outside the complete-cohort aggregate. All twelve
actual matched observations qualify; groups have equal weight and their three observations
equal within-group weight.

| Method | First-four-target mean NRMSE | Six-target mean NRMSE |
|---|---:|---:|
| Learning: common | 0.466084 | 0.547070 |
| Learning: common + metadata interactions | 0.465836 | 0.547513 |
| Learning: local | 0.603691 | 0.705231 |
| Learning: local + metadata interactions | 0.681149 | 0.724749 |
| Learning: combined | 0.479601 | 0.595585 |
| Learning: combined + metadata interactions | 0.541341 | 0.646305 |
| Physics: six-free-target joint arm | 0.346760 | 0.368971 |
| Physics: four-free-target fixed arm | 0.377521 | Not scored as six-free-target recovery |
| Frozen train-mean baseline | 0.979094 | 0.927590 |

![Matched grouped target errors](../../reports/m1_joint_diagnostics_20261005_v0.1.0/matched-target-errors.png)

The fixed arm's two assumed cells are gray and labelled `fixed`, not represented as zero errors.
Other cells show this subset's NRMSE using stage-107 train scales. NRMSE below one does not
necessarily beat the same subset's mean baseline: combined-learning sigma is 0.839059 versus
the mean baseline's 0.715405.

Joint physical recovery has lower aggregate errors here: temperature RMSE 1,343.37 K and sigma
RMSE 2.20002 pm, compared with common-band learning's 1,888.81 K and 2.89830 pm. Conversely,
combined-learning background NRMSE 0.103805 is below joint physics's 0.199061. Physics is not
better on every parameter. Column, temperature, width, background and shape targets need
separate interpretation.

The twenty-four endpoints' saved weighted residual RMS is approximately 0.97943–1.07514, yet
seven fits touch boundaries and parameter errors are nonzero. RMS near one does not prove
accurate, unbiased or uniquely identifiable parameters. Saved weak directions, numerical rank,
active bounds and task paths accompany match records. No SVD, derivatives or weak directions
are recomputed; support-coordinate conditioning is not conditioning in the train-SD coordinates.

### Why these scores differ from stage 107

Stage 107's test report covers five test conditions. Current physical inventory covers only
four validation conditions. The current four-target headline also differs from the older
six-target score. These changes are cohort/target changes, not retraining improvements or
degradation. Validation already selected learning alpha; this is not a new independent blind test.

Same observations do not mean identical information: physics uses native pixels, bounds and
fixed-shape assumptions; learning uses compressed features, training data and regularization.
This is diagnostic evidence, not an equal-prior algorithm contest. It supports retaining both
paths, not replacing temperature/width/shape checks by one aggregate score. Parameter coupling
and feature compression remain hypotheses, not causal findings established by this export.

## 5. Software, artifacts and executed checks

New [data module](../../src/arspectwin/datasets/m1_joint_diagnostics.py),
[presentation module](../../src/arspectwin/datasets/m1_joint_diagnostics_report.py),
[workflow](../../workflows/export_joint_diagnostics.py) and
[configuration](../../configs/datasets/ar_i_m1_joint_diagnostics_v0.1.0.yaml) leave forward models,
optimizers, learned models, parameter bounds and web services unchanged.

| File | Contents |
|---|---|
| `observation-matches.csv/json` | 24 fit slots, candidate/exact indexes, native fingerprints and fit/boundary states |
| `learning-coverage.csv/json` | All 192 slots and linked physical-slot lists |
| `paired-parameters.csv/json` | 864 unit-aware truth/estimate/error records and free/fixed roles |
| `paired-errors-SI.npz` | 24×6 truth/physical values, 6×24×6 learned values and SI errors, masks/indexes |
| `joint-diagnostics.manifest.json` | 935 source bindings, artifact hashes, common-cohort metrics and policies |

CSV missing values are blank, NPZ missing values NaN. Drift and semantic/identity mismatch
block before output creation. Existing roots are never overwritten. Write failures retain
partial files and explicit failed state, without automatic reruns.

Tests first observed the missing-module ImportError. Final **30 tests passed in 3.61 s**:
fifteen new identity/unit/fixed-assumption/failure contracts and fifteen existing grouped
numerical tests. Ruff passed four files and strict Mypy three sources. No full-suite claim.
[Software record](../../reports/m1_joint_diagnostics_evidence_20261005_v0.1.0/software-checks.json).

The actual guard covers twenty-seven loaded scientific aliases, both learning model prediction
methods, the native prediction entry, SVD, linear solving and optimization. Export read 295 NPZ
fields, including exactly one frozen learning-label read. One saved check read seven fields.
Forbidden scientific calls and native truth/expectation reads were zero; new forward, fitting,
prediction, feature-extraction and noise counts were zero. Only saved error arithmetic was
replayed, not models. The figure was visually inspected.
[Actual receipt](../../reports/m1_joint_diagnostics_evidence_20261005_v0.1.0/execution-and-verification-receipt.json).

```powershell
# Actual destination completed; new tasks require new configuration/destination.
.venv/Scripts/python -X utf8 -m workflows.export_joint_diagnostics export configs/datasets/ar_i_m1_joint_diagnostics_v0.1.0.yaml reports/m1_joint_diagnostics_20261005_v0.1.0
# Saved inventory/error arithmetic only, no refitting or prediction.
.venv/Scripts/python -X utf8 -m workflows.export_joint_diagnostics verify reports/m1_joint_diagnostics_20261005_v0.1.0
```

## 6. Mainline status and next capability

Simulation observations, features, training, physical recovery and same-observation diagnostics
are connected. Learned error, physical error, assumption mismatch, boundary state and inventory
coverage can now be distinguished rather than comparing unrelated condition averages.

Next, expose frozen models and result-loading contracts in an independent prediction/browsing
entry: select a model and inspect a saved spectrum's six-target output, units and eligibility/
scope notices, then connect to the existing workbench. Preserve the generic observation
interface. Do not retune alpha, bounds or features on these validation diagnostics, and do not
repeat current fits.
