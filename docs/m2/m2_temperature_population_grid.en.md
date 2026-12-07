# M2 temperature-grid extension: new populations, line areas and exact reuse

2026-10-22,stage162,T3 of the [implementation plan](../../tasks/plan.en.md).
[中文](m2_temperature_population_grid.zh.md).

## Scope

ExtendTe1/3/5eV to1/2/3/4/5eV. Solve only432newTe2/4 populations and derive29red/NIR
line areas. Copy648old populations,matrices and areas exactly,without interpolation
or oldCR replay. The1080-point library supplies adjacent-temperature analysis;
it does not represent1080new physical solves.

```mermaid
flowchart LR
    A[Source-bound Te2/4 rate bundle] --> B[New Te x 3 densities x 2 onset arms x 6x6 beta]
    B --> C[432 new CR populations and 29 line areas]
    D[648 saved stage159 points and stage160 source audit] --> E[Exact coordinate-based copy]
    C --> F[1080-point library and origin indices]
    E --> F
    F --> G[T4: four adjacent Te pairs, not yet analyzed]
```

| Component | Te/eV | Populations | NewCR solves |
|---|---|---:|---:|
| Saved points | 1,3,5 | 648 | 0 |
| New points | 2,4 | 432 | 432 |
| Merged library | 1,2,3,4,5 | 1080 | 432total |

EachTe has3densities x2onset arms x36independent-beta combinations=216points.
ne is1e15/1e16/1e17m^-3;each beta axis is0,1e-6,1e-4,1e-2,0.1,1. The positive-beta
domain contains750points;including zero gives1080. Existing ranges are unchanged.

## Retained physical conventions

The15states are ground+four4s+ten4p states. All139processes remain explicit:

| Processes | Count | Rate |
|---|---:|---|
| Ground/excited electron pairs | 28 | ne*k;balance at the correct newTe |
| Observed4p-to4s radiative branches | 29 | SnapshotA |
| 1s4/1s2 net resonance returns | 2 | Independent beta*A |
| 34declared4s/4p electron pairs | 68 | ne*k;declared subset retained |
| Six4s fine-structure electron pairs | 12 | ne*k;complete six pairs |

The coefficient unit is m3/s;assembly multiplies by ne exactly once to obtain s^-1.
Radiative rates do not scale with ne. zero_onset and clipped_table remain separate,
not averaged. Original duplicate conflicts retain keep_first. T2's160integrals are
not repeated;the28saved fine ground coefficients are still reused exactly.

Columns denote source states:a transfer j->i subtracts its rate fromMjj and adds
it toMij. The existing equilibrated constrained linear solver solves

\[
Mf=0,\qquad\sum_i f_i=1.
\]

These are population fractions;fixed total argon density and ne are not additional
unknowns. Singular or nonconserving cases fail rather than receive artificial small
losses. beta0 retains explicit zero-rate return records and is a mathematical
boundary,not a solved radiation-transport or complete-trapping result.

Observed areas use the existing relation

\[
I_{ul}=\frac{n_{Ar}L}{4\pi}f_u A_{ul}(E_u-E_l)e.
\]

Atomic energies are in eV and e converts to joules;I is W m^-2 sr^-1. nAr and path
length come from the saved request. Air wavelengths are not substituted directly
into vacuum photon energy. No broadened spectra,pixels,ADC saturation,noise or fits
are generated here. Zero source/instrument forward counters do not mean zero line-area work.

## Construction and reuse

1. Verify old scan,stage160 analysis andT2 rate manifests,outputs and all source
   bytes. Common atomic,NIST raw export and mixing baseline require matching bound
   paths and SHA-256;renamed copies are not silently treated as the same source.
2. Load14/34/6coefficients for each newTe/onset and assemble12Te/ne/onset base
   networks. beta(1,1) is already inside each36-point grid and receives no extra solve.
3. Save15fractions,15x15matrices,139process rates and29line areas for every new point.
4. Copy old arrays byTe/ne coordinates. Reconstruct old139-rate vectors from saved
   processes and each beta,checking their matrices exactly;this is not new cross-section
   averaging or oldCR solving. A deliberately permuted-case fixture tests the mapping.
5. Merge1080points and preserve original case/onset/beta indices rather than lose
   provenance through renumbering.

Only new output directories are accepted. Existing/frozen-child outputs or source
changes fail. Numerical errors retain a failed manifest,actual solve-attempt counter
and current condition;the artifact loader rejects failed runs.

## Artifacts and API

Formal directory:`reports/m2_temperature_populations_20261022_v0.1.0`.

- `populations.npz`:full grid and process rates. Population shape(2,15,6,6,15);
  matrix final axes15x15;line final axis29;process-rate final axis139. The first
  four axes are onset,Te/ne case,beta1s4,beta1s2.
- `case-origins.csv`:1080conditions,computed/reused labels,parent case/onset/beta
  indices and residuals. Constrained-solver condition numbers exist for new points;
  old values are not invented. sample_index uses C-order over the first four axes.
