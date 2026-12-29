# 启动入口索引

仓库根目录仅保留 **4 个当前主线人工入口**；其余 18 个早期历史阶段入口已归档至 [`scripts/legacy/`](../scripts/legacy/README.md)（脚本内部已修正仓库根定位，可直接以 `.\scripts\legacy\Start-ArSpecTwin-<名称>.ps1` 运行）。

一句话规则：**先 `-CheckOnly`（若支持）看启动计划，再真启动**；任何入口都不下载、不改策略、不自动重跑科学任务。

## 1. 当前主线入口（位于仓库根目录，推荐）

| 脚本 | 目标 | 默认端口 | 环境 |
|---|---|---|---|
| `Start-ArSpecTwin-Fullstack.ps1` | `arspectwin.web`：单端口托管 React 工作台 + API，默认仅校验完整 `frontend/dist`（`index.html` + `assets/`），显式 `-Setup` / `-Rebuild` 才安装构建 | 8000 | `.venv` |
| `Verify-ArSpecTwin-Fullstack.cmd` / `.ps1` | `arspectwin.verify`：ruff + mypy（`src backend`）+ 后端测试 + 前端 lint/build | — | `.venv` |
| `Start-ArSpecTwin.ps1` | `arspectwin.cli`：CLI 入口包装（子命令见 `arspec --help`） | — | `.venv` |

最小手动等价命令（不经脚本）：

```powershell
.venv\Scripts\python.exe -m arspectwin.web --port 8000
.venv\Scripts\python.exe -m arspectwin.verify
```

## 2. 历史 M1 研究入口（已归档至 `scripts/legacy/`）

| 脚本 | 目标模块 | 端口 | 环境 | 用途 |
|---|---|---|---|---|
| `scripts/legacy/Start-ArSpecTwin-Research.ps1` | `workflows.serve_research_overview` | 随机 | `.venv` | 只读研究总览（六份报告），不重算 |
| `scripts/legacy/Start-ArSpecTwin-Research-Complete.ps1` | `workflows.serve_factorial_overview` | 随机 | `.venv` | 因子比较总览，含完整保存对照 |
| `scripts/legacy/Start-ArSpecTwin-Research-Demo.ps1` | `workflows.serve_m2_pixel_residuals` | 自动 | `.venv-engineering-20261023` | 像素残差与亮度比较页 |
| `scripts/legacy/Start-ArSpecTwin-Predictions.ps1` | `workflows.serve_frozen_predictions` | 8768 | `.venv` | 冻结模型预测浏览 + 单行推理 |
| `scripts/legacy/Start-ArSpecTwin-Scenarios.ps1` | `workflows.serve_scenario_browser` | 随机 | `.venv` | 新的场景会话（启动不执行科学任务） |
| `scripts/legacy/Start-ArSpecTwin-Demo.ps1` | `workflows.serve_demo_hub` | 随机 | `.venv` | 单源只读演示（曝光/恢复） |
| `scripts/legacy/Start-ArSpecTwin-Native-Platform.ps1` | `workflows.serve_native_platform` | 自动 | `.venv` | 版本化 M1 平台 + 保存作业预测 UI |
| `scripts/legacy/Start-ArSpecTwin-Native-Platform-v0.1.1.ps1` | `workflows.serve_native_status_platform` | 自动 | `.venv` | v0.1.1 完成通告叠加层 |
| `scripts/legacy/Start-ArSpecTwin-Recovery-Platform.ps1` | `workflows.serve_recovery_platform` | 自动 | `.venv` | 同源作业的物理恢复 |

## 3. 历史 M2 与归档平台（已归档至 `scripts/legacy/`）

| 脚本 | 目标模块 | 端口 | 环境 | 用途 |
|---|---|---|---|---|
| `scripts/legacy/Start-ArSpecTwin-Platform.ps1` | `workflows.serve_platform` | 自动 | `.venv` | 本地 M1 平台会话（不提交科学作业） |
| `scripts/legacy/Start-ArSpecTwin-M2-Platform.ps1` | `workflows.serve_m2_platform` | 自动 | `.venv-engineering-20261023` | 归档平台 + 显式 M2 模拟作业 |
| `scripts/legacy/Start-ArSpecTwin-M2-Window.ps1` | `workflows.serve_m2_window_platform` | 8780 | `.venv-engineering-20261023` | 700–900 nm 窗口与留出检索（`-WithHoldouts`） |
| `scripts/legacy/Start-ArSpecTwin-M2-Unified.ps1` | `workflows.m2_archive_compatibility` | — | `.venv-engineering-20261023` | 历史 CLI 兼容清单（准备或显式提供） |
| `scripts/legacy/Start-ArSpecTwin-Configured.ps1` | `workflows.serve_m2_configured_integrated` | 自动 | `.venv-engineering-20261023` | 新/旧能力域隔离的配置化正演（`-CheckOnly` 预检） |
| `scripts/legacy/Start-ArSpecTwin-Archive-Platform.ps1` | `workflows.session_archive` | — | `.venv` | 构建/重开参考归档，或提供版本化历史平台 |
| `scripts/legacy/Start-ArSpecTwin-Migrated.ps1` | `workflows.serve_migrated_workspace` | 随机 | `.venv` | 迁移工作区（哈希绑定的只读历史配置） |
| `scripts/legacy/Start-ArSpecTwin-Analysis.ps1` | `workflows.launch_analysis` | — | `.venv` | 一条命令检查/启动只读分析查看器 |
| `scripts/legacy/Run-ArSpecTwin.ps1` | `workflows.run_code_ready` | — | `.venv` | 代码准备入口：默认只读检查，需显式执行 |

## 4. 环境与前置

| 环境 | 何时需要 | 说明 |
|---|---|---|
| `.venv` | 全栈工作台、CLI、多数只读页 | 项目主环境；`arspec-web` 与 `arspec-verify` 都在这里 |
| `.venv-engineering-20261023` | 上表标注的 M2/研究历史入口 | 固定的“工程准备环境”，用于复现历史口径；缺失时脚本会报错并指向对应文档，不会自动安装 |
| 本地科研产物（`reports/`、`data/raw/`、`data/processed/`） | 所有读取保存结果的页面 | 不进版本库；缺失时页面按 `blocked + 409` 处理，不伪造数据 |

## 5. 维护约定

- 新增主线入口放在根目录并登记至本表第 1 节；阶段性/遗留脚本统一放入 `scripts/legacy/`。
- 脚本只做“检查环境 → 组装 argv → 调用模块”，不在脚本里写科学逻辑。
