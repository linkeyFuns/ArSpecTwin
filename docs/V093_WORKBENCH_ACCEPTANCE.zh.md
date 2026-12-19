# V0.9.3 工作台验收报告

整改基线为 V0.9.2 `0246d5e`，见 [PR #30](https://github.com/linkeyFuns/ArSpecTwin/pull/30)。工作分支为 `codex/v093-workbench-correctness`，软件版本为 `0.9.3`。各阶段状态见 [TASKS.md](../TASKS.md)，固定提交和远端检查见交付 [PR #31](https://github.com/linkeyFuns/ArSpecTwin/pull/31)；该 PR 已以 merge commit `ce43fb7` 合入 `main`（前置 PR #30 → `ce4195a`）。

## 设计、实现与验收对应关系

| 领域 | V0.9.2 实际行为 | V0.9.3 的实现和接口 | 验收证据 |
|---|---|---|---|
| 参数来源 | 数值编辑沿用原标签、审核状态和标定不确定度 | [仪器契约](V08H_INSTRUMENT_CONTRACT.zh.md) 的 `TrackedParameter` 区分活动证据和上一份证据。仪器编辑器更新来源及配置模式，观测请求和归档使用相同的实际配置。 | [仪器来源测试](../frontend/tests/instrumentEvidence.test.ts)、[后端证据与缓存测试](../tests/test_v093_instrument_evidence.py) |
| 计算生命周期 | 扫描、仪器保存和光学推导的部分响应可能落到已修改的表单 | [共享控制器](../frontend/src/hooks/workbenchState.ts) 保存源谱、观测、扫描和光学推导的请求快照，按输入修订和序列检查响应。归档恢复和仪器保存分别守护编辑器更新。 | [前端行为测试](../frontend/tests/workbench.behavior.test.ts)、[浏览器 E2E](../frontend/e2e/workbench.spec.ts) |
| 数值参数与能力范围 | 某些控件采用独立限值，扫描入口未逐点执行同一模型检查 | [参数消费矩阵](../src/arspectwin/simulate/parameter_consumption.py) 与 `ScientificModelSpec` 守护入口。后端 [扫描轴与预检](../backend/virtual_sweep.py) 使用当前模型与数值边界，前端从 OpenAPI 生成数值元数据。 | [科学契约回归](../tests/test_v092_p0_contract_closure.py)、[V0.9.3 边界回归](../tests/test_v093_instrument_evidence.py) |
| 五工作区状态 | 合成诊断页面与工作台分别编排同一请求 | 合成诊断经 [共享诊断入口](../frontend/src/workspaces/analysis/useDiagnosticsStudy.ts) 调用。共享谱线识别阈值由后端计算，沿用阈值的定义。两个无引用旧类型入口已移除，历史公开平铺接口仍按登记期限兼容。 | [诊断 API 回归](../tests/test_backend_diagnostics.py)、[兼容治理](v09_compatibility_registry.json) |
| 结果可复现 | 配置与谱线血缘已归档，编辑器无法恢复科研请求，统一扫描清单漏读定义中的摘要 | [运行读取层](../backend/run_store.py) 读取扫描数据、代码身份。`GET /api/scene-lab/virtual/runs/{run_id}/configuration` 从校验后的归档恢复有效模型、数值设定及观测仪器、噪声配置。扫描工作条件、仪器和记录保存在数据集定义和结果。 | [归档管理回归](../tests/test_v091_run_management.py)、[浏览器归档流](../frontend/e2e/workbench.spec.ts) |

物理源谱沿用 `ScientificModelSpec` 合成，虚拟仪器在观测阶段给源谱施加响应。观测的仪器配置身份与本征和出射谱身份分别记录。已保存的运行使用原归档输入重放，已有摘要依赖原代码和数据版本。过期状态只作用于当前编辑器，历史运行仍可检查。

## 自动化验收

四条浏览器端到端测试使用生产构建、回环地址和临时运行目录，进入五工作区导航，验证模型选择、设参、源谱合成、修改后过期、虚拟仪器观测、原标定失效、双轴扫描、乱序响应、配置保存与恢复、切换工作区和后端错误恢复。另核对加载旧光学配置、Ar II 物理丰度换算及拟合输入变化。测试中的标定记录标明为合成夹具，源谱与观测调用实际后端。

| 检查 | 本地证据 |
|---|---|
| V0.9.2 审计基线 | 20 项 Python 定向测试和 7 项前端行为测试通过 |
| 科学、后端与应用层覆盖率回归 | 固定提交补修后的本地回归 171 通过、0 失败、1 条已有 Starlette 弃用警告，19 项架构守卫以实测覆盖模式通过。旧光学格式补修后，正演、跨入口、归档、科学契约和仪器 API 专项 43 通过。 |
| 独立审查发现的补修 | 归档采样值、缓存数值选项、扫描轴适用域、重标定证据、模板数值设置及保存竞态已增加回归。阶段补修后定向 Python 27 通过、前端 15 通过 |
| 真实浏览器 E2E | 初轮 Chromium 和 Edge 各 2 通过，复审补修后 Chromium 4 通过 |
| 前端行为与后端专项 | 复审补修后前端 16 通过，后端定向 29 通过，1 条已有 Starlette 弃用警告 |
| 旧正演 / 冻结契约 | 五组正演与历史基线逐项精确匹配，SpectrumV2 冻结文件 Git blob 为 `7a450905fba892d1a7f920458a69256384c46160` |
| 工程检查 | Ruff、mypy（484 文件）、L0–L6 依赖守卫（484 模块、127 包边）、OpenAPI 类型生成一致性与生产构建均通过 |
| GitHub Actions | [CI 工作流](../.github/workflows/ci.yml) 保留 Python 3.12 / 3.13、Node 22、覆盖率守卫和未过滤手动任务，新增 Chromium 浏览器检查。以交付 PR 固定提交的检查记录为准。 |

本地复跑从项目根目录执行以下命令。浏览器测试要求已有项目虚拟环境与前端生产构建。

```powershell
.venv\Scripts\python.exe -m pytest -q tests/test_v093_instrument_evidence.py tests/test_v092_p0_contract_closure.py
.venv\Scripts\python.exe -m scripts.check_forward_replay --compare reports/v03-forward-reference-620757d.json
Push-Location frontend
npm ci
npm run build
npm test
npx playwright install --only-shell chromium
npm run test:e2e
Pop-Location
```

## 历史兼容与准入

- 删除前端 `src/types/experiment.ts` 与 `src/types/spectrum.ts` 的无引用转接。早期平铺归档继续可读，缺结构化规格时无法恢复到编辑器。三个公开遗留接口的退出阶段为 V1.0.0。 [兼容登记](v09_compatibility_registry.json)
- V0.9.2 的无来源推导线宽在新观测和扫描中要求重推导或明确填写用户参数。档案保留原记录，核验后的只读重放沿用原始带宽。合成诊断和实验设计共用求解入口，切换工作区后未提交的表单草稿回到初始值。 [工作台说明](V09_WORKBENCH.zh.md)
- Ar I、Ar II、玻尔兹曼与 CR 的物理定义、非 Maxwellian EEDF 的科学假设、光谱线型和仪器卷积沿用既有实现。`m2_eedf` 仍为 `unreviewed`，真实仪器标定、放电验证与跨工况复现分别在 E4、E5 与 E6 记录。`EXP-AR-v1.0.0` 仍为 `PAUSED / BLOCKED`。 [物理模型](PHYSICS_MODELS.md) · [项目状态](project_status.zh.md)
- V0.10 的主线物理扩展以两级基线整合、最终提交独立复审和 GitHub 完整检查为工程前提。新的物理模型、实验验证域与方案批准按各自证据登记。 [开发计划](../tasks/plan.md#v093-工作台正确性与复现)

## 固定提交的复审核对

草稿 [PR #31](https://github.com/linkeyFuns/ArSpecTwin/pull/31) 首个候选 `04b4e5f` 的独立复审报告四项必修。补修验证源谱参考波长与保存的光栅带宽匹配，Ar II 换算结果与当前值匹配并可在输入口径之间转换，连续谱开关与实际计算分量一致，单线及分子分析草稿和结果同属一次请求。最终复审和完整 CI 在 PR 中按固定提交留证。

对 `dccf274` 的追加复审发现两项必修。补修后，真实 Chromium 测试验证真空标定的响应峰保留原坐标，空气源谱时阻止观测，恢复真空源谱时与同介质的数值对照一致。API 回归覆盖真空连续谱的严格正电子数密度、空气零密度对照，以及 N₂ SPS 不受支持的展宽。相关用例见 [浏览器回归](../frontend/e2e/workbench.spec.ts) 和 [接口回归](../tests/test_v093_instrument_evidence.py)。

## 最终 CI 与全量矩阵（2026-12-19 合并收口）

- 固定提交 `b0eb845` 的 PR #31 GitHub 检查：frontend 57s、quality (3.12) 19m0s、quality (3.13) 23m18s 均通过；合并提交 `ce43fb7`（前置 PR #30 → `ce4195a`）。
- `main @ ce43fb7` 的 `workflow_dispatch` 全量矩阵 run 50453336089：quality 3.12、quality 3.13、frontend、full 四项均 success；`full` 任务 `3546 passed, 414 skipped, 16 warnings`（803.18s）。
- V0.9.3 最终验收测试数量以本条为准：交付前后的本地定向计数为后端定向 52 项、前端行为测试 17 项、Chromium 端到端 5 项；本地带覆盖率回归 175 项通过，19 项架构守卫在实测覆盖率模式下通过。此前正文表格中的 171/16/4 为交付前中间候选计数。
