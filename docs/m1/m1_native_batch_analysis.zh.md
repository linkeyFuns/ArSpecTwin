# 新原生模拟批次：参数补偿与有限谱形变化

更新日期：2026-10-05。对应 [English version](m1_native_batch_analysis.en.md)。

## 1. 本步完成了什么

上一阶段已对新批次 `joint-0001` 的三仪器观测完成两臂拟合。本步从六个保存端点出发，
计算局部谱形导数、最弱参数组合方向，以及沿该方向的有限变化谱和残差目标变化。
不是重跑上一阶段，也没有重新优化、修改边界、重估噪声权重或追加噪声样本。

实际结果：六臂局部导数均 accepted；54 个声明路径槽中，33 个完成新预测、6 个复用基线、
15 个越界不可行，全部保存。33 个非零可行点有 28 个在声明的 5% 线性误差门槛内，
5 个在门槛外；基线不参与线性误差合格率。执行用了 159 次快速预测，少于上限 174，
CPU 传播、优化启动和新噪声均为零。分析运行耗时 12.24 s，不是整个开发步骤耗时。

```mermaid
flowchart LR
    A[新增 CPU 模拟光谱<br/>上一阶段已保存] --> B[三仪器两臂拟合<br/>六个保存端点]
    B --> C[本步：原生来源适配<br/>冻结协议与预算]
    C --> D[有界双步长导数<br/>局部 SVD 弱方向]
    D --> E[固定九点有限路径<br/>变化谱／残差目标／越界状态]
    E --> F[三物理组只读登记<br/>18 个拟合槽／162 个点]
    F --> G[后续：新增独立验证工况<br/>不重复本组拟合]
```

## 2. 为什么要检查参数补偿

残差较小并不代表每个参数都受到光谱的强约束。多个参数可能以相反或配合的方式变化，
共同产生很小的像素计数变化。本步寻找的“弱方向”是这种局部补偿组合，而非一个新的
物理过程。目的在于解释当前拟合、识别局部近似失效处，并为后续模拟设计提供可检查依据。

参数顺序仍为 `T_exc、N_upper、sigma、B、r、b`，分别对应激发温度 K、有效上能级柱密度
m⁻²、本征高斯标准差 m、源背景谱辐亮度幅度 W·m⁻²·sr⁻¹·m⁻¹、响应倾斜和背景斜率。
激发温度不是电子温度；有效上能级柱密度不是电子密度。后三种仪器依然是模拟假设，
不是实测标定。

本分析将前四个正值参数按声明上下界的对数映射到 `[0,1]`，后两个按线性映射到 `[0,1]`。
这是分析坐标，不改变上游联合工况采样的坐标规则。弱方向系数在无量纲支持坐标中表达，
不能直接当作 K、m 或百分比变化。

\[
q_j=\frac{\ln(\theta_j/L_j)}{\ln(U_j/L_j)}\;(j<4),\qquad
q_j=\frac{\theta_j-L_j}{U_j-L_j}\;(j\geq4).
\]

以观测包保存的 sigma 和拟合掩码构造加权导数
`J_ij = (1/sigma_i) * df_i/dq_j`。双步长为 `0.001、0.0005`；内点用二阶中心差分，
触边使用朝可行域内部的二阶单边差分，不能外推或裁剪。列的相对步长变化门槛仍为
`0.001`，相对数值秩门槛为 `1e-8`，活动边界容差为 `1e-7`，均在执行前固定。

SVD 的最后一个右奇异向量给出单位范数弱方向 `v`。联合臂有六个自由参数，固定臂只有
前四个；固定形状坐标始终保持保存值。同一点只释放四参数的局部消融也保留，与另一次
固定臂拟合端点明确分开。向量整体符号任意，不代表因果方向。

## 3. 本次六个端点的实际结果

| 仪器／拟合臂 | 局部数值秩 | 条件数 | 非零预测点 | 越界点 | 超过 5% 线性误差的点 |
|---|---:|---:|---:|---:|---:|
| sampling-4096 / joint | 6/6 | 89.47 | 8 | 0 | 2 |
| sampling-4096 / fixed | 4/4 | 46.84 | 5 | 3 | 0 |
| resolution-2048 / joint | 6/6 | 96.67 | 4 | 4 | 1 |
| resolution-2048 / fixed | 4/4 | 49.00 | 4 | 4 | 0 |
| narrow-8192 / joint | 6/6 | 89.09 | 8 | 0 | 2 |
| narrow-8192 / fixed | 4/4 | 44.40 | 4 | 4 | 0 |

