# Config-driven rebuild of two M1 ILSF truth sources

The existing six-branch source recipe now also supports a `1.1.0` topology dedicated to two assumed ILSF truth branches, `ilsf_0p09` and `ilsf_0p11`. The older `1.0.0` six-branch recipe and saved-run validation remain unchanged. Each new branch uses the same five stages: preview, three-scenario CPU forward run, fast-backend agreement with the CPU golden implementation, background ablation, and source-continuum transfer. The implementation reuses the existing algorithms rather than copying a separate width-forward code path or adding a physical process.

The [`recipe YAML`](../../configs/simulate/ar_i_m1_width_truth_source_recipe_v0.1.0.yaml) binds the local atomic snapshot, line selection, scenarios, background, preview, and two instrument configs by SHA-256. The 0.09/0.11 nm values are explicit **assumed simulation ILSF FWHM values**, not measured widths or an uncertainty estimate. A failed branch retains partial files and error status; its downstream stages are skipped explicitly while the other branch continues. Output directories cannot be overwritten.

```powershell
.venv\Scripts\arspec simulate run-m1-detector-source-recipe configs/simulate/ar_i_m1_width_truth_source_recipe_v0.1.0.yaml <new-output-directory>
.venv\Scripts\arspec simulate validate-m1-detector-source-recipe-run <output-directory>
```

The resulting `ilsf_0p09/source/` and `ilsf_0p11/source/` can be bound in the [width-handoff truth config](m1_width_pipeline_handoff.en.md), where the existing inversion checks again that only ILSF width differs from the new pipeline's nominal source. Successful numerical reconstruction is not an independent ILSF calibration. The two unconstrained widths remain structurally non-identifiable, excitation temperature is not electron temperature, and this step does not change atomic-data rights or human line-selection review status.

The local run is in `reports/pre_experiment_ar_i_m1_width_truth_source_recipe_run_v0.1.0/`; all 10 stages across two branches completed and an independent validation passed. Every array in both new source NPZ files matches its old same-condition counterpart element-for-element, with maximum absolute source-background-count difference `0 count`. The new [`rebuilt truth handoff config`](../../configs/infer/ar_i_m1_width_truth_handoff_rebuilt_v0.1.0.yaml) refers only to these new artifacts, not to the old truth-report directories.
