# ArSpecTwin current project description and progress

Updated 2026-12-10, Asia/Shanghai · [中文](project_status.zh.md) · [Execution history](progress.md)

## 2026-12-10 V0.3 architecture work

The existing M1, M2 and broadband workbench APIs now call the same application
entry point with model-specific inputs. See the [delivery and validation record](V03_DELIVERY.zh.md)
and the [instrument and observation handoff](V03_EXPERIMENT_HANDOFF.zh.md).
The package version is 0.2.0.

## 2026-12-06 public-database simulator, preserved experimental interface & observability closure

Keeping `src/arspectwin/` physics formulas, tolerances, hash contracts, and the `EXP-AR-v1.0.0` experimental interface unchanged, this stage builds out the public-database simulation workbench on configurable generic instrument templates and completes P2 observability hardening:

- **Public-database forward & noisy recovery pages (4 new tabs)**: Layer-1 broadband Ar I full-spectrum simulator (local NIST ASD v5.12 export covering all 332 transitions / 123 levels across 200–1100 nm with $T_\mathrm{exc}, n_\mathrm{Ar}, L, T_g$ thermal Doppler broadening, truncated partition function, adaptive grid, pixel/line CSV & NPZ export, and independent SHA-256 `/validate`), M1 public-DB simulator (12 lines), M2 reduced-CR public-DB simulator (15-state / 139-process solver), and M1 noisy recovery & Fisher identifiability diagnostics.
- **Preserved experimental interface (1 read-only tab)**: read-only `EXP-AR-v1.0.0` panel (`GET /api/experiment/status`, `POST /api/experiment/inspect-intake`) showing calibration/preprocessing contracts and `data/calibration/` readiness. Real instrument parameters and measured spectra are intentionally deferred for now; interfaces stay isolated (`awaiting_experimental_data`).
- **P2 observability closure**: all 13 legacy read-only `/status` endpoints and `/api/runs/{backup,restore}` sanitize host absolute paths and return repo-relative POSIX `missing` lists; unified error codes are documented in [backend_error_codes.zh.md](backend_error_codes.zh.md).
- **Verification**: `arspectwin.verify` passed (`ruff`, `mypy src backend` 440 files, `pytest tests/test_backend_*.py` `72 passed`, `npm run lint` 0 errors / 15 warnings, `npm run build`); local CI-equivalent suite passed `3229` non-loopback tests on the initial run (61 loopback `urllib` HTTP tests hit host `HTTP_PROXY` returning HTTP 400) and `263 passed / 0 failed` across all 22 loopback HTTP test files after clearing `HTTP_PROXY` and setting `NO_PROXY`; browser E2E check across all 4 new tabs and 1 legacy blocked tab reported 0 console errors.
- **Limits unchanged**: all simulator outputs carry `simulation_assumption_only` provenance and do not constitute spectrometer calibration or experimental validation.

## 2026-12-05 unified workbench (0.2.0)

The core library, hash/provenance and receipt machinery are unchanged; this stage adds a unified web
workbench and engineering gates:

- 13 read-only pages migrated to React (M1 demo/research/exposure/prediction/recovery; M2 retrieval/
  mechanism/mixing/nodes/five-temperature comparison/inversion/node comparison/pixel residuals).
  31 legacy portals launch from one catalog with generated argument forms and iframe fallback. When
  local research artifacts are absent, `/status` returns 200 with `available=false` while
  `catalog/metadata/views` return 409 — never zero arrays or empty curves standing in for data.
- FastAPI serves `frontend/dist` from a single origin; offline-capable, no CDN. Entries: `arspec-web` /
  `Start-ArSpecTwin-Fullstack.ps1`; verification: `arspec-verify`.
- Quality: `mypy strict` covers `src` and `backend` (`warn_return_any` no longer disabled package-wide);
  CI adds frontend lint/build and backend-specific tests. CI-equivalent suite:
  **3263 passed / 37 skipped / 334 deselected / 0 failed** (all 37 skips are undistributed local
  research artifacts, not defects).
