# M2 synthetic full-forward pixel-spectrum preview

Chinese counterpart: [`m2_forward_pair_preview.zh.md`](m2_forward_pair_preview.zh.md).

`simulate preview-m2-forward` reads and validates an existing M2 full-forward JSON report only; it does not rerun CR or create physical inputs. It matches `baseline` and `no_stepwise_4s_to_4p` at identical conditions, excludes failed or saturated pairs, and deterministically selects the pair with the **largest absolute difference in expected signal counts**. Unselected conditions and failures remain in the source report; the output manifest records eligible and skipped pair counts and skip reasons.

```text
arspec simulate preview-m2-forward reports/synthetic_m2_forward_replay_v0.1.0.json <new-output-directory>
```

The output contains `m2-forward-pair.png`, `m2-forward-pair.csv`, and `m2-forward-pair.manifest.json`. The upper panel compares expected linear pixel counts; the lower panel shows baseline minus ablated expected counts. The CSV also stores digitized pixel counts and saturation masks. The manifest binds the source report's file and content SHA-256 identities, selected attempt indices, and figure/CSV hashes. An existing output directory is never overwritten, and the source report must retain its identity before writing.

The local example is in `reports/synthetic_m2_forward_pair_preview_v0.1.2/`: all 27 pairs are eligible, none skipped, and attempts 10/11 are selected at the numerical stress point `E/N=1 Td`, `nₑ=1 m⁻³`, `nAr=1e20 m⁻³`. In this synthetic network, disabling stepwise excitation lowers total expected signal from about `2.432e7` to `3.719e6` counts, an `84.7%` reduction. This is a **test-only numerical condition** chosen to make software ablation visible. The single test line near 1000 nm and 16-pixel geometry are not a real argon OES band, measured calibration, or physical effect size. For an Ar I spectrum preview, use the existing M1 example with 12 candidate lines.
