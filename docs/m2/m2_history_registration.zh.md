# 生成新的历史登记配置

[English](m2_history_registration.en.md) · 2026-10-25 · T1–T3完成。

这个命令用于减少手工复制目录和内容SHA。用户显式给出ID、保存结果目录和标签，命令核验原结果的完成状态、输出清单和来源，自动写入相对目录及原manifest内容SHA。它只生成新配置，不调用模拟或检索，不改变当前服务使用的登记文件。

项目根目录，现有隔离环境：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.build_m2_history_registry configs/my_history.json --entry saved-result reports/某个已完成检索结果目录 "我的保存结果"
```

每个`--entry`后依次是ID、目录、标签，可重复多次。路径或标签含空格时加引号。结果目录必须位于项目reports中；输出必须是已有configs目录下尚不存在的.json文件。已存在的配置（包括正在使用的配置）一律拒绝，不合并、不覆盖；未知/重复ID、未完成、来源漂移、非法路径会以非零退出并说明错误。命令不扫描项目、不自动发现或续跑任务。

Python接口：`arspectwin.platform.m2_history_registration.build_registry(output, entries)`，其中entries为`(ID, Path, label)`序列。先完成所有验证和源指纹捕获，再以独占创建写入；写完再次校验输入。若最后检查发现并发来源变化，命令报告失败并保留已写出的文件供检查，消费者仍会拒绝失效来源；不能把这个文件的存在当作成功。

## 实际交付与验证

本轮实际生成[新配置](../../configs/m2_retrieval_history_generated_20261025_v0.1.0.json)，包含first-run/current-run两份旧结果。文件SHA为`sha256:f3ab768a5e49445d22f23fc6b80d3b9f6231259d3249f16021ead59162c01740`；每行保存原结果自身的内容SHA，不重签旧manifest。原SavedRetrievalHistory已读回两行并逐项核对ID/标签/目录/身份。313条旧保护记录及原运行中登记配置不变，0新拟合或物理运算，没有切换服务。

实际命令与完整参数保存在[机器验证](../../reports/m2_history_registration_evidence_20261025_v0.1.0/verification.json)，调用现有CLI一次。证据脚本实际通过项目根`python -B -X utf8 -c "import runpy; runpy.run_path('reports/m2_history_registration_evidence_20261025_v0.1.0/exercise_generator.py',run_name='__main__')"`运行，退出0。新文件及收据已存在，不应重复覆盖或再跑生成。

定向测试命令（项目根，解释器`.venv-engineering-20261023/Scripts/python.exe -B -X utf8`）：

```text
-m pytest tests/test_m2_history_registration.py -q --tb=short --basetemp .pytest-m2-history-registration-20261025 -o cache_dir=.pytest-demo-cache-20261024
```

10项通过/22.06秒。覆盖生成后由原消费者读取、相对路径与输入不变、禁止拟合、覆盖/目录/后缀/重复及空列表/非法ID/未完成/来源漂移拒绝，并验证写后并发变化保留文件但不报告成功。Ruff和format --check覆盖新API、CLI、测试3文件通过；mypy覆盖2实现模块通过。支持脚本Ruff通过。未运行全库、CI、安装态或跨平台测试；未声称原有S测试本轮重跑。

生成新配置后，如需让平台使用它，应先核对当前服务身份/空闲并正常停止，再用新会话目录及`serve_m2_history_platform --registry <新配置>`显式启动。本轮只验证配置可读，没有自动重启或热更新。当前历史服务仍使用原登记配置。

自审：保留原科学与消费接口，只处理登记元数据；输出受限并拒绝覆盖；写入前后来源校验；相对路径由标准库生成，不手拼转义；失败不伪造成功。没有新科学/质量门槛、commit/push。

后续回到研究覆盖核对：原plan/todo中的T4/T5勾选状态虽旧，progress和报告已记载其32设置、11,712记录和96统计完成，不能据旧勾选重复计算。下一步应对照现有物理模块/来源整理覆盖与缺口，提出科学扩展草案。推荐Sol高推理。

automation-4已同步S/T完成和下一只读覆盖核对，保留原线程、ACTIVE及北京时间23:00–08:00整点日程；未来实际唤醒未验证。没有新建自动化。[交付凭据](../../reports/m2_history_registration_evidence_20261025_v0.1.0/delivery.json)。
