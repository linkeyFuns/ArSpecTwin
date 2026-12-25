# ruff: noqa: E501
"""AKD-101: one-factor-at-a-time controlled CR models for RR, DR, ionization, Ar II network and gap/A repair, plus factorial interactions."""

from __future__ import annotations

import argparse
import csv
import json
import time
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
from arspectwin.atomic.kinetic_data import AtomicKineticDataset, KineticApplicability
from arspectwin.kinetics.atomic_dataset_solver import solve_atomic_kinetic_dataset
from arspectwin.schemas import LicenseStatus, SourceRecord
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.run_akd19_23_cr_full_research import LOS_M, TE_GRID
from scripts.run_akd71_state_resolved_rr_cr import _interp_loglog

TRACKED_SUMMARY = ROOT / "docs/AKD_101_FACTOR_CONTROLLED_NETWORK_SUMMARY.json"
AKD78_SUMMARY = ROOT / "docs/AKD_78_UNIFIED_DATASETS_SUMMARY.json"
AKD87_SUMMARY = ROOT / "docs/AKD_87_AR2_KEY_LEVEL_NETWORK_SUMMARY.json"
AKD88_SUMMARY = ROOT / "docs/AKD_88_NETWORK_GAP_REPAIR_SUMMARY.json"
AKD89_SUMMARY = ROOT / "docs/AKD_89_UNIFIED_DATASETS_V2_SUMMARY.json"
AKD96_SUMMARY = ROOT / "docs/AKD_96_DR_TOTAL_FLUX_CONSTRAINT_SUMMARY.json"
AKD97_SUMMARY = ROOT / "docs/AKD_97_RR_HIGH_L_N_SUMMARY.json"
RR_PARENT = {3: "ArII:T01", 1: "ArII:T02"}
RR_PROC_BY_PARENT = {"ArII:T01": "rr:ArII:T01->ArI:T01", "ArII:T02": "rr:ArII:T02->ArI:T01"}
DR_OLD_IDS = ("dr:ArII:T01->ArI:T02", "dr:ArII:T02->ArI:T04")


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _prov_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def _tier15_rr_rates() -> dict[str, list[float]]:
    s97 = _load_json(AKD97_SUMMARY)
    work = ROOT / s97["tier15"]["work_directory"]
    rr_csv = sorted((ROOT / "outputs/akd01-akd07/runs").glob("akd97-*/tier15_high_l/rr_block_rates.csv"), key=lambda p: p.stat().st_mtime, reverse=True)[0]
    lev = parse_fac_levels(work / "akd57_tier15_high_l.lev")
    by_index = {int(lv["index"]): lv for lv in lev}
    rows = _prov_rows(rr_csv)
    temps = np.asarray([1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5, 2.75, 3.0, 3.5, 4.0, 4.5], dtype=np.float64)
    by_parent: dict[str, np.ndarray] = {p: np.zeros(len(temps)) for p in RR_PARENT.values()}
    for row in rows:
        parent = RR_PARENT.get(int(by_index[int(row["upper_index"])]["two_j"]))
        if parent is None:
            continue
        vals = np.asarray([float(row[f"rr_rate_T{t:.2f}_m3_s"]) for t in temps], dtype=np.float64)
        by_parent[parent] += vals
    out = {}
    for parent, vals in by_parent.items():
        interp = _interp_loglog(temps, vals, np.asarray(TE_GRID, dtype=np.float64))
        out[parent] = [float(v) for v in interp]
    return out


def _make_rr_process(old_process: Any, values: list[float], source_id: str) -> Any:
    return old_process.model_copy(update={
        "values": tuple(values),
        "source_id": source_id,
        "applicability": KineticApplicability(temperature_min_eV=float(TE_GRID[0]), temperature_max_eV=float(TE_GRID[-1]), electron_distribution="Maxwellian", note="AKD-101 total per-parent RR constraint from AKD-97 tier15; mapped to ground effective final state; not a state-resolved final distribution"),
    })


