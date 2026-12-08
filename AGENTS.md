# AGENTS.md — 编程智能体统一规约

本文件适用于所有在本书库工作的编程智能体（Codex、Claude Code、Cursor、Gemini CLI、
OpenCode、GitHub Copilot 及国内同类工具）。各工具专属的入口文件（`CLAUDE.md`、
`GEMINI.md`、`.cursor/rules/`）只做指针，不重复内容，避免多套事实源。

**项目**：ArSpecTwin — 低温氩等离子体发射光谱的可追溯正演与反演科研软件。
**性质**：持续开发的科研软件，不是演示项目。物理结论与数值证据同等重要。

---

## 1. 接管流程（首次进入仓库必做）

1. 依次阅读：`README.md` → `docs/project_status.zh.md` → `docs/PHYSICS_MODELS.md`
   → `docs/ARCHITECTURE.md` → `tasks/todo.md`。
2. 检查仓库状态：`git status`、`git log --oneline -20`、`git branch -a`。
3. 核对实际代码。**不得把文档中的计划表述当作已实现功能**，也不得把历史报告结论
   当作当前代码的可复现结果。
4. 先输出四件事再动手：现状理解、拟修改文件、预计影响、回滚方式。

## 2. 事实基线（2026-12-02 建立仓库基线时实测，非引用历史文档）

| 项目 | 实测值 |
|---|---|
| 包结构 | `src/arspectwin`，**13 个可导入子包** + 根级 `cli.py`(4550 行) / `schemas.py`，共 386 个 `.py` |
| 测试 | 353 个 `test_*.py`，pytest 收集 **3151** 个用例；**无 `conftest.py`** |
| 文档 | `docs/` 607 个文件，中文为主、中英双语 |
| 依赖 | Python ≥3.12,<3.14；numpy / scipy / matplotlib / pydantic / PyYAML / typer |
| 入口 | `arspec`（typer CLI，185 个命令），另有 `Start-ArSpecTwin-*.ps1` 启动脚本 |
| 质量门槛 | ruff（line-length 100）+ mypy strict（`src`）+ pytest |
| 测试现状 | **全库测试并非全绿**；约 224 个用例（7.1%）依赖不入库的 `reports/` 产物，详见 §7 |

改动本表前必须重新实测，不得凭印象更新。

## 3. 科学计算约束（硬性）

- 未经用户明确批准，不得修改已通过验证的物理公式与数值算法。
- 不得编造原子数据、速率系数、实验数据或文献引用。所有数据须有来源清单
  （`data/manifests/*.yaml`）与内容哈希。
- 新增物理模型必须同时说明：公式来源、单位、适用条件、近似假设。
- 严格区分模拟数据与真实实验数据。模拟结果不得表述为"实测验证"。
- 不得为通过测试而降低数值精度、放宽容差或跳过校验。
- 结论必须区分"已运行"与"未运行"、"代码中实际存在"与"文档中的规划"。

## 4. 软件工程约束

- Web 后端：新增全栈层采用 FastAPI + Uvicorn（2026-12-04 用户批准，见 §12）；原有 M1/M2
  门户继续使用 Python 标准库 `http.server`，保留不删除。
- 前端：新增全栈前端采用 React + TypeScript + Vite + Tailwind，构建产物由后端托管，
  保持离线可运行；不得引入 CDN（第三方脚本/样式/字体一律本地化）。
- 2026-12-04 起，生产模式由 FastAPI 同源托管 `frontend/dist`；一键入口为
  `arspec-web` 或 `Start-ArSpecTwin-Fullstack.ps1`（默认 127.0.0.1:8000）。
- M2 检索页已迁入 React（`frontend/src/components/M2Retrieval.tsx`），后端
  `backend/m2_retrieval.py` 懒封装旧 `M2RetrievalJobs`；本地候选库缺失时明确 blocked，
  不得伪造 available 或检索结果。
