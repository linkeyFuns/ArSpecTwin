# SourcedTe2/4eV rate bundle: T2 delivery

2026-10-22. [中文](m2_temperature_rate_bundle.zh.md).
[Plan](../../tasks/plan.en.md) · [Tasks](../../tasks/todo.en.md).

## Delivered scope

The exact-temperature/onset Maxwellian coefficient bundle is implemented.
One formal run takes5.613311s:160 new integrals plus28 exact saved ground
coefficients,forming188 paired-rate records. No newCR population or spectrum is
included;the432 new populations and1080 merged library remainT3 work.

| Family | Source/treatment | Records | New integrals |
|---|---|---:|---:|
| Ground | Frozen Puech fine coefficients,14 at eachTe | 28 | 0 |
| Stepwise | 34 supported NGFSRDW4s-to4p processes,twoTe,two onsets | 136 | 136 |
| Mixing | Six NGFSRDW4s pairs,twoTe,two onsets | 24 | 24 |
| Total | Each record contains forward and reverse coefficients | 188 | 160 |

Ground rows are shared across onset selections,not duplicated into56 records.
Reverse derivation is not another cross-section integral. All k have unitsm3/s;
no density multiplication occurs untilCR assembly.

## Physics and provenance

The existing integrator evaluates

\[
k_{ij}(T_e)=\int_{E_{\rm th}}^{E_{\max}}\sigma_{ij}(E)
\sqrt{2eE/m_e}P_M(E;T_e)dE,\quad
k_{ji}=k_{ij}(g_i/g_j)\exp[(E_j-E_i)/T_e].
\]

Te is ineV,E is electron energy,not mean energy orE/N. Detailed balance uses
NIST atomic gaps,not nominal thresholds as exact gaps. Inverse coefficients
are Maxwellian-derived,not independently measured.

Read the saved4001-point fine results from the
[ground reference](../../reports/m2_electron_reference_20261021_v0.1.0/reference-rates.json)
at exactTe. No reintegration,nearest-temperature substitution or interpolation.
The28 original diagnostic dictionaries are retained exactly as well;their
2001/4001 comparison remains numerical information.

New integrals retain the [stepwise manifest](../../data/manifests/ar_i_ngfsrdw_stage157_v0.1.0.yaml)
and [mixing manifest](../../data/manifests/ar_i_4s_mixing_stage158_v0.1.0.yaml).
Both manifests,seven raw exports and the atomic file must match the frozen
baseline's byte bindings,not merely filenames or snapshot IDs. Process IDs,
state endpoints,gaps,thresholds and raw SHA values remain traceable.

Stepwise coverage stays34/40:five exports lack onset coverage and one pair is
unlisted. Neither zero filling nor extrapolation is allowed. All six mixing
pairs remain;the conflicting5eV1s3-to1s2 rows use explicit keep_first while
raw bytes and default reject parsing remain unchanged.
`zero_onset` inserts zero at threshold before connecting to the first higher
sample;`clipped_table` keeps the original right-hand interpolant above threshold.
Neither assumption corrects or validates source physics. Review remains
unreviewed,defaults unpromoted,and commercial/redistribution rights ungranted.

## Actual numbers

Maximum quadrature estimate/k is3.750509e-14;maximum uncovered Maxwellian
probability is4.218541e-43. These are numerical diagnostics,not physical accuracy
or a bound on missing rate contribution. Independent direct-exponential reverse
checks agree with the existing log-domain implementation to8.437695e-15 relative.

Largest forward-rate onset contrasts:

| Te/eV | Family/pair | zero_onset/m3s^-1 | clipped_table/m3s^-1 | clipped/zero-1 |
|---:|---|---:|---:|---:|
| 2 | Stepwise1s2-to2p2 | 2.324430e-13 | 5.008821e-13 | 115.486% |
| 2 | Mixing1s5-to1s4 | 7.123131e-13 | 1.249320e-12 | 75.389% |
| 4 | Stepwise1s2-to2p2 | 3.204347e-13 | 4.708543e-13 | 46.942% |
| 4 | Mixing1s5-to1s4 | 3.442114e-13 | 5.467746e-13 | 58.849% |

These are coefficient sensitivities to handling assumptions,not population,
line-ratio changes or physical error bounds. Preserve both arms intoT3 rather
than infer the final spectral effect from k alone.

## Interfaces and rejection paths

New numerical module:`src/arspectwin/kinetics/temperature_rate_bundle.py`.

- `PairedRate`:frozen typed family,Te,onset,state IDs,weights,gap and forward/reversek.
- `reuse_ground_rates`:exact saved fineTe selection with units/model/coverage checks;
  does not certify provenance of bare dictionaries.
