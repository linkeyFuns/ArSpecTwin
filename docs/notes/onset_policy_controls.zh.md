# 单因素响应：两种阈值政策的对照

2026-10-28 · [English](onset_policy_controls.en.md)

PC1–PC3完成。在Te2.5eV和原仪器条件下，补齐clipped_table的ne×2、β1s4×2、β1s2×2三个计算；zero_onset三个已完成案例按原值复用。合计只新增3CR/3正演、0次速率平均。每种政策均使用自身ne10¹⁶m⁻³、β=(0.01,0.1)保存基线，不能交叉借用基线。

## 实际结果

| 唯一变化 | zero_onset总信号比 | clipped_table总信号比 | zero_onset归一化谱形差 / % | clipped_table归一化谱形差 / % |
|---|---:|---:|---:|---:|
| ne翻倍 | 2.03151048 | 2.03932965 | 0.926962 | 1.187541 |
| β1s4翻倍 | 0.99225922 | 0.99032012 | 0.474510 | 0.613233 |
| β1s2翻倍 | 0.99966714 | 0.99959409 | 0.0271483 | 0.0340626 |

总信号比在扣除共同暗计数后计算；谱形差先把各自信号归一化至总和1，再计算相对L2。定义沿用[前一步说明](one_factor_controls.zh.md)，不重新拟合亮度。两政策中ne增加总信号、两β增加使总信号略减；这三项翻倍响应的谱形变化大小顺序一致。clipped_table下的谱形差数值更大，不能把两政策理解为物理真值上下界或置信区间。

![政策对照](../../reports/m2_onset_controls_20261028_v0.1.0/policy-controls.png)

每行一个参数，蓝色zero_onset、橙色clipped_table。左列总信号变化是(信号比−1)×100%，右列是归一化谱形相对L2×100%；各行纵轴范围不同。图中的百分比不是温度误差或实测精度。

## 线比的细节并不全部保持

以下是源积分辐亮度比811.5311/750.3869相对自身基线的变化：

| 条件 | zero_onset / % | clipped_table / % |
|---|---:|---:|
| ne×2 | +0.837995 | +1.212311 |
| β1s4×2 | −0.419510 | −0.613049 |
| β1s2×2 | −0.00147892 | +0.00394882 |

β1s2对该线比的微小响应发生变号。751.4652/750.3869在这三个案例中的方向未翻转，全部12条线比记录保留在CSV。总体亮度方向一致不意味着每条线比都跨政策不变；该变号也不证明某个截面或速率错误。

以上均为固定Te、ne/β起点与翻倍幅度的条件性结果，不是局部导数、可辨识性证明或实验精度。当前约化中性氩模型与数据审查状态不变。

## 运行与构建方法

项目根目录，使用已准备环境：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.compare_m2_onset_controls reports/<new-policy-output>
```

输出目录必须不存在。新工作流读取精确注册的旧单因素manifest，检查其全部来源和输出；按同一物理坐标生成clipped_table请求，调用原单条件run入口。案例完成即写checkpoint，最后保存根级manifest；失败时保留已有产物，不隐式重跑旧目录。

[成功清单](../../reports/m2_onset_controls_20261028_v0.1.0/onset-controls.manifest.json)绑定361来源、44个递归输出，包含三个新案例的全部单条件数据、三请求、六条件metrics、三政策比较、12条线比、PNG/SVG和双语结果。旧zero_onset三行metrics逐字段原样保留，没有重复计算。没有新增计算模型或网页层。

## 实际验证

项目根目录，解释器`.venv-engineering-20261023/Scripts/python.exe -B -X utf8`：

```text
-m pytest tests/test_onset_control_comparison.py tests/test_single_factor_response.py -q --tb=short --basetemp .pytest-policy-controls-20261028 -o cache_dir=.pytest-demo-cache-20261024
reports/m2_onset_control_evidence_20261028_v0.1.0/verify.py
```

19项定向测试6.37秒通过，两个文件Ruff/format、一实现mypy通过。初始一处说明长行已修正。测试将响应方向翻转视为可报告结果；只对案例/坐标不一致、错误政策或非有限数据拒绝，不加入“必须同方向”的质量门槛。

独立核验361来源/44输出、三个唯一坐标变化、417条过程率和三个精确矩阵重建，过程变化数仍为108/1/1；独立标量度量最大观测绝对差4.441×10⁻¹⁶，原zero三行与旧CSV完全一致。PNG已视觉检查。详见[凭据](../../reports/m2_onset_control_evidence_20261028_v0.1.0/validation.json)。

本轮仅Te2.5的两个政策、三个翻倍条件，不外推为其他温度/范围的通用规律。未运行新网页接入、全库、CI、安装态或跨平台验证，无新质量门槛、物理批准或commit/push。

下一步将已实现的非整数温度配置接入现有网页的参数提交和结果查看，继续复用本入口与已有产物合同。推荐Sol高推理。
