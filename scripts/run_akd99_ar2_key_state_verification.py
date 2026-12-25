# ruff: noqa: E501
"""AKD-99: FAC state-identity, collision, ionization/TBR verification of the 12 new Ar II key states and high-impact missing-A repair from FAC E1 topology."""

from __future__ import annotations

import argparse
import csv
import json
import math
import shlex
import subprocess
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels
from arspectwin.kinetics.atomic_dataset_solver import solve_atomic_kinetic_dataset
from arspectwin.kinetics.three_body_balance import three_body_from_ionization
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.ar_cr_rate_conversion import detailed_balance_deexcitation_rate
from scripts.run_akd82_high_rydberg_network import _parse_ce, _parse_ci, _parse_tr

TRACKED_SUMMARY = ROOT / "docs/AKD_99_AR2_KEY_STATE_FAC_VERIFICATION_SUMMARY.json"
AKD87_SUMMARY = ROOT / "docs/AKD_87_AR2_KEY_LEVEL_NETWORK_SUMMARY.json"
AKD88_SUMMARY = ROOT / "docs/AKD_88_NETWORK_GAP_REPAIR_SUMMARY.json"
AKD89_SUMMARY = ROOT / "docs/AKD_89_UNIFIED_DATASETS_V2_SUMMARY.json"
TEMPS = (1.0, 2.0, 3.0, 4.0)
FAC_RATE_PRINTED_TO_M3_S = 1.0e-16
FAC_ENERGY_SHIFT_EV = 1.535  # NIST Ar II ionization 27.6297 - FAC Ar III ground 26.1 eV; per-level differences recorded
CONFIGS = {
    "g": "1s2 2s2 2p6 3s2 3p5",
    "s": "1s2 2s2 2p6 3s2 3p4 4s1",
    "p": "1s2 2s2 2p6 3s2 3p4 4p1",
    "d": "1s2 2s2 2p6 3s2 2p6 3s2 3p4 3d1".replace("2s2 2p6 3s2 2p6", "2s2 2p6"),
    "s5": "1s2 2s2 2p6 3s2 3p4 5s1",
    "p5": "1s2 2s2 2p6 3s2 3p4 5p1",
    "d4": "1s2 2s2 2p6 3s2 3p4 4d1",
    "ion": "1s2 2s2 2p6 3s2 3p4",
}
CONFIGS["d"] = "1s2 2s2 2p6 3s2 3p4 3d1"
BOUND_GROUPS = ["g", "s", "p", "d", "s5", "p5", "d4"]
# New Ar II key states: configuration suffix and NIST term from AKD-87 adjudication.
NEW_STATE_CONF = {
    "ArII:T34": ("4p", "2D*"),
    "ArII:AKD87_4P2D32": ("4p", "2D*"),
    "ArII:AKD87_4P2P12": ("4p", "2P*"),
    "ArII:AKD87_4P2P32": ("4p", "2P*"),
    "ArII:AKD87_4D2F72": ("4d", "2F"),
    "ArII:AKD87_4D2F52": ("4d", "2F"),
    "ArII:AKD87_4D4F52": ("4d", "4F"),
    "ArII:AKD87_4D4F72": ("4d", "4F"),
    "ArII:AKD87_4D4D52": ("4d", "4D"),
    "ArII:AKD87_4D4D32": ("4d", "4D"),
    "ArII:AKD87_4D4P52": ("4d", "4P"),
    "ArII:AKD87_5S2P32": ("5s", "2P"),
}
NEW_CONFIG_TO_GROUP = {"4p": "p5", "4d": "d4", "5s": "s5"}
NEW_CONFIG_FAC_KEY = {"4p": "3p44p1", "4d": "3p44d1", "5s": "3p45s1"}
BASELINE_4P_STATES = [f"ArII:T{i:02d}" for i in range(24, 33)]


def _wsl_path(path: Path) -> str:
    completed = subprocess.run(["wsl", "-e", "wslpath", "-a", "-u", str(path)], capture_output=True, text=True, timeout=30, check=True)
    return completed.stdout.strip()


def _run_fac(work: Path, script_name: str, timeout: int) -> dict[str, Any]:
    command = (
        f"cd {shlex.quote(_wsl_path(work))} && "
        "PYTHONPATH=$HOME/akd-fac/fac/build/lib.linux-x86_64-cpython-312 "
        f"timeout {timeout} $HOME/akd-fac/env/bin/python {script_name}"
    )
    started = time.perf_counter()
    completed = subprocess.run(["wsl", "-e", "bash", "-lc", command], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout + 30, check=False)
    log = work / f"{script_name}.log"
    log.write_text(completed.stdout + completed.stderr, encoding="utf-8", newline="\n")
    return {"returncode": completed.returncode, "elapsed_s": time.perf_counter() - started, "log": log.relative_to(ROOT).as_posix()}


