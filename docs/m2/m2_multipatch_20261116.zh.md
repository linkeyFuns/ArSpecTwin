# 多表面边界的16态合成对照

[English](m2_multipatch_20261116.en.md) · [多表面输入接口](m2_wall_edge_patches_20261116.zh.md)

新工作流读取显式圆柱配置，把侧壁和两个端面分别作为径向和轴向 patch，调用既有16态过程、`edge_patch_processes`、稳态求解器及29线/仪器正演。配置文件为 [m2_multipatch_20261116.json](../../configs/m2_multipatch_20261116.json)。仅运行全回收、基态返回、总核密度闭合；原15态默认与旧16态工作流保持不变。先核验父产物来源和保存矩阵，再把结果写入独立新目录。

## 条件与对照

圆柱半径0.1 m、长度0.2 m，侧壁 $A/V=20$ m⁻¹，合并端面 $A/V=10$ m⁻¹。合成侧壁 $h=0.45,u=500$ m/s，端面 $h=0.2,u=500$ m/s，其中 $h$ 是相对**体平均**离子密度的边缘比。频率分别4500和1000 s⁻¹，合计5500 s⁻¹；基准为旧单表面 `closed_nominal`、6000 s⁻¹。总核密度均10²⁰ m⁻³，两种阈值政策各自与其同政策基准比较；电子密度为外给2×10¹⁶ m⁻³，Te=2.5 eV，两个β分别0.02和0.2。几何、回收和正演参数不变，边界假设和总有效损失频率改变。

| 政策 | 基准离子密度 / m⁻³ | 多表面离子密度 / m⁻³ | 归一化中性布居L2差 | 像素期望相对L2差 |
|---|---:|---:|---:|---:|
| zero_onset | 1.761880575×10¹⁶ | 1.922020752×10¹⁶ | 6.13×10⁻¹⁷ | 1.6010×10⁻⁵ |
| clipped_table | 1.765660102×10¹⁶ | 1.926143740×10¹⁶ | 1.11×10⁻¹⁶ | 1.6044×10⁻⁵ |

像素相对L2直接比较保存的期望计数，包括暗计数；不是温度误差、实验精度或独立的形状距离。中性归一化布居几乎不变符合当前只从基态电离、全部回收到基态的简化结构；不可推广到激发态回收或其他通道。离子密度相对外给电子密度约0.96，不等于自洽电荷平衡。比例和速度是合成输入，既不是测量值，也未从Bohm鞘层计算。

## 执行与验证

项目根目录，已有环境：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.build_m2_multipatch configs/m2_multipatch_20261116.json reports/m2_multipatch_20261116_v0.1.0
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_m2_multipatch.py tests/test_wall_edge_patches.py tests/test_wall_boundary.py -q --tb=short --basetemp .pytest-m2-multipatch-final-20261116 -o cache_dir=.pytest-demo-cache-20261024
```

结果目录必须不存在；失败状态保留。[manifest](../../reports/m2_multipatch_20261116_v0.1.0/manifest.json)记录2次布居求解、2次完整光谱正演、0次新速率平均。17测试通过/5.67秒；工作流和测试Ruff/格式、工作流mypy通过。最初mypy发现导入未显式导出，已在产物生成前修正。

独立读取核对525条来源、4个输出哈希、两条保存像素距离和两组总布居；该核验没有独立重算碰撞系数或仪器传播。全库、CI、网页、安装态、实验及不同回收支路未验证。
