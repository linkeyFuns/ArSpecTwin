# ArSpecTwin｜Ar I / Ar II CR 数据闭环过夜开发研究报告（ADH-13—15 + AKD-57—66）

日期：2026-12-25  
分支：`codex/adh13-15-akd57-66-overnight`  
范围：Ar I / Ar II 研究型 CR 数据闭环；Ar III 为 5 态最小闭合边界；不扩展 Ar IV+，不改动冻结契约 `contract_v2.py`，不改变生产物理/速率/统计/门禁假设；`EXP-AR-v1.0.0` 维持暂停/只读，layer D 维持 BLOCKED，`m2_eedf` 维持未审查；全部结果 `research_only=true`、`production_admission=false`。

## 1. 结论摘要

本轮完成了数据入口绑定、FAC 可追溯复算、科学质量门、分级组态 RR、DR 接口可行性探针、级联与有效复合对比、基态电离来源仲裁、Ar I 4s/4p 与 Ar II 4D/4F 激发态电离核验、487.99 nm 关键能级网络审查、四套可追溯 Hub 数据集以及多条件 CR/光谱/守恒/不确定度传播。

最终判定：**数学与数值闭环 PASS；原子数据闭环 NOT CLOSED；物理可信度 CONDITIONAL；实验验证 OPEN；独立只读审查 OPEN_PENDING**。因此本轮提供的是比 53 态基线更可追溯、可复算、带显式边界和情景分支的研究候选模型，而不是生产级或实验验证闭合的最终模型。

核心量化变化：

- 原 53 态基线（15 Ar I + 33 Ar II + 5 Ar III，122 辐射 + 1368 动力学 = 1490 过程）在 2 eV、`ne=1e17 m^-3`、`n_Ar=1e18 m^-3` 下复现：Ar I / Ar II / Ar III = 0.347090932 / 0.611111923 / 0.041797145。
- 推荐研究候选（仅把 8 个 Ar II 4D/4F 初态替换为 AKD-62 直接 FAC 绝对速率及配对 TBR，其余保持基线）：2 eV 下 Ar I / Ar II / Ar III = 0.348041015 / 0.612784718 / 0.039174266；Ar III 相对变化 -6.28%，6 条关键线最大相对变化 0.281%；可见/近红外总辐亮度由 0.01194001 变为 0.01197311 W m^-2 sr^-1。
- 不确定度结构情景在 2 eV 下差异显著：低复合/ALADDIN + FAC 校准情景 Ar III = 0.084691（Ar I = 0.067872），高复合/IEEJ + FAC 校准情景 Ar III = 0.015443（Ar I = 0.366493）；这些是显式来源/边界情景，不是统计置信区间。
- 配对不确定度传播（60 次抽样）给出 Ar III 分数相对半宽 1.759、Ar I 0.796、Ar II 0.464；Ar II 480.74/434.93 线比相对半宽 0.244，Ar I 811.75/750.59 线比相对半宽 0.446，可见总辐亮度相对半宽 0.479。
- FAC 分级组态 RR 在 2 eV 下由 tier0 的 9.0146e-20 单调升至 tier4 的 1.4538e-19 m^3 s^-1，但 tier3→tier4 仍有 +13.26% 变化，未达到收敛平台；相对 ADF11 ACD stage-1 有效系数 6.7991e-20 的比值为 2.138，仍不能闭合 Ar II→Ar I 低能复合缺口。

## 2. 验收矩阵（AKD-66）