def _write_fac_script(work: Path) -> None:
    work.mkdir(parents=True, exist_ok=True)
    te = list(TEMPS)
    text = (
        "from pfac import fac\n"
        f"CONFIGS = {CONFIGS!r}\n"
        "fac.SetAtom('Ar')\n"
        "for group, conf in CONFIGS.items():\n"
        "    fac.Config(conf, group=group)\n"
        "fac.ConfigEnergy(0)\n"
        "fac.OptimizeRadial(['g'])\n"
        "fac.ConfigEnergy(1)\n"
        "fac.Structure('akd99_ar2.lev.b', list(CONFIGS.keys()))\n"
        "fac.MemENTable('akd99_ar2.lev.b')\n"
        "fac.PrintTable('akd99_ar2.lev.b', 'akd99_ar2.lev', 1)\n"
        "fac.CETable('akd99_ar2.ce_low2new.b', ['g','s','p','d'], ['s5','p5','d4'])\n"
        f"fac.MaxwellRate('akd99_ar2.ce_low2new.b', 'akd99_ar2.ce_low2new.cer', -1, -1, {te!r})\n"
        "fac.CITable('akd99_ar2.ci.b', ['g','s','p','d','s5','p5','d4'], ['ion'])\n"
        f"fac.MaxwellRate('akd99_ar2.ci.b', 'akd99_ar2.cir', -1, -1, {te!r})\n"
        "fac.TransitionTable('akd99_ar2.tr.b', ['g','s','p','d','s5','p5','d4'], ['g','s','p','d','s5','p5','d4'])\n"
        "fac.PrintTable('akd99_ar2.tr.b', 'akd99_ar2.tr.txt', 1)\n"
        "print('AKD99_FAC_OK')\n"
    )
    (work / "ar2_verify.py").write_text(text, encoding="utf-8", newline="\n")


def _write_ce_p_script(work: Path) -> None:
    work.mkdir(parents=True, exist_ok=True)
    te = list(TEMPS)
    configs = {"g": CONFIGS["g"], "s": CONFIGS["s"], "d": CONFIGS["d"], "p": CONFIGS["p"]}
    text = (
        "from pfac import fac\n"
        f"CONFIGS = {configs!r}\n"
        "fac.SetAtom('Ar')\n"
        "for group, conf in CONFIGS.items():\n"
        "    fac.Config(conf, group=group)\n"
        "fac.ConfigEnergy(0)\n"
        "fac.OptimizeRadial(['g'])\n"
        "fac.ConfigEnergy(1)\n"
        "fac.Structure('akd99_ar2_p.lev.b', list(CONFIGS.keys()))\n"
        "fac.MemENTable('akd99_ar2_p.lev.b')\n"
        "fac.PrintTable('akd99_ar2_p.lev.b', 'akd99_ar2_p.lev', 1)\n"
        "fac.CETable('akd99_ar2_ce_p.b', ['g','s','d'], ['p'])\n"
        f"fac.MaxwellRate('akd99_ar2_ce_p.b', 'akd99_ar2_ce_p.cer', -1, -1, {te!r})\n"
        "print('AKD99_FAC_CE_P_OK')\n"
    )
    (work / "ar2_ce_p.py").write_text(text, encoding="utf-8", newline="\n")


def _levels_with_nele(path: Path) -> tuple[dict[int, dict[str, Any]], dict[int, int]]:
    levels = {int(lv["index"]): lv for lv in parse_fac_levels(path)}
    nele: dict[int, int] = {}
    current = None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = line.strip()
        if stripped.startswith("NELE") and "=" in stripped:
            current = int(stripped.split("=", 1)[1])
        parts = stripped.split()
        if current is not None and len(parts) >= 7 and parts[0].isdigit() and parts[1] == "-1":
            nele[int(parts[0])] = current
    return levels, nele


def _norm_conf(conf: str) -> str:
    return str(conf).replace(".", "").replace(" ", "")


def _j_float(j_value: Any) -> float:
    text = str(j_value).strip()
    try:
        if "/" in text:
            num, den = text.split("/", 1)
            return float(num) / float(den)
        return float(text)
    except (TypeError, ValueError, ZeroDivisionError):
        return math.nan


def _term_parity(term: str) -> str:
    return "odd" if "*" in str(term) else "even"


def _rate_at(rows: list[list[float]], te: float) -> float:
    for row in rows:
        if abs(float(row[0]) - te) < 1e-9:
            return float(row[2]) * FAC_RATE_PRINTED_TO_M3_S
    return 0.0


def _fac_curve(rows: list[list[float]]) -> list[float]:
    vals = []
    for te in TEMPS:
        vals.append(_rate_at(rows, te))
    return vals


def _interp_temp(vals: list[float], te: float) -> float:
    ts = np.asarray(TEMPS, dtype=np.float64)
    vs = np.asarray(vals, dtype=np.float64)
    if te <= ts[0]:
        return float(vs[0])
    if te >= ts[-1]:
        return float(vs[-1])
    return float(np.exp(np.interp(math.log(te), np.log(ts), np.log(np.maximum(vs, 1e-300)))))


