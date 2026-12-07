# ArSpecTwin工程规范审计与首轮整改报告

2026-10-23。[English](engineering_audit_20261023.en.md) ·
[独立整改计划](../../tasks/engineering_audit_20261023.md) ·
[机器证据](../../reports/engineering_audit_20261023_v0.1.0/execution-receipt.json)。

## 结论

项目已形成可追溯的研究正演原型，但尚未达到可稳定协作、复现和发布的软件工程
完成状态。主要短板不是“测试数量不足”，而是版本基线为空、环境不完整、部分
结果重放依赖序列化细节，以及常规检查混入冻结产物和本机来源状态。

本轮完成三项局部整改：CI事件键、Git临时输出忽略、Windows HTTP拒绝测试夹具。
没有修改生产物理代码、数值门槛、来源哈希或科研结果，没有新增正式科研计算批次。
其余问题按影响与授权边界列入计划，不声称一次审计已修复全部工程债务。

## 范围与证据边界

检查313个src Python文件、123个workflow、工程/CI/版本配置及测试证据；测试目录
当前252个测试文件。以AST检查裸except和src反向导入workflows，均未发现。
这是定向工程审计，不是逐行覆盖全部代码、漏洞扫描、干净检出测试或多平台认证。

上一轮工具会话已不可恢复，但完整JUnit XML存在，读取得到：

| 指标 | 实际值 |
|---|---:|
| 收集用例 | 2293 |
| 通过 | 2262 |
| failure | 30 |
| setup error | 1 |
| skipped | 0 |
| XML记录耗时 | 4666.094秒，约77.8分钟 |

来源：`reports/m2_temperature_rates_evidence_20261022_v0.1.0/project-suite.xml`。
旧运行在T3新增测试前已收集，期间同目录仍在开发；该结果不能当作当前源码的
稳定、完整验收。没有重跑一遍78分钟全库，也未伪造其退出码（会话退出码已不可取）。

## 问题清单

| ID / 级别 | 已观察事实 | 影响与处理 |
|---|---|---|
| E01 / P1 | CI顶层键为`'True'`而非`on` | 工作流触发声明错误，已修复并加回归测试 |
| E02 / P1 | Git无提交、跟踪文件0 | 无法用提交/差异/回退建立代码基线；未擅自add、commit或push |
| E03 / P1 | pytest可导入8.4.2，但无distribution元数据；setuptools/wheel模块缺失 | pip check失败、本地wheel无法构建；需确认隔离环境修复，不覆盖现有环境 |
| E04 / P1 | `_report`按metrics字典插入顺序输出，保存报告按既定split顺序 | JSON键重排使文本重放失败；已精确定位一个基线，中英报告规范排序后均逐字一致，未改冻结源码 |
| E05 / P1 | 旧protocol.json实际SHA与protocol.sha256不符，非CRLF差异 | 守卫拒绝是正确行为；不直接重签哈希，应追溯迁移并生成获审查的新版本 |
| E06 / P1 | 跨批次source_context不同导致9项失败 | 尚未逐字段定位，不能断言物理条件相同，也不能跳过context守卫 |
| E07 / P1 | 全库期间改源码，出现package_implementation来源漂移 | 影响测试证据可信度；源码稳定后native bridge 10/10通过，但尚不能逐项证明原失败均由并发导致 |
| E08 / P2 | 非法POST用例在Windows独立复现WinError10053 | 夹具同时发送会被提前拒绝的正文；已改头部阶段测试，仍断言HTTP拒绝且不得提交 |
| E09 / P2 | Ruff863诊断：reports802、migrations60、workflow1 | 混入归档快照/反例夹具；不能一键格式化冻结文件或靠排除宣称通过 |
| E10 / P2 | CLI4285行，另有1104/1012行模块 | 维护和审查风险；建议按命令组及职责分片提取，不新增1000行硬门槛 |
| E11 / P2 | 依赖只有范围无锁文件；ruff target py311、项目最低3.12 | 环境重建不精确，工具链目标需明确；未自动锁版本、升级或调整规则 |
| E12 / P2 | 至少33测试文件直接引用reports路径，部分还依赖未分发raw来源 | 本机与干净CI检出行为不同；需自包含软件测试/来源集成测试分层方案，当前未改选择/skip规则 |

P1/P2是本轮处理优先级，不是新项目质量门槛或安全漏洞评分。

## 完整旧测试的异常分类

| 类别 | 数量 | 归因置信度 |
|---|---:|---|
| learning report mismatch | 14 failure | 一个原始基线的split顺序缺陷已精确验证；未逐条重放14依赖链 |
| protocol hash mismatch（包括预期异常被更早守卫挡住） | 5 failure | 原协议字节不符已核对，具体漂移来源未全部追溯 |
| cross-batch physical context mismatch | 9 failure | 已定位拒绝位置，字段差异待查 |
| package_implementation漂移 | 1 failure＋1error | 稳定源码后定向10通过；原运行并发修改是风险，不作唯一根因断言 |
| 本机HTTP连接中止 | 1 failure | 独立复现；修改测试传输后相关测试通过 |

