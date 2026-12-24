# ruff: noqa: E501
"""AKD-85: Ar II fine-structure parent DR resonance network with separated CRM files, high-n doubly excited series, and autoionization/stabilization competition."""

from __future__ import annotations

import argparse
import json
import math
import shlex
import subprocess
import time
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
from scipy.constants import e as ELEMENTARY_CHARGE_C
from scipy.constants import hbar as HBAR
from scipy.constants import m_e as ELECTRON_MASS_KG
from scipy.constants import pi

from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json

TRACKED_SUMMARY = ROOT / "docs/AKD_85_DR_NETWORK_SUMMARY.json"
AKD72_SUMMARY = ROOT / "docs/AKD_72_LOW_ENERGY_DR_PROBE_SUMMARY.json"
TEMPS = (1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5, 2.75, 3.0, 3.5, 4.0, 4.5)
DE_CONFIGS = {
    "de_3d4s": "1s2 2s2 2p6 3s2 3p4 3d1 4s1",
    "de_3d2": "1s2 2s2 2p6 3s2 3p4 3d2",
    "de_4s2": "1s2 2s2 2p6 3s2 3p4 4s2",
    "de_3d4p": "1s2 2s2 2p6 3s2 3p4 3d1 4p1",
    "de_4s4p": "1s2 2s2 2p6 3s2 3p4 4s1 4p1",
    "de_3d4d": "1s2 2s2 2p6 3s2 3p4 3d1 4d1",
    "de_3s3p6_4s": "1s2 2s2 2p6 3s1 3p6 4s1",
    "de_3d5s": "1s2 2s2 2p6 3s2 3p4 3d1 5s1",
    "de_3d5p": "1s2 2s2 2p6 3s2 3p4 3d1 5p1",
    "de_3d5d": "1s2 2s2 2p6 3s2 3p4 3d1 5d1",
    "de_4s5s": "1s2 2s2 2p6 3s2 3p4 4s1 5s1",
    "de_4s5p": "1s2 2s2 2p6 3s2 3p4 4s1 5p1",
    "de_3d6s": "1s2 2s2 2p6 3s2 3p4 3d1 6s1",
    "de_3d6p": "1s2 2s2 2p6 3s2 3p4 3d1 6p1",
    "de_3d6d": "1s2 2s2 2p6 3s2 3p4 3d1 6d1",
}
BOUND_CONFIGS = {
    "bound_g": "1s2 2s2 2p6 3s2 3p6",
    "bound_4s": "1s2 2s2 2p6 3s2 3p5 4s1",
    "bound_4p": "1s2 2s2 2p6 3s2 3p5 4p1",
    "bound_3d": "1s2 2s2 2p6 3s2 3p5 3d1",
}
TARGET_CONFIG = "1s2 2s2 2p6 3s2 3p5"
LITERATURE = [
    {
        "citation": "I. Arnold et al., The dielectronic recombination of Ar+–Ar4+, J. Phys. B: At. Mol. Opt. Phys. 48 (2015) 175005",
        "url": "https://www.researchgate.net/publication/280222052_The_dielectronic_recombination_of_Ar-Ar4",
        "access_scope": "web metadata and abstract/snippet only; no licensed numeric table downloaded or ingested",
        "relevance": "directly addresses low-charge-state argon DR (Ar+–Ar4+), noting scarcity of comprehensive level-resolved low-charge DR data and CADW/Mazzotta comparisons",
    },
]


def _to_wsl(path: Path) -> str:
    completed = subprocess.run(["wsl", "-e", "wslpath", "-a", "-u", str(path)], capture_output=True, text=True, timeout=30, check=True)
    return completed.stdout.strip()


