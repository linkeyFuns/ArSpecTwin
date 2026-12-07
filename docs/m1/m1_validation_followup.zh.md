# M1 新验证批次与一次性全流程执行

更新日期：2026-10-05。对应 [English version](m1_validation_followup.en.md)。

## 1. 本步目的

上一阶段完成了新模拟组的拟合与有限变化分析。本步增加另一批新种子的联合工况，
实际生成光谱，并使用一次性入口完成观测任务、两臂拟合、原生结果比较、有限变化分析和
四组只读登记。重点是新增工况及其实际结果，不重复计算旧验证组。

权威运行记录为 [总计划](../../reports/m1_validation_followup_20261005_v0.1.0/followup.plan.json)
与 [总状态](../../reports/m1_validation_followup_20261005_v0.1.0/followup.state.json)。
预算是运行前上限，不是运行完成的证据；最终状态和各阶段产物必须分别核对。

本次科学流程六阶段实际完成，总运行耗时 1124.92 s，约 18 分 45 秒，不包括代码编写与
文档整理。15 个仪器工况、30 条光谱均成功保留；三个任务的六个拟合臂全部 converged，
无触边、无超过原定多起点分歧阈值的臂。实际账本为 60 次 CPU 传播、18 次优化启动、
15 次噪声抽样及 174 次拟合后分析预测，数量完整且在预算内。
四组登记已完成，含 24 个拟合槽和 216 个路径点；旧组三组未重算。

```mermaid
flowchart LR
    P[冻结四个新工况<br/>划分／来源／协议／总预算] --> S[三台仪器 CPU 光谱<br/>粗细网格与含噪观测]
    S --> O[预选验证工况 joint-0002<br/>三个无真值观测任务]
    O --> R[三仪器×两臂实际拟合<br/>保留触边和失败]
    R --> C[原生预测／残差／SI 参数]
    C --> A[局部导数与固定有限路径<br/>不重新优化]
    A --> Q[旧三组只读复用＋新组<br/>四组登记]
    Q --> F[保存谱图与差谱<br/>双语说明和简明日志]
```

## 2. 新工况及冻结选择

新 [联合设计](../../configs/simulate/ar_i_m1_independent_joint_v0.1.0.yaml)使用 Sobol
设计种子 `20261101`、基础噪声种子 `20261102`、划分种子 `20261103`。
这些是复现整数，不是采集日期。物理组身份由来源上下文和六个物理／形状参数共同定义；
仪器、噪声和曝光别名不增加独立物理组。

四个联合点的 train/validation/test 数量仍为 2/1/1，另有一个固定 train 参考。
预计算划分为 reference、joint-0000、joint-0001 属于 train，joint-0002 属于 validation，
joint-0003 属于 test。只对全部声明 validation 观测拟合，不按拟合优劣挑选；test 点仅保存
模拟结果，本步不进行 test 拟合或训练模型评价。

相对前三批已声明模拟，物理身份逻辑并集在计划中由 25 增至 29，新组与旧组只共享固定
train 参考。这是精确身份排除重复，不是 IID 独立性证明、连续参数域覆盖或泛化准确率。
新参考仍实际生成用于批内对照，逻辑并集只计一次。

| 参数 | 原声明区间 | 设计映射 |
|---|---:|---|
| 激发温度 | 13925.4217458601–20888.13261879015 K | 线性 |
| 总上能级有效柱密度 | 5×10⁹–2×10¹⁰ m⁻² | 对数 |
| 本征高斯标准差 | 2×10⁻¹¹–3.5×10⁻¹¹ m | 对数 |
| 源背景谱辐亮度幅度 | 1.5×10⁴–4.5×10⁴ W·m⁻²·sr⁻¹·m⁻¹ | 对数 |
| 响应倾斜 | −0.15–0.15 | 线性 |
| 背景斜率 | −0.25–0.35 | 线性 |
| 曝光时间 | 0.06–0.16 s | 对数 |

