# Switchable smooth additive background in M1 recovery

This step introduces a smooth additive template in **detector expected-count space**. It is neither a source-grounded plasma continuum emissivity nor propagated through the spectrometer response/ILSF. For pixel-center wavelength `λᵢ`, define `qᵢ=1+s·2(λᵢ−λmid)/(λmax−λmin)` and inject `bᵢ=f·S_peak·qᵢ`, where `S_peak` is the dark-subtracted peak of that scenario's saved full-CPU spectrum. The switch, `f=0.01`, slope `s=0.2`, bounds, and starts are explicit numerical assumptions in [`ar_i_m1_background_ablation_v0.1.0.yaml`](../../configs/infer/ar_i_m1_background_ablation_v0.1.0.yaml), not measurements. With `background_enabled: false`, injection is exactly zero and both background arms remain recorded as `disabled`.

```powershell
.venv\Scripts\arspec simulate ablate-m1-background `
  reports\my_backend_audit `
  configs\infer\ar_i_m1_background_ablation_v0.1.0.yaml `
  reports\my_background_ablation
.venv\Scripts\arspec simulate validate-m1-background reports\my_background_ablation
```

Each scenario has three arms: `off_reference` (no background, three-parameter fit), `on_modeled` (injected background, three physical parameters plus positive background amplitude fitted), and `on_ignored` (injected background, three-parameter line-only fit). The arms share one unsaturated, non-bad line-window mask and fixed count weights calculated from the background-on input. Every optimizer start, failure status, boundary hit, and input hash is retained. The modeled arm knows the exact template **shape** but not its amplitude; this is an intentionally idealized control, not evidence that arbitrary real backgrounds are equally recoverable.

Across the nine local Ar I joint scenarios, both off and modeled arms yielded 9/9 interior solutions. Modeled-background intrinsic-width shifts relative to off were at most `2.96×10⁻⁷`. The injected center amplitude was approximately 1% of line peak, or `91–92 counts/pixel`; its fitted relative error was about `2.4×10⁻⁸`. All 9 ignored-background solutions hit parameter bounds, with count-space `χ²≈3586–3622`, compared with about `2.2×10⁻¹⁰` for the other arms. Ignored-background width shifts from the off arm were `13%–38%`, but these are **boundary-limited and must not be treated as reliable parameter-bias estimates**. The result shows visible model mismatch under this specified additive-count hypothesis, not a claim about all OES backgrounds or experiments. Excitation temperature is not electron temperature. The local atomic snapshot remains rights-pending, so artifacts stay in ignored `reports/` paths.
