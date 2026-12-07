# Te＝2.5 eV 对五节点库的确定性留出比较

2026-10-26。B1–B3完成。[English](m2_te2p5_holdout.en.md)。

本次回答一个限定问题：保持电子密度、逃逸因子及仪器一致，2.5 eV的保存期望谱在旧1/2/3/4/5 eV节点中最接近哪一个？允许整体亮度变化后，排序是否改变？
输入全部来自既有产物，未重新平均截面、求解CR或传播光谱。

## 对照条件与来源

| 项目 | 本次采用 |
|---|---|
| 查询 | Te2.5直接正演成功v0.1.1，两种onset政策 |
| 候选 | 原1080点像素库中严格匹配条件的10行，各政策5个温度 |
| 固定条件 | ne＝10¹⁶ m⁻³，β1s4＝0.01、β1s2＝0.1 |
| 政策 | zero_onset与clipped_table分组比较，不跨政策排名 |
| 仪器 | 空气波长650–1100 nm、8192像素；曝光0.1 s |
| 已知暗计数 | 0.2 counts/s × 0.1 s＝0.020000000000000004 counts/pixel |
| 辐亮度域 | 全部29支线，包含探测器范围外的支线 |
| 像素域 | 全部8192个预ADC期望计数，不生成噪声、不加方差权重 |

工作流核对两份输入manifest的完成状态、内容摘要、全部声明输出与来源绑定。
随后调用现有`require_matching_spectrum_contract`并额外要求保存曝光相同，检查像素轴、支线ID顺序和候选标签顺序完全一致。
候选像素由原库的源计数率乘保存曝光、再加暗计数获得；这是已保存线性结果的单位换算，没有新增仪器传播。

现有多曝光检索接口包含观测方差权重与饱和上限，既有亮度距离函数也带固定方差和headroom限制。
它们与本次等权、无饱和约束的确定性投影口径不同，因此新增了一个小型解析距离函数，未修改原接口。

## 距离定义

设查询和候选期望分别为q与c，已知暗计数为d；像素域使用x＝c−d、y＝q−d，支线域d＝0。

\[
SSE_{fixed}=\sum_i(y_i-x_i)^2,\qquad
a=\max\left(0,\frac{\sum_i x_i y_i}{\sum_i x_i^2}\right),\qquad
SSE_{profiled}=\sum_i(y_i-a x_i)^2.
\]

各自的相对L2距离为\(\sqrt{SSE/\sum_i y_i^2}\)。像素预测重建为d＋a(c−d)，暗计数不乘a。
零查询或零候选信号的相对距离/投影未定义，明确拒绝；非法形状、非有限数据、负信号以及溢出也拒绝。

支线原始SSE单位为(W m⁻² sr⁻¹)²，像素原始SSE单位为counts²，两者不相加。
两种模式的归一化分母均为各自查询信号能量；没有按候选强度改分母。
这不是χ²、概率或误判率。a是放松整体幅度约束的解析分析系数，没有据此修改ne、β或模型中的氩柱密度。

## 实际结果

| 政策 | 固定亮度首位 | 固定亮度像素相对L2 | 亮度补偿首位 | a | 补偿后像素相对L2 |
|---|---:|---:|---:|---:|---:|
| zero_onset | 2 eV | 0.775435889 | 3 eV | 0.351581116 | 0.079839723 |
| clipped_table | 2 eV | 0.773788726 | 3 eV | 0.353369005 | 0.088336078 |

29支线域给出相同的首位节点变化，其补偿后相对L2分别为0.079811146和0.088327657。
在这一固定条件下，整体幅度信息使2 eV候选更近；允许压低3 eV候选的幅度后，3 eV形状更近。
这不表明3 eV是查询的真实温度：查询本来就是2.5 eV，而该值不在五节点候选中。

补偿后的2 eV候选也较接近：两政策的相对L2分别为0.085203723、0.092565253，排名第二。
因此不能把首位3 eV解释为唯一温度解或有统计显著性的选择。这里没有噪声重复、置信区间或ne/β自由变化。
8.0%和8.8%是全像素信号L2的相对残差，不是逐像素最大误差或实验测温误差。

![两政策、两观测域的固定与补偿距离](../../reports/m2_te2p5_holdout_20261026_v0.1.0/distances.png)

图中每个点对应保存的离散候选，连线仅供读图，不表示已经建立连续温度模型。
上排为全部支线，下排为探测器像素，左右政策分开；使用对数纵轴。

![保存查询、最近候选与残差](../../reports/m2_te2p5_holdout_20261026_v0.1.0/spectra-residuals.png)

黑线为保存的2.5 eV查询；蓝线为a＝1的2 eV候选，橙线为亮度补偿后的3 eV候选。
右列同时显示两种残差，较大的固定亮度残差决定了共同纵轴范围；橙线靠近零不等于残差严格为零。

## 实现与验证

新增纯函数：`src/arspectwin/identifiability/deterministic_spectrum_distance.py`。
新增一次性工作流：`workflows/build_m2_te2p5_holdout.py`。
正式产物：[结果目录](../../reports/m2_te2p5_holdout_20261026_v0.1.0/holdout.manifest.json)，包括40行scores.csv、原始查询/候选数组、8组排序摘要、两幅PNG/SVG及中英结果说明。

执行目录为项目根，解释器为`.venv-engineering-20261023/Scripts/python.exe`：

```powershell
python -B -X utf8 -m pytest tests/test_deterministic_spectrum_distance.py tests/test_te2p5_holdout.py -q --tb=short --basetemp .pytest-te2p5-holdout-final-20261026 -o cache_dir=.pytest-demo-cache-20261024
python -B -X utf8 -m workflows.build_m2_te2p5_holdout reports/m2_te2p5_holdout_20261026_v0.1.0
python -B -X utf8 reports/m2_te2p5_holdout_check_20261026_v0.1.0/verify.py
$env:MYPYPATH='src'
python -B -X utf8 -m mypy --follow-imports=silent src/arspectwin/identifiability/deterministic_spectrum_distance.py workflows/build_m2_te2p5_holdout.py
```

- 17项测试通过，19.01秒：相同谱、纯幅度、暗计数不缩放、正交谱形、零信号/非法输入、曝光/合同/标签/候选覆盖错误、父输出漂移及未完成状态拒绝。
- 四个代码/测试文件Ruff与格式检查、两份新增实现mypy通过。初次Ruff报告三处说明长行，修正后通过，没有新增豁免。
- 正式分析4.057秒；20次解析亮度投影、40条分数、8组排名。新平均、CR、完整正演、随机噪声及物理参数优化计数均为0。
- [独立核验](../../reports/m2_te2p5_holdout_check_20261026_v0.1.0/verification.json)使用longdouble另算全部40条分数及8组排名；保存查询/候选与原数组逐项相等，255来源及9输出哈希通过。代数比对rtol＝10⁻¹²、atol＝0，仅用于检查数值实现一致性，不是新增研究成功阈值。
- 两幅PNG已视觉检查。没有独立重跑原速率或物理传播，没有全库/CI/安装/浏览器验证，没有commit/push。

原keep_first、34/40逐级覆盖、unreviewed来源、外给逃逸因子和物理闭合缺项保持；本研究只是给定模型与固定条件下的一次确定性留出比较。
下一步可围绕2–3 eV的局部节点覆盖提出直接平均扩展草案，或将本结果接入已有只读分析页；本轮没有自动扩库、插值或开启新科学计算。
