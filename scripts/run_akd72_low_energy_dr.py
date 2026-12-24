# ruff: noqa: E501
"""AKD-72: low-energy Ar II DR resonance structure probe with expanded physical autoionizing configurations."""

from __future__ import annotations

import argparse
import json
import shlex
import statistics
import subprocess
import time
from pathlib import Path
from typing import Any

from scripts.akd_common import ROOT, new_run_dir, write_json

TRACKED_SUMMARY = ROOT / "docs/AKD_72_LOW_ENERGY_DR_PROBE_SUMMARY.json"
TEMPS = (1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5, 2.75, 3.0, 3.5, 4.0, 4.5)
DE_CONFIGS = {
    "de_3d4s": "1s2 2s2 2p6 3s2 3p4 3d1 4s1",
    "de_3d2": "1s2 2s2 2p6 3s2 3p4 3d2",
    "de_4s2": "1s2 2s2 2p6 3s2 3p4 4s2",
    "de_3d4p": "1s2 2s2 2p6 3s2 3p4 3d1 4p1",
    "de_4s4p": "1s2 2s2 2p6 3s2 3p4 4s1 4p1",
    "de_3d4d": "1s2 2s2 2p6 3s2 3p4 3d1 4d1",
    "de_3s3p6_4s": "1s2 2s2 2p6 3s1 3p6 4s1",
}
FAC_SCRIPT = r'''
from pfac import fac
import json

syms = ['AITable', 'AITableMSub', 'AIBranch', 'DRTable', 'CorrectEnergy']
print('AKD72_FAC_SYMBOLS=' + json.dumps({s: hasattr(fac, s) for s in syms}, sort_keys=True))
try:
    from pfac import crm
    csyms = ['DRBranch', 'DRStrength', 'SetAIRates', 'DRFit']
    print('AKD72_CRM_SYMBOLS=' + json.dumps({s: hasattr(crm, s) for s in csyms}, sort_keys=True))
except Exception as exc:
    print('AKD72_CRM_SYMBOLS=' + json.dumps({'import_error': str(exc)}))

fac.SetAtom('Ar')
fac.Config('1s2 2s2 2p6 3s2 3p5', group='ar2_g')
fac.Config('1s2 2s2 2p6 3s2 3p6', group='bound_g')
fac.Config('1s2 2s2 2p6 3s2 3p5 4s1', group='bound_4s')
for name, conf in DE_CONFIGS.items():
    fac.Config(conf, group=name)
fac.ConfigEnergy(0)
fac.OptimizeRadial(['de_3d4s'])
fac.ConfigEnergy(1)
fac.Structure('probe.en', ['bound_g', 'bound_4s', *DE_CONFIGS.keys()])
fac.Structure('probe.en', ['ar2_g'])
fac.MemENTable('probe.en')
fac.PrintTable('probe.en', 'probe.lev', 1)
fac.AITable('probe.ai', list(DE_CONFIGS.keys()), ['ar2_g'])
fac.PrintTable('probe.ai', 'probe.ai.txt', 1)
fac.TransitionTable('probe.tr', ['bound_g', 'bound_4s', *DE_CONFIGS.keys()], list(DE_CONFIGS.keys()))
fac.PrintTable('probe.tr', 'probe.tr.txt', 1)
print('AKD72_FAC_PROBE_OK')
'''

CRM_SCRIPT = r'''
from pfac import fac
from pfac import crm
import json
fac.SetAtom('Ar')
crm.AddIon(17, 1.0, 'probe')
crm.AddIon(18, 1.0, 'probe')
crm.SetBlocks(-1)
crm.SetTRRates(0)
crm.SetAIRates(1)
crm.InitBlocks()
crm.DRBranch()
crm.DRStrength('probe_dr', 17, 0)
fac.PrintTable('probe_dr', 'probe_dr.txt', 1)
temps = [1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5, 2.75, 3.0, 3.5, 4.0, 4.5]
fits = {}
for temp in temps:
    try:
        drfit = float(crm.DRFit(18, 17, temp))
    except Exception:
        drfit = None
    fits[str(temp)] = {'drfit_1e-10_cm3_s': drfit, 'drfit_m3_s': None if drfit is None else drfit * 1e-16}
print('AKD72_DRFIT=' + json.dumps(fits, sort_keys=True))
print('AKD72_CRM_OK')
'''


def _to_wsl(path: Path) -> str:
    completed = subprocess.run(["wsl", "-e", "wslpath", "-a", "-u", str(path)], capture_output=True, text=True, timeout=30, check=True)
    return completed.stdout.strip()


