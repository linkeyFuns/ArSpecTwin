# M1 six-branch source-forward recipe

This recipe independently rebuilds the six source-continuum artifacts needed by the detector pilots from hash-bound local atomic and configuration inputs. Shared inputs are the atomic snapshot, line selection, three-scenario config, and background config; each branch adds a preview grid and instrument config. The branches cover 2048/4096/8192 pixels and, relative to the 4096-pixel baseline, assumed 30-count read noise, 10000-count full well, and halved count conversion. Existing forward APIs perform all numerical work; the recipe adds no physical model or external data.

Each branch has five stages: preview spectrum, three-scenario CPU forward run, fast-backend agreement with the CPU golden implementation, detector-count-background ablation, and source-continuum transfer. Failed scenarios, a backend tolerance violation, or incomplete source transfer mark that stage failed while retaining any written artifact. Downstream stages in that branch are explicitly skipped; other branches continue. SHA-256 identities bind inputs and completed outputs. Existing output directories cannot be overwritten.

```powershell
.venv\Scripts\arspec simulate run-m1-detector-source-recipe configs/simulate/ar_i_m1_detector_source_recipe_v0.1.0.yaml <new-output-directory>
.venv\Scripts\arspec simulate validate-m1-detector-source-recipe-run <output-directory>
```

The source amplitude is an assumed background control, not a measured or literature-established continuum emissivity. The generic response, ILSF, and electronics values are simulation assumptions. Completion establishes software reconstruction and the declared numerical agreement gates for these local inputs, not calibration or plasma-diagnostic accuracy. The fitted parameter is **excitation temperature**, not electron temperature. The local NIST-derived atomic snapshot is not redistributed with the repository; redistribution rights and human line-selection review remain outstanding.

Each resulting `branch/source/` can feed the [detector-pilot replay recipe](m1_detector_pilot_recipe.en.md), which performs noise sampling, paired recovery, and pixel/electronics comparisons. An [automatic handoff command](m1_detector_pipeline.en.md) now generates that downstream recipe without manually entering six source paths and hashes.

The local run is in `reports/pre_experiment_ar_i_m1_detector_source_recipe_run_v0.1.0/`; all 30 stages across six branches completed. All five arrays in each new `m1-source-continuum.npz` match the corresponding prior artifact element-for-element, with a maximum absolute source-background-count difference of `0 count`. This establishes software replay consistency for unchanged inputs, not increased experimental credibility of the physical model.
