# R4.9 最小可信 Ar I/Ar II CR 闭环

基线为 R4.8.1 整改提交 `7ac660b`（PR #91 当前固定提交；R4.9 分支以同一内容修复提交 `bca68f9` 承接）。本轮完成：R4.8.1 审查整改收口、L046/L047 能级消歧与跨价态速率计算、CE/RR/组合变体的截断因果消融、L046/L047 速率映射入独立候选与六工况收敛评估、Ar I 高态 CE 分层诊断。全部新速率、候选与变体仍为 `research_only`、`production_admission=false`；冻结 `McElroy45`、默认 `crv12_306state`、资产与既有门禁不变；本地产物位于 `outputs/r4-9/`。

## WP1 L046/L047 能级消歧（扩展混合价态基组）

在 R4.8 限制组态结构上增加 `n4d/n5s` 中性群与 `a4d/a5s/a3s`（3s1 3p6）离子群，形成 139 个 FAC 能级的混合价态结构。仍用固定内部 64 点 + 3×32 重叠窗口的 `QK_INTERPOLATE` RR 与 15 点 CI/跃迁表；跨 CI/RR 三分段/TR 共 5 份能级表逐索引核验 139 能级一致（最大能量差 0）。严格身份判据新增“映射后低能级 E1 指纹余弦 ≥0.85”，定义为：组态/2J/宇称候选、混合纯度 ≥0.90、分支族余弦 ≥0.85、详细低能级 E1 指纹余弦 ≥0.85、FAC/MC 总 A 比 0.50–2.00、能量偏移 ≤1.30 eV。

| 目标态 | 结论 | FAC 索引 | 混合纯度 | 分支族余弦 | 详细 E1 余弦 | 总 A 比 | 能量偏移 (eV) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `L017` | 未解决（A 比失败） | 59（最佳） | 0.974 | 1.000 | 0.989 | 0.319 | +0.286 |
| `L046` | 研究身份准入 | 87 | 1.000 | 0.932 | 0.885 | 0.836 | −0.152 |
| `L047` | 研究身份准入 | 88 | 1.000 | 0.947 | 0.952 | 0.854 | −0.155 |

- `L046` 的竞争候选 90 分支族余弦 0.980、总 A 比 1.042，但详细低能级指纹余弦仅 0.173，被新判据排除；较早候选 67/74/77 能量偏移 >1.8 eV 或详细指纹为 0。
- `L047` 另一候选 73 能量偏移 −2.122 eV 被排除；88 在全部判据上唯一通过。
- `L017` 三个候选 50/59/60 的总 A 比分别 0.003/0.319/0.040，均低于 0.50；仍保持未解决。

基于研究身份准入的 L046→87、L047→88，在扩展基组下实际计算并登记：

- **CI/TBR**：共 12 条正速率通道（`L046` 8 条、阈值 22.67–23.52 eV；`L047` 4 条、阈值 22.74–23.14 eV）；1 eV 速率范围约 3.0×10⁻²⁸–4.0×10⁻²⁵ m³/s，4.5 eV 约 5.3×10⁻²⁰–4.7×10⁻¹⁷ m³/s；TBR 由同一 CI 按 `three_body_from_ionization` 配对。
- **RR**：632/632 块通过严格积分质量门禁，三分段重叠差 0/0，目标 12 个通道全部通过，原始 `threshold_eV` 保留（例如 23.517、23.130、23.144、23.037 eV）。
- 所有过程尚未写入 CR 候选：需进一步把扩展混合结构的中性 Ar I 束缚能级映射到冻结模型 ArI 态（含高态）并完成独立审查；因此本轮准入模型过程数为 0。

## WP2 CE/RR/组合变体截断因果消融

对已构建的 CE-only、RR-only 与 combined 三个研究变体分别执行与 R4.7 完全相同的 72 次截断回放（24 条件 × C10/E15/E20；combined 复用 R4.7 候选回放，过程值一致）。全部 72×3 次数值接受。与冻结基线（节点通过 2/12、离网格两策略各 0/6）对比：

