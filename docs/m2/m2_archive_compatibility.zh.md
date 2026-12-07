# M2统一平台：历史来源兼容入口

[English](m2_archive_compatibility.en.md) · [规则与证据草案](m2_archive_compatibility_draft.zh.md)

另有[并行来源核验入口](m2_parallel_source_checks.zh.md)，保留同等校验；部分接口实测缩短，M2目录未改善。本文原串行入口仍可复现。

用户在F2b-G1草案后要求继续，本入口按该限定规则实施。它将M2参数模拟页接入原M1/归档平台。
历史诊断的CLI来源使用原SHA完全一致的快照；当前执行的CLI和兼容代码另行绑定。
首页与会话明确标注“历史保存结果／来源位置兼容”，不构成历史科学结果的重新验证。

## 启动

在项目根目录运行新脚本：

```powershell
.\Start-ArSpecTwin-M2-Unified.ps1
```

默认使用已生成的`reports/m2_archive_compatibility_20261024_v0.1.0`，每次创建独立会话。
首次建立原平台历史索引及核对来源可能较慢；控制台打印地址后再访问。
默认hub为`http://127.0.0.1:8770/`，M1模拟/预测服务分别占用8771/8772。
首页提供M2、M1、保存诊断与历史归档导航；M2参数及物理范围见[模拟说明](m2_simulation_demo.zh.md)。
仅显式提交M2表单才运行正演，浏览与下载不计算。

也可用已准备的Python环境直接运行：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.m2_archive_compatibility serve reports/m2_archive_compatibility_20261024_v0.1.0 reports/my_new_m2_unified_session
```

会话目录必须尚不存在，并与兼容目录及冻结科学数据分离。端口被占用时保留失败，不接管已有服务。
停止时使用首页原有停止按钮；有任务执行时按既有规则拒绝停止，待任务完成后操作。
旧的独立M2启动器仍提供8780页面；旧`-WithArchive`入口继续保持原始校验行为。

## 来源与行为

兼容目录包含历史CLI副本、12个原诊断输出的字节副本、原诊断状态副本、一份派生诊断清单、
四级入口配置和兼容清单。原输出内容和物理数据不变。
派生诊断清单与原清单的唯一差异为`native_comparison_input`的CLI来源路径。
兼容清单绑定原清单/输出/配置、历史快照、当前CLI及新实现，并登记所有派生文件哈希。

检查时由原始内容重新构造允许的派生文件，与登记值比较；即便重签派生清单，也不能增加其他来源替换。
所有兼容入口GET/POST先检查这份来源集合，然后执行原路由；原有同源/能力、忙碌和停止约束继续适用。
缺失或漂移会拒绝请求，不自动修复、更新哈希或重试。

```mermaid
flowchart LR
    A[原清单与输出] --> B[限定派生清单]
    S[原SHA一致的CLI快照] --> B
    C[当前运行代码独立绑定] --> G[兼容准入检查]
    B --> G
    G --> H[同一hub]
    H --> M[M2显式模拟]
    H --> D[历史结果只读查看]
```

校验命令只读；重新生成必须使用新目录，不覆盖现有版本：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.m2_archive_compatibility check reports/m2_archive_compatibility_20261024_v0.1.0
```

已有代码或来源变化后旧兼容目录会失效，需要先调查变化再生成新版本。
本版本限定当前工作区和原CLI绑定，不是通用迁移器；其他来源漂移不在自动兼容范围内。
历史归档条目仍由原规则逐项登记；被阻止的条目保留错误，不以统一hub能启动作为其可用证明。

## 验证记录

本轮验证证据及准确命令记录在[工程计划](../../tasks/engineering_audit_20261023.md)。
定向测试包括原文件保留、快照/原清单/输出/其他来源/当前CLI变化、缺失快照、
重签后额外来源替换拒绝及运行中GET/POST阻断，并回归原M2队列与HTTP门控。
真实会话的HTTP和停止结果、截图见[证据目录](../../reports/m2_unified_platform_evidence_20261024_v0.1.0)。
启动不会恢复旧任务。本轮统一入口验证不提交物理模拟；M2物理执行与图下载沿用前轮已验证实现。

2026-10-24实际结果：23项定向测试通过（34.74秒）；Ruff/格式4文件、mypy3模块、
PowerShell AST语法检查通过。真实会话`m2_unified_platform_check_20261024_v0.1.0`启动三个端口；
浏览器确认首页中英切换、M2导航、兼容提示和中英就绪表单。
八次页面/目录GET返回200；验证脚本误用`jobs`字段后保留失败，接续脚本使用实际`runs`接口完成剩余检查。
原诊断CSV下载字节一致；错误来源403、非法Te=6 eV配置409，前后任务数0。
独立核对975条兼容来源及派生文件绑定。14个归档条目中10个通过、4个保持blocked：
两项物理恢复为`package_implementation`漂移，两项旧会话为`native_comparison_input`漂移；均未扩大兼容。
本次计时接口约6–18秒，首次导航曾超时后正常加载；不将当前响应速度描述为优化完成。
未运行全库pytest、CI、安装或本入口内新物理任务；启动脚本只验证语法，真实启动使用同一Python入口。
该验证会话已通过原停止接口正常结束：HTTP200、进程退出0、状态stopped，三个端口释放。
当前需要用新启动脚本建立自己的会话，以上截图为已保存的验证证据。

![统一首页M2导航与来源提示](../../reports/m2_unified_platform_evidence_20261024_v0.1.0/home.m2.zh.png)
![统一M2表单](../../reports/m2_unified_platform_evidence_20261024_v0.1.0/m2.form.zh.png)
