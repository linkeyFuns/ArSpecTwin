# V010F2 Ar CR 标准数据全网检索审计与分阶段替换路线图

> **2026-12-23 P1 更新**：负责人已确认 P0 的 8 态映射与三条可见线配对并批准 P1；P1 完成本地 Puech/NGFSRDW v0.2.0 审查：14 条基态激发 + 34 条逐级 + 6 条 4s 混合（共 54 对、108 条过程）与对齐拓扑一致，候选速率相对旧合成差异显著，6 条逐级缺口与 Puech 总电离末态分配保持阻塞。结果见 [P1 Ar I LXCat 审查报告](P1_AR_I_LXCAT_REVIEW_REPORT.zh.md)。其后负责人批准 P1 以 `zero_onset`/`keep_first` 接入新混合预设 `atm01_ar_coupled_23state_lxcat_p1`（旧 2.0.0 基线不变）；独立审查交接与 P2 许可准备见 [P1 独立审查交接](P1_INDEPENDENT_REVIEW_HANDOFF.zh.md)、[P2 数据接入准备](P2_DATA_ACCESS_PREPARATION_20261223.zh.md)。层 D 仍 `BLOCKED`。

> **2026-12-23 P0 更新**：负责人已批准 P0 Ar II 映射影响评估；8 个目标 Ar II 态已按精确组态项 J 唯一绑定本地 NIST ASD 5.12，三条设计线改为 `4p1→4s2`（476.62 nm 真空）、`4p2→4s1`（480.74 nm）、`4p3→4s3`（488.12 nm）；`4s1 (4P5/2)` 在本地 NIST 快照无完整表列基态衰减，`4p2` 有 42.58% 总 A 落在 8 态外。反事实稳态表明不能只替换结构。结果见 [P0 映射影响报告](P0_AR_II_NIST_MAPPING_IMPACT_REPORT.zh.md)；未改生产模型/速率/门禁，层 D 仍 `BLOCKED`。

日期：2026-12-23。分支：`codex/ar-cr-standard-data-audit`，起点 `main@5ee3493`。范围：核对 Paper 1 / ATM-01 对齐 23 态 Ar I/Ar II 耦合 CR 模型当前数据的真实来源，检索公开文献与原子数据库，给出可追溯的替换顺序与验收条件。**本轮仅检索、比对和文档化；未下载受限数据到仓库或数据目录，未修改生产物理公式、速率、默认假设、容差、科学门禁、冻结契约或层次 D 状态；全部证据边界仍为 E3，层次 D 仍 `BLOCKED`，`m2_eedf` 仍 `unreviewed`，`EXP-AR-v1.0.0` 保持 `PAUSED_BLOCKED`。**

## 0. 结论

