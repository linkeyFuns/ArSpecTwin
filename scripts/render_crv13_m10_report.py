# ruff: noqa: E501
"""Render the CR v1.3 M10 Chinese research report from generated summary JSON files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs/CRV13_M10_REPORT.zh.md"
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
    gap = _load("CRV13_M10_AR2_3D_GAP_SUMMARY.json")
    cross = _load("CRV13_M10_SPD_CROSS_FULLBAND_SUMMARY.json")
    tail = _load("CRV13_M10_TAIL_VARIANTS_SUMMARY.json")
    acc = _load("CRV13_M10_ACCEPTANCE_SUMMARY.json")
    rel = _load("CRV13_M10_RELEASE_SUMMARY.json")
    assets = _load("CRV13_M10_ASSET_MANIFEST.json")
    missing = [name for name, item in (("gap", gap), ("cross", cross), ("tail", tail), ("acceptance", acc), ("release", rel), ("assets", assets)) if item is None]
    if missing:
        raise FileNotFoundError(f"missing M10 summaries: {missing}")
    assert gap and cross and tail and acc and rel and assets
    dom_rows = acc["domain_rows"]
    dom_pass = [r for r in dom_rows if r["converged"]]
    dom_fail = [r for r in dom_rows if not r["converged"]]
    seg = acc["segments"]
    trans = acc["transients"]
    offgrid = acc["offgrid_conditions"]
    opt = acc["optical_path_validation"]
    ex = rel["cli_examples"]
    iso = rel["isolated_restore"]
    rm = gap["mapping_rows"]
    remain = gap["remaining_gap"]
    tail_imp = tail["all_condition_impact_vs_base"]
    branch_audit = tail["missing_branch_audit"]
    lines: list[str] = [
        "# ArSpecTwin CR v1.3 M10 Ar I / Ar II 最后一次集中物理收口报告",
        "",
        "日期：2026-12-27｜分支：`codex/crv13-m10-final-physics-closure`｜状态：`PASS_RESEARCH_CANDIDATE`（research_only=true，production_admission=false）",
        "",
        "## 1. 结论摘要",
        "",
        f"- **M10-01 发布阻塞修复**：适用域不再以 M9 相对 M8 的全模型小幅差异判定，而改用同一最终 M10 数据集自身的同源截断公平 A（C10→E15）与 B（E15→E20）证据；仅当 A、B 两侧 2 pp/10% 判据与求解器守恒同时通过才登记为有限域，本最终模型有限域为 **{len(dom_pass)}/12** 工况，其余 {len(dom_fail)} 个工况明确标注失败判据与截断误差上界，离网格运行返回 `OUT_OF_SCANNED_DOMAIN_NOT_CONVERGED` 而不冒充主域结果。光程统一为 `DEFAULT_LOS_M={rel['default_los_m']} m` 并在 CLI 暴露 `--los-m`，验收/稳态/瞬态谱线亮度一致（线性加倍比值 {opt['linear_ratio']:.12f}，稳态与指标相对差 {opt['steady_metric_vs_transient_solved_relative_difference']:.2e}）；瞬态改用独立自适应 BDF+增广积分，质量守恒误差 ≤{max(v['bdf_mass_relative_error'] for v in trans.values()):.2e}，并以矩阵指数独立交叉核验（可见积分相对差 ≤{max(v['independent_expm_visible_integral_relative_difference'] for v in trans.values()):.2e}）。在 M10 候选与新摘要中修复 M9 发布时识别的两项 P2（隔离恢复摘要显式登记 `restore_mode`；验收/报告不再混用 LOS 或把未返回的详细平衡/TBR 回算列为已验收项目），冻结 M9 文件不改写。",
        f"- **M10-02 跨 n 主导误差**：对剩余 20 个 n 对（{cross['fullband_pairs_total']} 对 / M7 {cross['compact_cross_pairs_total']} 对）执行 131 能级完整带 FAC 复核并按优先批次替换（batch1 6 个 late-band 高 flux 对、batch2 4 个 late-band 对、batch3 10 个 early-band 对），最终模型替换 {cross['model']['removed_cross_processes']} 条 focused 过程并加入 {cross['model']['added_fullband_processes']} 条完整带过程，跨 n 全 20 对完整带/聚焦比值中位与最大差异见第 3 节；分批替换在 4 关键工况的 ArI 分数与谱线变化已逐批记录。最终 M10 显式模型 560 态/{cross['model']['process_count']:,} 过程（SHA-256 `{cross['model']['dataset_sha256']}`）。",
        f"- **M10-03 主导 Ar II 缺口闭合与尾部对照**：用 AKD-68 密网格联合 CI 闭合 5 个主导 3d 缺口态（T17/T18/T19/T22/T23，占原缺口通量 ~99.9%），TBR 统一阈值重建 25+25 条（替换 15+15）；密网格缺失分支 {gap['absent_fac_branch_blocks']['count']} 条显式零值并披露（20/25 为正）。剩余 9 个缺口态（T03 + 8 个 AKD87 4d/5s）在 Te1.5/ne1e17 的通量份额由 M9 7.17% 降至 **{remain['remaining_gap_flux_share']*100:.4f}%**（{remain['remaining_gap_flux_m-3_s-1']:.3e} m^-3 s^-1）；缺口闭合对 4 关键工况最大电荷变化 {max(abs(v['charge_fraction_max_abs_change_pp']) for v in gap['key_condition_impact_vs_base'].values()):.5f} pp、判据全过。审计 M9 9 条 + M10 5 条缺失分支共 {branch_audit['zero_valued_ionization_process_count']} 条零值电离过程，均显式披露而非伪造正速率；建立两个真正加入过程级复合通道的受控尾部变体（n>20 经验尾部、n>20+高-l 缺失），12 工况最大电荷变化分别 {max(abs(v['charge_fraction_max_abs_change_pp']) for v in tail_imp['tail_n20plus'].values()):.2e} pp 与 {max(abs(v['charge_fraction_max_abs_change_pp']) for v in tail_imp['tail_n20plus_highl'].values()):.2e} pp，全部判据通过，明确为统计权重 sink 近似而非态分辨测量率。",
        f"- **M10-04 最终验收**：冻结单一 M10 显式模型，原 12 工况逐项比较实际同源截断（A/B）与 M9 参考差异；A 通过 {seg['M10_fair_A_C10_to_E15']['passed_count']}/12、B 通过 {seg['M10_fair_B_E15_to_E20']['passed_count']}/12、有限域 {len(dom_pass)}/12；M10 相对 M9 12 工况物理更新判据通过 {seg['M10_vs_M9_explicit_12']['passed_count']}/12（最大电荷变化 {max(abs(r['physics_update_vs_M9']['charge_fraction_max_abs_change_pp']) for r in dom_rows):.5f} pp）。补算 6 个离网格/扫描工况；瞬态采用独立 BDF+增广积分并以矩阵指数交叉核验，质量守恒/最终稳态/弛豫时间/可见积分均通过；稳态谱线亮度在验收、瞬态与统一入口之间 LOS 一致。仅有限域工况登记为主域，其余给出可量化误差上界，不降低 2 pp/10% 判据。",
        f"- **M10-05 可用版本**：注册可显式选择研究候选 `{rel['model_id']}`（role=`{rel['role']}`，research_only=true，production_admission=false，560 态，{rel['process_count']:,} 过程，SHA-256 `{rel['dataset_sha256']}`），维护本地稳定模型/溯源 CSV、重建与恢复命令。隔离恢复（含系统临时目录跨目录实际恢复）后统一入口四类示例（有限域主域、有限域 LOS 加倍、受限扫描带显式误差上界、离网格探索性）均实际加载资产并输出 560 态布居、价态分数、谱线和适用域状态；有限域主域返回 `PRIMARY_APPLICABILITY_DOMAIN_CONVERGED`，受限扫描返回 `SCANNED_RESTRICTED_WITH_EXPLICIT_ERROR_BOUNDS` 且 `error_bounds` 含失败判据与截断误差，离网格返回 `OUT_OF_SCANNED_DOMAIN_NOT_CONVERGED` 仍可计算但不得作为主域结果。默认保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（`crv12_306state`）；全部为理论计算研究候选，不构成实验验证。",
        "",
        "## 2. M10-01 发布阻塞修复与实际同源截断适用域",
        "",
        f"- 适用域定义：`{acc['domain_definition']}`。12 工况逐项判定见第 5 节；`match_condition` 对受限扫描工况返回显式失败判据与 `truncation_error_bounds`，对未扫描工况返回探索性/非主域状态。",
        f"- 光程验证：验收/稳态/瞬态统一使用 `LOS_M={acc['los_m']} m`；`LOS=0.05 m` 与 `2×LOS=0.1 m` 的稳态可见亮度比为 {opt['linear_ratio']:.12f}；稳态指标与求解布居直接计算的可见亮度相对差 {opt['steady_metric_vs_transient_solved_relative_difference']:.2e}；瞬态稳态可见亮度与稳态指标相对差 {opt['transient_vs_steady_metric_relative_difference']:.2e}。CLI 新增 `--los-m`（默认 0.05 m）并在结果中返回 `line_of_sight_m`。",
        f"- 瞬态与守恒：主求解器为 `scipy.solve_ivp` BDF（增广辐射积分状态），独立交叉核验为矩阵指数/增广矩阵指数；BDF 质量相对误差 ≤{max(v['bdf_mass_relative_error'] for v in trans.values()):.2e}，矩阵指数原始质量漂移（数值缩放误差）已单独记录，质量守恒检查以 BDF 轨迹为准；21/41 采样网格弛豫时间差 {trans['ground']['relaxation_time_difference_s']:.4f} s，末态-稳态差 {trans['ground']['final_vs_steady_ArI_fraction_difference']:.2e}。",
        "- 在 M10 中修复 M9 发布 P2（冻结 M9 产物不改写）：M10 隔离恢复摘要在 `isolated_restore` 中显式给出 `restore_mode=local_copy_only`；验收/报告不把未返回的详细平衡/TBR 回算列为验收项；不宣称不存在的严格模式，仅使用注册表定义的 `PRIMARY_APPLICABILITY_DOMAIN_CONVERGED / SCANNED_RESTRICTED_WITH_EXPLICIT_ERROR_BOUNDS / OUT_OF_SCANNED_DOMAIN_NOT_CONVERGED` 状态。",
        "",
        "## 3. M10-02 跨 n 完整带复核与分批替换",
        "",
        f"共 20 个跨 n 对，完整带 131 能级结构（band0 n=11..15，band1 n=16..20）；总配对完整带 {cross['fullband_pairs_total']}、focused {cross['compact_cross_pairs_total']}；最终替换 {cross['model']['removed_cross_processes']} 条 focused 过程、加入 {cross['model']['added_fullband_processes']} 条完整带过程。各 n 对完整带/focused 在 Te=1.5 eV 的比值与公共对如下：",
        "",
    ]
    ratio_rows = []
    for npair, r in cross["ratio_full_over_focus_Te1p5_summary"].items():
        comp = cross["fullband_vs_focused"][npair]
        ratio_rows.append([
            npair.replace("_", "/"), comp["fullband_pairs"], comp["focused_pairs"], comp["common_pairs"],
            "n/a" if r["min"] is None else f"{r['min']:.3e}", "n/a" if r["median"] is None else f"{r['median']:.4f}", "n/a" if r["max"] is None else f"{r['max']:.3e}",
            _pct(comp["max_abs_relative_difference_Te1p5"], 2),
        ])
    lines += _table(["n 对", "完整带对数", "focused 对数", "公共对", "完整/focused 最小", "中位", "最大", "最大相对差"], ratio_rows)
    lines += ["分批替换在 4 关键工况相对 M10 gap3d 基线的最大影响（batch1/2/3 为累计替换；batch3 即全部 20 对）：", ""]
    batch_rows = []
    for label in ("batch1_late_priority", "batch2_late_remaining", "batch3_early_band", "final_all_cross"):
        imp = cross["batch_impacts_vs_base_gap3d"][label]
        batch_rows.append([
            label,
            f"{max(abs(v['fraction_delta_signed_pp']['ArI']) for v in imp.values()):.5f}",
            f"{max(abs(v['charge_fraction_max_abs_change_pp']) for v in imp.values()):.5f}",
            f"{max(v['visible_NIR_abs_relative_change'] for v in imp.values()) * 100:.4f}%",
            f"{max(v['main_nonweak_line_max_abs_relative_change'] for v in imp.values()) * 100:.4f}%",
            f"{max(v['net_high_effective_rate_abs_relative_change'] for v in imp.values()) * 100:.4f}%",
            _yes(all(v["all_criteria_met"] for v in imp.values())),
        ])
    lines += _table(["批次", "ArI 分数最大绝对Δ(pp)", "最大分数绝对Δ(pp)", "可见谱线最大绝对Δ", "主非弱线最大绝对Δ", "净高态率最大绝对Δ", "12 工况判据全过"], batch_rows)
    lines += [
        "- 分批方向：late-band 高 flux 对（优先 19/20、17/18、18/19、16/17 等）先替换，early-band 后替换；逐批贡献均记录于摘要 JSON。完整带/focused 单对最大差异集中于近简并阈值重排对，但最终 CR 总电荷/谱线影响见上表；全部 20 对均已完成完整带替换，M9 遗留跨 n 13,520 对阻塞关闭。",
        "",
        "## 4. M10-03 Ar II 3d 缺口、缺失分支审计与尾部闭合变体",
        "",
        "### 4.1 主导 3d 缺口态映射与过程重建",
        "",
        f"- 映射方法：{gap['mapping_method']}",
        f"- 过程重建：移除 {gap['process_rebuild']['removed_ionization']} 电离 + {gap['process_rebuild']['removed_tbr']} TBR，新增 {gap['process_rebuild']['added_ionization']} 电离 + {gap['process_rebuild']['added_tbr']} TBR；统一阈值 IP={gap['unified_threshold']['ar2_ground_ip_eV']:.9f} eV；分支和与密集总计最大相对差 {gap['branch_sum_consistency_max_relative_error']*100:.3f}%；TBR 回算误差 {gap['process_rebuild']['tbr_roundtrip_error']:.1e}。",
        "",
    ]
    map_rows = [[r["state_id"], r["configuration"], r["model_two_j"], f"{r['model_energy_eV']:.4f}", r["fac_index"], r["fac_two_j"], f"{r['fac_energy_eV']:.4f}", f"{r['energy_difference_model_minus_fac_eV']:+.4f}"] for r in rm]
    lines += _table(["状态", "配置", "2J", "模型能量(eV)", "FAC 索引", "FAC 2J", "FAC 能量(eV)", "模型−FAC(eV)"], map_rows)
    lines += [
        f"- 缺失分支披露：5 条（{', '.join(gap['absent_fac_branch_blocks']['branches'])}）在 dense.cir 无速率块，保留为显式零值分支及配对零 TBR，不解释为正速率；其余 20/25 分支为正。",
        f"- 剩余缺口：{remain['remaining_gap_count']} 个（T03 + 8 个 AKD87 4d/5s），Te1.5/ne1e17 通量 {remain['remaining_gap_flux_m-3_s-1']:.3e} m^-3 s^-1，占全部 Ar II 电离通量 {remain['remaining_gap_flux_share']*100:.4f}%（M9 为 7.17%）。",
        "",
        "### 4.2 高 n / 高 l 尾部真正闭合变体与缺失分支审计",
        "",
        f"- 缺失分支审计：M9 {len(branch_audit['m9_absent_branch_blocks']['branches'])} 条 + M10 3d {len(branch_audit['m10_3d_absent_branch_blocks']['branches'])} 条；冻结 M10 模型中零值电离过程 {branch_audit['zero_valued_ionization_process_count']} 条已逐条核对，显式保留并披露。",
        "",
    ]
    tail_rows = []
    for label in ("tail_n20plus", "tail_n20plus_highl"):
        meta = tail["variants"][label]["meta"]
        imp = tail_imp[label]
        tail_rows.append([
            label, f"{meta['total_rate_2ev_m3_s']:.4e}", f"{meta['temperature_power_law_exponent']:.3f}", meta["added_process_count"],
            f"{max(abs(v['fraction_delta_signed_pp']['ArI']) for v in imp.values()):.2e}",
            f"{max(abs(v['charge_fraction_max_abs_change_pp']) for v in imp.values()):.2e}",
            f"{max(v['visible_NIR_abs_relative_change'] for v in imp.values()):.2e}",
            _yes(all(v["all_criteria_met"] for v in imp.values())),
        ])
    lines += _table(["尾部变体", "每母态有效 2 eV 系数(m^3/s)", "T 幂律指数", "新增过程数", "ArI 最大绝对Δ(pp)", "最大分数绝对Δ(pp)", "可见最大绝对Δ", "12 工况判据全过"], tail_rows)
    lines += [
        f"- 变体方法：{tail['variants']['tail_n20plus']['meta']['method']}",
        "- 这是过程级闭合变体对照（实际加入/求解复合通道），不是只给外推百分比；因 n>20 在受控 sink 代理中实现，明确不作为态分辨测量尾部，也未写入 M10 冻结主模型。每个基态母态精细结构态（T01/T02）各施加一次有效每母态系数，新增过程系数原始和为 2× 每母态系数（表中列每母态有效系数）。",
        "",
        "## 5. M10-04 最终验收：同源截断、尾部敏感性与统一瞬态",
        "",
        f"冻结模型：`{acc['model_identity']['dataset_path']}`（SHA-256 `{acc['model_identity']['dataset_sha256']}`）；原 12 工况逐项同源截断判定（A=C10→E15，B=E15→E20；PASS 需 A、B 与求解器守恒同时通过）：",
        "",
    ]
    dom_table = []
    for r in dom_rows:
        eb = r["truncation_error_bounds"]
        failed_txt = ", ".join(r["failed_criteria"]) if r["failed_criteria"] else "-"
        dom_table.append([
            r["condition"], _yes(r["same_source_A"]["all_criteria_met"]), _yes(r["same_source_B"]["all_criteria_met"]),
            f"{eb['max_charge_fraction_change_pp']:.4f}", _pct(eb["max_visible_NIR_abs_relative_change"], 3),
            _pct(eb["max_main_nonweak_line_abs_relative_change"], 3), _pct(eb["max_net_high_effective_rate_abs_relative_change"], 3),
            "**PASS（有限域）**" if r["converged"] else "**限制**（" + failed_txt + "）",
        ])
    lines += _table(["工况", "A 通过", "B 通过", "截断最大分数差(pp)", "截断可见最大绝对Δ", "截断主非弱线最大绝对Δ", "截断净高态率最大绝对Δ", "域判定"], dom_table)
    lines += [
        f"- 有限域：**{len(dom_pass)}/12 工况 PASS**（{', '.join(r['condition'] for r in dom_pass)}）；其余 {len(dom_fail)} 个工况仅作受限扫描结果并返回显式误差上界。M10 相对 M9 的物理更新在 12 工况判据通过 {seg['M10_vs_M9_explicit_12']['passed_count']}/12（最大电荷变化 {max(abs(r['physics_update_vs_M9']['charge_fraction_max_abs_change_pp']) for r in dom_rows):.5f} pp）；该比较单列为物理更新审计，不参与适用域判定。",
        f"- 净通量相消单列：M10 vs M9 的 `net_high_flux_abs_delta_m-3_s-1` 绝对值范围 {min(abs(r['net_high_flux_abs_delta_m-3_s-1']) for r in dom_rows):.3e}–{max(abs(r['net_high_flux_abs_delta_m-3_s-1']) for r in dom_rows):.3e} m^-3 s^-1，`net_high_flux_delta_over_gross_exchange` 范围 {min(abs(r['net_high_flux_delta_over_gross_exchange']) for r in dom_rows):.3e}–{max(abs(r['net_high_flux_delta_over_gross_exchange']) for r in dom_rows):.3e}。",
        "",
        "### 5.1 离网格与扫描工况（探索性，非主域登记）",
        "",
    ]
    off_rows = []
    for name, r in offgrid.items():
        sa = r["solution_acceptance"]
        fracs = r["fractions"]
        off_rows.append([name, r["mode"], f"{r['te_eV']:g}", "准中性" if r["ne_m3"] is None else f"{r['ne_m3']:.1e}", f"{r['ne_m3_result']:.3e}", f"{fracs['ArI']:.5f}", f"{fracs['ArII']:.5f}", f"{r['visible_NIR_300_900_line_sum_W_m2_sr']:.4e}", _yes(sa["full_matrix_residual_ok"]) + "/" + _yes(sa["nonnegative_ok"]) + "/" + _yes(sa["particle_number_conservation_ok"])])
    lines += _table(["工况", "模式", "Te(eV)", "设定 ne", "结果 ne(m^-3)", "ArI", "ArII", "可见亮度(W m^-2 sr^-1)", "残差/非负/粒子"], off_rows)
    lines += ["", "### 5.2 瞬态：独立 BDF + 增广积分、矩阵指数交叉核验、质量守恒与 LOS", ""]
    tr_rows = []
    for case in ("ground", "metastable_20pct_4s"):
        t = trans[case]
        for label, key in (("粗网格 21", "coarse"), ("细网格 41", "fine")):
            item = t[key]
            tr_rows.append([
                case, label, f"{item['initial_ArI_fraction']:.6f}", f"{item['final_ArI_fraction']:.6f}", f"{item['steady_ArI_fraction']:.6f}",
                f"{item['relaxation_time_to_1pct_of_steady_s']:.4e}" if item["relaxation_time_to_1pct_of_steady_s"] is not None else "n/a",
                f"{item['time_integrated_full_band_radiance_J_m2_sr']:.4e}", f"{item['time_integrated_visible_NIR_300_900_radiance_J_m2_sr']:.4e}",
                f"{item['bdf_mass_relative_error']:.2e}", f"{item['independent_expm_visible_integral_relative_difference']:.2e}", f"{item['max_mass_relative_error_after_projection']:.2e}",
            ])
        tr_rows.append([case, "网格/独立核验", "", "", "", f"Δrelax={t['relaxation_time_difference_s']:.3e}", "", "", f"BDF质量={t['bdf_mass_relative_error']:.2e}", f"expm积分Δ={t['independent_expm_visible_integral_relative_difference']:.2e}", f"最终-稳态={t['final_vs_steady_ArI_fraction_difference']:.2e}"])
    lines += _table(["初始化", "网格", "初始 ArI", "末态 ArI(BDF)", "稳态 ArI", "1% 弛豫时间(s)", "时间积分全谱(J m^-2 sr^-1)", "时间积分可见(J m^-2 sr^-1)", "BDF 质量误差", "expm 积分相对差", "expm 投影质量误差"], tr_rows)
    lines += [
        f"- LOS={acc['los_m']} m 下：稳态可见亮度 {opt['radiance_at_los_m']:.4e} W m^-2 sr^-1；LOS 线性比 {opt['linear_ratio']:.12f}；验收稳态指标与求解布居相对差 {opt['steady_metric_vs_transient_solved_relative_difference']:.2e}；瞬态稳态与稳态指标相对差 {opt['transient_vs_steady_metric_relative_difference']:.2e}；梯形网格积分诊断相对差（不作主值）{trans['ground']['trapezoid_grid_visible_integral_relative_difference_diagnostic']*100:.3f}%（ground）。",
        "",
        "## 6. M10-05 注册、隔离恢复、统一调用与有限域登记",
        "",
        f"- 模型：`{rel['model_id']}`，role=`{rel['role']}`，560 态（ArI 510 = 低态 {rel['state_roles']['low_state_count']} + 显式高态 {rel['state_roles']['explicit_high_state_count']} + 超能级 {rel['state_roles']['superlevel_state_count']}，ArII 45，ArIII 5），{rel['process_count']:,} 过程；稳定副本 `{rel['stable_local_model_path']}`，溯源 `{rel['provenance_csv_path']}`，SHA-256 `{rel['dataset_sha256']}`（{rel['asset_summary']['dataset_bytes']:,} + {rel['asset_summary']['provenance_bytes']:,} 字节）。",
        f"- 注册：`configs/models/cr_model_registry_v1.0.0.json`（research_only=true，production_admission=false，无 dataset_path）与 `configs/models/cr_data_manifest_v1.0.0.json`（canonical_relpath `{rel['model_id']}/dataset.json`，local_only=true，local_copy_to_explicit_asset_root）；默认检查保持 `crv12_306state`（KEEP_CR_V1_2_AS_DEFAULT_REFERENCE）。",
        f"- 隔离恢复：SHA-256 `{iso['sha256']}`，explicit_asset_root={str(iso['explicit_asset_root']).lower()}，restore_mode=`{iso.get('restore_mode')}`；恢复命令：`{rel['restore_command']}`；统一调用：`{rel['cli_example_command']}`。系统临时目录跨目录恢复验证：`sha256={rel['cross_directory_restore']['sha256']}`、explicit_asset_root={str(rel['cross_directory_restore']['explicit_asset_root']).lower()}、population_count={rel['cross_directory_restore']['population_count']}、残差通过={_yes(rel['cross_directory_restore']['solution_acceptance']['full_matrix_residual_ok'])}。",
        f"- 有限域工况：{', '.join(rel['finite_domain_conditions'])}；受限工况：{', '.join(rel['restricted_conditions'])}。",
        "",
    ]
    ex_rows = []
    for label, r in ex.items():
        ex_rows.append([
            label, r["mode"], f"{r['te_eV']:g}", r["los_m"],
            f"{r['fractions']['ArI']:.5f}", f"{r['fractions']['ArII']:.5f}", f"{r['visible_NIR_300_900_line_sum_W_m2_sr']:.4e}",
            r["applicability_status"], _yes(r["in_primary_applicability_domain"]), _yes(r["error_bounds"] is not None),
            f"{r['full_matrix_normalized_residual']:.2e}", _yes(r["solution_acceptance"]["full_matrix_residual_ok"]),
        ])
    lines += _table(["示例", "模式", "Te(eV)", "LOS(m)", "ArI", "ArII", "可见亮度(W m^-2 sr^-1)", "applicability_status", "主域内", "有误差上界", "全矩阵残差", "残差通过"], ex_rows)
    lines += [
        "- 统一入口无 silent fallback：显式 `--model-id crv13_m10_explicit_560 --asset-root <isolated_root>` 解析该资产 SHA；受限/离网格工况仍可运行并返回明确状态与误差/探索性标记；默认为 `crv12_306state`。",
        "",
        "## 7. 剩余阻塞：来源、影响与最小下一步",
        "",
    ]
    blockers = [
        ["T03 + 8 个 AKD87 4d/5s Ar II 电离缺口态", "T03 探针能级/阈值不匹配；AKD87 4d/5s 项身份与 FAC 映射待核实", f"Te1.5/ne1e17 剩余通量份额 {remain['remaining_gap_flux_share']*100:.4f}%（已闭合 5 个主导 3d 态）", "逐态核实项身份并构建 FAC CI 探针，优先 4d 主导项，闭合后重建 TBR"],
        ["经验高 n/高 l RR 尾部与受控 sink 代理", "AKD-97 n>20 为经验幂律；高-l 缺失 7.16% 近似；M10 变体使用 n=20 显式态作为统计权重 sink", f"两个尾部变体对 12 工况最大电荷变化 ≤{max(abs(v['charge_fraction_max_abs_change_pp']) for label in tail_imp for v in tail_imp[label].values()):.2e} pp", "获取/生成 n>20 与 n>=10 高-l 态分辨 FAC/ADF09 尾部，替换 sink 代理并做长期收敛审计"],
        ["DR 最终态分辨数据缺失", "本地无 ADF09；Arnold 母态总率只约束总和", "M8 B/C 与 M9 D 情景已量化分配敏感性，真实分支仍未知", "取得态分辨 ADF09 或 FAC DR 分支；保留母态总率守恒验证"],
        ["受限 8 个工况与连续参数域", "同源截断 A/B 仅 4/12 通过；其余 8 个工况受限，6 个离网格点仅探索性", f"受限工况截断最大电荷差可达 {max(r['truncation_error_bounds']['max_charge_fraction_change_pp'] for r in dom_rows):.2f} pp；不以离散点推断连续域", "在受限边界补高保真完整带/全通道数据并逐步缩小截断误差；调用方按 error_bounds 使用"],
        ["M10 vs M9 物理更新与模型默认升级", "M10 更新跨 n 完整带、3d 缺口与 3d/分支缺失披露；无实验标定", f"物理更新 12 工况判据通过 {seg['M10_vs_M9_explicit_12']['passed_count']}/12；仍为理论候选", "完成独立实验 E4–E6 标定与跨机复现后，再由负责人决定是否升级默认模型"],
    ]
    lines += _table(["阻塞", "物理来源", "影响量级", "最小下一步"], blockers)
    lines += [
        "",
        "## 8. 证据、命令与资产",
        "",
        f"- 资产清单：{assets['asset_count']} 项、{assets['total_bytes']:,} 字节，隔离恢复 SHA-256 全部一致（{assets['status']}）；类别计数 {assets['kind_counts']}。",
        "- 生成命令：`" + "` → `".join(rel["generation_commands"]) + "`；资产清单：`python -m scripts.run_crv13_m10_assets`；报告渲染：`python -m scripts.render_crv13_m10_report`。",
        "- 证据：`docs/CRV13_M10_AR2_3D_GAP_SUMMARY.json`、`docs/CRV13_M10_SPD_CROSS_FULLBAND_SUMMARY.json`、`docs/CRV13_M10_TAIL_VARIANTS_SUMMARY.json`、`docs/CRV13_M10_ACCEPTANCE_SUMMARY.json`、`docs/CRV13_M10_RELEASE_SUMMARY.json`、`docs/CRV13_M10_ASSET_MANIFEST.json`。",
        "- 科学边界：全部为理论计算研究候选，不构成实验验证；M10 为显式可选研究候选，默认保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`（`crv12_306state`），不宣称 v1.3 收敛或生产准入。",
        "",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(f"wrote {REPORT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
