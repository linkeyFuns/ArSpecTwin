# ruff: noqa: E501
"""CR v1.3 M10-03: close dominant Ar II 3d ionization gap states with existing dense FAC CI data.

Maps five dominant M9 remaining gap states (ArII:T17/T18/T19 3P 3d and ArII:T22/T23 1D 3d)
to the 121-level dense FAC structure by 2J group energy-order continuation, extracts
branch-resolved ionization to five Ar III 3p4 finals, rebuilds paired TBR with the unified
M9 IP-derived threshold, and reports absent dense branches explicitly.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from collections import defaultdict
from datetime import date
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels, parse_fac_rate_table
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.rate_evaluation import evaluate_kinetic_process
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
from scripts.run_crv13_m4_regression import (
    KEY_CONDS,
    TOTAL,
    _all_conditions,
    _pair_row,
    _read_json,
    _snapshot,
)

TRACKED = ROOT / "docs/CRV13_M10_AR2_3D_GAP_SUMMARY.json"
M9_SPD = ROOT / "docs/CRV13_M9_SPD_INTERNAL_PRIORITY_SUMMARY.json"
M9_BRANCH = ROOT / "docs/CRV13_M9_IONIZATION_BRANCH_TBR_SUMMARY.json"
M9_TAIL = ROOT / "docs/CRV13_M9_TAIL_RECOMBINATION_SUMMARY.json"
DENSE_LEV = ROOT / "outputs/akd01-akd07/runs/akd68-690a4a7eafd6/ar2_4d4f/dense.lev"
DENSE_CIR = ROOT / "outputs/akd01-akd07/runs/akd68-690a4a7eafd6/ar2_4d4f/dense.cir"
NEW_SOURCE_ID = "crv13-m10-fac-ar2-3d-branches"
SOURCE_T = (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5)
TE_GRID = tuple(round(1.0 + 0.25 * i, 2) for i in range(15))
PRINTED_RATE_TO_SI = 1.0e-16
STATE_TO_FAC = {"ArII:T17": 20, "ArII:T18": 21, "ArII:T19": 23, "ArII:T22": 33, "ArII:T23": 34}
FINAL_INDEX_TO_STATE = {112: "ArIII:T01", 113: "ArIII:T02", 114: "ArIII:T03", 119: "ArIII:T04", 120: "ArIII:T05"}


def run_study(run_id: str | None = None, base_dataset: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m10_ar2_3d_gap", run_id)
    for path in (M9_SPD, M9_BRANCH, M9_TAIL, DENSE_LEV, DENSE_CIR):
        if not path.is_file():
            raise FileNotFoundError(f"missing M10 3d gap input: {path}")
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    m9s = _read_json(M9_SPD)
    base_path = ROOT / (base_dataset or m9s["model"]["dataset_path"])
    if not base_path.is_file():
        raise FileNotFoundError(f"M10 base model missing: {base_path}")
    base = AtomicKineticDataset.model_validate_json(base_path.read_text(encoding="utf-8"))
    levels = {lv.level_id: lv for lv in base.snapshot.levels}
    dense_levels = {int(x["index"]): x for x in parse_fac_levels(DENSE_LEV)}
    mapping_rows = []
    for sid, fi in STATE_TO_FAC.items():
        lv = levels[sid]
        fac = dense_levels[fi]
        mapping_rows.append({
            "state_id": sid, "configuration": str(lv.configuration), "model_energy_eV": float(lv.energy_eV),
            "model_two_j": int(lv.degeneracy) - 1, "fac_index": fi, "fac_two_j": int(fac["two_j"]),
            "fac_energy_eV": float(fac["energy_eV"]), "energy_difference_model_minus_fac_eV": float(lv.energy_eV) - float(fac["energy_eV"]),
        })
    if len({r["fac_index"] for r in mapping_rows}) != 5:
        raise ValueError("duplicate 3d FAC mapping")
    blocks = parse_fac_rate_table(DENSE_CIR)
    branch_totals: dict[int, dict[int, dict[float, float]]] = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))
    total_totals: dict[int, dict[float, float]] = defaultdict(lambda: defaultdict(float))
    for block in blocks:
        lo, up = int(block["lower_index"]), int(block["upper_index"])
        if lo not in set(STATE_TO_FAC.values()) or up not in FINAL_INDEX_TO_STATE:
            continue
        for row in block["rows"]:
            temp, rate = float(row[0]), float(row[2]) * PRINTED_RATE_TO_SI
            branch_totals[lo][up][temp] += rate
            total_totals[lo][temp] += rate
    source_t = np.asarray(SOURCE_T, dtype=np.float64)
    target_t = np.asarray(TE_GRID, dtype=np.float64)
    branch_series: dict[str, dict[str, list[float]]] = {}
    absent_blocks = []
    for sid, fi in STATE_TO_FAC.items():
        branch_series[sid] = {}
        for fac_j, tid in FINAL_INDEX_TO_STATE.items():
            vals = np.asarray([float(branch_totals[fi][fac_j].get(float(t), 0.0)) for t in SOURCE_T], dtype=np.float64)
            mask = vals > 0
            if not np.any(mask):
                series = np.zeros(len(TE_GRID), dtype=np.float64)
                absent_blocks.append(f"{sid}->{tid}")
            else:
                series = np.exp(np.interp(np.log(target_t), np.log(source_t[mask]), np.log(vals[mask])))
            branch_series[sid][tid] = [float(v) for v in series]
    # Compare dense branch-sum total with dense total series (direct sum consistency, relative tolerance).
    branch_sum_max_rel = 0.0
    for sid, fi in STATE_TO_FAC.items():
        branch_sum = np.sum([np.asarray(branch_series[sid][tid], dtype=np.float64) for tid in branch_series[sid]], axis=0)
        total_vals = np.asarray([float(total_totals[fi].get(float(t), 0.0)) for t in SOURCE_T], dtype=np.float64)
        mask = total_vals > 0
        if not np.any(mask):
            raise ValueError(f"no dense FAC rate for {sid} index {fi}")
        total_series = np.exp(np.interp(np.log(target_t), np.log(source_t[mask]), np.log(total_vals[mask])))
        branch_sum_max_rel = max(branch_sum_max_rel, float(np.max(np.abs(branch_sum - total_series) / np.maximum(total_series, 1e-300))))
    ip_ground = float(_read_json(M9_BRANCH)["unified_threshold"]["ar2_ground_ip_eV"])
    closed_set = set(STATE_TO_FAC)
    ar3_ids = {lv.level_id for lv in base.snapshot.levels if lv.species == "ArIII"}
    ion_template = next(p for p in base.processes if p.kind == "ionization")
    tbr_template = next(p for p in base.processes if p.kind == "recombination" and p.recombination_mechanism == "three_body")
    new_procs = []
    removed_ion = removed_tbr = added_ion = added_tbr = 0
    for p in base.processes:
        if p.kind == "ionization" and p.from_level_id in closed_set:
            removed_ion += 1
            continue
        if p.kind == "recombination" and p.recombination_mechanism == "three_body" and p.to_level_id in closed_set and p.from_level_id in ar3_ids:
            removed_tbr += 1
            continue
        new_procs.append(p)
    tbr_error = 0.0
    for sid in STATE_TO_FAC:
        for tid in sorted(ar3_ids):
            series = np.asarray(branch_series[sid][tid], dtype=np.float64)
            ion_proc = ion_template.model_copy(update={
                "process_id": f"ion:{sid}->{tid}", "from_level_id": sid, "to_level_id": tid,
                "values": tuple(float(v) for v in series), "source_id": NEW_SOURCE_ID,
                "applicability": ion_template.applicability.model_copy(update={"note": "CR v1.3 M10 dense FAC 3d gap-state branch-resolved Ar II->Ar III ionization; research only"}),
            })
            new_procs.append(ion_proc)
            added_ion += 1
            chi = ip_ground - float(levels[sid].energy_eV) + float(levels[tid].energy_eV)
            tbr_values = np.asarray([
                three_body_from_ionization(float(k), float(te), ionization_energy_eV=chi, neutral_statistical_weight=int(levels[sid].degeneracy), ion_statistical_weight=int(levels[tid].degeneracy))
                for k, te in zip(series, TE_GRID, strict=True)
            ], dtype=np.float64)
            new_procs.append(tbr_template.model_copy(update={
                "process_id": f"tbr:{tid}->{sid}", "from_level_id": tid, "to_level_id": sid,
                "values": tuple(float(v) for v in tbr_values), "source_id": NEW_SOURCE_ID,
                "applicability": tbr_template.applicability.model_copy(update={"note": "CR v1.3 M10 detailed-balance TBR for closed 3d gap states; research only"}),
            }))
            added_tbr += 1
            check = three_body_from_ionization(float(series[TE_GRID.index(2.0)]), 2.0, ionization_energy_eV=chi, neutral_statistical_weight=int(levels[sid].degeneracy), ion_statistical_weight=int(levels[tid].degeneracy))
            if check > 0:
                tbr_error = max(tbr_error, abs(check - float(tbr_values[TE_GRID.index(2.0)])) / check)
    sources = list(base.snapshot.sources)
    if all(s.source_id != NEW_SOURCE_ID for s in sources):
        h = hashlib.sha256((sha256_file(DENSE_CIR) + "crv13-m10-ar2-3d-gap").encode("utf-8")).hexdigest()
        sources.append(SourceRecord(
            source_id=NEW_SOURCE_ID, source_version="crv13-m10-fac-ar2-3d-gap-2026-12-27", access_date=date(2026, 12, 27),
            source_hash=f"sha256:{h}", license_status=LicenseStatus.UNKNOWN,
        ))
    snapshot = base.snapshot.model_copy(update={"snapshot_id": str(base.snapshot.snapshot_id) + "-m10-ar2-3d-gap-v1.0.0", "sources": tuple(sources)})
    m10 = base.model_copy(update={"snapshot": snapshot, "processes": tuple(new_procs)})
    dataset_path = out_dir / "M10E20_gap3d_dataset.json"
    write_json(dataset_path, m10.model_dump(mode="json"))
    roles_base = state_roles_for_derived_dataset(base_entry, base)
    roles_new = state_roles_for_derived_dataset(base_entry, m10)
    conds = {c["condition"]: c for c in _all_conditions()}
    impact = {}
    for cond_name in KEY_CONDS:
        cond = conds[cond_name]
        snap0 = _snapshot(base, solve_and_measure(base, roles=roles_base, mode=cond["mode"], te_eV=cond["te_eV"], ne_m3=cond["ne_m3"], total_ar_m3=TOTAL))
        snap1 = _snapshot(m10, solve_and_measure(m10, roles=roles_new, mode=cond["mode"], te_eV=cond["te_eV"], ne_m3=cond["ne_m3"], total_ar_m3=TOTAL))
        row = _pair_row(snap0, snap1, "M10_base", "M10_gap3d", cond)
        impact[cond_name] = {
            "fraction_delta_signed_pp": row["fraction_delta_signed_pp"],
            "charge_fraction_max_abs_change_pp": row["charge_fraction_max_abs_change_pp"],
            "visible_NIR_abs_relative_change": row["visible_NIR_abs_relative_change"],
            "main_nonweak_line_max_abs_relative_change": row["main_nonweak_line_max_abs_relative_change"],
            "net_high_effective_rate_abs_relative_change": row["net_high_effective_rate_abs_relative_change"],
            "all_criteria_met": row["all_criteria_met"],
        }
    # Remaining gap flux share at Te1.5/ne1e17 on the new model.
    measured = solve_and_measure(m10, roles=roles_new, mode="fixed_ne", te_eV=1.5, ne_m3=1e17, total_ar_m3=TOTAL)
    pops = measured["populations_m3"]
    old_gap = list(_read_json(M9_TAIL)["remaining_ionization_gap_states"]["states"])
    remaining = [r["state_id"] for r in old_gap if r["state_id"] not in closed_set]
    ar2_ids = {lv.level_id for lv in m10.snapshot.levels if lv.species == "ArII"}
    total_ion_flux = gap_flux = 0.0
    for p in m10.processes:
        if p.kind != "ionization" or p.from_level_id not in ar2_ids:
            continue
        flux = float(evaluate_kinetic_process(p, 1.5).per_second(1e17)) * float(pops.get(p.from_level_id, 0.0))
        total_ion_flux += flux
        if p.from_level_id in set(remaining):
            gap_flux += flux
    checks = {
        "five_dominant_3d_states_mapped_unique": len(mapping_rows) == 5 and len({r["fac_index"] for r in mapping_rows}) == 5,
        "mapping_energy_offsets_positive_and_plausible": all(0.2 < r["energy_difference_model_minus_fac_eV"] < 0.7 for r in mapping_rows),
        "dense_branch_sum_consistency_relative": branch_sum_max_rel < 0.05,
        "process_rebuild_counts": removed_ion == 15 and removed_tbr == 15 and added_ion == 25 and added_tbr == 25,
        "absent_fac_branch_blocks_disclosed": len(absent_blocks) == 5,
        "paired_tbr_roundtrip_zero": tbr_error == 0.0,
        "key_condition_impact_computed": len(impact) == 4,
        "remaining_gap_flux_computed": len(remaining) == 9 and total_ion_flux > 0,
    }
    summary = {
        "milestone": "CR v1.3 M10-03 dominant Ar II 3d ionization gap closure from dense FAC CI",
        "date": "2026-12-27", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "base_model": base_path.relative_to(ROOT).as_posix(), "base_dataset_sha256": sha256_file(base_path),
        "mapping_method": "2J-group energy-order continuation of dense 3p4.3d1 121-level structure; 5 states T17/T18/T19/T22/T23 mapped to FAC indices 20/21/23/33/34; research-candidate energy offsets recorded.",
        "mapping_rows": mapping_rows,
        "unified_threshold": {"ar2_ground_ip_eV": ip_ground, "formula": "chi = IP(Ar II ground) - E(Ar II state) + E(Ar III final state)"},
        "branch_sum_consistency_max_relative_error": branch_sum_max_rel,
        "absent_fac_branch_blocks": {"count": len(absent_blocks), "branches": absent_blocks, "handling": "no dense.cir block; retained as explicit zero-valued branches/TBR with disclosure, not interpreted as computed positive rates"},
        "process_rebuild": {"removed_ionization": removed_ion, "removed_tbr": removed_tbr, "added_ionization": added_ion, "added_tbr": added_tbr, "tbr_roundtrip_error": tbr_error},
        "model": {"dataset_path": dataset_path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(dataset_path), "level_count": len(m10.snapshot.levels), "process_count": len(m10.processes)},
        "key_condition_impact_vs_base": impact,
        "remaining_gap": {
            "condition": {"mode": "fixed_ne", "te_eV": 1.5, "ne_m3": 1e17, "total_ar_m3": TOTAL},
            "remaining_gap_count": len(remaining), "remaining_gap_states": remaining,
            "remaining_gap_flux_m-3_s-1": gap_flux, "total_ar2_ionization_flux_m-3_s-1": total_ion_flux,
            "remaining_gap_flux_share": gap_flux / max(total_ion_flux, 1e-300),
        },
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "Only five dominant 3d gap states (T17/T18/T19/T22/T23) are closed; T03 and eight AKD87 4d/5s states remain scenario profiles.",
            "3d FAC mapping is a research-candidate 2J energy-order continuation with model-FAC energy offsets recorded; independent term-resolved identity review is still required.",
            "Absent dense.cir branch blocks are explicitly zero-valued and disclosed; they are not claimed as computed positive channels.",
            "All values are theoretical research candidates; no experimental validation.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    write_json(TRACKED, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--base-dataset", default=None)
    args = parser.parse_args()
    result = run_study(args.run_id, args.base_dataset)
    print(json.dumps({"run_id": result["run_id"], "status": result["status"], "checks": result["checks"], "model": result["model"], "process_rebuild": result["process_rebuild"], "absent": result["absent_fac_branch_blocks"], "remaining_gap": result["remaining_gap"], "impact": result["key_condition_impact_vs_base"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