1. 当前 23 态对齐模型并非“来自某篇文献的完整标准动力学”。Ar I 的 15 个能级、29 条 4p→4s 跃迁的能级/波长/跃迁概率由本地 NIST ASD 5.12 快照与 M2 公开拓扑对齐；两条共振态有效逃逸衰减是 NIST A 乘以假设逃逸因子（ $\beta_{1s4}=0.01$ 、 $\beta_{1s2}=0.1$ ）。其余 152 条动力学过程全部是显式参数化的理论假设（`origin="synthetic"`），Ar II 的 8 个能级与 6 条辐射跃迁也是合成代表值。
2. Ar II 合成结构存在实质身份偏差，不能直接换入真实速率：例如模型 `ArII:4s1 = 13.480 eV` 实际落在 NIST 的 `3s3p6 2S1/2`（13.4798 eV），而 NIST 的 `3s2 3p4 4s` 能级在约 16.64–17.27 eV；模型三条可见线使用空气波长 476.487/480.602/487.986 nm 与合成 A 值，NIST 本地快照中的对应真空线为 476.62/480.736/488.123 nm，对应 A 值为 6.4×10⁷/7.8×10⁷/8.23×10⁷ s⁻¹。因此任何真实动力学替换必须以先完成 Ar II 原子结构映射为前提。
3. 本轮新增的关键来源是 Arnold 等 2015（J. Phys. B 48, 175005）的 Ar⁺–Ar⁴⁺ 级分辨双电子复合（DR）数据。其公开接受稿附录 A 直接给出 Ar⁺ `2P°3/2` 基态与 `2P°1/2` 亚稳态两行 DR 拟合系数，公式为 `alpha_DR = T^(-3/2) * sum_i c_i * exp(-E_i/T)`（cm³ s⁻¹，T 为 eV，T > 1×10⁻² eV），并说明数据文件为标准 ADF09 格式、拟提交 ADAS。这填补了“Ar⁺ 无任何可追溯 DR 来源”的空白，但仍只覆盖基态双重态初态；4s/4p 激发初态与逐末态分支仍需 ADF09 原表/作者回传及映射审查，不能直接当作 23 态全通道数据。
4. 其他公开来源的可用性：NIST ASD 5.12 本地 Ar I/Ar II 快照可先修复 Ar II 结构与谱线；LXCat Puech 与 NGFSRDW v0.2.0 本地已有 Ar I 基态、4s→4p 与 4s 混合候选截面，但均未完成科学审查且再分发/商用受限；OPEN-ADAS 当前 Ar1+ 仍无 ADF08/ADF09/ADF48 公开条目，仅有 ADF04/ADF07/ADF15 及待许可的 ADF11 有效系数；NIFS AMDIS 数据库需注册申请；Chung 等 2021 的 229 态中性 Ar I 模型及数据可作独立验证或向作者索取；未找到可直接使用的 Ar⁺ 逐态辐射复合（RR）公开表或 1–4 eV 低密度三体复合（TBR）标准数据。
5. 推荐顺序：P0 用本地 NIST Ar II 快照替换合成 Ar II 能级/跃迁并完成唯一映射（人工批准后）；P1 接入本地 LXCat Puech/NGFSRDW 候选并补充 BSR/IST-Lisbon/Biagi 核对；P2 等待 OPEN-ADAS/NIFS/2024 作者数据补齐 Ar II 碰撞与电离；P3 接入 Arnold 2015 DR 拟合系数并继续补齐 RR/TBR；P4 用 Chung 2021、ADF11 有效系数与独立实验/文献做交叉验证。每一步都需来源清单、原始字节摘要、许可记录、独立科学复核与负责人批准。

## 1. 当前模型逐项来源核对

核对对象：`src/arspectwin/simulate/ar_coupled_theory.py` 的 `build_aligned_atm01_dataset`（`ALIGNED_MODEL_VERSION = "atm01-aligned-assumptions/2.0.0"`）与 `src/arspectwin/simulate/ar_aligned_atomic.py`。使用项目 `.venv` 实测数据集规模：23 态、37 条辐射跃迁、152 条动力学过程；过程构成为 64 条激发、64 条退激发、10 条电离、10 条 TBR、2 条 RR、2 条 DR。

| 模型组件 | 当前来源与证据 | 核对结论 |
|---|---|---|
| Ar I 15 个能级（基态 + 4 个 4s + 10 个 4p） | `nist-asd-5.12-Ar-I-2026-09-11`；`ar_aligned_atomic.py` 内嵌 NIST 能级值与 `level_id`；本地清单 `data/manifests/ar_i_nist_asd_5.12_full_vacuum_20261211.yaml`（461 行，428 条含 A 值跃迁，原始摘要已校验） | 标准锚定可用；但物理复核与再分发范围仍按清单 `review_required_before_redistribution_or_commercial_use` 管理，原始 TSV 不随发行物分发 |
| Ar I 29 条 4p→4s 辐射跃迁 | 同上；`ALIGNED_NEUTRAL_TRANSITIONS` 列出 29 条 NIST 能级差、真空波长（由能级计算）与 A 值 | 标准锚定可用；需在最终论文中明确真空/空气坐标与 NIST 引用 |
| Ar I 2 条共振态有效逃逸衰减（4s2、4s4） | NIST A 乘以 `ATM01Assumptions.beta_1s4=0.01`、`beta_1s2=0.1` | 属“NIST A + 合成逃逸因子”的有效衰减假设，不是原始 A 值；光学厚/辐射俘获需独立审查 |
| Ar II 8 个能级 | `atm01-hyp-ar2-structure-v2`，`representative Ar II 8-state energies/wavelengths/A; explicit synthetic assumption` | 合成代表值，未绑定 NIST；具体偏差见 §1.1 |
| Ar II 6 条辐射跃迁 | 同上；3 条 4p→4s 可见线 A 为 1.0×10⁸、9.0×10⁷、8.5×10⁷ s⁻¹；3 条 4s→g1 紫外/真空紫外代表衰减均为 1.0×10⁸ s⁻¹ | 合成 A 值；波长/下态与 NIST 实际谱线不一致，必须替换 |
| 152 条碰撞/复合过程 | `ATM01Assumptions` 的 k0、倍率、公式与适用域；所有过程带合成来源记录与适用性说明 `not measured argon collision data` | **0/152 来自已审查标准速率**；全部为参数化理论假设，包括 2 条 RR 与 2 条 DR |

