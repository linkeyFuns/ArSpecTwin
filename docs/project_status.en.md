# ArSpecTwin Current Project Status and Progress

Updated: 2026-12-12 (Asia/Shanghai) · [中文](project_status.zh.md) · [Execution History](progress.md)

## 2026-12-12 V0.5-B Shared Emergent Spectrum & Virtual Spectroscopy Lab

Branched from draft PR #17 (`ce32500`) on `codex/v05-observation-lab`:

- **V05-03B (DONE)**: Decomposed numerical accuracy audit across 7 scenarios × 5 grids against independent single-line, weak-line, line-ratio, peak, FWHM, shape, and pixel-count references; see [Grid Benchmark](V05_GRID_BENCHMARK.zh.md#v05-03b-分项精度).
- **V05-04A to V05-04C (DONE)**: Decoupled vacuum source synthesis from instrument observation so one emergent spectrum feeds both the generic array spectrometer and synthetic SR430 scanning counters, with explicit checks for line-selection range, source integration domain, response coverage, out-of-window wings, and piecewise pixel summation; see [Shared Observation](V05B_OBSERVATION.zh.md).
- **V05-05A (DONE)**: Unified Virtual Spectroscopy Lab closed with 7 array/SR430 instrument presets and full hardware parameterization (asymmetric FWHM, Voigt ILSF, tilted response, dark/read noise/full-well/ADC/nonlinearity, SR430 slits/QE/transmission/wavelength offset/time zero) so real instrument parameters can be entered directly; `arspectwin.verify` (98 backend tests + frontend lint/build) and five historical forward replays passed; `V05B-CI` awaits independent review and remote GitHub CI.

## 2026-12-12 V0.5 Unified Forward Engine

Started from PR #16 merge commit `005ce27` on `codex/v05-forward-engine` (draft PR #17). M2 CR, prescribed Ar II populations, and full-vacuum catalogs share scene orchestration (`SceneSpec` / `execute_scene`) and compose physical broadening, continuum, and uniform-slab radiative transfer. All five historical forward baselines match exactly; frozen `contract_v2.py` source identity is preserved; independent read-only review closed with 0 Critical / 0 Required; GitHub CI passed on Python 3.12, 3.13, and frontend. See [Forward Engine Delivery](V05_FORWARD_ENGINE.zh.md), [Grid Benchmark](V05_GRID_BENCHMARK.zh.md), and [TASKS.md](../TASKS.md).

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
