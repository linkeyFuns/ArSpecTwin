# 第 10 章｜软件架构扩展与二次开发指南

> [← 上一章：可追溯性、防静默错误与实验门禁](./ch09_provenance_and_gates.md) · [返回总目录](./README.md) · [附录 A：核心物理公式与 SI 单位速查表 →](./appendix_a_formulas_and_units.md)

![F2 软件架构](../assets/project_overview_16x9_20261206/figures/f2_software_architecture_zh.png)

## 10.1 真实代码分层与依赖边界

如 F2 所示，ArSpecTwin 是一个“**小计算核 + 完整验证与离线工作台脚手架**”的单体仓库（详见 [docs/ARCHITECTURE.md](../ARCHITECTURE.md)）：

- **干净叶子层**：`src/arspectwin/atomic/`（L0）与 `src/arspectwin/spectra/`（L2/L3）仅依赖 `schemas`，不反向引用高层流程，是新增物理算子最干净的落脚点。
- **科研流水线层**：`kinetics`、`instrument`、`experiment`、`infer`、`identifiability`、`learn`、`simulate`、`datasets`、`platform` 在单文件 import 级无环（包级因历史演进存在强连通），改动物理算子时只需聚焦少数核心计算文件，避免随意重排既有清单与报告格式。
- **单向门禁层**：`gates` 与 `review` 仅向下依赖，无反向引用。
- **全栈薄适配层**：
  - `backend/`（FastAPI）：原样委托 `src/arspectwin`，**不重算科学量**；所有页面与运行端点声明严格 Pydantic `response_model`；`mypy strict` 覆盖 `src` 与 `backend`（禁止整包关闭 `warn_return_any`）。
  - `frontend/`（React 19 + TypeScript + Vite + Tailwind）：完全离线构建、禁止 CDN；**不对后端已给数组做二次科学聚合**（需要新聚合量时由后端计算并纳入产物校验）。
  - `workflows/`：31 个 `serve_*.py` 遗留门户由 `backend/portal_manager.py` 通过白名单无 shell 启动并经 loopback CSP iframe 嵌入；门户参数拒绝 `-` 开头与负整数，URL 就绪须同时满足“端口可连接 + 子进程存活”。

## 10.2 新增物理模型的“四件套”准入清单

若要将项目扩展至层次 4（如 Ar II 离子线、电离平衡、压致/斯塔克展宽、连续谱或自吸收 $\tau$ 推导），每次物理扩展必须同时交付四项内容：

1. **物理规范声明**：在 [docs/PHYSICS_MODELS.md](../PHYSICS_MODELS.md) 中明确写明公式来源、SI 单位、适用条件、近似假设与显式边界（不得改写已通过验证的既有公式或放宽数值容差）。
2. **数据来源与哈希清单**：新增任何原子能级、跃迁或截面文件均须在 `data/manifests/*.yaml` 登记来源、版本、许可与 SHA-256；未经人工兼容性审查的候选外部数据保持隔离，不得直接并入默认主链。
3. **独立数值验证测试**：新增 `tests/test_<module>.py`，覆盖正常路径、拒绝路径（非法输入/缺数据/哈希失配）、守恒律（如积分守恒、详细平衡、矩阵列守恒）与独立重建核验；依赖本地未入库数据的用例须正确标注 `@pytest.mark.local_raw_data` / `local_processed_data` / `local_reports`，保证 Linux CI 无本地数据时可干净过滤。
4. **文档与留痕同步**：在 `tasks/todo.md` 记录实际修改文件、真实测试命令与输出、对科学计算的影响与未闭合项。

## 10.3 质量门禁、测试口径与协作流程

### 日常一键全栈质量门（`arspec-verify`）

```powershell
.venv\Scripts\python.exe -m arspectwin.verify
# 或：.\Verify-ArSpecTwin-Fullstack.cmd
```

依次执行：`ruff check .` → `mypy src backend`（strict）→ `pytest tests/test_backend_*.py -q` → `frontend/` `npm run lint`（oxlint，保持 0 error / 0 warning）→ `npm run build`（`tsc -b && vite build`）。

### CI 等价全量测试与跨机差异

```powershell
# Windows 若宿主机存在本地 HTTP 代理，运行前先清空代理环境变量避免拦截 127.0.0.1 回环测试
$env:HTTP_PROXY=""; $env:HTTPS_PROXY=""; $env:NO_PROXY="127.0.0.1,localhost"
.venv\Scripts\python.exe -m pytest -q -m "not local_reports and not local_raw_data and not local_processed_data and not requires_pwsh and not requires_prepared_venv"
```

- **不要改动 `pyproject.toml` 中的 `--basetemp=../pytest-tmp-arspectwin`**，且日常命令必须在仓库根目录执行；
- **严格区分测试口径**：CI 过滤全量绿 ≠ 依赖本地历史 `reports/` 的未过滤全库绿，汇报时须贴出真实命令与准确计数；
- **Git 协作规范**：从 `main` 切 `feat/<主题>`、`fix/<主题>`、`docs/<主题>` 或 `refactor/<主题>` 分支开发，通过 PR 合并，不直接向 `main` 强推（详见 [CONTRIBUTING.md](../../CONTRIBUTING.md) 与 [AGENTS.md](../../AGENTS.md)）。

---

> [← 上一章：可追溯性、防静默错误与实验门禁](./ch09_provenance_and_gates.md) · [返回总目录](./README.md) · [附录 A：核心物理公式与 SI 单位速查表 →](./appendix_a_formulas_and_units.md)
