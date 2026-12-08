> [← 上一章：第 12 章 Fisher 信息矩阵、参数补偿与可辨识性诊断](./ch12_fisher_and_identifiability.md) · [返回总目录](./README.md) · [下一章：第 14 章 科研软件架构的真实演化：小计算核、双契约与防静默错误 →](./ch14_scientific_software_architecture.md)

# 第 13 章 实验物理的科学认识论：门禁、盲测与旁路学习

> **本章学科坐标**：实验物理与诊断（核心） · 软件工程与 CI（核心） · Agent 工程（核心） · 统计学习与数值验证（支撑）

### 学习目标

学完本章后，读者应当能够：

1. 准确辨析科研软件验证中的四个独立证据层次——**软件可运行性、字节与哈希完整性、合成数据自洽性、真实实验外部效度**——并严格论证为何前三层全部通过仍不能推导出第四层成立；
2. 掌握科研预注册（Pre-registration）与阶段门（Stage Gate）的代码级实现方法，精读 `src/arspectwin/gates/m2_g2.py` 中的 `G2EvaluationPlan`、`G2TrendMetric` 与 `audit_m2_g2_readiness`，理解为何必须将 `scientific_gate_decision` 硬锁定为 `not_evaluated`；
3. 理解人机分离（Human-in-the-Loop Separation）的物理输入审查机制，剖析 `src/arspectwin/review/physical_inputs.py` 中机器生成审查包与人类独立签署决定之间的密码学哈希绑定与逻辑自洽约束；
4. 掌握机器学习模型在物理光谱诊断中的正确定位与防泄露协议，精读 `src/arspectwin/learn/m1_ridge.py`、`src/arspectwin/learn/m1_frozen_predictor.py` 与 `src/arspectwin/infer/m1_observation_inputs.py`，推导岭回归对偶解、物理分组留出评估与 `truth_policy` 防真值泄露机制；
5. 运行配套实验脚本 [lab13_g2_gate_and_review.py](./labs/lab13_g2_gate_and_review.py)，亲手构造预注册评估计划、触发哈希失配与人工批准拦截，并检验防真值泄露契约。

---

## 13.1 科学软件的认识论陷阱：为什么“测试全绿”不等于“物理正确”？

在计算物理与实验诊断软件的开发实践中，研究者最容易掉入一种极具迷惑性的**科学认识论（Scientific Epistemology）陷阱**：当一套包含数千条单元测试（unit tests）的代码库在持续集成（CI）中全部通过，且在合成光谱反演基准上获得了小于 $1\%$ 的参数恢复误差时，团队很容易产生一种错觉——“模型已经被验证了，可以直接用来诊断真实等离子体腔室中的电子温度”。

这种推论在科学逻辑上是完全断裂的。在反问题领域，Colton 与 Kress 将“用同一套正演模型生成合成观测，再用同一个正演模型去反演参数并宣称精度极高”的做法称为**逆罪（Inverse Crime）**。即便在合成测试中加入了随机噪声、更换了网格分辨率，只要正演物理假设（例如光学薄、Maxwellian EEDF、忽略 4s 阶跃激发、平直响应曲线）在数据生成端与反演端共享同一套理想化前提，反演收敛所证明的仅仅是**数值优化器能够求逆该数学算子**，而丝毫不能证明该数学算子准确描述了实验室里的真实放电。

### 13.1.1 四层验证矩阵：严格区分四类不可通约的证据

为了从制度与代码层面杜绝混淆证据等级的“科学越权宣称”，ArSpecTwin 在全仓库贯彻**四层验证矩阵（Four-Tier Verification Matrix）**，将四类本质不同的证据严格解耦（表 13.1）。

| 验证层次 | 英文术语 | 核验对象与核心问题 | 典型技术手段 | 能证明什么 | **绝不能证明什么** |
|---|---|---|---|---|---|
| **L1：软件可运行性** | Execution & Smoke Verification | 代码能否无报错运行、函数接口是否符合类型与边界契约 | `pytest` 单元测试、`mypy --strict`、`ruff`、端到端冒烟脚本 | 语法、类型、数组形状、异常分支与数值稳定性符合工程预期 | 物理公式正确、原子数据无误、产物未经篡改、模型符合实验 |
| **L2：字节与哈希完整性** | Byte & Cryptographic Integrity | 已保存配置、数据快照与输出产物是否完整、未被静默篡改或截断 | SHA-256 内容哈希校验、`validate_*` 清单核对、不可覆盖目录 | “今天读到的文件”与“当时生成并登记的文件”逐字节一致，内部聚合账目自洽 | 生成这些文件的物理模型或实验标定是正确的 |
| **L3：合成自洽性** | Synthetic Self-Consistency & Recovery | 在已知真值 $\boldsymbol{\theta} _ {\mathrm{true}}$ 的受控模拟中，反演/学习能否恢复参数并识别弱方向 | 合成噪声注入、多起点 WLS/MAP 反演、Fisher/SVD 可辨识性、分组留出岭回归 | 在给定正演假设与噪声模型下，算法可辨识、无数值偏置、误差界与 Cramér–Rao 下界一致 | 真实等离子体满足该正演假设，或真实光谱仪满足通用仪器模板 |
| **L4：真实实验外部效度** | Real Experimental External Validity | 冻结的模型与标定链面对独立真实实验测量与盲测工况时，趋势与定量预测是否吻合 | 真实仪器六类 SI 标定（`EXP-AR-v1.0.0`）、预注册评估计划、盲测对比、跨诊断交叉验证（如探针/LIF） | 模型在明确声明的工况范围与不确定度内具备物理预测与诊断能力 | 任意工况外推（如从低压 CCP 外推至高电离 HiPIMS 峰值）仍然成立 |

从逻辑蕴含关系上看，这四个层次构成一条**单向必要条件链**，而非充分条件链：

$$
\text{L4 成立} \;\xRightarrow{\text{工程上需要}}\; \text{L3 自洽} \;\xRightarrow{\text{需要}}\; \text{L2 完整} \;\xRightarrow{\text{需要}}\; \text{L1 可运行}
$$

反向箭头在任何一节都不成立：

$$
\text{L1 可运行} \;\not\Rightarrow\; \text{L2 完整} \;\not\Rightarrow\; \text{L3 自洽} \;\not\Rightarrow\; \text{L4 物理正确}
$$

### 13.1.2 仓库中的真实认识论案例

上述四层划分并非抽象的哲学宣言，而是 ArSpecTwin 在开发过程中多次真实遭遇的工程教训：

