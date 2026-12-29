# ADR-0032: 历史脚本、遗留 Web 入口生命周期与退役门禁

- 状态：Accepted（2026-12-29，R3.2 架构整理阶段）
- 适用范围：`scripts/`、`workflows/`（含 31 个 `serve*.py`）、根目录启动脚本与 `pyproject.toml` `data-files`

## 背景

仓库 `scripts/`（241 个直属文件）与 `workflows/`（223 个直属文件，含 31 个 `serve*.py`）沉淀了大量历史阶段研究脚本与兼容门户。此外 `pyproject.toml` 的 `[tool.setuptools.data-files]` 仍直接引用 `workflows/planned_exposure_jobs.py` 与 `workflows/serve_exposure_browser.py`，且 `tests/test_local_code_wheel.py` 强校验这些打包条目。未经盘点与授权直接删除会破坏科研复现或现有测试。

## 决定

1. **四类资产分类体系**：所有脚本与工作流统一登记至 `docs/R3_2_REPOSITORY_INVENTORY.json`，按以下类别治理：
   - **Active**：正式维护代码、核心守卫、当前主线入口与打包依赖。
   - **Research**：论文图表、历史计算案例、基准复算与实验研究脚本。
   - **Legacy**：历史兼容入口及旧协议门户（如 `serve_exposure_browser.py` 等）。
   - **Retirement Candidate**：已被现代工作台替代且无运行时依赖，等待负责人逐项审批退役的候选条目。
2. **禁止隐式删除**：不得仅依据文件名、修改时间或缺少静态 import 就删除历史脚本或遗留入口。
3. **退役前置门禁**：任何 `Retirement Candidate` 或 `[tool.setuptools.data-files]` 中的遗留条目永久移除前，须同时满足：
   - 确认无 `tests/`、`pyproject.toml`、`docs/v09_compatibility_registry.json` 或主线文档引用；
   - 确认不承担已发表/冻结报告的哈希绑定复现职责；
   - 获得项目负责人明确书面批准。
4. **R3.2 阶段执行边界**：R3.2 仅完成分类盘点、生命周期规范固化与退役候选建账，不删除任何 `workflows/serve*.py` 或 `data-files` 绑定文件。

## 验证

- `docs/R3_2_REPOSITORY_INVENTORY.json` 体积控制在 1 MB 以内并随仓库跟踪。
- `tests/test_local_code_wheel.py` 保持通过。
