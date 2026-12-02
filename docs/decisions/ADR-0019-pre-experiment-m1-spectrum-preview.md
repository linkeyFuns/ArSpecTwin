# ADR-0019: pre-experiment M1 spectrum preview

- Status: accepted as a simulation-only software and visual-inspection interface
- Date: 2026-09-15

## Context

The fixed M1 reference figure demonstrates one generic-spectrometer case, but changing a source
snapshot, target lines, wavelength range, instrument assumption or M1 parameter required editing
research scripts. Before laboratory data arrive, the user needs a repeatable way to inspect the
predicted line positions, intrinsic widths and pixel-level peaks without fabricated rates or
unreviewed physical inputs being promoted to experimental truth.

## Decision

`M1SimulationPreviewConfig` declares an explicit source/plot wavelength range and four M1
assumptions with units in every ambiguous public name. `build_m1_simulation_preview` accepts that
config, an external atomic snapshot, a line-selection file and a simulation-only generic
spectrometer config. It checks exact file identities, selected-transition wavelength medium,
pixel-edge coverage, instrument-curve coverage and line centers. It calls the package M1 intrinsic
spectrum and deterministic CPU generic-spectrometer path, with stochastic noise and cosmic rays
disabled. Excitation temperature is never described as electron temperature.

`write_m1_simulation_preview` refuses to overwrite any existing output directory. It writes SI
arrays in NPZ, a two-panel intrinsic/pixel PNG, and a manifest with the snapshot's source,
version/date/hash/rights fields, all input file hashes, assumptions, selected transition IDs,
detector masks and output file hashes. `validate_m1_simulation_preview_artifact` verifies static
manifest/hash/shape/value alignment. A valid artifact is **not** a calibrated instrument spectrum,
physics validation or experimental accuracy claim.

The example config reuses the explicit, unreviewed M1 reference assumptions. The local Ar I
preview uses a NIST-derived snapshot whose `license_status` remains `unknown`; consequently its
derived PNG/NPZ/manifest stay local and ignored by Git pending provenance/license review. The
code and config contain no bundled atomic table. Plot inspection caught and corrected a caption
overlap before presenting the final figure.

## Consequences

- A user can inspect a 650–950 nm Ar I M1 assumption-domain spectrum before experiment, and rerun
  with a different external snapshot or instrument assumption without editing implementation code.
- M2 pre-experiment predictions still require an externally generated, reviewed rate snapshot and
  condition-specific relaxation evidence. This preview supplies no placeholder M2 values.
- Durable experimental trial artifacts and an explicitly debug-only weighted scalar adapter have
  since been implemented. A tested real-data orchestration path and any scientifically authorized
  objective remain separate capabilities.
