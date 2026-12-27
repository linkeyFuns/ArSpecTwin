# ArSpecTwin

M10 的有限适用域、独立资产恢复和理论光谱运行命令见 [M10 理论光谱科研收敛](./docs/CRV13_M10_RESEARCH_READINESS.zh.md)。
McElroy 2024 Ar II 数据接入、45 态单因素统一研究候选与 250 态内部 CR 对照见 [McElroy 2024 Ar II 报告](./docs/MCELROY_2024_AR2_REPORT.zh.md)。

面向低温氩等离子体发射光谱（OES）的可追溯正演、仪器数字孪生、参数反演与可辨识性诊断科研软件。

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

## CR 研究模型入口（R1 架构收敛）

当前研究 CR 基准固定为注册表中的 `crv12_306state`（306 态，数据集 SHA-256 `9666e6d2…72dd`，研究候选，非生产默认）：

```bash
.venv/Scripts/python.exe -m scripts.crv1_run --te 2 --ne 1e17 --mode fixed_ne
.venv/Scripts/python.exe -m scripts.run_crv12_convergence   # 修正后 12 工况验收
.venv/Scripts/python.exe -m scripts.run_crv12_release       # 发布摘要与版本哈希
.venv/Scripts/python.exe -m scripts.run_r11_architecture_closure  # R1.1 可迁移性/单位/残差/基线冻结验证
```

