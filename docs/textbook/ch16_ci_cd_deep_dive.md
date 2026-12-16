# 第 16 章｜CI/CD 深度解析：科研代码的自动化“第三方公证人”

> [← 上一章：第 15 章 面向科研的离线全栈工作台设计与安全工程](./ch15_offline_fullstack_workbench.md) · [返回总目录](./README.md) · [下一章：第 17 章 面向严肃科研软件的编程智能体治理体系 →](./ch17_agentic_engineering_governance.md)

---

## 本章学习目标与学科坐标

- **学科定位**：软件工程与 DevOps / CI/CD（持续集成与持续交付）为核心，编程智能体协作治理为支撑。
- **核心问题**：很多物理学或光谱学背景的科研人员在看开源仓库或本项目的文档时，经常看到“CI 全绿”“PR 触发 CI”“CI 过滤 marker”这些术语，却从未系统弄清 **CI 到底是什么、它在云端到底执行了什么、为什么科研代码比普通商业脚本更需要 CI、以及如何防止人或 AI 偷偷削弱 CI 检查**。
- **学完本章后你将掌握**：
  1. 持续集成（Continuous Integration, CI）与持续交付（Continuous Delivery, CD）的本质定义、运行机制与核心术语（Runner、Workflow、Job、Step、Matrix、Artifact）；
  2. 科研软件面临的四大隐性腐化风险，以及“洁净室自动第三方公证人”如何根治“在我电脑上能跑”的顽疾；
  3. 逐行读懂 ArSpecTwin 的真实 CI 配置 `.github/workflows/ci.yml`（触发策略、并发取消、`quality`/`frontend`/`full` 三作业设计）；
  4. 解决科研仓库特有的核心矛盾：**原始截面数据受版权禁入库、历史模拟报告上 GB 不入库，云端无数据 CI 怎么跑通 3000+ 测试？**（剖析 `tests/conftest.py` 与 5 类 `pytest marker` 隔离）；
  5. 高阶工程防御：**用单元测试去测试 CI 自身**（精读 `tests/test_engineering_configuration.py`，拆解著名的 YAML 1.1 `'on'` 布尔陷阱）；
  6. 本地一键等价质量门禁 `arspec-verify`（`src/arspectwin/verify.py`）与 Windows 环境排坑实战。

---

## 16.1 CI/CD 到底是什么？从“在我电脑上能跑”讲起

### 16.1.1 一个每个课题组都经历过的噩梦

设想一个非常真实的科研场景：
- 博士生甲在自己的 Windows 笔记本上改完了 Ar I 宽波段自吸收模块，顺手跑了两个自己写的脚本，图画出来很好看，于是把代码推送到主分支；
- 三天后，硕士生乙在课题组的 Linux 服务器上拉取最新代码准备跑反演，结果刚导入包就报 `ModuleNotFoundError`（甲在全局 Python 装了个包，却忘了写进 `pyproject.toml`）；好不容易补装完，又在某处报 `TypeError`（甲本地用的是 Python 3.13 新语法，服务器是 Python 3.12）；等终于跑起来，发现半年前别人写好的 M2 速率核验函数因为甲改了一个默认参数而悄悄算偏了 3%，而甲根本没跑旧测试！

这种灾难在没有自动化验证的科研代码库里几乎每周都在上演。传统做法靠“口头叮嘱大家提交前记得跑测试”，但人总会忘记、赶截止日期、或者只跑自己关心的那个文件——更何况本机环境往往残留着旧缓存、临时文件或全局安装的库，掩盖了真实依赖缺失。

### 16.1.2 持续集成（CI）的严格定义与工作原理

**持续集成（Continuous Integration, CI）**是一种软件工程实践与自动化基础设施，核心思想只有一句话：

> **每当有人向代码仓库提交变更（Push 或开 Pull Request）时，由一台完全空白、与开发者本机隔离的云端虚拟机（Runner），自动拉取最新代码、从零安装声明的依赖、并依次执行全套代码风格检查、静态类型检查、编译构建与自动化测试；只有全部通过，变更才被允许合并进主分支。**

