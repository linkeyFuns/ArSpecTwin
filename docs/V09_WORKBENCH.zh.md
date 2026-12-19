# V0.9 科研工作台与跨入口验收

历史 V0.9 审计基线由分支 `codex/v09-architecture` 自 `main@ffd51cc` 整改，当时的软件包版本为 `0.2.0`。当前工作台版本与验证见 [V0.9.3 验收报告](V093_WORKBENCH_ACCEPTANCE.zh.md)。

## 科研工作区

| 工作区 | 操作与结果 |
|---|---|
| 科学模拟 | 在模型选择器配置 Ar I、Ar II、氮分子带、独立混合谱、碰撞辐射（CR）、电子能量分布（EEDF）、HiPIMS 瞬态或宽波段辐射。单独合成源谱后可继续虚拟观测。 |
| 光谱分析 | 识别谱线，运行合成闭环、单线拟合与分子带转温诊断，读取适用域、可辨识性和不确定度。 |
| 虚拟实验 | 按源谱能力选择兼容仪器。双轴扫描对每组物理条件只合成一次，再对所选仪器逐个生成观测和泄漏审计记录。实验设计给出不同观测配置的可辨识性比较。 |
| 数据与结果 | 从本机受管目录查找近期源谱、观测、扫描、诊断和宽波段归档。下载原始产物，使用运行 ID 核验源谱、虚拟观测或参数扫描冷重放。实验接入检查使用 EXP-AR 文件清单。 |
| 实验与系统 | 查看标定条目与设备状态。真实联机和实测标定分别显示 `PAUSED` 和 `BLOCKED`。兼容门户在此工作区保留。 |

运行 `Start-ArSpecTwin-Fullstack.ps1` 可启动同源工作台。查看旧入口的归属和历史资料依赖时使用 [前端审计](V09_FRONTEND_AUDIT.zh.md) 和 [历史兼容登记](v09_compatibility_registry.json)。

## 共同执行入口

命令行接受与 REST 相同的请求 JSON。从本地新进程执行 `observe` 时提供 `physics`，因为服务进程内缓存各自独立。归档重放接受系统签发的运行 ID，源谱与虚拟观测使用 `replay`，参数扫描使用 `sweep-replay`。

```powershell
.\.venv\Scripts\python.exe -m backend.workbench_cli --help
.\.venv\Scripts\python.exe -m backend.workbench_cli synthesize request.json
.\.venv\Scripts\python.exe -m backend.workbench_cli replay <run_id>
.\.venv\Scripts\python.exe -m backend.workbench_cli sweep-replay <run_id>
```

| 科研任务 | 主要 REST 路径 | CLI 动作与比较内容 |
|---|---|---|
| 粒子布居与动力学 | `POST /api/m2/simulator/eedf-cr` | `eedf-populations` 核对布居、速率及审查标签。 |
| 无仪器源谱 | `POST /api/scene-lab/virtual/synthesize` | `synthesize` 核对谱轴、辐亮度及来源身份。 |
| 仪器观测 | `POST /api/scene-lab/virtual/observe` | `observe` 核对源谱和观测摘要、期望与采样数组、五类身份。 |
| 谱线识别与拟合 | `POST /api/diagnostics/identify-lines` 和 `POST /api/fit/line` | `identify-lines` 和 `fit-line` 对照完整响应，保留 `arspec simulate fit-synthetic-line`。 |
| 参数反演与可辨识性 | `POST /api/diagnostics/synthetic-study` | `synthetic-study` 对照反演、拟合、Fisher 信息与不确定度。每次运行的独立重放摘要与其各自归档绑定。 |
| 批量实验与泄漏审计 | `POST /api/scene-lab/virtual/sweep` | `sweep` 对照物理组合、仪器结果摘要、分组与泄漏状态。传入 `save_artifacts: true` 时保存清单和原生数组。 |
| 归档与冷重放 | `GET /api/run/workbench-index`、`POST /api/scene-lab/virtual/runs/{run_id}/replay` 和 `POST /api/scene-lab/virtual/sweeps/{run_id}/replay` | `replay` 核对源谱或观测的五类身份，`sweep-replay` 校验原归档数组后重算并比对数据集摘要。 |

源谱、仪器、分子诊断和宽波段的有效域沿用各自科学契约。历史脚本如 `scripts.virtual_sweep_reference` 可按其既有版本重放。跨入口测试使用本地产物隔离目录，见 [测试](../tests/test_v09_authoritative_entries.py)。

## 本地验收

