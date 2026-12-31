# R4.8 氩原子动力学关键通道与物理收敛

基线为已合并 R4.7.1 整改的主线 `main@324d3ae`（合并 PR #89 与 PR #90）。本轮全部新速率与候选均为 `research_only`、`production_admission=false`；冻结 `McElroy45`、默认 `crv12_306state`、资产与既有科学门禁不变。本地未入库产物位于 `outputs/r4-8/`。

## WP1 Ar I ↔ Ar II 混合价态 FAC 计算

用 FAC 1.1.5 构建限制组态空间的联合结构：中性 Ar I 束缚群 `g0`(3p6)、`n4s`、`n4p`、`n3d` 与 Ar II 离子群 `g1`(3p5)、`a4s`、`a4p`、`a3d`（86 个 FAC 能级，径向 1500 点，15 个温度点），实测得到 868 个 CI 块、916 个 RR 块，并输出 E1 跃迁表。FAC 1.1.5 在本结构下 `SetUsrPEGrid` 等于内部网格 64 点时会崩溃（exit 11）；改用与 R4.7 相同的 64 点内部网格 + 3 个 32 点重叠输出窗口（`QK_INTERPOLATE`）后正常完成，重叠区最大相对差均为 0，916/916 块通过严格积分质量门禁，24 个目标 RR 通道全部通过。

三个目标态的匹配采用“同组态/2J/宇称候选 + 混合纯度 + E1 分支族余弦 + 总 A 比 + 能量偏移”审计，结果为**临时匹配（未满足 R4.7 的严格身份准入）**：

| MC2024 态 | 组态 / J | 临时 FAC 索引 | 混合纯度 | E1 分支族余弦 | 总 A 比 (FAC/MC) | 能量偏移 (eV) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `L017` | 3p4 3d / 1/2 | 35 | 0.971 | 1.000 | 0.003 | −1.421 |
| `L046` | 3p4 4p / 5/2 | 50 | 1.000 | 0.975 | 1.130 | −2.387 |
| `L047` | 3p4 4p / 7/2 | 55 | 1.000 | 0.958 | 1.167 | −2.122 |

`L017` 的总 A 比仅 0.003，远低于 R4.7 的 0.5–2.0 严格准入门槛；受限混合价态基组下，这三个态仅作为可追溯的临时匹配，不向任何候选模型准入跨价态过程。计算得到：

- **CI**：3 个目标态共 24 条正速率通道（`L017` 12 条、`L046` 8 条、`L047` 4 条），阈值 11.5–21.3 eV；1 eV 通道速率约 5×10⁻²⁶–2×10⁻²⁴ m³/s，4.5 eV 约 6×10⁻¹⁹–9×10⁻¹⁷ m³/s。
- **TBR**：由每条 CI 速率按既有 `three_body_from_ionization` 公式配对反向三体复合。
- **RR**：固定内部网格三分段合并后，24 个目标通道（3 个激发态 × 8 个中性 Ar I 束缚能级）全部通过积分质量门禁；例如 `L017` 到基态相关通道在 1 eV 约为 3×10⁻²²–1.3×10⁻²¹ m³/s。
- `Ar I ↔ Ar II` 的 DR 仍无可靠态分辨来源，未以零值冒充；CI/TBR/RR 均未写入 R4.7/R4.8 候选，原因见严格身份未闭合。

## WP2 候选模型单因素消融

以 Top-25 父模型与 R4.7 候选为起点，构造 `CE-only`、`RR-only`、`cross-charge-only`、`combined` 四个研究变体，与冻结 `McElroy45`、Top-25 父模型在相同六工况求解（共 6 个模型 × 6 工况 = 36 次求解），36/36 次数值接受（均满足非负、粒子数守恒与残差门禁）。单因素变体均以 Top-25 父模型为比较基准；Top-25 父模型另以冻结模型为基准：

| 变体（基准） | 811.75 nm 最大变化 | 750.59 nm 最大变化 | 可见 450–650 nm | 近红外 700–950 nm | Ar II 份额最大变化 (pp) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Top-25 父模型（vs 冻结） | 0.52% | 0.52% | 19.83% | 0.61% | 0.470 |
| CE-only（vs Top-25 父模型） | 65.16% | 44.37% | 55.59% | 63.45% | 5.381 |
| RR-only（vs Top-25 父模型） | 10.17% | 10.20% | 10.30% | 10.32% | 2.204 |
| cross-charge-only（vs Top-25 父模型） | 0.00% | 0.00% | 0.00% | 0.00% | 0.000 |
| combined（vs Top-25 父模型） | 64.80% | 44.24% | 54.73% | 63.04% | 3.200 |
| combined（vs 冻结） | 64.80% | 44.24% | 54.73% | 63.04% | 3.199 |

