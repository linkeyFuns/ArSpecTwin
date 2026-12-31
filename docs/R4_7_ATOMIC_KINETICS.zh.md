# R4.7 氩原子动力学关键通道补全与物理收敛

基线为 R4.6.1 整改提交 `406823c`（任务分支 `codex/r4-7-atomic-kinetics`，其父分支为尚未合并的 PR #89）。本轮全部新速率与候选模型均为 `research_only`、`production_admission=false`；冻结 `McElroy45`、默认 `crv12_306state`、资产、既有门禁与科学契约均未改动。

## WP1 关键 3d 态电子碰撞激发复算

用 FAC 1.1.5 重新构建与 AKD-82 相同的中性氩组态空间（13 个组态，径向网格 1500 点），在 15 个电子温度点直接计算 `g/s/p` 低组态到 9 个高组态的激发 Maxwellian 速率。基线 `g -> 高态` 的 86 个块在冻结 AKD-82 的 9 个原生温度点与冻结值逐位一致（最大相对差 3.55×10⁻¹⁵），确认表格单位、组态与温度映射无误。

既有问题在于冻结高态能级相对 FAC 结构整体上移 1.0926 eV 以对齐 NIST 电离限，但激发速率仍来自未平移阈值的 FAC 表。本轮通过 `fac.CorrectEnergy` 把 FAC 能级校准到冻结 McElroy45/NIST 对齐能量（校准能级最大误差 5.0×10⁻⁸ eV），重算后基态到高态 86 条通道的 1 eV 速率全部显著下降：

| 通道 | 基线阈值 (eV) | 校准阈值 (eV) | 基线 1 eV 速率 (m³/s) | 校准 1 eV 速率 (m³/s) | 校准/基线 1 eV | 校准/基线 4.5 eV |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `ArI:AKD82_F015` (5s) | 12.9091 | 14.0017 | 9.7549×10⁻²¹ | 2.8820×10⁻²¹ | 0.2954 | 0.7002 |
| `ArI:AKD82_F019` (3d) | 12.9764 | 14.0690 | 9.0075×10⁻²¹ | 2.6624×10⁻²¹ | 0.2956 | 0.7014 |
| `ArI:AKD82_F020` (3d) | 12.9864 | 14.0790 | 1.5513×10⁻²⁰ | 4.5250×10⁻²¹ | 0.2917 | 0.7007 |
| `ArI:AKD82_F021` (3d, 811.75 nm 首要上游) | 12.9999 | 14.0926 | 1.8040×10⁻²⁰ | 5.2742×10⁻²¹ | 0.2924 | 0.6966 |
| `ArI:AKD82_F023` (3d) | 13.0644 | 14.1570 | 4.5663×10⁻²¹ | 1.3543×10⁻²¹ | 0.2966 | 0.7087 |
| `ArI:AKD82_F027` (3d) | 13.1638 | 14.2564 | 5.5345×10⁻²¹ | 1.6157×10⁻²¹ | 0.2919 | 0.6931 |

全部 86 条基态到高态通道的 1 eV 比值范围为 0.2665–0.3099（中位 0.2933），4.5 eV 为 0.6206–0.7367。反向退激发按冻结能隙与统计权重由校准激发速率重建，详细平衡重构恒等式最大相对误差为 0，退激发速率相对冻结值最大变化 73.35%。此外，扩大低组态列表会改变 FAC `CETable` 的同调用能量网格上下文，使部分激发下组态（4s/4p）结果相对原始全组态表变化最高约 16%；因此候选模型只采用经过逐位验证的基态下组态 86 条通道，未把低组态受上下文影响的速率写入模型。

## WP2 FAC 内部网格收敛与 RR 质量门禁

