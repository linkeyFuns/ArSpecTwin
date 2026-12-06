# ArSpecTwin

ArSpecTwin 是面向低温氩等离子体发射光谱的可追溯科研软件原型。首期实现聚焦
Ar I 多谱线、本征谱、仪器数字孪生、最小碰撞–辐射模型、参数反演和可辨识性分析。

2026-12-01 物理架构审查覆盖 L0–L6，附模型边界、验证证据和 P0–P4 路线。 [中文](./docs/PHYSICS_AUDIT.md) · [English](./docs/PHYSICS_AUDIT.en.md)

仓库内的壁面返回模拟与像素 CSV 导出：[中文使用说明](./docs/m2_return_to_csv_20261119.zh.md) / [English guide](./docs/m2_return_to_csv_20261119.en.md)。该示例依赖本仓库及其已保存的科研产物。

## 仓库导航 / Repository map

| 想了解 | 读这里 |
|---|---|
| 项目为什么做、边界在哪 | [docs/PROJECT.md](./docs/PROJECT.md) |
| 当前阶段与已完成能力 | [docs/project_status.zh.md](./docs/project_status.zh.md) |
| 物理模型、公式与适用条件 | [docs/PHYSICS_MODELS.md](./docs/PHYSICS_MODELS.md) |
| 软件架构与模块边界 | [docs/ARCHITECTURE.md](./docs/ARCHITECTURE.md) |
| 当前要做什么 | [TASKS.md](./TASKS.md) · [tasks/todo.md](./tasks/todo.md) |
| 编程智能体统一规约 | [AGENTS.md](./AGENTS.md) |
| 协作流程（分支 / PR / 并行） | [CONTRIBUTING.md](./CONTRIBUTING.md) |
| 接入第二台开发机 | [docs/ADD_A_HOST.md](./docs/ADD_A_HOST.md) |
| 全栈后端与前端 | [backend/](./backend/) · [frontend/](./frontend/) |
| 后端错误码与 `/status` 契约 | [docs/backend_error_codes.zh.md](./docs/backend_error_codes.zh.md) |
| 全部入口脚本（21 个） | [docs/launch_scripts.zh.md](./docs/launch_scripts.zh.md) |
| 文档总索引（600+ 份说明） | [docs/README.md](./docs/README.md) |
| 历史开发记录（2026-12-02 迁出） | [docs/progress_log.md](./docs/progress_log.md) |
| 早期实施规划（2026-09-11，历史） | [docs/history/ArSpecTwin_Codex编程实施规划.md](./docs/history/ArSpecTwin_Codex编程实施规划.md) |

## 仓库结构 / Repository layout

```text
ArSpecTwin/
├─ src/arspectwin/      计算库：物理契约、正演、反演、采集、D1–D6 闭环、平台页面实现
├─ backend/             FastAPI 薄适配：19 组路由（宽波段/M1/M2 公开库模拟/反演/实验接口 + 历史只读页），不重算科学量
├─ frontend/            React 19 + TS + Vite + Tailwind：13 个历史只读页 + 5 个模拟/接口页 + 门户工作台
├─ workflows/           启动入口与一次性工作流；serve_*.py = 31 个遗留门户
├─ tests/               契约、物理、端到端与后端接入测试（385+ 文件，CI 等价 3285+ 用例）
├─ configs/             仪器/模型/实验/平台配置（含哈希绑定的快照）
├─ data/                可分发的小型夹具（raw/processed 中的科研数据不入库）
├─ docs/                说明与记录：PROJECT / ARCHITECTURE / PHYSICS / 状态 / 逐页设计
│  ├─ decisions/        ADR：不可逆的架构与边界选择
│  ├─ provenance/       第三方数据来源、许可与适配策略
│  ├─ history/          早期规划与已冻结的阶段材料
│  └─ assets/           文档插图
├─ tasks/               阶段计划与逐轮任务记录（todo.md 只追加）
└─ *.ps1               人工启动/验证入口，索引见 docs/launch_scripts.zh.md
```

本仓库只跟踪源码、测试、文档与配置。`reports/`、`migrations/`、`outputs/` 属于本地科研产物，
不进入版本库；因此部分文档中的产物链接在 GitHub 上不可用，需以正文描述为准。

## 全栈工作台 / Unified workbench（2026-12-06）

统一入口的离线 Web 工作台：FastAPI 后端 + React/TypeScript 前端，单端口同源托管，无 CDN。
核心计算库 `src/arspectwin` 与哈希/身份/receipt 体系未改，`backend/` 只做薄适配，不重算科学量。

| 能力 | 位置 |
|---|---|
| 光谱正演预览、合成运行（D6）、扫描热力图、谱线拟合 | 工作台「合成与分析」组 |
| Ar I 宽波段全光谱模拟（层次 1：NIST 200–1100 nm 332 线 / 123 能级，热多普勒展宽 + 截断配分函数 + 像素/谱线 CSV 导出）、M1 公开库模拟（12 线）、M2 CR 公开库模拟（15 态 139 过程）、含噪模拟反演与 Fisher 可辨识性 | 工作台「合成与分析」组 |
| 13 个已迁移历史只读页面：M1 Demo / 研究总览 / 曝光 / 冻结预测 / 恢复结果，M2 检索 / 机制 / 混合 / 节点 / 五温度比较 / 反演 / 节点对比 / 像素残差 | 工作台「M1」「M2」组 |
| 真实实验数据接口只读面板（`EXP-AR-v1.0.0` 契约与 `data/calibration/` 接收检查；当前暂不接入实测数据，保留接口）、31 个遗留门户启动与 iframe 回退、接入矩阵、产物验证与便携备份 | 工作台「接入与运维」组 |

启动（任选其一）：

```powershell
.\Start-ArSpecTwin-Fullstack.ps1                                 # 缺 node_modules/dist 时自动安装与构建
.venv\Scripts\python.exe -m arspectwin.web --port 8000           # 等价入口，默认 8000
```

一键验证：`.venv\Scripts\python.exe -m arspectwin.verify` 或 `Verify-ArSpecTwin-Fullstack.cmd`。