结论：R4.7 的关键谱线与整谱变化几乎全部由 CE 校准驱动；RR 修正贡献约 10% 谱线变化与最高 2.2 pp 价态份额变化；cross-charge-only 与 Top-25 父模型在六个工况下谱线与份额差异低于报告精度（Ar II 份额差 ≤0.0001 pp），说明这三个高激发态 CI/TBR 在当前工况贡献可忽略。Top-25 的 Ar II 扩展在 2 eV 仍带来 19.83% 可见光差异，但不会放大 811.75 nm 的 CE 主导变化。

## WP3 外部模型同口径对照

对冻结 `McElroy45` 与 R4.7 研究候选在相同固定电子密度/总氩密度条件下对照 OPEN-ADAS 本地表（ADF11 `scd89`/`acd89` 18 工况；ADF15 `transport_llu#ar0` 3 工况）：

- **ADF11 价态平衡**：最大价态份额绝对差由冻结 0.585 降至候选 0.570；Ar II/Ar I 比值的最大 |log10 偏差| 由 1.311 降至 1.282。R4.7 候选并未消除低密度 Ar II 份额与 ADF11 的显著差距。
- **ADF15 关键谱线**（同归一化：谱线光子率 / (ne × 总 Ar I 布居)，ADF15 仅 EXCIT）：
  - 811.75 nm 比值由冻结的 12.22–16.77 降至候选的 5.23–5.97；
  - 750.59 nm 比值由冻结的 0.84–1.22 变为候选的 0.59–0.68，出现向下过冲。
  两条谱线不能同时闭合 ADF15：811.75 nm 显著改善但仍偏高约 5–6 倍，750.59 nm 由接近一致变为偏低约 30–40%。

## WP4 高态截断收敛来源分析

对既有冻结 R4.5 与 R4.7 候选 72 次/72 次截断回放的逐段分析显示（判据不变）：

- 主导可见/近红外变化的是 **C10→E15** 段（移除 n=11–15 高态），不是 E15→E20 段：候选 C10→E15 最大可见/近红外变化 47.24%（冻结 36.63%），E15→E20 为 18.85%（冻结 19.95%）。候选相对冻结的可见/近红外最大变化比值逐段约 1.29 与 0.94。
- 失败判据统计：候选 C10→E15 在 24 个条件中可见/近红外门禁失败 8 次（冻结 3 次）、主非弱线失败 13 次（冻结 14 次）、价态份额失败 9 次（冻结 8 次）、net high effective rate 失败 23 次（冻结 12 次）；E15→E20 各判据失败次数两模型相近（可见 8 vs 7、份额 5 vs 7）。
- 主非弱线最大变化由冻结 35.50% 增至 43.23%（C10→E15）；标记级联变化仅 3.92%（冻结 3.58%），net high effective rate 变化虽仍巨大但不是新失败项（冻结即已全失败）。
- 结合 WP2 消融（单因素变体以 Top-25 父模型为基准），截断恶化的放大主要来自 CE 校准后高态布居与 n=11–15 高态回流/辐射级联灵敏度的增加，而不是 Ar II 扩展或新跨价态过程。净高态有效速率判据并非在全部条件均失效：候选 C10→E15 失败 23/24、E15→E20 失败 13/24，冻结两段各失败 12/24；节点截断通过数为冻结 2/24、候选 0/24（C10→E15）与两模型各 3/24（E15→E20），未出现实质收敛改善。C10/E15/E20 截断判据、冻结模型与默认模型均未修改。

## WP5 研究候选复用现有工作台入口

复用既有 `run_cr_research_spectrum`（CLI `cr-research`、REST 端点和工作台共同入口），以显式本地候选在固定电子密度与准中性两工况复算：均返回 87,519 条谱线，适用域状态 `VARIANT_OR_MODEL_HAS_NO_DOMAIN_EVIDENCE`，数值接受。既有归档服务会按冻结注册表校验 model id，候选未注册时明确拒绝（`unknown CR research model id`），故候选未进入生产/归档目录；本轮未新增前端架构或修改注册表。

## 结论与边界

- 本轮完成了首个混合价态 Ar I↔Ar II FAC 计算及 3 个目标 Ar II 激发态的态分辨 CI/TBR/RR 研究证据（24 条 CI/TBR、24 条 RR 目标通道），但严格身份总 A 比未通过，未向 CR 候选准入任何 Ar I↔Ar II 过程。
- 单因素消融明确 CE 校准是 R4.7 谱线与整谱变化的主因；RR 次之；现有 Ar II↔Ar III 新跨价态过程在当前工况贡献可忽略。
- 候选将 811.75 nm 相对 ADF15 的高估由 12–17 倍降至 5–6 倍，但 750.59 nm 向下过冲、ADF11 价态差距仍大，不能宣称物理收敛或实验验证。
- 高态截断收敛仍未改善，恶化集中在 C10→E15；未修改任何门禁或冻结资产。
- 全部结果仍为研究证据，未完成独立只读复审与全量非过滤测试/浏览器 E2E。

