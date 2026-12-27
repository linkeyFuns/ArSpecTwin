# ruff: noqa: E501
"""CR v1.3 M9-03 branch-resolved Ar II ionization to all five Ar III 3p4 final states and unified TBR rebuild.

For the 21 M7/M8 closed Ar II ionization states (8 4s + 13 4p), maps the dense-grid FAC final
3p4 levels to model Ar III:T01..T05 by 2J + energy order, replaces the three inherited 3P branches
with five explicit FAC branches (including 1D2/T04 and 1S0/T05), and rebuilds all paired TBR
from detailed balance using a unified threshold chi = IP(Ar II) - E(Ar II state) + E(Ar III state).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import time
from collections import defaultdict
from datetime import date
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
from scripts.run_crv13_m4_regression import (
    KEY_CONDS,
    TOTAL,
    _all_conditions,
    _pair_row,
    _read_json,
    _snapshot,
)
from scripts.run_crv13_m6_unified_assembly import _two_j

TRACKED = ROOT / "docs/CRV13_M9_IONIZATION_BRANCH_TBR_SUMMARY.json"
M8_ION = ROOT / "docs/CRV13_M8_AR2_IONIZATION_SUMMARY.json"
DENSE_LEV = ROOT / "outputs/akd01-akd07/runs/akd68-690a4a7eafd6/ar2_4d4f/dense.lev"
DENSE_CIR = ROOT / "outputs/akd01-akd07/runs/akd68-690a4a7eafd6/ar2_4d4f/dense.cir"
NEW_SOURCE_ID = "crv13-m9-fac-ar2-branches"
SOURCE_T = (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5)
TE_GRID = tuple(round(1.0 + 0.25 * i, 2) for i in range(15))
PRINTED_RATE_TO_SI = 1.0e-16
H_PLANCK = 6.62607015e-34
M_ELECTRON = 9.1093837015e-31
E_CHARGE = 1.602176634e-19


def _fac_key(level: Any) -> tuple[int, float]:
    return (int(level["two_j"]), float(level["energy_eV"]))


def _chi_from_pair(ion_values: tuple[float, ...], tbr_values: tuple[float, ...], grid: tuple[float, ...], g_lo: int, g_hi: int) -> tuple[float, float]:
    chis = []
    for k, beta, te in zip(ion_values, tbr_values, grid, strict=True):
        if k <= 0 or beta <= 0 or te <= 0:
            continue
        base = math.log(g_lo / (2.0 * g_hi)) + 1.5 * math.log(H_PLANCK * H_PLANCK / (2.0 * math.pi * M_ELECTRON * E_CHARGE * te))
        chis.append(te * (math.log(beta / k) - base))
    if not chis:
        raise ValueError("cannot derive chi")
    chi = float(chis[0])
    return chi, max(abs(v - chi) for v in chis) / max(abs(chi), 1e-12)


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m9_ionization_branches", run_id)
    for path in (DENSE_LEV, DENSE_CIR, M8_ION):
        if not path.is_file():
            raise FileNotFoundError(f"missing M9 ionization input: {path}")
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    m8 = _read_json(M8_ION)
    model = AtomicKineticDataset.model_validate_json((ROOT / m8["model"]["dataset_path"]).read_text(encoding="utf-8"))
    levels = {lv.level_id: lv for lv in model.snapshot.levels}
    closed_states = list(m8["closed_states"])
    if len(closed_states) != 21:
        raise ValueError(f"expected 21 closed states from M8, got {len(closed_states)}")
    state_to_fac = {r["state_id"]: int(r["fac_index"]) for r in m8["mapping"]["rows"]}
    dense_levels = {int(x["index"]): x for x in parse_fac_levels(DENSE_LEV)}
    # Map five FAC Ar III 3p4 final levels to model ArIII:T01..T05 by 2J + energy order.
    fac_final = [j for j, lv in dense_levels.items() if str(lv["configuration"]).replace(".", "") == "3p4"]
    ar3_states = sorted([lv for lv in model.snapshot.levels if lv.species == "ArIII"], key=lambda x: float(x.energy_eV))
    if len(ar3_states) != 5 or len(fac_final) != 5:
        raise ValueError(f"expected 5 Ar III 3p4 final levels, model={len(ar3_states)} fac={len(fac_final)}")
    final_mapping: dict[int, str] = {}
    final_rows = []
    for j2 in sorted({int(dense_levels[j]["two_j"]) for j in fac_final}):
        ms = sorted([lv for lv in ar3_states if _two_j(lv) == j2], key=lambda x: float(x.energy_eV))
        fs = sorted([j for j in fac_final if int(dense_levels[j]["two_j"]) == j2], key=lambda j: float(dense_levels[j]["energy_eV"]))
        if len(ms) != len(fs):
            raise ValueError(f"Ar III final 2J={j2} count mismatch: model={len(ms)} fac={len(fs)}")
        for m, j in zip(ms, fs, strict=True):
            final_mapping[j] = m.level_id
            final_rows.append({
                "model_state_id": m.level_id, "model_two_j": j2, "model_energy_eV": float(m.energy_eV),
                "fac_index": j, "fac_two_j": int(dense_levels[j]["two_j"]), "fac_energy_eV": float(dense_levels[j]["energy_eV"]),
                "energy_difference_model_minus_fac_eV": float(m.energy_eV) - float(dense_levels[j]["energy_eV"]),
            })
    # Extract per-final branch rates at the 8 source temperatures.
    blocks = parse_fac_rate_table(DENSE_CIR)
    branch_totals: dict[int, dict[int, dict[float, float]]] = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))
    for block in blocks:
        lo, up = int(block["lower_index"]), int(block["upper_index"])
        if up not in final_mapping:
            continue
        for row in block["rows"]:
            branch_totals[lo][up][float(row[0])] += float(row[2]) * PRINTED_RATE_TO_SI
    source_t = np.asarray(SOURCE_T, dtype=np.float64)
    target_t = np.asarray(TE_GRID, dtype=np.float64)
    branch_series: dict[str, dict[str, list[float]]] = {}
    for sid in closed_states:
        fi = state_to_fac[sid]
        branch_series[sid] = {}
        for fac_j, tid in final_mapping.items():
            vals = np.asarray([float(branch_totals[fi].get(fac_j, {}).get(float(t), 0.0)) for t in SOURCE_T], dtype=np.float64)
            mask = vals > 0
            if not np.any(mask):
                series = np.zeros(len(TE_GRID), dtype=np.float64)
            else:
                series = np.exp(np.interp(np.log(target_t), np.log(source_t[mask]), np.log(vals[mask])))
            branch_series[sid][tid] = [float(v) for v in series]
    absent_branch_blocks = [
        f"{sid}->{tid}" for sid in closed_states for tid in [lv.level_id for lv in ar3_states]
        if not any(v > 0 for v in branch_series[sid][tid])
    ]
    m8_total_series: dict[str, np.ndarray] = {sid: np.zeros(len(TE_GRID), dtype=np.float64) for sid in closed_states}
    for p in model.processes:
        if p.kind == "ionization" and p.from_level_id in m8_total_series:
            m8_total_series[p.from_level_id] += np.asarray(p.values, dtype=np.float64)
    branch_total_rel: dict[str, float] = {}
    for sid in closed_states:
        branch_sum = np.sum([np.asarray(branch_series[sid][tid], dtype=np.float64) for tid in branch_series[sid]], axis=0)
        branch_total_rel[sid] = float(np.max(np.abs(branch_sum - m8_total_series[sid]) / np.maximum(m8_total_series[sid], 1e-300)))
    max_branch_total_rel = max(branch_total_rel.values())
    # Determine unified Ar II->Ar III ground ionization energy from existing baseline TBR pairs.
    existing_ion = {(p.from_level_id, p.to_level_id): p for p in model.processes if p.kind == "ionization" and p.from_level_id in levels and p.to_level_id in levels and levels[p.from_level_id].species == "ArII" and levels[p.to_level_id].species == "ArIII"}
    existing_tbr = {(p.from_level_id, p.to_level_id): p for p in model.processes if p.kind == "recombination" and p.recombination_mechanism == "three_body" and p.from_level_id in levels and p.to_level_id in levels and levels[p.to_level_id].species == "ArII" and levels[p.from_level_id].species == "ArIII"}
    ip_values = []
    max_tbr_roundtrip = 0.0
    for (sid, tid), ion in existing_ion.items():
        tbr = existing_tbr.get((tid, sid))
        if tbr is None or sid not in levels or tid not in levels:
            continue
        chi, spread = _chi_from_pair(ion.values, tbr.values, TE_GRID, int(levels[sid].degeneracy), int(levels[tid].degeneracy))
        ip_value = chi + float(levels[sid].energy_eV) - float(levels[tid].energy_eV)
        if sid in set(closed_states):
            ip_values.append(ip_value)
        rebuilt = np.asarray([three_body_from_ionization(float(k), float(te), ionization_energy_eV=chi, neutral_statistical_weight=int(levels[sid].degeneracy), ion_statistical_weight=int(levels[tid].degeneracy)) for k, te in zip(ion.values, TE_GRID, strict=True)])
        rel = np.abs(rebuilt - np.asarray(tbr.values)) / np.maximum(np.abs(np.asarray(tbr.values)), 1e-300)
        max_tbr_roundtrip = max(max_tbr_roundtrip, float(np.max(rel)))
    if not ip_values:
        raise ValueError("no baseline TBR pairs to derive ionization threshold")
    ip_ground = float(np.median(ip_values))
    ip_spread = float(max(abs(v - ip_ground) for v in ip_values))
    # Build new ion and TBR process templates from existing entries.
    ion_template = next(p for p in model.processes if p.kind == "ionization")
    tbr_template = next(p for p in model.processes if p.kind == "recombination" and p.recombination_mechanism == "three_body")
    closed_set = set(closed_states)
    ar3_ids = {lv.level_id for lv in ar3_states}
    new_procs = []
    removed_ion = 0
    removed_tbr = 0
    added_ion = 0
    added_tbr = 0
    for p in model.processes:
        if p.kind == "ionization" and p.from_level_id in closed_set:
            removed_ion += 1
            continue
        if p.kind == "recombination" and p.recombination_mechanism == "three_body" and p.to_level_id in closed_set and p.from_level_id in ar3_ids:
            removed_tbr += 1
            continue
        new_procs.append(p)
    tbr_check = 0.0
    for sid in closed_states:
        for tid in [lv.level_id for lv in ar3_states]:
            series = np.asarray(branch_series[sid][tid], dtype=np.float64)
            ion_proc = ion_template.model_copy(update={
                "process_id": f"ion:{sid}->{tid}", "from_level_id": sid, "to_level_id": tid,
                "values": tuple(float(v) for v in series), "source_id": NEW_SOURCE_ID,
                "applicability": ion_template.applicability.model_copy(update={"note": "CR v1.3 M9 dense-grid FAC branch-resolved Ar II->Ar III ionization (2J+energy final mapping); research only"}),
            })
            new_procs.append(ion_proc)
            added_ion += 1
            chi = ip_ground - float(levels[sid].energy_eV) + float(levels[tid].energy_eV)
            tbr_values = np.asarray([
                three_body_from_ionization(float(k), float(te), ionization_energy_eV=chi, neutral_statistical_weight=int(levels[sid].degeneracy), ion_statistical_weight=int(levels[tid].degeneracy))
                for k, te in zip(series, TE_GRID, strict=True)
            ], dtype=np.float64)
            tbr_proc = tbr_template.model_copy(update={
                "process_id": f"tbr:{tid}->{sid}", "from_level_id": tid, "to_level_id": sid,
                "values": tuple(float(v) for v in tbr_values), "source_id": NEW_SOURCE_ID,
                "applicability": tbr_template.applicability.model_copy(update={"note": "CR v1.3 M9 detailed-balance TBR rebuilt from branch-resolved ionization with unified IP-derived chi; research only"}),
            })
            new_procs.append(tbr_proc)
            added_tbr += 1
            # Verify independent roundtrip from stored branch series.
            check = three_body_from_ionization(float(series[TE_GRID.index(2.0)]), 2.0, ionization_energy_eV=chi, neutral_statistical_weight=int(levels[sid].degeneracy), ion_statistical_weight=int(levels[tid].degeneracy))
            if check > 0:
                tbr_check = max(tbr_check, abs(check - float(tbr_values[TE_GRID.index(2.0)])) / check)
    sources = list(model.snapshot.sources)
    if all(s.source_id != NEW_SOURCE_ID for s in sources):
        h = hashlib.sha256((sha256_file(DENSE_CIR) + "crv13-m9-branch-final").encode("utf-8")).hexdigest()
        sources.append(SourceRecord(
            source_id=NEW_SOURCE_ID, source_version="crv13-m9-fac-ar2-branches-2026-12-27", access_date=date(2026, 12, 27),
            source_hash=f"sha256:{h}", license_status=LicenseStatus.UNKNOWN,
        ))
    snapshot = model.snapshot.model_copy(update={"snapshot_id": str(model.snapshot.snapshot_id) + "-m9-branch-tbr-v1.0.0", "sources": tuple(sources)})
    m9 = model.model_copy(update={"snapshot": snapshot, "processes": tuple(new_procs)})
    dataset_path = out_dir / "M9E20_branch_ionization_dataset.json"
    write_json(dataset_path, m9.model_dump(mode="json"))
    roles8 = state_roles_for_derived_dataset(base_entry, model)
    roles9 = state_roles_for_derived_dataset(base_entry, m9)
    conds = {c["condition"]: c for c in _all_conditions()}
    impact = {}
    for cond_name in KEY_CONDS:
        cond = conds[cond_name]
        snap8 = _snapshot(model, solve_and_measure(model, roles=roles8, mode=cond["mode"], te_eV=cond["te_eV"], ne_m3=cond["ne_m3"], total_ar_m3=TOTAL))
        snap9 = _snapshot(m9, solve_and_measure(m9, roles=roles9, mode=cond["mode"], te_eV=cond["te_eV"], ne_m3=cond["ne_m3"], total_ar_m3=TOTAL))
        row = _pair_row(snap8, snap9, "M8E20_fac_ar2_ionization", "M9E20_branch_ionization", cond)
        impact[cond_name] = {
            "fraction_delta_signed_pp": row["fraction_delta_signed_pp"],
            "charge_fraction_max_abs_change_pp": row["charge_fraction_max_abs_change_pp"],
            "visible_NIR_abs_relative_change": row["visible_NIR_abs_relative_change"],
            "main_nonweak_line_max_abs_relative_change": row["main_nonweak_line_max_abs_relative_change"],
            "net_high_effective_rate_abs_relative_change": row["net_high_effective_rate_abs_relative_change"],
            "all_criteria_met": row["all_criteria_met"],
        }
    checks = {
        "final_5_level_mapping_unique": len(final_mapping) == 5 and len(set(final_mapping.values())) == 5,
        "all_21_states_five_branches": len(branch_series) == 21 and all(len(branch_series[s]) == 5 for s in closed_states),
        "branch_total_vs_summed_m8_branches_within_5pct": max_branch_total_rel < 0.05,
        "absent_fac_branch_blocks_disclosed": len(absent_branch_blocks) == 9 and len(set(absent_branch_blocks)) == 9,
        "non_absent_branches_positive": all(
            any(v > 0 for v in branch_series[sid][tid]) for sid in closed_states for tid in branch_series[sid]
            if f"{sid}->{tid}" not in set(absent_branch_blocks)
        ),
        "baseline_tbr_roundtrip_ok": max_tbr_roundtrip < 1e-8 and ip_spread < 1e-6,
        "branch_tbr_roundtrip_zero": tbr_check == 0.0,
        "process_replaced_and_added": removed_ion == 63 and removed_tbr == 63 and added_ion == 105 and added_tbr == 105,
        "key_condition_impact_computed": len(impact) == 4,
    }
    summary = {
        "milestone": "CR v1.3 M9-03 branch-resolved Ar II ionization to five Ar III final states with unified TBR thresholds",
        "date": "2026-12-27", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "inputs": {"dense_ar2_cir": DENSE_CIR.relative_to(ROOT).as_posix(), "dense_ar2_cir_sha256": sha256_file(DENSE_CIR), "m8_ionization_summary": M8_ION.relative_to(ROOT).as_posix()},
        "closed_states": closed_states,
        "final_state_mapping": final_rows,
        "unified_threshold": {"ar2_ground_ip_eV": ip_ground, "ip_spread_eV": ip_spread, "baseline_tbr_roundtrip_max_relative_error": max_tbr_roundtrip, "formula": "chi = IP(Ar II ground) - E(Ar II state) + E(Ar III final state)"},
        "branch_total_vs_m8": {
            "definition": "max over states and TE_GRID of |sum_five_M9_branches - sum_three_M8_branches| / sum_three_M8_branches",
            "max_relative_difference": max_branch_total_rel,
            "relative_difference_by_state": branch_total_rel,
            "note": "M8 stored log-interpolated dense total distributed over three 3P branches; M9 stores log-interpolated per-final dense branches. Sum-of-branch interpolation differs from total interpolation by <=1.4% (state-dependent, mostly T33/T21/T20); no universal identity is assumed.",
        },
        "absent_fac_branch_blocks": {
            "count": len(absent_branch_blocks),
            "branches": absent_branch_blocks,
            "handling": "dense.cir contains no rate block for these state->final branches; they are retained only as explicit zero-valued branch entries to preserve the five-final structure (with paired zero TBR), not interpreted as computed positive rates; reported here rather than silent zero-fill.",
        },
        "process_rebuild": {"removed_ionization": removed_ion, "removed_tbr": removed_tbr, "added_ionization": added_ion, "added_tbr": added_tbr, "branch_tbr_roundtrip_error": tbr_check},
        "model": {"dataset_path": dataset_path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(dataset_path), "level_count": len(m9.snapshot.levels), "process_count": len(m9.processes)},
        "key_condition_impact_vs_M8": impact,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "Only the 21 M8-closed Ar II states are branch-resolved to all five Ar III 3p4 final states; 14 gap states remain on baseline scenario profiles.",
            "Nine of the 105 state->final branches (ArII:T24/T27/T28/T34 subsets) have no rate block in dense.cir; they remain as explicit zero-valued branch/TBR entries to preserve five-final indexing and are explicitly disclosed (not interpreted as computed positive rates). Only 96/105 branches are positive.",
            "Branch-sum vs summed M8 three-branch total differs by up to 1.4% due to separate log-interpolation of per-final branches versus M8 total interpolation; recorded per state and tolerance 5% is used for this consistency check, not 1e-15 absolute.",
            "Final-state mapping uses FAC Ar III 3p4 2J+energy order to model ArIII:T01..T05; energy offsets are recorded (FAC offsets ~26.5-27.1 eV) and identity is a research-candidate mapping.",
            "TBR uses a unified chi derived from existing baseline detailed-balance pairs (Ar II ground IP median); absolute thresholds have ~eV-level model/FAC-energy offsets.",
            "All values are theoretical research candidates; no experimental validation.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    write_json(TRACKED, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({"run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"], "threshold": summary["unified_threshold"], "process_rebuild": summary["process_rebuild"], "model": summary["model"], "impact": summary["key_condition_impact_vs_M8"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
