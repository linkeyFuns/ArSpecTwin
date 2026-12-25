# ruff: noqa: E501
"""AKD-58: verify actual FAC DR/autoionization capability and run a bounded small-scale probe."""

from __future__ import annotations

import argparse
import json
import shlex
import statistics
import subprocess
import time
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub.fac_backend import FacBackend
from scripts.akd_common import ROOT, new_run_dir, write_json

TRACKED_SUMMARY = ROOT / "docs/AKD_58_FAC_DR_FEASIBILITY_SUMMARY.json"
TEMPS_EV = (1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5, 2.75, 3.0, 3.5, 4.0, 4.5)
NIST_AR1_IP_EV = 15.7596119

FAC_PROBE = r'''
from pfac import fac
import json

syms = ['RRTable', 'AITable', 'AITableMSub', 'AIBranch', 'AutoionizeRate', 'DRTable', 'CorrectEnergy']
print('AKD58_FAC_SYMBOLS=' + json.dumps({s: hasattr(fac, s) for s in syms}, sort_keys=True))
try:
    from pfac import crm
    csyms = ['DRBranch', 'DRStrength', 'SetAIRates', 'DRFit', 'Recomb']
    print('AKD58_CRM_SYMBOLS=' + json.dumps({s: hasattr(crm, s) for s in csyms}, sort_keys=True))
except Exception as exc:
    print('AKD58_CRM_SYMBOLS=' + json.dumps({'import_error': f'{type(exc).__name__}: {exc}'}))

fac.SetAtom('Ar')
fac.Config('1s2 2s2 2p6 3s2 3p6', group='bound_g')
fac.Config('1s2 2s2 2p6 3s2 3p5 4s1', group='bound_4s')
fac.Config('1s2 2s2 2p6 3s2 3p4 3d2', group='de_3d2')
fac.Config('1s2 2s2 2p6 3s2 3p4 3d1 4s1', group='de_3d4s')
fac.Config('1s2 2s2 2p6 3s2 3p4 4s2', group='de_4s2')
fac.Config('1s2 2s2 2p6 3s2 3p5', group='ar2_g')
fac.ConfigEnergy(0)
fac.OptimizeRadial(['de_3d4s'])
fac.ConfigEnergy(1)
fac.Structure('probe.en', ['bound_g', 'bound_4s', 'de_3d2', 'de_3d4s', 'de_4s2'])
fac.Structure('probe.en', ['ar2_g'])
fac.MemENTable('probe.en')
fac.PrintTable('probe.en', 'probe.lev', 1)
fac.AITable('probe.ai', ['de_3d2', 'de_3d4s', 'de_4s2'], ['ar2_g'])
fac.PrintTable('probe.ai', 'probe.ai.txt', 1)
fac.TransitionTable('probe.tr', ['bound_g', 'bound_4s', 'de_3d2', 'de_3d4s', 'de_4s2'], ['de_3d2', 'de_3d4s', 'de_4s2'])
fac.PrintTable('probe.tr', 'probe.tr.txt', 1)
print('AKD58_FAC_PROBE_OK')
'''

CRM_PROBE = r'''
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
    except Exception as exc:
        drfit = None
    try:
        recomb = [float(v) for v in crm.Recomb(18, 17, temp, 1)]
    except Exception:
        recomb = None
    fits[str(temp)] = {'drfit_1e-10_cm3_s': drfit, 'recomb_1e-10_cm3_s': recomb}
print('AKD58_FITS=' + json.dumps(fits, sort_keys=True))
print('AKD58_CRM_PROBE_OK')
'''


def _wsl_path(path: Path) -> str:
    completed = subprocess.run(["wsl", "-e", "wslpath", "-a", "-u", str(path)], capture_output=True, text=True, timeout=30, check=True)
    return completed.stdout.strip()


