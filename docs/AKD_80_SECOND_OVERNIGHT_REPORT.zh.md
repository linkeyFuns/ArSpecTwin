# ArSpecTwin｜第二轮过夜研究报告（AKD-69—80）

日期：2026-12-25  
分支：`codex/akd69-80-overnight`（基于 PR #60 审查基准 `f7500bd`）  
范围：Ar I / Ar II 原子动力学数据实质性收敛；Ar III 仅作必要电荷交换边界；未改生产物理、冻结契约或实验验证边界；全部新增结果保持 `research_only=true`、`production_admission=false`。

## 1. 一页结论

本轮最重要的成果是：**首次通过 Atomic Data Hub 把真实 FAC 态分辨 RR 与密集网格电离数据装配进可追溯 53 态 CR 数据集，并完成多温度、密度、准中性及光谱守恒对照**；同时明确证明 RR 尚未收敛、低能态分辨 DR 仍未获得可靠候选、NIFS 扫描文献 OCR 不能提供可验证数值表，这些边界均未被伪装成闭合。

核心数值变化（2 eV、`ne=1e17 m^-3`、总 Ar `1e18 m^-3`）：

| 模型 | Ar I | Ar II | Ar III | 300–900 nm 辐亮度 (W m^-2 sr^-1) | 全波段谱线辐亮度 (W m^-2 sr^-1) | Ar I 811.75/750.59 | Ar II 480.74/434.93 |
|---|---:|---:|---:|---:|---:|---:|---:|
| A 原始 53 态基线 | 0.347091 | 0.611112 | 0.041797 | 0.011940 | 0.100335 | 1.54567 | 0.556422 |
| B 密集网格电离 | 0.346945 | 0.610856 | 0.042199 | 0.011935 | 0.100292 | 1.54567 | 0.556423 |
| C FAC 态分辨 RR | 0.074221 | 0.866514 | 0.059265 | 0.016594 | 0.134323 | 1.79293 | 0.556422 |
| D RR + 密集电离综合 | 0.074176 | 0.865999 | 0.059824 | 0.016584 | 0.134242 | 1.79293 | 0.556423 |
| E 缺失通道/来源差异边界 | 0.041352 | 0.896703 | 0.061945 | 0.017149 | 0.138543 | 2.53013 | 0.556423 |

最关键的物理结论：FAC 态分辨 RR 替换旧经验 RR 后，2 eV 下 Ar I 分数由 0.347 降至 0.074（约 -0.273 绝对），Ar II 升至 0.866，Ar III 升至 0.0598；总复合通量下降 78.6%，300–900 nm 辐亮度上升 39.0%，全波段辐亮度上升 33.9%，Ar I 4s 亚稳态占比下降 72.4%，Ar I 811.75/750.59 线比由 1.546 升至 1.793；Ar II 480.74/434.93 线比基本不变（0.55642）。这说明**低能复合模型仍是绝对布局与绝对光谱的主导不确定源**，新的 FAC RR 候选显著改变了模型，但因其 Rydberg 尾部与高激发末态尚未闭合，只能作为研究候选，不能宣称最终物理闭合。

## 2. AKD-69：RR 物理定义与积分核验

- 检查 AKD-67 tier8 原始 `.rr` 文件（185 能级 = 183 个 Ar I 束缚态 + 2 个 Ar II 3p5 上态；352 个未加权通道）。
- 列定义核验：第 1 列为电子超阈值动能 eV；第 2 列为 RR 截面（打印单位 `10^-20 cm^2`，乘 `1e-24` 得 m²）；第 3 列为光电离截面（同一打印单位）；第 4 列为加权振子强度。
- 结构与通道检查：下态均为 18 电子 Ar I 束缚态，最低 Ar II 阈值 14.6902 eV，全部下态能量低于该阈值，非束缚/自电离下态数为 0；上态均为 17 电子 Ar II 3p5；简并度均满足 `2J+1`；重复通道数为 0。
- Milne 关系：2112 个检查点中，`sigma_PI/sigma_RR` 与解析 Milne 预期比值的中位相对残差 `1.38e-5`，最大 `9.24e-5`，验证 RR/光电离列与单位/简并度定义一致。
- 积分方法：保留每条通道未加权 RR 速率；独立实现“分段仅正区间 log-log、零值不跨接、无外推”的稳健积分器。与共享正点积分器最大相对差 `8.58e-8`；解析常截面阈值基准相对误差 `2.4e-9` 至 `3.1e-8`；显式内部零值测试显示共享正点插值会跨过零坑（`8.23e-15` vs 稳健分段 `5.11e-15`），但生产 RR 通道零值点总数为 0；100/200/500/1000 eV 高能截断对 2 eV 总率完全无差异（`4.14705e-19 m^3/s` 为两个 Ar II 上态未加权求和；AKD-70 的 `2.0774e-19 m^3/s` 是按上态简并度 4:2 加权的平均，二者口径不同，不是矛盾）。运行 `f6b01cad0b4b`。

