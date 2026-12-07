# ArSpecTwin User Manual

> [中文说明书](./MANUAL.zh.md) · [Repository Home](../README.md) · [Docs Index](./README.md) · [16:9 Figure Gallery](./assets/project_overview_16x9_20261206/README.md)
>
> This manual is written for **researchers, experimental collaborators, and new contributors**. Structured around six evergreen 16:9 diagrams (F1–F6), it explains ArSpecTwin's scientific positioning, software architecture, forward physics chains, noisy inversion & identifiability diagnostics, provenance & experiment gates, and practical quick-start usage. For live project status and historical logs, see [project_status.en.md](./project_status.en.md) and [progress_log.md](./progress_log.md); for coding-agent governance, see [AGENTS.md](../AGENTS.md).

---

## Contents

1. [System Overview: What ArSpecTwin Solves (F1)](#1-system-overview-what-arspectwin-solves-f1)
2. [Software Architecture & Module Boundaries (F2)](#2-software-architecture--module-boundaries-f2)
3. [Forward Physics Chains & Spectrometer Digital Twin (F3)](#3-forward-physics-chains--spectrometer-digital-twin-f3)
4. [Noisy Inversion & Fisher Identifiability Loop (F4)](#4-noisy-inversion--fisher-identifiability-loop-f4)
5. [Provenance, Data Contracts & Experiment Gate (F5)](#5-provenance-data-contracts--experiment-gate-f5)
6. [Multi-Tier Modeling Hierarchy & Methodological Scope (F6)](#6-multi-tier-modeling-hierarchy--methodological-scope-f6)
7. [Five-Minute Quick Start](#7-five-minute-quick-start)
8. [Glossary](#8-glossary)

---

## 1. System Overview: What ArSpecTwin Solves (F1)

![F1 System Overview](./assets/project_overview_16x9_20261206/figures/f1_system_overview_en.png)

**ArSpecTwin** is a traceable forward-modeling and inversion research platform for low-temperature argon optical emission spectroscopy (**OES**). It addresses three core questions:

1. **Emission Physics**: Given explicit physical assumptions and hash-verified atomic/cross-section data, what intrinsic spectrum is produced?
2. **Instrument Transformation**: How do relative spectral response, instrument line shape (**ILSF**), pixel binning, shot/read noise, and ADC saturation reshape the observable counts?
3. **Parameter Identifiability**: Which plasma parameters can actually be recovered from noisy counts, which directions exhibit compensation coupling, and what are the local Cramér–Rao uncertainty bounds?

The platform is organized into three domains:
- **Traceable Inputs**: Public atomic databases (NIST ASD neutral Ar I), public electron-impact cross-sections (LXCat Puech & NGFSRDW), and versioned instrument YAML templates—all bound by manifest SHA-256 hashes (raw cross-sections stay local and are never redistributed).
- **Core Physics & Diagnostics**: Multi-tier forward models, spectrometer digital twin, bounded count-domain inversion with Fisher diagnostics, and unified RunSpec tamper-resistant verification.
- **Offline Workbench & Interfaces**: Single-origin offline Web workbench (FastAPI + React, zero CDN), scientific CLI (`arspec`), one-command quality gate (`arspec-verify`), and an isolated read-only `EXP-AR` experimental data interface.

> **Core Principle**: Physics models, data provenance, instrument response, and experimental validation are strictly decoupled—controlled simulations never substitute for real instrument calibration or measured validation.

---

## 2. Software Architecture & Module Boundaries (F2)

![F2 Software Architecture](./assets/project_overview_16x9_20261206/figures/f2_software_architecture_en.png)

ArSpecTwin follows a **"compact numerical core + traceable verification & offline workbench"** monorepo architecture designed for both human readers and coding agents:

| Directory | Role | Hard Constraints |
|---|---|---|
| `src/arspectwin/` | Core physics, inversion, workflows, and gates (L0–L6) | `atomic` (L0) and `spectra` (L2/L3) are clean leaf packages; `gates` / `review` have downward-only dependencies and forbid auto-promotion |
| `backend/` | FastAPI thin adapter + same-origin static hosting | **Never recomputes scientific quantities**; strict response models; repo-relative sanitized paths only |
| `frontend/` | React + TypeScript + Vite offline workbench | **Zero external CDN**; **no client-side scientific aggregation** of backend arrays |
| `workflows/` | Legacy read-only/interactive portals & batch scripts | Allowlisted shell-free launcher with loopback CSP iframe embedding |
| `configs/` | Versioned instrument, model, experiment & gate YAML | Hash-bound recipes and snapshots |
| `data/` | Provenance manifests (`manifests/`) & small fixtures | `raw/`, `processed/`, `calibration/` remain local and git-ignored |
| `tests/` | Physics, contract, E2E & backend test suites | Local-artifact tests isolated from CI via pytest markers |
| `docs/` | Manuals, physics models, architecture, ADRs & notes | Core docs maintained in bilingual ZH/EN pairs |

---

## 3. Forward Physics Chains & Spectrometer Digital Twin (F3)

![F3 Forward Physics Chains](./assets/project_overview_16x9_20261206/figures/f3_forward_physics_chains_en.png)

Three parallel forward chains feed into a unified spectrum medium contract, an explicit slab-transfer primitive, and the general spectrometer digital twin:

1. **M1 Narrow-Band Boltzmann Chain (650–950 nm, 12 lines)**: NIST ASD Ar I $4p \to 4s$ snapshot with Boltzmann upper-level weights $N_u \propto g_u \exp(-E_u / k_{\mathrm{B}} T_{\mathrm{exc}})$ and thin-limit line radiance $I_{ul} = N_u A_{ul} \Delta E / (4\pi)$.
2. **Broadband Ar I Chain (200–1100 nm, 332 lines / 123 levels)**: Full SHA-256-verified NIST ASD export using a ground-referenced truncated partition function $Z_{\mathrm{trunc}}(T_{\mathrm{exc}})$ and per-line thermal Doppler broadening $\sigma_{\mathrm{D}}(\lambda_0) = \lambda_0 \sqrt{k_{\mathrm{B}} T_{\mathrm{g}} / (m_{\mathrm{Ar}} c^2)}$ (plus optional Lorentzian HWHM $\gamma_{\mathrm{L}}$) on an adaptive non-uniform grid.
3. **M2 Reduced Collisional–Radiative Chain (15 states, 139 processes, 29 lines)**: Maxwellian rate integrals $k_{ij}(T_{\mathrm{e}}) = \int \sigma_{ij}(E) v(E) f_{\mathrm{e}}(E)\,\mathrm{d}E$ from NIST + LXCat Puech + NGFSRDW, detailed-balance inverse rates, and steady-state solve $M f = 0, \sum f_i = 1$ with resonance escape factors $\beta_{\mathrm{1s4}}, \beta_{\mathrm{1s2}}$.

The **L3 uniform slab primitive** requires explicit optical depth $\tau$ (never defaulting to zero and never substituting escape factor $\beta$ for $\tau$). The **L4 spectrometer digital twin** applies relative response $R(\lambda)$, Gaussian/Voigt ILSF convolution, pixel binning $\mu_p$, exposure scaling, dark counts, shot/read noise, and ADC saturation—saving each layer separately with SHA-256 manifests. See [PHYSICS_MODELS.en.md](./PHYSICS_MODELS.en.md).

---

## 4. Noisy Inversion & Fisher Identifiability Loop (F4)

![F4 Inversion and Identifiability](./assets/project_overview_16x9_20261206/figures/f4_inversion_identifiability_en.png)

ArSpecTwin treats **identifiability diagnostics** as a first-class output alongside parameter fitting:

- **Count-Domain Bounded Pipeline**: Masks saturated and invalid pixels (plots break cleanly on masked pixels), weights by per-pixel count variance, runs bounded WLS / multistart with explicit evaluation budgets, and logs every failed attempt.
- **Wing A · Residual & Mechanism Audit**: Compares recovered vs. truth parameters, plots signed pixel residuals, and traces M2 window SSE (750 / 811 nm) back to individual lines, upper levels, and donor channels.
- **Wing B · Fisher Identifiability**: Evaluates $F = J^{\mathrm{T}} \Sigma^{-1} J$, reporting $\mathrm{rank}(F)$, condition number $\kappa(F)$, temperature lower bound $\sigma[\ln T_{\mathrm{exc}}]$, and parameter correlations $\mathrm{corr}(\theta_i, \theta_j)$ to feed back into band, resolution, and exposure design.

---

## 5. Provenance, Data Contracts & Experiment Gate (F5)

![F5 Provenance and Experiment Gate](./assets/project_overview_16x9_20261206/figures/f5_provenance_experiment_gate_en.png)

Three anti-silent-failure gates protect scientific reproducibility:

1. **Gate 1 · Raw Data & Hash Binding**: Verifies `data/raw` against `data/manifests` SHA-256 hashes; `.gitattributes` (`* -text`) freezes line endings to protect byte-level hashes.
2. **Gate 2 · Artifact Audit & Path Safety**: Confines run outputs inside `runs/`, recomputes SHA-256 via independent `/validate` (rejecting even 1-byte tampering), and returns only sanitized repo-relative paths.
3. **Gate 3 · Explicit Blocked / Zero-Fake Contract**: Missing local artifacts return `200` with `available=false` and a repo-relative missing list on `/status`, and `409` on data/run endpoints; invalid physical inputs return `422`. No endpoint ever returns zero arrays or empty curves to impersonate data.
4. **Isolated `EXP-AR` Lab Interface**: Defines six SI calibration tables (wavelength, response, ILSF, dark, linearity, stray light) with read-only intake dry-runs and mandatory human–machine sign-off separation.

---

## 6. Multi-Tier Modeling Hierarchy & Methodological Scope (F6)

![F6 Modeling Hierarchy](./assets/project_overview_16x9_20261206/figures/f6_modeling_hierarchy_en.png)

ArSpecTwin structures argon spectroscopy into **five progressive tiers** sharing unified data contracts, instrument operators, and hash audits:

1. **Tier 1 · Reference (M1 Boltzmann 4p–4s)**: 650–950 nm (12 lines) for analytic operators, benchmarks, and ablation studies.
2. **Tier 2 · Broadband Neutral Ar I**: 200–1100 nm (332 lines), truncated partition function, thermal Doppler width, and adaptive grids.
3. **Tier 3 · Reduced CR Kinetics**: 15-state, 139-process steady-state solve with donor mechanism budgets.
4. **Tier 4 · Extended Physics**: Ar II ion lines & ionization balance, pressure/Stark broadening, continuum emission, and self-absorption $\tau$.
5. **Tier 5 · Calibrated Lab Closure**: Real instrument calibration via six SI tables, `EXP-AR` intake auditing, and independent validation.

---

## 7. Five-Minute Quick Start

```powershell
# 1. Create virtual environment and install dependencies
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev,web]"

# 2. Launch offline full-stack workbench (http://127.0.0.1:8000)
.\Start-ArSpecTwin-Fullstack.ps1
# or: .venv\Scripts\python.exe -m arspectwin.web --port 8000

# 3. Run full-stack quality gate (ruff + mypy strict + backend pytest + frontend lint/build)
.venv\Scripts\python.exe -m arspectwin.verify

# 4. Inspect CLI
.venv\Scripts\arspec info
```

---

## 8. Glossary

| Term / Symbol | Meaning |
|---|---|
| **OES** | Optical Emission Spectroscopy |
| **CR Model** | Collisional–Radiative kinetics model coupling electron collisions and radiative decay |
| **ILSF** | Instrument Line Shape Function |
| $T_{\mathrm{exc}}, T_{\mathrm{e}}, T_{\mathrm{g}}$ | Excitation, electron, and gas temperatures (distinct physical quantities) |
| $\sigma_{\mathrm{D}}, \gamma_{\mathrm{L}}$ | Thermal Doppler Gaussian std. dev. and Lorentzian HWHM |
| $\beta_{\mathrm{1s4}}, \beta_{\mathrm{1s2}}$ | Resonance escape factors (distinct from slab optical depth $\tau$) |
| **Fisher Matrix** $F$ | Local sensitivity matrix $J^{\mathrm{T}} \Sigma^{-1} J$ providing Cramér–Rao lower bounds |
| **EXP-AR** | Read-only experimental argon intake and six-table SI calibration contract |
