# 1s2→2p10: sampled rate contribution and conditional reference

For the source-bound NGFSRDW table, integrate the Maxwell velocity-weighted, piecewise-linear cross section only over sampled energies **1.100–1000 eV**. This is a table/interpolation-dependent sampled contribution, not a full rate: it excludes the source nominal-threshold-to-first-sample interval 1.079–1.100 eV and the >1000 eV tail, and does not recover unsampled resonances. The local atomic difference is 1.07894414 eV, not exactly the source nominal threshold.

The second value is a **hypothetical gap cross-section cap** chosen so that the conditional upper bound on the gap rate equals the sampled contribution. It is an algebraic reference, not a provider cap, inferred physical cross section or actual error.

| Te / eV | Sampled contribution / m³ s⁻¹ | Equal-contribution conditional cap / m² |
|---:|---:|---:|
| 1 | 1.057905e-13 | 2.053950e-17 |
| 2.5 | 7.981913e-14 | 3.186103e-17 |
| 5 | 4.717174e-14 | 4.282970e-17 |

No claim that the gap cross section is bounded by its first point is made; the channel was not inserted into production rates and existing threshold constraints are unchanged. [Results](../../reports/m2_sampled_gap_reference_20261119_v0.1.1/result.json) and [provenance](../../reports/m2_sampled_gap_reference_20261119_v0.1.1/manifest.json). Run `python -B -X utf8 -m workflows.report_m2_sampled_gap_reference` from the project root in its environment with a new output directory. Thirteen tests passed in 3.54 s; Ruff and mypy for the new module passed. The constant-cross-section case matches an independent velocity-weighted integral. Initial closure/line-length lint findings were corrected; the initial artifact remains with its pre-correction script binding. No CR solve, spectrum forward or experimental-accuracy validation was performed.