每臂另有一个 `t=0` 基线槽。局部列变化最大约 `3.0203e-7`，六臂均通过原步长规则；
局部满秩不等于全域可辨识，也不能推出实验精度或置信区间。条件数受当前参数坐标、
掩码和权重影响，不是独立于模型的仪器排名。

三台仪器联合臂的弱方向主要包含激发温度、响应倾斜和背景斜率的组合。
例如 sampling-4096 的弱方向约为
`[0.6430, -0.04988, -0.002634, 0.000836, 0.6820, -0.3450]`。
这表示在当前保存端点与权重下存在补偿方向，不是参数相关系数，也不证明唯一物理机制。

![局部谱形信息与补偿方向](../../reports/m1_native_batch_analysis_20261005_v0.1.0/sensitivity/local-sensitivity-summary.png)

边界方面：resolution 两臂的激发温度处于上界，沿保存方向的四个正步长均越界；narrow
固定臂的背景幅度处于下界，其四个正步长同样越界。sampling 固定臂虽未触边，激发温度
接近上界，允许的正向步长约为 `0.009524`，因此 `0.01、0.05、0.1` 不可行。
不可行点保留原候选坐标、违反边界信息和 NaN 预测槽，不裁剪到边界或改写为失败拟合。

## 4. 有限变化怎样检验局部近似

沿保存方向取 `q(t)=q0+t*v`，步长固定为
`[-0.1,-0.05,-0.01,-0.002,0,0.002,0.01,0.05,0.1]`。
只有在原支持范围内的非零点调用已有预测后端；基线直接复用。

实际变化为 `(f(q(t))-f(q0))/sigma`，线性预测为 `t*J*v`。
两者之差的 L2 范数除以线性预测的 L2 范数，形成线性误差比例；门槛为 5%。
`t=0` 不评估比例，分母接近零时也不补造有效比例。
同时保存实际 Δχ² 和基于线性残差的 Δχ²。直线路径不进行其余参数重新优化，
因此不是 profile likelihood，也不能用这些离散点生成参数置信区间。

本次所有可行非零点中，最大误差为 7.1937%。超过门槛的五点全部是联合臂的 `|t|=0.1`
大步长；本次 `|t|≤0.05` 的可行离散点均在门槛内，不能把这一结果扩称为连续区间保证。

举例：sampling 联合臂 `t=-0.1` 时，激发温度从 18695.35 K 变到 18214.26 K，响应倾斜
从 −0.09656 变到 −0.11702，背景斜率从 −0.10097 变到 −0.08027，其余参数也按保存方向变化。
加权变化 L2 为 0.33395，逐有效像素变化 RMS 为 0.009039，Δχ² 为 0.12466，
但局部线性误差为 7.1937%。这说明“变化谱小”和“线性近似误差比例小”是不同概念；
前者不是可接受参数误差的判据，后者也不是模型相对 CPU 的数值误差。

![有限路径线性误差与越界](../../reports/m1_native_batch_analysis_20261005_v0.1.0/paths/weak-path-linearity.png)

![实际变化谱与残差目标变化](../../reports/m1_native_batch_analysis_figures_20261005_v0.1.0/native-objectives-and-spectral-changes.png)

补充图只读取保存数组，采用独立排版，未覆盖冻结报告中的旧格式图，也未重算预测。

## 5. 软件实现、预算与状态保全

新增 [原生分析适配层](../../src/arspectwin/identifiability/m1_native_batch_analysis.py)，
核对原生比较的 method、四个输出哈希、每项真实任务结果绑定、物理组、划分、两臂记录，
不伪造旧比较的 result_manifest_sha256 字段。双步长导数、SVD、有限路径和算术核查均调用
已有实现，未修改冻结物理或数值内核。标准结果中的 method 表示实际数值算法，
另存 adapter_method 与 source_comparison_method，保留真正的来源链。

| 工作项 | 运行前上限 | 本次实际 |
|---|---:|---:|
| 局部导数预测 | 126 | 126 |
| 非零有限路径预测 | 48 | 33 |
| 分析预测总数 | 174 | 159 |
| 新 CPU／优化／噪声 | 0/0/0 | 0/0/0 |

