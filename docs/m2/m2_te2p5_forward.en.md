# Direct forward model at Te = 2.5 eV

2026-10-25. [中文](m2_te2p5_forward.zh.md). Human-selected option A, tasks A1–A3, is complete.

The excited-state rates are averaged directly from the existing cross sections at 2.5 eV. They are not interpolated between 2 and 3 eV. The new thin assembler accepts an exact, source-validated coefficient selection. The frozen five-node entry, retrieval library and running web service remain unchanged.

## Conditions and outputs

| Quantity | Setting |
|---|---|
| Electron distribution | Maxwellian, Te = 2.5 eV; not an E/N solution |
| Electron density | 10^16 m^-3 |
| Escape factors | External β1s4 = 0.01, β1s2 = 0.1 |
| Atomic inventory | Ground + four 4s + ten 4p states |
| Registered processes | 28 ground collisions + 29 optical branches + 2 resonance returns + 68 stepwise + 12 mixing = 139 |
| Ground rates | 14 exact fine rows from the original 17-temperature reference |
| New averages | (34 stepwise + 6 mixing) × two onset policies = 80 |
| Reverse coefficients | Existing detailed balance at 2.5 eV using atomic gaps and weights |
| Duplicate handling | Existing keep_first; raw bytes unchanged |
| Population | One normalized steady CR solution per policy |
| Radiance | f_u nAr L A_ul ΔE/(4π), atomic energy gap converted to joules |
| Source | Air wavelengths 640–1200 nm, 0.002 nm step, 29 lines; intrinsic Gaussian σ = 0.02 nm |
| Detector | Air wavelengths 650–1100 nm, 8192 pixels, Gaussian FWHM = 0.1 nm; existing response/conversion/dark settings |
| Exposure | 0.1 s expected linear counts; no random realization or fitting |

```mermaid
flowchart LR
    A[14 exact saved ground rates] --> D[2.5 eV coefficient inventory]
    B[34 stepwise and 6 mixing cross sections] --> C[Two onset-policy averages]
    C --> D
    D --> E[Detailed balance and 139-process matrix]
    E --> F[Two 15-state steady populations]
    F --> G[29 line radiances and intrinsic spectrum]
    G --> H[Instrument response and 8192 pixel means]
```

The two onset policies represent conditional threshold treatments, not physical uncertainty bounds.

[Successful artifact manifest](../../reports/m2_te2p5_forward_20261025_v0.1.1/te2p5.manifest.json) records 35.934 s for the successful production run, excluding development, tests and documentation. The artifact stores 94 paired coefficients (14 shared + 80 policy-specific), 80 integration diagnostics, 278 process rows, 30 population rows, 58 branch rows and two pixel spectra. NPZ also retains matrices, source spectra and identity axes.

![Source, detector, line fractions and populations](../../reports/m2_te2p5_forward_20261025_v0.1.1/te2p5.png)

| Onset policy | Peak counts/pixel | Relative CR residual | Relative column conservation error |
|---|---:|---:|---:|
| zero_onset | 794.2872729 | 1.1411e-23 | 6.9980e-17 |
| clipped_table | 671.6835101 | 7.6450e-24 | 6.9970e-17 |

Top left: absolute intrinsic spectrum. Top right: instrument broadening, sampling and exposure. Bottom left: normalization by all 29 branch radiances, not by the detector window. Bottom right: NPZ state order, with ground at index zero. Source branches outside 1100 nm do not appear in the detector window.

## Implementation and evidence

`temperature_node.py` composes existing physics modules. `build_m2_te2p5_forward.py` verifies input identities and writes an independent versioned artifact. There is no new inference engine or background component.

Commands ran from the project root using `.venv-engineering-20261023/Scripts/python.exe` and its Ruff/mypy executables:

```powershell
python -B -X utf8 -m pytest tests/test_temperature_node.py -q --tb=short --basetemp .pytest-te2p5-node-20261025 -o cache_dir=.pytest-demo-cache-20261024
python -B -X utf8 -m workflows.build_m2_te2p5_forward reports/m2_te2p5_forward_20261025_v0.1.1
python -B -X utf8 reports/m2_te2p5_verification_20261025_v0.1.0/verify.py
$env:MYPYPATH='src'
mypy --follow-imports=silent src/arspectwin/kinetics/temperature_node.py workflows/build_m2_te2p5_forward.py
```

- Nine tests passed in 5.47 s: exact matrices/processes at old Te2/4 with both policies; invalid conditions and missing inventory rejected.
- Ruff and format checks passed for four files; mypy passed for two source files. The initial mypy invocation missed local src and produced 120 import-related/dependent errors. Setting MYPYPATH fixed source resolution without relaxing configuration.
- [Saved-output algebra/provenance check](../../reports/m2_te2p5_verification_20261025_v0.1.0/verification.json) passed for 15 outputs and 169 source bindings. Fourteen ground coefficients matched the original fine table. It independently accumulated matrices from process rows, applied existing population/conservation rules, checked detailed balance and collision rates, and evaluated branch radiance/integrals. Relative line formula error was about 4.44e-16 and source integral error about 2.22e-16. It performed zero new averages, solves or propagation. Pixel checks cover shape, finite and nonnegative values, not an independent instrument implementation.
- Initial v0.1.0 stopped after its first average because onset_policy was supplied twice during diagnostic serialization; its failed directory remains. The corrected run used v0.1.1. Total average calls across attempts: 81, of which 80 belong to the successful artifact. Both CR solves and full propagations belong to the successful run.
- PNG visually inspected. Mermaid was not separately rendered. No independent re-integration of all 80 rates, full suite, CI, installed-package or cross-platform run. No commit/push.

Numerical residuals measure consistency of the specified equations, not experimental accuracy. Existing limits remain: 34/40 stepwise pairs, six missing pairs, unreviewed sources, physically unvalidated onset policy, external escape factors and source-use restrictions. This is not self-consistent radiation transport, ion closure or continuous-temperature inversion.

## Suggested next slice

Authorized A is complete. A possible next slice is a deterministic holdout comparison of this 2.5 eV spectrum with the existing five-node library at fixed ne/betas, recording spectral distance and brightness compensation. It would reuse saved data without new averages or noise and would not equate node ranking with continuous temperature recovery. This proposal has not been started. Recommend Sol with high reasoning for the scientific comparison; Luna can handle documentation after the scope is fixed.