把它类比成实验室物理实验，**CI 就是一台不知疲倦、绝对铁面无私的“洁净室第三方公证人”**：
- 它不在乎你本机装过什么魔改环境；
- 它不会因为“我只改了一行注释，应该没问题”而偷懒跳过类型检查；
- 它把每一次代码变更的验证结果永久绑定到具体的 Git Commit SHA 上，成为可审计的客观证据。

与 CI 常并提的 **CD** 包含两层含义：
- **持续交付（Continuous Delivery）**：保证主分支在任意时刻都处于可打包、可发布（如构建 Python Wheel 或离线前端 `frontend/dist`）的随时交付状态；
- **持续部署（Continuous Deployment）**：自动把通过 CI 的产物推送到生产服务器。对 ArSpecTwin 这类本地运行的科研软件而言，重心在于 **CI（洁净室自动验证）+ 本地可复现构建**，而非自动向公网部署。

### 16.1.3 读懂 GitHub Actions 的五个核心概念

ArSpecTwin 使用 GitHub 官方内置的 CI 引擎 **GitHub Actions**，其配置存放在仓库固定路径 `.github/workflows/ci.yml`。只需掌握五个名词就能看懂全世界 90% 的 CI 配置：

| 术语 | 中文含义 | 在 ArSpecTwin 中的对应实例 |
|---|---|---|
| **Workflow（工作流）** | 一整套自动化流程的 YAML 声明文件 | `.github/workflows/ci.yml`（名称 `CI`） |
| **Event / Trigger（触发器）** | 什么事件会唤醒这套流水线 | `push`（仅限 `main`）、`pull_request`、`workflow_dispatch`（手动） |
| **Runner（执行器）** | 云端临时分配的全新虚拟机 | `ubuntu-latest`（每次运行结束即销毁，保证绝对干净） |
| **Job（作业）** | 工作流内可**并行执行**的独立任务块 | `quality`（Python 后端与物理库）、`frontend`（React 前端）、`full`（手动全集） |
| **Step（步骤）** | 单个 Job 内**按顺序执行**的命令或插件动作 | `checkout` → `setup-python` → `pip install` → `ruff` → `mypy` → `pytest` |

![图 16.1 ArSpecTwin 小计算核与全栈薄适配架构及 CI 质量门禁全景](./figures/png/tb11_architecture_and_ci_pipeline.png)

---

## 16.2 科研软件为什么比普通商业项目更需要 CI？

许多人误以为“CI 是互联网大厂写 Web 应用才用的，我们搞物理计算的几个人写写脚本用不着”。事实恰恰相反——**科研软件对静默数值错误的容忍度远低于普通业务软件**：

1. **物理回归极其隐蔽**：Web 按钮点不动肉眼一眼可见；而如果你在重构 `spectra/coordinates.py` 时不小心把空气–真空 Jacobian 写反了倒数（ArSpecTwin D2 开发中真实发生过！见 `tasks/todo.md` 543 行），光谱图看起来依然是一条光滑漂亮的峰，只是积分面积悄悄偏了 $0.05\%$ 。唯有 CI 自动运行数百个数值守恒测试和金样本测试，才能在合并前立刻捕获；
2. **跨平台与版本漂移**：科研人员常在 Windows 笔记本开发，而在 Linux 集群或不同 Python 小版本（3.12 vs. 3.13）上跑计算。Windows 文件系统大小写不敏感、路径分隔符为 `\`、行尾可能为 CRLF，而 Linux 严格区分大小写且用 `/`。在 Ubuntu Runner 上运行 CI，能第一时间暴露硬编码 Windows 路径或大小写笔误；
3. **多学科协作与 AI 代理防线**：当人类研究者和多个编程智能体（Agent）轮流接手一个拥有 386+ 源文件、3000+ 测试的大型科研仓库时，没有人能在大脑里记住全部模块边界。CI 配合 `ruff`、`mypy strict` 与回归测试套件，构成防止任何一方意外破坏全局契约的硬底线。

---

## 16.3 逐行解剖 `.github/workflows/ci.yml`

下面我们把 ArSpecTwin 真实的 `.github/workflows/ci.yml`（共 76 行）分段拆开，讲透每一行背后的工程权衡。

### 16.3.1 触发策略与并发控制（第 1–24 行）

```yaml
name: CI

