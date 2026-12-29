# R3.2 架构治理与代码仓库整理报告

- 分支：`chore/r3-2-architecture-consolidation`
- 起始基线：`main @ 1c052d0`（PR #81 已合并）
- 冻结契约：`src/arspectwin/spectra/contract_v2.py` git blob `7a450905fba892d1a7f920458a69256384c46160`
- 软件版本元数据：`0.9.3`（按 Check 14 守卫保持不变）
- 科学红线：默认模型保持 `crv12_306state`，未修改任何物理公式、常数、冻结数据集或 `EXP-AR-v1.0.0` 实验门禁。

## 1. 负责人确认的四项决策

| 决策项 | 结论 | 落实位置 |
| --- | --- | --- |
| 1A 软件许可元数据 | 统一为 MIT（代码与第三方原子数据许可完全分离） | `pyproject.toml`、`README.md`、`docs/provenance/DATA_LICENSES.md` |
| 2 历史文档归档 | R2 之前历史记录逐字节只读迁入 `docs/history/` | `TASKS.md`、`tasks/plan.md`、`tasks/todo.md`、`docs/project_status.zh.md` |
| 3A 数据分层口径 | D0 原始 / D1 标准化 / D2 模型专属 / D3 计算派生，外部验证独立 | [ADR-0031](decisions/ADR-0031-autonomous-cr-kernel-data-layers-and-external-verification.md)、[R4_DATA_PROVENANCE_WORKFLOW.zh.md](R4_DATA_PROVENANCE_WORKFLOW.zh.md) |
| 4A Web 启动分离 | 默认仅检查完整 `frontend/dist`（`index.html` + `assets/`），显式 `--setup`/`--build` 才安装构建 | `src/arspectwin/web.py`、`Start-ArSpecTwin-Fullstack.ps1` |

## 2. 整理范围与阶段划分

- **Phase 0**：冻结基线（CLI 201 命令、OpenAPI SHA-256、导入图、代表性正演数值哈希）、全库分类盘点（[R3_2_REPOSITORY_INVENTORY.json](R3_2_REPOSITORY_INVENTORY.json)）、历史文档分卷归档、ADR-0031/0032。
- **Phase 1**：CLI 模块化（保留 `src/arspectwin/cli.py` 作为薄入口满足历史归档字节校验，子命令拆入 `src/arspectwin/cli_commands/`）、`backend/virtual_lab.py` 外观+子模块拆分、`backend/routers/scene_lab.py` 子域路由拆分。
- **Phase 2**：前端 `workbenchState.ts` 领域拆解、安全消除 4 组模块级循环依赖并收紧 `scripts/audit_package_imports.py` 棘轮。
- **Phase 3**：工程元数据/Ruff `py312`/Web 启动分离整改、`scripts/r4_audit_model_sources.py` 去硬编码改造与全量验收。

> 实测前后对比表、遗留环说明与全量验收结果将在 Phase 1–3 执行完成后补齐。
