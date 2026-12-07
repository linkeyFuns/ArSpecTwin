# 基态电离：本地来源、Maxwellian参考速率与闭合方案

2026-10-31 · [English](m2_ground_ionization_20261031.en.md)

本片把上一片的[粒子边界接口](m2_particle_closure_20261030.zh.md)推进到有来源的电离速率输入。完成本地原表核对、专用平均模块、12组参考积分及独立解析复核；没有将电离率接入冻结CR或产生新布居/光谱。

## 1. 实际来源与阈值

项目已有[来源清单](../../data/manifests/lxcat_puech_ar_complete_20260911.yaml)，来自2026-09-11下载的Puech完整Ar截面集。原始TXT长124298字节，SHA256为`8d46eb21c505edba1c30010cd5bfe99f8d456b94f589d57d59effd9b38bec918`，本次核验一致。42过程内含唯一1条电离：`lxcat-cb3f2db771db9778`，target=`Ar -> +ionized Ar`，SPECIES=`e / Ar`，58点，能量15–200 eV，单位eV/m²。来源清单仍待人工审查，没有提升为已批准输入。

贡献者声明阈值15.8 eV；[NIST ASD电离能输出](https://physics.nist.gov/cgi-bin/ASD/ie.pl?spectra=argon&units=1)给Ar I基态电离能15.7596119 eV。相差0.0403881 eV，分别保存，不凭原子能量值移动贡献者截面能量轴。原表没有15.8 eV节点，首个正截面点为16 eV；阈值处原表线性插值非零。因此不能把它直接交给要求阈值为精确零的旧激发平均接口，也不能把IONIZATION重标成EXCITATION来绕过检查。

LXCat综述说明各贡献者维护各自数据与所有权，数据库并不天然构成同一精度的数据集：[官方综述，Pitchford等，2016，DOI10.1002/ppap.201600098](https://nl.lxcat.net/notes/index.php?download=lxcat_team24)。本地清单推荐引用为“Puech database,www.lxcat.net,retrieved on September11,2026”；原始截面未复制到报告，也不发布或再分发。清单所列Puech/Torchin1986文献仅承接已有记录，本片没有独立取得原文核对全部截面。

## 2. 专用内核与数学定义

[average_ionization_maxwellian](../../src/arspectwin/kinetics/ionization_average.py)保持电离类型、明确eV/m²单位与声明阈值，不重新标识过程。接口使用同样的两个起始段政策：`zero_onset`在声明阈值插入零并仅保留更高点；`clipped_table`保留原表在阈值及以上的插值。两者不是物理误差上下界，不延长缺失能区、不移动阈值、不外推200 eV以上截面。

对Maxwellian能量概率密度，速率系数为

$$k(T_e)=\sqrt{\frac{8e}{\pi m_e}}T_e^{-3/2}\int_{E_{\mathrm{th}}}^{E_{\max}}\sigma(E)E\exp(-E/T_e)\,\mathrm dE.$$

E和Tₑ以eV计，σ为m²，结果k为m³/s；e在速度因子中把eV转为J。代码按原表分段线性截面逐段自适应积分，先缩放截面，避免小面积量级被数值绝对容差吞没。返回积分误差估计和200 eV外Maxwellian概率；后者不是遗漏速率误差界，也不证明Maxwellian假设正确。默认尾概率规则沿用既有平均接口口径，没有新增项目质量门槛。

没有从电离率推算逆向复合。电子碰撞电离增加一个自由电子，而三体复合涉及另外的碰撞体；不能套用两束缚态电子激发/退激发的详细平衡代码。

## 3. 新结果

下表为隔离参考速率，均按贡献者15.8 eV阈值计算。ν=nₑk是单个基态原子的电离频率，不是m⁻³s⁻¹的总电离源；后者还需乘基态绝对密度。

| Tₑ/eV | zero_onset k/(m³s⁻¹) | clipped_table k/(m³s⁻¹) | zero_onset ν，nₑ=2×10¹⁶ m⁻³ / s⁻¹ |
|---:|---:|---:|---:|
|1|2.1644002×10⁻²¹|2.1972014×10⁻²¹|4.3288004×10⁻⁵|
|2|9.2991213×10⁻¹⁸|9.3314375×10⁻¹⁸|0.18598243|
|2.5|5.2867277×10⁻¹⁷|5.2980282×10⁻¹⁷|1.0573455|
|3|1.7274533×10⁻¹⁶|1.7299290×10⁻¹⁶|3.4549066|
|4|7.9280360×10⁻¹⁶|7.9340686×10⁻¹⁶|15.856072|
|5|2.0470232×10⁻¹⁵|2.0479774×10⁻¹⁵|40.940464|

这里只讨论固定Maxwellian分布的基态电离。没有激发态电离、离子布居、空间输运、电子能量平衡或实验速率结果；不能据此得出谱线变化或放电约束时间。

## 4. 粒子闭合选择

对中性子系统，dNArI/dt=ΣS−Σνn。只加正电离损失、不加补给，非零稳态不能由原总中性归一化约束维持。已有闭合CR路径不能原样接入该损失。

| 方案 | 明确假设 | 尚需输入/实现 |
|---|---|---|
| 中性开放系统 | 外给nₑ、绝对中性源；无总中性归一化 | 状态分辨补给和边界损失；满秩稳态需核查 |
| 中性＋Ar⁺库 | 电离从中性转入离子，核数守恒；nₑ是否外给需明确 | 离子返回/复合及其他边界；仅单向电离会产生吸收态，不支持非零中性稳态 |
| 固定基态储库 | 基态密度由外界保持，求条件激发态布居 | 基态方程用储库条件取代并报告补给需求；单纯基态电离不能被误报为固定基态下的激发谱纠正 |

下一步建议先实现第二方案的可选中性—离子成对装配及核数收支接口，使用测试率核查内部守恒和吸收态行为；真实非零稳态仍须有来源的返回/补给参数，不能自行指定。该方案当前仅为下一片范围建议，未执行，也未改变主模型。

## 5. 执行与证据

项目根目录，解释器`.venv-engineering-20261023/Scripts/python.exe`：

```text
-X utf8 -m pytest tests/test_ionization_average.py tests/test_electron_rate_average.py tests/test_lxcat_parser.py -q --tb=short --basetemp .pytest-ionization-20261031-v1 --junitxml reports/m2_ground_ionization_evidence_20261031_v0.1.0/tests.xml
-X utf8 -m workflows.build_m2_ground_ionization reports/m2_ground_ionization_20261031_v0.1.0
```

45测试6.39秒通过，含13项新增电离测试。三个新增文件Ruff/format、两个实现mypy通过（`MYPYPATH=src --follow-imports=silent --explicit-package-bases`）。首次Ruff指出循环变量捕获，改为显式积分参数后通过，再开始正式平均。新目录已存在，复跑必须另存；生产平均共12次、0CR/正演，源码修改都在平均前完成。

[结果](../../reports/m2_ground_ionization_20261031_v0.1.0/rates.csv)、[源摘要](../../reports/m2_ground_ionization_20261031_v0.1.0/source-summary.json)及[清单](../../reports/m2_ground_ionization_20261031_v0.1.0/ground-ionization.manifest.json)绑定6来源/2输出。独立核验以longdouble逐段解析计算∫Eexp(−E/T)dE与∫E²exp(−E/T)dE，未调用新平均器或额外数值积分；12组最大相对差3.997×10⁻¹⁵，两密度频率换算逐项一致。[证据](../../reports/m2_ground_ionization_evidence_20261031_v0.1.0/verification.json)及环境版本保存；解析器仍复用原模块，不声称独立解析验证。

按Agent Skills增量实现和五轴自审完成，无独立代码审查。未运行全库/CI/网页/安装态/跨平台或实验验证；没有人工物理批准、默认提升、质量门槛调整或自动commit/push。推荐下一步Sol高推理，推进上述成对装配与守恒接口。
