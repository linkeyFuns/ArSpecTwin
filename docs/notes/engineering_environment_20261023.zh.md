# 隔离开发环境修复与安装边界

2026-10-23，第170步。[English](engineering_environment_20261023.en.md)。

## 结论

新建了独立的 `.venv-engineering-20261023`，修复了pytest元数据及构建后端缺失。
隔离开发环境已恢复为editable模式；此外，wheel 的源码树相对来源通过发行包资源布局
兼容，72项安装态定向回归全通过。313源文件mypy通过。原`.venv`未替换，冻结Python
R1已完成。本报告记录R2渐进实施：第166步完成确定性渲染适配层，第167–169步完成
pixel-ridge、summary-ridge和branch-ablation版本化重放及来源/数值篡改拒绝。R2在冻结保存产物重放范围内完成；
第170步另验证当前模块普通wheel安装态31项定向回归通过。全库和跨平台仍未验证。

## 环境与版本

使用同一系统Python 3.13.15。核心依赖与原环境相同，包括NumPy 2.5.3、SciPy 1.18.1、
Matplotlib 3.11.1、Pydantic 2.13.5；pytest按原实际导入版本8.4.2恢复规范安装。
新补齐setuptools 84.2.1、wheel 0.48.0；pip为25.3。原项目依赖范围及质量规则不改。

[约束快照](../../reports/engineering_environment_20261023_v0.1.0/constraints.txt)固定本机
版本，不是跨平台锁文件；构建依赖解析后补记其实际版本。安装源显式为官方PyPI，
下载URL与归档SHA256保存在pip安装报告中。未自动切换默认启动器或原环境。
环境可丢弃重建，不作为科研来源或提交内容；无需激活，直接调用其解释器。

创建时ensurepip受系统临时目录权限阻止，经平台审批重试成功；没有修改系统权限。
随后安装、离线构建和editable安装使用同样的平台审批，没有发布或推送。

## 实际验证与失败

| 模式/检查 | 结果 | 边界 |
|---|---|---|
| 新环境pip check | 通过 | pytest元数据和依赖关系完整 |
| 普通wheel构建、安装版CLI --help | 通过 | 仅证明构建与CLI启动，不代表全部功能可用 |
| 初版普通wheel安装后的72项测试 | 57通过、1失败、14setup error、0跳过 | 原始失败留档，暴露浏览器驱动路径假设 |
| 首轮驱动布局修复后浏览器测试 | 8通过、7失败 | 失败暴露计划作业本身锁定的源码树文件；中间证据保留 |
| 第二版普通wheel安装后的浏览器测试 | 15通过，23.31秒 | 安装目录驱动、计划模块来源及工作流均存在 |
| 第二版普通wheel安装后的原72项定向回归 | 72通过，34.26秒，0失败/错误/跳过 | 使用独立 `--prefix` 安装树，不覆盖开发环境 |
| editable开发模式既有72项 | 全通过，26.81秒 | 原始安装失败及后续修复回归分别保留 |
| 新环境mypy src | 313源文件通过 | 非运行验收 |
| 两个工程配置/HTTP测试文件Ruff | 通过 | 未重跑全库Ruff |
| wheel及最初安装副本的Python源码 | 313文件与工作区逐字节一致 | 构建无源码篡改，不意味着wheel字节级可复现 |

所有命令在项目根目录执行。关键验证命令：

```powershell
.\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pip check
.\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pip --isolated --disable-pip-version-check wheel --no-index --no-deps --no-build-isolation --wheel-dir reports/engineering_environment_20261023_v0.1.0/wheels .
.\\.venv-engineering-20261023\\Scripts\\arspec.exe --help
# 普通安装模式；退出1，不能省略其失败记录
.\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_engineering_configuration.py tests/test_m1_exposure_browser.py tests/test_m1_ridge.py tests/test_temperature_population_grid.py tests/test_temperature_rate_bundle.py -q --tb=short --junitxml=reports/engineering_environment_20261023_v0.1.0/installed-tests.xml --basetemp .pytest-engineering-env-tests-20261023
# 切为项目既有开发模式；不安装/升级其他依赖
.\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pip --isolated --disable-pip-version-check install --no-index --no-deps --no-build-isolation --report reports/engineering_environment_20261023_v0.1.0/editable-install.json -e .
.\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_engineering_configuration.py tests/test_m1_exposure_browser.py tests/test_m1_ridge.py tests/test_temperature_population_grid.py tests/test_temperature_rate_bundle.py -q --tb=short --junitxml=reports/engineering_environment_20261023_v0.1.0/editable-tests.xml --basetemp .pytest-engineering-editable-tests-20261023
.\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m mypy src
```

