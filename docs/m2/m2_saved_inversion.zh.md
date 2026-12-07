# M2保存反演结果与参数诊断页面

[English](m2_saved_inversion.en.md) · [五温度光谱页](m2_saved_comparison.zh.md)

新入口将已有连续精修、局部剖面和已知β条件对照接入统一平台。
它展示保存的图、原始分数及状态，不运行优化、CR、速率平均或噪声采样。
温度排序是否改善与ne/β是否可恢复在不同章节解释，避免由较低SSE推断参数唯一。

## 启动与访问

项目根目录执行，最后一个会话目录必须不存在：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.serve_m2_inversion_platform reports/m2_archive_compatibility_20261024_v0.1.0 reports/my_new_inversion_session
```

默认统一首页为`http://127.0.0.1:8770/`，诊断页为`/inversion/index.zh.html`，
英文为`/inversion/index.en.html`。M2模拟页和五温度对比页继续提供，首页注明九个入口。
本轮新会话为`reports/m2_inversion_platform_check_20261025_v0.1.0`。
已有端口不能直接接管；本轮先确认旧比较会话的完整身份、空闲状态，再按原接口正常停止，
进程退出0、状态stopped及三端口释放后启动新会话。活动任务不强杀。

## 读图与数值

温度排序表从80组保存案例CSV汇总，每一行有20组。网格→精修的Te首位匹配数为：
期望双曝光19→20、期望单曝光19→20、含噪双曝光19→20、含噪单曝光17→19。
这是同一模型下的合成案例描述，不是实验准确率，Te仍限于1/2/3/4/5 eV。
含噪保存解中31/40组参数贴搜索边界，不能凭温度排序提升宣称所有参数可可靠恢复。

局部剖面部分复用heldout-10/18的8组代表观测。固定的是先前由观测选出的Te，而非真值。
每节点重拟合另两个坐标，亮度自由。原始加权SSE不是概率、置信度或误判率；
有限起点的局部结果不能保证全局剖面最小值或提供置信区间。
补偿图密度坐标为`log10(ne / 10^16 m^-3)`，即原log密度坐标减去16，其他坐标为log逃逸因子。

已知β部分用合成真实β作理想对照，观测、Te选择、密度节点及政策集合沿用原分析，
不混入盲反演表现。每条ΔSSE曲线减去自身采样最低值；左右列尺度不同，不能仅比较视觉宽度。
表保留原始SSE跨度，例：heldout-18含噪双曝光由0.394342变为9573.278；
heldout-10仅由0.000212349变为0.0310271，并非普遍消除密度弱约束。
heldout-10含噪单曝光仍在错选5 eV（真实1 eV）下诊断，页面明确保留该限制。

## 来源与下载

三组冻结产物：

- `m2_continuous_refinement_20261023_v0.1.0`：温度排序、尝试状态、逐Te分数及精修图。
- `m2_parameter_profiles_20261024_v0.1.0`：原始剖面SSE、参数补偿、网格基线和真值标记。
- `m2_fixed_beta_control_20261024_v0.1.0`：逐节点对照、原始跨度及线性ΔSSE图。

加载时核对三份已登记内容SHA、全部来源和登记输出，合并后298条来源绑定。
提供7幅原图及39项受限下载（CSV、PNG/SVG、中英报告、请求和清单）；不接受任意路径。
源码、原结果与旧入口保持冻结，显示统计只是对已有CSV计数，不重算物理。
读取时重新核验，漂移409；错误来源403；诊断页面写请求405。原模拟POST门控继续继承。

## 验证

实际目录为项目根，使用`.venv-engineering-20261023/Scripts/python.exe -B -X utf8`：

```text
-m pytest tests/test_m2_saved_inversion.py tests/test_m2_saved_comparison.py tests/test_m2_parallel_runtime.py tests/test_m2_platform.py -q --tb=short --basetemp .pytest-m2-inversion-final2-20261025 -o cache_dir=.pytest-demo-cache-20261024
-m ruff check src/arspectwin/platform/m2_saved_inversion.py src/arspectwin/platform/m2_inversion_assets.py src/arspectwin/platform/m2_inversion_runtime.py workflows/serve_m2_inversion_platform.py tests/test_m2_saved_inversion.py
-m ruff format --check src/arspectwin/platform/m2_saved_inversion.py src/arspectwin/platform/m2_inversion_assets.py src/arspectwin/platform/m2_inversion_runtime.py workflows/serve_m2_inversion_platform.py tests/test_m2_saved_inversion.py
-m mypy src/arspectwin/platform/m2_saved_inversion.py src/arspectwin/platform/m2_inversion_assets.py src/arspectwin/platform/m2_inversion_runtime.py workflows/serve_m2_inversion_platform.py
```

26测试通过/29.86秒；Ruff/格式5文件、mypy4模块通过。
覆盖保存案例计数、贴边统计、初始清单身份、CSV/图/清单变化拒绝、固定下载、中英HTTP和只读405，
并回归原光谱展示、并行核验和M2请求门控。
[真实来源核对](../../reports/m2_inversion_platform_evidence_20261025_v0.1.0/admission.json) ·
[旧会话正常关闭](../../reports/m2_inversion_platform_evidence_20261025_v0.1.0/previous_shutdown.json)。
真实HTTP/浏览器证据与最终状态以本轮证据目录和进度日志为准；未运行全库、CI、安装或新物理计算。

真实检查已完成：首页、首页脚本、中英诊断页及旧五温度页均200，首页九入口计数正确。
跨三报告的3幅代表PNG与3份CSV逐字节一致，三份原清单及上述6文件前后哈希不变。
写入405、未登记下载409、错误Origin403，M2任务数0→0；4份新增实现的会话来源绑定独立核对。
浏览器首次隐藏视图未挂载、标签清单为空，改为可见视图后验证成功；中英切换、80组/31贴边/40含噪、
原始SSE和理想β说明均可见，7幅图全部完成加载。该视图问题未修改代码或数据。
[HTTP证据](../../reports/m2_inversion_platform_evidence_20261025_v0.1.0/http.json) ·
[浏览器证据](../../reports/m2_inversion_platform_evidence_20261025_v0.1.0/browser.json) ·
[跨阶段案例身份](../../reports/m2_inversion_platform_evidence_20261025_v0.1.0/case_identity.json)。

新会话保留运行供查看，本轮不重复已经验证的停止流程。后续接入其他模块前，仍需核对自己的会话身份及空闲状态再正常关闭。
下一步是把已有M2模拟任务的观测输出接入现有多曝光检索接口，先核对仪器/坐标/曝光/噪声字段，
再复用保存任务验证，不训练新模型或引入新的统计门槛。

![中文诊断页](../../reports/m2_inversion_platform_evidence_20261025_v0.1.0/inversion.zh.png)
