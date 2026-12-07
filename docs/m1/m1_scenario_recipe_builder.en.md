# M1 constrained scenario recipes and version registration

Stage131, 2026-10-08. Recipe construction is new; scientific numerical kernels are unchanged.

## Purpose and method

Previously a new scenario required manual editing of the full pipeline configuration. The builder
separates permitted synthetic variations from fixed model/support/budget choices. It loads a
hash-pinned base configuration, reuses the existing support/budget preview, and writes a standalone
configuration, platform registration and provenance manifest. It does not automatically prepare or
execute scientific work.

Permitted variations are the recipe identifier, complete source state, increasing positive
line-of-sight velocity standard deviations and random seed. The source state contains excitation
temperature, total upper-state column density, source background amplitude, response tilt and
background slope. Unknown fields are rejected; this interface cannot change atomic lines,
instrument, fitting support or budget ceilings.

Inherited settings include parent provenance, exposure policies, noise mode/replicates, fit starts,
optimization limits and CPU budget. Parameters must lie strictly inside the existing support.
Base hash drift, invalid velocities, insufficient budget or existing output directories are rejected;
support and budgets are not silently expanded.

## Registered example

| Parameter | Value | Interpretation |
|---|---:|---|
| Excitation temperature | 16,500 K | M1 population parameter, not directly electron temperature |
| Total upper-state column density | 1.10×10¹⁰ m⁻² | Existing M1 intensity normalization |
| LOS velocity standard deviations | 9,000 / 11,500 m/s | Gaussian distribution widths, not mean flow |
| Source background amplitude | 30,000 W·m⁻²·sr⁻¹·m⁻¹ | Background per wavelength in the inherited model |
| Response tilt / background slope | 0.04 / 0.10 | Dimensionless parameters |
| Seed | 202610081 | Predeclared sampling seed; no draws yet |

Request: `configs/simulate/ar_i_m1_recipe_build_stage131_v0.1.0.yaml`.
Artifacts: `reports/m1_scenario_recipe_20261008_v0.1.0/`.

- `scenario-config.json`: full pipeline-compatible configuration with explicit absolute parent path.
- `platform-registration.json`: one new recipe, without historical terminal archives.
- `recipe.manifest.json`: request, provenance, artifact hashes, budget and lifecycle status.

The recipe status is `registered_not_executed`. A separate handoff check used it to prepare
`reports/m1_scenario_prepared_20261008_v0.1.0/`: status `prepared`, all eight counters zero and no
runner claim. Neither this recipe nor preparation represents new spectra or recovery results.

Preview: 2 source points, 6 observation slots, 12 paired-model branches and 36 starts. Ceilings:
6 CPU propagations (2 generation + 4 endpoint checks), 14,400 optimization forward calls.
These are allocated slots/upper bounds, not completed counts. The 60,000 net-peak control and
40,000 primary policy are inherited; feasibility must be determined by the new scientific run.

## Operation

From the destination project root, inspect the existing registration and prepared task:

```powershell
.venv/Scripts/python.exe -X utf8 -m workflows.build_scenario_recipe status reports/m1_scenario_recipe_20261008_v0.1.0
.venv/Scripts/python.exe -X utf8 -m workflows.run_scenario_pipeline status reports/m1_scenario_prepared_20261008_v0.1.0
```

Explicitly execute the prepared task once, without automatic retries/resume:

```powershell
.venv/Scripts/python.exe -X utf8 -m workflows.run_scenario_pipeline run reports/m1_scenario_prepared_20261008_v0.1.0
```

Alternatively open a fresh platform session for this recipe:

```powershell
.venv/Scripts/python.exe -X utf8 -m workflows.serve_scenario_browser reports/m1_scenario_recipe_20261008_v0.1.0/platform-registration.json --session-directory reports/m1_recipe_ui_fresh --port 0
```

The session directory must not exist. Page preparation creates another independent task; it does
not adopt the task above. To change parameters, create a new request, recipe identifier and output
directory, then call `build <request> <new-directory>`. In-place changes invalidate registration.

## Physical/software boundaries

The example reuses selected Ar I lines, the existing M1 excitation-population model, constant-velocity
and constant-wavelength Gaussian broadening, the nominal silicon OES instrument and noise/exposure
pipeline. The nominal 200–1100 nm instrument range does not imply all atomic/molecular species are
represented. Constant-velocity broadening uses wavelength-dependent Gaussian widths for a LOS
distribution. Both models fit the same observations without truth-guided optimization. Two noisy
replicates per point support descriptive comparisons, not confidence-interval coverage claims.

Stage132 imported parent provenance and tasks locally;the original directory is no longer a runtime
dependency. See the [full migration guide](../notes/workspace_self_contained.en.md). Eleven recipe tests cover metadata-only behavior,
preview/preparation budget agreement, support/shape/budget rejection, source drift, non-overwrite
and unexpected artifact rejection. Tiny arrays in fixtures test software, not physical data.

Next: execute the prepared task once, report actual states, spectra, exposure and CPU endpoint
agreement, then design parameter scans around distinct scientific questions instead of old replay.