| 变体 | 节点策略通过 | C10→E15 最大可见/近红外 | C10→E15 最大份额变化 (pp) | E15→E20 最大可见/近红外 | E15→E20 最大份额变化 (pp) |
| --- | ---: | ---: | ---: | ---: | ---: |
| CE-only | 0/12 | 44.66% | 13.13 | 18.22% | 5.85 |
| RR-only | 3/12 | 39.44% | 10.54 | 20.57% | 5.36 |
| combined | 0/12 | 47.24% | 13.21 | 18.85% | 5.95 |

结论：高态截断恶化由 **CE 校准单独引入**（节点通过由 2/12 降至 0/12，C10→E15 可见变化 44.66%、主非弱线最大 40.43%）；RR-only 与冻结基线接近（节点 3/12），不是截断恶化的原因；combined 相对 CE-only 的增量很小（47.24% vs 44.66%），为两者交互。两段中 C10→E15（n=11–15 高态）仍为绝对主导，E15→E20 变化在 CE/RR/组合中相近（18–21%）。截断判据、冻结模型与默认模型均未修改。

## WP3 L046/L047 速率映射入独立候选与六工况收敛

把扩展混合基组中性 Ar I 4p 能级（FAC 索引 17–25、36）按 2J/宇称分组、组内按能量序映射到冻结模型 `ArI:T06–T15`（17→T06、18→T07、19→T08、20→T09、21→T10、22→T12、23→T11、24→T13、25→T14、36→T15；任一 2J 组数量不一致即中止）。在 R4.7 候选基础上新增 36 条过程（12 CI、12 TBR、12 RR），得到独立候选 `crv13_mcelroy45_r49_ar1_ar2_local_candidate`：

- 能级 585、过程 263,005（父 262,969 + 36）、跃迁 87,519；来源 `r49-fac-1.1.5-ar1-ar2-mixed-expanded`；`research_only=true`、`production_admission=false`。
- 候选 `dataset.json` SHA-256 `a6cacd00e1dce6400b53460834c2867f7604c48c1d5b9469616818b9281c473a`，`manifest.json` `426615383404917852ac7e19722445d7c9713efe7eea093253f3b2e5027dd080`。
- 六工况 × 3 模型（冻结、R4.7 候选、R4.9 候选）共 18 次求解全部通过数值接受。R4.9 候选相对 R4.7 候选的 811.75 nm、750.59 nm、可见/近红外带与价态份额变化均 < 1×10⁻⁸（最大 811.75 nm 相对变化 4.6×10⁻⁹）；相对冻结模型仍为 811.75 nm −64.80%、750.59 nm −44.24%、可见带 −54.73%、近红外带 −63.04%、Ar II 份额 3.199 pp。
- 高 Te 敏感性（Te = 3.0/1×10¹⁸、4.5/1×10¹⁸、4.5/1×10¹⁹ m⁻³，父模型 vs 候选）：最大布居相对变化 3.69×10⁻⁷、3.21×10⁻⁶、7.40×10⁻⁶；811.75 nm 相对变化 −1.56×10⁻⁷、−3.21×10⁻⁶、−7.40×10⁻⁶；价态份额变化 < 1×10⁻⁸ pp。过程在求解中有效但影响可忽略，当前 Te ≤ 4.5 eV 的 CI/TBR/RR 速率不足以改变 CR 解。
- 共享 API 与归档边界复核：沿用 `r48_candidate_workflow_check`（新增 `--model-id`/`--parent-model-id` 参数），两工况输出 87,519 条谱线，状态 `VARIANT_OR_MODEL_HAS_NO_DOMAIN_EVIDENCE`；归档服务仍以未注册模型 ID 拒绝。未修改注册表或前端架构。

## WP4 Ar I 高态 CE 分层校准诊断

以 R4.7 CE 校准为基准，按 AKD82 高态组态组（3d1、4d1、4f1、5d1、5f1、5p1、5s1、6d1）分别只对单一组施加 CE 校准（基态激发与详细平衡去激发），在 (1.0 eV, 1×10¹⁶ m⁻³)、(1.0 eV, 1×10¹⁸ m⁻³)、(1.5 eV, 1×10¹⁷ m⁻³) 三个工况评估 811.75/750.59 nm 与 ADF15 比值（10 模型 × 3 工况 = 30 次求解全部接受）：

