# Optional sixteen-state model: wall closures, populations and spectra

Date: 2026-11-03. Stage: WB1–WB3. See the [Chinese edition](m2_wall_boundary_20261103.zh.md), [task record](../../tasks/m2_wall_boundary_20261103.en.md) and [preceding flux interface](m2_wall_recycling_20261103.en.md). Six synthetic population/spectrum cases are complete; the default fifteen-state model is unchanged. This report uses configuration,source,saved artifacts and actual checks.

## 1. Purpose, scope and implementation

The preceding increment converted area fluxes into volume losses and return sources. This increment connects those terms to the existing aggregate Ar⁺ pool: saved fifteen-state neutral processes and ground ionization → sixteen-state network → explicit wall boundary → absolute populations → neutral projection → lines and pixels.

A new [workflow](../../workflows/build_m2_wall_boundary.py) reads an [explicit configuration](../../configs/m2_wall_boundary_20261103.json) with assumption notes and three cases. Two mutually exclusive closures are supported: `closed_total` specifies complete return and total nuclear density; `open_supply` specifies partial return and external ground supply. Total nuclear density and supply cannot be imposed together. Reference ion density never substitutes for the final ion solution. Return target and provenance must be explicit.

The existing solver and spectral functions are reused; no new platform service or second physics solver is introduced. `BoundaryCase`/`Experiment` validate input contracts; `solve_boundary` assembles,solves and projects neutrals; `build` checks parents and saves cases/checkpoints. This is an optional research entry,not a new web operation.

## 2. Parameters, provenance and two closure problems

Both policies fix $T_e=2.5$ eV,prescribed $n_e=2\times10^{16}$ m⁻³,and escape factors 0.02/0.2. Each policy reuses139 saved neutral processes and its Puech ground-ionization average; there are zero new averages. Sources enter through the [sixteen-state assembly](../../reports/m2_neutral_ion_assembly_20261103_v0.1.0) and [ground-ionization guide](m2_ground_ionization_20261031.en.md). Original source-review boundaries remain in effect; this run does not promote the parent database to scientifically approved status.

Geometry is explicitly synthetic: cylinder radius0.1m,length0.2m,both end caps; $V=0.006283185307179587$ m³,$A=0.1884955592153876$ m²,$A/V=30$ m⁻¹. Reference ion density is $10^{16}$ m⁻³; all returns and external supply enter ground Ar. Other spectral inputs reuse the saved configuration:29 branches,8192pixels,650–1100nm air-wavelength detector window,640–1200nm source grid and0.1s exposure. Out-of-window lines remain in the source model.

| Synthetic condition | Reference outward flux / m⁻² s⁻¹ | Frozen wall frequency / s⁻¹ | Return fraction | Closure input |
|---|---:|---:|---:|---|
| `closed_nominal` | $2\times10^{18}$ | 6000 | 1 | Total nuclei $10^{20}$ m⁻³,no external source |
| `closed_slow` | $10^{18}$ | 3000 | 1 | Same total nuclei,no external source |
| `open_partial` | $2\times10^{18}$ | 6000 | 0.75 | Ground source $1.5\times10^{19}$ m⁻³ s⁻¹,no total-density constraint |

These are neither measured boundaries nor device recommendations. Frequency is $\nu_w=A\Gamma/(Vn_{\mathrm{ion,ref}})$. The solve freezes this ratio: final flux scales with the solved ion density,rather than preserving absolute input flux.

Let $q$ be the prescribed electron density times ionization coefficient,$n_g$ the ground density,$n_{\mathrm{ion}}$ aggregate ion density,$R$ return fraction and $S$ external ground supply. Ion and total-nucleus steady balances require:

$$q n_g=\nu_w n_{\mathrm{ion}},\qquad S=(1-R)\nu_w n_{\mathrm{ion}}.$$

Complete return uses $R=1,S=0$ with total nuclear density specified. Partial return with $S>0$ solves an open system without additional total-density normalization. Matrix convention is $\dot{\boldsymbol n}=M\boldsymbol n+\boldsymbol S$; densities are m⁻³,sources m⁻³ s⁻¹ and frequencies s⁻¹. These closures impose different physical conditions,so their comparison is not a fixed-density single-factor recycling experiment.

## 3. Retaining absolute neutral density

The spectral entry strictly accepts fifteen neutral states. A sixteen-state vector must not be passed directly,and ion fractions must not be counted as emitting neutrals. The workflow explicitly separates:

$$N_{\mathrm{neutral}}=\sum_{j\in\mathrm{neutral}}n_j,\qquad
f_j^{(\mathrm{neutral})}=n_j/N_{\mathrm{neutral}}.$$

