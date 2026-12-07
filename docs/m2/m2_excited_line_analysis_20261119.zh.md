# 激发态返回：逐谱线与上能级分析

复用多表面全基态返回及假想 5% 激发态返回的已保存结果，按照原子快照的 29 条跃迁顺序，比较两种 onset 政策下每条线的积分辐亮度和上能级绝对布居。逐线绝对变化排序，单位为 W m⁻² sr⁻¹；相对变化以该线的基线为分母。此分析不进行速率平均、布居求解或光谱正演。

| 政策 | 空气波长 / nm | 辐亮度变化 / W m⁻² sr⁻¹ | 该线相对变化 | 上能级 ID |
|---|---:|---:|---:|---|
| zero_onset | 811.5311 | 1.948218×10⁻⁴ | 5.393% | ar-i-level-3f8779a39e95 |
| zero_onset | 912.2967 | 5.528354×10⁻⁵ | 4.473% | ar-i-level-bf86116793fc |
| zero_onset | 763.5106 | 5.052753×10⁻⁵ | 4.164% | ar-i-level-295e2b16bff3 |
| clipped_table | 811.5311 | 1.403918×10⁻⁴ | 4.596% | ar-i-level-3f8779a39e95 |
| clipped_table | 912.2967 | 3.996082×10⁻⁵ | 3.730% | ar-i-level-bf86116793fc |
| clipped_table | 763.5106 | 3.665456×10⁻⁵ | 3.419% | ar-i-level-295e2b16bff3 |

完整 58 行及对应布居见 [CSV](../../reports/m2_excited_line_analysis_20261119_v0.1.0/lines.csv)。两政策下 811.5311 nm 的积分辐亮度绝对变化最大；同一上能级的多条谱线相对变化相同，符合本模型固定跃迁参数时辐亮度正比上能级绝对布居的关系。排序不是像素空间 L2 误差贡献分解，谱线重叠和仪器响应会影响像素差异。5% 返回比例是合成假设，不代表实测表面过程。

在项目根目录执行 `python -B -X utf8 -m workflows.analyze_m2_excited_lines`（使用项目虚拟环境，输出目录须不存在）。工作流核验父产物来源和哈希、状态顺序及逐线与布居比例；`pytest tests/test_m2_excited_line_analysis.py tests/test_m2_excited_return.py -q --tb=short -o cache_dir=.pytest-demo-cache-20261024` 为 6 项通过，Ruff 检查通过。未独立重算原子数据、碰撞速率或仪器响应。
