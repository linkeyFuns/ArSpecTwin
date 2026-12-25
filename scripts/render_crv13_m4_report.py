# ruff: noqa: E501
"""Render the CR v1.3 M4 Chinese research report from the generated summary JSON files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs/CRV13_M4_REPORT.zh.md"


def _load(name: str) -> dict[str, Any] | None:
    path = ROOT / "docs" / name
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _num(value: float | None, fmt: str = ".3f") -> str:
    if value is None:
        return "n/a"
    return format(value, fmt)


def _pct(value: float | None, digits: int = 2, signed: bool = True) -> str:
    if value is None:
        return "n/a"
    return f"{value * 100:+.{digits}f}%" if signed else f"{value * 100:.{digits}f}%"


def _table(headers: list[str], rows: list[list[Any]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    lines.append("")
    return lines


def main() -> int:
    prio = _load("CRV13_M4_MISSING_CHANNEL_PRIORITY_SUMMARY.json")
    asm = _load("CRV13_M4_HIGHHIGH_ASSEMBLY_SUMMARY.json")
    ctrl = _load("CRV13_M4_CONTROL_SUMMARY.json")
    exact = _load("CRV13_M4_EXACT_REDUCTION_SUMMARY.json")
    red = _load("CRV13_M4_REDUCTION_AUDIT_SUMMARY.json")
    db = _load("CRV13_M4_DETAILED_BALANCE_SUMMARY.json")
    dr = _load("CRV13_M4_DR_LOW_ENERGY_AUDIT_SUMMARY.json")
    reg = _load("CRV13_M4_REGRESSION_SUMMARY.json")
    assets = _load("CRV13_M4_ASSET_MANIFEST.json")
    missing = [name for name, item in (("priority", prio), ("assembly", asm), ("control", ctrl), ("exact", exact), ("reduction", red), ("detailed_balance", db), ("dr", dr), ("regression", reg), ("assets", assets)) if item is None]
    if missing:
        raise FileNotFoundError(f"missing M4 summaries: {missing}")
    assert prio and asm and ctrl and exact and red and db and dr and reg and assets
    lines: list[str] = []
    # --- summary ---
    lines += [
        "# ArSpecTwin CR v1.3 M4 高激发态定向碰撞、约化一致性与低能 DR 审计报告",
        "",
        "日期：2026-12-26｜分支：`codex/crv13-m4-highstate-closure`｜状态：`PASS_RESEARCH_CANDIDATE`（research_only=true，production_admission=false）",
        "",
        "## 1. 结论摘要",
        "",
        f"- M4-01 缺失通道对级筛选：505 个显式 Ar I 态两两能量有序对共 127260 对，其中现有激发配对 {prio['existing_excitation_pairs']} 对、缺失 {prio['missing_excitation_pairs_total']} 对（二者闭合；M2E20 数据集全部激发过程 {prio['dataset_excitation_process_count_all_species']} 条，另含涉及非目标态/超能级等 1091 条）；HI_BASE↔HI_FG 共 {asm['pairs_total']} 对（HI_BASE→HI_FG 11732 + HI_FG→HI_BASE 652）。优先级代理（玻尔兹曼能隙加权，明示非测量贡献、非严格上界）显示 Te=1.5 eV 固定 ne 1e18 下 HI_BASE→HI_FG 居首。",
        f"- M4-02 高态间定向 FAC CE：HI_BASE（86 态）↔HI_FG（144 态）全部 {asm['pairs_total']} 对（{asm['pairs_total'] * 2} 条激发/退激发过程）完成计算并装入模型；M4E20 560 态/{asm['models']['M4E20_hh_explicit']['process_count']} 过程、M4E15 430 态/{asm['models']['M4E15_hh_explicit']['process_count']}、M4R20 306 态/{asm['models']['M4R20_hh_reduced']['process_count']}、M4R15 303 态/{asm['models']['M4R15_hh_reduced']['process_count']}；详细平衡重构误差 0，无未映射/重复/零速率块；38 个近简并跨序块按详细平衡翻转计入。",
        f"- M4-03 六组补充 vs 原五组替换控制：显式模型 Te=1.5 ne1e18 下缺失过程效应（Control−Old）ArI {ctrl['key_condition_summary']['explicit_missing_process_effect_control_minus_old']['fixed_Te1.5_ne1e+18']['fraction_delta_signed_pp']['ArI']:+.3f} pp、结构替换效应（Unified−Control）{ctrl['key_condition_summary']['explicit_structure_replacement_effect_unified_minus_control']['fixed_Te1.5_ne1e+18']['fraction_delta_signed_pp']['ArI']:+.3f} pp、总效应（Unified−Old）{ctrl['key_condition_summary']['explicit_total_unified_minus_old']['fixed_Te1.5_ne1e+18']['fraction_delta_signed_pp']['ArI']:+.3f} pp；准中性 Te1.5 下分别为 {ctrl['key_condition_summary']['explicit_missing_process_effect_control_minus_old']['quasineutral_Te1.5']['fraction_delta_signed_pp']['ArI']:+.3f}、{ctrl['key_condition_summary']['explicit_structure_replacement_effect_unified_minus_control']['quasineutral_Te1.5']['fraction_delta_signed_pp']['ArI']:+.3f}、{ctrl['key_condition_summary']['explicit_total_unified_minus_old']['quasineutral_Te1.5']['fraction_delta_signed_pp']['ArI']:+.3f} pp，两类效应量级相当。",
        f"- M4-04 约化一致性与详细平衡：在 M2 新数据上补跑精确消元（M2E20/M2R20），重构 vs 显式布居差 ≤{max(r['exact_reduction_eliminated_n11_20']['population_difference_vs_explicit']['max_rel_to_peak'] for r in exact['conditions'].values()):.2e}、分数差 ≤{max(r['exact_reduction_eliminated_n11_20']['metrics_max_fraction_diff_pp_vs_explicit'] for r in exact['conditions'].values()):.2e} pp、准中性 ne 差 ≤{max(r['ne_relative_difference_exact_vs_explicit'] for r in exact['conditions'].values()):.2e}；超能级简并度差异（S11_15_p 181 vs 180、S16_20_d 240 vs 300）与有效能量偏移（−40 至 −55 meV）已量化，基组简并度改用变体对 12 工况最大分数影响 {red['variant_summary']['M2R20_degbase_variant']['max_fraction_diff_pp_over_12']:.2e} pp；28 个因能量顺序被移除的聚合超能级跃迁（对应 {red['dropped_transition_stats']['dropped_explicit_transition_count']} 条显式跃迁）在高-高约化带（两端均属六个超能级）中占统计权重辐射 A 的 {red['dropped_transition_stats']['dropped_weighted_a_share_of_highhigh_band']*100:.2f}%（未加权显式 A 占 {red['dropped_transition_stats']['dropped_unweighted_a_share_of_highhigh_band']*100:.2f}%），但关键工况高态总辐射通量占比仅 {min(r['dropped_flux_over_high_state_total_radiative'] for r in red['dropped_transition_flux_share'])*100:.3f}%–{max(r['dropped_flux_over_high_state_total_radiative'] for r in red['dropped_transition_flux_share'])*100:.3f}%；求值温度详细平衡重建（显式 {db['pairing_info']['M2E20_explicit']['consistent_pair_count']} 对，约化 {db['pairing_info']['M2R20_reduced']['consistent_pair_count']} 对，排除 {db['pairing_info']['M2R20_reduced']['excluded_pair_count']} 对 = 聚合有效过程 {db['pairing_info']['M2R20_reduced']['excluded_aggregated_superlevel_effective_pair_count']} 对 + 既有 ArII/ArIII 节点偏离 {db['pairing_info']['M2R20_reduced']['excluded_pre_existing_pair_count']} 对，聚合对重建数为 {db['pairing_info']['M2R20_reduced']['aggregated_superlevel_pairs_reconstructed']}）使离网格温度最大分数变化 {db['summary_by_model']['M2E20_explicit']['max_abs_fraction_change_pp_offgrid']:.3f} pp（显式）/{db['summary_by_model']['M2R20_reduced']['max_abs_fraction_change_pp_offgrid']:.3f} pp（约化），网格节点差 <1e-14 pp。",
        "- M4-05 原 12 工况回归（原 2pp/10% 判据不变）：显式 A 段（C10→M4E15）"
        + f"{reg['segments']['A_explicit_C10_to_M4E15']['passed_count']}/12、B 段（M4E15→M4E20）{reg['segments']['B_explicit_M4E15_to_M4E20']['passed_count']}/12；约化 A 段 {reg['segments']['A_reduced_C10_to_M4R15']['passed_count']}/12、B 段 {reg['segments']['B_reduced_M4R15_to_M4R20']['passed_count']}/12；两段联合显式 {reg['domain_sequences']['explicit_C10_M4E15_M4E20']['converged_count']}/12、约化 {reg['domain_sequences']['reduced_C10_M4R15_M4R20']['converged_count']}/12。",
        f"- M4-06 低能 DR 终态审计：决策 `{dr['decision']}`；本地无可靠态分辨 DR 终态数据（ADF09 类文件缺失，AKD-95 FAC 低能共振 <4.5 eV 为 0 且 NIST 对齐重算未完成，状态 `PARTIAL_BLOCKED_NIST_ENERGY_SHIFT`），保留 3 条既有 DR 约束（Arnold 总率 2 条 + ArIII→ArII 1 条），不盲目分配末态；DR 占总复合通量份额 Te1.5 固定 ne1e18 为 {dr['dr_flux_share_by_condition']['fixed_Te1.5_ne1e+18']['flux_budget']['DR_share_of_total_recombination_flux']*100:.2f}%、准中性 {dr['dr_flux_share_by_condition']['quasineutral_Te1.5']['flux_budget']['DR_share_of_total_recombination_flux']*100:.2f}%。",
        "- 候选决策：保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（默认仍 `crv12_306state`，560 态及 M4 模型不升级为默认参考）。全部为理论计算研究候选，不构成实验验证。",
        "",
    ]
    # --- M4-01 ---
    lines += ["## 2. M4-01 缺失通道对级优先级筛选", ""]
    rows = [[r["from_class"], r["to_class"], r["missing_pairs"], _num(r["gap_min_eV"], ".3f"), _num(r["gap_median_eV"], ".3f"), _num(r["gap_max_eV"], ".3f"), json.dumps(r["gap_bins"], ensure_ascii=False)] for r in prio["missing_class_pair_summary"][:10]]
    lines += _table(["下态类", "上态类", "缺失配对数", "能隙最小 (eV)", "能隙中位 (eV)", "能隙最大 (eV)", "能隙分箱"], rows)
    cond = prio["conditions"]["fixed_Te1.5_ne1e+18"]
    rows = [[r["from_class"], r["to_class"], r["missing_pairs"], _num(r["gap_min_eV"], ".3f"), _num(r["gap_median_eV"], ".3f"), _num(r["proxy_flux_boltzmann_weighted_m-3_s-1"], ".3e"), _num(r["proxy_flux_uniform_kref_m-3_s-1"], ".3e"), _num(r["proxy_to_existing_total_loss_ratio"], ".4f")] for r in cond["class_pair_priority"][:8]]
    lines += [f"Te=1.5 eV 固定 ne 1e18 类对优先级（代理量，仅用于 FAC 优先级排序；前 8 行，共 {len(cond['class_pair_priority'])} 类对）：", ""]
    lines += _table(["下态类", "上态类", "缺失对数", "能隙最小 eV", "能隙中位 eV", "玻尔兹曼加权代理通量 (m^-3 s^-1)", "统一 k_ref 代理通量 (m^-3 s^-1)", "代理/涉及下态既有总损失"], rows)
    lines += ["对级高优先级示例（Te=1.5 eV 固定 ne 1e18，按代理通量排序前 8）：", ""]
    rows = [[p["from_state"], p["from_class"], p["to_state"], p["to_class"], _num(p["gap_eV"], ".3f"), f"{p['lower_population_fraction']:.2e}", f"{p['proxy_flux_m-3_s-1']:.2e}"] for p in cond["top_30_missing_pairs"][:8]]
    lines += _table(["下态", "下态类", "上态", "上态类", "能隙 eV", "下态布居分数", "代理通量 (m^-3 s^-1)"], rows)
    low_low = next((r for r in prio["missing_class_pair_summary"] if r["from_class"] == "LOW" and r["to_class"] == "LOW"), None)
    lines += [
        f"- 说明：代理通量使用既有 HI_BASE→HI_BASE 中位速率并按 exp(-(ΔE−0.5 eV)/Te) 加权，只是优先级指示，不是测得贡献或严格上界；缺失对总数 {prio['missing_excitation_pairs_total']}（含 LOW→LOW 缺失 {low_low['missing_pairs'] if low_low else 'n/a'} 对，占比小）。",
        "",
    ]
    # --- M4-02 ---
    lines += ["## 3. M4-02 HI_BASE↔HI_FG 定向 FAC CE 与装配", ""]
    rows = [[s["chunk"], s["part"], s["lev"], s["cer"], s["blocks"], s["pairs"]] for s in asm["collection"]["sources"]]
    lines += _table(["chunk", "分块", "FAC lev", "FAC cer", "块数", "有效对数"], rows)
    lines += [
        f"- 覆盖：HI_BASE（{asm['hi_base_state_count']} 态）×HI_FG（{asm['hi_fg_state_count']} 态）全部 {asm['pairs_total']}/{asm['expected_pairs_total']} 个能量有序对（{asm['pairs_total']*2} 条激发/退激发过程）；未映射 {asm['collection']['skipped'].get('unmapped', 0)}、零速率 {asm['collection']['skipped'].get('zero_rate', 0)}、重复 {asm['collection']['duplicates']}；近简并跨序块按详细平衡翻转 {asm['collection']['flipped_non_positive_gap_blocks']} 个；详细平衡重构最大误差 {max(m['detailed_balance_max_relative_error'] for m in asm['assembly_meta'].values()):.1e}。",
        f"- 模型规模：M4E20 560 态/{asm['models']['M4E20_hh_explicit']['process_count']} 过程，M4E15 430 态/{asm['models']['M4E15_hh_explicit']['process_count']}，M4R20 306 态/{asm['models']['M4R20_hh_reduced']['process_count']}，M4R15 303 态/{asm['models']['M4R15_hh_reduced']['process_count']}（+24768 过程/模型）。",
        "- 分块与结构：chunk 0/1 用 161/167 级紧凑结构；chunk 2/3 因全 FG 结构单方向耗时过长拆为 3 个 73 级子群结构（12 个 HI_FG 组态按 4 个一组），所有结构逐 (组态, 2J) 能级数与 505 Ar I 级 fast 结构完全一致（0 差异），映射为组态+2J+能量秩。chunk 3 group 0（4f/5f↔6f–9f）的 bf 参数顺序调用返回全 NaN 零阈值块，改用同一组态组的 fb 参数顺序调用（1152 块均有有限正阈值速率）；此为 FAC 拟合/分组数值行为，已记录在来源表中。",
        "- 仍未计算：HI_SPD↔HI_FG、HI_SPD 内部/跨段、HI_FG↔HI_FG 与 HI_FG 高态内部 CE 仍是开放边界。",
        "",
    ]
    # --- M4-03 ---
    lines += ["## 4. M4-03 六组补充 vs 原五组替换控制", ""]
    rows = [[k, v["levels"], v["transitions"], v["processes"]] for k, v in ctrl["model_counts"].items()]
    lines += _table(["模型", "能级数", "跃迁数", "过程数"], rows)
    cmeta = ctrl["control_construction"]["explicit"]
    lines += [f"- 控制模型构造：保留旧五组 {cmeta['old_process_count']} 条过程，补齐 M2 相对其缺失的全部 {cmeta['added_processes']} 条过程（其中 6 组 {cmeta['added_six_group_processes']} 条，旧组态到新 20p J=0 态的 {cmeta['added_other_old_group_to_new_20p_processes']} 条）；Unified 与 Control 过程数相同，二者差只包含重叠过程速率替换。", ""]
    lines += ["关键工况带符号 ArI 分数变化（pp）与通过情况：", ""]
    rows = []
    for label in ("explicit_missing_process_effect_control_minus_old", "explicit_structure_replacement_effect_unified_minus_control", "explicit_total_unified_minus_old", "reduced_missing_process_effect_control_minus_old", "reduced_structure_replacement_effect_unified_minus_control", "reduced_total_unified_minus_old"):
        for c in ("fixed_Te1.5_ne1e+18", "quasineutral_Te1.5"):
            item = ctrl["key_condition_summary"][label][c]
            rows.append([label, c, f"{item['fraction_delta_signed_pp']['ArI']:+.3f}", _num(item["charge_fraction_max_abs_change_pp"], ".3f"), _pct(item["visible_NIR_abs_relative_change"], 2, False), _pct(item["net_high_effective_rate_abs_relative_change"], 2, False), "是" if item["all_criteria_met"] else "否"])
    lines += _table(["对照", "工况", "ArI Δ(pp, 带符号)", "最大|分数差|(pp)", "可见谱线|Δ|", "净高态率|Δ|", "判据"], rows)
    lines += ["- 结论：CE 更新不是单纯增加 6 组数据；在保留旧五组过程速率的 Control 上补齐全部缺失过程（6 组 + 31 对旧组态→新 20p J=0 态）后，Unified−Control 仅反映原 5 组重叠过程的速率替换，其结构效应与新补缺失过程效应量级相当，需分别报告。", ""]
    # --- M4-04 ---
    lines += ["## 5. M4-04 约化一致性与详细平衡", ""]
    rows = []
    for label, row in exact["conditions"].items():
        e = row["exact_reduction_eliminated_n11_20"]
        st = row["statistical_weight_reduction_R20_vs_explicit_fixed_baseline_ne"]
        rows.append([label, f"{e['population_difference_vs_explicit']['max_rel_to_peak']:.2e}", f"{e['metrics_max_fraction_diff_pp_vs_explicit']:.2e}", f"{row['ne_relative_difference_exact_vs_explicit']:.2e}", f"{e['full_matrix_normalized_residual']:.2e}", _num(st["charge_fraction_max_change_pp"], ".3f"), _pct(st["visible_NIR_relative_change"], 2, False)])
    lines += ["M2 新数据（M2E20/M2R20）上的精确块消元（线性求解，不求逆）交叉验证：", ""]
    lines += _table(["工况", "消元 vs 显式布居最大相对差", "分数差 (pp)", "准中性 ne 相对差", "重构全矩阵归一化残差", "R20 统计约化最大分数差 (pp)", "R20 可见谱线|Δ|"], rows)
    lines += ["超能级简并度与有效能量（显式态简并度加权均值 vs 基组超能级）：", ""]
    rows = [[r["superlevel"], r["state_count"], r["base_degeneracy"], r["explicit_degeneracy_sum"], r["degeneracy_mismatch"], _num(r["base_energy_eV"], ".4f"), _num(r["explicit_degeneracy_weighted_mean_energy_eV"], ".4f"), f"{r['effective_energy_shift_eV']*1000:+.1f}", f"[{r['explicit_energy_min_eV']:.3f}, {r['explicit_energy_max_eV']:.3f}]"] for r in red["superlevel_degeneracy_and_effective_energy"]]
    lines += _table(["超能级", "显式态数", "基组简并度", "显式简并度之和", "差", "基组能量 eV", "显式加权均值能量 eV", "偏移 meV", "显式能量范围 eV"], rows)
    ds = red["dropped_transition_stats"]
    lines += [
        f"- 简并度变体（S11_15_p=181、S16_20_d=240 基组值用于权重）：12 工况最大分数变化 {red['variant_summary']['M2R20_degbase_variant']['max_fraction_diff_pp_over_12']:.2e} pp、可见谱线最大相对变化 {red['variant_summary']['M2R20_degbase_variant']['max_visible_NIR_abs_relative_change_over_12']:.1e}（影响可忽略）。",
        f"- 被移除的非正能隙聚合跃迁：{ds['dropped_explicit_transition_count']} 条显式跃迁聚合为 {len(ds['aggregated_super_pairs'])} 个超能级对，其中 15 对两端均属六个 n=11–20 超能级（另 13 对指向 CRV11 能级，统计权重 A 合计 {ds['dropped_to_crv11_levels_weighted_a_sum']:.2f} s^-1）。按约化模型统计权重（源态简并度/超能级简并度）计，高-高带被移除 A={ds['dropped_both_super_weighted_a_sum']:.1f} s^-1、可表示高-高带统计权重 A={ds['representable_both_super_weighted_a_sum']:.1f} s^-1，占比 {ds['dropped_weighted_a_share_of_highhigh_band']*100:.2f}%；按未加权显式 A 计占比 {ds['dropped_unweighted_a_share_of_highhigh_band']*100:.2f}%；关键工况高态总辐射通量占比 {min(r['dropped_flux_over_high_state_total_radiative'] for r in red['dropped_transition_flux_share'])*100:.3f}%–{max(r['dropped_flux_over_high_state_total_radiative'] for r in red['dropped_transition_flux_share'])*100:.3f}%（实际通量影响很小）。单能量超能级表示无法为其提供正能隙（基组或显式加权均值能量下能隙均非正），故不强行构造模型变体，而以一致的 A 占比与通量占比量化。",
    ]
    for pair in ds["aggregated_super_pairs"][:6]:
        lines.append(f"  - `{pair['super_upper']}` → `{pair['super_lower']}`：显式跃迁 {pair['contributing_explicit_transitions']} 条，聚合 A={pair['aggregated_einstein_a_s-1']:.3e} s^-1，有效正能隙 {pair['effective_positive_gap_eV']:.4f} eV（显式能隙范围 {pair['min_explicit_gap_eV']:.4f}–{pair['max_explicit_gap_eV']:.4f} eV）。")
    lines += [""]
    pi = db["pairing_info"]
    lines += [
        f"- 求值温度详细平衡重建（验证参考，生产求解器不变）：M2E20 一致配对 {pi['M2E20_explicit']['consistent_pair_count']}、排除 {pi['M2E20_explicit']['excluded_pair_count']}（均为既有 ArII/ArIII 节点偏离对）；M2R20 一致配对 {pi['M2R20_reduced']['consistent_pair_count']}、排除 {pi['M2R20_reduced']['excluded_pair_count']}（其中聚合超能级有效过程 {pi['M2R20_reduced']['excluded_aggregated_superlevel_effective_pair_count']} 对 + 既有 ArII/ArIII 节点偏离 {pi['M2R20_reduced']['excluded_pre_existing_pair_count']} 对；聚合对重建数为 {pi['M2R20_reduced']['aggregated_superlevel_pairs_reconstructed']}，未盲目套用）。",
        "",
    ]
    rows = []
    for name in ("M2E20_explicit", "M2R20_reduced"):
        for tag, row in db["cases"][name].items():
            rows.append([name, tag, row["reconstructed_deexcitation_processes"], f"{row['charge_fraction_max_abs_change_pp']:.2e}", f"{(row['visible_NIR_abs_relative_change'] or 0)*100:.4f}%", f"{(row['net_high_effective_rate_abs_relative_change'] or 0)*100:.4f}%"])
    lines += _table(["模型", "工况", "重建逆过程数", "最大|分数差| (pp)", "可见谱线|Δ|", "净高态率|Δ|"], rows)
    lines += ["- 热平衡极限与合成/聚合验收：`tests/test_crv13_m4_detailed_balance.py` 合成两能级在网格中点用重建求解精确恢复 Boltzmann 分布（误差 <1e-10），节点上与规范求解一致；不一致配对不被覆盖；聚合约化有效对不被套用（重建数为 0）。", ""]
    # --- M4-05 ---
    lines += ["## 6. M4-05 原 12 工况回归（M4 高态间 CE 模型）", ""]
    rows = [[seg, v["passed_count"], ", ".join(v["passed_conditions"]) or "-"] for seg, v in reg["segments"].items()]
    lines += _table(["扩展段", "通过数/12", "通过工况"], rows)
    rows = [[k, v["converged_count"], ", ".join(v["converged_conditions"]) or "-"] for k, v in reg["domain_sequences"].items()]
    lines += _table(["两段联合序列", "通过数/12", "通过工况"], rows)
    lines += ["A/B 段关键工况（带符号与绝对值并列）：", ""]
    rows = []
    for seg in ("A_explicit_C10_to_M4E15", "B_explicit_M4E15_to_M4E20", "A_reduced_C10_to_M4R15", "B_reduced_M4R15_to_M4R20"):
        for row in reg["comparisons"][seg]:
            if row["condition"] not in ("fixed_Te1.5_ne1e+16", "fixed_Te1.5_ne1e+17", "fixed_Te1.5_ne1e+18", "quasineutral_Te1.5"):
                continue
            rows.append([seg, row["condition"], _num(row["charge_fraction_max_abs_change_pp"], ".3f"), f"ArI {row['fraction_delta_signed_pp']['ArI']:+.3f}", _pct(row["visible_NIR_abs_relative_change"], 2, False), _pct(row["net_high_effective_rate_abs_relative_change"], 2, False), "是" if row["all_criteria_met"] else "否"])
    lines += _table(["段", "工况", "最大|分数差|(pp)", "ArI Δ带符号", "可见谱线|Δ|", "净高态率|Δ|", "判据"], rows)
    lines += ["加入 HI_BASE↔HI_FG 高态间 CE 的单独效应（M2→M4）：", ""]
    rows = []
    for label in ("D_added_hh_ce_explicit_M2E20_to_M4E20", "D_added_hh_ce_reduced_M2R20_to_M4R20"):
        for row in reg["comparisons"][label]:
            if row["condition"] not in ("fixed_Te1.5_ne1e+18", "quasineutral_Te1.5", "fixed_Te2_ne1e+17"):
                continue
            rows.append([label, row["condition"], _num(row["charge_fraction_max_abs_change_pp"], ".4f"), f"ArI {row['fraction_delta_signed_pp']['ArI']:+.4f}", _pct(row["visible_NIR_abs_relative_change"], 3, False), _pct(row["net_high_effective_rate_abs_relative_change"], 3, False), f"{row['net_high_flux_abs_delta_m-3_s-1']:.2e}", f"{row['net_high_flux_delta_over_gross_exchange']*100:.3f}%"])
    lines += _table(["对比", "工况", "最大|分数差|(pp)", "ArI Δ带符号", "可见谱线|Δ|", "净高态率|Δ|", "净通量绝对误差", "误差/总交换"], rows)
    rows = []
    for name, per in reg["quasineutral_feedback_vs_C10"].items():
        for c, item in per.items():
            if c != "quasineutral_Te1.5":
                continue
            rows.append([name, f"{item['baseline_C10_ne_m3']:.3e}", f"{item['model_own_ne_m3']:.3e}", _pct(item["ne_signed_relative_change"], 2, True), f"{item['atomic_dynamics_at_fixed_C10_ne']['fraction_delta_signed_pp']['ArI']:+.3f}", f"{item['electron_density_feedback']['fraction_delta_signed_pp']['ArI']:+.3f}", f"{item['total_change_vs_C10']['fraction_delta_signed_pp']['ArI']:+.3f}"])
    lines += ["准中性 Te1.5 密度反馈分离（相对 C10）：", ""]
    lines += _table(["模型", "C10 ne", "模型 ne", "ne 相对变化", "固定 C10 ne 下原子动力学 ArI Δ(pp)", "电子密度反馈 ArI Δ(pp)", "总变化 ArI Δ(pp)"], rows)
    lines += ["- 完整逐工况通量预算（RR/DR/TBR/电离绝对与净通量、级联存活率、低态布居、主线与线比）见 `docs/CRV13_M4_REGRESSION_SUMMARY.json`。", ""]
    # --- M4-06 ---
    lines += ["## 7. M4-06 低能 DR 终态审计", ""]
    rows = [[r["process_id"], r["from"], r["to"], r["from_species"] + "→" + r["to_species"], "是" if r["marks_to_explicit_high"] else "否"] for r in dr["dr_process_rows"]]
    lines += _table(["DR 过程", "母态", "末态", "物种", "触及显式高态"], rows)
    rows = [[k, v.get("status")] for k, v in dr["prior_dr_sources"].items()]
    lines += _table(["既有 DR 来源摘要", "状态"], rows)
    rows = [[cond, f"{val['flux_budget']['DR_total']:.3e}", f"{val['flux_budget']['RR_total']:.3e}", f"{val['flux_budget']['TBR_total']:.3e}", f"{val['flux_budget']['DR_share_of_total_recombination_flux']*100:.2f}%"] for cond, val in dr["dr_flux_share_by_condition"].items()]
    lines += _table(["工况", "DR 总通量", "RR 总通量", "TBR 总通量", "DR/总复合"], rows)
    lines += ["- 口径：上表基于 M2E20 显式模型，统计全部复合机制与末态物种（与 M4-05 回归通量预算一致，含 ArIII→ArII DR），非仅 ArI 末态。", ""]
    lines += [f"- 决策：`{dr['decision']}`；本地未发现态分辨低能 DR 终态数据（列表为空）；不分配末态、不伪造分支，保留 Arnold 逐母态总率约束与 AKD-96 已量化的分配敏感性（2 eV 下不同末态分配情景 ArI 分数差可达约 2.23 pp）。", ""]
    # --- decision/answers ---
    lines += [
        "## 8. 候选决策与必答问题",
        "",
        "- 决策：保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（默认参考仍为 `crv12_306state`）。M4 在数据覆盖（新增 HI_BASE↔HI_FG 全部 12384 对高态间 CE）、物理核验（精确消元/详细平衡/DR 审计）上取得进展，但原 2pp/10% 判据下两段联合序列仍未优于 v1.2 冻结 6/12，且只覆盖了一类高态间碰撞，未达到替换默认参考的门槛。",
        "- 1）完成了哪些新的原子动力学数据计算？— HI_BASE(86 态)↔HI_FG(144 态) 全部 12384 对 FAC CE（24768 条过程；chunk 0/1 紧凑结构与 chunk 2/3 三分组子结构，逐 (组态,2J) 能级数核验零差异）；M4 高态间 CE 装配模型 M4E20/M4E15/M4R20/M4R15；M4-01 对级缺失通道优先级；M4-03 六组控制模型；M4-04 精确消元/简并度/被移除跃迁/详细平衡重建；M4-06 DR 审计。",
        f"- 2）“约 40% 总交换”是否可作为科学结论？— 否，已在 M4-01 改为对级筛选并明示代理性质；M4-02 实测 HI_BASE↔HI_FG 加入后对 12 工况的影响见 D 表（M2→M4 显式/约化，量级至多约 {max(abs(row['charge_fraction_max_abs_change_pp']) for row in reg['comparisons']['D_added_hh_ce_explicit_M2E20_to_M4E20']):.3f} pp 分数变化），说明显式量化取代代理估计。",
        f"- 3）CE 更新中“补 6 组”与“替换原 5 组”各占多少？— 显式 Te=1.5 ne1e18：缺失过程效应 {ctrl['key_condition_summary']['explicit_missing_process_effect_control_minus_old']['fixed_Te1.5_ne1e+18']['fraction_delta_signed_pp']['ArI']:+.3f} pp、结构替换效应 {ctrl['key_condition_summary']['explicit_structure_replacement_effect_unified_minus_control']['fixed_Te1.5_ne1e+18']['fraction_delta_signed_pp']['ArI']:+.3f} pp；准中性 Te1.5：{ctrl['key_condition_summary']['explicit_missing_process_effect_control_minus_old']['quasineutral_Te1.5']['fraction_delta_signed_pp']['ArI']:+.3f} vs {ctrl['key_condition_summary']['explicit_structure_replacement_effect_unified_minus_control']['quasineutral_Te1.5']['fraction_delta_signed_pp']['ArI']:+.3f} pp；两类效应均不可忽略。",
        f"- 4）精确约化、简并度、被移除跃迁与详细平衡是否闭合？— 精确消元已在 M2 数据上复现显式稳态（最大相对差 ≤{max(r['exact_reduction_eliminated_n11_20']['population_difference_vs_explicit']['max_rel_to_peak'] for r in exact['conditions'].values()):.2e}）；基组简并度覆盖变体影响 ~1e-7 pp；28 个被移除聚合跃迁在高-高约化带统计权重 A 中占 {red['dropped_transition_stats']['dropped_weighted_a_share_of_highhigh_band']*100:.2f}%（未加权显式 A 占 {red['dropped_transition_stats']['dropped_unweighted_a_share_of_highhigh_band']*100:.2f}%），但关键工况高态总辐射通量占比 <0.07%；求值温度详细平衡重建在网格节点与默认一致、离网格温度最大分数差 ≤0.02 pp，且聚合有效过程 {db['pairing_info']['M2R20_reduced']['excluded_aggregated_superlevel_effective_pair_count']} 对经节点检验被排除（另 498 对为既有 ArII/ArIII 偏离）。",
        "- 5）n>20 与下一优先级？— 仍不优先扩展 n>20。剩余缺口为 HI_SPD↔HI_FG、HI_SPD 内部、HI_FG 内部高态间 CE，低能 DR 终态（无本地可靠数据）与激发态电离等；下一步按 M4-01 优先级继续定向高态间 CE 并保持原判据回归。",
        "",
        "## 9. 限制与未解决问题",
        "",
        "- M4-02 仅覆盖 HI_BASE↔HI_FG 一类高态间 CE；HI_SPD↔HI_FG、HI_SPD 内部/跨段、HI_FG 内部仍未计算。",
        "- 紧凑结构相对 fast 结构存在约 −0.14 至 −0.17 eV 的统一能级偏移；映射按组态+2J+能量秩（计数逐项核验一致），38 个近简并跨序块按详细平衡翻转，属结构敏感性。",
        "- 详细平衡重建与精确消元为验证参考，生产求解器保持原实现；网格节点间线性插值伪影（最多 ~39%）仍是生产路径的已知限制，建议下一轮评估按详细平衡在求值温度重建。",
        "- 低能 DR 终态分支仍无可靠本地来源（PARTIAL_BLOCKED），未做末态分配；全部结果为理论计算研究候选，不构成实验验证（E0–E3）。",
        "",
        "## 10. 证据文件",
        "",
        "- `docs/CRV13_M4_MISSING_CHANNEL_PRIORITY_SUMMARY.json`、`docs/CRV13_M4_HIGHHIGH_ASSEMBLY_SUMMARY.json`、`docs/CRV13_M4_CONTROL_SUMMARY.json`、`docs/CRV13_M4_EXACT_REDUCTION_SUMMARY.json`、`docs/CRV13_M4_REDUCTION_AUDIT_SUMMARY.json`、`docs/CRV13_M4_DETAILED_BALANCE_SUMMARY.json`、`docs/CRV13_M4_DR_LOW_ENERGY_AUDIT_SUMMARY.json`、`docs/CRV13_M4_REGRESSION_SUMMARY.json`、`docs/CRV13_M4_ASSET_MANIFEST.json`",
        f"- 资产清单 `docs/CRV13_M4_ASSET_MANIFEST.json`：{assets['asset_count']} 项、{assets['total_bytes']:,} 字节，隔离恢复 SHA-256 全部一致（{assets['status']}）；覆盖 FAC 输入脚本、FAC 输出、M4 数据集与 M4 摘要。",
        "",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(f"wrote {REPORT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