1. **L2 $\not\Rightarrow$ L4（静态复验的诚实边界）**：在 `src/arspectwin/simulate/preview.py` 中，函数 `validate_m1_simulation_preview` 会逐一核对 `.npz`、`.png` 与清单 JSON 的 SHA-256 哈希，并验证源谱积分与探测器总计数在 `rtol=1e-12` 内守恒。然而，其返回类型 `ValidatedM1SimulationPreviewArtifact` 的文档字符串（docstring）第一行便赫然写着：
   ```python
   @dataclass(frozen=True)
   class ValidatedM1SimulationPreviewArtifact:
       """Static integrity result, not physical or experimental validation."""
   ```
   即使一个预览产物以 $10^{-12}$ 精度通过了全部静态校验，它所用的光谱仪配置仍带有 `simulation_assumption_only: true` 标记，所代表的只是“受控模拟假设下的字节未受损产物”。
2. **L1 & L3 $\not\Rightarrow$ L4（默认光子能量约定的 $2.7\times 10^{-4}$ 偏差）**：如第 2 章与 `docs/PHYSICS_AUDIT.md` 所述，旧 M1 与约化 CR 路径默认采用 `TABULATED_WAVELENGTH`（ $hc/\lambda_{\mathrm{air}}$ ）而非真空能级差 $\Delta E \cdot e$ 。在 650–950 nm 空气波长下，二者存在 $+0.0274158\%$ 至 $+0.0275971\%$ 的系统差异。这一约定在 L1（所有测试通过）、L2（全部冻结金样本哈希精确吻合）和 L3（合成反演完美自洽）三层均表现为“完全正常”，唯有回到第一性原理物理审查（向 L4 对齐）时才被识别并量化。
3. **L3 $\not\Rightarrow$ L4（751 nm 通道缺项与未标定仪器）**：第 4 章的 15 态约化 CR 模型若缺少经过人工审查的 $4s \to 4p$ 阶跃激发截面来源，在合成测试中仍可以闭环运行并得到平滑曲线；同样，第 10 章的 `EXP-AR-v1.0.0` 实验接口在缺少真实单色仪/PMT/阵列标定表时处于 `awaiting_experimental_data` 隔离态。任何把 L3 合成结果包装为“实测验证”的表述，都直接违反科研诚信底线。

### 13.1.3 为什么必须用类型系统强制“科研诚实性”？

如果仅靠 README 文档或口头规范提醒开发者“不要把模拟说成实验”“不要先看实验结果再改阈值”，在高压科研迭代或自动化脚本（乃至大语言模型智能体）介入时，这些软约束几乎必然会被无意突破。ArSpecTwin 的核心认识论设计原则是：**把科学方法论的硬约束下沉为确定性的类型契约与运行期门禁**。具体表现为三道制度化防线：

- **第一道防线（预注册阶段门）**：通过 `src/arspectwin/gates/m2_g2.py` 强制评估指标、方向、阈值与消融实验清单在看到实验对比结果之前冻结；
- **第二道防线（人机分离物理审查）**：通过 `src/arspectwin/review/physical_inputs.py` 将机器的确定性清单生成与人类的物理批准拆分为密码学绑定的两个独立文档，杜绝“生成即批准”；
- **第三道防线（防泄露盲测与旁路学习隔离）**：通过 `src/arspectwin/infer/m1_observation_inputs.py` 的 `truth_policy` 与 `src/arspectwin/learn/m1_frozen_predictor.py` 的只读准入契约，把机器学习严格限定为“不混入物理求解主链、不触碰真值标签的旁路基线”。

下面三节我们将逐一精读这三套核心源码。

---

## 13.2 阶段门与预注册评估计划：精读 `src/arspectwin/gates/m2_g2.py`

在实验物理与计算科学中，当理论模型首次面对真实实验数据时，最常见也最隐蔽的认识论偏差有两类：

1. **HARKing（Hypothesizing After the Results are Known，看结果后提出假设）**：先跑完模型与实验的对比，发现某几条谱线趋势吻合得不错、另几条误差很大，于是事后宣称“我们本来就只打算评估这几条线的单调相关性”；
2. **p-hacking / 阈值漂移（Metric & Threshold Shopping）**：原本期待归一化均方根误差低于 $5\%$ ，看到实测结果是 $14\%$ 后，悄悄把验收标准改成 $15\%$ ，或把定量误差指标换成更宽松的秩相关系数，再宣布“模型通过实验验证”。

在医学临床试验与粒子物理盲分析（blind analysis）中，根治这类偏差的标准范式是**预注册（Pre-registration）**：在解盲（unblinding）并计算实验对比指标之前，先把评价指标、统计量定义、验收阈值、必做消融对照以及失败后的处置动作公开锁定并打上时间戳与内容哈希。`src/arspectwin/gates/m2_g2.py` 正是将这一科学范式编译进 Python/Pydantic 契约的范本。

### 13.2.1 三类趋势统计量与方向约束（`G2TrendMetric`）

对于 M2 约化碰撞–辐射模型的第二阶段验证门（G2，关注随实验工况变化的趋势一致性），`m2_g2.py` 在 `TrendStatistic` 枚举中严格限定了三类统计量，并在 `AcceptanceDirection` 中限定了两种验收方向（`MINIMUM` 表示越大越好、须不低于阈值；`MAXIMUM` 表示越小越好、须不高于阈值）。

设沿 $K$ 个实验工况控制变量（如气压、放电功率或延迟时间）排列的观测序列为 $\mathbf{y} = (y_1, \dots, y_K)$ ，模型预测序列为 $\hat{\mathbf{y}} = (\hat{y} _ 1, \dots, \hat{y} _ K)$ ，三类统计量的数学含义与值域边界如下：

1. **斯皮尔曼秩相关系数（`SPEARMAN_CORRELATION`）**：

   ```math
   \rho_s = \frac{\operatorname{cov}(R(\mathbf{y}), R(\hat{\mathbf{y}}))}{\sigma_{R(\mathbf{y})}\,\sigma_{R(\hat{\mathbf{y}})}} \in [-1, 1]
   ```

   其中 $R(\cdot)$ 表示样本秩次（无量纲）。它对单调非线性畸变不敏感，专门检验模型能否正确复现观测量的单调增减顺序。由于相关性越大越好，**验收方向必须为 `MINIMUM`**，阈值必须落在闭区间 $[-1, 1]$ 。

2. **归一化均方根误差（`NORMALIZED_RMSE`）**：

   ```math
   \mathrm{NRMSE} = \frac{1}{S_{\mathrm{norm}}}\sqrt{\frac{1}{K}\sum_{k=1}^{K}\left(\hat{y}_k - y_k\right)^2} \ge 0
   ```

   其中 $S_{\mathrm{norm}} > 0$ 为预注册协议声明的归一化尺度（与 $y_k$ 同单位，从而使 $\mathrm{NRMSE}$ 无量纲）。它直接惩罚定量幅值偏离。由于误差越小越好，**验收方向必须为 `MAXIMUM`**，阈值必须满足非负性 $\ge 0$ 。

