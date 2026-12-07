# M1 detector-pilot replay recipe

This recipe connects the existing pixel-sampling and electronics pilots. It takes six independently validated source-continuum artifacts, holds the simulated source radiance fixed to the 2048-pixel, assumed 0.10 nm ILSF reference, reruns paired noise/recovery for each arm, and builds separate pixel and electronics comparisons. The electronics comparison uses the 4096-pixel arm as its baseline. The six arms are 2048, 4096, and 8192 pixels, plus one-factor stress tests with 30-count read noise, 10000-count full well, and halved count conversion. It calls existing physics and inference APIs; it does not introduce another spectral or noise algorithm.

The [`recipe YAML`](../../configs/infer/ar_i_m1_detector_pilot_recipe_v0.1.0.yaml) binds all six source manifests and the noise config by SHA-256. The runner checks each source's full artifact chain before output; its run manifest records input and per-step output hashes. Output cannot be overwritten. An arm failure does not prevent independent arms from running; comparisons with missing dependencies are explicitly skipped. Error type, message, and any written files remain recorded, while each noise artifact retains all draw and fit statuses.

```powershell
.venv\Scripts\arspec simulate run-m1-detector-pilot-recipe configs/infer/ar_i_m1_detector_pilot_recipe_v0.1.0.yaml <new-output-directory>
.venv\Scripts\arspec simulate validate-m1-detector-pilot-recipe-run <output-directory>
```

Both comparators recheck common source radiance, scenarios, seed, exposure, line and atomic identities, allowing only the declared pixel or electronics factors. They also require the recorded fast-backend/CPU golden agreement. A `pilot_pass` is a rule under these simulation assumptions, not a calibration, confidence statement, or measured performance. The model parameter is excitation temperature, not electron temperature. The source artifacts still depend on a local, nonredistributed atomic snapshot; redistribution rights and human line-selection review remain outstanding.

This recipe still starts from validated source artifacts. A separate [six-branch upstream recipe](m1_detector_source_recipe.en.md) can rebuild them from the atomic snapshot and configs, and an [automatic handoff command](m1_detector_pipeline.en.md) now connects that upstream run to this recipe. Running this replay alone must still not be described as a zero-to-end run.

The local completed run is in `reports/pre_experiment_ar_i_m1_detector_pilot_recipe_run_v0.1.3/` (8/8 steps). Both comparison `rows` match the earlier individually run comparisons field-for-field. Failed runs `v0.1.0`–`v0.1.2` retain their error states, but the recipe file was subsequently corrected, so those historical runs no longer pass current recipe-hash replay validation; they are diagnostic records, not completed runs.