## 3. AKD-70：高 n、高 l、高 Rydberg 尾部

- 在 AKD-67 n≤10 基础上新增 4f/5f 通道与 n=11–15 壳层：
  - tier8（n≤10）：2 eV 2.0774e-19 m³/s，185 能级、352 块；
  - tier9（+4f/5f）：2.1438e-19（+3.20%），209 能级、405 块；
  - tier10（n≤12）：2.4304e-19（相对 tier9 +13.37%），237 能级、452 块；
  - tier11（n≤15）：3.0958e-19（相对 tier10 +27.38%，相对 tier8 +49.0%），315 能级、601 块。
- 4f/5f l 通道探针贡献约 +3.2%（更高 n 的 nf 尚未包含）；继续提高 n 至 12/15 反而使 2 eV 总率继续显著上升，且 1–4.5 eV 范围最大相邻温度变化 29.3%，远高于 5% 收敛预算：**RR 未收敛**。n≥16（含 15d）、g 及更高 l 以及高 Rydberg 尾部仍需收敛；FAC 基态阈值约 14.69 eV，比 NIST 15.7596 eV 低约 1.07 eV；既有阈值敏感度诊断显示仅基态通道缩放即约 +13.6%，该阈值/理论系统项在 n≤15 层级仍未消除。未对高 Rydberg 尾部做无依据外推，也未做等离子体再电离/碰撞截断修正。运行 `81f063a79fe0`。
- 对照 AKD-57 n≤6 的 1.4538e-19，任何 n≤6 结果都不能称为收敛值；AKD-71 使用 AKD-69/67 的 n≤10 逐态通道作为研究候选，是明确的下界数据子集。

## 4. AKD-71：真实态分辨 RR 接入 CR

- 用 AKD-61 相同的 core/2J/energy-rank 规则把 15 个 Ar I 目标态（基态 + 4s 四态 + 4p 十态）与 2 个 Ar II 地面精细结构态唯一映射；FAC 29 条在模型内通道进入候选；模型外高激发末态 323 条不折算进基态，作为显式开边界记录。2 eV 下各上态已映射份额为 ArII:T01 59.7%、ArII:T02 58.2%（1–4.5 eV 约 52–67%）。
- 通过 Atomic Data Hub 装配 `FAC_state_resolved_RR_candidate` 数据集：删除 2 条旧经验 `ArII_RR_C`（`rr:ArII:T01->ArI:T01`、`rr:ArII:T02->ArI:T01`），替换为 29 条 FAC 逐态 RR；动力学过程由 1368 变为 1395；DR、TBR 和 Ar III 边界保持独立身份不变；质量门 research_scenario 接受并带警告、strict 拒绝。运行 `3a6226e7f0a7`。
- 与旧经验 RR 在相同条件下对比：2 eV 总复合通量下降 78.6%，Ar I 分数 `0.34709 -> 0.07422`，Ar II `0.61111 -> 0.86651`，Ar III `0.04180 -> 0.05927`；Ar I 4s 亚稳态分数 `2.583e-6 -> 7.141e-7`；可见/近红外辐亮度 `0.011940 -> 0.016594`（+39.0%），全波段 `0.100335 -> 0.134323`（+33.9%）；Ar I 811.75/750.59 线比 `1.5457 -> 1.7929`。
- 边界说明：高 Rydberg 未映射份额约 40% 是重要系统边界；未把它直接加到基态，也未虚构级联/再电离速率；E 情景用上界缩放仅作为结构敏感性边界，不是物理态分配。