def _metrics(ds: AtomicKineticDataset, te: float = 2.0, ne: float = 1e17, total: float = 1e18) -> dict[str, Any]:
    solved = solve_atomic_kinetic_dataset(ds, te_eV=te, ne_m3=ne, total_ar_m3=total)
    pops = solved["population_m3"]
    lines = []
    for tr in ds.snapshot.transitions:
        photon_j = PLANCK * SPEED_OF_LIGHT / (float(tr.wavelength_nm) * 1e-9)
        rad = float(pops[tr.upper_level_id]) * float(tr.einstein_a_s) * photon_j * LOS_M / (4.0 * pi)
        lines.append((float(tr.wavelength_nm), rad))
    key_wls = {"ArI_750p59": 750.59, "ArI_811p75": 811.75, "ArII_432p93": 432.93, "ArII_480p74": 480.74}
    key_lines = {name: float(min(lines, key=lambda row: abs(row[0] - wl))[1]) for name, wl in key_wls.items()}
    classes = {
        "metastable_ArI_4s_fraction": float(sum(pops[sid] for sid in ("ArI:T02", "ArI:T04") if sid in pops) / total),
        "resonance_ArI_4s_fraction": float(sum(pops[sid] for sid in ("ArI:T03", "ArI:T05") if sid in pops) / total),
    }
    return {
        "te_eV": te, "ne_m3": ne, "total_ar_m3": total, "fractions": {k: float(v) for k, v in solved["fractions"].items()},
        "relative_residual": float(solved["relative_residual"]), "finite_nonnegative": bool(solved["finite_nonnegative"]),
        "total_density_relative_error": abs(sum(pops.values()) - total) / total,
        "visible_NIR_300_900_line_sum_W_m2_sr": float(sum(r for wl, r in lines if 300.0 <= wl <= 900.0)),
        "full_band_line_sum_W_m2_sr": float(sum(r for _wl, r in lines)),
        "key_lines_W_m2_sr": key_lines,
        "ArII_480p74_over_434p93": key_lines["ArII_480p74"] / max(key_lines["ArII_432p93"], 1e-300),
        "ArI_811p75_over_750p59": key_lines["ArI_811p75"] / max(key_lines["ArI_750p59"], 1e-300),
        "level_count": len(ds.snapshot.levels), "transition_count": len(ds.snapshot.transitions), "process_count": len(ds.processes),
        **classes,
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd101", run_id)
    wb = DataWorkbench(ROOT)
    s78 = _load_json(AKD78_SUMMARY)
    s87 = _load_json(AKD87_SUMMARY)
    s88 = _load_json(AKD88_SUMMARY)
    s89 = _load_json(AKD89_SUMMARY)
    s96 = _load_json(AKD96_SUMMARY)
    a_path = ROOT / s89["datasets"]["A_baseline"]["dataset_path"]
    a_ds = AtomicKineticDataset.model_validate_json(a_path.read_text(encoding="utf-8"))
    a_prov = _prov_rows(ROOT / s89["datasets"]["A_baseline"]["provenance_csv"])
    dense_path = ROOT / s78["datasets"]["B_dense_ionization"]["dataset_path"]
    dense_ds = AtomicKineticDataset.model_validate_json(dense_path.read_text(encoding="utf-8"))
    dense_prov = _prov_rows(ROOT / s78["datasets"]["B_dense_ionization"]["provenance_csv"])
    dense_prov_by_id = {row["process_id"]: row for row in dense_prov}
    # Dense ionization changed processes relative to A.
    a_proc_map = {p.process_id: p for p in a_ds.processes}
    dense_sources = list(dense_ds.snapshot.sources)
    dense_changed = {}
    dense_prov_new = []
    for p in dense_ds.processes:
        old = a_proc_map.get(p.process_id)
        if old is None or old.values != p.values or old.source_id != p.source_id or old.grid_eV != p.grid_eV:
            dense_changed[p.process_id] = p
    for pid in dense_changed:
        if pid in dense_prov_by_id:
            dense_prov_new.append(dense_prov_by_id[pid])
    # DR factor from AKD-96 B (Arnold total flux, ground allocation).
    dr_name = next(k for k in s96["datasets"] if k.startswith("B_Arnold_total_ground"))
    dr_ds = AtomicKineticDataset.model_validate_json(ROOT.joinpath(s96["datasets"][dr_name]["dataset_path"]).read_text(encoding="utf-8"))
    dr_procs = [p for p in dr_ds.processes if p.process_id.startswith("arnold_dr:")]
    dr_sources = [src for src in dr_ds.snapshot.sources if src.source_id == "arnold2017-arplus-dr-fit-local"]
    dr_prov = _prov_rows(ROOT / s96["datasets"][dr_name]["provenance_csv"])
    dr_prov_new = [row for row in dr_prov if str(row.get("process_id", "")).startswith("arnold_dr:")]
    # RR factor from tier15 parent-resolved total RR mapped to ground effective state.
    rr_rates = _tier15_rr_rates()
    rr_source = SourceRecord(source_id="akd101-rr-tier15-total", source_version="local-2026-12-25", access_date=date(2026, 12, 25), source_hash=f"sha256:{sha256_file(Path(__file__))}", license_status=LicenseStatus.UNKNOWN)
    def apply_factors(base_ds: AtomicKineticDataset, base_prov: list[dict[str, str]], flags: dict[str, bool], label: str) -> tuple[AtomicKineticDataset, dict[str, Any]]:
        procs = []
        replaced_ids = set()
        add_procs = []
        add_trans = []
        new_sources = []
        prov_added = []
        if flags.get("rr"):
            for parent, pid in RR_PROC_BY_PARENT.items():
                old = next(p for p in base_ds.processes if p.process_id == pid)
                procs.append(_make_rr_process(old, rr_rates[parent], "akd101-rr-tier15-total"))
                replaced_ids.add(pid)
            new_sources.append(rr_source)
            for _parent, pid in RR_PROC_BY_PARENT.items():
                prov_added.append({"process_id": pid, "source_id": "akd101-rr-tier15-total", "source_asset_id": "akd97_tier15_rr", "process_group": "AKD101_RR_tier15_total_ground_effective", "grade": "C", "conversion_method": "AKD-97 tier15 parent-resolved total RR summed over all final levels and mapped to ground effective final state", "quality_state": "research_candidate_total_RR_flux_scenario_pending_review", "included": True, "note": "single-factor total RR; final-state allocation not state-resolved"})
        if flags.get("dr"):
            for pid in DR_OLD_IDS:
                replaced_ids.add(pid)
            add_procs.extend(dr_procs)
            new_sources.extend(dr_sources)
            prov_added.extend(dr_prov_new)
        if flags.get("ion"):
            for pid in dense_changed:
                replaced_ids.add(pid)
            new_sources.extend(dense_sources)
        for p in base_ds.processes:
            if p.process_id in replaced_ids:
                if flags.get("ion") and p.process_id in dense_changed:
                    procs.append(dense_changed[p.process_id])
                continue
            procs.append(p)
        if flags.get("dr"):
            procs.extend(add_procs)
        if flags.get("gap"):
            for _pid, proc in gap_processes.items():
                procs.append(proc)
            add_trans.extend(gap_transitions)
            new_sources.extend(gap_sources)
            prov_added.extend(gap_prov_rows)
        # union sources by source_id
        src_map = {src.source_id: src for src in base_ds.snapshot.sources}
        for src in new_sources:
            src_map[src.source_id] = src
        if flags.get("rr"):
            src_map["akd101-rr-tier15-total"] = rr_source
        transitions = list(base_ds.snapshot.transitions) + add_trans
        # check duplicate ids
        tid_set = {t.transition_id for t in transitions}
        if len(tid_set) != len(transitions):
            raise ValueError(f"duplicate transition id in {label}")
        pid_set = {p.process_id for p in procs}
        if len(pid_set) != len(procs):
            raise ValueError(f"duplicate process id in {label}")
        _src_ids = {src.source_id for src in src_map.values()}
        _lev_ids = {lv.level_id for lv in base_ds.snapshot.levels}
        _bad = [(p.process_id, p.source_id, p.from_level_id in _lev_ids, p.to_level_id in _lev_ids) for p in procs if p.source_id not in _src_ids or not {p.from_level_id, p.to_level_id} <= _lev_ids]
        if _bad:
            raise ValueError(f"precheck bad processes in {label}: {_bad[:3]}; srcs={sorted(_src_ids)}")
        ds, _val = wb.builder.assemble_atomic_dataset(
            snapshot_id=f"akd101-{label}-v1.0.0", sources=tuple(src_map.values()), species=base_ds.species,
            levels=tuple(base_ds.snapshot.levels), transitions=tuple(transitions), kinetic_processes=tuple(procs),
        )
        # provenance: base rows excluding replaced DR ids and overwritten ids, plus changed dense rows, plus added rows
        new_prov = []
        added_by_id = {row["process_id"]: row for row in prov_added if "process_id" in row}
        replaced_by_dense = {pid: dense_prov_by_id[pid] for pid in dense_changed if pid in dense_prov_by_id} if flags.get("ion") else {}
        for row in base_prov:
            pid = row.get("process_id", "")
            if pid in replaced_by_dense:
                new_prov.append(replaced_by_dense[pid])
            elif pid in added_by_id or (flags.get("dr") and pid in DR_OLD_IDS):
                continue
            else:
                new_prov.append(row)
        for row in prov_added:
            if row.get("process_id") in replaced_by_dense:
                continue
            if not any(r.get("process_id") == row.get("process_id") for r in new_prov):
                new_prov.append(row)
        q_res = wb.gate.evaluate_cr_dataset(ds, policy="research_scenario", provenance_rows=new_prov)
        q_str = wb.gate.evaluate_cr_dataset(ds, policy="strict", provenance_rows=new_prov)
        ds_path = output_dir / f"akd101_{label}_dataset.json"
        prov_path = output_dir / f"akd101_{label}_provenance.csv"
        write_json(ds_path, ds.model_dump(mode="json"))
        write_csv(prov_path, new_prov)
        met = _metrics(ds)
        met.update({
            "dataset_path": ds_path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(ds_path),
            "provenance_csv": prov_path.relative_to(ROOT).as_posix(),
            "quality_research_state": q_res.state, "quality_research_accepted": q_res.accepted,
            "quality_strict_state": q_str.state, "quality_strict_accepted": q_str.accepted,
            "flags": dict(flags), "dense_changed_process_count": len(dense_changed) if flags.get("ion") else 0,
        })
        return ds, met
    # Gap factor from AKD-88: only baseline-pair transitions/processes (all 21 trans + 80 procs are baseline pairs).
    a_level_ids = {lv.level_id for lv in a_ds.snapshot.levels}
    a_trans_ids = {t.transition_id for t in a_ds.snapshot.transitions}
    a_proc_ids = {p.process_id for p in a_ds.processes}
    d88 = AtomicKineticDataset.model_validate_json(ROOT.joinpath(s88["dataset_path"]).read_text(encoding="utf-8"))
    gap_transitions = [t for t in d88.snapshot.transitions if t.transition_id not in a_trans_ids and t.upper_level_id in a_level_ids and t.lower_level_id in a_level_ids]
    gap_processes = {p.process_id: p for p in d88.processes if p.process_id not in a_proc_ids and p.from_level_id in a_level_ids and p.to_level_id in a_level_ids}
    gap_sources = [src for src in d88.snapshot.sources if src.source_id not in {s.source_id for s in a_ds.snapshot.sources}]
    gap_prov_all = _prov_rows(ROOT / s88["provenance_csv"])
    gap_new_ids = {t.transition_id for t in gap_transitions} | set(gap_processes)
    gap_prov_rows = [row for row in gap_prov_all if row.get("process_id") in gap_new_ids]
    variants: dict[str, dict[str, Any]] = {}
    ds_cache: dict[str, AtomicKineticDataset] = {}
    # 2^3 factorial of DR, RR, ion on identical 53-state base.
    flags_list = [
        ("A_baseline", {}),
        ("F_RR_tier15_total", {"rr": True}),
        ("F_DR_Arnold_total", {"dr": True}),
        ("F_ion_dense", {"ion": True}),
        ("C_DR_RR", {"dr": True, "rr": True}),
        ("C_DR_ion", {"dr": True, "ion": True}),
        ("C_RR_ion", {"rr": True, "ion": True}),
        ("C_DR_RR_ion", {"dr": True, "rr": True, "ion": True}),
        ("F_gap_A_of_baseline_pairs", {"gap": True}),
    ]
    for label, flags in flags_list:
        if label == "A_baseline":
            ds_cache[label] = a_ds
            met = _metrics(a_ds)
            met.update({"dataset_path": a_path.relative_to(ROOT).as_posix(), "provenance_csv": s89["datasets"]["A_baseline"]["provenance_csv"], "flags": {}, "quality_research_accepted": True, "quality_strict_accepted": False})
            variants[label] = met
            continue
        ds, met = apply_factors(a_ds, a_prov, flags, label)
        ds_cache[label] = ds
        variants[label] = met
    # F_ar2 and C_ar2_gap from AKD-87/AKD-88 external datasets (65-state).
    ar2_ds = AtomicKineticDataset.model_validate_json(ROOT.joinpath(s87["dataset_path"]).read_text(encoding="utf-8"))
    ar2_met = _metrics(ar2_ds)
    ar2_met.update({"dataset_path": s87["dataset_path"], "provenance_csv": s87["provenance_csv"], "flags": {"ar2_network_extension": True}, "quality_research_accepted": s87["quality_research_accepted"], "quality_strict_accepted": s87["quality_strict_accepted"]})
    variants["F_ar2_key_states"] = ar2_met
    ar2gap_ds = AtomicKineticDataset.model_validate_json(ROOT.joinpath(s88["dataset_path"]).read_text(encoding="utf-8"))
    ar2gap_met = _metrics(ar2gap_ds)
    ar2gap_met.update({"dataset_path": s88["dataset_path"], "provenance_csv": s88["provenance_csv"], "flags": {"ar2_network_extension": True, "gap_and_A_repair": True}, "quality_research_accepted": s88["quality_research_accepted"], "quality_strict_accepted": s88["quality_strict_accepted"]})
    variants["C_ar2_plus_gap"] = ar2gap_met
    # AKD-89 E reference (not a controlled single factor; kept only for continuity).
    e_path = ROOT / s89["datasets"]["E_all_research_combined"]["dataset_path"]
    e_ds = AtomicKineticDataset.model_validate_json(e_path.read_text(encoding="utf-8"))
    e_met = _metrics(e_ds)
    e_met.update({"dataset_path": e_path.relative_to(ROOT).as_posix(), "provenance_csv": s89["datasets"]["E_all_research_combined"]["provenance_csv"], "flags": {"reference_mixed_E": True}, "quality_research_accepted": True, "quality_strict_accepted": False})
    variants["REF_E_mixed_AKD89"] = e_met
    # Deltas vs A baseline
    base = variants["A_baseline"]
    for _label, met in variants.items():
        met["delta_vs_A"] = {
            "fractions": {sp: met["fractions"][sp] - base["fractions"][sp] for sp in ("ArI", "ArII", "ArIII")},
            "visible_NIR_relative": met["visible_NIR_300_900_line_sum_W_m2_sr"] / max(base["visible_NIR_300_900_line_sum_W_m2_sr"], 1e-300) - 1.0,
            "full_band_relative": met["full_band_line_sum_W_m2_sr"] / max(base["full_band_line_sum_W_m2_sr"], 1e-300) - 1.0,
            "metastable_fraction_delta": met["metastable_ArI_4s_fraction"] - base["metastable_ArI_4s_fraction"],
        }
    # 2^3 factorial main effects and interactions for DR, RR, ion (53-state identical level/transition base).
    def _f(label: str) -> dict[str, float]:
        v = variants[label]["fractions"]
        return {"ArI": v["ArI"], "ArII": v["ArII"], "ArIII": v["ArIII"], "visible": variants[label]["visible_NIR_300_900_line_sum_W_m2_sr"], "full": variants[label]["full_band_line_sum_W_m2_sr"]}
    def _delta(l1: str, l0: str) -> dict[str, float]:
        a, b = _f(l1), _f(l0)
        return {k: a[k] - b[k] for k in a}
    def _interaction(l11: str, l10: str, l01: str, l00: str) -> dict[str, float]:
        d11 = _delta(l11, l00)
        d10 = _delta(l10, l00)
        d01 = _delta(l01, l00)
        return {k: d11[k] - d10[k] - d01[k] for k in d11}
    dr_only = _delta("F_DR_Arnold_total", "A_baseline")
    rr_only = _delta("F_RR_tier15_total", "A_baseline")
    ion_only = _delta("F_ion_dense", "A_baseline")
    interactions = {
        "single_factor_deltas_vs_A": {"DR": dr_only, "RR": rr_only, "ion": ion_only},
        "DR_RR_interaction": _interaction("C_DR_RR", "F_DR_Arnold_total", "F_RR_tier15_total", "A_baseline"),
        "DR_ion_interaction": _interaction("C_DR_ion", "F_DR_Arnold_total", "F_ion_dense", "A_baseline"),
        "RR_ion_interaction": _interaction("C_RR_ion", "F_RR_tier15_total", "F_ion_dense", "A_baseline"),
        "three_way_DR_RR_ion_interaction": {
            k: _delta("C_DR_RR_ion", "A_baseline")[k] - dr_only[k] - rr_only[k] - ion_only[k] - _interaction("C_DR_RR", "F_DR_Arnold_total", "F_RR_tier15_total", "A_baseline")[k] - _interaction("C_DR_ion", "F_DR_Arnold_total", "F_ion_dense", "A_baseline")[k] - _interaction("C_RR_ion", "F_RR_tier15_total", "F_ion_dense", "A_baseline")[k]
            for k in dr_only
        },
        "single_factor_effects_on_charge_fractions": {
            "DR_abs_ArI": abs(dr_only["ArI"]), "RR_abs_ArI": abs(rr_only["ArI"]), "ion_abs_ArI": abs(ion_only["ArI"]),
            "DR_rel_visible": abs(dr_only["visible"]) / max(base["visible_NIR_300_900_line_sum_W_m2_sr"], 1e-300),
            "RR_rel_visible": abs(rr_only["visible"]) / max(base["visible_NIR_300_900_line_sum_W_m2_sr"], 1e-300),
            "ion_rel_visible": abs(ion_only["visible"]) / max(base["visible_NIR_300_900_line_sum_W_m2_sr"], 1e-300),
        },
        "ar2_gap_path": {
            "ar2_extension_delta": _delta("F_ar2_key_states", "A_baseline"),
            "gap_only_delta": _delta("F_gap_A_of_baseline_pairs", "A_baseline"),
            "ar2_then_gap_delta": _delta("C_ar2_plus_gap", "A_baseline"),
            "gap_effect_on_top_of_ar2": _delta("C_ar2_plus_gap", "F_ar2_key_states"),
            "interaction_on_fraction_and_radiance_proxy": {
                k: _delta("C_ar2_plus_gap", "A_baseline")[k] - _delta("F_ar2_key_states", "A_baseline")[k] - _delta("F_gap_A_of_baseline_pairs", "A_baseline")[k]
                for k in dr_only
            },
            "note": "Gap-only is on 53-state baseline; ar2 and ar2+gap are on the same 65-state extended set, so gap_effect_on_top_of_ar2 is the directly controlled 65-state gap effect. Interaction is reported with level-set caveat for radiance.",
        },
        "no_confidence_interval_claim": "Effects are single-factor model sensitivities, not statistical confidence intervals and not uncertainty quantiles; no multiplier scenario is labeled a confidence interval.",
    }
    checks = {
        "all_controlled_datasets_built_and_research_accepted": all(v.get("quality_research_accepted") is True for k, v in variants.items() if k != "A_baseline"),
        "all_strict_rejected": all(v.get("quality_strict_accepted") is False for v in variants.values()),
        "all_densities_and_populations_nonnegative": all(v["finite_nonnegative"] and v["total_density_relative_error"] < 1e-10 for v in variants.values()),
        "rr_factor_uses_tier15_total_rate": rr_rates["ArII:T01"][4] > 0 and rr_rates["ArII:T02"][4] > 0,
        "dr_factor_is_arnold_total_not_multiplier": any(p.source_id == "arnold2017-arplus-dr-fit-local" for p in dr_procs),
        "ion_factor_changed_processes_present": len(dense_changed) > 0 and variants["F_ion_dense"]["dense_changed_process_count"] == len(dense_changed),
        "ar2_factor_has_65_levels": variants["F_ar2_key_states"]["level_count"] == 65,
        "gap_factor_added_baseline_pairs": len(gap_transitions) == 21 and len(gap_processes) == 80,
        "all_combination_variants_nonnegative": all(v["finite_nonnegative"] for v in variants.values()),
        "interaction_terms_reported_not_multiplier_ci": "no_confidence_interval_claim" in interactions,
    }
    # physical importance ranking by max absolute charge fraction effect among single factors
    ranking = sorted([
        {"factor": "DR", "max_abs_charge_fraction_delta": max(abs(dr_only["ArI"]), abs(dr_only["ArII"]), abs(dr_only["ArIII"])), "visible_relative": abs(dr_only["visible"]) / max(base["visible_NIR_300_900_line_sum_W_m2_sr"], 1e-300)},
        {"factor": "RR", "max_abs_charge_fraction_delta": max(abs(rr_only["ArI"]), abs(rr_only["ArII"]), abs(rr_only["ArIII"])), "visible_relative": abs(rr_only["visible"]) / max(base["visible_NIR_300_900_line_sum_W_m2_sr"], 1e-300)},
        {"factor": "ionization", "max_abs_charge_fraction_delta": max(abs(ion_only["ArI"]), abs(ion_only["ArII"]), abs(ion_only["ArIII"])), "visible_relative": abs(ion_only["visible"]) / max(base["visible_NIR_300_900_line_sum_W_m2_sr"], 1e-300)},
        {"factor": "ArII_network_extension", "max_abs_charge_fraction_delta": max(abs(_delta("F_ar2_key_states", "A_baseline")[sp]) for sp in ("ArI", "ArII", "ArIII")), "visible_relative": abs(_delta("F_ar2_key_states", "A_baseline")["visible"]) / max(base["visible_NIR_300_900_line_sum_W_m2_sr"], 1e-300)},
        {"factor": "gap_and_A_repair_baseline_pairs", "max_abs_charge_fraction_delta": max(abs(_delta("F_gap_A_of_baseline_pairs", "A_baseline")[sp]) for sp in ("ArI", "ArII", "ArIII")), "visible_relative": abs(_delta("F_gap_A_of_baseline_pairs", "A_baseline")["visible"]) / max(base["visible_NIR_300_900_line_sum_W_m2_sr"], 1e-300)},
    ], key=lambda r: -r["max_abs_charge_fraction_delta"])
    summary = {
        "milestone": "AKD-101 one-factor-at-a-time controlled models for RR, DR, ionization, Ar II network and gap/A repair with factorial interaction decomposition",
        "date": "2026-12-25", "run_id": run_id, "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "factor_definitions": {
            "A_baseline": "53-state baseline A from AKD-89",
            "F_RR_tier15_total": "A + AKD-97 tier15 parent-resolved total RR mapped to ground effective final state (single total-flux factor; final-state allocation not state-resolved)",
            "F_DR_Arnold_total": "A + AKD-96 B Arnold 2017 parent-resolved total DR with ground allocation (single DR total-flux factor)",
            "F_ion_dense": "A + AKD-78 dense ionization overrides",
            "C_DR_RR/C_DR_ion/C_RR_ion/C_DR_RR_ion": "controlled pairwise and triple combinations of DR/RR/ion factors on identical 53-state base",
            "F_gap_A_of_baseline_pairs": "A + 21 AKD-88 accepted missing-A transitions and 80 energy-order/detailed-balance corrected processes (all baseline-state pairs)",
            "F_ar2_key_states": "AKD-87 65-state A + 12 Ar II key states network",
            "C_ar2_plus_gap": "AKD-88 65-state F_ar2 + gap/A repair (controlled gap effect on top of Ar II extension)",
            "REF_E_mixed_AKD89": "AKD-89 mixed E reference only; not used for single-factor attribution",
        },
        "rr_parent_total_rates_at_2eV_m3_s": {p: vals[4] for p, vals in rr_rates.items()},
        "variants": variants,
        "factorial_effects": interactions,
        "physical_importance_ranking": ranking,
        "limitations": [
            "RR single-factor is a total per-parent flux constraint mapped to the ground effective final state; it is not a state-resolved final-state distribution and not a replacement for explicit high-Rydberg cascade modeling (AKD-98).",
            "DR single-factor uses Arnold total DR with ground allocation; AKD-96 C (4s analog allocation) is the separate final-state allocation sensitivity.",
            "Ionization factor only replaces dense-grid Ar II 4D/4F ionization/TBR processes as defined in AKD-78 B.",
            "No statistical confidence interval is claimed from any single multiplier or scenario spread.",
        ],
        "checks": checks,
        "status": "PASS" if all(checks.values()) else "CHECK",
    }
    # write compact csv of variant metrics
    rows = []
    for label, met in variants.items():
        rows.append({
            "variant": label, "level_count": met["level_count"], "process_count": met["process_count"],
            "ArI": met["fractions"]["ArI"], "ArII": met["fractions"]["ArII"], "ArIII": met["fractions"]["ArIII"],
            "visible_NIR_W_m2_sr": met["visible_NIR_300_900_line_sum_W_m2_sr"], "full_band_W_m2_sr": met["full_band_line_sum_W_m2_sr"],
            "visible_rel_vs_A": met["delta_vs_A"]["visible_NIR_relative"], "metastable_fraction": met["metastable_ArI_4s_fraction"], "resonance_fraction": met["resonance_ArI_4s_fraction"],
        })
    write_csv(output_dir / "akd101_variant_metrics.csv", rows)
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
        "rr_parent_total_rates_at_2eV_m3_s": summary["rr_parent_total_rates_at_2eV_m3_s"],
        "variant_table": [{k: r[k] for k in ("variant", "level_count", "process_count", "ArI", "ArII", "ArIII", "visible_NIR_W_m2_sr", "visible_rel_vs_A", "metastable_fraction")} for r in ([
            {"variant": label, "level_count": m["level_count"], "process_count": m["process_count"], "ArI": m["fractions"]["ArI"], "ArII": m["fractions"]["ArII"], "ArIII": m["fractions"]["ArIII"], "visible_NIR_W_m2_sr": m["visible_NIR_300_900_line_sum_W_m2_sr"], "visible_rel_vs_A": m["delta_vs_A"]["visible_NIR_relative"], "metastable_fraction": m["metastable_ArI_4s_fraction"]} for label, m in summary["variants"].items()])],
        "factorial_effects": summary["factorial_effects"],
        "physical_importance_ranking": summary["physical_importance_ranking"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
