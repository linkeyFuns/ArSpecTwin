# P1：Ar I LXCat（Puech / NGFSRDW v0.2.0）数据审查、候选速率与影响评估报告

日期：2026-12-23。分支：`codex/ar-cr-standard-data-audit`（起始 `main@5ee3493`，P0 映射提交 `68cfe83`）。状态：**P1 本地数据审查与候选速率评估完成；负责人已确认 P0 的 8 态映射与三条可见线配对并批准进入 P1。本报告 §1–§8 记录审查阶段（当时未改生产模型）；随后负责人批准采用 `zero_onset` 主政策、`keep_first` 重复行选择，已将 P1 候选接入新混合预设 `atm01_ar_coupled_23state_lxcat_p1`（旧 `atm01_ar_coupled_23state` / 2.0.0 基线保持不变），见 §9 与 [P1 独立审查交接](P1_INDEPENDENT_REVIEW_HANDOFF.zh.md)。除新预设外，未修改旧生产模型/默认值/门禁/冻结契约；未下载/导入新受限原始数据；全部结果仍为 E3 合成/理论混合反事实。**

## 1. 结论摘要

1. 本地 Puech 与 NGFSRDW v0.2.0 原始导出及清单摘要全部核验通过，权限与审查状态保持原样：Puech `redistribution_allowed=false`、`commercial_use_allowed=false`、`downloaded_parsed_mapping_pending_human_review`；NGFSRDW `redistribution_allowed=false`、`commercial_use_allowed=false`、`review_status=unreviewed`、`human_review_granted=false`、`threshold_model_physically_validated=false`。原始截面未复制到报告或输出，只保存派生速率。
2. 通道覆盖（与当前对齐 23 态模型的 Ar I 54 对拓扑逐对核对一致）：
   - Puech 42 过程（1 弹性、40 激发、1 电离）中，14 条基态→4s/4p 唯一映射（4 条 4s + 10 条 4p），26 条激发属于 15 态之外；阈值与 NIST 能隙最大绝对差 0.001144 eV。
   - NGFSRDW 逐级导出 39 条映射、34 条可用（与对齐模型 34 对逐级完全相同）、5 条缺阈值起始区间；40 对物理库存另有 1 对 `1s3→2p9` 未在导出中列出，共 6 对缺口。缺失项不置零、不纳入候选速率。
   - NGFSRDW 4s 混合 6 对全覆盖，与对齐模型 6 对混合完全相同；`1s3→1s2` 在 5 eV 有重复能量冲突（先出现 6.340000×10⁻²⁰ m²，后出现 6.344250×10⁻²⁰ m²），主候选显式使用 `keep_first`，`keep_last` 敏感性在适用温度网格上最大速率相对差 2.51×10⁻⁵。
   - 因此当前对齐 23 态 Ar I 子网的 108 条激发/退激发过程（54 对）均有本地 LXCat 来源候选；但物理上的 6 条逐级缺口、Ar I 4s/4p 逐态电离、4s/4p→基态电子淬灭、4p 态间混合与全部 Ar II 速率仍未闭合。
3. 候选速率相对当前参数化合成速率的差异很大（同一温度，激发速率比 = 候选/基线）：
   - 基态→4s（4 对）：Te = 2 eV 比 0.141–1.188（中位 0.542），1.0–4.5 eV 范围 0.063–1.403；
   - 基态→4p（10 对）：Te = 2 eV 比 0.102–0.395（中位 0.180），1.0–4.5 eV 范围 0.058–0.467；
   - 4s→4p 逐级（34 对）：Te = 2 eV 比 0.541–362.5（中位 34.4），1.0–4.5 eV 范围 0.165–1802；
   - 4s 混合（6 对）：Te = 2 eV 比 2.58–1126（中位 247.9），1.0–4.5 eV 范围 1.51–6573。
   当前合成公式不是一个“接近公开截面的中性近似”，不能把旧合成速率结果当作已获标准数据支持。
