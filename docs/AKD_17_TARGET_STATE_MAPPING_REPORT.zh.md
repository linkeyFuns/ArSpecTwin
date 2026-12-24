# AKD-17 目标态身份、重复态与辐射跃迁身份审计报告

日期：2026-12-24。分支：`codex/ar-cr-full-v1-research`。研究运行：`akd17-a17b2c3d4e5f`。所有结果均为研究级候选（pending human scientific review），`production_admission=false`，不宣称自动映射已批准。

## 1. 目标态集合

| 物种 | 目标态数 | 选择规则 | 说明 |
|---|---:|---|---|
| Ar I | 15 | 现有 15 态 Ar I 研究模型能级与本地 NIST Ar I 唯一态在 1e-4 eV 内一一对应 | NIST term 使用 jK 记法，如 `2[3/2]*`；按原始 NIST 字段记录身份 |
| Ar II | 33 | `ssh42_cs_ic#ar1.dat` 与 NIST Ar II 严格 configuration+LS+parity+J 双边唯一候选，且 NIST 能量 < 21 eV | 来自 ADF04 531 能级/394 唯一身份键；仅选择 unique_both 子集 |
| Ar III | 5 | `ssh42_cs_ic#ar2.dat` 与 NIST Ar III 严格身份双边唯一、基组态 `3s2.3p4`、NIST 能量 < 5 eV | 覆盖 3P2/3P1/3P0/1D2/1S0 基组态边界 |

合计 53 个研究候选目标态。目标态表 `akd17_target_states.csv` 记录 NIST 配置/项/J/能量、来源层级索引、源能量、能量差、映射依据和 `identity_status=research_candidate_pending_human_review`。未使用最近能量自动确认映射；Ar II 低能级中候选能量差最大约 0.76 eV、Ar III 1S0 约 2.24 eV，均保留为候选差异，不静默修正。

## 2. 重复态与辐射跃迁身份处理

- **ADF04 Ar II**：531 能级、394 个唯一身份键、137 行重复身份（单键最多 3 行）；严格双边唯一 108 行（能量差中位 0.638 eV）；其中低于 21 eV 的 33 行进入目标态集合。
- **ADF04 Ar III**：993 能级、609 个唯一身份键、384 行重复身份（单键最多 4 行）；严格双边唯一 54 行；基组态 5 个态进入目标态集合。
- **NIST 选中态辐射跃迁身份**：
  - Ar I：31 个唯一跃迁对/31 个分量；
  - Ar II：122 个唯一跃迁对/122 个分量；
  - Ar III：6 个唯一跃迁对 + 3 个多分量跃迁对，共 12 个分量行（多极/分量重复保留并显式标记 `multi_component_pair`）。
- **ADF04 选中态激发跃迁候选**：Ar II 目标态间 528/528 个完整配对、Ar III 10/10 个完整配对，未发现重复目标跃迁对；记录 ADF/NIST 能隙与真空波长、A 值及碰撞强度列数，仅本地研究候选。

## 3. 输出与边界

- 本地运行目录 `outputs/akd01-akd07/runs/akd17-a17b2c3d4e5f/`：`akd17_target_states.csv`（53 行）、`akd17_nist_selected_transition_identities.csv`、`akd17_adf04_selected_excitation_transition_candidates.csv`、`summary.json`。
- 跟踪索引 `docs/AKD_17_TARGET_STATE_MAPPING.json` 仅包含选择规则、计数、本地文件哈希与限制；ADF04/OPEN-ADAS 派生数值文件不入库、不再分发。
- 本工作包只完成态身份与跃迁身份审计；FAC 自主计算（AKD-18）、电离/复合闭合（AKD-19/20）、完整 CR 求解（AKD-21/22）与独立审查（AKD-23）仍需后续完成。不得把本目标态集合当作已完成 CR 模型或生产准入数据。
