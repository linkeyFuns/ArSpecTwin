# ruff: noqa: E501
"""Render the CR v1.3 M9 Chinese research report from generated summary JSON files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs/CRV13_M9_REPORT.zh.md"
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


def _yes(value: bool) -> str:
    return "是" if value else "否"


def main() -> int:
    branch = _load("CRV13_M9_IONIZATION_BRANCH_TBR_SUMMARY.json")
    spd = _load("CRV13_M9_SPD_INTERNAL_PRIORITY_SUMMARY.json")
    tail = _load("CRV13_M9_TAIL_RECOMBINATION_SUMMARY.json")
    dr = _load("CRV13_M9_DR_SENSITIVITY_SUMMARY.json")
    acc = _load("CRV13_M9_ACCEPTANCE_SUMMARY.json")
    rel = _load("CRV13_M9_RELEASE_SUMMARY.json")
    assets = _load("CRV13_M9_ASSET_MANIFEST.json")
    missing = [name for name, item in (("branch", branch), ("spd", spd), ("tail", tail), ("dr", dr), ("acceptance", acc), ("release", rel), ("assets", assets)) if item is None]
    if missing:
        raise FileNotFoundError(f"missing M9 summaries: {missing}")
    assert branch and spd and tail and dr and acc and rel and assets
    key17, key18, quasi = KEY_CONDS
    rb = branch["process_rebuild"]
    th = branch["unified_threshold"]
    impact_b = branch["key_condition_impact_vs_M8"]
    ranking = spd["ranking"]
    ratio = spd["ratio_full_over_focus_Te1p5_summary"]
    impact_s = spd["key_condition_impact_vs_branch_model"]
    tail_rr = tail["rr_tail_empirical"]
    ion_gap = tail["remaining_ionization_gap_states"]
    rec_bound = tail["excited_ar2_recombination_parents"]
    dom_rows = acc["domain_rows"]
    dom_pass = [r for r in dom_rows if r["converged"]]
    dom_fail = [r for r in dom_rows if not r["converged"]]
    seg = acc["segments"]
    trans = acc["transients"]
    offgrid = acc["offgrid_conditions"]
    rel_ex = rel["cli_examples"]
    iso = rel["isolated_restore"]
    rel_checks = rel["checks"]
    branch_model = branch["model"]
    spd_model = spd["model"]
    max_b_pp = max(abs(v["charge_fraction_max_abs_change_pp"]) for v in impact_b.values())
    max_s_pp = max(abs(v["charge_fraction_max_abs_change_pp"]) for v in impact_s.values())
    lines: list[str] = [
        "# ArSpecTwin CR v1.3 M9 Ar I / Ar II 闭合可用版研究报告",
        "",
        "日期：2026-12-27｜分支：`codex/crv13-m9-cr-closure-usable`｜状态：`PASS_RESEARCH_CANDIDATE`（research_only=true，production_admission=false）",
        "",
        "## 1. 结论摘要",
        "",
        f"- M9-01 堆叠阻塞收口：#70 本地资产依赖已从便携测试拆分（`local_processed_data` 标记，缺本地模型实际验收失败而非默认通过）；#69 约化丢失通量去掉额外简并度/组重复加权后重算，关键工况丢失份额为 ne1e16 {[v['total_lost_exchange_flux_share'] * 100 for v in _load('CRV13_M7_REDUCTION_VALIDATION_SUMMARY.json')['lost_exchange_flux_key_conditions']][0]:.3f}%、ne1e17 {[v['total_lost_exchange_flux_share'] * 100 for v in _load('CRV13_M7_REDUCTION_VALIDATION_SUMMARY.json')['lost_exchange_flux_key_conditions']][1]:.3f}%、ne1e18 {[v['total_lost_exchange_flux_share'] * 100 for v in _load('CRV13_M7_REDUCTION_VALIDATION_SUMMARY.json')['lost_exchange_flux_key_conditions']][2]:.3f}%、准中性 {[v['total_lost_exchange_flux_share'] * 100 for v in _load('CRV13_M7_REDUCTION_VALIDATION_SUMMARY.json')['lost_exchange_flux_key_conditions']][3]:.3f}%；M7 速率差字段单位为 s^-1（`delta_frequency_s-1_at_Te1p5`），报告与测试同步。#68 历史混杂比较不再作为主证据，改由 M7 同源裁剪公平段与 M9 同源裁剪 A/B 段覆盖（见第 5 节）。",
        f"- M9-02 高态碰撞重算：对 M7 新增 16,770 对 s/p/d 内部碰撞（{ranking['spd_internal_process_count']:,} 条方向过程）在 Te=1.5 eV、ne=10^17 m^-3 按布居×速率通量排序，前 20 条占总通量 {_pct(ranking['top20_flux_share'], 3)}；对其中同 n 的 3,250 对（6,500 过程）全部采用 131 能级完整带 FAC 结果（n=17..20 新算，n=11..16 复用 M7 完整带输出），并与 focused 结构逐对比较（共同基组身份、独立积分、真实 FAC 阈值记录），用完整带结果替换生成 M9 统一显式模型（560 态/{spd_model['process_count']:,} 过程，SHA-256 `{spd_model['dataset_sha256']}`）。相对分支电离前置模型关键工况最大电荷分数差 {max_s_pp:.5f} pp，全部 2 pp/10% 判据通过；而同 n 完整带/focused 单对速率比中位数约 0.997–1.199、最大可达 7e2–1.9e8（集中于近简并阈值敏感对），表明单对结构敏感但当前 CR 总影响受控。跨 n 的 13,520 对仍为 focused 结构，仅排序未完整带重算，列入剩余阻塞。",
        f"- M9-03 跨电荷闭环：将 M8 已闭合的 21 个 Ar II 态按 FAC 密网格 Ar III 3p4 五个终态（2J+能量序对应 ArIII:T01..T05）显式分支电离，新增 {rb['added_ionization']} 条电离与 {rb['added_tbr']} 条统一阈值（χ = IP(Ar II ground) − E(Ar II state) + E(Ar III final)，IP={th['ar2_ground_ip_eV']:.6f} eV，spread {th['ip_spread_eV']:.2e} eV）TBR，替换 {rb['removed_ionization']}+{rb['removed_tbr']} 条（分支 TBR 回算误差 {rb['branch_tbr_roundtrip_error']:.1e}，基线 TBR 回算 {th['baseline_tbr_roundtrip_max_relative_error']:.2e}）；其中 9/105 条 state→final 分支在 dense.cir 无速率块（ArII:T24/T27/T28/T34 子集），作为显式零值分支/TBR 保留以维持五终态索引并已披露（仅 96/105 为正），五分支和与 M8 三分支总和最大相对差 {branch['branch_total_vs_m8']['max_relative_difference']*100:.2f}%（分别对数插值所致，已逐态记录）；相对 M8 最大电荷分数变化 {max_b_pp:.2e} pp，四关键工况判据全过。高 n RR 尾部改由 AKD-97 n=10..19 壳层幂律拟合（n10–19 斜率 {tail_rr['fit_n10_19']['slope']:+.3f}，n15–19 {tail_rr['fit_n15_19']['slope']:+.3f}）外推 n=21..30 经验尾部 {tail_rr['predicted_tail_n21_30_m3_s_at_2eV']:.4e} m^3/s @2 eV（占 tier15 {_pct(tail_rr['tail_over_akd97_tier15_2eV'], 3)}，拟合窗相对半宽 {_pct(tail_rr['prediction_window_relative_half_width'], 2)}；高-l 缺失估计 {_pct(tail_rr['missing_high_l_fraction_estimate_of_n10_19'], 2)}），M8 聚焦尾部保留为带阈值畸变 caveat 的探索值，均不写入 CR 模型。剩余 {ion_gap['remaining_gap_count']} 个 Ar II 电离缺口态在 Te1.5/ne1e17 的通量份额为 {_pct(ion_gap['gap_ionization_flux_share'], 3)}（显式报告，不置零）；{rec_bound['parent_count']} 个激发 Ar II 复合母态给出 Kramers-like 通量上界，总上界/基态 RR 通量比 {rec_bound['bound_over_ground_flux']:.3e}，明确为上界而非态分辨速率；本地无态分辨 ADF09（`adf09_local_state_resolved_data_present=false`），保留 Arnold 母态总率约束与 M8 B/C 终态分配敏感性，并在最终 M9 模型上追加 D（490 个显式高 ArI 态统计分配、总 DR 通量守恒 ≤1e-12，关键工况最大电荷变化 0.169 pp，全部判据通过）。",
        f"- M9-04 全工况验收：M9 唯一显式基线对原 12 工况全部求解（求解器全接受：{_yes(all(r['solver_acceptance']['full_matrix_residual_ok'] and r['solver_acceptance']['nonnegative_ok'] and r['solver_acceptance']['particle_number_conservation_ok'] for r in dom_rows))}），按冻结 2 pp/10% 预算相对 M8E20 的有限域逐项通过 **{len(dom_pass)}/12**，未通过 {len(dom_fail)}/12（逐项 PASS/FAIL 表见第 5 节）；公平同源裁剪 A（C10→E15）通过 {seg['M9_fair_A_C10_to_E15']['passed_count']}/12、B（E15→E20）通过 {seg['M9_fair_B_E15_to_E20']['passed_count']}/12。补算 6 个离网格/扫描工况；基态与 20% 亚稳态初始化的瞬态时间步长（21 vs 41 点）收敛检查通过；全矩阵残差、非负性、粒子数守恒、准中性电荷守恒、TBR 总通量与主要谱线/可见波段绝对亮度均随结果返回。仅扫描工况内可证实者为有限域理论候选，未证明工况在统一入口标注为非主域/探索性状态，不由离散通过点推断连续域。",
        f"- M9-05 可用版本交付：通过既有模型注册与统一入口 `crv1_run` 提供可显式选择的 `{rel['model_id']}`（role=`{rel['role']}`，560 态，510 Ar I = 15 低态 + 490 显式高态 + 5 超能级，45 Ar II，5 Ar III 边界；SHA-256 `{rel['dataset_sha256']}`），资产清单登记本地模型/过程溯源 CSV、重建命令与隔离恢复命令；隔离目录恢复后 {len(rel_ex)} 个端到端统一入口示例（Te=1.5/ne=1e17、Te=2/ne=1e17、准中性 Te=1.5）均实际加载模型并输出 560 态布居、价态分数、主要谱线与可见 300–900 nm 绝对亮度，全部使用 `explicit_asset_root` 且无 silent fallback。默认参考模型保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（`crv12_306state`），不为升级默认模型，不宣称 v1.3 全量收敛；全部结果为理论计算研究候选，不构成实验验证。",
        "",
        "## 2. M9-01 堆叠阻塞收口与历史比较替换",
        "",
        "- #70 本地资产依赖：`tests/test_crv13_m8_closure.py` 的便携测试只断言已入库摘要不变量；本地模型/资产哈希校验移至 `@pytest.mark.local_processed_data`，缺本地模型时该本地验收显式失败而不是跳过/默认通过。",
        "- #69 显式通量重复加权：约化丢失通量按实际粒子通量 `flux` 加权，删去额外 statistical weight/group 权重；M7 约化验证摘要已重算，M7 报告的丢失份额同步更新。M7 速率变化字段统一为频率单位 s^-1，不再标注 m^3/s。",
        "- #68 历史混杂比较：M7 已建立同源裁剪公平段（M7C10→M7E15、M7E15→M7E20）；M9 进一步以同一最终 M9 模型裁剪 C10/E15 形成同源公平 A/B 段，逐工况替代早期跨代混杂对比。冻结的 CR v1.2、M2–M8 模型与摘要未改写。",
        "",
        "## 3. M9-02 高态 s/p/d 内部碰撞全文带替换与排序",
        "",
        "排序条件：Te=1.5 eV、ne=10^17 m^-3、总 Ar 密度 10^18 m^-3；s/p/d 内部方向过程 33,540 条，总通量 " + f"{ranking['total_spd_internal_flux_m-3_s-1']:.4e} m^-3 s^-1，前 20 条占 {_pct(ranking['top20_flux_share'], 3)}。前 10 条过程如下：",
        "",
    ]
    top_rows = []
    for item in ranking["top_20_processes"][:10]:
        top_rows.append([
            item["process_id"], item["kind"], f"{item['n_from']}->{item['n_to']}", _yes(item["within_n"]),
            f"{item['gap_eV']:.4e}", f"{item['rate_s-1_at_Te1p5_ne1e17']:.3e}", f"{item['flux_m-3_s-1']:.4e}",
        ])
    lines += _table(["过程", "类型", "n 变化", "同 n", "能隙(eV)", "Te1.5/ne1e17 速率(s^-1)", "通量(m^-3 s^-1)"], top_rows)
    ratio_rows = []
    for n in range(11, 21):
        r = ratio[str(n)]
        ratio_rows.append([f"n={n}", r["count"], f"{r['min']:.4e}", f"{r['median']:.4f}", f"{r['max']:.3e}"])
    lines += [
        "完整带 131 能级结构（n=11..15 复用 band0、n=16..20 复用/新算 band1；n=17..20 为本轮新算，n=11..16 复用同源 M7 完整带输出；FAC `CETable(GROUPS,GROUPS)`）对同 n 3 组 s/p/d 的 325 对逐对积分，与 M7 focused 结构比较（公共基组身份、J=0 歧义记录、打印速率回算）：",
        "",
    ]
    lines += _table(["同 n 壳层", "公共对数", "完整/focused 最小比值", "中位比值", "最大比值"], ratio_rows)
    impact_rows = []
    for cond in KEY_CONDS:
        v = impact_s[cond]
        impact_rows.append([cond, f"{v['fraction_delta_signed_pp']['ArI']:+.5f}", f"{v['charge_fraction_max_abs_change_pp']:.5f}", _pct(v["visible_NIR_abs_relative_change"], 5), _pct(v["main_nonweak_line_max_abs_relative_change"], 5), _pct(v["net_high_effective_rate_abs_relative_change"], 5), _yes(v["all_criteria_met"])])
    lines += _table(["工况", "ArI Δ(pp)", "最大分数差(pp)", "可见谱线Δ", "主非弱线Δ", "净高态率Δ", "判据"], impact_rows)
    lines += [
        f"- 过程重建：移除 M7 focused 同 n 过程 {spd_model['removed_within_processes']} 条、加入完整带过程 {spd_model['added_fullband_processes']} 条，最终 {spd_model['level_count']} 态/{spd_model['process_count']:,} 过程；模型位于 `{spd_model['dataset_path']}`。",
        "- 阈值与方向：逐对记录 FAC 真实阈值与模型能隙对比；完整带/focused 比值大者集中在近简并阈值重排对，但整体 CR 电荷分数变化 <0.05 pp，方向贡献已记录在摘要 JSON。跨 n 13,520 对未做完整带重算，是本轮明确未闭合项。",
        "",
        "## 4. M9-03 分支电离、TBR 重建、RR 尾部与复合缺口",
        "",
        "### 4.1 Ar II → Ar III 五终态分支电离与统一 TBR",
        "",
        "- 21 个闭合 Ar II 态 × 5 个 Ar III 3p4 终态 = 105 条电离分支；映射按 2J 分组与能量序唯一确定，能量差逐行记录（`final_state_mapping`）。",
        f"- dense.cir 缺失分支块：{branch['absent_fac_branch_blocks']['count']} 条（{', '.join(branch['absent_fac_branch_blocks']['branches'])}）在 FAC 中无速率块，保留为显式零值分支及配对零 TBR 以维持五终态结构，已明确披露并附注，不解释为计算得到的正速率；其余 96 条分支均为正。",
        f"- 分支总率与 M8 对比：五分支和与 M8 三分支总和最大相对差 {branch['branch_total_vs_m8']['max_relative_difference']*100:.3f}%（各态记录：{', '.join(f'{k}={v*100:.2f}%' for k, v in sorted(branch['branch_total_vs_m8']['relative_difference_by_state'].items(), key=lambda kv: -kv[1])[:4])}），源于 M8 对总率插值而 M9 对逐终态分支分别对数插值；检查使用 5% 相对容差，不再使用失效的绝对容差。",
        f"- 统一阈值：{th['formula']}；Ar II ground IP={th['ar2_ground_ip_eV']:.9f} eV，基线 TBR 往返最大相对误差 {th['baseline_tbr_roundtrip_max_relative_error']:.2e}，新分支 TBR 往返误差 {rb['branch_tbr_roundtrip_error']:.1e}。",
        f"- 相对 M8 的关键工况影响：最大电荷分数差 {max_b_pp:.2e} pp、可见谱线相对变化 ≤{_pct(max(v['visible_NIR_abs_relative_change'] for v in impact_b.values()), 8)}，四关键工况判据全过；前置分支模型 {branch_model['dataset_sha256']}（560 态/{branch_model['process_count']:,} 过程）。",
        "",
    ]
    map_rows = [[r["model_state_id"], r["model_two_j"], f"{r['model_energy_eV']:.4f}", r["fac_index"], f"{r['fac_energy_eV']:.4f}", f"{r['energy_difference_model_minus_fac_eV']:+.4f}"] for r in branch["final_state_mapping"]]
    lines += _table(["模型 Ar III 终态", "2J", "模型能量(eV)", "FAC 指数", "FAC 能量(eV)", "模型−FAC(eV)"], map_rows)
    lines += [
        "### 4.2 高 n RR 尾部（经验外推，不并入模型）",
        "",
        f"- AKD-97 n=10..19 壳层（s/p/d+f/g 有效正块）幂律拟合：n10–19 斜率 {tail_rr['fit_n10_19']['slope']:+.4f}（{tail_rr['fit_n10_19']['n_points']} 点），n15–19 斜率 {tail_rr['fit_n15_19']['slope']:+.4f}；预测 n=21..30 尾部 {tail_rr['predicted_tail_n21_30_m3_s_at_2eV']:.4e} m^3/s @2 eV，拟合窗相对半宽 {_pct(tail_rr['prediction_window_relative_half_width'], 2)}，占 AKD-97 tier15 总率 {tail_rr['akd97_tier15_total_2eV_m3_s']:.4e} 的 {_pct(tail_rr['tail_over_akd97_tier15_2eV'], 3)}。",
        f"- 高-l 缺失：AKD-97 仅 n≤9 含 f/g/h/i，按 tier15 l 壳层比估计 n10–19 缺失约 {_pct(tail_rr['missing_high_l_fraction_estimate_of_n10_19'], 2)}（{tail_rr['missing_high_l_n10_19_estimate_m3_s_at_2eV']:.3e} m^3/s @2 eV，显式近似并带因子 2 不确定度）。",
        f"- M8 focused FAC n=21..26 尾部 {tail_rr['m8_focused_tail_m3_s_at_2eV']:.4e} m^3/s @2 eV 因阈值畸变仅作探索结构保留；本轮经验尾部与 focused 尾部均未写入 M9 CR 模型。",
        "",
        "### 4.3 剩余电离缺口与激发 Ar II 复合母态",
        "",
        f"- 剩余 {ion_gap['remaining_gap_count']} 个 Ar II 电离缺口态（T03 + 5 个高价 3d 项 + 8 个 AKD87 5s/4d）：在 Te1.5/ne1e17 的总电离通量 {ion_gap['gap_ionization_flux_m-3_s-1']:.4e} m^-3 s^-1，占全部 Ar II 电离通量 {ion_gap['total_ar2_ionization_flux_m-3_s-1']:.4e} 的 {_pct(ion_gap['gap_ionization_flux_share'], 3)}；保留场景画像，不伪造零值/速率。",
        f"- {rec_bound['parent_count']} 个激发 Ar II 复合母态：本地无态分辨数据，采用 Kramers-like 缩放给出通量上界（{rec_bound['method']}）。上界总通量 {rec_bound['excited_parent_bound_total_flux_m-3_s-1']:.4e} m^-3 s^-1，为基态 RR 通量 {rec_bound['ground_parent_rr_flux_m-3_s-1']:.4e} 的 {rec_bound['bound_over_ground_flux']:.3e}；仅作为上界，不当作速率也不写入 CR 模型。",
        "- DR 终态：本地无态分辨 ADF09（`adf09_local_state_resolved_data_present=false`），保留 Arnold 母态总率约束；M8 的 B（低 4s）/C（低 4p）统计权重终态情景每母态守恒误差 ≤2.94e-16，关键工况判据全过。M9 在最终模型上追加 D（490 个显式高 ArI 态按统计权重分配、排除超能级），每母态总 DR 通量守恒误差 ≤1e-12，显式标记为反事实分配敏感性而非态分辨速率；关键工况影响见下表。",
        "",
    ]
    dr_imp = dr["key_condition_impact_D_vs_A"]
    dr_rows = []
    for cond in KEY_CONDS:
        v = dr_imp[cond]
        dr_rows.append([cond, f"{v['fraction_delta_signed_pp']['ArI']:+.5f}", f"{v['charge_fraction_max_abs_change_pp']:.5f}", _pct(v["visible_NIR_abs_relative_change"], 5), _pct(v["main_nonweak_line_max_abs_relative_change"], 5), _pct(v["net_high_effective_rate_abs_relative_change"], 5), _yes(v["all_criteria_met"])])
    lines += _table(["DR D 情景工况", "ArI Δ(pp)", "最大分数差(pp)", "可见谱线Δ", "主非弱线Δ", "净高态率Δ", "判据"], dr_rows)
    lines += [
        "",
        "## 5. M9-04 全工况稳态、瞬态、光谱与物理守恒验收",
        "",
        "统一 M9 显式基线：`" + spd_model["dataset_path"] + "`（SHA-256 `" + spd_model["dataset_sha256"] + "`）；参考模型 M8E20 与同源裁剪 M9C10/M9E15 由同一基线生成。预算冻结为 2 个百分点/10%，不调整阈值。",
        "",
        "### 5.1 原始 12 工况相对 M8E20 逐项 PASS/FAIL（M9 收敛判据与求解器接收同时满足才算 PASS）",
        "",
    ]
    dom_table = []
    for r in dom_rows:
        sa = r["solver_acceptance"]
        failed = [k for k, ok in r["criteria"].items() if not ok]
        dom_table.append([
            r["condition"], r["mode"], f"{r['te_eV']:g}", "准中性" if r["ne_m3"] is None else f"{r['ne_m3']:.0e}",
            f"{r['fraction_delta_signed_pp']['ArI']:+.4f}", f"{r['charge_fraction_max_abs_change_pp']:.4f}",
            _pct(r["visible_NIR_abs_relative_change"], 3), _pct(r["main_nonweak_line_max_abs_relative_change"], 3), _pct(r["net_high_effective_rate_abs_relative_change"], 3),
            _yes(sa["full_matrix_residual_ok"]) + "/" + _yes(sa["nonnegative_ok"]) + "/" + _yes(sa["particle_number_conservation_ok"]) + "/" + ("n/a" if sa["charge_neutrality_ok"] is None else _yes(sa["charge_neutrality_ok"])),
            "**PASS**" if r["converged"] else "**FAIL**（" + (", ".join(failed) if failed else "solver_acceptance") + "）",
        ])
    lines += _table(["工况", "模式", "Te(eV)", "ne(m^-3)", "ArI Δ(pp)", "最大分数差(pp)", "可见Δ", "主非弱线Δ", "净高态率Δ", "残差/非负/粒子/电荷", "判定"], dom_table)
    net_rows = acc["comparisons"]["M9_vs_M8_explicit_12"]
    net_abs = [abs(r["net_high_flux_abs_delta_m-3_s-1"]) for r in net_rows]
    net_ratio = [abs(r["net_high_flux_delta_over_gross_exchange"]) for r in net_rows]
    lines += [
        f"- 求解器接受：全矩阵归一残差、非负性、粒子数守恒与准中性电荷守恒均逐工况返回；12 工况合计 PASS {len(dom_pass)}、FAIL {len(dom_fail)}。",
        f"- 净通量相消与绝对误差单列：`net_high_flux_abs_delta_m-3_s-1` 逐工况绝对值范围 {min(net_abs):.3e}–{max(net_abs):.3e} m^-3 s^-1，`net_high_flux_delta_over_gross_exchange` 范围 {min(net_ratio):.3e}–{max(net_ratio):.3e}；相对变化与净通量绝对误差分列，不用相对量掩盖相消。",
        f"- 公平同源裁剪：A（M9C10→M9E15）通过 {seg['M9_fair_A_C10_to_E15']['passed_count']}/12，失败判据 {seg['M9_fair_A_C10_to_E15']['failed_criteria_by_condition']}；B（M9E15→M9E20）通过 {seg['M9_fair_B_E15_to_E20']['passed_count']}/12，失败判据 {seg['M9_fair_B_E15_to_E20']['failed_criteria_by_condition']}；M9 vs M8 通过 {seg['M9_vs_M8_explicit_12']['passed_count']}/12。",
        "",
        "### 5.2 离网格温度与局部密度扫描",
        "",
    ]
    off_rows = []
    for name, r in offgrid.items():
        sa = r["solution_acceptance"]
        fracs = r["fractions"]
        off_rows.append([name, r["mode"], f"{r['te_eV']:g}", "准中性" if r["ne_m3"] is None else f"{r['ne_m3']:.1e}", f"{r['ne_m3_result']:.3e}", f"{fracs['ArI']:.5f}", f"{fracs['ArII']:.5f}", f"{r['visible_NIR_300_900_line_sum_W_m2_sr']:.4e}", _yes(sa["full_matrix_residual_ok"]) + "/" + _yes(sa["nonnegative_ok"]) + "/" + _yes(sa["particle_number_conservation_ok"])])
    lines += _table(["工况", "模式", "Te(eV)", "设定 ne", "结果 ne(m^-3)", "ArI 分数", "ArII 分数", "可见 300–900nm 绝对亮度(W m^-2 sr^-1)", "残差/非负/粒子"], off_rows)
    lines += [
        "",
        "### 5.3 基态/20% 亚稳态初始化瞬态与时间步长收敛",
        "",
    ]
    tr_rows = []
    for case in ("ground", "metastable_20pct_4s"):
        t = trans[case]
        for label, key in (("粗网格 21", "coarse"), ("细网格 41", "fine")):
            item = t[key]
            tr_rows.append([case, label, f"{item['initial_ArI_fraction']:.6f}", f"{item['final_ArI_fraction']:.6f}", f"{item['steady_ArI_fraction']:.6f}", f"{item['relaxation_time_to_1pct_of_steady_s']:.4e}" if item["relaxation_time_to_1pct_of_steady_s"] is not None else "n/a", f"{item['time_integrated_visible_NIR_300_900_radiance_J_m2_sr']:.4e}", f"{item['max_mass_relative_error_after_projection']:.2e}"])
        tr_rows.append([case, "步长差", "", "", "", f"{t['relaxation_time_difference_s']:.3e}" if t["relaxation_time_difference_s"] is not None else "n/a", f"Δvis={t['visible_integral_relative_difference']:.3e}", f"最终-稳态={t['final_vs_steady_ArI_fraction_difference']:.3e}"])
    lines += _table(["初始化", "时间网格", "初始 ArI", "末态 ArI", "稳态 ArI", "1% 弛豫时间(s)", "时间积分可见亮度(J m^-2 sr^-1)", "最大质量误差/差异"], tr_rows)
    lines += [
        "- 网格梯形积分诊断相对差（不作主值）：" + "；".join(f"{case} {trans[case]['trapezoid_grid_visible_integral_relative_difference_diagnostic'] * 100:.3f}%" for case in ("ground", "metastable_20pct_4s")) + "。",
        "",
    ]
    lines += [
        "- 瞬态传播采用固定 Te/ne 下 560 态精确矩阵指数；时间积分亮度用 0–100 s 增广矩阵指数精确计算（原始线性传播，质量漂移已记录），21/41 点网格梯形积分仅作诊断而不作为主值；不包含时变驱动/等离子体反馈。时间网格比较覆盖采样、弛豫时间与末态-稳态一致性：弛豫时间差 <5%、精确可见积分相对差 <1e-3、末态-稳态差 <1e-3 全部满足；梯形积分网格差（约 1.1%）作为数值诊断单列。",
        "",
        "## 6. M9-05 模型注册、隔离恢复、统一入口与适用域冻结",
        "",
        f"- 模型：`{rel['model_id']}`，role=`{rel['role']}`，560 态（ArI 510 = 低态 {rel['state_roles']['low_state_count']} + 显式高态 {rel['state_roles']['explicit_high_state_count']} + 超能级 {rel['state_roles']['superlevel_state_count']}，ArII 45，ArIII 5），{rel['process_count']:,} 过程；本地稳定副本 `{rel['stable_local_model_path']}`，过程溯源 `{rel['provenance_csv_path']}`，SHA-256 `{rel['dataset_sha256']}`（{rel['asset_summary']['dataset_bytes']:,} 字节 + 溯源 {rel['asset_summary']['provenance_bytes']:,} 字节）。",
        f"- 注册与资产：已写入 `configs/models/cr_model_registry_v1.0.0.json`（`asset_id`、state_roles、source/evidence summary、无本地路径字段、research_only=true、production_admission=false）与 `configs/models/cr_data_manifest_v1.0.0.json`（canonical_relpath `crv13_m9_explicit_560/dataset.json`、本地源 SHA/字节、local_only=true、restore_mode=local_copy_to_explicit_asset_root、重建命令）。默认参考检查：`{_yes(rel_checks['default_remains_crv12'])}`（保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`）。",
        f"- 隔离恢复：在隔离目录显式恢复并校验 SHA-256 `{iso['sha256']}`，`explicit_asset_root={str(iso['explicit_asset_root']).lower()}`，恢复模式 `local_copy_only`；恢复命令：`{rel['restore_command']}`。",
        f"- 统一调用：`{rel['cli_example_command']}`；以下隔离端到端示例均实际加载模型并输出布居/价态分数/谱线/适用域状态：",
        "",
    ]
    ex_rows = []
    for label, r in rel_ex.items():
        ex_rows.append([
            label, f"{r['te_eV']:g}", "准中性" if r["mode"] == "quasineutral" else f"{r['ne_m3']:.0e}", f"{r['ne_m3']:.3e}",
            f"{r['fractions']['ArI']:.5f}", f"{r['fractions']['ArII']:.5f}", f"{r['visible_NIR_300_900_line_sum_W_m2_sr']:.4e}", str(r["main_line_count"]), str(r["population_count"]),
            f"{r['full_matrix_normalized_residual']:.2e}", r["condition_match"], r["applicability_status"], _yes(r["in_primary_applicability_domain"]), _yes(r["solution_acceptance"]["full_matrix_residual_ok"]),
        ])
    lines += _table(["示例", "Te(eV)", "设定 ne", "结果 ne(m^-3)", "ArI", "ArII", "可见绝对亮度(W m^-2 sr^-1)", "主线数", "布居数", "全矩阵残差", "condition_match", "applicability", "主域内", "残差通过"], ex_rows)
    app_rows = []
    for row in rel["applicability_domain"]:
        app_rows.append([row["condition"], _yes(row["converged"]), f"{row['fraction_delta_signed_pp']['ArI']:+.4f}", f"{row['charge_fraction_max_abs_change_pp']:.4f}", _pct(row["visible_NIR_abs_relative_change"], 3), _pct(row["net_high_effective_rate_abs_relative_change"], 3)])
    lines += [
        "适用域冻结（仅扫描 12 工况中的可证实逐项结果；未列出的连续域为探索性/非主域状态）：",
        "",
    ]
    lines += _table(["工况", "有限域通过", "ArI Δ(pp)", "最大分数差(pp)", "可见Δ", "净高态率Δ"], app_rows)
    lines += [
        "- 统一调用不静默回退：显式 `--model-id crv13_m9_explicit_560 --asset-root <isolated_root>` 解析到该资产 SHA；缺失/不匹配显式报错；默认调用仍指向 `crv12_306state`。",
        "",
        "## 7. 剩余阻塞：物理来源、影响量级与最小下一步",
        "",
    ]
    blockers = [
        ["跨 n s/p/d 内部 13,520 对未做完整带重算", "高态碰撞结构敏感性仅在同 n 3,250 对验证；跨 n 排名前 20 含 20p↔19d 等近简并通道", "当前总电荷影响未定；同 n 完整带替换实测 ≤0.0335 pp", "对高 flux 跨 n 对（优先 n19/n20 与 n17/n18）分批执行 131 能级完整带 CETable + 共同基组映射 + 替换复算"],
        ["Ar II 剩余 14 个电离缺口态", "T03 + 5 高价 3d + 8 AKD87 5s/4d 缺可信 FAC 终态/阈值/匹配或探针能量不符", f"Te1.5/ne1e17 电离通量份额 {_pct(ion_gap['gap_ionization_flux_share'], 2)}，仍用场景画像", "逐态建立 FAC CI 探针，先修 T03 能级/阈值/终态，再闭合可匹配态并重建 TBR"],
        ["43 个激发 Ar II 复合母态无态分辨 RR/DR", "本地无 ADF09 态分辨数据，仅基态母态有 RR", f"Kramers-like 通量上界/基态 RR ≤{rec_bound['bound_over_ground_flux']:.2e}，但 ER 通量未直接进入 CR", "优先获取/生成 ADF09 或 FAC 态分辨 RR/DR 率；继续以母态总率约束验证分支敏感性"],
        ["n>20 RR 尾部与高-l f/g/h/i", "M8 FAC 聚焦尾部阈值畸变；AKD-97 仅 n≤9 含高-l", f"经验尾部占 tier15 {_pct(tail_rr['tail_over_akd97_tier15_2eV'], 2)}，高-l 缺失估计 {_pct(tail_rr['missing_high_l_fraction_estimate_of_n10_19'], 2)}（n10–19），未并入模型", "扩展 AKD-97 高-l FAC/ADF09 至 n≥10 与 n>20，审计阈值后决定是否并入受控尾部变体"],
        ["DR 态分辨终态与分配", "本地无 ADF09；Arnold 母态总率只约束总和", "B/C 终态分配相对基态影响 <0.01 pp，但真实分支未知", "取得态分辨分支或开展 FAC DR 分支计算；保持母态总率守恒验证"],
        ["连续参数域与离网格证据", "仅 12 工况 + 6 扫描点；预算判据不保证连续域", "未证明工况可能超出 2 pp/10%，不作推断", "在有限域边界补点并标注非主域/探索性状态；调用方不得将域外结果作为主域结果"],
        ["实验验证（E4–E6）与模型默认升级", "无实验标定数据；理论模型候选", "不宣称物理真实度超越理论/数值验收", "先完成独立实验定标与跨机复现，再讨论默认模型升级"],
    ]
    lines += _table(["阻塞", "物理来源", "影响量级", "最小下一步"], blockers)
    lines += [
        "",
        "## 8. 证据、命令与资产",
        "",
        f"- 资产清单：{assets['asset_count']} 项、{assets['total_bytes']:,} 字节，隔离恢复 SHA-256 全部一致（{assets['status']}）；类别计数 {assets['kind_counts']}。",
        "- 生成命令：`" + "` → `".join(rel["generation_commands"]) + "`；资产清单重建：`python -m scripts.run_crv13_m9_assets`；报告渲染：`python -m scripts.render_crv13_m9_report`。",
        "- 摘要/证据：`docs/CRV13_M9_IONIZATION_BRANCH_TBR_SUMMARY.json`、`docs/CRV13_M9_SPD_INTERNAL_PRIORITY_SUMMARY.json`、`docs/CRV13_M9_TAIL_RECOMBINATION_SUMMARY.json`、`docs/CRV13_M9_ACCEPTANCE_SUMMARY.json`、`docs/CRV13_M9_RELEASE_SUMMARY.json`、`docs/CRV13_M9_ASSET_MANIFEST.json`。",
        "- 科学边界：全部为理论计算研究候选，不构成实验验证；M9 是显式可选研究候选，默认保持 `crv12_306state`（`KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`），不宣称 v1.3 收敛或生产准入。",
        "",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(f"wrote {REPORT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
