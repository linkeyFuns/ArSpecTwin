# ruff: noqa: E501
"""AKD-59: staged recombination comparison and radiative-cascade accounting on the verified CR network."""

from __future__ import annotations

import argparse
import json
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.run_akd19_23_cr_full_research import (
    REFERENCE_NE,
    REFERENCE_TOTAL_AR,
    _rate_at,
    _solve,
)
from scripts.run_akd31_38_science_convergence import _adf11_bilinear_stage, _load_model_context
from scripts.run_akd40_recombination_closure import (
    _load_acd,
    _milne_total_rr_coefficient,
    _nifs_table_iii,
)

TRACKED_SUMMARY = ROOT / "docs/AKD_59_CASCADE_EFFECTIVE_COMPARISON_SUMMARY.json"
AKD57_SUMMARY = ROOT / "docs/AKD_57_RR_GRADED_CONFIG_SUMMARY.json"
TEMPS = (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5)
DRFIT_UNIT_TO_M3_S = 1.0e-16


def _load_fac_rr() -> dict[str, Any]:
    payload = json.loads(AKD57_SUMMARY.read_text(encoding="utf-8"))
    tiers = payload["tiers"]
    return {
        "run_id": payload["run_id"],
        "temperatures_eV": payload["temperatures_eV"],
        "tier_rate_series": {tier: row["rr_weighted_rate_m3_s"] for tier, row in tiers.items()},
        "convergence_rows": payload["convergence_rows"],
        "convergence_criterion": payload["convergence_criterion"],
        "rydberg_boundary": payload["rydberg_boundary"],
    }


def _interp_series(temps: list[float], values: list[float], te: float) -> float:
    return float(values[0] if len(values) == 1 else np.interp(te, temps, values))


def _drfit_values() -> dict[str, Any]:
    summary = json.loads((ROOT / "docs/AKD_58_FAC_DR_FEASIBILITY_SUMMARY.json").read_text(encoding="utf-8"))
    rows = summary.get("independent_fac_drfit_benchmark", {}).get("rows", [])
    return {
        "source": "FAC crm.DRFit (Mazzotta fit), from AKD-58",
        "rows": rows,
        "note": "Independent fit benchmark, not state-resolved; never used to fill state processes",
    }


def _stage_fluxes(states, state_ids, processes, target_by_id, pops, te: float) -> dict[str, Any]:
    idx = {sid: i for i, sid in enumerate(state_ids)}
    charge = {"ArI": 0, "ArII": 1, "ArIII": 2}
    n_stage = {
        stage: float(sum(pops[i] for i, state in enumerate(states) if state["species"] == stage))
        for stage in ("ArI", "ArII", "ArIII")
    }
    group_flux: dict[str, float] = defaultdict(float)
    type_flux: dict[str, float] = defaultdict(float)
    for p in processes:
        rate_s = _rate_at(te, REFERENCE_NE, p, 1.0)
        flux = rate_s * float(pops[idx[p["from_state"]]])
        c_from = charge[target_by_id[p["from_state"]]["species"]]
        c_to = charge[target_by_id[p["to_state"]]["species"]]
        delta = c_to - c_from
        type_flux[p["kind"]] += flux
        if delta != 0:
            group_flux[f"{c_from}->{c_to}"] += flux
    ar2_ar1_recomb = 0.0
    ar2_ar1_ionization = 0.0
    rr_flux = dr_flux = tbr_flux = 0.0
    ar2_rr = ar2_dr = ar2_tbr = 0.0
    for p in processes:
        if p["kind"] not in ("recombination", "ionization"):
            continue
        flux = _rate_at(te, REFERENCE_NE, p, 1.0) * float(pops[idx[p["from_state"]]])
        c_from = charge[target_by_id[p["from_state"]]["species"]]
        c_to = charge[target_by_id[p["to_state"]]["species"]]
        if p["kind"] == "recombination":
            ar2_ar1_recomb += flux if (c_from == 1 and c_to == 0) else 0.0
            if p["group"] == "ArII_RR_C":
                rr_flux += flux
            elif p["group"] == "ArII_DR_C":
                dr_flux += flux
            elif p["group"] == "ArI_TBR_C":
                tbr_flux += flux
            if p["group"] in ("ArII_RR_C", "ArII_DR_C", "ArI_TBR_C"):
                ar2_rr += flux if p["group"] == "ArII_RR_C" else 0.0
                ar2_dr += flux if p["group"] == "ArII_DR_C" else 0.0
                ar2_tbr += flux if p["group"] == "ArI_TBR_C" else 0.0
        elif c_from == 0 and c_to == 1:
            ar2_ar1_ionization += flux
    denom = REFERENCE_NE * max(n_stage["ArII"], 1e-300)
    acd1 = _adf11_bilinear_stage(_load_acd(), 1, te, REFERENCE_NE) * 1e-6
    return {
        "populations_m3": n_stage,
        "recomb_flux_ArII_to_ArI_m3_s": ar2_ar1_recomb,
        "ion_flux_ArI_to_ArII_m3_s": ar2_ar1_ionization,
        "net_ionization_flux_ArI_to_ArII_m3_s": ar2_ar1_ionization - ar2_ar1_recomb,
        "model_effective_rr_m3_s": rr_flux / denom,
        "model_effective_dr_candidate_m3_s": dr_flux / denom,
        "model_effective_tbr_m3_s": tbr_flux / denom,
        "model_effective_total_recomb_m3_s": (rr_flux + dr_flux + tbr_flux) / denom,
        "adf11_acd_stage1_effective_m3_s": acd1,
        "net_ion_flux_by_stage_pair": dict(group_flux),
        "flux_by_kind": dict(type_flux),
    }


