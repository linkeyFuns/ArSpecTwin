# ArSpecTwin Current Project Status and Progress

Updated: 2026-12-19 (Asia/Shanghai) · [中文](project_status.zh.md) · [Execution History](progress.md)

## V0.10-D merge and full CI

[PR #37](https://github.com/linkeyFuns/ArSpecTwin/pull/37) merged into `main@4630e16`. Both [push CI](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/50506724645) and the [manually dispatched matrix](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/50510278250) passed on that commit. The unfiltered Python job recorded 3,579 passed, 419 skipped and 16 warnings. Each filtered Python job recorded 3,579 passed, 41 skipped, 378 deselected and 19 passing architecture checks. Frontend CI ran 23 behavior tests and seven Chromium tests. Skipped tests and discharge validation are tracked separately.

The [V0.10-E argon kinetics review](V010E_ARGON_KINETICS_ADMISSION.zh.md) covers data candidates, level identities, rate verification and the two-charge-state benchmark. Layer D awaits data permission, resolved mapping, independent rate checks and scientific approval.

## 2026-12-19 V0.10-A/B/C Merged to main in Order

Authorized by the owner, [PR #33](https://github.com/linkeyFuns/ArSpecTwin/pull/33) (V0.10-A) → [PR #34](https://github.com/linkeyFuns/ArSpecTwin/pull/34) (V0.10-B) → [PR #35](https://github.com/linkeyFuns/ArSpecTwin/pull/35) (V0.10-C) were merged into `main` in order: merge commits `25b0e4e` → `17d8f7c` → `b0f79a6`; #34/#35 were retargeted to `main` after the lower layer merged, each `MERGEABLE / CLEAN` with green checks; remote task branches were auto-deleted by the repository. After merging, the push CI run 50493206936 on `main @ b0f79a6` passed (`frontend`, `quality (3.12)`, `quality (3.13)` success; `full` skipped on push; the `workflow_dispatch` full matrix was not run). Frozen `contract_v2.py` blob `7a450905fba892d1a7f920458a69256384c46160`, `EXP-AR-v1.0.0` `PAUSED / BLOCKED`, `m2_eedf` `unreviewed` and layer D `BLOCKED` are unchanged; no tags or releases were created. The S7 checklist for machines with local data and the next B/C/D scope remain for the owner to decide.

## 2026-12-19 V0.10-C Layer C Closure and Read-Only Inventory Display

On branch `feat/v010c-layer-c-closure` (based on `feat/v010b-composition-closure @ 5280427`; PR #33/#34 not merged), the confirmed scope A records the formal layer-C definition and evidence identity (algebraic ledger, `simulation_assumption_only`, only E0/E1/E3, no E4–E6 experimental evidence), adds read-only `composition_inventory` display to the source-result and observation-result panels (zero frontend physics computation; hidden when absent or `null`), keeps S6 as a documented applicability limit, and provides an S7 verification checklist for machines with local data. No changes to existing physics formulas, field domains, backend responses, or frozen contracts; layer D remains BLOCKED, `m2_eedf` unreviewed, and `EXP-AR-v1.0.0` PAUSED/BLOCKED. See [V0.10-C note](V010C_LAYER_C_CLOSURE.zh.md).

## 2026-12-19 V0.10-B Controlled Argon/Charge Ledger Closure and Explicit Independent Populations

On branch `feat/v010b-composition-closure` (based on `feat/v010a-science-boundary @ a1e8332`), V0.10-B adds optional `charge_balance_mode` (default `independent`, omitted when default) and `total_argon_density_m3` to `BoltzmannNeutralGasPopulationSpec`. `require_quasineutral_argon_only` requires explicit Ar I+Ar II composition and electron density and rejects mismatches in preflight/execution with residuals. Responses expose `composition_inventory` with explicit independent-population identity and the algebraic total-argon/charge ledger. This ledger is not ionization kinetics, assumes no LTE/Saha equilibrium, and does not close the energy budget; layer D remains BLOCKED, `m2_eedf` remains unreviewed and `EXP-AR-v1.0.0` stays PAUSED/BLOCKED. See [V0.10-B note](V010B_COMPOSITION_CLOSURE.zh.md).

## 2026-12-19 V0.10-A Science Boundary Fix and Ar II Kinetics Preparation

On branch `feat/v010a-science-boundary` (baseline `main @ 56befab`), V0.10-A fixes the wavelength-dependent instrument line-shape (ILSF) coordinate issue: optional physical-wavelength definition domain `ilsf_fwhm_domain_nm`; band, offset and adapt edits freeze the original physical coordinates while keeping parameter provenance, review state and values; legacy configs and archives replay with the original algorithm and `config_sha256`. Delivered [V0.10-A Ar II data availability audit](V010A_ARII_DATA_AUDIT.zh.md) and [V0.10 model extension plan](V010_MODEL_EXTENSION_PLAN.zh.md). `ARII-POP` remains `IN_PROGRESS`, `V04-W2`/`ARII-EXP` remain `BLOCKED`; `EXP-AR-v1.0.0` stays `PAUSED / BLOCKED` and `m2_eedf` stays `unreviewed`. See [V0.10-A acceptance report](V010A_ACCEPTANCE_REPORT.zh.md).

## 2026-12-19 V0.9.2 / V0.9.3 Merged to main and V0.10 Engineering Admission

PR #30 (V0.9.2, `0246d5e`) and PR #31 (V0.9.3, `b0eb845`) merged into `main` in order (merge commits `ce4195a`, `ce43fb7`). Fixed commit `b0eb845` passed independent review (Critical 0 / Required 0 / Suggestion 0); PR checks frontend / quality (3.12) / quality (3.13) passed; the `workflow_dispatch` full matrix run 50453336089 is bound to `ce43fb7` (succeeded (all four jobs—`quality (3.12)`, `quality (3.13)`, `frontend`, `full`—succeeded; `full` job `3546 passed, 414 skipped, 16 warnings`)). Two-level baseline integration, final-commit independent review and complete GitHub checks form the engineering prerequisite for V0.10 mainline physics extensions; new physics models, experimental validation domains and plan approvals are registered under their own evidence and owner decisions. Frozen `contract_v2.py` (`7a450905fba892d1a7f920458a69256384c46160`), `EXP-AR-v1.0.0` and `m2_eedf` states are unchanged.

## 2026-12-17 V0.9.2 Scientific Contract & Workbench Acceptance Remediation (C01–C11)

Following the merge of PR #29 (`main @ 4dce0cc`, V0.9.1 full-repository architecture consolidation, 58 legacy frontend files and 35 legacy backend modules retired, unified `ScientificModelSpec` + 7-operator `Dispatcher` + 5 research workspaces + read-only `/api/history/archives/*`), branch `refactor/v092-contract-and-capability-closure` completes targeted remediation **C01–C11** (P0 → P1 → P2) without changing any verified physics equations, constants, frozen `contract_v2.py` (`7a450905fba892d1a7f920458a69256384c46160`), package version (`0.2.0`), `EXP-AR-v1.0.0` (`PAUSED / BLOCKED`), or `m2_eedf` (`unreviewed`) boundaries:

- **Scientific Contract Closure (C01–C04)**: Split `ModelCapabilityRecord` into four-tier coverage (`catalog`, `executable`, `validated`, `diagnostic`), aligning Ar Boltzmann executable bounds strictly to `190–1150 nm` (`source_min_nm < 1100`, `source_max_nm > 200`) and air medium to Peck–Reeder `185–1700 nm`; added `parameter_consumption.py` for all 7 scientific operators exposed via `/api/scene-lab/virtual/capabilities` and precheck gates, closing parameter propagation gaps in M2, Ar/N₂, and transient CR; added monotonic revision/sequence race guards and instrument-edit observation invalidation (preserving physical source cache) in `workbenchState.ts`; enforced `parent_run_id` existence, pure-source type, disk SHA-256 (HTTP 409), and 5-part identity matching (HTTP 422) in `backend/virtual_lab.py`.
- **Workbench Capability Restoration, Deprecation Governance & 19 Guards (C05–C09)**: Restored full 7-operator parameter editing, dynamic executable-domain form bounds, four-tier coverage UI, air/vacuum auto-sync and one-click `adapt-instrument-window`, fine instrument parameters + save/load, multi-instrument sweep, shared-spectrum quick line ID, and operator consumption matrix across all 5 workspaces; marked the 3 legacy flat endpoints (`/api/scene-lab/virtual/{check-compatibility,synthesize,observe}`) `deprecated=True` with RFC deprecation headers and `V1.0.0` sunset registry; expanded `scripts/check_architecture_compliance.py` to **19 automated guards**.
- **Verification & Admission Gate (C10–C11)**: `19/19 PASS` in measured coverage mode ([Architecture Compliance Report](reports/architecture-compliance.md)), `ruff` 0 errors, `mypy src backend` 484 files 0 errors, `audit_package_imports` 484 modules / 127 package edges passed, v03 forward replay `5/5` exact match, 21-file V0.8-R/V0.9.x/backend/CI pytest suite `165 passed, 1 skipped, 0 failed`, frontend `oxlint` 0 errors / `vite build` clean / `npm test` `7/7` passed, `verify_textbook.py` 0 errors, and full 5-workspace real-browser E2E against production `uvicorn` (`http://127.0.0.1:8192/`, 25/25 `200 OK`, 0 console/network errors). Local admission gate $G _ {\mathrm{next,local}} = \mathrm{TRUE}$; full $G _ {\mathrm{next}}$ awaits authorized push, PR review, and remote GitHub Actions CI. See [V0.9.2 Acceptance Remediation Report (ZH)](V092_ACCEPTANCE_REMEDIATION_REPORT.zh.md).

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
