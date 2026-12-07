# M1 multi-batch spectrum and model comparison platform

## Outcome

The expanded simulations and model comparisons now have a separate offline entry.
This step assembles saved, source-bound results only: no new conditions, noise or training,
and no overwrite of the old demonstration entry.

Local entry: [English platform](../../reports/pre_experiment_ar_i_m1_expanded_portal_v0.1.0/index.en.html) /
[中文](../../reports/pre_experiment_ar_i_m1_expanded_portal_v0.1.0/index.zh.html).

All 200 observations, 49 unique physical groups and six old/new model versions remain.
The original 132 rows and additional 68 rows are individually selectable. Each version
retains 150 finite predictions and fifty exclusions. New base equals new summary predictions,
not a second independent improvement.

## Use

1. Open the entry; it starts on the expansion batch's first novel case and first noisy row.
2. Select batch, case and observation. Split, exposure, sample status and pixel coverage update.
3. Select the 650–950 nm overview or 749.5–752.5 nm detail. Only the 804 saved feature pixels
   are displayed, not a full continuous spectrum. Only adjacent original pixels are joined;
   unselected windows remain gaps and no interpolation data are generated.
4. Compare configured truth and all six saved predictions, in SI units. The wide table scrolls
   horizontally.
5. Selecting an ideal reference retains its spectrum/truth, but predictions show
   “— / excluded_source”, never zero-filled values.
6. Review fixed-scale errors, split/QC coverage, both CPU preview batches and detailed reports.

Raw counts, masks and nonfinite values remain. Masked pixels can still be marked; missing
counts become browser `null`, not zero. Warnings, failures and finite nonphysical predictions
are not filtered out. The current actual batch has no failed/nonphysical predictions.
The plot ordinate is pixel-integrated counts, not normalized intensity or spectral radiance.

## Construction

```mermaid
flowchart LR
    A[Bound union\n200 × 804 counts, masks, SI truth] --> D[Offline assembler]
    B[Saved predictions\n200 × 6 × 6 and statuses] --> D
    C[Fixed-scale comparison\nValidation, test, group deletion] --> D
    E[Two CPU preview and coverage batches] --> D
    D --> F[Bilingual HTML and local JS/CSS]
    D --> G[Byte-identical CSV, NPZ and detailed reports]
    F --> H[Batch, case, observation selection\nCanvas and parameter table]
```

Implementation is in `src/arspectwin/simulate/m1_expanded_portal.py`; package-local HTML/CSS/JS
templates are declared in setuptools package-data. No CDN, remote font, front-end dependency
or network request is required. Local `spectra-data.js` avoids `fetch` of local files and is
approximately 4.35 MB. Algorithms are not implemented only inside notebooks.

Observation records are checked in order; the comparison must bind the same prediction and
merged dataset manifests. Existing comparison validation gates the scientific sources before
assembly. Twenty-eight generated/copied files have output hashes and 34 source records bind
configuration, implementation, templates, parent batches and copied assets. Detailed reports
retain their relative directory structures so CSV/NPZ links resolve correctly.

Commands:

```powershell
.venv/Scripts/arspec simulate build-m1-expanded-portal reports/pre_experiment_ar_i_m1_expanded_portal_v0.1.0 configs/simulate/ar_i_m1_expanded_portal_v0.1.0.yaml
.venv/Scripts/arspec simulate validate-m1-expanded-portal reports/pre_experiment_ar_i_m1_expanded_portal_v0.1.0
```

Existing outputs are refused; new snapshots require new identities/directories.
An ordinary browser can open local HTML. If the in-app browser rejects `file://`, preview only
the report directory on loopback:

```powershell
.venv/Scripts/python -m http.server 8768 --bind 127.0.0.1 --directory reports/pre_experiment_ar_i_m1_expanded_portal_v0.1.0
```

The workspace is not exposed and the server does not listen externally. The live repository
execution log lies outside this restricted HTTP root; its relative link works when HTML is
opened offline at the original repository location. Relocation requires rebuilding navigation
links. Scientific replay still requires the saved local source paths; this is not an independent
redistributable recomputation package.

## Interpretation

The page reuses the previous fixed-scale comparison, without selecting a new default model.
Validation/test each contain eighteen rows in six groups, including viewed old development
cases: development diagnosis, not a fresh blind test. The new summary improves tilt/slope
errors but worsens temperature/column scale, while the old combined model retains lower
composite test error. Not every metric improved.

Excitation temperature is not electron temperature. Third-party atomic source release review
remains pending. Copied arrays/images are not published as a public database. No atomic,
cross-section, calibration or experimental data were added.

The live log is navigation, not a numerical input. Later documentation changes do not invalidate
this scientific snapshot. The old portal retains its original document-binding policy and is
not rebuilt here.

## Debugging and acceptance

Actual assembly and source/copy/page replay were executed; copies are byte-identical and browser
scripts perform presentation only. Targeted tests cover no overwrite, retained slots/masks/units,
missing/failure preservation, wrong source identity/row order and rehashed page tampering.

The copied tamper-test root explicitly relocates live documentation links and validates a clean
copy before corrupting the page, avoiding a spurious pass from unrelated navigation metadata.
Nine related targeted tests passed, and the strengthened clean-copy-then-tamper test was
rerun successfully. Scoped Ruff and one-module Mypy passed;
template packaging declarations were checked, but wheel installation was not tested.

Actual browser checks covered language switching, the 27-pixel detail window, six blank
ideal-reference predictions and a novel test-case switch. No JavaScript console errors were
recorded at that time. The screenshot is UI acceptance evidence, not new physical data.

![Actual novel test-case interface](../../reports/portal_ui_qa_20261002_v0.1.0/preview.zh.jpg)

## Progress and next step

The previous step established development expansion and model comparison; this step makes
those artifacts directly accessible through one interface. Core algorithms remain in the
package and future experimental intake remains separate from presentation.

Next, add a traceable simulation-job interface: configuration/parameters create a new task,
retaining runtime status, failures and artifact indexing, then connect it to the platform.
Start with a single-job workflow without mutating existing scientific snapshots. Arbitrary
online parameter simulation is not implemented by this step.