最终 wheel 验证使用报告目录中的独立 `installed-prefix-v4`：将其
`Lib/site-packages`置于`PYTHONPATH`后，执行同一72项命令，结果记录于
`installed-regression-tests-final.xml`。editable环境在测试后恢复，且`pip check`
重新通过。机器凭据包含本次 wheel SHA256及各命令结果。

## 安装布局问题与修复

`src/arspectwin/platform/m1_exposure_browser.py:99`以
`Path(__file__).resolve().parents[3] / "workflows/serve_exposure_browser.py"`
绑定启动工作流。源码树中该表达式指向项目根目录，普通安装中却指向新环境的
`Lib/workflows`，因此FileNotFoundError发生在浏览器初始化阶段。失败XML已保留。

定位后发现不止一个源码树路径假设：浏览器绑定
`workflows/serve_exposure_browser.py`；计划作业也绑定
`src/arspectwin/simulate/m1_exposure_job_bundle.py` 和
`workflows/planned_exposure_jobs.py`。直接改这些已被冻结的Python源会改变历史来源身份。

因此只改 `pyproject.toml` 的发行资源清单：把上述三个原始文件放到Windows的
`Lib/workflows` 与 `Lib/src/arspectwin/simulate`，并放到Python 3.12/3.13的Unix
`lib/pythonX.Y/...`层级，使旧版路径表达式在相应安装布局中解析到原字节。wheel
清单核对了九个布局成员；旧浏览器模块SHA256在改动前后
均为 `05fde062084759ed67c69cc8ec09a47fe9e0b4a9239bb584ac1d568f374afbae`。
未更改Python模块、source pin、历史manifest或科研结果，未建立链接，也未跳过测试。

## 重建与后续

新机器可先创建同Python版本的虚拟环境，再用约束快照安装pip、setuptools、wheel，
随后以`--no-build-isolation -c <约束文件> -e ".[dev]"`安装项目；安装源显式设为
`https://pypi.org/simple`。这份快照只在当前Windows/Python组合验证，不承诺跨平台。

R1隔离环境、构建、CLI和安装运行子项均完成（限当前Windows/Python 3.13）。
R2第一切片已显式固定三类报告次序。pixel-ridge拥有独立v2重放sidecar；summary/branch
父链的新版重放仍待接入。旧算法与父manifest保持不动。
已观察到summary报告也按metrics插入顺序输出，branch-ablation另依赖arms次序，不能
只修pixel-ridge后宣称整链完成。旧协议哈希不符仍需单独追溯，不重签旧清单。

## R2第一切片：固定报告顺序

核对冻结消费者后确认，v1像素岭回归和summary-ridge按`metrics.items()`生成双语报告；
branch-ablation按`arms.items()`输出模型顺序。JSON规范写出会排序对象键，和旧报告创建时的
插入顺序不同。旧summary和branch回放因此沿调用链首先在pixel-ridge报告字节比较处失败，
错误为`ValueError("learning report mismatch")`；manifest来源/数组检查位于该比较之前并非
故障原因。v1模块由source records固定，故本切片不改旧模块、来源记录、父manifest或既有报告。

新增`src/arspectwin/learn/m1_ordered_reports_v2.py`作为版本化适配层，对三个报告家族显式
重排`metrics`或配置定义的`arms`，再调用冻结渲染器。配套13个回归检查验证反转JSON键序仍稳定、
split/arm次序符合声明、缺项报错、分数变化反映到报告，以及六份保存的中英文报告仍逐字节复现。
测试结果：13 passed；定向Ruff通过；单文件mypy通过。命令/机器JUnit见
[R2执行证据](../../reports/engineering_environment_20261023_v0.1.0/r2-ordered-reports-v2-final.xml)。