先确认 FAC 1.1.5 的 `QK_FIT` 路径不能独立改变输出采样网格：固定内部网格 64 点而只改变 `SetUsrPEGrid` 窗口时，输出强度实际对应内部网格前段，却被标注为用户网格能量，导致重叠区相对差达 18.0%（64 点内部）、96.0%（48 点内部）和 100.0%（32 点内部）。本轮改为固定内部网格 + 固定径向网格 + `QK_INTERPOLATE`，用 3 个各 32 点的重叠输出窗口覆盖同一 64 点主网格，重算 4s/3d 复合 31 个块。

- 全部 4 组（内部 32/48/64 点与径向 1800 点）重叠区最大相对差均为 0，重叠门禁通过。
- `internal64` 的 31/31 块通过严格积分质量门禁：最大梯形–Simpson 相对差 1.23%，高能尾界 1.74×10⁻⁷，低能尾界 1.46×10⁻⁵。
- 内部网格收敛：48 点对 64 点最大相对差 0.0715%，32 点对 64 点 2.36%；径向 1800 对 1500 点最大相对差 0.758%。按预设判据（重叠 ≤10⁻⁶、48/64 ≤1%、径向 ≤2%），本轮获得经过验证的网格收敛研究 RR 速率（仍非物理/模型准入）。
- 修正了 RR 积分低能端语义：FAC RR 表的 `threshold_eV` 是结合能而非电子动能阈值，先前低能尾界因此被错误置零。修正后，保留的 R4.3 扩展 RR 块（仅 6 行、最低电子动能 0.4355 eV）被正确拒绝：梯形–Simpson 差 57.9%–62.0%，低能尾界 9.55%–11.61%。
- 修复 `parse_fac_rr_table` 在非 `QK_FIT` 模式误把首个数据行当作拟合参数行的问题，并正确读取位于 `NTRANS` 之后的 `QKMODE`。
- 与 R4.5 单网格 `QK_FIT` 64 点表相比，收敛后的 `QK_INTERPOLATE` 速率最大变化 3.11 倍（通道 `30,33` 在 4.5 eV），三条候选替换通道在 1 eV 变化约 1.37–1.39 倍；说明此前单网格 RR 尚未收敛。

## WP3 跨价态身份与最小闭环

以 R4.3 扩展 FAC 的 17 电子结构（558 能级）、`expanded.mix` 混合系数与 `expanded.tr` E1 跃迁表，对 4 个高贡献 Ar II 态做“组态/J/宇称 + 混合纯度 + E1 分支指纹（余弦相似度）+ 总 A 强度比 + 能量偏移”联合判据。判据阈值：混合纯度 ≥0.90、分支余弦 ≥0.85、FAC/MC 总 A 比 0.50–2.00、能量偏移 ≤1.30 eV。

| MC2024 态 | 候选 FAC 索引 | 混合纯度 | E1 分支余弦 | 总 A 比 FAC/MC | 能量偏移 (eV) | 结论 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `L017` | 16 | 0.9821 | 0.9920 | 0.7844 | +1.0908 | 研究身份准入 |
| `L047` | 45 | 0.9982 | 0.9531 | 0.9422 | +0.6638 | 研究身份准入 |
| `L046` | 44 | 0.9982 | 0.8944 | 0.9230 | +0.6656 | 研究身份准入 |
| `L018` | 无 | — | — | — | — | 未解决：候选 9 余弦 0.9985 但总 A 比仅 0.0022；候选 15 余弦 0.566；候选 73 能量偏移 5.77 eV |

为上述 3 个态写入 30 条 `Ar II <-> Ar III` 跨价态过程（每态 5 条 CI 与 5 条由 `three_body_from_ionization` 配对的反向 TBR），全部 15 个温度点有限且为正，CI 1 eV 速率覆盖 8.02×10⁻²⁸ 至 1.16×10⁻¹⁸ m³/s，阈值 5.9855–13.7219 eV。来自保留扩展 RR 表的 15 个块（每态 5 个 Ar III 终态）全部因积分质量门禁失败而未准入，仅保留诊断记录。`Ar I <-> Ar II` 的电离、TBR、RR 需要新的混合价态 FAC 结构（中性氩束缚群 + 激发 Ar II 自由群），本轮未计算并显式登记为缺失；DR 缺少可靠的态分辨来源，同样未以零值冒充。

