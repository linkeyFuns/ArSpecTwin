# Configurable density/beta forwards at saved noninteger nodes

2026-10-28 · [中文](noninteger_node.zh.md)

PN1–PN3 adds a single-condition entry using exact saved2.25/2.5/2.75eV rates, explicit JSON density/beta coordinates and existing139-process assembly, CR solver and generic instrument. The five-temperature web simulator already supports configuration and remains its own entry. No replacement physical model/integrator is introduced.

## Usage

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.run_m2_noninteger_node configs/simulate/ar_i_noninteger_node_example_v0.1.0.json reports/<new-output>
```

Replace`<new-output>` with a nonexistent directory. Copy the example JSON and supply all fields:

```json
{
  "schema_version": "1.0.0",
  "temperature_eV": 2.5,
  "electron_density_m3": 20000000000000000.0,
  "beta_1s4": 0.02,
  "beta_1s2": 0.1,
  "onset_policy": "zero_onset"
}
```

Te accepts only2.25/2.5/2.75eV without interpolation. Density retains the existing10¹⁵–10¹⁷m⁻³ range; beta retains[0,1]; policy iszero_onset/clipped_table. Reject nonfinite/out-of-range values, unknown fields and unsupported Te. Beta is dimensionless; beta0 remains a mathematical boundary, not solved radiation transport.

Reuse the saved source640–1200nm, detector650–1100nm/8192pixels, Gaussian FWHM0.1nm, exposure0.1s, argon density and path length. This entry does not edit arbitrary instrument settings or sample random noise. Source review remainsunreviewed; no physical approval/experimental precision is implied.

## Actual example

Te2.5eV,ne2×10¹⁶m⁻³,beta(0.02,0.1),zero_onset completed with139 processes,15 populations,29 lines and8192 pixels: one CR/one forward/zero new rate averages. The saved reference ne10¹⁶,beta(0.01,0.1) is read without solving again.

![Configured spectrum and saved baseline](../../reports/m2_configured_node_20261028_v0.1.0/simulation.png)

Peak expectation changes from794.2873 to1588.7739counts/pixel. Two coordinates change together, so the peak response cannot be attributed to density or one beta alone. Narrow peaks may overlap in the full-range plot; exact arrays/tables retain both results.

Independent checks confirm all108 electron rates scale exactly by2, the two resonance rates by2/1 and29 spontaneous rates remain unchanged. Rebuilding from139 processes exactly reproduces the exported matrix. Population sum is0.9999999999999999; maximum observed29-line population-scaling relative difference is2.7730×10⁻¹⁶. Recorded CR relative residual1.0483×10⁻²³ and relative column-conservation error6.9935×10⁻¹⁷ are numerical diagnostics, not physical error or new gates.

The [manifest](../../reports/m2_configured_node_20261028_v0.1.0/configured-node.manifest.json) binds307 sources/10 outputs: request, process/population/line CSVs, NPZ matrices/populations/source/pixels, diagnostic JSON, PNG/SVG and bilingual notes. Existing output protection rejects overwrite; failed outputs retain failed status.

## Construction and verification

`noninteger_node.py` defines coordinates/mapping over existing selection/assembly. `run_m2_noninteger_node.py` verifies both completed parents and saves one forward/reference comparison. Resonance IDs come from the checked2.5eV request because neighboring-node requests do not repeat those labels; IDs are not hardcoded.

Project-root commands use the prepared isolated interpreter:

```text
-m pytest tests/test_noninteger_node.py tests/test_temperature_node.py -q --tb=short --basetemp .pytest-configured-node-final-20261028 -o cache_dir=.pytest-demo-cache-20261024
reports/m2_configured_node_evidence_20261028_v0.1.0/verify.py
```

21 tests passed in4.51s; three-file Ruff/format and two-implementation mypy passed. Initial invalid float Literal annotations/long lines were corrected using strict float and exact-temperature validation. Independent307-source/10-output/process/matrix/line/pixel checks passed; PNG inspected. Only the stated2.5eV/zero_onset case had a full new scientific run.2.25/2.75 andclipped_table new full runs were not executed; three-temperature argument coverage is not three completed forwards.

[Validation receipt](../../reports/m2_configured_node_evidence_20261028_v0.1.0/validation.json) · [Five-temperature entry](../m2/m2_simulation_demo.en.md) · [Tour](research_demo.en.md). No web-default changes, full-suite/CI/installed-wheel checks, new gates or commit/push.

Next run small one-factor density/beta1s4/beta1s2 contrasts through this same entry, reusing the saved reference and separating amplitude/shape effects without a large scan. Recommended model: Sol high reasoning.
