# Multi-exposure retrieval of a saved simulation

[中文](m2_demo_retrieval.zh.md) · 2026-10-25 · Q1–Q3

The standalone command now connects a completed simulation to the original multi-exposure retrieval, producing temperature rankings, grid parameters, shared brightness and pixel residuals. No CR, full forward, rate averaging or noise was repeated. Frozen modules and the running unified platform are unchanged. The new entry is CLI-only; page controls remain the next step.

```mermaid
flowchart LR
    A[Completed saved simulation] --> B[Verify sources and output hashes]
    B --> C[Extract ADC, exposure, coordinates only]
    L[1080-template rate library] --> D[Match fixed request and exact pixel grid]
    C --> D
    W[Source-bound ten-line aperture] --> E[Observed masks and fixed weights]
    D --> E
    E --> F[One shared brightness per template]
    F --> G[All scores and minimum per Te]
    G --> H[Parameters, fitted counts and residuals]
    G --> I[Post-ranking synthetic reference lookup]
```

Run from the project root with the existing environment:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.retrieve_m2_simulation_demo reports/m2_platform_ui_20261024_v0.1.1/m2-simulation/job-5591806c90634336/result reports/your-new-output
```

Optional `--library` and `--apertures` must satisfy the same contracts. Both manifests must be completed and intact; the aperture file must be bound by the library. Outputs require a new independent directory; overwrites, frozen ancestors and linked paths are rejected. Failure states are retained; use a new directory after fixing a failure.

`arspectwin.infer.m2_demo_observations.extract_observed_frames` reads only `noisy_ADC_counts`, `exposures_s`, `pixel_centers_m`, returning independent read-only arrays and an optional explicit boolean validity mask without modifying inputs. It rejects nonfinite/negative counts, nonpositive exposure, shape errors and any pixel-coordinate mismatch. Expected spectra, populations, truth and nominal saturation masks are excluded. The full fixed `PopulationSpectrumRequest` must match, ignoring only nominal instrument `exposure_s`; actual exposures are separate. No resampling or inferred calibration is performed.

The unchanged `rank_multiexposure_counts` excludes observed saturation/bad pixels in the fixed ten-line aperture, subtracts exposure-specific dark counts without clipping negatives, and uses observed shot/read/ADC variance for all candidates. Each deterministic template has one nonnegative brightness shared across frames, capped by full-well headroom on usable measurements. This fixed-weight SSE is neither a probability nor an exact low-count likelihood.

## Saved-job result

Two exposures, 0.02/0.2 s, 8192 pixels each; 183 independent aperture pixels, 366 usable measurements. One retrieval fits 1080 templates in 6.231 s, with no training or continuous optimization.

| Temperature rank | Te / eV | Minimum weighted SSE |
|---:|---:|---:|
| 1 | 3 | 252.2343112 |
| 2 | 2 | 1094.5446939 |
| 3 | 4 | 1492.7714673 |
| 4 | 1 | 3453.6443344 |
| 5 | 5 | 3985.1488756 |

Selected `sample-815`: clipped_table, ne=1e16 m^-3, beta1s4=0.01, beta1s2=1.0, brightness=2.041276518, no brightness saturation cap. **After ranking**, the source configuration was inspected: Te=3 eV, ne=2e16 m^-3, betas=0.01/0.1. Temperature agrees, density and the second beta do not recover truth. Similar spectra/small SSE cannot establish unique parameter recovery or experimental precision. This is one saved noise realization, not an accuracy estimate. Te is restricted to 1/2/3/4/5 eV; zero-beta library points are mathematical boundaries. Original physical-source uncertainty was not reassessed.

![Observed counts, selected template and standardized residuals](../../reports/m2_demo_retrieval_20261025_v0.1.0/retrieval.png)

Left: full pixel counts and selected template. Right: residuals only in scored ten-line windows. Outside-window fits are displayed without being constrained by this score. Observed-standard-deviation residuals are not independent proof of model correctness.

[Results](../../reports/m2_demo_retrieval_20261025_v0.1.0/results.en.md), [parameters](../../reports/m2_demo_retrieval_20261025_v0.1.0/parameters.json), [all rankings](../../reports/m2_demo_retrieval_20261025_v0.1.0/candidate-rankings.csv), [arrays](../../reports/m2_demo_retrieval_20261025_v0.1.0/retrieval.npz). The manifest binds279 sources/9 outputs; `synthetic_reference_after_ranking` stores configuration identity, with values compared only after scoring.

## Verification and remaining work

All commands ran at project root with the interpreter above:

- `-m pytest tests/test_m2_demo_observations.py tests/test_multiexposure_library.py -q --tb=short --basetemp .pytest-m2-bridge-final2-20261025 -o cache_dir=.pytest-demo-cache-20261024`:18 passed/11.36 s. Covers poisoned non-observational fields, read-only copies, bad contracts, original-ranking equality, output/parent mutation, overwrite rejection and pre-resolution path checks. Previous17passed/1failed because the new test expected the wrong exception; corrected to existing `FileExistsError`, retaining production rejection.
- Targeted `-m ruff check` and `-m ruff format --check`: adapter/workflow/test,3 files passed.
- `-m mypy src/arspectwin/infer/m2_demo_observations.py workflows/retrieve_m2_simulation_demo.py`:2 modules passed.
- Actual retrieval command saved `reports/m2_demo_retrieval_20261025_v0.1.0`, exit0.
- `reports/m2_demo_retrieval_evidence_20261025_v0.1.0/verify.py`: independent algebra exactly reproduces all1080 brightnesses/scores/ranking,5 temperature minima and selected prediction/residual/mask/sigma/SSE. Three observation arrays match the parent;279 source and9 output hashes pass. [Machine evidence](../../reports/m2_demo_retrieval_evidence_20261025_v0.1.0/verification.json). PNG visually inspected: both exposures, axes and window gaps readable.

Self-review: original scoring/scientific sources unchanged, truth separated, no overwrite, sources checked before completion; no new gates. Full suite/CI/installed package/new UI were not run. Custom valid masks are available in Python but not exposed in CLI. Next R1–R3: select a completed simulation in the existing page, asynchronously run this independent command, show parameters/residuals/downloads with unchanged provenance/write protections and no repeated forward. Recommended Sol, high reasoning. No commit/push.

Existing automation-4 was updated through the tool with Q-completed/R-next checkpoints, preserving thread, ACTIVE state and the hourly Beijing23:00–08:00 schedule. Future wake execution remains unverified. [Command/automation receipt](../../reports/m2_demo_retrieval_evidence_20261025_v0.1.0/validation.json). A supplementary Ruff check found an overlong print statement in the independent verifier; line wrapping alone corrected it, without changing calculations.
