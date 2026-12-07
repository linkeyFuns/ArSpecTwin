# 1s4→2p5近阈值来源核实与BSR替代路线

2026-10-27 · S751-1–3 · [English](m2_751_threshold_sources.en.md)

本轮完成原始表示和公开来源核实，结论如下：**0.001 eV的名义缺口是真实的十进制差值，不能解释为浮点计算误差；舍入解释尚未证实。找到BSR替代来源的明确文献链，但没有取得新的近阈值截面样本。公开的INPTDAT速率表也不能直接作为本项目的Maxwell温度系数。**

## 1. 原始数字能确认什么

以同一NGFSRDW条目 `lxcat-277a3e5d5e18d0ce` 为对象，直接读取字符串并使用Decimal计算。原表未修改，原子标识沿用既有快照。

| 数量 | 本轮核对值 |
|---|---:|
| 导出阈值字符串 | `1.649000e+0` |
| 首能量字符串 | `1.650000e+0` |
| 快照上、下能级差 | 1.64944538 eV |
| 首点−名义阈值 | **0.001000 eV** |
| 能级差−名义阈值 | 0.00044538 eV |
| 首点−快照能级差 | 0.00055462 eV |

目标条目的 `PARAM.` 再次给出1.649 eV；`UPDATED` 是2016-06-15 17:39:10，字段没有时区说明。本地取回日期2026-10-22不代表截面在2026年重新计算。

科学计数格式中的六位小数不能直接当作原计算网格精度。条件检查表明：如果**假设**首点按0.01 eV最近舍入，其区间可包含快照能级差；若假设按0.001 eV或0.000001 eV最近舍入，则不能包含。这里检验的是不同假设的相容性，既没有证实提供方采用了其中一种，也没有把这些区间当作测量不确定度。

所查目标元数据与论文段落没有给出网格舍入规则。因此，不能改阈值、移动首点、补零或将现有拒绝逻辑改成容差放行。[精确算术与条件区间](../../reports/m2_751_threshold_sources_20261027_v0.1.0/precision.json)。

## 2. 原NGFSRDW出处的核实结果

Gangwar等（2012）描述了用于速率积分的独立插值计算，并说明数值截面可通过LXCat或作者获取；所读段落没有给出本条导出的舍入规则或唯一的近阈值构造方法。高能拟合仍不能据此填入缺口。[作者公开原文](https://www.researchgate.net/publication/292365359_Argon_plasma_modeling_with_detailed_fine-structure_cross_sections)。

LXCat官方贡献者说明可追踪NGFSRDW与BSR为不同来源，不能把BSR的能区声明当作对NGFSRDW原表的修正。本轮直接页面存在超时，实际读取了官方索引中的说明，未生成新的过程导出。[LXCat来源说明](https://nl.lxcat.net/contributors/)。

## 3. 新发现的BSR路线与数据格式限制

Stankov等（2022）表2第74/75项明确列出 `1s4↔2p5`：1.649–288 eV对应参考文献[43]，更高能量对应[47]。[43]是Zatsarinny、Wang和Bartschat（2014）的BSR工作；它提供了一条独立候选路线，**表中的能区不是本轮已取得的采样网格**。[Stankov论文](https://doi.org/10.1088/1361-6595/ac9332) · [BSR原论文](https://journals.aps.org/pra/abstract/10.1103/PhysRevA.89.022706)。

已对保存原刊PDF的表页和引用页进行视觉核对：[表2](../../reports/m2_751_threshold_sources_20261027_v0.1.0/stankov-table2-p5.png) · [参考文献43/47](../../reports/m2_751_threshold_sources_20261027_v0.1.0/stankov-references-p22.png)。参考文献[44]涉及另外的私信数据，不能自动视为本轮已经取得的公开样本。

公开INPTDAT资源 `node585_Rate_coefficients.csv` 的第一列是**平均电子能量**，系数由多项Boltzmann方程求解得到。相同平均能量并不保证EEDF形状相同，因此仅换算横轴或改名为 `Te` 不能使它成为本项目的Maxwell系数。[官方资源说明](https://www.inptdat.de/dataset/extended-reaction-kinetics-model-non-thermal-argon-plasmas-and-its-test-against-24)。

该数据记录标注CC BY 4.0，但许可不能替代分布适用性，也不改变现有LXCat源的使用边界。[数据集记录](https://www.inptdat.de/dataset/extended-reaction-kinetics-model-non-thermal-argon-plasmas-and-its-test-against-experimental)。本轮未下载CSV；直接请求和一次无凭据公开获取均超时，实际依据为官方索引描述。[获取失败记录](../../reports/m2_751_threshold_sources_20261027_v0.1.0/inptdat-fetch.json)。访问失败不证明目标数据不存在。

## 4. 下一步需要取得的最小资料

优先获取BSR的**原始截面**，再核对以下四项；这些是待补资料清单，不是新项目门槛：

1. 明确初态1s4、J=1和末态2p5、J=0的构型/项标识，避免只靠Paschen名称配对。
2. 明确入射电子能量的参考点、理论与实验能级是否做过位移，以及实际阈值和首样本；论文声明的1.649 eV起点尚不能代替这项检查。
3. 取得带单位的近阈值数表、误差或模型说明。若改用预平均系数，必须明确EEDF及其参数，不能混入现有Maxwell库。
4. 确认来源版本、引用和使用权限。新数据作为独立候选保存；原NGFSRDW文件及人工审查状态保留。

原NGFSRDW路线仍可询问：是否有未导出的1.649–1.650 eV样本、能量舍入规则及起始物理依据。上述是可供后续获取或请求使用的内容，本轮没有给作者或平台发送消息。

## 5. 交付与实际检查

- [来源记录](../../reports/m2_751_threshold_sources_20261027_v0.1.0/sources.json)：六条来源，区分原文、官方索引和失败请求。
- [precision.json](../../reports/m2_751_threshold_sources_20261027_v0.1.0/precision.json)：原始字符串、三个精确差值、三种未确认舍入假设及未知总系数。
- [audit.json](../../reports/m2_751_threshold_sources_20261027_v0.1.0/audit.json)：13个直接文件绑定，承接上一轮已核验产物；未重跑354来源的全量审计。
- [audit.py](../../reports/m2_751_threshold_sources_20261027_v0.1.0/audit.py)：定向报告脚本，拒绝覆盖已有审计。
- [verification.json](../../reports/m2_751_threshold_sources_20261027_v0.1.0/verification.json)：独立Fraction分数算术、哈希和来源字段检查。

执行目录为项目根，解释器 `.venv-engineering-20261023/Scripts/python.exe -B -X utf8`，脚本使用项目根 `PYTHONPATH`：

```powershell
-m ruff check reports/m2_751_threshold_sources_20261027_v0.1.0/audit.py
-m ruff format --check reports/m2_751_threshold_sources_20261027_v0.1.0/audit.py
reports/m2_751_threshold_sources_20261027_v0.1.0/audit.py
```

脚本Ruff/format与实际审计通过；三差值由独立分数算术核对，两个表页已检查。本轮仅新增报告脚本与资料记录，不跑pytest/mypy、物理平均、CR、正演或CI；没有生产变更、新门槛或commit/push。

总体上，已把“是否只是舍入”从推测转为明确未证实，并找到带具体跃迁定位的BSR候选；尚未取得新原始样本，现有阈值缺口和总速率仍未知。下一步建议优先进行BSR原始截面的隔离获取和状态映射，再决定进入速率与CR比较。推荐Sol高推理。
