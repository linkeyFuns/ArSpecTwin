# R4.9 最小可信 Ar I/Ar II CR 闭环（阶段一）

基线为 R4.8.1 整改提交 `7ac660b`（PR #91 当前固定提交；R4.9 分支以同一内容修复提交 `bca68f9` 承接）。本轮为 R4.9 阶段一：完成 R4.8.1 审查整改收口、L046/L047 能级消歧与跨价态速率计算，以及 CE/RR/组合变体的截断因果消融。全部新速率与变体仍为 `research_only`、`production_admission=false`；冻结 `McElroy45`、默认 `crv12_306state`、资产与既有门禁不变；本地产物位于 `outputs/r4-9/`。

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

## R4.9 阶段状态与待办

已完成：R4.8.1 审查整改收口（R1–R6）、L046/L047 扩展基组身份消歧与 CI/TBR/RR 研究证据、CE/RR/组合截断因果消融。

尚未完成（后续 R4.9 迭代）：Ar I 激发网络分层校准（同时约束 811.75/750.59 nm）；将扩展基组 L046/L047 的 Ar I↔Ar II CI/TBR/RR 映射进独立候选并评估；L017 身份消解；候选模型前端选择、归档与复算贯通（当前受冻结注册表门禁约束）；独立只读复审与全量测试。

## 复现入口

```powershell
$env:PYTHONPATH = ""
.venv\Scripts\python.exe -m scripts.r49_mixed_charge_identity --ci-root outputs/r4-9/fac-expanded-ci --rr-root outputs/r4-9/fac-expanded-rr --tr-root outputs/r4-9/fac-expanded-tr --out outputs/r4-9/mixed-charge-identity.json
.venv\Scripts\python.exe -m scripts.r49_truncation_ablation --top25-dataset outputs/r4-5/r44-extension-review/crv13_mcelroy45_r44_top25_internal_extension_control/dataset.json --combined-dataset outputs/r4-7/candidate/crv13_mcelroy45_r47_kinetics_local_candidate/dataset.json --variant-root outputs/r4-9/variants --replay-root outputs/r4-9/truncation --combined-replay outputs/r4-7/truncation-replay-candidate.json --out outputs/r4-9/truncation-ablation.json
```

本地 `outputs/r4-9/` 共 33 个文件、665,202,703 字节。关键证据 SHA-256：`mixed-charge-identity.json` `844358f6ebde8b1d09c1243d4026d9af0c8d3617c63ee88810f6daa84fa4670d`；`truncation-ablation.json` `321186cd361026d7fcbdbc00227232a1c6010c8577f18111a003a670e5e5149c`；CE-only 回放 `8777e0ca28df018131d9887265dde24e913dfbc106d3d3d4c8a24d994864f377`；RR-only 回放 `973acb36ba0a3d8088f1c43936214a5278681dcc84d11d5bdc72fee5c6af877c`。扩展 FAC 原始：`mixed.lev` `2a5b08dd12fb3973a27caad41ab8e4f98ddfbf4f004a285bfd31c7ae1c916fb2`、`mixed.mix` `48f3d56e02b02cb35933c69bf0afb4008158e4a04d998f26bdbbc87e57d4a97a`、`mixed.cir` `88e5e67c7374d34886130a6356465eefa3a332cb26c46a135a14abfa789965fe`、`mixed.tr` `0faedc133357051642c1ab131a6b8d39ad5c04b8d4f75e6efd7154fde244376d`、RR 三分段 `4cdcce91…`、`8512d50c…`、`f995f66e…`。
