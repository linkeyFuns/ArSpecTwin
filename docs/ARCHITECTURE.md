# 软件架构与模块边界

> 2026-12-10 接管时更新现行依赖与正演路径，实测基准见 [V0.3 基线](V03_BASELINE.zh.md)。
> 英文版 [ARCHITECTURE.en.md](ARCHITECTURE.en.md) 尚未同步，阅读时以中文版为准。
> 物理模型与公式见 [PHYSICS_MODELS.md](PHYSICS_MODELS.md)；
> 项目目标与边界见 [PROJECT.md](PROJECT.md)。

## 1. 设计意图与实际状态

### 1.1 设计意图（2026-12-01 版，原文保留，未改写）

| 层 | 现有模块 | 目标交接对象 |
|---|---|---|
| L0 | atomic、schemas、data/manifests | 有版本的物种、能级、跃迁、碰撞过程与来源，逐字段标记单位、介质和不确定度 |
| L1 | kinetics、M1 布居和保存布居适配 | 有物种、状态 ID、体密度/柱密度、条件与归一化约定的布居 |
| L2 | spectra、布居正演适配 | 有共同坐标和介质的薄极限谱密度、逐分支积分及光子能量约定 |
| L3 | 新增 spectra.transfer，历史薄模型作为零吸收路径 | 同一谱轴上的入射/出射谱辐亮度和显式光学厚度 |
| L4 | instrument、experiment | 阵列像素或扫描波长×时间箱，保存期望、随机样本、掩码和仪器身份 |
| L5 | infer、identifiability、learn | 候选、目标函数、适用条件、诊断证据及分组训练协议 |
| L6 | CLI、workflows、platform | 可重放的配置、结果清单、报告和用户导航 |

保留模块化单体。依赖方向为数据与布居 → 源谱 → 传输 → 仪器 → 拟合或比较 → 工作流与界面。
L5 优化调用 L0–L4 的正模型，通过已校准的观测契约传递数据。工作流可编排多个阶段，
GUI 不进入数值解算。原有包和启动入口作为现行接口，按实际用例迁移。新传输算子从
Python 导入，将输出传给现有仪器。P1 在验证实例稳定后再增加 CLI 配置与前端入口。

阵列和扫描计数共享原子数据、源谱、响应曲线的基础结构。仪器观测模型按采集方式分支。
分子态结构可继续沿用物种、态和跃迁的可追溯 ID，并补振转选择规则与分配函数。
LAS/LIF/CRDS 等诊断复用状态与仪器，保持各自的源项、吸收和测量算子。CARS 先计算
复响应和相干传播，再计算模平方。 [实施路线](ROADMAP.md)

### 1.2 实测：这个分层在包级并不成立

上表描述目标分层。接管时包级静态图按显式 import 计有 115 条边。历史九包分量
加入 `spectra`，扩大为十包。文件级也存在六个显式环，含延时导入；完整位置和
复测命令见 [V0.3 基线](V03_BASELINE.zh.md)。工具迁移后为 113 条边，包级分为
`datasets / identifiability / infer / learn / platform / simulate` 和
`experiment / instrument / spectra` 两个分量。文件级仍为六个显式分量。
`python scripts/audit_package_imports.py --check` 验证移除的三条反向依赖、正演计算包
到 HTTP 后端的边界，并打印完整包图。D6 编排迁移后为 117 条包边，新增边由应用模块
承担。光谱包率先退出三包分量。拆分实验预处理与仪器校准之后，实验与仪器之间的
两条边也已移除，包边回到 115 条，包级还剩一个六包强连通分量。
依赖审计单列 `spectra.forward` 的兼容导出，并检查光谱、实验与仪器的依赖边界。

V0.4 实测为 460 个模块、121 条包依赖边，相比合并基线增加 4 模块、6 条包边。
六包强连通分量仍存在，未出现新包环。新增边来自 CLI 指向 SR430 应用编排，以及该应用
指向公共数据读取、实验文件契约、正演结果、仪器算子和公共类型。完整实测边表可由
`python -m scripts.audit_package_imports --check` 输出。接口和数据流见 [V0.4 交接](V04_DELIVERY.zh.md)。

## 2. 代码规模

2026-12-10 接管时，包内 407 个 Python 文件，后端 41 个，测试文件 393 个并收集
3721 项。大量历史科研脚本承担编排、归档与校验职责，定位更改时先区分算子与工作流。

## 3. 包职责

| 子包 | 文件 | 职责 |
|---|---|---|
| `atomic` | 5 | 原子数据入口：读取/校验/哈希 YAML 快照，解析 NIST ASD 与 LXCat，谱线选择匹配 |
| `kinetics` | 38 | 约化 CR：速率快照、矩阵装配、稳态布居、4s/4p 拓扑、共振/阶跃/壁回流/闭合分支 |
| `spectra` | 8 | 纯数值发射谱：线辐射率、Voigt、薄极限 M1/CR 谱、光子能量约定、均匀平板传输 |
| `instrument` | 19 | 仪器数字孪生：像素、ILSF、响应曲线、计数/噪声/饱和/ADC，及解析快速线型后端 |
| `experiment` | 5 | 真实 OES 与定标的只读入口：采集清单、检查报告、观测组装、预处理、定标请求 |
| `simulate` | 78 | 合成观测生成与单次运行编排：M1/M2 场景、批量设计、持久作业、预览、门户 |
| `infer` | 82 | 确定性反演：WLS/MAP/多起点、计数域前向模型、反演产物账本 |
| `identifiability` | 29 | 局部敏感性与可辨识性：Fisher、profile、弱方向、线集筛选、分析队列 |
| `learn` | 28 | 岭回归与低维特征基线、冻结预测器、评估协议、预测浏览器 |
| `datasets` | 18 | 学习数据集适配层 + 已存产物只读浏览与导出 |
| `platform` | 69 | 本地回环 Web 平台：会话与服务生命周期、导航页、归档与历史注册 |
| `gates` | 2 | 阶段门（M2/G2）就绪度审计，禁止自动把结论提升为"通过" |
| `review` | 2 | 机器生成的输入复核包 + 人工签署决定（人机分离） |

## 4. 四条主干数据流

### 4.1 M1 正演（生产主路径）

```
data/manifests/*.yaml
  └ atomic/io.py::load_atomic_snapshot            → LoadedAtomicSnapshot
configs/models/*line_selection*.yaml
  └ atomic/selection.py::match_line_selection     → tuple[Transition, ...]
configs/instruments/*.yaml                        （nm 输入）
  └ instrument/config.py::load_general_spectrometer_config
                                                   → GeneralSpectrometerModel（SI 米制）
  └ spectra/atomic.py::atomic_m1_spectrum          → AtomicM1Spectrum
  └ instrument/general.py::simulate_general_spectrometer
                                                   → GeneralSpectrometerObservation
  └ simulate/preview.py::write_m1_simulation_preview
                                                   → npz + png + manifest(sha256)
```

规范实现是 `simulate/preview.py::build_m1_simulation_preview`，被 27 个生产模块复用。

### 4.2 M2 正演（约化 CR）

```
configs/models/*cr_topology*.yaml → kinetics/reduced.py::ReducedCRTopology
data/manifests/*rates*.yaml       → kinetics/config.py::RateCoefficientSnapshot
  └ kinetics/reduced.py::simulate_reduced_cr
      └ kinetics/system.py::assemble_rate_matrix → RateSystem
      └ solve_population → PopulationSolution
  └ spectra/cr.py::atomic_cr_spectrum（体密度 × 光程）
  └ instrument/general.py::simulate_general_spectrometer
```

### 4.3 反演（计数域，六参数）

```
观测包（observations.manifest.json + .npz）
  └ infer/m1_observation_inputs.py               → ObservationPacket
  └ 前向：infer/m1_native_forward.py 或 m1_joint_response_background.py
  └ 拟合：infer/multistart.py::fit_wls_multistart → FitResult
  └ 产物：native-recovery.manifest.json + state.json
```

