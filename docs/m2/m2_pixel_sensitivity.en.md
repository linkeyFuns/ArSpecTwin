# M2 synthetic pixel-resolved rate sensitivity atlas

Chinese counterpart: [`m2_pixel_sensitivity.zh.md`](m2_pixel_sensitivity.zh.md).

## Purpose and method

The preceding [all-group ranking](m2_rate_group_ranking.en.md) used total expected signal counts over the spectrum. This step applies the same finite difference to **each detector pixel**: at matched conditions it compares linear expected signal counts under `0.9×/1.0×/1.1×` rate-group scales and computes pixel logarithmic elasticity `ln(S₊/S₋)/ln(1.1/0.9)`. The generic interface can later locate informative spectral regions in a multiline M2 model; it does not estimate new physical rate coefficients.

A group/pixel receives a median absolute elasticity across conditions only if every baseline-grid condition has a successful, unsaturated, finite positive comparison. By default, each scenario's pixel signal must also reach at least `10⁻⁶` of that condition's scenario peak. This **relative analysis-support floor** excludes tiny numerical tails; it is not an instrument detection limit or experimental noise threshold. Failures, saturation, zero signal, and below-support pixels have distinct statuses, and no source pixel row is dropped. Gray heatmap cells lack a complete comparable grid.

```text
arspec simulate map-m2-pixel-sensitivity <replay.yaml> <grid.yaml> <atomic.yaml> <topology.yaml> <rates.yaml> <instrument.yaml> <new-output-directory>
```

`--relative-support-floor` changes the analysis-support rule; the rate factors and baseline variant are configurable too. The non-overwriting output contains a per-condition/per-pixel CSV, a per-group/per-pixel summary CSV, a heatmap PNG, and a manifest binding the six input files and three scenario contents by SHA-256.

The local test-only example is in `reports/synthetic_m2_pixel_sensitivity_v0.1.1/`: 4 groups × 27 baseline conditions × 16 pixels yield 1,728 rows. Of these, 216 compare successfully, 216 have strict zero signal, and 1,296 fall below the relative support floor. Only pixels 7 and 8 (centers about 999.875 and 1000.125 nm) compare across every condition. They yield identical group elasticities because this fixture has only one test line near 1000 nm; it **does not yet demonstrate multiline spectral-shape discrimination**, much less a preferred band for real argon OES.
