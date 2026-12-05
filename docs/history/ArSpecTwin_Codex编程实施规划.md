# ArSpecTwin：低温氩等离子体光谱模拟与智能反演编程实施规划

> 文档性质：面向 Codex 协作开发的可执行软件与研究规划  
> 版本：v1.0.0  
> 日期：2026-09-11  
> 计划周期：12 个月，可按实际开题日期整体平移  
> 输入依据：《低温氩等离子体光谱模拟与智能反演研究方案》v2.0.0  
> 项目代号：`ArSpecTwin`

---

## 1. 执行结论

本项目具备实现条件，但首年应以“可信的最小科研闭环”为目标，不以通用平台或商业产品为验收条件。

首年主线固定为：

```text
可追溯 Ar I 数据
→ M0/M1 本征谱基线
→ 仪器数字孪生
→ 最小 4s–4p 碰撞–辐射模型
→ WLS/MAP 反演
→ 可辨识性分析
→ 跨工况、跨日期盲测
→ 论文与复现包
```

首年核心目标不是从一张归一化光谱中同时给出所有等离子体参数，而是回答：

> 在给定谱段、分辨率、信噪比、标定条件和物理假设时，哪些参数可以被可靠约束，哪些参数只能给出区间，哪些参数不可辨识。

### 1.1 首年最低成功线

1. 冻结 8–12 条 Ar I 目标谱线及其数据快照。
2. 完成 M0/M1、本征谱和仪器模型，并通过解析极限与回归测试。
3. 完成基态—4s—4p 最小稳态 CR 模型。
4. 完成 WLS、MAP、Jacobian/SVD 和 profile likelihood。
5. 完成不少于 30 个独立工况、3 个实验日期、每工况至少 3 次重复的实验数据采集。
6. 按工况或批次划分开发、验证和盲测集，盲测占约 20%。
7. 形成可安装 Python 包、可追踪数据、自动测试和论文关键图复现命令。

### 1.2 条件性扩展

以下功能只有在主线通过阶段门后才实施：

- 完整贝叶斯后验采样；
- JAX/GPU 加速；
- 神经网络代理或 SBI；
- Ar II、时间分辨余辉和更高能级；
- GUI、云服务和商业发行。

---

## 2. 研究与软件边界

### 2.1 首年研究对象

- 体系：纯 Ar 低温等离子体；
- 光谱：Ar I 4p→4s 可见—近红外多谱线；
- 正演：M0/M1 基线、最小 M2 reduced CR、仪器模型；
- 反演：相对上能级布居、有效激发温度、部分仪器 nuisance，以及经过可辨识性验证的条件参数；
- 验证：合成回收、公开物理量核对、实验开发集、验证集和冻结盲测集。

### 2.2 不作为首年承诺

- 通用多元素全谱模拟；
- 全三维 PIC-MCC—CR—辐射输运耦合；
- 从归一化 Ar I 单谱唯一反演 \(T_e\)、\(n_e\)、\(E/N\) 和亚稳态密度；
- 在没有绝对标定或独立诊断时宣称绝对布居或电子密度；
- 在没有数据权利审查时打包、发布或商业化第三方数据库；
- 在没有实验盲测时把合成数据精度作为实际诊断精度；
- 把 AI 生成代码或 AI 输出作为物理真值。

### 2.3 科学解释红线

1. \(T_{\mathrm{exc}}\) 不自动等于 \(T_e\)。
2. 光学薄、自吸收可忽略和视线均匀等假设必须有证据或敏感性分析。
3. 不把仪器漂移、响应误差或饱和解释为等离子体状态变化。
4. 参数不可辨识时报告退化、区间或上限，不强制输出单值。
5. 所有结果必须绑定软件、模型、数据、校准和配置版本。

---

## 3. 总体软件架构

```mermaid
flowchart LR
    A[原子与碰撞数据快照] --> B[速率系数与 reduced CR]
    B --> C[能级布居与本征线谱]
    C --> D[仪器数字孪生]
    D --> E[合成谱或实验观测]
    E --> F[WLS / MAP / Bayes]
    F --> G[可辨识性与不确定度]
    G --> H[盲测、消融与论文图]

    I[版本与来源清单] -.约束.-> A
    I -.约束.-> E
    I -.约束.-> H
```

### 3.1 分层原则