| 验收维度 | 状态 | 主要证据 | 剩余边界 |
|---|---|---|---|
| 数据覆盖与来源可信度 | CONDITIONAL | 4 套可追溯 Hub 数据集；基线质量门 research_scenario 接受并带显式警告、strict 拒绝；40 无 A 与 40 能序冲突显式省略；无静默填充 | 40 对无 A、40 对能序冲突、低能态分辨 DR 缺失 |
| 状态/过程身份 | CONDITIONAL_PASS | 53 态基线复现；ADH-13 逐过程来源绑定检查全真；AKD-61 14/14 个 4s/4p 态、AKD-62 8/8 个 4D/4F 态形成显式研究候选映射 | 4p 映射需人工批准；T34 缺少入射辐射通道；无生产准入 |
| 截面与速率收敛 | CONDITIONAL_OPEN | RR 最高层级最后一步 +13.3% 未平台；AKD-61 55/17 态中位比 1.186；AKD-62 大/小基组中位比 1.143；AKD-60 基态来源差异 1.8–3.9 倍保留 | RR Rydberg 边界 n≥7、低能 DR、电离来源模型差异、打印网格分辨率 |
| 细致平衡与解析极限 | PASS_WITH_WARNINGS | 基线碰撞细致平衡中位绝对对数残差 0.1549（阈值 ln 2）；AKD-62 TBR 往返重建最大相对误差 0；AKD-47 Boltzmann/Saha 解析检查通过；不确定度配对因子同向施加 | ADF/NIST 能隙差为系统不确定度 |
| 粒子/电荷守恒 | PASS_NUMERICAL | AKD-65 参比固定 ne 相对残差 7.92e-21、总密度相对误差 3.84e-16；准中性电荷平衡误差 <1e-8，`ne` 求解为 6.953e17 m^-3；瞬态质量投影误差 <1e-6 | 数值守恒不等同于科学数据闭合 |
| 光子/能量积分守恒 | PASS_NUMERICAL | AKD-65 线表和与辐射能流通量预期相对误差 <1e-12（参比与低 T）；98 条可见/近红外线，参比总可见辐亮度 0.0119400 W m^-2 sr^-1 | 视线均匀性与仪器标定为独立问题 |
| 能级集与瞬态收敛 | CONDITIONAL | 瞬态 0→100 s 在约 1e-7 相对差内到达稳态；推荐候选同样收敛 | 4p 2D*/2P* 网络、T34 入射通道未闭合；完整能级集收敛预算未闭合 |
| 模型对来源敏感性 | QUANTIFIED_CONDITIONAL | AKD-64 结构情景、AKD-65 配对不确定度传播分别给出边界；结构情景与随机区间分开报告 | 来源模型差异主导绝对布局与辐亮度；低能复合仍开放 |
| 外部独立数据比较 | PARTIAL | ADF07 dere07/ca09、NIST、LXCat Puech、NIFS ALADDIN/IEEJ、FAC、NIFS Milne 代理、FAC DRFit 均显式对比 | 无可直接闭合的态分辨低能 DR 数据；无许可实验标定数据 |
| 实验验证 E4–E6 | OPEN | 未导入许可实验数据，不作任何 E4–E6 声明 | 实验谱与标定数据不可得 |
| 独立只读审查 | OPEN_PENDING | 仓库检查与脚本自洽性已通过；独立审查必须绑定最终提交/运行 ID，脚本不自动标记 reviewed | 等待全新只读独立审查 |
| 数据闭环总判定 | PARTIAL_CLOSED | 数学/数值闭环 PASS；原子数据闭环 NOT CLOSED；物理可信度 CONDITIONAL；实验验证 OPEN | 不得宣称统一 CR 模型已完全闭合 |

矩阵文件：`outputs/akd01-akd07/runs/akd66-7ea6bdcf33b3/akd66_acceptance_matrix.csv`；汇总：`docs/AKD_66_ACCEPTANCE_MATRIX_SUMMARY.json`。

## 3. 七个问题的直接回答

### 问题 1：本轮实际新增完成了哪些原子数据和理论计算？

