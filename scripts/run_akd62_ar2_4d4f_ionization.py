# ruff: noqa: E501
"""AKD-62: Ar II 4D/4F excited-state ionization mapping, FAC/ADF07 comparison, basis convergence and paired TBR scenarios."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import time
import shlex
import subprocess
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub import DataWorkbench, FacTaskConfig
from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels, parse_fac_rate_table
from arspectwin.atomic.data_hub.cross_section_rates import maxwellian_rate_from_cross_section
from arspectwin.kinetics.three_body_balance import three_body_from_ionization
from scripts.akd_common import ROOT, new_run_dir, sha256_file, write_csv, write_json
from scripts.run_akd19_23_cr_full_research import (
    REFERENCE_NE,
    REFERENCE_TOTAL_AR,
    TE_GRID,
    _rate_at,
    _solve,
)
from scripts.run_akd31_38_science_convergence import (
    KEY_AR1_LINES,
    KEY_AR2_LINES,
    _line_list_for_sensitivity,
    _load_model_context,
    _verified_adf07_selection,
)
from scripts.run_akd42_ar1_ar2_crosschecks import FAC_AR2_MAP

TRACKED_SUMMARY = ROOT / "docs/AKD_62_AR2_4D4F_IONIZATION_SUMMARY.json"
TEMPS = (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5)
FAC_RATE_PRINTED_TO_M3_S = 1.0e-16
FAC_PRINTED_AREA_TO_M2 = 1.0e-24
LARGE_CIR = ROOT / "outputs/adh01-08/fac/adh_gap_ar2_4d4f_ci_51886a3b07ca/adh_ar2_ci.cir"
AKD33_CIR = ROOT / "outputs/akd01-akd07/fac/akd33/ar2/ar2_ci/ar2_ci.cir"


def _loglog_eval(temps: np.ndarray, values: np.ndarray, te: float) -> float:
    t = np.asarray(temps, dtype=np.float64)
    v = np.asarray(values, dtype=np.float64)
    if te < float(t[0]) or te > float(t[-1]):
        raise ValueError("interpolation outside native temperature range")
    return float(np.exp(np.interp(math.log(te), np.log(t), np.log(v))))


def _fac_level_blocks(lev_path: Path) -> dict[int, int]:
    """Map FAC level index -> electron count from NELE headers in the .lev text."""
    result: dict[int, int] = {}
    nele: int | None = None
    for line in lev_path.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = line.strip()
        if stripped.startswith("NELE") and "=" in stripped:
            nele = int(stripped.split("=", 1)[1])
            continue
        parts = stripped.split()
        if nele is not None and len(parts) >= 7 and parts[0].isdigit() and parts[1] == "-1":
            result[int(parts[0])] = nele
    return result


def _parse_fac_ar2(cir_path: Path) -> dict[str, Any]:
    lev_path = cir_path.with_suffix(".lev")
    levels = parse_fac_levels(lev_path)
    blocks = parse_fac_rate_table(cir_path)
    ion_indices = {int(level["index"]) for level in levels if str(level["configuration"]).replace(".", "") == "3p4"}
    level_blocks = _fac_level_blocks(lev_path)
    by_lower: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for block in blocks:
        if int(block["upper_index"]) in ion_indices:
            by_lower[int(block["lower_index"])].append(block)
    totals: dict[int, dict[float, float]] = {}
    branches: dict[int, dict[float, dict[int, float]]] = {}
    thresholds: dict[int, list[float]] = {}
    for lower, items in by_lower.items():
        totals[lower] = defaultdict(float)
        branches[lower] = defaultdict(lambda: defaultdict(float))
        thresholds[lower] = sorted({float(item["threshold_eV"]) for item in items})
        for block in items:
            upper = int(block["upper_index"])
            for row in block["rows"]:
                temp = float(row[0])
                rate = float(row[2]) * FAC_RATE_PRINTED_TO_M3_S
                totals[lower][temp] += rate
                branches[lower][temp][upper] += rate
    return {
        "levels": {int(level["index"]): level for level in levels},
        "ion_indices": sorted(ion_indices),
        "level_blocks": level_blocks,
        "totals": {k: dict(v) for k, v in totals.items()},
        "branches": {k: {t: dict(b) for t, b in v.items()} for k, v in branches.items()},
        "thresholds": thresholds,
        "block_count": len(blocks),
        "lev_sha256": sha256_file(lev_path),
        "cir_sha256": sha256_file(cir_path),
    }


def _run_small_basis(workbench: DataWorkbench, output_dir: Path, run_id: str) -> dict[str, Any]:
    gap = workbench.gap_analysis()
    raw = gap["generated_fac_configs"]["adh_gap_ar2_4d4f_ci"]
    subset = ("g", "s", "p", "d", "ion")
    configs = {key: str(raw["configs"][key]) for key in subset}
    task = FacTaskConfig(
        task_id="akd62_ar2_4d4f_small",
        calc_type="excitation_ionization",
        species="ar2",
        configs=configs,
        lower_groups=("g", "s", "p", "d"),
        upper_groups=("ion",),
        temperatures_eV=TEMPS,
        output_prefix="akd62_ar2_small",
        mode="local_wsl",
        notes=(f"AKD-62 targeted small-basis Ar II 4D/4F convergence probe run_id={run_id}",),
    )
    result = workbench.backend.run(task, force=True, timeout_s=300)
    payload: dict[str, Any] = {"task": task.to_dict(), "result": result.to_dict()}
    if result.status != "completed":
        payload.update({"available": False, "reason": result.message})
        return payload
    work_dir = ROOT / result.work_directory
    cir = work_dir / f"{task.output_prefix}.cir"
    parsed = _parse_fac_ar2(cir)
    payload.update({"available": True, "work_directory": result.work_directory, "parsed": parsed})
    return payload



def _is_number(text: str) -> bool:
    try:
        float(text)
        return True
    except ValueError:
        return False


def _to_wsl(path: Path) -> str:
    completed = subprocess.run(["wsl", "-e", "wslpath", "-a", "-u", str(path)], capture_output=True, text=True, timeout=30, check=True)
    return completed.stdout.strip()


def _print_ci_table(prefix: Path, output_dir: Path, label: str) -> dict[str, Any]:
    ci_b = prefix.with_suffix(".ci.b")
    lev_b = prefix.with_suffix(".lev.b")
    out_path = output_dir / f"{label}_ci.txt"
    if not ci_b.is_file() or not lev_b.is_file():
        return {"available": False, "reason": "missing .ci.b/.lev.b"}
    script_path = output_dir / f"{label}_print_ci.py"
    script_path.write_text(
        "from pfac import fac\n"
        "fac.SetAtom('Ar')\n"
        f"fac.MemENTable({str(_to_wsl(lev_b))!r})\n"
        f"fac.PrintTable({str(_to_wsl(ci_b))!r}, {str(_to_wsl(out_path))!r}, 1)\n"
        "print('AKD62_FAC_PRINT_OK')\n",
        encoding="utf-8", newline="\n",
    )
    cmd = (
        "PYTHONPATH=$HOME/akd-fac/fac/build/lib.linux-x86_64-cpython-312 "
        f"timeout 120 $HOME/akd-fac/env/bin/python {shlex.quote(_to_wsl(script_path))}"
    )
    completed = subprocess.run(["wsl", "-e", "bash", "-lc", cmd], capture_output=True, text=True, timeout=150, check=False)
    (output_dir / f"{label}_print_ci.log").write_text(completed.stdout + completed.stderr, encoding="utf-8", newline="\n")
    return {
        "available": completed.returncode == 0 and out_path.is_file(),
        "returncode": completed.returncode,
        "printed_table_local": out_path.relative_to(ROOT).as_posix(),
    }


def _printed_grid_rates_ar2(path: Path, mapped_indices: set[int], ion_indices: set[int], te: float) -> dict[int, float]:
    transitions: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.split()
        if len(parts) == 6 and parts[0].isdigit() and parts[2].isdigit() and _is_number(parts[4]):
            current = {"lower": int(parts[0]), "upper": int(parts[2]), "threshold": float(parts[4]), "rows": []}
            transitions.append(current)
        elif current is not None and len(parts) == 3 and all(_is_number(item) for item in parts):
            current["rows"].append((float(parts[0]), float(parts[2])))
    rates: dict[int, float] = defaultdict(float)
    for tr in transitions:
        if tr["lower"] not in mapped_indices or tr["upper"] not in ion_indices or not tr["rows"]:
            continue
        thresh = float(tr["threshold"])
        energies = np.asarray([thresh + row[0] for row in tr["rows"]], dtype=np.float64)
        xs = np.asarray([row[1] * FAC_PRINTED_AREA_TO_M2 for row in tr["rows"]], dtype=np.float64)
        order = np.argsort(energies)
        cs = SimpleNamespace(energy_grid_eV=tuple(energies[order]), cross_section_m2=tuple(xs[order]))
        rates[tr["lower"]] += maxwellian_rate_from_cross_section(cs, te)
    return dict(rates)

def _interp_series(series: dict[float, float], te: float) -> float:
    temps = np.asarray(sorted(series), dtype=np.float64)
    values = np.asarray([series[t] for t in temps], dtype=np.float64)
    return _loglog_eval(temps, values, te)


def _eval_fac_total(parsed: dict[str, Any], fac_index: int, te: float) -> float:
    return _interp_series(parsed["totals"].get(fac_index, {}), te)


def _adf_curve_at(selection: int, te: float) -> tuple[float, float]:
    table = _verified_adf07_selection("szd97_ar_ar1.dat", selection)
    rate = _loglog_eval(table["temperatures_eV"], table["rates_m3_s"], te)
    return rate, float(table["threshold_eV"])


def _map_small(small: dict[str, Any], large: dict[str, Any]) -> dict[int, int]:
    """Map large FAC indices to small FAC indices by same config/2J/tail or nearest energy."""
    mapping: dict[int, int] = {}
    large_levels = large["levels"]
    small_levels = small["levels"]
    for target_large_index in FAC_AR2_MAP:
        ll = large_levels[target_large_index]
        candidates = [
            sl for sl in small_levels.values()
            if str(sl["configuration"]).replace(".", "") == str(ll["configuration"]).replace(".", "")
            and int(sl["two_j"]) == int(ll["two_j"])
            and str(sl.get("tail", "")) == str(ll.get("tail", ""))
        ]
        if not candidates:
            candidates = [
                sl for sl in small_levels.values()
                if str(sl["configuration"]).replace(".", "") == str(ll["configuration"]).replace(".", "")
                and int(sl["two_j"]) == int(ll["two_j"])
            ]
        if not candidates:
            continue
        best = min(candidates, key=lambda sl: abs(float(sl["energy_eV"]) - float(ll["energy_eV"])))
        mapping[target_large_index] = int(best["index"])
    return mapping


def _build_variant_processes(
    states, target_by_id, processes, target_state_ids: tuple[str, ...],
    fac_series: dict[str, list[float]], term_thresholds: dict[str, float], *, label: str,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    baseline_by_state: dict[str, list[dict[str, Any]]] = defaultdict(list)
    all_ionization = {p["process_id"]: p for p in processes if p["kind"] == "ionization"}
    tbr_by_ion = {}
    tbr_to_ion = {}
    for p in processes:
        if p["kind"] == "recombination" and p["rate_kind"] == "m6/s":
            # tbr:ArIII:Txx->ArII:Tyy corresponds to ion:ArII:Tyy->ArIII:Txx
            parts = p["process_id"].split("->")
            if len(parts) == 2:
                to_state = parts[0].split(":")[1] + ":" + parts[0].split(":")[2]
                from_state = parts[1]
                ion_pid = f"ion:{from_state}->{to_state}"
                if ion_pid in all_ionization:
                    tbr_by_ion[ion_pid] = p
                    tbr_to_ion[p["process_id"]] = ion_pid
    for p in processes:
        if p["kind"] == "ionization" and p["from_state"] in target_state_ids:
            baseline_by_state[p["from_state"]].append(p)
    # Branch fractions preserved from baseline ADF07-based state-resolved processes.
    branch_fraction: dict[str, np.ndarray] = {}
    for sid, plist in baseline_by_state.items():
        total = np.zeros(len(TE_GRID), dtype=np.float64)
        for p in plist:
            total += np.asarray(p["values"], dtype=np.float64)
        for p in plist:
            branch_fraction[p["process_id"]] = np.asarray(p["values"], dtype=np.float64) / np.maximum(total, 1e-300)
    new_ion_values: dict[str, np.ndarray] = {}
    for sid in target_state_ids:
        series = np.asarray(fac_series[sid], dtype=np.float64)
        for p in baseline_by_state.get(sid, []):
            new_ion_values[p["process_id"]] = branch_fraction[p["process_id"]] * series
    variant: list[dict[str, Any]] = []
    tbr_roundtrip_errors: list[float] = []
    for p in processes:
        copied = dict(p)
        if p["process_id"] in new_ion_values:
            copied["values"] = tuple(float(v) for v in new_ion_values[p["process_id"]])
            copied["group"] = f"ArII_ionization_{label}"
            copied["source"] = f"AKD-62 scenario {label}: replace Ar II 4D/4F ionization total for mapped states, preserving baseline ArIII branch fractions"
            variant.append(copied)
            continue
        if p["process_id"] in tbr_to_ion:
            ion_pid = tbr_to_ion[p["process_id"]]
            inverse_ion = all_ionization.get(ion_pid)
            if inverse_ion is not None and inverse_ion["process_id"] in new_ion_values:
                lower = inverse_ion["from_state"]
                final = inverse_ion["to_state"]
                threshold = term_thresholds[lower] + float(target_by_id[final]["energy_eV"])
                new_k = new_ion_values[inverse_ion["process_id"]]
                new_tbr = [
                    three_body_from_ionization(
                        float(k), float(te), ionization_energy_eV=threshold,
                        neutral_statistical_weight=int(target_by_id[lower]["degeneracy"]),
                        ion_statistical_weight=int(target_by_id[final]["degeneracy"]),
                    )
                    for k, te in zip(new_k, TE_GRID, strict=True)
                ]
                copied["values"] = tuple(float(v) for v in new_tbr)
                copied["group"] = f"ArII_TBR_{label}"
                copied["source"] = f"AKD-62 scenario {label}: detailed-balance inverse preserving original Ar II ionization threshold definition"
                # Diagnostic round-trip: rebuild TBR from the original baseline ADF07 branch and compare.
                base_k = np.asarray(inverse_ion["values"], dtype=np.float64)
                base_tbr = np.asarray(p["values"], dtype=np.float64)
                rebuilt_base = np.asarray([
                    three_body_from_ionization(
                        float(k), float(te), ionization_energy_eV=threshold,
                        neutral_statistical_weight=int(target_by_id[lower]["degeneracy"]),
                        ion_statistical_weight=int(target_by_id[final]["degeneracy"]),
                    )
                    for k, te in zip(base_k, TE_GRID, strict=True)
                ], dtype=np.float64)
                rel = np.abs(rebuilt_base - base_tbr) / np.maximum(np.abs(base_tbr), 1e-300)
                tbr_roundtrip_errors.append(float(np.max(rel)))
        variant.append(copied)
    return variant, {
        "process_count_changed_ionization": len(new_ion_values),
        "tbr_roundtrip_max_relative_error": max(tbr_roundtrip_errors) if tbr_roundtrip_errors else None,
        "tbr_roundtrip_checked_count": len(tbr_roundtrip_errors),
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd62", run_id)
    workbench = DataWorkbench(ROOT)
    large = _parse_fac_ar2(LARGE_CIR)
    akd33 = _parse_fac_ar2(AKD33_CIR) if AKD33_CIR.is_file() else None
    small_result = _run_small_basis(workbench, output_dir, run_id)
    _old_summary, _old_root, _line_rows, states, target_by_id, state_ids, processes, _meta, ref = _load_model_context()
    target_4d4f = tuple(sorted(target_by_id[sid]["target_state_id"] for sid in target_by_id if target_by_id[sid]["species"] == "ArII" and target_by_id[sid]["nist_conf"] == "3s2.3p4.(3P).3d" and target_by_id[sid]["nist_term"] in ("4D", "4F")))
    expected = {"ArII:T04", "ArII:T05", "ArII:T06", "ArII:T07", "ArII:T13", "ArII:T14", "ArII:T15", "ArII:T16"}
    if set(target_4d4f) != expected:
        raise ValueError(f"unexpected Ar II 4D/4F target state set: {target_4d4f}")
    mapping_rows = []
    for fac_index, target_id in sorted(FAC_AR2_MAP.items()):
        level = large["levels"][fac_index]
        target = target_by_id[target_id]
        mapping_rows.append({
            "target_state_id": target_id,
            "fac_index": fac_index,
            "fac_configuration": level["configuration"],
            "fac_two_j": int(level["two_j"]),
            "fac_energy_eV": float(level["energy_eV"]),
            "fac_electron_count": large["level_blocks"].get(fac_index),
            "fac_tail": level.get("tail", ""),
            "target_nist_conf": target["nist_conf"],
            "target_nist_term": target["nist_term"],
            "target_nist_j": target["nist_j"],
            "target_energy_eV": float(target["energy_eV"]),
            "energy_difference_fac_minus_nist_eV": float(level["energy_eV"]) - float(target["energy_eV"]),
            "status": "mapped_research_candidate",
        })
    write_csv(output_dir / "akd62_initial_state_mapping.csv", mapping_rows)
    # Threshold and final-state branch diagnostics
    ion_levels = []
    for idx in large["ion_indices"]:
        level = large["levels"][idx]
        ion_levels.append({
            "fac_index": idx,
            "configuration": level["configuration"],
            "two_j": int(level["two_j"]),
            "energy_eV": float(level["energy_eV"]),
            "electron_count": large["level_blocks"].get(idx),
            "tail": level.get("tail", ""),
        })
    thresholds = {target: large["thresholds"].get(idx, []) for idx, target in sorted(FAC_AR2_MAP.items())}
    branch_rows = []
    for fac_index, target in sorted(FAC_AR2_MAP.items()):
        for temp in (1.0, 2.0, 4.5):
            partial = large["branches"].get(fac_index, {}).get(temp, {})
            total = sum(partial.values())
            for upper, rate in sorted(partial.items()):
                branch_rows.append({
                    "target_state_id": target,
                    "fac_index": fac_index,
                    "te_eV": temp,
                    "final_fac_index": upper,
                    "final_two_j": int(large["levels"][upper]["two_j"]),
                    "final_energy_eV": float(large["levels"][upper]["energy_eV"]),
                    "partial_rate_m3_s": rate,
                    "branch_fraction": rate / max(total, 1e-300),
                })
    write_csv(output_dir / "akd62_final_branches.csv", branch_rows)
    # Baseline model ionization branch fractions for comparison
    baseline_branch_rows = []
    for sid in target_4d4f:
        related = [p for p in processes if p["kind"] == "ionization" and p["from_state"] == sid]
        total_values = sum(np.asarray(p["values"], dtype=np.float64) for p in related) if related else np.zeros(len(TE_GRID))
        idx2 = list(TE_GRID).index(2.0)
        total_2 = float(total_values[idx2])
        for p in related:
            baseline_branch_rows.append({
                "target_state_id": sid,
                "final_state_id": p["to_state"],
                "te_eV": 2.0,
                "baseline_rate_m3_s": float(p["values"][idx2]),
                "baseline_branch_fraction": float(p["values"][idx2]) / max(total_2, 1e-300),
                "process_group": p["group"],
            })
    write_csv(output_dir / "akd62_baseline_branches_at_2eV.csv", baseline_branch_rows)
    # FAC vs ADF07 4D/4F curves at TEMPS
    adf_ground = _verified_adf07_selection("szd97_ar_ar1.dat", 1)
    adf_4d = _verified_adf07_selection("szd97_ar_ar1.dat", 2)
    adf_4f = _verified_adf07_selection("szd97_ar_ar1.dat", 3)
    rate_rows = []
    for fac_index, target in sorted(FAC_AR2_MAP.items()):
        term_threshold = float(adf_4d["threshold_eV"] if target_by_id[target]["nist_term"] == "4D" else adf_4f["threshold_eV"])
        for temp in TEMPS:
            fac_raw = _eval_fac_total(large, fac_index, temp)
            fac_ground_raw = _eval_fac_total(large, 0, temp)
            adf_ground_rate = _loglog_eval(adf_ground["temperatures_eV"], adf_ground["rates_m3_s"], temp)
            adf_term_rate = _loglog_eval((adf_4d if target_by_id[target]["nist_term"] == "4D" else adf_4f)["temperatures_eV"], (adf_4d if target_by_id[target]["nist_term"] == "4D" else adf_4f)["rates_m3_s"], temp)
            calibration = adf_ground_rate / max(fac_ground_raw, 1e-300)
            calibrated = fac_raw * calibration
            rate_rows.append({
                "target_state_id": target,
                "nist_term": target_by_id[target]["nist_term"],
                "nist_j": target_by_id[target]["nist_j"],
                "fac_index": fac_index,
                "te_eV": temp,
                "fac_raw_rate_m3_s": fac_raw,
                "fac_ground_raw_rate_m3_s": fac_ground_raw,
                "adf07_ground_rate_m3_s": adf_ground_rate,
                "adf07_term_rate_m3_s": adf_term_rate,
                "fac_ground_calibration_factor": calibration,
                "fac_calibrated_rate_m3_s": calibrated,
                "ratio_fac_raw_to_adf07_term": fac_raw / max(adf_term_rate, 1e-300),
                "ratio_fac_calibrated_to_adf07_term": calibrated / max(adf_term_rate, 1e-300),
            })
    write_csv(output_dir / "akd62_fac_vs_adf07_rates.csv", rate_rows)
    # Basis convergence small vs large
    basis_rows = []
    small_parsed = small_result.get("parsed") if small_result.get("available") else None
    small_map: dict[int, int] = {}
    if small_parsed is not None:
        small_map = _map_small(small_parsed, large)
    for fac_index, target in sorted(FAC_AR2_MAP.items()):
        small_index = small_map.get(fac_index)
        for temp in TEMPS:
            large_rate = _eval_fac_total(large, fac_index, temp)
            small_rate = _eval_fac_total(small_parsed, small_index, temp) if (small_parsed is not None and small_index is not None) else None
            basis_rows.append({
                "target_state_id": target,
                "fac_large_index": fac_index,
                "fac_small_index": small_index,
                "te_eV": temp,
                "fac_large_rate_m3_s": large_rate,
                "fac_small_rate_m3_s": small_rate,
                "ratio_large_over_small": large_rate / max(small_rate, 1e-300) if small_rate else None,
            })
    if basis_rows:
        write_csv(output_dir / "akd62_basis_convergence.csv", basis_rows)
    ratios_basis_2 = [row["ratio_large_over_small"] for row in basis_rows if row["te_eV"] == 2.0 and row["ratio_large_over_small"] is not None]
    # Absolute unit verification: compare FAC .cir internal QK rates to independent integration of printed CI cross sections.
    printed_info = _print_ci_table(AKD33_CIR.with_suffix(""), output_dir, "akd33_ar2")
    unit_verification: dict[str, Any] = {"printed_info": printed_info}
    if printed_info.get("available") and akd33 is not None:
        printed_rates = _printed_grid_rates_ar2(output_dir / "akd33_ar2_ci.txt", set(FAC_AR2_MAP), set(akd33["ion_indices"]), 2.0)
        unit_rows = []
        ratios_unit = []
        for fac_index, target in sorted(FAC_AR2_MAP.items()):
            cir_rate = _eval_fac_total(akd33, fac_index, 2.0)
            pg_rate = float(printed_rates.get(fac_index, 0.0))
            ratio = pg_rate / max(cir_rate, 1e-300)
            ratios_unit.append(ratio)
            unit_rows.append({
                "target_state_id": target,
                "fac_index": fac_index,
                "cir_internal_rate_2eV_m3_s": cir_rate,
                "printed_cross_section_grid_rate_2eV_m3_s": pg_rate,
                "printed_grid_over_cir_internal": ratio,
            })
        unit_verification.update({
            "rows": unit_rows,
            "median_printed_grid_over_cir_internal_at_2eV": statistics.median(ratios_unit),
            "min_printed_grid_over_cir_internal_at_2eV": min(ratios_unit),
            "max_printed_grid_over_cir_internal_at_2eV": max(ratios_unit),
            "unit_evidence": "FAC CIMaxwell .cir rate column uses 10^-10 cm3/s convention (verified in AKD-61 by source formula and printed cross-section integration); independent Maxwell integration of PrintCITable column 3 (10^-20 cm2) is order-unity consistent.",
        })
    # Rebuild paired ionization/TBR scenarios using FAC raw and FAC-calibrated curves at TE_GRID
    fac_raw_series: dict[str, list[float]] = {}
    fac_cal_series: dict[str, list[float]] = {}
    for fac_index, target in FAC_AR2_MAP.items():
        raw_values = []
        cal_values = []
        selection = 2 if target_by_id[target]["nist_term"] == "4D" else 3
        adf_term = _verified_adf07_selection("szd97_ar_ar1.dat", selection)
        for te in TE_GRID:
            raw = _eval_fac_total(large, fac_index, float(te))
            fg = _eval_fac_total(large, 0, float(te))
            ag = _loglog_eval(adf_ground["temperatures_eV"], adf_ground["rates_m3_s"], float(te))
            raw_values.append(raw)
            cal_values.append(raw * ag / max(fg, 1e-300))
        fac_raw_series[target] = raw_values
        fac_cal_series[target] = cal_values
    term_thresholds = {
        sid: float(adf_4d["threshold_eV"] if target_by_id[sid]["nist_term"] == "4D" else adf_4f["threshold_eV"])
        for sid in target_4d4f
    }
    scenarios: dict[str, Any] = {}
    baseline_lines = {row["transition_id"]: float(row["line_radiance_W_m2_sr"]) for row in _line_list_for_sensitivity(states, processes, ref["population_m3"])}
    for label, series in (("FAC_4D4F_raw", fac_raw_series), ("FAC_4D4F_calibrated_to_ADF07_ground", fac_cal_series)):
        variant, tbr_info = _build_variant_processes(states, target_by_id, processes, target_4d4f, series, term_thresholds, label=label)
        solved = _solve(state_ids, variant, te=2.0, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR)
        pops = solved["population_m3"]
        fracs = {sp: float(sum(pops[i] for i, state in enumerate(states) if state["species"] == sp) / REFERENCE_TOTAL_AR) for sp in ("ArI", "ArII", "ArIII")}
        line_values = {row["transition_id"]: float(row["line_radiance_W_m2_sr"]) for row in _line_list_for_sensitivity(states, variant, pops)}
        key_changes = {key: abs(line_values[key] - baseline_lines[key]) / max(baseline_lines[key], 1e-300) for key in (*KEY_AR1_LINES, *KEY_AR2_LINES) if key in line_values and key in baseline_lines and baseline_lines[key] > 0.0}
        scenarios[label] = {
            "te_eV": 2.0,
            "fractions": fracs,
            "ArIII_fraction_relative_change_vs_baseline": fracs["ArIII"] / 0.041797144674358994 - 1.0,
            "max_key_line_relative_change_vs_baseline": max(key_changes.values()) if key_changes else None,
            "relative_residual": solved["relative_residual"],
            "tbr_pairing": tbr_info,
            "note": "scenario only; baseline 53-state dataset unchanged; ionization/TBR pair rebuilt using original thresholds and baseline branch fractions",
        }
    # Ranges / bounds
    ratios_2_raw = [row["ratio_fac_raw_to_adf07_term"] for row in rate_rows if row["te_eV"] == 2.0]
    ratios_2_cal = [row["ratio_fac_calibrated_to_adf07_term"] for row in rate_rows if row["te_eV"] == 2.0]
    thresholds_summary = {
        target: {
            "fac_thresholds_eV": thresholds[target],
            "adf07_threshold_eV": term_thresholds[target],
            "fac_minus_adf07_eV": [value - term_thresholds[target] for value in thresholds[target]],
        }
        for target in sorted(thresholds)
    }
    summary = {
        "milestone": "AKD-62 Ar II 4D/4F ionization mapping, units, ADF07 comparison, basis convergence and paired TBR scenarios",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "scope": "8 low 3d Ar II 4D/4F initial states (3s2 3p4(3P)3d); 4p 4D* states remain separate baseline/profile processes",
        "initial_states": {
            "target_state_ids": list(target_4d4f),
            "mapped_count": len(FAC_AR2_MAP),
            "all_target_mapped_uniquely": set(FAC_AR2_MAP.values()) == set(target_4d4f) and len(FAC_AR2_MAP) == 8,
            "mapping_rows_local_csv": (output_dir / "akd62_initial_state_mapping.csv").relative_to(ROOT).as_posix(),
            "electron_count_check": {
                "mapped_initial_electron_counts": sorted({large["level_blocks"].get(idx) for idx in FAC_AR2_MAP}),
                "final_ion_electron_counts": sorted({item["electron_count"] for item in ion_levels}),
                "initial_are_17": all(large["level_blocks"].get(idx) == 17 for idx in FAC_AR2_MAP),
                "final_are_16": all(item["electron_count"] == 16 for item in ion_levels),
            },
            "initial_electron_count": 17,
            "final_electron_count": 16,
        },
        "thresholds_eV": thresholds_summary,
        "final_branches": {
            "final_ion_levels": ion_levels,
            "final_level_count": len(ion_levels),
            "fac_branch_rows_local_csv": (output_dir / "akd62_final_branches.csv").relative_to(ROOT).as_posix(),
            "baseline_branch_rows_local_csv": (output_dir / "akd62_baseline_branches_at_2eV.csv").relative_to(ROOT).as_posix(),
            "note": "FAC partial rates summed over all 5 Ar III 3p4 final fine-structure levels; branch fractions compared with baseline model branches and preserved during scenario rebuild",
        },
        "fac_absolute_units": {
            "rate_conversion": "FAC .cir printed rate column * 1e-16 m3/s per 10^-10 cm3/s; cross-section printed column * 1e-24 m2 per 10^-20 cm2",
            "large_source": {"lev_sha256": large["lev_sha256"], "cir_sha256": large["cir_sha256"], "block_count": large["block_count"]},
            "akd33_large_source": {"lev_sha256": akd33["lev_sha256"], "cir_sha256": akd33["cir_sha256"], "block_count": akd33["block_count"]} if akd33 else None,
            "large_vs_akd33_max_relative_rate_difference_at_2eV": (
                max(
                    abs(_eval_fac_total(large, idx, 2.0) - _eval_fac_total(akd33, idx, 2.0)) / max(_eval_fac_total(large, idx, 2.0), 1e-300)
                    for idx in FAC_AR2_MAP
                ) if akd33 else None
            ),
            "large_matches_akd33_rates_within_1e-5": (
                all(
                    abs(_eval_fac_total(large, idx, 2.0) - _eval_fac_total(akd33, idx, 2.0)) <= 1e-5 * max(_eval_fac_total(large, idx, 2.0), 1e-300)
                    for idx in FAC_AR2_MAP
                ) if akd33 else None
            ),
            "cross_section_printed_grid_verification": unit_verification,
        },
        "fac_vs_adf07": {
            "rows_local_csv": (output_dir / "akd62_fac_vs_adf07_rates.csv").relative_to(ROOT).as_posix(),
            "ratio_fac_raw_over_adf07_term_at_2eV": {"min": min(ratios_2_raw), "max": max(ratios_2_raw), "median": statistics.median(ratios_2_raw)},
            "ratio_fac_calibrated_over_adf07_term_at_2eV": {"min": min(ratios_2_cal), "max": max(ratios_2_cal), "median": statistics.median(ratios_2_cal)},
            "fac_ground_raw_over_adf07_ground_at_2eV": _eval_fac_total(large, 0, 2.0) / max(_loglog_eval(adf_ground["temperatures_eV"], adf_ground["rates_m3_s"], 2.0), 1e-300),
            "raw_shape_ratio_normalized_to_2eV_min_max_1_4p5eV": [
                min(
                    row["ratio_fac_raw_to_adf07_term"] / max(next(r["ratio_fac_raw_to_adf07_term"] for r in rate_rows if r["target_state_id"] == target and r["te_eV"] == 2.0), 1e-300)
                    for target in sorted(FAC_AR2_MAP.values())
                    for row in rate_rows
                    if row["target_state_id"] == target
                ),
                max(
                    row["ratio_fac_raw_to_adf07_term"] / max(next(r["ratio_fac_raw_to_adf07_term"] for r in rate_rows if r["target_state_id"] == target and r["te_eV"] == 2.0), 1e-300)
                    for target in sorted(FAC_AR2_MAP.values())
                    for row in rate_rows
                    if row["target_state_id"] == target
                ),
            ],
            "note": "FAC raw and FAC-calibrated-to-ADF07-ground are retained as separate scenarios; disagreement is not averaged or hidden",
        },
        "basis_convergence": {
            "available": bool(small_parsed is not None),
            "small_basis_groups": ["g", "s", "p", "d", "ion"],
            "small_result_status": small_result.get("result", {}).get("status"),
            "small_work_directory": small_result.get("result", {}).get("work_directory"),
            "small_level_count": len(small_parsed["levels"]) if small_parsed else None,
            "large_level_count": len(large["levels"]),
            "small_to_large_index_map": small_map,
            "ratio_large_over_small_at_2eV": {
                "count": len(ratios_basis_2),
                "min": min(ratios_basis_2) if ratios_basis_2 else None,
                "max": max(ratios_basis_2) if ratios_basis_2 else None,
                "median": statistics.median(ratios_basis_2) if ratios_basis_2 else None,
            } if ratios_basis_2 else None,
            "rows_local_csv": (output_dir / "akd62_basis_convergence.csv").relative_to(ROOT).as_posix() if basis_rows else None,
            "note": "Targeted small basis includes g,s,p,d,ion and computes 4D/4F partial ionization rates; large adds 5s,5p,4d groups",
        },
        "paired_process_scenarios": scenarios,
        "source_bounds": {
            "fac_raw_over_adf07_2eV_range": [min(ratios_2_raw), max(ratios_2_raw)],
            "fac_calibrated_over_adf07_2eV_range": [min(ratios_2_cal), max(ratios_2_cal)],
            "retention": "Both raw FAC and calibrated FAC source scenarios and the ADF07 baseline are retained as bounds; no averaging into a single rate and no deletion of a source",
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
        "initial_states": summary["initial_states"],
        "thresholds": summary["thresholds_eV"],
        "fac_vs_adf07": summary["fac_vs_adf07"],
        "basis_convergence": summary["basis_convergence"],
        "paired_scenarios": summary["paired_process_scenarios"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