| 层 | 职责 | 禁止事项 |
|---|---|---|
| 数据层 | 导入、校验、单位、来源和快照 | 核心算法直接读取任意格式原始文件 |
| 物理层 | 速率、CR、线辐射和线型 | 混入绘图、磁盘路径或全局配置 |
| 仪器层 | 波长、ILSF、响应、噪声和饱和 | 修改本征谱真值或隐藏数据裁剪 |
| 推断层 | 似然、先验、优化、采样 | 绕过 forward model 使用测试真值 |
| 验证层 | QC、benchmark、盲测和报告 | 自动丢弃失败样本 |
| 工作流层 | CLI、配置、复现和批处理 | notebook 成为唯一执行入口 |

### 3.2 推荐技术栈

| 用途 | 首选 | 说明 |
|---|---|---|
| 语言 | Python 3.12 | 固定小版本并锁定依赖 |
| 数值计算 | NumPy、SciPy | 首先建立透明的 CPU 参考实现 |
| 表格 | pandas 或 Polars | 项目初始化时二选一 |
| 标注数组 | xarray | 保存波长、样本和参数坐标 |
| 数据存储 | HDF5 或 Zarr | 小规模验证后再固定一种主格式 |
| 配置/schema | Pydantic、YAML | 配置加载后转为不可变对象 |
| 优化 | `scipy.optimize` | WLS、最小二乘和 MAP 基线 |
| Bayes | PyMC + ArviZ | 只在 M9 阶段门通过后加入 |
| CLI | Typer | 所有论文工作流必须可由 CLI 重放 |
| 绘图 | Matplotlib | 统一论文样式与导出元数据 |
| 测试 | pytest、Hypothesis | 单元、性质、物理、集成和回归测试 |
| 质量 | Ruff、mypy | CI 中强制执行 |

首版不引入 JAX。只有 profiling 证明正演或 Jacobian 是主要瓶颈，且 CPU golden tests 已稳定后，才增加可选 JAX 后端。

---

## 4. 推荐仓库结构

```text
arspectwin/
├── pyproject.toml
├── README.md
├── CHANGELOG.md
├── AGENTS.md
├── CITATION.cff
├── LICENSE
├── THIRD_PARTY_NOTICES.md
├── configs/
│   ├── models/
│   ├── instruments/
│   ├── experiments/
│   └── inference/
├── data/
│   ├── raw/                    # 只读；默认不进入发行包
│   ├── processed/
│   ├── calibration/
│   └── manifests/
├── src/arspectwin/
│   ├── atomic/                 # 能级、跃迁、截面、来源
│   ├── kinetics/               # 速率表、CR 矩阵、布居求解
│   ├── spectra/                # 线辐射、线型、本征谱
│   ├── instrument/             # 波长、ILSF、响应、噪声、饱和
│   ├── simulate/               # 设计采样、批量生成、分层输出
│   ├── infer/                  # WLS、MAP、Bayes
│   ├── identifiability/        # Jacobian、SVD、profile、Fisher
│   ├── validation/             # QC、指标、盲测、消融
│   ├── plotting/               # 统一科研绘图
│   └── cli.py
├── tests/
│   ├── unit/
│   ├── physics/
│   ├── integration/
│   ├── regression/
│   └── fixtures/
├── workflows/                  # 可重复运行的命令和配置
├── notebooks/                  # 仅用于探索
├── docs/
│   ├── provenance/
│   ├── decisions/
│   └── ai_usage/
└── reports/
    ├── figures/
    └── tables/
```

### 4.1 仓库纪律

- 原始数据进入 `data/raw/` 后只读，不原位清洗或覆盖。
- notebook 只能调用 `src/arspectwin/` 中的公共函数。
- 论文图必须由版本化配置和命令生成。
- 发布过的数据、校准和模型版本禁止原位替换。
- 第三方数据默认只保存 manifest 和用户侧导入适配器。

---

## 5. 数据契约与追溯

### 5.1 原子数据记录

每条能级或跃迁至少包含：

```yaml
record_id: string
species: Ar I
upper_level_id: string
lower_level_id: string
wavelength_value: float
wavelength_unit: nm
wavelength_medium: air | vacuum
einstein_a_s-1: float
einstein_a_uncertainty: float | null
upper_energy_eV: float
lower_energy_eV: float
upper_degeneracy: int
source_id: string
source_version: string
access_date: YYYY-MM-DD
source_hash: string
license_status: reviewed | restricted | unknown
```