- `line-integrals.csv`:1080-row wide table with29transition-ID columns;units in summary.
- `process-inventory.csv`:139IDs,source/target states,groups/types,in NPZ process order.
- `population-reference.json`,`request.snapshot.json`,bilingual indexes and a versioned manifest.

For reused points,origin_case_index addresses the original nine-case scan axis.
For computed points it addresses the internal six-case axis:three densities atTe2,
then three atTe4. Conditions are also saved explicitly;integers alone are insufficient.

```powershell
.\.venv\Scripts\python.exe -B -X utf8 -m workflows.build_m2_temperature_populations reports/m2_temperature_populations_20261022_v0.1.0
```

```python
from pathlib import Path
from workflows.build_m2_temperature_populations import load_grid

grid = load_grid(
    Path("reports/m2_temperature_populations_20261022_v0.1.0"),
    Path("reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml"),
)
# line_radiance_W_m2_sr: 2 onset arms x 15 Te/ne cases x 6x6 beta x 29 lines.
```

inspect checks bytes/inventory;load_grid additionally checks grid/origin contracts.
Neither repeatsCR,grants human source review,or treats consistency hashes as external signatures.

## Verification,limits and next step

The formal command exited0 in37.080098s:432newCR solves,648reuses,eight outputs plus
manifest,158source bindings and23NPZ array fields. Independent checks found:

| Check | Actual result | Existing requirement |
|---|---:|---|
| 1080matrices reconstructed from139processes | All exactly equal,max difference0 | Matrix identity |
| 648old fractions/matrices/line areas | All three array groups exactly equal | Exact copy |
| Independent maximum relative equation residual | 1.4251e-18 | <=1e-10 |
| Maximum relative column-conservation deviation | 1.6470e-16 | <=1e-14 |
| Maximum normalization deviation | 8.8818e-16 | <=1e-10 |
| Independent29-line formula maximum relative difference | 2.2204e-16 | Floating consistency,not physical accuracy |
| 355protected historical files | All hashes unchanged | Preserve frozen sources/results |

The150,120saved process-rate values include360explicit zero returns from beta0,
not unknown cross sections filled with zero. The1080-row line CSV matches NPZ
exactly;139inventory rows match NPZ order and1080origin sample indices are continuous.

A readable reference slice atne1e16m^-3 and both beta1:750.3869/811.5311nm energy-area ratio:

| Te/eV | Origin | zero_onset | clipped_table |
|---:|---|---:|---:|
| 1 | Exact reuse | 0.784517 | 0.969954 |
| 2 | NewCR | 0.664473 | 0.799675 |
| 3 | Exact reuse | 0.481080 | 0.563572 |
| 4 | NewCR | 0.360828 | 0.415083 |
| 5 | Exact reuse | 0.288839 | 0.327998 |

This fixed-nuisance slice does not establish wide-domain ratio thermometry. New
points are not linear interpolations of old ratios. Adjacent-temperature confusion
with varying beta,density and onset requiresT4 rather than inference from this table.

Final commands,times,hashes and actual outcomes are retained in the
[execution receipt](../../reports/m2_temperature_populations_evidence_20261022_v0.1.0/execution-receipt.json).
Tests were observed failing for missing behavior before incremental implementation.
Coverage includes exact old-array comparison,432actual solver calls,independent
reconstruction of all1080matrices from saved processes,independent29-line formulas,
ne scaling/newTe reverse rates,bad coordinates/axes/nonfinite values,and failed-run artifacts.
Existing1e-10residual/normalization and1e-14relative-column limits are unchanged.
An inverted merge-identity condition was actually caught by a failing test,then restored.
The final141related tests pass in113.71s,including28new cases. Four new Python files
pass Ruff/format;two production sources pass strictmypy;projectmypy passes313sources.
The final test command actually executed was:

```powershell
.\.venv\Scripts\python.exe -B -X utf8 -m pytest tests/test_temperature_population_grid.py tests/test_temperature_population_workflow.py tests/test_temperature_rate_bundle.py tests/test_resonance_reweight.py tests/test_resonance_4s.py tests/test_4s_mixing.py tests/test_stepwise_4s4p.py tests/test_maxwellian_network.py -q --tb=short --junitxml=reports/m2_temperature_populations_evidence_20261022_v0.1.0/related-tests.xml --basetemp .pytest-stage162-final-20261022
```

Project checks are reported separately. The previous whole-suitepytest is still running
with multiple M1failures and an error;no final outcome is available. Collection preceded
the newT3 tests,so that run does not collect them. ProjectRuff retains863diagnostics
and access-limited directories;no whole-project pass is claimed. Packaging/CI are unrun;
no unrelated fixes or automatic commit/push. Five-axis review is by the implementer,
not an independent review agent.

M2 now has a five-temperature conditional forward line-area library,not proven
continuous temperature accuracy,beta uniqueness or instrument-level identifiability.
Sources remain unreviewed;wall/heavy-particle quenching,ionization/recombination,
complete4p mixing and spatial transport remain omitted. NextT4 reuses this library
for1/2,2/3,3/4,4/5eV pairs:32settings,11,712directed nearest alternatives and96template
threshold rows,without any new rate averages orCR solves.
