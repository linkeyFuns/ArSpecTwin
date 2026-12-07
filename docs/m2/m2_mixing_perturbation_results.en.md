# Controlled4s mixing: H2/H3 calculations and findings

2026-10-27. [中文版](m2_mixing_perturbation_results.zh.md). Follows the [H1 plan/interface](m2_mixing_perturbation.en.md). H1–H3 are now complete; pending-work statements in the earlier H1 document are historical.

## Findings

Within the included fixed network,paired changes to4s mixing affect811.5311nm substantially more than751.4652/750.3869nm. Perturbing three donor-incident pairs gives responses close to,but different from,perturbing all six. The scopes overlap and their difference is not an independent additive contribution.

AtTe=2.5eV,ne=1e16m^-3,unchanged beta/instrument,the811 line integral changes relative to its own alpha=1 baseline as follows:

| Scope | Policy | alpha=0.8 | alpha=1.25 |
|---|---|---:|---:|
| Six pairs | zero_onset |+11.9968%|−10.0378%|
| Three donor pairs | zero_onset |+11.8635%|−9.9562%|
| Six pairs | clipped_table |+10.5169%|−8.6862%|
| Three donor pairs | clipped_table |+10.4247%|−8.6302%|

In those sameTe=2.5eV comparisons,the two750/751 lines change by at most0.277% in absolute relative terms. This does not extend to other conditions/closures. Main-donor→811-upper stepwise flux increases21.46–22.38% at0.8 and decreases18.01–18.48% at1.25. Its stepwise rate was held fixed,so that flux response reflects the newly solved donor population,which still depends on the whole coupled network.

The811 finite log secant ranges from−0.4909 to−0.4244 across these fourTe=2.5 scope/policy settings. It uses the finite0.8/1.25 interval,not an exact alpha=1 derivative or cross-section uncertainty range.

Populations are fractions of totalAr,line integrals are W m^-2 sr^-1,and process fluxes are s^-1 per totalAr.The latter are not multiplied by totalAr density or brightness.Values,slopes and SSE from different observable units are not added together.

![Actual detector expectations](../../reports/m2_mixing_analysis_20261027_v0.1.0/spectra.png)

Four panels show two policies/two scopes;green/blue/orange denote0.8/1/1.25. Absolute amplitudes are retained. The650–1100nm air-wavelength window is the existing ArI red/NIR example,not a complete OES inventory. Values are8192-pixel expectations including known dark,without random noise;all24 cases have zero saturated pixels. The29-line domain retains the1148.8109nm branch outside the detector window and is not mixed with detector-domain units.

## Adjacent-temperature ordering

Each scope/alpha/policy compares its corresponding2.5eV query with its own2.25/2.75eV candidates. Saved alpha=1 baselines/C scores are reused;query and candidates share the perturbed model.

| Brightness treatment | Preference across all scenarios | Reversals against baseline |
|---|---|---:|
| Fixed |2.25eV|0|
| Analytically profiled |2.75eV|0|

Ten scenarios(two policies each containing one baseline/four interventions),two domains and two brightness modes give40 ordering records. None of32 nonbaseline orderings reverses. Both candidates differ from the true2.5 query;these preferences are not correct-identification rates or evidence of experimental separation.

For deltaSSE=SSE2.25−SSE2.75,positive values favor2.75. Profiled pixel-domain differences range152.83–348.15counts² forzero_onset and83.50–297.89counts² forclipped_table;alpha=1 values are246.0920/177.1143. Magnitudes change while signs remain. These are raw unweighted score differences,not significance/confidence levels.

![Profiled-only ordering](../../reports/m2_mixing_analysis_verification_20261027_v0.1.0/ordering-profiled.png)

The original ordering plot retains both modes;large fixed-brightness differences compress profiled curves near zero. This separately saved view shows profiled results only. Original plots,data and code remain unchanged.

## Executed scope and outputs

| Stage | Actual work | Outputs |
|---|---|---|
| H2 |6 reused baselines;24CR/24full forwards;zero new averages/random noise/physical fits/brightness fits|78outputs+manifest;67.6205s|
| H3 |Saved-only;zero solves/forwards/averages;40analytic brightness projections|1080responses,540secants,80scores,40orderings;12outputs+manifest;7.0682s|

The [H2 bundle](../../reports/m2_mixing_perturbation_20261027_v0.1.0/mixing-perturbation.manifest.json) has per-case state,139-process CSV and NPZ files. Each NPZ contains a15x15 matrix,15 populations,29 line integrals,280001 source samples and8192 expected detector values. `baselines.npz/json` retain the reused data. Per-case checkpoints and honest attempt/completion counters retain successful work on failure;existing directories/cases cannot be overwritten.

