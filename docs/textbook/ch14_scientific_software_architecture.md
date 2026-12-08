> [← 上一章：第 13 章 实验物理的科学认识论：门禁、盲测与旁路学习](./ch13_experimental_epistemology_gates.md) · [返回总目录](./README.md) · [下一章：第 15 章 面向科研的离线全栈工作台设计与安全工程 →](./ch15_offline_fullstack_workbench.md)

# 第 14 章 科研软件架构的真实演化：小计算核、双契约与防静默错误

> **本章学科坐标**：软件工程与 CI（核心） · 科学计算（支撑） · 等离子体光谱数字孪生工程（支撑）

### 学习目标

学完本章后，读者应当能够：

1. 读懂真实科研代码库的体量结构，理解为何 ArSpecTwin 呈现“不到 40 个数值计算模块（约 $9\%$ ）+ 340 余个脚手架模块（约 $91\%$ ）”的分布，并能辩证评估可追溯性成本与过度工程的界限；
2. 准确区分架构文档中的**理想分层（L0–L6）**与代码实测的**真实依赖拓扑**（干净叶子、向下顶层与 9 包强连通环），掌握剖析层级违规与制定渐进解耦路线的工程方法；
3. 掌握科研 Python 项目的**双契约类型工程**：何时用 Pydantic `StrictModel(extra="forbid", frozen=True)` 守卫外部边界，何时用 `@dataclass(frozen=True)` 承载内存热循环数值数组，并识破 Python 浅不可变性的隐患；
4. 掌握防止科研静默错误（Silent Error）的三大工程护栏——不可覆盖产物目录、跨平台有界重试原子写入（`src/arspectwin/atomic_io.py`）与诚实划界的独立产物复验（`validate_*` 与 `/api/run/validate-artifact`）；
5. 掌握接管 ArSpecTwin 及同类科研仓库时最易踩坑的八大真实陷阱，并独立运行 [lab14_strict_contracts_and_atomic_io.py](./labs/lab14_strict_contracts_and_atomic_io.py) 完成契约与原子写入实验。

---

## 14.1 真实科研软件解剖学：9% 计算核与 91% 脚手架

大多数软件工程教科书展示的架构图都是洁白无瑕的对称盒子，而大多数物理课程展示的示例脚本只有一两百行 `numpy` 代码。当一名研究生或工程师第一次接手一套历经多轮科研攻关、持续演化的真实科学计算平台时，往往会被现实与想象的巨大反差震撼。

以 ArSpecTwin 在 2026-12-02 建立事实基线（见 `AGENTS.md` §2 与 `docs/ARCHITECTURE.md` §2）时的实测解剖数据为例：

| 结构维度 | 仓库实测数值 | 说明 |
|---|---|---|
| 核心源码包布局 | `src/arspectwin` 下 **13 个可导入子包** + 根级 `cli.py`（约 4550 行）与 `schemas.py` | 另有后来新增的全栈薄适配层 `backend/` 与 `frontend/` |
| 核心 Python 文件数 | **386 个** `.py` 文件 | 覆盖物理、仪器、反演、学习、平台与审查全链 |
| 纯数值物理计算模块 | **不到 40 个（约 9%）** | 集中在 `spectra`、`kinetics` 核心矩阵求解、`instrument` 正演、`infer` 目标与优化核心 |
| 科研脚手架与治理模块 | **340 余个（约 91%）** | 一次性科研实验流水线、清单与哈希校验、产物账本、只读视图、CLI 与本地门户编排 |
| CLI 命令规模 | **185 个命令**，分 9 个命令组 | `simulate` 组独占 **152 个**命令，其余为 `data`(8)、`instrument`(5)、`model`(9)、`experiment`(6)、`gate`(1)、`review`(1)、`audit`(2)、`info`(1) |
| 自动化测试套件 | **353 个** `test_*.py`，收集 **3151 个**用例 | 含单元测试、回归锁、契约守卫与依赖本地 `reports/` 的重放测试 |

![图 14.1 ArSpecTwin 小计算核与全栈薄适配架构及 CI 质量门禁全景](./figures/png/tb11_architecture_and_ci_pipeline.png)

### 14.1.1 这是“过度工程”，还是可追溯科研的必然代价？

看到“91% 的代码不是在解物理方程”这一数字，许多物理背景的初学者第一反应是质疑：“这难道不是典型的过度工程（over-engineering）吗？求解一个 15 态 CR 方程加上 Voigt 展宽和仪器卷积，精炼一下不到两千行就能写完！”

这个质疑非常值得正面回答。如果我们只关心“在作者自己的笔记本电脑上跑出三张能放进论文初稿的图”，两千行一次性脚本（throwaway script）确实足够。然而，只要科研工作进入**长期演进、跨人接管、审稿人复现、多工况消融对照与实验盲测**五个真实场景，另外 91% 的代码就不再是装饰，而是支撑科学结论可信度的承重结构：

1. **输入溯源与单位防错成本**：原子能级、跃迁概率、LXCat 截面各有版本、访问日期、版权许可、波长介质（空气 vs. 真空）与量纲单位（ $\mathrm{eV}$ 、 $\mathrm{nm}$ 、 $\mathrm{m}$ 、 $\mathrm{m^{-2}}$ 、 $\mathrm{m^{-3}}$ ）。把这些约束写进 `StrictModel` 与 SHA-256 清单，代码量往往是核心公式本身的 $3\text{–}5$ 倍；
2. **数值审计与可辨识性诊断成本**：算出一组参数估计值只需几十行优化器调用，但验证网格收敛性、比对四套仪器后端精度、计算 Fisher 信息矩阵与奇异值分解弱方向、做多起点解一致性诊断，需要完整的实验编排与落盘账本；
3. **防静默回归与历史产物留痕成本**：当科研从 M1 玻尔兹曼薄谱推进到 M2 约化 CR、再推进到五温度有限库对比与旁路岭回归时，旧阶段产出的冻结结论不能被新改动悄悄破坏，因而累积了大量只读浏览器、导出器、迁移校验器与版本化配置加载器；
4. **不可否认的历史演化债**：必须同样坦诚地承认，这 91% 中也夹杂了一部分**真实的演进技术债**——例如 `src/arspectwin/cli.py` 膨胀至 4550 行、`simulate` 命令组吸纳了 152 个原本应归属反演/可辨识性/学习包的入口、以及各阶段一次性研究流水线未及时抽象复用的重复模板。

