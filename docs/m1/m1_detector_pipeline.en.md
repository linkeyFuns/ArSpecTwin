# M1 source-to-detector pilot handoff

`run-m1-detector-pipeline` connects a six-branch source-forward run to the pixel/electronics noise pilot. It takes only the upstream run directory, noise config, and a **new** output directory. Before writing, it validates all 30 upstream stages, six source artifacts, and the noise config. It then generates `pilot-recipe.yaml` with the six resolved source paths and actual SHA-256 values and executes the existing eight-step pilot. A top-level manifest binds the upstream run, noise config, generated recipe, and downstream run by hash and status. The older hand-written recipe and CLI remain supported.

```powershell
.venv\Scripts\arspec simulate run-m1-detector-pipeline reports/pre_experiment_ar_i_m1_detector_source_recipe_run_v0.1.0 configs/infer/ar_i_m1_source_background_noise_v0.1.0.yaml <new-output-directory>
.venv\Scripts\arspec simulate validate-m1-detector-pipeline <output-directory>
```

Output directories cannot be overwritten. An incomplete upstream run is rejected before creating output. A downstream failure retains the generated recipe, any partial artifacts, and an explicit failure status. Validation rechecks the upstream source chain, all six generated paths and hashes, and the downstream artifact; it does not trust only a top-level flag. The program still runs **assumption-based simulations** of the generic instrument and background, with no experimental data, calibration, or new physical process. Its temperature parameter is excitation temperature, not electron temperature. Atomic-snapshot redistribution rights and human line-selection review remain unresolved.

To start from local atomic files, first run the [six-branch source recipe](m1_detector_source_recipe.en.md), then pass its directory to this command. Together the two commands provide a traceable handoff without manually entering six new source paths. The handoff does not establish experimental transferability of the pilot screens.

The local run is in `reports/pre_experiment_ar_i_m1_detector_pipeline_v0.1.0/`: all eight downstream steps completed and the top-level validator passed. Noise arrays for all six arms are element-for-element equal to the earlier run using the old source directories. Physical/numerical comparison-row fields agree, while `noise_manifest_sha256` changes as expected because the new source paths and provenance chain differ. The complete JSON rows therefore must not be described as field-for-field identical.