4. 电离审查：Puech 唯一电离过程 `lxcat-cb3f2db771db9778`（`Ar -> +ionized Ar`，58 点、15–200 eV、阈值 15.8 eV，与 NIST 15.7596119 eV 差 0.0403881 eV）只能给出基态总电离，不能确定 Ar II `g1/g2` 末态分配。Te = 2 eV 时 Puech 基态总电离率约 9.30×10⁻¹⁸ m³/s，约为当前对齐模型合成基态两分支和的 84.4 倍（1–4.5 eV 约 75.6–100.0 倍）；该对比仅说明量级差异，因阈值/末态分配不同不能直接替换。
5. 内存 23 态反事实：用 Puech/NGFSRDW 候选速率替换全部 108 条 Ar I 激发/退激发过程（保持电离/TBR/RR/DR 与 Ar II 合成部分不变），在 Te = 2 eV、ne = 1×10¹⁷ m⁻³、总氩 1×10¹⁸ m⁻³ 下：
   - Ar I/Ar II 分数由 0.93018/0.06982 变为 0.96200/0.03800（Ar II 下降因 4s 布居与逐级电离显著降低；合成电离未替换，故不是真实电荷平衡预测）；
   - Ar I 4s/4p 激发态布居普遍下降：4s1 约 0.51%、4s3 约 0.13%、4p 各态约 7.3%–34.5% 的基线布居；
   - 31 条 Ar I 辐射线积分辐亮度均下降，候选/基线为 0.0732–0.5599（中位 0.1548）；
   - NGFSRDW `clipped_table` 与 `zero_onset` 两阈值处理在参考稳态下最大逐线辐亮度相对差 12.75%（中位约 0.74%），说明阈值处理不是可忽略的数值细节，也不是物理误差界。
6. P1 可作为**候选速率包和审查报告**进入下一阶段，但不能自动提升为生产模型：需负责人批准候选采用范围、阈值政策、缺失通道与电离末态分解决策，并完成独立科学审查；当前生产模型、层 D `BLOCKED` 与 E3 边界保持不变。

## 2. 来源核验与权限

| 来源 | 清单/原始摘要 | 校验结果 | 权限与审查状态 |
|---|---|---|---|
| LXCat Puech Ar | 清单 `data/manifests/lxcat_puech_ar_complete_20260911.yaml`（SHA-256 `ce6dca1483eba0f51e213d5a580731c2eca71c1bd05f568d9171088e5e11a38b`）；原始 `data/raw/lxcat_puech_ar_complete_20260911.txt`（SHA-256 `8d46eb21c505edba1c30010cd5bfe99f8d456b94f589d57d59effd9b38bec918`） | 通过；42 过程 = 弹性 1 + 激发 40 + 电离 1；14 条基态激发映射 | `redistribution_allowed=false`、`commercial_use_allowed=false`；`downloaded_parsed_mapping_pending_human_review` |
| LXCat NGFSRDW 逐级 v0.2.0 | 清单 `data/manifests/ar_i_ngfsrdw_stage157_v0.2.0.yaml`（SHA-256 `219531b671f43f5516e3be667ae9aee44e5faf12755ab7c4f189564b545ec803`）；4 个原始导出（1s5/1s4/1s2/1s3） | 4 文件摘要与过程数（10/10/10/9）通过；映射 39 条、支持 34 条 | `redistribution_allowed=false`、`commercial_use_allowed=false`、`human_review_granted=false`、`review_status=unreviewed`、`threshold_model_physically_validated=false` |
| LXCat NGFSRDW 4s 混合 v0.2.0 | 清单 `data/manifests/ar_i_4s_mixing_stage158_v0.2.0.yaml`（SHA-256 `e7025756916f42ab75fa63e21f46e21b5dd7af01be5cfe023547d3d9f06eb792`）；3 个原始导出（1s5/1s4/1s3） | 摘要与过程数通过；6 对全部映射；`1s3` 文件 5 eV 相邻重复能量冲突已显式记录 | 同上；`duplicate_conflict_policy: explicit_keep_first_and_keep_last_sensitivity_not_source_correction` |
| 对齐 Ar I 14 能级/29 线原子快照 | `reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml`（SHA-256 `400078420c45cef350b066ca340eeb84330c92e5f61f14c548530404fc52b2b1`） | M2 公共源仓库加载指纹绑定；14 个 4s/4p 能级与对齐 23 态模型逐态匹配 | 本地只读；未写入新原始数据 |