- M1 Demo Hub 已迁入 React（`frontend/src/components/DemoHub.tsx`），后端
  `backend/m1_demo_hub.py` 懒封装旧只读 `DemoHub`；保存曝光/恢复产物缺失时明确 blocked。
- M2 机制诊断已迁入 React（`frontend/src/components/Mechanism.tsx`），后端
  `backend/m2_mechanism.py` 懒封装旧 `SavedMechanismDiagnostics`；3 个机制报告缺失时
  明确 blocked，不重算、不伪造贡献值。
- M2 混合扰动已迁入 React（`frontend/src/components/Mixing.tsx`），后端
  `backend/m2_mixing.py` 懒封装旧 `SavedMixingDiagnostics`；报告/验证文件缺失时明确 blocked。
- M2 节点/直接温度已迁入 React（`frontend/src/components/Nodes.tsx`），后端
  `backend/m2_nodes.py` 懒封装旧 `SavedTemperatureNodes`；直接温度报告缺失时明确 blocked。
- 2026-12-04 M2 接入完成：8 个 M2 页面 React 化（检索/机制/混合/节点/五温度比较/
  反演/节点对比/像素残差），其余 6 个交互平台（platform/configured/configured_integrated/
  history/parallel/window）保留统一启动与 iframe 回退；`M2Matrix` 页展示 14 个门户接入状态。
- 2026-12-04 M1 研究总览已迁入 React（`frontend/src/components/M1Research.tsx`），后端
  `backend/m1_research.py` 懒封装旧 `ResearchOverview`；5 个报告缺失时明确 blocked。
  `M2Matrix` 已升级为全量 31 门户「接入总览」。
- M1 曝光浏览器已迁入 React（`frontend/src/components/Exposure.tsx`），后端
  `backend/m1_exposure.py` 懒封装旧 `ExposureBrowser`；bundle manifest 缺失时明确 blocked。
- M1 冻结预测浏览器已迁入 React（`frontend/src/components/Prediction.tsx`），后端
  `backend/m1_prediction.py` 懒封装旧 `PredictionBrowser`；冻结训练目录缺失时明确 blocked；
  页面只读，不提供单行推理入口。
- M1 恢复结果已迁入 React（`frontend/src/components/M1Recovery.tsx`），后端
  `backend/m1_recovery.py` 懒封装旧 `ResultsBrowser`；恢复结果缺失时明确 blocked。
- 2026-12-04 全栈阶段完成：13 个 React 页面（M1 5 + M2 8），其余门户统一启动/iframe；
  数据依赖缺失时 `GET /status` 返回 200 且 `available=false`（含原因），
  `catalog/metadata/views/download` 返回 409；任何路径都不返回零数组或空曲线冒充数据。
- 2026-12-04 质量收口：前端导航按「合成与分析 / M1 / M2 / 接入与运维」分组；
  mypy 覆盖 `src backend`；CI 增加前端 lint/build 与后端专项测试；
  一键验证入口 `arspec-verify`、`Verify-ArSpecTwin-Fullstack.cmd/.ps1`。
- 使用项目内 `.venv`，**不得污染全局 Python 环境**。
- 优先局部、可验证、可回滚的修改；不做未经批准的大规模架构重写。
- 不得泄露实验数据、API Key 或未公开资料。

## 5. 行尾与内容哈希（最易踩坑）

- `.gitattributes` 首行 `* -text` 关闭全部行尾转换，**不得删除或改写**。
- `core.autocrlf` 已在本仓库设为 `false`，**不得改回 true**。
- 项目多处文本产物参与内容哈希校验（报告身份、来源清单、配置快照）。
  任何行尾转换都会改变字节并破坏校验。
- 禁止为"统一风格"批量转换 CRLF/LF，禁止 `git add --renormalize`。

## 6. 产物边界

- `reports/`、`migrations/`、`outputs/` 已在 `.gitignore` 中整体忽略，仅保留在本地。
  新生成的模拟报告照常写入 `reports/`，**不需要提交**。