此适配器随后已接入独立的新版本重放产物，具体见下方pixel-ridge与summary-ridge切片。
不改写旧产物，不重签旧manifest；G1–G3仍未批准，T4/T5未执行，也没有新增正式科研计算或commit/push。

## R2第二切片：pixel-ridge v2重放sidecar

在同一适配模块增加独立产物`m1-ridge-replay-v2.manifest.json`。它固定重放schema、报告顺序、
渲染器源码SHA256、父目录名和父v1 manifest SHA256，以及两份新报告哈希。创建前先将父运行目录
复制到系统临时目录，在副本中按`SPLITS`顺序重建两种语言的旧报告，只更新副本里的报告哈希，
再运行未改动的`validate_m1_ridge`；通过后才写入新的sidecar目录。原运行目录不参与写入。

19项定向回归通过（见[R2 ridge JUnit](../../reports/engineering_environment_20261023_v0.1.0/r2-ridge-replay-v2-final.xml)）：
正常创建/重放成功且父目录全文件hash前后相同；父manifest改动、sidecar报告/渲染器身份改动拒绝；
修改配置来源字节而保留原source pin被拒绝；修改一个有限预测数组值并更新父输出哈希仍由v1数值回放拒绝。
另做突变敏感性检查：临时移除渲染器源码hash比较后，其拒绝测试如预期失败；代码已恢复且全组复跑通过。
Ruff、格式检查、单文件mypy、pip check均通过。首次篡改测试误选NaN位置，经定位改为首个有限值，
验证逻辑未放宽。

## R2第三切片：summary-ridge双父链重放

新增`m1-summary-ridge-replay-v2.manifest.json`，绑定summary父manifest、其引用的pixel-ridge
baseline manifest、适配器源码SHA256、固定split顺序及两份双语报告哈希。验证前先核对summary来源记录
与配置导出的dataset/baseline路径及哈希，再分别验证原baseline；之后将配置、dataset、baseline和summary
产物复制到隔离临时项目镜像，仅重排镜像中的metrics、报告和输出哈希，并调用未修改的
`validate_summary_ridge`。原summary和baseline目录不写入。

24项定向回归通过（[JUnit证据](../../reports/engineering_environment_20261023_v0.1.0/r2-summary-replay-v2-final.xml)）：
新增5项覆盖正常重放且summary/baseline两级原父文件hash不变、summary父manifest及sidecar中baseline父身份篡改拒绝、
固定line-selection来源字节改变而保留旧pin时拒绝，以及更新输出hash后修改真实有限预测值仍被冻结数值回放拒绝。加上既有19项ridge及报告适配器
回归，共24项。Ruff、格式、单文件mypy及pip check均通过。没有触发科学训练、正演或科研数据变更。

## R2第四切片：branch-ablation三层父链重放

新增`m1-branch-ablation-replay-v2.manifest.json`，绑定branch、summary与pixel-ridge baseline三份父manifest，
适配器源码SHA256、配置定义的arm顺序和双语报告哈希。重放时先验证原summary/baseline，再把配置、dataset、
baseline、summary和branch复制到临时项目镜像。镜像内依次规范化baseline与summary报告，再仅重映射branch的
配置/父来源路径并按声明的arm次序重建报告；最后调用未修改的`validate_branch_ablation`，由其重新核算来源、
模型、特征、预测、指标和报告。原始branch/summary/baseline均不写入。

完整v2定向组31项通过（[JUnit证据](../../reports/engineering_environment_20261023_v0.1.0/r2-branch-replay-v2-final.xml)）。
branch用例覆盖正常重放与三层原父目录哈希不变、branch父清单及sidecar baseline身份篡改、renderer身份/报告输出篡改、
固定line-selection来源变化，以及更新输出哈希后的真实数组值篡改。renderer SHA比较符突变使创建时身份验证失败；恢复后
专用身份篡改测试通过，最终全组31 passed，0失败/错误/跳过。定向Ruff、格式、单文件mypy、pip check及receipt JSON均通过。

R2保存产物重放范围完成。全库回归、跨平台执行和远程CI未运行；G1–G3仍未批准，
T4/T5未执行，无科研计算、commit或push。当前wheel安装态验证见下方第170步。
[机器证据](../../reports/engineering_environment_20261023_v0.1.0/execution-receipt.json)记录
初始失败、两轮定位结果、wheel安装态72项通过、editable恢复及未运行项目边界；
原科研T4/T5保持未执行。