### 1.1 Ar II 合成结构与本地 NIST 快照的差异示例

本地 `data/raw/nist_asd_ArII_vacuum_20261211.tsv` 含 2858 行、307 条带 A 值跃迁，清单摘要已校验，当前未被绑定到 23 态模型。将模型代表性能级与 NIST 真空波长导出直接对照，发现：

| 项目 | 当前模型 | NIST ASD 5.12 本地快照（真空） | 影响 |
|---|---|---|---|
| `ArII:4s1` 能量 | 13.480 eV（g=4） | 3s²3p⁴4s ⁴P₅/₂ = 16.64385 eV（g=6）；13.4798 eV 实为 `3s 3p⁶ ²S₁/₂` | 下态身份错误，导致碰撞阈值与谱线下态均错 |
| 三条可见线 | 476.487 nm：A=1.0×10⁸；480.602 nm：A=9.0×10⁷；487.986 nm：A=8.5×10⁷（空气波长） | 476.62 nm：A=6.4×10⁷（19.86716→17.26583 eV）；480.736 nm：A=7.8×10⁷（19.22290→16.64385 eV）；488.123 nm：A=8.23×10⁷（19.68005→17.14003 eV） | 波长介质、能级差与 A 值均需按 NIST 重新绑定 |
| `ArII:4p2` 能量 | 19.21977 eV（g=6） | 19.22290 eV（3s²3p⁴4p ⁴P°₅/₂，g=6） | 接近但标签/来源仍需统一映射，不能按能量最近自动确认 |
| `ArII:2P°` 基态双态 | 0 与 0.177493 eV（g=4/2） | 0 与 0.17749368 eV（g=4/2） | 该对可作明确锚点，但仍需正式 `unique` 映射与审查记录 |

结论：Ar II 原子结构应作为 P0 处理；在此之前，不能用 Ar II 合成能级构造的真实速率表声称“标准数据已接入”。

## 2. 仓库已有公开数据与可用性

| 来源（本地清单） | 内容与规模 | 对 23 态模型的作用 | 许可/审查现状与限制 |
|---|---|---|---|
| NIST ASD 5.12 Ar I / Ar II 全真空导出 | Ar I 461 行/428 条 A；Ar II 2858 行/307 条 A；原始 TSV 与清单摘要已在本地 | Ar I 结构/谱线锚定；Ar II 结构替换的首选本地标准源 | `machine_parsed_pending_human_review`；权利状态 `review_required_before_redistribution_or_commercial_use`；不得在公开发行物中再分发原始数据 |
| LXCat Puech Ar（`lxcat_puech_ar_complete_20260911`） | 42 个过程：弹性 1、激发 40、电离 1；基态→4s 匹配 4 条、基态→4p 匹配 10 条（容差 0.01 eV）；无 4s→4p、无 Ar II | Ar I 基态 →4s/4p 电子激发与基态总电离候选截面 | 原始字节与摘要已校验；已匹配但未完成科学审查；`redistribution_allowed: false`、`commercial_use_allowed: false`；需引用 Puech & Torchin 1986 与 LXCat |
| LXCat NGFSRDW v0.2.0（`ar_i_ngfsrdw_stage157_v0.2.0`、`ar_i_4s_mixing_stage158_v0.2.0`） | 4 个初态 4s→4p 导出分别 10/10/10/9 通道；4s 混合 6 通道；RDW 理论截面；1s3 文件存在 1 个重复能量冲突 | Ar I 4s→4p 逐级激发与 4s 精细态混合候选截面 | 摘要已校验；`review_status: unreviewed`；无再分发/商用授权；重复能量冲突需显式解决；v0.1.0 历史原字节与旧清单不符 |
| BSR 候选（历史隔离记录） | 仅隔离取得 1s4→2p5 过程 62339 的 211 个点；标称损失 1.772 eV 与本地能隙 1.64944538 eV 差 0.12255462 eV | 作为步骤 1s4→2p5 的补充候选；未接入默认模型 | 能量差未解释前保持隔离，不能平移能量轴或填零；LXCat 综述说明部分激发态 BSR 数据未公开上传 |
| OPEN-ADAS 元数据 | 2026-12-19 解析 Ar 目录 624 条；Ar1+ 无 ADF08/ADF09/ADF48；Ar1+ 有 24 条条目含 ADF04（`ssh42_cs_ic#ar1.dat`、`cllike_dcg07#ar1.dat` 等）、ADF07（`szd97#ar_ar1.dat` 等）、ADF15；ADF11 `scd89_ar.dat`/`acd89_ar.dat` 为有效系数 | Ar II 逐态激发（ADF04）、Ar→Ar⁺/Ar⁺→Ar³⁺ 电离（ADF07）、独立电荷态对照（ADF11）候选 | 仅公开元数据，无本地受限字节；使用条款要求个人使用及逐案书面许可（项目集成、派生表、再分发均需确认）；据负责人通报 2026-12-20 已提交许可申请，仓库尚无回执/书面回复 |
| 2024 Ar II 作者数据请求 | 既有文档记录负责人已向“2024 年 Ar II 原子结构与碰撞辐射研究论文作者”发送数据请求 | Ar II 逐态结构/碰撞数据候选 | 库存文档未记录该论文完整题名/DOI 与发送回执；截至本文件无原始数据回传。需负责人补记文献与回执后再纳入候选清单 |

