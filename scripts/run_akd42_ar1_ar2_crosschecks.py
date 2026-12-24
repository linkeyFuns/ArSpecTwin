# ruff: noqa: E501
"""AKD-42: Ar II 4D/4F FAC ionization cross-check, classic Ar II line mapping, scenario robustness."""

from __future__ import annotations

import argparse
import csv
import json
import math
import time
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.spectra.coordinates import convert_wavelength_medium
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.run_akd19_23_cr_full_research import (
    REFERENCE_TE,
    TE_GRID,
)
from scripts.run_akd31_38_science_convergence import (
    KEY_AR1_LINES,
    KEY_AR2_LINES,
    _fac_total_ionization,
    _load_model_context,
    _verified_adf07_selection,
)

TRACKED_SUMMARY = ROOT / "docs/AKD_42_AR1_AR2_CROSSCHECKS_SUMMARY.json"
NIST_AR2_RAW = ROOT / "data/raw/nist_asd_ArII_vacuum_20261211.tsv"
# Explicit FAC level mapping for the low 3d 4D/4F terms; energy differences recorded, not used as a blanket identity rule.
FAC_AR2_MAP = {
    5: "ArII:T05",
    6: "ArII:T04",
    7: "ArII:T06",
    8: "ArII:T07",
    11: "ArII:T14",
    12: "ArII:T13",
    13: "ArII:T15",
    14: "ArII:T16",
}


def _fac_model_rate_at(processes, state_id: str, te: float) -> float:
    total = 0.0
    for process in processes:
        if process["kind"] == "ionization" and process["from_state"] == state_id:
            total += float(np.interp(te, TE_GRID, np.asarray(process["values"], dtype=np.float64)))
    return total


def _fac_ar2_crosscheck(processes, target_by_id, output_dir: Path) -> dict[str, Any]:
    fac_path = ROOT / "outputs/akd01-akd07/fac/akd33/ar2/ar2_ci/ar2_ci.cir"
    if not fac_path.is_file():
        raise FileNotFoundError(f"missing FAC Ar II output: {fac_path}")
    fac = _fac_total_ionization(fac_path)
    fac_temps = np.asarray(fac["temperatures_eV"], dtype=np.float64)
    adf_ground = _verified_adf07_selection("szd97_ar_ar1.dat", 1)
    ground_index = 0
    def fac_interp(index: int, te: float) -> float:
        rates = fac["totals"][index]
        return float(np.exp(np.interp(math.log(te), np.log(fac_temps), np.log(rates))))
    rate_rows = []
    summary_rows = []
    for fac_index, target_id in sorted(FAC_AR2_MAP.items()):
        if fac_index not in fac["totals"]:
            continue
        level = fac["levels"][fac_index]
        energy_diff = float(level["energy_eV"]) - float(target_by_id[target_id]["energy_eV"])
        shape_ratios = []
        for te in (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5):
            fac_ground_raw = fac_interp(ground_index, te)
            adf_ground_rate = float(np.exp(np.interp(math.log(te), np.log(adf_ground["temperatures_eV"]), np.log(adf_ground["rates_m3_s"]))))
            calibration = adf_ground_rate / fac_ground_raw
            fac_calibrated = fac_interp(fac_index, te) * calibration
            model_rate = _fac_model_rate_at(processes, target_id, te)
            ratio = fac_calibrated / max(model_rate, 1e-300)
            shape_ratios.append((te, fac_calibrated, model_rate, ratio))
            rate_rows.append({
                "target_state_id": target_id,
                "fac_index": fac_index,
                "fac_configuration": level["configuration"],
                "fac_two_j": int(level["two_j"]),
                "fac_energy_eV": float(level["energy_eV"]),
                "target_nist_configuration": target_by_id[target_id]["nist_conf"],
                "target_nist_term": target_by_id[target_id]["nist_term"],
                "target_nist_j": target_by_id[target_id]["nist_j"],
                "energy_difference_fac_minus_nist_eV": energy_diff,
                "te_eV": te,
                "fac_ground_raw": fac_ground_raw,
                "adf07_ar2_ground_m3_s": adf_ground_rate,
                "calibration_factor": calibration,
                "fac_calibrated_rate_m3_s": fac_calibrated,
                "model_rate_m3_s": model_rate,
                "ratio_fac_calibrated_to_model": ratio,
                "note": "FAC config+2J nearest-term cross-check for low 3d 4D/4F terms; not an approved identity mapping",
            })
        ref_ratio = next(item[3] for item in shape_ratios if item[0] == REFERENCE_TE)
        normalized = [item[3] / ref_ratio for item in shape_ratios if ref_ratio > 0]
        summary_rows.append({
            "target_state_id": target_id,
            "fac_index": fac_index,
            "energy_difference_fac_minus_nist_eV": energy_diff,
            "ratio_fac_calibrated_to_model_at_2eV": ref_ratio,
            "normalized_shape_ratio_min_1_4p5eV": min(normalized),
            "normalized_shape_ratio_max_1_4p5eV": max(normalized),
        })
    keys = list(dict.fromkeys(key for row in rate_rows for key in row))
    for row in rate_rows:
        for key in keys:
            row.setdefault(key, None)
    write_csv(output_dir / "akd42_fac_ar2_4d4f_rates.csv", rate_rows)
    write_csv(output_dir / "akd42_fac_ar2_4d4f_summary.csv", summary_rows)
    ratios_2ev = [row["ratio_fac_calibrated_to_model_at_2eV"] for row in summary_rows]
    return {
        "rows": rate_rows,
        "summary": summary_rows,
        "mapped_states": len(summary_rows),
        "ratio_at_2eV_min": min(ratios_2ev) if ratios_2ev else None,
        "ratio_at_2eV_max": max(ratios_2ev) if ratios_2ev else None,
        "median_ratio_at_2eV": float(np.median(ratios_2ev)) if ratios_2ev else None,
        "note": "FAC large basis recalibrated to ADF07 szd97 ground rate at each Te; only low 3d 4D/4F terms mapped by config+2J with explicit energy differences; shape comparison, not production identity.",
    }


