# 保存机制诊断页面：G2/G3交付记录

日期：2026-10-26。对应[English](m2_mechanism_platform.en.md)。本记录承接[G1数据层](m2_saved_mechanisms.zh.md)，不改写历史验收。

## 已完成的行为

G1–G3已完成：D谱残差定位、E上能级通量账本、F主4s供体及变化分解已接入现有统一平台。页面读取保存产物，不启动科学计算。

- [中文入口](http://127.0.0.1:8770/mechanisms/index.zh.html) / [English](http://127.0.0.1:8770/mechanisms/index.en.html)。仅在本机服务运行期间可用。
- 选择811.5311、751.4652、750.3869 nm；切换语言时保留谱线。首页、历史和检索入口增加机制诊断卡片。
- 每线展示两种阈值政策的4条残差记录及6条上能级记录；811另有6条供体记录、7条速率×布居变化分解。
- 751/750页面明确提示供体尚未单独研究，不复用811的供体结论；“未研究”也不表示物理过程不存在。
- 811页面推荐5幅现存图；另外两线隐藏供体图。展开“版本与原始文件”可访问全部39个登记文件及D/E/F内容身份。
- 表格提供标题和列头，图片有替代文本，页面有跳转至正文链接；宽表格可以水平滚动。

```mermaid
flowchart LR
    D[保存谱残差 D] --> R[只读关联与来源核验 G1]
    E[保存上能级账本 E] --> R
    F[保存主4s供体账本 F] --> R
    R --> UI[中英文谱线页面 G2]
    UI --> P[残差 → 上能级 → 已研究供体]
    UI --> A[登记图像与原始文件]
    UI --> V[真实HTTP与浏览器验收 G3]
```

## 物理范围与解读

页面沿用D/E/F固定条件：候选温度2.25/2.5/2.75 eV、查询温度2.5 eV、ne=1e16 m^-3、两个逃逸因子0.01/0.1，以及zero_onset/clipped_table两政策。残差沿用已保存的亮度剖面结果；通量账本本身不乘亮度。

三主导谱线解释保存线域SSE的约81%–84%；811上能级存在显著逐级补给，其主4s供体的流出以已纳入的4s混合为主。这些是固定网络的残差/通量记账，不是因果消融、参数唯一可恢复性、置信区间或实测精度。未审定原始物理数据、缺失过程及此前覆盖限制仍然存在。页面没有扩展全温度网格或重新定义质量门槛。

## 实现与兼容

本轮新增四个代码文件：

| 文件 | 职责 |
|---|---|
| `src/arspectwin/platform/m2_mechanism_assets.py` | 转义保存文本、生成双语HTML/CSS、三线表格和下载链接 |
| `src/arspectwin/platform/m2_mechanism_runtime.py` | 扩展现有历史运行时，增加只读路由与来源核验；旧路由继续委托 |
| `workflows/serve_m2_mechanism_platform.py` | 启动新会话，承接原兼容包与登记表 |
| `tests/test_m2_mechanism_platform.py` | 渲染、转义、真实回环HTTP、拒绝路径及来源漂移测试 |

沿用已有Host/Origin/Sec-Fetch-Site检查；未知谱线404，未登记下载及来源漂移409，新路径写方法405，非法来源403。下载只能引用登记令牌。首页入口计数在响应层更新为11，冻结的旧app.js没有修改。

保持既有严格类型/静态门槛；动态HTTP处理器继承沿用既有局部`# type: ignore[misc]`模式，没有新增全局忽略或降低检查标准。新增页面无需新浏览器脚本或依赖。352条保护来源和3条新运行源码记录复核不变，冻结A/C/D/E/F和G1来源保持。

## 实际验证与异常记录

所有命令在项目根目录执行，Python前缀为`& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8`。

| 检查 | 实际命令/证据 | 结果与边界 |
|---|---|---|
| 定向测试 | `-m pytest tests/test_m2_mechanism_platform.py tests/test_m2_saved_mechanisms.py -q --tb=short --basetemp .pytest-mechanism-platform-final2-20261026 -o cache_dir=.pytest-demo-cache-20261024` | 16通过，19.57秒；不等于全量测试 |
| 静态 | `-m ruff check`及`-m ruff format --check`后接上述四个新增代码文件 | 四文件通过；测试文件末次仅格式调整 |
| 类型 | `MYPYPATH=src`，`-m mypy --follow-imports=silent --explicit-package-bases`后接三个新增实现文件 | 三实现文件通过 |
| 首次真实HTTP | [verify_http.py](../../reports/m2_mechanism_platform_evidence_20261026_v0.1.0/verify_http.py) | 13页面、39下载逐字节比较、10拒绝断言已执行成功；随后元数据解析KeyError退出，不能称该脚本整体成功 |
| 补充元数据与来源核验 | [verify_metadata.py](../../reports/m2_mechanism_platform_evidence_20261026_v0.1.0/verify_metadata.py) | 按实际`runtime`信封解析，确认精确会话、运行中、0科学任务；352保护来源+3新增源码核验通过，没有重跑下载 |
| 真实浏览器 | [browser.json](../../reports/m2_mechanism_platform_evidence_20261026_v0.1.0/browser.json)及保存的AX文本/截图 | 811中英切换、751英文未研究提示、750中文提示、展开下载、返回811通过 |
| 回归敏感性 | [mutation.json](../../reports/m2_mechanism_platform_evidence_20261026_v0.1.0/mutation.json) | 仅内存移除GET来源检查后，回归按预期失败；生产源码未变，与正常16项通过分开记录 |

首次回环测试发现`:g`把811.5311路由截成811.531，现统一为四位小数并通过回归。完整HTTP脚本末尾误把`/api/meta`根对象当运行时；保留[原错误](../../reports/m2_mechanism_platform_evidence_20261026_v0.1.0/http.failure.json)，以独立补充校验完成。首阶段逐请求耗时和响应哈希数组未落盘，因此不补造明细；[首阶段记录](../../reports/m2_mechanism_platform_evidence_20261026_v0.1.0/http.initial-phase.json)明确证据来自脚本到达该错误位置前的已完成断言。

[汇总HTTP证据](../../reports/m2_mechanism_platform_evidence_20261026_v0.1.0/http.json)状态为`passed_with_retained_initial_schema_error`。浏览器截图实际为JPEG；保留最初扩展名为.png的捕获字节，以逐字节相同的.jpg副本交付，不做图像加工。

![实际中文页面](../../reports/m2_mechanism_platform_evidence_20261026_v0.1.0/overview.zh.jpg)

![751英文未研究提示](../../reports/m2_mechanism_platform_evidence_20261026_v0.1.0/donor-not-studied.en.jpg)

## 会话、限制与后续

新会话目录为`reports/m2_mechanism_platform_check_20261026_v0.1.0`。启动前确认8770/8771/8772空闲，没有停止旧服务。启动命令：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.serve_m2_mechanism_platform reports/m2_archive_compatibility_20261024_v0.1.0 reports/m2_mechanism_platform_check_20261026_v0.1.0
```

这是本次已运行命令的记录；不要在该目录仍有会话时重复执行。未来重启使用新的会话目录，并先核对端口归属。从本次会话预留到运行就绪约250.97秒，不含此前准入耗时，启动延迟仍待改善。本次交付时保留本机服务运行；没有新增M2/检索任务、原生预测或自动科学执行，没有commit/push/发布。

未运行全量测试/CI、移动端视口、完整键盘/屏幕阅读器审计、控制台日志检查或全部懒加载图片的逐幅视觉审查。自审覆盖路由精度、供体范围、转义/下载边界、旧路由委托和来源保持；未发现本片交付阻断项，以上限制保留。

总体已从“产生模拟光谱”推进到“解释温度谱差来自哪些谱线、哪些上能级及已研究供体”，并可在平台查看。下一建议返回物理主线：先拟定限定范围的4s混合受控扰动，区分通量占比与谱形敏感性；本片未实施该新计算，不增质量门槛。推荐Sol高推理。