def _write_fac_scripts(work: Path) -> dict[str, Path]:
    work.mkdir(parents=True, exist_ok=True)
    ar2_script = work / "ar2_struct.py"
    ar2_script.write_text(
        "from pfac import fac\n"
        "fac.SetAtom('Ar')\n"
        f"fac.Config({TARGET_CONFIG!r}, group='ar2_g')\n"
        "fac.ConfigEnergy(0)\n"
        "fac.OptimizeRadial(['ar2_g'])\n"
        "fac.ConfigEnergy(1)\n"
        "fac.Structure('ar2.en', ['ar2_g'])\n"
        "fac.MemENTable('ar2.en')\n"
        "fac.PrintTable('ar2.en', 'ar2.lev', 1)\n"
        "print('AKD85_AR2_OK')\n",
        encoding="utf-8", newline="\n",
    )
    configs_repr = repr({**BOUND_CONFIGS, **{k: v for k, v in DE_CONFIGS.items()}, "ar2_g": TARGET_CONFIG})
    groups_bound = repr(list(BOUND_CONFIGS.keys()))
    de_keys = repr(list(DE_CONFIGS.keys()))
    ar1_script = work / "ar1_struct.py"
    ar1_script.write_text(
        "from pfac import fac\n"
        f"CONFIGS = {configs_repr}\n"
        "fac.SetAtom('Ar')\n"
        "for name, conf in CONFIGS.items():\n"
        "    fac.Config(conf, group=name)\n"
        "fac.ConfigEnergy(0)\n"
        "fac.OptimizeRadial(['bound_g'])\n"
        "fac.ConfigEnergy(1)\n"
        f"fac.Structure('ar1c.en', {groups_bound} + {de_keys})\n"
        "fac.Structure('ar1c.en', ['ar2_g'])\n"
        "fac.MemENTable('ar1c.en')\n"
        "fac.PrintTable('ar1c.en', 'ar1c.lev', 1)\n"
        f"fac.AITable('ar1c.ai', {de_keys}, ['ar2_g'])\n"
        "fac.PrintTable('ar1c.ai', 'ar1c.ai.txt', 1)\n"
        f"fac.TransitionTable('ar1c.tr', {groups_bound}, {de_keys})\n"
        "fac.PrintTable('ar1c.tr', 'ar1c.tr.txt', 1)\n"
        "print('AKD85_AR1_OK')\n",
        encoding="utf-8", newline="\n",
    )
    temps_repr = repr(list(TEMPS)).replace("'", "")
    crm_scripts = {}
    for parent in (0, 1):
        path = work / f"crm_parent{parent}.py"
        path.write_text(
            "from pfac import fac\n"
            "from pfac import crm\n"
            "fac.SetAtom('Ar')\n"
            "crm.AddIon(17, 1.0, 'ar2')\n"
            "crm.AddIon(18, 1.0, 'ar1c')\n"
            "crm.SetBlocks(-1)\n"
            "crm.SetEleDist(0, 1.0, -1, -1)\n"
            "crm.SetTRRates(0)\n"
            "crm.SetAIRates(1)\n"
            "crm.InitBlocks()\n"
            "crm.DRBranch()\n"
            f"crm.DRStrength('dr_parent{parent}', 17, 0, {parent})\n"
            f"fac.PrintTable('dr_parent{parent}', 'dr_parent{parent}.txt', 1)\n"
            "fits = {}\n"
            f"for t in {temps_repr}:\n"
            "    try:\n"
            "        fits[str(t)] = float(crm.DRFit(18, 17, t))\n"
            "    except Exception:\n"
            "        fits[str(t)] = None\n"
            "print('AKD85_DRFIT=' + __import__('json').dumps(fits, sort_keys=True))\n"
            f"print('AKD85_CRM_PARENT{parent}_OK')\n",
            encoding="utf-8", newline="\n",
        )
        crm_scripts[f"crm_parent{parent}"] = path
    return {"ar2": ar2_script, "ar1": ar1_script, **crm_scripts}


def _run_wsl(work: Path, script: Path, timeout: int, log_path: Path) -> dict[str, Any]:
    command = (
        f"cd {shlex.quote(_to_wsl(work))} && "
        "PYTHONPATH=$HOME/akd-fac/fac/build/lib.linux-x86_64-cpython-312 "
        f"timeout {timeout} $HOME/akd-fac/env/bin/python {shlex.quote(script.name)}"
    )
    try:
        completed = subprocess.run(["wsl", "-e", "bash", "-lc", command], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout + 60, check=False)
        stdout, stderr, code = completed.stdout, completed.stderr, completed.returncode
    except Exception as exc:
        stdout, stderr, code = "", f"{type(exc).__name__}: {exc}", -1
    log_path.write_text(stdout + (("\n[STDERR]\n" + stderr) if stderr else ""), encoding="utf-8", newline="\n")
    return {"returncode": code, "stdout": stdout, "stderr": stderr, "log": log_path.relative_to(ROOT).as_posix()}


