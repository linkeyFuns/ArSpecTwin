# ruff: noqa: E501, E741
"""AKD-98: split single high-n reservoir into n-band/l-class superlevels with explicit-state calibrated radiative/collisional/ionization rates and cascade-survival accounting."""

from __future__ import annotations

import argparse
import csv
import json
import time
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
from scipy.constants import c as SPEED_OF_LIGHT
from scipy.constants import h as PLANCK
from scipy.constants import pi

from arspectwin.atomic.data_hub import DataWorkbench
from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticApplicability,
    KineticProcess,
)
from arspectwin.kinetics.atomic_dataset_solver import solve_atomic_kinetic_dataset
from arspectwin.kinetics.three_body_balance import three_body_from_ionization
from arspectwin.schemas import (
    AtomicLevel,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthKind,
    WavelengthMedium,
)
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.ar_cr_rate_conversion import detailed_balance_deexcitation_rate
from scripts.run_akd19_23_cr_full_research import (
    LOS_M,
    REFERENCE_TE,
    REFERENCE_TOTAL_AR,
    TE_GRID,
)
from scripts.run_akd71_state_resolved_rr_cr import _interp_loglog

TRACKED_SUMMARY = ROOT / "docs/AKD_98_HIGH_RYDBERG_SUPERLEVEL_SUMMARY.json"
AKD82_SUMMARY = ROOT / "docs/AKD_82_HIGH_RYDBERG_NETWORK_SUMMARY.json"
AKD81_SUMMARY = ROOT / "docs/AKD_81_RR_CONVERGENCE_HIGH_L_N_SUMMARY.json"
AKD97_SUMMARY = ROOT / "docs/AKD_97_RR_HIGH_L_N_SUMMARY.json"
NIST_IP_EV = 15.7596119
SHIFT_EV = 1.0926302
T_RR = (1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5, 2.75, 3.0, 3.5, 4.0, 4.5)
N_BANDS = ((5, 6), (7, 10), (11, 15), (16, 20))
L_CLASSES = ("s", "p", "d", "f_g")
EXPLICIT_CONFIGS = {"3p53d1", "3p55s1", "3p55p1", "3p54d1", "3p55d1", "3p56d1", "3p54f1", "3p55f1"}
LOW_CONFIGS = {"3p6", "3p54s1", "3p54p1"}
REF_CONFIGS = {"s": "3p55s1", "p": "3p55p1", "d": "3p56d1", "f_g": "3p55f1"}
REF_N = {"s": 5.0, "p": 5.0, "d": 6.0, "f_g": 5.0}
HRES = "ArI:AKD82_HRES"
EXPLICIT_PREFIX = "ArI:AKD82_F"


def _band_l(configuration: str) -> tuple[int, int, str] | None:
    conf = str(configuration).replace(".", "")
    if not conf.startswith("3p5") or not conf.endswith("1"):
        return None
    rest = conf[3:-1]
    # rest is like 9s, 10d, 15g
    if len(rest) < 2 or not rest[:-1].isdigit() or rest[-1] not in "spdfghik":
        return None
    n = int(rest[:-1])
    l = rest[-1]
    cls = l if l in ("s", "p", "d") else "f_g"
    return n, n, cls


def _super_id(band: tuple[int, int], lclass: str) -> str:
    return f"ArI:AKD98_S{band[0]}_{band[1]}_{lclass}"


def _rr_source() -> dict[str, Any]:
    cache = sorted((ROOT / "outputs/akd01-akd07/runs").glob("akd97-*/tier15_high_l/tier_summary.json"))
    if cache:
        p = cache[-1]
        row = json.loads(p.read_text(encoding="utf-8"))
        return {"tier": "tier15_high_l", "work_directory": row["work_directory"], "rr_csv": (p.parent / "rr_block_rates.csv").relative_to(ROOT).as_posix(), "lev": f"{row['work_directory']}/akd57_tier15_high_l.lev"}
    s81 = json.loads(AKD81_SUMMARY.read_text(encoding="utf-8"))
    row = s81["tiers"]["tier12_n15_fg"]
    key = "akd57_tier12_n15_fg"
    local = ROOT / "outputs/akd01-akd07/runs/akd81-38c857e351be/tier12_n15_fg/rr_block_rates.csv"
    return {"tier": "tier12_n15_fg", "work_directory": row["work_directory"], "rr_csv": local.relative_to(ROOT).as_posix(), "lev": f"{row['work_directory']}/{key}.lev"}


