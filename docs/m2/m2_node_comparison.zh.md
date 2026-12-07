# 保存留出比较：亮度补偿与温度排序页面

2026-10-28 · [English](m2_node_comparison.en.md)

NC1–NC3在已有非整数温度页面接入保存的留出比较。目的是让用户在看到光谱后，能继续判断“幅度相差多少、补偿后谱形还差多少、温度排序为何改变”。使用原56条分数，没有重新求解CR、生成光谱、优化参数或运行扫描。

## 1. 页面与计算合同

页面上方仍浏览六组直接正演。下方“2.5 eV留出查询”始终以同政策的2.5 eV保存谱为查询；切换上方2.25或2.75 eV不会改变这个查询定义。语言和政策沿用上方选择。

```mermaid
flowchart LR
    A[已核验的三温度两政策节点产物] --> B[保存holdout-scores.csv:56条]
    B --> C[两政策 × 两域 × 两方式 × 七候选]
    C --> D[固定亮度:a=1]
    C --> E[自由亮度:保存的非负投影a]
    D --> F[排序/原始SSE/线性ΔSSE/相对L2]
    E --> F
    F --> G[原节点页的双语比较区]
```

候选温度为1、2、2.25、2.75、3、4、5 eV，排除查询自身。密度、两个β、仪器和同组阈值政策匹配。页面展示四张排名表与首位摘要：29线辐亮度/8192像素分别比较固定和自由亮度。线域SSE单位为(W m⁻² sr⁻¹)²，像素域为counts²，不跨域相加或比较大小。

设查询信号为q、候选信号为c：固定方式a=1，自由方式使用保存的a=max(0,cᵀq/cᵀc)。原始SSE=Σ(ac−q)²，线性ΔSSE=SSE−同域同政策同方式最低SSE。相对L2=‖ac−q‖/‖q‖。像素域先从查询和候选中扣去共同0.02暗计数，再缩放信号，不能连暗计数一起放大。本步只读保存分数；ΔSSE减法和百分比属于显示，不重新拟合a。

## 2. 应如何解读保存结果

| 政策 | 观测域 | 固定亮度首位 | 相对L2 | 自由亮度首位 | 保存a | 相对L2 |
|---|---|---:|---:|---:|---:|---:|
| zero_onset | 像素 | 2.25 eV | 48.9412% | 2.75 eV | 0.569553 | 4.1130% |
| clipped_table | 像素 | 2.25 eV | 48.7636% | 2.75 eV | 0.571289 | 4.5344% |

线域同样从2.25变为2.75 eV，但其分数与像素域分开保存。固定方式同时比较幅度与谱形；自由方式允许一个整体缩放因子吸收亮度差，排序更侧重缩放后的形状。选择2.75并不意味着恢复了查询真值2.5 eV，因为候选中本来没有2.5 eV。该对照是看到旧结果后设计的定向合成分析，不能解释为独立盲测准确率、置信区间或实测精度。

当前只显示保存的相对残差范数和原比较图；逐像素有符号残差曲线尚未实现。

## 3. 使用和实现

项目根目录使用新显式入口；将`<new-session>`替换为不存在的目录。服务继续遵循原端口所有权与来源核验规则。完整平台启动较慢，上一轮约296秒是历史测量，本轮未重跑完整启动。

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.serve_m2_node_comparison reports/m2_archive_compatibility_20261024_v0.1.0 <new-session>
```

仍使用`/nodes/2.5/zero_onset/index.zh.html`等原页面路由，顶部增加比较区跳转。四份新增注册下载位于`/node-comparison/download/`：原始56行分数CSV、已保存比较NPZ及PNG/SVG。旧节点的10份下载继续保留。

新实现：`m2_saved_node_comparison.py`读取/核对八组完整排名并计算显示ΔSSE；`m2_node_comparison_assets.py`渲染比较区；`m2_node_comparison_runtime.py`在冻结节点页响应中插入该区，注册下载沿用原请求守卫；`serve_m2_node_comparison.py`提供启动入口。新成员使用`node_comparison`，避免与继承链已有`comparison`成员重名。没有修改上一轮N阶段的源码/测试，也没有重签旧产物。

未知页面404，未注册下载或来源漂移409，非法Host/Origin/Sec-Fetch-Site403，写方法405。旧路由继续委托。只有原父manifest登记并核验过的文件可导出。

## 4. 验证与限制

项目根目录、解释器`.venv-engineering-20261023/Scripts/python.exe`，共同前缀`-B -X utf8`：

```text
-m pytest tests/test_m2_node_comparison.py tests/test_m2_node_platform.py -q --tb=short --basetemp .pytest-node-comparison-final-20261028 -o cache_dir=.pytest-demo-cache-20261024 --junitxml=reports/m2_node_comparison_evidence_20261028_v0.1.0/pytest.xml
reports/m2_node_comparison_evidence_20261028_v0.1.0/verify_http.py
```

36项定向测试通过，耗时25.03秒；五文件Ruff/format、四实现mypy通过。首次静态检查发现继承成员重名及两处长行；已修复。行为测试首轮15通过/2失败来自中文全段文字计数，修正为检查四个ΔSSE表头后通过，未弱化产品拒绝行为。

原数据联调使用真实读取器和节点/比较HTTP处理器链，核对保存分数、下载和请求拒绝，并检查联调前后源码身份一致。[实际凭据](../../reports/m2_node_comparison_evidence_20261028_v0.1.0/validation.json)给出最终状态。这个范围没有重新验证完整多服务启动、浏览器视觉/移动/无障碍、全库、CI、wheel或其他平台。上一轮完整启动证据按历史保留，不算本轮通过项。

本轮没有新增质量门槛、物理批准、计算扫描或commit/push。下一步可复用保存NPZ，以有符号逐像素残差解释2.25/2.75 eV在亮度补偿前后的局部差异。推荐Sol高推理。