Windows Python 3.13.17 上，112 项覆盖定向测试通过。十项架构检查验证七类任务、九条 REST 与命令行的共用入口以及包依赖。实际分派测试逐一确认每条 REST 路由和 CLI 命令进入同一应用用例。前端由锁文件安装，lint 与生产构建通过。五组历史正演精确匹配，冻结谱契约对应原内容摘要。 [架构一致性报告](reports/architecture-compliance.md)

浏览器切换至 HiPIMS 后，虚拟实验默认启用门控 ICCD，观测范围为 748–754 nm。N₂ 扫描对两组物理条件各合成一次，并生成四组仪器观测。在首轮修订版中，刷新后可从运行面板找到本地记录 `709bf3533386`，重放摘要匹配，下载数组与归档原件的 SHA-256 一致。重放摘要包含代码和数据来源身份，核验应使用创建归档时的代码与数据。

下载和冷重放会校验归档数组。文件为空、被误换为单数组文件，或包含非数值、受密码保护的成员时，REST 返回 409，CLI 给出归档完整性错误。

## V0.9.3 工作台操作

- 虚拟实验的扫描轴由当前模型计算。轴列表显示字段单位与范围，后端逐点执行配置和参数消费检查。`POST /api/scene-lab/virtual/spec/sweep-axes` 提供当前轴的后端定义。
- 真空 Ar 宽波段连续谱要求电子数密度严格大于零。当前值为零且其他设置有效时，轴列表只提供能恢复有效工况的电子数密度轴。固定配置已经超出算子适用域时，例如 N₂ SPS 选择了多普勒展宽，轴列表为空。
- 加载或恢复保存的仪器时，响应曲线、波长标定及有效域沿用原波长介质。若当前源谱与仪器介质不同，工作台会提示并拦截观测、仪器扫描和窗口适配。可将源谱切回匹配介质，或选择同介质的仪器配置。具备介质无关参数的未审核通用预设可随源谱切换。
- 手工修改标定参数后，仪器编辑器显示用户来源和已失效的原标定。加载原已审核配置可查看其标定值。修改光栅焦距、狭缝或刻线密度后可重新推导带通宽度。旧版保存的推导宽度若缺来源和参考波长，加载到编辑器时保留历史证据并清除活动宽度。新观测和扫描需要重新推导或填写用户值，已校验历史归档仍按原值回放。
- 在“数据与结果”选择归档的源谱或观测并点击“恢复配置”。`GET /api/scene-lab/virtual/runs/{run_id}/configuration` 返回归档任务的有效物理规格、数值选项以及观测使用的仪器与噪声配置。恢复后从编辑器重新计算。
- 扫描数据集原始 `manifest.json` 中保留工况、仪器列表和提交请求，统一清单提供对应源码与数据摘要。早期平铺归档继续提供下载和现有重放路径，缺少结构化工作台规格时恢复接口返回 `409`。

完整回归和 GitHub 矩阵另见任务记录。宽波段空气介质沿既有前向适配器运行，其采样与仪器分辨率耦合。虚拟光谱的源谱缓存用于能力登记支持的模型和观测。

## V0.10-D 组成约束操作

1. 在科学模拟中选择使用中性气体密度布居（`boltzmann_neutral_gas`）的模板（如 DCMS/HiPIMS 宽波段）或配置。在「电荷约束模式」选择独立或强制准中性，按需填写「声明总氩密度」。声明总氩密度仅对中性气体密度布居显示，包含 Ar I 单物种与 Ar I/Ar II 组合；预设 `ar_i` 使用上态柱密度布居，不显示该字段。
2. 填写中性氩密度和 Ar II 丰度。启用强制准中性时填写电子密度，点击「兼容性预检」查看数值冲突。声明总氩密度后，两个物种的密度和须与声明值相符。
3. 在双轴参数扫描中选择独立可变的参数。强制准中性限制 Ar II 丰度和电子密度的单参数扫描。声明总氩密度限制 Ar II 丰度的单参数扫描。
4. 在源谱和虚拟观测结果中查看账本 Ar⁺ 密度、连续谱有效离子密度及来源、准中性要求的电子密度。只声明 Ar I 且开启连续谱时，算子可能使用输入电子密度作为有效离子密度，账本依然显示声明的离子组成。

结果面板分别报告「已启用的组成约束」与「准中性」。独立模式仅报告准中性判定。因此，组成约束通过时也可能显示「不满足准中性」或「准中性未校验」。是否能执行还需通过该模型的其他预检条件。