3. **有符号斜率一致率（`SIGNED_SLOPE_AGREEMENT`）**：
   设相邻或配对工况对集合 $\mathcal{P}$ 中，实验增量 $\Delta y_{ij} = y_j - y_i$ 与模型增量 $\Delta \hat{y} _ {ij} = \hat{y} _ j - \hat{y} _ i$ 符号一致的比例定义为：

   ```math
   S_{\mathrm{slope}} = \frac{1}{|\mathcal{P}|}\sum_{(i,j)\in\mathcal{P}} \mathbb{I}\!\left[\operatorname{sgn}(\Delta \hat{y}_{ij}) = \operatorname{sgn}(\Delta y_{ij})\right] \in [0, 1]
   ```

   该指标刻画模型对局部响应导数（微分趋势）方向的捕捉能力。由于一致率越高越好，**验收方向必须为 `MINIMUM`**，阈值必须落在 $[0, 1]$ 。

在 `G2TrendMetric`（`src/arspectwin/gates/m2_g2.py` 第 49–86 行）中，代码通过 `finite_threshold` 拒绝 `NaN`/`Inf`，并通过模型级校验器 `statistic_matches_threshold_and_direction` 强制锁死统计量、方向与值域的三元对应关系：

```python
@model_validator(mode="after")
def statistic_matches_threshold_and_direction(self) -> G2TrendMetric:
    expected_direction = {
        TrendStatistic.SPEARMAN_CORRELATION: AcceptanceDirection.MINIMUM,
        TrendStatistic.NORMALIZED_RMSE: AcceptanceDirection.MAXIMUM,
        TrendStatistic.SIGNED_SLOPE_AGREEMENT: AcceptanceDirection.MINIMUM,
    }[self.statistic]
    if self.acceptance_direction is not expected_direction:
        raise ValueError(f"{self.statistic.value} requires {expected_direction.value} acceptance")
```

这样一来，任何把 `normalized_rmse` 错写成 `minimum`（从而造成“误差越大反而越容易通过”的致命逻辑反演），或者把 `signed_slope_agreement` 阈值设为 `1.2` 的配置，都会在加载阶段即刻报错拒绝。此外，每条指标都必须附带非空的 `observed_quantity`、`unit` 与 `scientific_rationale`（科学理由），杜绝无物理依据的随意凑数。

### 13.2.2 预注册冻结状态机（`G2EvaluationPlan`）

单个指标契约之上，整个评估方案由 `G2EvaluationPlan`（第 89–124 行）封装。它定义了五个关键的科研治理字段：

- `review_status: Literal["pending", "approved", "rejected"]`：人工评审状态；
- `reviewer: str | None` 与 `reviewed_at: datetime | None`：签署人与带时区的时间戳；
- `frozen_before_evaluation: bool = False`：**是否在接触实验对比结果前已完成冻结**；
- `required_ablation_ids: tuple[str, ...]`：必须并行运行的物理机制消融对照清单（例如关闭共振逃逸因子、关闭特定弛豫通道，验证模型改善是否确由目标物理机制贡献而非自由参数过拟合）；
- `failure_action: str`：一旦未来实测不达标时预先承诺的处置动作（例如回退修正碰撞截面或标定模型，而非事后放宽阈值）。

`validate_review_and_protocol` 构筑了一套严密的**状态机不变量**（表 13.2），任何违反科学程序的状态组合都无法实例化。

| 状态约束 | 代码校验逻辑 | 防范的科研失范行为 |
|---|---|---|
| 待审态洁净 | `review_status == "pending"` 时，`reviewer` 与 `reviewed_at` 必须均为 `None` | 禁止草稿计划提前挂名审查人制造“半批准”假象 |
| 已决态追责 | `review_status in {"approved", "rejected"}` 时，必须同时提供非空 `reviewer` 与含 `tzinfo`/`utcoffset()` 的时区感知 `reviewed_at` | 杜绝匿名批准与无时区歧义时间戳（保证与实验数据采集时间的先后可证伪） |
| **先冻结后批准** | `review_status == "approved"` 时，`frozen_before_evaluation` 必须为 `True` | **核心防 HARKing 护栏**：未在评估前冻结的计划绝不可进入 `approved` 态 |
| **强制消融对照** | `review_status == "approved"` 时，`required_ablation_ids` 不得为空 | 防止仅靠单一拟合好坏下结论，强迫验证物理机制的因果贡献 |
| 标识唯一性 | `metrics` 中 `metric_id` 唯一，`required_ablation_ids` 唯一 | 防止重复指标在汇总统计中变相加权 |

### 13.2.3 十项前提审计与“永不自动通过”铁律

拥有预注册评估计划只是 G2 就绪条件之一。真实的物理对比需要原子快照、选线、约化 CR 拓扑、碰撞截面、BOLSIG+ 速率快照、4s 有效弛豫快照、人工审核后的实验入库报告与冻结评估计划全部到位且逐一绑定哈希。

仓库中的真实门禁配置文件 `configs/gates/ar_i_m2_g2_readiness_v0.1.0.yaml` 列出了 **10 项前置需求**（`requirements`）。我们可以观察其诚实的当前状态：
- 前 5 项（`atomic_snapshot_identity`、`atomic_snapshot_human_review`、`line_selection_human_review`、`reduced_cr_topology_human_review`、`collision_source_and_mapping_human_review`）已配置仓库内相对路径与精确 `sha256:` 哈希，并要求 `review_status` 等于 `human_reviewed`；
- 后 5 项（`electron_impact_rate_snapshot`、`electron_impact_rate_human_review`、`effective_4s_relaxation_snapshot`、`approved_experimental_intake`、`frozen_g2_evaluation_plan`）的 `path` 与 `expected_sha256` 均为 `null`——它们诚实地处于“尚未配置”的阻断状态，等待外部 BOLSIG+ 速率计算、真实实验入库与人工预注册完成。

`audit_m2_g2_readiness`（第 292–420 行）对每一项 `GateInputRequirement` 执行严格有序的六级流水线检查（绝不提前短路跳过其余项，而是保留全部阻断与失败清单供一次性排障）：

1. **路径配置检查**：`path is None` $\to$ `status="blocked"`, `reason_code="path_not_configured"`；
2. **路径安全与根目录逃逸检查**：在配置校验期已拒绝反斜杠 `\`、绝对路径、`.` 与 `..`；运行期 `resolve()` 后再次检查 `candidate.is_relative_to(root)`，防范符号链接逃逸 $\to$ 失败则 `status="failed"`, `reason_code="path_escapes_project_root"`；
3. **文件存在性检查**：`not candidate.is_file()` $\to$ `status="blocked"`, `reason_code="file_missing"`；
4. **哈希冻结与一致性检查**：`expected_sha256 is None` $\to$ `blocked`（`expected_hash_not_frozen`）；实际哈希不等于期望哈希 $\to$ `failed`（`file_hash_mismatch`）；
5. **领域语义校验**：按 `SemanticValidator` 枚举的 8 种解析器（`yaml_mapping`、`atomic_snapshot`、`line_selection`、`cr_topology`、`rate_snapshot`、`effective_relaxation`、`experiment_intake_report`、`g2_evaluation_plan`）真实调用对应领域加载器，任何解析或约束报错 $\to$ `failed`（`semantic_validation_failed`）；
6. **人工批准字段检查**：若配置了 `approval_field`（支持点分嵌套路径 `_approval_value`），检查提取值是否落入 `accepted_approval_values`；不满足 $\to$ `blocked`（`approval_not_satisfied`）。

最后，报告的聚合状态 `status` 遵循严格的优先级：只要 `failed_count > 0` 则总体为 `"failed"`；否则只要 `blocked_count > 0` 则为 `"blocked"`；唯有全部 10 项均为 `"satisfied"` 时，总体状态才变为 `"ready_for_evaluation"`。

请特别留意 `src/arspectwin/gates/m2_g2.py` 第 1 行与第 200–208 行的两处硬性约束：

```python
"""M2/G2 input-readiness audit with no automatic scientific pass decision."""

