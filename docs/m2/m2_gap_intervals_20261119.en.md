# Actual near-threshold gaps in stepwise tables

Without changing the existing no-extrapolation/no-zero-filling policy, the frozen coverage table and bound NGFSRDW files were used to record source nominal threshold, first and last sample, and local atomic energy difference. One channel is absent from the export and has no first sample.

| Lower ID suffix | Upper ID suffix | Source threshold / eV | First sample / eV | Gap / eV | Maxwell electron probability in gap at Te=2.5 eV |
|---|---|---:|---:|---:|---:|
| f4ac4537279e | cb6d4c21a2b3 | 1.649 | 1.650 | 0.001 | 0.000189528 |
| f4ac4537279e | 425fa95d1c20 | 1.659 | 1.660 | 0.001 | 0.000189343 |
| a52e1ac2be18 | 295e2b16bff3 | 1.449 | 1.450 | 0.001 | 0.000192464 |
| a52e1ac2be18 | 425fa95d1c20 | 1.559 | 1.560 | 0.001 | 0.000191040 |
| 47becb4d3762 | bf86116793fc | 1.079 | 1.100 | 0.021 | 0.004046775 |
| a52e1ac2be18 | 3f8779a39e95 | — | — | — | — |

The probability integrates a normalized three-dimensional Maxwell electron energy distribution between the source nominal threshold and first sample. The [CSV](../../reports/m2_gap_intervals_20261119_v0.1.0/intervals.csv) also records local atomic differences and final samples. Source thresholds and local energy differences are not identical. For 1s3→2p4 the source threshold is 1.559 eV, first sample 1.560 eV, local difference 1.55947863 eV.

These probabilities are not rate contributions or error bounds: cross-section behavior in the gaps is unknown and velocity also weights the rate. The absent channel has no numerical gap estimate. The result prioritizes data investigation and does not change coverage, admission policy or quality gates.

Run from the project root in its environment: `python -B -X utf8 -m workflows.report_m2_gap_intervals`; output must not exist. [Manifest](../../reports/m2_gap_intervals_20261119_v0.1.0/manifest.json). One test compares probability against independent numerical integration; Ruff passed. No new rate averaging, CR solves or spectral forwards.
