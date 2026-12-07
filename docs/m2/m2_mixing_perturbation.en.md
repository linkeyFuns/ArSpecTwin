# Controlled4s-mixing perturbation: scope, implementation and calculation plan

2026-10-26. [中文版](m2_mixing_perturbation.zh.md). H1 baseline/provenance verification and the paired-scaling interface are complete. H2 numerical solves and H3 analysis have not run. This follows the [G page delivery](m2_mechanism_platform.en.md), without changing the UI,frozen model or quality gates.

## Purpose and reuse

F found that included4s mixing accounts for64.57–79.15% of the main donor's outgoing flux. A flux fraction does not measure spectral sensitivity: other channels replenish the donor,and upper-state populations/brightness also affect the spectrum.

The saved2026-10-22 mixing report already contains individual-pair removal experiments atTe=1/3/5eV. Those removals will not be repeated. The new task uses the fixed2.25/2.5/2.75eV D/E/F conditions,positive paired multipliers and adjacent-temperature comparisons within each perturbed model.

## H1 delivered

New `src/arspectwin/kinetics/mixing_perturbation.py` exposes:

```python
scale_4s_mixing_pairs(
    processes,
    four_s_state_ids=...,
    selected_up_process_ids=...,
    factor=...,
)
```

Rates already include ne; density is not multiplied again. Callers verify atomic identities,source provenance and baseline detailed balance. The interface requires four declared4s states,six complete reversible pairs,unique identities,reversed endpoints,matching groups/types and positive rates.

For each selected pair,it applies `q_forward'=alpha*q_forward` and `q_reverse'=alpha*q_reverse`. The saved ratio is therefore preserved. Transfers still remove particles from the source and add them to the target. Other process objects/values,order and metadata remain unchanged. Alpha=1 returns the original tuple after complete validation. Nonpositive/nonfinite factors,missing/mismatched pairs,duplicate selections and rate overflow/underflow are rejected. This API does not implement alpha=0 ablation or certify baseline physics.

The [actual preparation record](../../reports/m2_mixing_perturbation_preparation_20261026_v0.1.0/preparation.json) establishes:

- 355 source bindings and D/E/F content identities checked.
- A/C atomic,ne,beta and complete spectrum requests match;ne=1e16m^-3 and the original0.01/0.1 resonance-factor mapping retained.
- All six saved15x15 E matrices exactly reconstructed from139 processes. Existing saved populations satisfy `population_diagnostics`; no new population solve.
- The same six atomically identified mixing pairs occur across two policies/three temperatures; their baseline reverse/forward rates match the saved atomic gaps/weights.
- The main donor `ar-i-level-6d4b0125ffa8` connects to three pairs. Two scopes,two nonunit factors and six conditions yield24 assembled perturbation matrices. Each retains139 processes,changing12 or6 directions while preserving127 or133 other records.
- Independent longdouble transfer sums check matrix differences,with the existing1e-14 relative column-conservation limit. Roundoff bounds are numerical accounting,not new physical accuracy gates.

## H2 calculation matrix: not run

| Item | Fixed scope |
|---|---|
| Te |2.25/2.5/2.75eV;query2.5eV|
| Policies |zero_onset/clipped_table separately|
| Scope S1 |All six4s pairs|
| Scope S2 |Three donor-incident pairs,including both transfer directions|
| Factors |0.8,1,1.25;nonunit factors reciprocal|
| Baselines |Reuse six alpha=1 populations/spectra,without duplicate computation across scopes|
| Proposed new work |24 steady CR solves and24 complete same-setting spectrum forwards;zero new rate averages|
| Held fixed |Atomic data,other rates,ne,beta,totalAr density,path length,gas/instrument settings,line profiles and observation convention|

These multipliers define reproducible interventions,not fitted cross sections,source error ranges,probabilities or allowed tolerances. S1 contains S2;their effects are not independent additive contributions.

