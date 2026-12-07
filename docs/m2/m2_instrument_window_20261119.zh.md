# 保存布居的可选仪器波段正演

`workflows.simulate_m2_instrument_window` 读取自描述壁面算例中的两组已保存布居，仅更改检测器波长窗口与像素数，使用原始源谱、谱线参数、仪器响应、展宽、曝光和转换参数重新传播。为避免未验证外推，新窗口必须位于原650–1100 nm检测器波段内；若原仪器存在坏像素，当前不自动重映射而拒绝。它不能用来声称已验证更宽的 OES 波段或实际仪器标定。

在项目根目录用项目虚拟环境运行（输出目录须不存在）：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.simulate_m2_instrument_window reports/m2_return_self_describing_3pct_20261119_v0.1.0 reports/m2_instrument_window_700_900_20261119_v0.1.0 --min-nm 700 --max-nm 900 --pixels 2048
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.export_m2_instrument_window reports/m2_instrument_window_700_900_20261119_v0.1.0 reports/m2_instrument_window_700_900_csv_20261119_v0.1.0
```

[像素 CSV](../../reports/m2_instrument_window_700_900_csv_20261119_v0.1.0/expected_pixels.csv)包含2048个空气波长中心和两政策的期望线性计数，含暗计数；源案例是3%假想激发态返回。窗口内每个像素覆盖的宽度不同于原8192像素算例，不能直接逐像素相减作为仪器变化影响。

两次光谱正演、零新平均/布居求解；543条来源及输出绑定核验，两政策各29条源线辐亮度与旧结果一致（rtol=1e-13），两政策2048个波长和计数与CSV逐元素一致。项目根目录 `pytest tests/test_m2_instrument_window.py tests/test_m2_described_pixels.py -q --tb=short -o cache_dir=.pytest-demo-cache-20261024`：3项通过（6.66秒）；两个工作流与测试Ruff通过。不同窗口的全组合、实测仪器、浏览器显示及全库测试未运行。

## 标准命令流程

在项目根目录、项目虚拟环境中，以下命令从保存布居生成指定仪器窗口、导出像素，再计算选定波段的几何界；每个输出目录均须不存在：

```powershell
$arspec = '.\.venv-engineering-20261023\Scripts\arspec.exe'
& $arspec simulate instrument-window reports/m2_return_self_describing_3pct_20261119_v0.1.0 reports/window_NEW --min-nm 700 --max-nm 900 --pixels 2048
& $arspec simulate export-instrument-window reports/window_NEW reports/window_csv_NEW
& $arspec simulate detector-band reports/window_NEW reports/window_band_NEW --min-nm 811.1311 --max-nm 811.9311
```

这些命令依赖仓库工作流和科研产物，独立安装包不保证可用。已验证命令帮助、替身分派及实际CLI导出；实际CLI导出CSV与原工作流导出哈希一致。本轮未通过新CLI重新运行仪器正演。5项相关测试和Ruff通过。波段报告是非负期望信号的几何界，不是置信区间或自动隔离单线。

## 750–850 nm 命令行端到端示例（2026-11-20）

在项目根目录实际执行，输出目录均为新目录：

```powershell
& .\.venv-engineering-20261023\Scripts\arspec.exe simulate instrument-window reports/m2_return_self_describing_3pct_20261119_v0.1.0 reports/m2_cli_window_750_850_20261120_v0.1.0 --min-nm 750 --max-nm 850 --pixels 1024
& .\.venv-engineering-20261023\Scripts\arspec.exe simulate export-instrument-window reports/m2_cli_window_750_850_20261120_v0.1.0 reports/m2_cli_window_750_850_csv_20261120_v0.1.0
& .\.venv-engineering-20261023\Scripts\arspec.exe simulate detector-band reports/m2_cli_window_750_850_20261120_v0.1.0 reports/m2_cli_window_750_850_band_20261120_v0.1.0 --min-nm 811.1311 --max-nm 811.9311
```

[像素数据](../../reports/m2_cli_window_750_850_csv_20261120_v0.1.0/expected_pixels.csv)中1024个波长中心及两政策的计数与保存数组逐项一致；窗口与波段产物的输出哈希已核验。窗口清单显示2次光谱传播、0次速率平均、0次布居求解。该波段有8个完全包含及10个相交像素，扣暗后的几何界分别为 zero_onset 372.93984460752637–372.9398446075264、clipped_table 313.9095803931207–313.9095803931208 计数。界依赖连续扣暗期望信号非负及暗计数已知；不表示统计置信区间或独立谱线。本次未运行全库测试或实验仪器验证；命令链依赖项目仓库和既有科研产物。

## 已保存窗口的双语谱图预览（2026-11-20）

项目根目录执行 `& 'C:/Users/15418/.workbuddy/binaries/python/envs/default/Scripts/python.exe' -B -X utf8 -m workflows.plot_m2_instrument_window reports/m2_cli_window_750_850_20261120_v0.1.0 <新输出目录>`，输出中英文 PNG、PDF 和保留文字的 SVG，使用项目图稿 profile 的配色与字号。脚本在绘制前检查两个数组与清单内输出哈希，以及波长和计数的形状、有限性与波长顺序；不核验完整来源链，不重算谱。曲线连接像素中心的期望线性计数，含暗计数，不是无噪声连续源谱。

本次[中文预览](../../reports/m2_cli_window_750_850_figure_20261120_v0.1.0/spectrum.zh.png)及英文预览已目视检查，PDF文字和碰撞子检查通过。工作站整体审计未通过：旧全局profile的对比度检查失败，SVG示意图检查返回 NOT AUDITABLE；检查记录保存在图目录中，项目profile的角色标记也未完成，故图仅供当前结果预览，不作为已完成规范审查的正式图稿。2项输入拒绝测试、Ruff与格式检查通过；全库测试和其他仪器窗口未运行。

### 来源校验补充（2026-11-20）

上述“不核验完整来源链”描述适用于初版。现行绘图脚本先通过项目虚拟环境调用既有 `checked_parent`，核验完成状态、清单内容摘要、来源绑定及声明的输出哈希；再读取数组并拒绝负的期望计数。运行时须从项目根目录调用，且项目虚拟环境与绘图工作站环境均需可用。绘图前核验不保证绘图过程中外部文件不变。已用原750–850 nm保存结果重生成 `reports/m2_cli_window_750_850_figure_checked_20261120_v0.1.0`；四项针对性测试、Ruff和格式检查通过。未重新运行物理模型或全库测试；前述正式图稿审计限制仍然适用。

### 样式标记与图稿检查补充（2026-11-20）

绘图脚本沿用已有光谱图做法，在SVG标记项目profile和文字、曲线等角色；同时让文字、坐标轴及背景使用项目profile颜色。初次标记因色值大小写不一致将曲线误标，已修复并增加测试；初次结果保留。新生成的 `reports/m2_cli_window_750_850_figure_styled_20261120_v0.1.1` 中，人工核对双语图，SVG均有18个可编辑文字元素，曲线和图例的蓝色/橙色角色各2项且橙色虚线；两PDF宽425.2 pt，字为8/9 pt且字体嵌入，PDF碰撞检查均为0失败/0警告。5项测试、Ruff和格式通过。未重新执行工作站整套审计；此前旧全局profile对比度失败与SVG示意图不可审计的限制不能据此宣称已解决。本轮不作期刊合规或物理精度声明。

### 标准命令查看窗口光谱（2026-11-20）

在项目根目录执行：

```powershell
& .\.venv-engineering-20261023\Scripts\arspec.exe simulate plot-instrument-window reports/m2_cli_window_750_850_20261120_v0.1.0 <新图目录>
```

该命令调用本机科研绘图工作站隔离环境及项目绘图脚本，先核验保存产物来源，再生成中英文 PNG/PDF/SVG；不会运行物理正演。图目录须不存在，且项目环境和工作站环境均须可用。实际命令已输出 `reports/m2_cli_window_750_850_cli_figure_20261120_v0.1.0` 的6个文件；命令分派、错误传递、缺少工作站和非项目目录拒绝已测试。图稿完整工作站审计未重跑，前述限制仍适用；独立安装包不保证提供仓库工作流。

### 图稿与源结果的对应记录（2026-11-20）

当前绘图命令新增 `manifest.json`：记录来源清单的路径和哈希、绘图脚本/项目样式/工作站样式内核的哈希、六份图的哈希及零物理正演。绘图前后复用既有来源核验；若来源清单或上述绘图输入在绘制期间变化，不写完成清单。记录不包含全部运行环境及字体文件，单独的哈希也不代表物理正确性或图稿审计通过。旧图目录保留且不会补写清单。实际新输出 `reports/m2_cli_window_750_850_figure_manifest_20261120_v0.1.0` 的1份来源清单、3项绘图输入和6份图哈希已回读核对；10项绘图/CLI测试、Ruff和格式通过。

### 在 M2 页面查看保存窗口（2026-11-20）

从项目根目录启动独立本机会话，目录必须是新目录：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.serve_m2_window_platform reports/m2_cli_window_750_850_figure_manifest_20261120_v0.1.0 <新会话目录> --port 8780
```

