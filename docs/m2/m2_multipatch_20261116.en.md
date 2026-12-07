# Sixteen-state synthetic multi-surface comparison

[中文](m2_multipatch_20261116.zh.md) · [Multi-surface input](m2_wall_edge_patches_20261116.en.md)

The new workflow reads an explicit cylinder configuration and treats the sidewall and combined endcaps as radial and axial patches. It calls existing 16-state processes, `edge_patch_processes`, steady solver and 29-line/instrument forward. Configuration: [m2_multipatch_20261116.json](../../configs/m2_multipatch_20261116.json). Only full recycling to ground with total-nuclei closure is run; original defaults and the previous 16-state workflow remain unchanged. Parent source bindings and saved matrices are checked before writing to a new output directory.

## Conditions and comparison

Cylinder radius0.1 m, length0.2 m: sidewall $A/V=20$ m⁻¹ and combined endcaps $A/V=10$ m⁻¹. Synthetic sidewall $h=0.45,u=500$ m/s and endcap $h=0.2,u=500$ m/s, where $h$ is edge density relative to the **volume mean**. Contributions4500 and1000 s⁻¹ total5500 s⁻¹. The saved single-surface `closed_nominal` reference is6000 s⁻¹. Both use total nuclei density10²⁰ m⁻³; each onset policy is compared against its own policy reference. Prescribed electron density2×10¹⁶ m⁻³, Te2.5 eV, betas0.02/0.2. Geometry, recycling and spectral settings match; boundary assumptions and total effective loss frequency change.

| Policy | Reference ion density / m⁻³ | Multi-patch ion density / m⁻³ | Neutral-fraction L2 difference | Pixel-mean relative L2 difference |
|---|---:|---:|---:|---:|
| zero_onset | 1.761880575×10¹⁶ | 1.922020752×10¹⁶ | 6.13×10⁻¹⁷ | 1.6010×10⁻⁵ |
| clipped_table | 1.765660102×10¹⁶ | 1.926143740×10¹⁶ | 1.11×10⁻¹⁶ | 1.6044×10⁻⁵ |

Pixel relative L2 compares saved expected counts including dark counts; it is not a temperature error, experimental accuracy or independently normalized shape distance. Almost unchanged neutral fractions agree with the present ground-only ionization/return structure and cannot be generalized to excited-state recycling or other channels. Ion density relative to prescribed electron density is about0.96, not a self-consistent charge-balance solution. Ratios and speeds are synthetic, not measured or computed from a Bohm sheath.

## Execution and verification

From the project root with the prepared environment:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.build_m2_multipatch configs/m2_multipatch_20261116.json reports/m2_multipatch_20261116_v0.1.0
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_m2_multipatch.py tests/test_wall_edge_patches.py tests/test_wall_boundary.py -q --tb=short --basetemp .pytest-m2-multipatch-final-20261116 -o cache_dir=.pytest-demo-cache-20261024
```

Output must be new; failures are retained. [Manifest](../../reports/m2_multipatch_20261116_v0.1.0/manifest.json) records two population solves, two full spectral forwards and zero new rate averages.17 tests passed in5.67s;workflow/test Ruff/format and workflow mypy passed. An initial mypy import issue was corrected before generating the artifact.

Independent reading checked525 source bindings,4 output hashes,two saved pixel distances and population sums;it did not independently recompute collision coefficients or instrument propagation. Full suite,CI,web,installed environment,experiment and different return branches were not tested.
