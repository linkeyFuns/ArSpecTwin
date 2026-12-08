# ArSpecTwin 实践指南：低温氩等离子体发射光谱的可追溯建模、反演与软件工程

> [快速首页](../../README.md) · [项目说明书（速览版）](../MANUAL.zh.md) · [物理模型](../PHYSICS_MODELS.md) · [软件架构](../ARCHITECTURE.md) · [文档总索引](../README.md)
>
> 本指南在 [docs/MANUAL.zh.md](../MANUAL.zh.md) 的基础上进一步展开，面向**等离子体光谱研究者、诊断工程师与科研软件开发者**，系统阐述 ArSpecTwin 背后的物理建模、仪器数字孪生、参数反演与可辨识性分析、日常操作参考以及可追溯科研软件工程实践。
>
> **事实来源与科学边界**：本指南严格以仓库当前代码与 [docs/PHYSICS_MODELS.md](../PHYSICS_MODELS.md) 为事实源，不替代原始规范文档；文中涉及的所有公开库模型与通用仪器配置均属于受控模拟假设（`simulation_assumption_only`），不构成真实光谱仪标定或实测验证。

---

## 全书目录

### 第一篇｜物理基础与光谱正演

| 章节 | 标题 | 核心内容 |
|---|---|---|
| **第 1 章** | [低温氩 OES 诊断与数字孪生导论](./ch01_introduction.md) | 发射光谱诊断的三重耦合问题、可追溯数字孪生的设计动机、模拟与实测隔离原则（配图 F1、F6） |
| **第 2 章** | [原子数据、SI 单位与谱坐标契约](./ch02_atomic_data_and_coordinates.md) | NIST ASD 能级/跃迁表示、SI 单位制、真空/空气色散（Peck–Reeder）、能量与光子辐亮度 Jacobian 变换、SHA-256 清单绑定 |
| **第 3 章** | [三条物理正演链与均匀平板传输原语](./ch03_forward_physics_chains.md) | M1 窄波段玻尔兹曼（12 线）、宽波段 Ar I（332 线，截断配分函数 + 热多普勒 + 自适应网格）、M2 15 态 139 过程约化 CR、L3 显式 $\tau$ 传输原语（配图 F3） |

### 第二篇｜仪器数字孪生、反演与可辨识性

| 章节 | 标题 | 核心内容 |
|---|---|---|
| **第 4 章** | [通用光谱仪数字孪生模型](./ch04_instrument_digital_twin.md) | 相对响应 $R(\lambda)$ 、Gaussian/Voigt ILSF 卷积、像素分箱积分 $\mu_p$ 、曝光/暗计数/散粒与读出噪声/ADC 饱和、分层产物契约 |
| **第 5 章** | [计数域有界反演与机制归账](./ch05_inversion_and_accounting.md) | 有效拟合掩膜、逐像素方差权重、有界 WLS / 多起点优化、固定线宽消融、有符号残差与 M2 750/811 nm 窗口/供体归账（配图 F4） |
| **第 6 章** | [Fisher 信息矩阵与实验设计](./ch06_fisher_and_design.md) | 局部 Jacobian 与 $F = J^{\mathrm{T}} \Sigma^{-1} J$ 、数值秩与条件数 $\kappa(F)$ 、Cramér–Rao 下界 $\sigma[\ln T_{\mathrm{exc}}]$ 、参数相关性与补偿耦合方向 |

### 第三篇｜工作台操作与自动化参考

| 章节 | 标题 | 核心内容 |
|---|---|---|
| **第 7 章** | [离线全栈工作台功能参考](./ch07_workbench_reference.md) | 工作台四分组功能清单、公开库模拟器核心参数与输出产物、只读历史诊断页、`EXP-AR` 接口面板与遗留门户托管 |
| **第 8 章** | [CLI 与 Python API 自动化指南](./ch08_cli_and_python_api.md) | `arspec` 常用命令分组与典型调用模式、在 Python 中直接调用核心正演/仪器/反演 API 的最小可复现范式 |

### 第四篇｜可追溯科研软件工程与二次开发

| 章节 | 标题 | 核心内容 |
|---|---|---|
| **第 9 章** | [可追溯性、防静默错误与实验门禁](./ch09_provenance_and_gates.md) | 三道防静默错误闸门（SHA-256 与 `* -text`、`/validate` 篡改拒绝、`blocked / 409` 零伪造）、`EXP-AR` 六类 SI 标定表与人机分离审批（配图 F5） |
| **第 10 章** | [软件架构扩展与二次开发指南](./ch10_architecture_and_extension.md) | 分层架构与薄适配硬约束（配图 F2）、新增物理模型四件套、前后端扩展红线、`arspec-verify` 质量门禁与 CI 隔离口径 |

### 附录

| 附录 | 标题 | 核心内容 |
|---|---|---|
| **附录 A** | [核心物理公式、SI 单位与符号速查表](./appendix_a_formulas_and_units.md) | 全书物理方程、量纲、适用条件与核心模块路径对照 |
| **附录 B** | [状态码排错手册与中英术语表](./appendix_b_troubleshooting_and_glossary.md) | REST HTTP 状态码排查、常见运行问题处理与双语术语对照 |

---

## 推荐阅读路径

- **物理与诊断研究者**：第 1–6 章 → 附录 A
- **日常使用工作台与脚本**：第 1 章 → 第 7–8 章 → 附录 B
- **参与代码开发与模型扩展**：第 2 章 → 第 9–10 章 → [AGENTS.md](../../AGENTS.md)
