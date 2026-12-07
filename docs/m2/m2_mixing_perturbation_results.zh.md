# 4s混合受控扰动：H2/H3计算与结果

2026-10-27。[English](m2_mixing_perturbation_results.en.md)。承接[H1方案与接口](m2_mixing_perturbation.zh.md)。H1–H3现已完成；历史H1文档中的“待计算”是当时状态，不是当前状态。

## 1. 本轮结论

在已纳入的固定网络内，成对改变4s混合速率会改变811.5311 nm强度，且这种响应明显大于751.4652/750.3869 nm的响应。对主供体连接三对和全部六对分别干预，结果接近但并非相等；两种范围嵌套，不能把差值简单当成其他通道的独立贡献。

Te=2.5 eV、ne=1e16 m^-3、原β及仪器保持不变时，811.5311 nm的积分相对各自α=1基线变化为：

| 扰动范围 | 政策 | α=0.8 | α=1.25 |
|---|---|---:|---:|
| 全部六对 | zero_onset | +11.9968% | −10.0378% |
| 主供体相连三对 | zero_onset | +11.8635% | −9.9562% |
| 全部六对 | clipped_table | +10.5169% | −8.6862% |
| 主供体相连三对 | clipped_table | +10.4247% | −8.6302% |

相同Te=2.5 eV对照中，751/750两线的绝对相对变化均不超过0.277%，不能把这一结果外推到其他温度、密度或闭合模型。主供体→811上能级的逐级通量在α=0.8时增加约21.46%–22.38%，α=1.25时减少约18.01%–18.48%。该逐级过程率没有改动，所以这一通量响应来自新解中的供体布居；供体的新布居仍是整个耦合网络的结果。

811线的有限对数斜率在这四组Te=2.5 eV范围/政策对照中为−0.4909至−0.4244。它由0.8与1.25两个有限端点计算，不能称作α=1的精确微分灵敏度，也不是截面误差范围。

布居使用总Ar分数，谱线积分单位为W m^-2 sr^-1，过程通量使用每总Ar归一的s^-1；后者没有乘总Ar密度或亮度。不同观测量的原值、斜率和SSE不跨单位相加。

![实际探测器期望光谱](../../reports/m2_mixing_analysis_20261027_v0.1.0/spectra.png)

上图四面板分别为两政策×两扰动范围；绿/蓝/橙对应α=0.8/1/1.25。保持绝对幅度，没有逐谱归一化。横轴为650–1100 nm空气波长，这是现有Ar I红/近红外示例窗口，不代表完整OES谱线清单。图为8192像素期望计数（包含已知暗计数），没有随机噪声；本轮24例均无饱和像素。29条线积分还保留探测窗口之外的1148.8109 nm支路，线域与探测器域不混用。

## 2. 温度排序：本区间没有翻转

每个政策/范围/α使用该α下新算的2.5 eV谱作为查询，比较同一α的2.25和2.75 eV谱。原α=1的六基线及C阶段评分复用，没有只改变候选而保持查询模型不变。

| 亮度处理 | 本轮所有情景的相邻候选偏好 | 相对基线翻转数 |
|---|---|---:|
| 固定亮度 | 2.25 eV | 0 |
| 解析剖面亮度 | 2.75 eV | 0 |

总计10情景（两政策各含1基线+4扰动）×两观测域×两亮度模式，得到40组排序。去掉8组基线后，32组扰动排序均保持。这里的“偏好”只是在两个偏离2.5 eV真值的候选之间比较SSE，不能计作正确识别率，也不证明两温度在实验上可分辨。

定义ΔSSE=SSE(2.25)−SSE(2.75)，正值偏向2.75。亮度补偿后的像素域ΔSSE在zero_onset下为152.83–348.15 counts²，在clipped_table下为83.50–297.89 counts²；原α=1分别为246.0920与177.1143。数值大小随扰动变化，但本区间内符号不变。它们是未加权原始SSE差，不是统计显著性或置信水平。

![亮度补偿后的排序专图](../../reports/m2_mixing_analysis_verification_20261027_v0.1.0/ordering-profiled.png)

H3原始`ordering.png`同时保留固定/补偿结果，其纵轴被较大的固定亮度差值主导，使补偿曲线压在零线附近。上图在独立核验目录另存，只展示补偿结果；原图、原数据和生成源码均保持。

## 3. 实际计算与保存范围

| 阶段 | 实际执行 | 产物 |
|---|---|---|
| H2 | 复用6基线；24次CR、24次完整正演；0新速率平均/随机噪声/物理拟合/亮度拟合 | 78输出+manifest，实际67.6205秒 |
| H3 | 只读后处理；0求解/正演/平均；40次解析亮度投影 | 1080响应、540有限斜率、80评分、40排序；12输出+manifest，实际7.0682秒 |

H2[数值目录](../../reports/m2_mixing_perturbation_20261027_v0.1.0/mixing-perturbation.manifest.json)每例保存`case-NN.state.json`、`case-NN.processes.csv`、`case-NN.npz`。NPZ含15×15矩阵、15态布居、29线积分、280001点源谱及8192像素期望计数；`baselines.npz/json`承接原基线，未重新求解。运行时按例保存状态/计数，出现失败保留此前成功例和错误，拒绝覆盖已有目录或单例。

