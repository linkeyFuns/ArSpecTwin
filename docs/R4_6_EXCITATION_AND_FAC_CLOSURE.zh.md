# R4.6 氩原子动力学关键通道补全与物理收敛

基线 `main@ae6282f`，任务分支 `codex/r4-6-excitation-fac-closure`。本轮只做独立科研计算与本地对照，冻结模型、默认 `crv12_306state`、既有适用域和截断门禁均未改动；所有新数据均为 `research_only`，未获得生产准入。

## WP1 关键谱线激发与级联

在冻结 McElroy45 上以固定电子密度求解，对 811.75 nm 与 750.59 nm 分别记录直接流入构成，并把发光上态布居按“最后一次离开基态/4s 固定边界前的源项”解耦。三个工况中标记源项的最小分量为 8.08×10⁻¹³ m⁻³（1 eV、10¹⁶ m⁻³），均非负，未见负贡献；解析双态链与非负性单测通过。

811.75 nm 光子产生率归因（占该谱线光子率）：

| 工况 Te / ne（eV / m⁻³） | 等效光子系数（m³/s） | 基态激发及级联 | 4s 边界激发 | 复合直接及网络 | 直接流入中辐射级联占比 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1.0 / 10¹⁶ | 4.030×10⁻²⁰ | 85.84% | 13.44% | 0.72% | 88.55% |
| 1.0 / 10¹⁸ | 3.781×10⁻²⁰ | 75.56% | 12.66% | 11.78% | 76.07% |
| 1.5 / 10¹⁷ | 3.249×10⁻¹⁸ | 71.95% | 25.28% | 2.77% | 79.11% |

750.59 nm 在相同三工况下基态激发及级联占比分别为 98.33%、89.27% 和 96.33%，4s 边界激发分别为 1.48%、3.72% 和 2.80%，复合项分别为 0.19%、7.00% 和 0.86%。

811.75 nm 的直接流入中，3d 态 `ArI:AKD82_F021` 的辐射跃迁在 1 eV、10¹⁶ m⁻³ 时贡献 2.078×10¹⁴ m⁻³ s⁻¹（占直接流入 51.60%），分支分数 0.999997；`ArI:AKD82_F020`、`F023` 等 3d 态随后。该上态 A 值冻结值为 2.786×10⁷ s⁻¹，R4.5 FAC E1 匹配值为 1.630×10⁷ s⁻¹（比值 0.5849）；单独替换后，811.75 nm 光子率在低密度仅变化 −0.085%，在 10¹⁸ m⁻³ 变化 −5.999%，在 1.5 eV/10¹⁷ m⁻³ 变化 −1.012%。直接替换 811.75 nm 自身跃迁 A 值（FAC/冻结 0.8487）对光子率影响为 −0.013%、−1.378% 和 −0.143%。

抽检 AKD-82 既有 FAC `.cer`（`outputs/akd01-akd07/runs/akd82_fac_network/ce`）发现：冻结基态→`AKD82_F021` 的 1 eV 激发率 1.804×10⁻²⁰ m³/s 与该 FAC 打印值逐位一致；但冻结能级 14.0926 eV 相对该 FAC 能级 12.9999 eV 高 1.0926 eV，说明近阈值激发率随能级标定偏低而被放大，需在后续 FAC 锚点复算中单独校正（本轮未将新速率写入模型）。

同条件、同归一化（光子率除以 ne 与总 Ar I 布居）对比本地 OPEN-ADAS ADF15 EXCIT 项：811.75 nm 等效系数为 ADF15 的 16.77、15.10 和 12.22 倍（三工况），750.59 nm 为 1.17、1.22 和 0.84 倍；比值覆盖模型结构、级联和激发项差异，不能当作实验验证。

## WP2 FAC RR 积分质量与分段网格

`fac_backend.rr_maxwellian_rates()` 已增加严格积分质量门禁（不等同于物理/模型准入）：要求至少 3 个能量点才允许积分质量通过，拒绝非有限/非正/非单调能量网格与负截面（不再截断为零），对全零截面单独标记 `computed_zero`；同时输出梯形-Simpson 独立核对、解析高能与低能尾积分上界、`integration_quality_passed` 与恒为 `false` 的 `physical_admission` 标志。解析 Maxwellian 尾积分单测误差低于 2×10⁻³；负截面、逆序、重复能量、单点/两点网格负例均被拒绝。

对 R4.5 单网格表的复评：32 点表 31 个块中 0 个达到 5% 独立积分一致性（最大梯形-Simpson 相对差 7.48%），64 点表 31/31 通过（最大 1.23%）；两者尾界均小于 3.1×10⁻⁷。说明 R4.5 的 32 点表尚不满足本轮严格积分质量门禁，64 点表满足该数值门禁但仍不解决 32→64 的 FAC 截面差异。