不得仅依靠人类可读的 Paschen 名称连接能级；必须分配稳定内部 ID，并保存显示名称映射。

### 5.2 碰撞与速率表记录

```yaml
process_id: string
initial_state_id: string
final_state_id: string
process_type: excitation | deexcitation | ionization | loss
threshold_eV: float
cross_section_source: string
eedf_model: string
gas_composition: object
gas_temperature_K: float
reduced_field_Td: array
rate_coefficient_m3_s: array
solver_name: string
solver_version: string
input_hash: string
output_hash: string
```

首版把 BOLSIG+ 或其他 Boltzmann 求解结果视为外部、带版本的速率表，不自行重写完整求解器。

### 5.3 实验观测记录

每条谱至少绑定：

- `experiment_id`、`condition_id`、`replicate_id` 和采集时间；
- 压力、功率、流量、气体批次、几何和放电模式；
- 曝光、平均次数、增益、光纤/狭缝/光栅配置；
- `calibration_id`、暗场、背景和响应版本；
- 原始文件哈希、操作者和装置变更记录；
- 饱和、坏点、宇宙线、低 SNR 等质量标志；
- 数据集角色：`development`、`validation` 或 `blind_test`。

### 5.4 统一结果身份

每个正演或反演结果必须保存：

```yaml
software_version: string
git_commit: string
model_version: string
data_snapshot: string
calibration_id: string
config_hash: string
random_seed: int | null
created_at: datetime
runtime_environment: object
```

---

## 6. 核心模块与接口

### 6.1 `atomic`：可追溯数据层

建议公共接口：

```python
load_atomic_snapshot(path) -> AtomicDataset
load_cross_section_snapshot(path) -> CrossSectionDataset
validate_atomic_dataset(dataset) -> ValidationReport
select_lines(dataset, selection) -> LineSet
```

验收：

- 波长介质、能量和单位明确；
- 跃迁上下能级均可解析；
- 重复 ID、非正 \(A\) 系数和不可能能级差被拒绝；
- 快照内容哈希稳定；
- 受限或未知权利的数据不能进入发布数据包。

### 6.2 `spectra`：M0/M1 本征谱

建议公共接口：

```python
line_emissivity(population, transition, geometry) -> Quantity
voigt_profile(wavelength, center, sigma, gamma) -> Array
integrate_pixels(profile, pixel_edges) -> Array
intrinsic_spectrum(populations, lines, grid, broadening) -> Spectrum
boltzmann_population(levels, excitation_temperature, scale) -> Array
```

实现规则：

- 连续线型先归一化，再进行像素积分；
- 明确 Gaussian 宽度是标准差还是 FWHM；
- 明确 Lorentzian 宽度约定；
- 不用采样点求和代替像素积分而不做收敛测试；
- SI 单位在核心内部统一，展示层可转换为 nm、eV 等科研常用单位。

### 6.3 `kinetics`：最小 CR

建议公共接口：

```python
rate_coefficient(cross_section, eedf) -> float
interpolate_rate_table(table, reduced_field) -> Array
assemble_rate_matrix(states, processes, conditions) -> RateSystem
solve_population(system, constraints) -> PopulationSolution
steady_state_residual(system, population) -> Array
```

稳态模型禁止直接无检查地执行 `inverse(M) @ s`。求解器必须显式处理：

- 粒子数归一化或给定总密度；
- 闭合网络造成的零特征值；
- 源汇和壁面/扩散损失；
- 矩阵尺度差异与条件数；
- 非负性、稳态残差和守恒误差。

### 6.4 `instrument`：仪器数字孪生

建议公共接口：

```python
map_wavelength(pixel, calibration) -> Array
apply_ilsf(spectrum, ilsf_model) -> Spectrum
apply_response(spectrum, response_curve) -> Spectrum
expected_counts(spectrum, acquisition) -> Array
sample_detector(expected, detector, rng) -> Observation
apply_saturation(counts, detector) -> Observation
```

提供两种模式：

- `deterministic`：输出期望计数，用于梯度、回归和无噪声测试；
- `stochastic`：显式接收随机数生成器，用于合成数据。

