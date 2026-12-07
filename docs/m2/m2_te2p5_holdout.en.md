# Deterministic Te = 2.5 eV holdout against the five-node library

2026-10-26. B1–B3 completed. [中文](m2_te2p5_holdout.zh.md).

This study asks which saved 1/2/3/4/5 eV candidate is closest to the saved 2.5 eV expectation,
at fixed density, escape factors and instrument, and whether allowing one brightness scale
changes that ranking. All inputs are saved artifacts. No rate averaging, CR solve or spectrum
propagation was repeated.

## Conditions and provenance

| Item | Setting |
|---|---|
| Query | Successful direct Te2.5 forward v0.1.1, both onset policies |
| Candidates | Ten exactly matched rows from the original 1080-case pixel library |
| Fixed parameters | ne = 10^16 m^-3, beta1s4 = 0.01, beta1s2 = 0.1 |
| Policy grouping | Separate zero_onset and clipped_table rankings |
| Instrument | Air wavelengths 650–1100 nm, 8192 pixels, exposure 0.1 s |
| Known dark | 0.2 counts/s × 0.1 s = 0.020000000000000004 counts/pixel |
| Line domain | All 29 branch radiances, including branches outside the detector range |
| Pixel domain | All 8192 pre-ADC expected counts, no noise or variance weights |

Both manifests must be completed with valid content digests, declared output hashes and source
bindings. Existing `require_matching_spectrum_contract` is reused, with an additional exact
exposure requirement. Pixel axes, branch ordering and candidate labels must match exactly.
Candidate pixels reuse saved source rates multiplied by the saved exposure plus dark; this is
unit conversion of an existing linear response, not new instrument propagation.

Existing multiexposure retrieval includes observation variance and saturation constraints; the
older brightness distance also uses variance and headroom. Those interfaces do not represent
this unweighted deterministic projection, so a small new analytic function was added without
changing the original APIs.

## Metrics

For query q, candidate c and known dark d, use y = q-d and x = c-d. In the line domain d = 0.

\[
SSE_{fixed}=\sum_i(y_i-x_i)^2,\quad
a=\max\left(0,\frac{\sum_i x_i y_i}{\sum_i x_i^2}\right),\quad
SSE_{profiled}=\sum_i(y_i-a x_i)^2.
\]

Relative L2 is \(\sqrt{SSE/\sum_i y_i^2}\). Reconstructed pixel means are d+a(c-d), so dark is
never scaled. Zero query/candidate signals have undefined relative distances/projections and
are rejected, as are invalid shapes, nonfinite values, negative signals and overflow.

Raw line SSE has units (W m^-2 sr^-1)^2; pixel SSE has units counts^2. They are not pooled.
Both modes use the same query-signal normalization, without candidate-dependent denominators.
These scores are not chi-square, probabilities or error rates. The nuisance scale relaxes only
the common amplitude constraint; no density, beta or argon-column parameter is updated.

## Results

| Policy | Fixed first Te | Fixed pixel relative L2 | Profiled first Te | Scale a | Profiled pixel relative L2 |
|---|---:|---:|---:|---:|---:|
| zero_onset | 2 eV | 0.775435889 | 3 eV | 0.351581116 | 0.079839723 |
| clipped_table | 2 eV | 0.773788726 | 3 eV | 0.353369005 | 0.088336078 |

The 29-line domain gives the same first-node change, with profiled relative L2 values
0.079811146 and 0.088327657. At this fixed condition, absolute amplitude favors 2 eV; scaling
the 3 eV candidate down makes its shape closer. This does not establish 3 eV as the query
temperature: the query is 2.5 eV, which is absent from this library.

The profiled 2 eV candidates are also close, ranking second with relative L2 values 0.085203723
and 0.092565253. The first-place result is not a unique or statistically significant temperature
estimate. No noise repetitions, confidence intervals or free ne/beta searches are included.
The 8.0%/8.8% values are global signal-L2 residuals, not maximum per-pixel or experimental errors.

![Fixed and profiled distances](../../reports/m2_te2p5_holdout_20261026_v0.1.0/distances.png)

Each point is a saved discrete candidate. Connecting segments are visual guides, not a
continuous-temperature model. Top: all branches; bottom: detector pixels; policies remain
separate. The vertical axes are logarithmic.

![Saved query, nearest candidates and residuals](../../reports/m2_te2p5_holdout_20261026_v0.1.0/spectra-residuals.png)

Black is the saved Te2.5 query, blue the fixed-amplitude 2 eV candidate and orange the profiled
3 eV candidate. Shared residual axes are dominated by the larger fixed-amplitude mismatch;
the orange curve near zero does not mean its residual is exactly zero.

## Implementation and verification

New pure function: `src/arspectwin/identifiability/deterministic_spectrum_distance.py`.
New workflow: `workflows/build_m2_te2p5_holdout.py`.
[Artifact manifest](../../reports/m2_te2p5_holdout_20261026_v0.1.0/holdout.manifest.json) registers
40 raw score rows, saved query/candidate arrays, eight ranking summaries, two PNG/SVG figures
and bilingual results.

Commands ran from the project root using `.venv-engineering-20261023/Scripts/python.exe`:

```powershell
python -B -X utf8 -m pytest tests/test_deterministic_spectrum_distance.py tests/test_te2p5_holdout.py -q --tb=short --basetemp .pytest-te2p5-holdout-final-20261026 -o cache_dir=.pytest-demo-cache-20261024
python -B -X utf8 -m workflows.build_m2_te2p5_holdout reports/m2_te2p5_holdout_20261026_v0.1.0
python -B -X utf8 reports/m2_te2p5_holdout_check_20261026_v0.1.0/verify.py
$env:MYPYPATH='src'
python -B -X utf8 -m mypy --follow-imports=silent src/arspectwin/identifiability/deterministic_spectrum_distance.py workflows/build_m2_te2p5_holdout.py
```

- 17 tests passed in 19.01 s: identity, pure brightness, unscaled dark, orthogonal shapes, zero/
  invalid signals, exposure/contract/labels/coverage errors, parent-output drift and incomplete artifacts.
- Four-file Ruff/format and two-source mypy checks passed. Three initial long prose lines were
  corrected without exemptions.
- Formal analysis took 4.057 s: 20 analytic brightness projections, 40 scores and eight rankings;
  zero new rate averages, CR solves, full forwards, noise frames or physical parameter optimizations.
- [Independent verification](../../reports/m2_te2p5_holdout_check_20261026_v0.1.0/verification.json)
  recalculates all scores/rankings with longdouble algebra. Saved query/candidate arrays match
  their original inputs; 255 source and nine output hashes pass. The algebra check uses
  rtol = 1e-12, atol = 0 for implementation consistency, not a research-success threshold.
- Both PNGs were visually inspected. No independent rate/physics replay, full suite, CI,
  installation or browser verification, and no commit/push.

The original keep_first rule, 34/40 stepwise coverage, unreviewed sources, imposed betas and
closure gaps remain. This is one deterministic holdout under a conditional model. A subsequent
proposal may cover direct additional nodes between 2 and 3 eV or display these results in the
existing read-only page. No library expansion, interpolation or new science was started here.
