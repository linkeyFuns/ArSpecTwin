# Ar⁺返回机制核查与三体复合详细平衡内核

2026-11-03 · [English](m2_return_physics_20261103.en.md)

本片承接[中性—离子装配](m2_neutral_ion_20261103.zh.md)，完成返回机制来源核查和一个条件明确的数学内核。当前真实返回通道仍未给定，没有把候选公式直接放入16态模型，没有新增科研布居或光谱。

## 1. 核查结果与可用边界

| 来源 | 实际阅读/定位 | 对本项目的意义及限制 |
|---|---|---|
| [Bogaerts等，1998作者机构原文](https://medialibrary.uantwerpen.be/oldcontent/container2642/files/jap98collisional.pdf) | 印刷页126–127：三体逆过程、离子统计权重和辐射复合/光电离关系 | 三体复合与电离可在明确假设下联系；辐射复合应联系光电离，不能套用该三体公式 |
| [Lymberopoulos与Economou，1993作者机构原文](https://www.chee.uh.edu/sites/chbe/files/faculty/economou/35_jap_metastables_93.pdf) | 印刷页3670–3671：离子漂移扩散、表面边界与表面电子复合系数 | 壁面过程需要输运和边界；表面系数的速度单位不能误读为体积复合系数 |
| [PlasmaPy官方Saha文档](https://docs.plasmapy.org/en/stable/api/plasmapy.formulary.ionization.Saha.html) | 读取公式、统计权重和热平衡适用说明 | 用于核对Saha常数/权重约定，没有调用其库或给实际放电强加Saha平衡 |
| [OPEN-ADAS ADF11官方说明](https://open.adas.ac.uk/adf11) | 有效CR系数随电子密度/温度变化；有stage-to-stage与metastable-resolved层次 | 不能把已消去中间态的有效系数任意分配进显式15态网络；必须审查模型兼容性 |
| [acd89_ar.dat官方元数据](https://open.adas.ac.uk/element/detail/adf11/acd89/acd89_ar.dat) | 温度1–50000 eV，密度10¹⁰–10¹⁵ cm⁻³ | 密度换算为10¹⁶–10²¹ m⁻³，覆盖当前ne=10¹⁶–2×10¹⁶；原数表/电荷块/单位尚未解析，未作为数值输入 |
| [OPEN-ADAS ADF48官方说明](https://open.adas.ac.uk/adf48)及[Ar索引](https://open.adas.ac.uk/element/ar) | ADF48为部分末态分辨辐射复合；本轮Ar0/Ar1索引段未见对应ADF48条目 | 只能说当前索引核查未找到，不能宣称所有来源均无该数据 |

检索到的MDPI原文入口返回429，ScienceDirect复合实验原文入口返回403；未重试、未把搜索摘要称作全文核查。未下载ADAS数表、接受新条款、发送询问或对外发布。

1998论文对原子基态使用gion=6的离子项合并约定，对不同激发系列使用4或2；这本身就是明确模型选择。它不能证明本项目Puech总电离表与该合并约定天然相容。当前离子聚合库没有对应的精细态或项分辨输入，故既不自动选4，也不自动选6。

## 2. 机制必须分别处理

辐射复合：e+Ar⁺→Arᵢ+hν，体积率为αᵢnₑnion，αᵢ单位m³s⁻¹；需要光电离逆过程或相应复合数据、末态/级联处理与可能的再吸收约定。

电子三体复合：e+e+Ar⁺→Arᵢ+e，体积率为bᵢnₑ²nion，bᵢ单位m⁶s⁻¹。在同一Maxwellian温度、相容通道和统计权重下，可由电离逆关系建立。此前文档“没有推算复合”描述当时实现状态；更精确的物理边界是不能使用束缚态两体退激发公式，也不能由电离直接得到辐射复合。

壁面中和：离子先输运到边界，再可能以中性粒子返回控制体。体平均返回频率还需要面积/体积、边缘密度与通量、回收比例及返回态分配。中和发生并不自动意味着全部粒子立即返回同一计算体积。它不是αnₑ这一体积复合频率的另一种名称。

## 3. 新内核的公式和输入

由同一通道热平衡时的Saha关系

$$\frac{n_{\mathrm{ion}}n_e}{n_i}=\frac{2g_{\mathrm{ion}}}{g_i}
\left(\frac{2\pi m_e eT_e}{h^2}\right)^{3/2}\exp(-\chi_i/T_e)$$

以及微观逆过程的事件平衡，可定义与Maxwellian电离系数kᵢ相容的电子三体复合系数：

$$b_i=k_i\frac{g_i}{2g_{\mathrm{ion}}}
\left(\frac{h^2}{2\pi m_e eT_e}\right)^{3/2}\exp(\chi_i/T_e).$$

Tₑ和χ以eV计，e负责转换为J；h是Planck常数，mₑ为电子质量。括号的3/2次方单位为m³，故k/m³s⁻¹得到b/m⁶s⁻¹；自由电子自旋产生因子2。给定nₑ时可构造返回频率ρᵢ=bᵢnₑ²。

这用热平衡检验正逆速率的一致性，并不要求使用这些速率的CR布居处于Saha平衡。函数适用稀薄、非简并Maxwellian电子；k、χ和统计权重必须描述同一通道及离子态/合并模型。原论文还讨论微分截面及近似；此处是Maxwellian速率层的平衡构造，不冒称复刻其非Maxwellian蒙特卡洛实现。

[three_body_from_ionization](../../src/arspectwin/kinetics/three_body_balance.py)必须显式输入k、Tₑ、χ、gi、gion；没有统计权重或阈值默认值。内部用对数形式计算，避免先计算大指数再乘小k的中间溢出；对无效输入和最终不可表示的正结果拒绝。精确k=0保持零，但缺数据不能由调用者填零。本接口不验证输入物理来源、不推断末态分支，也没有改变原装配器或默认返回。

## 4. 为什么暂不生成真实返回率

现有Puech基态电离是未指定离子末态的总截面；其15.8 eV声明阈值与NIST基态电离能也不完全相同。需要先确定离子项/末态、权重与能量约定，才能把它用于上述逆关系。辐射复合、高Rydberg俘获后的级联及壁面回收仍缺状态映射或条件输入。

ADAS ACD候选与目前参数区间有交集，但它是有效CR系数，不等于回到4s/4p的原始态分辨率。下一步可审查它与配套SCD作独立电荷态对照的可能性；把该结果反馈到当前显式态模型之前必须核对消元和级联是否重复计数。本片没有读数表、插值或拟合任何实际ACD数值。

## 5. 验证和交付

项目根目录，`.venv-engineering-20261023/Scripts/python.exe`实际执行：

```text
-X utf8 -m pytest tests/test_three_body_balance.py tests/test_neutral_ion.py tests/test_ionization_average.py -q --tb=short --basetemp .pytest-three-body-20261103-v1 --junitxml reports/m2_return_physics_review_20261103_v0.1.0/tests.xml
```

39 passed，4.34秒，含12项新测试：独立Saha表达式与正逆事件平衡、统计权重变化、指数中间溢出避免、精确零、无效输入和结果溢出拒绝。新模块/测试Ruff通过，模块mypy通过；没有为解析测试安装PlasmaPy。公式正逆平衡测试不等于实际Ar⁺复合模型验证。只作五轴自审，无独立代码审查。

本片0科研速率生成/CR求解/光谱正演；现有返回通道仍为空。全库/CI/网页/安装态/跨平台/实验及实际状态映射未验证，无新质量门槛、commit/push。[证据目录](../../reports/m2_return_physics_review_20261103_v0.1.0)保存测试XML、来源核查记录与检查范围。

下一步优先核对ACD/SCD原表的首个电荷转移块、温度/密度网格和有效系数约定，明确其能否隔离用于电荷态对照；若转向态分辨回填，另核查ADF04/08或光电离数据，不能伪造分支。推荐Sol高推理。