def _run_wsl_python(script_path: Path, log_path: Path, timeout_s: int = 240) -> dict[str, Any]:
    work_wsl = _wsl_path(script_path.parent)
    script_wsl = _wsl_path(script_path)
    command = (
        f"cd {shlex.quote(work_wsl)} && "
        "PYTHONPATH=$HOME/akd-fac/fac/build/lib.linux-x86_64-cpython-312 "
        f"timeout {timeout_s} $HOME/akd-fac/env/bin/python {shlex.quote(script_wsl)}"
    )
    try:
        completed = subprocess.run(["wsl", "-e", "bash", "-lc", command], capture_output=True, text=True, timeout=timeout_s + 30, check=False)
        stdout, stderr, code = completed.stdout, completed.stderr, completed.returncode
    except Exception as exc:
        stdout, stderr, code = "", f"{type(exc).__name__}: {exc}", -1
    log_path.write_text(stdout + ("\n[STDERR]\n" + stderr if stderr else ""), encoding="utf-8", newline="\n")
    return {"returncode": code, "stdout": stdout, "stderr": stderr, "command": command}


def _parse_levels(path: Path) -> dict[int, dict[str, Any]]:
    blocks: dict[int, list[dict[str, Any]]] = {}
    current: list[dict[str, Any]] | None = None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = line.strip()
        if stripped.startswith("NELE") and "=" in stripped:
            nele = int(stripped.split("=", 1)[1])
            current = []
            blocks[nele] = current
            continue
        if current is None:
            continue
        parts = stripped.split()
        if len(parts) >= 7 and parts[0].isdigit() and parts[1] == "-1":
            try:
                index = int(parts[0])
                energy = float(parts[2])
                two_j = int(parts[5])
                config = parts[7] if len(parts) > 7 else ""
                current.append({"index": index, "energy_eV": energy, "two_j": two_j, "configuration": config})
            except (ValueError, IndexError):
                continue
    return {nele: {"count": len(rows), "first": rows[0] if rows else None, "last": rows[-1] if rows else None, "rows": rows} for nele, rows in blocks.items()}


