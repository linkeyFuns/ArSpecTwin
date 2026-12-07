# Gaussian line-width decomposition kernel

This step adds `fit_gaussian_width_decomposition` to test whether an independent ILSF-width constraint resolves the two-width degeneracy of the current Gaussian model. It is a restricted numerical kernel with **known integrated radiance for each line**. It is not a full M1 joint inversion of excitation temperature, column density, continuum, and widths, and it makes no claim about a real instrument's calibration accuracy.

## Three-state ablation

| `mode` | Operation | Output status |
| --- | --- | --- |
| `fixed_ilsf` | Fix the input instrument's ILSF and fit intrinsic Gaussian standard deviation only | `recovered`, `boundary_limited`, or `fit_failed` |
| `independent_constraint` | Fit intrinsic standard deviation and ILSF FWHM; accept only a width and standard uncertainty passed by the independent-source gate | Same statuses, with a separate calibration-constraint residual |
| `no_constraint` | Do not optimize two free widths | Explicit `not_identifiable`, with no estimates or fit attempts |

The constrained objective is the weighted sum of squared line-pixel count residuals plus one independent width-measurement term: `[(FWHM_fit − FWHM_cal)/u(FWHM_cal)]²`. Width and uncertainty use SI metres. Fit bounds must be explicitly supplied by the caller; the software does not invent them. Every multistart outcome and failure is retained, and line-data and constraint residuals are reported separately. Snapshot and source hashes are checked again immediately before fitting.

A test-only synthetic single line and synthetic constraint fixture exercise the path. An incorrect fixed ILSF is absorbed into intrinsic width; an independent constraint recovers both test widths within `0.01%`; removing the constraint returns no spurious estimate. This verifies the algorithmic path, not calibration accuracy. Test literals are not saved as project physical data.
The same synthetic line is compared with the full-CPU spectrometer forward model and meets the existing `1×10⁻³` relative-L2 pixel-signal backend tolerance for this test configuration only.

The implementation is `src/arspectwin/infer/gaussian_width_decomposition.py`. The independent arm requires a `require_independent_ilsf_width_constraint` result; fixed and no-constraint arms reject that input. Source-continuum amplitude, M1 temperature/column density, and formal experimental-observation intake are not yet coupled to this kernel. The next step is to integrate it with the existing M1 synthetic-spectrum inversion while preserving the three states and per-attempt failures.
