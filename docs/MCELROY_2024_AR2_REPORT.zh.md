# McElroy 2024 Ar II 权威数据接入与受控模型替换报告

日期：2026-12-27。范围：现有 Atomic Data Hub 来源接入、真实 ADF04 ITYP=3 固定列解析、M10 原 45 个 Ar II 态逐态身份审计、45 态单因素统一网络替换与 12 工况/瞬态回归、独立 250 态内部 CR 对照、M9 旧适用域误标核对。研究候选与理论对照，不构成实验验证。

## 0. 结论摘要

| 项目 | 结果 | 说明 |
|---|---|---|
| 来源接入与解析 | PASS | 源文件 SHA-256 `2326a928c4cb42478844e59eafa69d3604003bc48b6b22d55472b086d6791100`；250 态、31,125 唯一对、622,500 个正 Υ、20 温度；固定列解析保留 `-1530` 到 `476` 的有符号 Born/Bethe 极限 |
| 手算与详细平衡 | PASS | 10000 K 基态细结构 2→1：A=0.0527 s^-1、Υ=3.50、ΔE=0.17750 eV、k_exc≈6.145e-14 m³/s、k_deexc≈1.510e-13 m³/s；全部原生跃迁详细平衡最大相对误差 6.580e-16 |
| ColRadPy 交叉验证 | PASS（发现符号缺陷） | ColRadPy 1.1 复现 250 态/20 温度/31,125 对/A/Υ 完全一致；其空白切分丢失 8101 个负极限符号，固定列解析器为权威 |
| 45 态身份映射 | PASS | 45/45 一对一映射；39 个单候选、6 组歧义仅按 NIST/模型能量分辨（次候选偏移 >1.48 eV）；最大 McElroy-模型能量差 9.60e-06 eV；禁止序号匹配 |
| 单因素统一模型结构审计 | PASS | 560 态/260,089 过程；仅替换原 45 态内部 Ar II 激发/退激发：移除 1,962 条旧 `openadas-adf04-ssh42` 过程，加入 1,980 条 McElroy 过程；86,260 条辐射跃迁与 NIST A 优先完全不变 |
| 12 工况固定 2 pp/10% 回归验收 | FAIL（0/12） | 最大价态变化 0.8860 pp；最大可见 NIR 总谱线绝对相对变化 80.62%；12/12 关键谱线比变化超 10%，7/12 可见与主非弱线超限 |
| 独立 250 态内部 CR 对照 | PASS（仅内部对照，不晋升） | 250 态/31,118 碰撞对（跳过 7 对等能）/62,236 内部过程；45→250 激发态总分差 ≤3.98e-5，匹配 45 态布居差 ≤3.98e-5，关键线比变化 ≤4.70%，但可见线总和变化 -11.58% 到 +34.78%，新增 9,493 条可见线；205 新态跨价态连接未计算、未置零、不宣称闭合 |
| 默认模型 | 保持不变 | `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（默认仍为 `crv12_306state`）；新增仅显式可选研究候选 `crv13_mcelroy45_explicit_560`（research_only=true，production_admission=false） |
| M9 旧适用域误标 | 已修复并验证 | `crv13_m9_explicit_560` 标记 `applicability_basis=historical_adjacent_model_update`，匹配返回 `HISTORICAL_MODEL_UPDATE_ONLY`；M10 保持同源截断证据 `same_source_cutoff_and_solver` |

## 1. 输入、授权与来源记录

- 输入：作者授权的 `ar_ii_correct_bp_3.zip` 内 `ar_ii_correct_bp_3.dat`；本地只读保存路径 `data/raw/mcelroy_ar2_2024/ar_ii_correct_bp_3.dat`（不入库，`.gitignore` 忽略 `data/raw/*`）。
- 引用：DOI `10.1016/j.jqsrt.2024.109080`。作者授权声明：Author permits commercial and non-commercial use with mandatory DOI citation.
- 授权日期：`2026-12-27`；日期依据：Recorded from the user-provided author authorization statement in the task input on 2026-12-27; original correspondence date not separately supplied.
- 原始字节：5,772,799 字节，SHA-256 `2326a928c4cb42478844e59eafa69d3604003bc48b6b22d55472b086d6791100`，与任务给定哈希一致。
- 来源记录与清单：[MCELROY_2024_AR2_SOURCE_RECORD.json](./MCELROY_2024_AR2_SOURCE_RECORD.json)、[mcelroy_ar2_2024.yaml](../data/manifests/mcelroy_ar2_2024.yaml)、许可清单 [DATA_LICENSES.md](./provenance/DATA_LICENSES.md) 与 [DATA_LICENSES.en.md](./provenance/DATA_LICENSES.en.md)。

## 2. Atomic Data Hub 来源适配与固定列解析

在现有 Atomic Data Hub 中新增来源适配，不建立平行数据架构：`SourceRegistry` 注册 `mcelroy_ar2_2024_correct_bp_3` 资产（raw_source 层、category=mixed、production_admission=false、pending_verification）；`adapters.py` 分发到 `mcelroy_ar2_adf04_fixed`，输出 250 条源能级和 31,125 条 `CollisionStrengthData`，保留源能级索引、K 温标、Υ、A 值、原始极限字段及有符号 Born/Bethe 极限；`records.py` 增加可选 `born_bethe_limit`；不推断 CR 能级映射、不输出截面记录（`cross_sections=0`，`processes=0`）。

固定列语义：每行首 8 字符为两个 4 字符能级索引（上、下能级），之后为 `2 + 温度数 = 22` 个 8 字符字段：A 值、20 个 Maxwellian Υ、有符号 Born/Bethe 极限。解析器禁止空白切分（例如 ` 2.00+00-1.53+03` 必须按固定 8 字符切开）；Υ 与极限不被当作截面，极限不被误读为第 21 个温度。能量由 cm^-1 转 eV（因子 1.239841984e-4），温度由 K 转 eV（8.617333262145179e-5），简并度 `g=2J+1`。极限符号统计：负 8101、正 22846、零 178；范围 `[-1530, 476]`。

激发/退激发转换（`kinetic_adapters.py`）仅由 Υ 生成 Maxwellian 速率，SI 单位 `m3/s`：`k_exc = 8.629e-6 * Υ/(g_lower*sqrt(T_K)) * exp(-ΔE/Te) * 1e-6`，`k_deexc = 8.629e-6 * Υ/(g_upper*sqrt(T_K)) * 1e-6`；温度网格对 Υ 做原生 20 点线性插值且禁止外推；严格校验详细平衡与简并度，等能/反向能隙对显式跳过并审计。

### 2.1 解析验收与手算

| 验收项 | 实测值 | 期望/判定 |
|---|---|---|
| 能级数 | 250 | 250，PASS |
| 唯一跃迁对数 | 31125 | C(250,2)=31,125，PASS |
| 正 Υ 数 | 622,500 | 622,500，PASS |
| 温度数 | 20 | 20（5000–5,000,000 K） |
| 10000 K 2→1 A | 0.0527 s^-1 | 0.0527，相对误差 0.00e+00 |
| 10000 K 2→1 Υ | 3.5 | 3.50，相对误差 0.00e+00 |
| 2→1 ΔE | 0.1774998451 eV | 0.17750 eV，相对误差 8.73e-07 |
| 10000 K k_exc | 6.1448677055e-14 m³/s | ≈6.145e-14，相对误差 2.15e-05 |
| 10000 K k_deexc | 1.5100750000e-13 m³/s | ≈1.510e-13，相对误差 4.97e-05 |
| 手算详细平衡相对误差 | 1.672e-16 | <1e-12，PASS |
| 全部原生跃迁详细平衡最大相对误差 | 6.580e-16 | <1e-12，PASS |
| 极小 A（0<A≤1e-20） | 6662 | 审计计数（多数为 1e-30 占位）；NIST A 优先保留 |
| 等能/反向能隙对 | 7 | 审计并跳过，不赋值假能隙 |

ColRadPy 1.1 交叉验证：能级数、温度网格、跃迁顺序、A、Υ 与固定列解析最大差均为 0；但它将 8101 个负极限读成正值（其极限范围 0 到 1530，本解析器 -1530 到 476），因此固定列解析器为权威。适配器质量门状态 `pending_verification`、等级 `B_reference_scope`，error 检查全部通过，`production_admission=false`。

## 3. 原 45 个 Ar II 态身份映射与来源 A 对照

映射基于 M10 最新 `crv13_m10_explicit_560` 的原 45 个 Ar II 态，对每个态逐一审计规范化电子组态（去括号）、LS 项（多重度+L）、总宇称、2J、简并度、NIST 能量与模型能量；不采用序号匹配。McElroy 组态括号表示总 LS 项而非独立母项，母项证据保留自 NIST/模型组态并检查兼容。

- 覆盖：45/45 一对一，唯一源索引 45 个；39 个单候选；6 组同 LSJ/组态歧义全部按 NIST/模型能量分辨（次候选能量偏移 >1.48 eV），证据记录在 [映射审计摘要](./MCELROY_2024_AR2_MAPPING_AUDIT_SUMMARY.json)。
- 能量与简并度：McElroy-模型最大绝对能量差 9.60e-06 eV；NIST-模型最大差 0.0 eV（45 态全部精确匹配）；全部 45 态简并度一致。
- 45 态内部覆盖：McElroy 990 对（C(45,2)）；NIST 有 A 跃迁 182 条，全部与 McElroy 重叠（缺失 0 条）；McElroy 独有 808 对。
- 来源 A 对照（仅统计 182 条重叠）：NIST 实验/评估 A 保留优先，182 条全部不写入 McElroy 理论 A。McElroy/NIST 比值范围 1.917e-04 到 772，中位数 1.0274；因子 1.5 内 105 条、2 内 123 条、10 内 164 条，显示理论 A 与实验 A 存在显著源差异。
- 极小 A：源数据共 6662 条 A≤1e-20（6,655 条为 1e-30），映射 45 态对中 97 条；仅作为占位/极小值审计，NIST 实验 A 优先不被覆盖。
- 等能/符号语义：源中 7 对等能或反向能隙对（索引对 [[162, 161], [190, 189], [194, 193], [213, 212], [219, 218], [225, 224], [246, 245]]）在碰撞转换/辐射构建中显式跳过；8,101 个负 Born/Bethe 极限仅按原始字段与符号保存，不参与速率或 A 值构造。

## 4. 原 45 态网络单因素替换与统一模型

固定 M10 `crv13_m10_explicit_560` 的 560 态网络、86,260 条辐射跃迁（NIST 优先）、全部跨价态过程不变，仅将原 45 个 Ar II 态之间的内部激发/退激发来源替换为 McElroy 2024：

- 移除旧内部过程 1962 条（来源 `openadas-adf04-ssh42`，对应 981 对），加入 McElroy 过程 1980 条（990 对 × 激发/退激发），同时补齐原网络缺失的 9 对内部通道；过程总数 260,071 → 260,089；能级数保持 560；辐射跃迁数保持 86,260 且 NIST 优先未改变。
- 统一 560 态研究候选：`crv13_mcelroy45_explicit_560`（role=`explicit_research_candidate`，research_only=true，production_admission=false），模型 SHA-256 `19ad000b716b056a3e6a378cee3394cb5bcbd249d7995cb9134c5a578a3bf477`，本地稳定路径 `outputs/mcelroy_ar2_release/M10E20_mcelroy45_explicit_560_dataset.json`，溯源 CSV `outputs/mcelroy_ar2_release/M10E20_mcelroy45_explicit_560_provenance.csv`；注册表与数据清单已登记，默认仍为 `crv12_306state`。
- 模型在隔离资产根通过 SHA 校验并实际运行 1 个入口示例（fixed_Te2_ne1e+18，LOS 0.05 m）：560 态布居、10 条主可见线、求解残差/非负/粒子数守恒均通过；因尚未绑定模型专属适用域证据，入口返回 `condition_match=NO_EVIDENCE_BOUND`、`applicability_status=VARIANT_OR_MODEL_HAS_NO_DOMAIN_EVIDENCE`，不冒充已验证适用域。转换审计显示 McElroy 源能隙与 M10 模型能隙最大差 1.577e-05 eV，速率与详细平衡采用源能隙，未用模型能隙重归一。

### 4.1 12 工况回归差异（M10 基线 → McElroy 45 态单因素）

| 工况 | 最大价态变化 (pp) | 可见 NIR 总和绝对相对变化 | 主非弱线最大绝对相对变化 | 关键 ArII 线比 480.74/434.93（基线 → 新） | 6 项判据 |
|---|---:|---:|---:|---|---|
| `fixed_Te1_ne1e+16` | 0.0000 pp | 0.01% | 0.00% | 0.7813 → 0.4960 | FAIL（key_line_ratio<=10pct） |
| `fixed_Te1_ne1e+17` | 0.0000 pp | 0.02% | 0.00% | 0.7724 → 0.5511 | FAIL（key_line_ratio<=10pct） |
| `fixed_Te1_ne1e+18` | 0.0000 pp | 0.26% | 0.00% | 0.7471 → 0.5825 | FAIL（key_line_ratio<=10pct） |
| `fixed_Te1.5_ne1e+16` | 0.0020 pp | 4.57% | 0.00% | 0.7037 → 0.4585 | FAIL（key_line_ratio<=10pct） |
| `fixed_Te1.5_ne1e+17` | 0.0043 pp | 12.63% | 75.13% | 0.7045 → 0.5103 | FAIL（visible_NIR_radiance_relative<=10pct, main_nonweak_line<=10pct, key_line_ratio<=10pct） |
| `fixed_Te1.5_ne1e+18` | 0.0056 pp | 55.22% | 88.90% | 0.6938 → 0.5440 | FAIL（visible_NIR_radiance_relative<=10pct, main_nonweak_line<=10pct, key_line_ratio<=10pct） |
| `fixed_Te2_ne1e+16` | 0.6518 pp | 54.96% | 86.92% | 0.6682 → 0.4441 | FAIL（visible_NIR_radiance_relative<=10pct, main_nonweak_line<=10pct, key_line_ratio<=10pct） |
| `fixed_Te2_ne1e+17` | 0.8860 pp | 67.72% | 86.45% | 0.6749 → 0.4952 | FAIL（visible_NIR_radiance_relative<=10pct, main_nonweak_line<=10pct, key_line_ratio<=10pct） |
| `fixed_Te2_ne1e+18` | 0.7247 pp | 80.62% | 87.44% | 0.6717 → 0.5316 | FAIL（visible_NIR_radiance_relative<=10pct, main_nonweak_line<=10pct, key_line_ratio<=10pct） |
| `quasineutral_Te1` | 0.0000 pp | 0.00% | 0.00% | 0.7852 → 0.4785 | FAIL（key_line_ratio<=10pct） |
| `quasineutral_Te1.5` | 0.0058 pp | 51.12% | 87.40% | 0.6956 → 0.5426 | FAIL（visible_NIR_radiance_relative<=10pct, main_nonweak_line<=10pct, key_line_ratio<=10pct） |
| `quasineutral_Te2` | 0.7242 pp | 80.52% | 87.26% | 0.6715 → 0.5319 | FAIL（visible_NIR_radiance_relative<=10pct, main_nonweak_line<=10pct, key_line_ratio<=10pct） |

判据统计：全部 12 工况均完成；固定 `FROZEN_BUDGET` 下 0/12 全部判据通过。失败项计数：关键 ArII 线比变化超 10% 为 12/12；可见 NIR 总和超 10% 为 7/12；主非弱线超 10% 为 7/12；价态分数变化均 ≤2 pp（最大 0.8860 pp），标记级联有效率与净高态有效率变化均通过 12/12。

说明（R2 更正的报告表述）：上表的可见 NIR 总和与主非弱线列为 `abs_relative_change` 的绝对相对变化，旧版本在表头写成无符号“相对变化”容易被误读为正变化；本表已明确标注“绝对相对变化”。带符号相对差、绝对差和物种分解见 [R2 McElroy 证据摘要](./R2_MCELROY_EVIDENCE_SUMMARY.json)。

关键 ArII 谱线：基线与新模型均显示 434.93 nm（`ArII:T27->T08`）与 480.74 nm（`ArII:T24->T08`）显著下降；例如 fixed_Te1_ne1e+16 下 434.93 nm 相对变化 -80.70%、480.74 nm -87.75%；fixed_Te1.5_ne1e+17 下分别为 -75.13% 与 -81.99%；fixed_Te2_ne1e+18 下分别为 -74.62% 与 -79.91%。因此关键线比整体下降约 20.8%–39.1%。低 Te 下可见线绝对量级很小故总和相对变化较小，但谱线比已超限。

### 4.2 瞬态校验（Te=1.5 eV，ne=1e17 m^-3，0–100 s）

| 初态 | Δ 末态 ArI（新−基线） | Δ 末态 ArII（新−基线） | 新模型质量守恒相对误差 | 新模型末态/稳态 ArI 差 |
|---|---:|---:|---:|---:|
| ground | -2.243e-05 | -2.017e-05 | 2.838e-11 | 8.216e-07 |
| metastable_20pct_4s | -2.244e-05 | -2.016e-05 | 3.055e-11 | 8.240e-07 |

两类初态（基态与 20% 4s 亚稳态）均完成独立 BDF 瞬态求解，质量守恒误差 <1e-8，末态趋近稳态，价态分数差约 -2.2e-5（远小于 2 pp）。

## 5. 独立 250 态 Ar II 内部 CR 对照（不晋升统一模型）

为评估 45→250 截断/级联影响，构建固定 Ar II 密度的独立内部 CR 对照：250 个 McElroy 态、31,125 源对中跳过 7 对等能后转换 31,118 对（62,236 条激发/退激发过程）、31,118 条辐射跃迁；NIST A 优先匹配 282 对（307 条 NIST 有 A 行中 25 条端点未匹配，端点最大能量差 0.0191 eV），其余用 McElroy A。同步构建 45 态同构造内部块（45 态/990 对/1,980 过程）作同口径对照，两模型均在 12 工况按 M10 基线 ArII 密度固定 ArII 总密度求解并通过矩阵残差检查。

| 工况 | 激发态总占比差 (250−45) | 匹配 45 态最大布居差 | 关键线比 45 → 250（相对变化） | 可见线总和相对变化 | 全带总和相对变化 |
|---|---:|---:|---|---:|---:|
| `fixed_Te1_ne1e+16` | +2.895e-09 | 7.258e-09 | 0.4881 → 0.4992 (+2.27%) | +9.74% | +1.73% |
| `fixed_Te1_ne1e+17` | -7.541e-09 | 8.307e-09 | 0.5444 → 0.5245 (-3.66%) | -11.58% | +2.84% |
| `fixed_Te1_ne1e+18` | -1.149e-08 | 1.149e-08 | 0.5813 → 0.5852 (+0.67%) | -11.56% | +3.13% |
| `fixed_Te1.5_ne1e+16` | +4.585e-07 | 1.551e-06 | 0.4513 → 0.4655 (+3.16%) | +22.67% | +7.92% |
| `fixed_Te1.5_ne1e+17` | -1.476e-06 | 1.724e-06 | 0.5037 → 0.4869 (-3.34%) | +1.25% | +8.57% |
| `fixed_Te1.5_ne1e+18` | -2.585e-06 | 2.585e-06 | 0.5425 → 0.5436 (+0.22%) | -3.83% | +9.08% |
| `fixed_Te2_ne1e+16` | +2.991e-06 | 2.226e-05 | 0.4369 → 0.4546 (+4.05%) | +34.78% | +14.68% |
| `fixed_Te2_ne1e+17` | -2.202e-05 | 2.423e-05 | 0.4883 → 0.4740 (-2.92%) | +12.99% | +15.14% |
| `fixed_Te2_ne1e+18` | -3.971e-05 | 3.971e-05 | 0.5297 → 0.5288 (-0.16%) | +4.16% | +15.78% |
| `quasineutral_Te1` | +5.191e-09 | 6.907e-09 | 0.4737 → 0.4959 (+4.70%) | +16.80% | +0.75% |
| `quasineutral_Te1.5` | -2.569e-06 | 2.569e-06 | 0.5408 → 0.5396 (-0.24%) | -3.95% | +9.05% |
| `quasineutral_Te2` | -3.981e-05 | 3.981e-05 | 0.5299 → 0.5294 (-0.09%) | +4.12% | +15.79% |

结果：45→250 截断对 45 个已有态的布居影响很小（激发态总分差最大 3.98e-5，匹配 45 态最大布居差 3.98e-5），关键线比变化最大 4.70%；但 250 态新增的 205 个态带来 9,493 条新可见线，使可见线总和变化 -11.58% 到 +34.78%，全带总和增加 +0.75% 到 +15.79%；弱共享可见线相对变化可达数百倍（摘要记录最大 85,253%，属近零弱线）。这些差异说明 250 态对弱线/级联尾部有可观影响，不能忽略，也不能据此宣称统一闭合。

晋升决定：`NOT_PROMOTED_INTERNAL_COMPARISON_ONLY_CROSS_CHARGE_FOR_205_NEW_STATES_UNCLOSED`。250 态引入的 205 个新态没有任何物理计算或有依据闭合近似形式的电离/复合/跨价态连接；本对照仅固定 ArII 密度做内部 CR，不把新增态跨价态速率置零、不构造 560+205 态统一网络、不宣称闭合。The 250-state model is an independent fixed-charge-state Ar II internal CR comparison only. The 205 new Ar II states have no computed or justified ionization/recombination/cross-charge connections; their cross-charge rates are not zero-filled and no unified CR closure is claimed. Only the 45-state single-factor replacement model is a unified 560-state research candidate pending acceptance.

## 6. M9 旧适用域误标修复核对

基础分支已修复并随本分支继承：`crv13_m9_explicit_560` 的 `applicability_basis` 为 `historical_adjacent_model_update`，`match_condition` 返回 `HISTORICAL_MODEL_UPDATE_ONLY`、`truncation_passed=null`、`in_primary_applicability_domain=false`，不再把历史相邻模型更新误标为同源截断通过；`crv13_m10_explicit_560` 保留 `same_source_cutoff_and_solver` 同源截断 A/B 证据。证据见 [tests/test_crv13_m10_readiness.py](../tests/test_crv13_m10_readiness.py)（12 工况逐项校验）及 [CRV13_M10_RESEARCH_READINESS.zh.md](./CRV13_M10_RESEARCH_READINESS.zh.md)。

## 7. 统一模型、资产与覆盖质量

- 统一 560 态显式研究候选：`crv13_mcelroy45_explicit_560`；SHA-256 `19ad000b716b056a3e6a378cee3394cb5bcbd249d7995cb9134c5a578a3bf477`；560 态（510 Ar I + 45 Ar II + 5 Ar III）、260,089 过程、86,260 辐射跃迁；资产清单 9 项/502,179,413 字节（稳定模型 560 态本地文件、溯源 CSV、源记录/清单/五项摘要），所有恢复副本哈希校验通过；隔离资产根与系统临时目录跨目录恢复均通过，默认仍为 `crv12_306state`。
- 来源映射与覆盖：源 250 态/31,125 对/20 温度/622,500 正 Υ 全部解析；45/45 态用于统一候选单因素替换；250 态独立内部对照覆盖 31,118/31,125 碰撞对（7 对等能显式跳过）、31,118 辐射跃迁（282 NIST 优先）；状态覆盖与限制均写入 JSON 摘要，不填补缺失数据。
- 质量门：源资产 `pending_verification`、等级 `B_reference_scope`，error 级检查全部通过；未声明生产准入。所有模型均为理论/评估数据的科研研究候选。
- 结构化摘要：[源审计](./MCELROY_2024_AR2_SOURCE_AUDIT_SUMMARY.json)、[映射审计](./MCELROY_2024_AR2_MAPPING_AUDIT_SUMMARY.json)、[单因素回归](./MCELROY_2024_AR2_SINGLE_FACTOR_SUMMARY.json)、[250 态对照](./MCELROY_2024_AR2_250STATE_COMPARISON_SUMMARY.json)、[发布摘要](./MCELROY_2024_AR2_RELEASE_SUMMARY.json)、[资产清单](./MCELROY_2024_AR2_ASSET_MANIFEST.json)。

## 8. 已知限制与未闭合风险

- 单因素替换未通过冻结 2 pp/10% 回归验收（0/12）；关键 ArII 线比和可见/主非弱线差异显著，说明旧 OPEN-ADAS 45 态内部速率与 McElroy 2024 在低温 Ar II 发射结构上存在实质差异。默认模型不得改为该候选，直至负责人审查并决定是否调整物理标准或完成进一步闭合。
- 250 态模型仅内部 CR 对照，205 个新态的跨价态连接未计算、未置零、未闭合；仅当新增态跨价态连接得到物理计算或有依据闭合近似后才可考虑 250 态统一候选。
- McElroy 数据为理论 ADF04 ITYP=3 有效碰撞强度；Υ/极限不是截面；NIST 实验 A 保留优先但 182 条重叠中比值差异大（0.00019 倍到 771.6 倍）；极小 A 与等能对显式审计；ColRadPy 原读取器存在负极限符号丢失。
- Υ 对温度采用原生 20 点上的线性 Te 插值（与现有 `ar_cr_rate_conversion.py` 一致），未额外计算 log-T/log-log 插值敏感性；更新候选前需结合源数据覆盖继续审查。
- 本次未扩大 UI、未写论文、未新增高价态；未宣称 v1.3 收敛或实验验证。

## 9. 复现命令与验证

```bash
python -m scripts.run_mcelroy_ar2_source_audit
python -m scripts.run_mcelroy_ar2_mapping_audit
python -m scripts.run_mcelroy_ar2_single_factor
python -m scripts.run_mcelroy_ar2_250_state_comparison
python -m scripts.run_mcelroy_ar2_release
python -m pytest tests/test_mcelroy_ar2_ingestion.py -q
```

状态说明：来源审计、映射审计、单因素结构检查、250 态内部对照和发布资产检查均为 PASS 或已注明发现；固定 2 pp/10% 回归验收为 FAIL（0/12），因此默认保持 `crv12_306state`。

