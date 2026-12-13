# ArSpecTwin Current Project Status and Progress

Updated: 2026-12-13 (Asia/Shanghai) · [中文](project_status.zh.md) · [Execution History](progress.md)

## 2026-12-13 V0.6 Merged to main (PR #19); V0.7-B Transient CR & V0.7-C N₂ SPS Delivered

PR #19 (`9adcb7c`, [CI #49090061934](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/49090061934) passed across Python 3.12, 3.13, and frontend) merged V0.6-A/B (`V06-00` through `V06-11`) into `main`. On branch `arspectwin_v07_transient_and_n2`, **V0.7-B** delivers the stiff ODE transient CR solver (`kinetics/transient_cr.py`, `Radau`/`BDF` with analytic Jacobian, convex-Metzler rate decomposition, and conservation/nonnegativity gates) plus finite-gate time-resolved SR430 observation (`simulate/transient_sr430.py`, trigger delay/jitter convolution, instantaneous peak linear-rate guard), verified against `expm`, steady-state limits, and pulsed HiPIMS QSS lag. **V0.7-C** registers peer-reviewed Huber–Herzberg / NIST WebBook and Gilmore (1992) N₂ Second Positive System (`v'=0` bands `(0,0)`, `(0,1)`, `(0,2)`) constants in `configs/models/n2_sps_v0_minimal_v0.1.0.yaml` and delivers `spectra/molecular_n2_sps.py` (`SpectrumV2`, exact Hönl–London sum rules, dual-instrument observation, and noisy synthetic $T_\mathrm{rot}$ recovery). Package metadata remains `0.2.0`; see [V0.7-B/C Delivery (ZH)](V07_TRANSIENT_AND_N2_SPS.zh.md).

## 2026-12-13 V0.5-B Merged to main; V0.6 Diagnostics Engine Delivered (V06-00 to V06-11)

Both PR #17 (`84ffde6`, [main CI #47](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/49064291794) passed) and PR #18 (`0445dad`, [main CI](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/49069580430) passed) have been merged into `main`. On `arspectwin_v06_diagnostics_engine`, work packages **V06-00 through V06-11** are delivered (package metadata remains `0.2.0`): decoupled Maxwellian M2 and non-Maxwellian EEDF `SceneSpectrum` synthesis feeding both array and SR430 observations; unified inference contracts (WLS, MAP, raw-count Poisson MLE/MAP); 3,319-row / 735-transition line identification; synthetic Ar I and M2 closed-loop recovery; data-only vs MAP local Fisher/SVD identifiability; six-category separable uncertainty budgets; virtual experiment design comparisons; versioned group-split synthetic sweep datasets with cross-split leakage audits; unified diagnostics REST + React workbench (`/api/diagnostics/*` + `DiagnosticsWorkbench`); and HiPIMS transient kinetics relaxation-timescale/stiffness pre-study. See [V0.6-A Delivery (ZH)](V06A_DIAGNOSTICS_ENGINE.zh.md), [HiPIMS Pre-Study (ZH)](V06B_HIPIMS_TRANSIENT_PRESTUDY.zh.md), [TASKS.md](../TASKS.md), and [tasks/plan.md](../tasks/plan.md).

## 2026-12-12 V0.5-B Shared Emergent Spectrum & Virtual Spectroscopy Lab

Originally branched from PR #17 (`ce32500`) on `codex/v05-observation-lab` and now merged to `main` via PR #18 (`0445dad`):

