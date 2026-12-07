# Sixteen-state edge parameters and saved-case comparison

[中文](m2_edge_boundary_comparison_20261116.zh.md) · [Edge-flux inputs](m2_wall_edge_flux_20261116.en.md)

The new `workflows.compare_m2_edge_boundary_v4` converts an explicit edge-to-volume density ratio and normal speed into wall flux, validates the original `BoundaryCase`, and invokes the existing 16-state boundary solver. Original recycling, closure and reference-density contracts remain in effect; this independent comparison does not modify the old workflow or default model.

Synthetic inputs use ratio0.4, normal/slow speeds500/250 m/s and reference volume-mean ion density10¹⁶ m⁻³, reproducing saved fluxes2×10¹⁸/1×10¹⁸ m⁻²s⁻¹. Two policies × three cases yield six comparisons. New matrices and populations are elementwise identical to the saved counterparts. This demonstrates conversion equivalence, not physical calibration, transport validation or a new spectrum. Electron density remains prescribed; ratio and speed were not inferred for a specific discharge.

From the project root, with a new output directory:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.compare_m2_edge_boundary_v4 reports/m2_edge_boundary_comparison_20261116_v0.1.3 --ratio 0.4 --nominal-speed 500 --slow-speed 250
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_m2_edge_boundary.py tests/test_wall_edge_processes.py tests/test_wall_edge_flux.py tests/test_wall_boundary.py -q --tb=short --basetemp .pytest-edge-boundary-v4-20261116 -o cache_dir=.pytest-demo-cache-20261024
```

37 tests passed in6.33s;workflow/test Ruff and format,workflow mypy passed. Final [result](../../reports/m2_edge_boundary_comparison_20261116_v0.1.3/edge-comparison.json) digest and523 sources were rechecked; that check reads saved comparison results, not a separate matrix solve. Final artifact:6 population solves,zero rate averages or spectral forwards.

During development v0.1.0 was generated before discovering a type-import issue;v0.1.1 was generated after a combined command failed to stop on a Ruff import-order error. v0.1.2 passed static checks but self-review found `model_copy` skipped the original positive-flux validation. These artifacts and corresponding source versions remain, but are not final entry points. v0.1.3 passed static checks before generation and uses `BoundaryCase.model_validate` to preserve the original contract. Each of four versions performed six solves:24 total,zero averages or spectral forwards. Full suite,CI,web,experiment and new spectra were not run.