...


class M2G2ReadinessReport(StrictModel):
    ...
    evaluation_policy: Literal["readiness_only_no_automatic_scientific_pass"]
    ...
    status: ReadinessStatus  # Literal["blocked", "failed", "ready_for_evaluation"]
    scientific_gate_decision: Literal["not_evaluated"] = "not_evaluated"
```

为什么 `gates` 模块宁可把 `scientific_gate_decision` 在类型系统里写死成唯一字面量 `"not_evaluated"`，也绝不允许代码输出 `"scientific_pass"`？

答案直指实验物理学的核心认识论：**输入就绪度审计属于 L1 + L2 层的程序合规性检查，而“模型是否通过科学验证”属于 L4 层的物理判断**。即使全部 10 项输入文件都齐全、哈希一致、格式合法、也获得了前期人工审签，程序也只是证明了“现在具备了开展一次诚实科学对照的前提条件（`ready_for_evaluation`）”，距离得出科学结论还差完整的实验测量对比、误差传播分析、消融归因与同行物理审视。把 `no_automatic_scientific_pass` 铸入 `Literal` 类型，就是在代码层面永久封死了“自动脚本一键盖章宣布物理理论成立”的后门。同时，`write_m2_g2_readiness_report` 拒绝覆盖已有报告（`FileExistsError`），并为规范 JSON 附加 `content_sha256`，确保每一次审计历史不可抹除。

---

## 13.3 人机分离的物理输入审查包：精读 `src/arspectwin/review/physical_inputs.py`

在上一节中我们看到，G2 阶段门要求原子数据、选线、CR 拓扑与碰撞截面都必须经过人工审查。然而在实际科研协作中，“人工审查”常常流于形式——审查者拿到一个几万行的原始 YAML 或 LXCat 文本文件，很难看清“到底选了哪几条线、阈值能量与能级是怎么配对的、哪些过程被默认关掉了、哪些物理数据还缺失”。如果让脚本替人类填上 `review_status: approved`，那更是赤裸裸的自我欺骗。

`src/arspectwin/review/physical_inputs.py` 用一种极为干净的**人机分离（Human–Machine Separation）双文档架构**解决了这一难题。其模块顶行文档字符串精准概括了全篇要旨：

```python
"""Auditable M2 physical-input review without manufacturing human approval."""
```

### 13.3.1 机器的职责：汇总、交叉检验、暴露局限，绝不越俎代庖

机器在 `build_physical_input_review_packet`（第 253–417 行）中承担全部繁琐但确定性的证据组装与一致性审计工作：

1. **绑定精确输入文件哈希而不复制原始大数组**：审查包 `PhysicalInputReviewPacket` 记录四份核心输入文件的 `ReviewFileIdentity`（`atomic_snapshot`、`line_selection`、`cr_topology`、`lxcat_cross_sections` 各自的 `sha256:` 摘要）以及 `LXCatReviewSource` 元信息（平台、贡献者数据库、版本、访问日期、版权状态 `rights_status`）。正如函数 docstring 所强调的“without copying cross-section arrays”，此举既使审查包轻量可读，又严格遵守 LXCat 数据库禁止未经许可二次分发原始截面表的许可协议。
2. **跨文档物理一致性硬校验**：
   - 调用 `validate_reduced_cr_topology` 校验 CR 拓扑与原子快照的绑定关系及文件哈希；
   - 调用 `match_line_selection` 匹配所选谱线并保留每条跃迁的波长介质、爱因斯坦 $A$ 系数、相对不确定度、精度等级代码（`einstein_a_accuracy_code`）、参考文献及选线理由；
   - 调用 `map_ground_excitation_to_atomic_levels` 按给定能量容差 `mapping_tolerance_eV` 将 LXCat 基态电子碰撞激发过程映射到原子能级，并执行**严格集合相等断言**：
     ```python
     if mapped_atomic_ids != topology_atomic_ids:
         missing = sorted(topology_atomic_ids - mapped_atomic_ids)
         extra = sorted(mapped_atomic_ids - topology_atomic_ids)
         raise ValueError(...)
     ```
     只要存在哪怕一个拓扑激发态没有匹配到基态激发截面，或者多出了拓扑外能级，机器直接拒绝打包。
3. **覆盖率统计与内部自检**：构造 `ReviewCoverage`（包含原子来源数、选线数、拓扑态数、过程控制组数、基态激发总映射数以及 `4s`/`4p` 分类映射数），并在 `validate_internal_counts_and_identifiers` 中复核这些计数字段与明细列表长度、过程组计数严格一致，且所有六类标识符均无重复。
4. **主动亮明“已知缺口”与 8 项固定待审清单**：机器不会隐瞒模型缺陷，而是在 `limitations` 中显式写入 `missing_stepwise_4s_to_4p_source`（声明本包未提供经审查的 $4s \to 4p$ 阶跃激发截面/速率，要求保持 `electron_4s_to_4p` 关闭或另行审查补充数据源），并附上固定 8 项 `_CHECKLIST`（表 13.3），每一项的 `status` 类型都锁死为 `Literal["pending"] = "pending"`。

| 序号 | 清单项 `item_id` | 人类审查者必须核验的物理与合规内容 |
|---|---|---|
| 1 | `atomic_source_identity_and_rights` | 原子数据来源身份、版本、访问日期、哈希及合法复用权限 |
| 2 | `wavelength_medium_and_selected_lines` | 实测波长、空气/真空介质约定及所选 Ar I 谱线的诊断适用性 |
| 3 | `transition_probability_references` | 爱因斯坦 $A_{ul}$ 系数、不确定度、精度代码、缺失字段与文献出处 |
| 4 | `topology_state_roles` | 基态、 $4s$ （亚稳/共振）与 $4p$ 态的能级身份与动力学角色指派 |
| 5 | `process_switches_and_closed_boundary` | 过程开关默认态、必选过程组、闭合中性系统边界与消融路径 |
| 6 | `lxcat_source_identity_and_rights` | LXCat 贡献库版本、访问日期、哈希以及“禁止再分发”合规状态 |
| 7 | `threshold_to_level_mapping` | 基态激发阈值能量到原子能级的逐项配对及能量容差合理性 |
| 8 | `missing_stepwise_process_scope` | 是否接受“缺 $4s \to 4p$ 阶跃激发源（默认关闭）”的适用范围边界 |

最关键的是，`PhysicalInputReviewPacket` 的状态字段定义为：

```python
status: Literal["pending_human_review"] = "pending_human_review"
```

也就是说，**机器产出的审查包在类型定义上永远只能是“等待人类审查”**。当 `write_physical_input_review_packet`（第 430–445 行）将其落盘时，先检查目标文件不可存在（防覆盖），再对剔除 `content_sha256` 后的规范化 JSON（`sort_keys=True, separators=(",", ":"), allow_nan=False`）计算 64 位小写十六进制 SHA-256 写入 `content_sha256`。

### 13.3.2 人类的职责：独立决定文档与密码学防篡改绑定

人类的审查结论绝不回写到机器生成的审查包 JSON 中，而是由物理学家在另一个独立文件（YAML 或 JSON）中撰写，由 `PhysicalInputReviewDecision`（第 174–196 行）严格解析校验：

- **强制追责与时区**：`reviewer` 非空，`reviewed_at` 必须携带明确时区偏移（`tzinfo` 与 `utcoffset()` 非空）；
- **逐项表态与理由**：`items` 为 `ReviewItemDecision` 元组，每一项必须明确写明 `decision: Literal["approved", "rejected"]` 及非空的审查意见 `notes`；
- **总体与局部逻辑一致**：`validate_human_decision` 强制检查两条逻辑铁律——若任意单项为 `"rejected"`，则 `overall_decision` **不得**为 `"approved"`；反之，若 `overall_decision == "rejected"`，则**必须**指出至少一个被否决的单项（防止“无理由整体驳回”导致无法整改）。

当验证函数 `validate_physical_input_review_decision(packet, decision)`（第 480–495 行）执行时，它把机器审查包与人类决定文档用三条硬锁铆接在一起：

1. `packet` 必须是从磁盘经 `load_physical_input_review_packet` 加载且重新计算的规范 JSON 哈希与内嵌 `content_sha256` 一致的已落盘文档；
2. `decision.packet_id == packet.packet_id` 且 `decision.packet_content_sha256 == packet.content_sha256`；
3. `{item.item_id for item in decision.items} == {item.item_id for item in packet.checklist}` 且条目数量精确相等（一项不能少，一项不能多）。

这种设计的精妙之处在于形成了一个**防抵赖、防篡改的闭环**：假设审查完成后，某位开发者（或自动化工具）顺手改大了 `mapping_tolerance_eV` 或偷偷替换了选线表中的一条弱线，重新生成的审查包 `content_sha256` 将立刻发生变化；原本的人类批准文件 `decision` 在下一秒就会在 `validate_physical_input_review_decision` 中因哈希失配而自动作废，逼迫团队对变动后的物理输入重新进行实质性审查。

### 13.3.3 为什么严禁在生成审查包的同时自动写入 `approved`？

在实际工程中常有初学者发问：“既然机器已经把哈希、拓扑双射、选线匹配全都校验通过了，为什么不干脆加一个 `--auto-approve` 标志直接生成 `approved` 决策文件，省得人工手动填一遍？”

答案有三层：
- **第一，机器校验的是“语法与内部一致”，而非“物理适用性”**。例如，一条 NIST 谱线可能缺少爱因斯坦 $A$ 系数的不确定度或精度代码（`D`/`E` 级误差可达 $50\%$ ），机器只能把 `einstein_a_accuracy_code` 忠实列出来，但“在当前诊断精度目标下能否容忍这条线的 $A$ 值误差”只能由物理学家结合实验目标裁决。
- **第二，规避法务与学术合规风险**。LXCat 数据的 `rights_status` 与原子数据许可条款涉及真实外部版权约束，机器无法判断研究者所在机构是否已按贡献者要求履行引用与非再分发义务。
- **第三，防范“同体自证”的制度失效**。生成脚本的作者（或编程智能体）与审查背书者若合二为一、在同一毫秒内自动盖章，审查机制就会退化为纯粹的“橡皮图章（rubber stamp）”。强行把审查包与决定文档分离，并在 `PhysicalInputReviewPacket` 上用 `Literal["pending_human_review"]` 锁死，正是用软件工程手段捍卫科学问责链条的真实性。

---

## 13.4 机器学习在物理诊断中的边界：旁路岭回归与冻结预测器

随着数据驱动方法在低温等离子体领域兴起，越来越多的研究尝试训练机器学习模型直接从 OES 光谱映射到等离子体参数（端到端代理反演）。然而，若缺乏严格的认识论边界，黑箱或半黑箱学习器极易带来三大危害：**跨物理工况样本泄露（Data Leakage）导致的虚假高精度、训练域外静默外推给出非物理参数（如负温度）、以及将无不确定度保证的经验回归混入物理求解主链**。

在 ArSpecTwin 的架构中，机器学习被明确定义为**“旁路基线（Sidecar Baseline）”**——如 `docs/ARCHITECTURE.md` §4.4 所述，它只作为与确定性物理反演（WLS/MAP）平行对照的快速参考支线，**永不参与物理求解主链，且在线上界面严格只读**。本节精读 `src/arspectwin/learn/m1_ridge.py`、`src/arspectwin/learn/m1_frozen_predictor.py` 与 `src/arspectwin/infer/m1_observation_inputs.py`，剖析其数学构造与四道防泄露工程防线。

### 13.4.1 变换岭回归（Transformed Ridge Baseline）的数学形式与对偶求解

在 `src/arspectwin/learn/m1_ridge.py` 中，基准学习器面对的是经仪器掩膜过滤后的二维像素计数矩阵 $\mathbf{C} \in \mathbb{R}^{n \times d}$ 、布尔可用掩膜 $\mathbf{M} \in \{0, 1\}^{n \times d}$ 、正曝光时间向量 $\mathbf{t} _ {\mathrm{exp}} \in \mathbb{R} _ {>0}^{n}$ 以及 6 维国际单位制（SI）目标参数矩阵 $\mathbf{T} _ {\mathrm{SI}} \in \mathbb{R}^{n \times 6}$ （见 `datasets/m1_learning.py`：`TARGET_NAMES` 为开尔文激发温度 `excitation_temperature_K` 及后五个联合反演参数，对应单位 `K`, `m^-2`, `m`, `W m^-2 sr^-1 m^-1`, `1`, `1`）。

**第一步：仅依赖训练集的非线性动态范围压缩与特征构造**（`_training_transform` 与 `RidgeModel.features`，第 70–178 行）。

由于氩发射光谱中强线（如 811.5 nm）与弱线或背景翼的计数率常常相差 $3\text{–}5$ 个数量级，直接把原始计数率送入线性岭回归会被极少数强线像素完全主导。代码按以下四步构造 $(2d+1)$ 维标准化特征矩阵 $\mathbf{X} \in \mathbb{R}^{n \times (2d+1)}$ ：

1. 计算可用像素的计数率（单位 $\mathrm{counts\,s^{-1}}$ ），掩膜外置零：

   ```math
   r_{ij} = \begin{cases} c_{ij} / t_{\mathrm{exp}, i}, & M_{ij} = 1 \\ 0, & M_{ij} = 0 \end{cases}
   ```

2. 仅在训练集上对每个像素 $j$ 计算均方根（RMS）速率尺度 $s_j = \sqrt{\frac{1}{\max(\sum_i M_{ij}, 1)}\sum_{i} r_{ij}^2}$ （若 $s_j = 0$ 则取 $1.0$ ），做**反双曲正弦变换（arcsinh transform）**：

   ```math
   z_{ij} = \operatorname{arsinh}\!\left(\frac{r_{ij}}{s_j}\right) = \ln\!\left(\frac{r_{ij}}{s_j} + \sqrt{\left(\frac{r_{ij}}{s_j}\right)^2 + 1}\right)
   ```

   选择 $\operatorname{arsinh}$ 而非 $\ln$ 的科学计算考量十分精巧：当 $|r_{ij}| \ll s_j$ 时， $\operatorname{arsinh}(u) \approx u$ 保持线性且在 $r_{ij} \le 0$ （暗扣除后可能出现的微小负计数）处处处光滑有限；当 $r_{ij} \gg s_j$ 时， $\operatorname{arsinh}(u) \approx \ln(2u)$ 实现对数级压缩，避免强谱线淹没弱谱线。
3. 对不可用像素（如饱和或坏像元， $M_{ij}=0$ ）用训练集该像素的均值 $\bar{z} _ j^{\mathrm{train}}$ 填补，并将填补后的特征、二值掩膜 $M_{ij}$ 以及对数曝光时间 $\ln(t_{\mathrm{exp},i} / 1\,\mathrm{s})$ 按列拼接，得到原始特征行向量 $\mathbf{u} _ i \in \mathbb{R}^{2d+1}$ 。保留掩膜列使线性模型能够感知“某像素是由于饱和被掩蔽还是本来就没有信号”。
4. 使用训练集均值 $\boldsymbol{\mu} _ u$ 与标准差 $\boldsymbol{\sigma} _ u$ （若 $\sigma_{u,k} \le 10^{-12}$ 则回退为 $1.0$ 防除零）做 Z-score 标准化：

   ```math
   \mathbf{x}_i = (\mathbf{u}_i - \boldsymbol{\mu}_u) \oslash \boldsymbol{\sigma}_u
   ```

**第二步：多目标岭回归与对偶线性求解**（`fit_ridge`，第 181–204 行）。

将训练集 6 维 SI 目标同样按训练集均值 $\boldsymbol{\mu} _ y$ 与标准差 $\boldsymbol{\sigma} _ y$ 标准化为 $\mathbf{Y} = (\mathbf{T} _ {\mathrm{SI}} - \mathbf{1}\boldsymbol{\mu} _ y^{\mathsf{T}})\operatorname{diag}(\boldsymbol{\sigma} _ y)^{-1} \in \mathbb{R}^{n \times 6}$ （注意若任意目标在训练集中方差为零即常数目标，`_training_transform` 直接抛出 `ValueError` 拒绝拟合）。多目标岭回归最小化如下 Frobenius 范数正则化目标函数：

$$
\min_{\mathbf{W} \in \mathbb{R}^{p \times 6}} \; \|\mathbf{X}\mathbf{W} - \mathbf{Y}\|_{\mathrm{F}}^2 + \alpha \|\mathbf{W}\|_{\mathrm{F}}^2, \qquad \alpha > 0
$$

由于 $\mathbf{X}$ 与 $\mathbf{Y}$ 均已关于训练集中心化，等效截距项隐含在 $\boldsymbol{\mu} _ y$ 中且不受 $\ell_2$ 惩罚。其关于第 $m$ 个目标列 $\mathbf{w} _ m$ 的解等价于经典单目标岭回归 $\min_{\mathbf{w} _ m} \|\mathbf{X}\mathbf{w} _ m - \mathbf{y} _ m\| _ 2^2 + \alpha \|\mathbf{w} _ m\| _ 2^2$ 。

原问题（primal）正规方程需要求解 $p \times p$ 线性系统 $(\mathbf{X}^{\mathsf{T}}\mathbf{X} + \alpha \mathbf{I} _ p)\hat{\mathbf{W}} = \mathbf{X}^{\mathsf{T}}\mathbf{Y}$ 。但在光谱像素空间中， $d \approx 804$ 时特征维度 $p = 2d + 1 \approx 1609$ ，而小规模科研训练批样本数往往满足 $n \ll p$ 。利用矩阵推入恒等式（Push-through Identity）：

$$
(\mathbf{X}^{\mathsf{T}}\mathbf{X} + \alpha \mathbf{I}_p)^{-1}\mathbf{X}^{\mathsf{T}} = \mathbf{X}^{\mathsf{T}}(\mathbf{X}\mathbf{X}^{\mathsf{T}} + \alpha \mathbf{I}_n)^{-1}
$$

`fit_ridge` 第 194 行直接采用**对偶求解（Dual Solve）**：

```python
# Dual CPU solve avoids an approximately 1609 x 1609 primal matrix in this small batch.
coefficients = x.T @ np.linalg.solve(x @ x.T + alpha * np.eye(x.shape[0]), y)
```

该对偶公式在数学上与原问题严格等价（并在后验检查中对照正规方程残差容差 `NORMAL_EQUATION_RTOL = 1e-10`），却把矩阵分解维度从 $p \times p$ 降至 $n \times n$ ，既显著降低计算量，又避免了显式求逆带来的数值误差。预测时再按 $\hat{\mathbf{T}} _ {\mathrm{SI}} = (\mathbf{X} _ {\mathrm{new}}\hat{\mathbf{W}})\operatorname{diag}(\boldsymbol{\sigma} _ y) + \mathbf{1}\boldsymbol{\mu} _ y^{\mathsf{T}}$ 还原到 SI 物理单位。

### 13.4.2 物理分组防泄露与“绝不剪裁非物理输出”

光谱数据集的每一组真实物理状态 $\boldsymbol{\theta} _ {\mathrm{p}}$ 通常会产生多个不同曝光时间或随机噪声实现的观测副本。如果像普通机器学习教程那样做“按行随机切分（random row split）”，同一物理状态的噪声副本就会同时出现在训练集和测试集里，模型只需记住谱形指纹即可获得惊人的假低误差——这是典型的**跨划分信息泄露（Split Leakage）**。

ArSpecTwin 在三处建立了结构化防泄露协议：

1. **物理组不相交划分**：`datasets/m1_learning.py` 的 `M1LearningDatasetConfig.disjoint_cases` 与 `METHOD = "truth_labeled_masked_counts_with_source_physics_group_disjoint_partitions"` 强制 `train`/`validation`/`test` 三组在物理工况层面严格不相交；`learn/m1_evaluation_protocol.py` 更提供 `overlapping_rows` 函数（容差 `OVERLAP_ATOL = 1e-12`），跨曝光、跨噪声检测新旧数据集间是否存在物理状态向量别名重叠。
2. **签名级隔离测试集**：查看 `m1_ridge.py` 第 236–254 行的超参数选择函数：
   ```python
   def select_ridge(
       train: Batch,
       validation: Batch,
       validation_groups: NDArray[np.str_],
       alpha_candidates: tuple[float, ...],
   ) -> tuple[RidgeModel, list[dict[str, Any]]]:
       """No test argument: all fitted transforms and targets originate from train only."""
   ```
   `select_ridge` 在函数签名上根本**没有 `test` 参数**！所有特征缩放器（`rate_scale`、`imputation_mean`、`feature_mean`、`feature_scale`）和目标归一化尺度（`target_scale_SI`）均严格仅由 `train` 估计，超参数 $\alpha$ 严格仅由 `validation` 上的等物理组加权指标选出。
3. **等物理组加权指标（`group_metrics`）**：设验证或测试集中共有 $G$ 个互异的物理组，样本 $i$ 所属物理组 $g(i)$ 含 $n_{g(i)}$ 条样本，则赋予样本 $i$ 的权重为：

   ```math
   w_i = \frac{1}{G \cdot n_{g(i)}}, \qquad \sum_{i=1}^{n} w_i = 1
   ```

   据此计算各目标的加权均方根误差，并除以**训练集**尺度 $\sigma_{y,m}^{\mathrm{train}}$ ，取 6 维均值作为综合得分。这样无论某物理工况重复采样了 2 次还是 20 次，其在评估总分中占有完全平等的话语权。
4. **严禁剪裁非物理输出**：`RidgeModel.predict` 的 docstring 明确警示：“`Return un-clipped SI predictions; caller must retain physical-status flags.`”因为线性外推完全可能预测出负温度或 $|\text{tilt}| \ge 1$ ，`_physical_status`（第 261–266 行）会如实将其标记为 `"predicted_nonphysical"` 而绝不用 `np.clip` 掩盖——在科研评估中，把非物理外推偷偷截断回合法边界是一种严重的美化数据行为。

### 13.4.3 盲测观测包的 `truth_policy` 与冻结只读预测器

当观测数据需要送入反演器或盲测评估流程时，如何从工程上保证“输入包里绝不夹带真值标签或参考答案”？答案写在 `src/arspectwin/infer/m1_observation_inputs.py` 中：

```python
ARRAY_KEYS = (
    "pixel_centers_m",
    "pixel_edges_m",
    "observed_counts",
    "sigma_counts",
    "usable_mask",
    "exposure_s",
)
...