参数范围、设计映射、谱线和仪器配置均未因旧结果而调整。激发温度不是电子温度，
上能级有效柱密度不是电子密度。

## 3. 正演与反演方法不变

源端沿用有来源绑定的 Ar I 原子快照、已有选线和 M1 光学薄发射模型，叠加已有平滑
源连续背景。通用仪器链路依次施加响应、ILSF、原生像素积分、曝光、暗计数与既有
探测器采样。输出的是原生像素计数，不能作为源端辐亮度密度直接比较。

三台仪器为 sampling-4096、resolution-2048、narrow-8192；配置见
[仪器计划](../../configs/simulate/ar_i_m1_independent_instruments_v0.1.0.yaml)。
每台仪器均有五个工况，每工况一条噪声关闭和一条散粒＋读出观测，共 30 条光谱。
CPU 正演同时使用原粗网格和一次二倍细化，相对 L2 门槛保持 `1e-3`，失败槽不删。
没有引入新的物理过程、原子常数、截面、实验数据或实测标定。

新批次已实际保存 15 个 ready 工况和 30 个 sampled 观测，任务准备失败为零。
下面是本次生成的无噪声原生计数率总览；右列展示 750–752 nm 附近的谱形。
三种仪器的像素宽度和 ILSF 不同，不能把单像素峰高直接解释为相同源辐亮度或仪器优劣。

![本次实际新增 CPU 光谱](../../reports/m1_validation_followup_20261005_v0.1.0/batch/native-case-overview.png)

观测导出只接收计数、像素轴、掩码、sigma、曝光和身份；禁止用保存真值与 CPU 期望谱
初始化或评分拟合。每项验证任务固定三起点，joint_shapes 自由六参数，fixed_shapes 自由
前四参数、固定形状 `[0,0.05]`。各仪器先构建四个 CPU 连续背景角点，并完成六个既有
准入对照点，再优化。准入容差仍为相对 L2 `1e-3`、有效最大相对差 `7e-3`。

分析使用保存后端和拟合端点，沿原支持区间做双步长导数与 SVD。有限路径九步长及
5% 线性误差门槛与上一批完全相同；触边单边差分、越界不裁剪、固定形状不释放，
路径不重新优化。局部数值秩、有限误差和拟合收敛属于不同状态，均不形成置信区间。

## 4. 为什么增加总执行入口

已有各阶段都能单独运行，但手工依次传路径容易遗漏任务或混淆 submitted 和 completed。
新增 [run_validation_followup.py](../../workflows/run_validation_followup.py)只负责交接和账本，
不重写正演、优化、导数或有限路径。总计划在第一个 CPU 计算前冻结全部配置、来源、
验证工况、后续阶段目录和预算，还核对旧三组身份及只读登记的零计算预算。

阶段顺序为 simulation → recovery → comparison → analysis → registration → figures。
每阶段开始前核对来源，完成后保存当前阶段结果、已完成列表和未执行列表。
来源漂移在总 claim 前阻断；失败或未完整结束的阶段保留结果与后续未执行槽，不自动重试，
不把未知计算量写成零。已有目录、已有执行 claim 和旧拟合均拒绝覆盖或重跑。

| 工作项 | 运行前上限 | 计数口径 |
|---|---:|---|
| 新仪器工况 | 15 | 三仪器×五工况 |
| 光谱生成 CPU 传播 | 30 | 每工况粗、细网格各一次 |
| 拟合准入 CPU 传播 | 30 | 三任务×四背景角点和六对照点 |
| CPU 总传播 | 60 | 不是 15 次工况评估 |
| 优化器启动 | 18 | 三任务×两臂×三起点 |
| 新噪声抽样 | 15 | 每仪器工况一条含噪实现 |
| 拟合后分析预测 | 174 | 导数 126＋非零路径上限 48 |
| 只读登记计算 | 0 | 复用旧结果及新保存结果 |

