# Multiple surface edge assumptions and wall processes

[中文](m2_wall_edge_patches_20261116.zh.md) · [Single-patch interface](m2_wall_edge_processes_20261116.en.md)

`edge_patch_processes` sends each `EdgeFluxInput` surface's edge-to-volume-mean density ratio, outward normal speed, area and recycling branches to the existing `frozen_wall_processes`. All patches must have exactly the same volume-mean ion reference density; an empty list, duplicate IDs and inconsistent reference densities are rejected. All inputs remain explicit: there are no default geometry, Bohm speed or density ratios. Original returned/nonreturned bookkeeping prevents counting total ion loss twice.

The frozen single-patch frequency is $A_jh_j u_j/V$ and the total is $\nu_w=\sum_j A_jh_j u_j/V$, with each $h_j$ referring to the same volume mean. The ratio and speed are frozen assumptions, not a spatial distribution or resolved sheath. Actual surface areas, density ratios, speeds, recycling branches and reference density require independent sourcing and applicability assessment.

Synthetic analytic fixture: a cylinder of radius0.1 m and length0.2 m, with both endcaps combined in one axial patch. Sidewall uses $h=0.4,u=500$ m/s; endcaps $h=0.2,u=250$ m/s; both return completely to ground. Contributions are4000 and500 s⁻¹, totaling4500 s⁻¹. A two-state system with ionization rate2 s⁻¹ and total nuclei density4502 m⁻³ has steady populations4500 ground and2 ions per m³. These are test assumptions, not device recommendations.

From the project root:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_wall_edge_patches.py tests/test_wall_edge_processes.py tests/test_wall_recycling.py -q --tb=short --basetemp .pytest-wall-edge-patches-20261116 -o cache_dir=.pytest-demo-cache-20261024
```

23 tests passed in2.28s; Ruff/format for the two new files and mypy for the implementation passed. Coverage includes area weighting, analytic two-state equilibrium, zero speed, duplicate and empty patches and density mismatch. The multi-patch configuration is not yet connected to the production16-state workflow; no new scientific spectra, experiment, full suite or CI was run. Historical results and defaults remain unchanged.