'on':
  push:
    branches: [main]
    paths-ignore:
      - 'docs/**'
      - '**/*.md'
      - '.gitignore'
      - '.gitattributes'
  pull_request:
  workflow_dispatch:

concurrency:
  group: ci-${{ github.ref }}
  cancel-in-progress: true
```

这里暗藏了 **四处极有含金量的工程细节**：
1. **为什么 `'on'` 加了单引号？** 在 YAML 1.1 规范中，不加引号的裸词 `on`、`off`、`yes`、`no` 会被解析器自动转换成布尔值 `True` / `False`！虽然 GitHub Actions 自身的解析器做了特殊兼容，但用 Python `PyYAML` 读取该文件检查配置时就会中招（16.5 节详述）。给 `'on'` 加上单引号彻底消灭歧义；
2. **为什么 `push` 只限 `main` 且带 `paths-ignore`？** 私有仓库的 GitHub Actions 免费分钟数是有限额的。如果每次在开发分支 `push` 改个文档就跑 20 分钟双 Python 版本全量测试，很快会耗尽额度。因此策略设计为：
   - 所有 **Pull Request（`pull_request`）一律全量触发**（无论改什么分支，合并进 `main` 前必须过门禁）；
   - `push` 仅监控 `main`，且纯文档改动（`docs/**`、`**/*.md`）跳过重跑；
   - 保留 `workflow_dispatch`，允许维护者在 GitHub 网页端一键手动触发；
3. **为什么配置 `concurrency`？** 假设你在 PR 分支上刚推了 commit A，10 秒后发现少写个注释又推了 commit B。没有并发取消时，两轮流水线会同时占用 Runner 跑满全部时间；开启 `cancel-in-progress: true` 后，同一分支（`github.ref`）的新运行会自动中止过时的旧运行，既省时又省算力。

### 16.3.2 作业一：`quality`（Python 物理核心与后端质量门禁，第 27–46 行）

```yaml
  quality:
    runs-on: ubuntu-latest
    timeout-minutes: 90
    strategy:
      fail-fast: false
      matrix:
        python-version:
        - '3.12'
        - '3.13'
    steps:
    - uses: actions/checkout@v4
    - uses: actions/setup-python@v5
      with:
        python-version: ${{ matrix.python-version }}
        cache: pip
    - run: python -m pip install -e ".[dev,web]"
    - run: python -m ruff check .
    - run: python -m mypy src backend
    - run: python -m pytest tests/test_backend_*.py -q
    - run: python -m pytest -m "not local_reports and not local_raw_data and not local_processed_data and not requires_pwsh and not requires_prepared_venv" --cov=arspectwin --cov-report=term-missing