## 5. AKD-72—73：低能 DR 与文献 OCR

- AKD-72 扩展 7 个低芯双激发组态（3d4s、3d2、4s2、3d4p、4s4p、3d4d、3s3p6_4s）重新运行 FAC `AITable`/CRM `DRBranch/DRStrength`；各配置能量范围已按 FAC 标签修正，CRM 共享 .en 文件产生非致命电荷态告警，因此 DR 支化仅作有界诊断而非定量 DR 速率：1215 条自电离记录，共振能量 9.81–28.0 eV；低于 1 eV 0 条、1–4.5 eV 0 条、高于 4.5 eV 1215 条；最低共振 9.8097 eV（自电离率 5.83e13 s^-1）；608 条 DR 支化记录，辐射稳定化分支比中位 4.50e-8、最大 0.01999，4.5 eV 以下 0 条。结论：在有限低芯组态探针中未发现 0–4.5 eV 的 Ar II DR 共振；这不能证明真实 Ar+ 不存在低能 DR，但明确限制了“以本探针闭合低能 DR”的可能性；仍无可靠低能态分辨 DR 来源或理论候选。运行 `a91296b7452b`。
- AKD-73 用 Windows 内置 OCR（无 tesseract）对 NIFS-DATA-054（129 页）与 NIFS-DATA-072（210 页）做本地 150 dpi 文本化并保留本地图像/文本：NIFS-054 提取了 Kato & Asano 的经验重组公式及 Aldrovandi & Pequignot、Mewe、Hulse/MIST、Arnaud、Itikawa 等来源，但图页无法可靠转成数值表；NIFS-072 范围明确说明“原则上不包含氩离子论文”，其末页中性 Ar 推荐截面表 OCR 噪声大，未作为可验证数值入库。OCR 文本由本地 Windows OCR 辅助流程生成（脚本读取已保存的本地 OCR 输出并可复跑分析；原始页图/OCR 文本不入库），未产生可信数值数据，未登记伪造数据；仅提供页码范围、引用和后续高分辨率人工转录目标。运行 `f43c2efc5f46`。

## 6. AKD-74—75：电离数据仲裁与密集网格接入

- AKD-74：ADF07 `dere07` 与 `ca09` 均为 Ar+0→Ar+1 selection-1 速率表，阈值仅差约 4e-4 eV（不是定义或单位错误），但温度网格和拟合来源明显不同；1–4.5 eV 下 `ca09/dere07` 比值为 5.31–21.26（2 eV 为 12.64）。独立原始截面源在 2 eV 相对 dere07：Puech 1.83×、IEEJ 1.92×、ALADDIN 3.55×、FAC small/large 3.83/3.92×；均更接近 dere07 而非 ca09。因此保留 dere07 为基线情景、ca09 为显式高值情景，不删除、不平均、不宣称实验仲裁。运行 `39359e3d4d13`。
- AKD-75：用 AKD-68 32 点密集 CI 网格重算的 Ar II 4D/4F 逐态结果替换对应 8 个目标态的 24 条电离过程及 24 条配对 TBR；原始 FAC/ADF07 项速率 2 eV 比值为 0.973–1.046（中位 1.021），显示密集网格下原始 FAC 与 ADF07 4D/4F 项速率在约 ±5% 内一致；TBR 配对往返误差 0；Ar I 4s/4p 密集网格速率变化仍 ≤0.45%，保留基线 profile-C 电离；密集网格电离数据集质量门 research 接受、strict 拒绝，2 eV 下 Ar III 分数由 0.041797 变为 0.042199（+0.96%）。运行 `f7f6e7bd0b02`。

## 7. AKD-76—77：4p/T34 与 40+40 缺口