174 只统计拟合后的导数／路径预测，不包括优化器目标函数预测或比较阶段保存结果回放。
CPU 总量和快速预测量不混用。部分失败时总计可能未知，最终完整总量只能在阶段正常结束
且各账本完整时形成。

运行入口：

```powershell
.venv/Scripts/python -m workflows.run_validation_followup prepare configs/simulate/ar_i_m1_validation_followup_v0.1.0.yaml reports/m1_validation_followup_20261005_v0.1.0
.venv/Scripts/python -m workflows.run_validation_followup run reports/m1_validation_followup_20261005_v0.1.0
# 已有运行只读查看，不重算：
.venv/Scripts/python -m workflows.run_validation_followup status reports/m1_validation_followup_20261005_v0.1.0
```

上述目录已经提交执行，不能再次 prepare/run。未来批次需要新的预声明配置和输出目录。

## 5. 结果与检查位置

### 5.1 实际拟合与有限变化

| 仪器 | 拟合像素 | joint 残差 RMS | fixed 残差 RMS | 两臂状态 |
|---|---:|---:|---:|---|
| sampling-4096 | 1365 | 1.018993 | 1.021388 | 均 converged |
| resolution-2048 | 683 | 0.979431 | 0.987221 | 均 converged |
| narrow-8192 | 8192 | 1.019403 | 1.019529 | 均 converged |

这里是固定保存权重下的加权残差 RMS，不是 reduced χ²、参数准确率或实验诊断精度。
六臂局部数值秩分别为联合 6/6、固定 4/4；最大双步长导数列变化 `2.4023e-7`，均通过
原 `0.001` 门槛，但满秩与收敛不能替代有限变化检查。

54 个路径槽本次全部可行：48 个非零预测、6 个基线复用，越界和数值失败为零。
非零点中 36 个在 5% 线性误差门槛内、12 个超限；最大误差 13.0721%。
sampling 和 resolution 的联合臂在 `±0.05、±0.1` 均超限，narrow 联合臂只在 `±0.1`
超限；resolution 固定臂也在 `±0.1` 超限。所有 `±0.002、±0.01` 声明点均在门槛内。
这些是离散点结果，不推断连续区间保证，不重选步长或放宽阈值。

resolution 固定臂的最弱方向主要由本征线宽组成，而另外两台仪器的固定臂主要由激发
温度组成；联合臂继续显示激发温度、响应倾斜和背景斜率组合。方向是支持坐标下的局部
谱形补偿，不是参数相关系数或因果机制。全路径使用已经准入的快速模型，并未新增逐点
CPU 路径验证，也未计算置信区间。

![新工况有限变化的线性误差](../../reports/m1_validation_followup_20261005_v0.1.0/analysis/paths/weak-path-linearity.png)

![新工况实际差谱与目标变化](../../reports/m1_validation_followup_20261005_v0.1.0/figures/native-objectives-and-spectral-changes.png)

CPU 生成的粗细网格最大相对 L2 差为 `5.6968e-4 < 1e-3`；三个拟合后端均 admitted，
18 个原声明 CPU 对照点的最大相对 L2 为 `1.8173e-4`、最大有效相对差为 `1.3914e-3`，
均在原门槛内。它们是声明点数值一致性，不证明整个参数域一致或模型物理完备。

### 5.2 检查范围和审计限制

具体阶段状态以总账本及各子目录为准：batch 保存 CPU 光谱和原生数据集；recovery 保存
任务执行账本；comparison 保存 SI 参数 CSV、原生预测与残差图；analysis 保存导数、
54 个有限变化槽及 SI 候选；registration 保存四组只读清单；figures 只读取保存数组绘图。
旧网页和启动配置未自动切换，旧端口服务保持不动。

测试先于实现，初次因新入口缺失而失败。实现后 44 项针对性与相关回归测试通过，含
11 项新全流程来源、预算、一次性执行、阶段失败保全和协议不调参契约；Ruff 两文件与
严格 Mypy 新工作流通过。没有声称执行全仓库测试，代数模拟账本不是物理数据。