在 WSL FAC 1.1.5 中用 96 点对数主网格切分为三个重叠 48 点分段（邻段重叠 24 点）实算 4s/3d 复合通道，三进程均成功：分段 0/1/2 用时 10.15、6.24、6.70 s。重叠区一致性检查未通过：分段 0–1 最大相对差 0.557%（块 3←ArII:T02 等），分段 1–2 最大相对差 99.77%（块 14←ArII:T02 等；含 `ArI:T02←ArII:T01` 0.084）。合并 96 点诊断块虽通过积分质量检查（最大梯形-Simpson 差约 0.55%），但相对 R4.5 64 点单网格的诊断速率最大变化达 63.57%（`ArII:T01→ArI:T02`，`ArII:T02→ArI:T02` 0.66%，`ArII:T01→ArI:AKD82_F021` 0.60%）。因此本轮不产出可准入的分段收敛速率，保留“分段网格改变 FAC 内部求解”的负结果；下一步需先固定独立于用户能量网格的径向/内部求解网格再谈分段收敛。

状态分类已分开：`ArII:T02→ArI:AKD82_F021` 在全部网格均无 FAC 块，登记为 `uncomputed_no_FAC_block`（未计算/未产生，不是零速率）；打印全零截面登记为 `computed_zero_printed`；正值登记为 `computed_positive`；负截面和不良网格直接拒绝。证据保存在本地 `outputs/r4-6/fac-convergence.json` 与 `outputs/r4-6/fac-rr-segmented/`。

## WP3 高贡献 Ar II 态跨价态映射

首批聚焦 `ArII:MC2024:L018`、`L017`、`L047`、`L046`；`L027`/`L025` 因共享最近候选与约 51 倍分支冲突列为二阶候选。用 R4.3 扩展 FAC 计算的 17 电子块（558 能级，389 条 Ar II→Ar III 电离块）核查，四个目标态在同组态、同 2J、同宇称下分别有 6、3、2、5 个 FAC 本征态候选，最近候选索引为 15、8、45、44；均缺少 LS 项混合重叠证据，登记为 `unresolved_LS_term_mixing_ambiguous_candidates`，准入过程数为 0。最近候选的诊断性 CI/TBR 分支显示每个目标有 5 条正的 Ar III 3p4 终态候选（仅诊断，未写入任何模型）。

RR 方向核查：既有扩展 FAC `.rr` 为 Ar III→Ar II 激发态，不能替代 Ar II 激发态→Ar I 的复合，登记 `not_computed_wrong_charge_direction`；DR 缺少经态映射核验的 Ar I 双激发自电离数据，登记 `not_computed_no_reliable_source`。上述未计算项均未以零值冒充。证据在本地 `outputs/r4-6/cross-charge-audit.json`。

## WP4 独立候选与收敛对照

用 R4.5 FAC E1 指纹构建本地独立候选 `crv13_mcelroy45_r46_fac_e1_local_candidate`：仅替换 `rad:ArI:T07->ArI:T02`（A 值 3.300×10⁷→2.801×10⁷ s⁻¹）和 `fac82_rad:ArI:AKD82_F021->ArI:T07`（2.786×10⁷→1.630×10⁷ s⁻¹），其余 560 能级、260,089 条过程及冻结资产不变；两条替换跃迁绑定独立来源 `r46-fac-1.1.5-e1-fingerprints`（`source_hash=sha256:910cca52...`），manifest 记录 FAC 证据 SHA-256 `88b91ae0386136ca8b1be5ee89d56fe3a35759f822e05f6a6ed08dd5f80c2b93`；数据集 SHA-256 为 `7735dc6cbbf342df17ee2f03361f5da2f2fdf55d393cadf96302d04692caad62`，`research_only=true`、`production_admission=false`。候选写入采用独占创建/相同内容复用校验，拒绝覆盖旧产物。

在六个工况（1 eV 两档固定密度、1.5 eV、2 eV、总氩密度十倍、1 eV 准中性）对冻结 McElroy45、E1 候选和既有 Top-25 内部对照求解，全部通过数值接受性检查。相对冻结基线的主要变化：

| 工况 | E1 候选 ArII 份额变化（pp） | E1 候选 811.75 nm 变化 | E1 候选 750.59 nm 变化 | E1 候选 450–650 nm 辐亮度变化 | Top-25 450–650 nm 辐亮度变化 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1.0 eV / 10¹⁶ m⁻³ | +0.000115 | −0.098% | +0.002% | +0.011% | +0.001% |
| 1.0 eV / 10¹⁸ m⁻³ | +0.0596 | −7.353% | +0.361% | +1.494% | +0.001% |
| 1.5 eV / 10¹⁷ m⁻³ | +0.1006 | −1.156% | −0.175% | −0.004% | +2.941% |
| 2.0 eV / 10¹⁷ m⁻³ | +0.0157 | −1.179% | −0.280% | −0.002% | +19.83% |
| 1.0 eV / 10¹⁸ m⁻³、总氩 ×10 | +0.0596 | −7.353% | +0.361% | +1.494% | +0.001% |
| 1.0 eV 准中性 | +0.000020 | −0.006% | +0.011% | +0.013% | +0.001% |