- Four independent reviews converged to **Critical 0 / Required 0**, fixing `run_id` path escape,
  shared-constant portal CSP, client-side re-aggregation of `scan_accumulated_counts`, and the
  package-wide type-gate disable.
- Limits unchanged: no local research artifacts on this host, so the 13 pages have not been exercised
  on real data; physical closure, parameter uniqueness and measured accuracy remain unproven.

This is the current entry point, superseding old next-step statements in README. Frozen outputs and historical reports are preserved. Status comes from inspected directories/plans/completion records plus this step's new evidence, not a full-repository revalidation. Package 0.2.0 remains a research prototype; report versions are not acceptance grades.

Latest update: JC1–JC3 complete: one new Te2.5,ne2e16,beta(0.02,0.2),zero_onset joint condition; entire phase oneCR/one forward/zero new averaging. Signal/reference1.999587693,normalized-shape difference .00687450%,peak1588.324840. Independent single-factor line-ratio product differs from joint CR by .764229% relative L2 across29 branches,max1.937898%;finite-contrast description only. Relative to saved ne+beta1s4,only1s2 resonance return doubles; exact139-process matrix reconstruction and15 population rows match.24 tests passed in5.41s; final three-file Ruff/format,two-implementation mypy passed.426sources/20outputs,29 scalar formulas,69 historical records verified. Initial command did not stop on a Ruff long line; after fixing this step new script,the original outer provenance became stale and was retained. Finalv0.1.1 reuses the valid child bytewise with zero repeat solves/forwards,no old-manifest re-signing. No new gates/commit/push;other policy/new temperatures,web/full suite/CI/installed wheel not run. Next match this joint condition underclipped_table to check policy dependence of compensation/nonmultiplicativity;Sol high. [Guide](notes/joint_condition.en.md)。

## 1. Goal and current stage

The main objective is traceable low-temperature argon OES simulation and inference: combine sourced atomic/collision data, solve excited populations, map emission through an instrument, and determine which parameters can be distinguished and how missing physics changes conclusions.

**The project already produces spectra. Current work concerns mechanisms, parameter compensation and compatible physical-input acquisition.** Saved capabilities include a five-temperature library, direct noninteger-temperature forwards, retrieval/local refinement, profile diagnostics and bilingual mechanism pages. Complete physical closure, universal parameter uniqueness and measured accuracy have not been established.

| Module | Observable completed capability | Scope |
|---|---|---|
| Data/atomic | Stable IDs, original-file/manifest hashes, units/state/provenance checks | Consistency does not grant scientific approval; candidates isolated |
| Rates/CR | Maxwellian averages, detailed-balance reverse rates,15-state139-process steady solver | Reduced neutral model, not full discharge/ionization balance |
| Spectra/instrument |29 line radiances, source spectrum, response/line spread/pixels/counts, noise/saturation paths | Actual coverage depends on line list/configuration, not all OES |
| Parameter research | Five-temperature1080-condition library, adjacent shapes, noisy retrieval/local refinement, density/beta controls | Rankings are not continuous accuracy; local optimization is not globally certified |
| Local direct forwards | Explicit2.25/2.5/2.75eV nodes with provenance/recovery | Fixed nuisance conditions, not an arbitrary continuous-temperature library |
| Mechanisms | Residual/line/upper-level/donor ledgers,24mixing interventions, conditional weak-branch study | Included-network conclusions; flux shares and causal interventions distinguished |
| Platform | Bilingual saved mechanism/mixing views, registered downloads and drift rejection | Historical HTTP/browser evidence; current service liveness not checked here |
| Observation interfaces | Observation/calibration/evaluation contracts retained | Later unified ingestion and independent simulation/measurement comparison |

## 2. Physical and software structure