## R4.8.1 审查整改

- **R1**：截断来源归因改为由实际统计动态生成，不再硬编码“24 条件全部失败”；报告与数据一致（见 WP4 失败计数）。
- **R2**：消融结果补充 `vs_parent_top25` 对照并将单因素变体统一以 Top-25 父模型为基准，混合基准问题已消除；`combined` 同时保留 vs 父模型与 vs 冻结结果。
- **R3**：混合价态 CI/RR 三分段/跃迁表 5 个 `.lev` 表强制逐索引核对 `configuration/2J/parity` 与能量（容差 1×10⁻⁵ eV），实测 86 能级完全一致、最大能量差 0；不一致将直接中止分析。
- **R4**：CI 块温度轴逐点强制匹配 `1.00–4.50` eV（15 点）后才可用于 TBR；RR 合并保留原始 `threshold_eV` 并核对三分段一致（目标通道阈值如 19.981、19.888、19.809 eV 已写入结果）。
- **R5**：候选归档检查只捕获含 `unknown CR research model id` 的注册表门禁错误，其他异常重新抛出。
- **R6**：消融求解总数更正为 6 模型 × 6 工况 = 36 次，相关报告与任务台账同步。
- 回归测试增加跨运行能级身份不一致/能量不一致/索引缺失负例及 CI 温度轴负例，R4.8 测试增至 5 项。所有受影响证据均已重算：`mixed-charge-closure.json`、`ablation-candidates.json`、`truncation-source-analysis.json` 哈希见下。

## 复现入口

```powershell
$env:PYTHONPATH = ""
.venv\Scripts\python.exe -m scripts.r48_mixed_charge_closure --ci-root outputs/r4-8/fac-mixed-ci --rr-root outputs/r4-8/fac-mixed-rr --tr-root outputs/r4-8/fac-mixed-tr --out outputs/r4-8/mixed-charge-closure.json
.venv\Scripts\python.exe -m scripts.r48_ablation --asset-root outputs/r4-ar-cr-assets-f534d87 --top25-dataset outputs/r4-5/r44-extension-review/crv13_mcelroy45_r44_top25_internal_extension_control/dataset.json --combined-dataset outputs/r4-7/candidate/crv13_mcelroy45_r47_kinetics_local_candidate/dataset.json --out outputs/r4-8/ablation-candidates.json
.venv\Scripts\python.exe -m scripts.r48_external_comparison --asset-root outputs/r4-ar-cr-assets-f534d87 --candidate-dataset outputs/r4-7/candidate/crv13_mcelroy45_r47_kinetics_local_candidate/dataset.json --out outputs/r4-8/external-comparison.json
.venv\Scripts\python.exe -m scripts.r48_truncation_analysis --frozen outputs/r4-5/truncation-replay-bound.json --candidate outputs/r4-7/truncation-replay-candidate.json --ablation outputs/r4-8/ablation-candidates.json --out outputs/r4-8/truncation-source-analysis.json
.venv\Scripts\python.exe -m scripts.r48_candidate_workflow_check --candidate-dataset outputs/r4-7/candidate/crv13_mcelroy45_r47_kinetics_local_candidate/dataset.json --archive-root outputs/r4-8/archive --out outputs/r4-8/candidate-workflow.json
```

未入库产物 `outputs/r4-8/` 共 39 个文件、6,697,515 字节。关键证据 SHA-256（R4.8.1 整改后重算）：`mixed-charge-closure.json` 为 `d105f40e71c3f5954e3f738d04a816ed8ad8098256ed719fc82b96fd5f222f46`；`ablation-candidates.json` 为 `bca117908f26c30cbea6f249c01a14958f422925d1dd298b07ada513a8945266`；`external-comparison.json` 为 `c59d7349d5cc15933b9363ddb982602156fd63654ada169c5214fe54c04985ba`；`truncation-source-analysis.json` 为 `9924baabe6d2ccf499a1abcebed4d152f2d55cb3bb55c043cfbdf93e1049d3e8`；`candidate-workflow.json` 为 `422fb056aea179ec64ea8d99c1e49c47d9754fac6259e2265f5dd3d2f9c36e83`。原始 FAC 证据：`mixed.lev` `5fad7d0d9dff07ba94d499b96f6b32d8bae6866f145570b70f63b02c2ff9d1cd`、`mixed.mix` `0bf7cd608c2c63e2619e7e9b88e91d4fbfd391737e07058d3dbe59f6884f3bd5`、`mixed.cir` `599396f2f53d85c6aca1088692e509d76f047e5a7c3d06cab30943ec6418ec9b`、`mixed.tr` `e2b869d5fef3bdd95954c5bf7afcbe00441b14ed52b09e52e2fcedfe53871e1a`，三分段 RR 分别为 `1f3ac67f…`、`f9d4116a…`、`809ba3dc…`。