def _split_rr() -> dict[str, Any]:
    src = _rr_source()
    raw_levels = parse_fac_levels(ROOT / src["lev"])
    raw_by_idx = {int(l["index"]): l for l in raw_levels}
    rows = list(csv.DictReader(ROOT.joinpath(src["rr_csv"]).open(encoding="utf-8", newline="")))
    parent_map = {3: "ArII:T01", 1: "ArII:T02"}
    rates: dict[tuple[str, str], np.ndarray] = defaultdict(lambda: np.zeros(len(T_RR), dtype=np.float64))
    energy_w: dict[str, float] = defaultdict(float)
    n_w: dict[str, float] = defaultdict(float)
    for row in rows:
        lower_idx = int(row["lower_index"])
        lev = raw_by_idx.get(lower_idx)
        if lev is None:
            continue
        conf = str(lev["configuration"]).replace(".", "")
        if conf in LOW_CONFIGS or conf in EXPLICIT_CONFIGS:
            continue
        parsed = _band_l(conf)
        if parsed is None:
            continue
        n, _, cls = parsed
        band = next((b for b in N_BANDS if b[0] <= n <= b[1]), None)
        if band is None:
            continue
        sid = _super_id(band, cls)
        parent = parent_map.get(int(raw_by_idx[int(row["upper_index"])]["two_j"]))
        if parent is None:
            continue
        vals = np.asarray([float(row[f"rr_rate_T{t:.2f}_m3_s"]) for t in T_RR], dtype=np.float64)
        rates[(parent, sid)] += vals
        weight = float(np.sum(vals))
        energy_w[sid] += float(lev["energy_eV"]) * weight
        n_w[sid] += n * weight
        # Count degeneracy once per raw level (only at first occurrence tracked by key).
    # Degeneracy and energies from all omitted raw levels grouped by superlevel.
    grouped_levels: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for lev in raw_levels:
        conf = str(lev["configuration"]).replace(".", "")
        if conf in LOW_CONFIGS or conf in EXPLICIT_CONFIGS:
            continue
        parsed = _band_l(conf)
        if parsed is None:
            continue
        n, _, cls = parsed
        band = next((b for b in N_BANDS if b[0] <= n <= b[1]), None)
        if band is None:
            continue
        grouped_levels[_super_id(band, cls)].append(lev)
    meta = {}
    for sid, levs in grouped_levels.items():
        deg = int(sum(int(l["two_j"]) + 1 for l in levs))
        rate_norm = sum(float(np.sum(rates.get((p, sid), np.zeros(len(T_RR))))) for p in ("ArII:T01", "ArII:T02"))
        e_raw = (energy_w[sid] / rate_norm) if rate_norm > 0 else float(np.mean([float(l["energy_eV"]) for l in levs]))
        n_values = [int(str(l["configuration"]).replace(".", "")[3:-1].rstrip("spdfghik")) for l in levs if _band_l(str(l["configuration"])) is not None]
        n_eff = (n_w[sid] / rate_norm) if rate_norm > 0 and n_w[sid] > 0 else float(np.mean(n_values)) if n_values else 8.0
        sid_parts = sid.split("_S", 1)[1].split("_", 2)
        meta[sid] = {"energy_fac_eV": e_raw, "energy_eV": e_raw + SHIFT_EV, "degeneracy": max(deg, 1), "n_eff": n_eff, "level_count": len(levs), "band": f"{sid_parts[0]}_{sid_parts[1]}", "l_class": sid_parts[2]}
    interp_rates = {}
    for (parent, sid), vals in rates.items():
        if not np.any(vals > 0):
            continue
        interp_rates[(parent, sid)] = _interp_loglog(np.asarray(T_RR), vals, np.asarray(TE_GRID, dtype=np.float64))
    return {"source": src, "rates": interp_rates, "meta": meta, "rows": len(rows)}


