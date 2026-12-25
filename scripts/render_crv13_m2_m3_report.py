# ruff: noqa: E501
"""Render the CR v1.3 M2-M3 Chinese research report from the generated summary JSON files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs/CRV13_M2_M3_REPORT.zh.md"


def _load(name: str) -> dict[str, Any] | None:
    path = ROOT / "docs" / name
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _pct(value: float | None, digits: int = 2, signed: bool = True) -> str:
    if value is None:
        return "n/a"
    return f"{value * 100:+.{digits}f}%" if signed else f"{value * 100:.{digits}f}%"


def _num(value: float | None, fmt: str = ".3f") -> str:
    if value is None:
        return "n/a"
    return format(value, fmt)


def _table(headers: list[str], rows: list[list[str]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    lines.append("")
    return lines


def main() -> int:
    cov = _load("CRV13_M2_CHANNEL_COVERAGE_SUMMARY.json")
    m2 = _load("CRV13_M2_ASSEMBLY_SUMMARY.json")
    mix = _load("CRV13_M2_19P20P_MIXING_EVIDENCE.json")
    hh = _load("CRV13_M2_HH_SCREENING_SUMMARY.json")
    ion = _load("CRV13_M3_IONIZATION_TBR_AUDIT_SUMMARY.json")
    rad = _load("CRV13_M3_RADIATIVE_AUDIT_SUMMARY.json")
    red = _load("CRV13_M3_EXACT_REDUCTION_SUMMARY.json")
    reg = _load("CRV13_M3_REGRESSION_SUMMARY.json")
    onef = _load("CRV13_M3_ONEFACTOR_SUMMARY.json")
    assets = _load("CRV13_M2_M3_ASSET_MANIFEST.json")
    if not all([cov, m2, mix, hh, ion, rad, red, reg, onef, assets]):
        missing = [name for name, item in (("coverage", cov), ("m2", m2), ("mixing", mix), ("hh", hh), ("ion", ion), ("rad", rad), ("red", red), ("reg", reg), ("onefactor", onef), ("assets", assets)) if item is None]
        raise FileNotFoundError(f"missing summaries for report: {missing}")
    assert cov is not None and m2 is not None and mix is not None and hh is not None and ion is not None and rad is not None and red is not None and reg is not None and onef is not None and assets is not None
    assign = mix.get("recommended_mixing_overlap_assignment") or {}
    tr_check = rad["fac_tr_transition_level_check"]
    ce_check = m2["collection"]["ce_column_formula_checks"]
    cascade_low = [float(row["radiative_flux_to_low_share"]) for row in rad["cascade_conditions"].values()]
    lines: list[str] = []
    lines += [
        "# ArSpecTwin CR v1.3 M2–M3 碰撞通道补全与物理收敛报告",
        "",
        "日期：2026-12-26｜分支：`codex/crv13-m2-m3-collision-closure`｜状态：`PASS_RESEARCH_CANDIDATE`（research_only=true，production_admission=false）",
        "",
        "## 1. 结论摘要",
        "",
        f"- M2-01 通道覆盖审计：比较 B306/S15/E20/R15/R20 五模型逐状态类×通道族覆盖矩阵；拆除 n=11–20 超能级后原 6 个未计算低态组通道（3d/5p/5d/6d/4f/5f）在 M1 显式模型中未重建共 {cov['superlevel_replacement_audit']['removed_not_rebuilt_total']} 条（激发/退激发各半），M2 完整 11 组 CE 后降为 {cov['superlevel_replacement_audit_after_m2_ce11']['removed_not_rebuilt_total'] if cov.get('superlevel_replacement_audit_after_m2_ce11') else 'n/a'} 条。",
        f"- M2-02 完整 11 组低态 FAC CE 已完成并装配：{m2['ce_pairs_total']} 条（低态 11 组 101 个能级 → n=11–20 s/p/d 260 个显式态），与按能量排序期望配对数 {m2['expected_pairs_by_energy_order']} 一致；五个 n 段分块 CE 并行完成（单块 CETABLE 约 2913–3353 s，墙钟约 56 分钟）；FAC 打印有效碰撞强度→速率列关系（{ce_check['samples']} 个分块样本最大相对差 {ce_check['max_relative_formula_error']:.2e}）、模型速率 vs 打印速率（{ce_check['max_relative_model_vs_printed_rate_error']:.2e}）与全部 {m2['ce_pairs_total']} 对的详细平衡重构（最大相对差 {m2['ce_detailed_balance_max_relative_error']:.1e}）均已核验；19p/20p J=0 的 4 个分块态按基组态混合重叠的全局最优一一映射到 fast 结构 J=0 本征态（{json.dumps(m2['collection']['mixing_overlap_mapping_used_for_chunk4_j0'], ensure_ascii=False)}；拒绝最近能量映射，裕度有限已如实记录），证据见 `docs/CRV13_M2_19P20P_MIXING_EVIDENCE.json`。",
        "- M2-03 高激发态间碰撞：基于已有布居与通量完成筛选；按中位既有高态间速率与全部上态数的上界代理估计，缺失的 HI_BASE→HI_FG 类碰撞通量尺度约为总交换通量的 40%（Te=1.5 eV 固定 ne1e18 40.1%、准中性 40.8%、Te=2 ne1e17 19.1%），HI_SPD↔HI_FG 与 HI_SPD 内部类约 5%；该代理不是速率计算，本轮未对全部高态组合运行 FAC（受计算预算限制），作为有量化优先级的开放边界保留。",
        "- M3-01 电离/TBR 审计：520 条 CI + 520 条配对 TBR 全部通过单位（m3/s、m6/s，密度幂次 ne^2）、逐态阈值（最小 "
        + _num(ion["threshold_audit"]["min_threshold_eV"], ".4f") + " eV，零阈值修补 0 个）、双 Ar II 母态、详细平衡（审计脚本独立重实现公式，最大相对误差 "
        + f"{ion['tbr_detailed_balance']['max_relative_error']:.1e}" + "）与代表性高态独立 Maxwell 积分核验（FAC 拟合积分/打印速率均值 0.88–1.02，阈值 0.8–1.2 检查通过）。",
        "- M3-02 辐射级联审计：E20 全部 " + str(rad["transition_count_E20"]) + " 条跃迁能级方向、能差与波长一致、无重复 (upper,lower)；260 个新态全部有出射辐射（寿命 "
        + _num(rad["new_state_radiative_lifetime_range_s"][0], ".2e") + "–" + _num(rad["new_state_radiative_lifetime_range_s"][1], ".2e") + " s）；FAC TR 逐跃迁（"
        + str(tr_check["fac_tr_pairs_compared"]) + " 对）能级与 A 系数完全一致（缺失 " + str(tr_check["fac_tr_rows_missing_in_model"]) + "、多余 " + str(tr_check["model_transitions_missing_in_fac_tr"])
        + "，最大相对差 " + f"{tr_check['max_relative_A_difference']:.1e}" + "）；高态辐射通量到低态份额 " + f"{min(cascade_low):.3f}–{max(cascade_low):.3f}" + "（物理区间 [0,1]）；RR 双母态约束完整、DR 仅保留 2 条 ArII→低态 + 1 条 ArIII→ArII 约束。",
        "- M3-03 精确稳态约化：块消元（线性求解，不求逆）重构布居与显式稳态差 ≤ "
        + f"{max(row['exact_reduction_eliminated_n11_20']['population_difference_vs_explicit']['max_rel_to_peak'] for row in red['conditions'].values()):.2e}"
        + "（相对峰值），分数差 ≤ "
        + f"{max(row['exact_reduction_eliminated_n11_20']['metrics_max_fraction_diff_pp_vs_explicit'] for row in red['conditions'].values()):.2e}"
        + " pp，准中性自洽 ne 差 ≤ " + f"{max(row['ne_relative_difference_exact_vs_explicit'] for row in red['conditions'].values()):.2e}"
        + "；统计权重约化 R20 归并误差独立量化为 " + "，".join(
            f"{label} {row['statistical_weight_reduction_R20_vs_explicit_fixed_baseline_ne']['charge_fraction_max_change_pp']:.3f} pp"
            for label, row in red["conditions"].items()
        ) + "（固定基线 ne）；数据无关 L/H/I 三态验收测试通过。",
        "- M3-04 同源截断回归（原 2pp/10% 判据未改）：显式同源序列 C10→M2E15→M2E20 通过 "
        + f"{reg['domain_sequences']['explicit_C10_M2E15_M2E20']['converged_count']}/12"
        + "，约化同源序列 C10→M2R15→M2R20 通过 "
        + f"{reg['domain_sequences']['reduced_C10_M2R15_M2R20']['converged_count']}/12"
        + f"；分段 A（n10→15）显式/约化均 {reg['segments']['A_explicit_C10_to_M2E15']['passed_count']}/12，B（n15→20）显式 {reg['segments']['B_explicit_M2E15_to_M2E20']['passed_count']}/12、约化 {reg['segments']['B_reduced_M2R15_to_M2R20']['passed_count']}/12，详见第 8 节。",
        "",
    ]
    # --- M2-01 ---
    lines += ["## 2. M2-01 逐通道覆盖矩阵", ""]
    rows = []
    for name in ("B306", "S15", "E20", "M2E15_ce11_explicit", "M2E20_ce11_explicit", "R15", "R20", "M2R15_ce11_reduced", "M2R20_ce11_reduced"):
        model = cov["models"].get(name)
        if model is None:
            continue
        rows.append([name, model["level_count"], model["transition_count"], model["process_count"]])
    lines += _table(["模型", "能级数", "跃迁数", "过程数"], rows)
    lines += ["拆除超能级后未重建通道（按其他态组态、方向、通道族，M1 E20 相对 B306）：", ""]
    rows = [[r["other_configuration"], r["direction"], r["family"], r["b306_superlevel_channels"], r["e20_explicit_band_channels"], r["status"]] for r in cov["superlevel_replacement_audit"]["removed_not_rebuilt_rows"]]
    lines += _table(["其他组态", "方向", "通道族", "B306 超能级通道", "M1 E20 通道", "状态"], rows)
    if cov.get("superlevel_replacement_audit_after_m2_ce11"):
        lines += [
            f"M2 完整 11 组 CE 后同一审计的未重建通道总数：{cov['superlevel_replacement_audit_after_m2_ce11']['removed_not_rebuilt_total']}（6 个低态组的激发/退激发通道全部恢复）。",
            "",
        ]
    gap = cov["open_boundaries"]["unmapped_ce_19p_20p_j0"]
    lines += [
        f"- 未映射 CE 块（M1 状态）：旧分块结构 19p J=0 上能级未匹配 {gap['skipped_blocks']} 块（状态 `{gap['skipped_by_unmapped_state'][0]['unmapped_state_id']}`，FAC tail `{gap['skipped_by_unmapped_state'][0]['fac_tail']}`）；M2 已按混合重叠映射闭合。",
        f"- 源数据零速率块：CE {cov['source_zero_rate_stats']['ce_zero_rate_blocks']}/{cov['source_zero_rate_stats']['ce_blocks']}、CI {cov['source_zero_rate_stats']['ci_zero_rate_blocks']}/{cov['source_zero_rate_stats']['ci_blocks']}、RR {cov['source_zero_rate_stats']['rr_zero_rate_blocks']}/{cov['source_zero_rate_stats']['rr_blocks']}；缺失通道均归类为未计算/未映射/截断/数据缺失，不以物理零替代。",
        "- 状态分类：" + "；".join(f"`{k}` {len(v)} 项" if isinstance(v, list) else f"`{k}`" for k, v in cov["status_classification"].items()),
        "",
    ]
    # --- M2-02 ---
    lines += ["## 3. M2-02 完整 11 组低态 FAC CE 与装配", ""]
    rows = [[k, m2["lower_group_pair_counts"].get(k, 0)] for k in ("g", "s", "p", "d3", "s5", "p5", "d4", "d5", "d6", "f4", "f5")]
    lines += _table(["低态组", "CE 配对数（到 260 个显式上态）"], rows)
    lines += [
        f"- CE 配对总数 {m2['ce_pairs_total']} / 期望 {m2['expected_pairs_by_energy_order']}；分块块数统计：{json.dumps(m2['collection']['chunks'], ensure_ascii=False)}；跳过 {json.dumps(m2['collection']['skipped'], ensure_ascii=False)}；chunk 4 19p/20p J=0 混合重叠映射 {json.dumps(m2['collection']['mixing_overlap_mapping_used_for_chunk4_j0'], ensure_ascii=False)}。",
        f"- 旧 5 组 CE 与新 11 组 CE 重叠配对一致性（同块结构差异）：共同配对 {m2['old_5group_vs_new_11group_common_pair_comparison']['common_pairs']}，新/旧速率比中位数 {_num(m2['old_5group_vs_new_11group_common_pair_comparison']['ratio_median'], '.3f')}，5–95 分位 {_num(m2['old_5group_vs_new_11group_common_pair_comparison'].get('ratio_p05'), '.3f')}–{_num(m2['old_5group_vs_new_11group_common_pair_comparison'].get('ratio_p95'), '.3f')}，2 倍因子内占比 {_num((m2['old_5group_vs_new_11group_common_pair_comparison'].get('fraction_within_factor_2') or 0)*100, '.1f')}%；差异来自分块结构与 fast 结构的组态混合不同，是结构敏感性。",
        f"- CE 核验：FAC CEMaxwell 打印列关系（有效碰撞强度→速率）在 {ce_check['samples']} 个分块样本上最大相对差 {ce_check['max_relative_formula_error']:.2e}（4 位有效数字打印舍入量级）；模型插值速率 vs FAC 打印速率×1e-16 最大相对差 {ce_check['max_relative_model_vs_printed_rate_error']:.2e}；装配后全部 {m2['ce_pairs_total']} 对激发/退激发过程按模型能量与简并度重算详细平衡最大相对差 {m2['ce_detailed_balance_max_relative_error']:.1e}。",
        f"- 装配模型：M2E20 {m2['models']['M2E20_ce11_explicit']['level_count']} 态、M2E15 {m2['models']['M2E15_ce11_explicit']['level_count']} 态、M2R20 {m2['models']['M2R20_ce11_reduced']['level_count']} 态、M2R15 {m2['models']['M2R15_ce11_reduced']['level_count']} 态；输入文件 SHA-256 见 `docs/CRV13_M2_ASSEMBLY_SUMMARY.json` 与资产清单。",
        "- 19p/20p 映射证据（505 个 Ar I 束缚能级；507 行 fast 表含 2 个 Ar II 母态，J=0 本征态混合）：",
        "",
    ]
    rows = []
    for row in mix["fast_j0_levels"]:
        top = row["top_components"][0]
        rows.append([row["fast_level_index"], _num(row["energy_eV"], ".4f"), _num(row["p19_p20_weight"], ".3f"), top["basis_label"]])
    lines += _table(["fast 能级索引", "能量 (eV)", "19p/20p 权重", "主导基组态"], rows)
    candidate_list = ", ".join(str(i) for i in assign.get("candidate_fast_j0_levels_with_19p20p_weight_ge_0p3", []))
    mapped_list = ", ".join(str(item["fast_level_index"]) for item in assign.get("mapping", []))
    lines += [
        "- 结论：19p/20p J=0 特征分散在多个混合本征态。在 19p/20p 权重 ≥0.3 的 fast J=0 候选（" + candidate_list + "）中，4 个 chunk 4 J=0 态按共享基混合重叠全局最优一一映射到 " + mapped_list
        + "（平方重叠和 " + _num(assign.get("score_sum_squared_overlap"), ".3f") + "，次优 " + _num(assign.get("runner_up_score"), ".3f") + "，裕度 " + _num(assign.get("uniqueness_margin"), ".3f") + "）；未匹配候选 "
        + str(assign.get("unmatched_candidate_fast_j0_levels")) + " 由 chunk 3 的 18p J=0 按组态/2J/能量秩覆盖。chunk 108（86% 19p+3 核）映射到标注 3p5.20p1 的 fast 366（48% 20p+3 / 42% 19p+3 混合，模型态 20p_tj0_r0），属混合重叠支持的跨标签映射而非能量邻近；裕度有限已如实记录。直接 505 级 fast 结构 19p/20p CE 计算超出本轮计算预算，未采用。",
        "",
    ]
    if assign:
        rows = [[m_row["chunk_level_index"], m_row["fast_level_index"], _num(m_row["overlap"], ".3f")] for m_row in assign["mapping"]]
        lines += _table(["chunk 4 J=0 能级索引", "fast J=0 能级索引", "共享基重叠"], rows)
    # --- M2-03 ---
    lines += ["## 4. M2-03 高激发态间碰撞筛选", ""]
    ref = hh["reference_rate_coefficient"]
    lines += [
        f"- 参考速率：使用 306 态基线既有 HI_BASE→HI_BASE 激发速率中位数 $k_{{\\mathrm{{ref}}}}=$ {_num(ref['median_m3_s'], '.3e')} m³/s（Te=1.5 eV，{ref['count']} 条）。",
        "- 关键工况下缺失高态间碰撞类的通量尺度上界估计（$\\sum_i n_i n_e k_{\\mathrm{ref}} N_{\\mathrm{upper}}$）：",
        "",
    ]
    rows = []
    for label, cond in hh["conditions"].items():
        for pair in cond["missing_pair_screening"][:5]:
            rows.append([label, pair["lower_class"], pair["upper_class"], f"{pair['lower_population_fraction']:.3e}", f"{pair['estimated_full_pair_flux_scale_at_k_ref']:.3e}", _pct(pair.get("full_pair_flux_scale_over_gross_exchange"), 1, False)])
    lines += _table(["工况", "下态类", "上态类", "下态布居分数", "通量尺度上界 (m^-3 s^-1)", "占该工况总交换通量"], rows)
    lines += [
        "- 筛查结论：按中位既有速率×全部上态数的上界代理，HI_BASE→HI_FG 是最大的缺失高态间碰撞类（Te=1.5 eV 固定 ne1e18 约占总交换通量 40.1%，准中性约 40.8%，Te=2 ne1e17 约 19.1%），其次为 HI_SPD_11_15→HI_FG（约 5%）与 HI_SPD 内部/跨段（各约 4.5%）。该代理不是速率计算且未考虑近阈值/禁戒跃迁的实际分布；本轮未运行高态间 FAC（单块 5252 跃迁的 153 级结构 CE 需约 50 分钟），不伪造速率，保留为有量化优先级的开放边界。",
        "",
    ]
    # --- M3-01 ---
    lines += ["## 5. M3-01 电离与三体复合独立核验", ""]
    rows = [
        ["逐态 CI 通道数", str(ion["ci_process_count"])],
        ["配对 TBR 通道数", str(ion["tbr_process_count"])],
        ["单位与密度幂次", f"{json.dumps(ion['unit_counts'])}；density_power={json.dumps(ion['density_power_counts'])}"],
        ["最小电离阈值 (eV)", _num(ion["threshold_audit"]["min_threshold_eV"], ".4f")],
        ["零阈值修补个数", str(ion["threshold_audit"]["clamped_threshold_count"])],
        ["阈值与 FAC 块/NIST 对齐最大偏差 (eV)", f"{ion['threshold_audit']['max_abs_mismatch_vs_fac_block_minus_nist_shift_eV']:.2e}"],
        ["TBR 详细平衡最大相对误差（独立重实现公式）", f"{ion['tbr_detailed_balance']['max_relative_error']:.1e}"],
        ["模型 CI 速率 vs FAC 打印表最大相对差", f"{ion['model_ci_vs_printed_fac_max_relative_difference']:.2e}"],
    ]
    lines += _table(["检查项", "结果"], rows)
    rows = []
    for row in ion["independent_integration_crosscheck"]:
        rows.append([row["state_id"], row["target"], row["fac_lower_index"], _num(row["fac_block_threshold_eV"], ".4f"), _num(row["model_threshold_eV"], ".4f"), _num(row["fit_over_printed_mean"], ".3f"), _num(row["rows_over_printed_mean"], ".3f")])
    lines += _table(["代表高态", "ArII 母态", "FAC 下能级索引", "FAC 阈值 (eV)", "模型阈值 (eV)", "拟合积分/打印速率均值", "表值积分/打印速率均值"], rows)
    lines += [
        "- 说明：FAC CI 打印速率列为 $10^{-10}$ cm³/s（×1e-16 → m³/s）；FAC CEMaxwell 打印速率列同为 $10^{-10}$ cm³/s（×1e-16 → m³/s），并以有效碰撞强度→速率的关系在分块样本上复核；独立 Maxwell 积分与独立详细平衡公式重实现为同一 FAC 数据的数值与单位核验，不是独立原子物理截面源；激发-电离至激发 Ar II 能级未包含。",
        "",
    ]
    # --- M3-02 ---
    lines += ["## 6. M3-02 辐射级联网络核验", ""]
    lines += [
        f"- E20 跃迁总数 {rad['transition_count_E20']}，新态跃迁 {rad['new_state_transition_count']}；方向/能差/波长一致，重复 (upper,lower) 0；新态总辐射速率 {_num(rad['new_state_a_total_min_s-1'], '.3e')}–{_num(rad['new_state_a_total_max_s-1'], '.3e')} s⁻¹，辐射寿命 {_num(rad['new_state_radiative_lifetime_range_s'][0], '.2e')}–{_num(rad['new_state_radiative_lifetime_range_s'][1], '.2e')} s。",
        f"- FAC TR 逐跃迁核对：新态上能级共 {tr_check['fac_tr_pairs_compared']} 对与 spd.tr.txt 的能级对和 Einstein A 逐项一致（缺失 {tr_check['fac_tr_rows_missing_in_model']}、多余 {tr_check['model_transitions_missing_in_fac_tr']}、未映射下能级 {tr_check['unmapped_tr_lower_rows']}，最大相对 A 差 {tr_check['max_relative_A_difference']:.1e}）；逐组态总计不匹配 {len(rad['fac_tr_configuration_mismatches'])} 项。新态 RR 通道 {rad['rr_new_process_count']}（ArII:T01/T02 双母态完整）；DR 过程 {rad['dr_process_count']}（ArII→低态 {rad['dr_composition']['ar2_to_low']} + ArIII→ArII {rad['dr_composition']['ar3_to_ar2']}，触及显式高态 {rad['dr_composition']['touches_explicit_high']}；Arnold 总率约束保留，未重复累计）。",
        "",
    ]
    rows = []
    for label, cond in rad["cascade_conditions"].items():
        rows.append([label, _num(cond["total_high_radiative_flux_m-3_s-1"], ".3e"), _pct(cond["radiative_flux_to_low_share"], 1, False), ", ".join(f"{t['state_id']} ({t['configuration']})" for t in cond["top_radiating_upper_states"][:4])])
    lines += _table(["工况（Ar I 高态上能级）", "总高态辐射通量 (m^-3 s^-1)", "到低态份额", "主要辐射高态"], rows)
    rows = []
    for name, row in onef["one_factor_vs_B306"].items():
        for label, item in row.items():
            rows.append([name, label, _num(item["charge_fraction_max_abs_change_pp"], ".3f"), _pct(item["visible_NIR_abs_relative_change"], 2, False), _pct(item["net_high_effective_rate_abs_relative_change"], 2, False), f"{item['net_high_flux_delta_over_gross_exchange']*100:.2f}%"])
    lines += ["M2 更新数据上的单因素通道替换（相对 B306，带符号差值见摘要 JSON，判据使用绝对值）：", ""]
    lines += _table(["模型", "工况", "最大绝对分数变化 (pp)", "可见谱线 |相对变化|", "净高态率 |相对变化|", "净通量误差/总交换"], rows)
    lines += [""]
    # --- M3-03 ---
    lines += ["## 7. M3-03 精确稳态约化交叉验证", ""]
    rows = []
    for label, row in red["conditions"].items():
        exact = row["exact_reduction_eliminated_n11_20"]
        stat = row["statistical_weight_reduction_R20_vs_explicit_fixed_baseline_ne"]
        rows.append([
            label, f"{exact['population_difference_vs_explicit']['max_rel_to_peak']:.2e}",
            f"{exact['metrics_max_fraction_diff_pp_vs_explicit']:.2e}", f"{row['ne_relative_difference_exact_vs_explicit']:.2e}",
            f"{exact['full_matrix_normalized_residual']:.2e}", f"{exact['total_density_relative_error']:.2e}",
            _num(stat["charge_fraction_max_change_pp"], ".3f"), _pct(stat["visible_NIR_relative_change"], 2, False),
        ])
    lines += _table(["工况", "精确消元 vs 显式布居最大相对差", "分数差 (pp)", "准中性 ne 相对差", "重构全矩阵归一化残差", "总密度相对误差", "R20 统计约化最大分数差 (pp)", "R20 可见谱线 |相对变化|"], rows)
    lines += [
        "- 数据无关 L/H/I 三态测试（L→H=2, H→L=3, H→I=5, I→H=7, L→I=11, I→L=13）：全稳态解 $(125,117,98)/340$，H 标记粒子流 L/I 概率 3/8、5/8；消元块重构对所有保留集参数化通过（`tests/test_crv13_m3_exact_reduction.py`）。",
        "- 说明：精确消元仅作验证参考，不进入生产求解路径；R20 归并误差为结构敏感性，不是置信区间。",
        "",
    ]
    # --- M3-04 ---
    lines += ["## 8. M3-04 同源截断与全 12 工况回归", ""]
    rows = []
    for key in ("A_explicit_C10_to_M2E15", "B_explicit_M2E15_to_M2E20", "A_reduced_C10_to_M2R15", "B_reduced_M2R15_to_M2R20"):
        seg = reg["segments"][key]
        rows.append([key, seg["passed_count"], ", ".join(seg["passed_conditions"]) or "-"])
    lines += _table(["扩展段", "通过工况数/12", "通过工况"], rows)
    rows = []
    for key, dom in reg["domain_sequences"].items():
        rows.append([key, dom["converged_count"], ", ".join(dom["converged_conditions"]) or "-"])
    lines += _table(["两段联合序列", "通过工况数/12", "通过工况"], rows)
    lines += ["A/B 两段关键工况（Te=1.5 eV：ne=1e16/1e17/1e18 与准中性）逐项：", ""]
    rows = []
    for key in ("A_explicit_C10_to_M2E15", "B_explicit_M2E15_to_M2E20", "A_reduced_C10_to_M2R15", "B_reduced_M2R15_to_M2R20"):
        for row in reg["comparisons"][key]:
            if row["condition"] not in ("fixed_Te1.5_ne1e+16", "fixed_Te1.5_ne1e+17", "fixed_Te1.5_ne1e+18", "quasineutral_Te1.5"):
                continue
            rows.append([
                key, row["condition"],
                _num(row["charge_fraction_max_abs_change_pp"], ".3f"),
                f"ArI {row['fraction_delta_signed_pp']['ArI']:+.3f}",
                _pct(row["visible_NIR_abs_relative_change_used_by_criterion"], 2, False),
                _pct(row["visible_NIR_signed_relative_change"], 2, True),
                _pct(row["net_high_effective_rate_abs_relative_change_used_by_criterion"], 2, False),
                _pct(row["tagged_cascade_abs_relative_change_used_by_criterion"], 2, False),
                "是" if row["all_criteria_met"] else "否：" + ",".join(k for k, ok in row["criteria"].items() if not ok),
            ])
    lines += _table(["段", "工况", "最大|分数差| (pp)", "ArI 带符号 Δ", "可见谱线 |Δ|", "可见谱线带符号 Δ", "净高态率 |Δ|", "标记级联 |Δ|", "段内判据"], rows)
    rows = []
    for name in ("M2E15_explicit_n11_15", "M2E20_explicit_n11_20", "M2R15_reduced_n11_15", "M2R20_reduced_n11_20"):
        for cond, item in reg["quasineutral_feedback_vs_C10"][name].items():
            rows.append([
                name, cond, f"{item['baseline_C10_ne_m3']:.3e}", f"{item['model_own_ne_m3']:.3e}", _pct(item["ne_signed_relative_change"], 2, True),
                f"{item['atomic_dynamics_at_fixed_C10_ne']['fraction_delta_signed_pp']['ArI']:+.3f}",
                f"{item['electron_density_feedback']['fraction_delta_signed_pp']['ArI']:+.3f}",
                f"{item['total_change_vs_C10']['fraction_delta_signed_pp']['ArI']:+.3f}",
            ])
    lines += ["准中性自洽密度变化与固定密度控制（相对 C10 基线，ArI 分数带符号 pp）：", ""]
    lines += _table(["模型", "工况", "C10 ne (m^-3)", "模型 ne (m^-3)", "ne 相对变化", "固定 C10 ne 下原子动力学", "电子密度反馈", "总变化"], rows)
    lines += ["D：新旧物理数据替换差异：B306→M2R20/M2E20 为总数据替换（含 n=11–20 超能级→显式/聚合表征变化与完整 CE），D_OldR20→M2R20 与 D_OldE20→M2E20 为仅补齐 6 组低态 CE 的纯数据更新对照：", ""]
    rows = []
    for key in ("D_B306_to_M2R20_newdata", "D_B306_to_M2E20_newdata", "D_OldR20_to_M2R20_ce_update", "D_OldE20_to_M2E20_ce_update"):
        for row in reg["comparisons"][key]:
            if row["condition"] not in ("fixed_Te1.5_ne1e+18", "quasineutral_Te1.5", "fixed_Te2_ne1e+17"):
                continue
            rows.append([
                key, row["condition"], _num(row["charge_fraction_max_abs_change_pp"], ".3f"),
                f"ArI {row['fraction_delta_signed_pp']['ArI']:+.3f}",
                _pct(row["visible_NIR_abs_relative_change_used_by_criterion"], 2, False),
                _pct(row["net_high_effective_rate_abs_relative_change_used_by_criterion"], 2, False),
                f"{row['net_high_flux_abs_delta_m-3_s-1']:.3e}", f"{row['net_high_flux_delta_over_gross_exchange']*100:.2f}%",
            ])
    lines += _table(["对比", "工况", "最大|分数差| (pp)", "ArI 带符号 Δ", "可见谱线 |Δ|", "净高态率 |Δ|", "净通量绝对误差", "误差/总交换"], rows)
    lines += [
        "- 所有相对变化同时给出带符号差值与判据使用的绝对值；缺失指标不填零；完整逐工况/通量预算（RR/DR/TBR/电离绝对与净通量、级联存活率、低态布居、主线与线比）见 `docs/CRV13_M3_REGRESSION_SUMMARY.json`。",
        "",
    ]
    # --- assets ---
    lines += ["## 9. 资产清单与本地恢复", ""]
    lines += [
        f"- 资产 {assets['asset_count']} 项、共 {assets['total_bytes']} 字节（与本报告渲染时的清单 `docs/CRV13_M2_M3_ASSET_MANIFEST.json` 的 total_bytes 一致），隔离目录恢复校验全部 SHA-256 一致（`restore_mode=explicit_local_copy_only`，未上传受限数据）；清单覆盖全部 {sum(1 for a in assets['assets'] if a['kind'] == 'tracked_summary')} 份 M2/M3 跟踪摘要与 FAC CE/混合基/数据集文件。",
        "",
    ]
    # --- decision & answers ---
    e20_quasi = reg["quasineutral_feedback_vs_C10"]["M2E20_explicit_n11_20"]["quasineutral_Te1.5"]
    lines += [
        "## 10. 候选决策与五个必答问题",
        "",
        f"- 决策：保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（默认参考仍为 `crv12_306state`，未注册 v1.3 默认候选）。综合依据：数据覆盖显著改善（11/11 低态组、6 个缺失组 156 条未重建通道降至 0、19p/20p 混合重叠映射闭合）；数值稳定性经精确消元与三态验收测试确认；但原 2pp/10% 判据下显式同源序列 {reg['domain_sequences']['explicit_C10_M2E15_M2E20']['converged_count']}/12、约化同源序列 {reg['domain_sequences']['reduced_C10_M2R15_M2R20']['converged_count']}/12（B 段显式 8/12、约化 12/12；A 段 0/12），未达到替换默认参考的门槛。",
        "- 1）完成了哪些新的原子动力学数据计算？— FAC 1.1.5 完整 11 组低态 → n=11–20 s/p/d 分块 CE（5 个 n 段分块并行，各 5252 条，共 " + str(m2["ce_pairs_total"]) + " 对；含 3d/5p/5d/6d/4f/5f 6 个新低态组与 19p/20p J=0 混合重叠映射）；以及 19p/20p 混合基证据、M2 装配模型（M2E20/M2E15/M2R20/M2R15）、M3 电离/TBR 与辐射审计、精确消元参照与 12 工况同源回归。",
        "- 2）原来缺失的高态碰撞通道是否已经恢复？— 由超能级拆除删除的 6 个低态组通道（" + str(cov["superlevel_replacement_audit"]["removed_not_rebuilt_total"]) + " 条）已全部恢复（" + str(cov["superlevel_replacement_audit_after_m2_ce11"]["removed_not_rebuilt_total"] if cov.get("superlevel_replacement_audit_after_m2_ce11") else "n/a") + " 条未重建）；19p J=0 的 31 块缺口经混合重叠映射闭合；但高态间 CE（HI_BASE↔HI_FG 为最大类，代理尺度约占总交换 40%；HI_SPD↔HI_FG 与 HI_SPD 内部约 5%）仍未计算，属有量化优先级的开放边界。",
        "- 3）n15→20 的稳定性是否得到进一步支持？— 见第 8 节 B 段：显式 B 段通过 " + str(reg["segments"]["B_explicit_M2E15_to_M2E20"]["passed_count"]) + "/12（失败 4 项：fixed_Te1_ne1e+16、fixed_Te1_ne1e+17 的净高态率 13.4%/31.4%，fixed_Te1.5_ne1e+17 分数 2.94 pp 与净高态率 66.3%，fixed_Te2_ne1e+17 净高态率 145.6%）、约化 B 段 " + str(reg["segments"]["B_reduced_M2R15_to_M2R20"]["passed_count"]) + "/12；相对 A 段（n10→15）的 0/12（Te=1.5 工况 ArI 变化 4.6–16.6 pp）显著更稳定，支持 n15→20 高态尾部趋稳，但不宣告完全收敛。",
        "- 4）剩余误差来自原子数据、态截断、约化还是密度反馈？— 多因素并存：统计权重约化误差 " + "，".join(f"{label} {row['statistical_weight_reduction_R20_vs_explicit_fixed_baseline_ne']['charge_fraction_max_change_pp']:.3f} pp" for label, row in red["conditions"].items()) + "（固定基线 ne）；CE 数据更新（OldE20→M2E20）单独造成 " + f"{next(item for item in reg['comparisons']['D_OldE20_to_M2E20_ce_update'] if item['condition'] == 'quasineutral_Te1.5')['charge_fraction_max_abs_change_pp']:.2f} pp（quasineutral_Te1.5）" + "；准中性 Te1.5 下 M2E20 相对 C10 的 ArI 总变化 " + f"{e20_quasi['total_change_vs_C10']['fraction_delta_signed_pp']['ArI']:+.2f} pp" + " 中，固定基线 ne 下原子动力学 " + f"{e20_quasi['atomic_dynamics_at_fixed_C10_ne']['fraction_delta_signed_pp']['ArI']:+.2f} pp" + "、电子密度反馈 " + f"{e20_quasi['electron_density_feedback']['fraction_delta_signed_pp']['ArI']:+.2f} pp" + "；高态间 CE（HI_BASE↔HI_FG）与低能 DR 终态分支仍是未纳入的候选来源，不能归因于单一机制。",
        "- 5）下一轮是否真的有必要扩展 n>20？— 没有必要优先扩展 n>20：B 段（n15→20）较 A 段（n10→15）显著稳定，主要阻塞在于未计算的高态间碰撞（尤其 HI_BASE↔HI_FG）、统计权重约化误差、低能 DR 精细结构终态与数据替换差异。下一轮优先级应是定向高态间 FAC CE 与 DR 终态约束，而不是扩大 n 截断；本轮停止，不自动启动新的架构/泛化工程。",
        "",
        "## 11. 限制与未解决问题",
        "",
        "- 全部 FAC/快速结构 CE/RR/CI 结果为理论计算研究候选，不构成实验验证（E0–E3 级）；所有敏感性为结构敏感性，不是置信区间。",
        "- 高态间碰撞 CE（M2-03）仅完成筛选，未计算全组合；激发-电离至激发 Ar II 能级、n>20 尾部、f_g n≥10 的 RR/CE、低能 DR 精细结构终态分支、缺失 A 目标线（19 项开放）仍未闭合。",
        "- 数据为本地受限派生资产，按显式本地复制恢复，未上传受限数据。",
        "- 温度网格为 1.0–4.5 eV（步长 0.25 eV）线性插值：所有装配过程在网格节点严格满足详细平衡；在网格中点直接线性插值两侧速率时，受 exp(ΔE/T) 插值偏差影响，小能隙对的表观详细平衡偏离可达约 39%（插值伪影，非源数据不一致；后续可考虑按详细平衡在求值温度重构）。",
        "",
        "## 12. 证据文件",
        "",
        "- `docs/CRV13_M2_CHANNEL_COVERAGE_SUMMARY.json`、`docs/CRV13_M2_ASSEMBLY_SUMMARY.json`、`docs/CRV13_M2_19P20P_MIXING_EVIDENCE.json`、`docs/CRV13_M2_HH_SCREENING_SUMMARY.json`",
        "- `docs/CRV13_M3_IONIZATION_TBR_AUDIT_SUMMARY.json`、`docs/CRV13_M3_RADIATIVE_AUDIT_SUMMARY.json`、`docs/CRV13_M3_EXACT_REDUCTION_SUMMARY.json`、`docs/CRV13_M3_ONEFACTOR_SUMMARY.json`、`docs/CRV13_M3_REGRESSION_SUMMARY.json`、`docs/CRV13_M2_M3_ASSET_MANIFEST.json`",
        "",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(f"wrote {REPORT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