### 6.5 `infer`：统一反演

建议公共接口：

```python
predict(parameters, context) -> ObservationPrediction
negative_log_likelihood(parameters, observation, context) -> float
fit_wls(observation, model, initial, bounds) -> FitResult
fit_map(observation, model, priors, initial) -> FitResult
sample_posterior(observation, model, priors, options) -> PosteriorResult
```

规则：

- 所有必须为正的参数采用对数参数化；
- 概率、逃逸因子等有界参数采用稳定的有界变换；
- nuisance 参数和物理参数在结果中分组保存；
- 优化失败、触边界和多初值不一致必须成为显式状态；
- 不以单次局部优化成功代替全局可辨识性证据。

### 6.6 `identifiability`：辨识边界

建议公共接口：

```python
finite_difference_jacobian(model, parameters, scales) -> Array
standardized_sensitivity(jacobian, parameter_scales, data_scales) -> Array
svd_diagnostics(jacobian, covariance) -> IdentifiabilityReport
profile_likelihood(parameter, grid, fit_context) -> ProfileResult
fisher_information(jacobian, covariance) -> Array
```

报告至少包括：

- 标准化灵敏度；
- 加权 Jacobian 奇异值；
- 条件数与近零方向；
- 参数相关或退化组合；
- profile likelihood 区间和开区间；
- 对 SNR、谱段、分辨率和校准误差的敏感性。

---

## 7. 测试与科学验证

### 7.1 测试分层

| 层级 | 内容 | 运行频率 |
|---|---|---|
| 单元测试 | 纯函数、schema、插值、单位、异常 | 每次提交 |
| 性质测试 | 非负性、归一化、单调性、确定性 | 每次提交 |
| 物理测试 | 守恒、分支比、详细平衡、解析极限 | 每次提交 |
| 集成测试 | 数据→CR→光谱→仪器→反演 | 每次合并 |
| Golden 回归 | 固定输入的 CPU 参考输出 | 每次合并 |
| Benchmark | 公开量级、合成真值和高保真对照 | 每个版本 |
| 实验验证 | 开发、验证和冻结盲测 | 阶段门 |

### 7.2 最低物理测试矩阵

| 对象 | 必测性质 |
|---|---|
| Voigt | 非负、积分为 1、Gaussian/Lorentzian 极限 |
| 像素积分 | 总面积守恒、网格加密收敛 |
| 分支跃迁 | 同一上能级的线强比符合 \(A/\lambda\) 关系 |
| 仪器卷积 | 响应为 1 时卷积前后面积一致 |
| Poisson 噪声 | 大样本均值和方差接近期望计数 |
| 饱和模型 | 单调、上限明确、饱和点产生 mask |
| CR 矩阵 | 符号约定、守恒、稳态残差、解非负 |
| 速率插值 | 节点精确、边界策略明确、不静默外推 |
| WLS/MAP | 无噪声合成参数可回收 |
| Jacobian | 与更小步长或独立差分结果一致 |
| 批量仿真 | 相同 seed 完全重现，不同 seed 不重复 |

### 7.3 初始数值门槛

以下门槛用于启动项目，后续可通过 ADR 修改，但不得静默放宽：

- 归一化线型面积误差：`< 1e-8`；
- 稳态相对残差：`< 1e-9`，同时报告绝对残差；
- 无噪声合成回收：参数相对误差 `< 1e-4`，不可辨识参数除外；
- CPU golden regression：相对误差 `< 1e-10` 或记录平台容差；
- 固定 seed 的批量数据：元数据和数组哈希一致；
- 发布前测试：全通过且无未解释的 `xfail`。

这些门槛不是实验精度声明，只是软件数值质量门。

---

## 8. 数据生成与反演策略

### 8.1 合成数据规模

| 数据集 | 数量 | 用途 |
|---|---:|---|
| `tiny` | 10–50 | CI 与端到端冒烟测试 |
| `debug` | 100–500 | 人工检查和故障定位 |
| `benchmark` | 2,000–5,000 | 算法比较和消融 |
| `full` | \(10^4\)–\(10^5\) | 论文分析和可选代理训练 |
| `audit` | full 的 0.1%–1% + 全部失败样本 | 保存中间状态和求解诊断 |

