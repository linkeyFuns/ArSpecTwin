# M1 rebuilt-pipeline index

This index binds the completed six-branch forward-source run, detector pilot, rebuilt width-truth sources, and width report/figures into one replayable provenance chain. It runs the three top-level validators, then checks paths and manifest hashes for the 8192-pixel nominal source, 2048-pixel amplitude reference, and both 0.09/0.11 nm width-truth sources. It then reuses the five-module index validators and bilingual summaries. A mixture of older width sources or another pilot run is rejected.

```powershell
.venv\Scripts\arspec simulate index-m1-pipeline <new-output-dir> <detector-pipeline-dir> <width-handoff-dir> <width-truth-source-run-dir>
.venv\Scripts\arspec simulate validate-m1-pipeline-index <output-dir>
```

The completed local index is in `reports/pre_experiment_ar_i_m1_rebuilt_pipeline_index_v0.1.0/`. `m1-pipeline-source-chain.manifest.json` binds the three upstream run manifests and the five-module index by SHA-256. The `.zh.md` and `.en.md` summaries copy recorded states; they do not recompute physics.

The forward view uses `pixel_8192/preview` from the six-branch run (assumed 0.10 nm ILSF FWHM; 650–950 nm display). The pixel pilot records 2048 as `interior_only` and 4096/8192 as `pilot_pass`. High read noise is `pilot_fail`; low full well is `saturated`. Six fixed-ILSF mismatch rows are boundary-limited, and nine unconstrained-width rows are non-identifiable. These are statuses under distinct conditions, not a pooled diagnostic accuracy or experimental calibration result. Atomic-source rights remain `unknown`, and line selection awaits human review.

A useful next step is a portable relative-path/package check so moving the workspace does not break absolute-path provenance; this should not change the simulation values.
