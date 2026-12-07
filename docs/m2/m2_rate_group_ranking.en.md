# M2 synthetic rate-process-group sensitivity ranking

Chinese counterpart: [`m2_rate_group_ranking.zh.md`](m2_rate_group_ranking.zh.md).

## Purpose and method

The single-group [rate perturbation check](m2_rate_sensitivity.en.md) established that the stepwise group's response is consistent with its ablation switch. This step applies the same check to **every electron-impact process group** in the rate snapshot, asking which inputs the synthetic software model is most sensitive to rather than extrapolating from one example. Each group is rerun independently with the same source files, `0.9×/1.0×/1.1×` factors, and parameter grid through CR populations, intrinsic spectra, and detector counts.

Only all conditions of the `baseline` variant enter the ranking. The score is the **median absolute logarithmic signal elasticity** across those conditions; the maximum and success/failure/saturation/invalid-signal counts are reported as well. If even one baseline condition is not comparable, the group is marked `incomplete` and receives no rank—failed points are not deleted to improve a score. Other ablation variants and every original attempt at each factor remain in the per-group audits. If a group contains multiple process IDs, they are scaled together.

```text
arspec simulate rank-m2-rate-groups <replay.yaml> <grid.yaml> <atomic.yaml> <topology.yaml> <rates.yaml> <instrument.yaml> <new-output-directory>
```

`--baseline-variant-id`, `--low-factor`, and `--high-factor` can change the reference variant and factors. The non-overwriting output contains `m2-rate-group-ranking.csv`, an input/output SHA-256-bound `m2-rate-group-ranking.manifest.json`, and separately numbered full JSON/CSV audits for every group. Source-file identities are rechecked before writing.

The local test-only result is in `reports/synthetic_m2_rate_group_ranking_v0.1.0/`. All four groups are comparable across the 27 baseline conditions. Their median absolute elasticities rank as `stepwise_4s_to_4p` (about 0.554), `ground_to_4p` (about 0.0921), `electron_relaxation` (about 0.0920), and `ground_to_4s` (about 0.0615). This is a **software sensitivity ranking** for a synthetic three-state fixture and specified numerical grid, not a real argon process priority, rate-error estimate, or experimental conclusion.