原始 LXCat 截面的再分发/商业限制继续有效；本报告只汇总派生结果，不在文档或公开仓库复制原始截面序列。

## 3. 通道覆盖与映射

覆盖总表见 `ar_i_coverage.csv`（60 行：14 基态 + 40 逐级 + 6 混合）。

| 组 | 对齐模型库存 | 已覆盖 | 来源与状态 |
|---|---:|---:|---|
| 基态→4s | 4 对 | 4 对 | Puech，14 条中 4 条，`puech_table` |
| 基态→4p | 10 对 | 10 对 | Puech，14 条中 10 条，`puech_table` |
| 4s→4p 逐级 | 40 对（对齐模型拓扑含 34 对） | 34 对 | NGFSRDW，支持阈值起始区间；与对齐模型 34 对完全一致 |
| 4s 混合 | 6 对 | 6 对 | NGFSRDW，6 对全支持；与对齐模型 6 对完全一致 |
| 合计 | 60 对（对齐拓扑 54 对） | 54 对 | 108 条激发/退激发过程可替换为候选 |

### 3.1 六对未覆盖的逐级通道（显式缺口，不置零）

| 对齐态对 | Paschen 标签 | 状态 | 来源标称阈值 / eV | 首点 / eV | 说明 |
|---|---|---|---:|---:|---|
| `ArI:4s2→ArI:4p6` | `1s4→2p5` | 缺阈值起始区间 | 1.649 | 1.650 | 首点高于阈值，不积分、不外推 |
| `ArI:4s2→ArI:4p7` | `1s4→2p4` | 缺阈值起始区间 | 1.659 | 1.660 | 同上 |
| `ArI:4s3→ArI:4p2` | `1s3→2p9` | 导出未列出 | — | — | 不断言物理截面为零 |
| `ArI:4s3→ArI:4p5` | `1s3→2p6` | 缺阈值起始区间 | 1.449 | 1.450 | 不积分 |
| `ArI:4s3→ArI:4p7` | `1s3→2p4` | 缺阈值起始区间 | 1.559 | 1.560 | 不积分 |
| `ArI:4s4→ArI:4p1` | `1s2→2p10` | 缺阈值起始区间 | 1.079 | 1.100 | 不积分 |

对齐模型当前只包含 34 对受支持逐级通道，因此这 6 对未进入 P1 候选替换；但它们属于物理 40 对库存的明确缺口，未来扩展拓扑或做精度评估时必须显式处理（不得按 34/40=85% 解释为准确度）。

### 3.2 其他未闭合过程

- Ar I 4s/4p → Ar II 的逐态电离：本地 Puech 仅有基态总电离；无 4s/4p 逐态初态或 `g1/g2` 末态分支。
- 4s/4p → 基态的电子碰撞淬灭：本地导出未提供；当前对齐模型仍依赖合成 4s/4p 激发与假设共振逃逸衰减。
- 4p 态间混合、更高激发态、壁面/重粒子损失、Ar II 全部碰撞与复合速率不在 P1 范围，继续保持缺口；RR/DR/TBR 仍按 V010F2 审计结论阻塞或待接。

## 4. 阈值、单位与解析审查

- 所有截面表经现有解析器验证为 `Energy (eV) | Cross section (m2)`、有限非负、能量严格递增；没有平移原表能量轴。
- Puech 14 条基态激发：标称阈值相对 NIST 能隙均偏低，最大绝对差 0.001144 eV（`ArI:4p4`，13.152 vs 13.15314387 eV）；接受表在阈值以下零截面、正阈值处按既有激发平均接口处理，无外推。
- NGFSRDW 逐级 39 条：标称阈值与 NIST 能隙最大绝对差 0.000497 eV；4s 混合 6 条最大绝对差 0.000522 eV。支持项采用两种显式阈值处理：`zero_onset`（主）与 `clipped_table`（敏感性）；二者都不是物理误差界。
- 4s 混合 `1s3→1s2` 5 eV 重复点：`keep_first` 6.340000×10⁻²⁰ m²、`keep_last` 6.344250×10⁻²⁰ m²；全温度/两政策最大相对速率差 2.51×10⁻⁵，沿用清单“显式保留两种行选择、非源修正”的政策。
- Puech 电离：过程 `lxcat-cb3f2db771db9778`，58 点能量 15–200 eV，声明阈值 15.8 eV；NIST 基态电离能 15.7596119 eV，差 0.0403881 eV。保留两套阈值政策的结果，不移轴、不推断复合逆过程、不拆分 Ar II 末态。