因此，准确的工程判断应当是：**“小计算核 + 大脚手架”是严肃可追溯科研软件的结构性常态，其中大部分是可复现性与防错的必要投资，但也伴随需要定期清理的编排层膨胀。** 对于接手仓库的开发者而言，最关键的实操认知来自 `docs/ARCHITECTURE.md` §2 的一句话总结：

> **改物理只涉及少数文件，改流程会牵动大量清单与页面。**

### 14.1.2 十三子包全景与四条主干数据流

表 14.1 汇总了 `src/arspectwin` 全部 13 个子包的实测文件数与职责边界，帮助读者在庞大脚手架中迅速定位不到 40 个核心数值模块。

| 子包 | `.py` 文件数 | 核心职责与定位 |
|---|---:|---|
| `atomic` | 5 | 原子数据入口：读取/校验/哈希 YAML 快照，解析 NIST ASD 与 LXCat，谱线选择匹配 |
| `kinetics` | 38 | 约化 CR 动力学：速率快照、速率矩阵装配、稳态布居求解、4s/4p 拓扑、共振/阶跃/壁回流/闭合分支 |
| `spectra` | 8 | 纯数值发射谱内核：线辐射率、Voigt 线型、薄极限 M1/CR 谱、双光子能量约定、均匀平板辐射传输 |
| `instrument` | 19 | 仪器数字孪生：像素网格、波长依赖 ILSF、相对响应、计数/噪声/饱和/ADC 及解析快速线型后端 |
| `experiment` | 5 | 真实 OES 与定标只读入口：采集清单、入库检查报告、观测组装、预处理、定标请求契约 |
| `simulate` | 78 | 合成观测生成与单次运行编排：M1/M2 场景、批量实验设计、持久作业、预览产物与门户封装 |
| `infer` | 82 | 确定性反演：计数域前向模型、WLS/MAP/多起点优化、后端一致性审计、反演产物账本 |
| `identifiability` | 29 | 局部敏感性与可辨识性：中心差分 Jacobian、Fisher/SVD 弱方向、剖面似然、谱线筛选 |
| `learn` | 28 | 旁路机器学习：变换岭回归与分组岭回归、冻结预测器、防泄露评估协议、只读预测浏览器 |
| `datasets` | 18 | 学习数据集适配层（物理组不相交划分）+ 已存科研产物只读浏览与导出 |
| `platform` | 69 | 本地回环 Web 平台：旧门户会话与服务生命周期、导航页、归档与历史注册 |
| `gates` | 2 | 阶段门（M2/G2）就绪度审计，禁止自动把就绪结论提升为科学通过 |
| `review` | 2 | 机器生成物理输入复核包 + 人工独立签署决定（人机分离） |

全库业务围绕四条主干数据流展开（详见 `docs/ARCHITECTURE.md` §4）：
1. **M1 正演主路径**：`load_atomic_snapshot` $\to$ `match_line_selection` $\to$ `load_general_spectrometer_config`（nm 转 SI 米制） $\to$ `spectra/atomic.py::atomic_m1_spectrum` $\to$ `instrument/general.py::simulate_general_spectrometer` $\to$ `simulate/preview.py::write_m1_simulation_preview`（规范实现 `build_m1_simulation_preview` 被 27 个生产模块复用）；
2. **M2 约化 CR 正演路径**：拓扑与速率快照 $\to$ `kinetics/reduced.py::simulate_reduced_cr`（装配 `RateSystem` 并求解 `PopulationSolution`） $\to$ `spectra/cr.py::atomic_cr_spectrum`（体密度 $\times$ 光程） $\to$ `simulate_general_spectrometer`；
3. **计数域六参数反演路径**：无真值观测包 `ObservationPacket` $\to$ `infer/m1_native_forward.py` 或 `infer/m1_joint_response_background.py` $\to$ `infer/multistart.py::fit_wls_multistart` $\to$ 恢复清单与状态文件；
4. **旁路学习支线**：恢复作业目录 $\to$ `datasets/m1_learning.py` $\to$ `learn/m1_ridge.py` $\to$ `learn/m1_frozen_predictor.py` $\to$ 只读浏览器。

需要特别警惕的是隐藏在第三、四条数据流交界处的**跨包隐式顺序契约**——`src/arspectwin/infer/m1_joint_response_background.py` 第 53–60 行定义的六参数顺序常量 `PARAMETER_ORDER`：

```python
PARAMETER_ORDER = (
    "excitation_temperature_eV",
    "total_upper_column_density_m2",
    "intrinsic_gaussian_sigma_m",
    "source_background_amplitude_W_m2_sr_m",
    "response_tilt_fraction",
    "background_slope_fraction",
)
```

其中前四个参数在 `encode_joint_parameters` 中取自然对数，后两个保留线性有符号值。`datasets`、`learn`、`platform`、`simulate` 四个子包都直接依赖这一精确索引顺序（例如 `m1_ridge.py` 的 `_physical_status` 直接检查 `prediction[:3] <= 0`、`prediction[3] < 0`、`abs(prediction[4:]) >= 1`）。任何未经全局联动迁移就擅自调整 `PARAMETER_ORDER` 的行为，都会导致跨包语义错位甚至静默错算。

---

## 14.2 理想分层（L0–L6）vs. 实际依赖图

在科研软件工程中，最危险的文档习惯莫过于“只画理想架构图，不核对真实 `import` 图”。新成员看着墙上优雅的七层金字塔开始写代码，结果一脚踩进循环依赖和隐式耦合里。`docs/ARCHITECTURE.md` §1 在 2026-12-02 专门做了一次“反美化”重写：把设计意图与代码实测并排摊开。

### 14.2.1 理想蓝图（L0–L6）与实测强连通组

按设计意图，ArSpecTwin 是一个模块化单体（Modular Monolith），依赖方向应当严格自顶向下单向流动（表 14.2）：