```

注意这 5 个 `run` 步骤构成了一座**由快到慢、由静态到动态的漏斗型防线**：

| 层次 | 命令 | 耗时量级 | 拦截什么错误？ |
|---|---|---|---|
| **第 0 层：洁净室安装** | `pip install -e ".[dev,web]"` | ~20 s | 漏写依赖进 `pyproject.toml`、包元数据损坏、版本冲突 |
| **第 1 层：静态代码风格与常见缺陷** | `ruff check .` | ~1 s | 语法错误、未用导入、潜在 Bug（`B` 规则）、过长行（>100 字符）、可简化逻辑（`SIM`） |
| **第 2 层：严格静态类型检查** | `mypy src backend` | ~15 s | `strict = true` 下的一切类型不匹配、漏判 `None`、未标注返回值、`backend` 未显式 `cast` 的 `Any` 泄漏 |
| **第 3 层：后端专项快速回归** | `pytest tests/test_backend_*.py -q` | ~15 s | FastAPI 路由、200/409 缺数据契约、路径穿越/脱敏、CSP 回环守卫、宽波段模拟 API |
| **第 4 层：全库过滤测试 + 覆盖率** | `pytest -m "not local_reports ..." --cov=arspectwin` | ~10–15 min | 3,000+ 物理/仪器/反演/契约/端到端回归，并输出逐文件未覆盖行号报告 |

另外留意 `strategy.matrix` 与 `fail-fast: false`：
- `pyproject.toml` 声明支持 `requires-python = ">=3.12,<3.14"`，矩阵策略会自动并行拉起两台 Ubuntu 虚拟机分别用 Python `3.12` 和 `3.13` 跑全套流程；
- `fail-fast: false` 表示即使 `3.12` 挂了，也不强行掐断 `3.13`，让你一次看到两个版本的完整诊断信息，避免“修好 3.12 再发现 3.13 还有坑”的往返折腾。

### 16.3.3 作业二与作业三：`frontend` 与手动 `full`（第 48–76 行）

- **`frontend` 作业**（与 `quality` 并行运行，互不阻塞）：使用 Node 22，在 `frontend/` 下依次执行：
  1. `npm ci`（**Clean Install**）：严格按照锁文件 `frontend/package-lock.json` 安装逐字节一致的依赖树，如果 `package.json` 与锁文件不一致直接报错（而 `npm install` 会偷偷升级小版本并改写锁文件，不适合 CI！）；
  2. `npm run lint`（`oxlint`，见 `frontend/package.json`）：检查 React Hook 依赖、Effect 状态设置告警等（项目历史提交 `61964ad` 专门清零了 15 条 `set-state-in-effect` 告警）；
  3. `npm run build`（`tsc -b && vite build`）：先由 TypeScript 编译器校验全部前端类型，再用 Vite 打包产出纯离线静态资源到 `frontend/dist`。
- **`full` 作业**（`if: github.event_name == 'workflow_dispatch'`）：平时 PR 不触发，仅在维护者手动触发时运行未加 `-m` 过滤的 `python -m pytest -ra`，专门用于盘点在无数据洁净室环境下哪些用例被 `conftest.py` 标记为 `skipped` 以及跳过原因清单，确保跳过集合本身透明可控。

---

## 16.4 破解科研软件 CI 最大难题：本地大产物与云端无数据隔离

普通 Web 项目的 CI 很简单：所有测试数据都能塞进几 KB 的 mock JSON 里随代码入库。但**真实科研软件存在一个结构性矛盾**：
1. 原始碰撞截面数据（如 LXCat NGFSRDW / Puech 原始文本）受数据库条款限制**禁止再分发**，绝不能提交到 GitHub 仓库（`.gitignore` 忽略 `data/raw/`、`data/processed/`、`data/calibration/`）；
2. 历史五温度 1080 点库、曝光包与反演产物（`reports/`）体积高达数百 MB 乃至数 GB，同样不能入库；
3. 但本地开发机上确实有 ~330 个测试用例需要校验这些真实数据与历史报告！如果不做任何隔离，把仓库推到 GitHub 后，CI 必然满屏飘红（224+ 个用例因找不到 `reports/` 失败），很快就会让团队对 CI 红灯“脱敏”，失去质量门禁的意义。

ArSpecTwin 在 2026-12-02 阶段（任务 B3）用 **`pytest` 自定义 marker + `tests/conftest.py` 动态载荷检测**优雅地解决了这一矛盾。精读 `pyproject.toml` 与 `tests/conftest.py`：

1. **在 `pyproject.toml` 注册 5 类语义化标记**（开启 `--strict-markers`，防止拼错 marker 名静默失效）：
   - `local_reports`：依赖不入库的 `reports/` 科研产物；
   - `local_raw_data`：依赖不入库的 `data/raw/` 原始导出；
   - `local_processed_data`：依赖不入库的 `data/processed/` 处理快照；
   - `requires_pwsh`：依赖 Windows PowerShell 启动脚本环境；
   - `requires_prepared_venv`：依赖历史硬编码目录联接 `.venv-engineering-20261023`。
2. **在 `tests/conftest.py` 拒绝把空占位目录误判为“已有数据”**：
   ```python
   # tests/conftest.py
   def _has_payload(path: Path) -> bool:
       """Placeholder-only directories do not count as usable local artifacts."""
       if not path.is_dir():
           return False
       try:
           return any(child.is_file() and child.name != ".gitkeep" for child in path.rglob("*"))
       except OSError:
           return False
   ```
   早期版本只判断 `path.is_dir()`，结果新克隆的仓库因为保留了 `reports/.gitkeep` 占位文件而被误判为“有本地报告”，导致整批用例直接崩溃。`_has_payload` 显式排除 `.gitkeep`，确保只有真实非空数据存在时才运行对应测试。
3. **双层协同机制**：
   - 在云端 CI 的 `quality` 作业中，通过 `-m "not local_reports and not local_raw_data and ..."` 在收集阶段直接 `deselected`（不选入）这些用例，保证洁净室 3,000+ 无私有数据依赖的测试严格以 **0 failed** 通过；
   - 在普通开发机或手动 `full` 作业不加 `-m` 时，`pytest_collection_modifyitems` 钩子自动把缺数据的用例标为带明文原因的 `skipped`，**把“缺少本地科研产物”和“代码改坏导致回归失败”在报告中彻底分开**！

同时牢记一条纪律（见 `AGENTS.md` §7）：**绝不能用“CI 绿了”冒充“依赖本地大报告的历史科研产物已经全部复现”**——CI 证明的是洁净室源码、物理单测、合成夹具、契约与前后端构建无回归；真实大报告复现仍须在具备完整数据的开发机单独运行并记录真实计数。

---

## 16.5 给 CI 本身写单元测试：防静默弱化与 YAML 1.1 陷阱

写好了 `.github/workflows/ci.yml` 就高枕无忧了吗？在多人协作或引入编程智能体（Agent）后，常发生一种极其隐蔽的工程退化：
- 某位开发者（或某个急于交付的 AI 代理）发现自己改的代码过不了 `mypy` 或 `ruff`，为了“让 PR 变绿”，顺手去把 `ci.yml` 里的 `mypy` 步骤删了，或者把 `pull_request` 触发器改窄了！如果审查者没逐行盯 `ci.yml` 的 diff，整套质量门禁就在不知不觉中被架空了。

ArSpecTwin 采用了一种极其老道的防御技术——**配置自守护测试**（精读 `tests/test_engineering_configuration.py`）：

```python
# tests/test_engineering_configuration.py
def test_ci_uses_literal_event_key_and_retains_existing_checks():
    # BaseLoader avoids YAML1.1 converting unquoted `on` to a Python boolean.
    workflow = yaml.load(
        (ROOT / ".github/workflows/ci.yml").read_text("utf-8"), Loader=yaml.BaseLoader
    )
    assert "on" in workflow, "GitHub Actions requires the literal 'on' event key"
    assert set(workflow["on"]) == {"push", "pull_request", "workflow_dispatch"}
    job = workflow["jobs"]["quality"]
    assert job["strategy"]["matrix"]["python-version"] == ["3.12", "3.13"]
    assert [s["run"] for s in job["steps"] if "run" in s] == [
        'python -m pip install -e ".[dev,web]"',
        "python -m ruff check .",
        "python -m mypy src backend",
        "python -m pytest tests/test_backend_*.py -q",
        'python -m pytest -m "not local_reports and not local_raw_data and not '
        'local_processed_data and not requires_pwsh and not requires_prepared_venv" '
        "--cov=arspectwin --cov-report=term-missing",
    ]
