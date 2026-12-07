# Physical recovery and learning-result pairing for one saved native job

Stage113, 2026-10-05. [中文说明](m1_native_recovery_bridge.zh.md).

## Capability

Stages111/112 connect saved instrument jobs to six frozen feature models. This stage adds an
independent adapter from the same saved native observations to the existing truth-free physical
recovery task, then joins already saved learning and physical estimates by exact identity.
No physical process, optimizer algorithm, feature definition or model weight is changed.

```text
Saved native counts, sigma, mask, exposure and pixel geometry
                  | immutable source hashes
         +--------+-------------------+
         |                            |
 Frozen features -> six models     Observable packet -> explicit run-once recovery
         |                            | joint_shapes / fixed_shapes
         +--------------+-------------+
                 Identity and byte fingerprint check
                        |
                 Saved SI/status pairing export
```

The new recovery entry is a CLI/package API, **not yet a platform recovery button**. That is the
next integration step. The platform extension here only fixes the completion notice, inheriting
stage112 execution, single-batch and ownership gates unchanged.

## Observable and physical contract

Three frozen nominal profiles are supported: 200–1100 nm with4096 or2048 pixels, and650–950 nm
with8192 pixels. The earlier whole-range8192-pixel reference is incompatible. The inherited fit
window is650–950 nm; support does not imply that all OES bands or all argon transitions are modeled.

Packets contain exactly `pixel_centers_m`, `pixel_edges_m`, `observed_counts`, `sigma_counts`,
`usable_mask`, and `exposure_s`. Values are copied without interpolation, background subtraction,
imputation or a second exposure normalization. Each exposure comes from its verified saved case.
Simulation targets, saved expected observation spectra, learning estimates and previous fits are
not numerical inputs. Source files may contain such fields and be hashed for provenance; this is
not the same as decoding those fields into the numerical boundary.

| Parameter | Public SI unit | Interpretation |
|---|---|---|
| excitation_temperature_K | K | Excitation temperature, not electron temperature |
| total_upper_column_density_m2 | m^-2 | Effective upper-state column scale; legacy suffix is not an area unit |
| intrinsic_gaussian_sigma_m | m | Intrinsic Gaussian width, not by itself a gas-temperature determination |
| source_background_amplitude_W_m2_sr_m | W m^-2 sr^-1 m^-1 | Source continuum amplitude |
| response_tilt_fraction | 1 | Response-shape parameter in the declared instrument model |
| background_slope_fraction | 1 | Declared continuum-shape parameter |

The preset bounds and fractional starts0.25/0.5/0.75 are unchanged. Starts interpolate the first
four positive quantities logarithmically and the two signed shapes linearly. `joint_shapes` fits
six entries; `fixed_shapes` fits four with the final two fixed at0 and0.05, explicitly marked
`is_fixed` in exports. Observations, truth and learning predictions never tune these settings.

Noise-off references are retained as `blocked / excluded_noise_off`, producing `source_blocked`
slots for each recovery arm. Failed upstream rows are retained with reasons. Invalid exposures,
masks and numerical failures are handled by the existing task, not silently cleaned or dropped.
Consequently, `completed_with_failures` may include deliberately blocked controls; inspect slots.

## Execution

Run from the repository root. Every output must be a new independent directory.

```powershell
# Freeze inputs without propagation or fitting.
.venv/Scripts/python.exe -X utf8 -m workflows.recover_native_job prepare configs/infer/ar_i_m1_native_recovery_bridge_v0.1.0.yaml reports/pre_experiment_ar_i_m1_instrument_sampling4096_jobs_v0.1.0/web-cb6df3e78fe865ecf9cf reports/my_native_recovery

# Explicit one-time physical execution.
.venv/Scripts/python.exe -X utf8 -m workflows.recover_native_job run reports/my_native_recovery

# Hash-only status; no numerical replay.
.venv/Scripts/python.exe -X utf8 -m workflows.recover_native_job status reports/my_native_recovery

# Pair saved results without another model evaluation.
.venv/Scripts/python.exe -X utf8 -m workflows.recover_native_job compare reports/my_native_recovery reports/m1_native_job_bridge_20261005_v0.1.0 reports/my_native_pairing
```

APIs: `NativeRecoveryBridge.prepare()`, `run_recovery_bridge()`, `inspect_recovery_bridge()`, and
`export_native_pairing()`. Preparation loads the frozen learning inventory for provenance and
instrument admission but does not evaluate models. Status and pairing instantiate no predictor
and replay no fitted spectra. Both bridge and task use exclusive runner claims; finished, failed,
or already claimed executions are not automatically retried. Preserve history and explicitly
create a new directory if another run is needed after reviewing the failure.

Physical execution does require computation: four CPU continuum corners and declared prior probes
for every ready positive exposure. The successful-build budget is recorded before execution.
A partially failed build may leave its exact CPU count unknown, marked by `cpu_count_complete`,
not reported as zero. Existing backend admission tolerances remain1e-3 relative L2 and7e-3 active
maximum relative signal difference. Finite probes neither establish whole-domain agreement nor
parameter identifiability.

