# ruff: noqa: E501
"""AKD-39: Ar I / Ar II focused convergence checks (research only).

Scope follows the revised stage goal: neutral Ar I and singly charged Ar II
convergence; Ar III is kept only as the closed upper boundary for Ar II
ionization, and Ar IV+ is not expanded.
"""

from __future__ import annotations

import argparse
import json
import math
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.kinetics.three_body_balance import three_body_from_ionization
from scripts.akd_common import ROOT, new_run_dir, sha256_file, write_csv, write_json
from scripts.akd_open_adas_research import parse_adf11_research
from scripts.run_akd19_23_cr_full_research import (
    _IONIZATION_ENERGY_EV,
    REFERENCE_NE,
    REFERENCE_TE,
    REFERENCE_TOTAL_AR,
    TE_GRID,
    _rate_at,
    _solve,
)
from scripts.run_akd31_38_science_convergence import (
    KEY_AR1_LINES,
    KEY_AR2_LINES,
    _adf11_bilinear_stage,
    _fac_total_ionization,
    _line_list_for_sensitivity,
    _load_model_context,
    _map_fac_state_to_target,
    _verified_adf07_selection,
)

TRACKED_SUMMARY = ROOT / "docs/AKD_39_AR1_AR2_CONVERGENCE_SUMMARY.json"


def _line_map(states, processes, population) -> dict[str, float]:
    return {
        row["transition_id"]: float(row["line_radiance_W_m2_sr"])
        for row in _line_list_for_sensitivity(states, processes, population)
    }


def _fractions(states, population) -> dict[str, float]:
    return {
        sp: float(sum(population[i] for i, state in enumerate(states) if state["species"] == sp) / REFERENCE_TOTAL_AR)
        for sp in ("ArI", "ArII", "ArIII")
    }


def _load_acd() -> tuple[Any, str]:
    manifest = __import__("yaml").safe_load(
        (ROOT / "data/manifests/open_adas_personal_research_20261224.yaml").read_text(encoding="utf-8")
    )
    entry = next(item for item in manifest["files"] if item["filename"] == "acd89_ar.dat")
    path = ROOT / entry["path"]
    if sha256_file(path) != str(entry["sha256"]):
        raise ValueError("acd89_ar.dat: SHA-256 mismatch")
    dataset = parse_adf11_research(
        path.read_text(encoding="utf-8", errors="replace"),
        filename="acd89_ar.dat",
        source_sha256=str(entry["sha256"]),
    )
    return dataset, str(entry["path"])