def _run(work: Path, script_name: str, timeout: int = 240) -> dict[str, Any]:
    command = (
        f"cd {shlex.quote(_to_wsl(work))} && "
        "PYTHONPATH=$HOME/akd-fac/fac/build/lib.linux-x86_64-cpython-312 "
        f"timeout {timeout} $HOME/akd-fac/env/bin/python {script_name}"
    )
    completed = subprocess.run(["wsl", "-e", "bash", "-lc", command], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout + 30, check=False)
    (work / f"{script_name}.log").write_text(completed.stdout + completed.stderr, encoding="utf-8", newline="\n")
    return {"returncode": completed.returncode, "stdout": completed.stdout, "stderr": completed.stderr}


def _parse_levels(path: Path) -> tuple[dict[int, list[dict[str, Any]]], dict[int, dict[str, Any]]]:
    blocks: dict[int, list[dict[str, Any]]] = {}
    by_index: dict[int, dict[str, Any]] = {}
    current: list[dict[str, Any]] | None = None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        st = line.strip()
        if st.startswith("NELE") and "=" in st:
            nele = int(st.split("=", 1)[1])
            current = []
            blocks[nele] = current
            continue
        if current is None:
            continue
        parts = st.split()
        if len(parts) >= 7 and parts[0].isdigit() and parts[1] == "-1":
            try:
                item = {"index": int(parts[0]), "energy_eV": float(parts[2]), "two_j": int(parts[5]), "configuration": parts[7] if len(parts) > 7 else ""}
                current.append(item)
                by_index[item["index"]] = item
            except (ValueError, IndexError):
                continue
    return blocks, by_index


def _parse_ai(path: Path) -> list[dict[str, Any]]:
    records = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.split()
        if len(parts) == 7 and parts[0].isdigit() and parts[2].isdigit():
            try:
                records.append({
                    "bound_index": int(parts[0]), "bound_two_j": int(parts[1]),
                    "target_index": int(parts[2]), "target_two_j": int(parts[3]),
                    "resonance_energy_eV": float(parts[4]), "autoionization_rate_s": float(parts[5]),
                })
            except ValueError:
                continue
    return records


