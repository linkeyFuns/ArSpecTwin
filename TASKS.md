# TASKS.md — 当前任务视图

本文件是**入口级视图**，只列当前真正在推进的任务与阻塞项。
详细任务拆解、检查点与验收记录在 `tasks/` 下：

- `tasks/plan.md` — 阶段计划与验收口径
- `tasks/todo.md` — 逐条任务与检查点（按轮次追加，历史不改写）
- `tasks/engineering_audit_20261023.md` — 独立工程审计与执行计划

规则：任务完成后在本表标记，并在 `tasks/todo.md` 追加本轮记录（见 AGENTS.md §9）。
**不得把计划写成已完成，也不得删除历史未完成项。**

---

## A. 仓库工程化（本轮，2026-12-02）

| # | 任务 | 状态 |
|---|---|---|
| A1 | 源码迁移至非 OneDrive 路径 `D:/Projects/ArSpecTwin` | 已完成 |
| A2 | 重写 `.gitignore`，明确 `reports/`、`migrations/`、`outputs/` 不入库 | 已完成 |
| A3 | 冻结行尾策略（`* -text` + `core.autocrlf=false`），保护哈希绑定 | 已完成 |
| A4 | 建立首个 commit 与 `v0.1.0-baseline` 标签 | 已完成（tag 已存在） |
| A5 | 建立 GitHub 私有仓库并推送，配置 SSH 远程 | 已完成（`linkeyFuns/ArSpecTwin`，private，2688 文件） |
| A6 | 全库测试基线记录（当前状态写实，不修饰） | 已完成（2026-12-02 本机 CI 等价基线，见 `tasks/todo.md` 与 `docs/environment_takeover_20261202.md`） |
| A7 | 统一规约：`AGENTS.md` 重写、`CLAUDE.md` 指针、`docs/PROJECT.md` | 已完成 |
| A8 | `README.md` 瘦身：历史进展迁至 `docs/progress_log.md` | 已完成（2026-12-07：330+ 行历史流水账无损迁入 `docs/progress_log.md`，首页精简至 ~100 行并嵌入 F1/F2 与人/Agent 双入口，新增以 F1–F6 为骨架的双语说明书 `docs/MANUAL.{zh,en}.md`） |
| A9 | CI 调整：矩阵与触发条件（私有仓库 Actions 额度有限） | 已完成（2026-12-02：默认 marker 过滤 + `workflow_dispatch` 手动全量） |
| A10 | Windows 原子替换文件锁 | 已完成（2026-12-02：有界 `PermissionError` 重试，接入 10 处裸 `os.replace` 状态写入点并补单测；8 处 `Path.replace` 未统一） |
| A11 | 桌面应用 MVP：M1 参数化预览 | 已完成（PySide6 表单、参数占位、后台运行、结果图；3 核心测试 + 1 UI 测试 + 离屏冒烟） |
| A12 | 桌面作业历史与结果查看 | 已完成（扫描作业目录、状态/参数/图查看、打开目录；3 历史测试 + UI 测试） |
| A13 | L0–L6 物理模块接口审计 | 已完成（2026-12-03，见 `docs/physics_module_audit_20261203.md`；前端冻结，先补物理契约） |
| A14 | L0 数据、单位与来源契约 | 已完成（2026-12-03，见 `docs/l0_contract_20261203.md`；未改 L1/L2 公式） |
| A15 | L2 本征谱介质与量纲契约 | 已完成（2026-12-03，`feat/l2-spectral-contracts`；显式 air/vacuum 中心转换、旧默认逐字节等价、解析面积验收） |

## B. 科研主线（承接 `tasks/todo.md`）

