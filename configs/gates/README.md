# Research stage-gate configurations

`ar_i_m2_g2_readiness_v0.1.0.yaml` is an executable prerequisite audit, not a scientific result.
It deliberately leaves unavailable external inputs as `null`; no placeholder hash, rate,
calibration, observation, metric threshold, or approval is substituted.

Run it with a new output path:

```powershell
.venv\Scripts\arspec gate audit-m2-g2 `
  configs\gates\ar_i_m2_g2_readiness_v0.1.0.yaml `
  . `
  reports\m9_ar_i_m2_g2_readiness_v0.1.0\ar-i-m2-g2-readiness-v0.1.0.json
```

Exit codes are `0` for `ready_for_evaluation`, `2` for `blocked`, and `1` for an invalid or
failed prerequisite. Even exit code `0` leaves `scientific_gate_decision` at `not_evaluated`.

Before G2 evaluation, create a separate `G2EvaluationPlan` with human-selected metrics and
thresholds, at least one named process ablation, an explicit failure action, reviewer identity,
review timestamp, and `frozen_before_evaluation: true`. The repository intentionally provides no
nominal acceptance threshold.
