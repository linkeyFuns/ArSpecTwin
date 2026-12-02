# Paired M1 recovery with source-propagated background

This step uses the previously propagated smooth source-background counts as part of a noise-free synthetic observation and measures their effect on the three-parameter M1 inverse. The background shape, amplitude, and switch are inherited numerical assumptions. No free–free, free–bound, or other emission mechanism or measured data is introduced. M1 parameters are **excitation temperature**, total upper-level column density, and intrinsic Gaussian width; excitation temperature is not electron temperature.

Each scenario retains the preceding fit pixels, physical bounds, starts, and weights. The observation is full-CPU expected line counts plus source-propagated background counts. Weights remain those calculated for the earlier detector-template-on observation; they do not change with this background profile. The paired arms are `source_modeled`, fitting the source amplitude alongside the three line parameters, and `source_ignored`, fitting only the line parameters. Source-amplitude bounds and starts convert the preceding peak-count fractions through the detector-midpoint unit-source response into `W m⁻² sr⁻¹ m⁻¹`.

```powershell
.venv\Scripts\arspec simulate recover-m1-source-background `
  reports\my_source_continuum reports\my_source_background_recovery
.venv\Scripts\arspec simulate validate-m1-source-background reports\my_source_background_recovery
```

The nine local Ar I scenarios yielded 18 optimizer solutions: all nine modeled fits are interior and all nine ignored-background fits are boundary-limited. Against the corresponding earlier detector-template fit, the largest absolute relative parameter shift is `5.3×10⁻¹⁰ %` for the modeled arm and `5.1×10⁻⁴ %` for the ignored arm. Boundary-limited estimates are not stable parameter estimates. Modeled weighted sums of squared residuals are approximately `2.17–2.19×10⁻¹⁰`; ignored-background values are `3586.84–3622.41`. Thus, for **this smooth shape, band, and fit window**, source transport and the detector-count template are nearly equivalent for fitted parameters. This does not establish equivalence for other continuum shapes, instrument edges, or actual calibration. Omitting background remains pathological with either construction.

Every scenario, arm, and optimizer start has an explicit status. Failed or switch-off cases retain rows and `NaN` parameter arrays rather than being dropped. The non-overwriting artifact records input paths and SHA-256 hashes, fit pixels, parameter shifts, residuals, boundaries, and attempt details. The atomic snapshot is local and rights-pending; these results test simulation assumptions, not experimental validity.