一次性 runner 先保存计划与哈希，再创建不可重复执行的 claim；来源漂移在 claim 前阻断。
运行异常保留已经完成的阶段、错误和结果，不把未知数量当零，不自动重试。
已有保存拟合不可用、后端不可用、数值失败及越界均保留明确槽位。

入口 [run_native_batch_analysis.py](../../workflows/run_native_batch_analysis.py)：

```powershell
# 本次已经执行；以下命令仅供理解接口。已有目录会拒绝覆盖或重跑。
.venv/Scripts/python -m workflows.run_native_batch_analysis prepare configs/identifiability/ar_i_m1_native_batch_sensitivity_v0.1.0.yaml configs/identifiability/ar_i_m1_native_batch_paths_v0.1.0.yaml reports/m1_native_batch_analysis_20261005_v0.1.0
.venv/Scripts/python -m workflows.run_native_batch_analysis run reports/m1_native_batch_analysis_20261005_v0.1.0
# 日常查看，只读取状态：
.venv/Scripts/python -m workflows.run_native_batch_analysis status reports/m1_native_batch_analysis_20261005_v0.1.0
```

## 6. 检查证据与三组登记

98 项定向测试通过，含 17 项新适配／预算／失败／来源漂移／一次性执行契约，
以及 81 项既有导数、有限路径和队列回归。Ruff 四个代码／测试文件通过，严格 Mypy 三个
源码文件通过；没有声称运行全仓库测试。测试代数算例不是物理或实验数据。

实际运行中对预测逐次计数：159 次；保存后端重建 6 次，每次必须提供已有四角点。
CPU 探针、背景 CPU 基底构建、拟合和任务执行入口均被禁止，禁止调用计数为零；
`targets_SI、source_truth_physical、cpu_expected_counts` 三类数组访问禁止计数为零。
随后仅一次哈希／算术核查，禁止预测后仍通过，无新科学计算。

主要产物：

- [冻结计划](../../reports/m1_native_batch_analysis_20261005_v0.1.0/analysis.plan.json)与[实际执行状态](../../reports/m1_native_batch_analysis_20261005_v0.1.0/analysis.state.json)。
- [中文导数报告](../../reports/m1_native_batch_analysis_20261005_v0.1.0/sensitivity/local-sensitivity.zh.md) / [English sensitivity report](../../reports/m1_native_batch_analysis_20261005_v0.1.0/sensitivity/local-sensitivity.en.md)，343 项来源绑定。
- [中文逐点报告](../../reports/m1_native_batch_analysis_20261005_v0.1.0/paths/weak-direction-paths.zh.md) / [English finite-path report](../../reports/m1_native_batch_analysis_20261005_v0.1.0/paths/weak-direction-paths.en.md)，353 项来源绑定。
- [路径 NPZ](../../reports/m1_native_batch_analysis_20261005_v0.1.0/paths/weak-direction-paths.npz)：8.305 MB，含实际候选 SI、预测、变化谱、掩码、权重与失败槽。
- [检查凭据](../../reports/m1_native_batch_analysis_evidence_20261005_v0.1.0/verification-receipt.json)。
- [三组中文概览](../../reports/m1_saved_three_group_queue_20261005_v0.1.0/analysis-queue.zh.md) / [English three-group overview](../../reports/m1_saved_three_group_queue_20261005_v0.1.0/analysis-queue.en.md)。

新登记配置仅读既有两组及本次新组，未执行任何预测、拟合或模拟。
清单含 3 个独立验证物理组、18 个拟合槽、162 个点；11 个拟合 converged、7 个
boundary_limited，105 个非零预测、18 个基线、39 个不可行点，735 项来源绑定。
这是已登记分析覆盖，不是项目全部模拟工况数量，也不形成合并准确率。
旧网页和启动配置尚未切到本清单，旧端口服务保持不动；可直接读本次双语报告与图。

## 7. 总体进度与下一步

新增模拟组现已贯通“CPU 光谱生成→无真值观测输入→实际两臂拟合→参数补偿与有限变化
解释→分组只读登记”。本步没有引入新的原子、截面、标定或实验数据。
有限路径属于已经准入的快速模型自身检查；没有对每个新路径点另算 CPU 基准，
不能扩称全域 CPU 一致性、统计精度或物理模型完整性。

下一步预声明另一批独立验证工况，沿既有参数范围和三仪器配置生成新光谱，执行同协议
两臂拟合与有限变化分析。继续复用旧组，不重复本次核查、不根据旧结果调窄范围或挑选赢家。
