# ruff: noqa: E501
"""ADH-12: explicit CR source scenarios using retrieved NIFS ALADDIN/IEEJ ground ionization rates."""

from __future__ import annotations

import argparse
import json
import time
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub import DataWorkbench
from arspectwin.atomic.data_hub.adapters import parse_asset
from arspectwin.atomic.data_hub.cross_section_rates import maxwellian_rate_from_cross_section
from arspectwin.kinetics.three_body_balance import three_body_from_ionization
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.run_adh01_08_atomic_data_hub import _fractions_from_pop, _line_list, _line_ratio
from scripts.run_akd19_23_cr_full_research import (
    REFERENCE_NE,
    REFERENCE_TE,
    REFERENCE_TOTAL_AR,
    TE_GRID,
    _solve,
)
from scripts.run_akd31_38_science_convergence import _load_model_context, _verified_adf07_selection

TRACKED_SUMMARY = ROOT / "docs/ADH_12_IONIZATION_SOURCE_SCENARIOS_SUMMARY.json"


def _rates_on_grid(cs: Any) -> np.ndarray:
    return np.asarray([maxwellian_rate_from_cross_section(cs, float(te)) for te in TE_GRID], dtype=np.float64)


def _build_scenario(
    processes: list[dict[str, Any]],
    target_by_id: dict[str, dict[str, Any]],
    replacements: dict[str, np.ndarray],
    *,
    label: str,
) -> list[dict[str, Any]]:
    dere_ip = float(_verified_adf07_selection("dere07_ar.dat", 1)["threshold_eV"])
    szd97_ip = float(_verified_adf07_selection("szd97_ar_ar1.dat", 1)["threshold_eV"])
    new_ion_values: dict[str, np.ndarray] = {}
    for lower, total_new in replacements.items():
        related = [p for p in processes if p["kind"] == "ionization" and p["from_state"] == lower]
        if not related:
            raise ValueError(f"no ionization processes for replacement state {lower}")
        total_old = np.zeros(len(TE_GRID), dtype=np.float64)
        for p in related:
            total_old += np.asarray(p["values"], dtype=np.float64)
        if np.any(total_old <= 0.0):
            raise ValueError(f"nonpositive baseline total ionization for {lower}")
        for p in related:
            fraction = np.asarray(p["values"], dtype=np.float64) / total_old
            new_ion_values[p["process_id"]] = fraction * total_new
    ion_ids = {p["process_id"]: p for p in processes if p["kind"] == "ionization"}
    scenario_processes: list[dict[str, Any]] = []
    for process in processes:
        copied = dict(process)
        if process["process_id"] in new_ion_values:
            copied["values"] = tuple(float(v) for v in new_ion_values[process["process_id"]])
            copied["group"] = f"ionization_{label}_scenario"
            copied["source"] = f"scenario_only {label} ground-state ionization total replacing baseline preserving branch fractions"
            scenario_processes.append(copied)
            continue
        if process["kind"] == "recombination" and process["rate_kind"] == "m6/s":
            inverse_id = f"ion:{process['to_state']}->{process['from_state']}"
            inverse_ion = ion_ids.get(inverse_id)
            if inverse_ion is not None and inverse_id in new_ion_values:
                lower = inverse_ion["from_state"]
                final = inverse_ion["to_state"]
                e_lower = float(target_by_id[lower]["energy_eV"])
                e_final = float(target_by_id[final]["energy_eV"])
                if lower.startswith("ArI:"):
                    threshold = dere_ip - e_lower + e_final
                else:
                    threshold = szd97_ip - e_lower + e_final
                tbr_values = [
                    three_body_from_ionization(
                        float(k), float(te), ionization_energy_eV=threshold,
                        neutral_statistical_weight=int(target_by_id[lower]["degeneracy"]),
                        ion_statistical_weight=int(target_by_id[final]["degeneracy"]),
                    )
                    for k, te in zip(new_ion_values[inverse_id], TE_GRID, strict=True)
                ]
                copied["values"] = tuple(float(v) for v in tbr_values)
                copied["group"] = f"tbr_{label}_scenario"
                copied["source"] = f"scenario_only detailed-balance inverse of {label} ionization branch"
        scenario_processes.append(copied)
    return scenario_processes


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("adh12", run_id)
    workbench = DataWorkbench(ROOT)
    aladdin = parse_asset(ROOT, workbench.registry.get("nifs_aladdin_ar_ionization"))
    ieej = parse_asset(ROOT, workbench.registry.get("nifs_ieej_ar_cross_sections"))
    ar1_aladdin = next(cs for cs in aladdin.cross_sections if cs.species == "ArI")
    ar2_aladdin = next(cs for cs in aladdin.cross_sections if cs.species == "ArII")
    ieej_ion = next(cs for cs in ieej.cross_sections if cs.process == "ionization")
    rates = {
        "aladdin_ar1": _rates_on_grid(ar1_aladdin),
        "aladdin_ar2": _rates_on_grid(ar2_aladdin),
        "ieej_ar1": _rates_on_grid(ieej_ion),
    }
    _old_summary, _old_root, _line_rows, states, target_by_id, state_ids, processes, _meta, ref_solution = _load_model_context()
    baseline_pop = np.asarray(ref_solution["population_m3"], dtype=np.float64)
    baseline_fractions = _fractions_from_pop(states, baseline_pop, REFERENCE_TOTAL_AR)
    scenarios: dict[str, dict[str, np.ndarray]] = {
        "baseline": {},
        "ar1_aladdin": {"ArI:T01": rates["aladdin_ar1"]},
        "ar1_ieej": {"ArI:T01": rates["ieej_ar1"]},
        "ar2_aladdin": {"ArII:T01": rates["aladdin_ar2"]},
        "both_aladdin": {"ArI:T01": rates["aladdin_ar1"], "ArII:T01": rates["aladdin_ar2"]},
        "ieej_ar1_plus_aladdin_ar2": {"ArI:T01": rates["ieej_ar1"], "ArII:T01": rates["aladdin_ar2"]},
    }
    rows: list[dict[str, Any]] = []
    baseline_lines = _line_list(states, processes, baseline_pop)
    for name, replacements in scenarios.items():
        scenario_processes = processes if not replacements else _build_scenario(processes, target_by_id, replacements, label=name)
        solved = _solve(state_ids, scenario_processes, te=REFERENCE_TE, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR)
        pops = np.asarray(solved["population_m3"], dtype=np.float64)
        fractions = _fractions_from_pop(states, pops, REFERENCE_TOTAL_AR)
        lines = baseline_lines if name == "baseline" else _line_list(states, scenario_processes, pops)
        ratio_ar2 = _line_ratio(lines, 480.736, 434.93)
        ratio_ar1 = _line_ratio(lines, 811.75, 750.59)
        rows.append(
            {
                "scenario": name,
                "replacements": sorted(replacements),
                "fractions": fractions,
                "max_abs_fraction_change_vs_baseline": max(abs(fractions[sp] - baseline_fractions[sp]) for sp in ("ArI", "ArII", "ArIII")),
                "delta_ArI_fraction": fractions["ArI"] - baseline_fractions["ArI"],
                "delta_ArII_fraction": fractions["ArII"] - baseline_fractions["ArII"],
                "delta_ArIII_fraction": fractions["ArIII"] - baseline_fractions["ArIII"],
                "ArII_ratio_480p74_over_434p93": ratio_ar2["ratio"],
                "ArI_ratio_811p75_over_750p59": ratio_ar1["ratio"],
                "relative_change_ArII_ratio_vs_baseline": ratio_ar2["ratio"] / rows[0]["ArII_ratio_480p74_over_434p93"] - 1.0 if rows else 0.0,
                "relative_change_ArI_ratio_vs_baseline": ratio_ar1["ratio"] / rows[0]["ArI_ratio_811p75_over_750p59"] - 1.0 if rows else 0.0,
                "residual": solved["relative_residual"],
                "note": "research source scenario only; baseline unchanged; no production admission",
            }
        )
    write_json(output_dir / "adh12_scenarios.json", rows)
    write_csv(output_dir / "adh12_scenarios.csv", [
        {
            "scenario": row["scenario"],
            "replacements": row["replacements"],
            "ArI_fraction": row["fractions"]["ArI"],
            "ArII_fraction": row["fractions"]["ArII"],
            "ArIII_fraction": row["fractions"]["ArIII"],
            "max_abs_fraction_change": row["max_abs_fraction_change_vs_baseline"],
            "ArII_ratio_480p74_over_434p93": row["ArII_ratio_480p74_over_434p93"],
            "ArI_ratio_811p75_over_750p59": row["ArI_ratio_811p75_over_750p59"],
            "relative_change_ArII_ratio": row["relative_change_ArII_ratio_vs_baseline"],
            "relative_change_ArI_ratio": row["relative_change_ArI_ratio_vs_baseline"],
            "residual": row["residual"],
            "note": row["note"],
        }
        for row in rows
    ])
    summary = {
        "milestone": "ADH-12 explicit CR source scenarios from NIFS ALADDIN/IEEJ ground ionization",
        "date": "2026-12-24",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "reference_conditions": {"te_eV": REFERENCE_TE, "ne_m3": REFERENCE_NE, "total_ar_m3": REFERENCE_TOTAL_AR},
        "scenario_rows": rows,
        "source_candidates": {
            "nifs_aladdin_ar_ionization": "ArI/ArII ground-state evaluated cross sections; pending verification",
            "nifs_ieej_ar_cross_sections": "ArI grouped cross sections; pending verification",
        },
        "interpretation": (
            "Ground-state ionization replacement scenarios quantify sensitivity to independent public source spread; "
            "they do not validate excited-state ionization or recombination and are not written into the baseline."
        ),
        "status": "COMPLETED",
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
        "scenario_rows": [
            {
                "scenario": row["scenario"],
                "fractions": row["fractions"],
                "max_abs_fraction_change": row["max_abs_fraction_change_vs_baseline"],
                "ArII_ratio": row["ArII_ratio_480p74_over_434p93"],
                "ArI_ratio": row["ArI_ratio_811p75_over_750p59"],
            }
            for row in summary["scenario_rows"]
        ],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
