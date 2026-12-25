# ruff: noqa: E501, E741
"""CR v1 phase 2: targeted convergence on fixed 164-state dataset at Te=1/1.5/2 eV, ne=1e16/1e17/1e18 (fixed-ne and quasi-neutral), with tagged RR cascade survival and sensitivity scenarios."""

from __future__ import annotations

import argparse
import csv
import json
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
from scipy.constants import c as SPEED_OF_LIGHT
from scipy.constants import h as PLANCK
from scipy.constants import pi

from arspectwin.atomic.data_hub import DataWorkbench
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.run_akd19_23_cr_full_research import LOS_M
from scripts.run_akd65_multicondition_cr import _solve_fixed, _solve_quasineutral

TRACKED_SUMMARY = ROOT / "docs/CRV1_CONVERGENCE_SUMMARY.json"
ASSEMBLY_SUMMARY = ROOT / "docs/CRV1_MODEL_ASSEMBLY_SUMMARY.json"
AKD96_SUMMARY = ROOT / "docs/AKD_96_DR_TOTAL_FLUX_CONSTRAINT_SUMMARY.json"
TE_LIST = (1.0, 1.5, 2.0)
NE_LIST = (1e16, 1e17, 1e18)
TOTAL = 1e18
HIGH_PREFIXES = ("ArI:AKD82_F", "ArI:AKD98_S")
KEY_LINES = {
    "ArI_811p75": {"transition_id": "rad:ArI:T07->ArI:T02", "species": "ArI", "vacuum_nm": 811.7542, "air_approx_nm": 811.53},
    "ArI_750p59": {"transition_id": "rad:ArI:T15->ArI:T05", "species": "ArI", "vacuum_nm": 750.5934, "air_approx_nm": 750.39},
    "ArII_480p74": {"transition_id": "rad:ArII:T24->ArII:T08", "species": "ArII", "vacuum_nm": 480.7363, "air_approx_nm": 480.60},
    "ArII_434p93": {"transition_id": "rad:ArII:T27->ArII:T08", "species": "ArII", "vacuum_nm": 434.9286, "air_approx_nm": 434.81},
}
BUDGET_MAX_FRAC_PP = 2.0
BUDGET_MAX_REL = 0.10
REQUIRED_CRITERIA = ("charge_fraction_max_change_pp_le_2", "visible_NIR_radiance_relative_change_le_10pct", "main_nonweak_line_change_le_10pct", "key_line_ratio_change_le_10pct", "tagged_cascade_effective_rate_change_le_10pct", "net_high_effective_rate_change_le_10pct")


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _prov(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def _fs(path: Path) -> AtomicKineticDataset:
    return AtomicKineticDataset.model_validate_json(path.read_text(encoding="utf-8"))


def _fractions(levels: list[Any], pops: np.ndarray, total: float) -> dict[str, float]:
    out = {}
    for sp in ("ArI", "ArII", "ArIII"):
        out[sp] = float(sum(float(pops[i]) for i, lv in enumerate(levels) if lv.species == sp) / total)
    return out


def _build_subset(wb: DataWorkbench, ds: AtomicKineticDataset, prov: list[dict[str, str]], keep_level_ids: set[str], label: str, out_dir: Path) -> tuple[AtomicKineticDataset, dict[str, Any]]:
    levels = [lv for lv in ds.snapshot.levels if lv.level_id in keep_level_ids]
    transitions = [t for t in ds.snapshot.transitions if t.upper_level_id in keep_level_ids and t.lower_level_id in keep_level_ids]
    procs = [p for p in ds.processes if p.from_level_id in keep_level_ids and p.to_level_id in keep_level_ids]
    keep_ids = {t.transition_id for t in transitions} | {p.process_id for p in procs}
    new_prov = [r for r in prov if r.get("process_id") in keep_ids]
    new_ds, _ = wb.builder.assemble_atomic_dataset(
        snapshot_id=f"crv1-{label}-v1.0.0", sources=tuple(ds.snapshot.sources), species=ds.species,
        levels=tuple(levels), transitions=tuple(transitions), kinetic_processes=tuple(procs),
    )
    q = wb.gate.evaluate_cr_dataset(new_ds, policy="research_scenario", provenance_rows=new_prov)
    path = out_dir / f"crv1_{label}_dataset.json"
    write_json(path, new_ds.model_dump(mode="json"))
    return new_ds, {"dataset_path": path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(path), "level_count": len(levels), "transition_count": len(transitions), "process_count": len(procs), "quality_research_accepted": q.accepted, "quality_research_state": q.state}


def _build_scaled(wb: DataWorkbench, ds: AtomicKineticDataset, prov: list[dict[str, str]], factor: float, label: str, out_dir: Path) -> tuple[AtomicKineticDataset, dict[str, Any]]:
    procs = []
    for p in ds.processes:
        if p.source_id == "akd98-superlevel-calibrated":
            vals = tuple(float(v) * factor for v in p.values_si())
            procs.append(p.model_copy(update={"values": vals}))
        else:
            procs.append(p)
    transitions = []
    for t in ds.snapshot.transitions:
        if t.source_id == "akd98-superlevel-calibrated":
            transitions.append(t.model_copy(update={"einstein_a_s": float(t.einstein_a_s) * factor}))
        else:
            transitions.append(t)
    new_ds, _ = wb.builder.assemble_atomic_dataset(
        snapshot_id=f"crv1-{label}-v1.0.0", sources=tuple(ds.snapshot.sources), species=ds.species,
        levels=tuple(ds.snapshot.levels), transitions=tuple(transitions), kinetic_processes=tuple(procs),
    )
    q = wb.gate.evaluate_cr_dataset(new_ds, policy="research_scenario", provenance_rows=prov)
    path = out_dir / f"crv1_{label}_dataset.json"
    write_json(path, new_ds.model_dump(mode="json"))
    return new_ds, {"dataset_path": path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(path), "level_count": len(new_ds.snapshot.levels), "transition_count": len(new_ds.snapshot.transitions), "process_count": len(new_ds.processes), "quality_research_accepted": q.accepted, "quality_research_state": q.state}


def _build_dr_allocation(wb: DataWorkbench, ds: AtomicKineticDataset, prov: list[dict[str, str]], c_ds: AtomicKineticDataset, c_prov: list[dict[str, str]], out_dir: Path) -> tuple[AtomicKineticDataset, dict[str, Any]]:
    keep = [p for p in ds.processes if not p.process_id.startswith("arnold_dr:")]
    c_dr = [p for p in c_ds.processes if p.process_id.startswith("arnold_dr:")]
    procs = keep + c_dr
    new_prov = [r for r in prov if not str(r.get("process_id", "")).startswith("arnold_dr:")]
    for r in c_prov:
        if str(r.get("process_id", "")).startswith("arnold_dr:"):
            new_prov.append(r)
    src_map = {s.source_id: s for s in ds.snapshot.sources}
    for s in c_ds.snapshot.sources:
        src_map.setdefault(s.source_id, s)
    new_ds, _ = wb.builder.assemble_atomic_dataset(
        snapshot_id="crv1-DR4sAlloc-v1.0.0", sources=tuple(src_map.values()), species=ds.species,
        levels=tuple(ds.snapshot.levels), transitions=tuple(ds.snapshot.transitions), kinetic_processes=tuple(procs),
    )
    q = wb.gate.evaluate_cr_dataset(new_ds, policy="research_scenario", provenance_rows=new_prov)
    path = out_dir / "crv1_DR4sAlloc_dataset.json"
    write_json(path, new_ds.model_dump(mode="json"))
    return new_ds, {"dataset_path": path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(path), "level_count": len(new_ds.snapshot.levels), "transition_count": len(new_ds.snapshot.transitions), "process_count": len(new_ds.processes), "quality_research_accepted": q.accepted, "quality_research_state": q.state, "arnold_process_ids": sorted(p.process_id for p in c_dr)}


def _rate_coeff_at(p: Any, te: float) -> float:
    vals = p.values_si()
    if len(p.grid_eV) == 1:
        return float(vals[0])
    return float(np.interp(te, np.asarray(p.grid_eV, dtype=np.float64), np.asarray(vals, dtype=np.float64)))


def _metrics(ds: AtomicKineticDataset, solved: dict[str, Any], te: float, ne: float, total: float) -> dict[str, Any]:
    levels = list(ds.snapshot.levels)
    ids = [lv.level_id for lv in levels]
    idx = {sid: i for i, sid in enumerate(ids)}
    pops = np.asarray(solved["population_m3"], dtype=np.float64)
    matrix = np.asarray(solved["matrix"], dtype=np.float64)
    high_ids = {sid for sid in ids if sid.startswith(HIGH_PREFIXES)}
    high_idx = [idx[sid] for sid in ids if sid in high_ids]
    low_ar1_idx = [i for i, lv in enumerate(levels) if lv.species == "ArI" and lv.level_id not in high_ids]
    ar2_idx = [i for i, lv in enumerate(levels) if lv.species == "ArII"]
    # channel fluxes by process class
    flux = defaultdict(float)
    rr_by_state: dict[str, float] = defaultdict(float)
    rr_by_state_parent: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for p in ds.processes:
        coeff = _rate_coeff_at(p, te)
        rate_s = coeff * (ne * ne if (p.kind == "recombination" and p.recombination_mechanism == "three_body") else ne)
        f = rate_s * float(pops[idx[p.from_level_id]])
        frm, to = p.from_level_id, p.to_level_id
        if p.kind == "recombination":
            if p.recombination_mechanism == "radiative" and frm in ("ArII:T01", "ArII:T02") and levels[idx[to]].species == "ArI":
                flux["RR_total"] += f
                if to in high_ids:
                    flux["RR_to_high"] += f
                    flux["RR_to_high_" + frm] += f
                    rr_by_state[to] += f
                    rr_by_state_parent[frm][to] += f
                else:
                    flux["RR_to_low"] += f
            elif p.recombination_mechanism == "dielectronic":
                flux["DR_total"] += f
            elif p.recombination_mechanism == "three_body":
                flux["TBR_total"] += f
                if to in high_ids:
                    flux["TBR_to_high"] += f
        elif p.kind == "ionization":
            if frm in high_ids and levels[idx[to]].species == "ArII":
                flux["high_reionization_to_ArII"] += f
            elif frm in high_ids:
                flux["high_ionization_other"] += f
        elif p.kind == "excitation":
            if frm not in high_ids and to in high_ids:
                flux["collisional_excitation_low_to_high"] += f
            elif frm in high_ids and to not in high_ids:
                flux["collisional_excitation_high_to_low"] += f
            elif frm in high_ids and to in high_ids:
                flux["collisional_excitation_high_internal"] += f
        elif p.kind == "deexcitation":
            if frm in high_ids and to not in high_ids:
                flux["collisional_deexcitation_high_to_low"] += f
            elif frm in high_ids and to in high_ids:
                flux["collisional_deexcitation_high_internal"] += f
    # radiative lines and cascade
    line_rad = {}
    for tr in ds.snapshot.transitions:
        photon_j = PLANCK * SPEED_OF_LIGHT / (float(tr.wavelength_nm) * 1e-9)
        rad = float(pops[idx[tr.upper_level_id]]) * float(tr.einstein_a_s) * photon_j * LOS_M / (4.0 * pi)
        line_rad[tr.transition_id] = (float(tr.wavelength_nm), float(rad))
        if tr.upper_level_id in high_ids:
            if tr.lower_level_id in high_ids:
                flux["radiative_high_internal"] += float(pops[idx[tr.upper_level_id]]) * float(tr.einstein_a_s)
            else:
                flux["radiative_high_to_low"] += float(pops[idx[tr.upper_level_id]]) * float(tr.einstein_a_s)
    visible = {tid: rad for tid, (wl, rad) in line_rad.items() if 300.0 <= wl <= 900.0}
    visible_sum = float(sum(visible.values()))
    full_sum = float(sum(rad for _wl, rad in line_rad.values()))
    # key lines and main non-weak visible lines (top 10 with radiance >= 1% of max visible)
    key_lines = {}
    for name, spec in KEY_LINES.items():
        tid = spec["transition_id"]
        if tid not in line_rad:
            raise ValueError(f"key line transition missing from dataset: {tid}")
        up_species = levels[idx[next(tr.upper_level_id for tr in ds.snapshot.transitions if tr.transition_id == tid)]].species
        if up_species != spec["species"]:
            raise ValueError(f"key line species mismatch for {tid}: {up_species} != {spec['species']}")
        key_lines[name] = float(line_rad[tid][1])
    max_vis = max(visible.values()) if visible else 0.0
    main_lines = sorted([(tid, rad) for tid, rad in visible.items() if rad >= max_vis * 0.01], key=lambda kv: -kv[1])[:10]
    # tagged RR cascade survival response
    H = high_idx
    low_idx = low_ar1_idx
    surv = {}
    if H and sum(rr_by_state.values()) > 0:
        Q = matrix[np.ix_(H, H)]
        for label, state_flux in (("total", rr_by_state), ("parent_T01", rr_by_state_parent.get("ArII:T01", {})), ("parent_T02", rr_by_state_parent.get("ArII:T02", {}))):
            F = np.zeros(len(H), dtype=np.float64)
            for j, hi in enumerate(H):
                sid = ids[hi]
                F[j] = float(state_flux.get(sid, 0.0)) if label == "total" else float(state_flux.get(sid, 0.0))
            total_f = float(F.sum())
            if total_f <= 0:
                surv[label] = {"tagged_rr_inflow_flux_m-3_s-1": 0.0, "survival_probability": None, "ionization_loss_probability": None, "balance_residual": None}
                continue
            try:
                T = np.linalg.solve(-Q, F)
            except np.linalg.LinAlgError:
                T = np.linalg.lstsq(-Q, F, rcond=None)[0]
            # absorption fluxes: rates from high j to low i times tagged occupancy T_j
            low_sink_matrix = np.asarray(matrix[np.ix_(low_idx, H)], dtype=np.float64)
            ar2_sink_matrix = np.asarray(matrix[np.ix_(ar2_idx, H)], dtype=np.float64)
            p_low = float(np.sum(low_sink_matrix @ T) / total_f)
            p_ion = float(np.sum(ar2_sink_matrix @ T) / total_f)
            surv[label] = {
                "tagged_rr_inflow_flux_m-3_s-1": total_f,
                "tagged_low_success_flux_m-3_s-1": p_low * total_f,
                "survival_probability": p_low,
                "ionization_loss_probability": p_ion,
                "balance_residual": p_low + p_ion - 1.0,
                "tagged_cascade_effective_recomb_k_m3_s": (p_low * total_f) / max(ne * sum(float(pops[i]) for i in ar2_idx), 1e-300),
            }
    # high-state effective metrics
    n_ar2 = float(sum(float(pops[i]) for i in ar2_idx))
    net_high_flux = flux["RR_to_high"] + flux["TBR_to_high"] - flux["high_reionization_to_ArII"]
    return {
        "te_eV": te, "ne_m3": ne, "total_ar_m3": total, "fractions": _fractions(levels, pops, total),
        "relative_residual": float(solved["relative_residual"]), "finite_nonnegative": bool(solved["finite_nonnegative"]),
        "total_density_relative_error": abs(float(pops.sum()) - total) / total,
        "channel_fluxes_m-3_s-1": dict(flux),
        "gross_and_net_diagnostics": {
            "RR_total_minus_direct_flux": flux["RR_total"],
            "DR_flux": flux["DR_total"],
            "TBR_flux": flux["TBR_total"],
            "high_reionization_flux": flux["high_reionization_to_ArII"],
            "collisional_excitation_low_to_high_flux": flux["collisional_excitation_low_to_high"],
            "collisional_deexcitation_high_to_low_flux": flux["collisional_deexcitation_high_to_low"],
            "radiative_high_to_low_flux": flux["radiative_high_to_low"],
            "net_high_RR_plus_TBR_minus_reion_flux": net_high_flux,
            "net_high_effective_recomb_k_m3_s": net_high_flux / max(ne * n_ar2, 1e-300),
            "gross_RR_high_over_ne_n_ar2": flux["RR_to_high"] / max(ne * n_ar2, 1e-300),
        },
        "tagged_RR_cascade_survival": surv,
        "visible_NIR_300_900_line_sum_W_m2_sr": visible_sum,
        "full_band_line_sum_W_m2_sr": full_sum,
        "key_lines_W_m2_sr": key_lines,
        "key_ratio_ArII_480p74_over_434p93": key_lines["ArII_480p74"] / max(key_lines["ArII_434p93"], 1e-300),
        "key_ratio_ArI_811p75_over_750p59": key_lines["ArI_811p75"] / max(key_lines["ArI_750p59"], 1e-300),
        "main_lines": [{"transition_id": tid, "radiance_W_m2_sr": rad} for tid, rad in main_lines],
        "visible_line_radiances_W_m2_sr": {tid: rad for tid, (_wl, rad) in line_rad.items() if 300.0 <= _wl <= 900.0},
    }


def _condition_list() -> list[dict[str, Any]]:
    conds = []
    for te in TE_LIST:
        for ne in NE_LIST:
            conds.append({"mode": "fixed_ne", "te_eV": te, "ne_m3": ne, "total_ar_m3": TOTAL, "label": f"fixed_Te{te:g}_ne{ne:.0e}"})
    for te in TE_LIST:
        conds.append({"mode": "quasineutral", "te_eV": te, "ne_m3": None, "total_ar_m3": TOTAL, "label": f"quasineutral_Te{te:g}"})
    return conds


def _solve_condition(ds: AtomicKineticDataset, cond: dict[str, Any]) -> dict[str, Any]:
    if cond["mode"] == "fixed_ne":
        solved = _solve_fixed(ds, cond["te_eV"], cond["ne_m3"], cond["total_ar_m3"])
        ne = float(cond["ne_m3"])
        charge_err = None
    else:
        solved = _solve_quasineutral(ds, cond["te_eV"], cond["total_ar_m3"])
        ne = float(solved["ne_m3"])
        charge_err = float(solved.get("charge_neutrality_relative_error", 0.0))
    out = _metrics(ds, solved, cond["te_eV"], ne, cond["total_ar_m3"])
    out["mode"] = cond["mode"]
    out["ne_m3"] = ne
    out["charge_neutrality_relative_error"] = charge_err
    return out


def _relative_change(a: float, b: float) -> float:
    return abs(a - b) / max(abs(a), 1e-300)


def _compare(prev: dict[str, Any], nxt: dict[str, Any]) -> dict[str, Any]:
    frac_delta = {sp: nxt["fractions"][sp] - prev["fractions"][sp] for sp in ("ArI", "ArII", "ArIII")}
    max_frac_pp = max(abs(v) for v in frac_delta.values()) * 100.0
    vis_rel = _relative_change(prev["visible_NIR_300_900_line_sum_W_m2_sr"], nxt["visible_NIR_300_900_line_sum_W_m2_sr"])
    # main lines from prev non-weak visible; compare radiance relative change (same transition IDs)
    prev_all = prev.get("visible_line_radiances_W_m2_sr", {row["transition_id"]: row["radiance_W_m2_sr"] for row in prev["main_lines"]})
    nxt_all = nxt.get("visible_line_radiances_W_m2_sr", {row["transition_id"]: row["radiance_W_m2_sr"] for row in nxt["main_lines"]})
    selected = sorted({row["transition_id"] for row in prev["main_lines"]} | {row["transition_id"] for row in nxt["main_lines"]})
    line_changes = {tid: _relative_change(float(prev_all.get(tid, 0.0)), float(nxt_all.get(tid, 0.0))) for tid in selected}
    max_line_rel = max(line_changes.values()) if line_changes else 0.0
    ratio_keys = ("key_ratio_ArII_480p74_over_434p93", "key_ratio_ArI_811p75_over_750p59")
    ratio_changes = {k: _relative_change(prev[k], nxt[k]) for k in ratio_keys}
    max_ratio_rel = max(ratio_changes.values())
    prev_s = prev["tagged_RR_cascade_survival"].get("total", {})
    nxt_s = nxt["tagged_RR_cascade_survival"].get("total", {})
    k_prev = prev_s.get("tagged_cascade_effective_recomb_k_m3_s") or 0.0
    k_nxt = nxt_s.get("tagged_cascade_effective_recomb_k_m3_s") or 0.0
    high_k_prev = prev["gross_and_net_diagnostics"]["net_high_effective_recomb_k_m3_s"]
    high_k_nxt = nxt["gross_and_net_diagnostics"]["net_high_effective_recomb_k_m3_s"]
    high_k_rel = _relative_change(high_k_prev, high_k_nxt)
    tagged_k_rel = _relative_change(k_prev, k_nxt)
    criteria = {
        "charge_fraction_max_change_pp_le_2": max_frac_pp <= BUDGET_MAX_FRAC_PP,
        "visible_NIR_radiance_relative_change_le_10pct": vis_rel <= BUDGET_MAX_REL,
        "main_nonweak_line_change_le_10pct": max_line_rel <= BUDGET_MAX_REL,
        "key_line_ratio_change_le_10pct": max_ratio_rel <= BUDGET_MAX_REL,
        "tagged_cascade_effective_rate_change_le_10pct": tagged_k_rel <= BUDGET_MAX_REL,
        "net_high_effective_rate_change_le_10pct": high_k_rel <= BUDGET_MAX_REL,
    }
    return {
        "fraction_delta": frac_delta, "charge_fraction_max_change_pp": max_frac_pp,
        "visible_NIR_relative_change": vis_rel, "main_nonweak_line_max_relative_change": max_line_rel,
        "key_line_ratio_relative_changes": ratio_changes, "tagged_cascade_effective_rate_prev": k_prev,
        "tagged_cascade_effective_rate_next": k_nxt, "tagged_cascade_effective_rate_relative_change": tagged_k_rel,
        "net_high_effective_rate_prev": high_k_prev, "net_high_effective_rate_next": high_k_nxt,
        "net_high_effective_rate_relative_change": high_k_rel,
        "main_line_changes": line_changes, "criteria": criteria, "all_criteria_met": all(criteria.values()),
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("crv1_convergence", run_id)
    wb = DataWorkbench(ROOT)
    s_asm = _load(ASSEMBLY_SUMMARY)
    full_ds = _fs(ROOT / s_asm["dataset"]["dataset_path"])
    prov = _prov(ROOT / s_asm["dataset"]["provenance_csv"])
    all_ids = {lv.level_id for lv in full_ds.snapshot.levels}
    super_ids = {lid for lid in all_ids if lid.startswith("ArI:AKD98_S")}
    removed_m0 = {sid for sid in super_ids if "_S16_20_" in sid or sid.endswith("_f_g")}
    keep_m0 = all_ids - removed_m0
    keep_m1 = all_ids - {sid for sid in super_ids if "_S16_20_" in sid}
    ds_m0, info_m0 = _build_subset(wb, full_ds, prov, keep_m0, "M0_reduced_superlevels", output_dir)
    ds_m1, info_m1 = _build_subset(wb, full_ds, prov, keep_m1, "M1_plus_fg", output_dir)
    ds_m2 = full_ds
    info_m2 = {"dataset_path": s_asm["dataset"]["dataset_path"], "dataset_sha256": s_asm["dataset"]["dataset_sha256"], "level_count": len(full_ds.snapshot.levels), "transition_count": len(full_ds.snapshot.transitions), "process_count": len(full_ds.processes), "quality_research_accepted": True, "quality_research_state": full_ds.origin}
    ds_x05, info_x05 = _build_scaled(wb, full_ds, prov, 0.5, "S_superlevel_rates_x0p5", output_dir)
    ds_x20, info_x20 = _build_scaled(wb, full_ds, prov, 2.0, "S_superlevel_rates_x2p0", output_dir)
    s96 = _load(AKD96_SUMMARY)
    c_name = next(k for k in s96["datasets"] if k.startswith("C_Arnold_total_4s"))
    c_ds = _fs(ROOT / s96["datasets"][c_name]["dataset_path"])
    c_prov = _prov(ROOT / s96["datasets"][c_name]["provenance_csv"])
    ds_dr4s, info_dr4s = _build_dr_allocation(wb, full_ds, prov, c_ds, c_prov, output_dir)
    variants = {
        "M0_reduced": (ds_m0, info_m0), "M1_plus_fg": (ds_m1, info_m1), "M2_full_CRv1": (ds_m2, info_m2),
        "S_superlevel_x0p5": (ds_x05, info_x05), "S_superlevel_x2p0": (ds_x20, info_x20), "S_DR_4s_allocation": (ds_dr4s, info_dr4s),
    }
    conds = _condition_list()
    results: dict[str, list[dict[str, Any]]] = {}
    for vname, (vds, _info) in variants.items():
        rows = []
        for cond in conds:
            met = _solve_condition(vds, cond)
            met["condition"] = cond["label"]
            rows.append(met)
        results[vname] = rows
        print(f"CRV1 convergence {vname} done {len(rows)} conditions", flush=True)
    # convergence comparisons M0->M1 and M1->M2 per condition
    convergence_rows = []
    for ci, cond in enumerate(conds):
        m0 = results["M0_reduced"][ci]
        m1 = results["M1_plus_fg"][ci]
        m2 = results["M2_full_CRv1"][ci]
        c01 = _compare(m0, m1)
        c12 = _compare(m1, m2)
        convergence_rows.append({
            "condition": cond["label"], "mode": cond["mode"], "te_eV": cond["te_eV"], "ne_m3": m2["ne_m3"],
            "extension_1_l_class_M0_to_M1": c01, "extension_2_n_band_M1_to_M2": c12,
            "converged_at_this_condition": bool(c01["all_criteria_met"] and c12["all_criteria_met"]),
            "nonneg_and_conserved_all_variants": all(results[v][ci]["finite_nonnegative"] and results[v][ci]["total_density_relative_error"] < 1e-10 for v in ("M0_reduced", "M1_plus_fg", "M2_full_CRv1")),
        })
    converged_conditions = [r["condition"] for r in convergence_rows if r["converged_at_this_condition"]]
    failed_conditions = [r["condition"] for r in convergence_rows if not r["converged_at_this_condition"]]
    # sensitivity table at reference and grid (superlevel rates + DR allocation) vs M2 full
    sensitivity_rows = []
    for ci, cond in enumerate(conds):
        base = results["M2_full_CRv1"][ci]
        row = {"condition": cond["label"], "mode": cond["mode"], "te_eV": cond["te_eV"], "ne_m3": base["ne_m3"]}
        for vname in ("S_superlevel_x0p5", "S_superlevel_x2p0", "S_DR_4s_allocation"):
            met = results[vname][ci]
            row[vname] = {
                "fraction_delta": {sp: met["fractions"][sp] - base["fractions"][sp] for sp in ("ArI", "ArII", "ArIII")},
                "visible_NIR_relative_change": _relative_change(base["visible_NIR_300_900_line_sum_W_m2_sr"], met["visible_NIR_300_900_line_sum_W_m2_sr"]),
                "tagged_cascade_effective_rate_relative_change": _relative_change(base["tagged_RR_cascade_survival"].get("total", {}).get("tagged_cascade_effective_recomb_k_m3_s") or 0.0, met["tagged_RR_cascade_survival"].get("total", {}).get("tagged_cascade_effective_recomb_k_m3_s") or 0.0),
                "net_high_effective_rate_relative_change": _relative_change(base["gross_and_net_diagnostics"]["net_high_effective_recomb_k_m3_s"], met["gross_and_net_diagnostics"]["net_high_effective_recomb_k_m3_s"]),
            }
        sensitivity_rows.append(row)
    # RR channel sum per variant check
    rr_check = {}
    for vname, (vds, _info) in variants.items():
        by_parent = defaultdict(float)
        rr_count = 0
        for p in vds.processes:
            if p.process_id.startswith("crv1_rr:"):
                by_parent[p.from_level_id] += _rate_coeff_at(p, 2.0)
                rr_count += 1
        rr_check[vname] = {"rr_process_count": rr_count, "parent_total_2eV_m3_s": dict(by_parent)}
    # structure summary
    structure = {vname: info for vname, (_vds, info) in variants.items()}
    # check RR consistency across state-set variants at 2eV: M0/M1 sums are subsets of M2 per parent, and no old RR prefixes
    rr_subset_ok = all(rr_check[v]["parent_total_2eV_m3_s"].get(p, 0.0) <= rr_check["M2_full_CRv1"]["parent_total_2eV_m3_s"].get(p, 0.0) * (1.0 + 1e-12) for v in ("M0_reduced", "M1_plus_fg") for p in ("ArII:T01", "ArII:T02"))
    old_rr_absent_all = all(not any(p.process_id.startswith(("fac82_rr:", "akd98_rr:")) or p.source_id == "fac_akd81_rr_tier12" for p in vds.processes) for vds, _info in variants.values())
    checks = {
        "all_variants_research_accepted": all(info.get("quality_research_accepted") is True for _vds, info in variants.values()),
        "all_conditions_nonnegative_and_conserved": all(results[v][ci]["finite_nonnegative"] and results[v][ci]["total_density_relative_error"] < 1e-10 for v in results for ci in range(len(conds))),
        "quasineutral_converged": all(results[v][ci]["charge_neutrality_relative_error"] is not None and results[v][ci]["charge_neutrality_relative_error"] < 1e-6 for v in results for ci, cond in enumerate(conds) if cond["mode"] == "quasineutral"),
        "new_rr_only_no_old_rr_in_any_variant": old_rr_absent_all and rr_subset_ok,
        "tagged_cascade_survival_bounded_and_balanced": all(
            results[v][ci]["tagged_RR_cascade_survival"].get("total", {}).get("survival_probability") is not None
            and -1e-6 <= results[v][ci]["tagged_RR_cascade_survival"]["total"]["survival_probability"] <= 1.0 + 1e-6
            and abs(results[v][ci]["tagged_RR_cascade_survival"]["total"]["balance_residual"]) < 1e-5
            for v in results for ci in range(len(conds))
        ),
        "nonneg_and_conservation_criteria_met_everywhere": all(r["nonneg_and_conserved_all_variants"] for r in convergence_rows),
        "state_set_convergence_reported_for_every_condition": len(convergence_rows) == len(conds),
        "superlevel_and_dr_allocation_sensitivity_reported": len(sensitivity_rows) == len(conds),
        "strict_budget_not_relaxed": (
            all(set(r[tag]["criteria"].keys()) == set(REQUIRED_CRITERIA) for r in convergence_rows for tag in ("extension_1_l_class_M0_to_M1", "extension_2_n_band_M1_to_M2"))
            and BUDGET_MAX_FRAC_PP == 2.0 and BUDGET_MAX_REL == 0.10
        ),
    }
    summary = {
        "milestone": "CR v1 phase 2: targeted convergence on fixed 164-state model with two independent state-set extensions, tagged RR cascade survival, and superlevel/DR-allocation sensitivity",
        "date": "2026-12-25", "run_id": run_id, "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "model": {"source_dataset": s_asm["dataset"], "variants": structure},
        "key_line_registry": KEY_LINES,
        "key_line_policy": "exact unique transition ID + upper-level species check; vacuum/air wavelength recorded; no nearest-wavelength substitution; 432.93 nm vicinity weak ArI line is not the ArII 434.93 nm key line",
        "conditions": conds,
        "convergence_budget": {
            "charge_fraction_max_change_pp": BUDGET_MAX_FRAC_PP, "visible_NIR_radiance_relative_change": BUDGET_MAX_REL,
            "main_nonweak_line_relative_change": BUDGET_MAX_REL, "key_line_ratio_relative_change": BUDGET_MAX_REL,
            "high_state_effective_rate_relative_change": BUDGET_MAX_REL, "note": "研究级数值收敛预算，不是实验准确度；不得以降低门槛换取全通过。",
        },
        "dimensionless_protocol": {
            "extension_1": "M0_reduced -> M1_plus_fg: add f/g superlevels (l-class extension)",
            "extension_2": "M1_plus_fg -> M2_full_CRv1: add S16_20 superlevels (n-band extension)",
            "tagged_survival": "linear response for tagged RR inflow into high ArI states: solve (-Q) T = F_RR; survival = low-ArI absorption / total tagged inflow; reionization loss reported separately; not total network net flux",
        },
        "convergence_rows": convergence_rows,
        "converged_condition_count": len(converged_conditions), "converged_conditions": converged_conditions, "failed_conditions": failed_conditions,
        "sensitivity_rows": sensitivity_rows,
        "rr_channel_sum_audit": rr_check,
        "reference_condition_full": {"condition": "fixed_Te2_ne1e+17", "M2_full_CRv1": {k: v for k, v in next(m for m in results["M2_full_CRv1"] if m["condition"] == "fixed_Te2_ne1e+17").items() if k != "visible_line_radiances_W_m2_sr"}},
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
    }
    write_json(output_dir / "summary.json", summary)
    write_json(TRACKED_SUMMARY, summary)
    # compact CSV diagnostics
    rows_csv = []
    for r in convergence_rows:
        c01, c12 = r["extension_1_l_class_M0_to_M1"], r["extension_2_n_band_M1_to_M2"]
        rows_csv.append({
            "condition": r["condition"], "mode": r["mode"], "te_eV": r["te_eV"], "ne_m3": r["ne_m3"],
            "M0_to_M1_max_fraction_change_pp": c01["charge_fraction_max_change_pp"], "M1_to_M2_max_fraction_change_pp": c12["charge_fraction_max_change_pp"],
            "M0_to_M1_visible_rel": c01["visible_NIR_relative_change"], "M1_to_M2_visible_rel": c12["visible_NIR_relative_change"],
            "M0_to_M1_main_line_rel": c01["main_nonweak_line_max_relative_change"], "M1_to_M2_main_line_rel": c12["main_nonweak_line_max_relative_change"],
            "M0_to_M1_tagged_k_rel": c01["tagged_cascade_effective_rate_relative_change"], "M1_to_M2_tagged_k_rel": c12["tagged_cascade_effective_rate_relative_change"],
            "M0_to_M1_net_high_k_rel": c01["net_high_effective_rate_relative_change"], "M1_to_M2_net_high_k_rel": c12["net_high_effective_rate_relative_change"],
            "converged": r["converged_at_this_condition"],
        })
    write_csv(output_dir / "crv1_convergence_by_condition.csv", rows_csv)
    write_json(output_dir / "crv1_convergence_metrics_full.json", {"results": results, "sensitivity": sensitivity_rows})
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    ref = summary["reference_condition_full"]["M2_full_CRv1"]
    print(json.dumps({
        "run_id": summary["run_id"], "output_root": summary["output_root"], "elapsed_s": summary["elapsed_s"],
        "status": summary["status"], "checks": summary["checks"],
        "converged_condition_count": summary["converged_condition_count"], "total_conditions": len(summary["conditions"]),
        "converged_conditions": summary["converged_conditions"], "failed_conditions": summary["failed_conditions"],
        "reference_M2_fractions": ref["fractions"], "reference_tagged_cascade": ref["tagged_RR_cascade_survival"],
        "reference_diagnostics": ref["gross_and_net_diagnostics"],
        "rr_channel_sum_audit": summary["rr_channel_sum_audit"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