参数空间使用 Sobol 或 LHS 设计，并经过物理约束筛选。禁止所有参数互相独立地做简单均匀采样。

### 8.2 反演升级顺序

```text
线强比与 Boltzmann 图
→ WLS
→ MAP
→ Jacobian/SVD
→ profile likelihood
→ 条件性贝叶斯后验
→ 条件性代理或 SBI
```

只有满足以下全部条件才进入代理模型：

1. forward model 已冻结版本并通过物理测试；
2. 目标参数在研究域中至少局部可辨识；
3. CPU forward 的耗时确实阻碍推断；
4. 代理在独立合成集、OOD 集和实验残差上均有验收标准；
5. 代理失效时可以回退到 CPU 参考模型。

---

## 9. 十二个月实施路线

### M1：范围、仓库与数据契约

交付：

- Python 包脚手架、CI、质量工具和 `AGENTS.md`；
- Ar I 候选线清单及筛选理由；
- 原子、碰撞、校准和实验 schema；
- 数据来源、权利状态和哈希清单；
- 实验协议 `EXP-AR-v1.0.0`。

退出条件：目标线、波长约定、参数边界和数据格式均冻结。

### M2：M0 线谱与标定基础

交付：

- 线辐射、Voigt 和像素积分；
- 波长标定、ILSF、暗场和响应数据结构；
- 单元、性质和物理测试；
- 软件 `0.1.0`。

退出条件：线位置、面积、分支比和卷积测试通过。

### M3：M1 与仪器数字孪生

交付：

- Boltzmann 相对布居和 \(T_{\mathrm{exc}}\) 基线；
- 响应、计数、Poisson/读出噪声、饱和和 mask；
- 100–500 条 debug 合成谱；
- WLS 合成回收；
- 软件 `0.2.0`。

退出条件：M0/M1 + 仪器端到端闭环通过。

### M4–M5：最小 M2 reduced CR

交付：

- 速率表适配器；
- 基态—4s—4p 状态与过程清单；
- CR 矩阵装配、约束和稳态求解；
- 过程开关、敏感性和消融；
- 模型 `ar-cr-0.2.0`。

退出条件：守恒、稳态、非负、极限和独立量级核对通过。

### M6：批量仿真与正演阶段门

交付：

- Sobol/LHS 参数设计；
- `tiny`、`debug`、`benchmark` 和首版 `full`；
- QC、失败样本保留和 `DATA_CARD.md`；
- 软件 `0.3.0`、数据 `ar-sim-0.1.0`。

阶段门 G2：若 M2 不能解释实验主要趋势，暂停 Bayes、ML 和加速，优先修正状态集、仪器模型或实验假设。

### M7–M8：MAP 与可辨识性

交付：

- WLS/MAP、多初值和失败诊断；
- Jacobian、SVD、Fisher 和 profile likelihood；
- SNR、分辨率、谱段、响应误差的辨识地图；
- 软件 `0.4.0`。

退出条件：明确列出可辨识、条件可辨识和不可辨识参数。

### M9：不确定度阶段门

交付：

- nuisance 联合反演；
- 截面、\(A\) 系数和标定不确定度传播；
- 条件性 PyMC/ArviZ 后验、PPC、SBC 和 coverage；
- 许可与产品化差距 ADR；
- 软件 `0.5.0`。

阶段门 G3：若后验不收敛或 coverage 不合格，论文主线改为 MAP + profile + 可辨识边界，不用代理掩盖问题。

### M10：实验冻结与条件扩展

交付：

- 完成开发集和验证集分析；
- 冻结盲测工况、配置、数据哈希和评价指标；
- 仅在有明确收益时增加 JAX 或代理；
- 独立实现与来源审计。

### M11：一次性盲测

交付：

- 跨日期、跨工况盲测；
- bias、RMSE、coverage、残差和失败案例；
- M1/M2、仪器层级、亚稳态和逃逸因子消融；
- `0.6.0-rc.1`。

盲测后不得把失败样本移回训练集重新宣称盲测。若模型修改，必须建立新版本和新的确认性数据。

### M12：论文与复现包

交付：

- 论文完整初稿；
- 一键生成关键图和表的工作流；
- 环境锁、配置、数据 manifest 和校验和；
- `paper-ar-v0.1.0` 与软件 `0.6.0`；
- 第三方复现记录。