| 理想层级 | 归属模块 | 层间交接物（理想契约） |
|---|---|---|
| **L0** | `atomic`、`schemas`、`data/manifests` | 带版本与哈希的物种、能级、跃迁、碰撞过程及单位/介质/不确定度 |
| **L1** | `kinetics`、M1/保存布居适配 | 带物种、状态 ID、体/柱密度、条件与归一化约定的布居向量 |
| **L2** | `spectra`、布居正演适配 | 共同波长坐标与介质下的光学薄谱辐亮度、逐分支积分及光子能量约定 |
| **L3** | `spectra/transfer.py` | 同一谱轴上的入射/出射谱辐亮度与显式光学厚度 $\tau(\lambda)$ |
| **L4** | `instrument`、`experiment` | 阵列像素或扫描时间箱的期望计数、随机样本、掩膜与仪器身份 |
| **L5** | `infer`、`identifiability`、`learn` | 反演目标函数、候选与诊断证据、Fisher/SVD 与分组学习协议 |
| **L6** | `cli.py`、`workflows/`、`platform`、`backend/` | 可重放配置、产物清单、只读/交互工作台与导航 |

然而，对仓库全部 386 个 `.py` 文件的静态 `import` 图实测却给出了截然不同的拓扑结构：

1. **干净叶子包（2 个）**：只有 `atomic` 与 `spectra` 保持了绝对纯粹的底层地位，仅依赖根级 `schemas.py`（以及标准库/科学计算第三方库），无任何向上反向依赖；
2. **纯消费顶层包（2 个）**：`gates` 与 `review` 严格只向下依赖，没有任何包反向引用它们；
3. **九包强连通分量（Strongly Connected Component, SCC）**：其余全部 9 个子包——`datasets`、`experiment`、`identifiability`、`infer`、`instrument`、`kinetics`、`learn`、`platform`、`simulate`——在**包（package）粒度**上构成了一个巨大的强连通图，任意两个包之间都存在有向依赖路径！

值得精确辨析的一个图论事实是：**包级存在强连通环，但模块级（单个 `.py` 文件粒度）的导入图依然是有向无环图（Directed Acyclic Graph, DAG）**。例如，可能是 `kinetics/A.py` 导入了 `platform/B.py`，而 `platform/C.py` 导入了 `kinetics/D.py`，四者并未形成单文件闭环。这正是 Python 解释器在顶层 `import` 时不会抛出 `ImportError`（circular import）的原因。

但是，模块级无环绝不意味着包级强连通组无害。它会带来三项实打实的工程痛点：
- **测试与变更冲击面不可预测**：修改高层 `platform` 或 `learn` 中的一个辅助函数，竟可能意外击穿底层 `kinetics` 的测试；
- **子包无法独立拆分发布**：无法将 `kinetics` + `instrument` 单独打包为轻量级前向物理内核而不顺带拖入 `learn` 与 `platform`；
- **新人心智模型崩塌**：按 L0–L6 寻找代码时，找不到本该属于低层的物理前向函数与通用工具。

### 14.2.2 剖析五处真实层级违规与“工具引力”现象

为什么一个由严谨研究者开发的软件会自然演化出 9 包强连通环？`docs/ARCHITECTURE.md` §6 记录的五处真实源码违规（均已核对到具体文件与行号）揭示了最普遍的演化机理：

1. **违规一：仪器层（L4）反向依赖反演层（L5）——只为借用两个常数**
   打开 `src/arspectwin/instrument/line_tail_comparison.py` 第 7 行：
   ```python
   from arspectwin.infer.m1_joint_backend_audit import ACTIVE_FLOOR_COUNTS, ACTIVE_FLOOR_FRACTION
   ```
   `line_tail_comparison.py` 全文仅 24 行，是一个非常干净的纯数组比对工具（保留次正规浮点的解析高斯尾负值，拒绝实质性负信号）。仅仅为了复用定义在 L5 审计脚本里的两个阈值常数，它就生生在 L4 $\to$ L5 之间打通了一条逆向边。

2. **违规二：动力学层（L1）反向依赖学习层（L5）与平台层（L6）**
   打开 `src/arspectwin/kinetics/stepwise_input.py` 第 27–28 行：
   ```python
   from arspectwin.learn.m1_frozen_predictor import pin
   from arspectwin.platform.m1_exposure_browser import no_links
   ```
   作为 L1 动力学层的阶跃激发 CSV 读取器，它需要“把文件路径绑定 SHA-256（`pin`）”以及“拒绝符号链接与 Windows 目录联接（`no_links`）”。这两个操作本质上完全与机器学习或 Web 浏览器无关，但因为当时仓库没有专门的公共基础设施包，作者就近从已经写好这两个函数的高层模块顺手 `import` 了过来。

3. **违规三：物理前向算子住在反演包（L5）**
   打开 `src/arspectwin/infer/m1_response_tilt_mismatch.py` 第 104 行，那里定义了 `response_tilt_model(model, tilt_fraction)`，用于对平直仪器响应曲线施加线性倾斜 $1 \pm \text{tilt}$ 。这个函数在物理语义上属于 L4 仪器扰动模型，却因为最初是在做反演失配实验时写下的而留在了 `infer/` 中，导致 `simulate` 不得不反向依赖 `infer` 来复用它。

4. **违规四：“工具引力（Utility Gravity）”——通用底座住进最高层**
   查看 `src/arspectwin/platform/m1_native_jobs.py` 第 42–49 行的 `atomic_json` / `now`，以及 `src/arspectwin/learn/m1_frozen_predictor.py` 第 52–67 行的 `read_json` / `canonical` / `digest` / `pin`。这些规范 JSON 序列化、SHA-256 摘要、原子落盘与 UTC 时间戳函数本应属于最底层的通用基础设施，却诞生在后期开发的 L5/L6 模块里。于是它们像黑洞一样产生**工具引力**：越往后开发，越多底层新模块为了不重复造轮子而向上依赖 `learn` 与 `platform`，最终把 9 个包全部拉进强连通分量。

5. **违规五：同层（L4）双向互环**
   `src/arspectwin/experiment/calibration_request.py` 依赖 `src/arspectwin/instrument/config.py` 中的 `LoadedGeneralSpectrometerModel`，而仪器侧又关联实验标定上下文，形成 L4 内部两个子包的双向纠缠。

### 14.2.3 安全渐进解耦路线：为什么严禁“大爆炸重写”？

