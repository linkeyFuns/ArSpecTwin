# Edge flux to wall processes: consistent reference density

[中文](m2_wall_edge_processes_20261116.zh.md) · [Edge-flux inputs](m2_wall_edge_flux_20261116.en.md)

`edge_wall_processes` composes `EdgeFluxInput.to_wall_patch()` with the existing `frozen_wall_processes`, using the same supplied volume-mean ion density for flux and linearized frequency. This prevents inconsistent separate reference-density entries. Edge-to-volume density ratio, normal speed, area, volume, recycling and branches remain explicit. For one patch the frozen linear frequency is `(area/volume) * edge_to_volume_ratio * outward_edge_speed_m_s`; this assumes the ratio and speed are fixed. Sheath, ion transport, electron energy and quasineutrality are not solved.

Zero reference density yields zero flux at the raw adapter but cannot define flux/density linearization, so this composition rejects it. Zero speed is allowed and yields zero process rates. Existing checks reject invalid states and branches. Multiple patches may be constructed and assembled separately; no spatial relationships are inferred.

Executed from the project root:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_wall_edge_processes.py tests/test_wall_edge_flux.py tests/test_wall_recycling.py tests/test_wall_boundary.py -q --tb=short --basetemp .pytest-wall-edge-process-final-20261116 -o cache_dir=.pytest-demo-cache-20261024
```

47 passed in5.82s, covering equivalence with the original path, density scaling, zero speed/density, invalid branch and analytic two-state equilibrium. Ruff, format check and mypy for the new module passed; an initial import-order error was fixed. Tests use synthetic inputs. The new interface is not yet connected to the production 16-state workflow; no new scientific spectra, experimental verification, full suite or CI was run. Historical models and artifacts remain intact.
