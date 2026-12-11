# Ar II 离子谱线项目

启动日期为 2026-12-11。首个工作包从单电离氩的源表和独立谱线正演开始。
后续研究使用同一套波长介质、原子数据来源和谱辐亮度约定，逐步加入离子布居、
仪器响应和实测评估。 [NIST ASD 谱线说明](https://physics.nist.gov/PhysRefData/ASD/Html/lineshelp.html)

## 启动基线

- [源表清单](../data/manifests/ar_ii_broadband_200_1100_v0.1.0.yaml) 固定 NIST ASD
  5.12 的 Ar II 本地导出及原始 SHA-256。200–1100 nm 筛选得到 80 个能级和
  296 条跃迁，含 292 条观测位置和 4 条仅有 Ritz 位置的跃迁。数据使用权限
  与科学评审状态见清单。 [NIST ASD 版本与内容](https://www.nist.gov/pml/atomic-spectra-database-contents)
- 全表已有逐线能级差与真空光子能量对照。最大相对残差约为 2.93 × 10⁻⁶，
  用于本地表的数值一致性检查。原子数据不确定度仍按波长、能级和跃迁概率的
  来源分别评估。
- 参考计算选用 413.17232 nm 和 447.47591 nm 两条共享上能级的空气波长线。
  在光学薄假设下，短波线除以长波线的积分能量辐亮度比为 3.17437867，
  光子数比为 2.93103448。采用能级差计算光子能量，并以 Einstein A 与能级差
  核对分支比。该证据属于限定假设下的解析及数值对照（E2）。

## 重放

在项目根目录用项目虚拟环境运行，输出目录须为新目录。

```powershell
.\.venv\Scripts\python.exe -m scripts.run_ar_ii_reference reports/ar-ii-reference-replay
```

[参考脚本](../scripts/run_ar_ii_reference.py) 使用既有光学薄正演。计算固定一个上能级
柱密度 10¹² m⁻²、空气波长高斯标准差 0.020 nm 和零 Lorentz 宽度。这组给定柱密度与
线宽仅用于数值参考。输出 `ar-ii-reference.json` 记录代码与来源身份、谱表审计、输入、
逐线积分和分支比。`ar-ii-spectrum.npz` 保存各线窗口的波长、谱辐亮度密度与跃迁 ID。
首份本地结果位于 `reports/ar-ii-reference-20261211/`，计算提交为 `9e3c398`。
分别读取采样光谱积分并与逐线解析结果核对。两次运行生成相同的 JSON 和 NPZ 字节。

## 谱线审查与分辨率敏感性

两条参考线的 ASD 书目标识为 T926 与 L11520。NIST 书目分别指向 Bennett 等人的
弛豫率测量，以及 Whaling 等人的空心阴极 Ar II 谱线与能级研究。Vujnović 和 Wiese
（1992）表 3 另列出同一上能级的两条跃迁，给出的 Einstein A 与本地导出相同，
均标注 11% 的跃迁概率误差估计。两条已发表分支份额之比为 2.91304，本地表的
Einstein A 之比为 2.93103。两个结果均涉及同一上能级，分支比的不确定度待相关
误差审查。 [T926](https://doi.org/10.1364/AO.4.S1.000034) ·
[L11520](https://doi.org/10.1016/0022-4073(94)00102-D) ·
[跃迁概率汇编](https://doi.org/10.1063/1.555921)

在 395–465 nm 的本地 Ar I 与 Ar II 原表中保留只有谱位置的记录，并统一为标准空气
波长。对 413.17232 nm，最近邻为 412.96820 nm 的 Ar II 观测线，距离 0.20412 nm，
原表缺该邻线的 Einstein A。用目标线中心两侧各半个半高全宽（FWHM）作为窗口，
邻线积分落入窗口的份额在 0.10、0.25 和 0.36 nm 高斯情景下分别为 0.0142%、
22.7% 和 43.1%。447.47591 nm 附近最近的 Ar II 线为 448.18104 nm。实际污染量
还取决于邻线辐亮度与仪器实测线型。

## 给定布居到探测器计数

通过显式 Ar I、Ar II 和电子密度登记氩核及电荷收支，指定一个上能级的布居，并将
源表中该能级的六条已收录分支送入既有光学薄正演与通用阵列仪器模型。合成例的
氩核与电荷残差均为零，独立复算阵列预期总计数为 77,738.49，含暗计数。产物保留
逐线积分、像素期望计数与饱和掩码，证据为合成闭环。输入的布居和电荷态密度可被
来源明确的外部结果替换，对应的动力学与实验验证仍待完成。

```powershell
.\.venv\Scripts\python.exe -m scripts.audit_ar_ii_lines reports/ar-ii-line-audit-replay.json
.\.venv\Scripts\python.exe -m scripts.run_ar_ii_prescribed_state configs/simulate/ar_ii_prescribed_state_reference_v0.1.0.json reports/ar-ii-detector-replay
```

本地原子审查和合成计数产物位于 `reports/ar-ii-review-20261211/`。两条工作流复跑
输出的 JSON 和 NPZ 逐字节一致。

## 项目完成所需证据

| 工作 | 当前证据 | 待取得的完成证据 |
|---|---|---|
| 线表和混线 | 两条参考线已追溯，完成几何串入敏感性计算 | 同配置的仪器线型与线强能解释最近邻造成的偏差 |
| 离子布居与电荷 | 给定布居传递、粒子账目及合成数字对照可重放 | 有来源的态分辨速率或外部布居，完成能级对应、适用域及独立条件对照 |
| 实测计数 | 已找到覆盖两线且通过导入的 G1 宽扫，采集档案标为汞灯 | 同配置暗测、波长和线型标定、光谱响应、计数链说明、独立放电观测、逐点残差与不确定度 |

候选布居资料查至 OPEN-ADAS 的 Ar⁺ ADF04。`cllike_dcg07#ar1.dat` 的公开列表将
同组 4p 双重态合并，`ssh42_cs_ic#ar1.dat` 的状态列表出现多个 4p 双重态，现有标签与
能量不足以唯一绑定 NIST 约 172,816 cm⁻¹ 的目标上能级。候选数据需先核对母项、
精细结构及温度适用域，现有谱计算仍使用显式输入的布居。 [项分辨数据](https://open.adas.ac.uk/element/detail/adf04/cllike/cllike_dcg07%5D%5Bar1.dat) ·
[细结构候选数据](https://open.adas.ac.uk/element/detail/adf04/copssh%5D%5B18/ssh42_cs_ic%5D%5Bar1.dat)

归档中覆盖两线的 250–550 nm、0.2 nm 步长记录有 1,501 点，采集端诊断报告将其列为
汞灯全谱。其余几份细步长覆盖记录涉及自动切栅或采集失败。独立放电数据齐备后，经
[SR430 实验接入与对账](V03_EXPERIMENT_HANDOFF.zh.md) 验证逐点计数。

## V0.4 外部布居与候选态映射

NIST ASD 5.12 给出辐射能级、线位置和跃迁概率。当前本地 Ar II 清单覆盖 200–1100 nm，
并绑定原始导出。机器解析和一致性核对已完成，数据权利按本地清单审核。
OPEN-ADAS 的两份候选 ADF04 在网页列有自发辐射和电子碰撞激发。其温度表范围仅用于筛选，
且与态覆盖、母项和所需过程分别核对。公开目录可以查阅。原文件再分发、商用或随软件发布
需要权利方许可。 [NIST ASD](https://www.nist.gov/pml/atomic-spectra-database) ·
[ADF04 说明](https://open.adas.ac.uk/adf04) · [OPEN-ADAS 使用条款](https://open.adas.ac.uk/terms-and-conditions)

| NIST 本地水平与依据 | ADF04 候选与温度范围 | 对应状态 |
|---|---|---|
| `ar-ii-level-97b5a494e4b4`。两参考线共享上态，4p，¹D 母项，²P°，J=1/2，172816.293 cm⁻¹。 | `cllike_dcg07#ar1.dat`，0.345–68.93 eV。有同母项 4p 双重 P 项，列值 172415 cm⁻¹。 | 不可拆分。项级状态包含多个 J，不能把整项速率各自当成单态速率。 |
| 同一共享上态。 | `ssh42_cs_ic#ar1.dat`，0.034–689 eV。有多组 4p 双重 P 的 J=1/2 条目。 | 未唯一确认。公开标签未注明可用于识别目标态的母项，表列能量不等于目标值。 |
| `ar-ii-level-fe0ff3e4d9b3`。413.17232 nm 的下态，4s，¹D 母项，²D，J=3/2，148620.141 cm⁻¹。 | 细结构候选中存在相同 J 的 4s 双重 D。 | 待确认母项和谱线连通关系。 |
| `ar-ii-level-97466efaf98d`。447.47591 nm 的下态，3d，³P 母项，²D，J=3/2，150474.990 cm⁻¹。 | 细结构候选中存在多组相同 J 的 3d 双重 D。 | 不唯一，需以母项、能量、不确定度与跃迁组合交叉核对。 |

[项级态表](https://open.adas.ac.uk/element/detail/adf04/cllike/cllike_dcg07%5D%5Bar1.dat) ·
[细结构态表](https://open.adas.ac.uk/element/detail/adf04/copssh%5D%5B18/ssh42_cs_ic%5D%5Bar1.dat)

运行时使用原始 [清单](../data/manifests/ar_ii_broadband_200_1100_v0.1.0.yaml) 加载规范
NIST 快照，并在新输入 `ar-ii-external-population/1` 中绑定快照 ID 和完整摘要。
每行记录来源态 ID、已审核对应的 NIST 态 ID、映射依据和 m⁻³ 布居。外部来源另记录
本地文件、版本、SHA-256、使用权状态及映射审查引用。入口验证材料身份和显式映射，
来源内容如何转换为输入仍以随附审查为准。

新接口的均匀体系限于 Ar I、Ar II 和电子三类粒子。同时检查总氩、电荷与所列部分布居，
记录未分配的离子密度。无态布居声明的谱线不列入选择。模型继续复用能级差光子能量、
高斯本征谱与既有阵列仪器。双层输入设计为未来带来源的电离、复合或输运模块保留外部提供
态布居和粒子清单的接口，当前不计算这些过程。

```powershell
.\.venv\Scripts\python.exe -m scripts.run_ar_ii_external_population --show-snapshot
.\.venv\Scripts\python.exe -m scripts.run_ar_ii_external_population '<布居.json>' '<新本地目录>' --sha256 'sha256:<64位摘要>' --gaussian-sigma-nm 0.020
```

合成参考以新接口重放，5 个数组和 6 条线积分与旧参考完全相同。新报告携带独立模式与源码
身份。尚无用于目标态的可靠完整映射与受审速率包，Ar II CR 按阻塞登记。