- AKD-76：以 T34 为低态的 42 条 NIST 线中，按 A 值选出 8 个重点高激发上态（4d 2F 7/2 A=2.88e8、5s 2P 3/2 A=1.30e8 等）；这些上态均不在当前 53 态目标集内，完整碰撞/辐射进出网络尚未建立，因此本轮未向基线新增任何 4p/T34 能级或伪造速率。T34 仍为待人工审查的研究候选，且 54 态情景中入射辐射通道仍为 0。
- AKD-77：40 条无 A 与 40 条能序冲突全部保留为显式缺口；高影响前 10 项已按上态布局/贡献排序（缺失 A 最高为 ArII:T08->T01，冲突最高为 ArII:T08-T04 等）。因未完成独立 FAC 跃迁表映射核验，本轮未补写任何缺失 A；不进行最近能量重映射或零填充。既有基线细致平衡中位残差 0.1549（<ln2 警告阈值），配对 TBR 关系保持。运行 `e8c1ae21ef74`。

## 8. AKD-78—79：统一数据集与多条件 CR

五套 Hub 数据集（全部 53 能级、122 辐射、research_scenario 接受并带显式警告、strict 拒绝、生产准入 false）：

- **A 基线**：1368 动力学过程，复现 Ar I/II/III = 0.347091/0.611112/0.041797。
- **B 密集网格电离**：1368 过程，Ar III = 0.042199。
- **C 态分辨 RR**：1395 过程，Ar I/II/III = 0.074221/0.866514/0.059265。
- **D RR + 密集网格综合**：1395 过程，Ar I/II/III = 0.074176/0.865999/0.059824；新 RR 与密集电离同时实际进入 CR 方程，DR/TBR/边界过程未混淆。
- **E 缺失 DR/高 Rydberg/来源差异边界**：1395 过程，显式结构上界情景（ALADDIN Ar I 基态 + 高 Rydberg 重分配上界因子 + 2× DR 上界），Ar I/II/III = 0.041352/0.896703/0.061945；不是物理高态分配。

AKD-79 对 5 套数据集在 7 个工况（2 eV 固定 ne 与准中性、1 eV 低密度固定/准中性、2 eV 高密度、2 eV 低总密度、3 eV）求解：全部条件有限非负、准中性电荷平衡 <1e-6；求解器残差与总密度约束通过；谱线和与辐射能流检查是同一谱线集上的内部一致性恒等式，不作为独立物理验证；全波段与 300–900 nm 谱线辐亮度及绝对/相对线强分别报告。代表性结果：

- 2 eV 准中性：A 的 Ar I/II/III = 0.346919/0.610816/0.042265、ne=6.953e17 m^-3、可见辐亮度 0.083614、全波段 0.697299；D 为 0.074099/0.865105/0.060796、ne=9.867e17 m^-3、可见 0.165344、全波段 1.323096 W m^-2 sr^-1。
- 1 eV 低密度固定 ne：A 0.999597/0.000403/1.45e-11；D 0.996717/0.003283/1.79e-10；说明低 Te 下新 RR 仍显著改变 Ar II 微量布局。
- 高 T 3 eV：Ar III 已升至约 0.902，Ar III 仅作闭合边界的限制非常明确；仍未扩展 Ar IV+。

## 9. 六个问题的直接回答

