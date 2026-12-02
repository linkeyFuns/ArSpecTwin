# 软件架构与模块边界

> 中文版 2026-12-02 重写，依据实际代码核对，不再只描述目标分层。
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

上表是**目标状态**，不是当前状态。按实际 import 核对：

- `atomic`、`spectra` 是干净叶子，只依赖 `schemas`；
- 其余 9 个包（`datasets`、`experiment`、`identifiability`、`infer`、`instrument`、
  `kinetics`、`learn`、`platform`、`simulate`）构成一个**强连通组**，任意两包可互通；
- `gates`、`review` 只向下依赖，无反向引用。

这不是"设计失败"，而是历史演进的结果：每个阶段新增的分析、导出、页面能力都直接
挂在已有的物理模块旁边，而不是抽新层。接管时按**实际依赖**理解，不要按 IAU 式的分层图理解。

模块级（单文件 import）无环，因此顶层 import 是安全的；问题只在包级。

## 2. 代码规模的实际构成

| 项目 | 实测 |
|---|---|
| `src/arspectwin` 子包 | **13 个**（另有根级 `cli.py` 4550 行、`schemas.py`） |
| `.py` 文件 | 386 |
| 真正做数值计算的模块 | **不到 40 个**（约 9%） |
| 其余 | 一次性科研流水线、产物校验、只读展示、CLI 编排 |
| 测试 | 353 个 `test_*.py`，收集 **3151** 个用例 |

结论：**这是一个"小计算核 + 大脚手架"的结构**。改物理只涉及少数文件，
改流程会牵动大量清单与页面。

## 3. 十三个子包的职责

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

## 5. 契约约定

全库 403 个 `frozen dataclass`、260 个 pydantic 模型、0 个 TypedDict、3 个 Protocol。

**约定：pydantic = 磁盘/清单契约；dataclass = 内存中的数值包。**

核心契约集中在 `schemas.py`（所有包都依赖的基类 `StrictModel`，`extra="forbid"`、`frozen=True`）：

| 类型 | 物理含义 |
|---|---|
| `AtomicSnapshot` / `AtomicLevel` / `Transition` / `SourceRecord` | 有版本的能级-跃迁台账，逐条绑定来源与哈希 |
| `WavelengthMedium` / `WavelengthKind` | 空气/真空介质、观测/里兹波长，跨模块匹配的硬约束 |
| `GeneralSpectrometerModel` | 全 SI 米制的仪器参数 |
| `RateSystem` / `PopulationSolution` | `dn/dt = M n + source` 的装配与解（含残差、条件数、秩） |
| `ObservationPacket` | 无真值、无预测的观测包（`truth_policy` 强制） |

## 6. 已知的层级违规（供重构参考，非当前任务）

| 违规 | 位置 | 说明 |
|---|---|---|
| 仪器层依赖反演层 | `instrument/line_tail_comparison.py:7` | 只为借用一个常数 |
| 动力学层依赖学习层与平台层 | `kinetics/stepwise_input.py:27-28` | 借用 `pin` 与 `no_links` |
| 物理前向函数住在反演包 | `infer/m1_response_tilt_mismatch.py:104` | 导致 `simulate → infer` 无法切断 |
| 通用工具住在最高层 | `platform.m1_native_jobs.atomic_json/now`、`learn.m1_frozen_predictor.pin/digest` | 缺 `common` 层，造成"工具引力"反向依赖 |
| 同层双向 | `experiment/calibration_request.py` ↔ `instrument/config.py` | L4 内部互环 |

重构建议（未执行、需审批）：先抽 `arspectwin.common`（canonical/digest/pin/no_links），
再切断 `instrument → infer` 与 `kinetics → learn/platform`，最后处理 `simulate ↔ infer`。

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

- `spectra/transfer.py::propagate_uniform_slab` **没有任何生产路径调用**，仅测试使用。
  正演链全部是光学薄、无自吸收。
- `simulate/m1.py::simulate_m1_observation` 是遗留参考实现，只被 `__init__.py` 再导出，
  无生产调用者。生产路径是 `atomic_m1_spectrum + simulate_general_spectrometer`。

## 8. CLI 结构

`cli.py` 单文件 4550 行、185 个命令，9 个分组：`data`(8)、`instrument`(5)、`model`(9)、
`simulate`(**152**)、`experiment`(6)、`gate`(1)、`review`(1)、`audit`(2)、根命令 `info`(1)。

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

隔离方案见 [TASKS.md](../TASKS.md) B3。以上计数是 2026-12-02 的本机记录，换机器或
增减用例后须重新实测。
