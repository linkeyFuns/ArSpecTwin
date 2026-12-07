# Deterministic M1 multi-exposure fusion (simulation)

This module runs the full generic-spectrometer CPU forward chain on the same M1 intrinsic spectrum at multiple hypothetical exposures. It retains each frame's quantized counts, linear expected counts, saturation mask, and bad-pixel mask. Only unsaturated, non-bad frames contribute to a pixel. Pixels with no usable frame remain explicitly `unobserved` with `NaN` rates; failed frames retain `model_failed` and a reason rather than becoming zero-valued observations.

For each usable frame, the known synthetic dark rate is subtracted before division by exposure time, producing counts/s. Pixel-wise normalized weights use the existing shot/read/ADC-quantization variance approximation. The output retains both weights and a **predicted** standard deviation of the fused rate. Because these frames are deterministic and quantized, that standard deviation comes from a noise model, not repeated measurements. Quantization can yield negative dark-subtracted rates; they are not silently clipped. Nonzero detector nonlinearity is explicitly blocked because this module does not correct it.

The local 12-line example uses `0.01,0.1,10` seconds. All three frames completed. The 10-second frame had 18 saturated pixels, but shorter frames remained usable there, leaving all 2,048 pixels combined and zero `unobserved`. This demonstrates the mask/fusion logic for the current synthetic inputs, not a measured dynamic-range or noise claim. The atomic source's redistribution rights remain unreviewed; source and output stay local and Git-ignored.

```powershell
.venv\Scripts\arspec simulate fuse-m1-exposures configs\simulate\ar_i_m1_pre_experiment_preview_grid_checked_v0.1.1.yaml data\processed\ar_i_4p4s_650_950_nist_asd_5.12_20260911.yaml configs\models\ar_i_m0_line_selection_v0.1.0.yaml configs\instruments\generic_silicon_oes_v1.yaml reports\pre_experiment_ar_i_m1_exposure_fusion_v0.1.1
```

Use `--exposures-s "0.02,0.2,2"` for a strictly increasing exposure axis. Non-overwriting outputs include an NPZ, per-frame and per-pixel CSVs, a figure, and an input/output SHA-256 manifest. [View the local result figure](../../reports/pre_experiment_ar_i_m1_exposure_fusion_v0.1.1/m1-exposure-fusion.png). Future measured-frame use still requires separate review of wavelength/response/dark calibration, nonlinearity, and read noise; this output is not experimental data.