```

精读这短短二十行代码，能学到两堂价值千金的软件工程课：
1. **YAML 1.1 “挪威问题（Norway Problem）”实战教学**：在 YAML 1.1 标准中，国家代码 `NO` 以及开关词 `on`/`off`/`yes`/`no` 都会被 `yaml.safe_load` 自动转为布尔值 `False`/`True`。如果你在 `ci.yml` 写了不带引号的 `on:`，用 `yaml.safe_load` 解析出来的字典键是布尔值 `True` 而不是字符串 `"on"`！这里显式使用 `yaml.BaseLoader`（将全部标量保持为原始字符串），并强制断言字符串键 `"on"` 存在；
2. **契约锁定门禁本身**：精确断言 `quality`、`frontend`、`full` 三个作业的每一个 `run` 命令与 Python 版本矩阵，以及用 `git check-ignore --no-index` 验证临时测试输出目录家族 `.pytest-*` 被 `.gitignore` 严格忽略。任何人想要调整或删减 CI 步骤，必须同时显式修改守护测试并说明理由，在 PR diff 中一目了然，彻底堵死“悄悄弱化门禁”的后门。

---

## 16.6 本地一键等价门禁与跨平台排坑实录

等推送到 GitHub 上排 15 分钟队才发现少了个空行或漏了个类型注解，会极大拖慢开发节奏。因此良好的 CI 体系必须配有一条**本地一键等价验证入口**。

ArSpecTwin 在 `pyproject.toml` 注册了 `arspec-verify = "arspectwin.verify:main"`（实现见 `src/arspectwin/verify.py`），在本地按与 CI 完全一致的顺序串行执行 5 步快速门禁：
1. `python -m ruff check .`
2. `python -m mypy src backend`（提前设置 `MYPYPATH=src` 确保与安装态一致）
3. `python -m pytest tests/test_backend_*.py -q`
4. `npm run lint`（Windows 自动选用 `npm.cmd`）
5. `npm run build`

同时，仓库历史演进在 Windows 本机跑全量测试时留下过 **两个极具代表性的真实排坑案例**，值得每一位科学计算工程师铭记：

- **案例 A：损坏的系统临时目录与并发 `--basetemp` 冲突**（见 `tests/conftest.py::pytest_configure`）：
  - 本机 Windows 默认临时目录 `%TEMP%\pytest-of-15418` 权限损坏（`WinError 5`），而把 `--basetemp` 放进仓库内部又会触发沙箱 `shutil.rmtree` 缺陷（`Errno 123`）；
  - 最初在 `pyproject.toml` 中固定 `--basetemp=../pytest-tmp-arspectwin` 解决了单进程问题，但当两个 `pytest` 进程并发运行时，后启动的进程会清空公共目录，把先启动进程的 `tmp_path` 删掉导致 `FileExistsError`；
  - 最终优雅解法：在 `conftest.py::pytest_configure` 中动态注入进程 ID 后缀 `pytest-tmp-arspectwin-{os.getpid()}`，既避开损坏系统目录和仓库内沙箱缺陷，又实现多进程完全隔离，且保留命令行显式 `--basetemp` 的最高优先级！
- **案例 B：宿主机 `HTTP_PROXY` 环境变量污染回环 HTTP 测试**（见 `docs/project_status.zh.md` 2026-12-06 记录）：
  - 全量回归时，61 条访问 `http://127.0.0.1:<port>` 的回环 HTTP 测试突然集体返回 `400 Bad Request`；
  - 原因不是代码有 Bug，而是开发机挂了系统代理（`HTTP_PROXY`），Python `urllib`/`httpx` 把发往 `127.0.0.1` 的本地测试请求也转发给了代理服务器！清空代理并设置 `NO_PROXY=127.0.0.1,localhost` 后，22 个回环测试文件立即 **263 passed / 0 failed**。这说明：遇到大面积异常测试失败时，先用确定性手段排查环境因素，绝不可草率修改源码或测试断言。

