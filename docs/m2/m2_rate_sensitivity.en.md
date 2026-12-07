# M2 synthetic rate-perturbation sensitivity check

Chinese counterpart: [`m2_rate_sensitivity.zh.md`](m2_rate_sensitivity.zh.md).

## Purpose and method

This check asks a software-level question: does the M2 full-forward output respond as expected when the rate coefficients of an existing electron-impact process group change slightly? On the same source files, parameter grid, and instrument configuration, the program applies `0.9×`, `1.0×`, and `1.1×` multipliers to that group's **first-order rates** and reruns CR populations, intrinsic spectra, and detector counts. These factors are hypothetical finite-difference steps, **not** measured physical uncertainty bounds. The source rate table is never modified; a zero-rate ablation still uses the existing process switch, not a zero multiplier.

For every condition and variant, the output records three expected signal counts and relative changes. When comparable, elasticity is `ln(S₊/S₋) / ln(1.1/0.9)`: the local logarithmic signal sensitivity to a shared multiplier on the selected group. Solver failure, saturation, and invalid positive-signal comparisons have explicit statuses. Every original attempt from all three runs remains in the JSON, not just successful samples. The existing `no_stepwise_4s_to_4p` variant is an ablation control: if the perturbed group is disabled, that variant should be invariant to its multiplier.

## Run and local result

```text
arspec simulate sensitivity-m2-rate <replay.yaml> <grid.yaml> <atomic.yaml> <topology.yaml> <rates.yaml> <instrument.yaml> stepwise_4s_to_4p <new-output-directory>
```

The interface also accepts `--low-factor` and `--high-factor`, constrained by `0 < low < 1 < high`. The non-overwriting output directory contains `m2-rate-sensitivity.csv` (54 per-condition comparisons) and `m2-rate-sensitivity.json` (all 162 full-forward attempts, input-file SHA-256 identities, CSV hash, and content hash). Input identities are checked during execution and again before writing. Ordinary unlabelled M2 forward reports are kept separate from perturbed runs.

The local test-only result is in `reports/synthetic_m2_rate_sensitivity_v0.1.1/`: all 54 comparisons succeed. The 27 baseline elasticities span about `1.45×10⁻⁶` to `0.899`; the 27 stepwise-disabled ablation controls are `0`. These values belong to a synthetic three-state software fixture, not real argon rate uncertainties, OES sensitivities, or physical predictions.