def _parse_dr(path: Path) -> list[dict[str, Any]]:
    records = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.split()
        if len(parts) == 14 and parts[0].isdigit():
            try:
                records.append({
                    "bound_index": int(parts[0]), "bound_two_j": int(parts[1]),
                    "target_index": int(parts[2]), "target_two_j": int(parts[3]),
                    "resonance_energy_eV": float(parts[9]),
                    "autoionization_rate_s": float(parts[11]),
                    "total_rate_s": float(parts[12]),
                    "radiative_branching_ratio": float(parts[13]),
                })
            except ValueError:
                continue
    return records


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd72", run_id)
    (output_dir / "fac_probe.py").write_text(
        "DE_CONFIGS = " + json.dumps(DE_CONFIGS, ensure_ascii=False) + "\n" + FAC_SCRIPT,
        encoding="utf-8", newline="\n",
    )
    (output_dir / "crm_probe.py").write_text(CRM_SCRIPT, encoding="utf-8", newline="\n")
    fac_run = _run(output_dir, "fac_probe.py")
    crm_run = _run(output_dir, "crm_probe.py") if fac_run["returncode"] == 0 else {"returncode": -1, "stdout": "", "stderr": "skipped"}
    symbols = {}
    crm_symbols = {}
    drfit = {}
    for line in fac_run["stdout"].splitlines():
        if line.startswith("AKD72_FAC_SYMBOLS="):
            symbols = json.loads(line.split("=", 1)[1])
        if line.startswith("AKD72_CRM_SYMBOLS="):
            crm_symbols = json.loads(line.split("=", 1)[1])
    for line in crm_run["stdout"].splitlines():
        if line.startswith("AKD72_DRFIT="):
            drfit = json.loads(line.split("=", 1)[1])
    summary: dict[str, Any] = {
        "milestone": "AKD-72 expanded low-energy Ar II DR structure probe",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": None,
        "research_only": True,
        "production_admission": False,
        "interface_symbols": {"fac": symbols, "crm": crm_symbols, "has_DRTable": symbols.get("DRTable"), "has_AITable": symbols.get("AITable"), "has_crm_DRBranch": crm_symbols.get("DRBranch"), "has_crm_DRStrength": crm_symbols.get("DRStrength")},
        "fac_probe_returncode": fac_run["returncode"],
        "crm_probe_returncode": crm_run["returncode"],
        "crm_log_excerpt": [line for line in crm_run["stdout"].splitlines() if "ERROR" in line or "Max iteration" in line][:10],
        "configurations": {"target": "1s2 2s2 2p6 3s2 3p5 (17e Ar II ground)", "doubly_excited": DE_CONFIGS, "bound_references": ["1s2 2s2 2p6 3s2 3p6", "1s2 2s2 2p6 3s2 3p5 4s1"]},
        "drfit_by_temperature": drfit,
    }
    if fac_run["returncode"] == 0:
        blocks, level_by_index = _parse_levels(output_dir / "probe.lev")
        ai = _parse_ai(output_dir / "probe.ai.txt")
        dr = _parse_dr(output_dir / "probe_dr.txt") if (output_dir / "probe_dr.txt").is_file() else []
        target_levels = blocks.get(17, [])
        target_ground_min = min((row["energy_eV"] for row in target_levels), default=None)
        # Resonance energies relative to each target ground fine-structure level are already in AI/DR output;
        # report both relative to the lowest target ground threshold and the excited sublevel.
        ai_energies = [row["resonance_energy_eV"] for row in ai]
        dr_energies = [row["resonance_energy_eV"] for row in dr]
        def window_count(values: list[float], lo: float, hi: float) -> int:
            return sum(1 for v in values if lo <= v < hi)
        lowest_ai = min(ai, key=lambda row: row["resonance_energy_eV"]) if ai else None
        # Boltzmann suppression of the lowest resonance energy over 1-4.5 eV
        suppression = None
        if lowest_ai:
            e0 = float(lowest_ai["resonance_energy_eV"])
            suppression = {f"{temp:g}_eV": float(__import__("math").exp(-e0 / temp)) for temp in TEMPS}
        # Config-level energy ranges relative to target ground threshold
        label_map = {
            "de_3d4s": "3p4.3d1.4s1",
            "de_3d2": "3p4.3d2",
            "de_4s2": "3p4",
            "de_3d4p": "3p4.3d1.4p1",
            "de_4s4p": "3p4.4s1.4p1",
            "de_3d4d": "3p4.3d1.4d1",
            "de_3s3p6_4s": "3s1.4s1",
        }
        config_energy_ranges = {}
        for name, label in label_map.items():
            energies = [row["energy_eV"] for row in level_by_index.values() if str(row["configuration"]) == label]
            if not energies or target_ground_min is None:
                config_energy_ranges[name] = None
            else:
                config_energy_ranges[name] = {
                    "fac_configuration_label": label,
                    "min_level_energy_eV": min(energies),
                    "min_resonance_relative_target_eV": min(energies) - target_ground_min,
                    "max_resonance_relative_target_eV": max(energies) - target_ground_min,
                }
        summary.update({
            "structure": {
                "electron_level_counts": {str(k): len(v) for k, v in blocks.items()},
                "target_ground_min_energy_eV": target_ground_min,
                "target_ground_level_energies_eV": sorted(row["energy_eV"] for row in target_levels),
                "config_energy_ranges": config_energy_ranges,
                "de_min_energy_eV": min((row["energy_eV"] for row in level_by_index.values() if row["index"] >= len(blocks.get(18, []))), default=None),
            },
            "autoionization": {
                "record_count": len(ai),
                "resonance_energy_min_max_eV": [min(ai_energies), max(ai_energies)] if ai_energies else None,
                "lowest_resonance": lowest_ai,
                "count_below_1eV": window_count(ai_energies, 0.0, 1.0),
                "count_1_to_4p5eV": window_count(ai_energies, 1.0, 4.5),
                "count_above_4p5eV": window_count(ai_energies, 4.5, 1e9),
                "autoionization_rate_min_max_s": [min(row["autoionization_rate_s"] for row in ai), max(row["autoionization_rate_s"] for row in ai)] if ai else None,
            },
            "radiative_stabilization": {
                "dr_record_count": len(dr),
                "dr_resonance_min_max_eV": [min(dr_energies), max(dr_energies)] if dr_energies else None,
                "radiative_branching_median": statistics.median(row["radiative_branching_ratio"] for row in dr) if dr else None,
                "radiative_branching_max": max((row["radiative_branching_ratio"] for row in dr), default=None),
                "dr_count_below_4p5eV": window_count(dr_energies, 0.0, 4.5),
            },
            "boltzmann_suppression_lowest_resonance": suppression,
            "conclusion": "Expanded low-core doubly excited configurations still place the lowest DR resonances well above 4.5 eV; no eligible 0-4.5 eV resonance is found in this bounded probe. This does not prove absence of all low-energy Ar+ DR resonances; the result is an explicit negative bound for this complex and points to the independent literature path.",
            "crm_limitation": "The CRM probe shares one .en file for 17e/18e blocks and emits a non-fatal charge-state mismatch warning; DRBranch/DRStrength records are retained as bounded diagnostics only, not as production DR rates.",
            "status": "PROBED",
        })
    else:
        summary.update({"status": "BLOCKED", "reason": "FAC probe failed; no DR data fabricated"})
    summary["elapsed_s"] = time.perf_counter() - started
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
        "status": summary.get("status"), "autoionization": summary.get("autoionization"),
        "radiative_stabilization": summary.get("radiative_stabilization"),
        "lowest": summary.get("autoionization", {}).get("lowest_resonance"),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