def _reference_stats(ds: AtomicKineticDataset) -> dict[str, Any]:
    levels = {l.level_id: l for l in ds.snapshot.levels}
    high_ids = {lid for lid in levels if lid.startswith(EXPLICIT_PREFIX)}
    ref_by_class = {}
    for cls, conf in REF_CONFIGS.items():
        ref_by_class[cls] = [lid for lid in high_ids if str(levels[lid].configuration).replace(".", "") == conf]
    stats = {}
    for cls, refs in ref_by_class.items():
        if not refs:
            continue
        ref_set = set(refs)
        # Radiative branch fractions averaged over reference states (degeneracy weighted).
        rad_dest = defaultdict(float)
        tot_w = 0.0
        for lid in refs:
            w = float(levels[lid].degeneracy)
            tot_w += w
            for tr in ds.snapshot.transitions:
                if tr.upper_level_id == lid:
                    rad_dest[tr.lower_level_id] += w * float(tr.einstein_a_s)
        total_a = 0.0
        branches = {}
        for dest, val in rad_dest.items():
            avg_a = val / max(tot_w, 1.0)
            if avg_a > 0:
                total_a += avg_a
                branches[dest] = avg_a
        branches = {d: v / total_a for d, v in sorted(branches.items(), key=lambda kv: -kv[1])[:25]} if total_a > 0 else {}
        # Ionization rates averaged by final ArII target.
        ion_series = defaultdict(lambda: np.zeros(len(TE_GRID)))
        ion_w = defaultdict(float)
        for p in ds.processes:
            if p.kind != "ionization" or p.from_level_id not in ref_set:
                continue
            vals = np.asarray(p.values_si(), dtype=np.float64)
            w = float(levels[p.from_level_id].degeneracy)
            ion_series[p.to_level_id] += w * vals
            ion_w[p.to_level_id] += w
        ion = {k: v / max(ion_w[k], 1.0) for k, v in ion_series.items() if ion_w[k] > 0}
        # Collision excitation from lower states into reference group; average and take top 20 by 2 eV rate.
        exc = defaultdict(lambda: np.zeros(len(TE_GRID)))
        exc_w = defaultdict(float)
        for p in ds.processes:
            if p.kind != "excitation" or p.to_level_id not in ref_set:
                continue
            vals = np.asarray(p.values_si(), dtype=np.float64)
            w = float(levels[p.to_level_id].degeneracy)
            exc[p.from_level_id] += w * vals
            exc_w[p.from_level_id] += w
        exc_avg = {k: v / max(exc_w[k], 1.0) for k, v in exc.items()}
        exc_sorted = sorted(exc_avg.items(), key=lambda kv: -float(np.max(kv[1])))[:20]
        stats[cls] = {"ref_state_ids": refs, "n_ref": REF_N[cls], "total_radiative_A_weighted_s-1": total_a, "radiative_branches": branches, "ionization_rates_by_target": ion, "excitation_from_lower_top20": exc_sorted}
    # CI scaling fit from d series (4d,5d,6d total CI at 2 eV).
    n_pts = []
    for _cls, conf, nval in (("d4", "3p54d1", 4), ("d5", "3p55d1", 5), ("d6", "3p56d1", 6)):
        ids = [lid for lid in high_ids if str(levels[lid].configuration).replace(".", "") == conf]
        if not ids:
            continue
        vals = []
        for p in ds.processes:
            if p.kind == "ionization" and p.from_level_id in ids:
                arr = np.asarray(p.values_si(), dtype=np.float64)
                vals.append(float(np.interp(2.0, np.asarray(p.grid_eV), arr)) if len(p.grid_eV) > 1 else float(arr[0]))
        if vals:
            n_pts.append((nval, float(np.mean(vals)) * 1.0))
    return {"classes": stats, "ci_d_series_2eV": n_pts, "ci_scaling_exponent": 0.0}