## 3. 本轮全网/全库检索结果

检索范围包括 NIST ASD、LXCat 门户与贡献者说明、OPEN-ADAS 氩目录与使用条款、NIFS 原子分子数据库、IOP/Crossref 文献与 MDPI 公开论文。未下载任何受限数据文件；仅临时读取 Arnold 2015 公开接受稿并核对附录公式，未放入仓库或数据目录。

| 来源/文献 | 可用内容 | 对当前模型的覆盖 | 许可与获取方式 | 后续动作 |
|---|---|---|---|---|
| Arnold, Thomas, Loch, Abdel-Naby & Ballance 2015, *J. Phys. B: At. Mol. Opt. Phys.* **48**, 175005，DOI `10.1088/0953-4075/48/17/175005` | 用 AUTOSTRUCTURE 计算的 Ar⁺–Ar⁴⁺ 级分辨 DR；Table 5 给出各离子基态组态亚稳态的拟合系数；对 Ar⁺ 给出 `2P°3/2` 基态与 `2P°1/2` 亚稳态两行，每行 6 个 `c_i` 与 `E_i`；公式 `alpha_DR = T^(-3/2) sum c_i exp(-E_i/T)`（cm³ s⁻¹），T 为 eV，T > 1×10⁻² eV；论文说明 Maxwellian 率文件采用标准 ADF09 格式并拟提交 ADAS 数据库；以 NIST 能级平移前后差值作为不确定度估计，低于约 10⁻² eV 误差显著增大 | 可替换两条 Ar II 基态初态 DR 的合成函数形状；**只覆盖 g1/g2 初态**；附录未给逐末态分支，4s/4p 激发初态未覆盖；ADF09 原文件尚未在 OPEN-ADAS 公开目录找到 | 公开接受稿可读取（IOP 页面 `ampdf`）；正式引用 DOI；若在代码/发行物中保存表格数值或派生率，需核对 IOP 文本/数据再利用条款；建议向作者/ADAS 索取 ADF09 原表与最终态分支 | 列为 P3 首选 DR 候选；先记录来源元数据、公式与单位核对、适用域与误差；不直接作为全部 23 态 DR；需负责人批准最终态分配方案后再替换 |
| Chung et al. 2021, *Atoms* **9**(4), 100，DOI `10.3390/atoms9040100` | 低温氩等离子体 229 个 Ar I 能级 + 1 个 Ar⁺ 能级的碰撞–辐射建模；Te 1–4 eV、ne 10⁸–10¹³ cm⁻³；能级来自 NIST，辐射跃迁来自 NIST/BSR/MCDHF/LANL/FAC/ATBASE 等，碰撞截面来自 LXCat Biagi/BSR/IST-Lisbon/Puech/NGFSRDW 等，缺失跃迁用 Van Regemorter + NIST 振子强度；基态电离用 Biagi，DR 用 Mazzotta 1998，激发态电离/RR 用 FAC；强调能级完整性、级联、辐射俘获、壁中和与非 Maxwellian EEDF；数值数据向作者索取 | 仅中性 Ar I 子网（一个 Ar⁺ 态），不能替代 Ar II 8 态细结构网络；但提供完整中性模型方法、源清单与独立验证基准 | MDPI 开放获取论文；数值数据 authors upon request | 列为 P4 独立对照与来源线索；若需其数值，向作者发数据请求并记录许可；不应直接把其 Ar I 总速率当作 23 态逐态映射 |
| NIFS DATABASE（`http://dbshino.nifs.ac.jp/`，AMDIS EXC/ION/REC 等） | NIFS 原子分子数值数据库含电子碰撞激发、电离、复合的截面/速率（含理论、实验与评价数据及书目）；入口页明确“只能访问注册时申请的数据库”；旧 ALADDIN 链接当前不可达，部分列表页超时/需会话 | 可能补充 Ar I/Ar II 激发、电离、复合候选；Ar 覆盖量尚未在未登录状态核实 | 需注册申请；入口要求在论文中致谢并通知 NIFS；未发现仓库已有注册或下载记录 | 列为待申请/注册源；注册后先查 Ar、Ar⁺ 的 EXC/ION/REC 条目与书目、再按数据接入流程登记 |
| LXCat 其他 Ar 相关数据库（BSR、Biagi、IST-Lisbon、Morgan、NGFSRDW、Puech 等） | LXCat 当前列 33 个数据库、约 32.5k 记录（2026-12-05 更新）；完整集主要针对基态中性原子/分子的电子散射；Chung 2021 使用 Biagi/BSR/IST-Lisbon/Puech/NGFSRDW；项目本地已有 Puech 与 NGFSRDW 部分导出及 BSR 隔离候选 | 可补充 Ar I 基态与 4s 激发态碰撞候选及交叉核对；对 Ar II 细结构覆盖有限，仍需 ADF04/NIFS/作者数据 | LXCat 政策：第三方不得再分发，必须正确引用；下载文件头引用信息须纳入发表；商业/集成用途需贡献者书面许可；项目对已有 LXCat 清单关闭再分发/商用 | 对已有本地源先做科学审查；如需新导出，逐数据库记录许可与引用；不将 LXCat 文件提交仓库或公开分发 |
| OPEN-ADAS（`https://open.adas.ac.uk/element/ar`） | 2026-12-23 复核：Ar 目录仍为 624 条；Ar1+ 无 ADF08/ADF09/ADF48；Ar1+ 有 24 条，覆盖 ADF04/ADF07/ADF15 等；Ar4+ 才有 ADF09/ADF48 条目（不可借用）；ADF11 `scd89_ar.dat`/`acd89_ar.dat` 为有效电离/复合系数 | ADF04 是 Ar II 逐态激发首选公开目录候选；ADF07 可核对 Ar→Ar⁺ 与 Ar⁺→Ar²⁺；ADF11 仅独立有效对照 | 使用条款：下载文件仅个人使用；商业、嵌入网站、再分发及非商业代码/系统集成须逐案书面许可；项目无原始字节与书面许可 | 保持申请状态；获许可后按 V010F1 逐文件清单与准入流程处理；不得把 ADF11 ACD 拆成逐态速率 |
| Ar⁺ 辐射复合（RR） | 本轮未找到可直接用于 Ar II→Ar I 的公开逐态 RR 标准速率表；既有 Vlček 1989（J. Phys. D 22, 623）仍是由中性光电离截面构造的候选；Katsonis 等 2011 为高温高密 ARC-JET 组级线索；OPEN-ADAS 无低电荷 Ar ADF08/ADF48 | RR 仍为缺口 | Vlček 全文需订阅核对公式/单位/连续态简并度；不能借用高电荷 | 列为 P3 缺口；优先获取 Vlček 原公式核对或向 ADAS/NIFS/Chung 作者询问，找不到则保留阻塞并在负责人批准下做带影响预算的省略评估 |
| Ar⁺ 三体复合（TBR） | 本轮仍未找到 1–4 eV、低密度（目标约 10¹⁶–10¹⁷ m⁻³）氩等离子体的直接 TBR 标准速率表；Kotrík 等 2011 仅为 77–180 K、He 缓冲流动余辉的低温三体复合对照；既有微波余辉研究仅作趋势对照 | TBR 仍缺独立实验/理论标准数据；当前模型 10 条 TBR 是电离通道的 Saha 逆构造假设 | 文献条件与目标窗口差异大；不能把低温 He 缓冲值外推为目标窗口标准值 | 待真实电离速率与获准详细平衡公式到位后重建 TBR，并量化目标 ne<10¹⁸ m⁻³ 下影响；不能置零通过准入 |