E1 候选对价态份额影响很小，但高密度 811.75 nm 光子率下降 7.35%，近红外 700–950 nm 积分变化 −1.14%，可见 450–650 nm 变化 +1.49%；低密度下变化不足 0.1%。ADF15 的 12–17 倍差异未收敛。高态截断敏感性沿用冻结 R4.5 证据（同一冻结切片 SHA-256 `ca58d3e18cfdecd1f85d4ad5f6fbc78806ad6ffef1dbe0efa8d137acb37350dd`）：节点 2/12、两种连续温度策略各 0/6，可见近红外最大变化 36.63%，本轮无新准入跨价态数据，不宣称改善；Top-25 对照同样没有提高可信正演域。

## R4.6.1 审查整改（2026-12-31）

- R1：候选模型构建改为独占写入；已有产物仅在字节哈希一致时复用，内容不同时抛 `FileExistsError`，禁止覆盖旧科研产物造成哈希/证据失配。
- R2：RR 积分增加至少 3 个能量点校验，单点/两点网格直接拒绝；增加低能端未覆盖区间上界核对（低于阈值区间按物理截面为零处理），并把数值积分质量 `integration_quality_passed` 与物理准入 `physical_admission=false` 分开记录。
- R3：两条关键谱线的复合源项按各自上态判定直接/间接（`recombination_decomposition_tag`）；重跑后 811.75 nm 在 1 eV、10¹⁶ m⁻³ 的直接复合占比为 `radiative/direct` 0.130%、`radiative/via_excited_network` 0.586%、`three_body/via` 0.005%，750.59 nm 各自独立计入；合并的“复合直接及网络”总占比与主结论不变，分项已更正。
- R4：分段 FAC 实际打印能量网格校验改为强制门禁，错误网格或点数立即中止分析；考虑 FAC 约 6 位有效数字打印精度，使用 1e-4 相对容差校验三个分段均与 96 点主网格切片一致。
- R5：E1 候选新增独立 `SourceRecord` 并更新两条替换跃迁的 `source_id` 与 `transition_probability_reference`，manifest 绑定 FAC 证据文件 SHA-256 与指纹；已重新生成六工况结果（数值结论不变）。

## 结论与边界

- 811.75 nm 的主导直接通道仍是 3d 态级联；`AKD82_F021` 的 3d→4p E1 复算值较冻结低约 41.5%，对高密度线强有可解释的百分比影响，但不足以解释相对 ADF15 的 12–17 倍差异；冻结激发率来自 AKD-82 FAC 表且阈值能差 +1.09 eV，需要专门重算。
- 严格 RR 积分门禁已落地并可复现拒绝负截面；分段网格重叠不一致，当前不作速率准入。
- 跨价态 Ar II 新态映射仍缺 LS 项混合证据，准入过程数为 0；RR/DR 方向与来源边界已明确记录。
- 所有结果均为理论/模型对照，没有实验验证、没有扩大可信域、没有修改既有门禁或默认模型。回滚按脚本、测试和报告提交回退；本地 `outputs/r4-6/`、`reports/r4-6/` 不参与 Git 回退。

## 复现入口

```powershell
$env:PYTHONPATH = ""
.venv\Scripts\python.exe -m scripts.r46_keyline_excitation_audit --asset-root outputs/r4-ar-cr-assets-f534d87 --fac-evidence outputs/r4-5/fac-capture-control-bound.json --out outputs/r4-6/keyline-audit.json
.venv\Scripts\python.exe -m scripts.r46_fac_convergence --work-root outputs/r4-6/fac-rr-segmented --r45-root outputs/r4-5 --out outputs/r4-6/fac-convergence.json
.venv\Scripts\python.exe -m scripts.r46_cross_charge_assembly --out outputs/r4-6/cross-charge-audit.json
.venv\Scripts\python.exe -m scripts.r46_convergence_reassessment --asset-root outputs/r4-ar-cr-assets-f534d87 --top25-dataset outputs/r4-5/r44-extension-review/crv13_mcelroy45_r44_top25_internal_extension_control/dataset.json --fac-evidence outputs/r4-5/fac-capture-control-bound.json --cross-charge-audit outputs/r4-6/cross-charge-audit.json --keyline-audit outputs/r4-6/keyline-audit.json --truncation-evidence outputs/r4-5/truncation-replay-bound.json --out outputs/r4-6/convergence-reassessment.json
```