在输出的本机地址打开M2页面，点击“已保存窗口 / Saved window”；支持中英文切换与本语言PNG/PDF/SVG。只读页面显示窗口范围、像素数和含暗计数的合成期望图，访问不启动正演。该入口选定一份已生成图稿，不提供页面内任意路径浏览；关停启动进程即可结束服务，端口占用时不接管现有进程。

真实HTTP联调中原M2页面、任务目录、两语言页面及PNG读取成功，PNG字节与本地文件一致；未登记路径404、窗口POST 405、跨来源请求403；访问后任务数为0。两项针对性测试验证变更图拒绝及清单缺失拒绝，Ruff/格式通过。页面/图稿的完整浏览器视觉、全库测试及全套工作站图稿审计未运行；记录哈希用于追溯而不证明物理精度。本例为3%假想激发态返回算例，详情参见前述源案例说明。

2026-11-23 补充：本机浏览器实际从M2页进入窗口中文页，确认光谱图显示及750–850 nm、1024像素说明，切换英文页成功；浏览后任务目录为0。未测试下载按钮、移动端或完整图稿审计。

### 多个已保存窗口（2026-11-23）

启动时可重复传入 `--extra-window <图稿目录>`，页面用波段和像素数链接切换。示例在原启动命令的 `--port 8780` 前增加 `--extra-window reports/m2_window_700_900_figure_manifest_20261123_v0.1.0`；两个图目录需事先生成并通过来源核验。700–900 nm图复用既有保存谱，无新物理正演。实际HTTP检查了两窗口及英文页、第二窗口图片字节一致、未登记编号404和任务数0；2项相关测试及Ruff通过。多窗口浏览器视觉与下载未测试，正式图稿审计限制不变。