---

## 10. 前八周 Codex 任务清单

每项任务应对应一个 issue 和一个小提交，避免一次生成整个项目。

| 周 | Codex 任务 | 人工验收重点 |
|---|---|---|
| W1 | 建立包结构、CI、lint、type check、pytest | 依赖最小化、命令可运行 |
| W1 | 定义原子数据和实验数据 Pydantic schema | 字段、单位、缺失值和版本规则 |
| W2 | 实现原子快照加载、校验和哈希 | 数据来源和波长约定逐条核对 |
| W2 | 实现归一化 Voigt 与测试 | 宽度定义、解析极限、面积误差 |
| W3 | 实现像素积分和本征谱 | 网格收敛、峰位与面积 |
| W3 | 实现分支比和 Boltzmann 合成测试 | 不把 \(T_{\mathrm{exc}}\) 写成 \(T_e\) |
| W4 | 实现波长标定与 ILSF 接口 | 协方差、外推和多波长变化 |
| W4 | 实现响应、背景、计数和噪声 | 单位链、随机种子、饱和 mask |
| W5 | 实现端到端 M1 合成配置 | 每个结果绑定版本和哈希 |
| W5 | 实现 WLS 合成回收 | 多初值、边界和失败状态 |
| W6 | 定义最小 CR 状态/过程 schema | 物理过程和来源逐项人工确认 |
| W6 | 实现速率表加载与插值 | 禁止静默外推 |
| W7 | 实现 CR 矩阵装配 | 正负号、守恒和源汇约定 |
| W7 | 实现带归一化约束的稳态求解 | 奇异性、条件数、非负性 |
| W8 | 完成 CR→谱→仪器集成测试 | 与 M1 极限和手算小系统对比 |
| W8 | 生成首个小型 benchmark 报告 | 同时展示成功与失败样本 |

---

## 11. Codex 协作规范

### 11.1 每个任务的输入模板

```markdown
## 物理目的
说明该模块回答什么问题。

## 输入与输出
列出字段、shape、dtype、单位和有效范围。

## 公式与假设
给出公式、符号定义、适用条件和来源。

## 实现边界
说明允许的依赖、性能目标和不做的内容。

## 验收测试
列出解析极限、物理性质、数值容差和失败行为。

## 追溯要求
列出必须保存的版本、配置、来源、hash 和 seed。
```

### 11.2 推荐工作循环

```text
人工定义物理规格
→ Codex 编写测试
→ 人工审核测试是否代表正确物理
→ Codex 编写最小 CPU 实现
→ 自动测试与静态检查
→ 人工检查公式、单位、数据权利和结果数量级
→ benchmark
→ 提交 Git 和记录决策
```

### 11.3 `AGENTS.md` 应包含的长期约束

1. 不编造原子、截面、校准或实验数据。
2. 外部物理数据必须附来源、版本、访问日期和哈希。
3. 核心内部使用统一单位；单位变化必须更新 schema 和测试。
4. \(T_{\mathrm{exc}}\) 不得称为电子温度。
5. 新物理过程必须提供开关、测试和消融结果。
6. 失败样本不得自动删除或静默替换。
7. notebook 不得复制核心算法。
8. 未运行的代码不得描述为已验证。
9. 性能优化不得改变 CPU golden 输出而无版本说明。
10. 对第三方代码或数据的使用必须先通过来源和许可审查。

---

## 12. 阶段门与停止规则

| Gate | 时间 | 通过条件 | 未通过时的动作 |
|---|---|---|---|
| G1 数据与 M1 | M3 | 线表、M0/M1、仪器与合成回收通过 | 缩小线集，修正单位/数据/标定 |
| G2 M2 正演 | M6 | CR + 仪器解释主要趋势，测试稳定 | 暂停 ML/Bayes，修正物理或限定工况 |
| G3 反演可信度 | M9 | 关键参数可辨识，区间或 coverage 合格 | 转为可辨识边界与实验设计论文 |
| G4 盲测冻结 | M10 | 数据、代码、配置和指标冻结 | 解决复现问题后再冻结 |
| G5 论文发布 | M12 | 关键图可在全新环境复现 | 不投稿，先修复复现链 |
| G6 产品立项 | 论文后 | 用户、权利、维护和安全条件成立 | 原型归档，不强行产品化 |

