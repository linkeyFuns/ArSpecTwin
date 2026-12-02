# Two-seed check of M1 pixel and electronics stress points

## Purpose and scope

The preceding 4096-pixel grid first passed the two-part 90% pilot screen using only random seed `40812`. To test dependence on that noise realization, this run adds an independent seed, `72417`, while keeping the three physical scenarios, 12 draws per scenario, fixed absolute source radiance, assumed 0.10 nm Gaussian ILSF, 200–1100 nm band, and 0.10 s exposure. It also adds **hypothetical one-factor stress points** at `10` and `20 counts` read noise and `12000` and `11000 counts` full well. Together with the existing `3/30-count` and `65535/10000-count` endpoints, these form ordered scans. None of these values is measured calibration data.

Each new instrument case reruns the CPU line forward model, fast-backend audit, background ablation, and source-continuum propagation. Both detector-noise seeds use the same physical source-radiance reference. Each of the four new fast backends meets the recorded CPU tolerance for all 3 scenarios. The existing electronics-comparison API also checks all 12 same-seed baseline–variant pairs: exactly one instrument parameter may change, and dark-subtracted integrated CPU line counts must remain invariant. All pairs pass. Noise artifacts retain all draws and failure statuses under input hashes in local `reports/` directories.

## Main finding: the 4096-pixel pass is seed-dependent

“Interior/accurate interior” counts modeled-background solutions that are off parameter bounds and, among those, have no more than 10% absolute relative intrinsic-width error. Each denominator is 36. The two-part 90% rule requires at least 33/36 for both quantities and no saturation.

| Pixels | Seed 40812: interior/accurate | Seed 72417: interior/accurate | Outcome across these two seeds |
|---:|---:|---:|---|
| 2048 | 34/25 | 34/26 | Width criterion fails both |
| 4096 | 34/33 | 32/29 | One pass, one failure |
| 8192 | 36/36 | 35/35 | Passes both |

At seed `72417`, the 4096-pixel interior count is 32, below the required 33. Thus “4096 is the first passing grid” must be qualified as an **observation at seed 40812**, not a stable configuration conclusion. Among these two simulated realizations, 8192 is the first tested grid to pass both. Two seeds are far too few to estimate a pass probability or set a detector design threshold; 8192 is not thereby a real-instrument specification.

## Ordered 4096-pixel electronics stress points

| One-factor case | Seed 40812: interior/accurate; saturated | Seed 72417: interior/accurate; saturated |
|---|---|---|
| Baseline: read 3, well 65535 counts | 34/33; 0 | 32/29; 0 |
| Read noise 10 counts | 34/33; 0 | 32/28; 0 |
| Read noise 20 counts | 33/32; 0 | 32/28; 0 |
| Read noise 30 counts | 31/27; 0 | 32/26; 0 |
| Full well 12000 counts | 34/33; 0 | 32/29; 0 |
| Full well 11000 counts | 34/33; 0 | 32/29; 0 |
| Full well 10000 counts | 32/30; 3 | 30/27; 1 |

The `3` and `1` saturated draws at the lower full well remain explicitly recorded as `saturated_fit_pixel`. The table **cannot** be interpolated into acceptable read-noise or full-well thresholds: the baseline itself flips its pilot decision across seeds, and each point has only 36 draws. Saturation between the 11000- and 10000-count tests describes these expected counts and random realizations, not a universal boundary. Excitation temperature is not electron temperature.

## Artifacts and next step

The second-seed configuration is `configs/infer/ar_i_m1_source_background_noise_seed_72417_v0.1.0.yaml`. The four intermediate instrument configurations are `configs/instruments/generic_silicon_oes_4096px_{read_noise_10counts,read_noise_20counts,full_well_12000counts,full_well_11000counts}_v0.1.0.yaml`. Complete reruns and both seeds' noise artifacts are under ignored `reports/pre_experiment_ar_i_m1_electronics_*_v0.1.0/` paths. The complete second-seed pixel comparison is `reports/pre_experiment_ar_i_m1_pixel_sampling_comparison_seed_72417_v0.1.0/`; `simulate validate-m1-pixel-sampling` rebuilds its checks.

Next, rather than treating more random seeds as physical progress, use 8192 pixels as a **candidate simulation grid** and test systematic intrinsic-width bias from source-background shape and ILSF mismatch. Redistribution rights for the local atomic snapshot remain pending, so numerical artifacts are not release assets.
