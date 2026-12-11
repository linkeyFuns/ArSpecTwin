# ArSpecTwin V0.3 开发交付

2026-12-10。V0.3 是本轮开发阶段。运行包版本为 0.2.0。

## 执行摘要

现有工作台的 M1、M2 和宽波段正演已统一由 Python 应用服务调度。M2 的速率、布居与谱编排，以及宽波段的布居、展宽、连续谱、传播和仪器计算移入 `src/arspectwin/simulate/`。五个同输入算例产生相同的 58 个数组，宽波段的两份线账本与两份像素 CSV 字节一致。

| 维度 | 开发前 | 开发后与改善 |
|---|---|---|
| 软件架构与依赖 | 历史九包描述滞后，实测十包强连通 | 三条反向依赖切断，115 → 113 条包边，余六包和三包两组 |
| 科学模型接口 | 三种模型只有各自的应用调用方式 | `execute_forward` 接收各模型原生输入，`population_states` 读取带适用范围的布居 |
| 正演链与后端 | M1 委托预览，M2 与宽波段数值编排位于 HTTP 服务模块 | 三条链都通过常规 API 调度，后端负责数据验收、响应、产物及运维 |
| 仪器与实验 | 通用阵列、扫描合成和只读 EXP-AR | 核实实际观测契约，登记每项标定所需资料和验收；真实标定待采集 |
| 数据接口 | 有内部只读观测、方差、校准来源 | 核对 `spectra-platform` 实际数据对象，制定输入语义、溯源与不确定度映射 |
| 开发规范 | 执行规则与阶段流水账集中在入口 | AGENTS 引用八主题标准，以任务表和逐轮证据接续，增加 E0–E6 证据口径 |
| 验证 | 模型各自测试，包环缺本轮计数 | 增加跨版本数组、账本对照，检查依赖边与布居语义，原 API 和保存结果可复验 |

## 源码与科学边界

- `simulate/forward.py` 实现类型调度。M1 保留 `build_m1_simulation_preview`；`m2_forward.py` 继续采用既有温度节点稳态解；`broadband_forward.py` 复用既有 Ar I/II 算子及阵列模型。 `simulate/population.py` 给出稳态布居的只读表示。
- `common/filesystem.py` 支撑动力学的路径检查，来源哈希继续调用既有实现。旧反演常量入口保持可用。已知本地 M2 报告绑定的 `atomic/io.py` 源码保持原字节。
- 本轮的物理公式、假设、阈值口径、随机种子、数值容差和产物契约沿用基线。科学等级保持原有效域。EEDF 非 Maxwellian 阈值及宽波段 4s、连续谱和半经验 Stark 仍按模拟假设使用。
- 当前架构图、Python 示例、三条链的布居语义和新物种接入方式见 [架构 §4.5](ARCHITECTURE.md#45-v03-应用正演)。备选方案与兼容记录见 [ADR-0028](decisions/ADR-0028-argon-forward-application-boundary.md)。

## 验证与使用

验证在 Windows 上使用项目内 Python 3.13.17 与 Node 26.13.0。Linux/Python 3.12 及当前工作树远端 CI 待后续验证。

| 实际命令或验证 | 结果 |
|---|---|
| `python -m ruff check .`、`python -m mypy src backend`、`python -m pip check` | 均通过，mypy 检查 454 文件 |
| `python -m pytest --collect-only -q` | 收集 3722 项 |
| `python -m arspectwin.verify` | 后端 91 passed / 1 skipped / 0 failed / 0 error，前端 lint/build 通过；跳过项对应本机 junction 创建权限 |
| 定向 pytest（后端、核心物理、谱契约、EEDF、仪器、实验、来源等） | 394 passed / 1 skipped / 0 failed / 0 error，1 条 Starlette/httpx 弃用警告 |
| `python -m scripts.check_forward_replay --compare reports/v03-forward-reference-620757d.json` | 五个案例、58 个数组、四份宽波段 CSV 和选取的总辐亮度与光学厚度字段完全一致，清单校验通过 |
| 从基准和当前工作区生成规范 OpenAPI JSON | SHA-256 相同 |
| 旧运行独立验证 | M1 11、M2 3、宽波段 32，合计 46 通过；1 个既有 M1 目录只有配置文件，两版均报告没有完成产物 |
| 依赖、文档、行尾 | `python scripts/audit_package_imports.py --check`、`python docs/textbook/verify_textbook.py`、`git -c core.whitespace=cr-at-eol diff --check` 已通过 |
| 启动 | `arspec info` 输出 0.2.0；用 `arspec-web --no-browser` 启动独立回环验收实例，首页、三个模拟状态和实验状态均返回 200 |

定向命令使用 `python -m pytest -q --tb=short --basetemp=<独占临时目录> <后端及科学回归文件>`。
一键验证首次的 `PYTEST_ADDOPTS` 含反斜杠，pytest 分词导致路径失真并出现 40 个 setup error。
改用正斜杠并添加引用后，完成表中一键验证。扩展的 CI marker 过滤测试首跑出现 Windows 沙箱
长路径错误，在基准上复现了旧门户的四条 409；改用较短临时路径后，这两个测试文件 26 项
全过。较宽过滤组复跑已越过此前错误区段，因阶段回归已覆盖受影响路径而结束，未取得全组
最终统计。未过滤全库、覆盖率和独立实测未运行。

从仓库根目录启动和验收：

```powershell
.\Start-ArSpecTwin-Fullstack.ps1
.\.venv\Scripts\python.exe -m arspectwin.verify
.\.venv\Scripts\python.exe scripts/audit_package_imports.py --check
```

工作台默认地址为 `http://127.0.0.1:8000`，测试实例已关闭。可在「合成与分析」运行三种公开库模拟，通过结果页查看谱线和计数、下载原产物及独立校验。运行文件位于 `runs/{m1-sim,m2-sim,broadband-ar-i}/<run_id>/`。Linux 开发环境使用 `.venv/bin/python -m arspectwin.web`；质量入口同理。

## 剩余问题与接续

| 优先级 | 问题及关闭条件 |
|---|---|
| P0 发布前 | LICENSE 的 MIT 与包元数据的专有声明冲突。需负责人确认授权后统一发布材料和包元数据 |
| P1 | 真实标定、独立实测、EEDF 近阈值与宽波段布居物理一致性仍需科学证据。六包和三包两个历史依赖环待后续分离 |
| P2 | 可移植历史产物、跨机器测试、外部数据夹具和双仓联调待分别验收 |
| P3 | 分子谱、瞬态及物理约束学习按后续阶段开展 |

下一阶段优先做三件事。

1. 将 `spectra.forward` 中的应用组装迁到上层，保留旧导入并用 D6 和公开库重放检验。可由此继续解除仪器与谱契约的反向依赖。
2. 建立实际标定清单与小型实测夹具，逐项关掉仪器响应、暗计数和时间基准的阻塞，再用同一夹具核对外部预处理契约。见 [实验交接](V03_EXPERIMENT_HANDOFF.zh.md)。
3. 量化 4s 吸收覆盖、离子密度语义和 EEDF 阈值口径对结果的敏感性，提交已有证据和分歧给科学负责人裁决。

## Git 与交接

分支 `codex/renew`，基准与当前 HEAD 都是 `620757d3095b4b0423e1f4792628d409cbba319f`，比本地 `origin/main` 引用领先 19 个提交。变更在工作树，未提交或推送。恢复时读 [AGENTS](../AGENTS.md)、[当前任务](../TASKS.md)、[本轮基线](V03_BASELINE.zh.md)、[逐轮记录](../tasks/todo.md)。
