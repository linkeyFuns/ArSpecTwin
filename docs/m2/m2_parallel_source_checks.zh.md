# 统一平台：并行来源核验入口

[English](m2_parallel_source_checks.en.md) · [历史来源兼容说明](m2_archive_compatibility.zh.md)

本入口保留F2b-G1规则，将兼容入口、注册表和平台状态查询中的来源核验改为最多8路并行执行。
每条记录仍调用原`check_sources([record])`，检查链接与完整文件SHA-256。
每次请求重新核验，不按修改时间或文件大小复用结果，也不复用上次请求的通过状态。
按输入顺序收集结果，存在多个失败时仍报告该顺序中最先失败的记录；线程池在调用结束时关闭。

## 使用

项目根目录执行，最后一个会话目录必须尚不存在：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.serve_m2_parallel_platform reports/m2_archive_compatibility_20261024_v0.1.0 reports/my_new_parallel_session
```

使用原先已验证的兼容清单，另将新增运行模块和workflow绑定到新会话。
旧源码、兼容清单及`Start-ArSpecTwin-M2-Unified.ps1`保持原样，可继续复现串行版本。
新模式的物理模型、M2表单、下载清单及端口不变；控制台打印地址后访问8770，正常停止方式也沿用原入口。
首次索引构建仍包含原流程的串行检查，不承诺启动提速。

## 测量与范围

同一份兼容清单的957条来源记录，串行核验5.8259秒，并行调用相同原核验2.1097秒。
这是一次函数层测量，文件系统缓存未控制；不能据此宣称所有页面提速相同比例。
[原始测量](../../reports/m2_source_check_profile_20261024_v0.1.0/timing.json)。

本轮保留原有多层核验，仅改变可独立执行的文件检查调度。
部分继承的M2内部路由仍有串行核验，因此不同接口收益不同。
没有设置新的性能验收阈值，也没有弱化来源或请求准入标准。

测试覆盖：每条记录调用原核验、等长改写并恢复mtime后仍拒绝、缺失文件、首次失败顺序、
原链接拒绝行为，以及真实HTTP下的来源变化拒绝和未授权提交403。
完整源代码变更只涉及新模块、新workflow及其测试，旧冻结产物没有改写。

实际测试命令（项目根目录）：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_m2_parallel_runtime.py tests/test_m2_archive_compatibility.py tests/test_m2_platform.py -q --tb=short --basetemp .pytest-m2-parallel-final-20261024 -o cache_dir=.pytest-demo-cache-20261024
```

23项通过，25.96秒；Ruff/格式3文件、mypy2新增模块通过。
真实HTTP与停止证据在[本轮证据目录](../../reports/m2_parallel_platform_evidence_20261024_v0.1.0)，准确结论以结果记录为准。
本轮不重算科学结果，不扩大4个旧归档条目的兼容范围；没有运行全库测试、CI或安装验证。

## 实际HTTP结果

与上轮相同的3工作线程并发读取方式；每个接口各一次，未控制文件系统缓存与后台负载。

| 接口 | 上轮串行版本/s | 本轮并行版本/s |
|---|---:|---:|
| 平台状态 | 18.465 | 11.069 |
| 归档目录 | 6.065 | 4.367 |
| 诊断CSV下载 | 12.021 | 9.913 |
| M2任务目录 | 13.731 | 14.666 |

前三项观察到缩短，M2目录本次没有改善；不宣称所有接口提速。
首页返回200且导航/来源提示保留；下载字节一致，错误Origin403、非法Te409，任务数保持0。
归档仍为14项、4项blocked。新增运行实现和workflow的两个会话来源绑定另行核对。
测试会话已正常停止：HTTP200、退出0、stopped、三个端口释放。
本次未进行浏览器LCP或新的图形操作验证，HTTP耗时不等同于浏览器完整加载时间。