2026-11-24 补充：多窗口页面支持当前语言入口、当前波段标记和图稿下载。此前浏览器实际从英文M2页面切换至700–900 nm窗口，再切换中文并查看图像，PNG下载与保存文件逐字节一致；三种中文图稿HTTP返回与文件一致，浏览后任务数为0。项目根目录相关测试10项通过；Ruff及格式检查已通过。移动端与完整图稿审计未验收。

### 查看算例与仪器条件（2026-11-24）

在已保存窗口的谱图上方展开“算例与仪器条件”。曝光时间和波长介质来自本窗口清单登记的仪器文件。电子温度、外给电子密度和两个逃逸因子来自生成壁面返回布居所用的中性–离子动力学汇总。总核密度和假想激发态壁面返回比例来自壁面返回算例请求。只有来源可唯一确定且两种截面阈值政策的动力学条件一致时，页面才展示布居条件。波段与像素数均相同的导航项会附窗口结果目录名，便于辨认。

750–850 nm（1024 像素）和 700–900 nm（2048 像素）的保存示例都使用空气波长、0.1 s 曝光、2.5 eV 电子温度、2×10¹⁶ m⁻³ 外给电子密度、0.02/0.2 逃逸因子、10²⁰ m⁻³ 总核密度，以及 3% 假想激发态壁面返回。实际本机 HTTP 联调核对两窗口的中英文条件、选中标记和对应下载链接，任务目录为空。10 项相关测试、Ruff 和格式检查通过。本次未做浏览器视觉或移动端验收。

