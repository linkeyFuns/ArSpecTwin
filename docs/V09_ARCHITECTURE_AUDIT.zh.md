# V0.9 全仓架构一致性审计

2026-12-16 审计基线为 `ffd51ccb0e6c32f2e53a627cd7bed6eb4241e89c`。PR #27 已合入，主线 [CI](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/49552755584) 成功。验证使用 Windows 项目虚拟环境 Python 3.13.17、Node 26.13.0。

## 清点方法与证据

在仓库根目录运行以下命令。清单逐项记录源文件、实际 Typer 命令、OpenAPI 端点及请求和响应模式、前端声明及直接请求位置。Python 函数体筛查去掉文档字符串并比较 AST。输出属于本地审计证据。需要时先创建本地 `reports` 目录。

```powershell
.\.venv\Scripts\python.exe -m scripts.audit_v09_inventory | Set-Content -Encoding utf8 reports/v09-inventory.json
.\.venv\Scripts\python.exe scripts/audit_package_imports.py --check
.\.venv\Scripts\python.exe -m scripts.check_forward_replay --compare reports/v03-forward-reference-620757d.json
git rev-parse HEAD:src/arspectwin/spectra/contract_v2.py
```

| 指标 | 基线实测 |
|---|---|
| Python | `src/arspectwin` 453 文件，`backend` 50 文件，`workflows` 220 文件，`tests` 434 文件 |
| 依赖 | 503 模块，127 包边，1 个包级强连通分量，6 个模块级分量。守卫通过。 |
| REST 与契约 | 97 路径、97 个 HTTP 操作、146 个模式。M1 28、M2 29、场景与虚拟实验室 14、宽波段 5、诊断 4、瞬态分子 4，其余 13。 |
| CLI | 196 条命令，以 Typer 实际注册树为准。 |
| React 与 TypeScript | 33 个 TS/TSX 文件，30 个组件文件，23 个一级组下的页面入口，57 处直接 `fetch`。 |
| 科学基线 | 五组历史正演精确匹配。冻结谱契约 Git blob 为 `7a450905fba892d1a7f920458a69256384c46160`。 |

清点覆盖可静态识别的导入、声明及直接调用。动态派发、回调、历史调用和科学重复性由下列调用链及[重复实现审计](V09_DUPLICATE_IMPLEMENTATIONS.zh.md)补充验证。历史快照见 [R0 审计](V08R0_ARCHITECTURE_BASELINE_AUDIT.zh.md)。

## 分层与任务入口

| 科研任务 | 已执行的权威算子 | REST、CLI 或批处理的实际关系 | 迁移指标 |
|---|---|---|---|
| 粒子布居与动力学 | [Maxwellian M2](../src/arspectwin/simulate/m2_forward.py)、[瞬态 CR](../src/arspectwin/kinetics/transient_cr.py) 和 [EEDF 网络](../src/arspectwin/kinetics/eedf_network.py) | Web M2、虚拟实验室及瞬态工作台以不同模型装配输入。虚拟数据集脚本从后端 M2 服务绑定原始输入。 | 三类科学模式有明确入口。共用相同 Maxwellian 速率构造，保留 EEDF 未审核证据标签。 |
| 物理源谱 | [场景源谱](../src/arspectwin/simulate/scene.py) 对 Ar、M2 及 EEDF 可执行，N₂ 与混合谱有自己的数值算子 | [虚拟实验室](../backend/virtual_lab.py) 的 Ar 路径直接调用 `calculate_vacuum_plasma_source` 并重复包装 SpectrumV2，N₂、混合和瞬态另行调用。宽波段工作台经 `execute_forward` 使用同一公共宽波段实现。 | 共享无仪器源谱用例。分别核对叠加、光学薄和平板路径。 |
| 仪器观测 | [虚拟仪器观测](../src/arspectwin/simulate/virtual_observation.py) 提供稳态与瞬态入口。 [场景观测](../src/arspectwin/simulate/scene.py) 提供原生阵列与扫描适配。 | 统一虚拟实验室和[双轴扫描](../src/arspectwin/datasets/virtual_experiment_sweep.py) 使用虚拟算子。旧场景和 M2 工作台经各自已绑定仪器契约执行。 | 数值算子与源谱分离。保留原生轴、门控、期望和采样输出。 |
| 谱线识别与拟合 | [谱线识别](../src/arspectwin/infer/line_identification.py)、[有界拟合](../src/arspectwin/infer/bounded_fit.py) | /api/diagnostics/identify-lines 通过诊断服务。旧 /api/fit/line 路由内组织合成噪声及反演，调用有界拟合。 | 将合成拟合编排移出路由，区分公共拟合适用域和单线教学参考。 |
| 参数反演与可辨识性 | [反演用例](../src/arspectwin/infer/unified_problem.py)、[诊断组装](../backend/diagnostics_engine.py) | 合成诊断运行调用 `run_synthetic_recovery_closed_loop`。旧 M1 回收与 N₂ 转温分别保有特定观测和参数边界。 | 迁移通用诊断展示，保留历史案例的输入和口径。 |
| 批量虚拟实验 | `run_two_axis_virtual_sweep` 与[数据集归档](../src/arspectwin/datasets/virtual_sweep_dataset.py) | [CLI 参考驱动](../scripts/virtual_sweep_reference.py) 负责物理组、来源收集和共享观测回调，此路径仍从 Backend 取 M2 装配。 | 分离来源解析与执行接口，保证重放和泄漏审计继续成立。 |
| 归档与重放 | [RunSpec 与凭据](../src/arspectwin/run.py)、[虚拟运行归档](../backend/virtual_lab_runs.py) | `/api/run`、旧场景、诊断和虚拟实验室分别保有自己的运行根和入口。虚拟实验室已有独立重放。 | 统一发现和读取，按已登记版本适配。保留 ID、检查逻辑与来源身份。 |

R4 基线登记含七个文字条目。V0.9 为每类任务绑定实际可调用算子，以同输入核对 REST、CLI 及批处理，并将归档结果与各自运行身份关联。 [可执行登记](../src/arspectwin/simulate/authoritative_entries.py) [跨入口验收](V09_WORKBENCH.zh.md)

## 技术债务登记

| 编号 | 已查实缺口 | 责任阶段 | 状态 |
|---|---|---|---|
| V09-D01 | 共享 Maxwellian 基态速率的逐语句重复 | V09-01 | 已共享基态速率并对账 |
| V09-D02 | Ar 源谱包装、M2 参考驱动来源绑定、R4 登记不可执行 | V09-01 | 当前路径共用算子，保留绑定归档的参考驱动 |
| V09-D03 | 工作区手写 API 类型和科学默认值 | V09-02 | 当前工作区由 OpenAPI 生成并同步校验 |
| V09-D04 | 活跃导航、研究归档及兼容工具共用主入口结构 | V09-03 | 五项一级导航与独立归档已验证 |
| V09-D05 | 混合页面、科学请求和绘图状态耦合，数据与重放入口分散 | V09-04 | 页面拆分与持久归档读取已验证 |
| V09-D06 | 历史源码与科研产物绑定 | V09-05 | 登记档案、接口、命令和冻结身份的兼容边界 |
| V09-D07 | 调用、类型、入口和兼容范围缺少自动核验 | V09-06 | 本地架构预检通过，完整 CI 验收待核验 |

阶段依据见[前端审计](V09_FRONTEND_AUDIT.zh.md)、[重复实现审计](V09_DUPLICATE_IMPLEMENTATIONS.zh.md)及[开发计划](../tasks/plan.md)。真实仪器的可用性仍由现有实验门禁判定。