- 唯一核心求解/指标：`arspectwin.kinetics.atomic_dataset_solver`、`arspectwin.simulate.cr_metrics`、`arspectwin.spectra.cr_observables`、`arspectwin.atomic.state_roles`、`arspectwin.simulate.cr_model_registry`。
- 模型清单：`configs/models/cr_model_registry_v1.0.0.json`（53 态历史参考、164 态历史对照、306 态当前候选及 300/303 态敏感性变体；变体不继承主适用域）。
- 修正后 306 态严格适用域仍为 6/12；R1 修正了 144 个显式 `ArI:CRV11_*` 高态遗漏。历史 164/53 态与旧 AKD/ADH/CRV 脚本保留用于复现与对照。详见 [R1 架构收敛报告](./docs/R1_ARCHITECTURE_REPORT.zh.md)。
- **R1.1 可迁移数据与单位/求解检查**：模型数据通过 `configs/models/cr_data_manifest_v1.0.0.json` 与 `--asset-root`/`ARSPECTWIN_CR_ASSET_ROOT` 显式解析，不再隐式依赖 `outputs/`；`python -m scripts.run_r11_architecture_closure` 执行隔离目录恢复、SI/CGS 等价、全矩阵残差/守恒与 12 工况冻结检查。详见 [R1.1 架构收口报告](./docs/R1_1_ARCHITECTURE_CLOSURE_REPORT.zh.md)。
- **CR v1.3 定向高激发态研究**：对 n=11–20 s/p/d 做显式 FAC 模型（560 态）、同数据约化模型与四类单因素通道替换；原判据下显式/约化序列未优于 v1.2 基线（6/12），CR v1.2 保持默认参考模型；CE 低态组与 n>20/DR 缺口显式开放。详见 [CR v1.3 报告](./docs/CRV13_REPORT.zh.md)。
- **CR v1.3 M1 控制变量验证**：新增同源同截断显式（C10 300→S15 430→E20 560 态）与约化（C10→R15 303→R20 306 态）序列、准中性电子密度反馈分离及同截断显式/约化交叉验证；显式同源 0/12、约化同源 1/12，仍保留 v1.2 默认。详见 [M1 报告](./docs/CRV13_M1_CONTROLS_REPORT.zh.md)。
- **CR v1.3 M2–M3 碰撞通道补全与收敛**：补全 11 组低态→n=11–20 s/p/d 的 26260 对 FAC CE（含 3d/5p/5d/6d/4f/5f，19p/20p J=0 采用基混合重叠映射），完成电离/TBR 与辐射级联审计、精确稳态块消元验证、M2 更新数据单因素替换与同源截断 12 工况回归（A 段 0/12；B 段显式 8/12、约化 12/12）。原判据下未优于 v1.2 默认，保持 `crv12_306state`。详见 [M2–M3 报告](./docs/CRV13_M2_M3_REPORT.zh.md)。
- **CR v1.3 M4 高态间定向碰撞与约化一致性**：完成 HI_BASE↔HI_FG 全部 12,384 对高态间 FAC CE（24,768 条过程）并装入 M4 模型；六组补充/原五组替换控制对照、M2 数据精确消元与简并度/被移除跃迁/求值温度详细平衡核验、低能 DR 终态审计（不盲目分配末态）与原 12 工况回归（A 段 0/12；B 段显式 8/12、约化 12/12）。仍保持 `crv12_306state` 默认参考。详见 [M4 报告](./docs/CRV13_M4_REPORT.zh.md)。
- **CR v1.3 M5 公平截断对照、FAC 身份混合证据与修正模型审计**：构造含同源高态间碰撞的 C10_hh 公平对照（显式/约化 A 段 3/12，旧 0/12 混入碰撞更新）；按 BasisTable 混合重叠发现并修正 split group-2 的 9g J=8 r2/r3 互换（M5E20/M5E15/M5R20/M5R15，96 对/192 条过程）；38 个跨序块身份核验与打印公式/bf-fb/chunk1 跨结构速率核验；M5 修正模型上重算精确消元/详细平衡/DR 物种分解；保持 `crv12_306state` 默认、不宣称 v1.3 收敛。详见 [M5 报告](./docs/CRV13_M5_REPORT.zh.md)。
- **CR v1.3 M6 高态碰撞数据闭合与统一模型回归**：新增 38,889 对 FAC CE（s/p/d 跨段 n=11–20 全部 16,900 对、HI_FG 跨组态内部 9,504 对、f6/g5/g6/h6↔全部 s/p/d 12,480 对、低态新增 5 对），修正并装配 ArII/ArIII 498 对详细平衡偏离（M6A），统一模型 M6E20 560 态/174,833 过程；12 工况回归 M5→M6 显式 5/12（Te1.5 ne1e17 主非弱线仍超 10%）、公平 A 显式 1/12，仍保持 `crv12_306state` 默认、不宣称 v1.3 收敛。详见 [M6 报告](./docs/CRV13_M6_REPORT.zh.md)。
- **CR v1.3 M7 碰撞网络收口与约化/物理验收**：从 M6E20 直接裁剪 C10/E15 并修复旧 38 对反转速率；新增 42,567 对 FAC CE（FG↔s/p/d 24,960、s/p/d 段内跨 n 13,520 + 同 n 3,250、FG 同组态 792、低态 4p–4p 45；剩余低态 15 对 FAC 无正速率块/零速率），M7E20 560 态/259,967 过程；Te1.5 ne1e17 主阻塞线 rad:ArI:T12->ArI:T04（+36.35%，由 M6 低态 4s→4p 新增激发驱动）；精确消元参照复现显式，R20 低密度净高态率误差 54.9% 未过，保留显式为主证据；小样本 261 级高精度 FAC 对照比较 M6 spd4 分块与完整结构，显示结构敏感性不限于近简并（普通能隙约 0.176/0.179 eV 的对最大相对差 252.94/117.54，近简并对最大 8.15/2.38；未覆盖 M7 focused 结构）；M6→M7 12 工况回归显示 spd_internal 通道贡献 +6.99pp（Te1.5 ne1e17 总 +7.137pp，剔除 <0.01eV 近简并对后 +3.633pp（主非弱线 9.29% 通过，但 2pp 与净高态率 32.14% 未过）），公平 A/B 段显式 4/12 与 4/12；仍保持 crv12_306state 默认、不宣称 v1.3 收敛。详见 [M7 报告](./docs/CRV13_M7_REPORT.zh.md)。
- **CR v1.3 M8 复合/电离尾部闭合、DR 终态约束与物理验收**：用本地 AKD-68 密网格联合 CI（116 Ar II + 5 Ar III）按配置+2J+能量序闭合 21/35 个 M7 Ar II 电离缺口态（8 个 4s + 13 个 4p；Te=2 eV FAC/基线总率比 1.074–4.250，中位 3.762；FAC 总率含 Ar III 1D2/1S0 额外终态，T33 99.7%/T21 64.5%/T20 46.5% 已披露；T03 探针因能级 −5.174 eV、阈值及终态通道不匹配被拒绝），重建全部 63/63 条配对 TBR（含 akd87_tbr；基线/新缩放误差 2.04e-9/2.04e-9），M8E20_fac_ar2_ionization 560 态/259,967 过程；关键工况最大电荷变化 0.00116 pp、全部判据通过；剩余 14 个缺口态（T03 + 5 个高价 3d + 8 个 AKD87 5s/4d）。FAC RR 高 n 尾部 n=21..26 s/p/d（18 组态，简并度 6 归一）Te=2 eV 8.325e-21 m^3/s 占 tier15 1.67%，但 n21..26 能级阈值畸变（约 0.21 vs 0.03 eV）导致壳层率约为 n19 趋势 2.4 倍，仅作探索性聚焦结构估计；n=27..30 无束缚 RR 块记录为数值边界。DR 终态约束保持 Arnold 每母态总通量守恒（≤2.94e-16），基态/低 4s/低 4p 分配情景最大 ArI 变化 0.0060 pp、全部判据通过；无本地 ADF09 态分辨数据未伪造；仍保持 crv12_306state 默认、不宣称 v1.3 收敛。详见 [M8 报告](./docs/CRV13_M8_REPORT.zh.md)。
- **CR v1.3 M9 Ar I/Ar II 闭合可用版**：在 M8E20 基础上将 21 个已闭合 Ar II 态按 FAC 密网格映射到 Ar III 3p4 五个终态（105 条分支电离 + 105 条统一阈值 TBR，替换 63+63 条（9/105 分支在 dense.cir 无速率块，保留显式零值并披露）；相对 M8 最大电荷变化 2.43e-08 pp），对 M7 新增 16,770 对 s/p/d 内部碰撞按通量排序（33,540 条方向过程，前 20 条占 8.635%），并对同 n 3,250 对（6,500 过程）用 131 能级完整带 FAC 替换 focused 结构，生成 M9 统一显式模型 560 态/260,051 过程（SHA-256 `f1d190bb88d346722b7d862418c4d3f503e777c5ae3851c10a227c206b5e8dcd`）；相对前置分支模型关键工况最大电荷变化 0.03347 pp、原 2 pp/10% 判据全过，跨 n 13,520 对仍为 focused 仅排序未完整带重算；RR 高 n 尾部用 AKD-97 n=10–19 经验幂律外推 n=21..30 3.4175e-21 m^3/s @2 eV（占 tier15 0.686%，高-l 缺失估计 7.16%，不并入模型）；剩余 14 个 Ar II 电离缺口态在 Te1.5/ne1e17 通量份额 7.17%；43 个激发 Ar II 复合母态给出 Kramers-like 上界（基态 RR 1.25e-06）；M9 追加 DR 高显式态统计分配 D 情景（490 态、守恒误差 1.5e-14、关键工况最大电荷变化 0.169 pp）；原 12 工况相对 M8E20 12/12 PASS，同源公平 A/B 段各 4/12 与 4/12，6 个离网格工况与基态/20% 亚稳态瞬态（精确矩阵指数积分、21/41 网格弛豫/末态一致）通过；已注册可显式选择的 `crv13_m9_explicit_560`（role=`explicit_research_candidate`，research_only=true，production_admission=false）并完成隔离资产恢复与统一入口端到端示例，默认仍保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（`crv12_306state`），不宣称 v1.3 收敛或实验验证。详见 [M9 报告](./docs/CRV13_M9_REPORT.zh.md)。
- **CR v1.3 M10 最后一次集中物理收口**：适用域改为真实同源截断公平 A/B 证据（有限域 4/12；A 4/12、B 4/12），其余工况明确给出失败判据与观测到的同源截断差异（最大 10.60 pp），离网格运行标注探索性；光程统一 `DEFAULT_LOS_M=0.05 m` 且 CLI 暴露 `--los-m`，验收/稳态/瞬态谱线一致（线性比 2.000000000000）；瞬态改用独立 BDF+增广积分并以矩阵指数交叉核验，质量守恒误差 ≤1.05e-10、可见积分相对差 ≤8.46e-05。完成 20 个 n 对跨 n s/p/d 131 能级完整带 FAC 复核（13520 对，替换 27040 条 focused 过程并加入 27040 条完整带过程，分批影响已记录）；以已有密网格 CI 闭合 5 个主导 3d Ar II 缺口态（T17/T18/T19/T22/T23，移除 15 电离+15 TBR、加入 25+25，缺失 5 条分支显式零值披露），剩余 9 个缺口态 Te1.5/ne1e17 通量份额由 7.17% 降至 0.0051%；审计 9+5=14 条缺失分支零值过程并建立两个过程级高 n/高 l RR 尾部闭合变体（12 工况最大电荷变化 ≤1.78e-01 pp，判据全过）；冻结 M10 显式模型 560 态/260,071 过程（SHA-256 `f3ce3e036531896ae3d34df8ce6161ec69c2f68d30af91f48e9c60dea8301fac`），12 工况同源截断有限域 4/12、M10 相对 M9 物理更新判据通过 12/12（最大电荷变化 0.42298 pp），6 离网格与独立瞬态验收通过；注册可显式选择研究候选 `crv13_m10_explicit_560`（role=`explicit_research_candidate`，research_only=true，production_admission=false），资产清单 122 项/515,310,280 字节，隔离与系统临时目录跨目录恢复、有限域/受限/离网格统一入口示例均实际输出 560 态布居/价态分数/谱线；默认仍保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（`crv12_306state`），不宣称 v1.3 收敛或实验验证。详见 [M10 报告](./docs/CRV13_M10_REPORT.zh.md)。

