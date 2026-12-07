# M1 forward simulation batch recipe (stage one)

`configs/simulate/ar_i_m1_forward_recipe_v0.1.0.yaml` binds five inputs: preview config, scenario config, atomic snapshot, line selection, and generic instrument config. Each has a recipe-relative path and actual file SHA-256. The runner verifies every input before creating output, then produces a forward `preview/` and three-scenario `scenarios/` under a new directory. It calls the existing forward APIs rather than duplicating physics code. A completed step records hashes for its three files; a failed step retains error type and message, and any downstream step is explicitly skipped. Output directories cannot be overwritten.

```powershell
.venv\Scripts\arspec simulate run-m1-forward-recipe configs/simulate/ar_i_m1_forward_recipe_v0.1.0.yaml <new-output-dir>
.venv\Scripts\arspec simulate validate-m1-forward-recipe-run <output-dir>
```

This repository does not redistribute the NIST-derived atomic snapshot. The recipe points to a local `data/processed/` file; on another machine, an authorized user must supply the identical content and verify its hash. The line selection still awaits human review, and atomic-source rights remain `unknown`. A successful run demonstrates software replay under explicit assumptions, not physical or experimental validation. “Temperature” here is excitation temperature, not electron temperature.

This is stage one of the batch recipe: it rebuilds preview and scenario spectra from configs without depending on any prior `reports/` directory. Stage two now reruns [pixel-sampling and electronics pilots](m1_detector_pilot_recipe.en.md) from six validated source artifacts, but does not yet rebuild all six upstream branches from atomic files. Width inversion and the cross-module index still use their existing artifact interfaces.

The local run is in `reports/pre_experiment_ar_i_m1_forward_recipe_run_v0.1.0/`: both steps completed and all three scenarios have `success` status. The rebuilt preview agrees pixel-for-pixel with the earlier saved 2048-pixel preview under the same conditions (maximum absolute difference `0` counts; relative L1 difference `0`). This checks replay consistency, not physical accuracy.
