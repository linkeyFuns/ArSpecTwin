# D/E/F诊断接入平台：只读数据层

2026-10-26。[English](m2_saved_mechanisms.en.md)。

**G1数据读取层完成；G2页面与路由、G3实际HTTP/浏览器验收尚未完成。** 当前不能把本片描述为“页面已可用”。
已有平台模块被历史产物绑定，本片新增独立读取模块，保留原源码和服务，不自动重启或接管端口。

新增src/arspectwin/platform/m2_saved_mechanisms.py，复用既有Report、number、safe_path与parallel_check，固定登记D/E/F三个完成版本的内容身份。
构造时核对完成状态、manifest内容摘要、来源和全部输出；读取详情或文件前再次核对来源。输入输出哈希漂移时拒绝读取，不缓存跳过核验，不触发科学任务。

| 接口 | 行为 |
|---|---|
| SavedMechanismDiagnostics(project_root=None) | 准入三个固定版本并建立只读视图 |
| metadata() | 三个波长、版本身份、图表及39个登记文件；scientific_execution_requested=False |
| line_details(wavelength_nm) | 谱线身份、4组残差、6组上能级账本，以及已研究的供体数据 |
| artifact(name) | 只按已登记标识返回文件；不以用户路径拼接文件 |

| 谱线 / nm | 残差记录 | 上能级记录 | 供体记录 | 流量变化分解 |
|---|---:|---:|---:|---:|
| 811.5311 | 4 | 6 | 6 | 7 |
| 751.4652 | 4 | 6 | 0 | 0 |
| 750.3869 | 4 | 6 | 0 | 0 |

后两条返回donor_available=False，仅表示本轮供体未研究。811的供体不可套用到其他谱线。
读取层校验同政策/温度案例完整且唯一、残差与上能级transition_id/upper_level_id对应、供体链接入正确上能级；返回深拷贝，防止调用方修改内部视图。
图表登记使用D的两图、E的补给图和F的两图；E原长标签裁切图没有作为推荐图展示。

实际验证在项目根，Python前缀`& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8`：

```text
-m pytest tests/test_m2_saved_mechanisms.py -q --tb=short --basetemp .pytest-mechanisms-final2-20261026 -o cache_dir=.pytest-demo-cache-20261024
-m ruff check src/arspectwin/platform/m2_saved_mechanisms.py tests/test_m2_saved_mechanisms.py
-m ruff format --check src/arspectwin/platform/m2_saved_mechanisms.py tests/test_m2_saved_mechanisms.py
-m mypy --follow-imports=silent --explicit-package-bases src/arspectwin/platform/m2_saved_mechanisms.py
```

mypy使用MYPYPATH=src。最终8测试通过/8.51秒；新增模块之前的RED为导入失败，首片6项通过后补了两项语义身份错配测试。测试覆盖已完成产物、未知谱线/文件、源/输出/manifest漂移，以及哈希一致但能级关联错误的拒绝。没有新增ignore或质量门槛。

[真实准入证据](../../reports/m2_saved_mechanisms_admission_20261026_v0.1.0/admission.json)核对352个去重来源绑定、39个登记文件与三条视图链；[实际视图](../../reports/m2_saved_mechanisms_admission_20261026_v0.1.0/views.json)保存读取结果。两份证据来自本片真实读取，不是测试夹具。Ruff/format两文件、mypy一模块通过。
本轮0积分/CR/传播/拟合，没有启动HTTP服务、页面、浏览器或重启旧服务；全仓库/CI未运行，未commit/push。

下一片G2：新增页面及运行时扩展，提供中英页面、三谱线导航、两政策/温度明细、图与登记下载；751/750的供体区域说明尚未研究。沿用原Host/Origin保护和只读约束，保留旧入口。
G3再验证真实中英页面、导航、下载及拒绝场景；这些均未在G1验收。本片起始额度已用85%，因此先交付已验证的数据层，不将未实施界面写为完成。推荐Sol高推理。
