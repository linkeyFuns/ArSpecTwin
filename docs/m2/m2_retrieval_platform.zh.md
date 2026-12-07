# 模拟任务页面检索：使用与验收

[English](m2_retrieval_platform.en.md) · 2026-10-25 · R1–R3完成。

新增`m2_retrieval_jobs.py`、`m2_retrieval_assets.py`、`m2_retrieval_runtime.py`及`workflows/serve_m2_retrieval_platform.py`。旧生产模块/科学产物不改；仅修正一处旧HTTP拒绝测试的正文发送方式。已完成真实统一服务、双语浏览器和HTTP下载验收。首轮发现任务下拉项未随轮询更新；仅在新页面JS增加两行同步，保存旧源码快照和首轮结果，以新会话v0.1.1承接。

当前服务保留运行：[中文检索](http://127.0.0.1:8770/retrieval/index.zh.html) · [English](http://127.0.0.1:8770/retrieval/index.en.html)。当前会话`reports/m2_retrieval_platform_check_20261025_v0.1.1`，exec11684。旧H和首轮R会话均正常停止，首轮R进程退出0，文件保留。

队列只接受`{"source_id":"saved-1"}`或本会话已完成模拟任务ID。saved-1登记原job-5591806c90634336/result；没有任意路径提交。首次/每次来源校验，固定谱请求一致；子进程调用Q的既有CLI，输入身份、结果内容SHA、来源/输出与状态核验后才标完成。单任务串行、失败留存不自动重试，下载仅10个固定产物，禁止路径越界。动态当前会话模拟与登记保存模拟都已有夹具成功验证。

接口：GET `/api/retrieval/catalog`、GET `/api/retrieval/jobs/{id}`、GET `/api/retrieval/jobs/{id}/artifacts/{name}`；POST `/api/retrieval/jobs`须合法本机Host/Origin及`X-ArSpec-Retrieval`能力凭证，限16384字节JSON。检索忙时拒绝其他平台写入和停止，新提交也受平台其他工作/停止状态约束。

中英文`/retrieval/index.zh.html`、`/retrieval/index.en.html`提供已完成模拟选择、异步状态、参数/SI单位、每Te最低原始SSE、残差图及下载；首页和模拟页加入导航。动态文本用textContent，不把来源数据拼HTML。保留有限库/离散温度/密度β补偿警示。重用旧样式，没有外部依赖。桌面双语展示、完成状态自动同步、两帧图像已验证；移动端和控制台诊断未验证。

## 页面使用

1. 在模拟页进入“模拟结果检索”，或直接打开上述链接。
2. 选择已完成任务。`saved-1`是登记的双曝光保存示例，本会话新完成模拟也可选择；真实本会话路径已做软件夹具验证，本轮没有为该路径额外生成正演。
3. 点击“运行检索”，等待状态自动变为“已完成”。不需要手工刷新。
4. 查看参数、五温度最低SSE、观测/拟合及标准化残差，下载原始CSV/NPZ/JSON/图文。10个下载项均有实际HTTP字节核验。

当前修正版任务`retrieval-3cb8dbda32174a3b`，检索内部耗时5.457秒，1080候选、366有效测量/183独立像素。Te首位3eV，ne1e16 m^-3、β0.01/1，SSE252.2343111910213；与Q阶段全部排序/数组完全一致。合成ne2e16、第二β0.1并未恢复，不能宣称参数唯一性或实验精度。平台排队、来源核验和页面加载时间不包含在5.457秒内。启动需核验多个旧来源，本轮修正版从preparing到running约141秒（状态时间戳差140.758秒）；这是当前实现的启动开销，不是检索计算耗时。

![实际页面中的拟合与残差](../../reports/m2_retrieval_platform_evidence_20261025_v0.1.0/corrected.residuals.zh.png)

实际验证命令，项目根目录，前缀`& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8`：

- `-m pytest tests/test_m2_retrieval_jobs.py tests/test_m2_retrieval_runtime.py tests/test_m2_platform.py tests/test_m2_demo_observations.py -q --tb=short --basetemp .pytest-m2-retrieval-ui-final-20261025 -o cache_dir=.pytest-demo-cache-20261024`：45通过/73.03秒。
- `-m mypy src/arspectwin/platform/m2_retrieval_jobs.py src/arspectwin/platform/m2_retrieval_assets.py src/arspectwin/platform/m2_retrieval_runtime.py workflows/serve_m2_retrieval_platform.py`：4模块通过。
- 对上述4文件及两个新测试、`tests/test_m2_platform.py`执行Ruff定向check --fix与format：诊断清除、7文件格式化完成；本轮补充7文件format --check通过。
- 修正JS后：`-m pytest tests/test_m2_retrieval_runtime.py -q --tb=short --basetemp .pytest-m2-retrieval-ui-label-20261025 -o cache_dir=.pytest-demo-cache-20261024`，13项通过/20.41秒；该页面文件Ruff、format --check、mypy均通过。45项为上一轮记录，未把它们再次运行后累计为58项新测试。

测试包括成功202/状态/下载、只读405、403鉴权、409非法输入/来源漂移/跨任务忙时/停止、未知任务及下载越界、合同失配、失败留存、错误结果身份、原观测适配。夹具不执行科学计算。首轮10队列失败源于夹具将来源父目录包含输出，修正布局后10通过；首次组合43通过1失败为旧测试在Windows收到Win10053，按已有审计方法改为提前拒绝阶段不发送正文，仍要求明确409；合法提交完整正文要求202。新JS自审修正异步选中任务变化和平台忙状态刷新，真实浏览器仍待检验。

上一片因额度查询失败保存检查点；本轮重新确认可用（起始5小时21%已用）后恢复。未兑换/购买额度，没有commit/push，全库/CI/安装态未运行。

## 真实验收和来源保护

首轮页面提交一次保存任务（6.247秒），发现下拉标签仍排队的显示问题；保存AX文本/截图、原页面源码快照及完整检索结果后，正常关闭首轮会话，再修正JS并启动独立v0.1.1。第二次提交只验证有改动的自动完成状态，不是为了重复计算。两次共2160候选拟合，均无新CR、完整正演、速率平均或噪声。

`http.json`核验首轮298保护记录；`source_change.json`记录唯一有意修改的页面JS及旧快照；`http.corrected.json`核验其余297原记录、旧页面快照及新页面，共299记录，并验证8个页面/脚本200、10下载与各自磁盘文件逐字节一致、403/405/409拒绝、每会话仅1个显式检索且0新模拟。新旧数组、全部候选CSV、温度CSV和parameters.json一致；不是把运行耗时/来源清单等元数据强制视为相同。当前结果manifest自身279条来源、9项输出完整性通过；4个接入模块已在会话来源中绑定。

验证脚本由项目根执行，避免直接脚本路径使`workflows`不在导入搜索路径：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -c "import runpy,sys; sys.argv=['verify_http.py','--session','reports/m2_retrieval_platform_check_20261025_v0.1.1','--receipt','http.corrected.json','--protected','protected.corrected.json']; runpy.run_path('reports/m2_retrieval_platform_evidence_20261025_v0.1.0/verify_http.py',run_name='__main__')"
```

以上已执行，退出0；收据已存在，不应为重复验证再跑。脚本首次修正了启动路径和列表JSON读取两处夹具问题；未修改业务或科学算法。浏览器一次滚动定位失效后重新获取状态并改用坐标滚动，非页面计算问题。证据：[HTTP](../../reports/m2_retrieval_platform_evidence_20261025_v0.1.0/http.corrected.json) · [浏览器](../../reports/m2_retrieval_platform_evidence_20261025_v0.1.0/browser.json) · [来源变更](../../reports/m2_retrieval_platform_evidence_20261025_v0.1.0/source_change.json)。

## 启动与下一步

本轮实际启动命令：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.serve_m2_retrieval_platform reports/m2_archive_compatibility_20261024_v0.1.0 reports/m2_retrieval_platform_check_20261025_v0.1.1
```

当前目录已存在且服务运行，不应重复执行。替换服务前核对/api/meta完整output_directory和空闲状态，正常停止后选择新目录，不强杀或接管陌生端口。当前修正版未再次做真实停止，以便用户查看；旧H与首版R停止路径已有真实证据。

剩余产品限制：任务列表仅登记本进程内的任务，旧结果虽保留在磁盘，重启后尚不能从此页恢复浏览。下一步建议接入已有保存检索的只读历史浏览，避免为重新打开结果而再次拟合。推荐Sol，高推理。未新增质量/科学门槛。

既有automation-4已同步R完成、当前会话及S只读历史队列，原线程、ACTIVE和北京时间23:00–08:00整点日程保留，未来实际唤醒未验证。[本轮交付凭据](../../reports/m2_retrieval_platform_evidence_20261025_v0.1.0/delivery.json)。旧checkpoint.json/continuation.json是历史状态，不作为当前未完成结论。