---

## 16.7 动手实验：`lab16_ci_audit_walkthrough.py`

请运行本章配套实验脚本 [lab16_ci_audit_walkthrough.py](./labs/lab16_ci_audit_walkthrough.py)：

```powershell
.venv\Scripts\python.exe docs/textbook/labs/lab16_ci_audit_walkthrough.py
```

实验内容与观察要点：
1. 亲自对比 `yaml.safe_load` 与 `yaml.BaseLoader` 解析带引号 `'on':` 与裸 `on:` 的行为差异（重现 YAML 1.1 布尔键陷阱）；
2. 解析仓库真实 `.github/workflows/ci.yml`，打印所有触发事件、`paths-ignore` 列表、Job 矩阵与完整步骤清单，并与 `pyproject.toml` 注册的 5 个 `pytest marker` 对账；
3. 检测本机 `reports/`、`data/raw/`、`data/processed/` 是否包含除 `.gitkeep` 外的真实载荷，模拟 `conftest.py::_has_payload` 的收集期隔离判断逻辑。

---

## 16.8 习题与思考题

1. **概念辨析**：用自己的话向一位从未接触过软件工程的物理系同学解释：什么是 CI？它和“我写完代码在自己电脑上点一下运行”有哪三个本质区别？
2. **触发策略分析**：查阅 `.github/workflows/ci.yml`，假设你只修改了 `docs/textbook/ch16_ci_cd_deep_dive.md`：
   - 当你把该修改推到新分支并提交 PR 时，CI 会触发吗？为什么？
   - 当该 PR 被合并（`push`）到 `main` 分支时，CI 会触发吗？为什么？
   - 如果你在同一个 PR 中同时新增了 `docs/textbook/labs/lab16_ci_audit_walkthrough.py`（`.py` 文件），`push` 到 `main` 时会触发吗？（提示：核对 `paths-ignore` 规则！）
