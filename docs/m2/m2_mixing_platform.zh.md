# 4s混合结果页：I1–I3平台接入

2026-10-27。[English](m2_mixing_platform.en.md)。承接[H2/H3结果](m2_mixing_perturbation_results.zh.md)。I1读取、I2页面/路由及I3完整会话HTTP与实际浏览器验收均已完成，本机服务保持运行。

## 使用方式与范围

新会话入口为[中文结果](http://127.0.0.1:8770/mixing/index.zh.html)及[English](http://127.0.0.1:8770/mixing/index.en.html)，需本机服务运行。原机制诊断页增加“4s混合受控响应”入口；新页可以返回机制页和首页。首页入口计数没有改变。

1. 选择zero_onset或clipped_table；切换语言保留当前政策。
2. 查看Te=2.5 eV三线积分相对变化及有限对数斜率；全部六对/供体三对分开列出，波长保持四位小数。
3. 查看同α查询下的2.25/2.75 eV原始SSE、线性ΔSSE及偏好；线域/像素域分表，固定/补偿亮度逐行保留。
4. 使用页内链接跳到图表，查看保存期望谱及补偿专图。原始固定/补偿排序总览置于折叠区，并解释纵轴尺度压缩。
5. 展开版本区下载20份登记文件：H2 manifest/汇总/请求，H3全部12输出及manifest，两份独立核验记录，以及另存补偿PNG/SVG。完整24例矩阵/过程/布居/源谱仍在H2本地目录，没有在本页增加全部逐例下载。

页面沿用原机制页的字体、深蓝/灰白配色及表格样式；宽表横向滚动，有标题和列头；图有替代文本，提供跳至正文/页内导航。没有新增浏览器脚本或依赖。

## 科学解释

这是保存结果浏览，不是新模拟器。固定ne、β、查询/候选温度及有限模型限制在页首明确显示；倍率/有限斜率不是真实误差范围、精确微分灵敏度或显著性。候选偏好不是识别准确率。已知暗计数不随亮度缩放，原始SSE不跨观测域相加。

谱图同时包括两政策×两范围；政策导航选择的是数值表，不会把整张保存图误标成单政策图。650–1100 nm为既有红/近红外示例，原始来源保持unreviewed，闭合与覆盖限制仍在。没有更改H2/H3结果或重新估计统计量。

## 实现与保护

新增文件：

| 文件 | 目的 |
|---|---|
| `src/arspectwin/platform/m2_saved_mixing.py` | 固定H2/H3内容身份及核验记录哈希，核对全部来源/输出；读取选择的表格，返回深复制 |
| `src/arspectwin/platform/m2_mixing_assets.py` | 复用既有CSS/表格，生成转义的双语页面、导航和图/下载链接 |
| `src/arspectwin/platform/m2_mixing_runtime.py` | 在新机制运行时上挂载只读路由，并向原机制页响应加入入口 |
| `workflows/serve_m2_mixing_platform.py` | 新会话启动入口 |
| `tests/test_m2_mixing_platform.py` | 来源漂移、复制隔离、双语/转义、真实回环HTTP、委托与拒绝路径 |

数据层绑定460条来源记录，核对H2/H3完整输出，不只核对可下载的20份文件。两份独立核验必须绑定精确manifest；补充图仅接受已登记哈希及核验文件同目录的PNG/SVG。请求仅可读登记令牌。原Host/Origin/Sec-Fetch-Site检查沿用，非法来源403、未知页404、写方法405、未登记文件/漂移409。旧路由继续委托，没有修改冻结机制模块或物理源码。

动态HTTP处理器沿用既有局部`# type: ignore[misc]`模式，没有新增全局忽略或质量门槛。新服务独占绑定端口，拒绝覆盖会话目录；不停止未知进程、不重建已删除自动化、不commit/push。

## 证据与实际命令

项目根目录前缀`& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8`：

```text
-m pytest tests/test_m2_mixing_platform.py -q --tb=short --basetemp .pytest-mixing-platform-final-20261027 -o cache_dir=.pytest-demo-cache-20261024
-m workflows.serve_m2_mixing_platform reports/m2_archive_compatibility_20261024_v0.1.0 reports/m2_mixing_platform_session_20261027_v0.1.0
reports/m2_mixing_platform_evidence_20261027_v0.1.0/verify_http.py
```

I1/I2：11项最终测试11.87秒通过，五文件Ruff/format、四实现mypy通过（`MYPYPATH=src`、`--follow-imports=silent --explicit-package-bases`）。初始缺模块RED；读取补充图时字符串未转Path的问题已由6项读取测试验证修复。长字符串/格式问题修正后静态通过；最后仅拆分等价图像HTML字符串，未重复行为测试。H阶段原有数值测试未重跑。

[预检](../../reports/m2_mixing_platform_evidence_20261027_v0.1.0/preflight.json)记录端口8770/8771/8772空闲、460来源及新源码哈希。旧服务未停止。[内存变异](../../reports/m2_mixing_platform_evidence_20261027_v0.1.0/mutation.json)移除GET来源守卫，真实HTTP回归按预期失败；生产源码字节不变，与正常11项通过分开。

I3：[实际HTTP证据](../../reports/m2_mixing_platform_evidence_20261027_v0.1.0/http.json)通过13页面、20逐字节一致下载、10拒绝、零新增任务与460来源/新源码核验；增量`http.partial.json`保留逐请求状态/字节数/耗时/哈希。按`/api/meta`的`runtime`信封核对精确新会话，不保存停止令牌。全部HTTP校验脚本正常退出，没有重跑科学任务。

[浏览器证据](../../reports/m2_mixing_platform_evidence_20261027_v0.1.0/browser.json)记录真实政策切换、English保留clipped_table、中文返回、图表锚点显示和20文件目录展开，以及保存AX文本与截图。隐藏Webview首次附着超时，改用同一浏览器可见面板后成功；一次失效变量绑定通过已创建tab ID恢复，没有换浏览器或停止服务。首次截图实际位于图表下部，另存`page.zh`用于页首交付，未修改原捕获。

![实际中文页首](../../reports/m2_mixing_platform_evidence_20261027_v0.1.0/page.zh.jpg)

![实际页面中的光谱图](../../reports/m2_mixing_platform_evidence_20261027_v0.1.0/figures.zh.jpg)

## 当前边界及后续

本轮只展示保存产物，没有启动新CR/正演/拟合。新会话从目录预留到运行就绪约137.75秒，不含此前准入；仍有启动延迟，没有通过缓存或关闭检查削弱既有约束。未运行全库/CI、移动视口、完整键盘/屏幕阅读器审计、控制台日志或展开原始总览图的逐幅视觉检查。不能据此声称所有设备与无障碍场景已验收。

I1–I3范围完成，页面已可用。下一建议回科研主线，优先整理已知物理覆盖与模型适用范围供后续选择，不自行增加新的物理扫描或质量门槛；本轮未新增该整理任务。推荐Sol高推理。