六参数顺序定义在 `infer/m1_joint_response_background.py::PARAMETER_ORDER`：

```
excitation_temperature_eV, total_upper_column_density_m2, intrinsic_gaussian_sigma_m,
source_background_amplitude_W_m2_sr_m, response_tilt_fraction, background_slope_fraction
```

前四个取自然对数，后两个线性有符号（`encode_joint_parameters`）。
`datasets`、`learn`、`platform`、`simulate` 共同依赖这个顺序，**改动即全链断裂**。

### 4.4 学习支线（旁路，不参与物理求解）

```
恢复作业目录 → datasets/m1_learning.py → M1LearningView
  → learn/m1_ridge.py → RidgeModel
  → learn/m1_frozen_predictor.py → 预测回执 → 只读浏览器
```

### 4.5 V0.3 应用正演

```mermaid
flowchart LR
    API["FastAPI / 模型适配"] --> F["simulate.forward.execute_forward"]
    F --> M1["M1 原预览配置与网格审核"]
    F --> M2["M2 映射速率、15 态稳态与薄谱"]
    F --> BB["Ar I/II 选线、布居、展宽、连续谱与可选传输"]
    M1 --> I["GeneralSpectrometer：响应、线型、像素和计数"]
    M2 --> I
    BB --> I
    I --> RES["原生结果：本征谱、权威像素或模型诊断"]
    RES --> ART["API 序列化与原产物清单"]
```

`execute_forward` 根据带类型的输入选择模型，返回各模型的原生结果。
已准备 M1 配置、线选择、原子数据和仪器 YAML 时可直接调用：

```python
from pathlib import Path

from arspectwin.simulate.forward import M1ForwardInput, execute_forward, population_states

preview = execute_forward(M1ForwardInput(
    Path("preview-config.yaml"),
    Path("atomic-snapshot.yaml"),
    Path("line-selection.yaml"),
    Path("instrument-config.yaml"),
))
expected_counts = preview.detector.expected_linear_counts
states = population_states(preview)
```

