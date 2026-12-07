# 逐像素有符号残差：页面与科研图

2026-10-28 · [English](m2_pixel_residuals.en.md)

RP1–RP3复用已有2.5 eV查询、2.25/2.75 eV候选、两种阈值政策和保存亮度系数，重建8条8192像素残差。上一步只有SSE与相对L2，本步把偏差定位到具体像素，并区分候选偏高或偏低。没有截面平均、CR求解、新正演、噪声采样或重新拟合。

## 1. 定义与图的阅读方式

设q为查询期望计数，c为候选期望计数，d为共同暗计数0.02，a为保存的亮度系数：

`r = a × (c − d) − (q − d)`。

r>0表示候选偏高，r<0表示偏低；a=1对应固定亮度，另一方式直接读取原CSV中的非负系数。暗计数不随a缩放，计算不重新估计a。平方和使用全8192像素，不能把局部图的截取范围误作SSE范围。

```mermaid
flowchart LR
    A[保存查询/候选NPZ] --> D[核对政策/候选ID/直接正演数组]
    B[保存a和SSE的CSV] --> D
    C[原像素空气波长轴] --> E[按原采样点绘图]
    D --> F[r=a*c_signal-q_signal]
    F --> E
    F --> G[全谱SSE/最大绝对残差像素]
    E --> H[650–1100 nm全图 / 745–825 nm局部图]
    G --> I[原SSE对照 / CSV与NPZ导出]
```

蓝色始终是2.25 eV，橙色始终是2.75 eV；上行zero_onset，下行clipped_table；左列固定亮度，右列允许补偿。相同亮度方式在两政策以及全谱/局部图间保持一致的对称纵轴，纵轴为绝对counts/pixel。左右两列纵轴范围不同，比较时需读刻度。SVG保留全部可见采样点，没有抽稀、插值或归一化。

![全波段残差](../../reports/m2_pixel_residuals_20261028_v0.1.0/residuals-full.png)

![局部残差](../../reports/m2_pixel_residuals_20261028_v0.1.0/residuals-zoom.png)

## 2. 实际保存结果

八组条件的最大绝对单像素残差均位于空气波长811.526489 nm的像素中心；它邻近811.5311 nm谱线，但不能将采样像素中心写成原子谱线中心。

| 政策 | 候选Te / eV | 固定亮度该像素残差 / counts | 补偿后该像素残差 / counts |
|---|---:|---:|---:|
| zero_onset | 2.25 | −403.646 | −31.336 |
| zero_onset | 2.75 | +648.682 | +27.569 |
| clipped_table | 2.25 | −343.424 | −33.141 |
| clipped_table | 2.75 | +555.780 | +29.562 |

亮度补偿后整体偏差缩小，750/751 nm附近仍有正负结构；这表明剩余差异不能由一个整体幅度因子完全消去。这里只报告这些固定合成条件的结果，单像素最大值不能替代全谱SSE，也不能据此确定唯一温度或物理缺项原因。

八条残差的NumPy平方和与原CSV保存SSE逐项完全相等，差值为0。另用Python逐元素算术与`math.fsum`独立重建：65536个残差值与导出数组完全相等；补偿求和与保存SSE的最大相对差2.0061×10⁻¹⁶。该差是本次数值求和的观测结果，不是物理误差、精度门槛或新容差。

页面a采用便读位数，计算读取CSV双精度值。科研图、数组和数值位于[成功产物](../../reports/m2_pixel_residuals_20261028_v0.1.0/pixel-residuals.manifest.json)：8行summary CSV、8条残差与两套波长轴的NPZ、全谱/局部PNG与SVG、双语简报，共8个绑定输出、308来源绑定。PNG与SVG已视觉检查。

## 3. 页面和使用入口

原`/nodes/2.5/zero_onset/index.zh.html`等节点页新增“有符号残差图”导航；上方节点与留出比较继续显示。残差查询始终为2.5 eV，浏览其他温度不会改变该定义。既有14份下载继续由原处理器提供，本步导出的科研图和残差文件通过上述报告链接读取。

项目根目录，新会话目录必须不存在：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.serve_m2_pixel_residuals reports/m2_archive_compatibility_20261024_v0.1.0 <new-session>
```

`m2_saved_pixel_residuals.py`继承保存比较读取器，核对查询、候选ID和数组，使用保存a构造残差；`m2_pixel_residual_assets.py`提供双语SVG；`m2_pixel_residual_runtime.py`仅追加页面响应，继续复用原路由/下载/请求守卫。`export_m2_pixel_residuals.py`提供一次性科研导出，输出已存在时拒绝覆盖。N/NC源码与历史报告不改写。

## 4. 验证范围与下一步

项目根目录、解释器`.venv-engineering-20261023/Scripts/python.exe -B -X utf8`：

```text
-m pytest tests/test_m2_pixel_residuals.py tests/test_m2_node_comparison.py -q --tb=short --basetemp .pytest-pixel-residual-final-20261028 -o cache_dir=.pytest-demo-cache-20261024
-m workflows.export_m2_pixel_residuals reports/m2_pixel_residuals_20261028_v0.1.0
reports/m2_pixel_residual_evidence_20261028_v0.1.0/verify.py
reports/m2_pixel_residual_evidence_20261028_v0.1.0/verify_http.py
```

38项定向测试13.99秒通过，六文件Ruff/format与五实现mypy通过。独立核验实际检查308来源/8输出及全部八条曲线。HTTP联调的最终页面、下载、拒绝和关闭状态见[验证凭据](../../reports/m2_pixel_residual_evidence_20261028_v0.1.0/validation.json)。初始静态检查发现长行及NPZ关键字类型提示，修正后通过；没有降低门槛。

本轮验证真实读取器和节点/比较/残差HTTP处理器链；完整多服务启动、浏览器视觉/移动/无障碍、全库、CI、wheel和其他平台未运行。科研PNG视觉检查不能替代浏览器验收。没有新增质量门槛、物理批准或commit/push。

下一步可用同一残差数组分解750/751/811附近的SSE贡献，量化各局部特征对排序的影响，再链接既有谱线机制解释；继续避免新正演和重复扫描。推荐Sol高推理。
