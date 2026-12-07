# Wall ion loss and neutral recycling: an explicit flux interface

Checked: 2026-11-03. Stage: WR1–WR3. See the [Chinese edition](m2_wall_recycling_20261103.zh.md) and [current progress](../progress.md). This increment adds kernel interfaces and tests. It does not replace the existing fifteen-state spectral forward model or use restricted ADAS tables.

## 1. Problem addressed

The optional neutral–ion network already represents electron-impact ionization as transfer from a neutral state into an aggregate ion pool. It lacked an executable conversion from wall fluxes to volume losses and neutral returns. This increment converts explicitly supplied wall areas, ion fluxes and return fractions into volume-averaged particle accounts, with an adapter for the existing linear rate matrix.

The return fraction means the fraction of incident ions that return as neutral Ar into **the same control volume**, on the modeled timescale. It is not merely a surface-neutralization probability. Complete neutralization at the surface does not imply complete immediate return into the volume.

WR1 covers the flux/input contract, WR2 matrix integration and analytic verification, and WR3 bilingual documentation/checkpoints. No experimental geometry, Bohm velocity, diffusion coefficient, recycling fraction or state branching is selected automatically.

## 2. Physical accounts and units

The control volume is $V$ in m³. Patch $p$ has area $A_p$ in m². Its positive outward ion **number flux** $\Gamma_p$ is averaged over that actual area, in m⁻² s⁻¹; it is not current density. The return fraction is $R_p\in[0,1]$, and the branch fraction into neutral state $j$ is $w_{pj}$, summing to one over branches. Every represented particle contains one Ar nucleus.

The ion volume loss, state-resolved neutral source and total nuclear-density derivative are:

$$L_{\mathrm{ion}}=\frac{1}{V}\sum_p A_p\Gamma_p,$$

$$S_j=\frac{1}{V}\sum_p R_p w_{pj} A_p\Gamma_p,$$

$$\left.\frac{\mathrm{d}n_{\mathrm{nuc}}}{\mathrm{d}t}\right|_{\mathrm{wall}}
=-\frac{1}{V}\sum_p (1-R_p) A_p\Gamma_p.$$

All three have units m⁻³ s⁻¹. The nonreturned fraction has not returned to this volume on this timescale; it may be retained or leave the volume, and is not necessarily permanently adsorbed. At $R_p=1$, the wall transfer conserves nuclei, which does not establish electron, energy or state-resolved closure. Delayed return, surface inventories and molecular products are not implemented.