## 5. 候选速率与旧合成速率对比

在项目对齐模型 `_TE_GRID`（0.5–6.0 eV，步长 0.25 eV）计算全部候选速率；适用域 1.0–4.5 eV。详细表：`ar_i_candidate_rates.csv`、`ar_i_rate_comparison.csv`。

| 组 | 配对数 | Te = 2 eV 候选/旧合成最小–中位–最大 | 1.0–4.5 eV 范围（最小–最大） | 说明 |
|---|---:|---|---|---|
| 基态→4s | 4 | 0.141 – 0.542 – 1.188 | 0.063 – 1.403 | Puech；旧合成 k0 公式与截面平均量级接近但有通道差异 |
| 基态→4p | 10 | 0.102 – 0.180 – 0.395 | 0.058 – 0.467 | Puech；旧合成普遍高估约 2.5–10 倍 |
| 4s→4p 逐级 | 34 | 0.541 – 34.4 – 362.5 | 0.165 – 1802 | NGFSRDW zero_onset；旧合成中位低估约 34 倍 |
| 4s 混合 | 6 | 2.58 – 247.9 – 1126 | 1.51 – 6573 | NGFSRDW zero_onset；旧合成中位低估约 248 倍 |

Puech 基态总电离与当前对齐模型合成基态分支和（`g→g1 + g→g2`）的对照（`ar_i_ionization_comparison.csv`）：

| Te / eV | Puech zero_onset k / (m³ s⁻¹) | 对齐模型合成基态电离和 / (m³ s⁻¹) | Puech / 合成 |
|---:|---:|---:|---:|
| 1.0 | 2.1644×10⁻²¹ | 2.8631×10⁻²³ | 75.60 |
| 2.0 | 9.2991×10⁻¹⁸ | 1.1012×10⁻¹⁹ | 84.45 |
| 3.0 | 1.7275×10⁻¹⁶ | 1.8833×10⁻¹⁸ | 91.73 |
| 4.5 | 1.3376×10⁻¹⁵ | 1.3376×10⁻¹⁷ | 99.99 |

逆过程由 NIST 能隙与简并度按 `maxwellian_deexcitation_coefficient` 从候选正向速率构造（详细平衡配对）；不构造等离子体电离逆过程。注意：Puech 电离阈值/末态与模型不同，以上比值只用于显示量级与来源差异，不构成可直接替换的结论。

## 6. 23 态候选稳态与谱线反事实

在内存中构建两个候选（`zero_onset` 与 `clipped_table`），仅替换 108 条 Ar I 激发/退激发过程，其余 44 条（电离/TBR/RR/DR、Ar II）保持对齐模型原值；数据 origin 仍为 `synthetic`，未准入。参考条件：Te = 2.0 eV、ne = 1×10¹⁷ m⁻³、总氩 1×10¹⁸ m⁻³、光程 0.05 m。

| 指标 | 基线（旧合成 Ar I 速率） | zero_onset 候选 | clipped_table 候选 |
|---|---:|---:|---:|
| Ar I 分数 | 0.93018436 | 0.96200492 | 0.96203715 |
| Ar II 分数 | 0.06981564 | 0.03799508 | 0.03796285 |
| 相对稳态残差 | 5.15×10⁻²¹ | 1.47×10⁻¹⁸ | 1.81×10⁻²³ |
| 元素守恒相对误差 | 6.4×10⁻¹⁶ | 0 | 1.28×10⁻¹⁶ |

Ar I 激发态布居变化（`ar_i_steady_state_impact.csv`，仅列代表态；全部 23 态见 CSV）：