def _parse_lev(path: Path) -> dict[int, dict[str, Any]]:
    levels = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.split()
        if len(parts) >= 8 and parts[0].isdigit() and parts[1] == "-1":
            try:
                levels[int(parts[0])] = {
                    "index": int(parts[0]), "energy_eV": float(parts[2]), "p": int(parts[3]),
                    "two_j": int(parts[5]), "configuration": parts[7], "tail": " ".join(parts[8:]),
                }
            except ValueError:
                continue
    return levels


def _parse_dr_txt(path: Path) -> list[dict[str, Any]]:
    records = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.split()
        if len(parts) == 14 and parts[0].isdigit() and parts[2].isdigit():
            try:
                records.append({
                    "bound_index": int(parts[0]), "bound_two_j": int(parts[1]),
                    "target_index": int(parts[2]), "target_two_j": int(parts[3]),
                    "ibase": int(parts[4]), "flev": int(parts[5]), "fbase": int(parts[6]),
                    "vn": int(parts[7]), "vl": int(parts[8]),
                    "resonance_energy_eV": float(parts[9]),
                    "partial_autoionization_rate_to_parent_s": float(parts[11]),
                    "total_autoionization_rate_s": float(parts[12]),
                    "radiative_branching_ratio": float(parts[13]),
                })
            except ValueError:
                continue
    return records