def _recombination_budget(
    states, state_ids, processes, target_by_id, population, output_dir: Path,
) -> dict[str, Any]:
    charge = {"ArI": 0, "ArII": 1, "ArIII": 2}
    index = {sid: i for i, sid in enumerate(state_ids)}
    sink_by_group = defaultdict(float)
    sink_by_direction = defaultdict(float)
    for process in processes:
        if process["kind"] != "recombination":
            continue
        rate = _rate_at(REFERENCE_TE, REFERENCE_NE, process, 1.0) * float(population[index[process["from_state"]]])
        sink_by_group[process["group"]] += rate
        c_from = charge[target_by_id[process["from_state"]]["species"]]
        c_to = charge[target_by_id[process["to_state"]]["species"]]
        sink_by_direction[f"{c_from}->{c_to}"] += rate
    n_ar2 = float(sum(population[i] for i, state in enumerate(states) if state["species"] == "ArII"))
    n_ar3 = float(sum(population[i] for i, state in enumerate(states) if state["species"] == "ArIII"))
    eff_ar2_ar1 = sink_by_direction["1->0"] / (REFERENCE_NE * n_ar2)
    eff_ar3_ar2 = sink_by_direction["2->1"] / (REFERENCE_NE * n_ar3)
    acd, acd_path = _load_acd()
    acd1 = _adf11_bilinear_stage(acd, 1, REFERENCE_TE, REFERENCE_NE) * 1e-6
    acd2 = _adf11_bilinear_stage(acd, 2, REFERENCE_TE, REFERENCE_NE) * 1e-6
    tbr_ar2_ar1 = sink_by_group["ArI_TBR_C"] / (REFERENCE_NE * n_ar2)
    tbr_ar3_ar2 = sink_by_group["ArII_TBR_C"] / (REFERENCE_NE * n_ar3)
    rr_dr_ar2_ar1 = (sink_by_group["ArII_RR_C"] + sink_by_group["ArII_DR_C"]) / (REFERENCE_NE * n_ar2)
    rr_dr_ar3_ar2 = (sink_by_group["ArIII_RR_C"] + sink_by_group["ArIII_DR_C"]) / (REFERENCE_NE * n_ar3)
    factor_ar2 = max((acd1 - tbr_ar2_ar1) / rr_dr_ar2_ar1, 0.0) if rr_dr_ar2_ar1 > 0.0 else 1.0
    factor_ar3 = max((acd2 - tbr_ar3_ar2) / rr_dr_ar3_ar2, 0.0) if rr_dr_ar3_ar2 > 0.0 else 1.0
    budget = {
        "reference_te_eV": REFERENCE_TE,
        "reference_ne_m-3": REFERENCE_NE,
        "sink_by_group_m-3_s-1": dict(sorted(sink_by_group.items())),
        "effective_ArII_to_ArI_m3_s": eff_ar2_ar1,
        "effective_ArIII_to_ArII_m3_s": eff_ar3_ar2,
        "ADF11_ACD_stage1_ArII_to_ArI_m3_s": acd1,
        "ADF11_ACD_stage2_ArIII_to_ArII_m3_s": acd2,
        "ratio_explicit_to_ADF11_ArII_to_ArI": eff_ar2_ar1 / max(acd1, 1e-300),
        "ratio_explicit_to_ADF11_ArIII_to_ArII": eff_ar3_ar2 / max(acd2, 1e-300),
        "TBR_effective_ArII_to_ArI_m3_s": tbr_ar2_ar1,
        "TBR_effective_ArIII_to_ArII_m3_s": tbr_ar3_ar2,
        "RR_DR_effective_ArII_to_ArI_m3_s": rr_dr_ar2_ar1,
        "RR_DR_effective_ArIII_to_ArII_m3_s": rr_dr_ar3_ar2,
        "scaling_factor_RR_DR_ArII_to_ArI_to_match_ACD_stage1_minus_TBR": factor_ar2,
        "scaling_factor_RR_DR_ArIII_to_ArII_to_match_ACD_stage2_minus_TBR": factor_ar3,
        "acd_path": acd_path,
        "note": "ADF11 ACD is effective particle recombination including DR/RR/TBR/cascades; matching it by scaling the explicit ground-state RR/DR hypothesis is a scenario assumption, not a state-resolved allocation. TBR paired to ionization is kept separate; factor subtracts TBR to avoid double counting.",
    }
    # Te scan with baseline vs ADF11-scaled RR/DR scenario.
    rows = []
    for label, f2, f3 in (
        ("baseline_ATM01_RR_DR", 1.0, 1.0),
        ("ADF11_ACD_calibrated_RR_DR_scenario", factor_ar2, factor_ar3),
    ):
        variant = []
        for process in processes:
            copied = dict(process)
            if process["group"] in ("ArII_RR_C", "ArII_DR_C"):
                copied["values"] = tuple(float(v) * f2 for v in process["values"])
            elif process["group"] in ("ArIII_RR_C", "ArIII_DR_C"):
                copied["values"] = tuple(float(v) * f3 for v in process["values"])
            variant.append(copied)
        for te in (1.0, 1.5, 2.0, 2.5, 3.0):
            solved = _solve(state_ids, variant, te=te, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR)
            pops = solved["population_m3"]
            frac = _fractions(states, pops)
            lines = _line_map(states, variant, pops)
            n2 = float(sum(pops[i] for i, state in enumerate(states) if state["species"] == "ArII"))
            n3 = float(sum(pops[i] for i, state in enumerate(states) if state["species"] == "ArIII"))
            sink2 = sum(
                _rate_at(te, REFERENCE_NE, p, 1.0) * float(pops[index[p["from_state"]]])
                for p in variant if p["kind"] == "recombination"
                and charge[target_by_id[p["from_state"]]["species"]] == 1
                and charge[target_by_id[p["to_state"]]["species"]] == 0
            )
            sink3 = sum(
                _rate_at(te, REFERENCE_NE, p, 1.0) * float(pops[index[p["from_state"]]])
                for p in variant if p["kind"] == "recombination"
                and charge[target_by_id[p["from_state"]]["species"]] == 2
                and charge[target_by_id[p["to_state"]]["species"]] == 1
            )
            key_changes = {}
            # baseline line map for this Te computed below through repeated branch
            rows.append(
                {
                    "scenario": label,
                    "te_eV": te,
                    "rr_dr_scale_ArII_to_ArI": f2,
                    "rr_dr_scale_ArIII_to_ArII": f3,
                    "fraction_ArI": frac["ArI"],
                    "fraction_ArII": frac["ArII"],
                    "fraction_ArIII": frac["ArIII"],
                    "effective_ArII_to_ArI_m3_s": sink2 / max(REFERENCE_NE * n2, 1e-300),
                    "effective_ArIII_to_ArII_m3_s": sink3 / max(REFERENCE_NE * n3, 1e-300),
                    "ADF11_ACD_stage1_target_m3_s": _adf11_bilinear_stage(acd, 1, te, REFERENCE_NE) * 1e-6,
                    "ADF11_ACD_stage2_target_m3_s": _adf11_bilinear_stage(acd, 2, te, REFERENCE_NE) * 1e-6,
                    "relative_residual": solved["relative_residual"],
                    **{f"line_{key}": lines.get(key) for key in (*KEY_AR1_LINES, *KEY_AR2_LINES)},
                }
            )
    write_csv(output_dir / "akd39_recombination_scenarios.csv", rows)
    # compare scenario vs baseline at each Te
    baseline_by_te = {r["te_eV"]: r for r in rows if r["scenario"] == "baseline_ATM01_RR_DR"}
    for row in rows:
        base = baseline_by_te[row["te_eV"]]
        key_changes = []
        for key in (*KEY_AR1_LINES, *KEY_AR2_LINES):
            base_val = base[f"line_{key}"]
            val = row[f"line_{key}"]
            if base_val is not None and val is not None and base_val > 0:
                key_changes.append(abs(val - base_val) / base_val)
        row["max_key_line_relative_change_vs_baseline"] = max(key_changes) if key_changes else 0.0
        row["fraction_ArIII_relative_change_vs_baseline"] = abs(row["fraction_ArIII"] - base["fraction_ArIII"]) / max(abs(base["fraction_ArIII"]), 1e-300)
    write_csv(output_dir / "akd39_recombination_scenarios.csv", rows)
    return {
        "budget": budget,
        "rows": rows,
        "max_scenario_ArIII_fraction_change": max(r["fraction_ArIII_relative_change_vs_baseline"] for r in rows if r["scenario"].startswith("ADF11")),
        "max_scenario_key_line_change": max(r["max_key_line_relative_change_vs_baseline"] for r in rows if r["scenario"].startswith("ADF11")),
    }