1. **ADH-13 真实数据集绑定**：把 53 态基线、ALADDIN Ar I 基态替换、IEEJ Ar I 基态替换三套情景装配为真实 `AtomicKineticDataset`（含逐过程来源、转换方法、质量状态、来源版本/哈希），并证明替换来源不仅改变 manifest，也真实改变速率、布局与光谱；基线分数精确复现，ALADDIN/IEEJ 情景最大分数变化约 0.217/0.130，可见辐亮度变化约 +26.9%/+16.1%。
2. **ADH-14 FAC 可追溯复算与真实取消**：真实重放现有 FAC 任务，验证强制运行、缓存校验复用、独立强制重算目录、FAC 版本/环境/脚本哈希/配置/输出哈希记录；取消测试在观察到 running 后真实终止进程并确认退出码非 0。运行 `81f3413e301b`，状态 PASS。
3. **ADH-15 科学质量门**：新增 CR 数据集级科学门，检查状态/过程唯一性、单位/网格/有限性、ADF11 有效系数与逐态过程不混用、来源完整性和许可、细致平衡、资产质量门；基线和替代源数据集在 `research_scenario` 下显式带警告接受，在 `strict` 下拒绝；有效系数混用、缺失谱系、被拒资产、缺失文件、哈希不匹配、禁止许可等负例全部拒绝。运行 `01bb1c4e4766`，PASS。
4. **AKD-57 FAC 分级组态 RR**：修复 FAC 自定义 RR 网格崩溃（`SetUsrPEGrid(list)` 绑定栈数组上限 32，而 RR 允许 64 点；改为仅用 `SetPEGrid(list)` 并把 `OptimizeRadial` 限制在最低组态）。5 个层级（ground→+4s→+4p/3d→+5s/5p/4d→+6s/6p/5d）全部完成；tier4 共 81 能级、152 个 RR 块，包含 79、80 两个 Ar II 3p5 上态、10 个 Ar I 末组态、63 点 1e-4–200 eV 对数电子能网格与 12 个温度点的态分辨率；运行 `18db350073f6`。tier4 的 FAC Ar I 基态阈值（ground channel）为 14.678–14.860 eV，低于 NIST 15.7596 eV（tier0 为 14.525–14.707 eV）；仅对基态通道按因子 `((chi_NIST+E)/(chi_FAC+E))^2` 缩放截面的诊断使 tier4 2 eV 基态通道率由 2.0522e-19 变为 2.3340e-19（+13.7%），该诊断不作为替代数据。由于 tier3→tier4 仍 +13.3%，Rydberg n≥7 未外推，结果为开边界下界候选。
5. **AKD-58 FAC DR/自电离能力探针**：实际验证 `fac.DRTable` 不存在，但 `AITable`、`AITableMSub`、`AIBranch`、`crm.DRBranch`、`crm.DRStrength`、`crm.DRFit` 可调用；小规模 Ar I 双激发探针成功运行自电离与辐射支化链，得到 344 条自电离记录、172 条 DR 支化记录，共振能量约 10.9–25.4 eV，辐射稳定化分支比中位 9.77e-7、最大 6.50e-4；1–4.5 eV 窗口内无共振记录。因此不声称得到低能态分辨 DR 速率，只保留 FAC DRFit（Mazzotta）独立拟合基准（2 eV 为 2.206e-22 m^3 s^-1）并明确其非态分辨、不入基线。运行 `d335118d3184`。
6. **AKD-59 复合/级联/有效对比**：在验证的 53 态辐射网络上比较 ADF11 ACD stage-1、NIFS Milne 高/低自旋代理、FAC tier4、FAC DRFit 基准与当前显式模型有效复合；2 eV 下分别为 6.7991e-20、3.9188e-20/1.9594e-20、1.4538e-19、2.206e-22、2.7981e-18 m^3 s^-1（显式模型总有效/ADF11 = 41.15）；级联按稳态辐射通量单独核算（进入 Ar I 基态 8.593e17 m^-3 s^-1，占 Ar I 总辐射通量 72.4%），明确为矩阵内部转移、不额外叠加，不把 ADF11 有效系数拆到逐态，也不把 ACD−RR−TBR 残量解释为真实 DR。运行 `ff1562ae019a`。
7. **AKD-60 基态电离来源仲裁**：从原始截面、阈值、单位、插值、截断与统一 Maxwell 积分逐项核对。ALADDIN、IEEJ、LXCat Puech 的 Ar I 基态阈值分别为 15.8、15.755、15.8 eV；FAC 小基组阈值为 14.64/14.822 eV、大基组为 14.667/14.849 eV（FAC 明显偏低）；ADF07 dere07 拟合阈值 15.7600 eV、ca09 15.7596 eV。2 eV 下相对于 ADF07 dere07：ALADDIN 3.546 倍、IEEJ 1.916 倍、Puech 1.833 倍、FAC small/large 3.830/3.918 倍；ADF07 ca09 相对 dere07 为 12.64 倍。ALADDIN 与 IEEJ 阈值几乎相同，但原始截面比值在 16–100 eV 为 0.257–1.033，按 30 eV 归一化后 IEEJ 的 2 eV 率仍仅为 ALADDIN 的 0.570 倍，说明差异主要来自近阈值截面形状/幅度而非单位换算或积分截断；统一积分下 native 线性积分相对统一对数积分约 1.009–1.103 倍（IEEJ 最小 1.009、ALADDIN 最大 1.103）、100 eV 截断差异约 1e-7；FAC 大基组刚性阈值平移至 NIST 使 2 eV 率下降 37.6%（1.9302e-17→1.2052e-17），仍约 2.45 倍 ADF07（小基组下降 38.3%，仍约 2.36 倍），说明阈值与理论模型形状/幅度均有贡献。所有来源保留为情景，不因最终数值差异删除来源。运行 `ad706ecc6d03`。
8. **AKD-61 Ar I 4s/4p 激发态电离**：完成 4s（4 个）与 4p（10 个）目标态的唯一候选映射（配置 3p5 4s1/4p1 + 核心 2P*<3/2 或 1/2> + 2J + 同组能量升序；ADH-09 17 态与 AKD-33 55 态映射一致）。验证 FAC `.cir` 速率列单位换算为 10^-10 cm^3 s^-1 × 1e-16 = m^3 s^-1、打印截面列 10^-20 cm^2 × 1e-24 = m^2；独立积分打印 6 点截面网格与 `.cir` 内部 QK 拟合速率的中位比约 0.82/0.80（17/55 态），说明绝对尺度一致但打印网格分辨率有限。2 eV 下 17 态绝对速率：4s 约 2.16e-14–2.61e-14、4p 约 6.64e-14–1.60e-13 m^3 s^-1；55/17 态中位比 1.186（0.131–1.279），尚未平台。高亚稳态诊断：将 Ar I 4s 布局乘 10/30 后，FAC 未校准 4s 电离通量在 30 倍时可达到基线总 Ar I 电离通量的 0.982（17 态）/1.167（55 态），而基线 profile-C 仅 0.00215；说明高亚稳态条件下绝对激发态电离数据是主导边界，但 FAC 原始绝对率尚不能直接入基线。运行 `6cf018e6eb3b`。
9. **AKD-62 Ar II 4D/4F 激发态电离**：核对 8 个 3p4 3d 4D/4F 初态的 17 电子初态与 16 电子 Ar III 3p4 末态、5 个末态细结构与分支；FAC 阈值比 ADF07 低约 0.5–0.9 eV（最低通向基态末态通道）。FAC raw 与 ADF07 4D/4F 项速率在 2 eV 的比值 0.866–0.931（中位 0.903），而按 ADF07 基态归一化后为 0.569–0.611；这是因为 FAC 基态 raw/ADF07 基态 = 1.522，校准因子放大了基态归一化差异。打印截面网格独立积分与 `.cir` 内部速率中位比 0.622，绝对单位一致但网格分辨率有限。目标小基组（g,s,p,d,ion；64 能级）与 121 能级大基组在 2 eV 的比值 1.094–1.192（中位 1.143），未见平台。重建电离/TBR 配对过程时原阈值定义往返误差为 0，保留基线分支分数；2 eV 下 raw 情景使 Ar III 分数从 0.041797 降至 0.039174（-6.28%），校准情景降至 0.030885（-26.1%），两类来源情景均保留不平均。运行 `85aab9a1da44`（提交 `bd689be` 收口）。
10. **AKD-63 关键能级与辐射网络**：确认 487.99 nm 空气波长对应 NIST 真空 488.12263 nm，上能级为 3s2 3p4 (3P) 4p 2D* 5/2，NIST 能量 19.680049 eV、NIST A=8.23e7 s^-1；ADF04 同一 2J=5 身份有 index 35（19.114805 eV，A=8.79e7 s^-1 与 NIST 一致）和 index 49（21.230690 eV，A=4.26e5 s^-1 偏弱）两个候选，按 A/E1 证据选择 index 35 作为手工研究候选；FAC 4p 2J=5 流形有 5 个候选能级（18.206–20.791 eV），仅凭配置+2J 不能唯一识别。T34 共有 77 个新过程：31 对激发/退激发、9 条出射辐射、3 条电离、3 条配对 TBR；但 NIST 中以 T34 为低态的全部 42 条线对应上态都不在 53 态目标集内，因此**入射辐射通道为 0**，`formal_recommendation_ready=false`，T34 保持未验证研究候选而非正式推荐态。NIST 4p 2D*/2P* 共有 4 个目标候选态（2D*5/2、2D*3/2、2P*1/2、2P*3/2），除 T34 外均尚未建立完整通道。40 条无 A 与 40 条能序冲突全部审计、按布局贡献排序并保留为显式省略项，不伪造 A、不最近能量重映射。运行 `ecaaee1541f8`。
11. **AKD-64 四套可追溯数据集**：通过 Hub 实际装配 `baseline_53state`、`recommended_research_candidate`、`uncertainty_low_recombination`、`uncertainty_high_recombination` 四套 53 态数据集，每套写出来源/过程/组别/等级/质量状态/转换方法；基线 53 能级、122 辐射、1368 动力学、1490 过程，求解复现旧解 <1e-8；全部 research_scenario 质量门接受并带警告，strict 全部拒绝；推荐候选 48 个过程变更，低/高情景各 58 个过程变更（含 ALADDIN/IEEJ、FAC 校准、RR/DR 0.5/2.0 倍边界缩放）。无新增能级、无 ADF11 状态拆分、无静默填充。运行 `f73e8d07f8bd`，检查全 PASS。
12. **AKD-65 多条件 CR**：在四套 Hub 数据集上计算固定 ne 与准中性、低 T/低密度、高 T 上边界、高亚稳态初态瞬态、Te 1–4.5 eV 扫描；参比固定 ne 与准中性、低 T 的结果与基线一致；准中性在 2 eV 下 `ne=6.953e17 m^-3`，电荷平衡相对误差 <1e-8；瞬态 20% Ar I 4s 初态在 100 s 内弛豫到稳态；能级/通量/线表/线比/辐亮度守恒全部通过；Te 扫描表明 Ar III 低于 10%/5% 的上界仍在 2.0 eV（未继承旧 Te 上限，实际扫描至 4.5 eV，未外推）；不确定度传播同时保持激发-退激发与电离-TBR 配对因子同向。运行 `7cc4c031526c`，PASS。
13. **AKD-66 验收矩阵与图件**：汇总 12 项验收维度；生成论文风格双面板图 `fig_akd66_acceptance`（RR 层级收敛与多条件 Ar III 工作域扫描）；运行 `7ea6bdcf33b3`。`PARTIAL_CLOSED` 判定与 OPEN_PENDING 独立审查状态写明。