3. **依赖可复现性**：解释为什么 `.github/workflows/ci.yml` 的 `frontend` 作业使用 `npm ci` 而不是 `npm install`？如果有人手动改了 `frontend/package.json` 却忘了更新 `package-lock.json`，这两条命令的表现有什么不同？
4. **科研测试隔离设计**：假如你正在接手一个计算流体力学（CFD）科研项目，仓库里有 50 个依赖 10 GB 网格文件的测试和 200 个纯数学单元测试。参照 `tests/conftest.py` 的设计，写出你需要注册的 `pytest` marker、目录载荷判定函数以及 CI 中的 `-m` 过滤命令。
5. **配置自守护**：如果在 `tests/test_engineering_configuration.py` 中去掉对 `mypy src backend` 的断言，会带来什么风险？反过来，如果把所有命令行参数都写死在测试里，日常维护 CI 时又会带来什么权衡？应该锁定哪些不变量、放开哪些细节？
6. **排坑诊断**：假设你在实验室 Windows 电脑上跑 `pytest tests/test_backend_hardening.py` 时收到 `HTTP 502` 或 `400`，而在同事没开代理的电脑上全绿。请写出排查与隔离环境变量（`HTTP_PROXY` / `HTTPS_PROXY` / `NO_PROXY`）的 PowerShell 诊断命令。

---

## 16.9 参考文献

1. Humble, J., & Farley, D. (2010). *Continuous Delivery: Reliable Software Releases through Build, Test, and Deployment Automation*. Addison-Wesley. (CI/CD 领域奠基专著)
2. Wilson, G., et al. (2014). *Best Practices for Scientific Computing*. PLoS Biology, 12(1), e1001745. (科研软件自动化测试与版本控制经典指南)
3. GitHub Docs. *Workflow syntax for GitHub Actions* (`on`, `paths-ignore`, `concurrency`, `strategy.matrix`).
4. YAML 1.1 / 1.2 Specification — Boolean scalar resolution ("The Norway Problem") 与 PyYAML `BaseLoader` 文档。
5. ArSpecTwin 源码与配置：`.github/workflows/ci.yml`、`tests/test_engineering_configuration.py`、`tests/conftest.py`、`pyproject.toml`、`src/arspectwin/verify.py`、`frontend/package.json`。

---

> [← 上一章：第 15 章 面向科研的离线全栈工作台设计与安全工程](./ch15_offline_fullstack_workbench.md) · [返回总目录](./README.md) · [下一章：第 17 章 面向严肃科研软件的编程智能体治理体系 →](./ch17_agentic_engineering_governance.md)