```mermaid
flowchart LR
    A[Sourced atomic/collision data] --> B[Maxwellian forward/reverse rates]
    B --> C[15-state139-process steady CR]
    C --> D[29line radiances/source spectrum]
    D --> E[Response/line spread/pixels/counts]
    E --> F[Saved observations/retrieval/refinement]
    F --> G[Compensation/residual/mechanism diagnostics]
    G --> H[Bilingual saved-result platform]
    Q[Isolated BSR candidate] -.compatibility and review pending.-> B
```

Te specifies the Maxwellian energy scale in this chain; it is not uniquely derived from E/N. The four4s states contain two metastable and two resonance states. External beta1s4/beta1s2 scale net resonance return; they are not a radiative-transfer solution. Beta0 is a mathematical boundary.

The solver uses`M f=0`and`sum(f)=1`. Electron first-order rates are`ne*k`; donor fluxes are`ne*k*f_donor`, with ne applied once.139 processes comprise28ground forward/reverse collisions,29optical branches,2net resonance returns,68stepwise forward/reverse and12mixing forward/reverse processes.34upward stepwise channels are not complete40-pair coverage.

For uniform isotropic optically thin emission,`I_ul=nAr*L*f_u*A_ul*deltaE/(4*pi)`. Source profiles then pass through the instrument. The normalized model does not simultaneously solve ionization/recombination, wall transport, all heavy-particle collisions or self-consistent radiative transfer; these are applicability limits.

| Directory | Responsibility |
|---|---|
| `atomic`, `kinetics` under `src/arspectwin` | Atomic/cross-section ingestion/mapping, rates and reduced kinetics |
| `spectra`, `instrument` | Line emission, source spectrum and detector mapping |
| `simulate`, `infer`, `identifiability` | Simulation, retrieval/fitting and identifiability |
| `datasets`, `experiment`, `review`, `gates` | Data contracts, ingestion, review and existing gates |
| `platform` | Saved-result readers, pages and restricted local HTTP |
| `workflows`, `tests` | Versioned calculations/analyses and focused regression |
| `data/raw`, `reports`, `docs` | Local originals, computational evidence and bilingual documentation |

## 3. Milestones and meaning

| Milestone | Saved result / evidence | Interpretation |
|---|---|---|
| Five temperatures/T4–T5 | Te1/2/3/4/5,1080conditions; [adjacent results](../reports/m2_adjacent_temperature_confusion_20261023_v0.1.0/results.en.md) | Ten lines discriminate better than two in this finite library; template rules are not temperature errors |
| Density/beta controls | [Known/free beta comparison](../reports/m2_fixed_beta_control_20261024_v0.1.0/results.en.md),8reused observations | Ideal known-beta profiles differ markedly; true-beta control is not blind retrieval performance |
| Noninteger Te | [2.5direct forward](m2/m2_te2p5_forward.en.md), [2.25/2.75nodes](m2/m2_local_temperature_nodes.en.md) | Actual spectra exist without interpolating temperature outputs |
| Brightness compensation | [2.5held out against five nodes](m2/m2_te2p5_holdout.en.md): nearest2eV at fixed brightness,3eV after scaling | Amplitude and shape convey different information; selected node is not true2.5eV |
| Residual/donor diagnostics | [Mechanism platform](m2/m2_mechanism_platform.en.md), [751donor ledger](m2/m2_751_donor_budget.en.md) | Spectral differences linked to specific lines/upper states/donors; per-line coverage differs |
|4s mixing intervention | [24cases](m2/m2_mixing_perturbation_results.en.md), [platform](m2/m2_mixing_platform.en.md) | AtTe2.5,multipliers0.8/1.25 change811by about+10.42–12.00%/−8.63–10.04%; not rate uncertainty estimates |
| Weak radiative branch | [Six conditional cases,A1000/s](m2/m2_weak_radiative_branch.en.md) |751changes about−0.00250%here; lower priority is not universal negligibility, A remains unapproved |
| Missing751channel | [Covered contribution](m2/m2_751_covered_rate.en.md), [BSR acquisition](m2/m2_bsr_acquisition.en.md), [energy audit](m2/m2_bsr_energy_alignment.en.md) | Partial integral and raw candidate exist; total compatible rate still unknown |

