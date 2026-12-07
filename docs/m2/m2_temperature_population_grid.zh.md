# M2温度网格扩展：新布居、线积分与旧点复用

2026-10-22，第162步，对应[实施计划](../../tasks/plan.md)的T3。
[English](m2_temperature_population_grid.en.md)。

## 本片做什么

将Te轴从1/3/5eV扩展至1/2/3/4/5eV。只求解Te2/4的432组新布居，并解析计算
29条红光/近红外线积分；原648组布居、矩阵和线积分精确复制，不插值、不重新求解。
合并后的1080组是后续相邻温度谱形比较的输入，不是1080次新物理求解。

```mermaid
flowchart LR
    A[绑定来源的Te2/4速率包] --> B[新Te × 3密度 × 2阈值臂 × 6×6β]
    B --> C[432新CR布居与29线积分]
    D[第159步648旧点及第160步来源核查] --> E[按Te/ne坐标精确复制]
    C --> F[1080组统一网格及origin索引]
    E --> F
    F --> G[T4：四相邻Te对混淆分析，未执行]
```

| 组成 | Te/eV | 布居数 | 本片CR求解 |
|---|---|---:|---:|
| 旧点 | 1、3、5 | 648 | 0 |
| 新点 | 2、4 | 432 | 432 |
| 合并库 | 1、2、3、4、5 | 1080 | 合计432 |

每个Te有3密度×2阈值臂×36组独立β＝216点。ne为10¹⁵/10¹⁶/10¹⁷m⁻³，两个β
各取0、1e-6、1e-4、1e-2、0.1、1。正β域750点，含零域1080点，不改变旧范围。

## 物理计算保持哪些约定

15态＝基态＋4个4s态＋10个4p态。139个过程组成如下：

| 过程 | 数量 | 速率 |
|---|---:|---|
| 基态与14激发态的电子正逆过程 | 28 | ne·k；正确新Te的详细平衡 |
| 4p→4s观测辐射分支 | 29 | 原子快照A |
| 1s4、1s2→基态净辐射回流 | 2 | 各自β·A |
| 34对4s↔4p逐级电子过程 | 68 | ne·k；保留声明子集 |
| 6对4s细结构电子混合 | 12 | ne·k；完整六对 |

速率层的k单位m³/s，装配时只乘ne一次，得到s⁻¹。辐射项不随ne缩放。两套阈值
策略zero_onset/clipped_table分开计算，不平均混合；原始重复冲突仍用keep_first。
T2已执行的160次积分在本片不重做，28条基态fine系数仍精确读取。

矩阵采用列为出发态的约定：转移j→i将速率从Mjj扣除并加入Mij，求

\[
M f=0,\qquad\sum_i f_i=1.
\]

这里求的是布居份额，不把固定总氩密度或电子密度当作额外未知量。沿用现有行尺度
平衡和约束线性求解器；奇异或不守恒时失败，不人为添加小损失率。β＝0仍保留
显式零速率回流记录，表示数学边界，不是求解了辐射输运或证明完全俘获。

线积分用已有观察关系

\[
I_{ul}=\frac{n_{Ar}L}{4\pi}f_u A_{ul}(E_u-E_l)e,
\]

其中原子能量以eV记，e作焦耳换算，I单位W·m⁻²·sr⁻¹。沿用旧请求中的nAr和
光程，不把空气波长直接代入真空光子能量。本片不生成展宽谱、像素计数、ADC饱和
或噪声，也不做拟合；源谱/仪器调用计数为零不表示没有计算线积分。

## 构建与复用方法

1. 校验旧scan、第160步分析及T2速率包的清单、输出和全部来源字节；共同的原子、
   NIST原始导出和旧混合基准必须绑定同一路径及SHA-256。改名复制不自动视为同源。
2. 按新Te/onset读取14/34/6类系数，装配12个Te/ne/onset基准网络；β＝(1,1)也在
   36组网格内，只求解一次，不额外增加12次“参考解”。
3. 每个新点保存15维布居、15×15矩阵、139过程速率及29线积分。
4. 旧点按Te/ne坐标定位复制。旧139过程速率向量由原保存过程及各β重建，并与
   保存矩阵逐元素核对；这不是重新平均截面或重新求旧CR。打乱工况排列的测试可通过。
5. 合并成1080点，记录原数组中的case索引及onset/β索引，不靠重编号丢失来源。

输出只允许新目录。已有目录、冻结产物子目录、来源变更均拒绝；数值异常保留
failed清单、实际求解尝试次数和当前工况，文件式读取拒绝failed产物。

## 文件与接口

正式目录：`reports/m2_temperature_populations_20261022_v0.1.0`。

- `populations.npz`：完整网格及过程速率。布居维度(2,15,6,6,15)，矩阵末两轴15×15，
  线积分末轴29，过程速率末轴139；前四轴为onset、Te/ne工况、β1s4、β1s2。
- `case-origins.csv`：1080点的条件、computed/reused、原case及onset/β索引、残差。
  新点有约束求解条件数；旧点不补造条件数。sample_index按前四轴C顺序展开。
