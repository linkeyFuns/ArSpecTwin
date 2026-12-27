# ruff: noqa: E501
"""Render the CR v1.3 M5 Chinese research report from generated summary JSON files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs/CRV13_M5_REPORT.zh.md"
KEY_CONDS = ("fixed_Te1.5_ne1e+16", "fixed_Te1.5_ne1e+17", "fixed_Te1.5_ne1e+18", "quasineutral_Te1.5")


def _load(name: str) -> dict[str, Any] | None:
    path = ROOT / "docs" / name
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _table(headers: list[str], rows: list[list[Any]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    lines.append("")
    return lines


def _pct(value: float | None, digits: int = 2) -> str:
    return "n/a" if value is None else f"{value * 100:.{digits}f}%"


def main() -> int:
    fair = _load("CRV13_M5_FAIR_CUTOFF_SUMMARY.json")
    ident = _load("CRV13_M5_LEVEL_IDENTITY_SUMMARY.json")
    corr = _load("CRV13_M5_CORRECTED_ASSEMBLY_SUMMARY.json")
    exact = _load("CRV13_M5_EXACT_REDUCTION_M4_SUMMARY.json")
    db = _load("CRV13_M5_DETAILED_BALANCE_M4_SUMMARY.json")
    dr = _load("CRV13_M5_DR_AUDIT_M4_SUMMARY.json")
    assets = _load("CRV13_M5_ASSET_MANIFEST.json")
    missing = [name for name, item in (("fair", fair), ("identity", ident), ("corrected", corr), ("exact", exact), ("double_balance", db), ("dr", dr), ("assets", assets)) if item is None]
    if missing:
        raise FileNotFoundError(f"missing M5 summaries: {missing}")
    assert fair and ident and corr and exact and db and dr and assets
    seg = fair["segments"]
    dom = fair["domain_sequences"]
    key_fair = fair["fair_vs_old_A"]
    fair_a_rows = {r["condition"]: r for r in fair["comparisons"]["fair_A_explicit_C10hh_to_M5E15"]}
    fair_a_fixed = fair_a_rows["fixed_Te1.5_ne1e+18"]
    ex_explicit = db["pairing_info"]["M5E20_hh_explicit"]["excluded_by_category"]
    ex_reduced = db["pairing_info"]["M5R20_hh_reduced"]["excluded_by_category"]
    ex_explicit_text = ", ".join(f"{k}={v}" for k, v in ex_explicit.items())
    ex_reduced_text = ", ".join(f"{k}={v}" for k, v in ex_reduced.items())
    lines: list[str] = [
        "# ArSpecTwin CR v1.3 M5 公平截断对照、能级身份混合证据与修正模型审计报告",
        "",
        "日期：2026-12-26｜分支：`codex/crv13-m5-fair-cutoff-identity-audit`｜状态：`PASS_RESEARCH_CANDIDATE`（research_only=true，production_admission=false）",
        "",
        "## 1. 结论摘要",
        "",
        f"- M5-01 公平截断对照：构造 `C10_n10_hh_fair`（注册 C10 + 与 M4/M5 完全相同的 {fair['c10_hh_construction']['m4_hh_process_count']} 条高态间 CE 过程，{fair['c10_hh_construction']['m4_hh_pair_count']} 对，端点 230 态能级完全一致），在 12 工况原 2pp/10% 判据下重跑。显式 A 段（C10_hh→M5E15）通过 {seg['fair_A_explicit_C10hh_to_M5E15']['passed_count']}/12（原 C10 无高态间碰撞对照 0/12），约化 A 段 {seg['fair_A_reduced_C10hh_to_M5R15']['passed_count']}/12（原对照 0/12）；公平 B 段显式 {seg['fair_B_explicit_M5E15_to_M5E20']['passed_count']}/12、约化 {seg['fair_B_reduced_M5R15_to_M5R20']['passed_count']}/12；公平两段联合显式/约化均 {dom['fair_explicit_C10hh_M5E15_M5E20']['converged_count']}/12。原 C10→M4E15 的 0/12 确实混入了碰撞数据更新：公平 A 与旧 A 的 ArI 差在 Te1.5 ne1e18 为 {key_fair['fixed_Te1.5_ne1e+18']['explicit_fair_minus_old_ArI_pp']:+.3f} pp、准中性为 {key_fair['quasineutral_Te1.5']['explicit_fair_minus_old_ArI_pp']:+.3f} pp。",
        f"- M5-02 能级身份与混合证据：对全部 8 个实际源结构及 3 个补充 split 结构（共 11 个结构）完成 FAC BasisTable 混合系数与 fast 结构（507 行 = 505 个 Ar I 束缚能级 + 2 个 Ar II 母态行）的基函数重叠核验。发现原 M4 能量排序映射在 split group-2 互换了两个近简并 9g J=8 态（`ArI:CRV11_G9_tj8_r2/r3`；chunk2/3 实际源紧凑指数 70/71，补充 chunk1 split 为 68/69；原自重叠约 0.19，混合系数最优重叠约 0.98）；按结构自动检测互换修正后全部 11 个结构映射失配 0、双射成立，38 个跨序翻转块端点身份全部核验通过。修正装配 M5E20/M5E15/M5R20/M5R15 仅改变 96 对/192 条过程（最大速率变化 {max(item['max_relative_rate_change_old_vs_corrected'] for item in corr['old_vs_corrected_diff'].values())*100:.1f}%），其余 12,288 对与 M4 逐字节一致，冻结 M4 摘要/模型未改。",
        f"- 独立速率核验：8 个源打印速率公式最大相对误差 {max(item['max_relative_formula_error'] for item in ident['formula_checks']):.2e}、模型插值 vs 打印速率最大误差 {max(item['max_relative_model_vs_printed_rate_error'] for item in ident['formula_checks']):.1e}；同结构 bf/fb 参数顺序结果块集合完全一致、速率总绝对差/参考 {min(item['comparison']['total_abs_diff_over_total_reference'] for item in ident['direction_checks'] if item['comparison']['common_pairs']>0)*100:.2f}%–{max(item['comparison']['total_abs_diff_over_total_reference'] for item in ident['direction_checks'] if item['comparison']['common_pairs']>0)*100:.2f}%（弱块最大相对差可达 15–35%）；chunk1 全结构（167 级）vs 分组子结构（71 级）3168/3168 对全覆盖，最大相对差中位 {ident['chunk1_cross_structure_rate_check']['comparison']['median_max_rel_diff_over_grid']*100:.2f}%、总绝对差/参考 {ident['chunk1_cross_structure_rate_check']['comparison']['total_abs_diff_over_total_reference']*100:.2f}%、p95 {ident['chunk1_cross_structure_rate_check']['comparison']['p95_max_rel_diff_over_grid']*100:.1f}%。",
        f"- M5-03 M4 修正模型审计：精确消元 vs 显式最大相对布居差 {max(r['exact_reduction_eliminated_n11_20']['population_difference_vs_explicit']['max_rel_to_peak'] for r in exact['conditions'].values()):.2e}、分数差 {max(r['exact_reduction_eliminated_n11_20']['metrics_max_fraction_diff_pp_vs_explicit'] for r in exact['conditions'].values()):.2e} pp；详细平衡重建一致配对显式 {db['pairing_info']['M5E20_hh_explicit']['consistent_pair_count']}（较 M2 +{db['m2_vs_m4_comparison']['M5E20_hh_explicit']['added_consistent_pairs']}）、约化 {db['pairing_info']['M5R20_hh_reduced']['consistent_pair_count']}（+{db['m2_vs_m4_comparison']['M5R20_hh_reduced']['added_consistent_pairs']}），排除 498 / 606 聚合+498 既有偏离，聚合对重建 0；离网格最大分数差 {db['summary_by_model']['M5E20_hh_explicit']['max_abs_fraction_change_pp_offgrid']:.3f}/{db['summary_by_model']['M5R20_hh_reduced']['max_abs_fraction_change_pp_offgrid']:.3f} pp。DR 审计按物种拆分：M5E20 固定 Te1.5 ne1e18 DR 总通量 {dr['recombination_audit_by_model_condition']['M5E20_hh_explicit']['fixed_Te1.5_ne1e+18']['recombination_audit']['mechanism_totals']['DR']:.3e} m^-3 s^-1（ArII→ArI {dr['recombination_audit_by_model_condition']['M5E20_hh_explicit']['fixed_Te1.5_ne1e+18']['recombination_audit']['DR_ArII_to_ArI_flux']:.3e}、ArIII→ArII {dr['recombination_audit_by_model_condition']['M5E20_hh_explicit']['fixed_Te1.5_ne1e+18']['recombination_audit']['DR_ArIII_to_ArII_flux']:.3e}），占总复合 {dr['recombination_audit_by_model_condition']['M5E20_hh_explicit']['fixed_Te1.5_ne1e+18']['recombination_audit']['DR_share_of_total_recombination_flux']*100:.3f}%；准中性 {dr['recombination_audit_by_model_condition']['M5E20_hh_explicit']['quasineutral_Te1.5']['recombination_audit']['mechanism_totals']['DR']:.3e}（份额 {dr['recombination_audit_by_model_condition']['M5E20_hh_explicit']['quasineutral_Te1.5']['recombination_audit']['DR_share_of_total_recombination_flux']*100:.3f}%）。",
        "- 候选决策：保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（默认仍 `crv12_306state`）；M5 修正模型仅作研究候选，不宣称 CR v1.3 收敛，不改默认参考。全部为理论计算研究候选，不构成实验验证。",
        "",
        "## 2. M5-01 公平 n≤10 截断对照",
        "",
    ]
    lines += _table(["模型", "能级数", "跃迁数", "过程数"], [[name, item["levels"], item["transitions"], item["processes"]] for name, item in fair["model_counts"].items()])
    lines += ["与原 M4-05 A 段（C10 无高态间碰撞）对照的 12 工况通过数：", ""]
    seg_names = ("fair_A_explicit_C10hh_to_M5E15", "fair_A_reduced_C10hh_to_M5R15", "old_A_explicit_C10_to_M5E15", "old_A_reduced_C10_to_M5R15", "fair_B_explicit_M5E15_to_M5E20", "fair_B_reduced_M5R15_to_M5R20")
    lines += _table(["段", "通过数/12", "通过工况"], [[name, seg[name]["passed_count"], ", ".join(seg[name]["passed_conditions"]) or "-"] for name in seg_names])
    lines += ["关键工况带符号 ArI 分数变化（pp，旧 A 为 C10 无高态间碰撞，公平 A 为 C10_hh）：", ""]
    rows = []
    for c in KEY_CONDS:
        item = key_fair[c]
        rows.append([c, f"{item['explicit_fair_fraction_delta_signed_pp']['ArI']:+.3f}", f"{item['explicit_old_fraction_delta_signed_pp']['ArI']:+.3f}", f"{item['explicit_fair_minus_old_ArI_pp']:+.3f}", f"{item['reduced_fair_fraction_delta_signed_pp']['ArI']:+.3f}", f"{item['reduced_old_fraction_delta_signed_pp']['ArI']:+.3f}", f"{item['reduced_fair_minus_old_ArI_pp']:+.3f}"])
    lines += _table(["工况", "显式公平 A ArI Δ", "显式旧 A ArI Δ", "显式公平−旧", "约化公平 A ArI Δ", "约化旧 A ArI Δ", "约化公平−旧"], rows)
    hh = next(r for r in fair["comparisons"]["hh_effect_at_C10_C10_to_C10hh"] if r["condition"] == "fixed_Te1.5_ne1e+18")
    hh_q = next(r for r in fair["comparisons"]["hh_effect_at_C10_C10_to_C10hh"] if r["condition"] == "quasineutral_Te1.5")
    lines += [
        f"- 在高态间碰撞数据相同的条件下，n=10→15 截断效应（公平 A，显式 Te1.5 ne1e18）为 ArI {fair_a_fixed['fraction_delta_signed_pp']['ArI']:+.3f} pp、可见谱线 {fair_a_fixed['visible_NIR_abs_relative_change']*100:.2f}%、净高态率 {fair_a_fixed['net_high_effective_rate_abs_relative_change']*100:.2f}%，小于旧 A 的 {next(r for r in fair['comparisons']['old_A_explicit_C10_to_M5E15'] if r['condition']=='fixed_Te1.5_ne1e+18')['fraction_delta_signed_pp']['ArI']:+.3f} pp；但公平 A 仍仅 3/12 通过（固定 Te1.5 ne1e18 电荷分数差 {fair_a_fixed['charge_fraction_max_abs_change_pp']:.3f} pp 仍超 2 pp，主非弱线变化 {fair_a_fixed['main_nonweak_line_max_abs_relative_change']*100:.1f}% 超 10%），说明公平截断误差仍不可忽略，只是旧 A 的 0/12 主要由碰撞数据更新造成（C10 加高态间碰撞本身在 Te1.5 ne1e18 使 ArI {hh['fraction_delta_signed_pp']['ArI']:+.3f} pp、准中性 {hh_q['fraction_delta_signed_pp']['ArI']:+.3f} pp）。",
        "- 公平两段联合序列（C10_hh→M5E15→M5E20 显式与约化）均 {}/12，工况为 {}；不升级默认参考。".format(dom['fair_explicit_C10hh_M5E15_M5E20']['converged_count'], dom['fair_explicit_C10hh_M5E15_M5E20']['converged_conditions']),
        "- 说明：表中 old_A 与 fair_A 使用同一修正目标模型 M5E15/M5R15，仅 C10 是否含高态间碰撞不同；与 M4-05 使用 M4E15/M4R15 的原结果一致到 1e-5 pp 量级。",
        "",
        "## 3. M5-02 能级身份混合系数证据与独立速率核验",
        "",
        f"- 修正装配：M5 修正模型 M5E20 {corr['models']['M5E20_hh_explicit']['level_count']} 态/{corr['models']['M5E20_hh_explicit']['process_count']} 过程、M5E15 {corr['models']['M5E15_hh_explicit']['level_count']}/{corr['models']['M5E15_hh_explicit']['process_count']}、M5R20 {corr['models']['M5R20_hh_reduced']['level_count']}/{corr['models']['M5R20_hh_reduced']['process_count']}、M5R15 {corr['models']['M5R15_hh_reduced']['level_count']}/{corr['models']['M5R15_hh_reduced']['process_count']}；{corr['pairs_total']}/{corr['expected_pairs_total']} 对，无未映射/零速率/重复，38 个跨序块按详细平衡翻转；与冻结 M4 相比仅 {corr['old_vs_corrected_diff']['M5E20_hh_explicit']['changed_pair_count']} 对/{corr['old_vs_corrected_diff']['M5E20_hh_explicit']['changed_process_count']} 条过程变化（最大速率变化 {corr['old_vs_corrected_diff']['M5E20_hh_explicit']['max_relative_rate_change_old_vs_corrected']*100:.2f}%）。",
        "",
        "实际源结构的混合重叠核验（自重叠为紧凑/分组本征态与同映射 fast 本征态的重叠，修正列为按混合系数互换 9g r2/r3 后）：",
        "",
    ]
    rows = []
    for sid in sorted(ident["structures"]):
        item = ident["structures"][sid]
        raw = item.get("raw_energy_rank_mapping", {})
        rows.append([sid, item["level_count"], raw.get("best_match_mismatch_count", 0), item["best_match_mismatch_count"], f"{raw.get('min_self_overlap', item['min_self_overlap']):.4f}", f"{item['min_self_overlap']:.4f}", f"{item['p10_self_overlap']:.4f}", f"{item['median_self_overlap']:.4f}", item["levels_with_self_overlap_below_0p8"]])
    lines += _table(["结构", "能级数", "原映射失配", "修正后失配", "原最小自重叠", "修正最小自重叠", "P10", "中位", "自重叠<0.8 数"], rows)
    corr_rows = ident["mapping_identity_corrections"]
    for item in corr_rows:
        lines.append(f"- 映射修正 `{item['structure']}`：紧凑指数 {item['swap_indices']} 原映射自重叠 {item['raw_self_overlaps']}，原最优匹配为 {item['raw_best_matches']}；按混合系数互换后自重叠 {item['corrected_self_overlaps']}，失配 {item['raw_mismatch_count']}→{item['corrected_mismatch_count']}。")
    fl = ident["flipped_non_positive_gap_blocks"]
    fl_rows = fl["rows"]
    fl_overlaps = sorted(min(r["compact_lower_self_overlap"], r["compact_upper_self_overlap"]) for r in fl_rows)
    lines += [
        f"- 38 个近简并跨序块：数量 {fl['count']}，端点身份最优匹配全部一致 {fl['all_endpoints_identity_verified']}；端点最小自重叠 {fl_overlaps[0]:.4f}、中位 {fl_overlaps[len(fl_overlaps)//2]:.4f}（校正映射下）。",
        "- 独立速率核验：打印速率公式/单位与模型插值对照：",
        "",
    ]
    rows = [[item["structure"], item["sampled_blocks"], item["formula_rows_checked"], f"{item['max_relative_formula_error']:.2e}", f"{item['max_relative_model_vs_printed_rate_error']:.1e}"] for item in ident["formula_checks"]]
    lines += _table(["结构", "采样块", "公式行数", "公式最大相对误差", "模型vs打印最大误差"], rows)
    rows = []
    for item in ident["direction_checks"]:
        c = item["comparison"]
        rows.append([item["structure"], item["bf"]["pairs"], item["fb"]["pairs"], c["common_pairs"], _pct(c["total_abs_diff_over_total_reference"], 2), _pct(c["max_rel_diff_over_grid"], 1) if c["max_rel_diff_over_grid"] is not None else "n/a", item["bf"]["zero_blocks"], item["fb"]["zero_blocks"]])
    lines += ["同结构 bf/fb 参数顺序一致性（块集合与加权差异）：", ""]
    lines += _table(["结构", "bf 对数", "fb 对数", "共同对数", "总绝对差/参考", "最大相对差", "bf 零块", "fb 零块"], rows)
    c1 = ident["chunk1_cross_structure_rate_check"]["comparison"]
    lines += [
        f"- chunk1 独立跨结构核验（167 级全结构 bf vs 71 级三分组 fb）：共同 {c1['common_pairs']}/{c1['left_pairs']} 对，左/右独有 {c1['only_left_pairs']}/{c1['only_right_pairs']}；最大相对差中位 {c1['median_max_rel_diff_over_grid']*100:.2f}%、p95 {c1['p95_max_rel_diff_over_grid']*100:.1f}%、最大 {c1['max_rel_diff_over_grid']*100:.1f}%，Te1.5 中位 {c1['median_rel_diff_at_Te1p5']*100:.2f}%，总绝对差/参考 {c1['total_abs_diff_over_total_reference']*100:.2f}%；>1% 的 {c1['pairs_rel_diff_gt_1pct']} 对、>10% 的 {c1['pairs_rel_diff_gt_10pct']} 对（弱块相对差大，需在后续结构敏感性中保留）。",
        "- chunk3 group0：bf 调用 1152 块全为零阈值（NaN 数值行为），fb 调用 1152 块有限并用于装配；已作为 FAC 数值行为记录。",
        "",
        "## 4. M5-03 M4/M5 修正模型审计（精确消元、详细平衡、DR 与复合物种分解）",
        "",
        "精确块消元（M5E20/M5R20，线性求解不求逆）：",
        "",
    ]
    rows = []
    for label, row in exact["conditions"].items():
        e = row["exact_reduction_eliminated_n11_20"]
        st = row["statistical_weight_reduction_R20_vs_explicit_fixed_baseline_ne"]
        rows.append([label, f"{e['population_difference_vs_explicit']['max_rel_to_peak']:.2e}", f"{e['metrics_max_fraction_diff_pp_vs_explicit']:.2e}", f"{row['ne_relative_difference_exact_vs_explicit']:.2e}", f"{e['full_matrix_normalized_residual']:.2e}", f"{st['charge_fraction_max_change_pp']:.3f}", _pct(st["visible_NIR_relative_change"], 2)])
    lines += _table(["工况", "消元vs显式最大相对差", "分数差pp", "准中性ne相对差", "重构残差", "R20统计约化最大pp", "R20可见谱线|Δ|"], rows)
    lines += [
        f"- 详细平衡（求值温度重建，生产求解器不变）：M5E20 一致配对 {db['pairing_info']['M5E20_hh_explicit']['consistent_pair_count']}、排除 {db['pairing_info']['M5E20_hh_explicit']['excluded_pair_count']}（{ex_explicit_text}）；M5R20 一致配对 {db['pairing_info']['M5R20_hh_reduced']['consistent_pair_count']}、排除 {db['pairing_info']['M5R20_hh_reduced']['excluded_pair_count']}（{ex_reduced_text}）；聚合对重建数 {db['pairing_info']['M5R20_hh_reduced']['aggregated_superlevel_pairs_reconstructed']}。网格节点 Te1.5 最大分数差 {db['summary_by_model']['M5E20_hh_explicit']['grid_node_Te1p5_max_abs_fraction_change_pp']:.1e}/{db['summary_by_model']['M5R20_hh_reduced']['grid_node_Te1p5_max_abs_fraction_change_pp']:.1e} pp；离网格最大 {db['summary_by_model']['M5E20_hh_explicit']['max_abs_fraction_change_pp_offgrid']:.4f}/{db['summary_by_model']['M5R20_hh_reduced']['max_abs_fraction_change_pp_offgrid']:.4f} pp（M2 旧审计 0.019/0.017 pp）。",
        "- DR 审计（全部机制/末态，物种分解；M5E20 与 M5R20 参考）：",
        "",
    ]
    rows = []
    for name in ("M5E20_hh_explicit", "M5R20_hh_reduced", "M2E20_ce11_explicit"):
        for cond, item in dr["recombination_audit_by_model_condition"][name].items():
            a = item["recombination_audit"]
            rows.append([name, cond, f"{a['total_recombination_flux']:.3e}", f"{a['mechanism_totals']['DR']:.3e}", f"{a['DR_ArII_to_ArI_flux']:.3e}", f"{a['DR_ArIII_to_ArII_flux']:.3e}", _pct(a["DR_share_of_total_recombination_flux"], 3), f"{a['by_mechanism_species'].get('RR', {}).get('ArII->ArI', 0):.3e}", f"{a['by_mechanism_species'].get('RR', {}).get('ArIII->ArII', 0):.3e}"])
    lines += _table(["模型", "工况", "总复合通量", "DR 总", "DR ArII→ArI", "DR ArIII→ArII", "DR 份额", "RR ArII→ArI", "RR ArIII→ArII"], rows)
    lines += [f"- 决策保持 `{dr['decision']}`；本地无态分辨 DR 终态数据（无 ADF09 类文件，AKD-95 PARTIAL_BLOCKED），保留 Arnold 逐母态总率约束，不分配末态。", ""]
    lines += [
        "## 5. 对上一轮审查三项纠正的回应",
        "",
        f"1. **截断对照混入碰撞更新**：已构造同源 M5 高态间碰撞的公平 C10_hh；旧 A 0/12 中约 {key_fair['fixed_Te1.5_ne1e+18']['explicit_fair_minus_old_ArI_pp']:+.1f} pp（Te1.5 ne1e18）/ {key_fair['quasineutral_Te1.5']['explicit_fair_minus_old_ArI_pp']:+.1f} pp（准中性）来自碰撞数据更新，公平 A 为 3/12，仍不足 12/12。",
        "2. **FAC 能级身份与独立速率核验**：补全全部实际结构的 BasisTable 混合系数核验，发现并修正 split group-2 的 9g J=8 r2/r3 互换（96 对/192 过程）；38 个跨序块端点身份全部通过混合重叠检验；打印公式/单位、bf/fb 参数顺序、chunk1 跨结构速率分布均已量化。",
        "3. **审计改用新增碰撞后的模型**：精确消元、详细平衡、DR 通量均在 M5 修正模型上重算；DR 与 RR 按 ArII→ArI 与 ArIII→ArII 分开（M5E20 固定 Te1.5 ne1e18 的 DR：{:.3e} + {:.3e} m^-3 s^-1）。".format(dr['recombination_audit_by_model_condition']['M5E20_hh_explicit']['fixed_Te1.5_ne1e+18']['recombination_audit']['DR_ArII_to_ArI_flux'], dr['recombination_audit_by_model_condition']['M5E20_hh_explicit']['fixed_Te1.5_ne1e+18']['recombination_audit']['DR_ArIII_to_ArII_flux']),
        "",
        "## 6. 限制与未解决问题",
        "",
        "- 仍仅完成 HI_BASE↔HI_FG 一类高态间 CE；HI_SPD↔HI_FG、HI_SPD 内部/跨段、HI_FG 内部未算；公平 A 仅 3/12，v1.3 未收敛。",
        "- 紧凑/分组结构相对 fast 结构省略部分低态组态，导致自重叠低于 1（最低 0.701 在 chunk-2 5d/6d 混合区）；chunk1 跨结构速率中位差 1.43%、p95 30.1%、弱块大相对差，属结构敏感性；bf/fb 参数顺序弱块相对差可达 15–35%（总绝对差/参考 ≤2.2%）。",
        "- 精确消元/详细平衡重建为验证参考，生产求解器仍为线性插值；离网格差异 0.042 pp（显式）/0.038 pp（约化）已量化但未接入生产。",
        "- 低能 DR 终态无本地可靠来源；M4 冻结摘要/模型未改，M5 修正模型为研究候选；不扩展 n>20、不扩展价态，全部为理论计算研究候选，不构成实验验证。",
        "",
        "## 7. 证据文件与资产清单",
        "",
        "- `docs/CRV13_M5_CORRECTED_ASSEMBLY_SUMMARY.json`、`docs/CRV13_M5_FAIR_CUTOFF_SUMMARY.json`、`docs/CRV13_M5_LEVEL_IDENTITY_SUMMARY.json`、`docs/CRV13_M5_EXACT_REDUCTION_M4_SUMMARY.json`、`docs/CRV13_M5_DETAILED_BALANCE_M4_SUMMARY.json`、`docs/CRV13_M5_DR_AUDIT_M4_SUMMARY.json`、`docs/CRV13_M5_ASSET_MANIFEST.json`",
        f"- 资产清单：{assets['asset_count']} 项、{assets['total_bytes']:,} 字节，隔离恢复 SHA-256 全部一致（{assets['status']}）；含 M5 修正数据集、C10_hh 公平对照数据集、9 个 split 探针结构的 27 个 basis/lev/lev.b 文件、6 个 M5 摘要与 2 个 FAC 探针脚本。",
        "",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(f"wrote {REPORT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
