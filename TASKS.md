# 当前任务

V0.6-A 从 PR #18 合并提交 `0445dad` 开始，最新 `main` 常规 [CI 通过](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/49069580430)。
V0.5 交付见 [统一正演交付](docs/V05_FORWARD_ENGINE.zh.md)、[数值收敛报告](docs/V05_GRID_BENCHMARK.zh.md) 与
[共用出射谱与观测](docs/V05B_OBSERVATION.zh.md)，历史交付见 [V0.4 交接](docs/V04_DELIVERY.zh.md)。
验收条件见 [计划](tasks/plan.md)，实测细节见 [逐轮记录](tasks/todo.md)。
历史任务视图可用 `git show 620757d:TASKS.md` 查阅。
V0.6 为研发阶段，软件包正式版本元数据保持 `0.2.0`。

## V0.6 工作包（统一动力学正演与科学诊断引擎）

| 编号 | 工作包 | 状态 | 验收依据与映射 |
|---|---|---|---|
| V06-00 | 主线验收与任务收口 | DONE | 已核验 PR #17 (`84ffde6`)、PR #18 (`0445dad`) 与最新 `main` CI (`49069580430`)、冻结契约、五组历史正演与门禁；已同步状态文档并映射 V05-06/V05-07 |
| V06-01 | M2 与 EEDF 统一源谱接入 | DONE | Maxwellian M2 与非 Maxwellian EEDF 15 态 CR 源谱与仪器解耦接入 `SceneSpectrum`，同一出射谱分别进入阵列与 SR430；保留双能隙与 `unreviewed`；19 项定向与五组历史正演通过 |
| V06-02 | 统一反演问题契约 | DONE | 已交付 `unified_problem.py`，区分正演身份、原生阵列/SR430 观测、参数变换、似然语义门禁与验证声明；复用 WLS/MAP/多初值，4 项定向通过且 0 新增包边 |
| V06-03 | 谱线识别与光谱特征 | DONE | 已交付 `line_identification.py`，核对 3319 源行与 735 条可计算跃迁，支持峰检、跨介质/Observed-Ritz 匹配、缺 A 线识别候选、混叠与分支比；3 项定向通过 |
| V06-04 | 合成参数反演闭环 | DONE | 已交付 `scene_recovery.py`，覆盖光学薄 Ar I 无噪/含噪掩码反演、低计数 SR430 Poisson MLE、 $(n_\mathrm{Ar}, L)$ 不可辨识案例与 M2 CR 反演；4 项定向通过 |
| V06-05 | 灵敏度与可辨识性 | DONE | 已交付 `scene_identifiability.py`，复用 Fisher/SVD 诊断 $(n_\mathrm{Ar}, L)$ 秩亏方向及精细/粗糙分辨率与单线/三线波段对比，附局部性警示 |
| V06-06 | 不确定度分析 | DONE | 已交付 `uncertainty.py`，实现六类可分离不确定度账本、线性误差传播与播种 Monte Carlo 交叉核对，缺失项严标 `unknown`；3 项定向通过 |
| V06-07 | 虚拟实验设计 | DONE | 已交付 `experiment_design.py`，在同一合成 Ar I 状态下比较波段、分辨率、饱和、混线与 SR430 扫描的 Fisher D-最优性与相对不确定度，明确标示非真实仪器操作建议；1 项定向通过 |
| V06-08 | 多条件参数扫描与版本化合成数据集 | DONE | 已交付 `datasets/synthetic_sweep.py`，实现单组单合成、原生阵列/SR430 分离、原子写入与防篡改校验重放 |
| V06-09 | 物理条件分组留出与数据泄漏检查 | DONE | 已交付 `datasets/leakage_audit.py`，独立审计组 ID、出射谱摘要、参数近重复、观测数组内容重叠、空开发集及外推覆盖；3 项定向通过且 0 禁止依赖边 |
| V06-10 | 诊断结果可视化与统一科研工作台 | DONE | 已交付薄 REST 服务 `/api/diagnostics/*`（含 `receipt.json` 与符号链接拒绝）与 React `DiagnosticsWorkbench` 面板，展示观测/拟合谱、白化残差、Fisher 相关性、六类不确定度、虚拟设计与谱线识别；后端 HTTP/安全测试与前端 lint/build 通过 |
| V06-11 | HiPIMS 瞬态动力学预研 | DONE | 已交付 `kinetics/relaxation_timescales.py` 与 [HiPIMS 瞬态预研报告](docs/V06B_HIPIMS_TRANSIENT_PRESTUDY.zh.md)，定量区分稳态 SR430 分箱与瞬态光谱并实测 15 态刚性尺度与门控展宽，3 项定向通过，不建空壳求解器 |

## V0.7 工作包（HiPIMS 刚性瞬态 CR 与 N₂ 第二正系分子带闭环）