| 态 | 基线 / m⁻³ | zero_onset 候选 / m⁻³ | 候选/基线 | clipped/zero |
|---|---:|---:|---:|---:|
| `ArI:4s1` | 1.4300×10¹⁵ | 7.3023×10¹² | 0.00511 | 0.7419 |
| `ArI:4s2` | 2.3907×10¹² | 7.0631×10¹¹ | 0.2954 | 1.055 |
| `ArI:4s3` | 4.9436×10¹⁴ | 6.6555×10¹¹ | 0.00135 | 0.8036 |
| `ArI:4s4` | 4.6990×10¹⁰ | 2.6311×10¹⁰ | 0.5599 | 0.9636 |
| `ArI:4p1` | 3.0049×10¹⁰ | 4.6517×10⁹ | 0.1548 | 0.9099 |
| `ArI:4p2` | 1.8270×10¹⁰ | 6.3113×10⁹ | 0.3454 | 0.8725 |
| `ArI:4p3` | 2.1591×10¹⁰ | 3.9395×10⁹ | 0.1825 | 0.9769 |
| `ArI:4p4` | 2.0087×10¹⁰ | 3.1589×10⁹ | 0.1573 | 0.9992 |
| `ArI:4p5` | 1.6704×10¹⁰ | 3.0995×10⁹ | 0.1855 | 0.9320 |
| `ArI:4p6` | 1.5923×10¹⁰ | 2.1847×10⁹ | 0.1372 | 0.9969 |
| `ArI:4p7` | 1.6386×10¹⁰ | 1.6993×10⁹ | 0.1037 | 0.9926 |
| `ArI:4p8` | 1.8154×10¹⁰ | 1.9210×10⁹ | 0.1058 | 0.9870 |
| `ArI:4p9` | 1.7602×10¹⁰ | 1.2892×10⁹ | 0.0732 | 1.001 |
| `ArI:4p10` | 1.2704×10¹⁰ | 2.6106×10⁹ | 0.2055 | 1.008 |

29 条 Ar I 4p→4s 线加 2 条共振有效衰减共 31 条 Ar I 线（`ar_i_line_impact.csv`）：候选/基线辐亮度范围为 0.0732–0.5599（中位 0.1548），即全部下降但各线下降幅度不一致；`clipped_table`/`zero_onset` 线辐亮度比为 0.8725–1.0548（中位 0.9926），最大绝对相对差 12.75%。

**解释边界**：Ar II 分数变化仅来自合成电离通道对已改变的 Ar I 4s 布居的响应，不能当作真实电荷平衡预测；候选未替换 Puech 总电离（因不能分成 Ar II g1/g2），也未处理 6 条逐级缺口、4s/4p 电离与电子淬灭。该反事实说明：即使只把当前对齐模型中的 Ar I 碰撞速率替换为本地 LXCat 候选，激发态布居与谱线辐亮度也会发生数倍至十余倍变化；因此生产采用前必须按完整过程集、电离/复合与阈值政策另行审批，不能保留旧合成结论不变。

## 7. P1 结论与后续建议

1. **可接受为候选数据包**：Puech 14 条基态激发与 NGFSRDW 34 条逐级/6 条混合的去向、单位、阈值、温度网格和候选速率均已可复现；所有通道摘要绑定清单/原文件；数据许可保持非再分发/非商用。
2. **生产替换仍需负责人批准与独立审查**：建议确认是否采用候选速率（范围、`zero_onset` 主政策、`keep_first` 重复行政策）；确认前不改生产模型、不提升层 D。
3. **必须保留/补齐的缺口**：
   - 6 条逐级缺口（5 条缺阈值起始区间、1 条未导出）与 40 对完整库存；
   - Ar I 4s/4p 逐态电离与 Ar II g1/g2 末态分配；
   - 4s/4p→基态电子淬灭、4p 态间混合、壁面/重粒子损失；
   - 全部 Ar II 激发/电离/复合（P2/P3）、RR/TBR 与 Ar III 边界。
4. **后续建议**：在 P1 候选基础上，先由负责人确认 P1 采用范围；随后按 V010F2 路线推进 P2（OPEN-ADAS/NIFS/2024 作者数据的 Ar II 速率），同时评估是否申请/导出 BSR、Biagi、IST-Lisbon 以交叉核对 Ar I 基态/亚稳态通道，并补齐 6 条逐级缺口或明确其影响预算。任何阈值/近似政策由负责人书面批准，不自动外推或填零。