### 问题 2：独立核验与质量改进有哪些？

- 独立源交叉核验覆盖 ADF07、NIST、LXCat Puech、NIFS ALADDIN/IEEJ、FAC、NIFS Milne 代理与 FAC DRFit；每个来源的阈值、单位、转换因子、原始文件 SHA-256、质量状态与限制均显式记录。
- 质量门从“manifest 检查”升级为实际 CR 数据集科学门：状态/过程身份唯一、单位/网格/有限性、ADF11 有效系数与逐态过程隔离、谱系/来源许可、细致平衡、资产质量报告；基线严格模式拒绝、研究情景带警告接受，负例全部拒绝。
- FAC 可追溯性从“记录任务”升级为真实环境探测、脚本/配置/输出哈希、缓存复用校验、独立强制重算目录、真实取消确认；不再把“写取消标记”当作取消。
- 发现并修复两个真实数值/接口陷阱：FAC Python `SetUsrPEGrid(list)` 的 32 点栈上限导致 RR 崩溃；FAC 径向优化不能把所有高激发末组态一并放入 `OptimizeRadial`，否则会非单调破坏基态 RR 截面。修复后 RR 层级单调、阈值与块结构可解释。
- 明确单位与积分核验：FAC `.cir` 速率列 10^-10 cm^3 s^-1、打印截面列 10^-20 cm^2；对打印 6 点网格独立 Maxwell 积分与 `.cir` 内部拟合对比，量化打印网格分辨率差异（约 0.62–0.82），避免把网格差异误判为单位错误。
- 所有来源差异以显式情景/包络保留，不平均、不因最终数字差异删除来源；全部新数据为研究候选，未改冻结契约或生产门禁。