def _ar1_fac_calibrated_ionization(
    states, state_ids, processes, target_by_id, baseline_population, output_dir: Path,
) -> dict[str, Any]:
    fac_path = ROOT / "outputs/akd01-akd07/fac/akd33/ar1/ar1_ci/ar1_ci.cir"
    if not fac_path.is_file():
        raise FileNotFoundError(f"missing AKD-33 FAC Ar I output: {fac_path}")
    fac = _fac_total_ionization(fac_path)
    fac_temps = np.asarray(fac["temperatures_eV"], dtype=np.float64)
    adf_ground = _verified_adf07_selection("dere07_ar.dat", 1)
    # Map Ar I 4s target states T02-T05 by our explicit config/2J/core mapping.
    state_map = {}
    for lower_index in fac["lower_indices_with_ionization"]:
        level = fac["levels"].get(lower_index)
        if level is None:
            continue
        target_id, _diff, note = _map_fac_state_to_target(level, states, "ArI")
        if target_id in ("ArI:T02", "ArI:T03", "ArI:T04", "ArI:T05"):
            state_map[target_id] = (lower_index, note)
    if sorted(state_map) != ["ArI:T02", "ArI:T03", "ArI:T04", "ArI:T05"]:
        raise ValueError(f"incomplete Ar I 4s FAC mapping: {sorted(state_map)}")
    def fac_interp(lower_index: int, te: float) -> float:
        rates = fac["totals"][lower_index]
        # FAC grid 1.0..4.5 eV with 0.5 step; log-log interpolation within native range.
        return float(np.exp(np.interp(math.log(te), np.log(fac_temps), np.log(rates))))
    ground_index = next(idx for idx, lvl in fac["levels"].items() if lvl["configuration"] == "3p6" and lvl["two_j"] == 0)
    rate_rows = []
    calibrated_by_te: dict[float, dict[str, float]] = {}
    for te in TE_GRID:
        if te < float(fac_temps[0]) or te > float(fac_temps[-1]):
            continue
        fac_ground = fac_interp(ground_index, te)
        adf_ground_rate = float(np.exp(np.interp(math.log(te), np.log(adf_ground["temperatures_eV"]), np.log(adf_ground["rates_m3_s"]))))
        scale = adf_ground_rate / fac_ground
        calibrated = {sid: fac_interp(state_map[sid][0], te) * scale for sid in state_map}
        calibrated_by_te[float(te)] = calibrated
        baseline_total = {
            sid: float(sum(
                np.interp(te, TE_GRID, np.asarray(p["values"], dtype=np.float64))
                for p in processes if p["kind"] == "ionization" and p["from_state"] == sid
            ))
            for sid in state_map
        }
        rate_rows.append(
            {
                "te_eV": te,
                "fac_ground_raw": fac_ground,
                "adf07_ground_dere07_m3_s": adf_ground_rate,
                "calibration_factor_m3_s_per_FAC_raw": scale,
                **{f"fac_calibrated_{sid}_m3_s": calibrated[sid] for sid in sorted(calibrated)},
                **{f"baseline_{sid}_m3_s": baseline_total[sid] for sid in sorted(baseline_total)},
                **{f"ratio_FACcal_vs_baseline_{sid}": calibrated[sid] / max(baseline_total[sid], 1e-300) for sid in sorted(calibrated)},
            }
        )
    write_csv(output_dir / "akd39_ar1_metastable_ionization_rates.csv", rate_rows)
    # Replace Ar I 4s ionization branches and paired TBR in a scenario model.
    ion_ids = {p["process_id"]: p for p in processes if p["kind"] == "ionization"}
    scenario_processes = []
    for process in processes:
        copied = dict(process)
        if process["kind"] == "ionization" and process["from_state"] in state_map:
            old_values = np.asarray(process["values"], dtype=np.float64)
            if len(old_values) == len(TE_GRID):
                old_total = np.zeros_like(old_values)
                for p in processes:
                    if p["kind"] == "ionization" and p["from_state"] == process["from_state"]:
                        old_total += np.asarray(p["values"], dtype=np.float64)
                branch_fraction = old_values / np.maximum(old_total, 1e-300)
                new_total = np.array([calibrated_by_te.get(float(te), float("nan"))[process["from_state"]] for te in TE_GRID])
                if np.any(~np.isfinite(new_total)):
                    raise ValueError("FAC calibration missing TE_GRID point")
                new_values = branch_fraction * new_total
                copied["values"] = tuple(float(v) for v in new_values)
                copied["source"] = (
                    f"scenario_only FAC Ar I large total ionization shape calibrated to ADF07 dere07 ground at each Te; "
                    f"branch fraction preserved; C-grade theory; target={process['from_state']}->{process['to_state']}"
                )
                copied["group"] = "ArI_ionization_FAC_calibrated_scenario"
            scenario_processes.append(copied)
        elif process["kind"] == "recombination" and process["rate_kind"] == "m6/s":
            # Inverse TBR paired to an Ar I 4s ionization branch: recompute from the new ionization rate.
            inverse_ion_id = f"ion:{process['to_state']}->{process['from_state']}"
            inverse_ion = ion_ids.get(inverse_ion_id)
            if inverse_ion is not None and inverse_ion["from_state"] in state_map:
                lower = inverse_ion["from_state"]
                final = inverse_ion["to_state"]
                e_lower = float(target_by_id[lower]["energy_eV"])
                e_final = float(target_by_id[final]["energy_eV"])
                threshold = _IONIZATION_ENERGY_EV - e_lower + e_final
                new_ion_values = None
                for p in scenario_processes:
                    if p["process_id"] == inverse_ion_id:
                        new_ion_values = np.asarray(p["values"], dtype=np.float64)
                        break
                if new_ion_values is None:
                    raise ValueError(f"missing replaced ionization process {inverse_ion_id}")
                tbr_values = np.asarray(
                    [
                        three_body_from_ionization(
                            float(k), float(te), ionization_energy_eV=threshold,
                            neutral_statistical_weight=int(target_by_id[lower]["degeneracy"]),
                            ion_statistical_weight=int(target_by_id[final]["degeneracy"]),
                        )
                        for k, te in zip(new_ion_values, TE_GRID, strict=True)
                    ],
                    dtype=np.float64,
                )
                copied["values"] = tuple(float(v) for v in tbr_values)
                copied["group"] = "ArI_TBR_FAC_calibrated_scenario"
                copied["source"] = "scenario_only detailed-balance inverse of FAC-calibrated Ar I 4s ionization branch"
                scenario_processes.append(copied)
            else:
                scenario_processes.append(copied)
        else:
            scenario_processes.append(copied)
    # Solve baseline vs scenario in the Ar I/Ar II working window.
    rows = []
    for label, variant in (("baseline", processes), ("FAC_calibrated_ArI_4s_ionization", scenario_processes)):
        for te in (1.0, 1.5, 2.0, 2.5):
            solved = _solve(state_ids, variant, te=te, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR)
            pops = solved["population_m3"]
            frac = _fractions(states, pops)
            metastable = sum(
                float(pops[i]) for i, state in enumerate(states) if state["target_state_id"] in ("ArI:T02", "ArI:T04")
            ) / REFERENCE_TOTAL_AR
            lines = _line_map(states, variant, pops)
            rows.append(
                {
                    "scenario": label,
                    "te_eV": te,
                    "fraction_ArI": frac["ArI"],
                    "fraction_ArII": frac["ArII"],
                    "fraction_ArIII": frac["ArIII"],
                    "ArI_metastable_fraction": metastable,
                    "relative_residual": solved["relative_residual"],
                    **{f"line_{key}": lines.get(key) for key in (*KEY_AR1_LINES, *KEY_AR2_LINES)},
                }
            )
    base_by_te = {r["te_eV"]: r for r in rows if r["scenario"] == "baseline"}
    for row in rows:
        base = base_by_te[row["te_eV"]]
        key_changes = []
        for key in (*KEY_AR1_LINES, *KEY_AR2_LINES):
            bv = base[f"line_{key}"]
            v = row[f"line_{key}"]
            if bv is not None and v is not None and bv > 0:
                key_changes.append(abs(v - bv) / bv)
        row["max_key_line_relative_change_vs_baseline"] = max(key_changes) if key_changes else 0.0
        row["fraction_ArII_relative_change_vs_baseline"] = abs(row["fraction_ArII"] - base["fraction_ArII"]) / max(abs(base["fraction_ArII"]), 1e-300)
        row["metastable_fraction_relative_change_vs_baseline"] = abs(row["ArI_metastable_fraction"] - base["ArI_metastable_fraction"]) / max(abs(base["ArI_metastable_fraction"]), 1e-300)
    write_csv(output_dir / "akd39_ar1_fac_ionization_scenario.csv", rows)
    ratio_summary = {
        sid: {
            "min_ratio_vs_baseline_1_4p5eV": min(float(r[f"ratio_FACcal_vs_baseline_{sid}"]) for r in rate_rows),
            "max_ratio_vs_baseline_1_4p5eV": max(float(r[f"ratio_FACcal_vs_baseline_{sid}"]) for r in rate_rows),
            "ratio_at_2eV": next(float(r[f"ratio_FACcal_vs_baseline_{sid}"]) for r in rate_rows if abs(float(r["te_eV"]) - REFERENCE_TE) < 1e-12),
        }
        for sid in ("ArI:T02", "ArI:T03", "ArI:T04", "ArI:T05")
    }
    return {
        "calibration": "FAC Ar I large raw total ionization shape scaled at each Te so FAC 3p6 ground equals ADF07 dere07 ground; ratio FAC excited/ground shape retained; absolute units unverified; scenario only",
        "rate_ratio_summary": ratio_summary,
        "scenario_rows": rows,
        "max_ArII_fraction_change": max(r["fraction_ArII_relative_change_vs_baseline"] for r in rows if r["scenario"].startswith("FAC")),
        "max_metastable_fraction_change": max(r["metastable_fraction_relative_change_vs_baseline"] for r in rows if r["scenario"].startswith("FAC")),
        "max_key_line_change": max(r["max_key_line_relative_change_vs_baseline"] for r in rows if r["scenario"].startswith("FAC")),
    }