## 8. 复现、产物与检查

运行命令（输出目录须不存在；本地产物不入库）：

```powershell
.\.venv\Scripts\python.exe -m scripts.audit_p1_ar_i_lxcat_rates --output-dir reports/p1-ar-i-lxcat-rates-20261223
```

本地产物（`reports/p1-ar-i-lxcat-rates-20261223/`）：
- `p1_ar_i_lxcat_audit.json`（来源身份、覆盖、速率摘要、稳态反事实、缺口与许可字段）
- `ar_i_coverage.csv`（60 行覆盖与缺口）
- `ar_i_candidate_rates.csv`（54 对 × 温度 × 政策，含详细平衡逆速率）
- `ar_i_rate_comparison.csv`（候选/旧合成逐温度比较）
- `ar_i_ionization_comparison.csv`（Puech 总电离 vs 合成基态分支）
- `ar_i_mixing_duplicate_sensitivity.csv`（重复行 keep_first/keep_last 敏感性）
- `ar_i_steady_state_impact.csv`、`ar_i_line_impact.csv`（参考稳态与 Ar I 线辐亮度）

代码与测试：
- [scripts/audit_p1_ar_i_lxcat_rates.py](../scripts/audit_p1_ar_i_lxcat_rates.py)
- [tests/test_p1_ar_i_lxcat_rates.py](../tests/test_p1_ar_i_lxcat_rates.py)

本轮未修改 `src/`、`backend/`、冻结契约或任何生产清单；`contract_v2.py` blob 仍为 `7a450905fba892d1a7f920458a69256384c46160`。Ruff、定向 pytest 与 `docs/textbook/verify_textbook.py` 结果见任务记录。

## 9. 负责人批准后的生产接入

2026-12-23 负责人确认 P0 的 8 态映射与三条可见线配对并批准 P1；随后批准 P1 候选以 `zero_onset`、`keep_first` 进入生产模型。已按“新建版本、保留旧基线”的原则实现：

- 新增常量 `ATM01_P1_PRESET_ID = "atm01_ar_coupled_23state_lxcat_p1"`、`ATM01_P1_MODEL_VERSION = "atm01-aligned-assumptions/3.0.0"`、`ATM01_P1_EVIDENCE_LABEL`、`P1LxcatSourceUnavailableError`。
- 新增 `build_aligned_atm01_dataset_p1(assumptions=None, *, onset_policy="zero_onset", project_root=None)`；`build_atm01_dataset` 与 `build_atm01_experiment_spec` 新增关键字参数 `ar_i_rate_source`（默认仍 `"synthetic"`，旧行为不变），仅替换 54 对 Ar I 激发/退激发（108 条过程），保留其余 44 条合成过程与 6 条逐级缺口；来源记录为 `restricted`，数据集 `origin="synthetic"` 作为混合/未 external-admitted 标记并附明确 evidence label。
- 后端工作台 `CoupledCRPreset` 与状态能力增加新预设，仅在本机 Puech/NGFSRDW v0.2.0 文件可用时列出；`simulate`/`scan`/`sensitivity` 接受新预设并在缺数据时返回不可用错误；前端 `CoupledCRWorkbench.tsx` 增加对应选项，OpenAPI TS 类型重新生成。
- 本地数据缓存按 `(project_root, onset_policy)` 复用；不复制或提交任何 LXCat 原始/受限派生数据；旧基线数据集身份与默认调用保持不变。
- 独立只读审查交接见 [P1_INDEPENDENT_REVIEW_HANDOFF.zh.md](P1_INDEPENDENT_REVIEW_HANDOFF.zh.md)；P2 许可/注册准备见 [P2_DATA_ACCESS_PREPARATION_20261223.zh.md](P2_DATA_ACCESS_PREPARATION_20261223.zh.md)。独立审查尚未完成，层 D 仍 `BLOCKED`，工作台全局 `production_model_release` 仍 `not_released`、`real_kinetics_data_admitted` 仍 `False`。
