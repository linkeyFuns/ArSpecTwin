# 保存检索结果的只读历史浏览

[English](m2_retrieval_history.en.md) · 2026-10-25 · S1–S3完成。

当前[中文历史](http://127.0.0.1:8770/history/index.zh.html)与[英文历史](http://127.0.0.1:8770/history/index.en.html)可查看，history会话保留（exec31335）。两份旧结果在新进程直接打开，新增模拟、检索、拟合均为0。7页面200、20下载与磁盘字节一致、403/405/409及313保护记录核验通过。浏览器已确认两份身份、中英详情和两曝光图；首次导航超时后确认实际已加载，启动193.380秒及响应延迟仍是限制。

目的：关闭旧进程后，仍可打开已有温度排序、参数、两曝光残差图和下载；不重新拟合，不自动续跑未完成任务。新增两个模块`m2_retrieval_history.py`、`m2_history_runtime.py`及独立workflow，原检索/模拟运行时、物理算法和历史结果不改。

登记文件`configs/m2_retrieval_history_20261025.json`明确保存ID、标签、相对目录和原manifest内容SHA。当前登记first-run/current-run两份已有结果；两者来自同一观测的不同执行版本，不是两次独立实验。配置文件及每份结果的完成状态、原始输出清单、来源SHA和内容身份均核验，结果必须位于本项目reports目录。详情读取再次核验原始完整清单，新增额外文件也拒绝；未知ID、越界文件及未完成结果拒绝。

中英列表`/history/index.zh.html`、`/history/index.en.html`；详情`/history/{ID}/index.{lang}.html`；下载`/history/download/{ID}/{name}`，只允许原10个结果文件。检索页新增历史导航，不增加自动任务。使用原本机Host/Origin保护，历史POST返回405。页面服务端渲染，文本HTML转义，无新增JavaScript、线程池或拟合调用。

本轮实际启动命令（项目根）：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.serve_m2_history_platform reports/m2_archive_compatibility_20261024_v0.1.0 reports/m2_history_platform_check_20261025_v0.1.0
```

已实际启动，不要重复执行到同目录。当前服务状态以platform.state.json及实际/api/meta为准；更换前必须核对完整会话目录/空闲并正常停止，不接管陌生端口。旧R已正常停止，新history保留，未重复实际停止。

软件证据：现有解释器`.venv-engineering-20261023/Scripts/python.exe -B -X utf8`，项目根运行`-m pytest tests/test_m2_retrieval_history.py -q --tb=short --basetemp .pytest-m2-history-20261025 -o cache_dir=.pytest-demo-cache-20261024`，10项通过/23.35秒；Ruff check、format --check覆盖2新模块/workflow/测试4文件通过，mypy覆盖3实现模块通过。用禁止拟合的替身验证重新打开、前后文件哈希不变；覆盖输出/新增文件/状态/父来源漂移、错误SHA/重复ID/越界/未完成、实际HTTP双语/下载/403/405/409。两份真实结果303条合并来源准入通过，313保护记录保存，旧R会话已正常停止。

自审：读取与执行分开；复用原verified_retrieval、不重签旧manifest；未知路径不进入文件拼接；原始SSE仅展示、不转置信度；当前仍限原Te节点和参数补偿范围。没有新增质量门槛、commit/push或物理计算。全库/CI/安装/移动端未运行。

S3实际命令（项目根、上述Python前缀）：`-c "import runpy; runpy.run_path('reports/m2_history_platform_evidence_20261025_v0.1.0/verify_http.py',run_name='__main__')"`，退出0。[HTTP](../../reports/m2_history_platform_evidence_20261025_v0.1.0/http.json)与原[浏览器记录](../../reports/m2_history_platform_evidence_20261025_v0.1.0/browser.json)保留；原中文布尔字段从增量快照误记false，已用[完整快照补证](../../reports/m2_history_platform_evidence_20261025_v0.1.0/browser.corrected.json)，没有改业务或重算。上一轮文档写入曾因额度耗尽导致自动审批未完成，该次操作未执行，本轮额度确认恢复后补齐。全库/CI/安装/移动端/控制台未测。

![历史详情](../../reports/m2_history_platform_evidence_20261025_v0.1.0/history-detail.zh.png)

下一步T：独立生成新的历史登记配置，减少手填路径/SHA；不覆盖运行中已绑定配置，不热更新服务，不重新拟合。推荐Sol中等推理。