## 4. 逐过程替换矩阵与优先级

| 优先级 | 过程/通道 | 当前模型 | 可追溯候选 | 阻塞与验收条件 |
|---|---|---|---|---|
| P0 | Ar II 8 态能级、6 条辐射跃迁 | 合成代表值，存在能级身份/波长/A 偏差 | 本地 NIST ASD 5.12 Ar II 快照（2858 行/307 A）；权限后 ADF04 交叉核对 | 建立 `unique` 映射（不得按能量最近自动确认），固定真空/空气介质转换、能级零点、J/宇称/简并度与 A 值；更新模型或生成候选数据集需负责人批准；旧合成对照保留可比性记录 |
| P1 | Ar I 基态→4s（4）与基态→4p（10）激发及逆过程；4s→4p（34 对）与 4s 混合（6 对） | 参数化公式与 k0；逆过程由详细平衡生成 | 本地 LXCat Puech（基态→4s/4p 匹配 14 条、基态总电离 1 条）与 NGFSRDW v0.2.0（4s→4p 与混合候选）；BSR 隔离候选；可补查 Biagi/IST-Lisbon | 单元/阈值/能量网格核对；Maxwell 平均使用现有求积与 EEDF 假设；解决 NGFSRDW 1s3 重复能量冲突与 BSR 62339 能量差；缺项（含 6 个逐级缺口）不得填零；Puech/NGFSRDW 是非再分发/非商用清单，科学审查与负责人批准后方可替换 |
| P1 | Ar I 基态总电离到 Ar⁺ | 参数化并假设 g1/g2 分支 0.65/0.35 | LXCat Puech 基态总电离截面；OPEN-ADAS ADF07 `ca09_ar.dat`/`dere07#ar.dat`（待许可） | 仅总量不能决定 Ar II 两基态末态分配；需末态分配证据或负责人批准的有效假设与不确定度；ADF07 文件需许可、单位换算与温区核对 |
| P2 | Ar I 4s/4p 逐态电离到 Ar II | 参数化假设（4s/4p 各 2 个末态通道） | ADF07/NIFS AMDIS ION/Chung 2021 激发态电离线索；目前无可直接本地接入的逐态标准表 | 获取来源文件并完成初末态映射、阈值、温区与 EEDF 对照；在此之前保持明确假设标签；不得用基态总电离代替逐态电离 |
| P2 | Ar II 同种电荷碰撞（g1↔g2、g→4s 6 对、4s→4p 3 对，共 10 对正逆） | `ar2_collision_k0` 参数化假设 | OPEN-ADAS ADF04 `ssh42_cs_ic#ar1.dat`（细结构）与 `cllike_dcg07#ar1.dat`（项分辨）；2024 作者数据；NIFS AMDIS EXC（需注册）；Chung 2021 仅一个 Ar⁺ 态 | 需书面许可/原表、Ar II 结构先完成 P0 映射、源文件类型（碰撞强度/有效碰撞强度/速率）区分、热平均约定、详细平衡与独立对照；项分辨文件不得拆成个别 J 速率 |
| P2 | Ar II→Ar³⁺ 电离边界 | 未建逐态 Ar III 网络；仅截断影响评估 | OPEN-ADAS ADF07 `szd97#ar_ar1.dat`（Ar II 三初态）与 `ca09_ar.dat` ISEL 2；需许可 | 核对初态束缚能、单位与温区，量化电子尾/激发态电离对 Ar II 布居与线强影响；未量化前保持 Ar III 边界阻塞说明 |
| P3 | Ar II g1/g2→Ar I DR（当前 2 条） | 参数化高斯型 `dr_k0` 假设 | Arnold 2015 附录 A 两行拟合系数（g1/g2 初态，总 DR）；作者 ADAS ADF09 原表（拟提交/未在 OPEN-ADAS 找到）；ADF09 高电荷条目不可借用 | 需核对/记录公式、单位（cm³ s⁻¹→m³ s⁻¹）、T 范围与 NIST 平移误差；确认 IOP 表格再利用与原始 ADF09 获取；逐末态分支缺失时只能按负责人批准的显式末态分配假设用于对应通道，不得宣称完整逐态 DR；4s/4p 初态 DR 仍阻塞 |
| P3 | Ar II→Ar I RR（当前 2 条） | 参数化 `rr_k0 * (T/Tref)^(-0.5)` 假设 | 未找到公开逐态 RR 表；Vlček 1989 构造候选；NIFS/ADAS/Chung 作者线索 | 取得可核验原表或公式并完成逐态映射、单位/连续态简并度与级联审查；否则保持阻塞或经负责人书面批准带影响预算的省略；不得借用高电荷或把 ACD 拆入逐态 |
| P3 | Ar II→Ar I TBR（当前 10 条） | 由合成电离速率按 Saha 逆构造；`mechanism=three_body`、单位 m⁶ s⁻¹ | 无直接目标窗口标准数据；Kotrík 2011 仅低温 He 缓冲外部对照 | 在真实电离速率与获准详细平衡公式后重建；核对密度平方依赖、电子浴、与 RR/DR 不重复计入；目标域影响需量化，不能把低温值外推为标准 |
| P4 | 有效电荷态与总模型独立验证 | 无生产合并 | OPEN-ADAS ADF11 `scd89_ar.dat`/`acd89_ar.dat`（待许可；ACD 仅独立对照）；ADF11 PRB 仅辐射功率；Chung 2021 中性模型与 BSR/其他源 | 隔离比较有效电荷态 SCD/ACD 与逐态网络，不与逐态速率相加；对比独立模型的布居、线比、电荷分数与不确定度；全部仍为 E3 直至 E4–E6 数据获批 |