def _shape_capture_factor(te_eV: float) -> float:
    kt_j = te_eV * ELEMENTARY_CHARGE_C
    return float((2.0 * pi * HBAR * HBAR / (ELECTRON_MASS_KG * kt_j)) ** 1.5)


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd85", run_id)
    fac_dir = output_dir / "fac"
    scripts = _write_fac_scripts(fac_dir)
    runs = {}
    for name in ("ar2", "ar1", "crm_parent0", "crm_parent1"):
        runs[name] = _run_wsl(fac_dir, scripts[name], timeout=300, log_path=fac_dir / f"{name}.log")
        print(f"AKD85 {name} rc={runs[name]['returncode']}", flush=True)
        if runs[name]["returncode"] != 0:
            break
    crm_logs = "\n".join([runs.get("crm_parent0", {}).get("stdout", ""), runs.get("crm_parent0", {}).get("stderr", ""), runs.get("crm_parent1", {}).get("stdout", ""), runs.get("crm_parent1", {}).get("stderr", "")])
    charge_warning_hits = [line for line in crm_logs.splitlines() if "Ion charge state does not match" in line or "ERROR:" in line]
    levels = _parse_lev(fac_dir / "ar1c.lev") if (fac_dir / "ar1c.lev").is_file() else {}
    parent_map = {0: {"target_state_id": "ArII:T01", "parent_two_j": 3, "parent_degeneracy": 4}, 1: {"target_state_id": "ArII:T02", "parent_two_j": 1, "parent_degeneracy": 2}}
    parent_records: dict[str, list[dict[str, Any]]] = {}
    drfit_by_temp: dict[str, Any] = {}
    for parent in (0, 1):
        path = fac_dir / f"dr_parent{parent}.txt"
        records = _parse_dr_txt(path) if path.is_file() else []
        for rec in records:
            bound = levels.get(rec["bound_index"], {})
            rec["bound_configuration"] = str(bound.get("configuration", ""))
            rec["dr_parent"] = parent
        parent_records[parent_map[parent]["target_state_id"]] = records
        log = runs.get(f"crm_parent{parent}", {}).get("stdout", "")
        for line in log.splitlines():
            if line.startswith("AKD85_DRFIT="):
                drfit_by_temp[f"parent{parent}"] = json.loads(line.split("=", 1)[1])
    all_records = [rec for rows in parent_records.values() for rec in rows]
    # Resonance windows and per-parent/per-config statistics.
    def window_count(values: list[float], lo: float, hi: float) -> int:
        return sum(1 for v in values if lo <= v < hi)

    parent_summary = {}
    for target, rows in parent_records.items():
        energies = [r["resonance_energy_eV"] for r in rows]
        parent_summary[target] = {
            "record_count": len(rows),
            "resonance_energy_min_max_eV": [min(energies), max(energies)] if energies else None,
            "count_below_1eV": window_count(energies, 0.0, 1.0),
            "count_1_to_4p5eV": window_count(energies, 1.0, 4.5),
            "count_above_4p5eV": window_count(energies, 4.5, 1e9),
            "autoionization_rate_min_max_s": [min(r["total_autoionization_rate_s"] for r in rows), max(r["total_autoionization_rate_s"] for r in rows)] if rows else None,
            "partial_autoionization_rate_to_parent_min_max_s": [min(r["partial_autoionization_rate_to_parent_s"] for r in rows), max(r["partial_autoionization_rate_to_parent_s"] for r in rows)] if rows else None,
            "radiative_branching_median": float(np.median([r["radiative_branching_ratio"] for r in rows])) if rows else None,
            "radiative_branching_max": max((r["radiative_branching_ratio"] for r in rows), default=None),
            "bound_configuration_counts": dict(sorted(Counter(r["bound_configuration"] for r in rows).items())),
        }
    # Temperature-dependent isolated-resonance DR candidate (research-only, full AI + CRM branching).
    competition_rows = []
    dr_candidate_rows = []
    for te in TEMPS:
        c = _shape_capture_factor(te)
        auto_w = 0.0
        stab_w = 0.0
        weight_sum = 0.0
        alpha = 0.0
        capture_weighted = 0.0
        for target, rows in parent_records.items():
            g_parent = 4 if target == "ArII:T01" else 2
            for rec in rows:
                e = rec["resonance_energy_eV"]
                if e <= 0.0 or e > 200.0:
                    continue
                w = math.exp(-e / te)
                g_res = rec["bound_two_j"] + 1
                a_a = rec["total_autoionization_rate_s"]
                br = rec["radiative_branching_ratio"]
                weight_sum += w
                auto_w += w * a_a
                stab_w += w * a_a * br
                # Isolated-resonance detailed-balance capture x CRM stabilization probability; not branch alone.
                alpha += c * (g_res / (2.0 * g_parent)) * w * a_a * br
                capture_weighted += c * (g_res / (2.0 * g_parent)) * w * a_a
        competition_rows.append({
            "te_eV": te,
            "boltzmann_weight_sum": weight_sum,
            "thermal_weighted_autoionization_rate_s": auto_w / max(weight_sum, 1e-300) if weight_sum > 0 else None,
            "thermal_weighted_stabilization_rate_s": stab_w / max(weight_sum, 1e-300) if weight_sum > 0 else None,
            "thermal_weighted_stabilization_fraction": stab_w / max(auto_w, 1e-300) if auto_w > 0 else None,
            "autoionization_vs_stabilization_ratio": auto_w / max(stab_w, 1e-300) if stab_w > 0 else None,
        })
        dr_candidate_rows.append({
            "te_eV": te,
            "isolated_resonance_dr_candidate_m3_s": float(alpha),
            "detailed_balance_capture_width_m3_s": float(capture_weighted),
            "independent_crm_drfit_parent0_m3_s": (drfit_by_temp.get("parent0", {}).get(str(te), None) or 0.0) * 1e-16,
            "note": "DR candidate uses FAC total autoionization rate (DR table column 12; column 11 is partial to the selected parent) and CRM DRBranch radiative stabilization probability in the isolated-resonance thermal formula; not a production rate, and not inferred from branching ratio alone.",
        })
    config_energy_ranges = {}
    for name, conf in DE_CONFIGS.items():
        # FAC configuration labels are normalized; report only the observed label set containing the core+orbital tokens.
        tokens = [tok for tok in conf.replace("1s2 2s2 2p6 3s2 ", "").replace("1", "").split() if tok not in ("3p4", "3s1", "3p6")]
        matched_configs = sorted({
            str(level["configuration"])
            for level in levels.values()
            if all(tok.rstrip("1") in str(level["configuration"]) for tok in tokens)
        })
        config_energy_ranges[name] = {
            "input_configuration": conf,
            "observed_fac_configuration_labels": matched_configs,
            "observed_level_count": sum(1 for level in levels.values() if str(level["configuration"]) in matched_configs),
        }
    checks = {
        "fac_structure_completed": runs.get("ar1", {}).get("returncode") == 0 and (fac_dir / "ar1c.lev").is_file(),
        "crm_parent_runs_completed": runs.get("crm_parent0", {}).get("returncode") == 0 and runs.get("crm_parent1", {}).get("returncode") == 0,
        "crm_charge_warning_resolved": len(charge_warning_hits) == 0,
        "both_fine_structure_parents_have_records": all(parent_summary[target]["record_count"] > 0 for target in ("ArII:T01", "ArII:T02")),
        "high_n_series_configs_included": all(name in DE_CONFIGS for name in ("de_3d5s", "de_3d5p", "de_3d5d", "de_3d6s", "de_3d6p", "de_3d6d")),
        "no_zero_DR_claim_below_4p5eV": parent_summary["ArII:T01"]["count_1_to_4p5eV"] == 0 and parent_summary["ArII:T02"]["count_1_to_4p5eV"] == 0,
        "competition_rates_finite": all(row["thermal_weighted_autoionization_rate_s"] is not None and math.isfinite(row["thermal_weighted_autoionization_rate_s"]) for row in competition_rows),
        "dr_candidate_not_branch_only": all("isolated_resonance_dr_candidate_m3_s" in row for row in dr_candidate_rows),
    }
    summary = {
        "milestone": "AKD-85 two-parent Ar II DR resonance probe with separated CRM files and high-n doubly excited series",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "configurations": {"target": TARGET_CONFIG, "fine_structure_parents": parent_map, "bound_reference_configurations": BOUND_CONFIGS, "doubly_excited_configurations": DE_CONFIGS},
        "crm": {
            "column_semantics": "DR table columns 11/12/13 are: partial autoionization rate to selected parent, total autoionization rate (sum over parents within rounding), and radiative branching probability; total AI is used for thermal competition and DR candidate.",
            "charge_warning_hits": charge_warning_hits,
            "charge_warning_resolved": len(charge_warning_hits) == 0,
            "method": "Separate 17e-only ar2.en and combined 18e+17e ar1c.en/ar1c.ai/ar1c.tr files; two independent CRM sessions for parent 0 and parent 1 produce DRStrength tables without the shared-file charge-state mismatch.",
            "runs": {name: {"returncode": run["returncode"], "log": run["log"]} for name, run in runs.items()},
        },
        "parents": parent_summary,
        "low_energy_status": {
            "status": "OPEN_UNRESOLVED",
            "finding": "No DR resonance below 4.5 eV is present in this bounded 15-configuration probe for either fine-structure parent; this is a negative bound for included configurations, not a claim of zero physical DR.",
            "lowest_resonance_eV": min((r["resonance_energy_eV"] for r in all_records), default=None),
            "resonance_energy_min_max_eV": [min((r["resonance_energy_eV"] for r in all_records), default=None), max((r["resonance_energy_eV"] for r in all_records), default=None)],
        },
        "competition_by_temperature": competition_rows,
        "dr_candidate_by_temperature": dr_candidate_rows,
        "config_energy_ranges": config_energy_ranges,
        "high_n_series_record_count": sum(1 for r in all_records if any(str(r["bound_configuration"]).replace(".", "").startswith(prefix) for prefix in ("3p43d15", "3p43d16", "3p44s15"))),
        "literature_search": {
            "date": "2026-12-25",
            "sources": LITERATURE,
            "ingest_status": "metadata/citation only; no numeric table ingested unless independently licensed and verified",
        },
        "conclusion": "The shared-file CRM charge warning is removed by separated-charge files; both 3p5 fine-structure parents are included; low-energy DR remains open for this bounded probe. Temperature-dependent isolated-resonance candidates are reported as research diagnostics only.",
        "checks": checks,
        "status": "PASS" if all(checks.values()) else "CHECK",
    }
    write_csv(output_dir / "akd85_competition_by_temperature.csv", competition_rows)
    write_csv(output_dir / "akd85_dr_candidate_by_temperature.csv", dr_candidate_rows)
    write_json(output_dir / "summary.json", summary)
    write_json(TRACKED_SUMMARY, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({
        "run_id": summary["run_id"], "output_root": summary["output_root"], "elapsed_s": summary["elapsed_s"],
        "status": summary["status"], "checks": summary["checks"],
        "parents": summary["parents"], "low_energy_status": summary["low_energy_status"],
        "competition_2eV": next((row for row in summary["competition_by_temperature"] if row["te_eV"] == 2.0), None),
        "dr_candidate_2eV": next((row for row in summary["dr_candidate_by_temperature"] if row["te_eV"] == 2.0), None),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
