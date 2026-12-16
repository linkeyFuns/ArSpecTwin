# V0.9 科研工作台与跨入口验收

项目分支 `codex/v09-architecture` 自 `main@ffd51cc` 整改。软件包版本沿用 `0.2.0`。

## 科研工作区

| 工作区 | 操作与结果 |
|---|---|
| 科学模拟 | 在模型选择器配置 Ar I、Ar II、氮分子带、独立混合谱、碰撞辐射（CR）、电子能量分布（EEDF）、HiPIMS 瞬态或宽波段辐射。单独合成源谱后可继续虚拟观测。 |
| 光谱分析 | 识别谱线，运行合成闭环、单线拟合与分子带转温诊断，读取适用域、可辨识性和不确定度。 |
| 虚拟实验 | 按源谱能力选择兼容仪器。双轴扫描对每组物理条件只合成一次，再对所选仪器逐个生成观测和泄漏审计记录。实验设计给出不同观测配置的可辨识性比较。 |
| 数据与结果 | 从本机受管目录查找近期源谱、观测、诊断和宽波段归档。下载原始产物，使用运行 ID 核验虚拟实验冷重放。实验接入检查使用 EXP-AR 文件清单。 |
| 实验与系统 | 查看标定条目与设备状态。真实联机和实测标定分别显示 `PAUSED` 和 `BLOCKED`。兼容门户在此工作区保留。 |

运行 `Start-ArSpecTwin-Fullstack.ps1` 可启动同源工作台。查看旧入口的归属和历史资料依赖时使用 [前端审计](V09_FRONTEND_AUDIT.zh.md) 和 [历史兼容登记](v09_compatibility_registry.json)。

## 共同执行入口

命令行接受与 REST 相同的请求 JSON。从本地新进程执行 `observe` 时提供 `physics`，因为服务进程内缓存各自独立。已归档运行通过 `replay` 使用系统签发的运行 ID。

```powershell
.\.venv\Scripts\python.exe -m backend.workbench_cli --help
.\.venv\Scripts\python.exe -m backend.workbench_cli synthesize request.json
.\.venv\Scripts\python.exe -m backend.workbench_cli replay <run_id>
```

| 科研任务 | 主要 REST 路径 | CLI 动作与比较内容 |
|---|---|---|
| 粒子布居与动力学 | `POST /api/m2/simulator/eedf-cr` | `eedf-populations` 核对布居、速率及审查标签。 |
| 无仪器源谱 | `POST /api/scene-lab/virtual/synthesize` | `synthesize` 核对谱轴、辐亮度及来源身份。 |
| 仪器观测 | `POST /api/scene-lab/virtual/observe` | `observe` 核对源谱和观测摘要、期望与采样数组、五类身份。 |
| 谱线识别与拟合 | `POST /api/diagnostics/identify-lines` 和 `POST /api/fit/line` | `identify-lines` 和 `fit-line` 对照完整响应，保留 `arspec simulate fit-synthetic-line`。 |
| 参数反演与可辨识性 | `POST /api/diagnostics/synthetic-study` | `synthetic-study` 对照反演、拟合、Fisher 信息与不确定度。每次运行的独立重放摘要与其各自归档绑定。 |
| 批量实验与泄漏审计 | `POST /api/scene-lab/virtual/sweep` | `sweep` 对照物理组合、仪器结果摘要、分组与泄漏状态。 |
| 归档与冷重放 | `GET /api/run/workbench-index` 和 `POST /api/scene-lab/virtual/runs/{run_id}/replay` | `replay` 核对已有源谱或观测的归档摘要及五类身份。 |

源谱、仪器、分子诊断和宽波段的有效域沿用各自科学契约。历史脚本如 `scripts.virtual_sweep_reference` 可按其既有版本重放。跨入口测试使用本地产物隔离目录，见 [测试](../tests/test_v09_authoritative_entries.py)。

## 本地验收

Windows Python 3.13.17 上，全栈验证运行的 114 项后端测试通过。一次覆盖定向回归运行 83 项测试并通过，根据实测函数执行记录生成十项架构检查结果。前端由锁文件安装，lint 与生产构建通过。五组历史正演精确匹配，冻结谱契约对应原内容摘要。 [架构一致性报告](reports/architecture-compliance.md)

全量验证与 GitHub 矩阵单独记录。宽波段空气介质沿既有前向适配器运行。虚拟光谱的源谱缓存只用于其能力登记支持的模型和观测。