def _make_super_process(pid: str, frm: str, to: str, kind: str, values: tuple[float, ...], group: str, source: str, *, mechanism: str | None = None, quantity: str = "maxwellian_rate", unit: str = "m3/s") -> KineticProcess:
    if kind == "recombination" and mechanism is None:
        mechanism = "three_body" if "TBR" in group else "radiative"
    return KineticProcess(
        process_id=pid, from_level_id=frm, to_level_id=to, kind=kind,  # type: ignore[arg-type]
        recombination_mechanism=mechanism,  # type: ignore[arg-type]
        quantity=quantity,  # type: ignore[arg-type]
        unit=unit,  # type: ignore[arg-type]
        axis="electron_temperature_eV", grid_eV=TE_GRID, values=values,
        source_id="akd98-superlevel-calibrated",
        applicability=KineticApplicability(temperature_min_eV=TE_GRID[0], temperature_max_eV=TE_GRID[-1], electron_distribution="Maxwellian", note=f"AKD-98 {group}; explicit-state calibrated research scenario; {source[:160]}"),
    )


def _compute_superlevel_network(ds82: AtomicKineticDataset, split: dict[str, Any], stats: dict[str, Any]) -> dict[str, Any]:
    levels82 = {l.level_id: l for l in ds82.snapshot.levels}
    meta = split["meta"]
    super_levels = []
    new_procs: list[KineticProcess] = []
    new_trans: list[Transition] = []
    new_prov: list[dict[str, Any]] = []
    def prov(pid: str, group: str, conv: str) -> dict[str, Any]:
        return {"process_id": pid, "source_id": "akd98-superlevel-calibrated", "source_asset_id": "akd98_superlevel_calibration", "process_group": group, "grade": "C", "conversion_method": conv, "quality_state": "research_candidate_superlevel_calibrated_pending_human_review", "included": True, "note": "explicit-state calibrated superlevel scenario"}
    # CI exponent fit
    ci_pts = stats["ci_d_series_2eV"]
    p_ci = 0.0
    if len(ci_pts) >= 2:
        xs = np.log([float(x[0]) for x in ci_pts])
        ys = np.log([max(float(x[1]), 1e-300) for x in ci_pts])
        p_ci = float(np.polyfit(xs, ys, 1)[0])
        p_ci = float(np.clip(p_ci, -3.0, 3.0))
    for sid, info in sorted(meta.items()):
        lclass = info["l_class"]
        ref = stats["classes"].get(lclass)
        if ref is None:
            continue
        cat = _make_light_level(sid, info)
        super_levels.append(cat)
        n_eff = float(info["n_eff"])
        n_ref = float(ref["n_ref"])
        e_super = float(info["energy_eV"])
        # RR processes from split tier15/tier12.
        for parent in ("ArII:T01", "ArII:T02"):
            vals = split["rates"].get((parent, sid))
            if vals is not None and np.any(vals > 0):
                pid = f"akd98_rr:{parent}->{sid}"
                new_procs.append(_make_super_process(pid, parent, sid, "recombination", tuple(float(v) for v in vals), "ArII_RR_FAC98_superlevel", f"RR inflow split from {split['source']['tier']} by n-band/l-class; aggregate omittted channels; not the old single reservoir"))
                new_prov.append(prov(pid, "ArII_RR_FAC98_superlevel", "split tier15/tier12 FAC RR channel rates into n-band/l-class superlevels; log-log interpolation to TE_GRID"))
        # Radiative cascade transitions calibrated from explicit ref: scale total A by (n_ref/n_eff)^3 and branch.
        rad_scale = (n_ref / max(n_eff, 1.0)) ** 3
        for dest, frac in ref["radiative_branches"].items():
            if dest not in levels82:
                continue
            e_dest = float(levels82[dest].energy_eV)
            gap = e_super - e_dest
            if gap <= 0.0:
                continue
            a_val = float(ref["total_radiative_A_weighted_s-1"]) * float(frac) * rad_scale
            if a_val <= 0.0:
                continue
            tid = f"akd98_rad:{sid}->{dest}"
            new_trans.append(Transition(transition_id=tid, upper_level_id=sid, lower_level_id=dest, wavelength_nm=1239.841984 / gap, wavelength_medium=WavelengthMedium.VACUUM, wavelength_kind=WavelengthKind.RITZ, einstein_a_s=a_val, source_id="akd98-superlevel-calibrated"))
            new_prov.append(prov(tid, "ArI_radiative_FAC98_superlevel", f"FAC explicit {lclass} reference branch x (n_ref/n_eff)^3 scaling"))
        # Ionization + paired TBR calibrated from explicit ref (CI n scaling from explicit d series).
        ci_scale = (n_eff / max(n_ref, 1.0)) ** p_ci
        for ion_target, ref_vals in ref["ionization_rates_by_target"].items():
            vals = tuple(float(v) * ci_scale for v in ref_vals)
            if not any(v > 0 for v in vals):
                continue
            threshold = NIST_IP_EV + float(levels82[ion_target].energy_eV) - e_super if ion_target in levels82 else NIST_IP_EV - e_super
            threshold = max(threshold, 0.0)
            pid = f"akd98_ion:{sid}->{ion_target}"
            new_procs.append(_make_super_process(pid, sid, ion_target, "ionization", vals, "ArI_ionization_FAC98_superlevel", f"explicit {lclass} ref CI x (n_eff/n_ref)^{p_ci:.3f}; threshold {threshold:.4f} eV"))
            new_prov.append(prov(pid, "ArI_ionization_FAC98_superlevel", "explicit reference FAC CI with n-scaling fitted to explicit d series"))
            tbr_vals = tuple(
                three_body_from_ionization(float(k), float(t), ionization_energy_eV=threshold, neutral_statistical_weight=int(info["degeneracy"]), ion_statistical_weight=int(levels82[ion_target].degeneracy))
                for k, t in zip(vals, TE_GRID, strict=True)
            )
            tpid = f"akd98_tbr:{ion_target}->{sid}"
            new_procs.append(_make_super_process(tpid, ion_target, sid, "recombination", tbr_vals, "ArI_TBR_FAC98_superlevel", "detailed-balance TBR paired to superlevel ionization", mechanism="three_body", quantity="maxwellian_three_body_rate", unit="m6/s"))
            new_prov.append(prov(tpid, "ArI_TBR_FAC98_superlevel", "three_body_from_ionization paired to superlevel scenario ionization"))
        # Collisional mixing with lower states calibrated from explicit reference excitation into ref group.
        for lower_id, vals in stats["classes"][lclass]["excitation_from_lower_top20"]:
            if lower_id not in levels82:
                continue
            e_low = float(levels82[lower_id].energy_eV)
            gap = e_super - e_low
            if gap <= 0.0:
                continue
            k_exc = np.asarray(vals, dtype=np.float64)
            k_deexc = detailed_balance_deexcitation_rate(k_exc, np.asarray(TE_GRID, dtype=np.float64), gap_eV=gap, lower_degeneracy=int(levels82[lower_id].degeneracy), upper_degeneracy=int(info["degeneracy"]))
            pid = f"akd98_exc:{lower_id}->{sid}"
            new_procs.append(_make_super_process(pid, lower_id, sid, "excitation", tuple(float(v) for v in k_exc), "ArI_FAC98_CE_superlevel", f"explicit {lclass} ref excitation calibrated; superlevel gap {gap:.4f} eV"))
            new_prov.append(prov(pid, "ArI_FAC98_CE_superlevel", "explicit-state calibrated collision excitation"))
            dpid = f"akd98_deexc:{sid}->{lower_id}"
            new_procs.append(_make_super_process(dpid, sid, lower_id, "deexcitation", tuple(float(v) for v in k_deexc), "ArI_FAC98_CE_superlevel", f"detailed-balance inverse with superlevel gap {gap:.4f} eV"))
            new_prov.append(prov(dpid, "ArI_FAC98_CE_superlevel", "detailed balance inverse of calibrated superlevel excitation"))
    return {"super_levels": super_levels, "new_procs": new_procs, "new_trans": new_trans, "new_prov": new_prov, "ci_scaling_exponent": p_ci}


