# V0.14-B 稳定候选版本验收矩阵

基线 `main @ dd68c31`，任务分支 `codex/v012bcd-v013ab-cr-platform`。本文件记录稳定候选版本的工程、科学与软件质量验收项、实测命令及未运行项；不表示已完成正式发布或授权合并。

## 1. 工程质量

| 验收项 | 目标 | 证据/命令 | 状态 |
|---|---|---|---|
| Ruff 全仓 | 0 错误 | `python -m ruff check .` | 待最终固定提交复跑 |
| mypy strict | 0 错误 | `python -m mypy src backend`（502 文件） | 502 文件通过 |
| 定向回归 | R0/R1/R2/A 测试全部通过 | `pytest tests/test_v012b_scientific_contract.py tests/test_v012c_joint_diagnosis.py tests/test_v012d_validation_performance.py tests/test_v013a_coupled_cr_workbench.py tests/test_v013b_research_preparation.py tests/test_v014a_research_workflow.py -q` | 待最终复跑 |
| 全量适用回归 | 过滤后全量通过 | `python -m arspectwin.verify` / CI 等效 marker 过滤 | 待最终固定提交运行并记录 passed/skipped/deselected |
| Python 3.12/3.13 CI | 远端常规 CI 全绿 | GitHub Actions PR #45 `quality (3.12)` / `quality (3.13)` / `frontend` | 运行中/待确认 |
| 完整适用 full CI | 未过滤全量执行并记录 | `workflow_dispatch` full 任务 | 待最终固定提交触发并记录 |
| Windows 并发/归档压力 | 关键拒绝与并发行通过 | 平台 HTTP/归档集成回归 | 待最终复跑 |
| 架构守卫 | 19 项 failed: 0 | `python -m scripts.check_architecture_compliance` | 19 项 0 失败 |
| OpenAPI/TypeScript | 一致 | `python scripts/generate_openapi_types.py --check` | 无契约模式变更；待最终复跑 |
| 前端 | lint/unit/build/E2E | `npm run lint`, `npm test`, `npm run build`, Playwright E2E | 待最终复跑/远端 frontend |
| 教材与公式 | 检查通过 | `python docs/textbook/verify_textbook.py` | 待最终复跑 |

## 2. 科学质量

| 验收项 | 证据 | 状态 |
|---|---|---|
| 数学解析基准 | `tests/test_v012d_validation_performance.py` 两能级/三能级级联/开闭边界/守恒 | 定向通过 |
| 独立数值对照 | 同上独立参考计算 | 定向通过 |
| 单位、坐标、适用域 | `research_preparation.py` 观测/响应/ILSF 独立网格、介质、扩展单位与覆盖阻塞 | 定向通过 |
| 理论/观测严格区分 | `compare_theory_with_prepared_spectrum` 同介质同网格；工作流记录理论来源标签 | 定向通过 |
| 边界、失败、拒诊 | 缺失标定/授权、覆盖不足、介质不一致、网格不匹配、ID 改名重复、失配拒诊、归档篡改 | 定向通过 |
| 容差未降低 | 未修改科学阈值、物理公式、默认假设或验证门禁 | 静态核对 |
| 可验证与重放 | 工作台归档重放、联合诊断归档读写、工作流归档；反演归档严格 JSON 兼容 | 定向通过 |
| 证据边界 | E3 合成/接口与 E0 实验接口；`experimental_validation=false`；未替代 E4–E6 | 代码/测试断言 |

## 3. 软件质量与边界

- 安装/环境恢复：沿用项目 `.venv` Python 3.13.17 与既有 `pyproject.toml`，未新增依赖；本机无 Python 3.12，由远端 CI 覆盖。
- 文档与实际架构一致：更新 `docs/ARCHITECTURE.md`、V0.13-R1/R2、V0.14-A 文档及任务记录。
- 数据与运行文件隔离：工作流只读原始文件；归档写入独立目录，拒绝覆盖；不复制受限原始数据。
- 无平行权威计算体系：单一能力注册表、单一工作台服务、复用既有求解器/可辨识性/不确定度契约；合成三能级双谱线仅为测试预设。
- 冻结/阻塞状态不变：层 D `BLOCKED`、`m2_eedf` `unreviewed`、`AR_COUPLED_CR_READINESS=blocked`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED`；`contract_v2.py` blob 保持 `7a450905fba892d1a7f920458a69256384c46160`。
- 独立只读审查：最终固定提交后由全新只读会话复审；Critical/Required 未闭环前不得合并；未经负责人批准不正式发布。

## 4. 已知未运行/限制

- 真实实验 E4–E6 未执行；受限数据未下载/导入。
- ADR-0030 求解器扩展未获批，未修改权威求解器；客户端取消语义为取消等待而非终止后端计算。
- 通用耦合 CR 尚未升级为 `ScientificModelSpec` 生产预设，保持合成测试预设范围。
- 本文件随最终验证更新；固定提交后以实际 CI 与本地命令输出为准。