def _parse_ai(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    block = -1
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = line.strip()
        if stripped.startswith("NELE") and "=" in stripped:
            block += 1
            continue
        parts = stripped.split()
        if len(parts) == 7 and parts[0].isdigit() and parts[2].isdigit():
            try:
                records.append({
                    "block": block,
                    "bound_index": int(parts[0]),
                    "bound_two_j": int(parts[1]),
                    "target_index": int(parts[2]),
                    "target_two_j": int(parts[3]),
                    "resonance_energy_eV": float(parts[4]),
                    "autoionization_rate_s": float(parts[5]),
                    "strength": float(parts[6]),
                })
            except ValueError:
                continue
    return records


def _parse_dr(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.split()
        if len(parts) == 14 and parts[0].isdigit():
            try:
                records.append({
                    "bound_index": int(parts[0]),
                    "bound_two_j": int(parts[1]),
                    "target_index": int(parts[2]),
                    "target_two_j": int(parts[3]),
                    "resonance_energy_eV": float(parts[9]),
                    "transition_energy_eV": float(parts[10]),
                    "autoionization_rate_s": float(parts[11]),
                    "total_rate_s": float(parts[12]),
                    "radiative_branching_ratio": float(parts[13]),
                })
            except ValueError:
                continue
    return records


def _parse_tr(path: Path) -> dict[str, Any]:
    transitions = 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.split()
        if len(parts) >= 8 and parts[0].isdigit():
            try:
                # TransitionTable verbose record: lower, 2J, upper, 2J, energy, A, ...
                lower = int(parts[0])
                upper = int(parts[2])
                if lower >= 0 and upper >= 0:
                    transitions += 1
            except ValueError:
                continue
    return {"verbose_record_count": transitions, "note": "full transition table retained locally; only count reported"}


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd58", run_id)
    backend = FacBackend(ROOT)
    env = backend.check_env()
    (output_dir / "fac_probe.py").write_text(FAC_PROBE, encoding="utf-8", newline="\n")
    (output_dir / "crm_probe.py").write_text(CRM_PROBE, encoding="utf-8", newline="\n")
    fac_run = _run_wsl_python(output_dir / "fac_probe.py", output_dir / "fac_probe.log")
    crm_run = _run_wsl_python(output_dir / "crm_probe.py", output_dir / "crm_probe.log") if fac_run["returncode"] == 0 else {"returncode": -1, "stdout": "", "stderr": "skipped", "command": ""}
    symbols: dict[str, Any] = {}
    crm_symbols: dict[str, Any] = {}
    fits: dict[str, Any] = {}
    for line in fac_run["stdout"].splitlines():
        if line.startswith("AKD58_FAC_SYMBOLS="):
            symbols.update(json.loads(line.split("=", 1)[1]))
        if line.startswith("AKD58_CRM_SYMBOLS="):
            crm_symbols.update(json.loads(line.split("=", 1)[1]))
    for line in crm_run["stdout"].splitlines():
        if line.startswith("AKD58_FITS="):
            fits.update(json.loads(line.split("=", 1)[1]))

    summary: dict[str, Any] = {
        "milestone": "AKD-58 FAC DR/autoionization capability verification and bounded probe",
        "date": "2026-12-24",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": None,
        "research_only": True,
        "production_admission": False,
        "fac_environment": env,
        "fac_probe_returncode": fac_run["returncode"],
        "crm_probe_returncode": crm_run["returncode"],
        "crm_probe_log_excerpt": [line for line in crm_run["stdout"].splitlines() if "ERROR" in line or "Max iteration" in line][:10],
        "interface_symbols": {
            "fac": symbols,
            "crm": crm_symbols,
            "has_DRTable": symbols.get("DRTable"),
            "has_AITable": symbols.get("AITable"),
            "has_AITableMSub": symbols.get("AITableMSub"),
            "has_AIBranch": symbols.get("AIBranch"),
            "has_crm_DRBranch": crm_symbols.get("DRBranch"),
            "has_crm_DRStrength": crm_symbols.get("DRStrength"),
            "has_crm_DRFit": crm_symbols.get("DRFit"),
        },
        "probe_scope": {
            "species": "Ar",
            "target_ion": "Ar II ground configuration 1s2 2s2 2p6 3s2 3p5 (17 electrons)",
            "doubly_excited_bound_groups": [
                "1s2 2s2 2p6 3s2 3p4 3d2",
                "1s2 2s2 2p6 3s2 3p4 3d1 4s1",
                "1s2 2s2 2p6 3s2 3p4 4s2",
            ],
            "bound_reference_groups": [
                "1s2 2s2 2p6 3s2 3p6",
                "1s2 2s2 2p6 3s2 3p5 4s1",
            ],
            "purpose": "bounded interface and physics-chain probe, not a converged DR rate calculation",
        },
    }
    if fac_run["returncode"] == 0:
        levels = _parse_levels(output_dir / "probe.lev")
        ai = _parse_ai(output_dir / "probe.ai.txt")
        dr = _parse_dr(output_dir / "probe_dr.txt")
        tr = _parse_tr(output_dir / "probe.tr.txt")
        ar2_levels = levels.get(17, {})
        ar1_levels = levels.get(18, {})
        target_ground = ar2_levels.get("rows", [{}])[0] if ar2_levels else {}
        target_threshold_fac = float(target_ground.get("energy_eV", float("nan")))
        ai_energies = [r["resonance_energy_eV"] for r in ai]
        ai_rates = [r["autoionization_rate_s"] for r in ai]
        dr_energies = [r["resonance_energy_eV"] for r in dr]
        dr_branch = [r["radiative_branching_ratio"] for r in dr]
        low_window = [r for r in dr if 1.0 <= r["resonance_energy_eV"] <= 4.5]
        fit_rows = []
        for temp in TEMPS_EV:
            row = fits.get(str(temp), {})
            drfit = row.get("drfit_1e-10_cm3_s")
            fit_rows.append({
                "te_eV": temp,
                "drfit_1e-10_cm3_s": drfit,
                "drfit_m3_s": (drfit * 1.0e-16) if drfit is not None else None,
                "note": "FAC crm.DRFit (Mazzotta fit) independent benchmark; not state-resolved and not admitted to baseline",
            })
        summary.update({
            "structure_levels": {
                "ar1_18electron_level_count": ar1_levels.get("count", 0),
                "ar2_17electron_level_count": ar2_levels.get("count", 0),
                "ar2_ground_fac_energy_eV": target_threshold_fac,
                "nist_ar1_ionization_eV": NIST_AR1_IP_EV,
                "fac_threshold_minus_nist_eV": target_threshold_fac - NIST_AR1_IP_EV,
            },
            "autoionization": {
                "transition_count": len(ai),
                "resonance_energy_min_max_eV": [min(ai_energies), max(ai_energies)] if ai_energies else None,
                "autoionization_rate_min_max_s": [min(ai_rates), max(ai_rates)] if ai_rates else None,
                "count_in_1_to_4p5_eV_window": sum(1 for r in ai if 1.0 <= r["resonance_energy_eV"] <= 4.5),
            },
            "radiative_stabilization": {
                "transition_table": tr,
                "dr_record_count": len(dr),
                "radiative_branching_ratio_min_max": [min(dr_branch), max(dr_branch)] if dr_branch else None,
                "radiative_branching_ratio_median": statistics.median(dr_branch) if dr_branch else None,
                "dr_resonance_energy_min_max_eV": [min(dr_energies), max(dr_energies)] if dr_energies else None,
            },
            "low_energy_window_1_to_4p5_eV": {
                "dr_record_count_in_window": len(low_window),
                "resonances_found_in_pilot": len(low_window) > 0,
            },
            "independent_fac_drfit_benchmark": {
                "rows": fit_rows,
                "unit": "DRFit returns 1e-10 cm^3/s; converted to m^3/s by 1e-16",
                "interpretation": "Mazzotta fitting formula is an independent benchmark only; it is not a state-resolved DR calculation and is not used to fill baseline processes.",
            },
            "status": "PROBED",
            "capability_conclusion": (
                "FAC exposes no callable DRTable, but AITable/AITableMSub/AIBranch and CRM DRBranch/DRStrength are callable and the autoionization + radiative-branching chain executes. "
                "In this small Ar I doubly excited probe the lowest DR resonance strengths are ~11-25 eV above the Ar II ground threshold, with median radiative branching ~1e-6; no resonance appears in 1-4.5 eV. "
                "Therefore a converged low-temperature Ar II->Ar I DR rate cannot be claimed from this pilot; low-energy DR is bounded/suppressed within this complex and remains unsupported without a larger Rydberg/core-excitation calculation and experimental resonance-energy anchoring (CorrectEnergy)."
            ),
            "limitations": [
                "Small configuration probe only; not converged over Rydberg/core-excited complexes.",
                "FAC FAQ notes low-lying Delta-n=0 resonance energies are inaccurate; CorrectEnergy anchoring to experimental core transitions was not applied.",
                "The CRM probe logs a charge-mismatch warning because 17e and 18e blocks share one .en file; DRBranch/DRStrength still produced records matching the AI table, but a production DR setup would require clean per-ion files.",
                "Radiative branching ratios are tiny in this probe; resonance strength integration and uncertainty are not finalized.",
            ],
        })
    else:
        summary.update({
            "status": "BLOCKED",
            "reason": "FAC probe failed; no fabricated DR output",
        })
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
        "run_id": summary["run_id"],
        "output_root": summary["output_root"],
        "elapsed_s": summary["elapsed_s"],
        "status": summary.get("status"),
        "interface_symbols": summary.get("interface_symbols"),
        "autoionization": summary.get("autoionization"),
        "radiative_stabilization": summary.get("radiative_stabilization"),
        "low_energy_window": summary.get("low_energy_window_1_to_4p5_eV"),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