The [H3 bundle](../../reports/m2_mixing_analysis_20261027_v0.1.0/mixing-analysis.manifest.json) includes:

- `responses.csv`:45observables(15populations,29lines,one donor flux)x24interventions,with baseline/raw/delta/fractional values.
- `finite-secants.csv`:12scope/policy/temperature combinations x45observables;zero values use raw changes rather than logs.
- `scores.csv`:unweighted fixed/profiled SSE,relativeL2 and brightness scale;dark is never scaled.
- `ordering.csv`:two original scores,linear deltaSSE and preference.
- `residuals.npz`:40x29 line residuals,40x8192 pixel residuals and scenario keys;sign convention `query-dark-a*(candidate-dark)`.
- Observable identities,original bilingual summaries and spectra/ordering PNG/SVG.

Only two workflows and two test files were added.`build_m2_mixing_perturbation.py` orchestrates computation/checkpoints;`analyze_m2_mixing_perturbation.py` handles saved analysis.Physics kernels,H1 and frozen A/C/D/E/F/G sources remain unchanged.New H2/H3 results are not yet integrated into the existing UI.

## Verification and limits

All commands ran at project root with prefix `& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8`:

```text
-m pytest tests/test_mixing_perturbation_workflow.py -q --tb=short --basetemp .pytest-mixing-workflow-final4-20261027 -o cache_dir=.pytest-demo-cache-20261024
-m pytest tests/test_mixing_perturbation_analysis.py tests/test_deterministic_spectrum_distance.py -q --tb=short --basetemp .pytest-mixing-analysis-final-20261027 -o cache_dir=.pytest-demo-cache-20261024
-m workflows.build_m2_mixing_perturbation reports/m2_mixing_perturbation_20261027_v0.1.0
-m workflows.analyze_m2_mixing_perturbation reports/m2_mixing_analysis_20261027_v0.1.0
reports/m2_mixing_perturbation_verification_20261027_v0.1.0/verify.py
reports/m2_mixing_analysis_verification_20261027_v0.1.0/verify.py
```

Final test groups:11passed/5.95s and23passed/5.18s(the latter9new+14existing distance tests).Initial missing-entry RED and fixture Path/FileExistsError assumptions were corrected.Self-review caught inherited H1 “not solved” flags;H2 now updates flags after actual solve/forward,with success/failure tests.Last analysis edit only split a long string;behavior tests were not repeated.

Four new code files pass Ruff/format;two workflows pass mypy with existing `MYPYPATH=src`/`--follow-imports=silent --explicit-package-bases`.Both independent scripts pass Ruff/format.Initial line lengths/NumPy keyword typing were fixed without ignores/relaxed gates.H1 tests were carried by matching hashes,not rerun.

[H2 independent checks](../../reports/m2_mixing_perturbation_verification_20261027_v0.1.0/verification.json) verify359sources,78outputs,3336process records,696analytic line integrals and exact six-baseline reuse.Longdouble transfers/line formulas independently check matrices,populations,normalization/conservation/residuals,source totals and forward diagnostics,without new solves/forwards.Max residual~8.08e-24,column-conservation~7.76e-17,line-formula relative roundoff~4.80e-16 are numerical consistency,not physical accuracy.

The first H2 verifier used an object-only JSON reader for the baseline list.Its [error record](../../reports/m2_mixing_perturbation_verification_20261027_v0.1.0/initial-verifier-error.json) is retained;correct list loading passed without recomputation/output changes.

[H3 independent checks](../../reports/m2_mixing_analysis_verification_20261027_v0.1.0/verification.json) verify12outputs/454binding records and all1080responses,540secants,80scores/residual arrays and40orderings.Longdouble projections use actual H2 same-scenario query/candidate arrays,without production distance/secant helpers.Max absolute SSE difference~1.63e-9 is within signal-energy roundoff bounds.All16 alpha=1 scores exactly match C.In-memory omission of the solve counter and the secant denominator2 each caused expected failing tests;production bytes unchanged,mutant failures separate from normal passes.

Spectrum,original ordering and separate profiled plots were visually inspected.Full suite/CI,independent detector-kernel replay and new UI browser checks were not run.No new gates/commit/push/publication or service changes.The34/40 stepwise coverage,external beta,unreviewed inputs and omitted ionization/recombination/heavy-particle/wall closures remain.This finite model intervention does not establish real cross-section corrections or a unique physical cause.

## Progress and next recommendation

H1–H3 complete the chain from saved budgets to controlled rate changes,new steady populations/spectra and quantitative temperature-score comparisons.

Next proposal:integrate the saved perturbation spectra/profiled-ordering view into the existing read-only mechanism UI,reusing provenance checks with no new science.That integration was not performed here.Recommended model:Sol with high reasoning.