1. **RR 的 n、l、能量网格收敛程度？** 能量网格与积分已核验（Milne 中位残差 1.4e-5；共享/稳健积分差 8.6e-8；无生产零孔；高能截断无影响）；但组态/Rydberg 未收敛：n≤10→n≤15 速率升至 3.0958e-19（+49%），n≤12→n≤15 仍 +27.4%，1–4.5 eV 最大步变化 29.3%；f 通道贡献 +3.2%，更高 l/g 和高 Rydberg 尾部仍未闭合。
2. **低能态分辨 DR 是否获得可靠来源或理论候选？** 没有。扩展低芯组态探针最低共振 9.81 eV，0–4.5 eV 无共振；NIFS-054/072 OCR 未得到可验证数值表；只能报告“该探针范围内低能 DR 缺失”的边界，不能推出真实 Ar+ 绝对无低能 DR，仍需独立理论/许可数据。
3. **哪些复合与电离数据已真正进入 CR 方程？** 29 条 FAC 态分辨 RR 通道已替换旧经验 RR 进入 C/D/E 数据集（旧 2 条 `ArII_RR_C` 已移除，非叠加）；24 条密集网格 Ar II 4D/4F 电离过程及 24 条配对 TBR 已替换进入 B/D/E 数据集；DR、TBR、Ar III 边界保持独立；全部经 Hub 装配并带逐过程 provenance/质量状态。
4. **新模型相比旧模型布局、离子分数、净通量和光谱如何改变？** 2 eV 下 D 相对 A：Ar I -0.2729、Ar II +0.2549、Ar III +0.0180（绝对），总复合通量在 C 替换下 -78.6%，可见辐亮度 +38.9%（D +38.9%）、全波段 +33.9%，亚稳态分数 -72.4%，Ar I 线比 1.546→1.793，Ar II 线比不变；2 eV 准中性下可见辐亮度约翻倍（0.0836→0.1653 W m^-2 sr^-1）。这是新原子数据实际驱动而非整体倍率情景的变化。
5. **文献数据填补了哪些物理缺口？** 本轮 OCR 只确认了 NIFS-054 重组经验公式来源/引用与 NIFS-072 的“不含氩离子文献、仅为中性 Ar 目录”范围；没有从扫描文献中提取出可验证的 Ar+ 重组/DR 数值，故**未用文献数值填补物理缺口**；避免了伪造数据入库。NIFS-072 中性 Ar 推荐表被标记为后续高分辨率人工转录对象，而非当前可用数据。
6. **哪些剩余误差仍限制完整 CR 物理闭环？** 高 n/high-l Rydberg 尾部及高激发末态约 40% 未映射到 53 态模型（不能并入基态）；低能 DR 缺失；ADF07 dere07/ca09 相差 5.3–21.3 倍、独立 Ar I 截面源相对 dere07 仍 1.8–3.9 倍；Ar II 4D/4F 来源差异与阈值/网格系统项；40 无 A、40 能序冲突、4p 2D*/2P* 与 T34 完整通道未闭合；实验 E4–E6 数据缺失；无正式独立审查。

## 10. 运行记录与产物

| 里程碑 | 脚本 | 运行 ID | 跟踪摘要 |
|---|---|---|---|
| AKD-69 | `scripts/run_akd69_rr_definition_audit.py` | `f6b01cad0b4b` | `docs/AKD_69_RR_DEFINITION_INTEGRATION_SUMMARY.json` |
| AKD-70 | `scripts/run_akd70_rr_high_nl.py` | `81f063a79fe0` | `docs/AKD_70_RR_HIGH_NL_CONVERGENCE_SUMMARY.json` |
| AKD-71 | `scripts/run_akd71_state_resolved_rr_cr.py` | `3a6226e7f0a7` | `docs/AKD_71_STATE_RESOLVED_RR_CR_SUMMARY.json` |
| AKD-72 | `scripts/run_akd72_low_energy_dr.py` | `a91296b7452b` | `docs/AKD_72_LOW_ENERGY_DR_PROBE_SUMMARY.json` |
| AKD-73 | `scripts/run_akd73_literature_ocr.py` | `f43c2efc5f46` | `docs/AKD_73_RECOMBINATION_LITERATURE_OCR_SUMMARY.json` |
| AKD-74 | `scripts/run_akd74_ground_ionization_arbitration.py` | `39359e3d4d13` | `docs/AKD_74_GROUND_IONIZATION_ARBITRATION_SUMMARY.json` |
| AKD-75 | `scripts/run_akd75_dense_ionization_dataset.py` | `f7f6e7bd0b02` | `docs/AKD_75_DENSE_IONIZATION_DATASET_SUMMARY.json` |
| AKD-76/77 | `scripts/run_akd76_77_network_gaps.py` | `e8c1ae21ef74` | `docs/AKD_76_77_NETWORK_GAPS_SUMMARY.json` |
| AKD-78 | `scripts/run_akd78_unified_datasets.py` | `63e1a03b3121` | `docs/AKD_78_UNIFIED_DATASETS_SUMMARY.json` |
| AKD-79 | `scripts/run_akd79_multicondition_cr.py` | `ccd1785f215c` | `docs/AKD_79_MULTICONDITION_CR_SUMMARY.json` |
| AKD-80 | `scripts/run_akd80_acceptance.py` | `033759c8aaa9` | `docs/AKD_80_SECOND_OVERNIGHT_ACCEPTANCE_SUMMARY.json` |

