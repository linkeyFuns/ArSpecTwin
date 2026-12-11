# AGENTS.md — ArSpecTwin 开发规约

本规约适用于开发者和 Codex、Claude Code、Antigravity 等编程智能体。ArSpecTwin 是低温氩等离子体光学发射光谱（OES）科研软件。物理计算（Physics Engine）、仪器孪生（Instrument Twin）和诊断（Diagnostic Engine）共享谱坐标、来源和验证契约。现阶段以 Ar 为参考实现。

## 1. 接管与计划

1. 依次阅读 README、[项目状态](docs/project_status.zh.md)、[物理模型](docs/PHYSICS_MODELS.md)、[架构](docs/ARCHITECTURE.md)、[任务记录](tasks/todo.md)。长记录先看对应阶段及末尾，再查历史。
2. 执行 `git status`、`git log --oneline -20`、`git branch -a`。核对分支、HEAD、未提交工作、解释器、数据和目标测试。实际代码及本轮证据优先于历史状态。
3. 动手前说明现状、拟改文件、预计影响及回滚。复杂任务在 [plan.md](tasks/plan.md) 登记验收，由 [TASKS.md](TASKS.md) 展示当前状态。

## 2. 统一标准

[科学与工程标准](docs/standards/README.md) 定义 MUST、SHOULD、MAY，并集中规定工程、架构、科学、数据、测试、发布、协作和汇报。项目现况见 [接管基线](docs/V03_BASELINE.zh.md)，历史计数以原记录及其日期为准。子目录只在确有独立约束时补充规约。

## 3. 科学计算与人工决策

- 人工批准是改变已验证的物理公式、默认假设、数值算法、常数、拟合边界、科学门禁、实验标定及证据身份的前提。核心研究依据附出处、单位、适用域和独立对照。
- 科学证据使用 E0–E6，分别记录设计、实现、解析或数值对照、合成闭环、设备标定、独立实验、跨条件复现。科学级别、G2/EXP-AR 审批、字节完整性及软件完成状态分别登记。
- 原始数据和实验数据必须可溯源并保持只读，模拟数据须明确标识。公开源清单与内容哈希在 `data/manifests/`。禁止编造数据、文献或批准记录。
- 数据许可、仓库权限、远程部署、正式发布、破坏性迁移、上传受限数据和冻结产物改写由负责人确认。

## 4. 模块边界

- 保持 L0–L6 模块化单体，使用现有 `StrictModel`、数值 dataclass、`SpectrumV2`、`RunSpec` 和实验契约。基础物理层、仪器及诊断通过科学数据契约协作，跨层编排由应用服务承担。新增公共 API 有类型注解、单位和具体失败原因。
- FastAPI + Uvicorn 包装核心服务，React + TypeScript + Vite + Tailwind 同源托管 `frontend/dist`。生产启用 `arspec-web` 或 `Start-ArSpecTwin-Fullstack.ps1`，默认监听回环地址。第三方前端资源本地化，使用 lockfile 时用 `npm ci`。
- 保留标准库 HTTP 遗留门户。白名单脚本无 shell 启动，参数值不得以 `-` 开头，包含负整数。端口可连且进程存活才算就绪。可嵌入门户 CSP `frame-ancestors` 保留 self 和 loopback 例外。
- 运行 ID 使用系统签发的 12 位十六进制，解析路径必须落在对应运行根内。API 只返回仓库相对路径。返回 `dict[str, object]` 的页面端点需声明 `response_model`。
- 只读页面缺数据时 `/status` 返回 200 与 `available=false`、原因及相对路径。详情与下载按 [错误码契约](docs/backend_error_codes.zh.md) 返回阻塞。前端不得重算科学量或伪造数值。 `EXP-AR-v1.0.0` 保留只读隔离。后端保留 mypy `warn_return_any`。

## 5. 行尾与内容身份

保留 `.gitattributes` 的 `* -text` 和 `core.autocrlf=false`。禁止批量行尾转换或 `git add --renormalize`。迁移源码工具时核对产物是否绑定源码字节与路径，并保留必要兼容导入、规范序列化、原子写入和 Windows 分享锁重试。

## 6. 产物边界

原始、处理及标定数据目录，和 `reports/`、`migrations/`、`outputs/`、`runs/` 保存在本地。拟入库的小型结论证据须不超过 1 MB、无受限数据且经用户确认。失败运行保留原因，新计算使用独立运行身份。

## 7. 验证与换机

- 在项目根目录运行项目内 `.venv`，新建时用确认过的 Python 3.12 或 3.13 执行 `-m venv .venv` 和 `.venv/Scripts/python.exe -m pip install -e ".[dev,web]"`；Linux 使用 `.venv/bin/python`。换机按 [环境恢复](docs/ADD_A_HOST.md) 核对依赖、公开数据与冻结产物，旧启动器可能期望准备环境 `.venv-engineering-20261023`。
- 常用检查为 `python -m ruff check .`、`python -m mypy src backend`、定向 pytest 和 `python -m arspectwin.verify`。默认 pytest 临时目录由 `tests/conftest.py` 生成到同级路径并附 PID。若权限限制，显式选用可写、独占的系统临时目录。避免项目内或已损坏的默认临时目录。
- 使用现有五类 marker 隔离本地报告、原始数据、处理产物、PowerShell 或准备环境缺失。实际通过数与跳过、过滤、未执行分别写明。用定向基线和可控输入识别回归，保持既有精度和容差。WorkBuddy 如注入二次临时目录补丁，按原环境要求清空 PYTHONPATH。
- 修改 Markdown 后运行 `python docs/textbook/verify_textbook.py`，并检查本轮链接及公式格式。

## 8. Git 与协作

按 [CONTRIBUTING.md](CONTRIBUTING.md) 使用任务分支，复用已有合适分支，通过 PR 合并到 `main`。保留他人工作，禁止强推、未经授权的历史重写、远端写入或发布。准备提交先检查差异范围和生成文件，按 `<type>: <中文摘要>` 命名；合并前独立审查。

## 9. 执行与收尾

在 [TASKS.md](TASKS.md) 维护当前状态。每一轮在 [todo.md](tasks/todo.md) 追加六项：改动、能力、命令与结果、科学影响、已知问题与未运行项、接续计划。向项目负责人报告分支与 HEAD、工作树、远端状态、实测证据、关键决定和未闭合风险。长期任务另留可恢复检查点，保留历史记录。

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
