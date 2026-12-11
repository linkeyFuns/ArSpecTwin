# ArSpecTwin V0.4 开发交接

2026-12-11。软件交付覆盖布居、EEDF 正演、合成扫描和外部数据核对。实际设备 E4 和独立放电 E5
仍待证据。开发基准为 PR #15 合并提交 `0427d3b`，任务分支为
`codex/v04-physics-instrument-diagnostics`。

后续 V0.5 从 PR #16 合并后的 `005ce27` 接管。其主线 CI 及独立的本地重放证据见
[V0.5 统一正演交付](V05_FORWARD_ENGINE.zh.md)。

## 开发前后与适用范围

| 工作包 | V0.3 能力 | V0.4 验收与证据边界 |
|---|---|---|
| W0 工程基线 | 本机依赖审查可执行，任务状态混用 | CI 配置登记依赖检查，工程测试守住工作流，统一任务状态。PR #15 与合并后的主线 CI 通过。 |
| W1 布居 | 模型提供只读布居视图 | 验证能级身份、范围、量值及总量，提供逐态柱密度。气体与柱密度场景分别记录。宽波段收支和 4s 覆盖仅在受控合成条件下核对。 |
| W2 Ar II | 单态合成脚本 | 新入口接受经来源核对的外部布居，拒绝超额部分布居、粒子和电荷不平衡，传到薄谱与阵列。六条线和五个数组与同输入旧合成参考相同。Ar II 动力学待目标态映射及速率审核。 |
| W3 SR430 | 扫描导入与外部预测对账 | 由出射谱生成原始计数预期，合成光学、PMT、时间箱和暗计数达到 E2，按旧契约完成 E3 合成对账。试验室参数和观测审核待完成。 |
| W4 真实标定 | 811 nm 灯扫与候选暗测记录 | 峰位复算及同域核查，交付标定、留出与入库方案。历史峰位偏差原因待诊断。 |
| W5 EEDF | 速率与布居诊断 | 15 态、54 对、139 过程的求解结果进入共享正演，返回 29 线和阵列像素期望计数。双能隙及双分布作 E3 合成对照，近阈值物理仍需独立审查。 |
| W6 数据交换 | 已核对上游对象结构 | 小型合成夹具经两端解析，三点的 19 个语义字段对账。真实生产扩展和实验审批分开处理。 |
| W7 交接 | V0.3 历史运行与接口 | 重放五组正演，复验本机 168 个完整 D6 产物及四个已登记宽波段运行。 |

[任务状态](../TASKS.md) · [逐轮证据](../tasks/todo.md)

## 实际依赖与物理数据流

静态 AST 审计从 456 个模块、115 条包边变为 460 个模块、121 条包边。新增六条边构成下列有向
邻接表，箭头的起点为导入方。

| 导入方 | 被导入方 |
|---|---|
| `arspectwin.cli` | `arspectwin.sr430_forward` |
| `arspectwin.sr430_forward` | `arspectwin.atomic`、`arspectwin.experiment`、`arspectwin.forward`、`arspectwin.instrument`、`arspectwin.schemas` |

余一个包级强连通分量，包含 `datasets`、`identifiability`、`infer`、`learn`、`platform`、
`simulate`。完整依赖边及文件位置通过下方审计命令获得。

| 数据链 | 权威计算与输出 |
|---|---|
| 有来源的原子表、EEDF 与能隙口径 → 正逆速率 → CR 布居 → 谱线 → 阵列像素 | 映射的碰撞数据经既有积分与稳态网络，交给共享 M2 光学和仪器计算。 |
| 外部 Ar II 布居及原子快照 → 来源、状态和收支校验 → 薄谱 → 阵列像素 | 逐态布居进入现有辐射与仪器算子，输出累积期望及掩码。 |
| 出射能量谱 → 通带内光子积分 → PMT 与计数链 → 时间箱累计 → 原始计数对账 | 期望计数和实际累计保留独立身份。合成模型对超线性域状态拒绝生成。 |
| 采集文件及预处理对象 → 交换剖面校验 → ArSpecTwin 只读观测输入 | 两个数据量分别保存。EXP-AR 审批使用其原有人工审查与数据流程。 |

## 验证和复现

- `python -m arspectwin.verify` 通过。Ruff、mypy（460 个源码文件）、94 项后端、前端 lint 和构建通过，后端有一条既有 Starlette/httpx 弃用警告。
- 独立定向命令 181 项通过。重点包括布居收支、AR II、SR430、外部对象、EXP-AR 与逆率/CR。工作包的定向组存在重叠，计数分别见任务记录。
- 五组重放精确匹配原 58 个数组和四份 CSV。`validate_run_artifact` 复验 168 份 D6 产物。四份 DCMS/HiPIMS 产物通过既有宽波段验证器。
- [PR #15](https://github.com/linkeyFuns/ArSpecTwin/pull/15) 及 [main CI](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/48692125732) 的 Linux Python 3.12、3.13 与前端成功。手动全量任务跳过。V0.4 本地分支无远端 CI，未执行本机未过滤全集。

```powershell
.\.venv\Scripts\python.exe -m arspectwin.verify
.\.venv\Scripts\python.exe -m scripts.audit_package_imports --check
.\.venv\Scripts\python.exe -m scripts.check_forward_replay --compare reports/v03-forward-reference-620757d.json
.\.venv\Scripts\python.exe -B -m scripts.check_spectra_exchange ../spectra-platform
```

应用入口和试验输入见 [Ar II](AR_II_PROJECT.zh.md)、[SR430 与交换](V03_EXPERIMENT_HANDOFF.zh.md)、
[EEDF 谱和计数](m2/m2_eedf_rates.zh.md)。

## 负责人接续

- 确认可复用的 811 nm 同域暗测、波长和线型标定、绝对响应和线性域。按留出方案获得独立放电记录后，才能签署 E4/E5。
- 确定数据许可并审核 Ar II 的母项和精细结构对应、反应覆盖与适用范围，再决定是否建立离子 CR 和跨电荷态耦合。
- 审查 EEDF 能隙与近阈值选择在目标工况下的证据，保存来源及外推风险。新分支如需合并，按项目 Git 流程完成独立审查和远端 CI。