实际执行另用阶段守卫区分生成、拟合、比较回放和拟合后分析；后两阶段必须使用保存角点。
拟合之外禁止新增 CPU 探针和优化，除模拟生成外禁止读取真值数组。证据保存在
[阶段执行守卫凭据](../../reports/m1_validation_followup_evidence_20261005_v0.1.0/execution-guard-receipt.json)。
失败或未结束的运行不能据此宣称通过；凭据中的 status 和实际调用计数才是依据。

本次运行审计最后一个构建计数断言失败：`task._build_backend` 在导入时缓存构建函数，
脚本只拦截定义模块及分析模块，漏掉了该别名。拟合／比较构建计数因此是未观测，不能
把脚本中的零解释为没有构建，也不能事后补成三次实测调用。科学流程状态仍为 completed；
原审计脚本及原凭据保留，当前凭据标为 `completed_with_instrumentation_limit`，不是全通过。
[计数差异说明与保存账本身份](../../reports/m1_validation_followup_evidence_20261005_v0.1.0/audit-counter-reconciliation.json)。

有效拦截范围记录了 18 个 CPU 探针、6 次拟合臂包装器调用（内部共 18 起点）、1029 次
拟合阶段原生后端预测、42 次比较阶段保存回放预测和 174 次分析预测。分析阶段六次构建
均明确使用保存角点；登记和绘图原生预测为零。被拦截入口的禁止调用与禁止真值数组
访问计数均为零，不把这个事实扩称为所有别名均已拦截。

随后执行了一次独立保存结果哈希／算术核查，禁止完整任务验证、预测、CPU 探针和拟合，
全部通过，新增科学计算为零；没有重新拟合或补跑构建计数。
[保存结果核查凭据](../../reports/m1_validation_followup_evidence_20261005_v0.1.0/saved-result-verification-receipt.json)。

### 5.3 可直接使用的产物

- [中文原生比较](../../reports/m1_validation_followup_20261005_v0.1.0/comparison/comparison.zh.md) / [English comparison](../../reports/m1_validation_followup_20261005_v0.1.0/comparison/comparison.en.md)。
- [六臂 SI 参数 CSV](../../reports/m1_validation_followup_20261005_v0.1.0/comparison/native-fit-summary-SI.csv)。
- [中文导数报告](../../reports/m1_validation_followup_20261005_v0.1.0/analysis/sensitivity/local-sensitivity.zh.md) / [English sensitivity](../../reports/m1_validation_followup_20261005_v0.1.0/analysis/sensitivity/local-sensitivity.en.md)。
- [中文 54 点报告](../../reports/m1_validation_followup_20261005_v0.1.0/analysis/paths/weak-direction-paths.zh.md) / [English paths](../../reports/m1_validation_followup_20261005_v0.1.0/analysis/paths/weak-direction-paths.en.md)。
- [四组中文概览](../../reports/m1_validation_followup_20261005_v0.1.0/registration/analysis-queue.zh.md) / [English inventory](../../reports/m1_validation_followup_20261005_v0.1.0/registration/analysis-queue.en.md)。

四组清单保留 17 converged、7 boundary_limited 拟合，153 个非零预测、24 个基线、39 个
不可行点；共 216 个点，不删旧失败／受限槽。来源绑定数量：总计划 1003、比较 333、
导数 344、路径 354、只读清单 656。清单绑定数不是把原包绑定数量简单相加，也不是模拟
工况数；当前项目的声明模拟逻辑并集为 29 个物理组，不等于这四个分析验证组。

## 6. 后续工作

本步结束后，先统一导出四个验证组的参数、原生残差、触边及非线性状态，形成同口径的
横向对照；每组保留自己的固定权重与曝光，不混合成准确率排名。随后再按冻结划分把新增
模拟数据交给既有学习基线，训练和评价使用独立计划，不访问 test 数据调参。
