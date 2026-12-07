# Photon-energy convention audit and opt-in migration (2026-12-02)

[中文](photon_energy_convention_20261202.zh.md) · [Audit](../PHYSICS_AUDIT.en.md) · [Validation](../VALIDATION.en.md)

## Issue

Legacy M1 ([atomic.py](../../src/arspectwin/spectra/atomic.py)) and reduced-CR spectra ([cr.py](../../src/arspectwin/spectra/cr.py)) evaluate *E* = *hc*/*λ* from the tabulated centre. NIST centres are standard-air wavelengths, so the energy exceeds the level gap Δ*E* by roughly the air refractivity. The newer population-to-spectrum path already uses Δ*E*.

## Changes

- New [photon_energy.py](../../src/arspectwin/spectra/photon_energy.py): `PhotonEnergyConvention` (`hc_over_tabulated_wavelength` legacy vs `level_energy_difference`), Peck & Reeder (1972) standard-air dispersion (used by NIST ASD; 185–1700 nm, no extrapolation) and the read-only `audit_photon_energy_conventions`.
- Keyword `photon_energy_convention` added to `atomic_m1_line_radiance`, `atomic_m1_spectrum`, `make_atomic_m1_log_line_radiance_forward` and `atomic_cr_spectrum`. **The default remains legacy**; the legacy code path is untouched and checked bit-for-bit; results record the convention.
- CLI: `arspec data photon-energy-audit SNAPSHOT [--selection YAML] [--output JSON]`, hash-bound inputs, never overwrites.

## Measured (NIST ASD 5.12, 650–950 nm, 24 4p→4s lines)

| Quantity | 24 lines | 12-line selection |
|---|---|---|
| Legacy excess (*hc*/*λ*<sub>air</sub>)/Δ*E* − 1 | 2.74158e-4 – 2.75971e-4 | 2.74422e-4 – 2.75680e-4 |
| Max \|(*hc*/*λ*<sub>vac</sub>)/Δ*E* − 1\| | 2.16e-7 | 1.40e-7 |
| Max relative change of same-upper-level branch radiance ratio | 1.02e-6 (14 pairs) | 8.6e-7 (2 pairs) |

Artifacts: [all_24_lines.json](../../reports/photon_energy_audit_20261202_v0.1.0/all_24_lines.json), [selected_12_lines.json](../../reports/photon_energy_audit_20261202_v0.1.0/selected_12_lines.json).

## Interpretation and limits

1. The legacy bias is an almost uniform ~+0.0275% scale set by air refractivity; after vacuum conversion residuals drop to ~1e-7, so levels and line wavelengths in this snapshot are mutually consistent and no low-precision/inconsistent level was found.
2. Line-ratio changes ≤1.02e-6 make the effect negligible for ratio-based *T*<sub>exc</sub>; absolute radiance or column density differs by ~0.0275%.
3. Vacuum residuals are all negative (−1.4e-7 to −2.2e-7); their origin was not determined and no data were changed.
4. The default was not switched and no historical artifact was recomputed. Switching requires a new model version and frozen-baseline comparison, a project-lead decision.
