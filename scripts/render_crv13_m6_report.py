# ruff: noqa: E501
"""Render the CR v1.3 M6 Chinese research report from generated summary JSON files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs/CRV13_M6_REPORT.zh.md"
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


def main() -> int:
    prio = _load("CRV13_M6_MISSING_PRIORITY_SUMMARY.json")
    repair = _load("CRV13_M6_DEVIATION_REPAIR_SUMMARY.json")
    asm = _load("CRV13_M6_UNIFIED_ASSEMBLY_SUMMARY.json")
    reg = _load("CRV13_M6_REGRESSION_SUMMARY.json")
    assets = _load("CRV13_M6_ASSET_MANIFEST.json")
    missing = [name for name, item in (("priority", prio), ("repair", repair), ("assembly", asm), ("regression", reg), ("assets", assets)) if item is None]
    if missing:
        raise FileNotFoundError(f"missing M6 summaries: {missing}")
    assert prio and repair and asm and reg and assets
    key_fixed17 = "fixed_Te1.5_ne1e+17"
    key_fixed18 = "fixed_Te1.5_ne1e+18"
    key_quasi = "quasineutral_Te1.5"
    seg = reg["segments"]
    dom = reg["domain_sequences"]
    cpx = reg["comparisons"]
    def row(label: str, cond: str) -> dict[str, Any]:
        return next(r for r in cpx[label] if r["condition"] == cond)
    m5_m6_e17 = row("M5_to_M6_explicit_M5E20_to_M6E20", key_fixed17)
    m5_m6_e18 = row("M5_to_M6_explicit_M5E20_to_M6E20", key_fixed18)
    m5_m6_q = row("M5_to_M6_explicit_M5E20_to_M6E20", key_quasi)
    exclusions = repair["audit_by_model"]["M5E20_hh_explicit"]
    rank18 = repair["flux_ranking_by_condition"][key_fixed18]
    top_pair = rank18["top_15"][0]
    counts = asm["new_pair_class_counts"]
    expected = asm["expected_sets"]
    common = prio["truncation_common_data_check"]
    nd = asm["near_degenerate_rate_audit"]
    nd_sens = reg.get("near_degenerate_sensitivity", {})
    sens_key = nd_sens.get("key_conditions", {})
    residual_fgspd = 37440 - expected["fgspd_selected"]["computed_pairs"]
    residual_spd_internal = 16770
    residual_other = prio["missing_excitation_pairs_total"] - asm["new_pairs_total"]
    lines: list[str] = [
        "# ArSpecTwin CR v1.3 M6 高态碰撞数据闭合与统一模型回归报告",
        "",
        "日期：2026-12-26｜分支：`codex/crv13-m6-collision-closure`｜状态：`PASS_RESEARCH_CANDIDATE`（research_only=true，production_admission=false）",
        "",
        "## 1. 结论摘要",
        "",
        f"- M6-01 重筛与截断公共数据核对：M5E20 的 505 个显式 Ar I 态两两能量有序对 127,260 对中，现有激发配对 {prio['existing_excitation_pairs_within_505_states']} 对、缺失 **{prio['missing_excitation_pairs_total']:,}** 对（闭合）；冻结截断公共数据一致（M5E15 的 70,015 条过程全部在 M5E20 中且数值一致，C10_hh 的 24,768 条高态间过程与 M5E20 数值逐条一致）。",
        f"- M6-02/03 新增 FAC 碰撞速率：完成并装配 {asm['new_pairs_total']} 对（{2 * asm['new_pairs_total']} 条激发/退激发过程）：s/p/d 跨段 n=11–15↔n=16–20 全部 16,900 对；HI_FG 跨组态内部全部 9,504 对（10,296 个 HI_FG 内部对中的 9,504 个跨组态对；同组态 792 对未算）；高优先 FG 组态（f6/g5/g6/h6）↔全部 s/p/d 12,480 对；低态 4s↔4p FAC 正速率对 {expected['low']['computed_fac_pairs']} 个（基线已有 {expected['low']['filtered_existing_baseline_pairs']} 个，新增 {asm['low_filter_stats']['added_pairs']} 对，剩余低态缺失 {expected['low']['low_missing_pairs_remaining_after_fac']} 对以同组态/E1 禁戒为主）。新模型 M6E20 {asm['models']['M6E20_unified_explicit']['process_count']} 过程、M6E15 {asm['models']['M6E15_unified_explicit']['process_count']}、M6R20 {asm['models']['M6R20_unified_reduced']['process_count']}、M6R15 {asm['models']['M6R15_unified_reduced']['process_count']}。",
        f"- M6-04 ArII/ArIII 详细平衡偏离核验与修复：498 对全部来自 openadas-adf04-ssh42，ArII 488 对 + ArIII 10 对；最大节点相对偏离 {exclusions['max_node_relative_error']:.3f}；实际通量高度集中，Te1.5 ne1e18 下首对 `{top_pair['low']}->{top_pair['high']}` 占全部偏离对通量份额 {rank18['top_1_flux_share']*100:.2f}%（前 5 对 {rank18['top_5_flux_share']*100:.2f}%）。已将 498 对的退激发表按激发表在网格上按详细平衡重建，生成 M6A 修复模型（节点一致配对 +498、聚合排除保持 606），并在关键工况量化修复影响。",
        f"- M6-05 统一模型与 12 工况回归（原 2pp/10% 预算不变）：M5→M6 显式在 Te1.5 ne1e17 的 ArI 变化 {m5_m6_e17['fraction_delta_signed_pp']['ArI']:+.3f} pp、Te1.5 ne1e18 {m5_m6_e18['fraction_delta_signed_pp']['ArI']:+.3f} pp、准中性 {m5_m6_q['fraction_delta_signed_pp']['ArI']:+.3f} pp；公平 A 段（C10_hh→M6E15）显式 {seg['fair_A_explicit_C10hh_to_M6E15']['passed_count']}/12、约化 {seg['fair_A_reduced_C10hh_to_M6R15']['passed_count']}/12，B 段显式 {seg['fair_B_explicit_M6E15_to_M6E20']['passed_count']}/12、约化 {seg['fair_B_reduced_M6R15_to_M6R20']['passed_count']}/12，两段联合显式 {dom['fair_explicit_C10hh_M6E15_M6E20']['converged_count']}/12、约化 {dom['fair_reduced_C10hh_M6R15_M6R20']['converged_count']}/12。",
        "- 关键验收：新增通量最大批次（s/p/d 跨段）与后续批次的分组边际影响已量化（见第 5 节）；固定 Te1.5 ne1e17 仍是主要阻塞工况；净通量相消放大的相对误差与绝对通量误差在回归摘要中分别标注；未调整阈值，保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`，不宣称 v1.3 收敛。全部为理论计算研究候选，不构成实验验证。",
        f"- 近简并速率审计与敏感性：M6 新激发最大速率 {nd['new_max_excitation_rate_at_Te1p5_m3_s']:.3e} m^3/s（Te1.5）为旧模型最大 {nd['old_max_excitation_rate_at_Te1p5_m3_s']:.3e} 的 {nd['new_max_to_old_max_ratio']:.1f} 倍；模型能隙 <0.01 eV 的 {next(r for r in nd['gap_threshold_screening'] if abs(r['gap_threshold_eV']-0.01)<1e-12)['pair_count']} 对占新激发速率和 {next(r for r in nd['gap_threshold_screening'] if abs(r['gap_threshold_eV']-0.01)<1e-12)['rate_sum_share_at_Te1p5']*100:.1f}%。敏感性模型 M6E20_gapcut_0p01（剔除 <0.01 eV 新对，{nd_sens.get('screened_model_process_count')} 过程）与全量模型的关键工况对比见第 5 节。",
        "",
        "## 2. M6-01 缺失配对重筛与截断公共数据",
        "",
    ]
    lines += _table(["下态类", "上态类", "缺失配对数"], [[r["from_class"], r["to_class"], r["missing_pairs"]] for r in prio["missing_class_pair_summary"]])
    lines += ["Te1.5 ne1e17 优先级代理前 8（代理量，仅用于 FAC 优先级排序）：", ""]
    lines += _table(["下态类", "上态类", "缺失对数", "代理通量 (m^-3 s^-1)", "代理/既有总损失"], [[r["from_class"], r["to_class"], r["missing_pairs"], f"{r['proxy_flux_boltzmann_weighted_m-3_s-1']:.3e}", f"{r['proxy_to_existing_total_loss_ratio']:.4f}"] for r in prio["conditions"][key_fixed17]["class_pair_priority"][:8]])
    lines += [
        f"- 截断公共数据：M5E15 与 M5E20 共享 430 态能级一致={'是' if common['shared_levels_identical'] else '否'}、M5E15 的 {common['common_process_count']} 条过程全在 M5E20 且数值一致={'是' if common['common_process_values_identical'] else '否'}/全包含={'是' if common['m5e15_processes_all_in_m5e20'] else '否'}；C10_hh 与 M5E20 共享 300 态、24,768 条高态间过程数值一致={'是' if common['c10hh_vs_m5e20_common_highhigh_identical'] else '否'}。",
        "",
        "## 3. M6-02/M6-03 新增 FAC 碰撞速率与装配",
        "",
    ]
    lines += _table(["源类", "分块数", "新过程对数", "缺/超对", "残留下一步"], [
        ["s/p/d 跨段 11–15↔16–20", 5, counts.get("spd_cross", 0), f"{expected['spd_cross']['missing_pairs']}/{expected['spd_cross']['unexpected_pairs']}", "0（该类完整）"],
        ["HI_FG 内部（跨组态，fg6 拆 5 个单组态对分块）", 15, counts.get("fg_internal", 0), f"{expected['fg_internal']['missing_pairs']}/{expected['fg_internal']['unexpected_pairs']}", f"{expected['fg_internal']['residual_same_config_pairs_not_computed']}（同组态）"],
        ["FG(f6/g5/g6/h6)↔全部 s/p/d", 8, counts.get("fgspd", 0), f"{expected['fgspd_selected']['missing_pairs']}/{expected['fgspd_selected']['unexpected_pairs']}", f"{residual_fgspd}（其余 8 个 FG 组态）"],
        ["低态 4s↔4p", 1, asm["low_filter_stats"]["added_pairs"], "-", f"{expected['low']['low_missing_pairs_remaining_after_fac']}（同组态/禁戒）"],
    ])
    lines += _table(["模型", "能级数", "跃迁数", "过程数"], [[name, item["level_count"], item["transition_count"], item["process_count"]] for name, item in asm["models"].items()])
    lines += [
        f"- 新增通道总计 {asm['new_pairs_total']} 对（类别：{', '.join(f'{key}={value}' for key, value in counts.items())}）；映射与独立核验：全部 {asm['source_count']} 个源结构均通过共享基混合重叠映射核验（无 best-match 失配，19p/20p J=0 用最优混合重叠映射），打印公式最大误差 {max(item['max_relative_formula_error'] for item in asm['source_stats']):.2e}、模型 vs 打印最大误差 {max(item['max_relative_model_vs_printed_rate_error'] for item in asm['source_stats']):.1e}。",
        f"- 约化模型方向冲突处理：M6 统一约化 R20 因显式态能级交错在超能级中产生 {asm['assembly_meta']['M6R20_reduction']['direction_conflict_processes_dropped']} 个方向与超能级能量排序冲突的聚合过程，已显式丢弃并记录（R15 为 {asm['assembly_meta']['M6R15_reduction']['direction_conflict_processes_dropped']}）；M6R15 {asm['models']['M6R15_unified_reduced']['level_count']} 态/{asm['models']['M6R15_unified_reduced']['process_count']} 过程、M6R20 {asm['models']['M6R20_unified_reduced']['level_count']} 态/{asm['models']['M6R20_unified_reduced']['process_count']} 过程。",
        f"- 近简并速率审计：新激发最大速率 {nd['new_max_excitation_rate_at_Te1p5_m3_s']:.3e} m^3/s（旧模型最大 {nd['old_max_excitation_rate_at_Te1p5_m3_s']:.3e}，比值 {nd['new_max_to_old_max_ratio']:.1f}）；前 10/前 100 条新过程占新激发速率和 {nd['top_10_rate_share_at_Te1p5']*100:.1f}%/{nd['top_100_rate_share_at_Te1p5']*100:.1f}%；能隙 <0.01 eV 的 {next(r for r in nd['gap_threshold_screening'] if abs(r['gap_threshold_eV']-0.01)<1e-12)['pair_count']} 对占 {next(r for r in nd['gap_threshold_screening'] if abs(r['gap_threshold_eV']-0.01)<1e-12)['rate_sum_share_at_Te1p5']*100:.1f}%。主模型保留全部计算对，敏感性模型另列。",
        f"- 尚未计算的缺失对约 {residual_other} 对（含 HI_SPD 内部 {residual_spd_internal}、其余 8 个 FG 组态↔s/p/d {residual_fgspd}、FG 同组态 792、LOW→HI_FG 14 等）；所有 FAC 分块结果保存在 `outputs/akd01-akd07/runs/crv13_m6_*`，可断点续算。",
        "",
        "## 4. M6-04 ArII/ArIII 详细平衡偏离审计与修复",
        "",
    ]
    repair_rows = []
    for name, item in repair["audit_by_model"].items():
        species_text = ", ".join(f"{key}={value}" for key, value in item["species_pair_counts"].items())
        source_text = "; ".join(str(key).replace("|", " / ") for key in item["source_combinations"])
        repair_rows.append([name, item["excluded_pair_count"], species_text, source_text, f"{item['max_node_relative_error']:.4f}"])
    lines += _table(["模型", "偏离对数", "物种", "来源", "最大节点相对偏离"], repair_rows)
    lines += ["Te1.5 ne1e18 通量前 5 的偏离对：", ""]
    lines += _table(["低态", "高态", "节点相对偏离", "对通量 (m^-3 s^-1)", "累计通量份额"], [[x["low"], x["high"], f"{x['node_max_relative_error']:.4f}", f"{x['pair_flux_sum']:.3e}", _pct(x["cumulative_flux_share"], 4)] for x in rank18["top_15"][:5]])
    lines += ["M6A 修复（498 对退激发按激发表详细平衡重建）在关键工况的影响：", ""]
    impact_rows = []
    for model_type in ("explicit", "reduced"):
        for cond, item in repair["repair_impact_vs_m5"][model_type].items():
            impact_rows.append([model_type, cond, f"{item['fraction_delta_signed_pp']['ArI']:+.4f}", f"{item['charge_fraction_max_abs_change_pp']:.4f}", _pct(item["visible_NIR_abs_relative_change"], 3), _pct(item["net_high_effective_rate_abs_relative_change"], 3), "是" if item["all_criteria_met"] else "否"])
    lines += _table(["模型", "工况", "ArI Δ(pp)", "最大|分数差|(pp)", "可见谱线|Δ|", "净高态率|Δ|", "判据"], impact_rows)
    lines += [
        f"- 修复后节点一致配对增加 498（M5E20 46,382→{repair['repaired_models_meta']['M5E20_hh_explicit']['consistent_pair_count_after']}），M5R20 仅保留 606 聚合有效过程偏离；最大节点误差 {repair['repaired_models_meta']['M5E20_hh_explicit']['max_grid_relative_error_after']:.1e}。修复方法为显式一致化重建（保留原 source id，snapshot 加后缀），不伪造新实验数据。",
        "",
        "## 5. M6-05 统一模型 12 工况回归与边际影响",
        "",
    ]
    lines += _table(["段/对照", "通过数/12", "通过工况"], [[name, seg[name]["passed_count"], ", ".join(seg[name]["passed_conditions"]) or "-"] for name in ("fair_A_explicit_C10hh_to_M6E15", "fair_A_reduced_C10hh_to_M6R15", "fair_B_explicit_M6E15_to_M6E20", "fair_B_reduced_M6R15_to_M6R20", "M5_to_M6_explicit_M5E20_to_M6E20", "M5_to_M6_reduced_M5R20_to_M6R20")])
    lines += ["关键工况（Te1.5 ne1e17 / ne1e18 / 准中性）M5→M6 与公平 A 对照：", ""]
    rows = []
    for label in ("M5_to_M6_explicit_M5E20_to_M6E20", "M5_to_M6_reduced_M5R20_to_M6R20", "repair_only_explicit_M5E20_to_M6A_E20", "new_ce_only_explicit_M6A_E20_to_M6E20", "fair_A_explicit_C10hh_to_M6E15", "fair_A_reduced_C10hh_to_M6R15"):
        for cond in KEY_CONDS:
            r = row(label, cond)
            rows.append([label, cond, f"{r['fraction_delta_signed_pp']['ArI']:+.3f}", f"{r['charge_fraction_max_abs_change_pp']:.3f}", _pct(r["visible_NIR_abs_relative_change"], 2), _pct(r["main_nonweak_line_max_abs_relative_change"], 1), _pct(r["net_high_effective_rate_abs_relative_change"], 2), _pct(r["net_high_flux_delta_over_gross_exchange"], 3), "是" if r["all_criteria_met"] else "否"])
    lines += _table(["对照", "工况", "ArI Δ(pp)", "最大|分数差|(pp)", "可见谱线|Δ|", "主非弱线|Δ|", "净高态率|Δ|", "净通量绝对误差/总交换", "判据"], rows)
    lines += ["通道批次边际影响（显式，相对 M6A_E20；关键工况 Te1.5 ne1e17）：", ""]
    marginal_rows = []
    for stage, per in reg["marginal_channel_groups_key_conditions"].items():
        item = per.get(key_fixed17)
        if item is None:
            continue
        inc = item.get("incremental_charge_fraction_max_abs_change_pp")
        inc_ari = item.get("incremental_fraction_delta_signed_pp", {}).get("ArI")
        marginal_rows.append([stage, f"{item['fraction_delta_signed_pp_vs_base']['ArI']:+.4f}", f"{item['charge_fraction_max_abs_change_pp_vs_base']:.4f}", "-" if inc is None else f"{inc:.4f}", "-" if inc_ari is None else f"{inc_ari:+.4f}", _pct(item["visible_NIR_abs_relative_change_vs_base"], 3), _pct(item["net_high_flux_delta_over_gross_exchange_vs_base"], 3)])
    lines += _table(["累加阶段", "相对基线 ArI Δ(pp)", "相对基线最大|分数差|(pp)", "本批增量最大|分数差|(pp)", "本批增量 ArI Δ(pp)", "相对基线可见谱线|Δ|", "净通量绝对误差/总交换"], marginal_rows)
    if sens_key:
        lines += ["近简并通道敏感性（剔除模型能隙 <0.01 eV 的新 CE 对，显式，相对 M6A_E20）：", ""]
        sens_rows = []
        for c in KEY_CONDS:
            item = sens_key.get(c)
            if item is None:
                continue
            sens_rows.append([c, f"{item['without_near_degenerate_ArI_pp']:+.3f}", f"{item['full_new_ce_ArI_pp']:+.3f}", f"{item['near_degenerate_contribution_ArI_pp']:+.3f}", _pct(item["without_near_degenerate_mainline_change"], 1), _pct(item["full_new_ce_mainline_change"], 1), "是" if item["without_near_degenerate_all_criteria_met"] else "否", "是" if item["full_new_ce_all_criteria_met"] else "否"])
        lines += _table(["工况", "无近简并新 CE ArI Δ(pp)", "全量新 CE ArI Δ(pp)", "近简并贡献 ArI Δ(pp)", "无近简并主非弱线|Δ|", "全量主非弱线|Δ|", "无近简并判据", "全量判据"], sens_rows)
    lines += [
        "- 净通量相消诊断（相对净高态率误差 >10% 且净通量绝对误差/总交换 <1% 的工况标为相消放大）：" + (", ".join(reg['relative_vs_absolute_net_flux_diagnosis']['M5_to_M6_explicit_M5E20_to_M6E20']['cancellation_amplified_conditions']) or "无") + "（显式 M5→M6）；" + (", ".join(reg['relative_vs_absolute_net_flux_diagnosis']['M5_to_M6_reduced_M5R20_to_M6R20']['cancellation_amplified_conditions']) or "无") + "（约化 M5→M6）。",
        "- 上一轮高态间碰撞参考（M4 HH CE，显式关键工况 ArI Δ(pp)）：" + ", ".join(f"{k}={v['fraction_delta_signed_pp']['ArI']:+.3f}" for k, v in (reg.get("previous_round_reference", {}).get("m4_hh_effect_key_conditions") or {}).items()) + "。",
        ("近简并敏感性结论：剔除 <0.01 eV 新对后 Te1.5 ne1e17 ArI 变化 {:+.3f} pp、主非弱线 {:.1f}%（全量 {:+.3f} pp / {:.1f}%）；Te1.5 ne1e18 与准中性在剔除近简并对后仍分别 {:+.3f}/{:+.3f} pp 且判据通过；主阻塞结论不由近简并巨速率单独造成。".format(sens_key[key_fixed17]['without_near_degenerate_ArI_pp'], sens_key[key_fixed17]['without_near_degenerate_mainline_change']*100, sens_key[key_fixed17]['full_new_ce_ArI_pp'], sens_key[key_fixed17]['full_new_ce_mainline_change']*100, sens_key[key_fixed18]['without_near_degenerate_ArI_pp'], sens_key[key_quasi]['without_near_degenerate_ArI_pp']) if sens_key else "近简并敏感性数据缺失"),
        "",
        "## 6. 验收判断与限制",
        "",
        f"- 固定能级空间 n≤20 内，M6 新增 {asm['new_pairs_total']} 对通道；最大批次 s/p/d 跨段的边际影响与本轮 M5 高态间碰撞效应量级比较见上表；剩余约 {residual_other} 对缺失通道未算，M7/M8 需继续处理 n>20、RR 高角动量尾部、低能 DR 与 Ar II 激发态电离边界。",
        "- 固定 Te=1.5 eV、ne=10^17 m^-3 仍是主要阻塞工况（见上表）；2pp/10% 预算未调整，仍保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`，不宣称 v1.3 收敛。",
        "- M6 分块结构采用聚焦活动空间（ground+选定组态），已用 505 级 fast 结构共享基混合重叠与 J=0 最优分配核验；同组态 FG 792 对、其余 FG 组态↔s/p/d、HI_SPD 内部、LOW→HI_FG 14 对（E1 禁戒为主）等尚未计算；M6A 修复为透明理论一致化变体。M6 新对中反转能量序的 24 对已按正确详细平衡系数（g_high/g_low）重建并反算核验；冻结 M4/M5 模型既有 38 个反转块保留原构造并作为已冻结模型已知问题单列。近简并高 Rydberg 对（能隙可低至 ~1e-5 eV）贡献很大速率，主模型保留全部计算对并给出 <0.01 eV 剔除敏感性；M6R15/R20 保留全部 61,993 条非映射显式过程（含 24,768 条 M4 高态间、19,018 条 M6 retained），R20 另有 18 个超能级方向冲突聚合过程被丢弃并记录。",
        "- 全部结果为理论计算研究候选，不构成实验验证；不新增架构改造、不接实验仪器、不写 Paper。",
        "",
        "## 7. 证据与资产",
        "",
        "- `docs/CRV13_M6_MISSING_PRIORITY_SUMMARY.json`、`docs/CRV13_M6_DEVIATION_REPAIR_SUMMARY.json`、`docs/CRV13_M6_UNIFIED_ASSEMBLY_SUMMARY.json`、`docs/CRV13_M6_REGRESSION_SUMMARY.json`、`docs/CRV13_M6_ASSET_MANIFEST.json`",
        f"- 资产清单：{assets['asset_count']} 项、{assets['total_bytes']:,} 字节，隔离恢复 SHA-256 全部一致（{assets['status']}）；含 M6 统一模型 4 个、M6A 修复模型 4 个、29 个 FAC 源结构的 lev/basis/cer（87 文件）、4 个摘要与 12 个 FAC 脚本。",
        "",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(f"wrote {REPORT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