- 若某个小型结论性证据确需入库：体积 ≤1 MB、不含未公开实验数据、经用户确认，
  再在 `.gitignore` 中加例外规则放行。
- `data/raw/`、`data/processed/`、`data/calibration/` 中的原始数据不入库，
  由 `data/manifests/` 追溯来源与哈希。

## 7. 测试与验证

环境安装（首次，二选一）：

```
# Windows
python -m venv .venv
.venv/Scripts/python.exe -m pip install -e ".[dev]"

# Linux / macOS
python3.13 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
```

日常命令（**必须在项目根目录执行**，否则 `--basetemp` 相对路径会解析错位）：
```
# Windows
.venv/Scripts/python.exe -m pytest tests/test_<模块>.py -q      # 单文件
.venv/Scripts/python.exe -m pytest -q                            # 全库（约 45 分钟）
.venv/Scripts/python.exe -m ruff check src tests
.venv/Scripts/python.exe -m mypy src

# Linux / macOS
.venv/bin/python -m pytest tests/test_<模块>.py -q
.venv/bin/python -m pytest -q
.venv/bin/python -m ruff check src tests
.venv/bin/python -m mypy src
```

### 跨机运行的已知差异（重要）

在**没有** `reports/` 与 `data/raw/` 的机器上（新克隆的仓库都是这样）：

| 现象 | 数量 | 原因 |
|---|---|---|
| 依赖本地科研产物的测试失败 | 约 224 个用例无 `skip` 守卫，实测全库 40 个历史失败 + 28 个路径绑定失败 | `reports/`、`data/raw/` 不入库 |
| `test_configured_launcher.py` 失败 | 4 | 需要 `.venv-engineering-20261023`（仅 Windows 侧目录联接）与 `pwsh` |
| 清单校验报 `inventory mismatch` | 若干 | 清单内嵌 Windows 绝对路径，换机器必然不匹配 |

**这些不是代码回归**。在另一台机器上判断"是否改坏了"，必须用同一文件在本机的历史结果对照，
而不是拿全库通过率作标准。详见 `docs/BASELINE_20261202.md`。

关于临时目录：`pyproject.toml` 的 `addopts` 固定了
`--basetemp=../pytest-tmp-arspectwin`。原因有两条实测依据：

- 本机 `C:\Users\15418\AppData\Local\Temp\pytest-of-15418` 已损坏（WinError 5，chmod 无效），
  用默认临时目录会让全部 `tmp_path` 用例在 setup 阶段 error；
- 把 basetemp 放在项目内会触发沙箱 shim 的 rmtree 缺陷（OSError Errno 123）。

不要改回默认，也不要把 basetemp 指向项目内部。

**在 WorkBuddy 沙箱内额外要求**：命令前置 `PYTHONPATH=`，否则注入的
`sitecustomize.py` 会再次包装 `shutil.rmtree` 并报 Errno 123。
普通终端、CI、其他编程智能体不需要这一步。

- **不得声称未实际运行的测试已通过**。报告中粘贴实际命令与真实结果。
- 已知全库测试存在历史失败项；修改前先确认目标文件自身的测试状态，
  不得把"全库红"当作修改无关模块的借口，也不得把它说成"全绿"。
- 新增功能应附测试，并记录误差、未解决问题与未运行项。

## 8. Git 规范

完整的分支、PR、并行开发流程见 [CONTRIBUTING.md](CONTRIBUTING.md)。要点：

- `main` 为基线分支；开发使用 `feat/<主题>` 或 `fix/<主题>` 分支。
- 不直接推 `main`，不 force push，不改写他人未提交的修改。
- 提交前 `git status` 确认范围；确保没有 `.pytest-*`、`__pycache__`、`.venv` 混入。
- 提交信息格式：`<type>: <中文摘要>`，type ∈ feat / fix / docs / test / chore / refactor。
- 合并前须有一次独立审查（可由另一智能体或人工完成）。

## 9. 任务收尾（每次开发结束必须留痕）

写清六项并同步到 `tasks/todo.md`：