面对 9 包强连通环，冲动的软件工程师常想“停下科研两周，把 386 个文件全部重新归类”。在拥有 3151 条测试与大量冻结产物路径绑定的科研仓库里，这种大爆炸式重构（Big-Bang Rewrite）风险极高——回想 `m1_frozen_predictor.py` 甚至会把 `pin(Path(__file__))` 写入溯源清单！

`docs/ARCHITECTURE.md` §6 给出的正确重构策略是**三步安全渐进解耦**（每一步独立提交、全量测试与静态检查绿灯、可随时单步回滚）：

1. **第一步（消除工具引力）**：在 L0 层级抽取新的公共底座模块（如 `arspectwin.common`），将 `canonical`、`digest`、`pin`、`no_links`、`atomic_json`、`now` 以及无业务归属的共享容差常数迁入其中；**并在旧模块位置保留同名 re-export 别名**，保证外部调用方与历史测试零破坏；
2. **第二步（切断最致命的跨层逆向边）**：将 `instrument/line_tail_comparison.py` 与 `kinetics/stepwise_input.py` 的导入改指公共底座，立即把 `kinetics` 和 `instrument` 从对 `infer`/`learn`/`platform` 的向上依赖中解放出来；
3. **第三步（理顺正演/反演边界）**：把 `response_tilt_model` 等纯前向变换函数下沉至 `instrument` 或 `spectra`，在 `infer` 中保留兼容重导出，逐步瓦解 `simulate` $\leftrightarrow$ `infer` 的互环。

这正是严肃科研软件架构演化的核心哲学：**承认历史债的客观存在，用静态依赖图精准定位最小割边，以保持向后兼容的微小增量逐步恢复分层纯洁性。**

---

## 14.3 双契约类型工程：Pydantic `StrictModel` vs. `frozen dataclass`

在 Python 科学计算项目中，开发者常常陷入一种非此即彼的争论：一派主张所有数据结构全用 `dataclass`（轻量、快、无第三方依赖开销）；另一派主张全用 Pydantic `BaseModel`（校验强、序列化方便）。

ArSpecTwin 在实践中演化出了一套极为成熟、分工明确的**双契约类型工程（Dual-Contract Typing Architecture）**。根据 `docs/ARCHITECTURE.md` §5 的全库统计：

- **`@dataclass(frozen=True)`**：**403 个**
- **Pydantic `BaseModel`（继承自 `StrictModel`）**：**260 个**
- **`TypedDict`**：**0 个**（不鼓励弱运行期约束的字典契约）
- **`Protocol`**：**3 个**（仅用于极少数结构化鸭子类型抽象）

整座仓库只遵循一条朴素而锋利的黄金法则：

> **Pydantic 守卫外部边界（磁盘 / YAML / JSON / HTTP）；`frozen dataclass` 承载内存中的数值载荷包。**

### 14.3.1 边界守门员：精读 `src/arspectwin/schemas.py`

所有磁盘配置、原子数据台账、实验记录与门禁报告的共同基类，都定义在 `src/arspectwin/schemas.py` 第 15–18 行：

```python
class StrictModel(BaseModel):
    """Base model that rejects unknown fields and supports immutable validated records."""

    model_config = ConfigDict(extra="forbid", frozen=True)
```

这两项配置选项在科研场景下具有决定性的防错价值：

1. **`extra="forbid"`（拒绝一切未知字段）**：Pydantic 默认行为是 `extra="ignore"`（静默丢弃未声明的多余键）。在 Web 表单里忽略多余字段也许无伤大雅，但在物理模拟配置文件里却是灾难！假设研究者在 YAML 中想把激发温度改成 `2.5 eV`，却手误拼写成了 `excitation_temp_eV: 2.5`（正确字段名是 `excitation_temperature_eV`）。若是 `extra="ignore"`，程序会静默丢弃这个拼错的键，继续沿用默认值跑完 4 小时的模拟，产出整套张冠李戴的物理结论；而在 `StrictModel` 下，加载第一毫秒就会抛出 `ValidationError: Extra inputs are not permitted`。
2. **`frozen=True`（验证后不可变）**：防止某个中间函数在不知情的情况下原地修改已通过验证的配置对象，破坏“配置对象与其 `file_sha256` 一一对应”的溯源不变量。

在此基础上，`schemas.py` 进一步演示了如何把**物理定律与数据完整性规则直接编译进边界模型**：

- **阻断非有限浮点污染**：`AtomicLevel` 与 `Transition` 显式配置 `model_config = ConfigDict(allow_inf_nan=False)`，在反序列化瞬间封死 `NaN` 与 `Infinity` 进入原子台账；
- **量纲符号与物理正定性**：`energy_eV: float = Field(ge=0.0)`、`degeneracy: int = Field(gt=0)`、`wavelength_nm: float = Field(gt=0.0)`、`einstein_a_s: float = Field(gt=0.0)`、`pressure_Pa: float = Field(gt=0.0)`；
- **溯源哈希正则锁**：`SourceRecord.source_hash` 强制匹配 `r"^sha256:[0-9a-f]{64}$"`，`ExperimentRecord.raw_file_sha256` 强制匹配 64 位小写十六进制；
- **跨记录物理不变量**（`AtomicSnapshot.validate_references`，第 99–135 行）：逐条校验三类 ID（source / level / transition）无重复、所有外键 `source_id` / `upper_level_id` / `lower_level_id` 均存在、上下能级不同（`Transition.distinct_levels`）、上下能级属于同一物种（`upper.species == lower.species`），并且**严格满足上能级能量高于下能级**（`upper.energy_eV > lower.energy_eV`）。

### 14.3.2 内存数值载荷：`@dataclass(frozen=True)` 与边界转换关口

当配置与数据跨过 YAML/JSON 边界、通过了 `StrictModel` 的严密安检后，真正进入数值内核（如 `spectra/atomic.py::AtomicM1Spectrum`、`instrument/general.py::GeneralSpectrometerModel`、`learn/m1_ridge.py::RidgeModel`、`simulate/preview.py::M1SimulationPreview`）的对象，一律切换为 `@dataclass(frozen=True)`。

这种切换基于两项硬核工程权衡：