Conditional neutral fractions enter `simulate_population_spectrum`,and `total_argon_density_m3` is explicitly set to $N_{\mathrm{neutral}}$. In this call that field supplies the neutral population scale; actual total nuclear density remains separately recorded in the ledger. Each line therefore retains:

$$I_{ul}=\frac{n_u L A_{ul}(E_u-E_l)}{4\pi}.$$

$L$ is line-of-sight length in m,$A_{ul}$ is s⁻¹,energy gaps are converted to J,and $I_{ul}$ is W m⁻² sr⁻¹. Photon energies use level gaps,not the vacuum photon formula evaluated directly at air wavelength. No Ar II lines are emitted here; the aggregate ion pool only participates in particle accounts.

Ionization currently leaves ground Ar only,while return and supply also enter ground Ar. At ion and nuclear steady balance,new terms cancel in the ground equation; the other neutral equations remain unchanged. Conditional neutral fractions should therefore retain the original stationary distribution,and spectra scale only with total neutral density. This is an analytic null-shape-response control,not evidence that arbitrary wall conditions cannot alter shape.

With original neutral ground fraction $f_g$,the full-return analytic ion solution is:

$$n_{\mathrm{ion}}=N_{\mathrm{nuc}}
\frac{qf_g}{\nu_w+qf_g}.$$

For partial return it is:

$$n_{\mathrm{ion}}=\frac{S}{(1-R)\nu_w}.$$

These expressions independently check saved solutions without repeating CR solves.

## 4. Six-case results and interpretation

| Policy | Condition | Ion density / m⁻³ | Total neutral density / m⁻³ | Pixel signal/original neutral reference |
|---|---|---:|---:|---:|
| zero_onset | Full return,6000s⁻¹ | $1.761881\times10^{16}$ | $9.998238\times10^{19}$ | 0.09998238 |
| zero_onset | Full return,3000s⁻¹ | $3.523140\times10^{16}$ | $9.996477\times10^{19}$ | 0.09996477 |
| zero_onset | Partial return,explicit supply | $1.000000\times10^{16}$ | $5.674754\times10^{19}$ | 0.05674754 |
| clipped_table | Full return,6000s⁻¹ | $1.765660\times10^{16}$ | $9.998234\times10^{19}$ | 0.09998234 |
| clipped_table | Full return,3000s⁻¹ | $3.530697\times10^{16}$ | $9.996469\times10^{19}$ | 0.09996469 |
| clipped_table | Partial return,explicit supply | $1.000000\times10^{16}$ | $5.662604\times10^{19}$ | 0.05662604 |

The original spectral reference uses neutral density $10^{21}$ m⁻³,whereas the full-return cases choose total nuclear density $10^{20}$ m⁻³. The roughly0.1 brightness ratio mainly reflects that density choice; it is not a90% wall-induced brightness reduction. Within the same policy and total nuclear density,halving wall frequency nearly doubles the ion pool,but neutral signal ratios are0.99982384/0.99982347. In partial-return cases,supply and nonreturned loss are both approximately $1.5\times10^{19}$ m⁻³ s⁻¹,and supply determines density.

Relative to each original neutral reference,the maximum dark-subtracted,sum-normalized pixel-shape relative L2 difference is $1.12636\times10^{-11}$,consistent with the analytic unchanged-shape expectation. Numerical differences are retained rather than reported as exact zero. All six cases have zero saturated pixels and no random-noise draws. These are deterministic expected counts,not inverse errors,measurement accuracy or confidence intervals.

The saved $n_{\mathrm{ion}}/n_e$ ratios are approximately0.881/0.883 for nominal full return,1.762/1.765 for slower walls and0.5 for partial return. Interpreting this homogeneous,single-positive-ion model as a quasineutral physical state would require separate charge closure. These prescribed-electron-density conditional solutions do not meet that requirement and are not self-consistent device predictions.

## 5. Outputs, execution and recovery

Artifact: [m2_wall_boundary_20261103_v0.1.0](../../reports/m2_wall_boundary_20261103_v0.1.0). Each policy–condition saves:

| Suffix | Contents |
|---|---|
| `.population.npz` |16 state IDs,16×16 matrix,16-vector source,absolute populations,conditional neutral fractions |
| `.balance.json` | State accounts and total-nucleus ledger |
| `.processes.csv` |142 process records; the nonreturned process is explicitly zero for full return |
| `.spectrum-request.json` | Actual neutral density scale and reused instrument/profile request |
| `.spectrum.npz` |29 line radiances,8192pixel centers and expected linear counts |
| `.state.json` | Configuration,coordinates,status,diagnostics or error |