def _layered_convergence_ar1_ar2(states, processes, baseline_line_map, output_dir: Path) -> dict[str, Any]:
    rows = []
    def evaluate(label: str, keep: set[str]) -> None:
        sub_states = [row for row in states if row["target_state_id"] in keep]
        sub_ids = tuple(row["target_state_id"] for row in sub_states)
        sub_processes = [p for p in processes if p["from_state"] in keep and p["to_state"] in keep]
        try:
            solved = _solve(sub_ids, sub_processes, te=REFERENCE_TE, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR)
            status = "converged"
        except Exception as error:
            rows.append(
                {
                    "layer": label,
                    "state_count": len(sub_ids),
                    "process_count": len(sub_processes),
                    "status": "rank_deficient",
                    "note": str(error),
                }
            )
            return
        pops = solved["population_m3"]
        line_map = _line_map(sub_states, sub_processes, pops)
        present_keys = [key for key in (*KEY_AR1_LINES, *KEY_AR2_LINES) if key in line_map]
        changes = [
            abs(line_map[key] - baseline_line_map[key]) / max(abs(baseline_line_map[key]), 1e-300)
            for key in present_keys
            if baseline_line_map.get(key, 0.0) > 0.0
        ]
        max_change_all_required = 1.0 if len(present_keys) < len((*KEY_AR1_LINES, *KEY_AR2_LINES)) else (max(changes) if changes else 0.0)
        frac = _fractions(sub_states, pops)
        rows.append(
            {
                "layer": label,
                "state_count": len(sub_ids),
                "process_count": len(sub_processes),
                "key_lines_present": len(present_keys),
                "key_lines_total": len((*KEY_AR1_LINES, *KEY_AR2_LINES)),
                "max_relative_change_present_key_lines": max(changes) if changes else None,
                "max_relative_change_all_required_lines": max_change_all_required,
                "fraction_ArI": frac["ArI"],
                "fraction_ArII": frac["ArII"],
                "fraction_ArIII": frac["ArIII"],
                "relative_residual": solved["relative_residual"],
                "status": status,
            }
        )
    all_ids = {row["target_state_id"] for row in states}
    ar3_ids = {row["target_state_id"] for row in states if row["species"] == "ArIII"}
    ar1_all = {row["target_state_id"] for row in states if row["species"] == "ArI"}
    ar2_all = {row["target_state_id"] for row in states if row["species"] == "ArII"}
    # Ar I layers: ground+4s only vs full Ar I (Ar II/III boundary kept full).
    ar1_core = {sid for sid in ar1_all if sid in ("ArI:T01", "ArI:T02", "ArI:T03", "ArI:T04", "ArI:T05")}
    evaluate("ArI_ground+4s_only", ar1_core | ar2_all | ar3_ids)
    evaluate("ArI_full_15", all_ids)
    # Ar II configuration layers (cumulative by minimum energy of config).
    ar2_rows = [row for row in states if row["species"] == "ArII"]
    config_min = {}
    for row in ar2_rows:
        conf = str(row["nist_conf"])
        config_min[conf] = min(config_min.get(conf, 1e9), float(row["energy_eV"]))
    ordered_configs = sorted(config_min, key=lambda conf: (config_min[conf], conf))
    cumulative = set()
    for idx_c, conf in enumerate(ordered_configs):
        cumulative |= {str(row["target_state_id"]) for row in ar2_rows if str(row["nist_conf"]) == conf}
        evaluate(f"ArII_config_layer_{idx_c + 1}_{conf}", ar1_all | cumulative | ar3_ids)
    row_keys = list(dict.fromkeys(key for row in rows for key in row))
    for row in rows:
        for key in row_keys:
            row.setdefault(key, None)
    write_csv(output_dir / "akd39_ar1_ar2_layered_convergence.csv", rows)
    return {
        "rows": rows,
        "ar1_full_parameter": "Ar I 15 states; Ar II 33 states; Ar III 5-state closed boundary",
        "note": "Ar I and Ar II config/energy layers evaluated at 2 eV fixed ne=1e17 m^-3, total Ar=1e18 m^-3; missing required lines count as failure; Ar III not expanded.",
    }




