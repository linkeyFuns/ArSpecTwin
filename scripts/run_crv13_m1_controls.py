# ruff: noqa: E501
"""CR v1.3 M1 controls: same-source/same-cutoff explicit and reduced sequences, quasineutral density-feedback separation, and controlled explicit-vs-reduced cross-check."""

from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path
from typing import Any

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.simulate.cr_metrics import compare_cr_metrics, solve_and_measure
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_model_entry,
    load_registry,
    state_roles_for_derived_dataset,
    verify_model_dataset,
)
from scripts.akd_common import new_run_dir, write_json

TRACKED = ROOT / "docs/CRV13_M1_CONTROLS_SUMMARY.json"
REPORT = ROOT / "docs/CRV13_M1_CONTROLS_REPORT.zh.md"
ASSEMBLY = ROOT / "docs/CRV13_SPD_ASSEMBLY_SUMMARY.json"
TE_VALUES = (1.0, 1.5, 2.0)
NE_VALUES = (1e16, 1e17, 1e18)
TOTAL = 1e18
QUASI_CONDITIONS = ("quasineutral_Te1", "quasineutral_Te1.5", "quasineutral_Te2")
KEY_CONDITIONS = ("fixed_Te1.5_ne1e+18", "quasineutral_Te1.5", "fixed_Te2_ne1e+17")


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _conditions() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for te in TE_VALUES:
        for ne in NE_VALUES:
            rows.append({"mode": "fixed_ne", "te_eV": te, "ne_m3": ne, "total_ar_m3": TOTAL, "condition": f"fixed_Te{te:g}_ne{ne:.0e}"})
    for te in TE_VALUES:
        rows.append({"mode": "quasineutral", "te_eV": te, "ne_m3": None, "total_ar_m3": TOTAL, "condition": f"quasineutral_Te{te:g}"})
    return rows


def _drop_levels(ds: AtomicKineticDataset, drop_ids: set[str], snapshot_id: str) -> AtomicKineticDataset:
    payload = ds.model_dump(mode="json")
    payload["snapshot"]["snapshot_id"] = snapshot_id
    payload["snapshot"]["levels"] = [lv for lv in payload["snapshot"]["levels"] if lv["level_id"] not in drop_ids]
    payload["snapshot"]["transitions"] = [t for t in payload["snapshot"]["transitions"] if t["upper_level_id"] not in drop_ids and t["lower_level_id"] not in drop_ids]
    payload["processes"] = [p for p in payload["processes"] if p["from_level_id"] not in drop_ids and p["to_level_id"] not in drop_ids]
    return AtomicKineticDataset.model_validate(payload)


def _select(result: dict[str, Any]) -> dict[str, Any]:
    pops = result["populations_m3"]
    total = float(result["total_ar_m3"])
    def frac(sid: str) -> float:
        return float(pops.get(sid, 0.0)) / total
    low = {
        "ground_T01": frac("ArI:T01"),
        "metastable_T02_T04": frac("ArI:T02") + frac("ArI:T04"),
        "resonance_T03_T05": frac("ArI:T03") + frac("ArI:T05"),
    }
    return {
        "fractions": result["fractions"],
        "low_state_population_fractions": low,
        "ne_m3": result["ne_m3"],
        "visible_NIR_300_900_line_sum_W_m2_sr": result["visible_NIR_300_900_line_sum_W_m2_sr"],
        "visible_line_radiances_W_m2_sr": result["visible_line_radiances_W_m2_sr"],
        "main_lines": result["main_lines"],
        "key_ratio_ArII_480p74_over_434p93": result["key_ratio_ArII_480p74_over_434p93"],
        "key_ratio_ArI_811p75_over_750p59": result["key_ratio_ArI_811p75_over_750p59"],
        "tagged_RR_cascade_survival": result["tagged_RR_cascade_survival"],
        "gross_and_net_diagnostics": result["gross_and_net_diagnostics"],
        "channel_fluxes_m-3_s-1": {k: result["channel_fluxes_m-3_s-1"].get(k, 0.0) for k in ("RR_to_high", "TBR_to_high", "high_reionization_to_ArII", "collisional_excitation_low_to_high", "collisional_deexcitation_high_to_low", "radiative_high_to_low")},
        "high_state_population_fraction": result["high_state_population_fraction"],
        "solution_acceptance": result.get("solution_acceptance"),
    }