def _classic_line_mapping(target_by_id, output_dir: Path) -> dict[str, Any]:
    # Parse NIST ArII vacuum TSV for lines near series limits.
    rows = []
    with NIST_AR2_RAW.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        for row in reader:
            text = (row.get("obs_wl_vac(nm)") or "").strip()
            if not text:
                continue
            try:
                wl = float(text)
            except ValueError:
                continue
            if 475.0 <= wl <= 492.0:
                rows.append(row)
    target_lines = []
    with (ROOT / "outputs/akd01-akd07/runs/akd17-a17b2c3d4e5f/akd17_nist_selected_transition_identities.csv").open(encoding="utf-8", newline="") as stream:
        selected = list(csv.DictReader(stream))
    # Classic vacuum counterparts for air wavelengths 480.60 and 487.99 nm.
    for air_nm in (480.60, 487.99):
        vac_m = convert_wavelength_medium(np.asarray([air_nm * 1e-9]), source="air", target="vacuum")[0]
        vacuum_nm = float(vac_m * 1e9)
        nearest = min(rows, key=lambda row: abs(float(row["obs_wl_vac(nm)"]) - vacuum_nm), default=None)
        if nearest is None:
            continue
        nist_vac = float(nearest["obs_wl_vac(nm)"])
        nist_air = float(convert_wavelength_medium(np.asarray([nist_vac * 1e-9]), source="vacuum", target="air")[0] * 1e9)
        lower_conf = str(nearest["conf_i"]).strip()
        lower_term = str(nearest["term_i"]).strip()
        lower_j = str(nearest["J_i"]).strip()
        upper_conf = str(nearest["conf_k"]).strip()
        upper_term = str(nearest["term_k"]).strip()
        upper_j = str(nearest["J_k"]).strip()
        matched_target = next(
            (
                row for row in selected
                if abs(float(row["observed_or_ritz_wavelength_vacuum_nm"]) - nist_vac) < 0.01
            ),
            None,
        )
        upper_in_targets = [
            sid for sid, state in target_by_id.items()
            if state["species"] == "ArII"
            and state["nist_conf"] == upper_conf and state["nist_term"] == upper_term and state["nist_j"] == upper_j
        ]
        lower_in_targets = [
            sid for sid, state in target_by_id.items()
            if state["species"] == "ArII"
            and state["nist_conf"] == lower_conf and state["nist_term"] == lower_term and state["nist_j"] == lower_j
        ]
        target_lines.append({
            "classic_air_nm": air_nm,
            "vacuum_from_air_medium_conversion_nm": vacuum_nm,
            "nist_obs_vacuum_nm": nist_vac,
            "nist_obs_air_nm": nist_air,
            "abs_air_difference_nm": abs(nist_air - air_nm),
            "nist_aki_s-1": str(nearest["Aki(s^-1)"]).strip(),
            "lower_config": lower_conf,
            "lower_term": lower_term,
            "lower_j": lower_j,
            "upper_config": upper_conf,
            "upper_term": upper_term,
            "upper_j": upper_j,
            "lower_target_match": lower_in_targets,
            "upper_target_match": upper_in_targets,
            "selected_target_transition_match": matched_target["canonical_transition_id"] if matched_target else None,
            "selected_target_wavelength_vacuum_nm": matched_target["observed_or_ritz_wavelength_vacuum_nm"] if matched_target else None,
            "target_state_complete": bool(lower_in_targets and upper_in_targets),
            "conclusion": (
                "classic air line corresponds to selected target transition"
                if matched_target and lower_in_targets and upper_in_targets
                else "upper or lower state missing from current Ar II target set; do not fabricate rate/level"
            ),
        })
    # 488.123 line specifically: find upper/lower target status.
    write_csv(output_dir / "akd42_ar2_classic_line_mapping.csv", target_lines)
    # Check model line list for 480.74/488.12.
    model_line_480 = next(
        (
            row for row in selected
            if abs(float(row["observed_or_ritz_wavelength_vacuum_nm"]) - 480.73635) < 0.01
        ),
        None,
    )
    return {
        "rows": target_lines,
        "480p60_air_match": next((row for row in target_lines if row["classic_air_nm"] == 480.60), None),
        "487p99_air_match": next((row for row in target_lines if row["classic_air_nm"] == 487.99), None),
        "480p74_model_selected": model_line_480["canonical_transition_id"] if model_line_480 else None,
        "note": "Classic 480.60/487.99 nm are air wavelengths; NIST TSV is vacuum; converted using repository standard-air dispersion. No missing line rates fabricated.",
    }