def _make_figures(recomb: dict[str, Any], ar1_fac: dict[str, Any], output_dir: Path) -> list[dict[str, Any]]:
    from scripts.atm08_13_common import configure_figure_style, save_figure
    configure_figure_style()
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(150.0 / 25.4, 2.9))
    fig.subplots_adjust(left=0.14, right=0.98, top=0.90, bottom=0.25, wspace=0.34)
    rows = recomb["rows"]
    for scenario, color, marker in (
        ("baseline_ATM01_RR_DR", "#1F4E79", "o"),
        ("ADF11_ACD_calibrated_RR_DR_scenario", "#B22222", "s"),
    ):
        sub = sorted([r for r in rows if r["scenario"] == scenario], key=lambda r: float(r["te_eV"]))
        te = [float(r["te_eV"]) for r in sub]
        axes[0].plot(te, [float(r["fraction_ArII"]) for r in sub], marker=marker, ms=3, color=color, label=f"{scenario.split('_')[0]} ArII")
        axes[0].plot(te, [float(r["fraction_ArI"]) for r in sub], marker=marker, ms=3, ls="--", color=color, label=f"{scenario.split('_')[0]} ArI")
    axes[0].set_xlabel("electron temperature (eV)")
    axes[0].set_ylabel("charge-state fraction")
    axes[0].set_title("(a) Ar I / Ar II balance vs RR-DR scenario")
    axes[0].legend(frameon=False, fontsize=6)
    for sid, color in (("ArI:T02", "#1F4E79"), ("ArI:T04", "#2E7D32"), ("ArI:T05", "#B22222")):
        rates = [r for r in _read_csv_for_figure(output_dir / "akd39_ar1_metastable_ionization_rates.csv")]
        te = [float(r["te_eV"]) for r in rates]
        ratios = [float(r[f"ratio_FACcal_vs_baseline_{sid}"]) for r in rates]
        axes[1].plot(te, ratios, "o-", ms=2.5, color=color, label=sid)
    axes[1].set_xlabel("electron temperature (eV)")
    axes[1].set_ylabel("FAC-calibrated / baseline rate")
    axes[1].set_title("(b) Ar I 4s ionization shape calibration")
    axes[1].legend(frameon=False, fontsize=6.5)
    return [save_figure(fig, output_dir / "figures", "fig_akd39_recomb_fac_convergence", "AKD-39 recombination scenario balance and FAC Ar I 4s ionization calibration")]