class ObservationPacketManifest(StrictModel):
    ...
    truth_policy: Literal["no_targets_expected_spectra_or_estimates_in_packet"]
```

在 `_check_arrays`（第 100–120 行）中，加载器严格断言 `.npz` 文件中的键集合必须**恰好等于** `ARRAY_KEYS` 这 6 个纯观测物理量，任何多余字段（例如不小心打包进去的 `targets_SI`、`expected_counts` 或 `true_temperature`）都会直接触发 `ValueError("native observation array contract rejects truth, predictions or extra fields")`。这就为盲测（blind test）提供了结构级的物理隔离。

而在下游展示端，`src/arspectwin/learn/m1_frozen_predictor.py` 的 `FrozenFeaturePredictors` 与 `predict_observation` 则构筑了另一重防线：

- **仅哈希准入，不碰标签、不重训**：类文档字符串声明 `Hash-only admission; never load labels or invoke model validation replay`。初始化时通过 `check_sources` 逐一验证全部上游训练清单、状态自哈希、模型权重与观测索引的 SHA-256，并拒绝任何符号链接；
- **严格输入契约与外推告警**：`predict_observation` 逐项核对 `feature_contract_sha256`、`feature_names`、`feature_unit == "counts/s"`、`count_definition == "detector_integrated_counts"`、`instrument_config_sha256`、`wavelength_medium` 及仪器名义元数据 `metadata_SI`；预测成功后主动比对训练集的曝光与特征极值范围，若越界则附加 `exposure_outside_training_range` 或 `features_outside_training_range` 告警；
- **坦诚声明不确定度缺失与适用边界**：每条预测回执都硬编码返回：
  ```python
  posterior_uncertainty_available = (False,)
  applicability = ("simulation development; known nominal profiles; not experimental accuracy",)
  ```
- **全栈层只读隔离**：在全栈工作台中，`backend/m1_prediction.py`、`backend/routers/m1_prediction.py` 与前端 `frontend/src/components/Prediction.tsx` 仅暴露 `/status`、`/catalog`、`/views/{index}/{model_id}`、`/spectra/{index}` 四个只读 `GET` 接口用于检视已冻结的预测归档，**不提供单行实时在线推理入口**，从而彻底杜绝用户在未校验仪器标定契约的情况下把旁路岭回归当作实时物理反演器误用。

---

## 13.5 动手实验：阶段门预注册、人机审查绑定与防泄露契约

- **配套实验脚本**：[lab13_g2_gate_and_review.py](./labs/lab13_g2_gate_and_review.py)
- **前置条件**：已在项目根目录激活 `.venv` 并以可编辑模式安装 ArSpecTwin（无需本地 `reports/` 或 `data/raw/` 私有文件）。

### 实验目标

1. 在临时沙箱目录中构造合法与非法的 `G2EvaluationPlan`（含 `G2TrendMetric`），亲眼观察类型契约如何拦截“方向写反”“未冻结即批准”“缺少消融清单”与“无时区时间戳”；
2. 调用 `audit_m2_g2_readiness` 对仓库真实配置文件 `configs/gates/ar_i_m2_g2_readiness_v0.1.0.yaml` 及自定义沙箱配置执行审计，检验 `satisfied` / `blocked` / `failed` 三态归类及 `scientific_gate_decision == "not_evaluated"` 锁定；
3. 模拟构建一个最小 `PhysicalInputReviewPacket` 与独立人类决策 `PhysicalInputReviewDecision`，验证哈希绑定通过后，篡改审查包中单个字段（如容差或选线注释）如何立即击穿 `validate_physical_input_review_decision`；
4. 验证 `ObservationPacketManifest` 的 `truth_policy` 与 `_check_arrays` 如何拒绝夹带 `targets_SI` 的伪盲测观测包，并在微型合成数据上验证 `fit_ridge` 的对偶解与原问题正规方程解在 $10^{-10}$ 精度内一致。

### 运行命令与预期输出检查清单

在项目根目录执行：

```powershell
.venv/Scripts/python.exe docs/textbook/labs/lab13_g2_gate_and_review.py
```

（Linux/macOS 将 `.venv/Scripts/python.exe` 替换为 `.venv/bin/python`。）

运行完成后请核对以下关键现象：

1. 将 `TrendStatistic.NORMALIZED_RMSE` 配对 `AcceptanceDirection.MINIMUM` 时抛出 `ValidationError`；
2. 将 `review_status="approved"` 与 `frozen_before_evaluation=False` 组合时抛出 `ValidationError`；
3. 即使所有门禁前提均为 `satisfied`，审计报告的 `status` 仅为 `"ready_for_evaluation"`，而 `scientific_gate_decision` 仍严格保持 `"not_evaluated"`；
4. 篡改已落盘审查包任一字节后，重新加载报错 `content hash does not match`，旧人工批准自动失效；
5. 对偶岭回归解与原问题正规方程解的相对偏差远小于 `NORMAL_EQUATION_RTOL = 1e-10`，且对域外输入触发非物理状态标志而不剪裁。

---

## 13.6 习题与思考题

1. **概念辨析（四层验证矩阵）**：某研究团队发表了一篇关于 Ar I OES 诊断的论文，其验证章节展示了：（a）代码库 CI 的 500 条测试全绿；（b）在 1000 组含 Poisson 噪声的合成 CR 光谱上，电子温度反演平均相对误差为 $0.8\%$ ；（c）生成的输出清单全部通过 SHA-256 复验。请对照本章表 13.1，逐项指出这些证据分别落入哪一层验证，并具体列举至少三种会导致该模型在真实磁控溅射腔室中给出超过 $30\%$ 系统误差的未验证因素。
2. **契约分析（防 HARKing 状态机）**：阅读 `src/arspectwin/gates/m2_g2.py` 中的 `G2EvaluationPlan.validate_review_and_protocol`。如果一位研究者企图绕过预注册规则——在看完实验数据后把一个新编写的 JSON 手工改成 `review_status: "approved"` 与 `frozen_before_evaluation: true`——仅靠本地 Pydantic 模型本身能否识破这种事后伪造？还需要结合哪些外部工程机制（例如 Git 提交历史、CI 产物签名、独立时间戳或与实验采集时间戳 `acquired_at` 的偏序比对）才能构成完整的防篡改证据链？
3. **数学推导（岭回归对偶恒等式与复杂度）**：
   (a) 证明对任意矩阵 $\mathbf{X} \in \mathbb{R}^{n \times p}$ 与标量 $\alpha > 0$ ，都有 $(\mathbf{X}^{\mathsf{T}}\mathbf{X} + \alpha \mathbf{I} _ p)^{-1}\mathbf{X}^{\mathsf{T}} = \mathbf{X}^{\mathsf{T}}(\mathbf{X}\mathbf{X}^{\mathsf{T}} + \alpha \mathbf{I} _ n)^{-1}$ ；
   (b) 结合 `src/arspectwin/learn/m1_ridge.py` 中 $d = 804$ （ $p = 2d + 1 = 1609$ ）的场景，分别估算 $n = 120$ 与 $n = 5000$ 时原问题 Cholesky 分解与对偶 Cholesky 分解的浮点运算量（FLOPs）之比，说明何时应当切回原问题求解。
4. **统计设计（分组留出与加权指标）**：假设合成学习数据集中包含 5 个物理工况组，其中 4 个常规工况各有 10 条重复曝光样本，1 个极端低温工况有 100 条重复样本。请分别计算普通等样本权重（ $w_i = 1/n$ ）与 `group_metrics` 所用的等物理组权重（ $w_i = \frac{1}{G \cdot n_{g(i)}}$ ）下，该极端工况对总 MSE 的贡献占比，并讨论这两种加权策略在诊断仪器异常工况时的优劣。
5. **制度与代码设计（人机分离审查扩展）**：参照 `src/arspectwin/review/physical_inputs.py`，假设团队现在获得了真实实验的 `EXP-AR-v1.0.0` 六类标定表（波长、ILSF、相对响应、暗谱、掩膜与样品谱），请设计一套面向仪器标定的人机分离审查包 Schema：明确列出至少 4 项应由机器自动核验的确定性指标，以及至少 4 项必须留给人类实验物理学家签字背书的物理判断清单。
6. **批判性思考（机器学习与物理模型的融合边界）**：有人主张把 `FrozenFeaturePredictors` 的岭回归预测值直接当作第 11 章多起点非线性优化（`fit_wls_multistart`）的初值之一（warm start）。请从科学认识论与数值优化两个角度评估这一方案的合理性：它是否会破坏物理反演的独立性？在什么前提下（如保留物理初值多起点、严格记录评估计数、仅将物理目标函数值而非学习器输出作为最终判据）这种结合才是科学上可接受的？

---

## 13.7 参考文献

1. Colton, D., & Kress, R. (2019). *Inverse Acoustic and Electromagnetic Scattering Theory* (4th ed.). Springer.（第 5 章对反问题中“逆罪（Inverse Crime）”的经典界定）
2. Oberkampf, W. L., & Roy, C. J. (2010). *Verification and Validation in Scientific Computing*. Cambridge University Press.（计算科学中代码验证 Code Verification、解验证 Solution Verification 与物理确认 Validation 的权威框架）
3. Nosek, B. A., Ebersole, C. R., DeHaven, A. C., & Mellor, D. T. (2018). The preregistration revolution. *Proceedings of the National Academy of Sciences*, 115(11), 2600–2606.（科研预注册防止 HARKing 与 p-hacking 的方法论基础）
4. Klein, J. R., & Roodman, A. (2005). Blind analysis in nuclear and particle physics. *Annual Review of Nuclear and Particle Science*, 55, 141–163.（实验物理领域盲分析与解盲门禁的经典综述）
5. Hastie, T., Tibshirani, R., & Friedman, J. (2009). *The Elements of Statistical Learning* (2nd ed.). Springer.（第 3.4 节岭回归与第 7 章防数据泄露的嵌套交叉验证与测试集隔离原则）
6. ArSpecTwin 源码与配置基线：`src/arspectwin/gates/m2_g2.py`、`src/arspectwin/review/physical_inputs.py`、`src/arspectwin/learn/m1_ridge.py`、`src/arspectwin/learn/m1_frozen_predictor.py`、`src/arspectwin/infer/m1_observation_inputs.py`、`configs/gates/ar_i_m2_g2_readiness_v0.1.0.yaml`、`docs/PHYSICS_AUDIT.md`。

---

> [← 上一章：第 12 章 Fisher 信息矩阵、参数补偿与可辨识性诊断](./ch12_fisher_and_identifiability.md) · [返回总目录](./README.md) · [下一章：第 14 章 科研软件架构的真实演化：小计算核、双契约与防静默错误 →](./ch14_scientific_software_architecture.md)
