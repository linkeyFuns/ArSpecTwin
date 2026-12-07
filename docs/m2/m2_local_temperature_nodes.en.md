# Local electron-temperature nodes: forward model, holdout and project status

2026-10-26. [中文](m2_local_temperature_nodes.zh.md).

**C1–C3 are complete: direct steady-state CR and full spectral forwards at 2.25 and 2.75 eV, under two onset policies, followed by a saved Te=2.5 eV holdout comparison.**
The software chain operates; current research addresses temperature coverage and parameter identifiability. Physical closure and general continuous-temperature inversion remain incomplete.

## 1. Calculation and recovery

Original v0.1.0 completed 160 integrals but failed when creating the same diagnostic CSV at the second temperature. Its 188 paired-rate records, first-node 80 diagnostics and exact source snapshot remain intact. It remains a failed artifact, never a completed parent.

The fix writes diagnostics per temperature, arrays after each forward, and the combined CSV only once. Recovery uses a new output version and checks the four preserved file hashes, request and original sources. Only the failed orchestration file is represented by its exact retained snapshot; physical source bindings must still match.

| Work | Successful recovery | Original failed run | Actual total across both |
|---|---:|---:|---:|
| Direct rate averages | 80 | 160 | 240 |
| Excited rates and diagnostics recovered | 80 | — | No additional integrals |
| Exact ground-reference reads | 28 | 28 | 56 reads/inverse derivations |
| Steady-state CR solves | 4 | 2 | 6 |
| Full source/instrument forwards | 4 | 2 | 6 |
| Analytic brightness projections | 28 | 0 | 28 |
| New noise frames / physical parameter optimizations | 0 / 0 | 0 / 0 | 0 / 0 |

All 80 excited rates and diagnostics at 2.25 eV are recovered. The missing diagnostics at 2.75 eV require 80 repeated averages, each exactly matching its preserved paired-rate record before assembly. The complete new rates.json equals the failed version. Historical total cost is 240 integrals, not 80.
Successful recovery took 37.287 s, excluding development, tests and independent verification.

## 2. Conditions and saved outputs

- Assumed Maxwellian EEDF; exact Te=2.25/2.75 eV, without interpolation.
- Fixed ne=10¹⁶ m⁻³, externally supplied β1s4=0.01 and β1s2=0.1.
- Separate zero_onset and clipped_table assembly, comparisons and rankings.
- Ground + four 4s + ten 4p states: 15 states, 139 active processes per case, 29 optical branches.
- Fourteen ground, 34 stepwise and six 4s mixing pairs; inverse coefficients use detailed balance at each exact Te.
- Source air wavelengths 640–1200 nm at 0.002 nm spacing: 280001 points.
- Detector 650–1100 nm, 8192 pixels, original Gaussian ILSF FWHM=0.1 nm, exposure 0.1 s and dark offset 0.02 counts/pixel.
- Ideal expected spectra; no new random noise realizations.

[Completed artifact](../../reports/m2_local_temperature_nodes_20261026_v0.1.1/local-nodes.manifest.json): 25 bound outputs and 277 source bindings.

| File | Content |
|---|---|
| rates.json / rate-coefficients.csv | 188 paired forward/inverse coefficients |
| rate-diagnostics.csv | 160 diagnostics; separate 80-row files per temperature |
| processes.csv / population.csv / lines.csv | 556 process, 60 population and 116 branch rows |
| nodes.npz | Four matrices, populations, 29-line arrays, source and 8192-pixel spectra |
| forward-temperature-policy.npz | Durable arrays saved after each forward |
| holdout.npz / holdout-scores.csv | Query, expanded candidates, 56 scores and eight rankings |
| local-nodes.png/svg / local-holdout.png/svg | Forward spectra and temperature-distance figures |
| results.zh.md / results.en.md | Version-matched bilingual results |

![Four forwards](../../reports/m2_local_temperature_nodes_20261026_v0.1.1/local-nodes.png)

Left: source spectral density. Right: detector expectation. Rows are different Te; blue/orange denote onset policies. Vertical scales differ between rows; compare numeric ticks.

## 3. What denser nodes resolve

The query remains the independently saved 2.5 eV spectrum. Candidates are 1, 2, 2.25, 2.75, 3, 4 and 5 eV; the query itself stays excluded. Density, betas, instrument, policy and query match stage B. The original five candidate arrays are unchanged.

Fixed brightness uses a=1. Profiled brightness minimizes equally weighted SSE with nonnegative a after subtracting the known dark offset; dark counts themselves are not scaled. Relative residual is residual L2 divided by query-signal L2. The 29-line radiance and 8192-pixel domains are evaluated separately; their raw SSE units differ.

| Policy | Old fixed first / pixel residual | Expanded fixed first / residual | Old profiled first / residual | Expanded profiled first / residual |
|---|---|---|---|---|
| zero_onset | 2 eV / 77.5436% | 2.25 eV / 48.9412% | 3 eV / 7.9840% | 2.75 eV / 4.1130% |
| clipped_table | 2 eV / 77.3789% | 2.25 eV / 48.7636% | 3 eV / 8.8336% | 2.75 eV / 4.5344% |

Raw profiled pixel scores at the adjacent new nodes:

