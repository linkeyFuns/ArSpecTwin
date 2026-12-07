# Saved M2 inversion and parameter-diagnostic page

[中文](m2_saved_inversion.zh.md) · [Saved spectral comparison](m2_saved_comparison.en.md)

This entry presents existing refinement,local-profile and known-beta control results.No optimizer,
CR,rate averaging or noise sampling is run.Temperature ranking and ne/beta recoverability are
explained separately;lower SSE is not treated as proof of uniqueness.

## Start and access

Project root,new final session directory:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.serve_m2_inversion_platform reports/m2_archive_compatibility_20261024_v0.1.0 reports/my_new_inversion_session
```

Hub:`http://127.0.0.1:8770/`;page:`/inversion/index.zh.html` or `/inversion/index.en.html`.
M2simulation and five-temperature comparison remain available;home correctly labels nine entries.
Current session:`reports/m2_inversion_platform_check_20261025_v0.1.0`.The prior comparison session
was identified and checked idle before normal authenticated stop.Exit0,stopped/threeportsfree
confirmed before replacement.No unfamiliar-port adoption or forced active-task termination.

## Interpretation

The ranking table aggregates80saved cases,four20case groups.Grid→refined top-Te matches:
mean joint19→20,mean single19→20,noisy joint19→20,noisy single17→19.These are model-specific
synthetic descriptions,not experimental accuracy.Te remains on1/2/3/4/5eV.Noisy selections:
31/40onparameterbounds.Ranking improvement does not establish recovery of all parameters.

Profiles use8representative heldout-10/18groups,fixing previously observation-selected Te rather
than truth.Other coordinates are refitted at each node with free brightness.Raw weighted SSE
is not probability,confidence or error rate.Finite local starts do not guarantee a global profile
minimum or confidence interval.Density compensation is plotted as `log10(ne / 10^16 m^-3)`;
other coordinates are logarithmic escape factors.

Known-beta control uses synthetic truth as an ideal control with the original observations,
selectedTe,density nodes and policy set,not blind retrieval.EachdeltaSSE subtracts its own sampled
minimum;column scales differ.Compare numerical spans,not visual widths.Noisy joint heldout-18
span0.394342→9573.278 versus heldout-10only0.000212349→0.0310271 does not universally resolve
weak density information.Noisy single heldout-10retains selected5eV versus true1eV,explicitly noted.

## Sources and downloads

- `m2_continuous_refinement_20261023_v0.1.0`:rankings,attempt states,per-Te scores,refinement figure.
- `m2_parameter_profiles_20261024_v0.1.0`:rawSSE,compensation,gridbaselines,truthmarkers.
- `m2_fixed_beta_control_20261024_v0.1.0`:node comparisons,rawspans,lineardeltaSSE figures.

Three registered contentSHAs,all bound sources/outputs are checked;298merged source bindings.
Seven original figures/39allowlisted downloads(CSV,PNG/SVG,reports,requests,manifests).No arbitrary
paths.Frozen sources/results/oldentries intact;display aggregation counts saved CSV only.
Recheck on reads;drift409,badorigin403,readonly writes405.Existing simulation POST gates inherited.

## Validation

Project-root prefix:`.venv-engineering-20261023/Scripts/python.exe -B -X utf8`:

```text
-m pytest tests/test_m2_saved_inversion.py tests/test_m2_saved_comparison.py tests/test_m2_parallel_runtime.py tests/test_m2_platform.py -q --tb=short --basetemp .pytest-m2-inversion-final2-20261025 -o cache_dir=.pytest-demo-cache-20261024
-m ruff check src/arspectwin/platform/m2_saved_inversion.py src/arspectwin/platform/m2_inversion_assets.py src/arspectwin/platform/m2_inversion_runtime.py workflows/serve_m2_inversion_platform.py tests/test_m2_saved_inversion.py
-m ruff format --check src/arspectwin/platform/m2_saved_inversion.py src/arspectwin/platform/m2_inversion_assets.py src/arspectwin/platform/m2_inversion_runtime.py workflows/serve_m2_inversion_platform.py tests/test_m2_saved_inversion.py
-m mypy src/arspectwin/platform/m2_saved_inversion.py src/arspectwin/platform/m2_inversion_assets.py src/arspectwin/platform/m2_inversion_runtime.py workflows/serve_m2_inversion_platform.py
```

26tests pass29.86s;Ruff/format5files,mypy4modules pass.Tests cover saved counts/bounds,initial
identity,CSV/figure/manifest drift,allowlisted downloads,bilingualHTTP/405,and prior spectral,
parallel-check and M2gate regressions.
[Admission](../../reports/m2_inversion_platform_evidence_20261025_v0.1.0/admission.json) ·
[Old-session normal shutdown](../../reports/m2_inversion_platform_evidence_20261025_v0.1.0/previous_shutdown.json).
Use evidence/progress records for realHTTP/browser/final state.No fullsuite,CI,installation or newscience.

Real checks complete:home/script/bilingualdiagnostics/priorcomparison200,correct nine-entry label.
Three representativePNG/threeCSV byte-identical;three original manifests and those six files
unchanged.Write405,unregistered409,badorigin403,jobs0→0.Four implementation session bindings
independently checked.First hidden-browser view failed to attach with empty tab inventory;
visible view recovered.Bilingual navigation,80cases/31of40noisy onbounds,rawSSE/idealbeta notes
and all7complete images confirmed.No code/data changes for browser recovery.
[HTTP](../../reports/m2_inversion_platform_evidence_20261025_v0.1.0/http.json) ·
[Browser](../../reports/m2_inversion_platform_evidence_20261025_v0.1.0/browser.json) ·
[Cross-stage case identity](../../reports/m2_inversion_platform_evidence_20261025_v0.1.0/case_identity.json).

Session retained for viewing;already verified stop flow not repeated.Check ownership/idle before
normal shutdown for future replacement.Next:connect saved M2simulation observations to existing
multi-exposure retrieval,checking instrument/coordinates/exposure/noise fields first.Reuse a saved
task for validation,no new model training/statistical gate.

![Chinese diagnostic page](../../reports/m2_inversion_platform_evidence_20261025_v0.1.0/inversion.zh.png)
