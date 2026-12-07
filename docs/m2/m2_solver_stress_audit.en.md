# M2 reduced collisional-radiative solver stress and ablation audit

Chinese counterpart: [`m2_solver_stress_audit.zh.md`](m2_solver_stress_audit.zh.md).

## Purpose and scope

`run_m2_solver_stress_audit` checks whether the reduced-CR steady-state solver preserves non-negativity, the total-density constraint, steady-state residual quality, and matrix rank over widely separated numerical scales. It also verifies that process switches appear in the disabled-process record. The audit does not generate, fit, or replace any real electron-impact rate coefficient.

The current versioned configuration is [`synthetic_m2_solver_stress_v0.1.0.yaml`](../../configs/simulate/synthetic_m2_solver_stress_v0.1.0.yaml). It applies only to the three-state synthetic network and explicitly test-only constant rates used by the tests:

- reduced field: `1, 3, 10 Td`;
- electron density: `1e-6, 1, 1e6 m⁻³`;
- total argon density: `1, 1e10, 1e20 m⁻³`;
- process variants: complete baseline and disabled `stepwise_4s_to_4p`.

The three-dimensional grid and two variants produce 54 attempts. Every attempt has a contiguous index and retains a `success`, `qc_failed`, or `model_failed` status. An exception never removes its condition.

## Checked quantities

For each successful solution, the audit records minimum population, relative total-density error, relative steady-state residual, condition number, solved rank, tracked-state population fraction, and complete active/disabled process IDs. Configured limits are `1e-12` for residual, `1e-12` for density error, and `1e16` for condition number.

All 54 records pass in the current test-only audit. The largest relative steady-state residual is `1.86488e-16`, the largest relative density error is `1.90735e-16`, and the largest condition number is `3.13524e6`. All 27 stepwise-disabled records contain disabled process `s-p`; at matching coordinates their 4p population fraction is lower than the complete baseline, with differences from `5.62499e-7` to `0.325792`.

## Failure retention and interpretation

The tests also include a deliberately invalid process-group variant. All corresponding grid rows are retained as `model_failed` with reason code `simulation_error`, demonstrating that the stress batch does not silently discard unsolved conditions. The JSON writer refuses to overwrite an existing report.

This passing result verifies only solver and process-switch software behavior. The configured scale range is a numerical stress domain, not an argon-plasma operating envelope, and the synthetic constant rates have no physical predictive meaning. A new M2 stress configuration bound to reviewed rate-table identities is required when sourced rates are introduced.