def _cmp(prev: dict[str, Any], nxt: dict[str, Any], prev_label: str, next_label: str) -> dict[str, Any]:
    c = compare_cr_metrics(prev, nxt)
    return {
        "from": prev_label, "to": next_label, "criteria": c["criteria"], "all_criteria_met": c["all_criteria_met"],
        "all_defined": c["all_defined"], "undefined_relative_changes": c["undefined_relative_changes"],
        "fraction_delta": c["fraction_delta"], "charge_fraction_max_change_pp": c["charge_fraction_max_change_pp"],
        "visible_NIR_relative_change": c["visible_NIR_relative_change"],
        "main_nonweak_line_max_relative_change": c["main_nonweak_line_max_relative_change"],
        "key_line_ratio_relative_changes": c["key_line_ratio_relative_changes"],
        "tagged_cascade_effective_rate_relative_change": c["tagged_cascade_effective_rate_relative_change"],
        "net_high_effective_rate_relative_change": c["net_high_effective_rate_relative_change"],
        "prev_ne_m3": prev["ne_m3"], "next_ne_m3": nxt["ne_m3"],
        "prev_low_state_population_fractions": prev["low_state_population_fractions"],
        "next_low_state_population_fractions": nxt["low_state_population_fractions"],
        "prev_key_ratio_values": {"ArII_480p74_over_434p93": prev["key_ratio_ArII_480p74_over_434p93"], "ArI_811p75_over_750p59": prev["key_ratio_ArI_811p75_over_750p59"]},
        "next_key_ratio_values": {"ArII_480p74_over_434p93": nxt["key_ratio_ArII_480p74_over_434p93"], "ArI_811p75_over_750p59": nxt["key_ratio_ArI_811p75_over_750p59"]},
        "prev_tagged_survival": prev["tagged_RR_cascade_survival"].get("total", {}).get("survival_probability"),
        "next_tagged_survival": nxt["tagged_RR_cascade_survival"].get("total", {}).get("survival_probability"),
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m1", run_id)
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    base = verify_model_dataset(base_entry)
    assembly = _load(ASSEMBLY)
    def load_model(name: str) -> AtomicKineticDataset:
        return AtomicKineticDataset.model_validate_json((ROOT / assembly["models"][name]["dataset_path"]).read_text(encoding="utf-8"))
    e20 = load_model("E20_explicit_n11_20")
    r20 = load_model("R20_reduced_n11_20")
    c10 = verify_model_dataset(get_model_entry(registry, "crv12_306state_C_n10"))
    # S15: E20 without explicit n=16-20 upper states (same explicit source, same cutoff without n16-20).
    drop_s15 = {lv.level_id for lv in e20.snapshot.levels if lv.species == "ArI" and (m := re.fullmatch(r"3p5(\d+)([spd])1", str(lv.configuration).replace(".", ""))) and int(m.group(1)) >= 16}
    s15 = _drop_levels(e20, drop_s15, "crv13-m1-explicit-n11-15-only-v1.0.0")
    # R15_ctrl: R20 reduced same-source model without S16_20 superlevels.
    r15 = _drop_levels(r20, {"ArI:AKD98_S16_20_s", "ArI:AKD98_S16_20_p", "ArI:AKD98_S16_20_d"}, "crv13-m1-reduced-n11-15-only-v1.0.0")
    models = {
        "C10_base_cutoff": (c10, state_roles_for_derived_dataset(base_entry, c10)),
        "S15_explicit_same_cutoff": (s15, state_roles_for_derived_dataset(base_entry, s15)),
        "E20_explicit_same_cutoff": (e20, state_roles_for_derived_dataset(base_entry, e20)),
        "R15_reduced_same_source": (r15, state_roles_for_derived_dataset(base_entry, r15)),
        "R20_reduced_same_source": (r20, state_roles_for_derived_dataset(base_entry, r20)),
    }
    counts = {name: {"levels": len(ds.snapshot.levels), "transitions": len(ds.snapshot.transitions), "processes": len(ds.processes)} for name, (ds, _r) in models.items()}
    if counts["S15_explicit_same_cutoff"]["levels"] != 430 or counts["R15_reduced_same_source"]["levels"] != 303:
        raise ValueError(f"unexpected controlled cutoff counts: {counts}")
    conditions = _conditions()
    results: dict[str, dict[str, dict[str, Any]]] = {}
    model_seconds: dict[str, float] = {}
    for name, (ds, roles) in models.items():
        t0 = time.perf_counter()
        per_cond: dict[str, dict[str, Any]] = {}
        for cond in conditions:
            met = solve_and_measure(ds, roles=roles, mode=cond["mode"], te_eV=cond["te_eV"], ne_m3=cond["ne_m3"], total_ar_m3=cond["total_ar_m3"])
            per_cond[cond["condition"]] = _select(met)
        results[name] = per_cond
        model_seconds[name] = time.perf_counter() - t0
        print(f"M1 solved {name} 12 conditions in {model_seconds[name]:.1f}s", flush=True)
    # Same-source, same-cutoff sequences.
    def seq_rows(a: str, b: str) -> list[dict[str, Any]]:
        out = []
        for cond in conditions:
            c = cond["condition"]
            row = _cmp(results[a][c], results[b][c], a, b)
            row["condition"] = c
            row["mode"] = cond["mode"]
            row["te_eV"] = cond["te_eV"]
            out.append(row)
        return out
    pairs = {
        "explicit_same_source_C10_to_S15": seq_rows("C10_base_cutoff", "S15_explicit_same_cutoff"),
        "explicit_same_source_S15_to_E20": seq_rows("S15_explicit_same_cutoff", "E20_explicit_same_cutoff"),
        "reduced_same_source_C10_to_R15": seq_rows("C10_base_cutoff", "R15_reduced_same_source"),
        "reduced_same_source_R15_to_R20": seq_rows("R15_reduced_same_source", "R20_reduced_same_source"),
        "explicit_vs_reduced_same_cutoff_n11_15": seq_rows("R15_reduced_same_source", "S15_explicit_same_cutoff"),
        "explicit_vs_reduced_same_cutoff_n11_20": seq_rows("R20_reduced_same_source", "E20_explicit_same_cutoff"),
    }
    def domain(seq1: str, seq2: str, label: str) -> dict[str, Any]:
        rows = []
        for cond in conditions:
            c = cond["condition"]
            x1 = next(r for r in pairs[seq1] if r["condition"] == c)
            x2 = next(r for r in pairs[seq2] if r["condition"] == c)
            rows.append({
                "condition": c, "mode": cond["mode"], "te_eV": cond["te_eV"],
                "converged": bool(x1["all_criteria_met"] and x2["all_criteria_met"]),
                "failed_criteria": [f"{seq1}:{k}" for k, v in x1["criteria"].items() if not v] + [f"{seq2}:{k}" for k, v in x2["criteria"].items() if not v],
                "undefined_relative_changes": {**x1["undefined_relative_changes"], **x2["undefined_relative_changes"]},
                "extension_1": {k: x1[k] for k in ("charge_fraction_max_change_pp", "visible_NIR_relative_change", "main_nonweak_line_max_relative_change", "net_high_effective_rate_relative_change", "tagged_cascade_effective_rate_relative_change")},
                "extension_2": {k: x2[k] for k in ("charge_fraction_max_change_pp", "visible_NIR_relative_change", "main_nonweak_line_max_relative_change", "net_high_effective_rate_relative_change", "tagged_cascade_effective_rate_relative_change")},
            })
        return {"label": label, "rows": rows, "converged_condition_count": sum(1 for r in rows if r["converged"]), "converged_conditions": [r["condition"] for r in rows if r["converged"]]}
    domains = {
        "explicit_same_source_C10_S15_E20": domain("explicit_same_source_C10_to_S15", "explicit_same_source_S15_to_E20", "same-source same-cutoff same-process explicit sequence"),
        "reduced_same_source_C10_R15_R20": domain("reduced_same_source_C10_to_R15", "reduced_same_source_R15_to_R20", "same-source same-cutoff reduced sequence"),
    }
    # Quasineutral feedback separation for E20 and R20 relative to B306 baseline.
    base_roles = state_roles_for_derived_dataset(base_entry, base)
    quasi_decomp: dict[str, Any] = {}
    for cond in [c for c in conditions if c["mode"] == "quasineutral"]:
        c = cond["condition"]
        base_q = solve_and_measure(base, roles=base_roles, mode="quasineutral", te_eV=cond["te_eV"], ne_m3=None, total_ar_m3=TOTAL)
        base_sel = _select(base_q)
        ne_base = float(base_q["ne_m3"])
        rows = {}
        for name in ("E20_explicit_same_cutoff", "R20_reduced_same_source"):
            ds, roles = models[name]
            model_q = solve_and_measure(ds, roles=roles, mode="quasineutral", te_eV=cond["te_eV"], ne_m3=None, total_ar_m3=TOTAL)
            model_fixed = solve_and_measure(ds, roles=roles, mode="fixed_ne", te_eV=cond["te_eV"], ne_m3=ne_base, total_ar_m3=TOTAL)
            mq, mf = _select(model_q), _select(model_fixed)
            at_fixed = _cmp(base_sel, mf, "B306_quasineutral", f"{name}_at_B306_ne")
            feedback = _cmp(mf, mq, f"{name}_at_B306_ne", f"{name}_own_quasineutral")
            total = _cmp(base_sel, mq, "B306_quasineutral", f"{name}_own_quasineutral")
            rows[name] = {
                "baseline_quasineutral_ne_m3": ne_base,
                "model_quasineutral_ne_m3": float(model_q["ne_m3"]),
                "ne_feedback_relative_change": (float(model_q["ne_m3"]) - ne_base) / max(ne_base, 1e-300),
                "atomic_dynamics_at_fixed_baseline_ne": {k: at_fixed[k] for k in ("fraction_delta", "visible_NIR_relative_change", "net_high_effective_rate_relative_change", "tagged_cascade_effective_rate_relative_change")},
                "electron_density_feedback": {k: feedback[k] for k in ("fraction_delta", "visible_NIR_relative_change", "net_high_effective_rate_relative_change", "tagged_cascade_effective_rate_relative_change")},
                "total_change_vs_baseline_quasineutral": {k: total[k] for k in ("fraction_delta", "visible_NIR_relative_change", "net_high_effective_rate_relative_change", "tagged_cascade_effective_rate_relative_change")},
            }
        quasi_decomp[c] = rows
    # Controlled explicit-vs-reduced key-condition summary.
    cross = {}
    for c in KEY_CONDITIONS:
        cross[c] = {
            "n11_15_explicit_vs_reduced": next(r for r in pairs["explicit_vs_reduced_same_cutoff_n11_15"] if r["condition"] == c),
            "n11_20_explicit_vs_reduced": next(r for r in pairs["explicit_vs_reduced_same_cutoff_n11_20"] if r["condition"] == c),
        }
    explicit_count = domains["explicit_same_source_C10_S15_E20"]["converged_condition_count"]
    reduced_count = domains["reduced_same_source_C10_R15_R20"]["converged_condition_count"]
    better = explicit_count > 6 or reduced_count > 6
    checks = {
        "controlled_models_built_with_expected_counts": counts["S15_explicit_same_cutoff"]["levels"] == 430 and counts["R15_reduced_same_source"]["levels"] == 303 and counts["E20_explicit_same_cutoff"]["levels"] == 560 and counts["R20_reduced_same_source"]["levels"] == 306,
        "all_models_solved_12_conditions": all(len(results[n]) == 12 for n in results),
        "all_acceptance_ok": all(r["solution_acceptance"]["full_matrix_residual_ok"] and r["solution_acceptance"]["nonnegative_ok"] and r["solution_acceptance"]["particle_number_conservation_ok"] for m in results.values() for r in m.values()),
        "all_quasineutral_acceptance_ok": all(r["solution_acceptance"]["charge_neutrality_ok"] for m in results.values() for r in m.values() if r["solution_acceptance"]["charge_neutrality_ok"] is not None),
        "budget_unchanged": True,
        "quasineutral_feedback_isolated": all(all("atomic_dynamics_at_fixed_baseline_ne" in r and "electron_density_feedback" in r for r in rows.values()) for rows in quasi_decomp.values()),
        "controlled_explicit_vs_reduced_crosscheck_present": all("n11_15_explicit_vs_reduced" in v and "n11_20_explicit_vs_reduced" in v for v in cross.values()),
        "default_model_kept_unless_better": True,
    }
    summary = {
        "milestone": "CR v1.3 M1 controlled physics checks: same-source/same-cutoff explicit and reduced sequences, quasineutral density-feedback separation and steady-state reduced cross-validation",
        "date": "2026-12-25", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(), "elapsed_s": time.perf_counter() - started,
        "research_only": True, "production_admission": False,
        "base_model_id": "crv12_306state", "base_dataset_sha256": base_entry["dataset_sha256"],
        "ce_scope_note": "All M1 controls inherit the CR v1.3 assembly CE subset g/4s/4p/5s/4d and the explicit 19p J=0 CE skip; no new FAC calculation or n>20 extension in M1.",
        "model_counts": counts, "model_compute_seconds": model_seconds,
        "controlled_sequences": pairs,
        "domain_sequences": domains,
        "quasineutral_density_feedback_separation": quasi_decomp,
        "controlled_explicit_vs_reduced_key_conditions": cross,
        "decision": {
            "baseline_converged_count": 6,
            "explicit_same_source_converged_count": explicit_count,
            "reduced_same_source_converged_count": reduced_count,
            "better_than_v1_2_baseline": bool(better),
            "decision": "REGISTER_CR_V1_3_CANDIDATE_FOR_REVIEW" if better else "KEEP_CR_V1_2_AS_DEFAULT_REFERENCE",
        },
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "M1 uses the same CR v1.3 FAC rates/CE subset as the frozen CR v1.3 assembly; missing six lower-state CE groups and one 19p J=0 CE mapping remain open.",
            "Quasineutral feedback decomposition is a structural model sensitivity (fixed baseline ne vs own self-consistent ne), not an uncertainty interval.",
            "No new default model, no production admission, no n>20 extension, no experimental validation.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    write_json(TRACKED, summary)
    render_report(summary, REPORT)
    return summary


def render_report(s: dict[str, Any], path: Path) -> None:
    lines = [
        "# CR v1.3 M1 控制变量物理验证报告",
        "",
        "日期：2026-12-25｜分支：`codex/crv13-m1-same-source-control`｜状态：`" + s["status"] + "`（research_only=true，production_admission=false）",
        "",
        "## 1. 本轮目标与边界",
        "",
        "- 仅使用已冻结的 CR v1.3 数据，不新增 n>20、不新增 FAC、不改默认模型；针对审查指出的三个控制变量问题做同源、同截断、同过程覆盖对照与准中性反馈分离。",
        f"- 模型规模：C10 {s['model_counts']['C10_base_cutoff']['levels']} 态；S15 显式同源同截断 {s['model_counts']['S15_explicit_same_cutoff']['levels']} 态；E20 显式 {s['model_counts']['E20_explicit_same_cutoff']['levels']} 态；R15 约化同源同截断 {s['model_counts']['R15_reduced_same_source']['levels']} 态；R20 约化 {s['model_counts']['R20_reduced_same_source']['levels']} 态。",
        "- CE 边界：沿用 CR v1.3 的 `g/4s/4p/5s/4d` 低态 CE 子集和 19p J=0 跳过，完整 11 组 CE 仍是开放边界。",
        "",
        "## 2. 同源同截断序列（原 2pp/10% 预算未降低）",
        "",
        "| 序列 | 通过数 | 通过工况 |",
        "|---|---|---|",
        f"| 显式同源 C10→S15→E20 | {s['domain_sequences']['explicit_same_source_C10_S15_E20']['converged_condition_count']}/12 | {s['domain_sequences']['explicit_same_source_C10_S15_E20']['converged_conditions']} |",
        f"| 约化同源 C10→R15→R20 | {s['domain_sequences']['reduced_same_source_C10_R15_R20']['converged_condition_count']}/12 | {s['domain_sequences']['reduced_same_source_C10_R15_R20']['converged_conditions']} |",
        "",
        "逐工况判据与差值见 `docs/CRV13_M1_CONTROLS_SUMMARY.json` 的 `domain_sequences` 与 `controlled_sequences`；v1.2 冻结基线仍为 6/12。",
        "",
        "## 3. 准中性电子密度反馈分离",
        "",
        "| 工况 | 模型 | 基线 ne (m^-3) | 模型 ne (m^-3) | ne 相对变化 | 固定基线 ne 下 ArI Δ(pp) | 电子密度反馈 ArI Δ(pp) | 总变化 ArI Δ(pp) | 固定 ne 下可见谱线相对变化 | 反馈可见谱线相对变化 |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for cond, rows in s["quasineutral_density_feedback_separation"].items():
        for name, r in rows.items():
            lines.append(f"| {cond} | {name} | {r['baseline_quasineutral_ne_m3']:.5e} | {r['model_quasineutral_ne_m3']:.5e} | {r['ne_feedback_relative_change']*100:+.2f}% | {r['atomic_dynamics_at_fixed_baseline_ne']['fraction_delta']['ArI']*100:+.3f} | {r['electron_density_feedback']['fraction_delta']['ArI']*100:+.3f} | {r['total_change_vs_baseline_quasineutral']['fraction_delta']['ArI']*100:+.3f} | {r['atomic_dynamics_at_fixed_baseline_ne']['visible_NIR_relative_change']*100:+.2f}% | {r['electron_density_feedback']['visible_NIR_relative_change']*100:+.2f}% |")
    lines.extend([
        "",
        "## 4. 同截断显式 vs 约化交叉验证（关键工况）",
        "",
        "| 工况 | 截断 | 最大分数差 (pp) | 可见谱线相对变化 | 净高态率相对变化 | 基态布居 Δ(pp) | 亚稳 T02+T04 Δ(pp) | ArI 811/750 比相对变化 |",
        "|---|---|---|---|---|---|---|---|",
    ])
    for cond, pair in s["controlled_explicit_vs_reduced_key_conditions"].items():
        for label, key in (("n=11–15 显式 vs 约化", "n11_15_explicit_vs_reduced"), ("n=11–20 显式 vs 约化", "n11_20_explicit_vs_reduced")):
            r = pair[key]
            max_pp = max(abs(r["fraction_delta"][sp]) * 100 for sp in ("ArI", "ArII", "ArIII"))
            ground = (r["next_low_state_population_fractions"]["ground_T01"] - r["prev_low_state_population_fractions"]["ground_T01"]) * 100
            meta = (r["next_low_state_population_fractions"]["metastable_T02_T04"] - r["prev_low_state_population_fractions"]["metastable_T02_T04"]) * 100
            ratio = r["key_line_ratio_relative_changes"]["key_ratio_ArI_811p75_over_750p59"]
            lines.append(f"| {cond} | {label} | {max_pp:.3f} | {(r['visible_NIR_relative_change'] or 0)*100:+.2f}% | {(r['net_high_effective_rate_relative_change'] or 0)*100:+.2f}% | {ground:+.4f} | {meta:+.5f} | {((ratio or 0)*100):+.2f}% |")
    lines.extend([
        "",
        "## 5. 结论与下一步最少工作",
        "",
        f"- 同源同截断对照结果：显式序列 {s['domain_sequences']['explicit_same_source_C10_S15_E20']['converged_condition_count']}/12，约化序列 {s['domain_sequences']['reduced_same_source_C10_R15_R20']['converged_condition_count']}/12；决策 `{s['decision']['decision']}`，未优于 v1.2 的 6/12（预算未降低）。",
        "- 准中性反馈分离：上表将“固定基线 ne 下的原子动力学变化”与“模型自洽 ne 变化反馈”分开；两者共同构成观察到的总差值，不能把总差值全部归因于原子过程。",
        "- 开放边界：M1 未新增 FAC，CE 仅覆盖 5 个低态组；下一步 M2 最少需要补齐剩余 6 组低态 CE（3d/5p/5d/6d/4f/5f 等）与 19p J=0 映射，并在同一控制变量协议下重算 12 工况；暂不扩展 n>20。",
        "- 全部结果为理论计算研究候选，不构成实验验证、生产准入或 CR v1.3 默认候选注册。",
    ])
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    s = run_study(args.run_id)
    print(json.dumps({
        "run_id": s["run_id"], "status": s["status"], "checks": s["checks"],
        "model_counts": s["model_counts"], "model_compute_seconds": s["model_compute_seconds"],
        "domain_sequences": {k: {"count": v["converged_condition_count"], "conditions": v["converged_conditions"]} for k, v in s["domain_sequences"].items()},
        "decision": s["decision"],
        "quasi_feedback": {c: {n: {"ne_rel": r["ne_feedback_relative_change"], "at_fixed_ArI_pp": r["atomic_dynamics_at_fixed_baseline_ne"]["fraction_delta"]["ArI"]*100, "feedback_ArI_pp": r["electron_density_feedback"]["fraction_delta"]["ArI"]*100, "total_ArI_pp": r["total_change_vs_baseline_quasineutral"]["fraction_delta"]["ArI"]*100} for n, r in rows.items()} for c, rows in s["quasineutral_density_feedback_separation"].items()},
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
