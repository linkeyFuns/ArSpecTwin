# ArSpecTwin

当前科研使用说明与统一入口见 [R2 最终交付与架构冻结](./docs/R2_FINAL_FREEZE.zh.md)；前端默认工作区、共享 CR 结果流与科研光谱界面见 [R3.1 前端架构收敛](./docs/R3_1_FRONTEND_CONVERGENCE.zh.md)，可靠性、完整归档与科学对照语义收口见 [R3.1.1 可靠性与可用性收敛](./docs/R3_1_1_CR_WORKBENCH_RELIABILITY.zh.md)；历史 M10/McElroy 报告保留为审计证据，不是当前入口。

面向低温氩等离子体发射光谱（OES）的可追溯正演、仪器数字孪生、参数反演与可辨识性诊断科研软件。

R4.1 氩 CR 正演可直接生成理论源谱，并按需生成虚拟探测器期望计数。固定电子密度和准中性模式、三个标准工况、批量复算及导出详见 [操作说明](./docs/MANUAL.zh.md#r41-氩-cr-光谱正演)。

> **给人看（人类读者）**：直接阅读 **[项目完整说明书（速览）](./docs/MANUAL.zh.md)** · **[系统实践指南（10 章操作参考）](./docs/guide/README.md)** · **[跨学科教材（7 篇 18 章 + 18 实验）](./docs/textbook/README.md)** · **[User Manual (EN)](./docs/MANUAL.en.md)** · **[6 组 16:9 高清图集](./docs/assets/project_overview_16x9_20261206/README.md)**
>
> **给 Agent 看（编程智能体）**：首次进入仓库请先读 **[AGENTS.md](./AGENTS.md)** → **[项目状态](./docs/project_status.zh.md)** → **[物理模型](./docs/PHYSICS_MODELS.md)** → **[架构](./docs/ARCHITECTURE.md)** → **[任务记录](./tasks/todo.md)**

![ArSpecTwin 系统全景（F1）](./docs/assets/project_overview_16x9_20261206/figures/f1_system_overview_zh.png)

---

## 快速导航 / Navigation

| 角色 / 目标 | 推荐入口 |
|---|---|
| 系统读懂整个项目（以 F1–F6 六图为骨架） | [docs/MANUAL.zh.md](./docs/MANUAL.zh.md) · [English](./docs/MANUAL.en.md) |
| 物理公式、单位与适用条件 | [docs/PHYSICS_MODELS.md](./docs/PHYSICS_MODELS.md) · [物理审查](./docs/PHYSICS_AUDIT.md) |
| 软件分层架构与真实模块边界 | [docs/ARCHITECTURE.md](./docs/ARCHITECTURE.md) |
| 当前阶段状态与任务视图 | [docs/project_status.zh.md](./docs/project_status.zh.md) · [TASKS.md](./TASKS.md) · [tasks/todo.md](./tasks/todo.md) |
| V0.5 统一正演与收敛复现 | [正演交付](./docs/V05_FORWARD_ENGINE.zh.md) · [收敛报告](./docs/V05_GRID_BENCHMARK.zh.md) · [V0.5-B 观测](./docs/V05B_OBSERVATION.zh.md) |
| V0.6 / V0.7 科学诊断、瞬态 CR 与 N₂ 分子带 | [V0.6 诊断引擎](./docs/V06A_DIAGNOSTICS_ENGINE.zh.md) · [HiPIMS 预研](./docs/V06B_HIPIMS_TRANSIENT_PRESTUDY.zh.md) · [V0.7 瞬态与 N₂ SPS](./docs/V07_TRANSIENT_AND_N2_SPS.zh.md) |
| 后端状态码与防篡改契约 | [docs/backend_error_codes.zh.md](./docs/backend_error_codes.zh.md) |
| 编程智能体统一规约与协作流程 | [AGENTS.md](./AGENTS.md) · [CONTRIBUTING.md](./CONTRIBUTING.md) · [换机接管](./docs/ADD_A_HOST.md) |
| 全部启动脚本与文档总索引 | [docs/launch_scripts.zh.md](./docs/launch_scripts.zh.md) · [docs/README.md](./docs/README.md) |
| 历史阶段流水账（原 README 迁出） | [docs/progress_log.md](./docs/progress_log.md) |

---

## 当前科研使用说明（R2 收口，唯一入口）

当前优先完善的研究候选为 `crv13_mcelroy45_explicit_560`（560 态、260,089 过程、86,260 辐射跃迁，SHA-256 `19ad000b716b056a3e6a378cee3394cb5bcbd249d7995cb9134c5a578a3bf477`）；默认参考仍为 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（`crv12_306state`），M10 与 McElroy 历史证据保持冻结，不因偏离旧模型自动退回旧数据，也不宣称生产准入或全面物理收敛。固定 Ar II 密度内部对照为 `crv13_mcelroy250_internal_ar2`（`internal_comparison_only`，不是统一跨价态模型）。

| 模型 | 角色/范围 | 规模/SHA-256 | 当前状态 |
|---|---|---|---|
| `crv12_306state` | 历史参考 / 默认 | 306 态 | 默认不变，不重写冻结证据 |
| `crv13_m10_explicit_560` | 冻结显式研究候选 | 560 态 / 260,071 过程 | M10 同源截断证据保留 |
| `crv13_mcelroy45_explicit_560` | 优先研究候选（explicit_research_candidate） | 560 态 / 260,089 过程，SHA `19ad000b…bf477` | 同源截断有限域 2/12；来源敏感性相对 M10 0/12 单列；受限工况附失败判据与观测截断差异 |
| `crv13_mcelroy250_internal_ar2` | 固定 Ar II 密度内部对照 | 250 态 / 62,236 碰撞 / 31,118 辐射，SHA `79663419…64179` | 仅内部 CR，无跨价态闭合；205 新态缺口显式登记，不晋升统一候选 |

统一入口（模型清单、资产恢复、理论光谱计算均由受控注册表与同一核心服务驱动，无第二求解管线；旧 `scripts/` 专题脚本仅作审计证据/兼容回归，不是当前用户入口）：

```bash
# 1) 安装（Python 3.12/3.13）
.venv/Scripts/python.exe -m pip install -e ".[dev,web]"
# 2) 查看注册表模型清单/角色/可用性/许可/温度域/模式/证据状态
.venv/Scripts/arspec.exe cr-models
# 3) 从本地 hash-locked 数据包恢复到显式资产根（独立工作目录可复现）
.venv/Scripts/arspec.exe cr-restore --model-id crv13_mcelroy45_explicit_560 --bundle-dir <bundle_root> --asset-root <asset_root>
# 4) 理论光谱/虚拟仪器计算（CLI、API、浏览器工作台同契约）
.venv/Scripts/arspec.exe cr-research --model-id crv13_mcelroy45_explicit_560 --asset-root <asset_root> --mode fixed_ne --te 1.5 --ne 1e17 --out result.json
# 5) 重放数据产品构建/验证/打包（需要本地授权原始 DAT、M10 与 NIST 本地文件；缺失时列出文件与获取途径）
.venv/Scripts/python.exe -m scripts.build_mcelroy_ar2_data_product
```

- API：`GET /api/scene-lab/virtual/coupled-cr/models` 提供模型清单/证据；`POST /api/scene-lab/virtual/coupled-cr/research` 与 CLI/工作台共享条件身份和结果契约；缺失资产、错哈希、未知模型、非法温度和内部模型不支持的准中性均明确拒绝，不静默回退旧模型。
- 工作台：默认工作区“氩 CR 模拟”按科学角色分组动态选择模型，提供冻结温度节点、运行前预检、运行后质量状态、可缩放/对数/多曲线科研光谱、谱线/布居/来源视图与 JSON/CSV 导出；保存运行将完整输入、光谱、布居、模型跃迁表、诊断与质量证据写入受控本地运行目录，可在“数据与结果”直接恢复完整归档并独立复算核验（分别核对身份、数值输出与质量），同时载入共享“光谱分析”。旧合成耦合 CR 入口保留于“系统与高级功能 → 合成 CR 测试夹具”，不再重复展示登记模型理论光谱。
- 适用域与科学边界：`crv13_mcelroy45_explicit_560` 当前同源截断证据绑定其模型哈希，有限域 2/12（`fixed_Te1_ne1e+18`、`quasineutral_Te1`），其余 10 工况为受限/探索性并报告观察到的模型差异；来源敏感性（相对 M10 单因素回归 0/12，可见 NIR 最大变化 80.62%）单独披露，不能替代物理收敛；两个 McElroy 模型仅接受 1–4.5 eV 内每隔 0.25 eV 的表节点，策略为 `mcelroy-tabulated-nodes/1`。节点外拒绝；已扫物理工况是节点工况的子集。

### 当前数据缺口表（详细说明见 [R2 报告](./docs/R2_ARCHITECTURE_CLOSURE_REPORT.zh.md)）

| 缺口 | 当前处理 | 后续需要 |
|---|---|---|
| 205 个新 McElroy Ar II 态的电离/TBR/RR/DR 跨价态连接 | 未计算、未置零、不构建 765 态；250 态仅内部对照 | 身份核验后的 FAC/密网格 CI、RR/DR 数据；优先 L024/L044/L018 等内部布居较高态 |
| 45 态中剩余 9 个 Ar II 态专用 FAC 电离/TBR | 现有 legacy/scenario-network 非零速率，明确标记为缺口、非专门闭合 | 专门态分辨 FAC 计算（通量占比 6.24e-6 @Te1.5/ne1e17） |
| 14 条缺失 FAC 分支零值占位（6 态） | 14 条零值过程显式披露，不当物理零 | 补算缺失分支 |
| 7 对等能 Ar II 碰撞 | 非零 Υ 审计为非禁戒简并混合；核心 schema 正能隙校验拒绝纳入求解表，未置零 | 核心数据集正能隙契约扩展审批 |
| 极小 A 占位 6,655 条（1e-30） | NIST A 优先 282 对；占位语义披露，可见辐亮度份额 1.16e-34 | 可按需补理论 A，但非驱动项 |
| 离网格线性插值详细平衡残差（1.3 eV 最大 0.574）与线性 Te 插值 | 两个 McElroy 模型都拒绝离网格温度；12 工况均位于表节点 | 保留旧残差审计供物理研究 |
| 实验验证 E4–E6 与默认生产准入 | 未宣称；默认仍 `crv12_306state` | 独立实验、批准与验收 |

历史里程碑与过时入口（保留为审计证据，不是当前科研入口）：[M10 理论光谱科研收敛](./docs/CRV13_M10_RESEARCH_READINESS.zh.md)、[McElroy 2024 Ar II 报告](./docs/MCELROY_2024_AR2_REPORT.zh.md)、[R1 架构收敛报告](./docs/R1_ARCHITECTURE_REPORT.zh.md)、[docs/README.md 全部历史索引](./docs/README.md)、[历史进度流水账](./docs/progress_log.md)。R1 及更早的 README 长流水账已迁出，不再追加。

## 软件架构与仓库结构 / Architecture & Layout

![ArSpecTwin 软件架构（F2）](./docs/assets/project_overview_16x9_20261206/figures/f2_software_architecture_zh.png)

```text
ArSpecTwin/
├─ src/arspectwin/   核心计算库：原子/动力学/谱线/传输/仪器/反演/可辨识性/门禁（L0–L6）
├─ backend/          FastAPI 工作台：REST、同源托管与现有模拟服务适配
├─ frontend/         React + TypeScript + Vite 离线工作台（无 CDN，不二次聚合）
├─ workflows/        遗留门户（serve_*.py）与专项工作流脚本
├─ configs/          版本化仪器、模型、实验与门禁配置（YAML）
├─ data/             来源清单（manifests/）与小型夹具（raw/processed/calibration 本地不入库）
├─ scripts/legacy/   早期历史阶段启动脚本归档（根目录仅保留 4 个当前主线脚本）
├─ tests/            物理、契约、端到端与后端专项测试（本地产物依赖经 marker 隔离）
├─ docs/             核心文档 + m1/、m2/、notes/ 专题子目录与 16:9 图集（索引见 docs/README.md）
└─ tasks/            阶段计划与逐轮留痕（todo.md 只追加）
```

> 本仓库只跟踪源码、测试、文档与配置；`reports/`、`migrations/`、`outputs/` 与 `data/{raw,processed,calibration}/` 仅保留在本地，不进入版本库。根目录仅保留 4 个主线脚本，其余 18 个历史脚本归档于 [`scripts/legacy/`](./scripts/legacy/README.md)。

---

## 离线全栈工作台与快速开始 / Quick Start

### 1. 安装项目内虚拟环境

项目支持 Python 3.12 和 3.13。已有 `.venv` 可先运行
`.venv\Scripts\python.exe --version` 检查。新建时先用 `python --version` 核对解释器。
若 PATH 指向其他版本，用已安装的 3.12 或 3.13 解释器的完整路径执行 `-m venv`。

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev,web]"
```

### 2. 启动离线全栈工作台（单端口 `127.0.0.1:8000`，无 CDN）

```powershell
.\Start-ArSpecTwin-Fullstack.ps1 -Setup                      # 首次初始化依赖并构建前端（npm ci && npm run build）
.\Start-ArSpecTwin-Fullstack.ps1                             # 常规离线启动：仅校验完整 frontend/dist（index.html + assets/）
.venv\Scripts\python.exe -m arspectwin.web --port 8000       # 等价模块入口（显式 --setup / --build 才执行安装或构建）
```

工作台按 R3.1 科研流程提供五个工作区。

- **氩 CR 模拟（默认）**。直接选择按科学角色分组的受控 CR 模型与工况，检查数据可用性、数值验收与物理适用性，在中央定量光谱区查看理论源谱/虚拟仪器谱并导出、保存或送入分析。
- **参数扫描与模型对照**。在相同工况下顺序调用真实研究服务对照多个模型，并执行 Te / ne 参数扫描。
- **光谱分析**。复用共享 CR 理论结果进行峰值标记、谱线识别与筛选，并保留单线拟合、分子带与合成反演诊断。
- **数据与结果**。保存并复算验证 CR 研究运行，检查 `EXP-AR` 数据清单，下载并重放受管运行；恢复配置可把已归档输入载入工作区。M1、M2、D6 的历史产物与工具可从历史归档访问。
- **系统与高级功能**。查看真实设备与标定状态；高级源谱合成、旧虚拟实验与合成 CR 测试夹具作为明确标注的兼容入口保留。真实设备接入和实测标定目前分别为 `PAUSED` 和 `BLOCKED`。

R3.1 信息架构、共享状态与验证记录见 [前端架构收敛与 CR 科研工作台整合](docs/R3_1_FRONTEND_CONVERGENCE.zh.md)。
CLI、REST 与批处理用法见 [V0.9 科研工作台](docs/V09_WORKBENCH.zh.md)。

Ar I / Ar II 全真空谱线批处理可覆盖原工作台波段两端，并导出谱线目录、积分及合成像素预测。
[45–7000 nm 复现命令](docs/guide/ch07_workbench_reference.md#76-预测扩展波段的真空谱与像素计数)

### 3. 一键质量门禁与测试

```powershell
# 全栈一键验证：ruff + mypy strict (src + backend) + 后端专项测试 + 前端 lint/build
.venv\Scripts\python.exe -m arspectwin.verify
# 或：.\Verify-ArSpecTwin-Fullstack.cmd

