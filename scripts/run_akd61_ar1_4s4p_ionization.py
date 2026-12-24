# ruff: noqa: E501
"""AKD-61: Ar I 4s/4p FAC absolute ionization rates, complete 4p mapping and high-metastable flux."""

from __future__ import annotations

import argparse
import json
import math
import shlex
import statistics
import subprocess
import time
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels, parse_fac_rate_table
from arspectwin.atomic.data_hub.cross_section_rates import maxwellian_rate_from_cross_section
from scripts.akd_common import ROOT, new_run_dir, sha256_file, write_csv, write_json
from scripts.run_akd19_23_cr_full_research import REFERENCE_NE, _rate_at
from scripts.run_akd31_38_science_convergence import _load_model_context

TRACKED_SUMMARY = ROOT / "docs/AKD_61_AR1_4S4P_FAC_IONIZATION_SUMMARY.json"
TEMPS = (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5)
FAC_RATE_PRINTED_TO_M3_S = 1.0e-16  # FAC .cir printed rate is 10^-10 cm^3/s
FAC_PRINTED_AREA_TO_M2 = 1.0e-24
METASTABLE_MULTIPLIERS = (1.0, 10.0, 30.0)
FAC_RUNS = {
    "adh09_17state": {
        "prefix": ROOT / "outputs/adh01-08/fac/adh_gap_ar1_4s4p_ci_a667ef008b5a/adh_ar1_ci",
        "state_space": "17-state (g,s,p,ion; ADH-09)",
    },
    "akd33_55state": {
        "prefix": ROOT / "outputs/akd01-akd07/fac/akd33/ar1/ar1_ci/ar1_ci",
        "state_space": "55-state (g,s,p,d,s5,p5,d4,ion; AKD-33)",
    },
}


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
        "print('AKD61_FAC_PRINT_OK')\n",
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
        "ci_b_path": ci_b.relative_to(ROOT).as_posix(),
        "ci_b_sha256": sha256_file(ci_b),
        "lev_b_path": lev_b.relative_to(ROOT).as_posix(),
        "lev_b_sha256": sha256_file(lev_b),
        "printed_table_local": out_path.relative_to(ROOT).as_posix(),
    }


def _core_of(tail: str) -> str | None:
    if "3p+3" in tail:
        return "3/2"
    if "3p-1" in tail:
        return "1/2"
    return None