| # | 任务 | 状态 | 备注 |
|---|---|---|---|
| B1 | T4：四相邻 Te 对的 32 设置、11,712 最近记录、96 阈值统计与科学图 | 已完成（历史交付，待本机复现） | 代码与测试见 `workflows/build_m2_adjacent_temperature_confusion.py`；`tasks/engineering_audit_20261023.md` 记载 10-23 已交付 |
| B2 | T5：五轴审查、实际测试命令与结果、双语结果、来源凭据 | 已完成（历史交付，待本机复现） | 同上；本机缺 `reports/` 与 `data/`，尚不能复现逐位结果 |
| B3 | 隔离依赖本地 `reports/`、`data/raw/`、`data/processed/` 与准备环境的测试 | 已完成（2026-12-02 本机验证） | 新增 5 个 marker 与 `tests/conftest.py`，45 个测试文件按需标记；最终过滤全量 2788 passed / 2 failed / 39 skipped / 330 deselected。2 个 Windows 并发偶发项单独复跑通过，详见 `tasks/todo.md` |
| B4 | 候选 BSR 截面的物理兼容性（C751） | 阻塞 | 能量差异已追溯，适用性未解决，不得强行接入 |
| B5 | 科研产物清单内嵌绝对路径（1,713 个文件），导致换机器后约 6 个用例失败 | 待决策（2026-12-02 新产物仍确认路径绑定） | 修复涉及证据身份语义，两条路径见 `docs/BASELINE_20261202.md` §5.2，需批准 |
| B6 | L1 速率/布居闭合 | 已完成（2026-12-03，`feat/l1-coverage-contract`；NGFSRDW v0.2.0 真实数据本机对账，14/34/6→139 过程节点验收通过） |
| B7 | D1：EEDF 泛化与温度速率工作流补强 | 已完成（2026-12-03，`feat/d1-l1-eedf`；27 个定向测试通过，缺基态参考显式 blocked） |
| B8 | L3 显式网格/介质/τ 传输契约 | 已完成（2026-12-03，`feat/l3-transfer-contract`；未接生产正演） |
| B9 | L4/L5 实验 provider 身份与加权门禁 | 已完成（2026-12-03，`feat/l4-l5-gates`；记录方差/协方差 provider 身份，补 M2 加权调试链测试） |
| B10 | L6 报告根参数化（核心平台入口） | 已完成（2026-12-03，`feat/l6-reports-root`；模拟、检索、温度对比、历史归档均支持 reports_root） |
| B11 | 多平台模型协作与防丢失交接制度 | 已完成（2026-12-03，`docs/model-collaboration`；Step5 开发、实际模型 ID 留痕、每 PR 高级模型独立审查） |
| B12 | 软件闭环阶段 0：L2–L6 与 docs 按层集成 | 已完成（2026-12-03，`feat/software-closure`；12 个提交 cherry-pick，SHA 映射见 `docs/software_closure_sha_map.md`，交叉回归 161 passed / 1 skipped） |
| B13 | D2：L2 双契约生产接线 | 已完成（2026-12-03，`feat/d2-spectral-contract-v2`；显式谱网格声明、介质/单位 Jacobian、往返守恒门禁、合成金样本与差异报告，50 个验收测试通过） |
| B14 | D3：L3 版本化 forward 管线 | 已完成（2026-12-03，`feat/d3-forward-pipeline`；来源/哈希绑定的 τ、synthetic 标记、transfer→instrument 计数守恒，真实 τ 推导 blocked，29 个验收测试通过） |
| B15 | D4：L4 通用扫描采集与回放 | 已完成（2026-12-03，`feat/d4-scan-acquisition`；scan/time-bin/trigger/repeat 契约、合成回放、channel/sample 兼容层，真实硬件缺标定 blocked，25 个验收测试通过） |
| B16 | D5：L5 有界拟合与 multistart 适配 | 已完成（2026-12-03，`feat/d5-bounded-fit`；参数边界/评估预算/失败尝试保留、WLS 与 multistart 适配、实验 debug/审批/协方差/预算门禁，67 个验收测试通过） |
| B17 | D6：统一 RunSpec、便携恢复与总门禁 | 已完成（2026-12-03，`feat/d6-unified-run`；23 个定向测试、Ruff、400 文件 mypy、CLI 冒烟通过；CI 等价全量 3169 passed / 37 skipped / 334 deselected / 0 failed） |
| B18 | 全栈工作台 0.2.0 与复审收口 | 已完成（2026-12-05/06，`main`；FastAPI + React 19 单端口离线工作台，13 个历史只读页 + 31 遗留门户统一管理，四轮复审 Critical 0 / Required 0） |
| B19 | 公开库模拟系统（阶段 A–C）与 P2 可观测性收口 | 已完成（2026-12-06；新增 M1 公开库模拟、M2 CR 公开库模拟、M1 含噪反演/Fisher 诊断、`EXP-AR-v1.0.0` 实验接口只读面板、13 个历史 `/status` 与备份路径脱敏及 `docs/backend_error_codes.zh.md`；真实仪器 YAML 与实测数据按计划暂不接入，保留接口） |
| B20 | 层次 1：Ar I 宽波段全光谱模拟器（200–1100 nm，332 线） | 已完成（2026-12-06，`feat/broadband-ar-i-spectrum`；对接本地 NIST ASD v5.12 原始导出 332 线 / 123 能级，支持 $T_\mathrm{exc}, n_\mathrm{Ar}, L, T_g$ 热多普勒展宽与截断配分函数、自适应源网格、像素/谱线 CSV 与 NPZ 落盘独立 `/validate`；仅中性 Ar I 玻尔兹曼假设，不含 Ar II/连续谱/$\tau$ ） |
| B21 | 路线 A（磁控溅射放电）：层次 2 物理展宽、均匀平板自吸收、Ar II 与连续谱 | 已完成（2026-12-07，`feat/stage-a-magnetron-broadband-l2`；新增 `spectra/{broadening,self_absorption,continuum}.py`、`nist.py` Ar II 支持与清单 `ar_ii_broadband_200_1100_v0.1.0.yaml`（296 条线）、后端与前端 DCMS/HiPIMS 预设与 A1/A2/A3 全链路集成；98 后端+物理测试通过，浏览器 HiPIMS 628 线实跑 0 错） |