## 第170步：当前 v2 模块的普通 wheel 安装态

目标是确认新版本适配器不仅能从源码树运行，也确实进入普通发行包并在安装布局中可执行。
以当前工作树构建 `arspectwin-0.1.0-py3-none-any.whl`，SHA256为
`d769855055b5aad1b49a2f5650c2de9ed7fec84828437aa5fbca7500e7480502`；zip清单含
`arspectwin/learn/m1_ordered_reports_v2.py`。安装到报告目录下独立 `installed-prefix-v5` 后，
通过 `PYTHONPATH`显式指向其`Lib/site-packages`，打印的模块`__file__`确认为该前缀中的已安装文件。

实际测试命令：

```powershell
$env:PYTHONPATH = (Resolve-Path 'reports/engineering_environment_20261023_v0.1.0/installed-prefix-v5/Lib/site-packages').Path
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_m1_ordered_reports_v2.py -q --tb=short --junitxml=reports/engineering_environment_20261023_v0.1.0/r2-installed-wheel-v2-final.xml --basetemp .pytest-r2-installed-wheel-final-20261023
```

结果：31 passed，0 failed，0 error，耗时127.80秒；JUnit记录于
[`r2-installed-wheel-v2-final.xml`](../../reports/engineering_environment_20261023_v0.1.0/r2-installed-wheel-v2-final.xml)。
此前使用`pip install --prefix`时，pip曾尝试卸载虚拟环境中同名editable分发并报告成功。
因此测试完成后立即以离线、无依赖改动的`pip install --no-index --no-deps -e .`恢复原开发模式。
恢复报告为`editable-restore-after-wheel-v4.json`；`arspectwin`及v2模块随后都解析回项目`src/`，
`pip check`输出`No broken requirements found.`。wheel安装报告`installed-wheel-v4-install.json`
及隔离前缀保留供审计。

一次早期构建因系统Temp目录不可写而失败；将pip临时目录限制到报告目录内后构建成功。
未变更依赖、质量门槛或产品源码。本次仅验证当前Windows/Python 3.13的31项v2定向测试；
全库、跨平台及远程CI没有运行。下一步按独立整改计划检查旧协议键及cross-batch上下文迁移差异；
原科研T4/T5、G1–G3状态不变。

## 第171步：协议哈希与 cross-batch context 差异初查

本片为只读追踪，不修改`protocol.json`、`protocol.sha256`、历史shared-design manifest、来源文件或拒绝守卫。
目的是区分来源内容变化、外层序列化字节变化与物理上下文身份变化，避免用重签掩盖差异。

**冻结evaluation protocol：** `protocol.json`当前SHA256为
`d0a946cf0a1c8cdb03d605617b9a372f66d8bad4650883e0bde2208d45a0b5cd`，旁路
`protocol.sha256`声明`dd28c282d7b77f8d9e3c00f8cb26a78a16efa51ee145e2bc43522596600d2cd2`。
协议内15条`source_records`当前全部存在且实际SHA与绑定值匹配；因此现有证据不支持源文件已变化这一解释。
当前文件为compact JSON并以LF结尾，按当前解析对象用`json.dumps(..., ensure_ascii=False, separators=(',', ':')) + LF`
可逐字节复现。冻结函数`freeze_evaluation`写`indent=2`；按当前对象重建得到SHA256
`c4ce49f543aa4ffdba0bf62673ed88ecc84e42b9afc867a0d73092990d1ba3f5`，既不等于当前文件也不等于sidecar。
CRLF差异已排除，但sidecar对应的历史字节及其与当前语义对象的关系未找到，不能称为纯格式问题。

`validate_protocol`只读执行时先被外层哈希守卫拦下。直接调用当前`protocol_context`比较语义字段，
则在冻结pixel-ridge上游验证器处因`ValueError("learning report mismatch")`中止；这个报告排序错误
不是protocol语义不一致的证据，目前还不能定位协议漂移。