## 5. 分阶段执行与验收

### 阶段 0（本轮已完成）

- 完成当前模型来源核对、本地已有标准数据盘点与全网数据库/文献检索；记录来源、覆盖、许可和缺口；不改生产速率、不改门禁。
- 产物：本文件；同步修订 [低电荷复合缺口报告](V010F1_LOW_CHARGE_RECOMBINATION_GAP.zh.md) 与 [23 态反应需求矩阵](V010F1_TARGET_NETWORK_MATRIX.zh.md) 中的 DR 状态说明；任务记录同步更新。

### 阶段 1（P0：原子身份先闭合）

1. 以本地 NIST Ar II 快照建立 8 个目标 Ar II 态的候选映射表：记录源能级 ID/组态/母项/J/宇称/简并度/能量、目标态 ID、真空/空气波长转换、A 值与不确定度；验证 3 条目标可见线及 4s/4p 完整辐射分支。
2. 识别并显式保留当前合成 Ar II 结构的差异作为变更说明；不得用能量最近自动确认；映射经负责人/数据所有者审核后才进入模型替换。
3. 验收：映射表无歧义、单位与介质一致、NIST 清单摘要可核验；Ar II 结构变化对现有合成参考结果的影响单独报告，不覆盖历史结果。

### 阶段 2（P1：Ar I 碰撞数据）