### 问题 3：Ar II→Ar I 复合差异是否缩小？

**没有闭合，仍存在显著差异，但已从参数化假设推进到可核验的显式理论候选与明确误差边界。**

- 基线 ATM-01 显式有效总复合在 2 eV 为 2.7981e-18 m^3 s^-1，是 ADF11 ACD stage-1（6.7991e-20）的 41.15 倍。
- AKD-57 FAC 分级组态 RR（n≤6、tier4）在 2 eV 为 1.4538e-19 m^3 s^-1，是 ADF11 ACD 的 2.138 倍，是 NIFS Milne 高/低代理（3.9188e-20/1.9594e-20）的 3.71/7.42 倍；仍高于 ADF11 约 2 倍，且 tier3→tier4 仍上升 13.3%，不是收敛值，只是开边界下界候选。
- 阈值位移诊断显示 FAC 基态阈值比 NIST 低约 1.1 eV；仅将基态通道刚性移到 NIST 阈值会改变 2 eV 基态通道率 +13.7%，说明阈值偏移是系统项之一，但不能单独解释全部差异。
- AKD-58 探针显示低能 1–4.5 eV 并未出现双激发共振；DRFit 独立拟合在 2 eV 仅 2.206e-22 m^3 s^-1，比 RR 小约 3 个量级。因此不能把 ADF11 有效系数与 RR 的差值当作低能态分辨 DR 证据。
- AKD-59 级联核算表明 Ar I 基态辐射级联通量已包含在 CR 矩阵中（进入基态辐射通量 8.593e17 m^-3 s^-1），不能额外叠加为第二个复合源；级联也不会自动补足 ADF11–RR 的差异。
- 仍需 Rydberg n≥7/高 l 收敛计算、阈值实验锚定、低能 DR 独立理论/数据与态分辨独立实验，才能闭合该差异。

### 问题 4：Ar I / Ar II 电离来源差异如何解释？

- **单位不是主因**：ALADDIN cm^2→m^2、IEEJ 10^-16 cm^2→m^2、LXCat m^2、FAC 10^-20 cm^2→m^2、ADF07 cm^3 s^-1→m^3 s^-1 均已逐项核对；积分方法/截断的差异约 1e-7–10%，远小于 2–4 倍差异。
- **阈值差**：ALADDIN 15.8、IEEJ 15.755、Puech 15.8、ADF07 15.7600/15.7596 eV 非常接近；FAC 小基组 14.64/14.822 eV、大基组 14.667/14.849 eV 明显低约 0.9–1.1 eV。对 FAC 做刚性阈值校正后 2 eV 率下降 37.6%，但仍高于 ADF07 约 2.45 倍，说明阈值贡献明确但不是唯一因素。
- **近阈值原始截面形状/幅度差**：ALADDIN 与 IEEJ 在 16–100 eV 原始截面比 0.257–1.033；30 eV 处几乎相等（比约 1.056），但按 30 eV 归一化后 IEEJ 的 2 eV Maxwell 率仅为 ALADDIN 的 0.570 倍，说明近阈值截面增长形状决定低 Te 速率差异；ALADDIN 自身相 ADF07 的 3.55 倍也主要来自近阈值截面与拟合模型的差异。
- **ADF07 内部差异**：dere07 与 ca09 都是速率拟合而非原始截面，在 2 eV 竟相差 12.64 倍；因此 ADF07 只能以显式选定的 dere07 曲线作为基线情景，不能把 ADF07 当成单一无歧义截面。
- **FAC 理论模型差异**：FAC 绝对截面/速率是独立理论模型，阈值与波函数归一化不同；AKD-60 中 FAC raw 约 3.8–3.9 倍 ADF07，AKD-62 中 4D/4F raw 约 0.90 倍 ADF07 项速率（全局基态差异与态分辨差异方向不同），进一步说明不能用一个全局缩放因子覆盖所有过程。
- 因此保留所有来源为显式研究情景：ADF07 为基线，ALADDIN/IEEJ/Puech/FAC 为候选或不确定度结构情景，不因数字不一致删除。

### 问题 5：模型更新后布局、电荷分数和光谱有何变化？