**跨批次context：** shared-design基线、扩展批次及已完成follow-up simulation三份manifest均存
`sha256:d9370074bbe5e51d0321ef69f3f3be8f2d7e7405d9deff97aaca68d3b03814af`。四个上下文来源
(source-demo manifest、atomic snapshot、line selection、preview config)绑定SHA逐项相同；当前
`m1_instrument._source_context`从这些哈希重算均得
`sha256:72a01a38b3a2071e83813497e1e1d4960d3f9778a9187468a2f246ca8515b5d8`。follow-up只读
`plan_batch`在`compare_prior_designs`的精确相等检查被拒绝，报`cross-batch physical context mismatch`。
这证明守卫正常，不证明物理条件等价，也不授权绕过。旧ID为什么与当前同输入重算值不同仍未解释。

当前源码显示context ID是四个role到SHA的映射经canonical JSON摘要所得；其实现文件哈希与旧manifest
绑定值相同，所以简单的当前源码变更不足以解释。需继续查找历史manifest/源码/字节副本，或字段后来
更正但未重算ID的证据。尚不进行猜测式守卫放宽。

下一步查找protocol历史字节副本，并追踪四项context字段生成时的来源状态；只有找到可审查的旧→新映射后，
才提出独立版本化重放方案。未改代码及科研产物，未跑全库、T4/T5或远程CI，G1–G3未批准。

### 第172步：历史副本与计划留痕

只读搜索项目`reports/`后，仅找到当前一份冻结`protocol.json`和其sidecar，没有可对照的旧字节副本。
已保存的2026-10-05 batch与follow-up计划记录prior/new/union物理组数量依次为21/4/25及25/4/29，
并明确比较方式是“exact physical identity, not IID independence”。这证明旧计划在当时的保存流程中通过
cross-batch检查，但计划文件没有保存四项context来源哈希在ID生成时的独立快照，无法据此反推出旧ID算法
或输入曾否更正。外层协议哈希和context ID根因继续保持未决；不以旧计划通过替代当前守卫验证。

在当前工作区可查证材料内，protocol历史字节来源已经没有可直接比对副本。后续优先汇总证据链并检查
允许访问的旧日志/安装快照中是否留有源值，不重复盲扫或变更保护数据。若仍无创建时快照，只能将其作为
“历史身份不可复现”问题，设计新的显式版本化迁移/重建并保留旧版本拒绝状态；不得改写旧哈希或把物理
上下文等值保护降级为告警。

### 第173步：安装快照实现版本对照

对比当前源码树、`wheel-source-v2`和`installed-prefix-v2`至`installed-prefix-v5`中的
`src/arspectwin/datasets/m1_instrument.py`，六份文件SHA256均为
`e3c66e404f1e7e0fb12969ecae8f13795b485c91338269711b71621f86517feb`，也等于旧shared-design
manifest绑定的`native_export_implementation`哈希。已保留的工程安装快照中没有一个不同实现版本
可以直接复现旧context ID。此结果不能排除更早且未留存的算法变更，也不能证明源hash记录或context ID
从未被后续更正。

在本工作区目前可检材料下，protocol旧字节及context生成时四项输入值均不可恢复。后续建议不再盲目扩大
本地搜索，而是提出版本化迁移方案供审查：旧protocol保持原样并继续拒绝；新sidecar单独绑定旧protocol
原始实际SHA、声明SHA、迁移schema、重放适配器源码身份及新报告哈希；context差异须经显式字段映射或新建
context身份表示，不允许静默把`source_context_id`等值比较降为警告。若将来取得可信历史副本，再用其证明
原值；若没有，就将旧身份标记为不可复现，只对明确的新版本进行有效重放。此为建议，不是已落地门槛或迁移。

### 第176步：context-v2身份模型首片

按迁移设计仅新增`src/arspectwin/learn/context_identity_v2.py`及其定向测试，未接触旧context或任何manifest。
模型固定四个来源角色和顺序，SHA摘要以版本化canonical JSON为预映像；`source_ref`只作来源提示，不进ID，
并拒绝绝对路径、路径穿越、反斜线及Windows盘符。`ContextIdentityV2`要求schema/hash算法/id/roles均显式提供，
拒绝额外字段且校验所带ID与角色摘要一致；Pydantic模型提供JSON Schema导出。