A saved representative spectrum is shown below; it was not recomputed in this step.

![Te2.5source/detector spectrum and populations](../reports/m2_te2p5_forward_20261025_v0.1.1/te2p5.png)

This example uses ne1e16/m³,beta(0.01,0.1),two onset policies; source640–1200nm,detector650–1100nm/8192pixels,Gaussian instrument FWHM0.1nm,exposure0.1s. Counts are expectations, not a random measured sample. This does not establish complete UV/visible/NIR OES coverage.

## 4. New on2026-10-28: onset-policy contrasts

PC1–PC3 complete: three zero_onset controls reused; three matching clipped_table controls added,3CR/3forwards/zero new averages. Total-signal directions and shape-response ordering persist. Clipped shape differences1.187541%/0.613233%/0.0340626% versus zero0.926962%/0.474510%/0.0271483%. Tiny beta1s2 811/750 ratio response flips−0.00147892% to+0.00394882%; not all ratios are invariant.19 tests passed in6.37s; two-file Ruff/format,one-implementation mypy passed.417 rates/three matrices/three reused rows/361sources/44outputs verified; PNG inspected;45 prior sources/inputs unchanged. LimitedTe2.5 contrasts; no web/full-suite/CI/installed-wheel run,new gates or commit/push. Next expose existing noninteger configuration through web submission/results using current contracts; Sol high.

[Guide](notes/onset_policy_controls.en.md)

## 5. Engineering use and management

Use `.venv-engineering-20261023/Scripts/python.exe`; historical isolated-environment/wheel-layout/versioned-replay evidence is in the [environment notes](notes/engineering_environment_20261023.en.md).72targeted installed-layout regressions previously passed, not rerun here and not cross-platform certification. Historical full-suite/static issues lack a new comprehensive closure record.

Before computing, verify request/source hashes and parent completion. Keep failed artifacts failed; recover through a new version rather than relabeling them completed. New calculations use fresh directories and preserve frozen arrays/source identities. Tests follow change risk, covering normal/rejection/recovery behavior; independent numerical algorithms/reconstruction are preferred over repeating the same implementation.

The [mixing-platform guide](m2/m2_mixing_platform.en.md) preserves the validated launch/session procedure. The direct-node launcher completed full-runtime HTTP integration in a new session, then closed it; no foreign ports were taken over. Inspect ownership before launching a fresh session; do not overwrite an old session. Static notes and saved figures work without the service.

Git currently lists the main project content as untracked; no commit baseline was established. Artifact versions/hashes are not Git history. No automatic commit/push. LXCat arrays remain ignored under`data/raw`, outside reports/distributions; research terms consent and human physical approval are separate.

## 6. Next sequence: software proceeds; candidate data stays separate

```mermaid
flowchart LR
    A[Current34-channel conditional baseline] --> B[Saved noninteger-forward entry]
    B --> C[Parameters/spectra/provenance available]
    A -.resume with new evidence.-> D[Candidate energy/onset data]
    D --> E[Reviewed isolated single-channel CR/spectra]
    E --> F[Shape/ranking impact]
```

Saved direct-node views are implemented; complete-runtime HTTP integration passed. Saved holdout comparisons are now available; feature-window accounting is complete; the reproducible tour is complete; configured noninteger forwards are now available; one-factor contrasts are complete; both policies are compared; next expose noninteger web submission/results.

C751 closes the present public-source check. Keep both candidates isolated and resume intake only with an explicit energy convention or compatible onset originals. Precise questions are prepared but not sent. This issue does not block work using the existing baseline.

Once compatible, reuse the six three-temperature/two-policy baselines for a single-channel rate/donor/751/ranking comparison. Its result is unknown. Any new energy/onset model requires a sourced proposal; new or changed gates require confirmation. Then expand only motivated parameter domains and independent inference evaluation; retained contracts support later unified observations.

Next recommended model: Sol, high reasoning. Luna suits bounded bilingual wording. No automatic model switch occurred.