报告排序不能依赖JSON对象成员次序；JSON对象按标准是无序集合。修复应显式采用
既定SPLITS顺序，而非忽略报告比较。参考[JSON标准RFC8259](https://www.rfc-editor.org/info/rfc8259/)。
这项修改会影响冻结algorithm字节身份，因此本轮仅定位，不直接改原`m1_ridge.py`。

## 已落实的整改

### 1. CI事件声明

`.github/workflows/ci.yml`只把`'True'`改为`'on'`。push/pull_request、Python3.12/3.13
矩阵和安装/Ruff/mypy/pytest四条命令原样保留，无continue-on-error或过滤测试。
GitHub使用on声明触发事件，依据[官方工作流语法](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#on)。
使用带引号的键可避免YAML1.1加载器把on解释为布尔值。尚未远程触发Actions或验证分支保护。

### 2. 临时输出的版本管理卫生

`.gitignore`补充根目录`/.pytest-*/`、`/.pytest_tmp*/`，覆盖stage/step/response等临时
输出系列。已有105个pytest临时目录（初始盘点，不含本轮新增）未删除、搬迁或改写。
这只处理Git临时噪声，不把reports/migrations加入新的排除规则。
Ruff默认发现范围会受Git忽略影响，因此实际比较了前后诊断：863条的路径、规则、
行列集合完全一致。未缩减研究源码检查、测试选择或修改Ruff规则。

### 3. HTTP拒绝测试夹具

生产服务器先检查来源/capability、Content-Type/Transfer-Encoding/长度，再读取正文。
原夹具对提前拒绝路径仍发送正文，Windows关闭含未读正文的连接时可能给客户端
ConnectionAbortedError，掩盖HTTP拒绝。本轮改为HTTPConnection仅发请求头，验证
提前拒绝阶段；403/409必须明确返回，任何错误请求进入submit即测试失败。合法请求
仍用完整JSON正文，要求202。未把连接中止加入“可接受错误”，未改生产鉴权或上限。
这不是修复服务器对任意恶意正文的连接关闭行为；该传输边界未作新承诺。

## 实际验证

所有命令在项目根目录执行，使用`.venv/Scripts/python.exe`。

```powershell
# 19项通过，含原15项browser用例与4新增配置用例
.\.venv\Scripts\python.exe -B -X utf8 -m pytest tests/test_m1_exposure_browser.py tests/test_engineering_configuration.py -q --tb=short --junitxml=reports/engineering_audit_20261023_v0.1.0/remediation-tests.xml --basetemp .pytest-engineering-fixed-20261023
# 新/改测试Ruff及格式通过
.\.venv\Scripts\python.exe -B -X utf8 -m ruff check tests/test_engineering_configuration.py tests/test_m1_exposure_browser.py
.\.venv\Scripts\python.exe -B -X utf8 -m ruff format --check tests/test_engineering_configuration.py tests/test_m1_exposure_browser.py
# 313源通过
.\.venv\Scripts\python.exe -B -X utf8 -m mypy src
# 退出1，863条原诊断保留
.\.venv\Scripts\python.exe -B -X utf8 -m ruff check . --output-format=json --output-file reports/engineering_audit_20261023_v0.1.0/project-ruff-final.json
```

19通过耗时15.75秒；随后只做测试格式化，不改行为。整改前4配置用例全部失败，
HTTP单例独立失败；整改后如上。native bridge的10通过是定向复现，不写成修复了
所有来源漂移。未重跑全库、计算覆盖率或进行无关物理仿真。

`pip check`退出1：pytest-cov要求pytest，但安装元数据不存在。首次wheel诊断因
平台临时目录权限失败；经平台审批，用不联网、不安装依赖方式重试，进一步失败于
`Cannot import setuptools.build_meta`。因此打包是未通过，不是已验证。未升级pip、
重装依赖、修改系统权限或跟随错误输出做自动清理；没有wheel发布。

355个既有保护文件哈希不变，T3正式清单158来源/8输出检查通过，T3六个交付文件
哈希不变。物理结果可继续保留，但不能据此宣布整个软件已工程验收。

## 后续草案与需要确认的边界

建议顺序：新隔离环境与可复现安装 → 版本化报告排序/迁移回放修复 → 测试分层 →
公共产物工具/CLI拆分 → 再继续T4。旧科研计划本轮未覆盖或取消。

| 草案 | 拟改变 | 本轮状态 |
|---|---|---|
| G1 | 源码lint与冻结档案完整性分开；863诊断仍单独可追溯 | 待确认，未改CI命令/规则 |
| G2 | 可移植软件测试与明确来源的集成任务分层，均必报；禁止静默skip旧失败 | 待确认，未加marker或修改默认选择 |
| G3 | 全库运行前后源码指纹，漂移则标失效、不自动重跑 | 待确认，未增加门槛 |

环境修复应创建新隔离目录，先确认版本和依赖来源；不覆盖当前`.venv`。版本控制
基线需要用户另行授权首次提交，本轮不add/commit/push。没有删除数据或“清理”历史。