| 编号 | 工作包 | 状态 | 验收依据与映射 |
|---|---|---|---|
| V07-00 | V0.6 PR #19 CI 与主线合入 | DONE | PR #19 通过 GitHub Actions CI（`frontend`、`quality 3.12`、`quality 3.13`）并以 `9adcb7c` 合入 `main` |
| V07-B | HiPIMS 刚性瞬态 CR 与有限门控 SR430 | DONE | 已交付 `kinetics/transient_cr.py`（`Radau`/`BDF` + 解析 Jacobian + 守恒/非负门禁）与 `simulate/transient_sr430.py`（有限门控、触发延迟/抖动与瞬时峰值线性上限拦截）；2/15 态 `expm`、稳态极限与脉冲滞后 3 项定向通过 |
| V07-C | N₂ 第二正系数据核查与最小闭环 | DONE | 已核查 Huber–Herzberg / NIST WebBook 与 Gilmore (1992) 公开常数并登记 `configs/models/n2_sps_v0_minimal_v0.1.0.yaml`；交付 `spectra/molecular_n2_sps.py`（`SpectrumV2`、双仪器观测与含噪 $T_\mathrm{rot}$ 反演闭环），3 项定向通过且 0 新增包边 |

## 历史与长期门禁工作包

| 编号 | 工作包 | 状态 | 验收依据 |
|---|---|---|---|
| AR-FULL-COVERAGE | Ar I / Ar II 源表盘点与逐线导出 | DONE | 2395 个源行与哈希对账，原波段 628 个跃迁 ID 匹配 |
| AR-FULL-THIN | 扩展波段薄谱线积分 | DONE | 本地计算 724 条线，含 Ar I 原波段外 96 条；五组历史正演精确匹配 |
| AR-FULL-PIXEL | 真空谱线形状与像素预测 | DONE | 双物种合成对照通过；本机 Ar I 80–110 nm、2025–2405 nm 分别 6、10 条线到像素闭环 |
| AR-FULL-VAC | 两种电荷态全真空源表与扩展仪器验收 | DONE | 3319 行与馆藏统计对账；45–7000 nm 合成预测覆盖 735 条可计算线，另有短波及红外端设窗复验 |
| PR16-REVIEW | 独立审查 Required 修复与合并门禁 | DONE | 四项 Required 闭环，PR #16 已合并；合并后主线 CI 通过 |
| V05-00 | V0.5 接管与历史基准复验 | DONE | 主线 CI、源表、工程门禁已核。恢复旧 M2 网格后五组历史结果精确匹配。 |
| V05-01 | 统一正演场景 | DONE | M2、给定 Ar II 布居和全真空入口已接入。五组重放精确匹配，独立复审 0 Critical、0 Required。 |
| V05-02 | 全真空谱正演整合 | DONE | 735 条线、旧 628 个 ID、三个窗口的 12 份产物已核，平板路径本地通过。 |
| V05-03 | 数值网格和收敛 | DONE | 7 个合成算例、5 种网格、独立像素参考、EEDF 回归和资源预算已验证。 |
| V05-CI | 分支综合验收 | DONE | PR #17 已以 `84ffde6` 合并至 `main`，合并后主线 [CI #47](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/49064291794) 通过（Python 3.12/3.13、前端通过；历史首轮 CI 见 [48978721863](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/48978721863)）。 |
| V05-03B | 数值精度分项治理 | DONE | 7 场景 × 5 网格，独立峰宽与弱线参考，零值及低计数测试 |
| V05-04A | 统一阵列与扫描观测契约 | DONE | 共用出射谱与独立观测配置，各自保留原坐标、计数和统计契约 |
| V05-04B | SR430 共用场景接入 | DONE | 同一谱双算子，与独立分段积分核对并覆盖参数和标定拒绝 |
| V05-04C | 源谱窗口与仪器边界 | DONE | 有限窗口、窗外线翼、串入及统一像素上的分段加和对照 |
| V05-05A | 虚拟光谱实验室 | DONE | 真空场景配置、7 套典型仪器预设、完整阵列/SR430 硬件参数、导出防篡改与全栈验证 |
| V05B-CI | V0.5-B 综合验收 | DONE | PR #18 已以 `0445dad` 合并至 `main`，合并后主线 [CI](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/49069580430) 通过（代码头 `2f22e67` 独立复审 0 Critical、0 Required；PR CI #49/#50 通过）。 |
| V05-06 | 合成诊断、可辨识性与不确定度 | MAPPED | 已映射为 V06-02 至 V06-07（见上表） |
| V05-07 | 版本化合成数据集与分组留出 | MAPPED | 已映射为 V06-08 至 V06-09（见上表） |
| V05-08 | N₂ 第二正系分子光谱 | DEFERRED | 待核心诊断闭环与分子数据来源审核后接续 |
| V03-A | 实测依赖、能力与开发标准 | DONE | 基线、静态图、规约、文档和路线同步 |
| V03-B | 公共工具和反向依赖治理 | DONE | 字节、路径、锁行为及兼容导入对照 |
| V03-C | 三条链共享正演调用入口 | DONE | 模型分别运行，经现有业务入口调用 |
| V03-D | 宽波段科学编排迁入计算包 | DONE | 公开输入逐数组及账本等值，API 继续通过 |
| V03-E | 布居语义与一致性 | DONE | 明确部分布居及体密度、柱密度和归一化边界 |
| V03-F | 仪器和实验准备 | DONE | 实现、所需实测和验收证据逐项映射 |
| V03-G | 外部预处理数据边界 | DONE | 按实际 `spectra-platform` 契约设计本地接入 |
| V03-H | 回归与交付 | DONE | [交付报告](docs/V03_DELIVERY.zh.md)：394 项定向通过、五组逐字节对照、旧产物与启动核验 |
| V03-FWD | 光谱与仪器依赖拆分 | DONE | 122 项定向通过，D6 确定性产物与五组正演重放一致，147 个既有 D6 目录通过复验 |
| V03-CAL | 实验预处理与仪器校准边界 | DONE | 105 项定向通过，双向依赖解除，10 份产物逐字节一致，五组正演完全匹配 |
| V03-PIN | 固化并复验 V0.3 | DONE | `5409604` 与 `f43c3d3`；本机一键验证、依赖守卫和五组正演重放通过 |
| V03-REG | CI 筛选回归 | DONE | PR #15 和合并后主线常规 CI 通过；回环 26 项及原失败组四轮通过，历史连接中止未复现 |
| EXP-AR-SR430-A | 扫描数据来源核查 | DONE | 811.531 nm 灯谱计数与峰位已重算，波长表匹配，历史暗谱止于 700 nm |
| EXP-AR-SR430-B | 扫描导入与逐点原始计数对账 | DONE | 三份实采 CSV 共 183 点通过导入；来源校验与残差方向通过合成闭环 |
| EXP-AR-SR430 | 首个扫描型仪器离线重放 | BLOCKED | 待同域标定、匹配暗测、独立观测及据此生成的计数预测 |
| AR-DISCHARGE | Ar I 和 Ar II 放电正演 | DONE | DCMS 与 HiPIMS 峰值各生成 628 条线，两份短曝光运行独立复验且无饱和，实验接口通过 HTTP 核对 |
| ARII-SRC | Ar II 源表与谱坐标基线 | DONE | NIST ASD 本地导出哈希匹配，80 个能级、296 条跃迁通过逐线能量核对 |
| ARII-REF | Ar II 同上能级薄谱参考 | DONE | `9e3c398` 固定计算；逐线积分和分支关系对账，JSON 与 NPZ 字节可复现 |
| ARII-REVIEW | Ar II 源表与混线敏感性 | DONE | T926/L11520 与原文表 3 对账，检出 412.96820 nm 未定线强的邻线 |
| ARII-POP | Ar II 离子布居与阵列计数 | IN_PROGRESS | 给定布居闭环已验证，真实态分辨布居与速率对应待审查 |
| ARII-EXP | Ar II 独立放电实测验收 | BLOCKED | 两线附近的合格同配置标定、计数链与独立放电观测待取得 |
| C1 | 光谱单位与介质 | IN_PROGRESS | C1-1 至 C1-9 已有历史验收，更多生产边界待审核 |
| B4 / C751 | 候选 BSR 阈值与通道适用性 | BLOCKED | 独立数据及人工物理审查 |
| B5 | 冻结产物绝对路径迁移 | BLOCKED | 证据身份迁移方案与人工确认 |
| EEDF-PHYS | 对照两种能隙口径与近阈值物理 | BLOCKED | 来源适用域与人工审查 |
| EXP-AR | 实验接入与标定 | BLOCKED | 真实标定、测量、空白及独立评估 |
| V03-REL | 许可证声明冲突 | BLOCKED | 负责人确认包与仓库授权，详见基线 |