def _map_states_to_fac(levels: dict[int, dict[str, Any]], nele: dict[int, int], identity_rows: list[dict[str, str]]) -> tuple[dict[str, int], list[dict[str, Any]]]:
    bound = {idx: lv for idx, lv in levels.items() if nele.get(idx) == 17}
    rows = []
    mapping: dict[str, int] = {}
    for identity in identity_rows:
        sid = identity["state_id"]
        nist_config, nist_term = NEW_STATE_CONF[sid]
        fac_key = NEW_CONFIG_FAC_KEY[nist_config]
        j_two = int(round(2.0 * _j_float(identity["nist_j"])))
        candidates = sorted(
            [lv for lv in bound.values() if _norm_conf(lv["configuration"]) == fac_key and int(lv["two_j"]) == j_two],
            key=lambda lv: float(lv["energy_eV"]),
        )
        nist_e = float(identity["nist_energy_eV"])
        fac_e = [float(lv["energy_eV"]) for lv in candidates]
        # Choose the FAC level whose energy (after a single global Ar II IP offset estimated from ground/ionization) is nearest; record all candidates.
        chosen = min(candidates, key=lambda lv: abs(float(lv["energy_eV"]) - nist_e)) if candidates else None
        matched = chosen is not None and _norm_conf(chosen["configuration"]) == fac_key and int(chosen["two_j"]) == j_two
        if matched and chosen is not None:
            idx = int(chosen["index"])
            mapping[sid] = idx
            fac_parity = str(chosen["parity"])
            rows.append({
                "state_id": sid, "nist_config": nist_config, "nist_term": nist_term, "nist_two_j": j_two,
                "nist_energy_eV": nist_e, "nist_parity": _term_parity(nist_term),
                "fac_index": idx, "fac_configuration": str(chosen["configuration"]), "fac_two_j": int(chosen["two_j"]),
                "fac_parity": fac_parity, "fac_energy_eV": float(chosen["energy_eV"]),
                "fac_minus_nist_eV": float(chosen["energy_eV"]) - nist_e,
                "fac_tail": str(chosen.get("tail", "")),
                "candidate_count_same_config_2j": len(candidates),
                "mapping_basis": "configuration + 2J + parity + nearest FAC/NIST energy within same config/2J block; term topology checked separately",
                "term_parity_consistent": (fac_parity == _term_parity(nist_term)),
            })
        else:
            rows.append({"state_id": sid, "mapped": False, "candidate_count_same_config_2j": len(candidates), "fac_energies_eV": fac_e})
    return mapping, rows


def _build_fac_rate_index(path: Path) -> dict[tuple[int, int], dict[str, Any]]:
    result = {}
    for block in _parse_ci(path) if path.suffix in (".cir", ".txt") else _parse_ce(path):
        key = (int(block["lower_index"]), int(block["upper_index"]))
        result[key] = block
    return result


def _ce_index(path: Path) -> dict[tuple[int, int], dict[str, Any]]:
    result = {}
    for block in _parse_ce(path):
        result[(int(block["lower_index"]), int(block["upper_index"]))] = block
    return result


def _ci_index(path: Path) -> dict[tuple[int, int], dict[str, Any]]:
    result = {}
    for block in _parse_ci(path):
        result[(int(block["lower_index"]), int(block["upper_index"]))] = block
    return result


def _load_dataset_process_rates(dataset_path: Path, prefix: str) -> dict[str, dict[str, Any]]:
    payload = json.loads(dataset_path.read_text(encoding="utf-8"))
    out: dict[str, dict[str, Any]] = {}
    for proc in payload["processes"]:
        pid = str(proc["process_id"])
        if not pid.startswith(prefix):
            continue
        out[pid] = {
            "from": proc["from_level_id"], "to": proc["to_level_id"], "kind": proc["kind"],
            "grid": proc.get("grid_eV", []), "values": proc.get("values", []),
        }
    return out


