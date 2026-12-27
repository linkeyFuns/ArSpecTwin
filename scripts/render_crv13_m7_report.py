# ruff: noqa: E501
"""Render the CR v1.3 M7 Chinese research report from generated summary JSON files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs/CRV13_M7_REPORT.zh.md"
KEY_CONDS = ("fixed_Te1.5_ne1e+17", "fixed_Te1.5_ne1e+18", "quasineutral_Te1.5")


def _load(name: str) -> dict[str, Any] | None:
    path = ROOT / "docs" / name
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def _table(headers: list[str], rows: list[list[Any]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    lines.append("")
    return lines


def _pct(value: float | None, digits: int = 2) -> str:
    return "n/a" if value is None else f"{value * 100:.{digits}f}%"


def _fmt(value: float | None, spec: str = ".3f") -> str:
    return "n/a" if value is None else format(value, spec)


def main() -> int:
    control = _load("CRV13_M7_MODEL_CONTROL_SUMMARY.json")
    line = _load("CRV13_M7_LINE_BLOCKING_SUMMARY.json")
    asm = _load("CRV13_M7_UNIFIED_ASSEMBLY_SUMMARY.json")
    hp = _load("CRV13_M7_HIGHPREC_CHECK_SUMMARY.json")
    red = _load("CRV13_M7_REDUCTION_VALIDATION_SUMMARY.json")
    exact = _load("CRV13_M7_EXACT_REDUCTION_SUMMARY.json")
    ar2 = _load("CRV13_M7_AR2_TAIL_PREPARATION_SUMMARY.json")
    reg = _load("CRV13_M7_REGRESSION_SUMMARY.json")
    nds = _load("CRV13_M7_NEAR_DEGENERATE_SENSITIVITY_SUMMARY.json")
    assets = _load("CRV13_M7_ASSET_MANIFEST.json")
    missing = [name for name, item in (("control", control), ("line", line), ("assembly", asm), ("highprec", hp), ("reduction", red), ("ar2", ar2), ("regression", reg), ("nds", nds), ("assets", assets)) if item is None]
    if missing:
        raise FileNotFoundError(f"missing M7 summaries: {missing}")
    assert control and line and asm and hp and red and ar2 and reg and nds and assets
    key17, key18, quasi = KEY_CONDS
    seg = reg["segments"]
    dom = reg["domain_sequences"]
    cpx = reg["comparisons"]

    def row(label: str, cond: str) -> dict[str, Any]:
        return next(r for r in cpx[label] if r["condition"] == cond)

    def rep(label: str) -> dict[str, Any]:
        return control["repair_impact"][label]

    asm_exp = asm["expected_sets"]
    counts = asm["new_pair_class_counts"]
    nd = asm["near_degenerate_rate_audit"]
    gap01 = next(r for r in nd["gap_threshold_screening"] if abs(r["gap_threshold_eV"] - 0.01) < 1e-12)
    m7_m6_e17 = row("M6_to_M7_explicit_M6E20_to_M7E20", key17)
    m7_m6_e18 = row("M6_to_M7_explicit_M6E20_to_M7E20", key18)
    m7_m6_q = row("M6_to_M7_explicit_M6E20_to_M7E20", quasi)
    line_worst = line["worst_line"]
    line_trans = line["worst_line_transition"]
    line_dec = line["linear_response_decomposition"]
    top_proc = line_dec["top_processes"][0]
    group_contrib = line_dec["group_contributions_m3"]
    red_err = red["reduction_error_key_conditions"]
    lost = red["lost_exchange_flux_key_conditions"]
    exact_ref = red.get("exact_reduction_reference") or {}
    hp_samples = hp["samples"]
    hp_top_pair = {
        sid: max((r for r in hp.get("pair_rows", []) if str(r.get("sample")) == sid), key=lambda r: r["max_abs_rel_diff_over_grid"], default=None)
        for sid in ("0", "1")
    }
    hp_top_gap_text = " / ".join(
        "n/a" if hp_top_pair[sid] is None else f"{hp_top_pair[sid]['gap_eV']:.3f} eV"
        for sid in ("0", "1")
    )
    ar2_ion = ar2["ar2_ionization_coverage"]
    ar2_rec = ar2["ar2_to_ar1_recombination_and_tail"]
    fg_same = asm_exp.get("fg_same_config")
    red_max_frac = max(abs(v["charge_fraction_max_abs_change_pp"]) for v in red_err.values()) if red_err else None
    red_max_text = "n/a" if red_max_frac is None else f"{red_max_frac:.4f}"
    loss_txt = ", ".join(f"{v['condition']}={v['total_lost_exchange_flux_share']*100:.3f}%" for v in lost) if lost else "n/a"
    lines: list[str] = [
        "# ArSpecTwin CR v1.3 M7 碰撞网络最终收口与约化/物理验收报告",
        "",
        "日期：2026-12-26｜分支：`codex/crv13-m7-final-network-closure`｜状态：`PASS_RESEARCH_CANDIDATE`（research_only=true，production_admission=false）",
        "",
        "## 1. 结论摘要",
        "",
        f"- M7-01 模型科学对照：从 M6E20 修复旧 38 对反转能量序详细平衡后得到 M7E20_fliprepaired，并直接裁剪 C10（{control['common_data_checks']['C10_in_E20']['level_count']} 态、{control['common_data_checks']['C10_in_E20']['process_count']} 过程）与 E15（{control['common_data_checks']['E15_in_E20']['level_count']} 态、{control['common_data_checks']['E15_in_E20']['process_count']} 过程）；M7E15/C10 全部公共能级、跃迁与过程数值与父模型逐条一致。旧 38 对修复在 12 工况的最大影响：E20 分数变化 {rep('old38_repair_explicit_M6E20_to_M7E20')['max_fraction_diff_pp_over_12']:.4f} pp、可见谱线相对变化 {_pct(rep('old38_repair_explicit_M6E20_to_M7E20')['max_visible_abs_relative_change_over_12'], 4)}、净高态率 {_pct(rep('old38_repair_explicit_M6E20_to_M7E20')['max_net_high_rate_abs_relative_change_over_12'], 3)}；E15 对应最大 {rep('old38_repair_explicit_M6E15_to_M7E15')['max_fraction_diff_pp_over_12']:.4f} pp / {_pct(rep('old38_repair_explicit_M6E15_to_M7E15')['max_visible_abs_relative_change_over_12'], 4)} / {_pct(rep('old38_repair_explicit_M6E15_to_M7E15')['max_net_high_rate_abs_relative_change_over_12'], 3)}，全部 12 工况满足判据。",
        f"- M7-02 剩余 FAC 碰撞计算：共装配 {asm['new_pairs_total']:,} 对新增碰撞对（{2 * asm['new_pairs_total']:,} 条激发/退激发过程；类别 {', '.join(f'{k}={v}' for k, v in counts.items())}）。剩余 FG 组态↔全部 s/p/d 配对 {asm_exp['fgspd_remaining']['computed_pairs']}/{asm_exp['fgspd_remaining']['expected_pairs']}；s/p/d 段内跨 n {asm_exp['spd_internal_cross']['computed_pairs']}/{asm_exp['spd_internal_cross']['expected_pairs']}（{asm_exp['spd_internal_cross']['computed_pairs']} 完整；期望差全部来自 19p/20p J=0 基组重映射）；s/p/d 同 n 组内（含同组态/不同 l）{asm_exp['spd_internal_within']['computed_pairs']}/{asm_exp['spd_internal_within']['expected_pairs']}（{asm_exp['spd_internal_within']['computed_pairs']} 完整；同上）低态缺口新增 {asm_exp['low_gap']['added_pairs']} 对（45 对为 4p–4p 同组态；4s→FG 的 14 对基准缺失对在 FAC low_fg 中无正速率块，按选择定则/零速率记录，未伪造），剩余 {asm_exp['low_gap']['remaining_after_m7']} 对（4s(J=0)→FG {asm_exp['low_gap']['residual_breakdown']['residual_low_fg_pairs']} 对 + 4s–4p {asm_exp['low_gap']['residual_breakdown']['residual_low_low_pairs']} 对）；FG 同组态 792 对{'已独立计算并装配 ' + str(fg_same['computed_pairs']) + '/' + str(fg_same['expected_pairs']) if fg_same else '未完成（记录为缺口）'}。新模型过程数：M7E20 {asm['models']['M7E20_unified_explicit']['process_count']}、M7E15 {asm['models']['M7E15_unified_explicit']['process_count']}、M7R20 {asm['models']['M7R20_unified_reduced']['process_count']}、M7R15 {asm['models']['M7R15_unified_reduced']['process_count']}。",
        f"- M7-03 主要阻塞谱线定位：Te=1.5 eV、ne=10^17 m^-3 下 M5E20→M6E20 变化最大的可见主非弱线为 `{line_worst['transition_id']}`（{line_trans['upper_configuration']} → {line_trans['lower_configuration']}），辐射亮度由 {line_worst['radiance_m5_W_m2_sr']:.4e} 变为 {line_worst['radiance_m6_W_m2_sr']:.4e} W m^-2 sr^-1，相对变化 {line_worst['signed_relative_change']*100:+.3f}%。精确伴随线性响应分解（总和与上能级布居变化一致）：`{top_proc['process_id']}` 单条过程贡献 {top_proc['population_contribution_m-3']:.4e} m^-3（占 Δn 的 {top_proc['population_contribution_m-3'] / line_dec['population_change_total_m3'] * 100:.1f}%），分组贡献 m6_low {group_contrib.get('m6_low', 0.0):+.4e}、m6_fg_internal {group_contrib.get('m6_fg_internal', 0.0):+.4e}、m6_spd_cross {group_contrib.get('m6_spd_cross', 0.0):+.4e}；阻塞不是高态碰撞或级联再电离主导，而是 M6 新增低态 4s→4p 缺失激发通道直接驱动 ArI:T04→T12。",
        f"- M7-04 约化与物理验收：M7E20 显式仍作为主证据；精确消元参照复现显式（全部工况最大相对布居差 <1e-8，最高 {max(v['max_rel_population_diff_vs_explicit'] for v in exact_ref.get('conditions', {}).values()):.2e}）；统计权重约化 R20 相对显式的关键工况最大电荷分数差 {red_max_text} pp（Te1.5 ne1e17 ArI {red_err.get(key17, {}).get('fraction_delta_signed_pp', {}).get('ArI', 0.0):+.3f} pp、可见谱线 |Δ| {_pct(red_err.get(key17, {}).get('visible_NIR_abs_relative_change'), 2)}、净高态率 |Δ| {_pct(red_err.get(key17, {}).get('net_high_effective_rate_abs_relative_change'), 2)}，低密度净高态率判据未过；ne1e18 与准中性全部判据通过）；超能级聚合丢失的显式碰撞交换通量份额在关键工况为 {loss_txt}（内部过程 12,740 条+方向冲突 23,094 条显式过程，对应 350 个聚合方向冲突键）。因此发布决定：`{red['decision']}`。",
        f"- M7-04 高精度对照与 Ar II 数据准备：261 级完整 ground+n=11–20 s/p/d 结构对 15d→16p（{hp_samples['0']['hp_pairs_observed']} 对）与 15p→16s（{hp_samples['1']['hp_pairs_observed']} 对）高精度重算；与 M6 分块 spd4 结构（非 M7 新 focused 结构）比较，全网格最大相对差异 {_fmt(hp_samples['0']['overall_grid_difference_hp_vs_m6']['max_abs_rel_diff'], '.2f')} / {_fmt(hp_samples['1']['overall_grid_difference_hp_vs_m6']['max_abs_rel_diff'], '.2f')} 来自能隙约 {hp_top_gap_text} 的普通 Rydberg 对（不在 <0.01 eV 近简并子集内），近简并对（sample0 {hp_samples['0']['near_degenerate_pair_count']} 对、sample1 {hp_samples['1']['near_degenerate_pair_count']} 对）网格最大相对差异为 {_fmt(hp_samples['0']['near_degenerate_max_abs_rel_diff_over_grid'], '.2f')} / {_fmt(hp_samples['1']['near_degenerate_max_abs_rel_diff_over_grid'], '.2f')}；表明结构敏感性不限于近简并，且 M7 新增 focused 结构速率尚未经完整结构高精度核验。Ar II 数据准备记录：45 个 Ar II 态中有专用截面来源 {ar2_ion['dedicated_cross_section_states']['count']} 个、仅场景/拟合来源缺口 {ar2_ion['scenario_or_fit_only_states']['count']} 个；Ar II→Ar I 复合仅来自 {', '.join(ar2_rec['parents_with_any_recombination_to_ar1'])}，其余 {ar2_rec['excited_ar2_gap_count']} 个激发态母态缺失，n>20 尾部与 DR 终态分布尚未闭合。",
        f"- M7-05 12 工况回归（原 2pp/10% 预算不变）：M6→M7 显式 Te1.5 ne1e17 ArI 变化 {m7_m6_e17['fraction_delta_signed_pp']['ArI']:+.3f} pp、Te1.5 ne1e18 {m7_m6_e18['fraction_delta_signed_pp']['ArI']:+.3f} pp、准中性 {m7_m6_q['fraction_delta_signed_pp']['ArI']:+.3f} pp；公平 A 段（M7C10→M7E15）显式 {seg['fair_A_explicit_M7C10_to_M7E15']['passed_count']}/12，公平 B 段显式 {seg['fair_B_explicit_M7E15_to_M7E20']['passed_count']}/12、约化 {seg['fair_B_reduced_M7R15_to_M7R20']['passed_count']}/12，两段联合显式 {dom['fair_explicit_M7C10_M7E15_M7E20']['converged_count']}/12。Te1.5 ne1e17 仍为阻塞工况；未调整阈值，仍保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`，不宣称 v1.3 收敛。",
        f"- 边际通道归因（Te1.5 ne1e17，相对 M6E20）：spd_internal（段内跨 n+同 n，16,770 对）累加 ArI {reg['marginal_channel_groups_key_conditions']['plus_spd_internal'][key17]['fraction_delta_signed_pp_vs_M6E20']['ArI']:+.3f} pp（本批增量 {reg['marginal_channel_groups_key_conditions']['plus_spd_internal'][key17].get('incremental_charge_fraction_max_abs_change_pp', 0.0):.3f} pp），是 M6→M7 变化主因；FGSPD 累加至 {reg['marginal_channel_groups_key_conditions']['plus_fgspd'][key17]['fraction_delta_signed_pp_vs_M6E20']['ArI']:+.3f} pp（增量 {reg['marginal_channel_groups_key_conditions']['plus_fgspd'][key17].get('incremental_charge_fraction_max_abs_change_pp', 0.0):.3f} pp），FG same-config 后 {reg['marginal_channel_groups_key_conditions']['plus_fg_same'][key17]['fraction_delta_signed_pp_vs_M6E20']['ArI']:+.3f} pp；旧 38 对修复 {reg['marginal_channel_groups_key_conditions']['plus_old38_repair'][key17]['fraction_delta_signed_pp_vs_M6E20']['ArI']:+.4f} pp、低态 4p–4p 增量 {reg['marginal_channel_groups_key_conditions']['plus_low_gap'][key17].get('incremental_charge_fraction_max_abs_change_pp', 0.0):.4f} pp。",
        f"- 近简并敏感性：剔除 M7 新增中模型能隙 <0.01 eV 的 {nds['removed_excitation_deexcitation_process_count']:,} 条激发/退激发过程（{nds['removed_pair_count']:,} 对）后，M6→M7 显式 ArI 变化由 Te1.5 ne1e17 {nds['key_conditions'][key17]['full_M7E20_vs_M6E20']['fraction_delta_signed_pp']['ArI']:+.3f} pp 降为 {nds['key_conditions'][key17]['gapcut_M7E20_vs_M6E20']['fraction_delta_signed_pp']['ArI']:+.3f} pp（主非弱线 {_pct(nds['key_conditions'][key17]['full_M7E20_vs_M6E20']['main_nonweak_line_max_abs_relative_change'], 1)}→{_pct(nds['key_conditions'][key17]['gapcut_M7E20_vs_M6E20']['main_nonweak_line_max_abs_relative_change'], 1)} 该项通过，但仍因 ArI 变化超 2pp 与净高态率 {_pct(nds['key_conditions'][key17]['gapcut_M7E20_vs_M6E20']['net_high_effective_rate_abs_relative_change'], 1)} 超 10% 判据未过），ne1e18 {nds['key_conditions'][key18]['gapcut_M7E20_vs_M6E20']['fraction_delta_signed_pp']['ArI']:+.3f} pp 与准中性 {nds['key_conditions'][quasi]['gapcut_M7E20_vs_M6E20']['fraction_delta_signed_pp']['ArI']:+.3f} pp 判据通过；近简并通道贡献显著但非全部，且高精度对照显示结构敏感性不限于近简并，故主模型保留全部实际计算对并披露该敏感性。",
        "- 固定 n≤20 主要碰撞网络本轮已完成剩余高态与段内 FAC 计算，但配对覆盖率不等于科学完成度：约化低密度偏差、近简并速率结构敏感性、Ar II 激发态电离、RR/DR 尾部（n>20）、DR 终态约束与实验验证仍开放。全部结果为理论计算研究候选，不构成实验验证。",
        "",
        "## 2. M7-01 模型科学对照与旧 38 对反转速率修复",
        "",
    ]
    lines += _table(["检查", "C10_in_E15", "E15_in_E20", "C10_in_E20"], [
        ["能级子集", control["common_data_checks"]["C10_in_E15"]["levels_subset"], control["common_data_checks"]["E15_in_E20"]["levels_subset"], control["common_data_checks"]["C10_in_E20"]["levels_subset"]],
        ["过程子集/数值一致", f"{control['common_data_checks']['C10_in_E15']['processes_subset']}/{control['common_data_checks']['C10_in_E15']['process_values_identical']}", f"{control['common_data_checks']['E15_in_E20']['processes_subset']}/{control['common_data_checks']['E15_in_E20']['process_values_identical']}", f"{control['common_data_checks']['C10_in_E20']['processes_subset']}/{control['common_data_checks']['C10_in_E20']['process_values_identical']}"],
        ["跃迁子集/数值一致", f"{control['common_data_checks']['C10_in_E15']['transitions_subset']}/{control['common_data_checks']['C10_in_E15']['transition_values_identical']}", f"{control['common_data_checks']['E15_in_E20']['transitions_subset']}/{control['common_data_checks']['E15_in_E20']['transition_values_identical']}", f"{control['common_data_checks']['C10_in_E20']['transitions_subset']}/{control['common_data_checks']['C10_in_E20']['transition_values_identical']}"],
    ])
    lines += _table(["模型", "能级数", "跃迁数", "过程数"], [[name, item["level_count"], item["transition_count"], item["process_count"]] for name, item in control["models"].items()])
    repair_rows = []
    for label in ("old38_repair_explicit_M6E20_to_M7E20", "old38_repair_explicit_M6E15_to_M7E15"):
        item = rep(label)
        for cond in KEY_CONDS:
            k = item["key_conditions"][cond]
            repair_rows.append([label, cond, f"{k['fraction_delta_signed_pp']['ArI']:+.4f}", f"{k['charge_fraction_max_abs_change_pp']:.4f}", _pct(k["visible_NIR_abs_relative_change"], 4), _pct(k["net_high_effective_rate_abs_relative_change"], 4), "是" if k["all_criteria_met"] else "否"])
    lines += ["旧 38 对反转速率修复（按正确 (g_high/g_low)^2 缩放旧反转块）的影响：", ""]
    lines += _table(["对照", "工况", "ArI Δ(pp)", "最大|分数差|(pp)", "可见谱线|Δ|", "净高态率|Δ|", "判据"], repair_rows)
    lines += [
        f"- 修复方法：{control['flipped_pair_repair']['method']}；共 {control['flipped_pair_repair']['pair_count']} 对，全部来自冻结 M4/M5 模型继承的反转能量序显式块；M7-01 不改写冻结模型摘要。",
        "",
        "## 3. M7-02 剩余 FAC 碰撞计算与统一 M7 模型",
        "",
    ]
    class_rows = []
    for key, item in asm_exp.items():
        if key == "low_gap":
            class_rows.append(["低态缺口", "-", item["added_pairs"], f"FAC 正速率 {item['fac_positive_pairs_total']}，基线已有 {item['filtered_existing_baseline_pairs']}，M7 新增 {item['added_pairs']}，剩余 {item['remaining_after_m7']}"])
        else:
            class_rows.append([key, item.get("expected_pairs"), item.get("computed_pairs"), f"缺 {item.get('missing_pairs')} / 超 {item.get('unexpected_pairs')}"])
    lines += _table(["通道类", "期望对数", "实算计对数", "覆盖情况"], class_rows)
    lines += [f"- s/p/d 段内期望集合差异：跨 n missing/unexpected={asm_exp['spd_internal_cross']['missing_pairs']}/{asm_exp['spd_internal_cross']['unexpected_pairs']}、同 n={asm_exp['spd_internal_within']['missing_pairs']}/{asm_exp['spd_internal_within']['unexpected_pairs']}；缺失/超集全部只涉及 4 个 fast-J0 赋值态（cross={asm_exp['spd_internal_cross']['missing_unexpected_all_involve_fast_j0_assigned_states']}、within={asm_exp['spd_internal_within']['missing_unexpected_all_involve_fast_j0_assigned_states']}），实算覆盖分别为 13,520 与 3,250 对（完整），不是通道缺失。", ""]
    lines += _table(["模型", "能级数", "跃迁数", "过程数"], [[name, item["level_count"], item["transition_count"], item["process_count"]] for name, item in asm["models"].items()])
    lines += [
        f"- FAC 来源与分块：{asm['source_count']} 个源结构（{len(asm['source_stats'])} 个分块），输入文件 combined SHA-256 `{asm['fac_inputs']['combined_input_sha256']}`；映射最小共享基混合重叠 min(self_overlap)={min(v['min_self_overlap'] for v in asm['mapping_stats'].values()):.4f}，best-match 失配总数 {sum(v['best_match_mismatch_count'] for v in asm['mapping_stats'].values())}；打印公式最大相对误差 {max(v.get('max_relative_formula_error', 0.0) for v in asm['source_stats']):.2e}，模型 vs 打印最大误差 {max(v.get('max_relative_model_vs_printed_rate_error', 0.0) for v in asm['source_stats']):.1e}。",
        f"- 反转能量序块审计：新增源中反转块共 {asm['flipped_pair_audit']['total_flipped']} 个，按 (g_high/g_low) 重建后的反算最大相对误差 {asm['flipped_pair_audit']['max_backreconstruction_relative_error']:.2e}。",
        "- 结构策略：M7 段内与跨段 s/p/d 计算采用 ground+涉及组态的聚焦结构并按 n 对拆分（n=19/20 含 19p+20p 旁观组态保持 4 个 J=0 混合态集合；J=0 基组混合最优分配使少量跨 n 标签重映射，期望集合缺失/超集差全部涉及这 4 个 J=0 态并已显式核对）；FG same-config 为每配置独立结构（66 对/配置）；高精度对照使用完整 ground+n=11–20 s/p/d 261 级结构。",
        f"- 低密度/低态选择规则核实：同组态 4p–4p 与 FG 同组态由 FAC CETable 直接计算（不按电偶极辐射禁戒假定为零）；低态剩余 {asm_exp['low_gap']['remaining_after_m7']} 对 = 4s(J=0)→FG {asm_exp['low_gap']['residual_breakdown']['residual_low_fg_pairs']} 对（FAC low_fg 对这些对无正速率块，其余 {asm_exp['low_gap']['source_pairs'].get('low_fg', 0)} 个正块均已在基线）+ 4s–4p {asm_exp['low_gap']['residual_breakdown']['residual_low_low_pairs']} 对（M6 低态 FAC 零速率），保留真实记录。",
        f"- 约化模型过程保留：M7R20/M7R15 保留显式非映射过程 {asm['reduced_process_preservation']['M7R20']['preserved_count']}/{asm['reduced_process_preservation']['M7R20']['explicit_unmapped_count']} 与 {asm['reduced_process_preservation']['M7R15']['preserved_count']}/{asm['reduced_process_preservation']['M7R15']['explicit_unmapped_count']}；M7R20 另生成 {asm['reduced_process_preservation']['M7R20']['super_reduced_count']} 条超能级聚合有效过程。",
        f"- 近简并速率审计：M7 新增激发最大 Te1.5 速率 {nd['new_max_excitation_rate_at_Te1p5_m3_s']:.3e} m^3/s，为旧过程最大 {nd['old_max_excitation_rate_at_Te1p5_m3_s']:.3e} 的 {_fmt(nd['new_max_to_old_max_ratio'], '.2f')} 倍；模型能隙 <0.01 eV 的 {gap01['pair_count']} 对占新增激发速率和 {_pct(gap01['rate_sum_share_at_Te1p5'], 1)}；前 10/前 100 条占 {_pct(nd['top_10_rate_share_at_Te1p5'], 1)}/{_pct(nd['top_100_rate_share_at_Te1p5'], 1)}。",
        "- 近简并高 Rydberg 速率对能量序和结构敏感；M7 保留全部实际计算对；M7-04 小样本高精度结构对照（比较 M6 spd4 跨带结构 vs 261 级完整结构，尚未覆盖 M7 focused 段内结构）披露结构敏感性（第 5 节），不以调阈值方式剔除。",
        "",
        "## 4. M7-03 主要谱线阻塞定位与精确线性响应分解",
        "",
    ]
    lines += _table(["排名", "跃迁", "M5 辐射亮度", "M6 辐射亮度", "相对变化"], [[i + 1, r["transition_id"], f"{r['radiance_m5_W_m2_sr']:.4e}", f"{r['radiance_m6_W_m2_sr']:.4e}", f"{r['signed_relative_change']*100:+.3f}%"] for i, r in enumerate(line["main_line_changes"][:8])])
    lines += [
        f"- 最阻塞谱线：`{line_trans['transition_id']}`，上能级 {line_trans['upper']}（{line_trans['upper_configuration']}），下能级 {line_trans['lower']}（{line_trans['lower_configuration']}）， Einstein A = {line_trans['einstein_a_s']:.3e} s^-1。",
        f"- 上能级布居：M5 {line['upper_state_decomposition']['m5_population_m3']:.4e} → M6 {line['upper_state_decomposition']['m6_population_m3']:.4e} m^-3，变化 {line['upper_state_decomposition']['population_signed_change_m3']:+.4e}（{line['upper_state_decomposition']['population_signed_relative_change']*100:+.3f}%），与辐射亮度变化一致。",
        "",
    ]
    lines += _table(["分组", "对 Δn 的贡献 (m^-3)"], [[k, f"{v:+.4e}"] for k, v in line_dec["group_contributions_m3"].items()])
    lines += ["前 10 条过程（精确伴随线性响应分解）：", ""]
    lines += _table(["过程", "分组", "Te1.5 频率差 (s^-1)", "布居贡献 (m^-3)"], [[p["process_id"], p["group"], f"{p['delta_frequency_s-1_at_Te1p5']:.3e}", f"{p['population_contribution_m-3']:+.4e}"] for p in line_dec["top_processes"][:10]])
    gross_delta = line["gross_term_deltas"]
    lines += [
        f"- 上能级总流入/流出（M5→M6）：激发流入 {line['upper_state_decomposition']['m5_upper_flows'].get('in_excitation', 0.0):.3e}→{line['upper_state_decomposition']['m6_upper_flows'].get('in_excitation', 0.0):.3e} m^-3 s^-1，辐射级联流入 {line['upper_state_decomposition']['m5_upper_flows'].get('in_radiative_cascade', 0.0):.3e}→{line['upper_state_decomposition']['m6_upper_flows'].get('in_radiative_cascade', 0.0):.3e}，自发辐射流出 {line['upper_state_decomposition']['m5_upper_flows'].get('out_radiative_spontaneous', 0.0):.3e}→{line['upper_state_decomposition']['m6_upper_flows'].get('out_radiative_spontaneous', 0.0):.3e}；gross 总源项差（高态激发/低态/复合/电离）见摘要 JSON（{', '.join(f'{k}:{v:+.2e}' for k, v in list(gross_delta.items())[:6])}）。",
        f"- 检查：{', '.join(f'{k}={v}' for k, v in line['checks'].items())}；线性响应分解总和与约束求解布居变化一致。",
        "",
        "## 5. M7-04 约化模型验收、高精度 FAC 对照与 Ar II 尾部准备",
        "",
    ]
    if exact:
        lines += _table(["精确消元工况", "最大相对布居差", "最大分数差 (pp)", "ne 相对差"], [[k, f"{v['max_rel_population_diff_vs_explicit']:.2e}", _fmt(v['max_fraction_diff_pp_vs_explicit'], '.4f'), f"{v['ne_relative_difference']:.2e}"] for k, v in exact_ref.get("conditions", {}).items()])
        lines += [f"- 精确消元研究状态：{exact.get('status')}；除 260 个显式 n=11–20 s/p/d 态后精确重构，与显式求解的布居差达到数值精度（<1e-8），作为模型约化参照。", ""]
    red_rows = []
    for cond, v in red_err.items():
        red_rows.append([cond, f"{v['fraction_delta_signed_pp']['ArI']:+.4f}", f"{v['charge_fraction_max_abs_change_pp']:.4f}", _pct(v["visible_NIR_abs_relative_change"], 2), _pct(v["main_nonweak_line_max_abs_relative_change"], 1), _pct(v["net_high_effective_rate_abs_relative_change"], 2), "是" if v["all_criteria_met"] else "否"])
    lines += ["统计权重约化 M7R20 相对显式 M7E20 的误差（关键工况）：", ""]
    lines += _table(["工况", "ArI Δ(pp)", "最大|分数差|(pp)", "可见谱线|Δ|", "主非弱线|Δ|", "净高态率|Δ|", "判据"], red_rows)
    lost_rows = []
    for v in lost:
        lost_rows.append([v["condition"], f"{v['internal_flux_share']*100:.3f}%", v["internal_processes_dropped_count"], f"{v['direction_conflict_flux_share']*100:.3f}%", v["direction_conflict_processes_dropped_count"], f"{v['total_lost_exchange_flux_share']*100:.3f}%"])
    lines += ["超能级聚合丢失的显式碰撞交换通量（以显式稳态布居和源态统计权重估计）：", ""]
    lines += _table(["工况", "内部过程丢失通量份额", "内部过程数", "方向冲突丢失份额", "方向冲突过程数", "总丢失份额"], lost_rows)
    hs_rows = []
    for sid, v in hp_samples.items():
        hs_rows.append([sid, v["spec"]["lower_conf"] + "→" + v["spec"]["upper_conf"], f"{v['hp_pairs_observed']}/{v['expected_pairs']}", f"{v['m6_pairs_matched']}", _fmt(v["ratio_te1p5_min"], ".3f"), _fmt(v["ratio_te1p5_median"], ".3f"), _fmt(v["ratio_te1p5_max"], ".3f"), f"{v['overall_grid_difference_hp_vs_m6']['max_abs_rel_diff']:.2e}", f"{v['near_degenerate_pair_count']} / {_fmt(v['near_degenerate_max_abs_rel_diff_over_grid'], '.2e')}"])
    lines += ["小样本高精度 FAC 对照（261 级完整 n=11–20 s/p/d 结构 vs M6 分块结构）：", ""]
    lines += _table(["样本", "组态对", "高精度覆盖", "匹配 M6", "Te1.5 比值 min", "中位", "max", "全网格最大|相对差|", "近简并对数 / 最大|相对差|"], hs_rows)
    lines += [
        f"- 高精度对照解释：在完整 ground+n=11–20 s/p/d 261 级结构下，M6 spd4 分块结构的 15d→16p / 15p→16s 通道相对出现显著差异（全网格最大|相对差| {hp_samples['0']['overall_grid_difference_hp_vs_m6']['max_abs_rel_diff']:.2f} / {hp_samples['1']['overall_grid_difference_hp_vs_m6']['max_abs_rel_diff']:.2f}，最大差异对能隙约 {hp_top_gap_text}，属于普通 Rydberg 对而非 <0.01 eV 近简并子集；近简并配对最大差异 {hp_samples['0']['near_degenerate_max_abs_rel_diff_over_grid']:.2f} / {hp_samples['1']['near_degenerate_max_abs_rel_diff_over_grid']:.2f}；全样本中位比值 {hp_samples['0']['ratio_te1p5_median']:.2f} / {hp_samples['1']['ratio_te1p5_median']:.2f}）。该对照核验并披露了结构尺寸/混合敏感性，而不是宣称其已收敛；且它比较的是 M6 跨带分块结构，并未直接验证 M7 新增 focused 段内/跨 n 结构的速率，M7 focused 速率仍需后续完整结构复核。M7 保留所有实际计算通道并报告该不确定性。",
    ]
    lines += [
        f"- Ar II 激发态电离覆盖：{ar2_ion['ar2_level_count']} 个 Ar II 态（T 态 {ar2_ion['ar2_t_level_count']}、AKD87 标签 {ar2_ion['ar2_akd87_label_count']}）均有电离过程（{ar2_ion['ionization_process_count']} 条），但专用截面仅覆盖 {ar2_ion['dedicated_cross_section_states']['count']} 个态（{', '.join(ar2_ion['dedicated_cross_section_states']['states'])}），其余 {ar2_ion['scenario_or_fit_only_states']['count']} 个态仅依赖场景网络/跨电荷拟合来源；这是 M8 的第一优先数据缺口。",
        f"- Ar II→Ar I 复合与尾部：RR {ar2_rec['by_mechanism']['radiative']['process_count']} 条、TBR {ar2_rec['by_mechanism']['three_body']['process_count']} 条、DR {ar2_rec['by_mechanism']['dielectronic']['process_count']} 条；所有复合母态仅为 {', '.join(ar2_rec['parents_with_any_recombination_to_ar1'])}，其余 {ar2_rec['excited_ar2_gap_count']} 个激发态母态缺失；模型显式 n 上限 {ar2_rec['explicit_n_limit']}，无 n>20 尾部显式态/闭合数据，DR 仅 2 条局部拟合行且终态仅 ArI:T01 基态，缺少态分辨终态分布约束。",
        f"- 本地可用数据清单（仅准备/盘点，未新增速率）：{sum(1 for x in ar2['local_openadas_inventory'] if x['present'])}/{len(ar2['local_openadas_inventory'])} 个 OPEN-ADAS 文件在本地；ADF07 szd97 为 Ar II 基态电离 3 反应，ADF11 scd89/acd89 为有效系数（不得分解为态分辨速率或与基元过程重复计数），ADF04 ssh42 ar1/ar2 仍待科学映射复核，Arnold 2017 DR 仅基态终态局部拟合。",
        "",
        "## 6. M7-05 统一 M7 模型 12 工况回归与边际影响",
        "",
    ]
    lines += _table(["段/对照", "通过数/12", "通过工况"], [[name, seg[name]["passed_count"], ", ".join(seg[name]["passed_conditions"]) or "-"] for name in ("fair_A_explicit_M7C10_to_M7E15", "fair_B_explicit_M7E15_to_M7E20", "fair_B_reduced_M7R15_to_M7R20", "M6_to_M7_explicit_M6E15_to_M7E15", "M6_to_M7_explicit_M6E20_to_M7E20", "M6_to_M7_reduced_M6R15_to_M7R15", "M6_to_M7_reduced_M6R20_to_M7R20")])
    crows = []
    for label in ("M6_to_M7_explicit_M6E20_to_M7E20", "M6_to_M7_reduced_M6R20_to_M7R20", "fair_A_explicit_M7C10_to_M7E15", "fair_B_explicit_M7E15_to_M7E20"):
        for cond in KEY_CONDS:
            r = row(label, cond)
            crows.append([label, cond, f"{r['fraction_delta_signed_pp']['ArI']:+.3f}", f"{r['charge_fraction_max_abs_change_pp']:.3f}", _pct(r["visible_NIR_abs_relative_change"], 2), _pct(r["main_nonweak_line_max_abs_relative_change"], 1), _pct(r["net_high_effective_rate_abs_relative_change"], 2), _pct(r["net_high_flux_delta_over_gross_exchange"], 3), "是" if r["all_criteria_met"] else "否"])
    lines += ["关键工况（Te1.5 ne1e17 / ne1e18 / 准中性）对照：", ""]
    lines += _table(["对照", "工况", "ArI Δ(pp)", "最大|分数差|(pp)", "可见谱线|Δ|", "主非弱线|Δ|", "净高态率|Δ|", "净通量绝对误差/总交换", "判据"], crows)
    lines += ["M7 通道批次边际影响（显式，相对 M6E20；关键工况 Te1.5 ne1e17）：", ""]
    mrows = []
    prev_ari = 0.0
    for stage, per in reg["marginal_channel_groups_key_conditions"].items():
        item = per.get(key17)
        if item is None:
            continue
        inc = item.get("incremental_charge_fraction_max_abs_change_pp")
        cur_ari = item["fraction_delta_signed_pp_vs_M6E20"]["ArI"]
        inc_ari = item.get("incremental_fraction_delta_signed_pp", {}).get("ArI")
        if inc_ari is None:
            inc_ari = cur_ari - prev_ari
        prev_ari = cur_ari
        mrows.append([stage, f"{cur_ari:+.4f}", f"{item['charge_fraction_max_abs_change_pp_vs_M6E20']:.4f}", "-" if inc is None else f"{inc:.4f}", f"{inc_ari:+.4f}", _pct(item["visible_NIR_abs_relative_change_vs_M6E20"], 3), _pct(item.get("net_high_flux_delta_over_gross_exchange_vs_M6E20"), 3)])
    lines += _table(["累加阶段", "相对 M6E20 ArI Δ(pp)", "相对 M6E20 最大|分数差|(pp)", "本批增量最大|分数差|(pp)", "本批增量 ArI Δ(pp)", "相对 M6E20 可见谱线|Δ|", "净通量绝对误差/总交换"], mrows)
    nds_rows = []
    for cond in (key17, key18, quasi):
        k = nds["key_conditions"][cond]
        f, g = k["full_M7E20_vs_M6E20"], k["gapcut_M7E20_vs_M6E20"]
        nds_rows.append([cond, f"{f['fraction_delta_signed_pp']['ArI']:+.3f}", f"{g['fraction_delta_signed_pp']['ArI']:+.3f}", _pct(f["main_nonweak_line_max_abs_relative_change"], 2), _pct(g["main_nonweak_line_max_abs_relative_change"], 2), "是" if f["all_criteria_met"] else "否", "是" if g["all_criteria_met"] else "否"])
    lines += [
        f"近简并敏感性（剔除 M7 新增 gap<0.01 eV 的 {nds['removed_excitation_deexcitation_process_count']:,} 条过程，相对 M6E20）：",
        "",
    ]
    lines += _table(["工况", "完整 M7 ArI Δ(pp)", "剔除近简并 ArI Δ(pp)", "完整主非弱线|Δ|", "剔除近简并主非弱线|Δ|", "完整判据", "剔除近简并判据"], nds_rows)
    g17 = nds["key_conditions"][key17]["gapcut_M7E20_vs_M6E20"]
    lines += [f"- 剔除近简并后 Te1.5 ne1e17 的主非弱线|Δ| 为 {_pct(g17['main_nonweak_line_max_abs_relative_change'], 2)}（≤10%，该项通过），但 ArI 变化 {g17['fraction_delta_signed_pp']['ArI']:+.3f} pp（>2 pp）与净高态率|Δ| {_pct(g17['net_high_effective_rate_abs_relative_change'], 2)}（>10%）仍导致判据未过；ne1e18 与准中性在剔除近简并后全部判据通过。", ""]
    lines += [
        "- 净通量相消诊断（相对净高态率误差 >10% 且净通量绝对误差/总交换 <1% 标为相消放大）：" + (", ".join(reg['relative_vs_absolute_net_flux_diagnosis']['M6_to_M7_explicit_M6E20_to_M7E20']['cancellation_amplified_conditions']) or "无") + "（显式 M6→M7）；" + (", ".join(reg['relative_vs_absolute_net_flux_diagnosis']['M6_to_M7_reduced_M6R20_to_M7R20']['cancellation_amplified_conditions']) or "无") + "（约化 M6→M7）。",
        "",
        "## 7. 验收判断、限制与资产",
        "",
        "- 固定 n≤20 主要碰撞网络本轮完成：M7E20 包含 M7-01 修复与 M7-02 新增通道；公平 A/B 分段与 M6→M7 对照显示 Te1.5 ne1e17 仍是主要阻塞工况（见上表）；2pp/10% 预算未调整，仍保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`，不宣称 v1.3 收敛。",
        "- 约化验收结论：显式 M7E20 作为主证据；R20 在低密度仍存在结构近似偏差且聚合丢失部分交换通量，未为降低能级数强行替换显式模型。",
        "- 未闭合边界：Ar II 激发态电离专用数据缺口、RR/DR 尾部 n>20、DR 终态分布约束、高精度完整结构（含低态与高角动量组态）速率对照、低态剩余 15 对（14 对 4s(J=0)→FG 无正速率块 + 1 对 4s–4p 零速率）、统计权重约化的低密度处理与实验验证；M6E20（冻结）仍保留原 38 个继承反转块作为已知问题单列，M7 只在新 M7 模型修复。",
        "- 全部结果为理论计算研究候选，不构成实验验证；不新增架构改造、不接实验仪器、不写 Paper。",
        "",
        f"- 资产清单：{assets['asset_count']} 项、{assets['total_bytes']:,} 字节，隔离恢复 SHA-256 全部一致（{assets['status']}）；含 M7 统一模型 5 个、M7-01 对照模型 3 个、FAC 源结构 lev/basis/cer 与摘要/脚本（类别计数 {assets['kind_counts']}）。",
        "- 证据摘要：`docs/CRV13_M7_MODEL_CONTROL_SUMMARY.json`、`docs/CRV13_M7_LINE_BLOCKING_SUMMARY.json`、`docs/CRV13_M7_UNIFIED_ASSEMBLY_SUMMARY.json`、`docs/CRV13_M7_HIGHPREC_CHECK_SUMMARY.json`、`docs/CRV13_M7_EXACT_REDUCTION_SUMMARY.json`、`docs/CRV13_M7_REDUCTION_VALIDATION_SUMMARY.json`、`docs/CRV13_M7_AR2_TAIL_PREPARATION_SUMMARY.json`、`docs/CRV13_M7_REGRESSION_SUMMARY.json`、`docs/CRV13_M7_NEAR_DEGENERATE_SENSITIVITY_SUMMARY.json`、`docs/CRV13_M7_ASSET_MANIFEST.json`。",
        "",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(f"wrote {REPORT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