def _read_csv_for_figure(path: Path) -> list[dict[str, str]]:
    import csv
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    old_summary, old_root, line_rows, states, target_by_id, state_ids, processes, meta, ref = _load_model_context()
    population = ref["population_m3"]
    baseline_line_map = _line_map(states, processes, population)
    run_id, output_dir = new_run_dir("akd39", run_id)
    recomb = _recombination_budget(states, state_ids, processes, target_by_id, population, output_dir)
    ar1_fac = _ar1_fac_calibrated_ionization(states, state_ids, processes, target_by_id, population, output_dir)
    layers = _layered_convergence_ar1_ar2(states, processes, baseline_line_map, output_dir)
    figures = _make_figures(recomb, ar1_fac, output_dir)
    summary = {
        "milestone": "AKD-39 Ar I / Ar II focused convergence checks",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "scope": "Ar I neutral and Ar II singly charged convergence; Ar III only closed boundary; no Ar IV+ expansion",
        "baseline_run_id": old_summary["run_id"],
        "recombination_budget_and_scenarios": recomb,
        "ar1_metastable_FAC_calibrated_ionization": ar1_fac,
        "ar1_ar2_layered_convergence": layers,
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
        "recomb_ratio_explicit_to_ADF11": summary["recombination_budget_and_scenarios"]["budget"]["ratio_explicit_to_ADF11_ArII_to_ArI"],
        "ar1_fac_max_ArII_fraction_change": summary["ar1_metastable_FAC_calibrated_ionization"]["max_ArII_fraction_change"],
        "layer_rows": len(summary["ar1_ar2_layered_convergence"]["rows"]),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