| 组 | 811.75 nm 相对冻结变化 | 750.59 nm 相对冻结变化 | ADF15 比值 811.75（三工况） | ADF15 比值 750.59（三工况） |
| --- | --- | --- | --- | --- |
| 冻结 | 0 | 0 | 16.77 / 15.10 / 12.22 | 1.17 / 1.22 / 0.84 |
| 3d1 | −42.9% / −39.3% / −29.7% | −24.3% / −26.1% / −16.2% | 9.58 / 9.13 / 8.52 | 0.88 / 0.90 / 0.70 |
| 5s1 | −8.4% / −6.0% / −5.4% | −6.1% / −5.0% / −3.4% | 15.36 / 14.18 / 11.54 | 1.10 / 1.16 / 0.81 |
| 4d1 | −6.6% / −7.3% / −4.6% | −7.4% / −4.6% / −2.9% | 15.67 / 13.93 / 11.31 | 1.08 / 1.16 / 0.80 |
| 5p1 | −3.8% / −7.1% / −3.4% | −2.9% / −6.1% / −1.9% | 16.13 / 13.97 / 11.70 | 1.13 / 1.14 / 0.82 |
| 5d1 | −1.5% / −1.6% / +0.5% | −0.2% / −1.0% / +1.6% | 16.52 / 14.83 / 12.03 | 1.16 / 1.21 / 0.84 |
| 6d1 | −0.8% / −1.2% / +1.3% | −1.0% / −0.8% / +1.6% | 16.63 / 14.90 / 12.07 | 1.16 / 1.21 / 0.84 |
| 4f1 | −0.3% / −0.2% / −0.1% | −0.1% / −0.1% / 0.0% | 16.73 / 15.08 / 12.19 | 1.17 / 1.22 / 0.84 |
| 5f1 | −0.2% / −0.1% / 0.0% | 0.0% / 0.0% / +0.1% | 16.75 / 15.09 / 12.20 | 1.17 / 1.22 / 0.84 |
| 全部组 | −64.5% / −63.7% / −45.3% | −42.1% / −44.4% / −23.1% | 5.95 / 5.38 / 6.05 | 0.68 / 0.67 / 0.59 |

- **3d1 组是绝对主导**：单独校准即贡献全部校准对 811.75 nm 变化的约 2/3（−42.9% / −64.5%）、对 750.59 nm 变化的约 1/2 以上（−24.3% / −42.1%）；5s1、4d1、5p1 为次要贡献，4f1、5f1、6d1、5d1 可忽略。
- **统一降低 3d 激发不能同时改善两条谱线**：3d1 单组校准把 750.59 nm 从冻结的 1.17/1.22/0.84 压到 0.88/0.90/0.70（1.5 eV 工况由 0.84 进一步过冲到 0.70），同时 811.75 nm 仍为 8.5–9.6 倍 ADF15。两条谱线对 3d1 校准同向响应，需转向过程分辨的校准（3d→4p 级联分支与 750.59 nm 上能级通道），而非组级缩放。
- 价态影响：1.0 eV/1×10¹⁸ m⁻³ 下 Ar II 份额冻结 3.17%，3d1 单组降至 2.78%，全部组 1.42%；1.5 eV/1×10¹⁷ m⁻³ 下冻结 49.24%，3d1 48.81%，全部组 43.86%。

## R4.9 阶段状态与待办

已完成：R4.8.1 审查整改收口（R1–R6）、L046/L047 扩展基组身份消歧与 CI/TBR/RR 研究证据、CE/RR/组合截断因果消融、L046/L047 速率入独立候选与六工况收敛、Ar I 高态 CE 分层诊断、候选共享 API/归档边界复核。

