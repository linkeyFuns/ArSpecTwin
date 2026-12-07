# M1 latest frozen-model prediction and spectrum browser

Updated: 2026-10-05. [中文版](m1_prediction_browser.zh.md).

## 1. Delivery

Stage109 connects the six models trained on the expanded simulation cohort to a usable local
browser. Select a partition, instrument, saved observation and model; inspect the native spectrum,
six SI outputs and eligibility. Browsing reuses stage107 predictions. Only the explicit prediction
button evaluates a selected model once. Each accepted request gets an independent durable receipt;
simulation, feature and model artifacts are not overwritten.

| Item | Current scope |
|---|---|
| Observations | All192 slots:96 eligible noisy observations and96 noise-off references |
| Conditions |29 physical groups; original train/validation/test assignments |
| Instruments | sampling-4096, resolution-2048, narrow-8192 |
| Models | Common, local, combined features; each without/with nominal-instrument interactions |
| Feature counts |30/60/90; saved features, no new projection |
| Provenance |400 frozen file bindings, content checks before and after requests |
| Service |127.0.0.1 only; no uploads or arbitrary file paths |

```mermaid
flowchart LR
    A[Saved native spectra<br/>axis/counts/sigma/mask] --> V[Spectrum view]
    B[Stage106 saved features<br/>30/60/90 counts/s] --> I[Observation contract]
    C[Stage107 six frozen models] --> P[One prediction]
    I --> P
    D[Stage107 saved predictions/status] --> T[Default parameter table]
    P --> R[Independent request receipt]
    R --> T
    V --> U[Local bilingual browser]
    T --> U
```

The plot shows detector-integrated counts. The original metre axis is displayed in nm, with the
wavelength medium stated. Unusable pixels are skipped visually; complete counts, sigma and masks
remain in API responses. There is no interpolation, smoothing or resampling.

## 2. Start and use

Run from the project directory in PowerShell:

```powershell
.\Start-ArSpecTwin-Predictions.ps1
# Optional port:
.\Start-ArSpecTwin-Predictions.ps1 -Port 8770
```

Wait for the ready URL, then open `http://127.0.0.1:8768/`. The first eligible noisy observation
is selected initially. Each launch reserves a new session directory. Do not reuse the completed
stage109 check directory. If local policy prevents.ps1 execution, use the Python entry point
without changing system execution policy:

```powershell
# Output directories must not already exist.
.venv/Scripts/python -X utf8 -m workflows.serve_frozen_predictions serve configs/learn/ar_i_m1_prediction_browser_v0.1.0.yaml reports/my_prediction_session --port 8768
.venv/Scripts/python -X utf8 -m workflows.serve_frozen_predictions predict configs/learn/ar_i_m1_prediction_browser_v0.1.0.yaml reports/my_single_prediction --row 1 --model common_plus_local__bands_only
```

Choose instrument/partition, observation and model; inspect the saved result, then optionally
predict once. Saved and newly calculated results are labelled separately; new results include a
receipt ID. Noise-off references remain viewable with six null outputs and a disabled prediction
button. A current-observation/result JSON download is implemented; the actual browser download
button was not clicked in this check, so no end-to-end download validation is claimed.

Receipts survive stopping the service. A new launch uses a new session, without automatic retries
or resuming accepted requests. The CLI provides a Ctrl+C stop path. Ctrl+C did not stop this turn's
temporary guarded test service; cleanup verified its port and process identity and terminated only
that test listener. No artifacts were deleted and no other service was changed.

## 3. Targets and units

| Target | SI unit | Interpretation |
|---|---|---|
| excitation_temperature_K | K | Excitation temperature, not electron temperature |
| total_upper_column_density_m2 | m^-2 | Modelled total upper-state column density; legacy m2 does not mean area |
| intrinsic_gaussian_sigma_m | m | Intrinsic Gaussian standard deviation; auxiliary pm display, not ILSF FWHM |
| source_background_amplitude_W_m2_sr_m | W m^-2 sr^-1 m^-1 | Source-background amplitude defined by the model |
| response_tilt_fraction |1 | Model response-tilt coefficient |
| background_slope_fraction |1 | Model background-slope coefficient |

Outputs are not clipped; nonphysical predictions remain visible and flagged. No posterior interval
or experimental accuracy is provided. All three nominal instruments were represented in training;
the interaction arm does not establish support for arbitrary spectrometers.

## 4. Prediction boundary and later adapters

[The loader/predictor](../../src/arspectwin/learn/m1_frozen_predictor.py) reuses the existing CPU
`GroupedRidgeModel`, frozen coefficients and train transforms without refitting normalization.
NPZ access whitelists observed features, exposure, nominal metadata, identities, eligibility and
saved predictions. It does not read `targets_SI`, native truth, expected spectra or ablation arrays.
Historical metrics in the training manifest are not model inputs or browser accuracy estimates.
Physical inverse estimates are not used as inputs.