数据与错误码边界：缺本地科研产物或未放入公开原子/截面文件时，`GET /status` 返回 200 且 `available=false` 并附脱敏摘要与仓库相对路径 `missing` 清单，
`catalog/metadata/views/run/download` 返回 409；页面显示 blocked，**不**返回零数组或空曲线冒充数据。详见 [docs/backend_error_codes.zh.md](./docs/backend_error_codes.zh.md)。

质量门槛：`ruff`、`mypy`（`strict`，覆盖 `src` 与 `backend`）、前端 `tsc + vite build`；
CI 按 marker 排除依赖本地科研产物的用例。

保存光谱与留出检索 / Saved spectra and holdout retrieval

```powershell
.\Start-ArSpecTwin-M2-Window.ps1 -WithHoldouts
```

打开启动脚本输出的地址，选择“已保存窗口”，即可进入 700–900 nm 光谱和留出检索页。 [中文说明](./docs/m2_instrument_window_20261119.zh.md#查看留出温度检索2026-11-28) · [English guide](./docs/m2_instrument_window_20261119.en.md#browse-saved-holdout-retrieval-2026-11-28)

## 当前项目入口 / Current project entry — 2026-10-28

- [当前项目说明与阶段进度（中文）](./docs/project_status.zh.md) / [Current project description and progress](./docs/project_status.en.md)。包含主线、物理/软件框架、代表模拟图、已完成成果、工程边界和后续顺序。
- 当前已具备15态139过程条件正演、29线/通用仪器、五温度库及局部非整数温度正演、检索/补偿诊断和双语机制/混合结果页。并非仍停在环境整改阶段；也未证明完整物理闭合、普遍参数唯一性或实测精度。
- 物理候选状态（C751）：BSR62339原表已取得，1.772 eV追溯至同组显示能级差，12通道显示能量环核对通过；与本地能级体系的物理兼容性仍待解决，没有应用能量修正或晋级。[中文诊断](./docs/m2_bsr_energy_alignment.zh.md) / [English diagnosis](./docs/m2_bsr_energy_alignment.en.md)。
- [实际进度与验证边界](./docs/progress.md) / [独立执行计划](./tasks/engineering_audit_20261023.md)。原plan/todo保留历史，不以其旧状态覆盖最新完成记录。既有质量约束不变，无自动commit/push。

最新JC1–JC3：新增密度与两β联合翻倍工况，信号近2倍、谱形接近基线，量化参数补偿与线强倍率非乘法性。全阶段仅1CR/1正演；最终采用v0.1.1，首版外层来源失效记录保留。[中文分析](./docs/joint_condition.zh.md) / [English](./docs/joint_condition.en.md)。

最新EX1–EX3：12组保存典型案例可交互选择，与同政策基线比较计数和归一化谱形；完整像素/配置可下载，未新增物理计算。[中文案例页](./reports/m2_example_gallery_20261028_v0.1.0/index.zh.html) / [English gallery](./reports/m2_example_gallery_20261028_v0.1.0/index.en.html) · [使用与核验](./docs/example_gallery.zh.md)。浏览器通过受限本地HTTP预览验证，file://直开未验收；预览已关闭。

最新W4：完整三服务平台接入收尾，新旧令牌与保存页包装兼容修复；45测试及13页面/9拒绝/11下载验收通过，HTTP正常关闭。启动：`Start-ArSpecTwin-Configured.ps1`，先用`-CheckOnly`预检。[中文启动与边界](./docs/configured_startup.zh.md) / [English](./docs/configured_startup.en.md)。完整浏览器结果展示仅部分验证，旧脚本保留。

最新W1–W3：非整数温度网页提交/结果/下载核心链路完成，29项测试及实际HTTP、双语浏览器交互通过。完整新运行时三服务启动待补，旧演示脚本未改。[中文使用](./docs/configured_web.zh.md) / [English](./docs/configured_web.en.md)。

最新PC1–PC3：相同单因素条件的两阈值政策对照完成。总体响应顺序一致，β1s2的微小811/750线比响应存在变号。[中文](./docs/onset_policy_controls.zh.md) / [English](./docs/onset_policy_controls.en.md)。

已完成OF1–OF3：ne与两β单因素对照已完成，分别保存亮度、归一化谱形、29线和15态响应。[中文](./docs/one_factor_controls.zh.md) / [English](./docs/one_factor_controls.en.md)。当前仅Te2.5/zero_onset三个条件。

已完成PN1–PN3：非整数Te2.25/2.5/2.75节点可按JSON配置ne与两β，复用精确速率做单条件正演。[中文使用](./docs/noninteger_node.zh.md) / [English](./docs/noninteger_node.en.md)。本轮完成一个2.5eV条件，不宣称其他新条件均已运行。

最新演示入口：`Start-ArSpecTwin-Research-Demo.ps1`（`-CheckOnly`先检查启动计划），复用最新保存结果运行时。[中文操作](./docs/research_demo.zh.md) / [English tour](./docs/research_demo.en.md)。完整启动及9页面通过；测试会话已关闭，浏览器英语交互未完成验收。

已完成FW1–FW3：窗口SSE与排序归账完成，揭示811与750区域对相邻温度的相反偏好；保留全部像素余项，复用旧分析和机制说明。[中文](./docs/m2_feature_windows.zh.md) / [English](./docs/m2_feature_windows.en.md)。本轮未新增平台层。

已完成RP1–RP3：八组全谱/局部有符号残差已接入原节点页面，并导出PNG/SVG、CSV与NPZ；可查看偏差的正负、位置和原SSE核对。[中文](./docs/m2_pixel_residuals.zh.md) / [English](./docs/m2_pixel_residuals.en.md)。

已完成NC1–NC3：已有非整数温度页现可并列查看保存的固定/自由亮度排序、a、原始SSE、ΔSSE与相对残差。新入口与范围：[中文](./docs/m2_node_comparison.zh.md) / [English](./docs/m2_node_comparison.en.md)。本轮验证真实HTTP处理器链，完整多服务启动与浏览器视觉未重验。

已完成N1–N3：六组已保存非整数温度正演已接入统一平台，双语参数/像素谱/来源与下载可查看。[中文使用说明](./docs/m2_node_platform.zh.md) / [English guide](./docs/m2_node_platform.en.md)。完整服务HTTP联调后已关闭测试会话；使用新启动入口开启独立会话。

来源阶段C751：本轮兼容来源核查已结束，两候选仍隔离；本轮已完成非整数温度正演页面入口，不以候选数据未知阻塞现有平台。[中文](./docs/m2_751_compatibility.zh.md) / [English](./docs/m2_751_compatibility.en.md)。

## 启动入口 / Launch scripts

根目录有 21 个入口脚本（20 个 `Start-*.ps1` / `1 个 Run-*.ps1` + 1 个 `Verify-*`），
完整清单、目标模块、默认端口与所需环境见 **[docs/launch_scripts.zh.md](./docs/launch_scripts.zh.md)**。

新工作从这里开始：

| 脚本 | 用途 |
|---|---|
| `Start-ArSpecTwin-Fullstack.ps1` | 全栈工作台（单端口 8000，托管 React + API） |
| `Verify-ArSpecTwin-Fullstack.cmd` | 一键质量门：ruff + mypy + 后端测试 + 前端 lint/build |
| `Start-ArSpecTwin-M2-Window.ps1 -WithHoldouts` | 700–900 nm 光谱与留出检索页（需工程环境） |
| `Start-ArSpecTwin-Configured.ps1 -CheckOnly` | 三服务平台，先预检再启动（需工程环境） |

其余 `Start-ArSpecTwin-*.ps1` 是历史阶段入口，保留用于复现当时结果，**不作为新开发起点**；
多数依赖 `reports/` 下的本地产物，新机器克隆后无法直接运行。

## 历史开发记录 / Historical development records

2026-12-02 起迁至 [docs/progress_log.md](./docs/progress_log.md)，逐字保留原文与历史结论，不随当前进展改写。
当前状态以 [docs/project_status.zh.md](./docs/project_status.zh.md) 与 [TASKS.md](./TASKS.md) 为准。

## 开发安装

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m pytest -m "not local_reports and not local_raw_data and not local_processed_data and not requires_pwsh and not requires_prepared_venv"
.venv\Scripts\python -m ruff check .
.venv\Scripts\python -m mypy src
```

上面是有意过滤的 CI 等价命令。干净克隆没有 `reports/` 与 `data/`，直接 `pytest`
会跳过大批本地产物用例并保留历史失败；全量复现需在具备科研数据的开发机执行。

## 桌面应用（MVP）

```powershell
python -m pip install -e ".[dev,desktop]"
arspec-desktop
# 或：python -m arspectwin.desktop.app
```

首版只接 M1 参数化预览：激发温度、柱密度、Gaussian σ 为“未配置”占位，运行前必须填写；
路径和模板可浏览选择，“从模板载入默认值”只填充表单、不写死参数。“作业历史”页可回看
状态、参数与结果图。详见 [docs/desktop_m1.zh.md](./docs/desktop_m1.zh.md)。

## 最小命令

```powershell
.venv\Scripts\arspec info
.venv\Scripts\arspec data validate path\to\atomic_snapshot.yaml
.venv\Scripts\arspec instrument validate configs\instruments\generic_silicon_oes_v1.yaml
.venv\Scripts\arspec instrument prepare-calibration-request configs\experiments\generic_oes_calibration_acquisition_request_v0.1.0.yaml configs\instruments\generic_silicon_oes_v1.yaml path\to\new_bundle
.venv\Scripts\arspec instrument validate-calibration-request path\to\bundle
.venv\Scripts\arspec instrument validate-electronics path\to\electronics.yaml path\to\source-file
.venv\Scripts\arspec model validate-cr configs\models\ar_i_4s4p_cr_topology_v0.1.0.yaml path\to\atomic_snapshot.yaml
.venv\Scripts\arspec model validate-relaxation path\to\relaxation.yaml configs\models\ar_i_4s4p_cr_topology_v0.1.0.yaml path\to\source_or_derivation.txt
.venv\Scripts\arspec model prepare-relaxation-request path\to\request.yaml path\to\topology.yaml path\to\atomic.yaml path\to\new_bundle
.venv\Scripts\arspec model validate-relaxation-request path\to\bundle
.venv\Scripts\arspec data validate-rates path\to\rate_snapshot.yaml
.venv\Scripts\arspec data inspect-lxcat-mapping path\to\lxcat.txt path\to\atomic.yaml
.venv\Scripts\arspec data prepare-bolsig-request path\to\request.yaml path\to\run_metadata.yaml path\to\lxcat.txt path\to\atomic.yaml path\to\new_bundle
.venv\Scripts\arspec data validate-bolsig-request path\to\bundle
.venv\Scripts\arspec data import-bolsig-table rates.csv run_metadata.yaml path\to\lxcat.txt path\to\atomic.yaml solver_input.txt output.yaml --topology configs\models\ar_i_4s4p_cr_topology_v0.1.0.yaml --request-bundle path\to\validated_bolsig_request_bundle
.venv\Scripts\arspec simulate validate-config configs\simulate\tiny_synthetic_contract_v0.1.0.yaml
.venv\Scripts\arspec simulate validate-artifact path\to\dataset.manifest.json path\to\dataset.npz
.venv\Scripts\arspec simulate preview-m1 configs\simulate\ar_i_m1_pre_experiment_preview_v0.1.0.yaml path\to\atomic_snapshot.yaml configs\models\ar_i_m0_line_selection_v0.1.0.yaml configs\instruments\generic_silicon_oes_v1.yaml path\to\new_preview_directory
.venv\Scripts\arspec simulate validate-preview path\to\preview_directory
.venv\Scripts\arspec simulate inspect-preview-lines path\to\preview_directory
.venv\Scripts\arspec simulate compare-m1-scenarios configs\simulate\ar_i_m1_scenario_comparison_v0.1.0.yaml configs\simulate\ar_i_m1_pre_experiment_preview_grid_checked_v0.1.1.yaml path\to\atomic_snapshot.yaml configs\models\ar_i_m0_line_selection_v0.1.0.yaml configs\instruments\generic_silicon_oes_v1.yaml path\to\new_scenario_directory
.venv\Scripts\arspec simulate validate-m1-scenarios path\to\scenario_directory
.venv\Scripts\arspec experiment validate-intake path\to\intake.yaml path\to\raw_root --report-path path\to\new_report.json
.venv\Scripts\arspec experiment validate-forward-trials path\to\forward_trial_artifact
.venv\Scripts\arspec experiment inspect-observations path\to\intake.yaml path\to\intake-report.json path\to\raw_root
.venv\Scripts\arspec experiment inspect-preprocessing configs\experiments\generic_oes_preprocessing_interface_v0.1.0.yaml path\to\intake.yaml path\to\intake-report.json path\to\raw_root
.venv\Scripts\arspec gate audit-m2-g2 configs\gates\ar_i_m2_g2_readiness_v0.1.0.yaml . path\to\new_g2_readiness.json
.venv\Scripts\arspec review validate-physical-input-decision path\to\packet.json path\to\decision.yaml
```

当前可复现基准见
[`reports/m1_reference_v0.1.0.md`](./reports/m1_reference_v0.1.0.md)。默认仪器配置覆盖
200–1100 nm；M1 氩原子示例使用 650–950 nm 子区间。所有默认响应与噪声参数均是可替换的
模拟假设，不代表具体光谱仪标定。

实验前可用 `simulate preview-m1` 生成 M1 本征线谱与通用仪器像素谱的 PNG、SI 数值数组和
来源哈希清单。示例参数复用已有的 1.5 eV 激发温度与柱密度/线宽模拟假设；若本地已导入
Ar I 原子快照，可将其路径传给上面的命令，在 650–950 nm 查看 12 条候选谱线。输出目录不能
覆盖，`validate-preview` 只检查文件完整性。快照权利状态仍未审核时，生成图和数组只保留在
本地，不进入发行包；M2 不会在缺少真实速率/弛豫输入时用占位值生成谱图。
预览生成后可用 `simulate inspect-preview-lines` 直接查看逐线波长、积分辐亮度及相对份额；
这不是探测器像素计数。参见[中文说明](./docs/m1_preview_line_summary.zh.md) /
[English note](./docs/m1_preview_line_summary.en.md)。
`simulate compare-m1-scenarios` 可进一步对照激发温度、柱密度和本征线宽假设的完整像素谱，
逐场景保留网格检查与失败状态；见[中文说明](./docs/m1_scenario_comparison.zh.md) /
[English note](./docs/m1_scenario_comparison.en.md)。
场景间差谱还可按通用仪器噪声假设扫描曝光时间，输出排除饱和像素后的计数空间距离；
见[中文说明](./docs/m1_scenario_noise_exposure.zh.md) /
[English note](./docs/m1_scenario_noise_exposure.en.md)。
消除整体亮度影响后的带符号像素残差及互斥谱线邻域贡献可生成图谱；
见[中文说明](./docs/m1_scenario_shape_atlas.zh.md) /
[English note](./docs/m1_scenario_shape_atlas.en.md)。
逐个移除谱线邻域并重新拟合整体亮度，可检查模拟谱形差异对波段的依赖；
见[中文说明](./docs/m1_band_ablation.zh.md) /
[English note](./docs/m1_band_ablation.en.md)。
同一区域划分下的多档曝光消融结果可进一步汇总，检查首要残差波段是否改变；
见[中文说明](./docs/m1_band_exposure_comparison.zh.md) /
[English note](./docs/m1_band_exposure_comparison.en.md)。
两个有限参数扰动的谱形残差可在共同像素和共同权重下计算方向余弦，诊断模拟中的
温度—线宽混淆；见[中文说明](./docs/m1_shape_confusion.zh.md) /
[English note](./docs/m1_shape_confusion.en.md)。
基线附近的 `±5%/±10%` 激发温度与线宽扰动可通过完整 M1 正演形成局部谱形雅可比，
比较两档步长与奇异值；见[中文说明](./docs/m1_local_shape_steps.zh.md) /
[English note](./docs/m1_local_shape_steps.en.md)。

M2 拓扑见
[`configs/models/ar_i_4s4p_cr_topology_v0.1.0.yaml`](./configs/models/ar_i_4s4p_cr_topology_v0.1.0.yaml)。
它冻结软件状态连接和消融开关，但不包含或暗示真实电子碰撞速率；运行研究级 M2 前必须
导入经过来源、状态映射和权利审查的速率快照。
当前合成网络的 54 条 M2 全链正演软件压力检查见
[`中文说明`](./docs/m2_forward_stress_audit.zh.md) / [`English note`](./docs/m2_forward_stress_audit.en.md)；
其中的速率和仪器参数均为 test-only，不能作为氩等离子体预测。
可查看的基线/消融像素谱及逐像素 CSV 见
[`中文预览说明`](./docs/m2_forward_pair_preview.zh.md) / [`English preview note`](./docs/m2_forward_pair_preview.en.md)。
覆盖全部 27 组条件、保留失败状态的合成消融总览见
[`中文总览说明`](./docs/m2_forward_ablation_overview.zh.md) / [`English overview note`](./docs/m2_forward_ablation_overview.en.md)。
同一合成网格上 `0.9×/1.0×/1.1×` 的阶跃激发速率扰动检查见
[`中文敏感性说明`](./docs/m2_rate_sensitivity.zh.md) / [`English sensitivity note`](./docs/m2_rate_sensitivity.en.md)；倍率不是物理不确定度。
同一扰动方法扩展到全部电子碰撞过程组的完整排序和逐组留档见
[`中文排序说明`](./docs/m2_rate_group_ranking.zh.md) / [`English ranking note`](./docs/m2_rate_group_ranking.en.md)。
逐探测器像素的速率敏感性数据表与合成热图见
[`中文图谱说明`](./docs/m2_pixel_sensitivity.zh.md) / [`English atlas note`](./docs/m2_pixel_sensitivity.en.md)；单线夹具尚不能提供多谱线波段选择结论。

当前本地数据层已解析官方 LXCat 2 Puech Ar 完整截面集并映射全部 14 个目标能级；
下一步仍需通过带版本的 BOLSIG+ 工作流生成速率系数。Puech 快照没有 4s→4p 阶跃截面，
因此该物理组默认关闭，不能用经验占位值代替。

已提供严格的 BOLSIG+ CSV 交换格式导入器：绑定截面、求解器输入和求解器输出三类哈希，
保留失败行报告，并要求 14 个基态激发过程精确匹配。导入还须提供原执行请求目录和 CR 拓扑，
核对约化电场轴、过程列顺序及原子/截面身份；见[中文说明](./docs/bolsig_import_request_binding.zh.md)
/ [English note](./docs/bolsig_import_request_binding.en.md)。文件式 M2 正演也会核对速率快照
与拓扑文件的哈希绑定；旧快照仅以明确的 `unbound_legacy` 状态继续用于软件检查。
仓库中的纯 Ar、300 K 配置只是运行
元数据模板，不代表已经执行或验证了 BOLSIG+。
速率快照和失败行报告均不覆盖已有文件，重复导入时请指定新的输出路径。

BOLSIG+ 外部运行交接包见
[`reports/m10_ar_i_bolsig_run_request_v0.1.0/INSPECTION.md`](./reports/m10_ar_i_bolsig_run_request_v0.1.0/INSPECTION.md)。
它冻结 41 个约化场点和 14 个速率列，并要求保留原生输入、原生输出与 SI 交换表；当前状态
是 `prepared_not_executed`，包中没有速率系数。0.1–1000 Td 范围是宽覆盖软件假设，运行前
仍需按实际工况进行人工复核。

4s 有效弛豫采用独立、带来源哈希的输入快照；程序要求四个 4s 能级各有且仅有一个返回
基态的正一阶速率。仓库不提供通用默认值，因为它取决于气压、组分、几何、扩散和壁面条件。

相应的无数值证据接收包见
[`reports/m11_ar_i_4s_relaxation_evidence_request_v0.1.0/INSPECTION.md`](./reports/m11_ar_i_4s_relaxation_evidence_request_v0.1.0/INSPECTION.md)。
它精确列出四个目标态、六类条件证据和现有消融开关，状态为
`blocked_missing_external_evidence`；其中没有弛豫率，也不会复用通用 BOLSIG+ 温度假设冒充
实际气体温度。

M6 批量执行内核支持固定种子的 Sobol/LHS 设计、逐样本随机种子、三态结果
（`success`、`qc_failed`、`model_failed`）、失败行保留、内容哈希、NPZ/JSON 和自动
`DATA_CARD`。批量产物 schema 1.1 同时保存逐样本、逐像素的饱和、坏点和宇宙射线掩膜，
并用独立可用性标志区分“全 false”与“未提供”；旧 schema 1.0 仍可读取，但下游只能在
显式允许时从计数或仪器配置重建掩膜。当前 tiny 基准仅为软件契约测试，不是氩等离子体数据。

首个 128 样本 M1 debug 假设域已生成，检查报告见
[`reports/m6_ar_i_m1_debug_assumption_v0.1.0/INSPECTION.md`](./reports/m6_ar_i_m1_debug_assumption_v0.1.0/INSPECTION.md)。
其中 5 条满阱光谱标为 `qc_failed` 并保留；`excitation_temperature_eV` 始终表示激发温度，
不是电子温度。

M7 已加入多起点 WLS/MAP 诊断与精确积分谱线闭环。128 个 M6 设计点的恢复报告见
[`reports/m7_ar_i_m1_line_recovery_v0.1.0/DATA_CARD.md`](./reports/m7_ar_i_m1_line_recovery_v0.1.0/DATA_CARD.md)。
该基线关闭线型、仪器响应和探测器噪声，只验证软件闭环与参数可辨识性；它不代表从模拟
探测器计数或实验光谱恢复参数的性能。

随机探测器计数的三参数反演也已执行，检查结果见
[`reports/m7_ar_i_m1_count_recovery_v0.1.0/INSPECTION.md`](./reports/m7_ar_i_m1_count_recovery_v0.1.0/INSPECTION.md)。
预先配置的软件 QC 下，128 个样本中 64 个通过、64 个保留为 `qc_failed`，没有优化或模型
失败。柱密度恢复较稳定，但低计数下激发温度误差显著；本征宽度受 0.5 nm 仪器展宽限制，
部分解命中边界。这些结论仅适用于当前通用仪器模拟假设。

已知每个合成样本真实本征宽度的 oracle 消融见
[`reports/m7_ar_i_m1_known_width_ablation_v0.1.0/INSPECTION.md`](./reports/m7_ar_i_m1_known_width_ablation_v0.1.0/INSPECTION.md)。
它把边界命中从 33 降至 15，但 QC 通过数只从 64 增至 70，激发温度超出 10% 的样本仍为
51 个。因此在当前假设域内，低计数时谱线强度比信息不足是激发温度恢复的主要限制；真实
宽度 oracle 不可用于实际部署。

局部 Fisher 可靠性诊断见
[`reports/m7_ar_i_m1_local_fisher_v0.1.0/INSPECTION.md`](./reports/m7_ar_i_m1_local_fisher_v0.1.0/INSPECTION.md)。
预设的 `σ[ln(T_exc)]≤0.1`、满秩且非边界规则具有 85.5% 精确率和 84.3% 特异度，但召回率
只有 61.0%。这只是同一批合成样本上的回顾性结果，必须用独立随机种子复核后才能作为自动
质量门槛。

固定判据的独立随机种子复核见
[`reports/m8_ar_i_m1_local_fisher_holdout_v0.1.0/INSPECTION.md`](./reports/m8_ar_i_m1_local_fisher_holdout_v0.1.0/INSPECTION.md)。
留出集使用新的 Sobol 设计种子和探测器噪声种子，并通过程序验证生成合同、Fisher 判据和
真值评分规则均未改变。精确率为 91.2%、召回率为 67.5%、特异度为 90.2%，预测不确定度与
实际激发温度误差的 Spearman 相关为 0.764。结果支持把它作为当前合成假设域内的警告指标，
但召回率仍不足以把它提升为硬质量门槛；这也不构成仪器或实验验证。

信号水平、仪器分辨率和光谱覆盖范围的局部可辨识性扫描见
[`reports/m8_ar_i_m1_signal_resolution_coverage_map_v0.1.0/INSPECTION.md`](./reports/m8_ar_i_m1_signal_resolution_coverage_map_v0.1.0/INSPECTION.md)。
112 个假设网格点均为局部满秩，但只有 44 个满足固定激发温度不确定度判据，说明“满秩”
并不等同于“测得准”。在参考切片中，较宽 ILSF 对激发温度影响较小，却使本征宽度的不确定度
显著增大；缩短谱段也会提高达到激发温度判据所需的信号水平。该结果采用固定像素间距、平坦
响应和 Asimov 期望计数，只能用于后续仿真与设备需求分析，不能当作真实光谱仪指标。

逐像素探测器掩膜的存储与消费回放见
[`reports/m8_ar_i_m1_mask_storage_contract_v0.1.0/INSPECTION.md`](./reports/m8_ar_i_m1_mask_storage_contract_v0.1.0/INSPECTION.md)。
新版 128 样本数据集中三类掩膜均完整可用；计数反演的 128 条记录全部使用存储掩膜，且与
相同计数的旧格式回放逐字段一致。该检查验证的是数据与软件契约，不是实验或仪器标定。

真实数据接收协议 `EXP-AR-v1.0.0` 见
[`docs/experimental_data_intake.md`](./docs/experimental_data_intake.md)。接收器会只读检查每个
光谱、暗场和标定 CSV 的路径、来源版本、访问日期、权利状态、单位、结构与 SHA-256，并把
每个失败文件保留在审计报告中。机器通过只表示 `ready_for_human_review`；未完成人工审核时
不会进入实验反演，也不会把通用仪器参数冒充标定值。

机器接收报告之后可用只读 observation adapter 检查下游数组接口。它默认只接受人工批准的
intake，逐测量保留 `loaded`/`blocked` 状态，并检查文件哈希、波长介质、探测器掩膜、像素
对齐和校准覆盖；不会自动暗扣、拟合、插值、平滑或执行反演。显式开发模式可以读取机器通过
但待审的数据，不过始终标记为不可用于科学结论。

实验预处理层已预留 `CountVarianceProvider` 插件协议。默认策略只做明确匹配的一一暗场减除，
保留负计数及其掩膜，并记录关闭暗扣的消融路径；没有经过来源审查的增益和读出噪声时，方差
状态保持 `unavailable`，不会生成任意权重或宣称已可进行加权反演。

实验 instrument context 编译器把已预处理观测与独立、来源哈希绑定的探测器电子学快照接到
现有通用光谱仪 forward model。像素边界生成方法显式版本化，ILSF/响应不允许物理外推；若已
执行暗扣，正演中的暗电流会关闭以避免重复计算。波长、响应和绝对转换不确定度会保留，但
完整不确定度传播仍明确标为未实现。

实验预测可通过 `build_experimental_likelihood_context` 与上述观测、预处理和仪器身份严格
绑定，再由 `compare_experimental_prediction` 生成完整像素轴及有效像素轴的计数残差。无效
预测和协方差提供器错误会保留为显式阻断状态。只有实验计数方差与经审核的完整标定协方差
提供器同时存在时，才计算相关高斯似然；当前仓库不会用合成探测器权重或零标定误差替代它们。

M1 与 M2 本征谱可统一交给 `predict_calibrated_detector_counts`，得到与实验预处理约定一致的
完整像素确定性计数。接口禁止源网格超出 ILSF/响应标定域；对于已暗扣数据，样品和暗场分别
经过饱和、非线性和 ADC 量化后再相减。源数组、预处理、标定、仪器编译和电子学身份均随
预测保留，随机探测器噪声与宇宙射线在似然正演中明确关闭。

`build_experimental_m1_forward_context` 与 `make_experimental_m1_log_evaluator` 已将具名正值
参数（激发温度、上能级柱密度、本征高斯宽度）接入这条标定预测链。每次评估保留原子快照、
谱线选择的实际文件哈希和显式失败状态；provisional 物理输入不会被视为实验审批。该接口
只生成数值预测/比较，不执行实验参数拟合，也不把激发温度称为电子温度。

`build_experimental_m2_forward_context` 与 `make_experimental_m2_log_evaluator` 进一步把
`E/N`、电子密度、总氩密度、视线长度和本征高斯宽度接入已有的 reduced-CR→本征谱→标定像素
链。拓扑、速率、谱线选择和可选的 4s 弛豫输入逐次核验文件哈希；具名过程开关与消融、CR
失败及比较失败均保留。该接口只表示软件正演可运行，未执行 M2 参数拟合或 G2 实验验证；
未提供完整计数方差与经批准的校准协方差时，加权似然仍阻塞。

`ExperimentalForwardTrialRecorder` 与 `run_experimental_forward_trials` 可按序记录 M1/M2
参数试算，保留完整正演结果、阻塞原因和预料外异常；汇总分别统计原始像素比较与加权似然。
记录器本身只在内存中工作，不返回最优参数，也不宣称科学审批通过。
`write_experimental_forward_trial_artifact` 可把全部试算（含失败和非有限输入）写成不覆盖的
JSON/哈希清单，`experiment validate-forward-trials` 只核对身份、顺序、计数及像素记录完整性。
`ExperimentalWeightedObjectiveAdapter` 补齐了试算到目标值的安全接口：默认即使已有加权
似然也阻止标量访问；只有显式 `software_debug_only=True` 且真实计数方差、经审核的完整标定
协方差都齐备时，才将其作为软件调试用负对数似然返回。每次调用仍写入试算记录；阻塞试算
抛具名错误，不用任意惩罚值代替。当前没有实验科学授权阶段门的通过结论，也没有真实实验
优化或参数估计。

通用 OES 标定采集合同与空白工作簿检查见
[`reports/m12_generic_oes_calibration_acquisition_v0.1.0.inspection.md`](./reports/m12_generic_oes_calibration_acquisition_v0.1.0.inspection.md)。
五类机器数据表直接采用 `EXP-AR-v1.0.0` 的 SI 表头，17 个采集/来源字段保持 `missing`，
7 项人工验收保持 `pending`。工作簿只用于采集与录入；其中没有波长、ILSF、响应、暗场或
探测器掩膜实测值，也没有预设校准通过阈值。

M2/G2 前置条件审计见
[`reports/m9_ar_i_m2_g2_readiness_v0.1.0/INSPECTION.md`](./reports/m9_ar_i_m2_g2_readiness_v0.1.0/INSPECTION.md)。
当前 10 项要求中 1 项满足、9 项阻塞、0 项损坏，科学决策保持 `not_evaluated`。即使未来
全部输入就绪，该命令也只会返回 `ready_for_evaluation`，不会自动宣称 reduced-CR 模型通过
实验验证；趋势指标、阈值、过程消融和失败动作必须先由人工冻结。

M2 物理输入待审包见
[`reports/m9_ar_i_m2_physical_input_review_v0.1.0/INSPECTION.md`](./reports/m9_ar_i_m2_physical_input_review_v0.1.0/INSPECTION.md)。
机器已把精确输入哈希、12 条跃迁、15 个拓扑状态、8 个过程开关和 14 个基态激发映射汇总
到同一不可变产物，但状态仍为 `pending_human_review`。人工结论必须另建文件并绑定包的内容
哈希；当前没有批准文件，也没有把这一步描述为速率、标定或实验验证。

研究与编程路线见
[`ArSpecTwin_Codex编程实施规划.md`](./docs/history/ArSpecTwin_Codex编程实施规划.md)。
完整 CPU 联合扰动现可对照局部雅可比与单参数有限扰动相加的谱形预测，区分局部曲率与参数交互；见
[`中文说明`](./docs/m1_joint_shape_linearity.zh.md) / [`English guide`](./docs/m1_joint_shape_linearity.en.md)。
同一联合场景还可审计反演快速计数后端相对完整 CPU 的数值一致性；见
[`中文说明`](./docs/m1_joint_backend_audit.zh.md) / [`English guide`](./docs/m1_joint_backend_audit.en.md)。
无噪声配对反演进一步量化这种后端差异在三个 M1 参数上的投影；见
[`中文说明`](./docs/m1_joint_recovery_bias.zh.md) / [`English guide`](./docs/m1_joint_recovery_bias.en.md)。
可开关的探测器计数空间平滑背景模板现支持“关闭／建模／忽略”三臂反演消融；见
[`中文说明`](./docs/m1_background_ablation.zh.md) / [`English guide`](./docs/m1_background_ablation.en.md)。
平滑源端谱辐亮度假设现可经过完整光谱仪正演，并与计数空间模板作逐像素对照；见
[`中文说明`](./docs/m1_source_continuum.zh.md) / [`English guide`](./docs/m1_source_continuum.en.md)。
源端背景现在也可进入配对反演，以相同像素、权重和起点比较“建模／忽略”两种拟合路径；见
[`中文说明`](./docs/m1_source_background_recovery.zh.md) / [`English guide`](./docs/m1_source_background_recovery.en.md)。
配对噪声试验现支持无噪声、仅散粒及散粒加读出三档，并逐样本保留触边/失败状态；见
[`中文说明`](./docs/m1_source_background_noise.zh.md) / [`English guide`](./docs/m1_source_background_noise.en.md)。
源端背景含噪反演现可只改变曝光时间并汇总内点、触边与饱和状态；见
[`中文说明`](./docs/m1_source_background_exposure_sweep.zh.md) / [`English guide`](./docs/m1_source_background_exposure_sweep.en.md)。
固定像素网格下的 ILSF 宽度扫描现会重新计算完整 CPU 正演、源端背景与配对噪声反演，并同时筛选内点与线宽准确性；见
[`中文说明`](./docs/m1_resolution_comparison.zh.md) / [`English guide`](./docs/m1_resolution_comparison.en.md)。
M1 模拟现可逐线分解到像素，并标出假设激发温度扰动的像素响应；方法、状态和本机结果见
[`中文说明`](./docs/m1_line_pixel_transfer.zh.md) / [`English guide`](./docs/m1_line_pixel_transfer.en.md)。
同一逐线矩阵还可扫描假设曝光时间，显示单线信噪门槛与峰值饱和的取舍；见
[`中文说明`](./docs/m1_exposure_tradeoff.zh.md) / [`English guide`](./docs/m1_exposure_tradeoff.en.md)。
完整仪器正演现也可模拟并合成多次确定性曝光，保留饱和掩膜和逐像素权重；见
[`中文说明`](./docs/m1_exposure_fusion.zh.md) / [`English guide`](./docs/m1_exposure_fusion.en.md)。
实验前预览的查看、重建命令与后续真实数据接口见
[`docs/pre_experiment_code_ready.md`](./docs/pre_experiment_code_ready.md)。
选线阶段另可运行 `model audit-m1-lines`，量化独立上能级能量杠杆、同上能级分支冗余以及
选定仪器假设下的近邻线间距；它是选线设计检查，不是激发温度精度或实测分辨率结论。
`model screen-m1-lines` 则在版本化假设配置下，把 provisional 线组与保持相同上能级集合
的“名义强且隔离”替代组作 Fisher 对照；命令保留被拒候选与失败状态，不输出实验赢家。
下一步 `model test-m1-line-robustness` 冻结这两套跃迁 ID，使用完整 CPU 前向链路在
零扰动、相对响应 ±10% 和 ILSF FWHM ±20% 的**假设**倾斜下重新计算 Fisher 对照。
可在本地已导入的原子快照上运行：

```powershell
.venv\Scripts\arspec model test-m1-line-robustness configs\identifiability\ar_i_m1_line_set_candidate_screen_v0.1.0.yaml configs\identifiability\ar_i_m1_instrument_robustness_v0.1.0.yaml path\to\atomic_snapshot.yaml configs\models\ar_i_m0_line_selection_v0.1.0.yaml configs\instruments\generic_silicon_oes_v1.yaml
```

这项计算不是标定误差导致的参数偏差研究，更不能作为谱线实验冻结或激发温度精度声明。
若要检查“生成谱图的仪器模型与拟合模型不一致”，可在同一批冻结谱线上运行
`model test-m1-calibration-bias`：扰动后的**模拟**模型产生期望计数，名义模型作加权拟合，
输出参数对数偏差、逐线组加权残差及失败状态。命令仍不接收实测标定，也不批准实验反演：

```powershell
.venv\Scripts\arspec model test-m1-calibration-bias configs\identifiability\ar_i_m1_line_set_candidate_screen_v0.1.0.yaml configs\identifiability\ar_i_m1_instrument_robustness_v0.1.0.yaml configs\identifiability\ar_i_m1_wrong_instrument_bias_v0.1.0.yaml path\to\atomic_snapshot.yaml configs\models\ar_i_m0_line_selection_v0.1.0.yaml configs\instruments\generic_silicon_oes_v1.yaml
```

在决定是否将仪器斜率加入联合反演前，`model audit-m1-instrument-nuisance` 可对两套冻结
谱线作无标定先验的本地 Fisher 检查：在同一像素掩码下分别关闭/打开响应和 ILSF 斜率，
输出数值秩、激发温度不确定度放大倍数和参数相关性。它不执行实验联合拟合：

```powershell
.venv\Scripts\arspec model audit-m1-instrument-nuisance configs\identifiability\ar_i_m1_line_set_candidate_screen_v0.1.0.yaml configs\identifiability\ar_i_m1_instrument_robustness_v0.1.0.yaml configs\identifiability\ar_i_m1_instrument_nuisance_fisher_v0.1.0.yaml path\to\atomic_snapshot.yaml configs\models\ar_i_m0_line_selection_v0.1.0.yaml configs\instruments\generic_silicon_oes_v1.yaml
```

真实标定资料到来时，`experiment inspect-covariance-snapshot` 可只读校验外部**完整**
count² 协方差快照的来源、人工评审、文件哈希、像素轴和正半定性，并接入已有实验似然接口。
它只绑定一组参考预测，不支持任意参数扫描；文件要求见
[`docs/experimental_calibration_covariance_snapshot.md`](./docs/experimental_calibration_covariance_snapshot.md)。

## 数据原则

重建后的 M1 正演—试筛—线宽来源链及中英索引见
[`中文说明`](./docs/m1_pipeline_index.zh.md) / [`English guide`](./docs/m1_pipeline_index.en.md)。
三档假设 ILSF 宽度的逐像素模拟谱形差异见
[`中文说明`](./docs/m1_ilsf_pixel_contrast.zh.md) / [`English guide`](./docs/m1_ilsf_pixel_contrast.en.md)。
相同三档宽度的可重放含噪曝光组与无噪声消融见
[`中文说明`](./docs/m1_ilsf_noisy_ensemble.zh.md) / [`English guide`](./docs/m1_ilsf_noisy_ensemble.en.md)。
使用共同源端背景幅度的 CPU 线宽曝光及代表性拟合见
[`中文说明`](./docs/m1_width_background_exposures.zh.md) / [`English guide`](./docs/m1_width_background_exposures.en.md)。
在同一批曝光上扩展到四个选定重复的线宽拟合状态见
[`中文说明`](./docs/m1_width_background_batch_fit.zh.md) / [`English guide`](./docs/m1_width_background_batch_fit.en.md)。
八次/档拟合的已知模拟真值误差与状态分离报告见
[`中文说明`](./docs/m1_width_batch_diagnostics.zh.md) / [`English guide`](./docs/m1_width_batch_diagnostics.en.md)。
同一批 0.10 nm 含噪曝光上的源背景斜率失配配对消融见
[`中文说明`](./docs/m1_background_shape_mismatch.zh.md) / [`English guide`](./docs/m1_background_shape_mismatch.en.md)。
波长相关仪器响应倾斜的配对消融与 CPU 对照的解析谱线算子见
[`中文说明`](./docs/m1_response_tilt_mismatch.zh.md) / [`English guide`](./docs/m1_response_tilt_mismatch.en.md)。
相同曝光的七档响应倾斜幅度扫描及离散点图见
[`中文说明`](./docs/m1_response_tilt_sweep.zh.md) / [`English guide`](./docs/m1_response_tilt_sweep.en.md)。
响应倾斜与源背景斜率在同一拟合像素上的局部方向及参数补偿比较见
[`中文说明`](./docs/m1_response_background_directions.zh.md) / [`English guide`](./docs/m1_response_background_directions.en.md)。
有限幅度六参数联合拟合、固定形状与无噪声消融见
[`中文说明`](./docs/m1_joint_response_background.zh.md) / [`English guide`](./docs/m1_joint_response_background.en.md)。
同一批谱图增加背景区像素的配对拟合与开关消融见
[`中文说明`](./docs/m1_background_pixels.zh.md) / [`English guide`](./docs/m1_background_pixels.en.md)。
仅约束响应倾斜的模拟高斯先验接口与偏差消融见
[`中文说明`](./docs/m1_response_prior.zh.md) / [`English guide`](./docs/m1_response_prior.en.md)。
可直接打开的中英文离线模拟演示页、三组谱图与完整拟合数据包见
[`中文说明`](./docs/m1_simulation_demo.zh.md) / [`English guide`](./docs/m1_simulation_demo.en.md)。
配置驱动的温度、柱密度、线宽和曝光新工况模拟及噪声/饱和状态输出见
[`中文说明`](./docs/m1_operating_sweep.zh.md) / [`English guide`](./docs/m1_operating_sweep.en.md)。
新工况的六参数批量反演、无先验/弱响应先验配对及饱和像素排除见
[`中文说明`](./docs/m1_operating_recovery.zh.md) / [`English guide`](./docs/m1_operating_recovery.en.md)。
模拟真值标签、有效像素掩码、曝光输入及物理组隔离的学习数据集接口见
[`中文说明`](./docs/m1_learning_dataset.zh.md) / [`English guide`](./docs/m1_learning_dataset.en.md)。

- 不在仓库中附带来源、版本或权利状态不明的数据。
- 原始数据只读，处理结果使用新文件和内容哈希。
- 任何结果都必须绑定软件、物理模型、数据快照和校准版本。

## 许可 / License

MIT，见 [LICENSE](./LICENSE)。仓库内 `docs/` 中引用的第三方数据与图表分别遵循其原始来源的条款。
