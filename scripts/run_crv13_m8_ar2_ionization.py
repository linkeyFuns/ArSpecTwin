# ruff: noqa: E501
"""CR v1.3 M8-01 Ar II excited-state ionization closure from local dense-grid FAC CI data.

Closes 21 of the 35 M7 Ar II ionization gap states with dense-grid FAC state-resolved rates:
- 8 3p4 4s states and 13 3p4 4p states from the existing AKD-68 dense-grid 116 Ar II + 5 Ar III joint CI output.
The core-excited 3s3p6 (T03) dense FAC CI probe was evaluated but rejected (FAC level/threshold/final-channel
mismatch) and is not used. Mapping uses configuration + 2J + same-multiplet energy order; baseline Ar III 3P
branch fractions are preserved and all existing paired three-body recombination rates are rebuilt by detailed balance.
Remaining 14 gap states (T03 + 5 high 3d terms + 8 AKD87 5s/4d states) are explicitly retained as unresolved states.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import time
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels, parse_fac_rate_table
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.three_body_balance import three_body_from_ionization
from arspectwin.schemas import LicenseStatus, SourceRecord
from arspectwin.simulate.cr_metrics import solve_and_measure
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_model_entry,
    load_registry,
    state_roles_for_derived_dataset,
)
from scripts.akd_common import new_run_dir, write_json
from scripts.run_crv13_m4_regression import KEY_CONDS, TOTAL, _pair_row, _read_json, _snapshot
from scripts.run_crv13_m6_unified_assembly import _two_j

TRACKED = ROOT / "docs/CRV13_M8_AR2_IONIZATION_SUMMARY.json"
M7_ASSEMBLY = ROOT / "docs/CRV13_M7_UNIFIED_ASSEMBLY_SUMMARY.json"
DENSE_LEV = ROOT / "outputs/akd01-akd07/runs/akd68-690a4a7eafd6/ar2_4d4f/dense.lev"
DENSE_CIR = ROOT / "outputs/akd01-akd07/runs/akd68-690a4a7eafd6/ar2_4d4f/dense.cir"
T03_LEV = ROOT / "outputs/crv13_m8_fac/ar2_t03/t03.lev"
T03_CIR = ROOT / "outputs/crv13_m8_fac/ar2_t03/t03.cir"
T03_SCRIPT = ROOT / "scripts/fac_inputs/crv13_m8_ar2_t03_ci.py"
NEW_SOURCE_ID = "crv13-m8-fac-ar2-ionization"
SOURCE_T = (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5)
TE_GRID = tuple(round(1.0 + 0.25 * i, 2) for i in range(15))
PRINTED_RATE_TO_SI = 1.0e-16
HARTREE_EV = 27.211386245988
H_PLANCK = 6.62607015e-34
M_ELECTRON = 9.1093837015e-31
E_CHARGE = 1.602176634e-19


def _interp_series(temps: np.ndarray, values: np.ndarray, target: np.ndarray) -> np.ndarray:
    t = np.asarray(temps, dtype=np.float64)
    v = np.maximum(np.asarray(values, dtype=np.float64), 0.0)
    out = np.zeros(len(target), dtype=np.float64)
    mask = v > 0
    if not np.any(mask):
        return out
    out = np.exp(np.interp(np.log(target), np.log(t[mask]), np.log(v[mask])))
    return np.maximum(out, 0.0)


def _parse_cir_totals(cir: Path, lev: Path, lower_config_predicate: Any, upper_config: str | None) -> tuple[dict[int, dict[float, float]], dict[int, list[float]], dict[int, dict[str, Any]], int]:
    levels = parse_fac_levels(lev)
    level_by_idx = {int(x["index"]): x for x in levels}
    ion_indices = {int(x["index"]) for x in levels if upper_config is not None and str(x["configuration"]).replace(".", "") == upper_config}
    blocks = parse_fac_rate_table(cir)
    totals: dict[int, dict[float, float]] = defaultdict(lambda: defaultdict(float))
    thresholds: dict[int, list[float]] = defaultdict(list)
    for block in blocks:
        lo = int(block["lower_index"])
        up = int(block["upper_index"])
        if lo not in level_by_idx or not lower_config_predicate(level_by_idx[lo]):
            continue
        if upper_config is not None and up not in ion_indices:
            continue
        thresholds[lo].append(float(block["threshold_eV"]))
        for row in block["rows"]:
            totals[lo][float(row[0])] += float(row[2]) * PRINTED_RATE_TO_SI
    return {k: dict(v) for k, v in totals.items()}, {k: sorted(set(v)) for k, v in thresholds.items()}, level_by_idx, len(blocks)


def _chi_from_pair(ion_values: tuple[float, ...], tbr_values: tuple[float, ...], grid: tuple[float, ...], g_lo: int, g_hi: int) -> tuple[float, float]:
    chis = []
    for k, beta, te in zip(ion_values, tbr_values, grid, strict=True):
        if k <= 0 or beta <= 0 or te <= 0:
            continue
        base = math.log(g_lo / (2.0 * g_hi)) + 1.5 * math.log(H_PLANCK * H_PLANCK / (2.0 * math.pi * M_ELECTRON * E_CHARGE * te))
        chis.append(te * (math.log(beta / k) - base))
    if not chis:
        raise ValueError("cannot derive detailed-balance threshold")
    chi = float(chis[0])
    spread = max(abs(v - chi) for v in chis) / max(abs(chi), 1e-12)
    return chi, spread


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m8_ar2_ionization", run_id)
    for path in (DENSE_LEV, DENSE_CIR, T03_LEV, T03_CIR, T03_SCRIPT):
        if not path.is_file():
            raise FileNotFoundError(f"missing M8 Ar II FAC input: {path}")
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    m7 = _read_json(M7_ASSEMBLY)
    model = AtomicKineticDataset.model_validate_json((ROOT / m7["models"]["M7E20_unified_explicit"]["dataset_path"]).read_text(encoding="utf-8"))
    levels = {lv.level_id: lv for lv in model.snapshot.levels}
    ar2_ids = {sid for sid, lv in levels.items() if lv.species == "ArII"}
    dense_totals, dense_thresholds, dense_levels, dense_block_count = _parse_cir_totals(DENSE_CIR, DENSE_LEV, lambda lv: str(lv["configuration"]).startswith("3p4."), "3p4")
    # T03 dense CI probe was computed but rejected for production closure:
    # FAC 3s1 energy 18.654 eV vs model 13.480 eV (-5.17 eV mismatch), CI thresholds 7.9-11.4 eV vs
    # baseline implied 14.16 eV, and only 7 blocks missing several Ar III 3p4 final channels.
    t03_block_count = len(parse_fac_rate_table(T03_CIR)) if T03_CIR.is_file() else 0
    t03_rejected = {
        "reason": "FAC 3s1 level energy 18.654 eV vs model 13.480 eV (-5.174 eV); CI thresholds 7.93-11.35 eV vs baseline implied 14.16 eV; only 7 blocks missing several Ar III 3p4 final channels",
        "fac_level_count": len(parse_fac_levels(T03_LEV)),
        "block_count": t03_block_count,
        "used_in_model": False,
    }
    fac_by_cfg: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for lv in dense_levels.values():
        fac_by_cfg[str(lv["configuration"])].append(lv)
    mapping_rows: list[dict[str, Any]] = []
    fac_to_state: dict[int, str] = {}
    state_to_fac: dict[str, int] = {}

    def map_group(orb: str, fac_config: str, take_lowest_per_j: bool) -> None:
        model_states = [levels[sid] for sid in ar2_ids if str(levels[sid].configuration).endswith("." + orb)]
        model_by_j: dict[int, list[Any]] = defaultdict(list)
        for lv in model_states:
            model_by_j[_two_j(lv)].append(lv)
        fac_by_j: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for fac_lv in fac_by_cfg[fac_config]:
            fac_by_j[int(fac_lv["two_j"])].append(fac_lv)
        for j2 in sorted(model_by_j):
            ms = sorted(model_by_j[j2], key=lambda x: float(x.energy_eV))
            fs = sorted(fac_by_j[j2], key=lambda x: float(x["energy_eV"]))
            if take_lowest_per_j:
                fs = fs[: len(ms)]
            if len(ms) != len(fs):
                raise ValueError(f"J count mismatch for {orb} 2J={j2}: model={len(ms)} fac={len(fs)}")
            for m, f in zip(ms, fs, strict=True):
                fi = int(f["index"])
                if fi in fac_to_state:
                    raise ValueError(f"duplicate FAC index mapping {fi}")
                fac_to_state[fi] = m.level_id
                state_to_fac[m.level_id] = fi
                mapping_rows.append({
                    "state_id": m.level_id, "configuration": str(m.configuration), "two_j": j2,
                    "model_energy_eV": float(m.energy_eV), "fac_index": fi, "fac_configuration": str(f["configuration"]),
                    "fac_energy_eV": float(f["energy_eV"]), "energy_difference_model_minus_fac_eV": float(m.energy_eV) - float(f["energy_eV"]),
                    "mapping_method": f"{orb} 2J-group energy order; FAC lowest levels per J selected={take_lowest_per_j}",
                })

    map_group("4s", "3p4.4s1", False)
    map_group("4p", "3p4.4p1", True)
    closed_states = sorted(state_to_fac)
    if len(closed_states) != 21 or len(set(closed_states)) != 21:
        raise ValueError(f"expected 21 uniquely mapped Ar II states, got {len(closed_states)}")
    existing_dedicated = {"ArII:T01", "ArII:T02", "ArII:T04", "ArII:T05", "ArII:T06", "ArII:T07", "ArII:T13", "ArII:T14", "ArII:T15", "ArII:T16"}
    if set(closed_states) & existing_dedicated:
        raise ValueError(f"mapped states overlap already-dedicated states: {sorted(set(closed_states) & existing_dedicated)}")
    fac_series: dict[str, list[float]] = {}
    thresholds_record: dict[str, list[float]] = {}
    source_t = np.asarray(SOURCE_T, dtype=np.float64)
    target_t = np.asarray(TE_GRID, dtype=np.float64)
    # FAC total includes Ar III 3p4 1D2/1S0 levels 119/120 in addition to the three baseline 3P branches.
    extra_final_indices = {idx for idx, lv in dense_levels.items() if str(lv["configuration"]).replace(".", "") == "3p4" and idx in (119, 120)}
    blocks_dense = parse_fac_rate_table(DENSE_CIR)
    extra_totals: dict[int, dict[float, float]] = defaultdict(lambda: defaultdict(float))
    for block in blocks_dense:
        lo, up = int(block["lower_index"]), int(block["upper_index"])
        if up in extra_final_indices:
            for row in block["rows"]:
                extra_totals[lo][float(row[0])] += float(row[2]) * PRINTED_RATE_TO_SI
    for sid in closed_states:
        fi = state_to_fac[sid]
        rates = np.asarray([float(dense_totals.get(fi, {}).get(float(t), 0.0)) for t in SOURCE_T], dtype=np.float64)
        if not np.any(rates > 0):
            raise ValueError(f"no positive FAC ionization rate for {sid} index {fi}")
        fac_series[sid] = [float(v) for v in _interp_series(source_t, rates, target_t)]
        thresholds_record[sid] = [float(v) for v in dense_thresholds.get(fi, [])]
    # Compare new totals with baseline scenario/fit totals at Te=2 eV and build model variant preserving branch fractions.
    replaced_ion = 0
    replaced_tbr = 0
    missing_inverse_tbr: list[dict[str, str]] = []
    max_baseline_tbr_roundtrip = 0.0
    max_new_tbr_roundtrip = 0.0
    max_chi_spread = 0.0
    branch_frac_max_error = 0.0
    new_procs = []
    ratio_rows = []
    ion_indices_by_state: dict[str, list[Any]] = defaultdict(list)
    for p in model.processes:
        if p.kind == "ionization" and p.from_level_id in closed_states:
            ion_indices_by_state[p.from_level_id].append(p)
    updated_by_id: dict[str, Any] = {}
    tbr_by_pair: dict[tuple[str, str], list[Any]] = defaultdict(list)
    for q in model.processes:
        if q.kind == "recombination" and q.recombination_mechanism == "three_body":
            tbr_by_pair[(q.from_level_id, q.to_level_id)].append(q)
    idx2 = TE_GRID.index(2.0)
    for sid in closed_states:
        plist = sorted(ion_indices_by_state.get(sid, []), key=lambda p: p.to_level_id)
        if not plist:
            raise ValueError(f"missing baseline ionization processes for {sid}")
        base_total = np.zeros(len(TE_GRID), dtype=np.float64)
        for p in plist:
            base_total += np.asarray(p.values, dtype=np.float64)
        fac_total = np.asarray(fac_series[sid], dtype=np.float64)
        base_2 = float(base_total[idx2])
        extra_2 = float(extra_totals.get(state_to_fac[sid], {}).get(2.0, 0.0))
        fac_at_2 = float(dense_totals.get(state_to_fac[sid], {}).get(2.0, 0.0))
        ratio_rows.append({
            "state_id": sid, "configuration": str(levels[sid].configuration), "baseline_source_ids": sorted({p.source_id for p in plist}),
            "baseline_total_Te2_m3_s": base_2, "dense_fac_total_Te2_m3_s": float(fac_total[idx2]),
            "ratio_dense_fac_over_baseline_Te2": float(fac_total[idx2] / base_2) if base_2 > 0 else None,
            "extra_1D_1S_final_share_Te2": float(extra_2 / fac_at_2) if fac_at_2 > 0 else None,
            "min_threshold_eV": min(thresholds_record[sid]) if thresholds_record[sid] else None,
            "number_of_ionization_branches": len(plist),
        })
        new_branch_values = []
        for p in plist:
            base_vals = np.asarray(p.values, dtype=np.float64)
            frac = base_vals / np.maximum(base_total, 1e-300)
            new_ion_vals = frac * fac_total
            new_branch_values.append((p, frac, new_ion_vals))
            updated_by_id[p.process_id] = p.model_copy(update={"values": tuple(float(v) for v in new_ion_vals), "source_id": NEW_SOURCE_ID})
            replaced_ion += 1
        new_sum = np.sum([item[2] for item in new_branch_values], axis=0)
        sum_rel_error = float(np.max(np.abs(new_sum - fac_total) / np.maximum(np.abs(fac_total), 1e-300)))
        if sum_rel_error > 1e-12:
            raise ValueError(f"branch sum error {sid}: {sum_rel_error}")
        for p, frac, new_ion_vals in new_branch_values:
            actual_frac = new_ion_vals / np.maximum(new_sum, 1e-300)
            branch_frac_max_error = max(branch_frac_max_error, float(np.max(np.abs(actual_frac - frac))))
            inverse_id = f"tbr:{p.to_level_id}->{sid}"
            candidates = tbr_by_pair.get((p.to_level_id, sid), [])
            if len(candidates) > 1:
                raise ValueError(f"multiple inverse TBR processes for {sid}<-{p.to_level_id}: {[q.process_id for q in candidates]}")
            tbr = candidates[0] if candidates else None
            if tbr is not None:
                chi, chi_spread = _chi_from_pair(p.values, tbr.values, TE_GRID, int(levels[sid].degeneracy), int(levels[p.to_level_id].degeneracy))
                max_chi_spread = max(max_chi_spread, chi_spread)
                base_rebuilt = np.asarray([
                    three_body_from_ionization(float(k), float(te), ionization_energy_eV=chi, neutral_statistical_weight=int(levels[sid].degeneracy), ion_statistical_weight=int(levels[p.to_level_id].degeneracy))
                    for k, te in zip(p.values, TE_GRID, strict=True)
                ])
                rel_base = np.abs(base_rebuilt - np.asarray(tbr.values, dtype=np.float64)) / np.maximum(np.abs(np.asarray(tbr.values, dtype=np.float64)), 1e-300)
                max_baseline_tbr_roundtrip = max(max_baseline_tbr_roundtrip, float(np.max(rel_base)))
                new_tbr_vals = np.asarray([
                    three_body_from_ionization(float(k), float(te), ionization_energy_eV=chi, neutral_statistical_weight=int(levels[sid].degeneracy), ion_statistical_weight=int(levels[p.to_level_id].degeneracy))
                    for k, te in zip(new_ion_vals, TE_GRID, strict=True)
                ])
                # Independent invariant: because chi/weights are unchanged, TBR must scale exactly like ionization.
                base_ion = np.asarray(p.values, dtype=np.float64)
                base_tbr = np.asarray(tbr.values, dtype=np.float64)
                mask = (base_ion > 0) & (base_tbr > 0)
                if np.any(mask):
                    ratio_scale = (new_tbr_vals[mask] / base_tbr[mask]) / (new_ion_vals[mask] / base_ion[mask])
                    max_new_tbr_roundtrip = max(max_new_tbr_roundtrip, float(np.max(np.abs(ratio_scale - 1.0))))
                updated_by_id[tbr.process_id] = tbr.model_copy(update={"values": tuple(float(v) for v in new_tbr_vals), "source_id": NEW_SOURCE_ID})
                replaced_tbr += 1
            else:
                missing_inverse_tbr.append({"state_id": sid, "to_level_id": p.to_level_id, "process_id": inverse_id})
    for p in model.processes:
        new_procs.append(updated_by_id.get(p.process_id, p))
    sources = list(model.snapshot.sources)
    if all(s.source_id != NEW_SOURCE_ID for s in sources):
        input_hash = hashlib.sha256((sha256_file(DENSE_CIR) + sha256_file(T03_CIR) + sha256_file(T03_SCRIPT)).encode("utf-8")).hexdigest()
        sources.append(SourceRecord(
            source_id=NEW_SOURCE_ID, source_version="crv13-m8-fac-ar2-2026-12-26", access_date=date(2026, 12, 26),
            source_hash=f"sha256:{input_hash}", license_status=LicenseStatus.UNKNOWN,
        ))
    snapshot = model.snapshot.model_copy(update={"snapshot_id": str(model.snapshot.snapshot_id) + "-m8-fac-ar2-ionization-v1.0.0", "sources": tuple(sources)})
    m8 = model.model_copy(update={"snapshot": snapshot, "processes": tuple(new_procs)})
    dataset_path = out_dir / "M8E20_fac_ar2_ionization_dataset.json"
    write_json(dataset_path, m8.model_dump(mode="json"))
    remaining_gap = sorted(ar2_ids - existing_dedicated - set(closed_states))
    if len(remaining_gap) != 14:
        raise ValueError(f"expected 14 remaining gap states, got {len(remaining_gap)}")
    # key-condition solver impact on M7E20 -> M8E20
    roles7 = state_roles_for_derived_dataset(base_entry, model)
    roles8 = state_roles_for_derived_dataset(base_entry, m8)
    from scripts.run_crv13_m4_regression import _all_conditions
    all_conditions = {c["condition"]: c for c in _all_conditions()}
    impact = {}
    for cond_name in KEY_CONDS:
        cond = all_conditions[cond_name]
        snap7 = _snapshot(model, solve_and_measure(model, roles=roles7, mode=cond["mode"], te_eV=cond["te_eV"], ne_m3=cond["ne_m3"], total_ar_m3=TOTAL))
        snap8 = _snapshot(m8, solve_and_measure(m8, roles=roles8, mode=cond["mode"], te_eV=cond["te_eV"], ne_m3=cond["ne_m3"], total_ar_m3=TOTAL))
        row = _pair_row(snap7, snap8, "M7E20", "M8E20_fac_ar2_ionization", cond)
        impact[cond_name] = {
            "fraction_delta_signed_pp": row["fraction_delta_signed_pp"],
            "charge_fraction_max_abs_change_pp": row["charge_fraction_max_abs_change_pp"],
            "visible_NIR_abs_relative_change": row["visible_NIR_abs_relative_change"],
            "main_nonweak_line_max_abs_relative_change": row["main_nonweak_line_max_abs_relative_change"],
            "net_high_effective_rate_abs_relative_change": row["net_high_effective_rate_abs_relative_change"],
            "all_criteria_met": row["all_criteria_met"],
        }
    ratios = [r["ratio_dense_fac_over_baseline_Te2"] for r in ratio_rows if r["ratio_dense_fac_over_baseline_Te2"] is not None]
    checks = {
        "mapped_21_states_unique": len(closed_states) == 21 and len(set(state_to_fac)) == 21,
        "remaining_14_m7_gap_states_recorded": len(remaining_gap) == 14,
        "t03_probe_recorded_and_rejected": t03_rejected["used_in_model"] is False and t03_block_count > 0,
        "all_closed_states_positive_rates": all(all(v > 0 for v in fac_series[s]) for s in closed_states),
        "baseline_tbr_roundtrip_ok": max_baseline_tbr_roundtrip < 1e-8 and max_chi_spread < 1e-8,
        "new_tbr_scaling_ok": max_new_tbr_roundtrip < 1e-8,
        "branch_fractions_preserved": branch_frac_max_error < 1e-12,
        "process_count_unchanged": len(m8.processes) == len(model.processes) and replaced_ion == 63 and replaced_tbr == 63 and len(missing_inverse_tbr) == 0,
        "key_condition_impact_computed": len(impact) == 4,
    }
    summary = {
        "milestone": "CR v1.3 M8-01 Ar II excited-state ionization closure from dense-grid local FAC CI data",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "inputs": {
            "dense_ar2_lev": DENSE_LEV.relative_to(ROOT).as_posix(), "dense_ar2_cir": DENSE_CIR.relative_to(ROOT).as_posix(),
            "dense_ar2_cir_sha256": sha256_file(DENSE_CIR), "dense_ar2_lev_sha256": sha256_file(DENSE_LEV),
            "t03_lev": T03_LEV.relative_to(ROOT).as_posix(), "t03_cir": T03_CIR.relative_to(ROOT).as_posix(),
            "t03_cir_sha256": sha256_file(T03_CIR), "t03_script": T03_SCRIPT.relative_to(ROOT).as_posix(),
            "dense_block_count": dense_block_count, "t03_block_count": t03_block_count, "t03_probe_rejected": t03_rejected,
        },
        "mapping": {"method": "configuration + 2J group energy order; 4s complete 8/8, 4p lowest per-J 13/13; T03 rejected", "mapped_state_count": len(closed_states), "rows": mapping_rows},
        "closed_states": closed_states,
        "remaining_gap_states": remaining_gap,
        "rate_comparison_Te2": ratio_rows,
        "rate_ratio_dense_fac_over_baseline_Te2": {"count": len(ratios), "min": min(ratios) if ratios else None, "median": float(np.median(ratios)) if ratios else None, "max": max(ratios) if ratios else None},
        "extra_1D_1S_final_shares_Te2": {r["state_id"]: r["extra_1D_1S_final_share_Te2"] for r in ratio_rows},
        "process_rebuild": {"replaced_ionization_processes": replaced_ion, "replaced_tbr_processes": replaced_tbr, "missing_inverse_tbr_branches": missing_inverse_tbr, "branch_frac_max_error": branch_frac_max_error, "baseline_tbr_roundtrip_max_relative_error": max_baseline_tbr_roundtrip, "new_tbr_scaling_max_error": max_new_tbr_roundtrip, "chi_spread_max": max_chi_spread},
        "model": {"dataset_path": dataset_path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(dataset_path), "level_count": len(m8.snapshot.levels), "process_count": len(m8.processes)},
        "key_condition_impact_vs_M7E20": impact,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "21 of 35 M7 Ar II ionization gap states are closed with dense-grid FAC CI state-resolved rates (8 4s + 13 4p); 14 states remain scenario/fit sources: T03 (3s3p6) and 5 high 3d terms + 8 AKD87 5s/4d states (ambiguous mapping).",
            "FAC dense total ionization rates sum all five Ar III 3p4 final levels, including 1D2/1S0 (indices 119/120), while the baseline model has only three 3P branches; ratios to baseline are total-ionization comparisons and the extra 1D/1S share is recorded per state (significant for T33/T21/T20). Baseline branch fractions are preserved for the three existing branches.",
            "Paired TBR rates (including akd87_tbr process ids) are rebuilt from detailed balance using thresholds derived from the existing baseline pairs; all 63 branches are updated and TBR/ionization scaling is verified. T34 + 3 AKD87 4p states use akd87_tbr rather than tbr process ids.",
            "FAC 4s/4p mapping uses same-multiplet energy order with 4s -0.26..0.84 eV and 4p +0.79..1.03 eV FAC-vs-model offsets; this is a research candidate identity mapping requiring independent review.",
            "The T03 dense CI probe is rejected and not used: FAC 3s1 energy 18.654 eV vs model 13.480 eV (-5.174 eV), CI thresholds 7.93-11.35 eV vs baseline implied 14.16 eV, and only 7 blocks missing several Ar III 3p4 final channels.",
            "All values are theoretical research candidates; no experimental validation.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    tracked = dict(summary)
    write_json(TRACKED, tracked)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({"run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"], "closed_state_count": len(summary["closed_states"]), "remaining_gap_count": len(summary["remaining_gap_states"]), "rate_ratio": summary["rate_ratio_dense_fac_over_baseline_Te2"], "process_rebuild": summary["process_rebuild"], "model": summary["model"], "impact": summary["key_condition_impact_vs_M7E20"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