执行目录：项目根目录`C:\Users\15418\OneDrive\文档\ChatGPT\等离子体模拟平台搭建`。验证命令：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_context_identity_v2.py -q --tb=short
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m ruff check src/arspectwin/learn/context_identity_v2.py tests/test_context_identity_v2.py
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m mypy src/arspectwin/learn/context_identity_v2.py
```

结果依次为5 passed、All checks passed、no issues found in 1 source file；退出码均为0。测试覆盖固定摘要golden值、
身份摘要错配、角色错序、来源路径不参与ID、来源摘要变化导致ID变化、无效SHA/额外字段拒绝和JSON Schema字段。
人工五轴复核：正确性按冻结role顺序计算并验证；可读性局限在单模块；架构仅依赖既有Pydantic/StrictModel；
安全边界校验来源引用而不执行文件访问；性能为固定4项摘要，无循环规模风险。未做独立审查、突变测试、全库测试、
跨平台测试或批次集成。protocol replay sidecar、迁移文件I/O及整库质量仍未验证。

### 第177步：protocol replay sidecar类型模型

新增`src/arspectwin/learn/protocol_replay_v2.py`及定向测试；仅验证数据结构，不读取、写入或迁移文件。
字段覆盖父协议实际/声明SHA、未解决legacy状态、来源记录状态、重放状态/adapter/输入输出与UTC时间。
模型拒绝额外字段、无效SHA、来源状态与SHA不一致、重复来源角色/重放路径、项目根外路径、无效日期，
以及输出覆盖父协议/来源/输入。Pydantic模型可导出JSON Schema。模型无法检测真实路径上的符号链接，
这必须在未来文件I/O边界处理。

执行目录同上。命令：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_context_identity_v2.py tests/test_protocol_replay_v2.py -q --tb=short
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m ruff check src/arspectwin/learn/context_identity_v2.py src/arspectwin/learn/protocol_replay_v2.py tests/test_context_identity_v2.py tests/test_protocol_replay_v2.py
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m mypy src/arspectwin/learn/context_identity_v2.py src/arspectwin/learn/protocol_replay_v2.py
```

结果：11 passed；Ruff All checks passed；mypy no issues found in 2 source files；退出码均为0。手工五轴复核：
状态/hash一致性和非覆盖条件有显式验证；模型独立置于`learn`模块；只用现有Pydantic；路径仅做语法
校验且未误称为真实路径安全；输入为有界字段而无计算热点。测试未覆盖全库/跨平台/文件系统符号链接，
没有独立审查及突变测试。

### 第178步：只读加载 replay sidecar

新增`load_protocol_replay_sidecar`供只读审计加载既有sidecar。加载时验证父协议、来源、输入、输出的当前SHA；解析
引用路径并拒绝项目根外目标；拒绝输出与父协议/来源/输入解析到同一文件。保留声明SHA与实际SHA不一致的legacy
状态，不调用冻结验证器、不写入文件、不执行迁移。

执行目录：项目根目录`C:\Users\15418\OneDrive\文档\ChatGPT\等离子体模拟平台搭建`。验证命令：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_context_identity_v2.py tests/test_protocol_replay_v2.py -q --tb=short --basetemp .pytest-protocol-replay-readonly-final3-20261023
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m ruff check src/arspectwin/learn/context_identity_v2.py src/arspectwin/learn/protocol_replay_v2.py tests/test_context_identity_v2.py tests/test_protocol_replay_v2.py
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m mypy src/arspectwin/learn/context_identity_v2.py src/arspectwin/learn/protocol_replay_v2.py
```

结果：16 passed（2.83秒）；Ruff All checks passed；mypy no issues found in 2 source files；退出码0。Windows当前账户
无法创建真实符号链接（WinError 1314），越界解析分支以替身测试覆盖；真实Windows符号链接行为、全库和跨平台验证未做。

### 第179步：只读 protocol replay 审计报告接口

新增`ProtocolReplayAuditReport`及`inspect_protocol_replay_sidecar`。接口调用第178步加载器，返回sidecar相对路径、
父协议实际/声明SHA、legacy状态、replay状态、来源matched/missing/mismatched计数及角色列表、当前核验文件数。
`audit_completed`仅表示sidecar声明状态和文件绑定已完成核对；来源missing/mismatched仍会如实报告，不表示旧协议或科学结果有效。报告留在内存中，
不会写入文件。仓库未发现真实v2 sidecar，因此未运行真实来源审计。

执行目录：项目根目录`C:\Users\15418\OneDrive\文档\ChatGPT\等离子体模拟平台搭建`。验证命令：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_context_identity_v2.py tests/test_protocol_replay_v2.py -q --tb=short --basetemp .pytest-protocol-audit-final2-20261023
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m ruff check src/arspectwin/learn/context_identity_v2.py src/arspectwin/learn/protocol_replay_v2.py tests/test_context_identity_v2.py tests/test_protocol_replay_v2.py
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m mypy src/arspectwin/learn/context_identity_v2.py src/arspectwin/learn/protocol_replay_v2.py
```