同一留出算例在两种自定义仪器窗口的排序对照见 [M2 自定义仪器窗口的 2.5 eV 留出比较](m2_window_holdout_20261124.zh.md)。

### 查看留出温度检索（2026-11-28）

在项目根目录用 PowerShell 启动。

```powershell
.\Start-ArSpecTwin-M2-Window.ps1 -WithHoldouts
```

打开脚本输出的本机地址，由“已保存窗口”进入默认的 700–900 nm 窗口。运行脚本时可省略 `-WithHoldouts` 以查看两个保存窗口，也可用 `-Port 0` 让系统分配端口。脚本在 `reports` 下为每次启动生成会话目录，`-SessionDirectory` 可指定新目录。相对目录以项目根目录为基准。

需要自选产物时，可从项目根目录直接调用窗口工作流。

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.serve_m2_window_platform reports/m2_cli_window_750_850_figure_manifest_20261120_v0.1.0 reports/m2_window_holdout_platform_NEW --port 8780 --extra-window reports/m2_window_700_900_figure_manifest_20261123_v0.1.0 --holdout-results reports/m2_window_local_holdouts_700_900_20261128_v0.1.0 reports/m2_window_local_gap_700_900_20261128_v0.1.0
```

在 700–900 nm 窗口打开“留出温度检索”。页面标题下标出独立合成算例和数据审查状态，可切换中英文，查看 2.25 与 2.75 eV 的检索排序和两候选分差，也可展开每种谱线组合的逐窗贡献。页面显示电子密度和两个逃逸因子均可变化的分组。完整排序 CSV 包含其他三种参数分组。下载区提供三份 CSV 和两份来源清单。 [留出排序说明](m2_window_local_holdouts_20261128.zh.md) · [逐窗分差说明](m2_window_local_gap_20261128.zh.md)

`--holdout-results` 接收排名产物目录和对应分差产物目录。启动时核验它们的来源及仪器设置，至少一个已登记窗口须使用完全相同的仪器设置。只读入口出现在匹配的窗口上。省略该选项即可沿用原来的窗口查看方式。

项目根目录的定向验证命令如下。

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_m2_window_platform.py tests/test_m2_window_plot.py tests/test_cli_window_plot.py -q --tb=short -o cache_dir=.pytest-demo-cache-20261024
```

14 项定向测试、Ruff 和格式检查通过。实际启动两个窗口，HTTP 核对两种语言、20 组可展开的窗口贡献表及五份逐字节匹配的下载。未登记结果、写请求与跨来源请求分别返回 404、405、403。只登记不匹配的仪器时，启动在创建会话前退出。访问后未创建计算任务，测试端口已关闭。无头 Chrome 启动失败，应用浏览器连接超时，视觉与点击交互未验收。

简化启动脚本从外部目录实启验收了有无 `-WithHoldouts` 的两种路径。两窗中英文页面、可选排序 CSV、空任务目录和已有会话拒绝均符合预期。修复 Windows `Ctrl+Break` 后复测确认端口关闭，且会话记录为 `stopped`。PowerShell 解析器、Ruff、格式检查和项目根目录的 12 项定向测试通过。

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_m2_window_platform.py tests/test_m2_platform.py -q --tb=short -o cache_dir=.pytest-demo-cache-20261024
```