1. **热循环零序列化开销**：在第 11 章的多起点非线性反演（`fit_wls_multistart`）与第 12 章的中心差分 Jacobian 计算中，前向光谱模型每秒可能被调用数百至数千次，每次构造并返回包含数千至数万点 `NDArray[np.float64]` 的对象。Pydantic 模型的实例化涉及校验器分发与类型强制转换，且默认对 NumPy 数组支持不自然；而 `frozen dataclass` 的构造开销仅为微秒级的属性绑定，且直接零拷贝持有 `NDArray`。
2. **明确的单位转换关口（Boundary Translation Gate）**：最具代表性的范例是 `src/arspectwin/instrument/config.py` 中的 `GeneralSpectrometerConfig`（Pydantic `StrictModel`，面向人类可读 YAML，所有波长字段显式带 `_nm` 后缀）与其 `.to_model()` 方法返回的 `GeneralSpectrometerModel`（`frozen dataclass`，面向数值内核，所有波长数组统一转换为 SI 米制 `NDArray[np.float64]`）。外部单位与内部 SI 单位的转换只发生在这一处唯一关口，彻底避免了核心公式里到处散落 `* 1e-9` 的隐患。

> **工程警示：Python `frozen=True` 的浅不可变性陷阱**  
> 在 Python 中，`@dataclass(frozen=True)` 仅禁止给实例属性重新赋值（例如 `spec.wavelength_m = ...` 会抛出 `FrozenInstanceError`），但**不会自动冻结其内部引用的可变容器（特别是 `np.ndarray`）**——调用方仍然可以通过 `spec.wavelength_m[0] = -1.0` 原地篡改数组内容！因此，在 ArSpecTwin 的关键数值载荷读取与导出路径（如 `RidgeModel.from_arrays` 与 `FrozenFeaturePredictors` 加载 `.npz` 时）常配合 `.copy()` 隔离内存视图；若需对共享只读参考数组施加硬保护，还应显式设置 `arr.flags.writeable = False`。

---

## 14.4 防静默错误三大工程护栏

在科研计算领域有一条血泪教训：**程序立刻崩溃并打印堆栈（Loud Crash）是工程师最好的朋友；程序不报错却悄悄写出损坏、混杂或过时的数据（Silent Error）则是科研可信度最大的杀手。** 为此，ArSpecTwin 在存储与产物生命周期中部署了三道互补的工程护栏。

### 14.4.1 护栏一：不可覆盖产物目录（Write-Once Immutability）

在常规脚本开发中，大家习惯了每次修改参数后直接往同一个 `output/` 目录里覆盖写入。这种习惯在多文件科研产物（同时包含 `.npz` 数组、`.manifest.json` 哈希清单、`.state.json` 状态文件、`.png` 图像和 `.md` 报告）中极度危险：一旦某次重跑在中途崩溃，或者新版本少写了一个文件，目录里就会残留“新数组 + 旧清单”的**混合损坏状态（Hybrid Corrupted Directory）**。

ArSpecTwin 把 **`saved` / `frozen` / `sealed` / `run-once` 不可覆盖** 确立为全库硬约束：
- `src/arspectwin/gates/m2_g2.py::write_m2_g2_readiness_report`（第 430 行）：`if destination.exists(): raise FileExistsError(...)`；
- `src/arspectwin/review/physical_inputs.py::write_physical_input_review_packet`（第 436 行）：`if destination.exists(): raise FileExistsError(...)`；
- 各类模拟、反演与归档写入器在遇到已存在的产物目录或文件时一律直接抛出 `FileExistsError`，强制重跑必须指定全新的输出目录或新的 `run_id`。

这种“只追加、不覆盖”的不可变产物哲学，使每一次科研计算运行在磁盘上都像 Git commit 一样拥有独立、完整的历史快照。

### 14.4.2 护栏二：跨平台原子写入与有界重试（精读 `src/arspectwin/atomic_io.py`）

对于必须在运行期间更新的状态账本（例如长时间后台作业的 `run.state.json` 或门户注册表），无法采用“永不更新”的写一次模式，这时就面临经典的**部分写入（Torn Write）与并发读写竞争**问题：如果直接执行 `path.write_text(json_str)`，而此时另一个线程（如 Web 界面轮询状态）或进程正在读取该文件，或者进程恰好在写到一半时被中断，读端就会读到半截合法半截残缺的损坏 JSON。

标准解法是**两阶段原子替换（Temp-file + Atomic Rename）**，见 `src/arspectwin/platform/m1_native_jobs.py` 第 42–45 行：

```python
def atomic_json(path: Path, value: Any) -> None:
    temporary = path.with_name(path.name + "." + uuid4().hex + ".tmp")
    temporary.write_bytes(canonical(value))
    replace_with_retry(temporary, path)
```

先在同一目录下（保证与目标位于同一文件系统分区，避免跨盘移动退化为非原子拷贝）创建一个带随机 `uuid4().hex` 后缀的临时文件，把完整规范字节流一次性写入，再通过 `os.replace(source, target)` 原子切换目录项指针。

然而，在跨平台运行（Linux CI vs. Windows 科研工作站）时，许多仅在 Linux 下测试过的代码都会在这里踩到一个极隐蔽的操作系统内核级深坑：
- **POSIX（Linux / macOS）**：`rename(2)` 系统调用允许原子替换一个正被其他进程打开读取的文件，旧文件描述符继续指向旧 inode，新打开者看到新 inode，二者互不干扰；
- **Windows（NTFS / Win32 API）**：Python 标准库默认的 `open()` 打开文件时**不授予 `FILE_SHARE_DELETE` 共享标志**。因此，只要有任何并发读取器（另一个线程、防病毒扫描程序或本地索引服务）在毫秒级窗口内正打开 `target` 读取，`os.replace(source, target)` 就会在 Windows 上抛出 `PermissionError`（对应 WinError 5 拒绝访问或 WinError 32 文件正由另一进程使用）！实际上，在 `docs/ARCHITECTURE.md` §9 记录的 2026-12-02 全量测试中，2 个偶发失败之一正是 Windows 读取 `run.state.json` 的并发竞争（Errno 13）。

`src/arspectwin/atomic_io.py`（全文仅 33 行，却极其克制精炼）正是针对这一跨平台差异的手术刀式解决方案：