1. 对 Puech 与 NGFSRDW v0.2.0 已本地保留的原始文件，先做科学审查：过程到 23 态边的唯一映射、阈值、能量/温度网格、截面单位、EEDF 平均、详细平衡、重复能量冲突与缺失通道。
2. 对照现有 M2 15 态中性公开模型与 Chung 2021 中性基准，检查群体/线比/级联；缺失的逐级通道保持显式缺口，不补零。
3. 评估是否申请/导出 LXCat BSR、Biagi、IST-Lisbon 的 Ar 数据作补充/交叉核对，并记录引用与许可；不将 LXCat 原始文件提交仓库。
4. 验收：每个被替换通道有来源文件摘要、许可记录、单位与阈值复算、独立数值对照、不确定度/适用域与负责人批准；未通过者继续保留合成假设标签。

### 阶段 3（P2：Ar II 碰撞与电离）

1. 跟进 OPEN-ADAS 书面许可与原始文件（ADF04、ADF07、ADF11）及 2024 Ar II 作者数据回传；注册并查询 NIFS AMDIS 的 Ar/Ar⁺ EXC/ION/REC 条目。
2. 在 P0 映射基础上完成 Ar II 激发/电离文件解析、逐态映射与热平均；ADF11 ACD 只作独立有效对照，不拆入逐态。
3. 对 Ar II→Ar³⁺ 边界量化截断误差与电子尾/激发态影响；未获取数据前保持边界阻塞说明。
4. 验收：文件级许可与摘要、逐态端点唯一映射、温区/密度域、单位/反应类型、详细平衡、独立对照与负责人批准；否则维持未替换。

### 阶段 4（P3：复合与最终验证）

1. DR：对 Arnold 2015 附录 A 两行系数做独立复算（公式、cm³ s⁻¹ 到 m³ s⁻¹、T 适用域、与图 2/文中率量级核对），申请获取 ADF09 原表与最终态分支；明确 g1/g2 初态与 4s/4p 激发初态缺口。
2. RR：获取 Vlček 1989 原文核对构造；向 ADAS/NIFS/Chung 作者询问低电荷 Ar⁺ RR；若仍无来源，提交负责人裁决“阻塞”或“带影响预算的省略”，不借用高电荷。
3. TBR：待真实电离与获准逆过程公式到位后重建；对目标窗口给出定量影响，与 RR/DR 分账。
4. 独立验证：使用 Chung 2021、ADF11 有效系数（获许可后）与文献线比/余辉/实验趋势作比较；所有新结果继续登记为 E3，只有取得标定与实验证据并另行审批后才允许 E4–E6 声明。