## WP4 独立候选与收敛对照

候选模型 `crv13_mcelroy45_r47_kinetics_local_candidate` 以冻结 Top-25 内部扩展数据集（585 能级、262,939 过程、87,519 跃迁）为父模型：

- 替换 172 条基态到高态激发及其详细平衡退激发（校准 CE）；
- 替换 3 条身份匹配的 `ArII:T01/T02 -> ArI:T02/F021` 收敛 RR 通道（缺失的 `ArII:T02 -> F021` 块保持原值不变，未伪造）；
- 新增 30 条 `L017/L047/L046 <-> ArIII` CI/TBR 过程；
- 候选总计 585 能级、262,969 过程、87,519 跃迁；数据集 SHA-256 `51dcc15a6b49158fd76e006f34995f55b020568243a239f9ae62c68931e6d9ce`。
- 新增三个独立 `SourceRecord`：`r47-fac-1.1.5-ar1-ce-calibrated`（`sha256:04d1bbbc…`）、`r47-fac-1.1.5-ar2-rr-fixed-internal`（`sha256:59ae14ec…`）、`r47-fac-1.1.5-ar2-cross-charge`（`sha256:6defdc74…`）。

在六个工况对冻结 `McElroy45`、Top-25 内部对照和候选求解，18/18 次数值接受。候选相对冻结基线的主要变化：

| 工况 Te / ne（eV / m⁻³） | Ar II 份额变化 (pp) | 811.75 nm 变化 | 750.59 nm 变化 | 811.75/750.59 比值变化 | 450–650 nm 积分变化 | 700–950 nm 积分变化 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1.0 / 10¹⁶ | +0.0112 | −64.71% | −42.05% | −39.10% | −44.01% | −63.04% |
| 1.0 / 10¹⁸ | −1.6457 | −64.80% | −44.24% | −36.87% | −54.73% | −62.69% |
| 1.5 / 10¹⁷ | −3.1988 | −48.06% | −26.02% | −29.79% | −21.35% | −46.44% |
| 2.0 / 10¹⁷ | +0.2341 | −38.97% | −19.92% | −23.78% | +17.24% | −37.03% |
| 1.0 / 10¹⁸（总氩 ×10） | −1.6457 | −64.80% | −44.24% | −36.87% | −54.73% | −62.69% |
| 1.0 准中性 | +0.0168 | −61.73% | −36.30% | −39.92% | −45.02% | −59.69% |

低密度 1 eV 下 811.75 nm 绝对光子率由 4.02×10¹⁴ 降至 1.42×10¹⁴ m⁻³ s⁻¹，比值由 13.71 降至 8.35；高密度 1 eV 由 3.66×10¹⁶ 降至 1.29×10¹⁶ m⁻³ s⁻¹，比值由 12.55 降至 7.92。变化方向与 ADF15 偏高一致，但降幅很大，且本轮未在同一归一化口径下重算 ADF15 比值；新 CE 阈值为主要敏感因素，需要独立科学审查。Top-25 内部对照相对冻结基线在 1 eV 基本不变，在 2 eV 使 450–650 nm 积分增加 19.83%。

候选的 C10/E15/E20 同源截断回放（C10 325 能级/66,669 过程、E15 455/147,919、E20 585/262,969，全部 72 次求解数值接受）结果为：节点策略 `0/12`（冻结基线 `2/12`），两种离网格策略各 `0/6`（与冻结基线相同）；最大可见/近红外相对变化 47.24%（冻结基线 36.63%），最大价态份额变化 13.21 pp（C10→E15，1.5 eV、10¹⁷ m⁻³）。按既有判据截断收敛没有改善，作为负结果保留，未修改门禁。

通过 CR 研究 API `run_cr_research_spectrum(..., loaded=<本地候选>)` 在 1 eV、10¹⁶ m⁻³ 复算成功（87,519 条谱线），返回适用域状态 `VARIANT_OR_MODEL_HAS_NO_DOMAIN_EVIDENCE`；候选未注册进生产模型目录，未运行浏览器 E2E。

