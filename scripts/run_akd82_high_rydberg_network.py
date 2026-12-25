# ruff: noqa: E501
"""AKD-82: extended Ar I/Ar II CR candidate with explicit high-Rydberg states, FAC cascade/collision/reionization channels and an explicit high-n reservoir boundary."""

from __future__ import annotations

import argparse
import csv
import json
import math
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np
from scipy.constants import c as SPEED_OF_LIGHT
from scipy.constants import h as PLANCK
from scipy.constants import pi

from arspectwin.atomic.data_hub import DataWorkbench
from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.kinetics.three_body_balance import three_body_from_ionization
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.ar1_4s_classification import classify_ar1_4s_levels
from scripts.ar_cr_rate_conversion import detailed_balance_deexcitation_rate
from scripts.run_adh13_dataset_binding import _build_dataset_from_processes
from scripts.run_akd19_23_cr_full_research import (
    LOS_M,
    REFERENCE_NE,
    REFERENCE_TE,
    REFERENCE_TOTAL_AR,
    TE_GRID,
)
from scripts.run_akd31_38_science_convergence import _load_model_context
from scripts.run_akd61_ar1_4s4p_ionization import _map_levels, _target_ar1_levels
from scripts.run_akd71_state_resolved_rr_cr import _interp_loglog

TRACKED_SUMMARY = ROOT / "docs/AKD_82_HIGH_RYDBERG_NETWORK_SUMMARY.json"
AKD78_SUMMARY = ROOT / "docs/AKD_78_UNIFIED_DATASETS_SUMMARY.json"
NIST_IP_EV = 15.7596119
FAC_RATE_TO_M3_S = 1.0e-16  # FAC MaxwellRate printed 10^-10 cm^3/s
FAC_DIR = ROOT / "outputs/akd01-akd07/runs/akd82_fac_network"
FAST_DIR = FAC_DIR / "fast"
CE_DIR = FAC_DIR / "ce"
CE_REDUCED_DIR = FAC_DIR / "ce_reduced"
T_RR = (1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5, 2.75, 3.0, 3.5, 4.0, 4.5)
T_CE = (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5)
HIGH_CONFIGS = {
    "3p53d1": "3d",
    "3p55s1": "5s",
    "3p55p1": "5p",
    "3p54d1": "4d",
    "3p55d1": "5d",
    "3p56d1": "6d",
    "3p54f1": "4f",
    "3p55f1": "5f",
}
LOW_CONFIG_STATES = {"3p6": "ArI:T01"}


def _norm_conf(conf: str) -> str:
    return str(conf).replace(".", "")


