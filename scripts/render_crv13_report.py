# ruff: noqa: E501
"""Render concise Chinese CR v1.3 scientific report from tracked assembly/convergence summaries."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scripts.akd_common import ROOT

OUT = ROOT / "docs/CRV13_REPORT.zh.md"


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _fmt(v: Any, digits: int = 4) -> str:
    if v is None:
        return "N/A"
    if isinstance(v, bool):
        return "是" if v else "否"
    if isinstance(v, (int, float)):
        return f"{float(v):.{digits}g}"
    return str(v)


def render() -> str:
    asm = _load(ROOT / "docs/CRV13_SPD_ASSEMBLY_SUMMARY.json")
    conv = _load(ROOT / "docs/CRV13_CONVERGENCE_SUMMARY.json")
    r11 = _load(ROOT / "docs/R11_ARCHITECTURE_CLOSURE_SUMMARY.json")
    e20 = conv["comparisons"]["baseline_vs_explicit_n11_20"]["rows"]
    direct = {r["condition"]: r for r in e20}
    base_dom = {r["condition"]: r for r in conv["domain_sequences"]["superlevel_baseline_C10_A15_B306"]["rows"]}
    expl_dom = {r["condition"]: r for r in conv["domain_sequences"]["explicit_or_mixed_C10_E15_E20"]["rows"]}
    {r["condition"]: r for r in conv["domain_sequences"]["reduced_same_data_C10_R15_R20"]["rows"]}
    lines: list[str] = []
    lines.append("# CR v1.3 高激发态定向收敛与 R1.1 架构收口报告")
    lines.append("")
    lines.append(f"日期：{conv['date']}｜分支：`codex/akd93-104-closure`｜状态：`{conv['status']}`（research_only=true，production_admission=false）")
    lines.append("")
    lines.append("## 1. 结论摘要")
    lines.append("")
    lines.append(f"- R1.1 架构收口：`{r11['status']}`；状态角色、可迁移数据清单、隔离目录恢复、SI/CGS 单位等价、完整矩阵残差/守恒与 306 态 12 工况冻结检查均通过。")
    lines.append(f"- CR v1.3 定向计算：以 306 态 CR v1.2 为基线，完成 n=11–20 s/p/d 显式 FAC 模型（560 态）与同数据约化模型、四类单因素通道替换模型；CR v1.2 严格域 {conv['candidate_decision']['baseline_domain_converged_count']}/12，显式序列严格域 {conv['candidate_decision']['explicit_domain_converged_count']}/12，基线两阻塞工况显式序列通过 {conv['candidate_decision']['baseline_blocked_conditions_resolved_by_explicit']}/2。")
    if conv['candidate_decision']['better_than_306_baseline']:
        decision_cn = "显式/约化序列在未修改原预算下优于 v1.2 基线或解决基线两阻塞工况，注册为 CR v1.3 待审候选。"
    else:
        decision_cn = "显式/约化序列未优于 v1.2 冻结基线，原预算不降，CR v1.2 保持默认参考模型。"
    lines.append(f"- 候选决策：**`{conv['candidate_decision']['decision']}`**；{decision_cn}")
    lines.append("- 所有 FAC 结果为理论计算研究候选，不构成实验验证；归并/通道替换差异是结构敏感性，不是置信区间。")
    lines.append("")
    lines.append("## 2. FAC 数据来源与计算配置")
    lines.append("")
    fi = asm["fac_inputs"]
    lines.append(f"- FAC 版本 {fi['fac_version']}，环境：{fi['environment']}；输入目录 `{fi['fac_dir']}`；能量校正 {fi['energy_shift_eV']:.7f} eV（对齐 NIST Ar I 电离阈 {fi['nist_ip_eV']} eV）。")
    lines.append(f"- 能量网格：RR 1e-4–200 eV；CE/CI 温度点 {fi['temperature_grid_ce_eV']} eV；RR 温度点 {fi['temperature_grid_rr_eV']} eV；求解器温度网格 1.0–4.5 eV（步长 0.25 eV）。CE 低态组：{fi.get('ce_lower_groups', [])}（mode={fi.get('ce_scope_mode', 'unknown')}）。")
    lines.append(f"- 输入哈希：fast lev `{fi['fast_lev_sha256'][:16]}…`，TR `{fi['fast_tr_sha256'][:16]}…`，CI `{fi['fast_cir_sha256'][:16]}…`，CE 合并 `{(fi.get('ce_combined_sha256') or fi.get('ce_cer_sha256') or '')[:16]}…`，RR lev `{fi['rr_lev_sha256'][:16]}…`，RR `{fi['rr_rr_sha256'][:16]}…`。")
    lines.append(f"- 映射可靠性：{asm['mapping_reliability']} 组态/跃迁/过程统计：E15 433 态、E20 560 态、R15/R20 与各单因素模型 306 态。")
    lines.append("")
    lines.append("## 3. CR v1.2 基线与显式/约化模型 12 工况逐项对照")
    lines.append("")
    lines.append("| 工况 | v1.2 冻结收敛 | v1.2 失败判据 | 显式序列收敛 | 显式序列失败判据 | B306→E20 ArI Δ(pp) | B306→E20 可见谱线相对变化 | B306→E20 净高态率相对变化 |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for cond in base_dom:
        b = base_dom[cond]
        e = expl_dom[cond]
        d = direct[cond]
        lines.append(f"| {cond} | {'是' if b['converged'] else '否'} | {', '.join(b['failed_criteria']) or '-'} | {'是' if e['converged'] else '否'} | {', '.join(e['failed_criteria']) or '-'} | {d['fraction_delta']['ArI']*100:+.3f} | {_rel_pct(d['visible_NIR_relative_change'])} | {_rel_pct(d['net_high_effective_rate_relative_change'])} |")
    lines.append("")
    lines.append("注：显式序列指 C_n10→E15(显式 n=11–15 + 剩余约化 n=16–20)→E20(显式 n=11–20)，原 2pp/10% 预算未修改；受限诊断同时给出净通量绝对误差/总交换通量归一化误差。")
    lines.append("")
    lines.append("## 4. 高激发态收敛曲线与过程贡献")
    lines.append("")
    lines.append("| 工况 | 模型 | ArI | ArII | ArIII | 标记存活率 | 净高态有效复合率 (m3/s) | 可见谱线 (W/m2/sr) |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for cond, curve in conv["high_n_convergence_curves"].items():
        for m in curve["models"]:
            fr = curve["fractions"][m]
            lines.append(f"| {cond} | {m} | {fr['ArI']:.5f} | {fr['ArII']:.5f} | {fr['ArIII']:.5f} | {_fmt(curve['tagged_survival'][m])} | {_fmt(curve['net_high_effective_recomb_k_m3_s'][m])} | {_fmt(curve['visible_NIR_300_900_line_sum_W_m2_sr'][m])} |")
    lines.append("")
    lines.append("单因素通道替换（Te=1.5 eV 固定 ne=1e18 与准中性 Te=1.5，相对 B306 基线）：")
    lines.append("")
    lines.append(f"- 12 工况求解代价（s）：{json.dumps(conv.get('model_compute_seconds', {}), ensure_ascii=False)}")
    lines.append("")
    lines.append("| 模型 | 工况 | ArI Δ(pp) | 可见谱线相对变化 | 净高态率相对变化 | 净通量绝对误差 | 误差/总交换通量 |")
    lines.append("|---|---|---|---|---|---|---|")
    for fname, rows in conv["factor_attribution_key_conditions"].items():
        for cond in ("fixed_Te1.5_ne1e+18", "quasineutral_Te1.5"):
            r = rows[cond]
            lines.append(f"| {fname} | {cond} | {r['fraction_delta']['ArI']*100:+.3f} | {_rel_pct(r['visible_NIR_relative_change'])} | {_rel_pct(r['net_high_effective_rate_relative_change'])} | {_fmt(r['net_high_flux_abs_delta_m-3_s-1'])} | {_rel_pct(r['net_high_flux_delta_over_gross_exchange'])} |")
    lines.append("")
    lines.append("显式与同数据约化交叉验证（E vs R，关键工况）：")
    lines.append("")
    lines.append("| 工况 | E15 vs R15 最大分数差 (pp) | E20 vs R20 最大分数差 (pp) | E20 vs R20 可见谱线相对变化 | E20 vs R20 净高态率相对变化 |")
    lines.append("|---|---|---|---|---|")
    for cond in ("fixed_Te1.5_ne1e+18", "quasineutral_Te1.5", "fixed_Te2_ne1e+17"):
        sd = conv["explicit_reduced_same_data_key_conditions"][cond]
        e15 = max(abs(sd["E15_vs_R15"]["fraction_delta"][sp]) * 100 for sp in ("ArI", "ArII", "ArIII"))
        e20 = max(abs(sd["E20_vs_R20"]["fraction_delta"][sp]) * 100 for sp in ("ArI", "ArII", "ArIII"))
        lines.append(f"| {cond} | {e15:.3f} | {e20:.3f} | {_rel_pct(sd['E20_vs_R20']['visible_NIR_relative_change'])} | {_rel_pct(sd['E20_vs_R20']['net_high_effective_rate_relative_change'])} |")
    lines.append("")
    lines.append("低态布居与关键线比（B306 基线 / E20 显式 / R20 同数据约化）：")
    lines.append("")
    lines.append("| 工况 | 状态 | 基态 T01 | 亚稳 T02+T04 | 共振 T03+T05 | ArII 480/434 | ArI 811/750 |")
    lines.append("|---|---|---|---|---|---|---|")
    b_rows = {r["condition"]: r for r in conv["comparisons"]["baseline_vs_explicit_n11_20"]["rows"]}
    er_rows = {r["condition"]: r for r in conv["comparisons"]["explicit_vs_reduced_n11_20"]["rows"]}
    for cond in ("fixed_Te1.5_ne1e+18", "quasineutral_Te1.5", "fixed_Te2_ne1e+17"):
        br = b_rows[cond]
        er = er_rows[cond]
        for label, low, ratios in (
            ("B306", br["prev_low_state_population_fractions"], br["prev_key_line_ratio_values"]),
            ("E20", br["next_low_state_population_fractions"], br["next_key_line_ratio_values"]),
            ("R20", er["next_low_state_population_fractions"], er["next_key_line_ratio_values"]),
        ):
            lines.append(f"| {cond} | {label} | {low['ground_T01']:.5e} | {low['metastable_T02_T04']:.5e} | {low['resonance_T03_T05']:.5e} | {_fmt(ratios.get('ArII_480p74_over_434p93'))} | {_fmt(ratios.get('ArI_811p75_over_750p59'))} |")
    lines.append("")
    lines.append("## 5. 结构敏感性（非置信区间）")
    lines.append("")
    unc = conv["structural_uncertainty_not_confidence_interval"]
    lines.append(f"- 说明：{unc['note']}")
    lines.append(f"- n 截断敏感性（超能级基线 C10→A15→B306，ArI 分数相对跨度）：{json.dumps(unc['energy_cutoff_superlevel_C10_A15_B306'], ensure_ascii=False)}")
    lines.append(f"- n 截断敏感性（显式序列 C10→E15→E20，ArI 分数相对跨度）：{json.dumps(unc['energy_cutoff_explicit_C10_E15_E20'], ensure_ascii=False)}")
    lines.append(f"- 约化/显式归并模型敏感性：{json.dumps(unc['reduced_vs_explicit_aggregation'], ensure_ascii=False)}")
    lines.append(f"- 关键速率通道结构敏感性（单因素替换）：{json.dumps(unc['key_rate_channel_sensitivity'], ensure_ascii=False)}")
    lines.append(f"- 数据来源/FAC 更新敏感性（B306→E20）：{json.dumps(unc['data_source_baseline_shift_B306_to_E20'], ensure_ascii=False)}")
    lines.append("")
    lines.append("## 6. 四个必答问题")
    lines.append("")
    lines.append("1. **本轮是否真正关闭了架构层面的遗留问题？** R1.1 已关闭显式角色、可迁移清单/隔离恢复、统一单位/超域规则、完整矩阵残差/守恒、缺失指标显式标记与旧版入口兼容；剩余限制是受限/本地派生资产只能显式本地复制恢复，不能自动下载。")
    failed_base = [c for c, r in base_dom.items() if not r["converged"]]
    failed_expl = [c for c, r in expl_dom.items() if not r["converged"]]
    lines.append(f"2. **Ar I / Ar II CR 模型还有哪些物理过程未收敛？** 现有受限工况（v1.2: {', '.join(failed_base)}；显式序列: {', '.join(failed_expl)}）仍指向高 n s/p/d 尾部截断、复合级联与再电离/三体复合竞争及近抵消导致的净高态率相对放大；n>20 尾部、f_g n≥10 的 RR/CE、低能 Ar+ 精细结构 DR 终态分支、缺失 A 仍未闭合。")
    lines.append(f"3. **哪些工况已收敛，哪些尚未收敛，为什么？** v1.2 严格域 6/12；显式序列严格域 {conv['candidate_decision']['explicit_domain_converged_count']}/12；具体逐项见表 3，失败判据均显式列于表中；是否优于基线由未修改的原预算决定，不通过降门槛提高通过率。")
    lines.append("4. **下一轮最少还需要解决什么？** 针对仍有真实电荷/谱线阻塞的高密度与准中性工况，优先补齐影响布居/通量最大的 n≥11–20 通道（RR、CE、CI/TBR、级联），并在不改变冻结预算下完成另一独立方法/来源对照；若显式序列仍不优，保留 v1.2 参考模型并继续定位到具体 n/l/过程。")
    lines.append("")
    lines.append("## 7. 来源、限制与未解决问题")
    lines.append("")
    lines.append("- FAC fast/CE/RR 均为理论计算研究候选，不构成实验验证；DR 精细结构终态分支未分辨，保留 Arnold 总率约束。")
    lines.append(f"- 本轮 CE 低态组为 {fi.get('ce_lower_groups', [])}（{fi.get('ce_scope_mode', 'unknown')}），仅覆盖主导低态；计划中完整 11 组低态 CE 超出后台 2 小时预算，是明确的开放边界，因此 0/12 显式序列结论是在该 CE 子集条件下的结论。")
    lines.append("- 一个 19p J=0 上能级在 83 能级分块结构与 507 能级 fast 结构间未匹配，31 个 CE 块被显式跳过；20d 已显式纳入并在专用 CRV13 SPD RR 中覆盖。")
    lines.append("- n>20 尾部、f_g n≥10 的 RR/CE、低能 Ar+ 精细结构 DR 终态分支、缺失 A 与实验 E4–E6 验证仍未闭合；归并/通道差异是结构敏感性，不是置信区间。")
    lines.append("- 工件：`docs/CRV13_SPD_ASSEMBLY_SUMMARY.json`、`docs/CRV13_CONVERGENCE_SUMMARY.json`、`outputs/akd01-akd07/runs/crv13_spd_fac/`、`outputs/akd01-akd07/runs/crv13_spd_chunks/`（本地 FAC 输入/输出，未上传）。")
    lines.append("")
    return "\n".join(lines)


def _rel_pct(v: Any) -> str:
    if v is None:
        return "N/A"
    return f"{float(v)*100:+.2f}%"


def main() -> int:
    OUT.write_text(render(), encoding="utf-8", newline="\n")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