M2 使用 `simulate.m2_forward.M2ForwardInput`，宽波段使用
`simulate.broadband_forward.BroadbandForwardInput`。实例分别接收已映射的速率源和
已绑定的原子数据，工作台继续负责输入源的哈希核对和运行落盘。
D6 `RunSpec`、光谱预览和拟合直接调用 `arspectwin.forward.forward_spectrum`。
该应用模块依次校验谱轴与光学厚度、执行传输并按需调用仪器响应和计数守恒检查。
原 `arspectwin.spectra.forward` 延迟导出同一函数和结果类型。D6
输入快照、数组、结果和清单兼容，用相同种子逐字节对照；旧便携归档仍可原样恢复。
[本轮验证记录](../tasks/todo.md#2026-12-10-v03-fwd-光谱与仪器依赖拆分)

`PopulationState` 可表达选中上态相对布居及柱密度尺度、CR 约化态体密度和吸收侧的
截断或 4s 覆盖体密度。正演适配登记模型、原子态空间与可用的光程。契约核对能级 ID
对齐、数值有效性、分数归一化及声明的布居总量。`column_populations_m2()` 返回逐态
柱密度。由体密度导出时要求该光程下布居均匀且光程显式给出。M1 与宽波段发射侧只返回所选
上态。M2 的 15 态完整性只对应已声明网络。当前三个入口均为稳态。

宽波段中性气体模式按中性密度乘相对比值估计 Ar II 体密度，另给离子激发温度。指定上态
柱密度模式按比值缩放离子上态柱密度，连续谱使用声明的电子密度。4s 覆盖按统计权重调整吸收侧符合条件的表列 Ar I 4s 态，含匹配的共振态。
发射侧继续采用原有上态布居。截断配分函数仅覆盖现有表列能级和既有基态约定。
`BroadbandAssumptions` 分别登记输入电子密度、线谱使用的离子体密度（有该物理量时），
以及连续谱所用的离子体密度。独立输入提供电荷收支诊断线索。电荷与粒子守恒、放电
闭合和替代展宽模型需要独立证据与科学审批。后续新物种应先实现有来源的最小状态和跃迁，
复用谱坐标及通用观测层，再按物种和工况单独验证。

### 4.6 V0.5 场景正演

场景入口 `simulate.scene.execute_scene` 复用 M2、外部 Ar II 布居、原生真空目录及受控的
真空等离子体路径。输入绑定身份、介质、传输和观测，输出以 `SpectrumV2` 区分本征谱和
出射谱，并保留仪器观测和原生结果。运行产物由原入口按对应契约保存。
[当前架构图与能力矩阵](V05_FORWARD_ENGINE.zh.md#可运行的场景)

### 4.7 V0.5-B 共用源谱与原生观测

`simulate.scene.synthesize_scene` 把有来源的真空氩快照、布居和传输参数变成一个
`SceneSpectrum`。选线与源积分范围独立于仪器。应用层通过
`observe_scene` 把同一出射谱交给已有阵列或 SR430 算子，各自保存像素或扫描设定点及
时间箱。仪器预设只调整观测参数。源谱采样由源场景独立声明。

`backend.scene_lab` 和同源 React 工作台负责校验交互输入、签发运行 ID 和保存本机产物。
现有运行清单记录科学输入和各自的来源、出射谱与仪器配置摘要。实验设备和真实标定继续由
独立实验接口管理。[V0.5-B 交付与运行方法](V05B_OBSERVATION.zh.md)

### 4.8 V0.6 统一动力学正演、科学诊断引擎与数据/工作台闭环

V0.6 在核心层打通「动力学源谱 → 双仪器观测 → 统一反演 → 局部可辨识性 → 可分离不确定度 → 虚拟实验设计 → 版本化扫描数据集与泄漏审计 → HiPIMS 弛豫时间尺度预研」闭环，
并以薄适配层接入统一工作台，静态包边实测为 `123` 条（`477` 模块，0 禁止依赖边，无新增包环）：

- **M2 / EEDF 源谱解耦（V06-01）**：`simulate.m2_forward` 提供仪器无关的 `M2SourceInput` 与 `M2EEDFSourceInput`，经 `simulate.scene.synthesize_scene` 产出不可变 `SceneSpectrum`，并由 `observe_scene` 接入通用阵列或 SR430 扫描观测；旧 `M2ForwardInput` 与五组历史正演保持兼容。
- **统一反演与识别契约（V06-02 至 V06-04）**：`infer.unified_problem` 区分 `ForwardModelIdentity`、`DiagnosticObservation`（保留阵列像素与 SR430 时间箱原生语义）、`InferenceProblem`、`InferenceResult` 与 `ScientificValidationClaim`，复用 `bounded_fit`、`multistart`、`map` 并补充原始计数 Poisson MLE/MAP；`infer.line_identification` 复用 3319 源行 / 735 可计算跃迁真空目录执行峰检、跨介质匹配、混叠与分支比分析；`infer.scene_recovery` 驱动统一场景合成反演闭环。
- **可辨识性、不确定度与实验设计（V06-05 至 V06-07）**：`identifiability.scene_identifiability` 复用 `identifiability.local` 分离数据专用 Fisher 秩与 MAP 先验精度；`infer.uncertainty` 维护六类可分离不确定度账本并提供 GLS 线性传播与播种 Monte Carlo 交叉核对；`identifiability.experiment_design` 在同一合成状态下比较波段、分辨率、饱和、混线与 SR430 扫描信息量。详见 [V0.6-A 交付说明](V06A_DIAGNOSTICS_ENGINE.zh.md)。
- **版本化合成数据集与泄漏审计（V06-08 / V06-09）**：`datasets.synthetic_sweep` 按唯一 `physical_group_id` 单次合成共享出射谱并原样保留阵列像素或 SR430 扫描时间箱与 `acquired_windows`，以规范小端字节哈希绑定 `manifest.json` + `dataset.npz`；`datasets.leakage_audit` 独立审计跨切分组重叠、出射谱重叠、近重复参数、观测数组内容重叠及留出外推范围。
- **统一诊断工作台（V06-10）**：`backend/diagnostics_engine.py` 与 `backend/routers/diagnostics.py` 暴露 `/api/diagnostics/{status,identify-lines,synthetic-study,runs/{run_id}/artifacts/{name}}`（绑定 `receipt.json` + `manifest.json` + 符号链接拒绝），React 面板 `frontend/src/components/DiagnosticsWorkbench.tsx` 仅展示后端权威结果、残差、Fisher 相关性矩阵、不确定度账本、实验设计排序与谱线识别结果，不重算科学量。
- **HiPIMS 瞬态动力学预研（V06-11）**：`kinetics.relaxation_timescales` 对既有闭合齐次 Metzler 约化 CR 速率矩阵执行图连通性、列守恒、特征值弛豫谱、刚性比与 SR430 门控展宽 / 准稳态（QSS）适用性判定，详见 [HiPIMS 瞬态预研](V06B_HIPIMS_TRANSIENT_PRESTUDY.zh.md)。

### 4.9 V0.7-B / V0.7-C 瞬态 CR 动力学与 N₂ 第二正系分子带

在 `main@9adcb7c` 之上扩展时间分辨动力学与首个分子带正演路径，静态包边维持 `123` 条（`480` 模块，0 新增包边、0 禁止依赖边、无新增包环）：

- **HiPIMS 刚性瞬态 CR 与门控 SR430（V0.7-B）**：`kinetics.transient_cr` 复用冻结 `assemble_temperature_node` 分解 $\mathbf{M} _ \mathrm{rad} + n_e \mathbf{K}(T_e)$ 并按驱动拐点分段以 `Radau`/`BDF` + 解析 Jacobian 求解瞬态布居（附粒子守恒与非负门禁）；`simulate.transient_sr430` 复用 `atomic_cr_spectrum` 与 `predict_synthetic_sr430_counts` 执行有限门控积分、触发延迟/抖动卷积与瞬时峰值计数率上限拦截。
- **N₂ 第二正系分子带闭环（V0.7-C）**：`spectra.molecular_n2_sps` 加载版本化公开常数谱表 `configs/models/n2_sps_v0_minimal_v0.1.0.yaml`（ $v'=0 \to v'' \in \{0,1,2\}$ ），产出标准不可变 `SpectrumV2` 并直接复用既有 `observe_exit_spectrum`、统一反演与局部 Fisher 诊断。详见 [V0.7-B/C 交付说明](V07_TRANSIENT_AND_N2_SPS.zh.md)。

### 4.10 V0.7-D 科学验证、瞬态精度与多物种系统收敛

在 `main@041e35f` 之上补强实验门禁、瞬态数值可靠性、独立三重态分子参考、受控 Ar I + N₂ 多物种叠加、模型失配拒诊与独立工作台，静态包边维持 `123` 条（`486` 模块，0 新增包边、0 禁止依赖边、0 新增模块环）：

- **实验验证硬门禁（V07-D02）**：`infer.validation_gate` 直接复用 `experiment.intake.HumanReviewRecord` 与 `DatasetRole`，强核验磁盘审批文件 SHA-256、规范内容哈希、代码版本、标定域覆盖与独立留出角色，强制隔离 E4 标定与 E5/E6 独立实验验证。
- **瞬态连续寻峰与抖动协方差（V07-D03）**：`kinetics.transient_cr` 暴露驱动拐点与 ODE 步点；`simulate.transient_sr430` 引入拐点切分自适应 Gauss–Legendre 细分、有界连续峰值搜索及逐触发随机抖动的全协方差定律额外方差/箱间协方差。
- **N₂ 独立三重态参考与 Ar/N₂ 叠加（V07-D04 / V07-D05）**：`spectra.molecular_n2_reference` 精确对角化 $^3\Pi$ 转动–自旋轨道哈密顿量并标定 Hund (b) 适用域（ `FWHM >= 0.25 nm` ）；`simulate.multispecies_scene` 实现受控光学薄给定布居 Ar I + N₂ SPS 叠加与混线审计。
- **模型失配拒诊与瞬态/分子工作台（V07-D06 / V07-D07）**：`infer.mismatch_diagnostics` 对收敛、边界、多初值、局部秩、卡方上尾、残差自相关与局部异常值输出结构化拒诊判定；独立薄后端 `/api/workbench-v07/*` 与 `TransientMolecularWorkbench.tsx` 完成本地浏览器实跑验收。详见 [V0.7-D 科学验证报告](V07D_SCIENTIFIC_VALIDATION.zh.md)。

### 4.11 V0.8-R 系统架构整顿与 L0–L6 守卫（R0–R7）

在 `main @ 19a5d5b`（PR #24/#25 合入后）冻结功能扩张并完成 R0–R7 整顿，静态包边维持 `127` 条（`503` 模块，0 新增包边、0 新增包/模块环，L0–L4 包级零逆向依赖）：

- **正交分类与物理量字典（R1）**：交付 `simulate/scientific_spec.py` 与 [物理量字典](PHYSICAL_QUANTITY_DICTIONARY.zh.md)，采纳 [ADR-0029](decisions/ADR-0029-scientific-model-taxonomy-and-presets.md) 将 8 种模式降级为科研预设，拆分 Ar II 密度比 $r$ / 单电离比例 $x$ / 上态柱密度比并闭合 A03/A04/A13。
- **能力注册表与层间契约（R2 / R3）**：交付 `simulate/capability_registry.py` 前置 $\Omega _ {\mathrm{valid}}$ 交集门禁；`simulate/scene.py` 抽离无仪器 `SourceSynthesisSpec`；`simulate/layer_contracts.py` 交付 `FivePartRunIdentity` 与五域 `SpectralDomainLedger` 并显式透出光子能量约定。
- **权威入口、L0–L6 守卫与纯物理归档（R4 / R5 / R6）**：交付 `simulate/authoritative_entries.py`，升级 `scripts/audit_package_imports.py --check` 强制 L0–L6 边界与历史六包环棘轮；支持无仪器纯物理独立落盘与 `POST /api/scene-lab/virtual/runs/{run_id}/replay` 冷重放；前端按科研任务重组为三大分组并切换默认首页。详见 [V0.8-R 准入报告](V08R_REMEDIATION_ADMISSION_REPORT.zh.md)。

### 4.12 R3.2 架构治理与工程整理（2026-12-29）

在 `main @ 1c052d0` 之上完成纯工程整理（零物理模型/默认参数/冻结契约变更），详见 [R3.2 整理报告](R3_2_CONSOLIDATION_REPORT.zh.md)、[ADR-0031](decisions/ADR-0031-autonomous-cr-kernel-data-layers-and-external-verification.md) 与 [ADR-0032](decisions/ADR-0032-legacy-entry-lifecycle-and-retirement-gates.md)：

- **CLI 模块化**：`src/arspectwin/cli.py` 保持为普通文件薄入口（满足 `m2_archive_compatibility.py` 字节校验），201 个命令按域拆入 `src/arspectwin/cli_commands/`（`simulate/` 细分 `m1_core`、`m1_validation`、`m1_jobs_and_portals`、`m1_comparisons_and_ablations`、`m1_fitting_and_learning`、`m2`），外部命令树与 monkeypatch 接口 100% 兼容。
- **后端模块化**：`backend/virtual_lab.py` 保留 `VirtualLabService` 外观协调器（含 `_verify_parent_source_run` / `_observe_with_entry` 守卫方法），拆出 `virtual_lab_schemas`、`virtual_lab_cache`、`virtual_lab_synthesis`、`virtual_lab_archive`；`backend/routers/scene_lab.py` 拆为 `scene_lab_virtual`、`scene_lab_sweep`、`scene_lab_coupled_cr`、`scene_lab_cr_research`、`scene_lab_deps`，OpenAPI SHA-256 零漂移。
- **前端状态拆解**：`frontend/src/hooks/workbenchState.ts` 瘦身为薄重导出层，拆出 `types/workbenchState.ts`、`state/workbenchReducer.ts`、`controllers/workbenchController.ts`。
- **循环依赖收敛**：消除 4 组模块级环（含 L1 内唯一环 `kinetics.closure <-> reduced`），`module_cycles` 从 6 组降至 2 组。
- **权威文档唯一职责**：`README.md`（入口与安装）、`AGENTS.md`（智能体规约）、`docs/ARCHITECTURE.md`（现行架构）、`TASKS.md`（当前任务板）、`docs/project_status.zh.md`（当前能力边界）、`docs/standards/`（统一标准）、`docs/history/`（R2 之前只读历史分卷）。

## 5. 契约约定

核心契约优先复用带验证的模型与带单位的数值数据包。

**约定：pydantic = 磁盘/清单契约；dataclass = 内存中的数值包。**

核心契约集中在 `schemas.py`（所有包都依赖的基类 `StrictModel`，`extra="forbid"`、`frozen=True`）：

| 类型 | 物理含义 |
|---|---|
| `AtomicSnapshot` / `AtomicLevel` / `Transition` / `SourceRecord` | 有版本的能级-跃迁台账，逐条绑定来源与哈希 |
| `WavelengthMedium` / `WavelengthKind` | 空气/真空介质、观测/里兹波长，跨模块匹配的硬约束 |
| `GeneralSpectrometerModel` | 全 SI 米制的仪器参数 |
| `RateSystem` / `PopulationSolution` | `dn/dt = M n + source` 的装配与解（含残差、条件数、秩） |
| `ObservationPacket` | 无真值、无预测的观测包（`truth_policy` 强制） |

## 6. 层级债务

接管时已定位 `instrument/line_tail_comparison.py` 的反演阈值依赖和
`kinetics/stepwise_input.py` 的学习及门户工具依赖。 `simulate`、`infer` 共享
多个历史拟合流程。参照 [接管基线](V03_BASELINE.zh.md) 逐边迁移，源码路径与哈希
参与科研身份时须保留原证据。实验校准请求和仪器编译各自定义只读输入契约，由现有
实验与仪器对象直接满足。暗谱扣除、校正计数与方差属于实验预处理，仪器侧依据
显式暗扣状态设置正演暗电流，并核对校准覆盖、电子学来源与人工复核身份。
单通道扫描型光栅单色仪 + PMT + SR430 主通道通过 `experiment/sr430.py`、
`experiment/sr430_meta.py`、`experiment/sr430_time_resolved.py` 与
`experiment/v07a_sr430_protocol.py` 接入，不强行复用 CCD 阵列像素电子学契约。
V0.8 确立理论与实验分离的参数化虚拟仪器孪生层：`instrument/virtual_twin.py` 与
`simulate/virtual_observation.py` 使物理源谱可在无仪器条件下独立运行，并通过可选
`VirtualInstrumentConfig`（`ideal` / `parametric` / `calibrated`、路径 B 光栅推导及可选硬件档案模板）复用同一物理源谱生成多仪器观测，`backend/virtual_lab.py` 提供缓存复用与配置导入导出。
[实验交接](V03_EXPERIMENT_HANDOFF.zh.md) | [V07-A Stage 0 离线核验](V07A_STAGE0_SR430_INTAKE.zh.md) | [V0.8 虚拟仪器孪生](V08_VIRTUAL_INSTRUMENT_TWIN.zh.md)

## 7. 接管时最容易误解的八件事

1. **M1 / M2 不是版本号，是两套物理模型。** M1 = 有效激发温度的玻尔兹曼薄极限；
   M2 = 约化 CR。但 `m1_` 前缀在 `infer/`、`learn/`、`datasets/`、`simulate/` 中表示
   **任务族**，不表示物理假设。看到 `m1_` 不要推断模型。
2. **"温度"有三种名字三种单位**：`excitation_temperature_eV`、`excitation_temperature_K`、
   `electron_temperature_eV`。转换点在 `datasets/m1_learning.py::EV_TO_K` 与
   `infer/m1_native_forward.py` 内部。
3. **柱密度（m⁻²）与体密度（m⁻³）不可互换。** `spectra/lines.py` 要柱密度，
   `spectra/cr.py` 要体密度乘光程。
4. **YAML 用 nm，代码用 m。** 转换点在 `to_model()`；`spectra` 模块约定"所有波长参数用米"。
5. **光子能量有两套约定，默认是旧的。** `TABULATED_WAVELENGTH`（hc/λ）是默认，
   与 `LEVEL_ENERGY_DIFFERENCE` 在空气波长下差约 2.7×10⁻⁴。为保持冻结产物可复现
   而故意不切换——**看起来像 bug，实际是设计**。
6. **四套仪器后端不等价。** 全链数值 / 均匀网格高斯 / 解析高斯 / 仿射响应高斯，
   一致性靠 `infer/m1_joint_backend_audit.py` 的容差门限判定，无自动等价保证。
7. **`validate_*` 只保证字节与形状没变，不保证物理正确。**
   `ValidatedM1SimulationPreviewArtifact` 的 docstring 明写 "not physical or
   experimental validation"。
8. **`saved` / `frozen` / `sealed` / `run-once` 是硬约束。** 大量模块拒绝覆盖
   （`FileExistsError`），重跑必须换新目录。

补充两条事实（影响能力宣称）：

- D6 和宽波段可用平板传输。M1 公开库预览及 M2 Maxwellian 公开库模拟采用薄极限。
- `simulate/m1.py::simulate_m1_observation` 是遗留参考实现，只被 `__init__.py` 再导出，
  无生产调用者。生产路径是 `atomic_m1_spectrum + simulate_general_spectrometer`。

## 8. CLI 结构

2026-12-02 历史基线的 `cli.py` 为 4550 行、185 个命令，9 个分组：`data`(8)、`instrument`(5)、`model`(9)、
`simulate`(**152**)、`experiment`(6)、`gate`(1)、`review`(1)、`audit`(2)、根命令 `info`(1)。
2026-12-15 V0.8-R0 实测基线为 **4752 行、196 个命令、10 个分组**（新增 `run` 组 6 命令，`data` 9、`experiment` 10）。

**CLI 不是薄封装，是主要编排层**：直接 import 12 个子包（`platform` 除外）。
`simulate` 组承担了本该分散到多个包的入口。`model` 组的命令实际多落在
`identifiability` 与 `infer`，命名与实现存在错配。

## 9. 测试基础设施现状

- 2026-12-02 起 `tests/conftest.py` 提供统一的 `REPO_ROOT` / `REPORTS` / `RAW` /
  `PROCESSED` 常量；目录存在但只有 `.gitkeep` 或空子目录时不算可用数据。
- 自动跳过使用 5 个 marker：`local_reports`、`local_raw_data`、`local_processed_data`、
  `requires_pwsh`、`requires_prepared_venv`。CI 默认过滤这些 marker，
  `workflow_dispatch` 的 `full` 任务保留未过滤全集以查看跳过清单。
- 仍有一批测试内部自带 `pytest.skip` 守卫，依赖本地数据时自行跳过；不要再给这些文件
  加整文件 marker，否则会同时跳过其中不依赖产物的用例。
- 新克隆环境的过滤后全量计数以 `tasks/todo.md` 的最终记录为准。2026-12-02 实测：
  **2788 passed / 2 failed / 39 skipped / 330 deselected**。2 个失败分别为 Windows
  读取 `run.state.json` 的并发竞争（Errno 13）和本地 HTTP 连接中止（WinError 10053），
  单独复跑均通过；如实保留，不称全绿，也不代表历史科研产物已复现。
- 4 个文件仍用 `Path("reports/...")` 相对路径，依赖 cwd，比 `ROOT / ...` 更脆弱。

隔离历史见 [tasks/todo.md](../tasks/todo.md) 的 2026-12-02 B3 记录。以上计数是 2026-12-02 的本机记录，换机器或
增减用例后须重新实测。

## 10. 当前工作台的配置与运行身份

五个科研工作区（`氩 CR 模拟`、`参数扫描与模型对照`、`光谱分析`、`数据与结果`、`系统与高级功能`）共享 `frontend/src/hooks/workbenchState.ts`，其中 R3.1 新增 `crResearch` 共享状态层保存模型目录、草稿、结果、保存运行、对照与扫描。源谱、观测、扫描和光学推导分别记录实际请求及其运行状态。物理配置变化使相关源谱、观测和扫描结果过期。仪器与噪声配置变化使关联的虚拟实验结果过期，原物理源谱仍可用于兼容的观测。光学几何变化会使派生带宽失效。异步响应写回前核对请求序号和相关配置。

L0 数值边界由 Pydantic 契约派生，经 OpenAPI 生成到 TypeScript。L6 应用层将 `ScientificModelSpec` 与当前数值选项合成为预检和执行共用的有效配置。扫描轴由模型绑定、物理量字典和对应字段校验器生成；整组工况经规格校验及消费门禁后才开始计算。仪器的 `TrackedParameter` 将现行数值、来源、适用域和审核状态与可选的上一份证据分开落盘。

源谱和观测以独立产物身份进入 `ArtifactStore`，观测通过父运行绑定既有源谱。统一运行清单呈现已登记的代码与数据摘要，扫描另以 `VirtualSweepDefinition` 记录整组工况、仪器配置和请求。归档配置接口读取经过完整性校验的请求，恢复结构化工作台输入后需要重新运行。详见 [接口与用户操作](V09_WORKBENCH.zh.md) 和 [V0.9.3 验收报告](V093_WORKBENCH_ACCEPTANCE.zh.md)。

## 11. 合成耦合 CR 工作台与科研工作流边界（2026-12-21）

合成耦合 CR 三能级/双谱线能力唯一登记于 `simulate/capability_registry.py::SYNTHETIC_COUPLED_CR_CAPABILITY`，参数消费由 `coupled_cr_experiment.py::COUPLED_CR_PARAMETER_CONTRACT` 生成；`coupled_cr_synthetic.py` 仅作为测试预设夹具构建器并重导出能力定义。`CoupledCRExperimentIdentity` 携带五段式身份（状态空间、动力学态、辐射模型、数值表示、仪器观测与模块代码字节哈希）。工作台 `CoupledCRWorkbenchService` 仍是 REST、CLI 与前端「系统与高级功能 / 合成 CR 测试夹具」的唯一权威服务，归档清单 1.1.0 只读兼容 1.0.0 旧版；联合诊断归档由 `coupled_cr_joint.py::write_joint_diagnosis_archive` / `validate_joint_diagnosis_archive` 写入与校验。

科研工作流编排位于 `simulate/research_workflow.py`：原始只读光谱 → 元数据与哈希校验 → 仪器标定/标准化（复用 `research_preparation.py`）→ 理论/观测严格同网格同介质比较 → 可选权威诊断回调 → 证据归档。三软件职责常量为 `SOFTWARE_RESPONSIBILITIES`：spectro-acq 负责采集、spectra-platform 负责标准化与后处理、ArSpecTwin 负责模拟/仪器孪生/参数诊断；ArSpecTwin 不建设采集系统。详细偏差矩阵与加固说明见 [V0.13-R1/R2](V013R1R2_ARCHITECTURE_SCIENTIFIC_HARDENING.zh.md)，工作流说明见 [V0.14-A](V014A_RESEARCH_WORKFLOW.zh.md)。

## 12. CR 研究模型与 R1 架构边界（2026-12-25）

当前研究 CR 模型唯一权威路径：`configs/models/cr_model_registry_v1.0.0.json` → `arspectwin.simulate.cr_model_registry`（L6 模型/证据/结构化工况匹配）→ `arspectwin.kinetics.atomic_dataset_solver`（L1 唯一稳态/准中性求解）→ `arspectwin.atomic.state_roles`（L0 显式状态角色）+ `arspectwin.spectra.cr_observables`（L2 键线与观测）→ `arspectwin.simulate.cr_metrics`（L6 通量/级联/收敛预算）。活跃入口 `scripts/crv1_run.py`、`scripts/run_crv12_convergence.py`、`scripts/run_crv12_release.py` 仅做阶段编排与参数输出，不导入历史研究脚本私有函数；历史 AKD/ADH/CRV 脚本与摘要保留原位用于复现，不构成活跃路径依赖。306 态高态分类按显式角色（低态 15/显式高态 230 含 144 个 `ArI:CRV11_*`/s-p-d 超能级 11）而非 ID 前缀；准中性求解与固定 ne 共用核心模块；适用域匹配仅用结构化工况且变体不继承主域。守卫第 13/14 项检查活跃入口反向依赖、核心模块导入历史脚本、模型清单引用、状态角色覆盖、数据集身份与修正后证据一致性。详见 [R1 架构收敛报告](R1_ARCHITECTURE_REPORT.zh.md)。

## 13. R1.1 可迁移数据、统一速率求值与全矩阵检查（2026-12-25）

模型注册表通过 `asset_id` 绑定 `configs/models/cr_data_manifest_v1.0.0.json`；`cr_model_registry.resolve_model_asset/restore_model_asset` 支持显式 `--asset-root`/`ARSPECTWIN_CR_ASSET_ROOT` 与本地复制恢复（不自动下载受限资产）。L1 `arspectwin.kinetics.rate_evaluation` 统一 s⁻¹、m³/s、cm³/s、m⁶/s、cm⁶/s 语义与密度幂次，超温度域默认报错不静默外推。`atomic_dataset_solver` 在原始完整速率矩阵上报告归一化残差、丢弃行残差、守恒/非负/准中性验收；`cr_metrics` 对缺失键线、未定义比值和缺失主线显式标记得分并使其无法通过判据。`scripts/run_r11_architecture_closure.py` 将 5 个模型恢复至隔离资产根并以统一 CLI 复现参考工况，同时给出 SI/CGS 等价与 12 工况冻结证据。详见 [R1.1 架构收口报告](R1_1_ARCHITECTURE_CLOSURE_REPORT.zh.md)。

## 14. CR v1.3 定向高激发态研究路径（2026-12-25）

`scripts/run_crv13_spd_assembly.py` 从 CR v1.2 306 态基线构建 n=11–20 s/p/d 显式 FAC 模型（E15 433 态 / E20 560 态）、同数据归并约化模型（R15/R20，保留原超能级身份）与四类单因素通道替换模型（RR、辐射级联、电离+TBR、碰撞）；`scripts/run_crv13_analysis.py` 经统一核心求解/指标计算 12 工况、显式 vs 约化、单因素差值预算、截断/通道/归并/数据来源结构敏感性（非置信区间）与候选决策。FAC fast/RR/并行分块 CE 均为理论候选；本轮 CE 仅覆盖主导低态 g/4s/4p/5s/4d，完整 11 组低态 CE 为开放边界；原预算下显式/约化序列未优于 v1.2 的 6/12 严格域，故保留 v1.2 默认参考模型，不注册 v1.3 候选。详见 [CR v1.3 报告](CRV13_REPORT.zh.md)。

## 15. CR v1.3 M1 控制变量验证（2026-12-25）

`scripts/run_crv13_m1_controls.py` 在冻结 CR v1.3 数据上构造同源同截断显式序列（C10 300 → S15 430 → E20 560）与约化序列（C10 → R15 303 → R20 306），并在准中性工况中把“固定基线自洽 ne 下的原子动力学变化”与“模型自洽 ne 变化反馈”分离；同时做同截断显式/约化交叉验证与低态布居/关键线比/净通量对照。原预算下显式同源 0/12、约化同源 1/12，不优于 v1.2 的 6/12，保留 v1.2 默认模型；未新增 FAC、n>20 或外围模块。详见 [M1 报告](CRV13_M1_CONTROLS_REPORT.zh.md)。


## 16. CR v1.3 M2–M3 碰撞网络补全与物理收敛（2026-12-26）

`scripts/run_crv13_m2_channel_audit.py` 生成 B306/S15/E20/R15/R20（含 M2 模型）逐状态类×通道族覆盖矩阵与超能级拆除/重建审计；`scripts/fac_inputs/crv13_m2_ce_full.py`（经 `run_crv13_m2_ce_chunks.sh` 并行 5 个 n 段）计算 11 组低态→n=11–20 s/p/d 的 FAC CE（每块 5252 条）；`scripts/run_crv13_m2_mixing_evidence.py` 用 fast/chunk 基组态混合重叠确定 19p/20p J=0 的 4→4 状态映射；`scripts/run_crv13_m2_assembly.py` 装配 M2E20/M2E15 显式与 M2R20/M2R15 统计权重约化模型（`arspectwin.simulate.cr_superlevel_reduction`）并记录输入哈希；`scripts/run_crv13_m2_hh_screening.py` 以既有高态间速率中位数为上界代理筛选缺失高态间 CE 类；`scripts/run_crv13_m3_ionization_tbr_audit.py`、`run_crv13_m3_radiative_audit.py`、`run_crv13_m3_onefactor.py` 分别审计电离/TBR、辐射级联与单因素通道替换；`arspectwin.kinetics.exact_reduction` + `scripts/run_crv13_m3_exact_reduction_study.py` 给出不求逆的精确稳态块消元参照（仅验证，不进生产路径）；`scripts/run_crv13_m3_cutoff_regression.py` 在更新速率上重算 12 工况并分 A（n10→15）/B（n15→20）段报告，保持原 2pp/10% 预算与 v1.2 默认参考（`KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`）；`scripts/run_crv13_m2_m3_assets.py` 生成本地资产 SHA-256 清单并做隔离复制恢复校验。详见 [M2–M3 报告](CRV13_M2_M3_REPORT.zh.md)。

## 17. CR v1.3 M4 高态间定向碰撞、约化一致性与低能 DR 审计（2026-12-26）

`scripts/run_crv13_m4_missing_channel_priority.py` 对显式 Ar I 态的缺失激发对做对级枚举（93855 对）并按类对/能隙/下态布居/既有总损失占比给出 FAC 优先级代理（明示非测量贡献、非严格上界）；`scripts/fac_inputs/crv13_m4_ce_hh.py` 与 `crv13_m4_ce_hh_split.py` 计算 HI_BASE(86 态)↔HI_FG(144 态) 全部 12384 对 FAC CE（chunk 0/1 紧凑结构、chunk 2/3 三分组 73 级子结构，逐 (组态,2J) 能级数与 fast 结构零差异）；`scripts/run_crv13_m4_highhigh_assembly.py` 装配 M4E20/M4E15/M4R20/M4R15 模型（+24768 过程/模型）；`scripts/run_crv13_m4_control_sixgroup.py` 构造保留原 5 组并补齐 M2 相对其缺失全部过程（6 组 + 31 对旧组态→新 20p J=0 态）的控制模型，使 Unified−Control 仅替换重叠速率；`scripts/run_crv13_m4_reduction_audit.py` 量化超能级简并度/有效能量、28 个被移除非正能隙聚合跃迁与基组简并度变体；`arspectwin.kinetics.detailed_balance_evaluation` + `scripts/run_crv13_m4_detailed_balance.py` 在求值温度按详细平衡重建节点一致配对逆速率（聚合约化有效过程被节点检验自动排除；验证参考，不改生产求解器）；`run_crv13_m4_dr_low_energy_audit.py` 保持 Arnold 逐母态总率约束并不做末态分配；`run_crv13_m4_regression.py` 以 M4 模型重算原 12 工况（A/B 段、显式/约化、M2→M4 高态间 CE 效应、准中性反馈分离），保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`。详见 [M4 报告](CRV13_M4_REPORT.zh.md)。

## 18. CR v1.3 M5 公平截断对照、能级身份混合证据与修正模型审计（2026-12-26）

`scripts/run_crv13_m5_fair_cutoff.py` 构造注册 C10 + 与 M4 完全相同的 24768 条高态间 CE 的 `C10_n10_hh_fair`（300 态/42975 过程）并重跑 12 工况；`scripts/fac_inputs/crv13_m5_split_basis_probe.py` 在 WSL FAC 中重建 split 结构 BasisTable；`scripts/run_crv13_m5_level_identity.py` 比对紧凑/分组结构与 505 级 fast 结构的混合重叠，发现并闭合 split group-2 的 9g J=8 r2/r3 互换，并核验 38 个跨序块、打印公式/单位、bf/fb 参数顺序与 chunk1 全结构 vs 分组子结构速率；`scripts/run_crv13_m5_corrected_assembly.py` 生成修正模型 M5E20/M5E15/M5R20/M5R15（96 对/192 条过程变化，冻结 M4 不改）；`scripts/run_crv13_m5_detailed_balance_m4.py`、M3 精确消元 CLI（M5 模型）与 `scripts/run_crv13_m5_dr_audit_m4.py` 在修正模型上重算审计，DR 与 RR 按 ArII→ArI / ArIII→ArII 分解；保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`，不宣称 v1.3 收敛。详见 [M5 报告](CRV13_M5_REPORT.zh.md)。

## 19. CR v1.3 M6 高态碰撞数据闭合与统一模型回归（2026-12-26）

`scripts/run_crv13_m6_missing_priority.py` 在 M5E20 上重筛缺失对（81,471）并核对截断公共数据；`scripts/fac_inputs/crv13_m6_ce_spd.py`、`crv13_m6_ce_fg.py`、`crv13_m6_ce_fg_pair.py`、`crv13_m6_ce_fgspd.py`、`crv13_m6_ce_low.py` 与 `run_crv13_m6_*.sh` 在 WSL FAC 中分块计算 38,889 对（29 个源结构、可续算）；`scripts/run_crv13_m6_deviation_repair.py` 审计 498 对 ArII/ArIII 详细平衡偏离并以详细平衡重建退激发生成 M6A 修复模型；`scripts/run_crv13_m6_unified_assembly.py` 以混合重叠映射装配 M6E15/M6E20 并统计权重约化 M6R15/M6R20；`cr_superlevel_reduction.py` 增加可选 `drop_direction_conflicts`（丢弃并记录 R20 的 18 个超能级方向冲突聚合过程）与 `preserve_unmapped_processes`（保留 61,993 条非映射显式过程，含 24,768 条 M4 高态间与 19,018 条 M6 retained）；M6 新对中 24 个反转能序块按 `k_exc=(g_high/g_low) exp(-Δ/T) k_printed` 重建并反算核验（最大误差 4.0e-16）；`scripts/run_crv13_m6_regression.py` 重算 12 个模型 12 工况并给出公平 A/B 段、M5→M6、修复/新 CE 分离、通道批次边际影响、净通量相消诊断与剔除 <0.01 eV 近简并新对的敏感性模型；保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`，不宣称 v1.3 收敛。详见 [M6 报告](CRV13_M6_REPORT.zh.md)。

## 20. CR v1.3 M7 碰撞网络最终收口、约化/物理验收与 Ar II 尾部准备（2026-12-26）

`scripts/run_crv13_m7_model_control.py` 从 M6E20 修复旧 38 对反转详细平衡并直接裁剪 C10/E15 保证公共数据一致；`scripts/fac_inputs/crv13_m7_ce_spd_pair.py`、`crv13_m7_ce_spd_within_compact.py`、`crv13_m7_ce_low_extra.py`、`crv13_m7_ce_highprec.py`、`crv13_m7_ce_fg_same.py` 与 `run_crv13_m7_fac_fast.sh`/`run_crv13_m7_fg_same.sh` 在 WSL FAC 中以聚焦结构完成剩余 FG↔s/p/d 24,960、s/p/d 段内跨 n 13,520 + 同 n 3,250、FG 同组态 792、低态 4p–4p 45 共 42,567 对（低态剩余 15 对 FAC 无正速率块/零速率真实记录；n=19/20 含 19p+20p 旁观组态保持 J=0 混合映射集合）；`scripts/run_crv13_m6_unified_assembly.py` 的 `_structure_mapping` 增加可选 `auto_swap` 共享基重叠互换检测（M7 启用，默认关闭）；`scripts/run_crv13_m7_unified_assembly.py` 装配 M7E20/M7E15/M7R20/M7R15/M7C10；`scripts/run_crv13_m7_line_blocking.py` 以约束矩阵线性响应/伴随分解定位 Te1.5 ne1e17 阻塞线 rad:ArI:T12->ArI:T04；`scripts/run_crv13_m7_reduction_validation.py` 与 M3 精确消元 CLI 量化精确/统计约化误差与丢失交换通量；`scripts/run_crv13_m7_highprec_comparison.py` 以完整 261 级结构对照近简并速率；`scripts/run_crv13_m7_ar2_tail_preparation.py` 盘点 Ar II 激发态电离/RR/DR 尾部缺口；`scripts/run_crv13_m7_regression.py` 与 `run_crv13_m7_near_degenerate_sensitivity.py` 重算 12 工况、公平 A/B 段、通道边际影响、净通量相消与剔除 <0.01 eV 近简并敏感性；保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`，不宣称 v1.3 收敛。详见 [M7 报告](CRV13_M7_REPORT.zh.md)。

## 21. CR v1.3 M8 复合/电离尾部闭合、DR 终态约束与物理验收（2026-12-26）

`scripts/fac_inputs/crv13_m8_ar2_t03_ci.py` 记录了被拒绝的 3s3p6(T03) 密网格 FAC CI 探针（能级/阈值/终态不匹配）；`scripts/run_crv13_m8_ar2_ionization.py` 用 AKD-68 密网格联合 CI 按配置+2J+能量序闭合 21/35 个 Ar II 电离缺口态（4s 8、4p 13），保留 ArIII 分支份额、重建全部 63 条配对 TBR（含 akd87_tbr）并生成 M8E20_fac_ar2_ionization；`scripts/fac_inputs/crv13_m8_rr_tail.py` 与 `scripts/run_crv13_m8_rr_tail.py` 计算并规范化 n=21..26 s/p/d RR 尾部（简并度 6 归一，n=27..30 无束缚块边界，能级阈值畸变已披露）；`scripts/run_crv13_m8_dr_terminal_constraints.py` 在无 ADF09 态分辨数据下保持 Arnold 每母态总 DR 通量守恒并比较基态/低 4s/低 4p 统计分配情景；保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`，不宣称 v1.3 收敛。详见 [M8 报告](CRV13_M8_REPORT.zh.md)。

## 22. CR v1.3 M9 Ar I/Ar II 闭合可用版（2026-12-27）

`scripts/fac_inputs/crv13_m9_ce_spd_within_fullband.py` 与 `run_crv13_m9_spd_within_fullband.sh` 在 WSL FAC 中对 n=17..20 以 131 能级完整带结构重算同 n s/p/d 325 对 CE（n=11..16 复用同源完整带）；`scripts/run_crv13_m9_spd_internal_priority.py` 对全部 16,770 对 s/p/d 内部碰撞排序、与 focused 对比并替换同 n 3,250 对生成 M9 唯一显式模型；`scripts/run_crv13_m9_ionization_branch_tbr.py` 将 21 个闭合 Ar II 态分支到 FAC 密网格 Ar III 3p4 五终态并按统一阈值重建 105+105 条电离/TBR；`scripts/run_crv13_m9_tail_recombination.py` 量化 AKD-97 n=10–19 经验 RR 尾部、14 个电离缺口通量份额与 43 个激发 Ar II 复合母态通量上界；`scripts/run_crv13_m9_dr_sensitivity.py` 在 M9 模型上追加 DR 高显式态统计分配 D 情景并保持 Arnold 母态总率守恒；`scripts/run_crv13_m9_acceptance.py` 执行 12 工况、公平同源裁剪、离网格与瞬态验收；`scripts/run_crv13_m9_release.py` 注册 `crv13_m9_explicit_560`（显式研究候选，不改默认）、登记数据清单并验证隔离恢复与 `crv1_run` 统一入口端到端示例；`scripts/run_crv13_m9_assets.py` 与 `render_crv13_m9_report.py` 生成资产清单与报告。保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`，不宣称 v1.3 收敛。详见 [M9 报告](CRV13_M9_REPORT.zh.md)。

## 23. CR v1.3 M10 最后一次集中物理收口（2026-12-27）

`scripts/fac_inputs/crv13_m10_ce_spd_cross_fullband.py` 与 `run_crv13_m10_spd_cross_fullband.sh` 在 WSL FAC 中对 20 个跨 n s/p/d n 对使用 131 能级完整带结构重算 13,520 对 CE；`scripts/run_crv13_m10_spd_cross_fullband.py` 完成完整带/focused 对比、分批替换与关键工况影响；`scripts/run_crv13_m10_ar2_3d_gap.py` 用 AKD-68 密网格联合 CI 闭合 5 个主导 3d 缺口态并披露 5 条缺失分支；`scripts/run_crv13_m10_tail_variants.py` 审计 M9+M10 共 14 条零值缺失分支并构建 n>20 与 n>20+高-l 两个过程级尾部闭合变体；`scripts/run_crv13_m10_acceptance.py` 以同源截断 A/B 定义适用域，验证 LOS 0.05 m、BDF+增广积分瞬态、质量守恒与矩阵指数交叉核验；`scripts/run_crv13_m10_release.py` 注册 `crv13_m10_explicit_560`（显式研究候选，不改默认）、验证隔离及系统临时目录跨目录恢复与有限域/受限/离网格统一入口示例；`crv1_run.py` 与 `cr_metrics.py` 暴露/返回 `line_of_sight_m`；`scripts/run_crv13_m10_assets.py` 与 `render_crv13_m10_report.py` 生成资产与报告。保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`，不宣称 v1.3 收敛。详见 [M10 报告](CRV13_M10_REPORT.zh.md)。

## 24. McElroy 2024 Ar II 权威数据接入与受控单因素替换（2026-12-27）

`arspectwin.atomic.adf_parsers.parse_adf04_fixed_ityp3` 严格按固定列解析作者授权 ADF04 ITYP=3 数据（8 字符双能级索引、2+温度数个 8 字符字段：A+20 Υ+有符号 Born/Bethe 极限；有符号极限保留、无空白切分、无截面误读）；`arspectwin.atomic.data_hub` 新增 `mcelroy_ar2_2024_correct_bp_3` 资产记录与 `mcelroy_ar2_adf04_fixed` 适配（复用既有 registry/adapters/records/quality，不建平行架构），`CollisionStrengthData` 增可选 `born_bethe_limit`；`arspectwin.atomic.kinetic_adapters.adf04_fixed_rate_processes_from_parsed` 仅由 Υ 生成 SI Maxwellian 激发/退激发速率并验证详细平衡与简并度，跳过等能对并审计。`scripts/run_mcelroy_ar2_source_audit.py` 校验原始 SHA、计数、10000 K 手算、全原生详细平衡与 ColRadPy 交叉验证（记录 ColRadPy 负极限符号丢失发现）；`scripts/run_mcelroy_ar2_mapping_audit.py` 对 M10 原 45 个 Ar II 态逐态 LSJ/宇称/母项/NIST 能量审计（禁止序号匹配）并比较 NIST/McElroy A；`scripts/run_mcelroy_ar2_single_factor.py` 构建 45 态单因素统一 560 态模型并跑 12 工况/瞬态（结构审计 PASS，固定 2 pp/10% 回归验收 0/12，默认不变）；`scripts/run_mcelroy_ar2_250_state_comparison.py` 仅构建固定 Ar II 密度的 250 态内部 CR 对照与 45 态匹配块，不计算/不置零/不宣称 205 新态跨价态闭合，不晋升统一候选；`scripts/run_mcelroy_ar2_release.py` 稳定本地候选、注册 `crv13_mcelroy45_explicit_560`（explicit_research_candidate，无适用域证据绑定）、验证隔离/系统临时目录恢复与显式资产根入口；`scripts/render_mcelroy_ar2_report.py` 生成报告。默认保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（`crv12_306state`）。详见 [McElroy 2024 Ar II 报告](MCELROY_2024_AR2_REPORT.zh.md)。

## 25. R2 架构收口：统一模型入口、数据产品与 McElroy 科学证据（2026-12-27）

`arspectwin.simulate.cr_research` 新增注册表驱动的 `list_cr_research_models` 模型目录（角色、可用性、许可/DOI、hash、温度域/硬边界、求解模式、证据状态、警告）和统一的 `CRResearchResult` 扩展字段（关键线、主要可见线、model_scope、license_access）；`run_cr_research_spectrum` 校验模型支持的求解模式与硬温度域，所有模型警告来自注册表而非硬编码 ID。`backend/routers/scene_lab.py` 新增 `GET /api/scene-lab/virtual/coupled-cr/models` 并移除 research 模型白名单；CLI 新增 `cr-models`、`cr-restore`、`cr-package`，`cr-research` 与 API/前端工作台共用同一核心服务；`frontend/src/workspaces/virtual-experiments/CRResearchPanel.tsx` 动态读取模型目录并最小展示价态分数、关键线、源谱/仪器观测、适用域警告与完整 JSON 导出。`arspectwin.simulate.cr_model_registry` 增加本地-only hash-locked bundle `package_model_bundle` / `restore_model_bundle` 与恢复校验；`arspectwin.atomic.mcelroy_product` 及 `scripts/build_mcelroy_ar2_data_product.py` 构成 source→身份映射核验→Υ→SI 转换→数据集装配→校验→注册表/清单→bundle 的正式重放构建入口（历史 `scripts/run_mcelroy_ar2_*.py` 保留为审计证据，不是运行时依赖）。`scripts/run_r2_mcelroy_truncation.py` 绑定当前模型哈希重算同源 C10/E15/E20 12 工况截断验收；`scripts/run_r2_mcelroy_evidence.py` 完成 981/9 通道归因、关键线/详细平衡/插值审计与光谱/物种/上能级通量归因；`scripts/run_r2_250_internal_audit.py` 登记 250 态内部对照并审计等能对/极小 A/205 新态跨价态缺口与既有 45 态缺口；`scripts/verify_r2_integration.py` 验证 bundle 恢复、CLI/API/浏览器一致性与显式拒绝。默认保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（`crv12_306state`），`crv13_mcelroy45_explicit_560` 为优先显式研究候选，`crv13_mcelroy250_internal_ar2` 为 `internal_comparison_only`；详见 [R2 架构收口报告](R2_ARCHITECTURE_CLOSURE_REPORT.zh.md)。


## 26. R3.1 前端架构收敛与 CR 科研工作台整合（2026-12-28）

`frontend/src/app/navigation/workspaces.ts` 将五个一级工作区收敛为 `氩 CR 模拟`（默认）、`参数扫描与模型对照`、`光谱分析`、`数据与结果`、`系统与高级功能`；原 CR 理论光谱折叠面板 `frontend/src/workspaces/virtual-experiments/CRResearchPanel.tsx` 删除，不再保留重复功能入口。`frontend/src/hooks/workbenchState.ts` 的 `crResearch` 切片统一管理目录、选中模型、草稿、结果、保存运行、复算、同工况对照与参数扫描；参数编辑只标记 `stale` 并保留上次结果；浏览器持久化仅保存运行摘要（不含完整谱线），复算重新调用真实研究接口并核对模型、数据集哈希、条件身份与观测身份。`frontend/src/utils/crResearch.ts` 只做展示分组、表单约束与请求预检，不重算科学量；`arspectwin.simulate.cr_research.CRResearchModelInfo` 暴露 `temperature_nodes_eV` 作为冻结温度节点的唯一权威来源，并同步生成 TypeScript 类型。新增 `frontend/src/workspaces/cr-simulation/CRSimulationWorkspace.tsx`、`scan-compare/ScanCompareWorkspace.tsx`、`system-advanced/SystemAdvancedWorkspace.tsx` 与 `components/cr/*`；`components/spectrum/SpectrumChart.tsx` 升级为可悬停读数、缩放/拖拽/重置、线性/对数纵轴、多曲线叠加与峰值标记的定量光谱图。`光谱分析` 增加共享 CR 光谱与峰值/谱线查询页签，`数据与结果` 增加 CR 保存运行复算/导出/载入页签，`系统与高级功能` 保留系统状态、旧源谱合成、旧虚拟实验与合成 CR 测试夹具。详见 [R3.1 前端收敛报告](R3_1_FRONTEND_CONVERGENCE.zh.md)。

## 27. R3.1.1 CR 工作台可靠性、完整归档与科学对照语义（2026-12-28）

`frontend/src/utils/spectrumData.ts` 以循环/归约计算轴域与纵轴范围，单调轴使用二分查找可视范围与悬停索引，绘图路径按像素列 min/max 包络采样并保留峰值/弱线/断点；`SpectrumChart.tsx` 缓存路径并在悬停时只更新参考线与读数，线性/对数轴对零值、负值、`NaN`/`Infinity` 有显式行为，图例支持曲线显示隐藏。`backend/cr_research_archive.py` 在受控 `runs/cr_research/<12hex>` 保存完整 `request.json`、`result.json` 和哈希绑定 `manifest.json`（清单摘要/质量字段与结果逐字段交叉校验），保存端点先重算权威结果并核对身份/数值/质量后才归档，提供保存/列表/详情/验证/删除/受控下载并接入统一 `cr_research` 运行索引与 `UnifiedRunManifest`（复用归档完整性校验）；验证端点重跑真实模型并分别比较身份、数值输出、质量/证据与来源/解析模式，前端仅在全部要求通过后更新保存元数据，异常记录独立保存且不覆盖原归档；保存按结果身份键控、归档加载使用独立序号并可被新计算/结果中止，迟到响应不覆盖新状态。`frontend/src/state/crResearchState.ts`、`frontend/src/controllers/crResearch.ts`、`frontend/src/utils/crWorkflow.ts` 分别承接状态 reducer、请求/归档/验证控制器和扫描/对照计划及导出记录；扫描计划共享契约支持固定密度 Te/ne 与准中性 Te（使用后端返回 ne），明确拒绝准中性固定 ne；对照计划强制 model_scope/密度含义一致并保存逐模型独立 `condition_identity`/`observation_identity`，仅同网格叠加。默认模型严格服从 `default_model_id`，精确数值经 round-trip 字符串传递。详见 [R3.1.1 报告](R3_1_1_CR_WORKBENCH_RELIABILITY.zh.md)。