## C. 后续方向（未排期，仅记录顺序意图）

### 当前执行状态（2026-12-09）

| 任务 | 状态 | 说明 |
|---|---|---|
| C1 统一谱线与单位体系 | 执行中 | C1-1 至 C1-9 已验证（C1-9 采用方案 2：显式声明与校验 `wavelength_medium`、保留表列波长公式并记录近似边界）。L0–L6 其他生产边界仍待盘点与拆分，不能标记整体完成。验收与留痕见 `tasks/plan.md`、`tasks/todo.md`。 |

顺序依据：先闭合当前主链的可辨识性，再扩展体系。

1. **统一谱线与单位体系**：把 L0–L6 分层契约（`docs/PHYSICS_AUDIT.md`）落到代码边界。
   2026-12-02 已新增真空谱坐标/谱密度转换契约与守恒测试；空气波长与默认物理路径尚未切换。
2. **复杂实验光谱**：混合谱线、分子带、仪器卷积、背景、噪声与有限分辨率的联合处理。
3. **物理约束反演**：参数估计、可辨识性分析、不确定度评价；ML 仅作为受约束的辅助手段。
4. **实验数据闭环**：接入真实仪器数据前先完成数据合同与独立评价口径。
5. **平台化**：批量计算、实验数据管理、可复现研究与长期运行服务。

以上任一项在启动前，须先在 `tasks/plan.md` 写出验收口径。

## D. 已知阻塞

- 全库测试存在历史失败/error，未定性前不得以"全绿"对外表述。
- `docs/` 中部分结论引用了 `reports/` 下的本地产物，这些产物不入库；
  在 GitHub 上阅读时相对链接会失效，需以文档正文描述为准。
- CI 在私有仓库下受 Actions 分钟数限制，双 Python 版本全量矩阵成本高。

### B3 执行方案（2026-12-02 已实施）

实施结果：新增 `tests/conftest.py` 与 5 个 marker（`local_reports`、`local_raw_data`、
`local_processed_data`、`requires_pwsh`、`requires_prepared_venv`）。其中
`local_processed_data` 与 `requires_prepared_venv` 是实测补出的两类依赖（`data/processed/`
与 `.venv-engineering-20261023`），原方案未覆盖。可用性按“存在真实文件”判断。
共 45 个测试文件标记；已有 `pytest.skip` 守卫的文件保持原逻辑，不整文件跳过。
CI 默认过滤上述 marker，并保留 `workflow_dispatch` 手动全集任务查看跳过清单。
具体测试计数与 Windows 文件锁调查见 `tasks/todo.md`。

原方案（保留供追溯）：

`tests/` 下**没有 `conftest.py`**，30 个文件各自重复定义 `ROOT`，另有 4 个文件
直接写 `Path("reports/...")` 依赖 cwd。因此隔离必须新建 `tests/conftest.py`。

三步：

1. `pyproject.toml` 的 `[tool.pytest.ini_options]` 注册 marker：
   `local_reports`（需 `reports/` 冻结产物）、`local_raw_data`（需 `data/raw`）、
   `requires_pwsh`（需 PowerShell，仅 Linux CI 相关）。
2. 新建 `tests/conftest.py`：提供唯一 `REPO_ROOT` / `REPORTS` / `RAW` 常量，
   并在 `pytest_collection_modifyitems` 中按目录是否存在自动 `skip`。
3. 加标记：13 个文件整文件依赖（`pytestmark = ...`），12 个文件仅部分用例依赖
   （逐用例标记，避免过度跳过）。已有 `pytest.skip` 守卫的 11 个文件保持原逻辑，
   只补标记以便统计。

CI 侧改为 `-m "not local_reports and not local_raw_data and not requires_pwsh"`，
并保留一个手动触发的全量 job，避免这批测试长期无人执行。

注意：只隔离 `reports/` 不够。至少 5 个测试文件独立依赖 `data/raw`，
与 reports 依赖不重叠（`test_photon_energy_convention.py` 已有 `skipif`，其余需单独处理）。

## E. 已作废的输入（不要重复处理）

- **旧交接包的 14 项优化清单**：位于
  `C:\Users\15418\WorkBuddy\AI for plasmas\theory_spectrum\handoff\02_待优化清单.md`
  （v1.3.0，最后修改 2026-09-10）。该清单针对的是 `ui_server.py`（900 行）+ `ui/index.html`
  （2500 行）的旧版程序，其 P0-1/P0-2/P0-3 在原项目内已标记完成，完成的是旧架构的拆分。
  当前项目是 `src/arspectwin` 包结构，仓库内不存在 `ui_server.py` 或 `ui/` 目录，
  **两者没有对应关系**。
  处置：不迁移、不追踪。若将来需要做界面层优化，应按当前 `platform/` 包的实际情况重新立项。
- **`handoff/` 目录**：不需要在本仓库内重建。历史上的对话式交接包已被 `docs/` 取代，
  重复引入会形成第二套事实源。