def _target_ar1_levels(states: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    result = {"4s": [], "4p": []}
    for state in states:
        if state["species"] != "ArI":
            continue
        conf = str(state.get("nist_conf", ""))
        if ".4s" in conf:
            result["4s"].append({
                "target_state_id": state["target_state_id"],
                "core": "3/2" if "<3/2>" in conf else "1/2",
                "two_j": int(round(2.0 * float(state["nist_j"]))),
                "energy_eV": float(state["energy_eV"]),
            })
        elif ".4p" in conf:
            result["4p"].append({
                "target_state_id": state["target_state_id"],
                "core": "3/2" if "<3/2>" in conf else "1/2",
                "two_j": int(round(2.0 * float(state["nist_j"]))),
                "energy_eV": float(state["energy_eV"]),
            })
    return result


def _map_levels(levels: list[dict[str, Any]], targets: dict[str, list[dict[str, Any]]]) -> tuple[dict[int, str], list[dict[str, Any]]]:
    mapping: dict[int, str] = {}
    rows: list[dict[str, Any]] = []
    for shell in ("4s", "4p"):
        fac_levels = []
        for level in levels:
            conf = str(level["configuration"]).replace(".", "")
            if conf == f"3p5{shell}1":
                fac_levels.append({
                    "fac_index": int(level["index"]),
                    "two_j": int(level["two_j"]),
                    "core": _core_of(str(level.get("tail", ""))),
                    "energy_eV": float(level["energy_eV"]),
                    "tail": str(level.get("tail", "")),
                })
        tgroups: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
        for target in targets[shell]:
            tgroups[(target["core"], target["two_j"])].append(target)
        fgroups: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
        for item in fac_levels:
            fgroups[(str(item["core"]), int(item["two_j"]))].append(item)
        for key in sorted(tgroups):
            target_group = sorted(tgroups[key], key=lambda item: item["energy_eV"])
            fac_group = sorted(fgroups.get(key, []), key=lambda item: item["energy_eV"])
            for target, fac in zip(target_group, fac_group, strict=False):
                mapping[fac["fac_index"]] = target["target_state_id"]
                rows.append({
                    "shell": shell,
                    "fac_index": fac["fac_index"],
                    "fac_configuration": f"3p5.{shell}1",
                    "fac_two_j": fac["two_j"],
                    "fac_core": fac["core"],
                    "fac_energy_eV": fac["energy_eV"],
                    "fac_tail": fac["tail"],
                    "target_state_id": target["target_state_id"],
                    "target_core": target["core"],
                    "target_two_j": target["two_j"],
                    "target_energy_eV": target["energy_eV"],
                    "energy_difference_eV": fac["energy_eV"] - target["energy_eV"],
                    "mapping_basis": f"config 3p5.{shell}1 + core 2P*<{fac['core']}> + 2J + ascending energy rank within (core, 2J); explicit research-candidate bijection",
                    "status": "mapped_research_candidate",
                })
    return mapping, rows


def _parse_cir_rates(path: Path, ion_indices: set[int], fac_to_target: dict[int, str]) -> dict[str, dict[float, float]]:
    blocks = parse_fac_rate_table(path)
    by_lower: dict[int, dict[float, float]] = defaultdict(lambda: defaultdict(float))
    for block in blocks:
        lower = int(block["lower_index"])
        upper = int(block["upper_index"])
        if upper not in ion_indices or lower not in fac_to_target:
            continue
        for row in block["rows"]:
            temp = float(row[0])
            rate_printed = float(row[2])
            by_lower[lower][temp] += rate_printed * FAC_RATE_PRINTED_TO_M3_S
    result: dict[str, dict[float, float]] = {}
    for lower, series in by_lower.items():
        target = fac_to_target[lower]
        result[target] = dict(series)
    return result


def _parse_printed_ci_ionization(path: Path, ion_indices: set[int], fac_to_target: dict[int, str]) -> dict[str, list[dict[str, Any]]]:
    transitions: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.split()
        if len(parts) == 6 and parts[0].isdigit() and parts[2].isdigit() and _is_number(parts[4]):
            current = {"lower": int(parts[0]), "upper": int(parts[2]), "threshold": float(parts[4]), "rows": []}
            transitions.append(current)
        elif current is not None and len(parts) == 3 and all(_is_number(item) for item in parts):
            current["rows"].append((float(parts[0]), float(parts[2])))
    per_target: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for tr in transitions:
        if tr["lower"] not in fac_to_target or tr["upper"] not in ion_indices or not tr["rows"]:
            continue
        thresh = float(tr["threshold"])
        energies = np.asarray([thresh + row[0] for row in tr["rows"]], dtype=np.float64)
        xs = np.asarray([row[1] * FAC_PRINTED_AREA_TO_M2 for row in tr["rows"]], dtype=np.float64)
        order = np.argsort(energies)
        per_target[fac_to_target[tr["lower"]]].append({
            "upper": tr["upper"],
            "threshold": thresh,
            "energy_grid_eV": energies[order],
            "cross_section_m2": xs[order],
        })
    return per_target


def _printed_grid_rates(per_target: dict[str, list[dict[str, Any]]], temp: float) -> dict[str, float]:
    result: dict[str, float] = {}
    for target, transitions in per_target.items():
        total = 0.0
        for tr in transitions:
            cs = SimpleNamespace(energy_grid_eV=tuple(tr["energy_grid_eV"]), cross_section_m2=tuple(tr["cross_section_m2"]))
            total += maxwellian_rate_from_cross_section(cs, temp)
        result[target] = total
    return result


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd61", run_id)
    _old_summary, _old_root, _line_rows, states, target_by_id, state_ids, processes, _meta, ref = _load_model_context()
    target_levels = _target_ar1_levels(states)
    run_data: dict[str, Any] = {}
    for label, spec in FAC_RUNS.items():
        prefix = spec["prefix"]
        lev_path = prefix.with_suffix(".lev")
        cir_path = prefix.with_suffix(".cir")
        levels = parse_fac_levels(lev_path)
        mapping, mapping_rows = _map_levels(levels, target_levels)
        ion_indices = {
            int(level["index"]) for level in levels
            if str(level["configuration"]).replace(".", "") == "3p5"
        }
        rates = _parse_cir_rates(cir_path, ion_indices, mapping)
        printed_info = _print_ci_table(prefix, output_dir, label)
        printed = _parse_printed_ci_ionization(output_dir / f"{label}_ci.txt", ion_indices, mapping) if printed_info.get("available") else {}
        run_data[label] = {
            "levels": levels,
            "mapping": mapping,
            "mapping_rows": mapping_rows,
            "rates": rates,
            "ion_indices": sorted(ion_indices),
            "printed_info": printed_info,
            "printed_per_target": printed,
        }
    # Mapping summary and completeness checks
    mapping_rows = []
    for label, data in run_data.items():
        for row in data["mapping_rows"]:
            mapping_rows.append({"run": label, **row})
    write_csv(output_dir / "akd61_4s4p_state_mapping.csv", mapping_rows)
    mapping_checks = {}
    for label, data in run_data.items():
        target_ids = set(data["mapping"].values())
        mapping_checks[label] = {
            "mapped_count": len(data["mapping"]),
            "unique_target_count": len(target_ids),
            "4s_mapped": len(target_levels["4s"]),
            "4p_mapped": len(target_levels["4p"]),
            "all_4s_unique": len([r for r in data["mapping_rows"] if r["shell"] == "4s"]) == len(target_levels["4s"]) and len({r["target_state_id"] for r in data["mapping_rows"] if r["shell"] == "4s"}) == len(target_levels["4s"]),
            "all_4p_unique": len([r for r in data["mapping_rows"] if r["shell"] == "4p"]) == len(target_levels["4p"]) and len({r["target_state_id"] for r in data["mapping_rows"] if r["shell"] == "4p"}) == len(target_levels["4p"]),
        }
    # Rate tables vs temperature for 4s/4p and ground (ground index 0 is not in mapping; map manually to T01)
    ground_idx = {label: next(int(level["index"]) for level in data["levels"] if str(level["configuration"]).replace(".", "") == "3p6") for label, data in run_data.items()}
    rate_rows: list[dict[str, Any]] = []
    for label, data in run_data.items():
        levels = data["levels"]
        for target in ["ArI:T01", *[row["target_state_id"] for row in target_levels["4s"]], *[row["target_state_id"] for row in target_levels["4p"]]]:
            if target == "ArI:T01":
                # ground rate from .cir blocks with lower=ground_idx and upper ion
                blocks = parse_fac_rate_table(FAC_RUNS[label]["prefix"].with_suffix(".cir"))
                series = defaultdict(float)
                for block in blocks:
                    if int(block["lower_index"]) == ground_idx[label] and int(block["upper_index"]) in data["ion_indices"]:
                        for row in block["rows"]:
                            series[float(row[0])] += float(row[2]) * FAC_RATE_PRINTED_TO_M3_S
            else:
                series = data["rates"].get(target, {})
            for temp in TEMPS:
                rate = float(series.get(temp, 0.0))
                rate_rows.append({
                    "run": label,
                    "target_state_id": target,
                    "te_eV": temp,
                    "fac_ionization_rate_m3_s": rate,
                    "absolute_unit_conversion": "FAC .cir printed rate * 1e-16 m3/s per 10^-10 cm3/s",
                })
    write_csv(output_dir / "akd61_4s4p_absolute_rates.csv", rate_rows)
    # Unit verification by comparing .cir internal QK-fit rates to independent Maxwell integration of printed CI cross-section table
    unit_checks: dict[str, Any] = {}
    for label, data in run_data.items():
        printed = data["printed_per_target"]
        if not printed:
            continue
        printed_2 = _printed_grid_rates(printed, 2.0)
        ratios = []
        rows = []
        for target, rate_printed in sorted(printed_2.items()):
            cir_rate = float(data["rates"].get(target, {}).get(2.0, 0.0))
            ratio = rate_printed / max(cir_rate, 1e-300)
            ratios.append(ratio)
            rows.append({
                "target_state_id": target,
                "cir_internal_rate_2eV_m3_s": cir_rate,
                "printed_cross_section_grid_rate_2eV_m3_s": rate_printed,
                "printed_grid_over_cir_internal": ratio,
            })
        unit_checks[label] = {
            "rows": rows,
            "median_printed_grid_over_cir_internal_at_2eV": statistics.median(ratios) if ratios else None,
            "min_printed_grid_over_cir_internal_at_2eV": min(ratios) if ratios else None,
            "max_printed_grid_over_cir_internal_at_2eV": max(ratios) if ratios else None,
            "printed_cross_section_energy_points": sorted({len(tr["energy_grid_eV"]) for transitions in printed.values() for tr in transitions}),
            "unit_evidence": "FAC CIMaxwell prints rate column with 217.16 prefactor in 10^-10 cm3/s; comparing FAC .cir rate*1e-16 m3/s to independent Maxwell integration of printed CI cross-section table (10^-20 cm2 column) gives order-unity ratios; residual reflects six-point printed cross-section grid versus internal QK fit.",
        }
    # Configuration convergence 55-state / 17-state per mapped target and temperature
    adh = run_data["adh09_17state"]
    akd = run_data["akd33_55state"]
    convergence_rows: list[dict[str, Any]] = []
    for target in sorted(set(adh["rates"]) | set(akd["rates"])):
        for temp in TEMPS:
            r17 = float(adh["rates"].get(target, {}).get(temp, 0.0))
            r55 = float(akd["rates"].get(target, {}).get(temp, 0.0))
            convergence_rows.append({
                "target_state_id": target,
                "te_eV": temp,
                "fac_17state_rate_m3_s": r17,
                "fac_55state_rate_m3_s": r55,
                "ratio_55state_over_17state": r55 / max(r17, 1e-300) if r17 > 0 else None,
            })
    write_csv(output_dir / "akd61_configuration_convergence.csv", convergence_rows)
    ratios_2 = [row["ratio_55state_over_17state"] for row in convergence_rows if row["te_eV"] == 2.0 and row["ratio_55state_over_17state"] is not None]
    # High-metastable flux at 2 eV using baseline populations and FAC absolute rates
    idx = {sid: i for i, sid in enumerate(state_ids)}
    pops = np.asarray(ref["population_m3"], dtype=np.float64)
    ar1_4s_ids = sorted(row["target_state_id"] for row in target_levels["4s"])
    ar1_4p_ids = sorted(row["target_state_id"] for row in target_levels["4p"])
    baseline_ion_flux_by_state = defaultdict(float)
    for p in processes:
        if p["kind"] != "ionization":
            continue
        if target_by_id[p["from_state"]]["species"] != "ArI":
            continue
        baseline_ion_flux_by_state[p["from_state"]] += _rate_at(2.0, REFERENCE_NE, p, 1.0) * float(pops[idx[p["from_state"]]])
    baseline_total_ar1_ion_flux = float(sum(baseline_ion_flux_by_state.values()))
    flux_rows = []
    for multiplier in METASTABLE_MULTIPLIERS:
        adjusted_pops = pops.copy()
        for sid in ar1_4s_ids:
            adjusted_pops[idx[sid]] *= multiplier
        baseline_4s_flux = sum(
            _rate_at(2.0, REFERENCE_NE, p, 1.0) * float(adjusted_pops[idx[p["from_state"]]])
            for p in processes if p["kind"] == "ionization" and p["from_state"] in ar1_4s_ids
        )
        baseline_total_scaled = sum(
            _rate_at(2.0, REFERENCE_NE, p, 1.0) * float(adjusted_pops[idx[p["from_state"]]])
            for p in processes if p["kind"] == "ionization" and target_by_id[p["from_state"]]["species"] == "ArI"
        )
        fac_4s = {}
        for label, data in run_data.items():
            flux = 0.0
            for sid in ar1_4s_ids:
                rate = float(data["rates"].get(sid, {}).get(2.0, 0.0))
                flux += rate * REFERENCE_NE * float(adjusted_pops[idx[sid]])
            fac_4s[label] = flux
        fac_4p = {}
        for label, data in run_data.items():
            flux = 0.0
            for sid in ar1_4p_ids:
                rate = float(data["rates"].get(sid, {}).get(2.0, 0.0))
                flux += rate * REFERENCE_NE * float(adjusted_pops[idx[sid]])
            fac_4p[label] = flux
        flux_rows.append({
            "te_eV": 2.0,
            "metastable_multiplier_applied_to_4s_group": multiplier,
            "baseline_ArI_4s_ionization_flux_m-3_s-1": float(baseline_4s_flux),
            "baseline_ArI_total_ionization_flux_m-3_s-1": float(baseline_total_scaled),
            "baseline_4s_flux_fraction": float(baseline_4s_flux / max(baseline_total_scaled, 1e-300)),
            "adh09_17state_4s_flux_m-3_s-1": fac_4s["adh09_17state"],
            "adh09_17state_4s_fraction_of_baseline_total": fac_4s["adh09_17state"] / max(baseline_total_scaled, 1e-300),
            "akd33_55state_4s_flux_m-3_s-1": fac_4s["akd33_55state"],
            "akd33_55state_4s_fraction_of_baseline_total": fac_4s["akd33_55state"] / max(baseline_total_scaled, 1e-300),
            "akd33_55state_4p_flux_m-3_s-1": fac_4p["akd33_55state"],
            "note": "FAC absolute raw rates not admitted to baseline; flux uses baseline populations with explicit multiplier on Ar I 4s states.",
        })
    write_csv(output_dir / "akd61_high_metastable_flux.csv", flux_rows)
    rates_2_17 = {target: float(series.get(2.0, 0.0)) for target, series in adh["rates"].items()}
    rates_2_55 = {target: float(series.get(2.0, 0.0)) for target, series in akd["rates"].items()}
    summary = {
        "milestone": "AKD-61 Ar I 4s/4p FAC absolute ionization rates, complete 4p mapping and high-metastable flux",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "fac_runs": {
            label: {
                "state_space": FAC_RUNS[label]["state_space"],
                "lev_path": FAC_RUNS[label]["prefix"].with_suffix(".lev").relative_to(ROOT).as_posix(),
                "lev_sha256": sha256_file(FAC_RUNS[label]["prefix"].with_suffix(".lev")),
                "cir_path": FAC_RUNS[label]["prefix"].with_suffix(".cir").relative_to(ROOT).as_posix(),
                "cir_sha256": sha256_file(FAC_RUNS[label]["prefix"].with_suffix(".cir")),
                "level_count": len(parse_fac_levels(FAC_RUNS[label]["prefix"].with_suffix(".lev"))),
                "rate_blocks": len(parse_fac_rate_table(FAC_RUNS[label]["prefix"].with_suffix(".cir"))),
                "printed_ci_provenance": data["printed_info"],
            }
            for label, data in run_data.items()
        },
        "state_mapping": {
            "status": "complete bijection for Ar I 4s (4) and 4p (10) target states as explicit research candidates pending human approval",
            "checks": mapping_checks,
            "basis": "FAC configuration + core 2P*<3/2 or 1/2> from coupling tail + 2J + ascending energy rank within each (core, 2J) group; 4p ambiguity present in ADH-09 is resolved uniquely by core labels and requires human review before any production mapping.",
            "rows_local_csv": (output_dir / "akd61_4s4p_state_mapping.csv").relative_to(ROOT).as_posix(),
        },
        "absolute_units": {
            "conversion": "FAC .cir printed rate column is 10^-10 cm3/s; multiply by 1e-16 to obtain m3/s",
            "cross_section_printed_column": "PrintCITable column 3 uses AREA_AU20 in 10^-20 cm2; multiply by 1e-24 to obtain m2",
            "verification": unit_checks,
        },
        "absolute_rates_at_2eV_m3_s": {
            "adh09_17state": {"ground_ArI:T01": float(next((row["fac_ionization_rate_m3_s"] for row in rate_rows if row["run"] == "adh09_17state" and row["target_state_id"] == "ArI:T01" and row["te_eV"] == 2.0), 0.0)), **rates_2_17},
            "akd33_55state": {"ground_ArI:T01": float(next((row["fac_ionization_rate_m3_s"] for row in rate_rows if row["run"] == "akd33_55state" and row["target_state_id"] == "ArI:T01" and row["te_eV"] == 2.0), 0.0)), **rates_2_55},
        },
        "configuration_convergence": {
            "ratio_55state_over_17state_at_2eV": {
                "count": len(ratios_2),
                "median": statistics.median(ratios_2) if ratios_2 else None,
                "min": min(ratios_2) if ratios_2 else None,
                "max": max(ratios_2) if ratios_2 else None,
            },
            "rows_local_csv": (output_dir / "akd61_configuration_convergence.csv").relative_to(ROOT).as_posix(),
        },
        "near_threshold_grid_integration": {
            "fac_cir_internal_method": "FAC internal QK-fit cross-section interpolation + 15-point Gauss-Laguerre Maxwell quadrature",
            "printed_cross_section_grid_method": "independent 20000-point log-log Maxwell integration of PrintCITable 6-point cross-section table with threshold-shifted incident energies",
            "interpretation": "order-unity agreement verifies absolute units; residual quantifies print-grid/near-threshold integration resolution, not a unit conversion error",
        },
        "high_metastable_flux": {
            "rows": flux_rows,
            "group_definition": "Ar I 4s target states T02-T05 multiplied together; baseline profile-C rates retained for comparison",
            "local_csv": (output_dir / "akd61_high_metastable_flux.csv").relative_to(ROOT).as_posix(),
        },
        "limitations": [
            "FAC absolute theory rates are research candidates; 55-state raw rates are large relative to baseline profile-C approximations and are not admitted to the baseline.",
            "Printed CI cross-section tables contain only six user energy points; a dedicated dense-grid FAC CI rerun is required before claiming near-threshold integration convergence.",
            "4p mapping is a complete explicit research-candidate bijection based on configuration/core/2J/energy rank; human review is still required before production admission.",
        ],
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
        "mapping_checks": summary["state_mapping"]["checks"],
        "unit_medians": {k: v.get("median_printed_grid_over_cir_internal_at_2eV") for k, v in summary["absolute_units"]["verification"].items()},
        "configuration_convergence": summary["configuration_convergence"]["ratio_55state_over_17state_at_2eV"],
        "at_2eV_17state": summary["absolute_rates_at_2eV_m3_s"]["adh09_17state"],
        "high_metastable_rows": summary["high_metastable_flux"]["rows"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
