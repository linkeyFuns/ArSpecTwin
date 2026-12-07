# Excited return: line and upper-level analysis

Saved ground-return and hypothetical 5% excited-return cases are compared in atomic-snapshot transition order: 29 integrated line radiances and upper-level absolute populations for each onset policy. The CSV ranks absolute radiance changes in W m⁻² sr⁻¹; relative changes use each baseline line. No rates, populations or forward spectra were recomputed.

The largest changes are at 811.5311 nm: +1.948218e-4 W m⁻² sr⁻¹ (5.393%, zero onset) and +1.403918e-4 (4.596%, clipped table). Next are 912.2967 and 763.5106 nm. Lines sharing an upper state have the same relative change under this fixed-transition model. [All 58 rows](../../reports/m2_excited_line_analysis_20261119_v0.1.0/lines.csv) include populations and transition identifiers. This is not a decomposition of pixel-space L2 error; overlap and instrument response matter. The 5% return is hypothetical, not a measurement.

Run from the project root using the project environment: `python -B -X utf8 -m workflows.analyze_m2_excited_lines`; the output directory must not exist. Parent source/output hashes, state ordering and line/population proportionality were checked. Six focused tests passed and Ruff passed. Atomic data, collision rates and instrument response were not independently recomputed.