## 结论与边界

- 关键 3d 态阈值失配已通过 FAC 能级校准实算：F021 1 eV 基态激发速率下降至 0.2924 倍，全部基态到高态通道下降约 70%，详细平衡重构一致。候选模型使 811.75 nm 与 750.59 nm 显著下降，但降幅大且未在当前口径重算 ADF15 比值，不能宣称物理收敛或实验验证。
- 固定内部网格 + `QK_INTERPOLATE` 使重叠区一致并给出收敛 RR 研究速率（48→64 内部网格变化 0.07%）；`QK_FIT` 固定内部网格方法无效，R4.5 单网格结果与收敛值差异最高 3.11 倍。保留的扩展 RR 表因网格过粗被严格门禁拒绝。
- 三个高贡献 Ar II 态（L017、L047、L046）完成 E1 指纹身份准入并新增 30 条 Ar II↔Ar III CI/TBR 过程；L018 仍未解决；Ar I↔Ar II 方向与 DR 明确未计算。
- 候选模型虽降低关键谱线偏差方向，但高态截断收敛仍为负结果（节点 0/12），未扩大可信正演域，未修改任何门禁或冻结资产。
- 本地未入库产物位于 `outputs/r4-7/`（含候选数据集 329,830,764 B）；重构参数、证据哈希与完整逐通道结果均保存在对应 JSON 中。

## 复现入口

```powershell
$env:PYTHONPATH = ""
# 若 FAC 结果已存在可省略 --run-fac
.venv\Scripts\python.exe -m scripts.r47_ce_excitation_calibration --asset-root outputs/r4-ar-cr-assets-f534d87 --work-root outputs/r4-7 --out outputs/r4-7/ce-excitation-calibration.json --run-fac
.venv\Scripts\python.exe -m scripts.r47_fac_rr_convergence --work-root outputs/r4-7/fac-rr-interp --fit-root outputs/r4-7/fac-rr-fixed --r45-root outputs/r4-5 --out outputs/r4-7/fac-rr-convergence.json --run-fac
.venv\Scripts\python.exe -m scripts.r47_cross_charge_closure --fac-root outputs/r4-3-fac/expanded --out outputs/r4-7/cross-charge-closure.json
.venv\Scripts\python.exe -m scripts.r47_candidate_and_convergence --asset-root outputs/r4-ar-cr-assets-f534d87 --top25-dataset outputs/r4-5/r44-extension-review/crv13_mcelroy45_r44_top25_internal_extension_control/dataset.json --ce-evidence outputs/r4-7/ce-excitation-calibration.json --rr-evidence outputs/r4-7/fac-rr-convergence.json --cross-charge-evidence outputs/r4-7/cross-charge-closure.json --candidate-root outputs/r4-7/candidate --out outputs/r4-7/convergence-reassessment.json
.venv\Scripts\python.exe -m scripts.r47_truncation_replay --candidate-dataset outputs/r4-7/candidate/crv13_mcelroy45_r47_kinetics_local_candidate/dataset.json --out outputs/r4-7/truncation-replay-candidate.json
```

证据文件 SHA-256：`ce-excitation-calibration.json` 为 `c6a521703bb7dc9116f0856470e6691660b25c0e063e3ee8019ed873e9fbb3b8`；`fac-rr-convergence.json` 为 `64501721966a6b9984bcb9b2598de4714850bcea900fbae3c0f7afc47aa806f0`；`cross-charge-closure.json` 为 `96d451210039590a73786311cb934dff585a4b1f639cea11bee7dddd5e361206`；`convergence-reassessment.json` 为 `e9c2327f588aa6704d66009635a28d87e24b003f5ead0767eec1ded359673a4a`；`truncation-replay-candidate.json` 为 `f24b920f3dc012e707b5ef8ad36fe6700a162df43f786f79743bab0743a7b41a`。