结果：18 passed（2.89秒）；Ruff All checks passed；mypy no issues found in 2 source files；退出码0。另先运行新增审计
测试确认RED（导入接口不存在），后实现转绿。没有运行全库测试、CLI验收、真实sidecar审计或跨平台验证。

### 第180步：只读 protocol replay CLI

在`src/arspectwin/cli.py`新增`audit protocol-replay`子命令，调用第179步的只读API，将审计报告以JSON输出到stdout；
命令不接受输出文件参数，核验失败时stderr给出原因并以退出码1结束。示例：
`arspec audit protocol-replay reports/replay/sidecar.json --project-root .`。新增CLI测试覆盖有效sidecar、父协议hash变化拒绝、
解析后引用越界拒绝；另对成功情况比较审计前后文件集合与字节，确认没有写入。

执行目录：项目根目录`C:\Users\15418\OneDrive\文档\ChatGPT\等离子体模拟平台搭建`。验证命令：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_context_identity_v2.py tests/test_protocol_replay_v2.py -q --tb=short --basetemp .pytest-protocol-cli-final2-20261023
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m ruff check src/arspectwin/cli.py src/arspectwin/learn/protocol_replay_v2.py tests/test_context_identity_v2.py tests/test_protocol_replay_v2.py
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m mypy src/arspectwin/cli.py src/arspectwin/learn/protocol_replay_v2.py
```

结果：21 passed（7.50秒）；Ruff All checks passed；mypy no issues found in 2 source files；退出码0。RED阶段先因命令
不存在而失败，添加命令后转绿；期间Ruff发现导入次序和Typer选项声明问题，均已修复并复验。手工五轴复核未发现
阻断问题：范围只在CLI挂接；路径及哈希校验复用既有入口；stdout JSON避免副作用。未运行全库、真实sidecar或跨平台验证。
入口帮助命令`& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m arspectwin.cli audit protocol-replay --help`
实际执行成功，退出码0。

### 第183步：wheel数据文件完整性与安装态CLI

复现并修复`workflows/build_local_code_wheel.py`没有把`pyproject.toml`声明的data-files复制进staging的缺陷。新增`wheel_data_files`读取声明；构建输入现在包含这些来源文件，精确wheel成员白名单包含9个安装目的路径及每个文件的源SHA。回归测试断言9个成员和源文件均存在。未改项目依赖/质量门槛。

执行目录：项目根目录。RED命令`& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_local_code_wheel.py::test_declared_wheel_data_files_are_in_build_inventory -q --tb=short --basetemp .pytest-wheel-inputs-red-20261023`结果1 failed（缺少新函数，预期）。GREEN/final命令：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_local_code_wheel.py tests/test_context_identity_v2.py tests/test_protocol_replay_v2.py -q --tb=short --basetemp .pytest-wheel-context-final2-20261023
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m ruff check workflows/build_local_code_wheel.py tests/test_local_code_wheel.py src/arspectwin/cli.py src/arspectwin/learn/context_identity_v2.py src/arspectwin/learn/protocol_replay_v2.py tests/test_context_identity_v2.py tests/test_protocol_replay_v2.py
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m mypy src/arspectwin/learn/context_identity_v2.py src/arspectwin/learn/protocol_replay_v2.py src/arspectwin/cli.py
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pip check
```

