# 751 nm上能级弱辐射支路：条件敏感性结果

2026-10-27 · W1–W3 · [English](m2_weak_radiative_branch.en.md)

本轮已实际完成六组CR布居求解和六次确定性光谱正演，复用六组基线，计算工作流耗时20.37秒。在 `Te=2.25/2.5/2.75 eV`、两种既有阈值政策和原ne/beta条件下，加入候选 `2p5→1s2，A=1000 s⁻¹` 后，751.4652 nm强度下降约 **0.00250%**。这个结果支持降低该弱支路在当前条件下的补数优先级，不能推广成所有参数范围内均可忽略。

## 1. 目的与假设

上一轮从Stankov等（2022）二次表取得A候选，原始引用和不确定度尚未核实。本轮回答一个有限问题：**如果这个候选值适用，它会多大程度改变现有751 nm模拟结果？** 候选来源及限制见[来源报告](m2_source_candidates_20261027.zh.md)。本轮没有批准该A值。

实验条件完全沿用保存基线：`ne=10¹⁶ m⁻³`，`β1s4=0.01`、`β1s2=0.1`，原Maxwell分布、碰撞系数、谱轴、仪器和亮度参数。三温度乘两政策共六对比较；只增加一条从 `2p5` 流向 `1s2` 的过程，其余139条过程不变。未新做平均、加噪、物理参数拟合或亮度补偿。

候选波长尚未核实，所以该支路只进入布居动力学，**新增弱线本身没有合成**。输出光谱仍为原29条选定线；本轮计算的是新布居对这些既有谱线及像元期望值的影响。这不是包含新弱线的完整辐射谱。

## 2. 实现方法

新增[研究工作流](../../workflows/build_m2_weak_radiative_branch.py)，复用现有六基线读取器与检查过的CR/光谱接口。基线布居及光谱直接读取，没有重算。原子快照、碰撞源和生产配置均未修改。

矩阵沿用 `dn/dt=M n` 的列约定。新增过程对源列只有两个增量：

```text
2p5的损失：ΔM[2p5,2p5] = −1000 s⁻¹
1s2的获得：ΔM[1s2,2p5] = +1000 s⁻¹
其他元素不变；新增列和为0，氩原子数守恒。
```

每组重新求解归一化布居，再用原29条线的A值、能量和线型进行完整确定性正演。新增A占上能级总损失系数约 `2.500×10⁻⁵`，可解释响应量级；报告的响应来自全网络求解，包含下能级回馈，不是固定供给的单能级近似。

接口允许A=0时直接返回原过程元组；拒绝非有限/负A、缺失状态及重复自发辐射支路。同一对状态已有电子碰撞过程时仍可添加自发辐射，避免把两种机制误判成重复。

## 3. 实际结果

以下范围覆盖本轮六组条件，均为相对基线的强度变化百分数：

| 既有谱线 | 最小变化 | 最大变化 |
|---|---:|---:|
| 751.4652 nm | −0.00249983% | −0.00249977% |
| 811.5311 nm | −0.00000394565% | −0.00000273327% |
| 750.3869 nm | −0.00000108080% | −0.000000842863% |

`2p5`布居下降与751线的响应一致；`1s2`布居相对增加约0.000166%–0.000175%。这说明新增损失确实进入了网络并反馈到下能级，而不是仅把谱线亮度人为乘一个常数。

![两种政策下的三线条件响应](../../reports/m2_weak_radiative_branch_20261027_v0.1.0/line-response.png)

两条较小响应曲线在图中接近零；精确值保存在CSV。图的纵轴单位是百分数，751的约−0.0025%对应相对分数约−2.5×10⁻⁵，不能读成−0.25%。

| 产物 | 内容 |
|---|---|
| [request.snapshot.json](../../reports/m2_weak_radiative_branch_20261027_v0.1.0/request.snapshot.json) | 候选、固定条件、只改动力学的声明 |
| [baselines.npz](../../reports/m2_weak_radiative_branch_20261027_v0.1.0/baselines.npz) | 六组复用基线及共同坐标 |
| [summary.json](../../reports/m2_weak_radiative_branch_20261027_v0.1.0/summary.json) | 六组损失系数、分支占比、上下布居变化及求解/光谱诊断 |
| [line-responses.csv](../../reports/m2_weak_radiative_branch_20261027_v0.1.0/line-responses.csv) | 全部174项逐线原始强度及响应 |
| [process-fluxes.csv](../../reports/m2_weak_radiative_branch_20261027_v0.1.0/process-fluxes.csv) | 840项过程、原/新增流量；单位为归一化布居分数每秒，不是绝对粒子密度流量 |
| [manifest](../../reports/m2_weak_radiative_branch_20261027_v0.1.0/weak-branch.manifest.json) | 374来源、19输出、实际计数与哈希；另有六组NPZ及过程CSV |

## 4. 验证证据与限制

执行目录均为项目根目录，Python为 `.venv-engineering-20261023/Scripts/python.exe`，参数为 `-B -X utf8`。工作流和pytest使用项目根 `PYTHONPATH`；mypy使用 `MYPYPATH=src`。

```powershell
-m pytest tests/test_weak_radiative_branch.py tests/test_m2_population_spectrum_checked.py -q --basetemp reports/m2_weak_branch_verification_20261027_v0.1.0/pytest-final
-m ruff check workflows/build_m2_weak_radiative_branch.py tests/test_weak_radiative_branch.py
-m ruff format --check workflows/build_m2_weak_radiative_branch.py tests/test_weak_radiative_branch.py
-m mypy --follow-imports=silent --explicit-package-bases workflows/build_m2_weak_radiative_branch.py
workflows/build_m2_weak_radiative_branch.py reports/m2_weak_radiative_branch_20261027_v0.1.0
reports/m2_weak_branch_verification_20261027_v0.1.0/verify.py
```

上表各行是同一Python命令的参数。实际15项定向测试通过，6.54秒；两源码Ruff/format、新增工作流mypy通过。独立核验脚本实际检查374来源与19输出、六组两单元矩阵变化与既有守恒/残差约束、834条原过程不变、174项谱线布居缩放和840项流量，无额外CR或正演。[独立核验结果](../../reports/m2_weak_branch_verification_20261027_v0.1.0/verification.json)。图像已视觉检查。

初始六项RED因模块尚未实现失败。补充测试曾因沙箱默认临时目录不可写受阻，改用新的项目内basetemp；mypy补齐本地源码路径，修正NPZ动态参数类型。随后发现候选数组不能用对象专用JSON读取器，已改为数组读取；覆盖拒绝测试按既有 `FileExistsError` 修正。最终通过后才启动科学计算，没有忽略规则或降低门槛。[W1记录](../../reports/m2_weak_branch_verification_20261027_v0.1.0/W1.json)。

没有运行全库测试、CI、相邻温度排序或新参数扫描。原始A数值/不确定度仍未核实，候选弱线未合成，不能给出全谱误差、置信区间、全局反演最优或实验精度结论。

## 5. 总体进度与下一步

本轮从来源线索推进到实际数值干预，完成W1接口、W2六对计算和W3预算/图/核验；原生产输入、29线快照及旧冻结结果保持不变。候选研究网络是140过程，不能把它写成原生产网络已升级。

下一建议转向751 nm的供给侧：基于现有过程账本，按4s供体分解 `2p5` 的实际激发供给，单列尚未纳入的 `1s4→2p5`，据此确定近阈值补数的优先顺序。该供体细分此前仅对811做过，751细分尚未实施；无需重跑本轮CR或光谱。推荐Sol高推理。无新质量门槛、commit/push或自动化。