- `average_excited_rate`:checks complete mapping,uses the frozen integrator and
  derives the inverse.
- `select_rate_records`:validates14/34/6 inventories,uniqueness,gaps/weights,
  origins and detailed balance;returns the existing assembly input types.

`workflows/build_m2_temperature_rates.py` owns actual source verification,
artifact writing and reading. Numerical code does not import workflows. Frozen
integrators,assemblers,results and default entries are unchanged.

Formal command,actually run at project root with exit0:

```powershell
.\.venv\Scripts\python.exe -B -X utf8 -m workflows.build_m2_temperature_rates reports/m2_temperature_rates_20261022_v0.1.0
```

Consumer example:

```python
from pathlib import Path
from workflows.build_m2_temperature_rates import load_selection

selection = load_selection(
    Path("reports/m2_temperature_rates_20261022_v0.1.0"),
    Path("reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml"),
    electron_temperature_eV=2.0,
    onset_policy="zero_onset",
)
# selection.ground / selection.stepwise / selection.mixing:14 /34 /6.
# Coefficients in m3/s,not ne*k or populations.
```

All four formalTe/onset selections were read successfully without reintegration.
Wrong units,missing/duplicate rows,absentTe,inconsistent reverse rates or weights,
mixed onsets,changed sources and output tampering are rejected. Outputs must
use new directories,not existing paths or children of frozen artifacts.
`inspect` verifies bytes/inventory;`load_selection` also checks numerical
contracts and exact original fine ground values.

Bare numerical functions do not grant source review. Use the artifact loader
for sourced results. Hashes establish consistency,not external signatures.

## Artifacts and verification

`reports/m2_temperature_rates_20261022_v0.1.0` contains eight outputs plus a
manifest,with117 source bindings:

- `rates.json`:188 paired records,28 original ground diagnostics,160 new diagnostics and process sources.
- `rate-coefficients.csv`,`rate-diagnostics.csv`:readable coefficients and integration checks.
- `coverage.csv`:46 candidate pairs;`source-conflicts.json`:duplicate choice evidence.
- `request.snapshot.json`,bilingual result indexes and`temperature-rates.manifest.json`.

All commands run from project root. Full commands/exit summaries are retained
in the [execution receipt](../../reports/m2_temperature_rates_evidence_20261022_v0.1.0/execution-receipt.json).
31 new tests were observed failing before implementation
and passed incrementally,including an independent finite-linear-cross-section
closed form. The final142 related tests pass in36.37s. Four-file Ruff/format and
two-source strictmypy pass;projectmypy passes312 source files. Five-axis review
includes an actual inverted unit-check mutation,caught by a failing test,then
restored before the successful related run.

Project-wide Ruff records863 diagnostics with none in the four new Python files.
Old-directory access warnings limit scan completeness,so no whole-project lint
pass is claimed. Whether every diagnostic is historical has not been individually
attributed;no unrelated files or exclusion rules are changed. Whole-project
pytest remains running at this delivery checkpoint,with failures observed in M1
branch ablation,demo portal,evaluation protocol and other tests. Final counts,
coverage and complete failure details are not yet available. A read-only check
of the original M1 branch-ablation artifact independently reproduces
`ValueError: learning report mismatch` in`m1_ridge.validate_m1_ridge`;old reports
are not rewritten and other failures are not assumed to share that cause.
The running command session is86105;read its eventual result rather than start
another whole-suite run. The142-test pass does not replace full-suite acceptance.
Packaging/CI are unverified;overallT5/checkpointD remain incomplete.

The related-test command actually executed was:

```powershell
.\.venv\Scripts\python.exe -B -X utf8 -m pytest tests/test_temperature_rate_bundle.py tests/test_temperature_rates_workflow.py tests/test_electron_rate_average.py tests/test_ngfsrdw_stepwise.py tests/test_stepwise_4s4p.py tests/test_maxwellian_network.py tests/test_4s_mixing.py -q --tb=short --basetemp .pytest-stage161-final-20261022
```

The five-axis review was performed by the implementer,not an independent agent:
correctness uses independent integration/balance checks and rejection cases;
the numerical core does not depend on workflows;security checks source bytes,
no-link paths and exclusive outputs;performance limits new integrals to160;
readability separates coefficient logic from artifact orchestration. All336
protected historical hashes remain unchanged. Source review status and quality
gates are unchanged;no commit/push was performed.

## Progress and next step

T1 andT2 are delivered;T3's432 newCR populations andT4's adjacent-temperature
analysis have not run. Next assemble15 states/139 processes from this bundle,
derive29 line areas,and merge648 saved points exactly. Physical omissions and
small-beta limitations remain;delivering coefficients does not complete the
physical simulation platform.