def _scenario_robustness(output_dir: Path) -> dict[str, Any]:
    paths = {
        "AKD39": ROOT / "docs/AKD_39_AR1_AR2_CONVERGENCE_SUMMARY.json",
        "AKD40": ROOT / "docs/AKD_40_RECOMBINATION_CLOSURE_SUMMARY.json",
        "AKD41": ROOT / "docs/AKD_41_RR_DR_DECOMPOSITION_SUMMARY.json",
    }
    summaries = {}
    for key, path in paths.items():
        if not path.is_file():
            continue
        summaries[key] = json.loads(path.read_text(encoding="utf-8"))
    scenarios = []
    if "AKD39" in summaries:
        s39 = summaries["AKD39"]
        for row in s39["recombination_budget_and_scenarios"]["rows"]:
            if abs(float(row["te_eV"]) - REFERENCE_TE) < 1e-12:
                scenarios.append({
                    "scenario": "AKD39_" + row["scenario"],
                    "te_eV": row["te_eV"],
                    "fraction_ArI": row["fraction_ArI"],
                    "fraction_ArII": row["fraction_ArII"],
                    "fraction_ArIII": row["fraction_ArIII"],
                    **{f"line_{k}": row.get(f"line_{k}") for k in (*KEY_AR1_LINES, *KEY_AR2_LINES)},
                })
        for row in s39["ar1_metastable_FAC_calibrated_ionization"]["scenario_rows"]:
            if abs(float(row["te_eV"]) - REFERENCE_TE) < 1e-12 and "FAC" in row["scenario"]:
                scenarios.append({
                    "scenario": "AKD39_FAC_ArI_4s_ionization",
                    "te_eV": row["te_eV"],
                    "fraction_ArI": row["fraction_ArI"],
                    "fraction_ArII": row["fraction_ArII"],
                    "fraction_ArIII": row["fraction_ArIII"],
                    **{f"line_{k}": row.get(f"line_{k}") for k in (*KEY_AR1_LINES, *KEY_AR2_LINES)},
                })
    if "AKD40" in summaries:
        s40 = summaries["AKD40"]
        row = next(row for row in s40["te_dependent_adf11_calibrated"]["rows"] if abs(float(row["te_eV"]) - REFERENCE_TE) < 1e-12)
        scenarios.append({
            "scenario": "AKD40_ADF11_Te_calibrated_total",
            "te_eV": row["te_eV"],
            "fraction_ArI": row["fraction_ArI"],
            "fraction_ArII": row["fraction_ArII"],
            "fraction_ArIII": row["fraction_ArIII"],
            **{f"line_{k}": row.get(f"line_{k}") for k in (*KEY_AR1_LINES, *KEY_AR2_LINES)},
        })
    if "AKD41" in summaries:
        s41 = summaries["AKD41"]
        for row in s41["scenario_rows"]:
            if abs(float(row["te_eV"]) - REFERENCE_TE) < 1e-12:
                scenarios.append({
                    "scenario": "AKD41_" + row["scenario"],
                    "te_eV": row["te_eV"],
                    "fraction_ArI": row["fraction_ArI"],
                    "fraction_ArII": row["fraction_ArII"],
                    "fraction_ArIII": row["fraction_ArIII"],
                    **{f"line_{k}": row.get(f"line_{k}") for k in (*KEY_AR1_LINES, *KEY_AR2_LINES)},
                })
    quantities = ["fraction_ArI", "fraction_ArII", "fraction_ArIII"]
    ratios = {
        "ArII_ratio_480p74_over_434p93": ("line_rad:ArII:T24->ArII:T08", "line_rad:ArII:T27->ArII:T08"),
        "ArI_ratio_811p75_over_750p59": ("line_rad:ArI:T07->ArI:T02", "line_rad:ArI:T15->ArI:T05"),
    }
    for name, (num, den) in ratios.items():
        for row in scenarios:
            n = row.get(num)
            d = row.get(den)
            row[name] = (n / d) if n is not None and d is not None and d > 0 else None
        quantities.append(name)
    write_csv(output_dir / "akd42_scenario_robustness_matrix.csv", scenarios)
    robustness_rows = []
    for quantity in quantities:
        vals = [float(row[quantity]) for row in scenarios if row.get(quantity) is not None]
        if not vals:
            continue
        base = vals[0]
        robustness_rows.append({
            "quantity": quantity,
            "min": min(vals),
            "max": max(vals),
            "max_over_min": (max(vals) / min(vals)) if min(vals) > 0 else None,
            "baseline_first_scenario": base,
            "max_relative_deviation_from_baseline": max(abs(v - base) / max(abs(base), 1e-300) for v in vals),
        })
    write_csv(output_dir / "akd42_scenario_robustness_summary.csv", robustness_rows)
    return {
        "scenario_count": len(scenarios),
        "rows": scenarios,
        "robustness_rows": robustness_rows,
        "note": "Cross-scenario spread at 2 eV over AKD39/40/41 atomic-rate scenarios; not a probability distribution.",
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    old_summary, old_root, line_rows, states, target_by_id, state_ids, processes, meta, ref = _load_model_context()
    run_id, output_dir = new_run_dir("akd42", run_id)
    fac_cross = _fac_ar2_crosscheck(processes, target_by_id, output_dir)
    line_map = _classic_line_mapping(target_by_id, output_dir)
    robustness = _scenario_robustness(output_dir)
    summary = {
        "milestone": "AKD-42 Ar II 4D/4F FAC cross-check, classic Ar II line mapping, scenario robustness",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "scope": "Ar I neutral and Ar II singly charged; Ar III only closed boundary; no high-charge expansion",
        "baseline_run_id": old_summary["run_id"],
        "fac_ar2_4d4f_crosscheck": fac_cross,
        "ar2_classic_line_mapping": line_map,
        "scenario_robustness": robustness,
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
        "fac_mapped_states": summary["fac_ar2_4d4f_crosscheck"]["mapped_states"],
        "fac_ratio_2eV_median": summary["fac_ar2_4d4f_crosscheck"]["median_ratio_at_2eV"],
        "480p60": summary["ar2_classic_line_mapping"]["480p60_air_match"],
        "487p99": summary["ar2_classic_line_mapping"]["487p99_air_match"],
        "scenario_count": summary["scenario_robustness"]["scenario_count"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