- **基线复现**：2 eV 固定 ne=1e17、总 Ar=1e18 下 Ar I / Ar II / Ar III = 0.347090932 / 0.611111923 / 0.041797145；可见总辐亮度 0.01194001 W m^-2 sr^-1；Ar II 480.74/434.93 线比 0.556422，Ar I 811.75/750.59 线比 1.545672。
- **推荐研究候选（FAC raw 4D/4F）**：Ar I / Ar II / Ar III = 0.348041015 / 0.612784718 / 0.039174266（最大分数变化 0.002623；Ar III 相对 -6.28%）；关键线最大相对变化 0.281%；可见总辐亮度 0.01197311 W m^-2 sr^-1（+0.277%）；线比几乎不变（0.556419/1.545672）。
- **准中性 2 eV（基线）**：Ar I / Ar II / Ar III = 0.346919 / 0.610816 / 0.042265，`ne=6.953e17 m^-3`；可见总辐亮度 0.083614 W m^-2 sr^-1；线比 0.556876/1.568431。
- **低 T/低密度（1 eV、ne=1e16、总 Ar=1e18）**：Ar I / Ar II / Ar III = 0.999597 / 0.000403 / 1.45e-11；Ar II 线比升至 0.68778，Ar I 线比降至 1.27701；可见总辐亮度 7.82e-8 W m^-2 sr^-1。
- **高亚稳态与瞬态**：20% 初始 Ar I 4s 布局在 100 s 内弛豫回稳态（仿真时间，非实验时间）；10 倍 4s 布局诊断下稳态电离通量由 1.710e17 增至 1.767e17 m^-3 s^-1（+3.3%），但当前可见线表与线比对该布局诊断不敏感（4p 上态布局未同倍放大）；这说明高亚稳态影响主要通过电离/能量收支和真空紫外/红外通道，不能只用可见线比判断。
- **结构不确定度**：低复合情景布局大幅向电离态移动（Ar III 0.0847），高复合情景回到更多中性态（Ar III 0.0154）；随机配对区间 Ar III 2.5%–97.5% 分位约 0.0172–0.1153，反映来源模型与边界的不确定度仍是绝对布局主导项。

### 问题 6：剩余主导不确定度是什么？

1. Ar II→Ar I 低能复合：FAC RR n≥7 Rydberg 尾未收敛、阈值偏移约 1 eV、FAC 与 ADF07/ADF11/NIFS 差异约 2–41 倍，且低能 DR 缺乏态分辨数据。
2. 电离来源离散：Ar I 基态 ADF07 dere07 对 ALADDIN/IEEJ/Puech/FAC 在 2 eV 相差约 1.8–3.9 倍；ADF07 内部 dere07 对 ca09 相差约 12.6 倍；Ar II 4D/4F FAC 校准/未校准情景相差约 1.5 倍。
3. 关键能级网络缺口：40 条无 A 跃迁、40 条 ADF/NIST 能序冲突、4p 2D*/2P* 4 个态未完成、T34 入射辐射通道缺失（42 条 NIST 上态不在目标集）。
4. 会聚边界：FAC RR、4s/4p 55/17 态、4D/4F 大/小基组均未平台；打印 CI 截面只有 6 个能量点，近阈值分辨率不足；Ar III 仅 5 态闭合边界，高 Te 下 Ar III 分数超过 10% 的工作域上界扫描仍为 2.0 eV（虽已实际扫描至 4.5 eV）。
5. 实验与审查：无 E4–E6 实验数据/标定；独立只读审查仍 OPEN_PENDING；数值守恒与解析检查通过不等于物理/实验验证通过。

### 问题 7：数据中心的 gap→数据集更新闭环是否真正成立？

**在“科研数据流转与可追溯更新”意义上成立；在“生产级/实验验证级科学闭合”意义上尚未成立。**

成立的部分：

- 已有完整链路：Source Registry / 资产清单 → 适配器与归一化记录 → 科学质量门 → Atomic Data Hub 数据集装配（逐过程来源、转换、版本、质量状态）→ 求解器与光谱/通量核算 → 质量门与验收矩阵 → 可复算运行记录与跟踪摘要。
- ADH-13 用真实数据集证明来源替换会真实改变速率、布局和光谱，而不只是改 manifest；ADH-14 证明 FAC 任务可痕迹化重放、验证缓存、独立强制重算与真实终止；AKD-64 用同一 Hub 装配器产出 4 套带逐过程谱系的数据集并通过质量门；AKD-65/66 用这些数据集完成多条件 CR、守恒检查、不确定度传播和验收矩阵。
- 失败与缺口被显式记录：严格模式拒绝研究候选，40+40 缺失/冲突不被静默补齐，T34 通道不完整不被提升为正式推荐态，生产准入和独立审查保持 false/OPEN_PENDING。

尚未成立的部分：

- 原子数据尚未闭合：RR Rydberg 尾、低能 DR、4s/4p/4D/4F 收敛、关键 4p 2D*/2P* 通道、40+40 缺口都需要外部数据或人工裁决。
- 物理可信度依赖来源情景与工作域；绝对布局/辐亮度不确定度仍大（Ar III 分数相对半宽约 1.76，可见辐亮度约 0.48）。
- 无 E4–E6 实验验证，独立只读审查尚未完成，因此不能把这个数据中心宣称为完成生产级或实验级闭环。

