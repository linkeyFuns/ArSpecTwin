# Assumed exposure and count noise for M1 scenario differences

This tool reads a validated full-spectrum M1 scenario artifact. It holds the atomic snapshot,
line selection, response and instrument line-spread function fixed, varying exposure only.
Expected pre-clipping counts from the full CPU forward calculation are scaled linearly with
exposure. Nonzero detector nonlinearity blocks this shortcut. The instrument YAML hash must
match the one in the scenario artifact.

```powershell
.venv\Scripts\arspec simulate compare-m1-scenario-noise `
  reports\pre_experiment_ar_i_m1_scenario_comparison_view_v0.1.4 `
  configs\instruments\generic_silicon_oes_v1.yaml `
  reports\my_m1_scenario_noise.json --exposures-s 0.01,0.1,1
.venv\Scripts\arspec simulate validate-m1-scenario-noise reports\my_m1_scenario_noise.json
```

For each exposure–scenario pair, only pixels below full well under **both** hypotheses and not
marked bad are used. Under an explicit assumption of two independent acquisitions with
diagonal pixel noise, difference variance in count² is

`μreference + μalternative + 2σread² + 2(q²/12)`, where `μ` is the expected count including
dark current and `q = full_well_counts/(2^adc_bits−1)`. The reported
`max_pixel_standardized_difference` is the largest per-pixel absolute difference divided by
its standard deviation; `aggregate_standardized_distance` is the Euclidean norm of these
standardized pixel differences. This reuses the existing count-noise approximation; no noise
parameter is fitted from measurements. The first configured scenario remains the reference.
For older `1.0.0` scenario artifacts without an explicit comparison status, reference
availability is determined from the successful, dark-subtracted reference signal rather than
being incorrectly marked unavailable.

The non-overwriting, content-hashed JSON binds the scenario manifest, arrays and instrument file
and retains every exposure–scenario row. Failed scenarios, unavailable references, zero usable
pixels and numerical failures have distinct statuses. Pixels at full well are excluded and
counted. The distance is **not** detection probability, statistical significance, measured SNR
or retrieval accuracy. Calibration, atomic-constant uncertainty, background, correlated noise
and model discrepancy are absent. All generic-instrument electronics values are assumptions.

Schema `1.1.0` adds a free-overall-brightness ablation. With dark-subtracted reference and
alternative signals `r_i` and `s_i`, it chooses a nonnegative factor `a` minimizing
`Σ_i (s_i−a r_i)²/v_i` on the **same pixel mask and fixed difference variances** `v_i` as the
fixed-brightness contrast. The factor is capped so the scaled reference remains below full well
on those pixels; reaching the cap is recorded as `saturation_limited`. The report retains both
distances and the fitted factor. Zero reference signal and numerical profile failures have
explicit statuses without erasing the original distance. Because the variance is not recomputed
as `a` changes, this is a shape diagnostic, not a full heteroscedastic statistical fit. Older
`1.0.0` reports remain readable.

With the local four-scenario assumption artifact, all 12 rows at `0.01/0.1/1 s` completed.
Relative to the reference, the higher-excitation-temperature distances are approximately
`0.984/3.238/9.841`, and doubled-column-density distances are `37.47/120.89/317.75`.
At `1 s`, one reference pixel and two doubled-column-density pixels reach full well and are
excluded where relevant. Excitation temperature is not electron temperature. The figures derive
from a local atomic snapshot with unresolved redistribution rights, are not released, and do not
establish real argon-discharge performance.

At the same assumed `0.1 s`, profiling gives `a=2` for doubled column density and reduces its
distance from `120.89` to numerical zero. The higher-excitation-temperature distance changes
from `3.238` to about `3.237`; the doubled-width distance changes from `1.945` to about `1.945`.
Thus the density change is mainly overall brightness in this model, while the other changes leave
shape residuals. This does not establish experimental identifiability.