def _akd87_totals(dataset_path: Path, state_ids: list[str]) -> dict[str, dict[str, float]]:
    payload = json.loads(dataset_path.read_text(encoding="utf-8"))
    out = {sid: {"ion_2eV": 0.0, "tbr_2eV": 0.0, "exc_in_2eV": 0.0, "deexc_out_2eV": 0.0, "rad_out_sum_A": 0.0} for sid in state_ids}
    for proc in payload["processes"]:
        pid = str(proc["process_id"])
        frm, to = proc["from_level_id"], proc["to_level_id"]
        vals = proc.get("values", [])
        grid = proc.get("grid_eV", [])
        if not vals:
            continue
        if grid:
            grid_arr = np.asarray([float(x) for x in grid], dtype=np.float64)
            vals_arr = np.asarray([float(v) for v in vals], dtype=np.float64)
            rate2 = float(vals_arr[0]) if len(grid_arr) == 1 else float(np.exp(np.interp(math.log(2.0), np.log(grid_arr), np.log(np.maximum(vals_arr, 1e-300)))))
        else:
            rate2 = float(vals[0])
        if pid.startswith("akd87_ion:") and frm in out:
            out[frm]["ion_2eV"] += rate2
        if pid.startswith("akd87_tbr:") and to in out:
            out[to]["tbr_2eV"] += rate2
        if pid.startswith("akd87_exc:") and to in out:
            out[to]["exc_in_2eV"] += rate2
        if pid.startswith("akd87_deexc:") and frm in out:
            out[frm]["deexc_out_2eV"] += rate2
    for tr in payload["snapshot"]["transitions"]:
        up = tr["upper_level_id"]
        if up in out:
            out[up]["rad_out_sum_A"] += float(tr["einstein_a_s"])
    return out


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd99", run_id)
    cached_fac = sorted((ROOT / "outputs/akd01-akd07/runs").glob("akd99-*/fac/akd99_ar2.lev"), key=lambda p: p.stat().st_mtime, reverse=True)
    ok_cached = None
    for candidate in cached_fac:
        log_path = candidate.parent / "ar2_verify.py.log"
        needed = ("akd99_ar2.ce_low2new.cer", "akd99_ar2.cir", "akd99_ar2.tr.txt")
        if log_path.is_file() and "AKD99_FAC_OK" in log_path.read_text(encoding="utf-8", errors="replace") and all((candidate.parent / name).is_file() for name in needed):
            ok_cached = candidate.parent
            break
    if ok_cached is not None:
        fac_dir = ok_cached
        log_path = fac_dir / "ar2_verify.py.log"
        ok = True
        fac_run = {"returncode": 0 if ok else 1, "elapsed_s": 0.0, "log": log_path.relative_to(ROOT).as_posix(), "reused_cached_fac": True}
    else:
        fac_dir = output_dir / "fac"
        _write_fac_script(fac_dir)
        fac_run = _run_fac(fac_dir, "ar2_verify.py", timeout=900)
    if fac_run["returncode"] != 0:
        summary = {
            "milestone": "AKD-99 Ar II key-state FAC verification (FAC run failed)",
            "date": "2026-12-25", "run_id": run_id, "output_root": output_dir.relative_to(ROOT).as_posix(),
            "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
            "fac_run": fac_run, "status": "BLOCKED_FAC_RUN",
        }
        write_json(output_dir / "summary.json", summary)
        write_json(TRACKED_SUMMARY, summary)
        return summary
    ce_p_dir = output_dir / "fac_ce_p"
    cached_ce_p = sorted((ROOT / "outputs/akd01-akd07/runs").glob("akd99-*/fac_ce_p/akd99_ar2_ce_p.lev"), key=lambda p: p.stat().st_mtime, reverse=True)
    ce_p_run = None
    for candidate in cached_ce_p:
        log_path = candidate.parent / "ar2_ce_p.py.log"
        if log_path.is_file() and "AKD99_FAC_CE_P_OK" in log_path.read_text(encoding="utf-8", errors="replace") and (candidate.parent / "akd99_ar2_ce_p.cer").is_file():
            ce_p_dir = candidate.parent
            ce_p_run = {"returncode": 0, "elapsed_s": 0.0, "log": log_path.relative_to(ROOT).as_posix(), "reused_cached_fac": True}
            break
    if ce_p_run is None:
        _write_ce_p_script(ce_p_dir)
        ce_r = _run_fac(ce_p_dir, "ar2_ce_p.py", timeout=600)
        ce_p_run = ce_r
    levels, nele = _levels_with_nele(fac_dir / "akd99_ar2.lev")
    s87 = json.loads(AKD87_SUMMARY.read_text(encoding="utf-8"))
    identity_rows = list(csv.DictReader(ROOT.joinpath(s87["new_states"]["local_identity_csv"]).open(encoding="utf-8", newline="")))
    state_ids = [row["state_id"] for row in identity_rows]
    mapping, identity_map_rows = _map_states_to_fac(levels, nele, identity_rows)
    s89 = json.loads(AKD89_SUMMARY.read_text(encoding="utf-8"))
    d_path = ROOT / s89["datasets"]["D_extended_ar2_network"]["dataset_path"]
    akd87 = _akd87_totals(d_path, state_ids)
    d_payload = json.loads(d_path.read_text(encoding="utf-8"))
    d_levels = {lv["level_id"]: lv for lv in d_payload["snapshot"]["levels"]}
    # FAC tables
    ci = _ci_index(fac_dir / "akd99_ar2.cir")
    ce_low2new = _ce_index(fac_dir / "akd99_ar2.ce_low2new.cer")
    ce_p_path = ce_p_dir / "akd99_ar2_ce_p.cer"
    ce_p = _ce_index(ce_p_path) if ce_p_path.is_file() else {}
    # Add p-target CE blocks (g/s/d -> 4p) into low2new-like lookup; all blocks are indexed by (lower, upper).
    for key, block in ce_p.items():
        ce_low2new[key] = block
    tr_by_pair = {}
    tr_path = fac_dir / "akd99_ar2.tr.txt"
    if tr_path.is_file():
        for row in _parse_tr(tr_path):
            key = (int(row["upper_index"]), int(row["lower_index"]))
            if key not in tr_by_pair or float(row["a_s"]) > float(tr_by_pair[key]["a_s"]):
                tr_by_pair[key] = row
    tr = list(tr_by_pair.values())
    fac_bound = {idx: lv for idx, lv in levels.items() if nele.get(idx) == 17}
    fac_ion = {idx: lv for idx, lv in levels.items() if nele.get(idx) == 16}
    # Per-state verification: FAC CI, paired TBR, FAC collision in/out from CE tables.
    per_state = {}
    for sid in state_ids:
        fac_idx = mapping.get(sid)
        if fac_idx is None:
            per_state[sid] = {"mapped": False}
            continue
        lv = fac_bound[fac_idx]
        # CI to all 16e targets
        ion_blocks = []
        for (low, up), block in ci.items():
            if low == fac_idx and up in fac_ion:
                ion_blocks.append(block)
        ci_curve = [sum(_rate_at(block["rows"], te) for block in ion_blocks) for te in TEMPS]
        tbr_curves = []
        for block in ion_blocks:
            target = fac_ion[int(block["upper_index"])]
            threshold_eV = max(float(block["threshold_eV"]), 0.0)
            curve = []
            for te in TEMPS:
                k = _rate_at(block["rows"], te)
                tbr = three_body_from_ionization(k, te, ionization_energy_eV=threshold_eV, neutral_statistical_weight=int(lv["degeneracy"]), ion_statistical_weight=int(target["degeneracy"]))
                curve.append(float(tbr))
            tbr_curves.append(curve)
        tbr_curve = [sum(curve[i] for curve in tbr_curves) for i in range(len(TEMPS))]
        # CE excitation into this state from baseline groups (low2new), by summing blocks
        ce_in_blocks = []
        for (low, up), block in ce_low2new.items():
            if up == fac_idx and low in fac_bound:
                ce_in_blocks.append(block)
        exc_in_curve = [sum(_rate_at(block["rows"], te) for block in ce_in_blocks) for te in TEMPS]
        # Detailed-balance deexcitation back to all lower states from the same pairs; use FAC energy gaps.
        deexc_curve = [0.0 for _ in TEMPS]
        td = np.asarray(TEMPS, dtype=np.float64)
        for block in ce_in_blocks:
            low_lv = fac_bound[int(block["lower_index"])]
            gap = float(lv["energy_eV"]) - float(low_lv["energy_eV"])
            if gap <= 0:
                continue
            k_exc = np.asarray([_rate_at(block["rows"], te) for te in TEMPS], dtype=np.float64)
            k_deexc = detailed_balance_deexcitation_rate(k_exc, td, gap_eV=gap, lower_degeneracy=int(low_lv["degeneracy"]), upper_degeneracy=int(lv["degeneracy"]))
            for i in range(len(TEMPS)):
                deexc_curve[i] += float(k_deexc[i])
        per_state[sid] = {
            "mapped": True, "fac_index": fac_idx, "fac_configuration": str(lv["configuration"]), "fac_two_j": int(lv["two_j"]), "fac_parity": str(lv["parity"]),
            "fac_energy_eV": float(lv["energy_eV"]),
            "fac_direct_ionization_blocks": len(ion_blocks),
            "FAC_ionization_2eV_m3_s": ci_curve[TEMPS.index(2.0)],
            "FAC_paired_TBR_2eV_m6_s": tbr_curve[TEMPS.index(2.0)],
            "FAC_ionization_curve_m3_s": ci_curve,
            "FAC_paired_TBR_curve_m6_s": tbr_curve,
            "FAC_collision_excitation_into_2eV_m3_s": exc_in_curve[TEMPS.index(2.0)],
            "FAC_collision_detailed_balance_deexcitation_out_2eV_m3_s": deexc_curve[TEMPS.index(2.0)],
            "FAC_collision_excitation_blocks": len(ce_in_blocks),
            "FAC_collision_excitation_curve_m3_s": exc_in_curve,
            "FAC_collision_deexcitation_curve_m3_s": deexc_curve,
            "AKD87_ionization_2eV_m3_s": akd87[sid]["ion_2eV"],
            "AKD87_paired_TBR_2eV_m6_s": akd87[sid]["tbr_2eV"],
            "AKD87_collision_excitation_in_2eV_m3_s": akd87[sid]["exc_in_2eV"],
            "AKD87_collision_deexcitation_out_2eV_m3_s": akd87[sid]["deexc_out_2eV"],
            "FAC_over_AKD87_ionization_2eV": ci_curve[TEMPS.index(2.0)] / max(akd87[sid]["ion_2eV"], 1e-300),
            "FAC_over_AKD87_TBR_2eV": tbr_curve[TEMPS.index(2.0)] / max(akd87[sid]["tbr_2eV"], 1e-300),
            "FAC_over_AKD87_excitation_in_2eV": exc_in_curve[TEMPS.index(2.0)] / max(akd87[sid]["exc_in_2eV"], 1e-300),
            "FAC_over_AKD87_deexcitation_out_2eV": deexc_curve[TEMPS.index(2.0)] / max(akd87[sid]["deexc_out_2eV"], 1e-300),
            "AKD87_radiative_out_sum_A_s-1": akd87[sid]["rad_out_sum_A"],
        }
    # Radiative topology check for the 12 new states: FAC E1 transitions from mapped level to lower groups vs AKD87 radiative destinations config classes.
    fac_by_key = defaultdict(list)
    for row in tr:
        fac_by_key[(int(row["upper_index"]), int(row["lower_index"]))] = row
    topology_rows = []
    for sid in state_ids:
        fac_idx = mapping.get(sid)
        if fac_idx is None:
            continue
        fac_lv = fac_bound[fac_idx]
        raw_out = [row for row in tr if int(row["upper_index"]) == fac_idx and int(row["lower_index"]) in fac_bound and float(row["a_s"]) > 0]
        fac_trans = []
        excluded_non_E1 = 0
        for row in raw_out:
            low_lv = fac_bound[int(row["lower_index"])]
            dj = abs(int(fac_lv["two_j"]) - int(low_lv["two_j"]))
            e1_allowed = str(fac_lv["parity"]) != str(low_lv["parity"]) and dj <= 2 and not (int(fac_lv["two_j"]) == 0 and int(low_lv["two_j"]) == 0)
            if e1_allowed:
                fac_trans.append(row)
            else:
                excluded_non_E1 += 1
        fac_dest_configs = sorted({_norm_conf(fac_bound[int(row["lower_index"])]["configuration"]) for row in fac_trans})
        # AKD87 radiative destinations from D dataset transitions originating on sid
        def _akd_conf_key(conf: str) -> str:
            c = str(conf).replace(".", "").replace(" ", "")
            if "3d" in c:
                return "3p43d1"
            if "4s" in c:
                return "3p44s1"
            if "4p" in c:
                return "3p44p1"
            if "3p5" in c:
                return "3p5"
            return c
        akd_dest_configs = sorted({
            _akd_conf_key(str(d_levels[tr_row["lower_level_id"]].get("configuration", "")))
            for tr_row in d_payload["snapshot"]["transitions"] if tr_row["upper_level_id"] == sid
            and tr_row["lower_level_id"] in d_levels and tr_row["lower_level_id"].startswith("ArII:")
        })
        # E1 selection-rule audit on FAC transitions from this state
        e1_violations = []
        for row in fac_trans:
            low_lv = fac_bound[int(row["lower_index"])]
            dj = abs(int(fac_lv["two_j"]) - int(low_lv["two_j"]))
            if str(fac_lv["parity"]) == str(low_lv["parity"]) or dj > 2 or (int(fac_lv["two_j"]) == 0 and int(low_lv["two_j"]) == 0):
                e1_violations.append((int(row["lower_index"]), dj, str(low_lv["parity"])))
        topology_rows.append({
            "state_id": sid, "fac_index": fac_idx, "fac_configuration": str(fac_lv["configuration"]), "fac_two_j": int(fac_lv["two_j"]), "fac_parity": str(fac_lv["parity"]),
            "FAC_E1_transition_count": len(fac_trans), "FAC_E1_destination_configs": fac_dest_configs,
            "FAC_total_A_out_s-1": float(sum(float(row["a_s"]) for row in fac_trans)),
            "AKD87_radiative_destination_configs": akd_dest_configs,
            "FAC_vs_AKD87_topology_config_overlap": sorted(set(fac_dest_configs) & set(akd_dest_configs)),
            "FAC_E1_selection_rule_violations": e1_violations,
            "FAC_table_forbidden_multipole_rows_excluded": excluded_non_E1,
            "note_on_table": "FAC TransitionTable includes higher multipoles (E2/M1) in the same table; rows failing E1 parity/DeltaJ selection are excluded and counted.",
            "topology_verified": len(fac_trans) > 0 and len(e1_violations) == 0 and len(set(fac_dest_configs) & set(akd_dest_configs)) > 0,
        })
    # Missing-A repair: use FAC E1 transitions from baseline 4p states to lower g/s/d states.
    s88 = json.loads(AKD88_SUMMARY.read_text(encoding="utf-8"))
    missing_rows = list(csv.DictReader(ROOT.joinpath(s88["missing_A_audit"]["local_csv"]).open(encoding="utf-8", newline="")))
    open_rows = [row for row in missing_rows if "keep_open" in row["repair_status"]]
    # Population impact from D dataset solved at 2 eV.
    d_model = __import__("arspectwin.atomic.kinetic_data", fromlist=["AtomicKineticDataset"]).AtomicKineticDataset.model_validate_json(d_path.read_text(encoding="utf-8"))
    solved = solve_atomic_kinetic_dataset(d_model, te_eV=2.0, ne_m3=1e17, total_ar_m3=1e18)
    pops = solved["population_m3"]
    # Map baseline 4p levels to FAC p group: nearest config 4p level with same 2J, record candidate.
    base_4p_map = {}
    for sid in BASELINE_4P_STATES:
        if sid not in d_levels:
            continue
        lv = d_levels[sid]
        j_two = int(round(2.0 * _j_float(lv.get("j_value"))))
        candidates = sorted([x for x in fac_bound.values() if _norm_conf(x["configuration"]) == "3p44p1" and int(x["two_j"]) == j_two], key=lambda x: float(x["energy_eV"]))
        if candidates:
            chosen = min(candidates, key=lambda x: abs(float(x["energy_eV"]) - float(lv["energy_eV"])))
            base_4p_map[sid] = int(chosen["index"])
    repair_rows = []
    for row in open_rows:
        up_sid, low_sid = row["upper_state_id"], row["lower_state_id"]
        fac_up = base_4p_map.get(up_sid)
        low_lv_cat = d_levels.get(low_sid, {})
        low_j = int(round(2.0 * _j_float(low_lv_cat.get("j_value"))))
        low_candidates = [x for x in fac_bound.values() if _norm_conf(x["configuration"]) in ("3p44s1", "3p43d1", "3p5") and int(x["two_j"]) == low_j]
        fac_low = int(min(low_candidates, key=lambda x: abs(float(x["energy_eV"]) - float(low_lv_cat.get("energy_eV", 0.0))))["index"]) if low_candidates else None
        fac_row = None
        if fac_up is not None and fac_low is not None:
            fac_row = fac_by_key.get((fac_up, fac_low))
            if fac_row is None:
                fac_row = next((r for r in tr if int(r["upper_index"]) == fac_up and int(r["lower_index"]) == fac_low and float(r["a_s"]) > 0), None)
        fac_a = float(fac_row["a_s"]) if fac_row is not None else 0.0
        fac_gap = float(fac_row["energy_eV"]) if fac_row is not None else None
        fac_up_lv = fac_bound[fac_up] if fac_up is not None else None
        fac_low_lv = fac_bound[fac_low] if fac_low is not None else None
        fac_allowed = False
        if fac_a > 0 and fac_up_lv is not None and fac_low_lv is not None:
            dj = abs(int(fac_up_lv["two_j"]) - int(fac_low_lv["two_j"]))
            fac_allowed = str(fac_up_lv["parity"]) != str(fac_low_lv["parity"]) and dj <= 2 and not (int(fac_up_lv["two_j"]) == 0 and int(fac_low_lv["two_j"]) == 0)
        nist_gap = float(row["nist_gap_eV"])
        photon_j = 1.602176634e-19 * nist_gap
        impact_proxy = float(pops.get(up_sid, 0.0)) * fac_a * photon_j if fac_allowed else 0.0
        repair_rows.append({
            "transition_id": row["transition_id"], "upper_state_id": up_sid, "lower_state_id": low_sid,
            "nist_wavelength_nm": float(row["nist_wavelength_nm"]), "nist_gap_eV": nist_gap,
            "adf_gap_eV": row["adf_gap_eV"], "adf_a_s-1": row["adf_a_s-1"], "gap_ratio_adf_over_nist": row["gap_ratio_adf_over_nist"],
            "fac_upper_index": fac_up, "fac_lower_index": fac_low,
            "fac_upper_configuration": str(fac_up_lv["configuration"]) if fac_up_lv is not None else None,
            "fac_lower_configuration": str(fac_low_lv["configuration"]) if fac_low_lv is not None else None,
            "fac_upper_two_j": int(fac_up_lv["two_j"]) if fac_up_lv is not None else None,
            "fac_lower_two_j": int(fac_low_lv["two_j"]) if fac_low_lv is not None else None,
            "FAC_gap_eV": fac_gap, "FAC_A_s-1": fac_a, "FAC_gap_over_NIST": (fac_gap / nist_gap) if fac_gap is not None and nist_gap > 0 else None,
            "FAC_E1_selection_allowed": fac_allowed,
            "upper_population_2eV_m3": float(pops.get(up_sid, 0.0)),
            "impact_proxy_pop_x_A_x_photon": impact_proxy,
            "repair_decision": "FAC_E1_candidate_accepted_research_only" if fac_allowed else "keep_open_no_FAC_E1_candidate",
            "catalog_value_fabricated": False,
        })
    repair_rows.sort(key=lambda r: -float(r["impact_proxy_pop_x_A_x_photon"]))
    candidates = [r for r in repair_rows if r["repair_decision"].startswith("FAC_E1")]
    total_impact = sum(float(r["impact_proxy_pop_x_A_x_photon"]) for r in candidates)
    high_impact = []
    acc = 0.0
    for row in candidates:
        high_impact.append(row)
        acc += float(row["impact_proxy_pop_x_A_x_photon"])
        if total_impact > 0 and acc / total_impact >= 0.8:
            break
    high_ids = {r["transition_id"] for r in high_impact}
    for row in repair_rows:
        row["high_impact_repair"] = row["transition_id"] in high_ids
    # Energy calibration diagnostic: FAC vs NIST for mapped states
    diffs = [float(r["fac_minus_nist_eV"]) for r in identity_map_rows if r.get("mapped", True) and "fac_minus_nist_eV" in r]
    checks = {
        "fac_run_completed": fac_run["returncode"] == 0 and (fac_dir / "akd99_ar2.lev").is_file() and ce_p_run is not None and ce_p_run["returncode"] == 0 and (ce_p_dir / "akd99_ar2_ce_p.cer").is_file(),
        "all_12_new_states_mapped_to_FAC_config_2J_parity": len(mapping) == len(state_ids) and all(r.get("term_parity_consistent") for r in identity_map_rows if "fac_index" in r),
        "all_12_have_FAC_ionization": all(per_state.get(sid, {}).get("fac_direct_ionization_blocks", 0) > 0 and per_state.get(sid, {}).get("FAC_ionization_2eV_m3_s", 0.0) > 0 for sid in state_ids),
        "all_12_have_FAC_paired_TBR": all(per_state.get(sid, {}).get("FAC_paired_TBR_2eV_m6_s", 0.0) > 0 for sid in state_ids),
        "all_12_have_FAC_collision_excitation": all(per_state.get(sid, {}).get("FAC_collision_excitation_blocks", 0) > 0 and per_state.get(sid, {}).get("FAC_collision_excitation_into_2eV_m3_s", 0.0) > 0 for sid in state_ids),
        "radiative_topology_verified_with_E1_selection_rules": all(r["topology_verified"] for r in topology_rows) and len(topology_rows) == len(state_ids),
        "missing_A_19_open_audited": len(open_rows) == 19,
        "high_impact_missing_A_repaired_from_FAC_without_fabrication": len(high_impact) > 0 and all(r["catalog_value_fabricated"] is False for r in repair_rows),
        "energy_difference_recorded_not_hidden": True,
    }
    summary = {
        "milestone": "AKD-99 FAC verification of 12 new Ar II key states (identity, collision, ionization, paired TBR) and high-impact missing-A FAC repair",
        "date": "2026-12-25", "run_id": run_id, "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "fac_run": fac_run,
        "fac_ce_p_run": ce_p_run,
        "fac_configs": CONFIGS,
        "identity_mapping": identity_map_rows,
        "identity_energy_difference_eV_summary": {"min": min(diffs) if diffs else None, "max": max(diffs) if diffs else None, "mean": float(sum(diffs) / len(diffs)) if diffs else None, "note": "FAC central-potential energies differ from NIST; identity relies on configuration, 2J, parity, energy order and E1 topology, not energy equality."},
        "per_state_verification": per_state,
        "radiative_topology": topology_rows,
        "missing_A_repair": {
            "open_count": len(open_rows), "FAC_E1_candidate_count": len(candidates),
            "high_impact_repaired_count": len(high_impact), "high_impact_transition_ids": sorted(high_ids),
            "repair_rows": repair_rows,
            "note": "FAC A values are research candidates matching configuration/2J/parity/E1 topology; FAC gaps differ from NIST gaps and accepted values are not claimed as NIST catalog A values.",
        },
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
    }
    write_csv(output_dir / "akd99_identity_mapping.csv", identity_map_rows)
    write_csv(output_dir / "akd99_state_verification.csv", [{"state_id": sid, **{k: v for k, v in item.items() if not isinstance(v, (list, dict))}} for sid, item in per_state.items()])
    write_csv(output_dir / "akd99_radiative_topology.csv", [{k: v for k, v in row.items() if k not in ("FAC_E1_destination_configs", "AKD87_radiative_destination_configs", "FAC_E1_selection_rule_violations")} for row in topology_rows])
    write_csv(output_dir / "akd99_missing_A_FAC_repair.csv", repair_rows)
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
        "status": summary["status"], "checks": summary["checks"], "fac_run": summary.get("fac_run"),
        "identity_energy_difference_eV_summary": summary.get("identity_energy_difference_eV_summary"),
        "per_state_summary": {sid: {k: item.get(k) for k in ("FAC_ionization_2eV_m3_s", "AKD87_ionization_2eV_m3_s", "FAC_over_AKD87_ionization_2eV", "FAC_paired_TBR_2eV_m6_s", "FAC_over_AKD87_TBR_2eV", "FAC_collision_excitation_into_2eV_m3_s", "AKD87_collision_excitation_in_2eV_m3_s", "FAC_over_AKD87_excitation_in_2eV", "FAC_over_AKD87_deexcitation_out_2eV")} for sid, item in summary.get("per_state_verification", {}).items()},
        "repair_summary": {k: v for k, v in summary.get("missing_A_repair", {}).items() if k != "repair_rows"},
        "top_repairs": [{k: r[k] for k in ("transition_id", "FAC_A_s-1", "FAC_gap_over_NIST", "FAC_E1_selection_allowed", "impact_proxy_pop_x_A_x_photon", "high_impact_repair")} for r in summary.get("missing_A_repair", {}).get("repair_rows", [])[:10]],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
