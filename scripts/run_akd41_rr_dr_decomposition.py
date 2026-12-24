# ruff: noqa: E501
"""AKD-41: two-component Ar II->Ar I recombination closure (NIFS Milne RR + ADF11 residual DR).

Research-only; Ar I / Ar II scope. Tests whether the total recombination scale required by
ADF11 can be split into a decreasing RR shape constrained by NIFS total photoabsorption and a
residual effective DR/other component, and quantifies the impact on Ar I/Ar II diagnostics.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.run_akd19_23_cr_full_research import (
    REFERENCE_NE,
    REFERENCE_TE,
    REFERENCE_TOTAL_AR,
    _rate_at,
    _solve,
)
from scripts.run_akd31_38_science_convergence import (
    KEY_AR1_LINES,
    KEY_AR2_LINES,
    _adf11_bilinear_stage,
    _load_model_context,
)
from scripts.run_akd40_recombination_closure import (
    _fractions,
    _line_map,
    _load_acd,
    _load_scd,
    _milne_total_rr_coefficient,
    _nifs_table_iii,
)

TRACKED_SUMMARY = ROOT / "docs/AKD_41_RR_DR_DECOMPOSITION_SUMMARY.json"


def _iterated_two_component(
    states,
    state_ids,
    processes,
    target_by_id,
    *,
    te: float,
    acd: Any,
    rr_target_m3_s: float,
    label: str,
) -> dict[str, Any]:
    charge = {"ArI": 0, "ArII": 1, "ArIII": 2}
    index = {sid: i for i, sid in enumerate(state_ids)}
    acd1 = _adf11_bilinear_stage(acd, 1, te, REFERENCE_NE) * 1e-6
    acd2 = _adf11_bilinear_stage(acd, 2, te, REFERENCE_NE) * 1e-6
    f_rr = 1.0
    f_dr = 1.0
    f_ar3 = 1.0
    history = []
    last = None
    for iteration in range(14):
        variant = []
        for process in processes:
            copied = dict(process)
            if process["group"] == "ArII_RR_C":
                copied["values"] = tuple(float(v) * f_rr for v in process["values"])
            elif process["group"] == "ArII_DR_C":
                copied["values"] = tuple(float(v) * f_dr for v in process["values"])
            elif process["group"] in ("ArIII_RR_C", "ArIII_DR_C"):
                copied["values"] = tuple(float(v) * f_ar3 for v in process["values"])
            variant.append(copied)
        solved = _solve(state_ids, variant, te=te, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR)
        pops = solved["population_m3"]
        n_ar2 = float(sum(pops[i] for i, state in enumerate(states) if state["species"] == "ArII"))
        n_ar3 = float(sum(pops[i] for i, state in enumerate(states) if state["species"] == "ArIII"))
        rr2 = dr2 = tbr2 = ar3recomb = 0.0
        for process in variant:
            if process["kind"] != "recombination":
                continue
            rate = _rate_at(te, REFERENCE_NE, process, 1.0) * float(pops[index[process["from_state"]]])
            c_from = charge[target_by_id[process["from_state"]]["species"]]
            c_to = charge[target_by_id[process["to_state"]]["species"]]
            if c_from == 1 and c_to == 0:
                if process["rate_kind"] == "m6/s":
                    tbr2 += rate
                elif process["group"] == "ArII_RR_C":
                    rr2 += rate
                elif process["group"] == "ArII_DR_C":
                    dr2 += rate
            elif c_from == 2 and c_to == 1:
                ar3recomb += rate
        rr_eff = rr2 / max(REFERENCE_NE * n_ar2, 1e-300)
        dr_eff = dr2 / max(REFERENCE_NE * n_ar2, 1e-300)
        tbr_eff = tbr2 / max(REFERENCE_NE * n_ar2, 1e-300)
        ar3_eff = ar3recomb / max(REFERENCE_NE * n_ar3, 1e-300)
        dr_target = max(acd1 - rr_target_m3_s - tbr_eff, 0.0)
        new_f_rr = f_rr * rr_target_m3_s / max(rr_eff, 1e-300) if rr_eff > 0.0 else f_rr
        new_f_dr = f_dr * dr_target / max(dr_eff, 1e-300) if dr_target > 0.0 and dr_eff > 0.0 else 0.0
        new_f_ar3 = f_ar3 * (acd2 * REFERENCE_NE * n_ar3) / max(ar3recomb, 1e-300) if ar3recomb > 0.0 else f_ar3
        history.append({
            "iteration": iteration,
            "rr_effective_m3_s": rr_eff,
            "dr_effective_m3_s": dr_eff,
            "tbr_effective_m3_s": tbr_eff,
            "total_ar2_ar1_effective_m3_s": rr_eff + dr_eff + tbr_eff,
            "ADR11_target_m3_s": acd1,
            "f_rr": f_rr,
            "f_dr": f_dr,
            "f_ar3": f_ar3,
        })
        last = {
            "iteration": iteration,
            "f_rr": f_rr,
            "f_dr": f_dr,
            "f_ar3": f_ar3,
            "rr_effective": rr_eff,
            "dr_effective": dr_eff,
            "tbr_effective": tbr_eff,
            "total_effective": rr_eff + dr_eff + tbr_eff,
            "rr_target": rr_target_m3_s,
            "dr_target": dr_target,
            "acd1_target": acd1,
            "acd2_target": acd2,
            "ar3_effective": ar3_eff,
            "variant": variant,
            "pops": pops,
            "solved": solved,
        }
        converged = (
            abs(new_f_rr - f_rr) <= 1e-8 * max(abs(f_rr), 1e-12)
            and abs(new_f_dr - f_dr) <= 1e-8 * max(abs(f_dr), 1e-12)
            and abs(new_f_ar3 - f_ar3) <= 1e-8 * max(abs(f_ar3), 1e-12)
        )
        f_rr, f_dr, f_ar3 = new_f_rr, new_f_dr, new_f_ar3
        if converged:
            break
    assert last is not None
    last["history"] = history
    last["label"] = label
    return last


def _make_figure(rows, output_dir: Path) -> list[dict[str, Any]]:
    from scripts.atm08_13_common import configure_figure_style, save_figure
    configure_figure_style()
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(150.0 / 25.4, 2.9))
    fig.subplots_adjust(left=0.15, right=0.98, top=0.89, bottom=0.25, wspace=0.36)
    high = [row for row in rows if row["scenario"] == "NIFS_RR_high"]
    low = [row for row in rows if row["scenario"] == "NIFS_RR_low"]
    te = [row["te_eV"] for row in high]
    axes[0].plot(te, [row["milne_rr_target_m3_s"] for row in high], "o-", ms=3, color="#1F4E79", label="RR target (Milne x1)")
    axes[0].plot(te, [row["milne_rr_target_m3_s"] for row in low], "o:", ms=3, color="#5B8DB8", label="RR target (Milne x0.5)")
    axes[0].plot(te, [row["dr_target_m3_s"] for row in high], "s-", ms=3, color="#A75425", label="residual DR target")
    axes[0].plot(te, [row["ADF11_ACD_stage1_target_m3_s"] for row in high], "^--", ms=3, color="#2E7D32", label="ADF11 ACD stage1")
    axes[0].set_xlabel("electron temperature (eV)")
    axes[0].set_ylabel("effective coefficient (m$^3$ s$^{-1}$)")
    axes[0].set_title("(a) RR/DR decomposition")
    axes[0].legend(frameon=False, fontsize=5.6)
    for scenario, color, marker in (("NIFS_RR_high", "#1F4E79", "o"), ("NIFS_RR_low", "#A75425", "s")):
        sub = [row for row in rows if row["scenario"] == scenario]
        axes[1].plot(
            [r["te_eV"] for r in sub],
            [r["fraction_ArII"] for r in sub],
            marker=marker, ms=3, color=color, label=f"{scenario} ArII",
        )
    axes[1].set_xlabel("electron temperature (eV)")
    axes[1].set_ylabel("Ar II fraction")
    axes[1].set_title("(b) Ar II fraction")
    axes[1].legend(frameon=False, fontsize=6)
    return [save_figure(fig, output_dir / "figures", "fig_akd41_rr_dr_decomposition", "AKD-41 NIFS Milne RR + ADF11 residual DR decomposition and Ar II fraction")]


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    old_summary, old_root, line_rows, states, target_by_id, state_ids, processes, meta, ref = _load_model_context()
    acd = _load_acd()
    nifs = _nifs_table_iii()
    baseline_pop = ref["population_m3"]
    baseline_lines = _line_map(states, processes, baseline_pop)
    run_id, output_dir = new_run_dir("akd41", run_id)
    # Milne RR and two-component calibrated scenarios across Te.
    base_rows = []
    scenario_rows = []
    for te in (1.0, 1.5, 2.0, 2.5, 3.0):
        rr_high = _milne_total_rr_coefficient(nifs, te, spin_half_factor=1.0)
        rr_low = _milne_total_rr_coefficient(nifs, te, spin_half_factor=0.5)
        for label, rr_target in (("NIFS_RR_high", rr_high), ("NIFS_RR_low", rr_low)):
            result = _iterated_two_component(
                states, state_ids, processes, target_by_id,
                te=te, acd=acd, rr_target_m3_s=rr_target, label=label,
            )
            pops = result["pops"]
            frac = _fractions(states, pops)
            line_values = _line_map(states, result["variant"], pops)
            key_changes = {}
            for key in (*KEY_AR1_LINES, *KEY_AR2_LINES):
                base = baseline_lines.get(key)
                val = line_values.get(key)
                if base is not None and val is not None and base > 0.0:
                    key_changes[key] = abs(val - base) / base
            scenario_rows.append({
                "scenario": label,
                "te_eV": te,
                "iterations": result["iteration"] + 1,
                "milne_rr_target_m3_s": rr_target,
                "ADF11_ACD_stage1_target_m3_s": result["acd1_target"],
                "dr_target_m3_s": result["dr_target"],
                "f_rr": result["f_rr"],
                "f_dr": result["f_dr"],
                "f_ar3": result["f_ar3"],
                "rr_effective_m3_s": result["rr_effective"],
                "dr_effective_m3_s": result["dr_effective"],
                "tbr_effective_m3_s": result["tbr_effective"],
                "total_effective_m3_s": result["total_effective"],
                "total_relative_mismatch_to_ADF11": abs(result["total_effective"] - result["acd1_target"]) / max(result["acd1_target"], 1e-300),
                "fraction_ArI": frac["ArI"],
                "fraction_ArII": frac["ArII"],
                "fraction_ArIII": frac["ArIII"],
                "max_key_line_relative_change_vs_baseline": max(key_changes.values()) if key_changes else 0.0,
                "relative_residual": result["solved"]["relative_residual"],
                **{f"line_{key}": line_values.get(key) for key in (*KEY_AR1_LINES, *KEY_AR2_LINES)},
            })
            base_rows.append({"scenario": label, "te_eV": te, "iteration_history": result["history"]})
    write_csv(output_dir / "akd41_rr_dr_two_component_scenarios.csv", scenario_rows)
    # Ar II ionization decomposition at 2 eV (ground vs excited-state contributions; SCD stage2 context).
    index = {sid: i for i, sid in enumerate(state_ids)}
    ion_group_flux = {}
    ion_state_flux = {}
    for process in processes:
        if process["kind"] != "ionization":
            continue
        if target_by_id[process["from_state"]]["species"] != "ArII":
            continue
        flux = _rate_at(REFERENCE_TE, REFERENCE_NE, process, 1.0) * float(baseline_pop[index[process["from_state"]]])
        ion_group_flux[process["group"]] = ion_group_flux.get(process["group"], 0.0) + flux
        ion_state_flux[process["from_state"]] = ion_state_flux.get(process["from_state"], 0.0) + flux
    total_ion_flux = sum(ion_state_flux.values())
    n_ar2 = float(sum(baseline_pop[i] for i, state in enumerate(states) if state["species"] == "ArII"))
    ground_rate = float(
        sum(
            _rate_at(REFERENCE_TE, REFERENCE_NE, p, 1.0)
            for p in processes if p["kind"] == "ionization" and p["from_state"] == "ArII:T01"
        ) / REFERENCE_NE
    )
    ion_rows = [
        {
            "category": "ground_state_ADE07_szd97_rate",
            "value_m3_s": ground_rate,
            "fraction_of_total_model_flux": None,
            "note": "ArII:T01 ground ionization rate; comparable to ADF11 SCD stage2 (ground-stage effective)",
        },
        {
            "category": "model_total_population_weighted_effective",
            "value_m3_s": total_ion_flux / max(REFERENCE_NE * n_ar2, 1e-300),
            "fraction_of_total_model_flux": 1.0,
            "note": "population-weighted effective coefficient over all ArII states (not ground-stage SCD definition)",
        },
    ]
    for state_id, flux in sorted(ion_state_flux.items(), key=lambda item: -item[1]):
        ion_rows.append({
            "category": f"state_{state_id}",
            "value_m3_s": flux / max(total_ion_flux, 1e-300),
            "fraction_of_total_model_flux": flux / max(total_ion_flux, 1e-300),
            "note": f"{target_by_id[state_id]['nist_conf']} {target_by_id[state_id]['nist_term']} J={target_by_id[state_id]['nist_j']}",
        })
    for group, flux in sorted(ion_group_flux.items(), key=lambda item: -item[1]):
        ion_rows.append({
            "category": f"group_{group}",
            "value_m3_s": flux / max(REFERENCE_NE * n_ar2, 1e-300),
            "fraction_of_total_model_flux": flux / max(total_ion_flux, 1e-300),
            "note": "group contribution to population-weighted effective ArII ionization",
        })
    ion_keys = list(dict.fromkeys(key for row in ion_rows for key in row))
    for row in ion_rows:
        for key in ion_keys:
            row.setdefault(key, None)
    write_csv(output_dir / "akd41_ar2_ionization_decomposition.csv", ion_rows)
    # Compare two-component high vs low differences at each Te.
    by_key = {(row["scenario"], row["te_eV"]): row for row in scenario_rows}
    comparisons = []
    for te in (1.0, 1.5, 2.0, 2.5, 3.0):
        high = by_key[("NIFS_RR_high", te)]
        low = by_key[("NIFS_RR_low", te)]
        comparisons.append({
            "te_eV": te,
            "fraction_ArII_high": high["fraction_ArII"],
            "fraction_ArII_low": low["fraction_ArII"],
            "relative_difference_ArII_high_minus_low": (high["fraction_ArII"] - low["fraction_ArII"]) / max(low["fraction_ArII"], 1e-300),
            "max_key_line_change_high": high["max_key_line_relative_change_vs_baseline"],
            "max_key_line_change_low": low["max_key_line_relative_change_vs_baseline"],
        })
    write_csv(output_dir / "akd41_rr_high_low_comparison.csv", comparisons)
    figures = _make_figure(scenario_rows, output_dir)
    summary = {
        "milestone": "AKD-41 two-component Ar II->Ar I recombination closure",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "scope": "Ar I/Ar II; NIFS Milne RR shape + ADF11 ACD stage1 residual effective DR; total effective constraints not state-resolved allocation",
        "baseline_run_id": old_summary["run_id"],
        "scenario_rows": scenario_rows,
        "high_low_comparison": comparisons,
        "ar2_ionization_decomposition": {
            "ground_rate_m3_s": ground_rate,
            "population_weighted_effective_m3_s": total_ion_flux / max(REFERENCE_NE * n_ar2, 1e-300),
            "ADF11_SCD_stage2_m3_s": _adf11_bilinear_stage(
                _load_scd(), 2, REFERENCE_TE, REFERENCE_NE,
            ) * 1e-6,
            "group_flux_fractions": {group: flux / max(total_ion_flux, 1e-300) for group, flux in sorted(ion_group_flux.items(), key=lambda item: -item[1])},
            "note": "ADF11 SCD stage2 is a ground-stage effective coefficient; model total population-weighted effective coefficient includes excited ArII states and is not definition-identical; 4D/4F contribution requires independent theory cross-check.",
        },
        "figures": figures,
    }
    write_json(output_dir / "summary.json", summary)
    write_json(TRACKED_SUMMARY, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({
        "run_id": summary["run_id"],
        "output_root": summary["output_root"],
        "elapsed_s": summary["elapsed_s"],
        "rows": len(summary["scenario_rows"]),
        "ar2_ground_rate": summary["ar2_ionization_decomposition"]["ground_rate_m3_s"],
        "ar2_pop_eff": summary["ar2_ionization_decomposition"]["population_weighted_effective_m3_s"],
        "ar2_scd2": summary["ar2_ionization_decomposition"]["ADF11_SCD_stage2_m3_s"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