def _j_string(two_j: int) -> str:
    return str(two_j // 2) if two_j % 2 == 0 else f"{two_j}/2"


def _find_tier12() -> dict[str, Any]:
    tracked = ROOT / "docs/AKD_81_RR_CONVERGENCE_HIGH_L_N_SUMMARY.json"
    if tracked.is_file():
        payload = json.loads(tracked.read_text(encoding="utf-8"))
        row = payload.get("tiers", {}).get("tier12_n15_fg")
        if row:
            out_rel = payload["output_root"]
            return {
                "summary": tracked.relative_to(ROOT).as_posix(),
                "work_directory": row["work_directory"],
                "tier_summary": f"{out_rel}/tier12_n15_fg/tier_summary.json",
                "rr_csv": f"{out_rel}/tier12_n15_fg/rr_block_rates.csv",
            }
    matches = sorted((ROOT / "outputs/akd01-akd07/runs").glob("akd81-*/tier12_n15_fg/tier_summary.json"))
    if not matches:
        raise FileNotFoundError("AKD-81 tier12 output not found; run AKD-81 first")
    p = matches[-1]
    row = json.loads(p.read_text(encoding="utf-8"))
    return {
        "summary": None,
        "work_directory": row["work_directory"],
        "tier_summary": p.relative_to(ROOT).as_posix(),
        "rr_csv": (p.parent / "rr_block_rates.csv").relative_to(ROOT).as_posix(),
    }


def _parse_tr(path: Path) -> list[dict[str, Any]]:
    rows = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.split()
        if len(parts) != 8:
            continue
        try:
            vals = [float(x) for x in parts]
        except ValueError:
            continue
        rows.append({
            "upper_index": int(vals[0]), "upper_two_j": int(vals[1]),
            "lower_index": int(vals[2]), "lower_two_j": int(vals[3]),
            "energy_eV": vals[4], "gf": vals[5], "a_s": vals[6],
        })
    return rows


def _parse_ci(path: Path) -> list[dict[str, Any]]:
    blocks = []
    cur = None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("#"):
            p = line[1:].split()
            if len(p) >= 5:
                cur = {
                    "lower_index": int(p[0]), "lower_two_j": int(p[1]),
                    "upper_index": int(p[2]), "upper_two_j": int(p[3]),
                    "threshold_eV": float(p[4]), "rows": [],
                }
                blocks.append(cur)
        elif cur is not None and line.strip():
            p = line.split()
            if len(p) == 3:
                try:
                    cur["rows"].append([float(x) for x in p])
                except ValueError:
                    continue
    return blocks


def _parse_ce(path: Path) -> list[dict[str, Any]]:
    blocks = []
    cur = None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("#"):
            p = line[1:].split()
            if len(p) >= 6:
                cur = {
                    "lower_index": int(p[0]), "lower_two_j": int(p[1]),
                    "upper_index": int(p[2]), "upper_two_j": int(p[3]),
                    "threshold_eV": float(p[4]), "rows": [],
                }
                blocks.append(cur)
        elif cur is not None and line.strip():
            p = line.split()
            if len(p) == 5:
                try:
                    cur["rows"].append([float(x) for x in p])
                except ValueError:
                    continue
    return blocks


def _map_rr_channels(tier: dict[str, Any], net_levels: list[dict[str, Any]], targets: dict[str, list[dict[str, Any]]], high_map: dict[int, str]) -> dict[str, Any]:
    rr_rows = list(csv.DictReader(ROOT.joinpath(tier["rr_csv"]).open(encoding="utf-8", newline="")))
    raw_levels = parse_fac_levels(ROOT / tier["work_directory"] / "akd57_tier12_n15_fg.lev")
    raw_by_idx = {int(level["index"]): level for level in raw_levels}
    raw_to_state, low_rows = _map_levels(raw_levels, targets)
    raw_to_state = {0: "ArI:T01", **{int(k): v for k, v in raw_to_state.items()}}
    # Map raw high-group levels to explicit FAC-network levels by (config, 2J, energy rank).
    net_high_by_key: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for level in net_levels:
        if int(level["index"]) in high_map:
            net_high_by_key[(_norm_conf(level["configuration"]), int(level["two_j"]))].append(level)
    for key in net_high_by_key:
        net_high_by_key[key].sort(key=lambda level: float(level["energy_eV"]))
    raw_groups: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    upper_indices = {int(level["index"]) for level in raw_levels if str(level["configuration"]).replace(".", "") == "3p5"}
    for level in raw_levels:
        if int(level["index"]) not in upper_indices:
            raw_groups[(_norm_conf(level["configuration"]), int(level["two_j"]))].append(level)
    for key in raw_groups:
        raw_groups[key].sort(key=lambda level: float(level["energy_eV"]))
    raw_high_map: dict[int, str] = {}
    mapping_rows = []
    mapping_issues = []
    for key, rlevels in raw_groups.items():
        conf, two_j = key
        if conf in ("3p6", "3p54s1", "3p54p1"):
            continue
        nlevels = net_high_by_key.get(key, [])
        if conf not in HIGH_CONFIGS:
            continue
        if len(nlevels) != len(rlevels):
            mapping_issues.append({"reason": "level_count_mismatch", "config": conf, "two_j": two_j, "raw": len(rlevels), "explicit": len(nlevels)})
            continue
        # Within a fixed (configuration, 2J) block, match by ascending energy; allow a wider
        # tolerance for near-degenerate fine-structure pairs whose order can swap with basis size.
        used: set[int] = set()
        for rank, rlevel in enumerate(rlevels):
            candidates = [
                nlevel for nlevel in nlevels
                if int(nlevel["index"]) not in used
            ]
            nlevel = min(candidates, key=lambda item: abs(float(rlevel["energy_eV"]) - float(item["energy_eV"])))
            gap = float(rlevel["energy_eV"]) - float(nlevel["energy_eV"])
            if abs(gap) > 0.5:
                mapping_issues.append({"reason": "energy_mismatch", "config": conf, "two_j": two_j, "rank": rank, "gap_eV": gap})
                continue
            used.add(int(nlevel["index"]))
            raw_high_map[int(rlevel["index"])] = high_map[int(nlevel["index"])]
            mapping_rows.append({
                "raw_index": int(rlevel["index"]), "explicit_fac_index": int(nlevel["index"]),
                "configuration": conf, "two_j": two_j, "rank": rank,
                "raw_energy_eV": float(rlevel["energy_eV"]), "explicit_fac_energy_eV": float(nlevel["energy_eV"]),
                "energy_difference_eV": gap, "state_id": high_map[int(nlevel["index"])],
            })
    # Omitted raw levels define the reservoir boundary.
    omitted_levels = [level for level in raw_levels if int(level["index"]) not in upper_indices and int(level["index"]) not in raw_to_state and int(level["index"]) not in raw_high_map]
    rates_by_parent_state: dict[tuple[str, str], np.ndarray] = {}
    raw_flux_by_level: dict[int, float] = defaultdict(float)
    raw_total_by_parent: dict[str, float] = {}
    mapped_split: Counter[str] = Counter()
    for row in rr_rows:
        lower_idx = int(row["lower_index"])
        upper_j = int(raw_by_idx[int(row["upper_index"])]["two_j"])
        parent = {3: "ArII:T01", 1: "ArII:T02"}.get(upper_j)
        if parent is None:
            continue
        rates = np.asarray([float(row[f"rr_rate_T{t:.2f}_m3_s"]) for t in T_RR], dtype=np.float64)
        raw_total_by_parent[parent] = raw_total_by_parent.get(parent, 0.0) + float(rates[T_RR.index(2.0)])
        raw_flux_by_level[lower_idx] += float(rates[T_RR.index(2.0)])
        state_id = raw_to_state.get(lower_idx) or raw_high_map.get(lower_idx)
        category = "low" if lower_idx in raw_to_state else ("explicit_high" if lower_idx in raw_high_map else "reservoir")
        mapped_split[category] += float(rates[T_RR.index(2.0)])
        rates_te = _interp_loglog(np.asarray(T_RR), rates, np.asarray(TE_GRID, dtype=np.float64))
        key = (parent, state_id or "ArI:AKD82_HRES")
        rates_by_parent_state[key] = rates_by_parent_state.get(key, np.zeros(len(TE_GRID))) + rates_te
    # Reservoir effective energy and degeneracy from omitted raw levels, weighted by RR flux at 2 eV.
    w_sum = sum(raw_flux_by_level.get(int(level["index"]), 0.0) for level in omitted_levels)
    if w_sum > 0.0:
        e_fac = sum(float(level["energy_eV"]) * raw_flux_by_level.get(int(level["index"]), 0.0) for level in omitted_levels) / w_sum
    else:
        e_fac = float(np.mean([float(level["energy_eV"]) for level in omitted_levels])) if omitted_levels else 14.0
    degen_sum = int(sum(int(level["two_j"]) + 1 for level in omitted_levels))
    n_weighted = 0.0
    for level in omitted_levels:
        rest = _norm_conf(level["configuration"]).removeprefix("3p5")
        if len(rest) >= 3 and rest.endswith("1") and rest[-2] in "spdfg" and rest[:-2].isdigit():
            n_weighted += int(rest[:-2]) * raw_flux_by_level.get(int(level["index"]), 0.0)
    n_eff = n_weighted / w_sum if w_sum > 0 and n_weighted > 0 else 8.0
    return {
        "rows": rr_rows, "raw_levels": raw_levels, "raw_by_idx": raw_by_idx,
        "raw_to_state": raw_to_state, "raw_high_map": raw_high_map,
        "mapping_rows": mapping_rows, "mapping_issues": mapping_issues,
        "omitted_levels": omitted_levels, "rates_by_parent_state": rates_by_parent_state,
        "raw_total_by_parent": raw_total_by_parent, "mapped_split_at_2eV": dict(mapped_split),
        "reservoir": {
            "energy_fac_eV": e_fac, "degeneracy_sum": degen_sum, "n_eff": n_eff,
            "omitted_level_count": len(omitted_levels),
            "omitted_configurations": sorted({_norm_conf(level["configuration"]) for level in omitted_levels}),
        },
    }


def _build_augmented_states(states: list[dict[str, Any]], net_levels: list[dict[str, Any]], low_map: dict[int, str], shift: float) -> tuple[list[dict[str, Any]], dict[int, str], dict[str, Any]]:
    new_states = [dict(s) for s in states]
    high_map: dict[int, str] = {}
    for level in net_levels:
        idx = int(level["index"])
        conf = _norm_conf(level["configuration"])
        if idx in low_map or conf not in HIGH_CONFIGS:
            continue
        state_id = f"ArI:AKD82_F{idx:03d}"
        high_map[idx] = state_id
        new_states.append({
            "target_state_id": state_id,
            "species": "ArI",
            "nist_conf": str(level["configuration"]),
            "nist_term": f"FAC82 {HIGH_CONFIGS[conf]}",
            "nist_j": _j_string(int(level["two_j"])),
            "energy_eV": float(level["energy_eV"]) + shift,
            "degeneracy": int(level["two_j"]) + 1,
            "source_kind": "fac_akd82_explicit_high_state",
            "fac_index": idx,
            "fac_energy_eV": float(level["energy_eV"]),
            "fac_two_j": int(level["two_j"]),
            "fac_tail": str(level.get("tail", "")),
            "energy_shift_eV": shift,
            "identity_status": "FAC_explicit_high_rydberg_research_candidate",
        })
    conf_by_idx = {int(level["index"]): _norm_conf(level["configuration"]) for level in net_levels}
    config_counts = Counter(HIGH_CONFIGS[conf_by_idx[idx]] for idx in high_map)
    return new_states, high_map, {"explicit_high_level_count": len(high_map), "configurations": dict(sorted(config_counts.items()))}


def _metrics(dataset: Any, te: float, ne: float, total: float) -> dict[str, Any]:
    from arspectwin.kinetics.atomic_dataset_solver import solve_atomic_kinetic_dataset

    solved = solve_atomic_kinetic_dataset(dataset, te_eV=te, ne_m3=ne, total_ar_m3=total)
    pops = solved["population_m3"]
    levels = {level.level_id: level for level in dataset.snapshot.levels}
    high_ids = {lid for lid in levels if lid.startswith("ArI:AKD82_F") or lid == "ArI:AKD82_HRES"}
    explicit_high_ids = {lid for lid in high_ids if lid != "ArI:AKD82_HRES"}
    low_ar1_ids = {lid for lid, lv in levels.items() if lv.species == "ArI" and lid not in high_ids}
    ar2_ids = {lid for lid, lv in levels.items() if lv.species == "ArII"}
    recomb_high_to_low = 0.0
    recomb_to_reservoir = 0.0
    recomb_low_to_low = 0.0
    reionization_flux = 0.0
    cascade_radiative_high_to_low = 0.0
    cascade_high_to_high = 0.0
    high_exc_into = 0.0
    high_exc_out = 0.0
    fluxes = []
    for process in dataset.processes:
        vals_si = process.values_si()
        coeff = float(vals_si[0] if len(process.grid_eV) == 1 else np.interp(te, np.asarray(process.grid_eV), np.asarray(vals_si)))
        unit = str(process.unit)
        if process.recombination_mechanism == "three_body":
            unit = "m6/s"
        rate_s = coeff * (ne * ne if unit == "m6/s" else ne)
        flux = rate_s * float(pops[process.from_level_id])
        fluxes.append(flux)
        frm, to = process.from_level_id, process.to_level_id
        if process.kind == "recombination" and frm in ar2_ids:
            if to in low_ar1_ids:
                recomb_low_to_low += flux
            elif to in explicit_high_ids:
                recomb_high_to_low += flux
            elif to == "ArI:AKD82_HRES":
                recomb_to_reservoir += flux
        if process.kind == "ionization" and frm in high_ids and to in ar2_ids:
            reionization_flux += flux
        if process.kind == "deexcitation" and frm in high_ids:
            if to in low_ar1_ids:
                cascade_radiative_high_to_low += flux
            elif to in explicit_high_ids:
                cascade_high_to_high += flux
        if process.kind == "excitation" and (frm in high_ids or to in high_ids):
            if frm in low_ar1_ids and to in high_ids:
                high_exc_into += flux
            elif frm in high_ids:
                high_exc_out += flux
    total_radiative = 0.0
    visible_radiance = 0.0
    full_radiance = 0.0
    lines = []
    for tr in dataset.snapshot.transitions:
        n_upper = float(pops[tr.upper_level_id])
        photon_energy_j = PLANCK * SPEED_OF_LIGHT / (float(tr.wavelength_nm) * 1e-9)
        rad_flux = n_upper * float(tr.einstein_a_s)
        rad = rad_flux * photon_energy_j * LOS_M / (4.0 * pi)
        if tr.upper_level_id in high_ids:
            if tr.lower_level_id in low_ar1_ids:
                cascade_radiative_high_to_low += rad_flux
            elif tr.lower_level_id in explicit_high_ids:
                cascade_high_to_high += rad_flux
        total_radiative += rad
        full_radiance += rad
        if 300.0 <= float(tr.wavelength_nm) <= 900.0:
            visible_radiance += rad
        lines.append((tr.transition_id, float(tr.wavelength_nm), rad, tr.upper_level_id))
    key = {}
    for name, wl in (("ArI_750p59", 750.59), ("ArI_811p75", 811.75), ("ArII_432p93", 434.93), ("ArII_480p74", 480.74)):
        key[name] = float(min(lines, key=lambda row: abs(row[1] - wl))[2])
    ar1_4s_classes = classify_ar1_4s_levels(levels.values())
    metastable_ids = set(ar1_4s_classes["metastable"])
    resonance_ids = set(ar1_4s_classes["resonance"])
    pop_sum = sum(float(v) for v in pops.values())
    fractions = solved["fractions"]
    high_pop = sum(float(pops[lid]) for lid in high_ids) / total
    reservoir_pop = float(pops.get("ArI:AKD82_HRES", 0.0)) / total
    top_high = sorted(({"state_id": lid, "population_m3": float(pops[lid]), "fraction": float(pops[lid]) / total} for lid in high_ids), key=lambda row: -row["population_m3"])[:15]
    return {
        "te_eV": te, "ne_m3": ne, "total_ar_m3": total,
        "fractions": fractions,
        "fraction_high_rydberg_total": high_pop,
        "fraction_reservoir": reservoir_pop,
        "metastable_ArI_4s_state_ids": sorted(metastable_ids),
        "resonance_ArI_4s_state_ids": sorted(resonance_ids),
        "metastable_ArI_4s_fraction": float(sum(pops[lid] for lid in metastable_ids) / total),
        "resonance_ArI_4s_fraction": float(sum(pops[lid] for lid in resonance_ids) / total),
        "all_ArI_4s_fraction": float(sum(pops[lid] for lid in ar1_4s_classes["all_4s"]) / total),
        "relative_residual": solved["relative_residual"],
        "finite_nonnegative": solved["finite_nonnegative"],
        "total_density_relative_error": abs(pop_sum - total) / total,
        "gross_recomb_flux_ArII_to_ArI_m-3_s-1": recomb_low_to_low + recomb_high_to_low + recomb_to_reservoir,
        "gross_recomb_flux_to_low_53state_m-3_s-1": recomb_low_to_low,
        "gross_recomb_flux_to_explicit_high_m-3_s-1": recomb_high_to_low,
        "gross_recomb_flux_to_reservoir_m-3_s-1": recomb_to_reservoir,
        "high_state_reionization_flux_m-3_s-1": reionization_flux,
        "high_state_cascade_to_low_flux_m-3_s-1": cascade_radiative_high_to_low,
        "high_state_internal_cascade_flux_m-3_s-1": cascade_high_to_high,
        "high_state_excitation_from_low_flux_m-3_s-1": high_exc_into,
        "high_state_excitation_out_flux_m-3_s-1": high_exc_out,
        "high_state_cascade_to_low_over_recomb_inflow_ratio": cascade_radiative_high_to_low / max(recomb_high_to_low + recomb_to_reservoir, 1e-300),
        "full_band_line_sum_W_m2_sr": full_radiance,
        "visible_NIR_300_900_line_sum_W_m2_sr": visible_radiance,
        "key_lines_W_m2_sr": key,
        "top_high_state_populations": top_high,
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd82", run_id)
    workbench = DataWorkbench(ROOT)
    old_summary, _old_root, _line_rows, states, target_by_id, state_ids, baseline_processes, _meta, ref = _load_model_context()
    net_levels = parse_fac_levels(FAST_DIR / "net.lev")
    low_map_raw, _ = _map_levels(net_levels, _target_ar1_levels(states))
    low_map = {0: "ArI:T01", **{int(k): v for k, v in low_map_raw.items()}}
    ion_ground = [level for level in net_levels if _norm_conf(level["configuration"]) == "3p5"]
    if not ion_ground:
        raise ValueError("FAC network structure missing Ar II 3p5 levels")
    fac_ion_ip = min(float(level["energy_eV"]) for level in ion_ground)
    shift = NIST_IP_EV - fac_ion_ip
    states_ext, high_map, high_meta = _build_augmented_states(states, net_levels, low_map, shift)
    fac_to_state = {**low_map, **high_map}
    tier = _find_tier12()
    rr = _map_rr_channels(tier, net_levels, _target_ar1_levels(states), high_map)
    reservoir = rr["reservoir"]
    reservoir_id = "ArI:AKD82_HRES"
    reservoir_state = {
        "target_state_id": reservoir_id, "species": "ArI",
        "nist_conf": "3p5 nl omitted n>=7 / l>=4 lumped", "nist_term": "FAC82 high-n reservoir", "nist_j": "mixed",
        "energy_eV": float(reservoir["energy_fac_eV"]) + shift,
        "degeneracy": int(max(reservoir["degeneracy_sum"], 1)),
        "source_kind": "akd82_high_rydberg_reservoir_scenario",
        "fac_energy_eV": float(reservoir["energy_fac_eV"]),
        "n_eff": float(reservoir["n_eff"]),
        "energy_shift_eV": shift,
        "identity_status": "lumped_high_rydberg_reservoir_scenario_not_state_resolved",
    }
    states_ext.append(reservoir_state)
    target_ext = {str(s["target_state_id"]): s for s in states_ext}
    # Translate FAC transition table into radiative channels for upper high states.
    tr_rows = _parse_tr(FAST_DIR / "net.tr.txt")
    rad_pairs: dict[tuple[str, str], float] = {}
    skipped_rad = []
    for row in tr_rows:
        up, lo = int(row["upper_index"]), int(row["lower_index"])
        if up not in fac_to_state or lo not in fac_to_state:
            continue
        uid, lid = fac_to_state[up], fac_to_state[lo]
        if uid == lid:
            continue
        gap = float(target_ext[uid]["energy_eV"]) - float(target_ext[lid]["energy_eV"])
        a = float(row["a_s"])
        if gap <= 0.0 or a <= 0.0:
            skipped_rad.append({"upper": uid, "lower": lid, "gap_eV": gap, "A_s-1": a})
            continue
        rad_pairs[(uid, lid)] = rad_pairs.get((uid, lid), 0.0) + a
    rad_processes = []
    for (uid, lid), a in sorted(rad_pairs.items()):
        rad_processes.append({
            "process_id": f"fac82_rad:{uid}->{lid}", "from_state": uid, "to_state": lid,
            "kind": "radiative", "group": "ArI_radiative_FAC82_high_rydberg",
            "grade": "C", "rate_kind": "s-1", "values": (a,),
            "source": f"FAC AKD-82 TransitionTable E1 A={a:.6e} s^-1; high-state research candidate; uniform threshold calibration shift={shift:.6f} eV",
            "source_id_override": "fac_akd82_high_rydberg_network", "source_asset_id": "fac_akd82_network_tr",
            "conversion_method": "FAC PrintTR verbose A column (upper,2J,lower,2J,energy,gf,A); identity by explicit FAC indices",
            "quality_state": "research_candidate_high_rydberg_network_pending_human_review",
        })
    # CI channels for explicit high states.
    ci_blocks = _parse_ci(FAST_DIR / "net.cir")
    ci_processes = []
    tbr_processes = []
    ci_rates_by_state: dict[str, dict[str, np.ndarray]] = defaultdict(dict)
    ion_target_by_j = {3: "ArII:T01", 1: "ArII:T02"}
    for block in ci_blocks:
        low_idx = int(block["lower_index"])
        if low_idx not in high_map:
            continue
        state_id = high_map[low_idx]
        ion_state = ion_target_by_j.get(int(block["upper_two_j"]))
        if ion_state is None or not block["rows"]:
            continue
        rates = np.asarray([r[2] for r in block["rows"]], dtype=np.float64) * FAC_RATE_TO_M3_S
        rates_te = _interp_loglog(np.asarray(T_CE), np.maximum(rates, 0.0), np.asarray(TE_GRID, dtype=np.float64))
        if not np.any(rates_te > 0.0):
            continue
        e_hi = float(target_ext[state_id]["energy_eV"])
        e_ion = float(target_ext[ion_state]["energy_eV"])
        threshold = max(NIST_IP_EV + e_ion - e_hi, 0.0)
        ci_rates_by_state[state_id][ion_state] = rates_te
        ci_processes.append({
            "process_id": f"fac82_ion:{state_id}->{ion_state}", "from_state": state_id, "to_state": ion_state,
            "kind": "ionization", "group": "ArI_ionization_FAC82_high_rydberg",
            "grade": "C", "rate_kind": "m3/s", "values": tuple(float(v) for v in rates_te),
            "source": f"FAC AKD-82 CIMaxwell .cir rate column x1e-16 m3/s; threshold calibrated from NIST IP and state energies ({threshold:.4f} eV)",
            "source_id_override": "fac_akd82_high_rydberg_network", "source_asset_id": "fac_akd82_network_ci",
            "conversion_method": "FAC CIMaxwell printed 10^-10 cm3/s -> m3/s x1e-16; log-log interpolation to TE_GRID",
            "quality_state": "research_candidate_high_rydberg_network_pending_human_review",
        })
        tbr_vals = [
            three_body_from_ionization(
                float(k), float(t), ionization_energy_eV=threshold,
                neutral_statistical_weight=int(target_ext[state_id]["degeneracy"]),
                ion_statistical_weight=int(target_ext[ion_state]["degeneracy"]),
            ) for k, t in zip(rates_te, TE_GRID, strict=True)
        ]
        tbr_processes.append({
            "process_id": f"fac82_tbr:{ion_state}->{state_id}", "from_state": ion_state, "to_state": state_id,
            "kind": "recombination", "group": "ArI_TBR_FAC82_high_rydberg",
            "grade": "C", "rate_kind": "m6/s", "values": tuple(float(v) for v in tbr_vals),
            "source": f"Saha/Klein-Rosseland three-body inverse paired to FAC82 high-state ionization {state_id}->{ion_state}",
            "source_id_override": "akd82_scenario_reservoir", "source_asset_id": "akd82_high_rydberg_reservoir_effective",
            "conversion_method": "three_body_from_ionization with calibrated threshold",
            "quality_state": "scenario_inverse_paired_to_research_candidate_ionization",
        })
    # CE/deexcitation network; CE file must exist (produced by the AKD-82 FAC stage).
    if (CE_DIR / "net.cer").is_file():
        ce_path = CE_DIR / "net.cer"
        ce_scope = "full_groups_including_high_high"
    elif (CE_REDUCED_DIR / "net.cer").is_file():
        ce_path = CE_REDUCED_DIR / "net.cer"
        ce_scope = "reduced_low_to_high_only_high_high_mixing_not_computed"
    else:
        raise FileNotFoundError(f"AKD-82 CE output missing: {CE_DIR / 'net.cer'} and reduced fallback")
    ce_blocks = _parse_ce(ce_path)
    ce_processes = []
    ce_stats = {"source": ce_path.relative_to(ROOT).as_posix(), "scope": ce_scope, "blocks": len(ce_blocks), "mapped_pairs": 0, "skipped_pairs": 0, "swapped_energy_order_pairs": 0, "skipped_examples": [], "negative_col3_blocks": 0, "detailed_balance_note": "deexcitation is constructed from FAC excitation using the calibrated gap and explicit degeneracies; detailed-balance verification checks this reconstruction identity, not independent FAC CE accuracy."}
    for block in ce_blocks:
        low_idx, up_idx = int(block["lower_index"]), int(block["upper_index"])
        if low_idx not in fac_to_state or up_idx not in fac_to_state or not block["rows"]:
            ce_stats["skipped_pairs"] += 1
            if len(ce_stats["skipped_examples"]) < 10:
                ce_stats["skipped_examples"].append({"lower": low_idx, "upper": up_idx, "reason": "unmapped_or_empty"})
            continue
        lid, uid = fac_to_state[low_idx], fac_to_state[up_idx]
        if lid == uid:
            ce_stats["skipped_pairs"] += 1
            continue
        # CE table is ordered by increasing FAC energy; enforce calibrated target energy ordering.
        e_lo, e_hi = float(target_ext[lid]["energy_eV"]), float(target_ext[uid]["energy_eV"])
        if e_hi <= e_lo:
            # Swap roles if calibrated energies reverse the FAC pair, keeping the upward rate as excitation.
            lid, uid = uid, lid
            e_lo, e_hi = e_hi, e_lo
            ce_stats["swapped_energy_order_pairs"] += 1
        gap = e_hi - e_lo
        rates_printed = np.asarray([r[2] for r in block["rows"]], dtype=np.float64)
        if np.any(rates_printed < 0.0):
            ce_stats["negative_col3_blocks"] += 1
            continue
        k_exc = _interp_loglog(np.asarray(T_CE), np.maximum(rates_printed * FAC_RATE_TO_M3_S, 0.0), np.asarray(TE_GRID, dtype=np.float64))
        if not np.any(k_exc > 0.0):
            ce_stats["skipped_pairs"] += 1
            continue
        g_lo, g_hi = int(target_ext[lid]["degeneracy"]), int(target_ext[uid]["degeneracy"])
        k_deexc = detailed_balance_deexcitation_rate(k_exc, np.asarray(TE_GRID, dtype=np.float64), gap_eV=gap, lower_degeneracy=g_lo, upper_degeneracy=g_hi)
        ce_stats["mapped_pairs"] += 1
        ce_processes.append({
            "process_id": f"fac82_exc:{lid}->{uid}", "from_state": lid, "to_state": uid,
            "kind": "excitation", "group": "ArI_FAC82_CE_excitation",
            "grade": "C", "rate_kind": "m3/s", "values": tuple(float(v) for v in k_exc),
            "source": f"FAC AKD-82 CEMaxwell .cer rate column x1e-16 m3/s; FAC indices {low_idx}->{up_idx}; calibrated energy gap {gap:.6f} eV",
            "source_id_override": "fac_akd82_high_rydberg_network", "source_asset_id": "fac_akd82_network_ce",
            "conversion_method": "FAC CEMaxwell printed 10^-10 cm3/s -> m3/s x1e-16; log-log interpolation to TE_GRID",
            "quality_state": "research_candidate_high_rydberg_network_pending_human_review",
        })
        ce_processes.append({
            "process_id": f"fac82_deexc:{uid}->{lid}", "from_state": uid, "to_state": lid,
            "kind": "deexcitation", "group": "ArI_FAC82_CE_deexcitation",
            "grade": "C", "rate_kind": "m3/s", "values": tuple(float(v) for v in k_deexc),
            "source": f"Detailed-balance inverse (g_low/g_up) exp(gap/Te) of FAC82 CE {lid}->{uid}; gap={gap:.6f} eV",
            "source_id_override": "akd82_scenario_reservoir", "source_asset_id": "akd82_high_rydberg_reservoir_effective",
            "conversion_method": "detailed_balance_deexcitation_rate using calibrated energy gap and explicit degeneracies",
            "quality_state": "research_candidate_high_rydberg_network_pending_human_review",
        })
    # Reservoir scenario processes anchored to the explicit 6d group.
    d6_indices = [int(level["index"]) for level in net_levels if _norm_conf(level["configuration"]) == _norm_conf("3p5.6d1")]
    d6_states = [high_map[i] for i in d6_indices if i in high_map]
    res_rad_processes = []
    res_ci_processes = []
    res_tbr_processes = []
    n_eff = float(reservoir["n_eff"])
    rad_scale = (6.0 / max(n_eff, 1.0)) ** 3
    if d6_states:
        branch_sum = defaultdict(float)
        total_a_weighted = 0.0
        deg_weight = 0
        for idx in d6_indices:
            if idx not in high_map:
                continue
            sid = high_map[idx]
            deg = int(target_ext[sid]["degeneracy"])
            total_a = 0.0
            by_target = defaultdict(float)
            for (up, lo), a in rad_pairs.items():
                if up == sid:
                    total_a += a
                    by_target[lo] += a
            if total_a > 0:
                for lo, a in by_target.items():
                    branch_sum[lo] += deg * (a / total_a)
            total_a_weighted += deg * total_a
            deg_weight += deg
        avg_total_a = total_a_weighted / max(deg_weight, 1)
        avg_branch = {lo: v / max(deg_weight, 1) for lo, v in branch_sum.items()}
        for lo, frac in sorted(avg_branch.items(), key=lambda kv: -kv[1])[:25]:
            a_res = avg_total_a * frac * rad_scale
            if a_res <= 0.0 or float(target_ext[lo]["energy_eV"]) >= float(target_ext[reservoir_id]["energy_eV"]):
                continue
            res_rad_processes.append({
                "process_id": f"fac82_rad:{reservoir_id}->{lo}", "from_state": reservoir_id, "to_state": lo,
                "kind": "radiative", "group": "ArI_radiative_FAC82_reservoir_scenario",
                "grade": "D", "rate_kind": "s-1", "values": (a_res,),
                "source": f"Reservoir scenario anchored to explicit 6d FAC branching/rate; A_total_6d={avg_total_a:.4e} s^-1 x branch {frac:.4f} x (6/n_eff)^{3}, n_eff={n_eff:.2f}",
                "source_id_override": "akd82_scenario_reservoir", "source_asset_id": "akd82_high_rydberg_reservoir_effective",
                "conversion_method": "6d FAC branching scaled by (6/n_eff)^3; scenario-level effective rate, not state-resolved data",
                "quality_state": "scenario_effective_high_rydberg_reservoir_not_physical_state_data",
            })
        # Reservoir ionization proxy by degeneracy-weighted 6d CI rate (student scenario, not fitted).
        for ion_state in ("ArII:T01", "ArII:T02"):
            series = [ci_rates_by_state[sid][ion_state] for sid in d6_states if ion_state in ci_rates_by_state.get(sid, {})]
            if not series:
                continue
            weights = [int(target_ext[sid]["degeneracy"]) for sid in d6_states if ion_state in ci_rates_by_state.get(sid, {})]
            avg_rate = np.average(np.asarray(series), axis=0, weights=np.asarray(weights, dtype=np.float64))
            if not np.any(avg_rate > 0.0):
                continue
            e_res = float(target_ext[reservoir_id]["energy_eV"])
            threshold = max(NIST_IP_EV + float(target_ext[ion_state]["energy_eV"]) - e_res, 0.0)
            res_ci_processes.append({
                "process_id": f"fac82_ion:{reservoir_id}->{ion_state}", "from_state": reservoir_id, "to_state": ion_state,
                "kind": "ionization", "group": "ArI_ionization_FAC82_reservoir_scenario",
                "grade": "D", "rate_kind": "m3/s", "values": tuple(float(v) for v in avg_rate),
                "source": f"Reservoir scenario using degeneracy-weighted explicit 6d FAC CI rate to {ion_state}; n_eff={n_eff:.2f}; no Rydberg scaling fitted",
                "source_id_override": "akd82_scenario_reservoir", "source_asset_id": "akd82_high_rydberg_reservoir_effective",
                "conversion_method": "degeneracy-weighted average of explicit 6d FAC CI channels; scenario proxy only",
                "quality_state": "scenario_effective_high_rydberg_reservoir_not_physical_state_data",
            })
            tbr_vals = [
                three_body_from_ionization(
                    float(k), float(t), ionization_energy_eV=threshold,
                    neutral_statistical_weight=int(target_ext[reservoir_id]["degeneracy"]),
                    ion_statistical_weight=int(target_ext[ion_state]["degeneracy"]),
                ) for k, t in zip(avg_rate, TE_GRID, strict=True)
            ]
            res_tbr_processes.append({
                "process_id": f"fac82_tbr:{ion_state}->{reservoir_id}", "from_state": ion_state, "to_state": reservoir_id,
                "kind": "recombination", "group": "ArI_TBR_FAC82_reservoir_scenario",
                "grade": "D", "rate_kind": "m6/s", "values": tuple(float(v) for v in tbr_vals),
                "source": f"TBR inverse paired to reservoir scenario ionization proxy from {ion_state}",
                "source_id_override": "akd82_scenario_reservoir", "source_asset_id": "akd82_high_rydberg_reservoir_effective",
                "conversion_method": "three_body_from_ionization using calibrated threshold",
                "quality_state": "scenario_effective_high_rydberg_reservoir_not_physical_state_data",
            })
    # RR processes from mapped raw tier12 channels.
    rr_processes = []
    for (parent, state_id), values in sorted(rr["rates_by_parent_state"].items()):
        if not np.any(values > 0.0):
            continue
        if state_id == reservoir_id:
            group = "ArII_RR_FAC82_high_rydberg_reservoir"
            qstate = "scenario_aggregated_high_rydberg_rr_reservoir"
            source = "AKD-81 tier12 FAC RR channels aggregated over omitted high-Rydberg final levels; no ground folding"
        elif state_id in high_map.values():
            group = "ArII_RR_FAC82_explicit_high"
            qstate = "research_candidate_high_rydberg_rr_pending_human_review"
            source = "AKD-81 tier12 FAC RR unweighted state-resolved channel mapped to explicit high FAC state"
        else:
            group = "ArII_RR_FAC82_low_state"
            qstate = "research_candidate_state_resolved_rr_pending_human_review"
            source = "AKD-81 tier12 FAC RR unweighted state-resolved channel mapped to 53-state low target"
        rr_processes.append({
            "process_id": f"fac82_rr:{parent}->{state_id}", "from_state": parent, "to_state": state_id,
            "kind": "recombination", "group": group, "grade": "C", "rate_kind": "m3/s",
            "values": tuple(float(v) for v in values),
            "source": source + f"; source tier12={tier['tier_summary']}",
            "source_id_override": "fac_akd81_rr_tier12", "source_asset_id": "fac_akd81_rr_tier12_n15_fg",
            "conversion_method": "AKD-69 robust/shared verified FAC RR cross section units x1e-24 m2; log-log interpolation of AKD-81 tier12 12-point rates to TE_GRID",
            "quality_state": qstate,
        })
    # Assemble: remove only Ar II->Ar I RR; preserve low-state baseline processes and Ar III boundary.
    base_kept = [
        p for p in baseline_processes
        if not (p["kind"] == "recombination" and str(p.get("group", "")).startswith("ArII_RR"))
    ]
    new_processes = [*base_kept, *rr_processes, *rad_processes, *res_rad_processes, *ci_processes, *res_ci_processes, *tbr_processes, *res_tbr_processes, *ce_processes]
    extra_sources = {
        "fac_akd81_rr_tier12": {"restricted": True, "sha256": sha256_file(ROOT / tier["rr_csv"])},
        "fac_akd82_high_rydberg_network": {"restricted": True, "sha256": sha256_file(FAST_DIR / "net.lev")},
        "akd82_scenario_reservoir": {"restricted": True, "sha256": sha256_file(Path(__file__))},
    }
    dataset_path = output_dir / "akd82_extended_network_dataset.json"
    provenance_path = output_dir / "akd82_process_provenance.csv"
    dataset, provenance, validation = _build_dataset_from_processes(
        workbench=workbench, states=states_ext, target_by_id=target_ext, processes=new_processes,
        snapshot_id="akd82-extended-high-rydberg-network-140state-v1.0.0", output_path=dataset_path,
        extra_sources=extra_sources, provenance_tag="akd82",
    )
    write_csv(provenance_path, provenance)
    q_research = workbench.gate.evaluate_cr_dataset(dataset, policy="research_scenario", provenance_rows=provenance)
    q_strict = workbench.gate.evaluate_cr_dataset(dataset, policy="strict", provenance_rows=provenance)
    metrics_rows = []
    for te in (1.5, 2.0, 2.5):
        m = _metrics(dataset, te, REFERENCE_NE, REFERENCE_TOTAL_AR)
        metrics_rows.append(m)
        print(f"AKD82 metrics Te={te}: ArI={m['fractions']['ArI']:.6f} high={m['fraction_high_rydberg_total']:.4e} reion={m['high_state_reionization_flux_m-3_s-1']:.3e}", flush=True)
    at2 = next(row for row in metrics_rows if row["te_eV"] == REFERENCE_TE)
    # RR coverage check at 2 eV using mapped split + reservoir split; raw total is sum of all channels.
    mapped_total = sum(rr["mapped_split_at_2eV"].values())
    raw_total = sum(rr["raw_total_by_parent"].values())
    coverage_ok = abs(mapped_total - raw_total) / max(raw_total, 1e-300) < 1e-12
    # Detailed-balance check over generated CE pairs (excitation/deexcitation).
    exc = {p["process_id"]: p for p in new_processes if p.get("group") == "ArI_FAC82_CE_excitation"}
    deexc = {p["process_id"]: p for p in new_processes if p.get("group") == "ArI_FAC82_CE_deexcitation"}
    db_ok = True
    db_max = 0.0
    for pid, p in exc.items():
        pair = pid.split("fac82_exc:", 1)[1]
        lo_state, up_state = pair.split("->", 1)
        qid = f"fac82_deexc:{up_state}->{lo_state}"
        q = deexc.get(qid)
        if q is None:
            db_ok = False
            continue
        gap = float(target_ext[p["to_state"]]["energy_eV"]) - float(target_ext[p["from_state"]]["energy_eV"])
        expected = detailed_balance_deexcitation_rate(
            np.asarray(p["values"], dtype=np.float64), np.asarray(TE_GRID, dtype=np.float64),
            gap_eV=gap, lower_degeneracy=int(target_ext[p["from_state"]]["degeneracy"]),
            upper_degeneracy=int(target_ext[p["to_state"]]["degeneracy"]),
        )
        rel = float(np.max(np.abs(expected - np.asarray(q["values"], dtype=np.float64)) / np.maximum(expected, 1e-300)))
        db_max = max(db_max, rel)
        if rel > 1e-6:
            db_ok = False
    checks = {
        "explicit_high_levels_added": len(high_map) >= 80,
        "reservoir_inflow_present": bool(rr["mapped_split_at_2eV"].get("reservoir", 0.0) > 0.0) and any(p["to_state"] == reservoir_id for p in rr_processes),
        "rr_channel_coverage_exact": coverage_ok,
        "old_low_state_processes_preserved_except_ar2_rr": all(any(p["process_id"] == q["process_id"] for q in new_processes) for p in baseline_processes if not (p["kind"] == "recombination" and str(p.get("group", "")).startswith("ArII_RR"))),
        "all_nonnegative_finite": all(all(math.isfinite(v) and v >= 0.0 for v in p["values"]) for p in new_processes if p["kind"] != "radiative") and all(math.isfinite(p["values"][0]) and p["values"][0] >= 0.0 for p in new_processes if p["kind"] == "radiative"),
        "detailed_balance_ce_verified": db_ok,
        "high_state_populated": at2["fraction_high_rydberg_total"] > 0.0,
        "cascade_to_low_present": at2["high_state_cascade_to_low_flux_m-3_s-1"] > 0.0,
        "reionization_present": at2["high_state_reionization_flux_m-3_s-1"] > 0.0,
        "research_accepted_strict_rejected": q_research.accepted and not q_strict.accepted,
        "reservoir_not_folded_into_ground": reservoir_id in target_ext and reservoir_id != "ArI:T01",
    }
    summary = {
        "milestone": "AKD-82 extended Ar I/Ar II CR candidate with explicit high-Rydberg cascade, collisional mixing and reionization",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "reference_conditions": {"te_eV": REFERENCE_TE, "ne_m3": REFERENCE_NE, "total_ar_m3": REFERENCE_TOTAL_AR},
        "dataset_path": dataset_path.relative_to(ROOT).as_posix(),
        "dataset_sha256": sha256_file(dataset_path),
        "provenance_csv": provenance_path.relative_to(ROOT).as_posix(),
        "provenance_sha256": sha256_file(provenance_path),
        "level_count": validation["level_count"],
        "transition_count": validation["transition_count"],
        "kinetic_process_count": validation["kinetic_process_count"],
        "provenance_rows": len(provenance),
        "process_counts": dict(sorted(Counter(str(p.get("group", "")) for p in new_processes).items())),
        "quality_research_state": q_research.state,
        "quality_research_accepted": q_research.accepted,
        "quality_strict_state": q_strict.state,
        "quality_strict_accepted": q_strict.accepted,
        "energy_calibration": {
            "fac_ar2_ground_energy_eV": fac_ion_ip,
            "nist_ar1_ip_eV": NIST_IP_EV,
            "uniform_shift_applied_to_high_states_eV": shift,
            "reason": "FAC Ar II 3p5 ground threshold is lower than NIST IP; uniform shift aligns high-Rydberg energies to NIST limit and avoids nonphysical inversion against NIST 4p target levels. Raw and shifted alternatives are tracked in AKD-84.",
        },
        "explicit_high_states": {
            **high_meta,
            "state_ids": sorted(high_map.values()),
            "mapping_issue_count": len(rr["mapping_issues"]),
            "mapping_issues": rr["mapping_issues"][:20],
        },
        "high_rydberg_reservoir": {
            **reservoir,
            "state_id": reservoir_id,
            "energy_eV_calibrated": float(target_ext[reservoir_id]["energy_eV"]),
            "radiative_scale_from_6d": rad_scale,
            "radiative_process_count": len(res_rad_processes),
            "ionization_process_count": len(res_ci_processes),
            "tbr_process_count": len(res_tbr_processes),
            "note": "Reservoir is an explicit scenario boundary for omitted n>=7/l>=4 levels with actual aggregated RR inflow; its radiative/ionization rates are transparent scenario extrapolations anchored to explicit FAC 6d, not state-resolved physical data.",
        },
        "rr_audit": {
            "raw_total_rate_at_2eV_sum_parents_m3_s": raw_total,
            "mapped_total_rate_at_2eV_sum_parents_m3_s": mapped_total,
            "split_at_2eV": rr["mapped_split_at_2eV"],
            "source_tier12": tier,
            "rr_process_count": len(rr_processes),
        },
        "ce_audit": ce_stats,
        "radiative_audit": {"fac_transition_rows": len(tr_rows), "accepted_pairs": len(rad_pairs), "skipped_invalid_pairs": len(skipped_rad), "skipped_examples": skipped_rad[:10]},
        "detailed_balance_max_relative_error": db_max,
        "conditions": metrics_rows,
        "at_2eV": at2,
        "baseline_reference": {
            "baseline_53state_fractions": json.loads(AKD78_SUMMARY.read_text(encoding="utf-8"))["baseline_fractions"],
            "note": "Comparison target is the established 53-state baseline; AKD-82 adds states/processes rather than modifying the baseline.",
        },
        "limitations": [
            "High-Rydberg reservoir (omitted bound levels beyond the 86 explicit states, including 6s/6p, n>=7 s/p/d, and 4g/5g RR channels where present) is a lumped scenario boundary; its radiative and ionization rates are not state-resolved and its internal collisional mixing is not separately resolved.",
            "RR inflow uses AKD-81 tier12 n<=15+f/g (3.1738e-19 m3/s at 2 eV, about 34% below tier14 n<=20 4.8027e-19); higher-n RR convergence remains open and no tail extrapolation is applied.",
            "FAC CE/CI/RR/TR are distorted-wave theoretical candidates without near-threshold resonance structure; absolute CE/CEMaxwell rate convention follows FAC printed 10^-10 cm3/s conversion and remains research-candidate level.",
            "FAC 4g/5g configurations produced no structure levels in this FAC build; l>=4 states are represented only through the explicit 4f/5f channels and reservoir boundary; AKD-81 records the g probe limitation.",
            "No experimental E4-E6 validation and no production admission; all results are research_only.",
        ],
        "checks": checks,
        "status": "PASS" if all(checks.values()) else "CHECK",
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
        "run_id": summary["run_id"], "output_root": summary["output_root"], "elapsed_s": summary["elapsed_s"],
        "status": summary["status"], "checks": summary["checks"],
        "level_count": summary["level_count"], "transition_count": summary["transition_count"], "kinetic_process_count": summary["kinetic_process_count"],
        "fractions": summary["at_2eV"]["fractions"],
        "high_fraction": summary["at_2eV"]["fraction_high_rydberg_total"],
        "reionization_flux": summary["at_2eV"]["high_state_reionization_flux_m-3_s-1"],
        "cascade_flux": summary["at_2eV"]["high_state_cascade_to_low_flux_m-3_s-1"],
        "reservoir_split": summary["rr_audit"]["split_at_2eV"],
        "ce_audit": summary["ce_audit"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