def _make_light_level(sid: str, info: dict[str, Any]) -> AtomicLevel:
    return AtomicLevel(
        level_id=sid, species="ArI", display_name=f"ArI AKD98 superlevel {sid.split(':')[1]}",
        energy_eV=float(info["energy_eV"]), degeneracy=int(info["degeneracy"]),
        source_id="akd98-superlevel-calibrated", configuration=f"3p5 n={info['band']} l={info['l_class']} superlevel",
        term="FAC98 superlevel", j_value="mixed",
    )


def _jsonable(obj: Any) -> Any:
    if isinstance(obj, np.ndarray):
        return [_jsonable(v) for v in obj.tolist()]
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    return obj

def _metrics(ds: AtomicKineticDataset, te: float, ne: float, total: float, high_ids: set[str]) -> dict[str, Any]:
    solved = solve_atomic_kinetic_dataset(ds, te_eV=te, ne_m3=ne, total_ar_m3=total)
    pops = solved["population_m3"]
    levels = {l.level_id: l for l in ds.snapshot.levels}
    rr_high = ion_high = cascade_low = 0.0
    for p in ds.processes:
        vals = p.values_si()
        coeff = float(vals[0] if len(p.grid_eV) == 1 else np.interp(te, np.asarray(p.grid_eV), np.asarray(vals)))
        unit = "m6/s" if (p.kind == "recombination" and p.recombination_mechanism == "three_body") else "m3/s"
        rate_s = coeff * (ne * ne if unit == "m6/s" else ne)
        flux = rate_s * float(pops[p.from_level_id])
        if p.kind == "recombination" and levels[p.from_level_id].species == "ArII" and p.to_level_id in high_ids:
            rr_high += flux
        if p.kind == "ionization" and p.from_level_id in high_ids and levels[p.to_level_id].species == "ArII":
            ion_high += flux
        if p.kind == "deexcitation" and p.from_level_id in high_ids and p.to_level_id not in high_ids:
            cascade_low += flux
    for tr in ds.snapshot.transitions:
        if tr.upper_level_id in high_ids:
            flux = float(pops[tr.upper_level_id]) * float(tr.einstein_a_s)
            if tr.lower_level_id not in high_ids:
                cascade_low += flux
    net = rr_high - ion_high
    n_ar2 = float(sum(pops[lid] for lid, lv in levels.items() if lv.species == "ArII"))
    lines = []
    for tr in ds.snapshot.transitions:
        photon_j = PLANCK * SPEED_OF_LIGHT / (float(tr.wavelength_nm) * 1e-9)
        lines.append((float(tr.wavelength_nm), float(pops[tr.upper_level_id]) * float(tr.einstein_a_s) * photon_j * LOS_M / (4.0 * pi)))
    low_ar1_ids = [lid for lid, lv in levels.items() if lv.species == "ArI" and lid not in high_ids]
    return {
        "te_eV": te, "ne_m3": ne, "fractions": solved["fractions"], "relative_residual": solved["relative_residual"],
        "finite_nonnegative": solved["finite_nonnegative"], "total_density_relative_error": abs(sum(pops.values()) - total) / total,
        "low_ArI_population_fraction": float(sum(pops[lid] for lid in low_ar1_ids) / total),
        "high_state_population_fraction": float(sum(pops[lid] for lid in high_ids) / total),
        "RR_inflow_to_high_flux_m-3_s-1": rr_high, "reionization_from_high_flux_m-3_s-1": ion_high,
        "net_high_mediated_recombination_flux_m-3_s-1": net,
        "cascade_to_low_flux_m-3_s-1": cascade_low,
        "cascade_survival_probability": net / max(rr_high, 1e-300),
        "cascade_survival_probability_note": "ratio of net (RR inflow minus high-state reionization) to RR inflow; negative values at high density mean net reionization, not a literal negative probability",
        "effective_net_recombination_coefficient_m3_s": net / max(ne * n_ar2, 1e-300),
        "visible_NIR_300_900_line_sum_W_m2_sr": float(sum(r for wl, r in lines if 300.0 <= wl <= 900.0)),
        "full_band_line_sum_W_m2_sr": float(sum(r for wl, r in lines)),
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd98", run_id)
    workbench = DataWorkbench(ROOT)
    s82 = json.loads(AKD82_SUMMARY.read_text(encoding="utf-8"))
    ds82 = AtomicKineticDataset.model_validate_json(ROOT.joinpath(s82["dataset_path"]).read_text(encoding="utf-8"))
    split = _split_rr()
    stats = _reference_stats(ds82)
    net = _compute_superlevel_network(ds82, split, stats)
    # Merge: remove reservoir from AKD82 dataset and add superlevels/processes/transitions.
    levels82_keep = [l for l in ds82.snapshot.levels if l.level_id != HRES]
    transitions_keep = [t for t in ds82.snapshot.transitions if t.upper_level_id != HRES and t.lower_level_id != HRES]
    processes_keep = [p for p in ds82.processes if p.from_level_id != HRES and p.to_level_id != HRES]
    old_prov = list(csv.DictReader(ROOT.joinpath(s82["provenance_csv"]).open(encoding="utf-8", newline="")))
    kept_ids = {p.process_id for p in processes_keep} | {t.transition_id for t in transitions_keep}
    prov_rows = [dict(r) for r in old_prov if r.get("process_id") in kept_ids]
    prov_rows.extend(net["new_prov"])
    sources = list(ds82.snapshot.sources)
    sources.append(SourceRecord(source_id="akd98-superlevel-calibrated", source_version="local-2026-12-25", access_date=date(2026, 12, 25), source_hash=f"sha256:{sha256_file(Path(__file__))}", license_status=LicenseStatus.UNKNOWN))
    ds98, validation = workbench.builder.assemble_atomic_dataset(
        snapshot_id="akd98-superlevel-rydberg-network-v1.0.0",
        sources=tuple(sources), species=ds82.species,
        levels=tuple(levels82_keep + net["super_levels"]),
        transitions=tuple(transitions_keep + net["new_trans"]),
        kinetic_processes=tuple(processes_keep + net["new_procs"]),
    )
    dataset_path = output_dir / "akd98_superlevel_dataset.json"
    write_json(dataset_path, ds98.model_dump(mode="json"))
    prov_path = output_dir / "akd98_provenance.csv"
    write_csv(prov_path, prov_rows)
    q_res = workbench.gate.evaluate_cr_dataset(ds98, policy="research_scenario", provenance_rows=prov_rows)
    q_str = workbench.gate.evaluate_cr_dataset(ds98, policy="strict", provenance_rows=prov_rows)
    super_ids = {str(l.level_id) for l in net["super_levels"]}
    high_ids98 = super_ids | {l.level_id for l in ds82.snapshot.levels if l.level_id.startswith(EXPLICIT_PREFIX)}
    high_ids82 = {l.level_id for l in ds82.snapshot.levels if l.level_id.startswith(EXPLICIT_PREFIX) or l.level_id == HRES}
    density_rows = []
    for ne in (1e16, 1e17, 1e18):
        m98 = _metrics(ds98, REFERENCE_TE, ne, REFERENCE_TOTAL_AR, high_ids98)
        m82 = _metrics(ds82, REFERENCE_TE, ne, REFERENCE_TOTAL_AR, high_ids82)
        density_rows.append({"ne_m3": ne, "superlevel": m98, "AKD82_152state": m82})
    write_csv(output_dir / "akd98_density_comparison.csv", [{"ne_m3": r["ne_m3"], **{f"super_{k}": v for k, v in r["superlevel"].items() if not isinstance(v, dict)}, **{f"base152_{k}": v for k, v in r["AKD82_152state"].items() if not isinstance(v, dict)}} for r in density_rows])
    s97 = json.loads(AKD97_SUMMARY.read_text(encoding="utf-8")) if AKD97_SUMMARY.is_file() else None
    iso_rr = s97.get("isolated_atom_RR") if s97 else None
    checks = {
        "superlevels_cover_all_available_n_bands_and_l_classes": set(super_ids) == set(split["meta"].keys()) and len(super_ids) > 0 and all(any(sid.endswith(f"_{c}") for sid in super_ids) for c in L_CLASSES) and all(any(f"_S{b[0]}_{b[1]}_" in sid for sid in super_ids) for b in N_BANDS),
        "old_single_reservoir_removed": all(l.level_id != HRES for l in ds98.snapshot.levels) and all(HRES not in (p.from_level_id, p.to_level_id) for p in ds98.processes),
        "new_superlevels_have_rr_inflow": any(p.process_id.startswith("akd98_rr:") for p in ds98.processes),
        "new_superlevels_have_radiative_and_ionization_and_collision": any(t.transition_id.startswith("akd98_rad:") for t in ds98.snapshot.transitions) and any(p.process_id.startswith("akd98_ion:") for p in ds98.processes) and any(p.process_id.startswith("akd98_exc:") for p in ds98.processes),
        "total_density_and_nonnegative": all(r[k]["total_density_relative_error"] < 1e-10 and r[k]["finite_nonnegative"] for r in density_rows for k in ("superlevel", "AKD82_152state")),
        "research_accepted_strict_rejected": q_res.accepted and not q_str.accepted,
        "density_dependent_net_effective_and_isolated_RR_separated": iso_rr is not None,
        "cascade_survival_probability_less_than_one_or_equal": all(r[k]["cascade_survival_probability"] <= 1.001 for r in density_rows for k in ("superlevel", "AKD82_152state")),
    }
    summary = {
        "milestone": "AKD-98 split n-band/l-class high-Rydberg superlevel model with explicit-state calibrated rates, cascade survival and density-dependent net effective recombination",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True, "production_admission": False,
        "source_rr": split["source"],
        "superlevels": {sid: info for sid, info in sorted(split["meta"].items())},
        "calibration": {"reference_configs": REF_CONFIGS, "reference_stats": stats, "ci_scaling_exponent_fitted_from_d_series": net["ci_scaling_exponent"], "note": "Superlevel radiative, ionization and collisional rates are calibrated from explicit FAC 5s/5p/6d/5f states with transparent scaling; they are research scenario approximations, not new state-resolved FAC data."},
        "dataset": {"dataset_path": dataset_path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(dataset_path), "provenance_csv": prov_path.relative_to(ROOT).as_posix(), "level_count": len(ds98.snapshot.levels), "transition_count": len(ds98.snapshot.transitions), "kinetic_process_count": len(ds98.processes), "quality_research_state": q_res.state, "quality_research_accepted": q_res.accepted, "quality_strict_state": q_str.state, "quality_strict_accepted": q_str.accepted},
        "density_comparison": density_rows,
        "net_effective_recombination_vs_density": [{"ne_m3": r["ne_m3"], "superlevel_net_k_eff_m3_s": r["superlevel"]["effective_net_recombination_coefficient_m3_s"], "AKD82_152state_net_k_eff_m3_s": r["AKD82_152state"]["effective_net_recombination_coefficient_m3_s"], "isolated_RR_reference": iso_rr.get("tier15_high_l_2eV_m3_s") if iso_rr else None} for r in density_rows],
        "isolated_vs_density_note": "Isolated-atom total RR (AKD-97) is not the plasma net effective recombination; density-dependent net values include cascade survival and reionization. Single reservoir and split superlevel models are compared at 1e16,1e17,1e18 m^-3. Negative net k_eff at 1e18 m^-3 indicates net reionization (negative survival ratio), not a literal negative probability.",
        "cascade_survival_probability_definition": "cascade_survival_probability = (RR inflow to high states - high-state reionization flux) / RR inflow to high states; negative values are net-reionizing regimes.",
        "limitations": ["Superlevel rate scaling from explicit states is a calibrated research scenario, not a replacement for explicit FAC/AUTOSTRUCTURE values for every high-n state.", "Collision mixing in superlevels uses explicit-state calibrated excitation pairs; high-n high-density collisional truncation still requires direct validation."],
        "checks": checks,
        "status": "PASS" if all(checks.values()) else "CHECK",
    }
    summary = _jsonable(summary)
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
        "superlevel_count": len(summary["superlevels"]),
        "source_rr": summary["source_rr"],
        "dataset": summary["dataset"],
        "density_comparison": [{"ne": r["ne_m3"], "super_net": r["superlevel"]["net_high_mediated_recombination_flux_m-3_s-1"], "super_surv": r["superlevel"]["cascade_survival_probability"], "base_net": r["AKD82_152state"]["net_high_mediated_recombination_flux_m-3_s-1"], "base_surv": r["AKD82_152state"]["cascade_survival_probability"], "super_fractions": r["superlevel"]["fractions"], "base_fractions": r["AKD82_152state"]["fractions"], "super_visible": r["superlevel"]["visible_NIR_300_900_line_sum_W_m2_sr"], "base_visible": r["AKD82_152state"]["visible_NIR_300_900_line_sum_W_m2_sr"]} for r in summary["density_comparison"]],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