尚未完成（后续 R4.9 迭代）：过程分辨的 Ar I 激发网络校准（同时约束 811.75/750.59 nm，当前 3d1 组级校准已证明不可行）；L017 身份消解；n=11–15 高态回流与辐射级联通道定位；候选模型注册表准入、前端选择、归档与复算贯通（当前受冻结注册表门禁约束）；独立只读复审与全量测试。

## 复现入口

```powershell
$env:PYTHONPATH = ""
.venv\Scripts\python.exe -m scripts.r49_mixed_charge_identity --ci-root outputs/r4-9/fac-expanded-ci --rr-root outputs/r4-9/fac-expanded-rr --tr-root outputs/r4-9/fac-expanded-tr --out outputs/r4-9/mixed-charge-identity.json
.venv\Scripts\python.exe -m scripts.r49_truncation_ablation --top25-dataset outputs/r4-5/r44-extension-review/crv13_mcelroy45_r44_top25_internal_extension_control/dataset.json --combined-dataset outputs/r4-7/candidate/crv13_mcelroy45_r47_kinetics_local_candidate/dataset.json --variant-root outputs/r4-9/variants --replay-root outputs/r4-9/truncation --combined-replay outputs/r4-7/truncation-replay-candidate.json --out outputs/r4-9/truncation-ablation.json
.venv\Scripts\python.exe -m scripts.r49_candidate_assembly --asset-root outputs/r4-ar-cr-assets-f534d87 --parent-dataset outputs/r4-7/candidate/crv13_mcelroy45_r47_kinetics_local_candidate/dataset.json --identity-evidence outputs/r4-9/mixed-charge-identity.json --mixed-levels outputs/r4-9/fac-expanded-ci/mixed.lev --candidate-root outputs/r4-9/candidate --out outputs/r4-9/candidate-convergence.json
.venv\Scripts\python.exe -m scripts.r49_ar1_ce_layering --asset-root outputs/r4-ar-cr-assets-f534d87 --out outputs/r4-9/ce-layering.json
.venv\Scripts\python.exe -m scripts.r48_candidate_workflow_check --candidate-dataset outputs/r4-9/candidate/crv13_mcelroy45_r49_ar1_ar2_local_candidate/dataset.json --model-id crv13_mcelroy45_r49_ar1_ar2_local_candidate --parent-model-id crv13_mcelroy45_r44_top25_internal_extension_control --archive-root outputs/r4-9/archive --out outputs/r4-9/candidate-workflow.json
```

本地 `outputs/r4-9/` 共 38 个文件、995,127,175 字节。关键证据 SHA-256：`mixed-charge-identity.json` `844358f6ebde8b1d09c1243d4026d9af0c8d3617c63ee88810f6daa84fa4670d`；`truncation-ablation.json` `321186cd361026d7fcbdbc00227232a1c6010c8577f18111a003a670e5e5149c`；`candidate-convergence.json` `a594b0025d511da90cf3571962729de999d42099bdc3f7c9ef7ad703582f4bd0`；`ce-layering.json` `1e6d726669fddab0bc2a75feeadf95ae04b34d5f3096294cabf786d769c47642`；`candidate-workflow.json` `18f3ee01c5e89cd63dcc4ff308f406f6a8bbaa18f23b8d6be717fdadbeec0ab2`；CE-only 回放 `8777e0ca28df018131d9887265dde24e913dfbc106d3d3d4c8a24d994864f377`；RR-only 回放 `973acb36ba0a3d8088f1c43936214a5278681dcc84d11d5bdc72fee5c6af877c`。扩展 FAC 原始：`mixed.lev` `2a5b08dd12fb3973a27caad41ab8e4f98ddfbf4f004a285bfd31c7ae1c916fb2`、`mixed.mix` `48f3d56e02b02cb35933c69bf0afb4008158e4a04d998f26bdbbc87e57d4a97a`、`mixed.cir` `88e5e67c7374d34886130a6356465eefa3a332cb26c46a135a14abfa789965fe`、`mixed.tr` `0faedc133357051642c1ab131a6b8d39ad5c04b8d4f75e6efd7154fde244376d`、RR 三分段 `4cdcce91…`、`8512d50c…`、`f995f66e…`。