The root also saves a request snapshot,`summary.csv` and a manifest binding sources and38 outputs. Populations/accounts are saved before spectra,so a failed spectrum leaves inspectable population results. The entry rejects existing output directories; it does not automatically resume or overwrite. Future recovery should validate provenance and valid subresults before producing a new artifact version,rather than repeatedly overwriting this directory.

Actually run from the project root:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -X utf8 -m workflows.build_m2_wall_boundary configs/m2_wall_boundary_20261103.json reports/m2_wall_boundary_20261103_v0.1.0
```

That output directory now exists; new runs need a fresh directory. Save modified configuration separately with assumption provenance; frozen calculations do not update automatically. Spectral NPZ files contain complete numerical outputs; no new display figure or web entry is added here.

## 6. Verification, exceptions and review

Actually executed from the project root:

```powershell
$env:MYPYPATH='src'
& .\.venv-engineering-20261023\Scripts\python.exe -X utf8 -m mypy workflows/build_m2_wall_boundary.py
& .\.venv-engineering-20261023\Scripts\python.exe -X utf8 -m ruff check workflows/build_m2_wall_boundary.py tests/test_wall_boundary.py
& .\.venv-engineering-20261023\Scripts\python.exe -X utf8 -m ruff format --check workflows/build_m2_wall_boundary.py tests/test_wall_boundary.py
& .\.venv-engineering-20261023\Scripts\python.exe -X utf8 -m pytest tests/test_wall_boundary.py tests/test_wall_recycling.py tests/test_neutral_ion.py tests/test_particle_balance.py tests/test_kinetics.py -q --tb=short --basetemp .pytest-wall-boundary-final-20261103 --junitxml reports/m2_wall_boundary_checks_20261103_v0.1.0/tests.xml
```

Final59tests passed in6.13s,including12new tests; the first12passed separately. Coverage includes exclusive closures,analytic open/closed solutions,neutral-versus-nuclear density,invalid geometry/numbers/targets and duplicate case IDs. Both new files pass Ruff/format; workflow mypy passes. Two initial workflow long lines and one verifier long line were repaired before calculation/verification. Initial mypy without source search configuration produced83 import/derived-type errors; existing `MYPYPATH=src` resolved them without dependency changes or relaxed rules.

The independent [verifier](../../reports/m2_wall_boundary_checks_20261103_v0.1.0/verify.py) only reads saved outputs,and was actually run:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -X utf8 -c "import runpy; runpy.run_path('reports/m2_wall_boundary_checks_20261103_v0.1.0/verify.py', run_name='__main__')"
```

The [record](../../reports/m2_wall_boundary_checks_20261103_v0.1.0/verification.json) checks521 parent/source/manifest/output records and38 artifact outputs. All six matrices reconstruct elementwise;174 independent scalar line formulas pass. Maximum ion-density relative difference from the analytic result is $2.4\times10^{-15}$; maximum ionization/wall event discrepancy is $6.21\times10^{-16}$. Maximum state residual divided by ion event rate is $2.75\times10^{-12}$; maximum ledger accounting error on that scale is approximately $2.86\times10^{-16}$. No new project-wide threshold is inferred.

The unscaled open matrix has condition number approximately $2.33\times10^9$,while the constrained closed solve uses a row-scaled matrix. Those condition numbers use different scalings and must not be compared as physical merit. Retain the diagnostic and use state accounts/analytic checks rather than treating a tiny global relative residual as proof that every small quantity is accurate.

Five-axis code-review-and-quality self-review checked density-preserving projection,distinct closures,single-counted losses,output protection and failure checkpoints. The work remains an optional workflow using existing core interfaces,without restricted ADAS tables. No independent reviewer was involved. Full suite,CI,web,installed-wheel,cross-platform and experimental checks were not run. Frozen history is unchanged;no new gates or commit/push.

## 7. Current position and next direction

The formerly separate ionization,aggregate-ion and wall interfaces now connect to actual populations and pixel spectra,with all six cases complete. The main scientific result is a null-shape-response control for the restricted ground-loss/ground-return closure,while absolute density and ion populations still respond. Brightness,shape information and parameter self-consistency are distinct issues.

Spatial transport,self-consistent charge/energy,device wall inputs,delayed returns,state-resolved volume recombination and complete charge-stage models remain unfinished. Restricted ADAS tables remain personal/offline/isolated. No arbitrary return branch was used to manufacture shape changes,and these synthetic conditions were not promoted to production defaults.

Suggested next: check physical sources and applicability of ion-transport boundaries,then replace a freely supplied flux ratio with an explicit effective wall velocity and edge-to-volume density convention. Retain these six cases as analytic controls. Electron density must remain labeled prescribed; charge closure is a separate physics problem. Recommended model: Sol,high reasoning. That next increment has not been executed.