### 12.1 明确停止扩展的信号

- M2 尚不能稳定解释线强主要趋势；
- Jacobian 显示目标参数长期处于近零奇异方向；
- 实验批间漂移大于目标工况效应；
- 绝对标定不确定度使 \(n_e\) 或绝对布居结论失效；
- 代理模型只改善合成随机划分，不改善 OOD 或实验验证；
- 新功能无法提供超过其复杂度和验证成本的科学收益。

---

## 13. 主要风险与工程应对

| 风险 | 可观测信号 | 工程应对 |
|---|---|---|
| 能级映射错误 | 峰位或分支比异常 | 稳定内部 ID、快照测试、人工逐线核对 |
| 空气/真空波长混用 | 系统性峰位偏差 | schema 强制 `wavelength_medium` |
| CR 矩阵奇异 | 解对微小扰动剧烈变化 | 显式约束、尺度化、条件数和残差报告 |
| 截面来源差异 | 不同数据集推断结果明显分离 | 数据集作为模型维度做敏感性传播 |
| 仪器漂移 | 跨日期残差呈结构变化 | 每批绑定校准、nuisance 和漂移告警 |
| 数据泄漏 | 合成指标异常高 | 按工况/批次拆分和自动泄漏检查 |
| 随机不可复现 | 相同配置输出变化 | 所有随机入口显式传递 RNG |
| Bayes 计算过慢 | 有效样本量低、诊断失败 | 缩减参数、缓存、先 profile，最后才加速 |
| AI 代码物理错误 | 测试通过但数量级异常 | 人工物理审查与独立 benchmark |
| 数据不可分发 | 发布包出现受限文件 | 适配器模式、manifest 与发布扫描 |

---

## 14. 最终交付物

### 14.1 科研交付

- 冻结的 Ar I 线集和原子/碰撞数据清单；
- M0/M1/M2 正演模型及假设说明；
- 仪器标定模型与不确定度；
- 可辨识性地图、profile likelihood 和不确定度结果；
- 跨日期、跨工况盲测与失败案例；
- 论文初稿和复现实验包。

### 14.2 软件交付

- 可安装的 `arspectwin` Python 包；
- 配置驱动的 CLI；
- 自动测试、类型检查和静态检查；
- 版本化 schema、数据快照、校准和模型；
- CPU golden regression；
- 一键生成论文关键图表的工作流；
- 数据卡、模型卡、变更日志和第三方声明。

### 14.3 推荐 CLI 终态

```bash
arspec data validate configs/data/ar_lines.yaml
arspec calibration validate configs/instruments/spec01.yaml
arspec simulate run configs/simulate/benchmark.yaml
arspec infer map configs/inference/case001.yaml
arspec identify profile configs/inference/case001.yaml
arspec validate blind configs/validation/blind_v1.yaml
arspec reproduce paper-ar-v0.1.0
```

---

## 15. 首次开发启动条件

开始编码前，应由研究者提供或确认：

- 目标光谱仪型号、像素/波长范围、典型分辨率和导出格式；
- 初选 Ar I 线表或允许建立的官方数据快照；
- 纯 Ar 放电的压力、功率、流量和时间模式范围；
- 是否具备相对响应及绝对辐射标定；
- 是否有可用 BOLSIG+ 速率表或需要建立适配流程；
- 首篇论文优先研究的参数不超过 3–4 类；
- 实验原始数据与校准数据的目录和保密要求。

若上述信息尚不齐全，仍可先完成仓库、schema、M0/M1、仪器接口和合成测试，但不得提前固定 M2 物理网络或承诺 \(E/N\)、\(n_e\) 的反演精度。

---

## 16. 项目最终判据

项目的成功不以模型复杂度、神经网络规模或代码行数判断，而以以下问题能否被可复现地回答判断：

1. 给定观测条件，目标谱线是否被正演模型解释？
2. 主要残差来自原子数据、CR 简化、仪器还是实验漂移？
3. 哪些参数被数据约束，哪些依赖先验，哪些不可辨识？
4. 不确定区间在独立工况和跨日期数据上是否具有合理覆盖率？
5. 第三方研究者能否从冻结版本重现关键结果？

只有这五项获得肯定或边界清晰的答案后，才进入代理模型、GUI 和产品化阶段。
