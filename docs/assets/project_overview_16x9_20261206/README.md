# ArSpecTwin 16:9 项目可视化说明图集

本目录收纳面向汇报、PPT、论文补充材料与软件说明的 **16:9 双语（中文 / 英文）核心图集**，共 6 组 12 张图。图内仅保留长期稳定的架构、物理模型、方法论与数据契约信息，不嵌入日期、临时阶段计数或过程快照；本套图集**不覆盖或替换** `docs/assets/` 下的历史图与 2026-10-30 论文双栏 150 mm 规范图。

## 规格与排印依据

- **样式基线**：基于 [科研图稿规范 v2](../../scientific_figure_style_20261030.zh.md) 与 [profile.json](../academic_figure_style_20261030/profile.json) 的 16:9 演示适配版 [profile_16x9.json](./profile_16x9.json)。
- **尺寸与输出**：画布 `338.67 mm × 190.5 mm`（`960 pt × 540 pt`，精确 16:9）；每张图同时交付 **可编辑文字 SVG**（文字未转轮廓）、**PDF** 与 **1920×1080 PNG**。
- **语义排印**：量符号斜体、单位/数字/Ar I/描述下标正体、运行索引斜体、上下标严格按主字 70% 缩小并定位；白底 `#FFFFFF`，主路径科研蓝 `#275D7F`，次级/边界科研橙 `#A75425` 配虚线，无彩色大标题条、阴影或渐变。

## 图集清单与图注

| 编号 | 中文版（1920×1080 PNG / SVG / PDF） | 英文版（1920×1080 PNG / SVG / PDF） | 核心说明 |
|---|---|---|---|
| **F1** | [中文 PNG](./figures/f1_system_overview_zh.png) · [SVG](./figures/f1_system_overview_zh.svg) · [PDF](./figures/f1_system_overview_zh.pdf) | [English PNG](./figures/f1_system_overview_en.png) · [SVG](./figures/f1_system_overview_en.svg) · [PDF](./figures/f1_system_overview_en.pdf) | 项目定位与三域能力全景：可追溯数据输入 → 核心正演/反演/证据引擎 → 离线全栈工作台与实验隔离原则。 |
| **F2** | [中文 PNG](./figures/f2_software_architecture_zh.png) · [SVG](./figures/f2_software_architecture_zh.svg) · [PDF](./figures/f2_software_architecture_zh.pdf) | [English PNG](./figures/f2_software_architecture_en.png) · [SVG](./figures/f2_software_architecture_en.svg) · [PDF](./figures/f2_software_architecture_en.pdf) | 软件分层架构与模块边界：清晰呈现核心计算库（L0–L6 + 单向门禁）与 `backend/`、`frontend/`、`workflows/` 薄适配解耦约束。 |
| **F3** | [中文 PNG](./figures/f3_forward_physics_chains_zh.png) · [SVG](./figures/f3_forward_physics_chains_zh.svg) · [PDF](./figures/f3_forward_physics_chains_zh.pdf) | [English PNG](./figures/f3_forward_physics_chains_en.png) · [SVG](./figures/f3_forward_physics_chains_en.svg) · [PDF](./figures/f3_forward_physics_chains_en.pdf) | 物理正演多路径与通用光谱仪数字孪生：M1 窄波段、宽波段中性 Ar I 与 M2 约化 CR 三条正演路径汇聚至显式传输原语与探测器模型。 |
| **F4** | [中文 PNG](./figures/f4_inversion_identifiability_zh.png) · [SVG](./figures/f4_inversion_identifiability_zh.svg) · [PDF](./figures/f4_inversion_identifiability_zh.pdf) | [English PNG](./figures/f4_inversion_identifiability_en.png) · [SVG](./figures/f4_inversion_identifiability_en.svg) · [PDF](./figures/f4_inversion_identifiability_en.pdf) | 含噪参数反演与可辨识性诊断闭环：计数域有界 WLS / 多起点优化、有效拟合掩膜、残差与供体归账、Fisher 信息矩阵及实验设计反馈。 |
| **F5** | [中文 PNG](./figures/f5_provenance_experiment_gate_zh.png) · [SVG](./figures/f5_provenance_experiment_gate_zh.svg) · [PDF](./figures/f5_provenance_experiment_gate_zh.pdf) | [English PNG](./figures/f5_provenance_experiment_gate_en.png) · [SVG](./figures/f5_provenance_experiment_gate_en.svg) · [PDF](./figures/f5_provenance_experiment_gate_en.pdf) | 可追溯性、数据契约与实验隔离门禁：三道防静默错误闸门（SHA-256 与 `* -text` 行尾保护、`/validate` 篡改拒绝、`blocked / 409` 零伪造）与 `EXP-AR` 只读隔离区。 |
| **F6** | [中文 PNG](./figures/f6_modeling_hierarchy_zh.png) · [SVG](./figures/f6_modeling_hierarchy_zh.svg) · [PDF](./figures/f6_modeling_hierarchy_zh.pdf) | [English PNG](./figures/f6_modeling_hierarchy_en.png) · [SVG](./figures/f6_modeling_hierarchy_en.svg) · [PDF](./figures/f6_modeling_hierarchy_en.pdf) | 多层次物理建模体系与方法论边界：由简到繁的五层光谱物理与实验闭环体系，以及跨层统一的科研工程原则与适用边界。 |

## 重绘命令

需在项目根目录使用 `.venv` 并确保本机已安装 Inkscape：

```powershell
.venv\Scripts\python.exe docs\assets\project_overview_16x9_20261206\build_figures.py
```

仅重绘单张图（例如 `f6`）：

```powershell
.venv\Scripts\python.exe docs\assets\project_overview_16x9_20261206\build_figures.py --only f6
```