```mermaid
flowchart TD
    A[Six saved baselines: two policies x three temperatures] --> H1[H1 provenance, matrices and paired scaling: complete]
    H1 --> S1[Six pairs x0.8/1.25]
    H1 --> S2[Three donor pairs x0.8/1.25]
    S1 --> H2[H2:24 new populations/spectra, not run]
    S2 --> H2
    H2 --> V[Existing conservation, normalization, residual and forward diagnostics]
    V --> H3[H3:populations,lines,pixels and temperature ordering, not run]
```

H2 will save each matrix,population,diagnostics,29 line integrals and8192 noise-free expected detector values,with source/settings/output hashes and actual counters. Use a new version directory,leaving A/C/D/E/F untouched. No new optimization,noise draws,full-temperature-grid expansion or platform redesign. Existing numeric failures must retain failed status/last successful case rather than force a successful report.

## H3 method and acceptance

1. Compare same-Te/policy responses against alpha=1:donor population,three upper levels,29 absolute line integrals,detector expectations and the main donor→811 stepwise flux. Avoid hiding changes to811 by using it as the only normalization reference.
2. Reuse C's deterministic distances/weights,preserving fixed-brightness and analytic-profiled SSE,brightness scale and signed residuals. Retain existing treatment of scalable detector signal versus fixed dark counts;do not change the statistical model.
3. Within each scope/alpha/policy,use the correspondingly perturbed2.5eV query against2.25/2.75eV candidates. Reuse saved alpha=1 results. Perturbing only candidates while retaining an alpha=1 query tests model mismatch and must not be presented as within-model temperature separation.
4. For strictly positive populations/integrals,optionally report `[ln y(1.25)-ln y(0.8)]/[2 ln(1.25)]`. This is a finite-interval secant,not the exact alpha=1 derivative. Report raw changes for zero values;do not log zero SSE.

Observable acceptance:each of24 cases has explicit success/failure status;pairing and untouched rates are retained;existing population/forward diagnostics hold;actual sources/outputs pass independent verification;raw matrices,populations,spectra and scores are traceable. Large/small responses and changed/unchanged ordering are all valid outcomes. No significance/minimum-response/percentage threshold is added.

This tests the restricted network under defined interventions. It does not establish that real cross sections require correction,identify a unique causal mechanism,or remove34/40 stepwise coverage,externally supplied beta,unreviewed inputs and omitted ionization/recombination,heavy-particle/wall closures.

## Engineering evidence and checkpoint

Project-root prefix:`& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8`.

```text
-m pytest tests/test_mixing_perturbation.py tests/test_4s_mixing.py -q --tb=short --basetemp .pytest-mixing-perturbation-green-20261026 -o cache_dir=.pytest-demo-cache-20261024
-m ruff check src/arspectwin/kinetics/mixing_perturbation.py tests/test_mixing_perturbation.py
-m ruff format --check src/arspectwin/kinetics/mixing_perturbation.py tests/test_mixing_perturbation.py
-m mypy --follow-imports=silent --explicit-package-bases src/arspectwin/kinetics/mixing_perturbation.py
reports/m2_mixing_perturbation_preparation_20261026_v0.1.0/audit.py
```

mypy used `MYPYPATH=src`;audit used project-root `PYTHONPATH`. The initial22 new tests failed because the module was absent. Implementation plus13 existing mixing tests then passed35 tests in3.36s. Two-file Ruff/format and one-module mypy passed;audit separately passed Ruff/format after wrapping one comment. Two read-only historical filename guesses failed;actual directory listings resolved them without data changes.

Self-review covered pair identity,source/target signs,record preservation,factor boundaries and isolation from frozen code. The [in-memory mutation](../../reports/m2_mixing_perturbation_preparation_20261026_v0.1.0/mutation.json) skipped multiplication and caused the expected regression failure. Production source bytes stayed unchanged;this failure is separate from the35 normal passes.

H1 performed zero new solves,forwards or averages.24 assembled cases are not24 solved cases. H2/H3 remain pending;full suite/CI unrun,old service untouched,no new global ignore/gate or commit/push. Next:implement/run H2 into a new version and independently verify24 actual outputs. Recommended model:Sol with high reasoning.