1. 实际修改的文件
2. 已实现的功能（区分完成 / 部分完成）
3. 执行的命令与真实结果
4. 对科学计算的影响
5. 已知问题与未运行项
6. 下一步建议

**每跑完一轮（全量测试、CI、一次完整改动）必须立即向用户汇报项目进度**，固定五项：

| 项 | 内容 |
|---|---|
| 现在在哪 | 分支、HEAD、是否与远端同步、工作树是否干净 |
| 这一轮做了什么 | 本轮改动 + 关键决定（含被否掉的方案及原因） |
| 证据 | 测试/静态检查/CI 的真实计数，注明本机与 CI 的区别 |
| 还有什么没闭合 | 风险项分级，不隐藏已知缺陷 |
| 下一步 | 1–3 条可执行建议 |

汇报只写事实与数字，不写"顺利完成""效果很好"这类评价。

## 10. 科研图稿规范（沿用既有约定，不得降低）

本文件补充全局工程协作规范，不改变科研模型、测试范围或质量门槛。

- 适用范围包括本项目的全部展示图：聊天内汇报图、项目结构与进度图、阶段成果图、
  组会/PPT图、说明书插图、科研曲线，以及导出的图片和矢量文件。此前汇报过的图同样
  纳入修订范围；再次引用、展示或交付前，须按当前规范检查并制作新版。尚未修订的历史图
  不得作为规范成品再次推荐。保留旧文件与历史记录，不宣称历史图已全部重绘。
- 新增或修订科研图前，先读 [科研图稿规范v2](docs/scientific_figure_style_20261030.zh.md)
  与对应 [完整profile](docs/assets/academic_figure_style_20261030/profile.json)。
  规范区分 IOP/Nature 的期刊差异及项目自己的排版选择，不得声称所有期刊要求相同。
- 量符号斜体；单位、数字、描述性下标正体；运行索引斜体。脚本必须实际缩小并定位，
  不能只移动全号字基线；不使用机器字段或裸公式命令作图内标签。
- 根据科学关系选图型，避免一律纵向方框、大蓝标题和过量留白。先看成品字号及整体图，
  再检查上下标细节。保留可编辑文字与旧图，新版另存。
- 项目样式仅对本项目生效；不擅自改全局工作站 profile，也不凭几何检查通过宣称
  学术排印和科学适用性全部通过。

---

## 11. 沟通语言与 Markdown 数学公式规范

主要使用中文交流；首次出现的专业术语附英文原词。
不用客套话与自夸式表述，结论优先，附可执行的命令与具体路径。

- **GitHub GFM 数学公式排印规范（硬约束）**：GitHub 网页端（`cmark-gfm`）渲染数学公式时存在五类典型语法冲突，全库文档必须严格遵守：
  1. 行内 `$...$` 与中文汉字、中文全角标点（如 `（`、`）`、`、`、`：`）以及 `/`、`–` 之间**必须留有一个半角空格**（例如 `（ $T_{\mathrm{e}}, n_{\mathrm{e}}$ ）`）；
  2. 行内 `$...$` 内侧首尾不得有空格，且不得出现会被 CommonMark 吃成斜体的 `}_` / `)_` / 裸 `*`（下标遇前导标点写 ` _ ` 如 `\boldsymbol{\theta} _ {\mathrm{p}}`，星号用 `\ast`）；
  3. 表格行内公式禁止使用裸 `|` 或 `\|`，绝对值与范数一律使用 `\lvert ... \rvert`、`\lVert ... \rVert`；
  4. 块级公式（`$$ ... $$` 或 ` ```math ... ``` `）**必须顶格（indent = 0）且前后各留空行**，禁止缩进置于列表项内（同一列表项若含行内公式，GitHub `cmark-gfm` 会将缩进块退化为 `<pre lang="math">` 或纯文本 `$$`），亦禁止单行 `$$...$$`；若顶格块后紧跟原 ≥4 空格缩进的续行，须同步取消其 4 空格缩进以免触发代码块；引用块内 `> $$` 须在前后各加一个空 `>` 行；行内矩阵换行用 `\cr` 不用 `\\`；
  5. `docs/textbook/verify_textbook.py` 已接入自动拦截，新增或修改全库文档后须通过检查。

