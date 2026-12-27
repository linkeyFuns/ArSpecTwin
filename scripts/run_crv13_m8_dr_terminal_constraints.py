# ruff: noqa: E501
"""CR v1.3 M8-03 DR terminal-state constraint scenarios for Ar II -> Ar I.

No local final-state-resolved ADF09 data exist; the Arnold 2017 per-parent total DR rates are
kept as total flux constraints and three explicit final-state allocations are compared:
A_ground (baseline ArI:T01), B_low_4s (statistical weights over ArI:T02..T05), C_low_4p
(statistical weights over ArI:T06..T15). Total DR flux per parent is conserved exactly.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from datetime import date
from typing import Any

import numpy as np

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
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

TRACKED = ROOT / "docs/CRV13_M8_DR_TERMINAL_CONSTRAINTS_SUMMARY.json"
M8_ION = ROOT / "docs/CRV13_M8_AR2_IONIZATION_SUMMARY.json"
AKD96_SUMMARY = ROOT / "docs/AKD_96_DR_TOTAL_FLUX_CONSTRAINT_SUMMARY.json"
NEW_SOURCE_ID = "crv13-m8-dr-terminal-allocation"


def _build_allocation(base: AtomicKineticDataset, targets: list[str], suffix: str) -> tuple[AtomicKineticDataset, dict[str, Any]]:
    levels = {lv.level_id: lv for lv in base.snapshot.levels}
    dr_rows = [p for p in base.processes if p.kind == "recombination" and p.recombination_mechanism == "dielectronic" and p.to_level_id in {lv.level_id for lv in base.snapshot.levels if lv.species == "ArI"}]
    if len(dr_rows) != 2:
        raise ValueError(f"expected 2 baseline ArII->ArI DR rows, got {len(dr_rows)}")
    deg_weight = float(sum(int(levels[t].degeneracy) for t in targets))
    new_procs = []
    dr_map = {}
    conservation = {}
    dr_ids = {p.process_id for p in dr_rows}
    for p in base.processes:
        if p.process_id in dr_ids:
            continue
        new_procs.append(p)
    for p in dr_rows:
        base_vals = np.asarray(p.values, dtype=np.float64)
        target_sum = np.zeros(len(base_vals), dtype=np.float64)
        for t in targets:
            frac = float(levels[t].degeneracy) / deg_weight
            vals = base_vals * frac
            target_sum += vals
            pid = f"crv13_m8_dr_alloc:{p.from_level_id}->{t}"
            new_procs.append(p.model_copy(update={"process_id": pid, "to_level_id": t, "values": tuple(float(v) for v in vals), "source_id": NEW_SOURCE_ID}))
        rel = float(np.max(np.abs(target_sum - base_vals) / np.maximum(np.abs(base_vals), 1e-300)))
        conservation[p.from_level_id] = rel
        dr_map[p.process_id] = {"parent": p.from_level_id, "baseline_target": p.to_level_id, "targets": targets, "allocated_target_count": len(targets), "max_relative_flux_error": rel}
    sources = list(base.snapshot.sources)
    if all(s.source_id != NEW_SOURCE_ID for s in sources):
        h = hashlib.sha256(("crv13-m8-dr-terminal-allocation:" + ",".join(targets)).encode("utf-8")).hexdigest()
        sources.append(SourceRecord(
            source_id=NEW_SOURCE_ID, source_version="crv13-m8-dr-terminal-allocation-2026-12-26", access_date=date(2026, 12, 26),
            source_hash=f"sha256:{h}", license_status=LicenseStatus.UNKNOWN,
        ).model_dump(mode="json"))
    snapshot = base.snapshot.model_copy(update={"snapshot_id": str(base.snapshot.snapshot_id) + suffix, "sources": tuple(sources)})
    return base.model_copy(update={"snapshot": snapshot, "processes": tuple(new_procs)}), {"targets": targets, "total_target_degeneracy": deg_weight, "conservation_max_relative_error": conservation, "dr_process_map": dr_map}


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m8_dr_terminal", run_id)
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    m8s = _read_json(M8_ION)
    base = AtomicKineticDataset.model_validate_json((ROOT / m8s["model"]["dataset_path"]).read_text(encoding="utf-8"))
    targets_b = [f"ArI:T{i:02d}" for i in (2, 3, 4, 5)]
    targets_c = [f"ArI:T{i:02d}" for i in range(6, 16)]
    variants = {"A_ground_baseline": (base, {"note": "baseline Arnold DR to ArI:T01 only"})}
    for name, targets in (("B_low_4s_stat", targets_b), ("C_low_4p_stat", targets_c)):
        ds, meta = _build_allocation(base, targets, f"-{name}")
        variants[name] = (ds, meta)
    all_conditions = {c["condition"]: c for c in _all_conditions()}
    snaps: dict[str, dict[str, dict[str, Any]]] = {}
    seconds: dict[str, float] = {}
    for name, (dataset, _meta) in variants.items():
        roles = state_roles_for_derived_dataset(base_entry, dataset)
        t0 = time.perf_counter()
        per = {}
        for cond_name in KEY_CONDS:
            cond = all_conditions[cond_name]
            per[cond_name] = _snapshot(dataset, solve_and_measure(dataset, roles=roles, mode=cond["mode"], te_eV=cond["te_eV"], ne_m3=cond["ne_m3"], total_ar_m3=TOTAL))
        snaps[name] = per
        seconds[name] = time.perf_counter() - t0
        print(f"M8-03 solved {name} key conditions in {seconds[name]:.1f}s", flush=True)
    impact = {}
    for name in ("B_low_4s_stat", "C_low_4p_stat"):
        impact[name] = {}
        for cond_name in KEY_CONDS:
            cond = all_conditions[cond_name]
            row = _pair_row(snaps["A_ground_baseline"][cond_name], snaps[name][cond_name], "A_ground_baseline", name, cond)
            impact[name][cond_name] = {
                "fraction_delta_signed_pp": row["fraction_delta_signed_pp"],
                "charge_fraction_max_abs_change_pp": row["charge_fraction_max_abs_change_pp"],
                "visible_NIR_abs_relative_change": row["visible_NIR_abs_relative_change"],
                "main_nonweak_line_max_abs_relative_change": row["main_nonweak_line_max_abs_relative_change"],
                "net_high_effective_rate_abs_relative_change": row["net_high_effective_rate_abs_relative_change"],
                "all_criteria_met": row["all_criteria_met"],
            }
    akd96 = json.loads(AKD96_SUMMARY.read_text(encoding="utf-8")) if AKD96_SUMMARY.is_file() else None
    conservation_ok = all(
        all(v <= 1e-12 for v in meta["conservation_max_relative_error"].values())
        for name, (_ds, meta) in variants.items() if name != "A_ground_baseline"
    )
    local_adf09_count = 0 if akd96 is None else int(akd96.get("adf09_availability", {}).get("local_adf09_like_count", 0))
    checks = {
        "baseline_has_two_arnold_dr_rows": len([p for p in base.processes if p.kind == "recombination" and p.recombination_mechanism == "dielectronic" and p.to_level_id == "ArI:T01"]) == 2,
        "total_flux_conserved_all_scenarios": conservation_ok,
        "three_scenarios_solved_key_conditions": all(len(snaps[n]) == len(KEY_CONDS) for n in variants),
        "allocation_sensitivity_quantified": all(len(impact[n]) == len(KEY_CONDS) for n in impact),
        "no_adf09_state_resolved_data_claimed": local_adf09_count == 0,
    }
    summary = {
        "milestone": "CR v1.3 M8-03 DR terminal-state constraints: total-flux-conserving Ar II->Ar I final-state allocation sensitivity",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "base_model": m8s["model"]["dataset_path"], "base_dataset_sha256": m8s["model"]["dataset_sha256"],
        "scenarios": {name: {"meta": meta, "process_count": len(ds.processes), "snapshot_id": ds.snapshot.snapshot_id} for name, (ds, meta) in variants.items()},
        "model_solve_seconds": seconds,
        "key_condition_impact_vs_ground_baseline": impact,
        "adf09_local_state_resolved_data_present": bool(local_adf09_count > 0),
        "akd96_reference": {"status": akd96.get("status"), "allocation_sensitivity_at_2eV": akd96.get("allocation_sensitivity_at_2eV")} if akd96 else None,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "No final-state-resolved ADF09 data exist locally or were found publicly; this study enforces total per-parent DR flux conservation and treats final-state allocation as an explicit sensitivity scenario, not measured/approved branching.",
            "Only three allocations are tested: ground ArI:T01 baseline, statistical-weight distribution over 4s T02-T05, and statistical-weight distribution over 4p T06-T15; other allocations are not excluded.",
            "Arnold 2017 per-parent total DR rates are retained; no new DR data were fabricated. All values are theoretical research candidates without experimental validation.",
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
    print(json.dumps({"run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"], "scenarios": summary["scenarios"], "solve_seconds": summary["model_solve_seconds"], "impact": summary["key_condition_impact_vs_ground_baseline"], "adf09_present": summary["adf09_local_state_resolved_data_present"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
