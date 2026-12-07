# 统一页面中的五温度保存光谱

[English](m2_saved_comparison.en.md) · [物理与数据说明](m2_temperature_demo_comparison.zh.md)

该入口把已有Te=1、2、3、4、5 eV固定条件对比接入统一平台。
页面显示已核验的两幅图、五温度数值表和11个受限下载链接，不执行速率平均、CR、仪器传播或噪声采样。

## 使用

本轮保留会话供查看：`http://127.0.0.1:8770/comparison/index.zh.html`，
英文入口为`/comparison/index.en.html`；统一首页也有相应导航。
地址只在本机服务运行时有效。本轮会话为`reports/m2_comparison_platform_check_20261025_v0.1.0`。

以后启动新会话，在项目根目录执行，下列最后一个目录必须不存在：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.serve_m2_comparison_platform reports/m2_archive_compatibility_20261024_v0.1.0 reports/my_new_comparison_session
```

端口已占用时不接管其他服务；先用原首页停止按钮正常停止自己正在运行的会话。
确认任务完成后再停止，不强杀活动任务。旧入口与冻结文件保留。

## 展示内容

固定ne=1e16 m^-3、β(1s4)=0.01、β(1s2)=0.1、clipped_table、曝光0.1 s，
仪器为650–1100 nm、8192像素。完整参数可下载`request.snapshot.json`。

第一幅图的四个面板分别为绝对本征谱、单位面积本征谱、像素期望计数和去暗后的单位和像素信号。
本征谱归一化覆盖640–1200 nm及全部29支线，像素信号只覆盖仪器带内，不能逐点等同。
第二幅图为29支线占总线辐射的比例，横轴是谱线类别，标签才代表实际波长。

图采用期望谱，不是含噪ADC；1 eV像素期望峰值约0.127 counts，低于模型3 counts读噪标准差。
各温度其余条件固定，不能据此宣称ne、β未知时温度可唯一反演。
页面数值保留7位有效数字，下载文件保留原始精度。

## 来源与校验

正式数值来自`m2_temperature_demo_comparison_20261024_v0.1.0`；
图来自`m2_temperature_demo_check_20261024_v0.1.0`中已明确显示上下界的版本。
原自动图及数值数据不修改、不重算。

加载时核对已登记的比较内容SHA、279条来源记录、56个输出登记及独立显示核验文件SHA。
原子数据、计算配置、数组、表格、图和相关实现的来源均沿用既有冻结记录。
显示核验必须指向同一比较内容SHA；下载仅接受固定清单，不接受任意路径。
读请求继续核对来源；文件变化返回409，错误来源403，展示路由写请求405。

## 实际验证

项目根目录，Python前缀为`.venv-engineering-20261023/Scripts/python.exe -B -X utf8`：

```text
-m pytest tests/test_m2_saved_comparison.py tests/test_m2_parallel_runtime.py tests/test_m2_platform.py -q --tb=short --basetemp .pytest-m2-gallery-final-20261025 -o cache_dir=.pytest-demo-cache-20261024
-m ruff check src/arspectwin/platform/m2_saved_comparison.py src/arspectwin/platform/m2_comparison_assets.py src/arspectwin/platform/m2_comparison_runtime.py workflows/serve_m2_comparison_platform.py tests/test_m2_saved_comparison.py
-m ruff format --check src/arspectwin/platform/m2_saved_comparison.py src/arspectwin/platform/m2_comparison_assets.py src/arspectwin/platform/m2_comparison_runtime.py workflows/serve_m2_comparison_platform.py tests/test_m2_saved_comparison.py
-m mypy src/arspectwin/platform/m2_saved_comparison.py src/arspectwin/platform/m2_comparison_assets.py src/arspectwin/platform/m2_comparison_runtime.py workflows/serve_m2_comparison_platform.py
```

20测试通过/14.86秒；Ruff/格式5文件、mypy4模块通过。
真实HTTP：首页及中英页面正常，两幅PNG、CSV、NPZ下载与原文件字节一致；405/409/403符合预期。
原比较清单、数组、表、显示核验和图的前后哈希不变，任务数0→0。
实际浏览器确认中英切换、两幅图加载、五行数值及11下载链接。
[HTTP证据](../../reports/m2_comparison_platform_evidence_20261025_v0.1.0/http.json) ·
[浏览器记录](../../reports/m2_comparison_platform_evidence_20261025_v0.1.0/browser.json)。

本轮保留服务运行，没有重复测试已在前轮验证的实际停止流程。
未运行全库pytest、CI、安装、移动端和新的物理计算；Chrome DevTools未配置，浏览器验证使用可用CUA工具。
没有新增质量或科学结论门槛，也没有commit/push。

![中文页面](../../reports/m2_comparison_platform_evidence_20261025_v0.1.0/comparison.zh.png)