H3[分析目录](../../reports/m2_mixing_analysis_20261027_v0.1.0/mixing-analysis.manifest.json)保存：

- `responses.csv`：15态+29线+主逐级通量，共45观测量×24扰动；保留基线、原值、差值及相对变化。
- `finite-secants.csv`：12组范围/政策/温度×45观测量；零值不作对数，保留原始差值。
- `scores.csv`：未加权固定/补偿SSE、相对L2和最佳亮度尺度；暗计数不随亮度缩放。
- `ordering.csv`：原始两候选分数、线性ΔSSE及偏好。
- `residuals.npz`：40组29线残差、40组8192像素残差及情景键；符号约定为`query-dark-a*(candidate-dark)`。
- 原始双语结果、谱图和排序PNG/SVG及观测量身份/单位背景。

新代码仅有两个工作流及两个测试文件：`build_m2_mixing_perturbation.py`负责受控计算和检查点，`analyze_m2_mixing_perturbation.py`负责保存后处理；物理内核、H1及冻结A/C/D/E/F/G来源保持。H2/H3新结果本轮尚未接入已有平台页面。

## 4. 验证证据、故障修复与限制

项目根目录，Python前缀`& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8`。实际最终命令：

```text
-m pytest tests/test_mixing_perturbation_workflow.py -q --tb=short --basetemp .pytest-mixing-workflow-final4-20261027 -o cache_dir=.pytest-demo-cache-20261024
-m pytest tests/test_mixing_perturbation_analysis.py tests/test_deterministic_spectrum_distance.py -q --tb=short --basetemp .pytest-mixing-analysis-final-20261027 -o cache_dir=.pytest-demo-cache-20261024
-m workflows.build_m2_mixing_perturbation reports/m2_mixing_perturbation_20261027_v0.1.0
-m workflows.analyze_m2_mixing_perturbation reports/m2_mixing_analysis_20261027_v0.1.0
reports/m2_mixing_perturbation_verification_20261027_v0.1.0/verify.py
reports/m2_mixing_analysis_verification_20261027_v0.1.0/verify.py
```

两组最终测试分别为11通过/5.95秒、23通过/5.18秒；后者含9项新分析测试和14项已有距离测试。初始缺入口RED、测试夹具Path与既有FileExistsError约定错误均已修复。自审补修了H1的“未求解”标记复制到H2状态的问题，现按实际求解/正演更新，并有成功/失败测试。最后分析代码改动仅拆分长字符串，未重跑已通过行为测试。

四个新代码文件的Ruff/format和两个工作流mypy通过，`MYPYPATH=src`、`--follow-imports=silent --explicit-package-bases`沿用；两份独立核验脚本Ruff/format通过。初次长行及NumPy动态关键字参数类型问题已修，无忽略或门槛放宽。H1原测试通过文件哈希承接，本轮未重跑。

[H2独立核验](../../reports/m2_mixing_perturbation_verification_20261027_v0.1.0/verification.json)：359来源、78输出、3336过程和696解析线积分核对通过；六基线逐项精确复用。使用longdouble独立重建转移矩阵及谱线积分、检查归一化/守恒/残差、源谱总积分和正演诊断，不调用新求解或正演。最大相对稳态残差约8.08e-24，最大列守恒约7.76e-17，解析线积分相对舍入差约4.80e-16；这些是数值一致性，不是物理精度。

初次H2核验误用仅接受对象的JSON读取函数读取基线数组，已保留[错误记录](../../reports/m2_mixing_perturbation_verification_20261027_v0.1.0/initial-verifier-error.json)，修正为数组读取后通过，没有重算H2或改其产物。

[H3独立核验](../../reports/m2_mixing_analysis_verification_20261027_v0.1.0/verification.json)：12输出及454来源/绑定记录核对通过，独立验证全部1080响应、540斜率、80评分/残差及40排序。以原H2同情景查询和候选直接用longdouble投影，不调用生产距离或斜率函数；最大绝对SSE舍入差约1.63e-9，落在基于信号能量的浮点舍入界内。原α=1的16条评分与C阶段精确一致。两处内存变异分别漏计求解数、去掉斜率分母2，测试均按预期失败；生产字节不变，单独记录，不计入正常通过。

已视觉检查谱图、原排序图和另存补偿图。未运行全库/CI、独立探测器卷积内核重放或新页面浏览器测试。无新质量门槛，无commit/push/发布，没有改动既有服务。原34/40逐级覆盖、外给β、unreviewed来源及电离/复合、重粒子/壁面等闭合限制保留；不把本轮有限模型干预解释为真实截面纠错或唯一物理因果。

## 5. 总体进度与下一建议

项目现已从保存通量账本，推进到“改变明确的一组速率后，重新求解并观察布居、谱形和温度评分”的定量闭环。H1–H3授权范围完成。

下一建议将本轮扰动谱和排序专图接入既有只读机制页面，让平台可直接浏览新结果；复用现有来源核验，不新增科学计算。本轮未实施该页面接入。推荐Sol高推理。