## 4. 运行记录、复现命令与关键产物

所有脚本从仓库根目录使用项目 `.venv` 运行，并设置 `PYTHONPATH=.`；受原始数据许可/本地性约束的文件不进入 Git。主要运行与摘要：

| 里程碑 | 脚本 | 运行 ID | 跟踪摘要 |
|---|---|---|---|
| ADH-13 数据集绑定 | `scripts/run_adh13_dataset_binding.py` | `f29e36f4287e` | `docs/ADH_13_DATASET_BINDING_SUMMARY.json` |
| ADH-14 FAC 追溯/取消 | `scripts/run_adh14_fac_traceability.py` | `81f3413e301b` | `docs/ADH_14_FAC_REPRODUCIBILITY_SUMMARY.json` |
| ADH-15 质量门 | `scripts/run_adh15_quality_gate.py` | `01bb1c4e4766` | `docs/ADH_15_QUALITY_GATE_SUMMARY.json` |
| AKD-57 分级 RR | `scripts/run_akd57_rr_graded_config.py` | `18db350073f6` | `docs/AKD_57_RR_GRADED_CONFIG_SUMMARY.json` |
| AKD-58 DR 探针 | `scripts/run_akd58_fac_dr_feasibility.py` | `d335118d3184` | `docs/AKD_58_FAC_DR_FEASIBILITY_SUMMARY.json` |
| AKD-59 复合/级联 | `scripts/run_akd59_cascade_effective_comparison.py` | `ff1562ae019a` | `docs/AKD_59_CASCADE_EFFECTIVE_COMPARISON_SUMMARY.json` |
| AKD-60 基态电离仲裁 | `scripts/run_akd60_ground_ionization_arbitration.py` | `ad706ecc6d03` | `docs/AKD_60_GROUND_IONIZATION_ARBITRATION_SUMMARY.json` |
| AKD-61 Ar I 4s/4p | `scripts/run_akd61_ar1_4s4p_ionization.py` | `6cf018e6eb3b` | `docs/AKD_61_AR1_4S4P_FAC_IONIZATION_SUMMARY.json` |
| AKD-62 Ar II 4D/4F | `scripts/run_akd62_ar2_4d4f_ionization.py` | `85aab9a1da44` | `docs/AKD_62_AR2_4D4F_IONIZATION_SUMMARY.json` |
| AKD-63 关键能级网络 | `scripts/run_akd63_key_levels_radiative_network.py` | `ecaaee1541f8` | `docs/AKD_63_KEY_LEVELS_RADIATIVE_NETWORK_SUMMARY.json` |
| AKD-64 可追溯数据集 | `scripts/run_akd64_traceable_datasets.py` | `f73e8d07f8bd` | `docs/AKD_64_TRACEABLE_DATASETS_SUMMARY.json` |
| AKD-65 多条件 CR | `scripts/run_akd65_multicondition_cr.py` | `7cc4c031526c` | `docs/AKD_65_MULTICONDITION_CR_SUMMARY.json` |
| AKD-66 验收矩阵 | `scripts/run_akd66_acceptance_matrix.py` | `7ea6bdcf33b3` | `docs/AKD_66_ACCEPTANCE_MATRIX_SUMMARY.json` |
| AKD-67 RR Rydberg 尾部 | `scripts/run_akd67_rr_rydberg_tail.py` | `1e5b0f3b3d70` | `docs/AKD_67_RR_RYDBERG_TAIL_SUMMARY.json` |
| AKD-68 密集 CI 网格 | `scripts/run_akd68_dense_ci_grid.py` | `690a4a7eafd6` | `docs/AKD_68_DENSE_CI_GRID_SUMMARY.json` |

本地运行根目录遵循 `outputs/akd01-akd07/runs/<milestone>-<run_id>/`；FAC 工作目录在 `outputs/adh01-08/fac/`；四套 AKD-64 数据集 JSON 与逐过程 provenance CSV 位于 `outputs/akd01-akd07/runs/akd64-f73e8d07f8bd/`（约 2 MB 量级，本地保留、未跟踪）。图表位于 `outputs/akd01-akd07/runs/akd66-7ea6bdcf33b3/figures/fig_akd66_acceptance.{svg,pdf,png}`。

## 5. 仓库检查结果

- `.venv/Scripts/python.exe -m ruff check .`：All checks passed!
- `.venv/Scripts/python.exe -m mypy src backend`：Success: no issues found in 525 source files
- 定向 pytest（`tests/test_adh13_15_akd57_66.py` 及 ADH/AKD 回归集）：32 passed in 45.98s
- `.venv/Scripts/python.exe -m arspectwin.verify`：Full-stack verification passed（后端 43 passed；前端 lint 0 warning/0 error；`vite build` 通过）
- `.venv/Scripts/python.exe docs/textbook/verify_textbook.py`：PASSED（23 core markdown files，18 labs，0 broken links，0 missing repo anchors）
- `.venv/Scripts/python.exe -m scripts.check_architecture_compliance`：V0.9.3 architecture checks: 19; failed: 0（检查后还原本地生成的 `docs/reports/` 文件）
- `.venv/Scripts/python.exe -m scripts.audit_package_imports --check`：modules=525, package_edges=128；V0.3 依赖边界与 L0–L6 架构边界通过
- 实测仓库检查记录文件：`docs/AKD_66_REPO_CHECKS.json`（由 `scripts/run_akd66_repo_checks.py` 实际执行生成，记录固定 HEAD `5e1576a`（含未提交 AKD-67/68 优化改动的实测工作树，`working_tree_dirty=true` 已在记录中显式登记）、全部命令退出码 0 与输出尾段；架构检查生成的本地 `docs/reports/` 已逐字节还原）

