# Ar 核心原子数据人工复核证据清单

日期：2026-12-22。机读清单：`reports/ar-application-readiness-20261222/atomic-data-review-checklist.json`。本清单用于**供负责人人工科学复核**，不自动将任何数据升级为已批准。

## 1. 总体审查状态

| 复核维度 | 状态 | 说明 |
|---|---|---|
| 数据完整性核验 | `verified_by_sha256_and_manifest_schema` | 8 个必需来源/14 个原始与辅助文件 SHA-256 与清单结构通过；M2 loader 12 个来源绑定通过 |
| 单位与数值核验 | `pending_human_review` | 能量 eV、截面 m^2、波长 nm/m、A 系数 s^-1 等显式单位已记录，数值科学复核待人工完成 |
| 能级与过程映射 | `machine_mapping_pending_human_review` | 15 态网络、29 条 CR 谱线、Puech 14 条基态激发与 NGFSRDW 34 条逐级 + 6 条 4s 混合为机器映射，待人工核对 |
| 科学适用域 | `pending_human_review` | 阈值外推、阈值间隔、EEDF/Maxwellian 适用域、截断与复合缺失边界待人工确认 |
| 人工科学审批 | `not_granted` | 尚无人工科学批准记录 |

`human_review_granted=false` 保持；不得将机器完整性检查或机器映射冒充人工科学审批。

## 2. 15 态网络与 29 条 CR 谱线

- 网络：15 态（`ar-i-ground` 模型基态 + 14 个 M2 候选原子快照能级）；能级 ID、显示名、能量、简并度与来源已在 JSON 的 `fifteen_state_network.states`。
- 29 条 CR 谱线：来自 `candidate-atomic.yaml`，均列出跃迁 ID、上下能级、波长（空气坐标）、Einstein A、概率/谱线参考与源快照身份；映射状态为 `machine_matched_to_15_state_network_pending_human_review`。
- 复核关注：能级简化（15 态截断）、基态与 4s/4p 映射、跃迁 A 系数单位与来源、光学薄与逃逸因子假设。

## 3. 核心 Ar II 谱线

- 从 NIST ASD 5.12 Ar II 全真空快照中按 AR-02 独立给定上态布居条件（1.8 eV，上态柱密度 5e13 m^-2）计算并选取强度前 20 条核心线；清单含跃迁 ID、波长、介质、上下能级、Einstein A、权威逐线积分强度、0.1 nm 内混合状态与源快照。
- 复核关注：Ar II 独立布居仅作为给定上态假设，不代表自洽电离平衡；波长介质/观测波长与理论波长、A 系数及混合峰处理均需人工确认。

## 4. Puech 与 NGFSRDW 有效过程

- **Puech 基态激发**：14 条映射过程（`puech_ground_excitation.processes`），列出 process_id、靶态、阈值 eV、映射原子能级、能量/截面点数、过程组；来源清单 `lxcat_puech_ar_complete_20260911.yaml`，原始摘要已核验，权限为禁止再分发/商业使用，审查状态 `downloaded_parsed_mapping_pending_human_review`。
- **NGFSRDW stage157 逐级激发**：34 条映射过程（原始 4 个文件，manifest 选择过程 39 条中满足阈值间隔/映射筛选后 34 条），列出来源/目标能级、1s/2p 标签、原子能隙、阈值差与支持标志；`review_status=unreviewed`、`human_review_granted=false`、`threshold_model_physically_validated=false`。
- **NGFSRDW stage158 4s 精细混合**：6 条映射过程（3 个原始文件），同样保持 `unreviewed` 与未人工批准状态。
- 复核关注：截面单位 m^2、阈值定义与原子能隙差、阈值以下外推策略 `zero_onset`、重复过程保留策略、适用 EEDF/Te 范围与物理拟合外推边界。

## 5. 数据完整性与人工审批分离

- 已完成的仅是 SHA-256/清单格式/来源绑定/机器映射与一致性清点；
- 待负责人复核并在清单中签署：单位与数值、能级/过程映射、科学适用域、核心 Ar II 及 CR 谱线的物理适用性；
- 机器 JSON 另含 `signoff_template`（复核人、日期、单位/数值、映射、适用域结论与签核意见），由负责人人工填写；在人工批准前，全部结果继续标注模拟假设 / E2，不宣称 E4–E6，不解除层 D、`m2_eedf`、`EXP-AR-v1.0.0` 阻塞。
