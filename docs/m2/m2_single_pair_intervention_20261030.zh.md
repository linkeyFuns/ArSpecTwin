# 联合工况下一对4s混合的受控干预

2026-10-30 · [English](m2_single_pair_intervention_20261030.en.md)

本片承接[过程收支分解](m2_balance_changes_20261030.zh.md)，检验其中绝对通量变化最大的低能4s J=2↔J=1混合对。该路径干预能明显改变本政策内光谱，但本次范围内没有消除跨政策谱形差异。

## 问题、条件与计算

固定Tₑ=2.5 eV、nₑ=2×10¹⁶ m⁻³、β=(0.02,0.2)，沿用15状态、139过程、29光学支路及同一仪器请求。两个状态稳定ID分别为`ar-i-level-6d4b0125ffa8`、`ar-i-level-f4ac4537279e`。仅将两者之间的正、逆混合频率同时乘α=0.8或1.25，其他137过程频率逐字节保持。两方向共同倍率保留原正逆比；原详细平衡关系的物理适用性仍依赖原始速率模型。

倍率是正值有限干预，不是截面误差估计。α=1的两政策联合基线由已完成产物复用；新增两政策×两倍率，共4CR、4完整正演、0速率平均/随机噪声/物理拟合。相同α的两政策互相比，未混用干预查询与未干预候选。已有H2研究使用不同密度/β及三对或六对范围，不能当本片单对工况复用。

新工作流[build_m2_single_pair_intervention.py](../../workflows/build_m2_single_pair_intervention.py)复用现有`scale_4s_mixing_pairs`和`execute_case`，没有另建求解器或重复实现谱线/仪器内核。每例保存状态、过程表和NPZ，记录尝试/成功计数；失败保留已完成子例，已有输出目录拒绝覆盖。

## 结果

以下变化相对于各政策自己的α=1联合基线。总信号先扣除已知暗计数；谱形按信号总和归一化后计算相对L₂。线强为积分辐射量，与像素指标分别保存。

| 政策 | α | 总信号变化 / % | 谱形相对L₂ / % | 811.5311 nm线强变化 / % |
|---|---:|---:|---:|---:|
| zero_onset |0.8|+3.284573|2.919750|+6.664542|
| zero_onset |1.25|−3.212164|3.047047|−6.517621|
| clipped_table |0.8|+3.125785|3.083957|+6.927075|
| clipped_table |1.25|−2.908295|3.047705|−6.445095|

四例均无饱和像素。变化方向在两政策下相同：增强这对混合会压低本次条件的811线，减弱则增强。该结论限于此有限干预，不是任意温度/密度下的单调定理。

| 相同α的跨政策比较 | 谱形相对L₂ / % | clipped/zero总信号比 |
|---|---:|---:|
|0.8|7.304779|0.9199482|
|1（保存基线）|7.478009|0.9213647|
|1.25|7.487805|0.9242573|

这一单对路径有明显的光谱响应，但两政策在共同干预后仍保持约7.3%–7.5%的谱形差。因此，“该路径对光谱敏感”和“该路径独自解释全部政策差异”不能视为同一结论。这里没有把残余失配分配给其他通道，也没有将某个差值当作独立因果贡献。没有做温度排序、连续参数恢复或全局可辨识性判断。

## 证据与运行

[保存目录](../../reports/m2_single_pair_20261030_v0.1.0)含4子例及响应、116线积分、60布居和3跨政策对照；[manifest](../../reports/m2_single_pair_20261030_v0.1.0/single-pair.manifest.json)记录467来源/17输出及4次成功求解与正演。[独立核验](../../reports/m2_single_pair_evidence_20261030_v0.1.0/verification.json)检查全部来源/输出哈希、每例仅2过程倍率变化、正逆配对、longdouble矩阵重建、归一化/稳态残差、116条线强倍率=上态布居倍率、4本政策像素谱形及3跨政策指标。该核验没有独立重放仪器卷积，也没有重复求解。

执行目录：项目根。解释器`.venv-engineering-20261023/Scripts/python.exe`。实际最终命令：

```text
-X utf8 -m pytest tests/test_single_pair_intervention.py tests/test_mixing_perturbation.py tests/test_mixing_perturbation_workflow.py tests/test_single_factor_response.py -q --tb=short --basetemp .pytest-single-pair-20261030-v1 --junitxml reports/m2_single_pair_evidence_20261030_v0.1.0/tests.xml
-X utf8 -m workflows.build_m2_single_pair_intervention reports/m2_single_pair_20261030_v0.1.0
-X utf8 reports/m2_single_pair_evidence_20261030_v0.1.0/verify.py
```

最后一条需要`PYTHONPATH=.;src`；工作流已有输出，复跑必须换新目录。48项测试8.22秒通过，包含5项新选择器测试、既有配对缩放/失败保留和谱形指标测试；[XML](../../reports/m2_single_pair_evidence_20261030_v0.1.0/tests.xml)保留。两个新增文件Ruff/format通过，工作流在既有`MYPYPATH=src`、`--follow-imports=silent --explicit-package-bases`调用下mypy通过；核验脚本Ruff通过。

异常：初次mypy未设项目类型搜索路径，产生导入及类型错误；按项目调用方式并补充本轮plan类型后通过。首次pytest为38通过/10临时目录创建错误，改项目内basetemp后48通过。核验脚本首次直接运行缺少workflows导入路径，设PYTHONPATH后通过；长行静态问题已修复。故障摘要另存证据目录，不改历史结果。

自审覆盖正确性、复用边界、可读性、输出安全和四例预算，无阻断项；未独立代码审查。没有全库/CI/浏览器/安装态/跨平台或实验验证，没有新增质量门槛、自动commit/push。原有34/40逐级覆盖和外给β等物理闭合限制保留。

## 下一步

建议回到内核的完整性问题，检查并明确现有15态闭合中未纳入的电离、复合和外部损失的适用条件；优先整理已有来源与代码接口，避免继续无问题驱动地扩大扰动扫描。若需要新增物理过程或新的来源准入条件，先给出具体物理方案及验收草案。本片未实施该项。推荐Sol高推理。