| Policy | Candidate Te / eV | Brightness a | SSE / counts² | ΔSSE above group minimum | Relative residual | Rank |
|---|---:|---:|---:|---:|---:|---:|
| zero_onset | 2.25 | 1.953121 | 3679.131023 | 246.092017 | 4.2578% | 2 |
| zero_onset | 2.75 | 0.569553 | 3433.039006 | 0 | 4.1130% | 1 |
| clipped_table | 2.25 | 1.945292 | 3571.053497 | 177.114326 | 4.6512% | 2 |
| clipped_table | 2.75 | 0.571289 | 3393.939171 | 0 | 4.5344% | 1 |

Both policies and domains select 2.25 eV at fixed amplitude and 2.75 eV after profiling, while profiled 2.25 eV remains close. This demonstrates dependence on sampling and amplitude assumptions, not unique temperature recovery, statistical separation or experimental accuracy. It is a targeted comparison designed after observing B, not a new blind generalization benchmark.

![Held-out comparison](../../reports/m2_local_temperature_nodes_20261026_v0.1.1/local-holdout.png)

Blue: fixed brightness. Orange: profiled brightness. The ordinate is logarithmic. Connecting lines guide reading of discrete samples; no intermediate calculations or continuous-Te interpolation are implied.

## 4. Software changes and verification

Scope: writing/recovery orchestration in workflows/build_m2_local_nodes.py; new workflows/m2_local_nodes_recovery.py and tests/test_local_nodes_recovery.py. Frozen A/B code, default five-Te range and the 1080-candidate library are unchanged.

At the project root, use prefix `& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8`:

```text
-m pytest tests/test_local_nodes_recovery.py tests/test_local_temperature_nodes.py tests/test_deterministic_spectrum_distance.py tests/test_temperature_node.py -q --tb=short --basetemp .pytest-local-recovery-final-20261026 -o cache_dir=.pytest-demo-cache-20261024
-m workflows.build_m2_local_nodes configs/m2_local_temperature_nodes_20261026.json reports/m2_local_temperature_nodes_20261026_v0.1.1 --recovery-checkpoint reports/m2_local_nodes_failure_20261026_v0.1.0
reports/m2_local_nodes_verification_20261026_v0.1.0/verify.py
```

42 tests passed in 14.11 s. The new two-node writing regression failed on the original code and passed after the fix. Expensive calls in orchestration tests are replaced, not counted as formal scientific calculations. Tests reject altered evidence, physical source drift, snapshot drift, mismatched requests and duplicated diagnostics.
Self-review removed the request-match guard only in memory; its regression failed as expected, demonstrating detection. Production bytes were unchanged. [Evidence](../../reports/m2_local_nodes_verification_20261026_v0.1.0/mutation.json). This intentional failure is recorded separately from the 42 passing normal tests.
Five implementation/test files passed Ruff/format; three workflow modules passed mypy using existing `MYPYPATH=src`, `--follow-imports=silent --explicit-package-bases`, without new ignores or gate changes.

[Independent checks](../../reports/m2_local_nodes_verification_20261026_v0.1.0/verification.json) passed: 25 outputs/277 sources, 188 coefficients, four reconstructed matrices/population checks/line-radiance formulas/source integrals, all 56 distances and eight rankings. Per-case NPZ and consolidated arrays agree; original failure hashes and A/B lineage still match. Distance algebra is recomputed using longdouble; floating-point consistency tolerances are not research accuracy gates.
Both PNGs were inspected visually. First-node 80 rates were not independently reintegrated. Full repository tests, CI and live web-service checks were not run. No commit or push.

Limitations remain: 34/40 stepwise coverage, unreviewed cross-section sources, externally supplied betas, and closure gaps including ionization/recombination, heavy-particle and wall losses. Denser temperature sampling does not resolve these.

## 5. Overall project status and next recommendation

| Mainline | Current state | Remaining work |
|---|---|---|
| Data, rates, CR | 15-state/139-process interfaces operate | Source review, missing processes and closure |
| Spectrum and generic instrument | 29 branches, response/pixels/exposure/noise chain operates | Broader species/bands and later calibration |
| Temperature coverage | Default five nodes; additional fixed-condition 2.25/2.5/2.75 direct forwards | General continuous Te and full ne/beta extension remain absent |
| Inversion/identifiability | 1080 library, multiexposure retrieval, continuous ne/beta refinement/profiles saved | Compensation and boundary solutions prevent unique-recovery claims |
| Platform | Bilingual simulation/comparison/retrieval/history previously accepted | Live service untested here; known slow endpoints/legacy archive limits remain |
| This C task | C1–C3 completed and independently checked | Move to the next research slice rather than repeating C |

```mermaid
flowchart LR
    A[Source data and rates] --> B[15-state CR]
    B --> C[29 lines and instrument spectra]
    C --> D[Default five Te / 1080 library]
    C --> E[Direct 2.5 eV: complete]
    E --> F[Original-node holdout: complete]
    F --> G[2.25/2.75 forwards and comparison: complete]
    G --> H[Proposed: locate residual shape mismatch]
    D --> I[ne/beta profiles and compensation: saved]
```

Recommended next: reuse saved arrays to attribute the remaining roughly 4–5% profiled residual to specific branches and detector wavelength regions, comparing the adjacent 2.25/2.75 candidates. This can distinguish sampling, line selection and process priorities before further temperature densification or full-library expansion; it needs no new rate averaging or CR solves. This is a proposal, not executed this turn. Recommend Sol high reasoning. Mermaid source was not separately rendered; the PNG/SVG figures are generated outputs, with PNGs visually inspected.