```python
def replace_with_retry(
    source: Path,
    target: Path,
    *,
    attempts: int = 50,
    delay_s: float = 0.02,
) -> None:
    if attempts < 1:
        raise ValueError("attempts must be positive")
    for attempt in range(attempts):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(delay_s)
```

请细品这段代码的四重工程美感：
1. **默认参数精准贴合瞬态锁窗口**：最多重试 $50$ 次、每次退避 $20\,\mathrm{ms}$ ，总有界重试预算约 $1.0\,\mathrm{s}$ ，足以覆盖绝大多数并发 JSON 读取器的短暂持锁时间；
2. **绝不吞掉持久性故障**：在 `attempt == attempts - 1` 耗尽重试预算时，直接用裸 `raise` 原样抛出最初的 `PermissionError`（保留完整 traceback 与 WinError 码），不会掩盖真正的目录只读或权限配置错误；
3. **不捕获无关异常**：只拦截 `PermissionError`，遇到 `FileNotFoundError`、`IsADirectoryError` 或跨分区 `OSError` 立即快速失败；
4. **入口防错**：`attempts < 1` 显式抛出 `ValueError`，防止调用方误传 `0` 导致循环体完全跳过、静默返回“假成功”！

与之配套的还有文件安全守卫 `no_links`（位于 `src/arspectwin/platform/m1_exposure_browser.py` 第 54–56 行）：

```python
def no_links(path: Path) -> None:
    if any(p.is_symlink() or p.is_junction() for p in (path, *path.parents)):
        raise ValueError("symlink/junction paths unsupported")
```

它同时封堵 POSIX 符号链接（`is_symlink()`）与 Windows 特有的目录联接（`is_junction()`），防止恶意或误配的链接把只读产物目录悄然指向外部路径，绕过沙箱边界与哈希固定校验。

### 14.4.3 护栏三：独立产物复验与“不夸大边界”

写完产物并非终点。无论是本地磁盘归档还是全栈工作台发起的运行，ArSpecTwin 都提供了**与生成流程解耦的独立产物复验接口**：
- **核心库侧（`validate_*` 族）**：例如 `src/arspectwin/simulate/preview.py` 中的 `validate_m1_simulation_preview`，读取已落盘的 `manifest.json`、`.npz` 与 `.png`，逐一重算三者 SHA-256、核对数组维度与物理有限性、检验通量守恒三恒等式（`recorded_source ≈ source_integral`、`recorded_signal + recorded_dark ≈ recorded_total`、`recorded_total ≈ expected_total`，全部卡死在 `rtol=1e-12`），并逐级复核网格加密收敛序列是否满足 `2**index * (initial_points - 1) + 1` 与记录容差；
- **全栈 API 侧（`backend/routers/run.py`）**：暴露 `POST /api/run/validate-artifact` 端点，入口 `_RunId` 用正则 `^[0-9a-f]{12}$` 严防路径遍历（并在 `backend/runs.py` 服务层二次断言解析路径严格位于 `runs/` 目录内），随后执行完整清单与文件哈希复验。

同时，所有复验器在代码与文档中都恪守第 13 章确立的四层验证铁律——如 `ValidatedM1SimulationPreviewArtifact` 的 docstring 所明示：“**`Static integrity result, not physical or experimental validation.`**” 复验器只对 L2 字节与账目一致性负责，绝不替 L4 实验物理越权背书。

---

## 14.5 接管科研仓库时最容易踩的八个真实误解

在长期演进的科研代码库里，最消耗新接管者时间、也最容易引发低级科学错误的，往往不是高深的偏微分方程，而是**命名历史惯性、隐式单位约定与未接入路径的误读**。表 14.3 精炼整合了 `docs/ARCHITECTURE.md` §7 总结的八大真实陷阱，并补充了两条影响能力宣称的仓库事实与一条 Git 行尾哈希铁律。