# CI 等价过滤测试（排除依赖本地 reports/data 与准备环境的用例）
.venv\Scripts\python.exe -m pytest -m "not local_reports and not local_raw_data and not local_processed_data and not requires_pwsh and not requires_prepared_venv" -q

# 命令行工具
.venv\Scripts\arspec info
```

---

## 科学边界与数据原则

- **来源可追溯**：不在仓库中附带来源、版本或权利状态不明的数据；原始数据本地只读，处理产物绑定内容 SHA-256 哈希。
- **模拟与实测分离**：当前公开库与通用仪器模板生成的全部结果均为受控模拟假设，不构成真实仪器标定或实测验证；真实实验观测通过 `EXP-AR` 只读契约与人机分离门禁独立接入。
- **行尾冻结**：`.gitattributes`（`* -text`）保护参与内容哈希的文本字节，禁止批量转换 CRLF/LF。

## 许可 / License

软件源代码采用 MIT 许可（见根目录 [LICENSE](./LICENSE) 与 [pyproject.toml](./pyproject.toml)）。代码许可与第三方原子/文献/实验数据许可**完全独立**：`OPEN-ADAS`、`LXCat`、作者授权数据及 `docs/` 引用的第三方数据与图表分别遵循其原始来源条款，不随软件源代码 MIT 许可再分发（详见 [DATA_LICENSES.md](./docs/provenance/DATA_LICENSES.md)）。