## 6. 需负责人决定或外部推动的事项

1. 批准 P0：用本地 NIST Ar II 快照替换合成 Ar II 原子结构（先产出映射与影响评估，再决定何时进入模型）；确认 NIST 清单的本地使用与不再分发边界。
2. 记录 OPEN-ADAS 许可申请的实际回执/书面回复，以及 2024 Ar II 论文的完整题名、DOI、作者联系与数据回执；现有仓库仅有负责人通报的记录，缺少发送回执与论文标识。
3. 决定是否注册 NIFS 用户并申请 AMDIS 数据库；登记注册与引用要求。
4. 决定是否联系 Arnold 2015 作者/ADAS 获取 Ar⁺ ADF09 原表与逐末态分支，以及是否联系 BSR/IST-Lisbon/Biagi 贡献者确认科研软件集成与发布边界。
5. 对仍缺失的 Ar I 4s/4p 电离、Ar II 4s/4p 初态 DR、Ar⁺ 逐态 RR 与目标域 TBR，选择“继续阻塞”或“允许在明确适用域内做带定量影响预算的近似/省略”；任何近似都需负责人书面批准并保留在模型中显式标记，不能静默填零或借用高电荷数据。

## 7. 本轮未做与限制

- 未修改任何 `src/`、`backend/`、`scripts/` 生产/模拟代码、速率表、默认假设、容差、门禁或冻结契约；未重新运行物理模型；新增内容仅为审计文档与任务记录。
- 未下载任何 OPEN-ADAS 原始数据；未导入任何受限数据；Arnold 2015 仅临时读取公开接受稿以核对附录公式与表格，未写入仓库或 `data/`。
- NIFS AMDIS 的 Ar 条目量、2024 Ar II 论文具体内容、Arnold 2015 的 ADF09 原文件是否已提交/可获取，均未在未注册或无许可条件下确认；应避免在论文或模型说明中把这些写成已核实事实。
- 本报告不构成物理批准、数据许可或生产模型变更；后续任何替换须遵循项目数据准入、独立科学审查与人工批准流程。

## 8. 引用与链接

- NIST ASD 5.12：<https://www.nist.gov/pml/atomic-spectra-database>；本地清单 [Ar I](../data/manifests/ar_i_nist_asd_5.12_full_vacuum_20261211.yaml)、[Ar II](../data/manifests/ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml)。
- LXCat：<https://nl.lxcat.net/>；再分发政策 <https://nl.lxcat.net/instructions/redistribution.php>；本地清单 [Puech](../data/manifests/lxcat_puech_ar_complete_20260911.yaml)、[NGFSRDW 逐级](../data/manifests/ar_i_ngfsrdw_stage157_v0.2.0.yaml)、[NGFSRDW 混合](../data/manifests/ar_i_4s_mixing_stage158_v0.2.0.yaml)。
- OPEN-ADAS：<https://open.adas.ac.uk/element/ar>；使用条款 <https://open.adas.ac.uk/terms-and-conditions>；项目记录见 [V0.10-E 准入报告](V010E_ARGON_KINETICS_ADMISSION.zh.md) 与 [低电荷许可记录](V010E_LOW_CHARGE_RECOMBINATION_LICENSE.zh.md)。
- NIFS DATABASE：<http://dbshino.nifs.ac.jp/>（AMDIS 入口 <http://dbshino.nifs.ac.jp/nifsdb/>）。
- I. Arnold, E. Thomas, S. D. Loch, S. Abdel-Naby & C. P. Ballance, *The dielectronic recombination of Ar⁺–Ar⁴⁺*, J. Phys. B: At. Mol. Opt. Phys. **48**, 175005 (2015), DOI <https://doi.org/10.1088/0953-4075/48/17/175005>。
- J. Chung et al., *Population Kinetics Modeling of Low-Temperature Argon Plasma*, Atoms **9**(4), 100 (2021), DOI <https://doi.org/10.3390/atoms9040100>。
- J. Vlček, J. Phys. D: Appl. Phys. **22**, 623 (1989), DOI <https://doi.org/10.1088/0022-3727/22/5/009>；S. Kotrík et al., Phys. Rev. A **83**, 032720 (2011), DOI <https://doi.org/10.1103/PhysRevA.83.032720>；Mazzotta et al., Astron. Astrophys. Suppl. Ser. **133**, 403 (1998), DOI <https://doi.org/10.1051/aas:1998330>。
