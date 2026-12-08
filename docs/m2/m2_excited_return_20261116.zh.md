# 激发态壁面返回的合成敏感性对照

[English](m2_excited_return_20261116.en.md) · [全基态返回基线](m2_multipatch_20261116.zh.md)

目的：检验上一片“中性归一化布居几乎不变”是否依赖全部壁面返回基态。新工作流固定相同的合成圆柱、电子条件、5500 s⁻¹总壁面频率、总核密度和总回收率，仅将侧壁和端面返回分配改为95%基态、5%进入 Ar I 4s 2[3/2]*、J=2（`ar-i-level-6d4b0125ffa8`）。该比例是**假想干预**，不是物理测量、推荐值或已验证的表面过程；瞬时体积返回亦未建模壁面动力学及能量账本。基线和候选两政策分别比较，旧结果直接读取。

| 政策 | 基线离子密度 / m⁻³ | 干预离子密度 / m⁻³ | 中性归一化布居绝对L2差 | 像素期望相对L2差 |
|---|---:|---:|---:|---:|
| zero_onset | 1.922020752×10¹⁶ | 1.922015758×10¹⁶ | 3.65256×10⁻⁶ | 0.0418475 |
| clipped_table | 1.926143740×10¹⁶ | 1.926140145×10¹⁶ | 2.62142×10⁻⁶ | 0.0334980 |

像素差定义为 $\|y_{new}-y_{base}\| _ 2/\|y_{base}\| _ 2$ ，使用全部8192像素的期望计数且包含暗计数；约4.18%和3.35%不是单条谱线变化、实验误差或普遍误差界。中性布居的绝对L2数值受基态占比支配，不能仅凭该值判定激发态变化可忽略。这个条件比较表明**前一结果依赖返回支路假设**；不能据此证明真实壁面产生亚稳态，也不能宣称自洽电荷/能量平衡。

项目根目录执行，输出目录必须不存在：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.build_m2_excited_return configs/m2_excited_return_20261116.json reports/m2_excited_return_20261116_v0.1.0
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_m2_excited_return.py tests/test_m2_multipatch.py tests/test_wall_edge_patches.py -q --tb=short --basetemp .pytest-excited-return-20261116 -o cache_dir=.pytest-demo-cache-20261024
```

9测试通过/4.30秒；工作流与测试Ruff、格式及工作流mypy通过。两组新布居求解、两次光谱正演、0新速率平均。独立读取核验532来源、4输出哈希、两组保存像素距离和总密度，未独立重算碰撞平均或仪器传播。未运行真实表面动力学、实验、全库/CI/网页及其他分支或比例；旧产物和默认模型不变。结果见[manifest](../../reports/m2_excited_return_20261116_v0.1.0/manifest.json)及[数值](../../reports/m2_excited_return_20261116_v0.1.0/summary.json)。