| 序号 | 新接管者的常见误解 | 仓库真实代码事实 | 源码锚点 | 踩坑后果与避坑法则 |
|---:|---|---|---|---|
| **1** | 以为 `M1`/`M2` 是软件版本号（v1/v2），或看到 `m1_` 前缀就以为一定是玻尔兹曼模型 | **M1 与 M2 是两套物理模型**：M1 = 有效激发温度的玻尔兹曼光学薄极限；M2 = 约化碰撞–辐射（CR）模型。但 `m1_` 前缀在 `infer/`、`learn/`、`datasets/`、`simulate/` 中表示**任务族名称**，不必然等价于物理假设 | `docs/ARCHITECTURE.md` §7；`src/arspectwin/infer/` | 切勿凭文件名前缀推断物理假设，必须核查实际调用的前向算子与清单 `method` 字段 |
| **2** | 以为全库“温度”只有一种单位（全 eV 或全 K） | **“温度”有三套命名与两种单位**：`excitation_temperature_eV`（ $\mathrm{eV}$ ）、`excitation_temperature_K`（ $\mathrm{K}$ ）、`electron_temperature_eV`（ $\mathrm{eV}$ ） | `src/arspectwin/datasets/m1_learning.py::EV_TO_K`；`src/arspectwin/infer/m1_native_forward.py` | 混用 eV 与 K 会直接差出 $11604.52$ 倍！切记 $T_{\mathrm{exc}} \ne T_{\mathrm{e}}$ ，换算必须显式通过 `EV_TO_K = elementary_charge / Boltzmann` |
| **3** | 把粒子数柱密度与体密度混为一谈 | **柱密度（ $\mathrm{m^{-2}}$ ）与体密度（ $\mathrm{m^{-3}}$ ）不可互换**：`spectra/lines.py` 与 M1 接口接收上能级柱密度；`spectra/cr.py` 接收体密度并显式乘以视线光程 $L$ （ $\mathrm{m}$ ） | `src/arspectwin/spectra/lines.py`；`src/arspectwin/spectra/cr.py` | 错把体密度传给柱密度接口会让辐亮度整体偏离 $L^{-1}$ （典型腔室 $L \sim 0.1\,\mathrm{m}$ 时差一个数量级） |
| **4** | 在核心数值函数里直接传 `nm` 波长，或在 YAML 里写 `m` | **外部 YAML 用 $\mathrm{nm}$ ，核心计算全用 SI $\mathrm{m}$**：转换集中在边界 `to_model()` 与预览加载器中，`spectra` 全部内部函数严格约定“所有波长参数用米” | `src/arspectwin/instrument/config.py::GeneralSpectrometerConfig.to_model`；`src/arspectwin/simulate/preview.py` | 传错 $10^{-9}$ 因子会导致谱线完全落出网格或线宽暴增 $10^9$ 倍；严格遵守字段后缀 `_nm` vs. `_m` |
| **5** | 看到旧 M1/CR 用 $hc/\lambda_{\mathrm{air}}$ 算光子能量，以为是漏修的 bug 而顺手改成 $\Delta E \cdot e$ | **双光子能量约定故意保留旧默认**：`PhotonEnergyConvention.TABULATED_WAVELENGTH`（ $hc/\lambda$ ）是默认分支，在空气波长下比 `LEVEL_ENERGY_DIFFERENCE` 高约 $+2.74\times 10^{-4}$ （ $+0.0274\%\text{–}+0.0276\%$ ）。保留旧默认是为了**维持历史冻结金样本的可复现性** | `src/arspectwin/spectra/photon_energy.py`；`src/arspectwin/spectra/atomic.py` | 擅自切换默认分支会瞬间击穿大量冻结产物哈希与回归基准；新路径须显式传参切换，并记录审计日志 |
| **6** | 以为四套仪器正演后端在数学上完全等价、可以随意互换 | **四套后端并不严格等价**：全链数值卷积 / 均匀网格高斯 / 解析高斯 / 仿射响应高斯各自有适用假设，一致性靠 `infer/m1_joint_backend_audit.py` 的显式容差门限判定，无自动等价保证 | `src/arspectwin/infer/m1_joint_backend_audit.py`；`src/arspectwin/instrument/line_tail_comparison.py` | 更换快速解析后端前必须过后端一致性审计，尤其当 ILSF 含洛伦兹翼或响应曲线非线性时 |
| **7** | 看到 `validate_*` 返回成功对象，就宣称“物理结果已验证” | **`validate_*` 只证明 L2 字节与形状未受损，不证明物理或实验正确**：`ValidatedM1SimulationPreviewArtifact` 明确声明 `not physical or experimental validation` | `src/arspectwin/simulate/preview.py:133-134`；`backend/routers/run.py` | 永远按第 13 章四层验证矩阵如实表述证据等级 |
| **8** | 以为重跑命令会自动覆写旧目录里的结果 | **`saved` / `frozen` / `sealed` / `run-once` 是硬不可覆盖约束**：大量模块遇已存在目标直接抛 `FileExistsError` | `src/arspectwin/gates/m2_g2.py`；`src/arspectwin/review/physical_inputs.py`；`src/arspectwin/simulate/preview.py` | 重跑实验或调试脚本必须分配新目录或新 `run_id`，切勿删除他人已冻结的历史产物目录 |

除了上述八条，接管仓库时还必须牢记**两条影响能力边界宣称的源码事实**与**一条 Git 行尾哈希铁律**：

- **能力事实 A（光学薄主链边界）**：`src/arspectwin/spectra/transfer.py::propagate_uniform_slab` 实现了均匀平板发射–吸收解析算子，但**在 M1/M2 基础主生产路径中默认未接入**（基础主链仍为光学薄无自吸收，自吸收传输须经显式 $\tau$ 契约或层次 2 宽波段扩展路径调用）；不得在未核查调用链时宣称所有旧入口都已包含自吸收。
- **能力事实 B（遗留参考入口）**：`src/arspectwin/simulate/m1.py::simulate_m1_observation` 属于历史遗留参考实现，无生产调用者；真正的 M1 生产正演链是 `atomic_m1_spectrum` + `simulate_general_spectrometer`（见 `simulate/preview.py`）。
- **行尾与内容哈希铁律（`.gitattributes` 与 `core.autocrlf`）**：仓库根目录 `.gitattributes` 首行写着 `* -text`（关闭全部行尾转换），且本地 Git 配置 `core.autocrlf = false`。原因极其直接：ArSpecTwin 中大量 YAML 配置、数据清单与报告文本都参与 SHA-256 字节哈希校验。哪怕 Git 在 Windows 签出时“好心”把一个 LF（`\n`）悄悄转成 CRLF（`\r\n`），文件内容在人眼看来毫无变化，SHA-256 却会彻底面目全非，瞬间引发全链 `file_hash_mismatch`！因此严禁删除 `* -text`、严禁开启 `autocrlf`、严禁做批量换行符风格统一或 `git add --renormalize`。

---

## 14.6 动手实验：双契约防错、浅不可变性陷阱与跨平台原子写入

- **配套实验脚本**：[lab14_strict_contracts_and_atomic_io.py](./labs/lab14_strict_contracts_and_atomic_io.py)
- **前置条件**：已在项目根目录激活 `.venv` 并以可编辑模式安装 ArSpecTwin。

### 实验目标

1. 演练 `StrictModel` 的边界守卫能力：向 `AtomicLevel`、`Transition`、`AtomicSnapshot` 与 `GeneralSpectrometerConfig` 分别注入拼错的额外键（验证 `extra="forbid"`）、`NaN` 浮点值（验证 `allow_inf_nan=False`）、上能级能量低于下能级的非法跃迁以及修改已冻结实例属性（验证 `frozen=True`）；
2. 验证双契约单位转换关口 `GeneralSpectrometerConfig.to_model()`：核对外部 `nm` 输入到内部 SI `m` 数组的精确换算，并亲手复现 `@dataclass(frozen=True)` 下内部 `np.ndarray` 的“浅不可变性”及使用 `arr.flags.writeable = False` 的加固方案；
3. 模拟 Windows 文件共享锁并发竞争场景：使用 `monkeypatch` / 包装器令 `os.replace` 前 3 次抛出 `PermissionError`、第 4 次成功，验证 `src/arspectwin/atomic_io.py::replace_with_retry` 成功完成原子替换；再令其持续抛出 `PermissionError` 超过 `attempts` 预算，验证错误被原样抛出而不被静默吞掉；
4. 验证不可覆盖写保护（重复落盘触发 `FileExistsError`）以及 LF 改写为 CRLF 后单字节变化如何击穿 SHA-256 内容哈希校验。

