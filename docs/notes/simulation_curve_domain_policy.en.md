# Source-grid coverage policy for instrument curves

Chinese counterpart: [`simulation_curve_domain_policy.zh.md`](simulation_curve_domain_policy.zh.md).

## Problem

The general spectrometer interpolates relative response, ILSF FWHM, and ILSF Lorentz fraction onto the source wavelength grid. `numpy.interp` uses the nearest endpoint when a target wavelength lies outside the curve domain. If that behavior is not recorded, a source grid beyond the calibration or simulation curve can still produce apparently valid counts through silent extension.

## Explicit policy

`GeneralSpectrometerModel.curve_out_of_bounds_policy` and the YAML field `curve_out_of_bounds_policy` support two modes:

- `error`: the default and the mode used by the current generic OES configuration. Simulation is rejected when the response or either ILSF curve does not cover the complete source grid; only floating-point coordinate roundoff is tolerated.
- `constant_endpoint`: an explicit numerical ablation. The nearest curve endpoint may be extended, but the caller or configuration must select this policy deliberately.

The switch does not change linear interpolation inside the curve domain. Response and ILSF use the same policy so that one curve cannot fail while another silently extends. New M1 preview manifests use schema `1.2.0` and store the selection in `assumptions.curve_out_of_bounds_policy`; the static validator checks the recorded value.

## Tests and limits

Physical-behavior tests use an explicitly synthetic source grid. The default `error` policy rejects a grid extending beyond both curve endpoints, while the `constant_endpoint` ablation completes the same simulation. The repository generic instrument explicitly selects `error`; its 200–1100 nm response and ILSF curves cover the current M1 preview source grid over the same domain.

`constant_endpoint` is only a reproducible ablation. It does not imply that a real instrument has constant response or resolution outside a supplied curve. A specific instrument should extend its source-recorded curve coverage instead of relying on endpoint extension.