These equations follow from control-volume flux integration without selecting a transport approximation. The original argon fluid study by Lymberopoulos and Economou separates volume reactions and boundary fluxes; see the [1993 paper](https://www.chee.uh.edu/sites/chbe/files/faculty/economou/35_jap_metastables_93.pdf), particularly printed pages 3670–3671. That paper does not determine this project's $R_p$ or geometry. The [official COMSOL GEC example](https://doc.comsol.com/6.3/doc/com.comsol.help.plasma/plasma_introduction.02.04.html) includes an Ar⁺ to Ar surface reaction; its example parameters are not adopted as universal defaults.

## 3. Interfaces and integration

Implementation: [wall_recycling.py](../../src/arspectwin/kinetics/wall_recycling.py).

| Interface | Inputs and processing | Output and use | Boundary |
|---|---|---|---|
| `WallPatchFlux` | Patch ID, area, outward ion flux, return fraction, neutral branches and source reference | Immutable patch record for the functions below | Nonempty provenance text is not scientific source approval |
| `wall_flux_budget` | Positive volume and nonempty uniquely identified patches; integrates $A\Gamma$ and divides by volume | `WallFluxBudget`: incident/returned/nonreturned number rates in s⁻¹ and ion loss/neutral sources/nuclear derivative in m⁻³ s⁻¹ | Prescribed-flux account, not spatial transport |
| `frozen_wall_processes` | State list, aggregate ion ID, positive reference ion density, volume and patches | Process tuple compatible with `RateProcess` | Linear model freezing the flux-to-ion-density ratio |

Areas must be positive and finite; fluxes nonnegative and finite; fractions in [0,1]; branch states unique; nonzero recycling requires explicit branches. Branch normalization uses a $10^{-12}$ floating tolerance, checking input normalization rather than introducing a scientific acceptance gate or silently renormalizing. Invalid numbers, unknown targets, duplicate patches and nonfinite results are rejected. Exact zero flux is allowed; missing flux must not be disguised as zero.

At a specified reference density $n_{\mathrm{ion,ref}}>0$, the linear adapter defines:

$$\nu_p=\frac{A_p\Gamma_p}{V n_{\mathrm{ion,ref}}},\qquad [\nu_p]=\mathrm{s}^{-1}.$$

It then constructs ion-to-neutral frequencies $\nu_p R_p w_{pj}$ and ion-to-outside frequencies $\nu_p(1-R_p)$. Together they already contain the entire ion loss. An additional full wall-loss process would count it twice.

At the reference density, matrix event rates agree with the direct flux account. At another density $n_{\mathrm{ion}}$, the adapter implies flux $\Gamma_p n_{\mathrm{ion}}/n_{\mathrm{ion,ref}}$, rather than keeping the absolute input flux fixed. A model with fixed absolute flux, or with a changing edge-to-volume density relation, needs the corresponding source/loss or transport treatment. The two interpretations must not be mixed.

Integration follows `assemble_neutral_ion_network` → obtain `network.system.state_ids` and `network.processes` → append wall processes → assemble the full system with `assemble_rate_matrix`. The caller must save patch inputs and provenance with its configuration; the generic returned `RateProcess` does not retain the complete source-reference text automatically.

With partial recycling and external loss, inspect the full account using [particle_balance](../../src/arspectwin/kinetics/particle_balance.py). The original `neutral_ion_balance` is intended for internal nucleus-conserving transfers, not a complete open-system ledger. Linear solutions still use [solve_population](../../src/arspectwin/kinetics/system.py); no second solver is introduced.

## 4. Two hand-checkable synthetic verifications

### 4.1 Cylindrical surface integration

A test-only cylinder has radius 0.1 m and length 0.2 m, including both end caps. Thus $A/V=2/r+2/l=30\ \mathrm{m}^{-1}$. With flux $2\times10^{18}$ m⁻² s⁻¹, return fraction 0.75, two neutral branches 0.8/0.2 and reference ion density $10^{16}$ m⁻³:

| Quantity | Analytic expectation checked by tests |
|---|---:|
| Ion volume loss | $6\times10^{19}$ m⁻³ s⁻¹ |
| Two neutral state sources | $3.6\times10^{19}$ and $9\times10^{18}$ m⁻³ s⁻¹ |
| Nuclear-density derivative due to nonreturn | $-1.5\times10^{19}$ m⁻³ s⁻¹ |
| Total ion wall-loss frequency | 6000 s⁻¹ |

These are unit/conservation fixtures, not recommended physical device parameters.

### 4.2 Ionization, wall return and external supply at steady state

A two-state synthetic system uses ionization frequency 2 s⁻¹, frozen wall frequency 4 s⁻¹, return fraction 0.5, return entirely to the ground state and an explicit ground source of 6 m⁻³ s⁻¹:

$$\frac{\mathrm{d}}{\mathrm{d}t}
\begin{bmatrix}n_g\\n_{\mathrm{ion}}\end{bmatrix}
=\begin{bmatrix}-2&2\\2&-4\end{bmatrix}
\begin{bmatrix}n_g\\n_{\mathrm{ion}}\end{bmatrix}
+\begin{bmatrix}6\\0\end{bmatrix}.$$

The analytic steady solution is $n_g=6$ m⁻³ and $n_{\mathrm{ion}}=3$ m⁻³. Supply 6 balances nonreturned loss $2n_{\mathrm{ion}}=6$ m⁻³ s⁻¹. The full-rank open system is solved directly without adding a total-density normalization. The test checks the matrix, populations and particle ledger. The fixture reference ion density is 1 m⁻³, so the resulting steady flux is three times the reference flux; this deliberately illustrates frozen ratio versus fixed flux.

## 5. Actual checks, failure record and self-review

Working directory: project root. Interpreter: `.venv-engineering-20261023/Scripts/python.exe`. Final commands follow. The evidence directory is new for this increment; historical scientific products were not overwritten.

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -X utf8 -m ruff check src/arspectwin/kinetics/wall_recycling.py tests/test_wall_recycling.py
& .\.venv-engineering-20261023\Scripts\python.exe -X utf8 -m ruff format --check src/arspectwin/kinetics/wall_recycling.py tests/test_wall_recycling.py
& .\.venv-engineering-20261023\Scripts\python.exe -X utf8 -m mypy src/arspectwin/kinetics/wall_recycling.py
& .\.venv-engineering-20261023\Scripts\python.exe -X utf8 -m pytest tests/test_wall_recycling.py tests/test_particle_balance.py tests/test_neutral_ion.py tests/test_kinetics.py -q --tb=short --basetemp .pytest-wall-recycling-20261103-v2 --junitxml reports/m2_wall_recycling_20261103_v0.1.0/tests.final.xml
```

Final result: **47 passed in 2.18 seconds**, including 15 new tests. Coverage includes analytic geometry, zero/full return, multiple patches, prevention of double-counted loss, invalid inputs, overflow and integration with existing ionization, matrix assembly, solver and particle accounts. Ruff and formatting pass for both new files; mypy passes for the new kernel. The first 14 tests passed separately. After adding integration, the first related run had 46 passes/one failure due to a mistaken network field in the test. It was corrected to `network.system.state_ids`, and the ledger total-source/loss fields were also checked. The failed XML is retained as [tests.initial_failed.xml](../../reports/m2_wall_recycling_20261103_v0.1.0/tests.initial_failed.xml); see [tests.final.xml](../../reports/m2_wall_recycling_20261103_v0.1.0/tests.final.xml) for the final result.

Five-axis self-review checked loss partitioning, units and analytic solutions; kept a single small module and reused the existing matrix/solver; required caller provenance without network downloads or restricted-table dependencies; and used linear patch traversal with existing small-state matrix validation. Redundant matrix-finiteness inspection was removed in favor of the common assembler. This was self-review, not independent human review. The [verification record](../../reports/m2_wall_recycling_20261103_v0.1.0/verification.json) binds source hashes, commands and scope. Hashes bind versions; they do not establish physical correctness of inputs.

## 6. Overall position, unchecked items and next step

Existing capabilities now include the original fifteen-state neutral CR–line–instrument-pixel chain, ground-ionization averaging, an optional aggregate-ion network, absolute particle accounts, an explicit three-body inverse-coefficient formula, and this wall-flux/recycling interface with open-system integration. Personal ADAS charge-stage references remain isolated from the platform.

This increment does not promote three-body or wall rates to production defaults. No new scientific rate averaging, steady-state batch or spectral forward calculation was performed; the two-state test solution is not a research result. Spatial transport, self-consistent electron density/energy, device-specific return rates, delayed surface dynamics and a complete charge-stage model remain unfinished. Full-suite, CI, web, installed-wheel, cross-platform and experimental checks were not run. Historical fifteen-state results are unchanged; no quality gates changed and no commit/push was performed.

Suggested next: connect explicit wall configuration to the optional sixteen-state branch and run a bounded synthetic boundary-condition comparison. Record nuclear-density constraints, external supply and electron-density assumptions separately before generating spectra with explicit condition labels. Do not mistake reference ion density for the final solution or prescribed electron density for self-consistent charge closure. Recommended model: Sol, high reasoning. That next increment has not been executed.