Use `./Start-ArSpecTwin-Native-Platform-v0.1.1.ps1` for the status-notice overlay on ports8770/8771/
8772 and the existing four entries. Terminal batch responses update the top notice, cancel the
remaining timer, and update both languages. Frozen stage112 assets and launcher remain unchanged.
Do not run old and new launchers simultaneously on the same ports.

## Same-observation identity and saved outputs

Learning IDs contain a colon, whereas physical packet IDs cannot. The bridge records a one-to-one
mapping of both IDs, source job, row, case and exposure; never a nearest-parameter or name-only join.
The content digest binds canonical little-endian bytes for counts, sigma, boolean mask, exposure,
centers and edges, together with instrument hash, wavelength medium and count definition.
The copied physical packet is checked again against this digest. Pairing additionally requires
the identical original native NPZ hash in learning provenance, identical row metadata, and complete
unique model/arm inventories.

Outputs include `native-recovery.inputs.json`, immutable packets, a prior-only request, durable
recovery task, `paired-parameters.json`, `paired-parameters-SI.csv`, and bilingual reports.
Source/output hash drift rejects reads or joins. Range warnings, signed/nonphysical learning
estimates, boundary solutions, start disagreement, nulls and errors are retained without clipping.

This is not an equal-prior performance ranking: the learning models use frozen training support,
physical fitting uses declared bounds, and the fixed-shape arm has extra constraints. Differences
do not determine which estimate is accurate. No target-error metric, parameter posterior,
confidence interval or experimental accuracy is computed. Optimizer convergence is not reliable
six-parameter recovery.

## Execution evidence

The existing4096-pixel job `web-cb6df3e78fe865ecf9cf` was processed: all4 observations retained,
2 noisy rows fitted in2 arms, using1365 native fit pixels each. Eight arm slots comprise2
`converged`,2 `boundary_limited`, and4 noise-off `source_blocked`. Both boundary solutions touch
the20 pm intrinsic-width lower bound; bounds were not widened and fits not rerun. No start
disagreement was reported, which is not an identifiability result.

| Native row | Arm | Status | Excitation temperature / K | Gaussian sigma / pm |
|---:|---|---|---:|---:|
| 1 | joint_shapes | converged | 16037.84 | 21.7566 |
| 1 | fixed_shapes | converged | 16467.08 | 21.7000 |
| 3 | joint_shapes | boundary_limited | 16339.93 | 20.0000 |
| 3 | fixed_shapes | boundary_limited | 16993.20 | 20.0000 |

These are saved estimates, not targets or accuracy conclusions. All six parameters, chi-square,
start attempts and failure slots remain in the result files.

![First eligible native spectrum and weighted residuals](../../reports/m1_native_recovery_bridge_20261005_v0.1.1/recovery/task/native-fit.png)

The inherited plot shows only the first eligible observation, native row1, not a4-row overview.
Top: observed/fitted counts; bottom: masked `(fit−obs)/sigma`. All slots remain in CSV/JSON/NPZ.

Actual execution used16 full CPU propagations:4 continuum corners plus6 declared probes per
exposure, with2 exposures. Four fitted slots used12 optimizer attempts; counts complete, no fresh
noise, training, learning evaluation or simulation job. All12 probes passed inherited admission;
maximum relative L2 was7.434e-5 and active maximum relative difference7.227e-4. Preparation,
hash-only status, pairing and platform startup/browsing used no propagation or optimizer.
Saved stage111 pairing produced24 learning slots,8 physical slots and192 SI rows without learning
reevaluation. Source bindings:626 recovery inputs,696 pairing,1012 status platform. The323.908 s
total includes hashes, plotting, export and platform checks; it is not a benchmark.

48 scoped Python tests (32.01 s) and9 Node DOM tests passed; Ruff9 files, strict Mypy6 sources,
CLI help and PowerShell syntax passed. Actual HTTP checked overlaid JS and7 read routes; all three
owned services closed normally. DOM tests cover a stale busy catalog, terminal notice and language
update. Actual GUI dialogs were not retested; independent launcher execution and full-repository
tests are not claimed. Stage112 GUI limitations are not retrospectively resolved.

The first actual preparation failed before CPU/optimization because provenance `label` exceeded
the strict packet schema. The adapter now projects declared packet fields while retaining full
provenance. The failed directory `reports/m1_native_recovery_bridge_20261005_v0.1.0` and original
`execution-receipt-before-packet-contract-fix.json` remain untouched; successful execution used
a new independent directory rather than overwriting that failure.

Final output:
`reports/m1_native_recovery_bridge_20261005_v0.1.1`; evidence:
`reports/m1_native_recovery_bridge_evidence_20261005_v0.1.0`.

Next: integrate explicit prepare/run, per-observation identity, both physical statuses, SI estimates
and native residual plots into the platform while reusing saved learning results. No new training
or simulated sample inventory is planned for that step.
