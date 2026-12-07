# Platform integration of D/E/F diagnostics: read-only data layer

2026-10-26. [中文](m2_saved_mechanisms.zh.md).

**G1 data access is complete. G2 page/routes and G3 actual HTTP/browser acceptance remain unimplemented. This is not a working-page delivery.**
Existing platform files are bound by historical artifacts,so this slice adds an independent reader without modifying frozen code,restarting services or taking ports.

New src/arspectwin/platform/m2_saved_mechanisms.py reuses existing Report,number,safe_path and parallel_check. Three completed D/E/F versions are registered with fixed content identities. Constructor checks completion,manifest digest,sources and outputs;details/download resolution recheck sources. Drift is rejected without bypass caches or scientific tasks.

| Interface | Behavior |
|---|---|
| SavedMechanismDiagnostics(project_root=None) | Admit three fixed versions and build views |
| metadata() | Three wavelengths,identities,figures,39files;scientific_execution_requested=False |
| line_details(wavelength_nm) | Line identity,four residual cases,six upper-state cases and scoped donor data |
| artifact(name) | Resolve registered tokens,without joining user file paths |

| Line / nm | Residual rows | Upper rows | Donor rows | Change rows |
|---|---:|---:|---:|---:|
| 811.5311 | 4 | 6 | 6 | 7 |
| 751.4652 | 4 | 6 | 0 | 0 |
| 750.3869 | 4 | 6 | 0 | 0 |

For the latter two,donor_available=False means not studied here;811's donor is not reused for other lines. Cases must be unique/complete by policy/temperature. Transition and upper-state IDs must match across layers,and the donor must feed the correct upper state. Deep copies prevent callers changing internal views. Recommended figures are D's two,E's feeding figure and F's two;the original clipped E shape figure is not recommended for display.

Project-root commands use prefix `& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8`:

```text
-m pytest tests/test_m2_saved_mechanisms.py -q --tb=short --basetemp .pytest-mechanisms-final2-20261026 -o cache_dir=.pytest-demo-cache-20261024
-m ruff check src/arspectwin/platform/m2_saved_mechanisms.py tests/test_m2_saved_mechanisms.py
-m ruff format --check src/arspectwin/platform/m2_saved_mechanisms.py tests/test_m2_saved_mechanisms.py
-m mypy --follow-imports=silent --explicit-package-bases src/arspectwin/platform/m2_saved_mechanisms.py
```

mypy uses MYPYPATH=src. Final8tests passed8.51s. Initial RED was absent module;after six tests passed,two semantic identity-mismatch tests were added. Coverage includes completed sources,unknown lines/files,source/output/manifest drift,and wrong state associations even with consistent fixture hashes. No ignores or new gates.

[Actual admission](../../reports/m2_saved_mechanisms_admission_20261026_v0.1.0/admission.json) checked352deduplicated source bindings,39registered files and all three chains. [Actual views](../../reports/m2_saved_mechanisms_admission_20261026_v0.1.0/views.json) stores reader output. These are real artifact reads,not fixtures. Two-file Ruff/format and one-module mypy pass. Zero integrals/CR/forwards/fits;no HTTP server,page,browser or old-service restart. Full suite/CI unrun,no commit/push.

Next G2 adds bilingual page/runtime extension,three-line navigation,policy/temperature details,figures and registered downloads,with explicit unstudied donor regions for751/750. Retain original Host/Origin and read-only protections/entries. G3 then verifies real pages/navigation/downloads/rejections;none is accepted in G1. Initial quota use85%motivated delivering the verified data slice first,without claiming unfinished UI. RecommendSol high reasoning.