## 6. 保留边界与后续优先事项

1. 人工批准/审查：ADH-13/14/15 与 AKD-57—66 所有新候选映射、FAC 输出、ALADDIN/IEEJ/Puech 使用边界、T34/4p 2D*/2P* 身份均需人工审查；独立只读审查尚未完成。
2. 优先补算面：FAC RR n≥7/更高 l 收敛、阈值实验锚定、低能 DR 有效理论/数据、Ar II 4D/4F 独立理论（如 CCC/RMPS）、Ar I 4s/4p 绝对电离收敛与密集网格、Ar II 4p 2D*/2P* 完整碰撞/辐射通道、40+40 缺口逐项人工裁决。
3. 实验数据：取得许可的可见/近红外绝对标定与独立放电实验数据后再进行 E4–E6 验证；不得把当前 `research_scenario` 的数值守恒和相对趋势解释为实验验证。
4. 不要把 ADF11 有效系数拆分到逐态，不要把 ADF11−RR−TBR 残量当作真实 DR，不要把高亚稳态诊断通量当作已入基线的生产结论。

## 7. 独立只读审查与修正记录

- 对固定提交 `dce84f1` 启动了一次全新上下文的只读子代理审查（仅 Read/Grep/Glob/只读命令，无写入）；结果 `PASS_WITH_ISSUES`，未发现伪造实验验证、生产准入、冻结契约修改、ADF11 状态拆分或自动标记 reviewed 等问题。
- 审查发现的 5 项问题均已在本轮后续修正：AKD-62 运行 ID 更正为已跟踪摘要中的 `85aab9a1da44`；报告明确区分 FAC Ar I 小/大基组阈值（14.64/14.822 与 14.667/14.849 eV）及对应阈值诊断；AKD-65 参比残差/总密度误差更正为 7.92e-21/3.84e-16；AKD-57 阈值诊断改为精确描述 tier4 基态通道按 `((chi_NIST+E)/(chi_FAC+E))^2` 缩放而非网格刚性平移；AKD-66 `repo_checks` 由硬编码改为实际运行 `scripts/run_akd66_repo_checks.py` 生成的 `docs/AKD_66_REPO_CHECKS.json`。
- 该次只读子代理审查不自动等于最终提交的正式独立审查；最终提交仍应另行绑定实际提交与运行 ID 进行只读复审，验收状态保持 `OPEN_PENDING`。

## 8. 阶段目标补充推进（AKD-67—68）

- **AKD-67 FAC RR 更高 Rydberg 层级**：在 AKD-57 tier4 基础上继续扩展到 `n<=10`（tier5 7s/7p/6d、tier6 8s/8p/7d、tier7 9s/9p/8d、tier8 10s/10p/9d）。2 eV 退化加权 RR 速率由 tier4 `1.4538e-19` 依次变为 tier5 `1.6126e-19`、tier6 `1.7655e-19`、tier7 `1.9184e-19`、tier8 `2.0774e-19 m^3 s^-1`；相邻相对变化为 +10.93%、+9.48%、+8.66%、+8.29%，仍高于 5% 收敛阈值，n>=11 尾部未外推。相对 ADF11 ACD stage-1 的比值升至 3.055，说明 AKD-57 的 2.14 倍下界在扩展 Rydberg 基数后进一步升高，低能复合差异仍未闭合；这验证了“不把 AKD-57 n<=6 结果误称为收敛值”的边界声明。
- **AKD-68 密集 CI 网格核验**：用 FAC `SetCIEGrid` 32 点对数网格（0.05–200 eV 电子超阈值能量）重算 Ar I 4s/4p 与 Ar II 4D/4F CI；打印截面独立 Maxwell 积分与 `.cir` 内部速率之比分别由默认的 0.822/0.622 提升到 0.996/0.995，证明网格分辨率是主要积分差异来源。Ar I 4s/4p 内部速率变化 <=0.45%，而 Ar II 4D/4F 内部速率在 2 eV 变化 +12.2% 至 +13.1%，表明默认 Ar II 网格在近阈值处偏粗；AKD-62 raw/ADF07 比值若用密集网格约升至 1.02（校准情景约 0.67），仍不覆盖来源分歧，网格分辨率作为附加系统不确定度保留，不改写基线。运行摘要：`docs/AKD_67_RR_RYDBERG_TAIL_SUMMARY.json`、`docs/AKD_68_DENSE_CI_GRID_SUMMARY.json`。