- **V05-03B (DONE)**: Decomposed numerical accuracy audit across 7 scenarios × 5 grids against independent single-line, weak-line, line-ratio, peak, FWHM, shape, and pixel-count references; see [Grid Benchmark](V05_GRID_BENCHMARK.zh.md#v05-03b-分项精度).
- **V05-04A to V05-04C (DONE)**: Decoupled vacuum source synthesis from instrument observation so one emergent spectrum feeds both the generic array spectrometer and synthetic SR430 scanning counters, with explicit checks for line-selection range, source integration domain, response coverage, out-of-window wings, and piecewise pixel summation; see [Shared Observation](V05B_OBSERVATION.zh.md).
- **V05-05A (DONE)**: The Virtual Spectroscopy Lab provides seven array and synthetic SR430 presets with independently configurable response and acquisition. Browser validation verified an identical emergent spectrum across instrument choices, rejection of a scan outside its passband domain, and access to run artifacts. The array uses a wavelength-dependent pseudo-Voigt response and the scan uses a synthetic rectangular passband. See [the workbench guide](V05B_OBSERVATION.zh.md).

## 2026-12-12 V0.5 Unified Forward Engine

Started from PR #16 merge commit `005ce27` on `codex/v05-forward-engine` (merged via PR #17 at `84ffde6`). M2 CR, prescribed Ar II populations, and full-vacuum catalogs share scene orchestration (`SceneSpec` / `execute_scene`) and compose physical broadening, continuum, and uniform-slab radiative transfer. All five historical forward baselines match exactly; frozen `contract_v2.py` source identity is preserved; independent read-only review closed with 0 Critical / 0 Required; GitHub CI passed on Python 3.12, 3.13, and frontend. See [Forward Engine Delivery](V05_FORWARD_ENGINE.zh.md), [Grid Benchmark](V05_GRID_BENCHMARK.zh.md), and [TASKS.md](../TASKS.md).

## 2026-12-11 Ar I / Ar II Full-Vacuum Expansion & V0.4 Handover

- **Full-vacuum Ar I / Ar II (PR #16, `005ce27`)**: Reconciled NIST ASD 5.12 full-vacuum exports (3,319 line entries, 735 computable transitions, 107 outside 200–1100 nm) and verified 45–7000 nm synthetic detector prediction (4,096 pixels) plus short-wave and infrared window checks.
- **V0.4 Handover**: Delivered validated population and external Ar II adapters, EEDF-to-pixel forward path, synthetic SR430 count prediction, and unidirectional `spectra-object/1` import. Five historical forward baselines matched exactly; 168 local D6 artifacts and four broadband runs passed validation. See [V0.4 Delivery](V04_DELIVERY.zh.md).
- **Ar Discharge Mix & Ar II Reference**: Delivered DCMS and HiPIMS peak broadband discharge presets (332 Ar I + 296 Ar II lines in 200–1100 nm) and the Ar II same-upper-level optically thin reference (`413.17232 nm` / `447.47591 nm`). See [Ar II Project](AR_II_PROJECT.zh.md).

## 2026-12-10 V0.3 Architecture Convergence

Unified M1, M2, and broadband workbench APIs under shared application-layer entry points, removed reverse dependencies between `spectra`, `instrument`, and `experiment`, and pinned V0.3 baselines. See [V0.3 Baseline](V03_BASELINE.zh.md), [V0.3 Delivery](V03_DELIVERY.zh.md), and [Experiment Handoff](V03_EXPERIMENT_HANDOFF.zh.md).

## 2026-12-07 Route A (Magnetron Sputtering): Layer-2 Broadening, Self-Absorption, Ar II & Continuum

Implemented physical line broadening (Doppler, natural, Lindholm–Foley van der Waals, semi-empirical Stark), uniform-slab self-absorption with optional Ar I 4s metastable override, NIST ASD v5.12 Ar II transitions, and SI free–free / Biberman free–bound continuum, all tagged `simulation_assumption_only`.

## 2026-12-05 to 2026-12-06 Unified Full-Stack Workbench (0.2.0)

Delivered single-origin FastAPI + React offline workbench (no CDN), public-database forward & noisy recovery pages, read-only `EXP-AR-v1.0.0` experimental interface (`awaiting_experimental_data`), `mypy --strict` across `src` and `backend`, and P2 observability hardening ([backend_error_codes.zh.md](backend_error_codes.zh.md)).

## Current Boundaries, Open Blockers & Historical Archive

- **Software & Environment**: Package metadata remains `0.2.0` (research prototype); development runs inside `.venv` (Python 3.12 / 3.13).
- **Open Blockers (External Data or Human Decision)**:
  - Experimental calibration & measurements: `EXP-AR`, `EXP-AR-SR430`, `V04-W4`, `ARII-EXP`.
  - Scientific data & physics review: `V04-W2` / `ARII-POP` (state-resolved Ar II kinetics), `B4 / C751` (isolated BSR candidate), `EEDF-PHYS`.
  - Governance & engineering: `B5` (frozen artifact path migration), `V03-REL` (license mismatch between root `LICENSE` MIT and `pyproject.toml` proprietary metadata).
- **Historical Archive**: The earlier 2026-10-28 status document body (including `JC1–JC3` joint condition, legacy M2 milestone table, and onset-policy contrasts) is archived verbatim in [history/project_status_20261028.en.md](history/project_status_20261028.en.md). For full chronological logs, see [progress_log.md](progress_log.md) and [tasks/todo.md](../tasks/todo.md).
