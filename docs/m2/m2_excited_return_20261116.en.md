# Synthetic sensitivity to excited-state wall return

[中文](m2_excited_return_20261116.zh.md) · [Ground-return baseline](m2_multipatch_20261116.en.md)

This comparison asks whether the preceding nearly unchanged normalized neutral population depends on all wall returns entering ground. The new workflow retains the same synthetic cylinder, electron conditions, total wall frequency5500 s⁻¹, total nuclei density and full return, changing both radial and axial returns to95% ground and5% Ar I 4s 2[3/2]*, J=2 (`ar-i-level-6d4b0125ffa8`). This fraction is a **hypothetical intervention**, not a measurement, recommendation or validated surface process; instantaneous volume return also omits wall dynamics and energy accounting. Each onset policy is compared with its own saved baseline.

| Policy | Baseline ion density / m⁻³ | Intervention ion density / m⁻³ | Absolute L2 neutral-fraction difference | Relative L2 pixel-mean difference |
|---|---:|---:|---:|---:|
| zero_onset | 1.922020752×10¹⁶ | 1.922015758×10¹⁶ | 3.65256×10⁻⁶ | 0.0418475 |
| clipped_table | 1.926143740×10¹⁶ | 1.926140145×10¹⁶ | 2.62142×10⁻⁶ | 0.0334980 |

Pixel difference is $\|y_{new}-y_{base}\| _ 2/\|y_{base}\| _ 2$, over8192 expected-count pixels including dark counts. About4.18% and3.35% are not a single-line change, experimental error or general uncertainty bound. Ground population dominates the absolute neutral-fraction L2, so this value alone does not show whether excited states changed materially. The earlier near-invariance depends on the assumed return branches; this does not prove actual metastable wall production or self-consistent charge/energy balance.

Project root, fresh output directory:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.build_m2_excited_return configs/m2_excited_return_20261116.json reports/m2_excited_return_20261116_v0.1.0
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_m2_excited_return.py tests/test_m2_multipatch.py tests/test_wall_edge_patches.py -q --tb=short --basetemp .pytest-excited-return-20261116 -o cache_dir=.pytest-demo-cache-20261024
```

9 tests passed in4.30s;workflow/test Ruff/format and workflow mypy passed. Two new population solves, two spectrum forwards, zero new rate averages. Independent reading checked532 sources,4 output hashes,two saved pixel distances and density sums, without independent recomputation of collision averages or instrument propagation. Real wall dynamics, experiment, full suite/CI/web and other fractions or branches not tested. Old outputs and defaults remain unchanged. See [manifest](../../reports/m2_excited_return_20261116_v0.1.0/manifest.json) and [numbers](../../reports/m2_excited_return_20261116_v0.1.0/summary.json).