- **McElroy 2024 Ar II 权威数据接入与受控模型替换**：现有 Atomic Data Hub 新增授权来源 `mcelroy_ar2_2024_correct_bp_3` 与真实 ADF04 ITYP=3 固定列适配（250 态/31,125 唯一对/622,500 正 Υ/20 温度；保留 8,101 个负 Born/Bethe 极限符号，禁止空白切分，Υ/极限不作截面）；手算 10000 K 2→1 与全部原生跃迁详细平衡通过，ColRadPy 交叉验证暴露其负极限符号丢失；45/45 个 M10 Ar II 态逐一 LSJ/宇称/母项/NIST 能量审计映射（6 组歧义按能量分辨），保留 NIST 实验 A 优先（182 条重叠）；原 45 态网络单因素替换 1,962 条旧内部过程为 1,980 条 McElroy 过程，统一 560 态/260,089 过程显式研究候选 `crv13_mcelroy45_explicit_560`（SHA-256 `19ad000b716b056a3e6a378cee3394cb5bcbd249d7995cb9134c5a578a3bf477`），12 工况与瞬态完成但固定 2 pp/10% 回归验收 0/12（最大价态变化 0.886 pp、可见 NIR 最大变化 80.62%、12/12 关键线比超限），故默认仍为 `crv12_306state`；独立 250 态内部 CR 对照显示 45→250 布居/关键线比变化小但可见线总和变化 -11.58% 到 +34.78%，205 个新态跨价态未计算、未置零、不晋升统一候选；M9 旧适用域误标在基础分支修复并核对。详见 [McElroy 2024 Ar II 报告](./docs/MCELROY_2024_AR2_REPORT.zh.md)。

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
.\Start-ArSpecTwin-Fullstack.ps1                             # 缺 node_modules/dist 时自动安装与构建
.venv\Scripts\python.exe -m arspectwin.web --port 8000       # 等价模块入口
```

工作台按科研流程提供五个工作区。

- **科学模拟**。选择 Ar I、Ar II、N₂、独立混合谱、碰撞辐射（CR）、电子能量分布（EEDF）、HiPIMS 瞬态或宽波段辐射，配置并计算物理源谱。
- **光谱分析**。识别谱线、拟合单线和分子带，运行合成反演并查看可辨识性、不确定度和适用域。
- **虚拟实验**。用兼容仪器观测已合成的源谱，运行参数扫描或比较实验设计。
- **数据与结果**。检查 `EXP-AR` 数据清单，下载并重放受管运行。使用“恢复配置”可以把已归档的科研源谱或观测输入载入编辑器，再按需计算。M1、M2、D6 的历史产物与工具可从历史归档访问。
- **实验与系统**。查看真实设备与标定状态，启动兼容门户。真实设备接入和实测标定目前分别为 `PAUSED` 和 `BLOCKED`。

CLI、REST 与批处理用法见 [V0.9 科研工作台](docs/V09_WORKBENCH.zh.md)。
本轮工作台改动和验证见 [V0.9.3 验收报告](docs/V093_WORKBENCH_ACCEPTANCE.zh.md)。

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

根目录 [LICENSE](./LICENSE) 记录 MIT，当前 [打包元数据](./pyproject.toml) 记录专有科研原型，授权与发布元数据待负责人核对。仓库内 `docs/` 引用的第三方数据与图表分别遵循其原始来源条款。
