# ruff: noqa: E501
"""Render the McElroy 2024 Ar II ingestion, mapping, single-factor and 250-state report from JSON summaries."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs/MCELROY_2024_AR2_REPORT.zh.md"


def _load(name: str) -> dict:
    return json.loads((ROOT / "docs" / name).read_text(encoding="utf-8"))


def _pct(value: float) -> str:
    return f"{100.0 * value:+.2f}%"


def _pp(value: float) -> str:
    return f"{value:.4f} pp"


def render() -> str:
    src = _load("MCELROY_2024_AR2_SOURCE_AUDIT_SUMMARY.json")
    mp = _load("MCELROY_2024_AR2_MAPPING_AUDIT_SUMMARY.json")
    sf = _load("MCELROY_2024_AR2_SINGLE_FACTOR_SUMMARY.json")
    cmp250 = _load("MCELROY_2024_AR2_250STATE_COMPARISON_SUMMARY.json")
    rel = _load("MCELROY_2024_AR2_RELEASE_SUMMARY.json")
    assets = _load("MCELROY_2024_AR2_ASSET_MANIFEST.json")
    hand = src["hand_check_10000K"]
    sf_rows = sf["conditions"]
    c250_rows = cmp250["conditions"]
    lines: list[str] = []
    add = lines.append
    add("# McElroy 2024 Ar II 权威数据接入与受控模型替换报告")
    add("")
    add("日期：2026-12-27。范围：现有 Atomic Data Hub 来源接入、真实 ADF04 ITYP=3 固定列解析、M10 原 45 个 Ar II 态逐态身份审计、45 态单因素统一网络替换与 12 工况/瞬态回归、独立 250 态内部 CR 对照、M9 旧适用域误标核对。研究候选与理论对照，不构成实验验证。")
    add("")
    add("## 0. 结论摘要")
    add("")
    add("| 项目 | 结果 | 说明 |")
    add("|---|---|---|")
    add(f"| 来源接入与解析 | PASS | 源文件 SHA-256 `{src['raw']['sha256']}`；250 态、31,125 唯一对、622,500 个正 Υ、20 温度；固定列解析保留 `-1530` 到 `476` 的有符号 Born/Bethe 极限 |")
    add(f"| 手算与详细平衡 | PASS | 10000 K 基态细结构 2→1：A=0.0527 s^-1、Υ=3.50、ΔE=0.17750 eV、k_exc≈6.145e-14 m³/s、k_deexc≈1.510e-13 m³/s；全部原生跃迁详细平衡最大相对误差 {src['parser']['max_native_detailed_balance_relative_error']:.3e} |")
    add(f"| ColRadPy 交叉验证 | PASS（发现符号缺陷） | ColRadPy {src['colradpy_crosscheck']['colradpy_version']} 复现 250 态/20 温度/31,125 对/A/Υ 完全一致；其空白切分丢失 {src['colradpy_crosscheck']['limit_sign_mismatch_count']} 个负极限符号，固定列解析器为权威 |")
    add(f"| 45 态身份映射 | PASS | 45/45 一对一映射；39 个单候选、6 组歧义仅按 NIST/模型能量分辨（次候选偏移 >1.48 eV）；最大 McElroy-模型能量差 {mp['mapping_summary']['max_abs_mcelroy_minus_model_eV']:.2e} eV；禁止序号匹配 |")
    add("| 单因素统一模型结构审计 | PASS | 560 态/260,089 过程；仅替换原 45 态内部 Ar II 激发/退激发：移除 1,962 条旧 `openadas-adf04-ssh42` 过程，加入 1,980 条 McElroy 过程；86,260 条辐射跃迁与 NIST A 优先完全不变 |")
    add(f"| 12 工况固定 2 pp/10% 回归验收 | FAIL（{sf['summary_metrics']['passed_conditions_2pp_10pct']}/12） | 最大价态变化 {_pp(sf['summary_metrics']['max_charge_fraction_abs_change_pp'])}；最大可见 NIR 总谱线绝对相对变化 {100.0 * sf['summary_metrics']['max_visible_NIR_abs_relative_change']:.2f}%；12/12 关键谱线比变化超 10%，7/12 可见与主非弱线超限 |")
    add("| 独立 250 态内部 CR 对照 | PASS（仅内部对照，不晋升） | 250 态/31,118 碰撞对（跳过 7 对等能）/62,236 内部过程；45→250 激发态总分差 ≤3.98e-5，匹配 45 态布居差 ≤3.98e-5，关键线比变化 ≤4.70%，但可见线总和变化 -11.58% 到 +34.78%，新增 9,493 条可见线；205 新态跨价态连接未计算、未置零、不宣称闭合 |")
    add("| 默认模型 | 保持不变 | `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（默认仍为 `crv12_306state`）；新增仅显式可选研究候选 `crv13_mcelroy45_explicit_560`（research_only=true，production_admission=false） |")
    add("| M9 旧适用域误标 | 已修复并验证 | `crv13_m9_explicit_560` 标记 `applicability_basis=historical_adjacent_model_update`，匹配返回 `HISTORICAL_MODEL_UPDATE_ONLY`；M10 保持同源截断证据 `same_source_cutoff_and_solver` |")
    add("")
    add("## 1. 输入、授权与来源记录")
    add("")
    add("- 输入：作者授权的 `ar_ii_correct_bp_3.zip` 内 `ar_ii_correct_bp_3.dat`；本地只读保存路径 `data/raw/mcelroy_ar2_2024/ar_ii_correct_bp_3.dat`（不入库，`.gitignore` 忽略 `data/raw/*`）。")
    add(f"- 引用：DOI `{src['license_citation']['doi']}`。作者授权声明：{src['license_citation']['authorization_scope']}")
    add(f"- 授权日期：`{src['license_citation']['authorization_date']}`；日期依据：{src['license_citation']['authorization_date_basis']}")
    add(f"- 原始字节：{src['raw']['bytes']:,} 字节，SHA-256 `{src['raw']['sha256']}`，与任务给定哈希一致。")
    add("- 来源记录与清单：[MCELROY_2024_AR2_SOURCE_RECORD.json](./MCELROY_2024_AR2_SOURCE_RECORD.json)、[mcelroy_ar2_2024.yaml](../data/manifests/mcelroy_ar2_2024.yaml)、许可清单 [DATA_LICENSES.md](./provenance/DATA_LICENSES.md) 与 [DATA_LICENSES.en.md](./provenance/DATA_LICENSES.en.md)。")
    add("")
    add("## 2. Atomic Data Hub 来源适配与固定列解析")
    add("")
    add("在现有 Atomic Data Hub 中新增来源适配，不建立平行数据架构：`SourceRegistry` 注册 `mcelroy_ar2_2024_correct_bp_3` 资产（raw_source 层、category=mixed、production_admission=false、pending_verification）；`adapters.py` 分发到 `mcelroy_ar2_adf04_fixed`，输出 250 条源能级和 31,125 条 `CollisionStrengthData`，保留源能级索引、K 温标、Υ、A 值、原始极限字段及有符号 Born/Bethe 极限；`records.py` 增加可选 `born_bethe_limit`；不推断 CR 能级映射、不输出截面记录（`cross_sections=0`，`processes=0`）。")
    add("")
    add(f"固定列语义：每行首 8 字符为两个 4 字符能级索引（上、下能级），之后为 `2 + 温度数 = 22` 个 8 字符字段：A 值、20 个 Maxwellian Υ、有符号 Born/Bethe 极限。解析器禁止空白切分（例如 ` 2.00+00-1.53+03` 必须按固定 8 字符切开）；Υ 与极限不被当作截面，极限不被误读为第 21 个温度。能量由 cm^-1 转 eV（因子 1.239841984e-4），温度由 K 转 eV（8.617333262145179e-5），简并度 `g=2J+1`。极限符号统计：负 {src['parser']['negative_limit_count']}、正 {src['parser']['positive_limit_count']}、零 {src['parser']['zero_limit_count']}；范围 `[{src['parser']['born_bethe_limit_min']:.0f}, {src['parser']['born_bethe_limit_max']:.0f}]`。")
    add("")
    add("激发/退激发转换（`kinetic_adapters.py`）仅由 Υ 生成 Maxwellian 速率，SI 单位 `m3/s`：`k_exc = 8.629e-6 * Υ/(g_lower*sqrt(T_K)) * exp(-ΔE/Te) * 1e-6`，`k_deexc = 8.629e-6 * Υ/(g_upper*sqrt(T_K)) * 1e-6`；温度网格对 Υ 做原生 20 点线性插值且禁止外推；严格校验详细平衡与简并度，等能/反向能隙对显式跳过并审计。")
    add("")
    add("### 2.1 解析验收与手算")
    add("")
    add("| 验收项 | 实测值 | 期望/判定 |")
    add("|---|---|---|")
    add(f"| 能级数 | {src['parser']['level_count']} | 250，PASS |")
    add(f"| 唯一跃迁对数 | {src['parser']['transition_count']} | C(250,2)=31,125，PASS |")
    add(f"| 正 Υ 数 | {src['parser']['positive_upsilon_count']:,} | 622,500，PASS |")
    add(f"| 温度数 | {src['parser']['temperature_count']} | 20（5000–5,000,000 K） |")
    add(f"| 10000 K 2→1 A | {hand['A_s-1']:.6g} s^-1 | 0.0527，相对误差 {hand['relative_errors']['A']:.2e} |")
    add(f"| 10000 K 2→1 Υ | {hand['upsilon']:.6g} | 3.50，相对误差 {hand['relative_errors']['upsilon']:.2e} |")
    add(f"| 2→1 ΔE | {hand['delta_E_eV']:.10f} eV | 0.17750 eV，相对误差 {hand['relative_errors']['delta_E']:.2e} |")
    add(f"| 10000 K k_exc | {hand['k_exc_m3_s']:.10e} m³/s | ≈6.145e-14，相对误差 {hand['relative_errors']['k_exc']:.2e} |")
    add(f"| 10000 K k_deexc | {hand['k_deexc_m3_s']:.10e} m³/s | ≈1.510e-13，相对误差 {hand['relative_errors']['k_deexc']:.2e} |")
    add(f"| 手算详细平衡相对误差 | {hand['detailed_balance_relative_error']:.3e} | <1e-12，PASS |")
    add(f"| 全部原生跃迁详细平衡最大相对误差 | {src['parser']['max_native_detailed_balance_relative_error']:.3e} | <1e-12，PASS |")
    add(f"| 极小 A（0<A≤1e-20） | {src['parser']['tiny_a_le_1e-20_count']} | 审计计数（多数为 1e-30 占位）；NIST A 优先保留 |")
    add(f"| 等能/反向能隙对 | {src['parser']['equal_or_reversed_energy_pair_count']} | 审计并跳过，不赋值假能隙 |")
    add("")
    add(f"ColRadPy 1.1 交叉验证：能级数、温度网格、跃迁顺序、A、Υ 与固定列解析最大差均为 0；但它将 {src['colradpy_crosscheck']['limit_sign_mismatch_count']} 个负极限读成正值（其极限范围 0 到 1530，本解析器 -1530 到 476），因此固定列解析器为权威。适配器质量门状态 `{src['adapter']['quality']['state']}`、等级 `{src['adapter']['quality']['quality_grade']}`，error 检查全部通过，`production_admission=false`。")
    add("")
    add("## 3. 原 45 个 Ar II 态身份映射与来源 A 对照")
    add("")
    add("映射基于 M10 最新 `crv13_m10_explicit_560` 的原 45 个 Ar II 态，对每个态逐一审计规范化电子组态（去括号）、LS 项（多重度+L）、总宇称、2J、简并度、NIST 能量与模型能量；不采用序号匹配。McElroy 组态括号表示总 LS 项而非独立母项，母项证据保留自 NIST/模型组态并检查兼容。")
    add("")
    add("- 覆盖：45/45 一对一，唯一源索引 45 个；39 个单候选；6 组同 LSJ/组态歧义全部按 NIST/模型能量分辨（次候选能量偏移 >1.48 eV），证据记录在 [映射审计摘要](./MCELROY_2024_AR2_MAPPING_AUDIT_SUMMARY.json)。")
    add(f"- 能量与简并度：McElroy-模型最大绝对能量差 {mp['mapping_summary']['max_abs_mcelroy_minus_model_eV']:.2e} eV；NIST-模型最大差 {mp['mapping_summary']['max_abs_nist_minus_model_eV']:.1f} eV（45 态全部精确匹配）；全部 45 态简并度一致。")
    a = mp["source_a_comparison"]
    add(f"- 45 态内部覆盖：McElroy {a['mcelroy_total_pairs_among_45']} 对（C(45,2)）；NIST 有 A 跃迁 {a['nist_transition_count_among_45']} 条，全部与 McElroy 重叠（缺失 {len(a['missing_in_mcelroy'])} 条）；McElroy 独有 {a['mcelroy_only_pairs_among_45']} 对。")
    add(f"- 来源 A 对照（仅统计 182 条重叠）：NIST 实验/评估 A 保留优先，{a['nist_priority_kept_count']} 条全部不写入 McElroy 理论 A。McElroy/NIST 比值范围 {a['ratio_summary']['min']:.3e} 到 {a['ratio_summary']['max']:.3g}，中位数 {a['ratio_summary']['median']:.4f}；因子 1.5 内 {a['ratio_summary']['within_factor_1p5']} 条、2 内 {a['ratio_summary']['within_factor_2']} 条、10 内 {a['ratio_summary']['within_factor_10']} 条，显示理论 A 与实验 A 存在显著源差异。")
    add(f"- 极小 A：源数据共 {a['tiny_a_total']} 条 A≤1e-20（6,655 条为 1e-30），映射 45 态对中 {a['tiny_a_among_mapped45_pairs']} 条；仅作为占位/极小值审计，NIST 实验 A 优先不被覆盖。")
    add(f"- 等能/符号语义：源中 7 对等能或反向能隙对（索引对 {src['parser']['equal_or_reversed_energy_pairs']}）在碰撞转换/辐射构建中显式跳过；8,101 个负 Born/Bethe 极限仅按原始字段与符号保存，不参与速率或 A 值构造。")
    add("")
    add("## 4. 原 45 态网络单因素替换与统一模型")
    add("")
    add("固定 M10 `crv13_m10_explicit_560` 的 560 态网络、86,260 条辐射跃迁（NIST 优先）、全部跨价态过程不变，仅将原 45 个 Ar II 态之间的内部激发/退激发来源替换为 McElroy 2024：")
    add("")
    rep = sf["replacement"]
    add(f"- 移除旧内部过程 {rep['removed_old_internal_processes']} 条（来源 `{list(rep['removed_source_counts'])[0]}`，对应 981 对），加入 McElroy 过程 {rep['added_mcelroy_processes']} 条（990 对 × 激发/退激发），同时补齐原网络缺失的 9 对内部通道；过程总数 {rep['base_process_count']:,} → {rep['new_process_count']:,}；能级数保持 560；辐射跃迁数保持 {rep['base_transition_count']:,} 且 NIST 优先未改变。")
    add(f"- 统一 560 态研究候选：`{rel['model_id']}`（role=`{rel['role']}`，research_only=true，production_admission=false），模型 SHA-256 `{rel['dataset_sha256']}`，本地稳定路径 `{rel['stable_local_model_path']}`，溯源 CSV `{rel['provenance_csv_path']}`；注册表与数据清单已登记，默认仍为 `crv12_306state`。")
    add(f"- 模型在隔离资产根通过 SHA 校验并实际运行 1 个入口示例（fixed_Te2_ne1e+18，LOS 0.05 m）：560 态布居、10 条主可见线、求解残差/非负/粒子数守恒均通过；因尚未绑定模型专属适用域证据，入口返回 `condition_match=NO_EVIDENCE_BOUND`、`applicability_status=VARIANT_OR_MODEL_HAS_NO_DOMAIN_EVIDENCE`，不冒充已验证适用域。转换审计显示 McElroy 源能隙与 M10 模型能隙最大差 {sf['conversion_audit']['max_source_vs_target_gap_difference_eV']:.3e} eV，速率与详细平衡采用源能隙，未用模型能隙重归一。")
    add("")
    add("### 4.1 12 工况回归差异（M10 基线 → McElroy 45 态单因素）")
    add("")
    add("| 工况 | 最大价态变化 (pp) | 可见 NIR 总和绝对相对变化 | 主非弱线最大绝对相对变化 | 关键 ArII 线比 480.74/434.93（基线 → 新） | 6 项判据 |")
    add("|---|---:|---:|---:|---|---|")
    for r in sf_rows:
        ratio = r["key_ratio_ArII_480p74_over_434p93"]
        verdict = "PASS" if r["all_criteria_met"] else "FAIL（" + ", ".join(k.replace("_change_le_", "<=").replace("_le_", "<=") for k, ok in r["criteria"].items() if not ok) + "）"
        add(f"| `{r['condition']}` | {_pp(r['charge_fraction_max_abs_change_pp'])} | {100.0 * r['visible_NIR_abs_relative_change']:.2f}% | {100.0 * r['main_nonweak_line_max_abs_relative_change']:.2f}% | {ratio['base']:.4f} → {ratio['new']:.4f} | {verdict} |")
    add("")
    add(f"判据统计：全部 12 工况均完成；固定 `FROZEN_BUDGET` 下 0/12 全部判据通过。失败项计数：关键 ArII 线比变化超 10% 为 12/12；可见 NIR 总和超 10% 为 7/12；主非弱线超 10% 为 7/12；价态分数变化均 ≤2 pp（最大 {_pp(sf['summary_metrics']['max_charge_fraction_abs_change_pp'])}），标记级联有效率与净高态有效率变化均通过 12/12。")
    add("")
    add("说明（R2 更正的报告表述）：上表的可见 NIR 总和与主非弱线列为 `abs_relative_change` 的绝对相对变化，旧版本在表头写成无符号“相对变化”容易被误读为正变化；本表已明确标注“绝对相对变化”。带符号相对差、绝对差和物种分解见 [R2 McElroy 证据摘要](./R2_MCELROY_EVIDENCE_SUMMARY.json)。")
    add("")
    add("关键 ArII 谱线：基线与新模型均显示 434.93 nm（`ArII:T27->T08`）与 480.74 nm（`ArII:T24->T08`）显著下降；例如 fixed_Te1_ne1e+16 下 434.93 nm 相对变化 -80.70%、480.74 nm -87.75%；fixed_Te1.5_ne1e+17 下分别为 -75.13% 与 -81.99%；fixed_Te2_ne1e+18 下分别为 -74.62% 与 -79.91%。因此关键线比整体下降约 20.8%–39.1%。低 Te 下可见线绝对量级很小故总和相对变化较小，但谱线比已超限。")
    add("")
    add("### 4.2 瞬态校验（Te=1.5 eV，ne=1e17 m^-3，0–100 s）")
    add("")
    add("| 初态 | Δ 末态 ArI（新−基线） | Δ 末态 ArII（新−基线） | 新模型质量守恒相对误差 | 新模型末态/稳态 ArI 差 |")
    add("|---|---:|---:|---:|---:|")
    for key, tr in sf["transients"].items():
        add(f"| {key} | {tr['final_ArI_fraction_delta']:+.3e} | {tr['final_ArII_fraction_delta']:+.3e} | {tr['mass_error_new']:.3e} | {tr['final_vs_steady_ArI_difference_new']:.3e} |")
    add("")
    add("两类初态（基态与 20% 4s 亚稳态）均完成独立 BDF 瞬态求解，质量守恒误差 <1e-8，末态趋近稳态，价态分数差约 -2.2e-5（远小于 2 pp）。")
    add("")
    add("## 5. 独立 250 态 Ar II 内部 CR 对照（不晋升统一模型）")
    add("")
    add(f"为评估 45→250 截断/级联影响，构建固定 Ar II 密度的独立内部 CR 对照：250 个 McElroy 态、31,125 源对中跳过 7 对等能后转换 31,118 对（62,236 条激发/退激发过程）、31,118 条辐射跃迁；NIST A 优先匹配 {cmp250['nist_priority_audit']['matched_priority_pairs']} 对（307 条 NIST 有 A 行中 25 条端点未匹配，端点最大能量差 {cmp250['nist_priority_audit']['max_abs_endpoint_energy_difference_eV']:.4f} eV），其余用 McElroy A。同步构建 45 态同构造内部块（45 态/990 对/1,980 过程）作同口径对照，两模型均在 12 工况按 M10 基线 ArII 密度固定 ArII 总密度求解并通过矩阵残差检查。")
    add("")
    add("| 工况 | 激发态总占比差 (250−45) | 匹配 45 态最大布居差 | 关键线比 45 → 250（相对变化） | 可见线总和相对变化 | 全带总和相对变化 |")
    add("|---|---:|---:|---|---:|---:|")
    for r in c250_rows:
        k45 = r["key_line_ratio_ArII_480p74_over_434p93_45"]
        k250 = r["key_line_ratio_ArII_480p74_over_434p93_250"]
        krel = (k250 - k45) / k45
        add(f"| `{r['condition']}` | {r['excited_fraction_delta_250_minus_45']:+.3e} | {r['matched_45_state_max_abs_fraction_delta']:.3e} | {k45:.4f} → {k250:.4f} ({_pct(krel)}) | {_pct(r['visible_line_sum_relative_change'])} | {_pct(r['full_band_line_sum_relative_change'])} |")
    add("")
    add("结果：45→250 截断对 45 个已有态的布居影响很小（激发态总分差最大 3.98e-5，匹配 45 态最大布居差 3.98e-5），关键线比变化最大 4.70%；但 250 态新增的 205 个态带来 9,493 条新可见线，使可见线总和变化 -11.58% 到 +34.78%，全带总和增加 +0.75% 到 +15.79%；弱共享可见线相对变化可达数百倍（摘要记录最大 85,253%，属近零弱线）。这些差异说明 250 态对弱线/级联尾部有可观影响，不能忽略，也不能据此宣称统一闭合。")
    add("")
    add(f"晋升决定：`{cmp250['promotion_decision']}`。250 态引入的 205 个新态没有任何物理计算或有依据闭合近似形式的电离/复合/跨价态连接；本对照仅固定 ArII 密度做内部 CR，不把新增态跨价态速率置零、不构造 560+205 态统一网络、不宣称闭合。{cmp250['cross_charge_closure_statement']}")
    add("")
    add("## 6. M9 旧适用域误标修复核对")
    add("")
    add("基础分支已修复并随本分支继承：`crv13_m9_explicit_560` 的 `applicability_basis` 为 `historical_adjacent_model_update`，`match_condition` 返回 `HISTORICAL_MODEL_UPDATE_ONLY`、`truncation_passed=null`、`in_primary_applicability_domain=false`，不再把历史相邻模型更新误标为同源截断通过；`crv13_m10_explicit_560` 保留 `same_source_cutoff_and_solver` 同源截断 A/B 证据。证据见 [tests/test_crv13_m10_readiness.py](../tests/test_crv13_m10_readiness.py)（12 工况逐项校验）及 [CRV13_M10_RESEARCH_READINESS.zh.md](./CRV13_M10_RESEARCH_READINESS.zh.md)。")
    add("")
    add("## 7. 统一模型、资产与覆盖质量")
    add("")
    add(f"- 统一 560 态显式研究候选：`{rel['model_id']}`；SHA-256 `{rel['dataset_sha256']}`；560 态（510 Ar I + 45 Ar II + 5 Ar III）、260,089 过程、86,260 辐射跃迁；资产清单 {assets['asset_count']} 项/{assets['total_bytes']:,} 字节（稳定模型 {rel['level_count']} 态本地文件、溯源 CSV、源记录/清单/五项摘要），所有恢复副本哈希校验通过；隔离资产根与系统临时目录跨目录恢复均通过，默认仍为 `crv12_306state`。")
    add("- 来源映射与覆盖：源 250 态/31,125 对/20 温度/622,500 正 Υ 全部解析；45/45 态用于统一候选单因素替换；250 态独立内部对照覆盖 31,118/31,125 碰撞对（7 对等能显式跳过）、31,118 辐射跃迁（282 NIST 优先）；状态覆盖与限制均写入 JSON 摘要，不填补缺失数据。")
    add(f"- 质量门：源资产 `{src['adapter']['quality']['state']}`、等级 `{src['adapter']['quality']['quality_grade']}`，error 级检查全部通过；未声明生产准入。所有模型均为理论/评估数据的科研研究候选。")
    add("- 结构化摘要：[源审计](./MCELROY_2024_AR2_SOURCE_AUDIT_SUMMARY.json)、[映射审计](./MCELROY_2024_AR2_MAPPING_AUDIT_SUMMARY.json)、[单因素回归](./MCELROY_2024_AR2_SINGLE_FACTOR_SUMMARY.json)、[250 态对照](./MCELROY_2024_AR2_250STATE_COMPARISON_SUMMARY.json)、[发布摘要](./MCELROY_2024_AR2_RELEASE_SUMMARY.json)、[资产清单](./MCELROY_2024_AR2_ASSET_MANIFEST.json)。")
    add("")
    add("## 8. 已知限制与未闭合风险")
    add("")
    add("- 单因素替换未通过冻结 2 pp/10% 回归验收（0/12）；关键 ArII 线比和可见/主非弱线差异显著，说明旧 OPEN-ADAS 45 态内部速率与 McElroy 2024 在低温 Ar II 发射结构上存在实质差异。默认模型不得改为该候选，直至负责人审查并决定是否调整物理标准或完成进一步闭合。")
    add("- 250 态模型仅内部 CR 对照，205 个新态的跨价态连接未计算、未置零、未闭合；仅当新增态跨价态连接得到物理计算或有依据闭合近似后才可考虑 250 态统一候选。")
    add("- McElroy 数据为理论 ADF04 ITYP=3 有效碰撞强度；Υ/极限不是截面；NIST 实验 A 保留优先但 182 条重叠中比值差异大（0.00019 倍到 771.6 倍）；极小 A 与等能对显式审计；ColRadPy 原读取器存在负极限符号丢失。")
    add("- Υ 对温度采用原生 20 点上的线性 Te 插值（与现有 `ar_cr_rate_conversion.py` 一致），未额外计算 log-T/log-log 插值敏感性；更新候选前需结合源数据覆盖继续审查。")
    add("- 本次未扩大 UI、未写论文、未新增高价态；未宣称 v1.3 收敛或实验验证。")
    add("")
    add("## 9. 复现命令与验证")
    add("")
    add("```bash")
    add("python -m scripts.run_mcelroy_ar2_source_audit")
    add("python -m scripts.run_mcelroy_ar2_mapping_audit")
    add("python -m scripts.run_mcelroy_ar2_single_factor")
    add("python -m scripts.run_mcelroy_ar2_250_state_comparison")
    add("python -m scripts.run_mcelroy_ar2_release")
    add("python -m pytest tests/test_mcelroy_ar2_ingestion.py -q")
    add("```")
    add("")
    add("状态说明：来源审计、映射审计、单因素结构检查、250 态内部对照和发布资产检查均为 PASS 或已注明发现；固定 2 pp/10% 回归验收为 FAIL（0/12），因此默认保持 `crv12_306state`。")
    add("")
    return "\n".join(lines) + "\n"


def main() -> int:
    REPORT.write_text(render(), encoding="utf-8", newline="\n")
    print(REPORT.as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