def _cascade_accounting(states, state_ids, processes, target_by_id, pops, te: float) -> dict[str, Any]:
    idx = {sid: i for i, sid in enumerate(state_ids)}
    state_by_id = {s["target_state_id"]: s for s in states}
    ar1_ids = [s["target_state_id"] for s in states if s["species"] == "ArI"]
    ar1_ground = min(ar1_ids, key=lambda sid: float(state_by_id[sid]["energy_eV"]))
    ar1_4s_ids = {sid for sid in ar1_ids if "4s" in str(state_by_id[sid].get("nist_conf", ""))}
    rad_flux = defaultdict(float)
    all_radiative_into_ar1_ground = 0.0
    all_radiative_into_ar1_4s = 0.0
    total_radiative = 0.0
    cascade_chains: dict[str, float] = defaultdict(float)
    for p in processes:
        if p["kind"] != "radiative":
            continue
        if target_by_id[p["from_state"]]["species"] != "ArI":
            continue
        flux = _rate_at(te, REFERENCE_NE, p, 1.0) * float(pops[idx[p["from_state"]]])
        total_radiative += flux
        if p["to_state"] == ar1_ground:
            all_radiative_into_ar1_ground += flux
            cascade_chains[p["from_state"]] += flux
        if p["to_state"] in ar1_4s_ids:
            all_radiative_into_ar1_4s += flux
    # Category of all transitions entering the Ar I ground state (single counting of gross steady-state fluxes)
    ground_inflows = defaultdict(float)
    ground_outflows = defaultdict(float)
    for p in processes:
        if p["kind"] in ("excitation", "deexcitation", "recombination", "ionization", "radiative"):
            if p["to_state"] == ar1_ground and p["from_state"] != ar1_ground:
                ground_inflows[p["kind"]] += _rate_at(te, REFERENCE_NE, p, 1.0) * float(pops[idx[p["from_state"]]])
            if p["from_state"] == ar1_ground and p["to_state"] != ar1_ground:
                ground_outflows[p["kind"]] += _rate_at(te, REFERENCE_NE, p, 1.0) * float(pops[idx[p["from_state"]]])
    # Direct recombination to ground vs excited bound states
    recomb_ground = 0.0
    recomb_excited = 0.0
    for p in processes:
        if p["kind"] != "recombination":
            continue
        if target_by_id[p["from_state"]]["species"] != "ArII" or target_by_id[p["to_state"]]["species"] != "ArI":
            continue
        flux = _rate_at(te, REFERENCE_NE, p, 1.0) * float(pops[idx[p["from_state"]]])
        if p["to_state"] == ar1_ground:
            recomb_ground += flux
        else:
            recomb_excited += flux
    return {
        "ar1_ground_state_id": ar1_ground,
        "radiative_flux_total_ArI_m-3_s-1": total_radiative,
        "radiative_cascade_flux_into_ArI_ground_m-3_s-1": all_radiative_into_ar1_ground,
        "radiative_cascade_flux_into_ArI_4s_m-3_s-1": all_radiative_into_ar1_4s,
        "ground_inflows_by_kind_m-3_s-1": dict(ground_inflows),
        "ground_outflows_by_kind_m-3_s-1": dict(ground_outflows),
        "direct_recombination_to_ArI_ground_m-3_s-1": recomb_ground,
        "recombination_to_ArI_excited_m-3_s-1": recomb_excited,
        "excited_recombination_fraction": recomb_excited / max(recomb_ground + recomb_excited, 1e-300),
        "cascade_into_ground_over_total_radiative_flux": all_radiative_into_ar1_ground / max(total_radiative, 1e-300),
        "cascade_definition": "gross steady-state radiative transition flux into the Ar I ground/4s levels; this is internal CR transfer already present in the radiative network and must not be added as an extra source term or effective recombination coefficient",
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd59", run_id)
    old_summary, old_root, line_rows, states, target_by_id, state_ids, processes, meta, ref = _load_model_context()
    acd = _load_acd()
    nifs = _nifs_table_iii()
    fac_rr = _load_fac_rr()
    drfit = _drfit_values()
    dr_by_temp = {row["te_eV"]: row["drfit_m3_s"] for row in drfit["rows"]}
    # FAC DRFit needs live FAC env only to regenerate values; use stored AKD-58 values here.
    stage_rows: list[dict[str, Any]] = []
    cascade_rows: list[dict[str, Any]] = []
    for te in TEMPS:
        solved = _solve(state_ids, processes, te=te, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR)
        pops = solved["population_m3"]
        flux = _stage_fluxes(states, state_ids, processes, target_by_id, pops, te)
        milne_high = _milne_total_rr_coefficient(nifs, te, spin_half_factor=1.0)
        milne_low = _milne_total_rr_coefficient(nifs, te, spin_half_factor=0.5)
        fac_rate = _interp_series(fac_rr["temperatures_eV"], fac_rr["tier_rate_series"]["tier4_6sp5d"], te)
        fac_tier0 = _interp_series(fac_rr["temperatures_eV"], fac_rr["tier_rate_series"]["tier0_ground"], te)
        acd_stage = _adf11_bilinear_stage(acd, 1, te, REFERENCE_NE) * 1e-6
        drfit_m3_s = dr_by_temp.get(te)
        stage_rows.append({
            "te_eV": te,
            "ne_m3": REFERENCE_NE,
            "total_ar_m3": REFERENCE_TOTAL_AR,
            "fraction_ArI": flux["populations_m3"]["ArI"] / REFERENCE_TOTAL_AR,
            "fraction_ArII": flux["populations_m3"]["ArII"] / REFERENCE_TOTAL_AR,
            "fraction_ArIII": flux["populations_m3"]["ArIII"] / REFERENCE_TOTAL_AR,
            "adf11_acd_stage1_effective_m3_s": acd_stage,
            "nifs_milne_rr_high_m3_s": milne_high,
            "nifs_milne_rr_low_m3_s": milne_low,
            "fac_rr_tier4_grade_config_m3_s": fac_rate,
            "fac_rr_tier0_ground_only_m3_s": fac_tier0,
            "fac_drfit_independent_benchmark_m3_s": drfit_m3_s,
            "model_effective_rr_m3_s": flux["model_effective_rr_m3_s"],
            "model_effective_dr_candidate_m3_s": flux["model_effective_dr_candidate_m3_s"],
            "model_effective_tbr_m3_s": flux["model_effective_tbr_m3_s"],
            "model_effective_total_recomb_m3_s": flux["model_effective_total_recomb_m3_s"],
            "model_recomb_flux_ArII_to_ArI_m-3_s-1": flux["recomb_flux_ArII_to_ArI_m3_s"],
            "model_ion_flux_ArI_to_ArII_m-3_s-1": flux["ion_flux_ArI_to_ArII_m3_s"],
            "net_ionization_flux_ArI_to_ArII_m-3_s-1": flux["net_ionization_flux_ArI_to_ArII_m3_s"],
            "ratio_fac_tier4_to_adf11_acd": fac_rate / max(acd_stage, 1e-300),
            "ratio_fac_tier4_to_nifs_high": fac_rate / max(milne_high, 1e-300),
            "ratio_fac_tier4_to_nifs_low": fac_rate / max(milne_low, 1e-300),
            "ratio_fac_tier4_to_drfit": fac_rate / max(drfit_m3_s, 1e-300) if drfit_m3_s else None,
            "ratio_model_total_to_adf11_acd": flux["model_effective_total_recomb_m3_s"] / max(acd_stage, 1e-300),
            "residual": solved["relative_residual"],
            "note": "All effective coefficients are per electron density and Ar II population; ADF11 is stage-effective only and is not decomposed into states",
        })
        cascade = _cascade_accounting(states, state_ids, processes, target_by_id, pops, te)
        cascade_rows.append({"te_eV": te, **cascade})
    write_csv(output_dir / "akd59_staged_recombination_comparison.csv", stage_rows)
    write_csv(output_dir / "akd59_cascade_accounting.csv", cascade_rows)
    # FAC tier convergence curves at the AKD-57 temperatures
    convergence_rows: list[dict[str, Any]] = []
    fac_temps = fac_rr["temperatures_eV"]
    for tier, series in fac_rr["tier_rate_series"].items():
        for temp, rate in zip(fac_temps, series, strict=False):
            convergence_rows.append({"tier": tier, "te_eV": temp, "rr_weighted_rate_m3_s": rate})
    write_csv(output_dir / "akd59_fac_rr_tier_curves.csv", convergence_rows)
    at2 = next(row for row in stage_rows if row["te_eV"] == 2.0)
    casc2 = next(row for row in cascade_rows if row["te_eV"] == 2.0)
    summary = {
        "milestone": "AKD-59 staged recombination comparison, effective constraints and cascade accounting",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "baseline_run_id": old_summary.get("run_id"),
        "temperatures_eV": list(TEMPS),
        "fac_rr_source": {
            "akd57_run_id": fac_rr["run_id"],
            "tiers": list(fac_rr["tier_rate_series"]),
            "convergence_criterion": fac_rr["convergence_criterion"],
            "rydberg_boundary": fac_rr["rydberg_boundary"],
            "note": "FAC RR is a graded-configuration partial-basis research candidate; tier4 includes Ar I 3p6, 3p5 ns/np (n<=6), 3p5 nd (n<=5)",
        },
        "independent_reference": {
            "nifs_milne": "NIFS Table III total photoabsorption + Milne detailed balance proxy, spin factor 1.0 and 0.5 bracket; not state-resolved partial photoionization",
            "adf11_acd": "OpenADAS acd89 Ar stage-1 effective recombination; used only as stage-effective constraint, never split into states",
            "fac_drfit": drfit,
        },
        "staged_rows": stage_rows,
        "cascade_rows": cascade_rows,
        "at_2eV": {**at2, "cascade": casc2},
        "remaining_missing_channels": [
            "Ar I Rydberg/high-l RR beyond n<=6 in FAC tier4 (no extrapolation; tier convergence not plateaued)",
            "state-resolved low-energy Ar II->Ar I DR/autoionization resonances (AKD-58 pilot has none in 1-4.5 eV; FAC DRFit benchmark only)",
            "Ar II 4D/4F excited-state ionization basis convergence and state mapping",
            "Ar I 4s/4p absolute ionization calibration and high-metastable flux",
            "Ar III minimal boundary processes (not a convergence target)",
            "FAC/ADF/NIST excitation and radiative-A source spread retained as scenarios, not averaged",
        ],
        "interpretation": {
            "no_adf11_state_split": True,
            "no_acd_minus_rr_tbr_as_true_dr": True,
            "cascade_double_counting_guard": True,
            "summary": "Stage-effective ADF11 ACD, independent NIFS Milne proxy, FAC graded RR and FAC DRFit benchmark are compared side-by-side without state splitting or residual-DR reinterpretation. Radiative cascade is accounted as gross internal flux in the verified CR matrix; it is not added as a second recombination source.",
        },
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
        "at_2eV": {
            "adf11_acd_stage1": summary["at_2eV"]["adf11_acd_stage1_effective_m3_s"],
            "nifs_milne_high": summary["at_2eV"]["nifs_milne_rr_high_m3_s"],
            "nifs_milne_low": summary["at_2eV"]["nifs_milne_rr_low_m3_s"],
            "fac_rr_tier4": summary["at_2eV"]["fac_rr_tier4_grade_config_m3_s"],
            "fac_drfit": summary["at_2eV"]["fac_drfit_independent_benchmark_m3_s"],
            "model_total_effective": summary["at_2eV"]["model_effective_total_recomb_m3_s"],
            "net_ion_flux": summary["at_2eV"]["net_ionization_flux_ArI_to_ArII_m-3_s-1"],
        },
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