结果：34 passed（10.23秒）；Ruff All checks passed；应用源码mypy无错误；`pip check`无损坏依赖。完整wheel记录在`reports/engineering_environment_20261023_v0.1.0/context-identity-cli-install-smoke-v2-20261023/wheel/code-wheel.state.json`：状态completed，SHA `sha256:119fa17f5e9487c87c8ac09f1aa5c3cbe3f57635238466d6b19a989f1dde2872`，337项payload核验通过，`scientific_data_included=false`。staged安装中`arspectwin.cli.__file__`与安装副本一致，入口脚本`arspec audit context-identity --help`退出0。

异常与限制：Temp目录下`os.replace`与pip临时目录遭Windows沙箱`WinError 5`；构建/安装输出改放项目内本次专属报告目录，并把pip临时目录限于该目录。`pip --root`会卸载当前editable包，故随后用`pip install --no-deps --no-build-isolation --editable .`恢复；`pip show`确认editable位置，`pip check`通过。对构建脚本单独运行mypy报告缺少setuptools类型桩；没有安装新类型包，仅对应用源码运行mypy。setuptools另发`project.license`表格格式未来弃用警告，本步未改项目元数据。全库或真实sidecar未跑。临时安装prefix/staging仍保留在报告子目录；平台安全审查拒绝了对多个目录的递归清理，故未删除。保留wheel及状态凭据。

### 第182步：Context identity只读审计CLI

新增`arspec audit context-identity <sidecar> --project-root <root>`。成功时stdout输出JSON，分别列出显式来源已核验角色与未提供来源引用角色，并保留`legacy_relation=not_proven`；输入/路径/哈希错误写stderr并退出1。成功测试确认文件集合及内容不变。

执行目录：项目根目录`C:\Users\15418\OneDrive\文档\ChatGPT\等离子体模拟平台搭建`。最终验证命令：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_context_identity_v2.py tests/test_protocol_replay_v2.py -q --tb=short --basetemp .pytest-context-audit-final-20261023
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m ruff check src/arspectwin/learn/context_identity_v2.py src/arspectwin/learn/protocol_replay_v2.py src/arspectwin/cli.py tests/test_context_identity_v2.py tests/test_protocol_replay_v2.py
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m mypy src/arspectwin/learn/context_identity_v2.py src/arspectwin/learn/protocol_replay_v2.py src/arspectwin/cli.py
```

结果：最终pytest 27 passed（27.13秒）；Ruff All checks passed；mypy no issues found in 3 source files；CLI帮助退出码0；最终退出码均为0。审查复跑发现并修正新增CLI导入应位于`learn.m1_*`导入之前。测试覆盖哈希篡改与解析后路径越界拒绝。全库、真实sidecar及真实Windows symlink未验证。

### 第181步：context-v2侧车只读来源校验

新增`ContextIdentitySidecarV2`与`load_context_identity_sidecar`。侧车严格保留legacy context ID，并把
`legacy_relation`锁定为`not_proven`；加载器重新验证四角色v2身份，并对有`source_ref`的角色逐一解析路径、确认
位于项目根内及当前SHA一致。未提供`source_ref`的角色按契约允许，但不宣称该来源文件已复核。无写入、sidecar创建、
历史等价推断或迁移。测试覆盖有效四源加载、文件hash篡改拒绝和解析后路径越界拒绝。

执行目录：项目根目录`C:\Users\15418\OneDrive\文档\ChatGPT\等离子体模拟平台搭建`。验证命令：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_context_identity_v2.py tests/test_protocol_replay_v2.py -q --tb=short --basetemp .pytest-context-sidecar-final-20261023
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m ruff check src/arspectwin/learn/context_identity_v2.py src/arspectwin/learn/protocol_replay_v2.py src/arspectwin/cli.py tests/test_context_identity_v2.py tests/test_protocol_replay_v2.py
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m mypy src/arspectwin/learn/context_identity_v2.py src/arspectwin/learn/protocol_replay_v2.py src/arspectwin/cli.py
```

结果：24 passed（34.37秒）；Ruff All checks passed；mypy no issues found in 3 source files；退出码0。新增模型导入先
产生预期RED；一次Ruff检查发现测试缺`Path`导入/顺序问题，修正后最终三项检查均通过。越界场景通过解析结果替身，
没有真实Windows symlink权限验证；全库和真实数据侧车验证未运行。

