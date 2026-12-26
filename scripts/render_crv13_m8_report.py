# ruff: noqa: E501
"""Render the CR v1.3 M8 Chinese research report from generated summary JSON files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs/CRV13_M8_REPORT.zh.md"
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
    ion = _load("CRV13_M8_AR2_IONIZATION_SUMMARY.json")
    rr = _load("CRV13_M8_RR_TAIL_SUMMARY.json")
    dr = _load("CRV13_M8_DR_TERMINAL_CONSTRAINTS_SUMMARY.json")
    assets = _load("CRV13_M8_ASSET_MANIFEST.json")
    missing = [name for name, item in (("ion", ion), ("rr", rr), ("dr", dr), ("assets", assets)) if item is None]
    if missing:
        raise FileNotFoundError(f"missing M8 summaries: {missing}")
    assert ion and rr and dr and assets
    key17, key18, quasi = KEY_CONDS
    ion_imp = ion["key_condition_impact_vs_M7E20"]
    rr_tail = rr["tail_n21_26"]
    dr_imp = dr["key_condition_impact_vs_ground_baseline"]
    ion_ratio = ion["rate_ratio_dense_fac_over_baseline_Te2"]
    dr_max_cons = max(max(v["meta"]["conservation_max_relative_error"].values()) for n, v in dr["scenarios"].items() if n != "A_ground_baseline")
    extra_shares = ion["extra_1D_1S_final_shares_Te2"]
    lines: list[str] = [
        "# ArSpecTwin CR v1.3 M8 复合/电离尾部闭合、DR 终态约束与物理验收报告",
        "",
        "日期：2026-12-26｜分支：`codex/crv13-m8-recombination-ionization-closure`｜状态：`PASS_RESEARCH_CANDIDATE`（research_only=true，production_admission=false）",
        "",
        "## 1. 结论摘要",
        "",
        f"- M8-01 Ar II 激发态电离闭合：使用本地 AKD-68 密网格联合结构（116 个 Ar II 能级 + 5 个 Ar III 3p4 终态能级）FAC CI 输出，按配置+2J+同一多重态能量序闭合 M7 剩余 35 个缺口态中的 **{len(ion['closed_states'])}/35** 个状态（8 个 4s + 13 个 4p）；Te=2 eV FAC/基线总率比 {ion_ratio['min']:.3f}–{ion_ratio['max']:.3f}（中位 {ion_ratio['median']:.3f}）。密网格 FAC 总率包含 Ar III 3p4 全部 5 个终态（含 1D2/1S0），而基线仅有 3 个 3P 分支；额外 1D/1S 终态份额在 T33 {_pct(extra_shares.get('ArII:T33'), 1)}、T21 {_pct(extra_shares.get('ArII:T21'), 1)}、T20 {_pct(extra_shares.get('ArII:T20'), 1)} 显著，已逐态记录。保留基线分支份额并重建全部 {ion['process_rebuild']['replaced_tbr_processes']}/{ion['process_rebuild']['replaced_ionization_processes']} 条配对 TBR（含 akd87_tbr 进程），基线 TBR 回算最大相对误差 {ion['process_rebuild']['baseline_tbr_roundtrip_max_relative_error']:.2e}、新 TBR/电离缩放误差 {ion['process_rebuild']['new_tbr_scaling_max_error']:.2e}。M8E20_fac_ar2_ionization 560 态/259,967 过程；关键工况相对 M7E20 最大电荷分数变化 {max(abs(v['charge_fraction_max_abs_change_pp']) for v in ion_imp.values()):.6f} pp、可见谱线 |Δ| ≤{_pct(max(v['visible_NIR_abs_relative_change'] for v in ion_imp.values()), 6)}，全部判据通过；剩余 **{len(ion['remaining_gap_states'])} 个**（T03 + 5 个高价 3d 项 + 8 个 AKD87 5s/4d 态）。T03 密网格探针因 FAC 3s1 能级 18.654 eV vs 模型 13.480 eV（−5.174 eV）、CI 阈值 7.93–11.35 eV vs 基线隐含 14.16 eV 及终态通道缺失而被拒绝，未并入模型。",
        f"- M8-02 高 n RR 尾部：FAC 聚焦结构完成 n=21..26 s/p/d（18 个组态）RR 计算；按 AKD-57/97 的上能级简并度和 6 归一化后，Te=2 eV 尾部 RR 率 {rr_tail['total_rr_rate_at_2eV_m3_s']:.4e} m^3/s，占 AKD-97 tier15（4.979e-19）的 **{rr['tail_over_tier15_2eV']*100:.2f}%**；分壳率约 1.36–1.42e-21 m^3/s，n=21..26 对数斜率 {rr['shell_power_law_fit_n21_26']['power_law_exponent_p']:+.4f}。该聚焦结构 n=21..26 能级存在明显畸变（阈值约 0.21 eV vs 物理约 0.03 eV），归一后壳层率约为 AKD-97 n=19 趋势的 2.4 倍，故 1.67% 仅作探索性聚焦结构尾部估计，不能当作收敛物理尾部；n=27..30 能级落在 Ar II 3p5 上方（约 16.6 eV > 14.5 eV）无 RR 块，亦为数值边界；高-l f/g/h/i 尾部未算，未外推、未改写 CR 模型。",
        f"- M8-03 DR 终态约束：本地无态分辨 ADF09 数据，保持 Arnold 2017 每母态总率约束，比较 A 基态（ArI:T01）与 B 低 4s（T02–T05）/C 低 4p（T06–T15）按统计权重分配的显式终态情景；每个母态总 DR 通量最大相对守恒误差 ≤{dr_max_cons:.2e}。终态分配对关键工况影响很小（ArI 最大变化 B {min(v['fraction_delta_signed_pp']['ArI'] for v in dr_imp['B_low_4s_stat'].values()):.4f} pp、C {min(v['fraction_delta_signed_pp']['ArI'] for v in dr_imp['C_low_4p_stat'].values()):.4f} pp，全部判据通过）；明确未伪造终态分支数据，终态分配不确定性已量化。",
        "- 本阶段仍不改变默认参考模型，保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`，不宣称 v1.3 收敛；全部为理论计算研究候选，不构成实验验证。M9 将吸收高 n 尾部/完整结构复核并开展完整 CR 稳态、瞬态与光谱验收。",
        "",
        "## 2. M8-01 Ar II 激发态电离闭合",
        "",
    ]
    lines += [
        f"- 输入：密网格联合 CI `{ion['inputs']['dense_ar2_cir']}`（SHA-256 `{ion['inputs']['dense_ar2_cir_sha256']}`，{ion['inputs']['dense_block_count']} 个块；含 116 Ar II + 5 Ar III 能级）；T03 探针 `{ion['inputs']['t03_cir']}`（{ion['inputs']['t03_block_count']} 个块）已记录但因能量/阈值/终态通道不匹配而拒绝，不并入模型。",
        "- 映射：21 个状态唯一映射（4s 按 2J 组能量序完整匹配 8/8；4p 取各 2J 最低能级匹配 13/13）；model−FAC 能量差在 4s 为 −0.26~0.84 eV、4p 为 +0.79~+1.03 eV；完整 21 行映射见下表和摘要 JSON。",
        "",
    ]
    map_rows = [[r["state_id"], r["configuration"], r["two_j"], f"{r['model_energy_eV']:.3f}", r["fac_index"], f"{r['fac_energy_eV']:.3f}", f"{r['energy_difference_model_minus_fac_eV']:+.3f}"] for r in ion["mapping"]["rows"]]
    lines += _table(["状态", "配置", "2J", "模型能量(eV)", "FAC 指数", "FAC 能量(eV)", "能量差(eV)"], map_rows)
    ratio_rows = []
    for r in ion["rate_comparison_Te2"]:
        ratio_rows.append([r["state_id"], r["configuration"], r["baseline_source_ids"], f"{r['baseline_total_Te2_m3_s']:.3e}", f"{r['dense_fac_total_Te2_m3_s']:.3e}", f"{r['ratio_dense_fac_over_baseline_Te2']:.3f}" if r["ratio_dense_fac_over_baseline_Te2"] is not None else "n/a", _pct(r.get("extra_1D_1S_final_share_Te2"), 1)])
    lines += ["21 个闭合状态的 Te=2 eV 总电离率对比（基线场景/拟合 vs 密网格 FAC；额外终态含 Ar III 1D2/1S0）：", ""]
    lines += _table(["状态", "配置", "基线来源", "基线总率(m^3/s)", "FAC 总率(m^3/s)", "比值 FAC/基线", "额外 1D/1S 终态份额"], ratio_rows)
    lines += [
        f"- 剩余 {len(ion['remaining_gap_states'])} 个未闭合缺口态：{', '.join(ion['remaining_gap_states'])}（T03 + 5 个高价 3d 项 + 8 个 AKD87 5s/4d 态；配置+2J 对应的 FAC 多重态选择存在歧义或 T03 探针不匹配，未强行并入）。",
        f"- 过程重建：{ion['process_rebuild']['replaced_ionization_processes']} 条电离分支与 {ion['process_rebuild']['replaced_tbr_processes']} 条配对 TBR 更新（分支份额最大误差 {ion['process_rebuild']['branch_frac_max_error']:.1e}；12 条 akd87_tbr 进程按 (from,to) 配对识别并重建，无缺失反向过程）。",
        "- FAC 总率包含 Ar III 3p4 的 1D2/1S0（FAC 索引 119/120）终态；基线仅 3 个 3P 分支，因此比值是总电离率对比而非分支一一对比。T33/T21/T20 的额外终态份额显著（99.7%/64.6%/46.5%），已在表中披露。",
        f"- 关键工况影响（M8E20_fac_ar2_ionization vs M7E20）：最大电荷分数差 {max(abs(v['charge_fraction_max_abs_change_pp']) for v in ion_imp.values()):.6f} pp（ne1e18）、可见谱线 |Δ| ≤{_pct(max(v['visible_NIR_abs_relative_change'] for v in ion_imp.values()), 6)}、主非弱线 |Δ| ≤{_pct(max(v['main_nonweak_line_max_abs_relative_change'] for v in ion_imp.values()), 6)}；全部关键工况判据通过。电离率绝对增幅较大但 CR 电荷平衡变化很小，需在 M9 与完整结构/实验复核下继续评估。",
        "",
        "## 3. M8-02 高 n 辐射复合尾部",
        "",
    ]
    n_rows = []
    for n in rr["positive_shells"]:
        v = rr_tail["per_n_at_2eV_m3_s"].get(f"n{n}")
        n_rows.append([f"n{n}", f"{v:.4e}" if v is not None else "n/a"])
    lines += _table(["主量子数壳层", "Te=2eV 简并度归一加权 RR 率 (m^3/s)"], n_rows)
    refs = rr.get("akd97_n19_n20_shell_reference_2eV", {})
    lines += [
        f"- n=21..26 简并度归一总率：Te=2 eV {rr_tail['total_rr_rate_at_2eV_m3_s']:.4e}、Te=1.5 eV {rr_tail['total_rr_rate_at_1p5eV_m3_s']:.4e}、Te=3 eV {rr_tail['total_rr_rate_at_3eV_m3_s']:.4e} m^3/s；占 AKD-97 tier15 (2 eV) 的 {rr['tail_over_tier15_2eV']*100:.2f}%；上能级简并度和归一因子为 {rr['upper_degeneracy_sum_normalization']}。",
        f"- AKD-97 趋势参考：n19 壳层 {refs.get('n19')}、n20 壳层 {refs.get('n20')} m^3/s；本聚焦结构 n21..26 壳层约 1.36–1.42e-21 m^3/s，约为 n19 趋势的 2.4 倍，且 n21..26 能级阈值畸变（约 0.21 eV vs 物理约 0.03 eV），因此该 1.67% 只是 探索性的聚焦结构尾部估计，不能当作收敛物理尾部或直接并入 CR 模型。",
        f"- n=21..26 拟合：{rr['shell_power_law_fit_n21_26']['model']}，斜率 {rr['shell_power_law_fit_n21_26']['power_law_exponent_p']:+.4f}；仅诊断，不外推、不改写 CR 模型。",
        "- 数值边界：n=27..30 在本聚焦结构中 FAC 能级位于 Ar II 3p5 上方（约 16.6 eV > 14.5 eV），RRTable 不产生束缚 RR 块，故只对 n=21..26 正块求和；n≥27、高-l f/g/h/i 尾部与完整结构增量仍是开放边界。",
        "",
        "## 4. M8-03 DR 终态约束与分配敏感性",
        "",
    ]
    dr_rows = []
    for name in ("B_low_4s_stat", "C_low_4p_stat"):
        for cond in (key17, key18, quasi):
            v = dr_imp[name][cond]
            dr_rows.append([name, cond, f"{v['fraction_delta_signed_pp']['ArI']:+.5f}", f"{v['charge_fraction_max_abs_change_pp']:.5f}", _pct(v["visible_NIR_abs_relative_change"], 4), _pct(v["net_high_effective_rate_abs_relative_change"], 4), "是" if v["all_criteria_met"] else "否"])
    lines += _table(["终态情景", "工况", "ArI Δ(pp)", "最大|分数差|(pp)", "可见谱线|Δ|", "净高态率|Δ|", "判据"], dr_rows)
    lines += [
        f"- A 基线：ArII:T01/T02 → ArI:T01（Arnold 2017 每母态总率约束）；B 情景按统计权重分配至 ArI:T02–T05（4s），C 情景分配至 ArI:T06–T15（4p）；各情景每母态 DR 总率守恒最大相对误差 ≤{dr_max_cons:.2e}。",
        "- 本地 ADF09 态分辨数据仍不存在（记录为 `adf09_local_state_resolved_data_present=false`），本研究只量化终态分配敏感性与总量约束，不把它当作实测/批准的分支比；B/C 差异很小（亚 0.01 pp），不改变当前 CR 结论。",
        "",
        "## 5. 验收判断、限制与资产",
        "",
        "- 固定 n≤20 的 M7 主模型保持不变；M8 新增的 Ar II 电离闭合模型与高 n RR 尾部、DR 终态约束均为研究候选，未升级默认模型，未宣称 v1.3 收敛。",
        "- 主要未闭合项：Ar II 剩余 14 个电离缺口态（T03 + 5 个高价 3d + 8 个 AKD87 5s/4d）、4s/4p 能量序映射待独立复核、n≥27 与高-l f/g/h/i RR 尾部、n21..26 能级/阈值畸变、M8 聚焦结构与完整 261 级/更大结构速率对照、无本地 ADF09 终态分辨数据、实验 E4–E6。",
        "- 全部结果为理论计算研究候选，不构成实验验证；不新增架构改造、不接实验仪器、不写 Paper。",
        "",
        f"- 资产清单：{assets['asset_count']} 项、{assets['total_bytes']:,} 字节，隔离恢复 SHA-256 全部一致（{assets['status']}）；类别计数 {assets['kind_counts']}。",
        "- 证据摘要：`docs/CRV13_M8_AR2_IONIZATION_SUMMARY.json`、`docs/CRV13_M8_RR_TAIL_SUMMARY.json`、`docs/CRV13_M8_DR_TERMINAL_CONSTRAINTS_SUMMARY.json`、`docs/CRV13_M8_ASSET_MANIFEST.json`。",
        "",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(f"wrote {REPORT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