- `line-integrals.csv`：1080行宽表，以transition ID为29个线强列，单位见summary。
- `process-inventory.csv`：139组过程ID、出发/目标态、组别和类型，与NPZ末轴同序。
- `population-reference.json`、`request.snapshot.json`、中英结果索引及版本化清单。

origin_case_index对reused点指原scan的9工况轴；对computed点指内部6新工况轴
（Te2的三密度，再Te4的三密度）。实际计算条件同时显式保存，不能只凭整数解释。

```powershell
.\.venv\Scripts\python.exe -B -X utf8 -m workflows.build_m2_temperature_populations reports/m2_temperature_populations_20261022_v0.1.0
```

```python
from pathlib import Path
from workflows.build_m2_temperature_populations import load_grid

grid = load_grid(
    Path("reports/m2_temperature_populations_20261022_v0.1.0"),
    Path("reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml"),
)
# grid["line_radiance_W_m2_sr"]：两阈值臂×15个Te/ne工况×6×6β×29线。
```

inspect只核查字节/库存；load_grid再检查网格与来源标记契约，不重算CR。
它们不等于人工来源审查，也不把一致性哈希当外部认证签名。

## 验证、限制和下一步

正式运行退出码0，耗时37.080098秒，432次新CR、648点复用；8输出＋清单，
158条来源绑定、23个NPZ数组字段。独立数值核查结果如下：

| 核查 | 实际结果 | 原约束 |
|---|---:|---|
| 1080矩阵由139过程重建 | 全部逐元素相同，最大差0 | 矩阵身份一致 |
| 648旧点的布居/矩阵/线积分 | 三组数组均逐元素相同 | 精确复制 |
| 独立计算最大相对方程残差 | 1.4251e-18 | ≤1e-10 |
| 最大相对列守恒偏差 | 1.6470e-16 | ≤1e-14 |
| 最大归一化偏差 | 8.8818e-16 | ≤1e-10 |
| 独立29线公式最大相对差 | 2.2204e-16 | 浮点一致性，非物理精度 |
| 355历史保护文件 | 哈希全部不变 | 不改冻结来源/结果 |

保存150,120个过程速率值；其中360个为β0引起的显式零回流，并非缺失截面补零。
1080行线强CSV与NPZ逐元素一致，139行过程库存与NPZ同序，1080行origin索引连续。

一个便于核读的结果切片：ne＝10¹⁶m⁻³、两个β＝1，750.3869/811.5311nm能量线积分比：

| Te/eV | 来源 | zero_onset | clipped_table |
|---:|---|---:|---:|
| 1 | 精确复用 | 0.784517 | 0.969954 |
| 2 | 新CR | 0.664473 | 0.799675 |
| 3 | 精确复用 | 0.481080 | 0.563572 |
| 4 | 新CR | 0.360828 | 0.415083 |
| 5 | 精确复用 | 0.288839 | 0.327998 |

该固定干扰切片不表示宽域线比测温可靠性；新点也不是旧线比的线性插值。联合β、
密度和阈值臂的相邻温度混淆需要T4另行计算，不从这张表推断。

本片最终命令、实际耗时、哈希与检查结果见
[执行凭据](../../reports/m2_temperature_populations_evidence_20261022_v0.1.0/execution-receipt.json)。
测试先观察缺失功能失败，再分片通过；包含全部旧数组精确比较、432次真实求解
调用计数、从保存过程独立重建1080矩阵、29线独立解析核对、ne缩放/新Te逆系数、
错坐标/错轴/非有限值和失败清单场景。沿用残差1e-10、归一化1e-10及相对列守恒
1e-14，不新增或降低门槛。实际反转合并身份检查后测试失败，已恢复原条件。
最终141项相关测试通过（113.71秒），包含本轮28项新增测试；4新Python文件Ruff/
格式及2生产源严格mypy通过，项目mypy检查313源通过。实际最终测试命令为：

```powershell
.\.venv\Scripts\python.exe -B -X utf8 -m pytest tests/test_temperature_population_grid.py tests/test_temperature_population_workflow.py tests/test_temperature_rate_bundle.py tests/test_resonance_reweight.py tests/test_resonance_4s.py tests/test_4s_mixing.py tests/test_stepwise_4s4p.py tests/test_maxwellian_network.py -q --tb=short --junitxml=reports/m2_temperature_populations_evidence_20261022_v0.1.0/related-tests.xml --basetemp .pytest-stage162-final-20261022
```

项目级检查与本片定向验证分开报告。上一轮全库pytest仍运行，已出现多项M1失败
及error，尚无终态；其收集发生在T3新测试加入前，不代表本片新增用例已被全库收集。
项目Ruff仍有863条诊断及受限目录，不能称全库通过。打包、CI未运行；不改无关
文件，不自动commit/push。审查由执行者按五轴完成，不称独立代理审查。

M2已具备五温度点的条件正演线积分库；连续测温精度、β唯一性和实际仪器辨识性
尚未证明。来源仍unreviewed；壁面/重粒子淬灭、离化复合、完整4p混合及空间输运
缺项不变。下一步T4只复用本库，对1/2、2/3、3/4、4/5eV做32种设置的谱形混淆
对照，保存11,712条有方向最近替代和96条模板阈值统计，不再平均速率或求CR。
