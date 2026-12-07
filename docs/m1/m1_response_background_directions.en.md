# Local spectral-direction comparison: response tilt and source-continuum slope

This step asks a more specific question than either separate sweep: in the current Ar I M1 simulation, do **wavelength-dependent instrument-response tilt** and **source-continuum slope** create similar pixel-spectrum changes? It uses one reference simulation truth, the 0.10 nm ILSF instrument, 292 existing fit pixels, and count standard deviations calculated from expected counts. No experimental spectrum or new physical data is imported. Excitation temperature is not electron temperature.

The response direction is a central difference between relative-response tilts `−0.05` and `+0.05`, with both lines and continuum propagated under each instrument. The background direction is a central difference between source-continuum slopes `0.0` and `0.4`, centered on the reference slope `0.2`; lines and instrument response stay fixed in that direction. Both derivatives are weighted by the same pixel-count standard deviations. The flat-response fast line backend differs from the general CPU forward calculation by `3.55×10⁻⁵` relative L2, below its recorded `10⁻³` tolerance.

Three comparisons are made in noise-whitened space: (1) raw directions; (2) directions after orthogonally removing the freely fitted source-background amplitude; and (3) directions after removing the local tangent span of excitation temperature, upper-column density, intrinsic Gaussian width, and background amplitude. The acute angle uses absolute cosine: 0° means parallel or antiparallel, 90° means orthogonal. We also report how much of each original weighted norm survives projection. The projection modes are an **ablation path**, not removal of a physical process from the forward model.

| Projection condition | Acute separation angle | Response norm retained | Background norm retained |
| --- | ---: | ---: | ---: |
| None | 65.56° | 100.00% | 100.00% |
| Background amplitude removed | 79.48° | 92.59% | 39.14% |
| All four fit tangents removed | 49.14° | 23.98% | 39.09% |

The raw spectral directions are not parallel; after removing background amplitude, their residuals are more nearly orthogonal. When all four existing parameters may adjust, about 76% of the weighted response-tilt direction and 61% of the background-slope direction are locally absorbed, and the remaining acute angle is about 49°. Thus, at this reference point, pixel mask, and noise weighting, the two mismatches retain **different local residual directions**, while substantial parameter compensation remains. Angle is not detection significance. This is neither proof of unique joint nonlinear recovery nor an experimental identifiability result. If a signature is fully absorbed, the code returns a null angle and explicit status rather than falsely reporting orthogonality.

The artifact `reports/pre_experiment_ar_i_m1_response_background_directions_v0.1.0/` saves the raw difference vectors, four fit tangents, pixel mask, count standard deviations, source hashes, bilingual summaries, and comparison figure. Validation recomputes vectors and metrics from bound simulation sources. Commands:

```powershell
.venv\Scripts\arspec simulate compare-m1-response-background-directions <new-output-dir> configs/simulate/ar_i_m1_response_background_directions_v0.1.0.yaml
.venv\Scripts\arspec simulate validate-m1-response-background-directions <output-dir>
```

The finite-amplitude study is now executed; see [six-parameter joint recovery](m1_joint_response_background.en.md). Three noise-off cases recover near truth, but two noisy joint fits hit the temperature bound. Next, use off-line continuum pixels from the same spectra to add shape information, retaining the current window-only ablation.