## V0.4 工作包

`DONE` 表示工作包达到自身验收条件。阶段证据和实验审批另列，旧表中的 `VERIFIED` 按已有验收归入 `DONE`。验收执行中的工作包用 `VERIFYING`。

| 编号 | 工作包 | 状态 | 当前验收范围 |
|---|---|---|---|
| V04-W0 | V0.3 验收收口 | DONE | PR 与主线常规 CI 通过，五组历史案例精确匹配，新增守卫本地通过，回环历史异常未复现 |
| V04-W1 | 物理状态与布居契约 | DONE | 三条正演适配发射/吸收视图，48 项定向通过，五组精确重放，宽波段收支与 4s 敏感性已记录 |
| V04-W2 | Ar II 布居与动力学 | BLOCKED | 外部布居及粒子/电荷收支已验证，映射表已交付；目标态可靠动力学数据待审查 |
| V04-W3 | SR430 扫描预测 | DONE | 合成正演到原始计数对账，46 项定向通过；真实标定门禁继续生效 |
| V04-W4 | 811 nm 真实标定 | BLOCKED | 灯谱已复算，执行方案、留出和入库步骤已交付；同域标定、独立放电观测及审核待取得 |
| V04-W5 | EEDF 审查与正演 | DONE | 双口径与敏感性对照，15 态经统一正演到谱与计数；29 项定向通过，科学审核仍独立 |
| V04-W6 | 跨仓库交换 | DONE | 上游和本机三点逐字段对账，40 项定向通过，EXP-AR 保持独立 |
| V04-W7 | 综合验收与交接 | DONE | 181 项定向、94 项后端、五组重放、168 份 D6 与四份宽波段产物复验 |