---

## 12. 全栈层（2026-12-04 起）

用户于 2026-12-04 04:34 批准 ArSpecTwin 进入全栈开发，采用**完整现代化重写**方案：

- 后端：FastAPI + Uvicorn，薄包装 `src/arspectwin` 核心计算库为 REST API；
  不做业务逻辑重写，物理公式与数值算法原样复用。
- 前端：React 19 + TypeScript + Vite + Tailwind（与 chem-olympiad 同栈，版本取脚手架最新），
  单仓内 `frontend/`。
- 组织：ArSpecTwin 单仓，新增 `backend/`（FastAPI）与 `frontend/`（React）。
- 核心计算库 `src/arspectwin` 与既有哈希/身份/receipt 体系保持不变。
- 旧 M1/M2 门户（标准库 `http.server`）保留并逐步替换，不一次性拆除。
- 2026-12-04 起，`backend/portal_manager.py` 统一发现并启动 31 个 `serve_*.py`；启动参数由
  脚本 AST 声明提取，进程仅允许白名单脚本、无 shell。旧门户 CSP 的 `frame-ancestors`
  允许 `'self'` 与 loopback（`localhost:*` / `127.0.0.1:*`），供工作台 iframe 嵌入；
  其他 CSP 指令不变。
- 2026-12-05 第二轮复审修复（R01–R04）后的硬约束：
  - `run_id` 只接受 `execute` 签发的 12 位十六进制；服务层另行断言解析路径落在 `runs/` 内。
  - 所有可嵌入门户的 CSP 必须含 loopback 例外；`tests/test_backend_portals.py` 从门户目录
    动态派生检查清单，新增门户若禁止被嵌入会直接失败。
  - 前端不得对后端已给出的数组再聚合或重算科学量；需要新聚合量时由后端新增字段并纳入
    产物校验。
  - `backend.*` 不得关闭 `warn_return_any`；委托旧读取器的返回逐处 `cast` 到声明类型。
- 2026-12-06 Minor 收口后的硬约束：
  - 门户启动参数值不得以 `-` 开头（否则变成子进程的额外 flag），负整数同样拒绝。
  - 门户 URL 只有"端口可连接 + 子进程存活"才算就绪，不采信日志里打印的地址。
  - API 载荷只回仓库相对路径（`display_path`），不得回显绝对主机路径。
- 2026-12-06 公开库模拟系统与 P2 可观测性收口后的边界：
  - 工作台新增 5 个页面（Ar I 宽波段全光谱模拟、M1 公开库模拟、M2 CR 公开库模拟、模拟反演与可辨识性、`EXP-AR-v1.0.0` 实验数据接口只读面板），全部委托既有核心计算库与实验契约，不改写 `src/arspectwin/` 物理公式或实验门禁。
  - 当前阶段优先使用公开数据库（NIST ASD / LXCat Puech / NGFSRDW）与通用仪器模板，暂不接入真实仪器参数或实测数据，`EXP-AR-v1.0.0` 保持只读隔离（`awaiting_experimental_data`）。
  - 全部 13 个历史只读 `/status` 端点及 `/api/runs/{backup,restore}` 均脱敏宿主机绝对路径并返回仓库内相对路径 `missing` 清单；错误码契约以 `docs/backend_error_codes.zh.md` 为准。
  - 前端依赖安装优先 `npm ci`（存在 lockfile 时），仅无 lockfile 才 `npm install`。
  - 所有返回 `dict[str, object]` 的页面端点必须声明 `response_model`。
- 桌面 GUI（`desktop/`，PySide6）暂保留，后续按需取舍。
- 前端仍保持离线可运行，禁止 CDN；构建产物由 FastAPI 托管。