The public `FeatureObservation` accepts only:

- Observation ID, schema version and `feature_contract_sha256`;
- Exactly ordered feature names, `rate_counts_s`, counts/s units and count definition;
- Exposure in seconds, four nominal metadata values in metres, profile/configuration identity and medium;
- Explicit eligibility and its reason.

Extra truth fields are rejected. Rates already have counts/s units and are not divided by exposure
again. Feature name/order/unit/count/protocol and nominal-instrument mismatches yield explicit failure
states; there is no guessed mapping or imputation.

```python
from arspectwin.learn.m1_frozen_predictor import FrozenFeaturePredictors, FeatureObservation

models = FrozenFeaturePredictors("reports/m1_intake_ridge_20261005_v0.1.0")
arm = "common_plus_local__bands_only"
observation = models.observation(1, arm)  # saved-feature adapter; no labels
result = models.predict_features(arm, observation)  # source checks before/after
# A later external adapter must follow models.contracts[arm].
```

This is an ordered-feature API, not an arbitrary raw-spectrum CSV importer. A later native
observation adapter must check wavelength medium, count definition, exposure, masks, common/local
projection and calibration provenance before constructing the object. A protocol hash checks the
declared interface, not the physical correctness of caller-supplied data or calibration.

Exposure or features outside saved train minima/maxima trigger warnings only: no clipping, new
statistical transform or confidence claim. Being inside a range does not establish reliability.
Calibration errors, additional species and missing processes need separate applicability assessment.

## 5. Persistence and local access

Each session contains `browser.inputs.json`, page assets and `requests/<receipt-ID>.json`.
Every accepted prediction request preserves success, exclusion or exception. Source drift and
unknown observation failures also get receipts. Malformed JSON or extra truth fields are rejected
with HTTP400 before sample admission. Browsing writes no scientific outputs. Existing training,
feature and native-data directories cannot be used for session output.

| HTTP route | Behaviour |
|---|---|
| GET /api/catalog | Complete192-slot/six-model inventory; no prediction |
| GET /api/observation?index=…&model=… | Native spectrum and saved output; no prediction |
| POST /api/predict | Only row_index/model_id; one model evaluation and a receipt |

Host/Origin are limited to the loopback listener; JSON requests are capped at8192 bytes. Unknown
routes are rejected and arbitrary file download is not exposed. Source drift clears stale browser
results and disables use. Late responses cannot replace the current observation selection.
Do not expose this development service publicly: multi-user authentication/queues are not provided.

## 6. Executed checks and limitations

40 Python tests passed in7.64s:25 new prediction/source/receipt/HTTP contracts plus15 existing CPU
numerical tests. Three Node frontend tests passed for read-only browsing, explicit prediction,
late-response isolation and failure clearing. Ruff checked six files and strict Mypy four source
files. The full repository suite was not run.

All400 current source bindings remain unchanged. Three instruments × six models gave18 actual
single-row predictions, compared with stage107 saved CPU outputs. Maximum
`abs(new−saved)/frozen_train_target_scale` was **1.82898e-15**, below **1e-10**.
This checks numerical interface equivalence, not physical accuracy; the reference was not rerun.
The admission/browse/18-prediction/one-exclusion guard checkpoint recorded zero new forward,
training, inverse, feature-projection or forbidden-label/expectation access. That checkpoint took
50.4073s, excluding later UI work and documentation.

One additional prediction was clicked and visibly completed in the browser, with its own receipt.
The final inventory contains20 accepted requests:19 evaluations and one exclusion. Chinese and
English plots/tables were viewed, as were the excluded row's six null values and disabled button.
The temporary listener was terminated during cleanup, producing terminal exit1. A final live guard
checkpoint was not written; its initial UI zero must not be presented as a final total. The final
19 evaluations are counted from durable receipts instead.

[Initial checkpoint](../../reports/m1_prediction_browser_evidence_20261005_v0.1.0/execution-receipt.json) /
[Final receipt inventory](../../reports/m1_prediction_browser_evidence_20261005_v0.1.0/final-receipt-inventory.json) /
[Software and UI checks](../../reports/m1_prediction_browser_evidence_20261005_v0.1.0/software-checks.json).

Cosmetic limitation: after language toggling, the All-option text retains its startup language;
opening with `?lang=en` initializes English options. Machine status codes/source IDs are not
translated. No new physical data or third-party code was introduced.

## 7. Project position and next step

The simulation → features → learning → physical recovery → joint-diagnostics chain has saved
results. This stage makes the latest learning models selectable and usable. Next: a unified local
navigation entry connecting simulation workbench, latest prediction browser and same-observation
diagnostics, with explicit model versions and result provenance. Historical packages stay read-only;
the current six models will not be retrained.