### 运行命令与预期输出检查清单

在项目根目录执行：

```powershell
.venv/Scripts/python.exe docs/textbook/labs/lab14_strict_contracts_and_atomic_io.py
```

（Linux/macOS 将 `.venv/Scripts/python.exe` 替换为 `.venv/bin/python`。）

运行完成后请核对以下关键现象：

1. 额外未知字段、非有限浮点与倒置能级跃迁均在边界校验阶段被 `ValidationError` 拦截；
2. `GeneralSpectrometerConfig.to_model()` 输出的 `pixel_edges_m` 与配置 `wavelength_min_nm * 1e-9` 在浮点机器精度内吻合；
3. `replace_with_retry` 在瞬态 `PermissionError` 下于有限次重试后成功落盘，而在持久权限故障下于耗尽 `attempts` 后原样上抛 `PermissionError`，且 `attempts=0` 立即抛出 `ValueError`；
4. 将同一份清单文本的 `\n` 替换为 `\r\n` 后，肉眼文本完全一致，但 `file_sha256` 哈希彻底改变。

---

## 14.7 习题与思考题

1. **架构辨析（9% 核与 91% 脚手架）**：假设你受命为一个全新的低温氮等离子体分子带 OES 项目设计软件架构。请结合本章 §14.1 的经验，列出哪些脚手架属于必须从第一天就建立的“最小可追溯底座”（例如配置边界校验、SHA-256 绑定、不可覆盖目录），哪些脚手架应当等物理模型稳定后再按需引入，以避免早期过度工程。
2. **依赖图分析与重构设计**：结合本章 §14.2 的五处真实层级违规案例，画出一张包含 `atomic`、`spectra`、`kinetics`、`instrument`、`infer`、`learn`、`platform`、`simulate` 以及拟抽取的 `common` 模块的解耦前后有向依赖图，并说明为什么在第一步抽取 `common` 时要在旧模块保留 re-export 别名。
3. **契约工程与性能权衡**：估算在一次 6 参数非线性最小二乘反演（含 8 个多起点、每个起点平均 40 次迭代、每次迭代做 6 维中心差分 Jacobian 需 13 次前向评估）中，前向光谱对象一共会被构造多少次？结合 `StrictModel` 与 `@dataclass(frozen=True)` 的差异，说明为什么把校验放在“加载入口一次完成”而不是“每次前向构造重复校验”是科学计算架构的黄金原则。
4. **并发与文件系统底层原理**：分析 `src/arspectwin/platform/m1_native_jobs.py::atomic_json` 的三行实现：
   ```python
   temporary = path.with_name(path.name + "." + uuid4().hex + ".tmp")
   temporary.write_bytes(canonical(value))
   replace_with_retry(temporary, path)
   ```
   (a) 为什么临时文件必须创建在 `path` 的同目录下，而不能创建在系统的 `/tmp` 目录中？
   (b) 如果 `replace_with_retry` 耗尽 50 次重试后最终抛出 `PermissionError`，磁盘上会残留什么文件？应如何设计清理逻辑（`try ... except ... unlink(missing_ok=True)`）才既不掩盖原始异常又不留下孤儿 `.tmp` 文件？
5. **跨平台哈希稳定性与 `.gitattributes`**：在团队协作中，一位成员在 Linux 上生成了包含 200 行 YAML 的原子快照清单并计算了 `expected_sha256` 提交到仓库；另一位成员在 Windows 上若不慎开启了 `core.autocrlf = true` 且删掉了 `.gitattributes` 的 `* -text`，本地运行 `audit_m2_g2_readiness` 时会发生什么？请指出具体的 `reason_code` 与状态（参考第 13 章），并从字节流角度解释原因。
6. **实操审计（接管防坑检查清单）**：假设你刚接手仓库并准备编写一个新的 Ar I 谱线强度分析函数，需要同时读取 `AtomicSnapshot`、某个 `GeneralSpectrometerConfig` YAML 以及一个历史 `m1-learning-dataset.npz`。请对照本章 §14.5 的八大真实误解，列出你在写下第一行数值计算代码前必须核对的五项物理单位、坐标介质与约定检查项。

---

## 14.8 参考文献

1. Martin, R. C. (2017). *Clean Architecture: A Craftsman's Guide to Software Structure and Design*. Prentice Hall.（依赖倒置原则、无环依赖原则 Acyclic Dependencies Principle 与稳态依赖边界的经典软件工程论述）
2. Wilson, G., Bryan, J., Cranston, K., Kitzes, J., Nederbragt, L., & Teal, T. K. (2017). Good enough practices in scientific computing. *PLOS Computational Biology*, 13(6), e1005510.（科研软件工程中数据不可变性、 provenance 溯源与渐进工程化的权威实践指南）
3. Parnas, D. L. (1972). On the criteria to be used in decomposing systems into modules. *Communications of the ACM*, 15(12), 1053–1058.（信息隐藏与模块边界切分的奠基性论文）
4. Python Software Foundation. *`os.replace` & `dataclasses` Documentation*; Pydantic v2 Documentation (*Strict Mode, Frozen Models & Extra Field Handling*).（Python 跨平台原子替换语义与双契约类型基础设施参考文档）
5. Peck, E. R., & Reeder, K. (1972). Dispersion of air. *Journal of the Optical Society of America*, 62(8), 958–962.（NIST ASD 空气/真空波长换算基准，亦是 ArSpecTwin 双光子能量约定差异 $+2.7\times 10^{-4}$ 的物理来源）
6. ArSpecTwin 架构与源码基线：`docs/ARCHITECTURE.md`、`AGENTS.md`、`docs/PHYSICS_AUDIT.md`、`src/arspectwin/schemas.py`、`src/arspectwin/atomic_io.py`、`src/arspectwin/instrument/config.py`、`src/arspectwin/simulate/preview.py`、`src/arspectwin/platform/m1_native_jobs.py`、`backend/routers/run.py`。

---

> [← 上一章：第 13 章 实验物理的科学认识论：门禁、盲测与旁路学习](./ch13_experimental_epistemology_gates.md) · [返回总目录](./README.md) · [下一章：第 15 章 面向科研的离线全栈工作台设计与安全工程 →](./ch15_offline_fullstack_workbench.md)