验收矩阵见 `docs/AKD_80_SECOND_OVERNIGHT_ACCEPTANCE_SUMMARY.json`，图件位于 `outputs/akd01-akd07/runs/akd80-d29a020522cb/figures/fig_akd80_model_comparison.{svg,pdf,png}`；本地原始 OCR 文本/图片与完整运行数据位于 `outputs/akd01-akd07/runs/`，未入库受限/大型原始产物。当前结论：数值守恒与内部谱线一致性 PASS（条件性）；RR/DR 原子数据闭合 NOT CLOSED；物理可信度 CONDITIONAL；实验验证 OPEN；独立只读审查 OPEN_PENDING。

## 11. 独立只读复审与修正

对固定提交 `4aee56b` 启动了一次全新上下文的只读子代理审查（仅读文件/只读命令，不写入）；结论为 `PASS_WITH_ISSUES`，未发现造数、逐态重复加权或越界生产/实验宣称。审查提出的 7 项问题已在本轮后续修正中处理：

- AKD-72 CRM 探针电荷态告警与配置能量范围：修正全部 7 个双激发组态标签与能量范围，并在摘要/报告中把 DR 支化明确限定为有界诊断、非定量 DR 速率；重跑运行 `a91296b7452b`。
- AKD-79 谱线与能流“守恒”：明确其为同一谱线集上的内部一致性恒等式，不冒充独立物理验证；独立检查为准中性电荷平衡、求解器残差与总密度约束，并重跑 `ccd1785f215c`。
- AKD-69 与 AKD-70 速率口径：明确 AKD-69 `4.14705e-19` 为两上态未加权求和、AKD-70 `2.0774e-19` 为简并度加权平均，并补充 FAC 阈值约低于 NIST 1.07 eV 的系统项。
- 报告数值/范围措辞：更正 C 情景 ArIII 为 0.059265，补充 15d/g、仅 4f/5f 探针与高 Rydberg 未含 nf 的限定。
- AKD-73 OCR 可复现性：报告明确 OCR 文本由本地 Windows OCR 辅助流程生成、脚本读取本地 OCR 输出并做证据筛选，原始页图/OCR 文本不入库。
- AKD-78/80 检查：`no_adf11_split` 改为实际遍历数据集确认无 `effective_cr_rate` 混入；AKD-80 新增 Hub 数据集文件存在与 SHA-256 核对，矩阵 `PASS_NUMERICAL_CONDITIONAL` 不再简写为 PASS；重跑 `63e1a03b3121` 与 `033759c8aaa9`。
- AKD-80 验收矩阵已同步最新摘要、运行 ID 与图件哈希。该只读子代理审查不自动标记正式独立审查完成，最终提交仍为 `OPEN_PENDING`。

## 12. 仓库检查

- `.venv/Scripts/python.exe -m ruff check .`：All checks passed!
- `.venv/Scripts/python.exe -m mypy src backend`：Success: no issues found in 525 source files
- 定向 pytest（`tests/test_akd69_80_second_overnight.py tests/test_adh13_15_akd57_66.py -q`）：11 passed
- `.venv/Scripts/python.exe docs/textbook/verify_textbook.py`：PASSED（23 core markdown files，18 labs，0 broken links）
- `.venv/Scripts/python.exe -m scripts.check_architecture_compliance`：V0.9.3 architecture checks: 19; failed: 0（本地生成的 `docs/reports/` 已还原）
- `.venv/Scripts/python.exe -m scripts.audit_package_imports --check`：V0.3 dependency boundaries passed; L0-L6 architecture boundaries passed
- 未运行：实验 E4–E6 验证（无许可实验数据）；生产准入与冻结契约未改动。
