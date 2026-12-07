# M2 synthetic whole-grid process-ablation overview

Chinese counterpart: [`m2_forward_ablation_overview.zh.md`](m2_forward_ablation_overview.zh.md).

`simulate overview-m2-forward` only reads an integrity-checked M2 full-forward report. It does not rerun the CR model or add rate, atomic, or calibration data. It pairs baseline and process-ablation attempts at identical `E/N`, electron density, and total Ar density, accounting for every source attempt. Unlike the [single-pair pixel preview](m2_forward_pair_preview.en.md), this overview shows the entire grid so that software behavior is not judged from only the largest-contrast case.

```text
arspec simulate overview-m2-forward reports/synthetic_m2_forward_replay_v0.1.0.json <new-output-directory>
```

The new directory contains `m2-ablation-overview.png`, a per-condition `m2-ablation-overview.csv`, and `m2-ablation-overview.manifest.json`. The CSV retains both attempt indices, success/failure statuses, failure stages and reasons, baseline/ablated expected signal counts, and absolute/relative differences. Missing variants, solver failures, saturation, and zero baselines receive explicit statuses; uncomparable heatmap cells show `×` instead of disappearing silently. The manifest records status counts and SHA-256 identities for the source report file and content, figure, and CSV. Existing output directories are not overwritten, and source-file identity is rechecked before writing.

The local test-only example is in `reports/synthetic_m2_forward_overview_v0.1.1/`. Its 54 attempts form 27 conditions; all 27 pairs succeed, with no failed, missing, saturated, or zero-baseline comparison. At electron densities `1e-6`, `1`, and `1e6 m⁻³`, the ablated total expected signal is lower than baseline by about `90.0%`, `84.7%`, and `0.0014%`, respectively. The three `E/N` panels coincide for this fixed synthetic-rate test configuration; this is not evidence that a real argon plasma is insensitive to reduced field. The grid, effect sizes, and figure are software-path and status-retention checks only, not physical Ar M2 predictions or experimental validation.
