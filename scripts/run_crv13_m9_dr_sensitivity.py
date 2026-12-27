# ruff: noqa: E501
"""CR v1.3 M9-03 additional DR terminal sensitivity on the final M9 model.

Adds one explicitly labeled sensitivity scenario on top of M8 A/B/C: Arnold per-parent total
ArII->ArI DR flux conserved exactly, terminal flux distributed over the 490 explicit high ArI
states by statistical weight (superlevels excluded to avoid aggregated effective targets).
This is a counterfactual allocation sensitivity, not a state-resolved rate calculation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from datetime import date
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub.registry import sha256_file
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

TRACKED = ROOT / "docs/CRV13_M9_DR_SENSITIVITY_SUMMARY.json"
M9_SPD = ROOT / "docs/CRV13_M9_SPD_INTERNAL_PRIORITY_SUMMARY.json"
AKD96 = ROOT / "docs/AKD_96_DR_TOTAL_FLUX_CONSTRAINT_SUMMARY.json"
NEW_SOURCE_ID = "crv13-m9-dr-high-explicit-allocation"


def _build_high_explicit_allocation(base: AtomicKineticDataset, targets: list[str]) -> tuple[AtomicKineticDataset, dict[str, Any]]:
    levels = {lv.level_id: lv for lv in base.snapshot.levels}
    dr_rows = [p for p in base.processes if p.kind == "recombination" and p.recombination_mechanism == "dielectronic" and p.to_level_id == "ArI:T01"]
    if len(dr_rows) != 2:
        raise ValueError(f"expected 2 baseline ArII->ArI DR rows, got {len(dr_rows)}")
    weight_sum = float(sum(int(levels[t].degeneracy) for t in targets))
    if weight_sum <= 0:
        raise ValueError("empty DR target degeneracy sum")
    dr_ids = {p.process_id for p in dr_rows}
    new_procs = [p for p in base.processes if p.process_id not in dr_ids]
    conservation = {}
    for p in dr_rows:
        base_vals = np.asarray(p.values, dtype=np.float64)
        total = np.zeros(len(base_vals), dtype=np.float64)
        for t in targets:
            vals = base_vals * (float(levels[t].degeneracy) / weight_sum)
            total += vals
            new_procs.append(p.model_copy(update={
                "process_id": f"crv13_m9_dr_alloc:{p.from_level_id}->{t}",
                "to_level_id": t,
                "values": tuple(float(v) for v in vals),
                "source_id": NEW_SOURCE_ID,
            }))
        rel = float(np.max(np.abs(total - base_vals) / np.maximum(np.abs(base_vals), 1e-300)))
        conservation[p.from_level_id] = rel
    sources = list(base.snapshot.sources)
    if all(s.source_id != NEW_SOURCE_ID for s in sources):
        digest = hashlib.sha256(("crv13-m9-dr-high-explicit:" + ",".join(targets[:3]) + f":{len(targets)}").encode("utf-8")).hexdigest()
        sources.append(SourceRecord(
            source_id=NEW_SOURCE_ID, source_version="crv13-m9-dr-high-explicit-allocation-2026-12-27", access_date=date(2026, 12, 27),
            source_hash=f"sha256:{digest}", license_status=LicenseStatus.UNKNOWN,
        ))
    snapshot = base.snapshot.model_copy(update={"snapshot_id": str(base.snapshot.snapshot_id) + "-m9-dr-high-explicit", "sources": tuple(sources)})
    meta = {
        "targets": targets,
        "target_count": len(targets),
        "total_target_degeneracy": weight_sum,
        "conservation_max_relative_error": conservation,
        "note": "Arnold per-parent total DR flux conserved; statistical-weight allocation over 490 explicit high ArI states (superlevels excluded); counterfactual sensitivity only, not a state-resolved rate.",
    }
    return base.model_copy(update={"snapshot": snapshot, "processes": tuple(new_procs)}), meta


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m9_dr_sensitivity", run_id)
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    m9s = _read_json(M9_SPD)
    model_path = ROOT / m9s["model"]["dataset_path"]
    model_sha = sha256_file(model_path)
    if model_sha != m9s["model"]["dataset_sha256"]:
        raise ValueError("M9 model hash mismatch against M9-02 summary")
    base = AtomicKineticDataset.model_validate_json(model_path.read_text(encoding="utf-8"))
    low_ids = {f"ArI:T{i:02d}" for i in range(1, 16)}
    targets = [lv.level_id for lv in base.snapshot.levels if lv.species == "ArI" and lv.level_id not in low_ids and "superlevel" not in str(lv.configuration)]
    if len(targets) != 490:
        raise ValueError(f"expected 490 explicit high ArI target states, got {len(targets)}")
    variant, meta = _build_high_explicit_allocation(base, targets)
    akd96 = _read_json(AKD96) if AKD96.is_file() else {}
    local_adf09_count = int(akd96.get("adf09_availability", {}).get("local_adf09_like_count", 0))
    variants = {"A_M9_baseline": base, "D_high_explicit_stat": variant}
    all_conditions = {c["condition"]: c for c in _all_conditions()}
    snaps: dict[str, dict[str, dict[str, Any]]] = {}
    seconds: dict[str, float] = {}
    for name, dataset in variants.items():
        roles = state_roles_for_derived_dataset(base_entry, dataset)
        t0 = time.perf_counter()
        per = {}
        for cond_name in KEY_CONDS:
            cond = all_conditions[cond_name]
            per[cond_name] = _snapshot(dataset, solve_and_measure(dataset, roles=roles, mode=cond["mode"], te_eV=cond["te_eV"], ne_m3=cond["ne_m3"], total_ar_m3=TOTAL))
        snaps[name] = per
        seconds[name] = time.perf_counter() - t0
        print(f"M9-03 DR solved {name} key conditions in {seconds[name]:.1f}s", flush=True)
    impact = {}
    for cond_name in KEY_CONDS:
        cond = all_conditions[cond_name]
        row = _pair_row(snaps["A_M9_baseline"][cond_name], snaps["D_high_explicit_stat"][cond_name], "A_M9_baseline", "D_high_explicit_stat", cond)
        impact[cond_name] = {
            "fraction_delta_signed_pp": row["fraction_delta_signed_pp"],
            "charge_fraction_max_abs_change_pp": row["charge_fraction_max_abs_change_pp"],
            "visible_NIR_abs_relative_change": row["visible_NIR_abs_relative_change"],
            "main_nonweak_line_max_abs_relative_change": row["main_nonweak_line_max_abs_relative_change"],
            "net_high_effective_rate_abs_relative_change": row["net_high_effective_rate_abs_relative_change"],
            "all_criteria_met": row["all_criteria_met"],
        }
    checks = {
        "m9_model_hash_matches_m9_02": model_sha == m9s["model"]["dataset_sha256"],
        "two_arnold_dr_parent_rows_preserved_as_total": len([p for p in base.processes if p.kind == "recombination" and p.recombination_mechanism == "dielectronic" and p.to_level_id == "ArI:T01"]) == 2,
        "total_dr_flux_conserved_scenario_d": all(v <= 1e-12 for v in meta["conservation_max_relative_error"].values()),
        "scenario_d_solved_key_conditions": len(snaps["D_high_explicit_stat"]) == len(KEY_CONDS),
        "key_condition_impact_computed": len(impact) == len(KEY_CONDS),
        "superlevels_excluded_from_targets": all("superlevel" not in str(next(lv for lv in base.snapshot.levels if lv.level_id == t).configuration) for t in targets),
        "no_adf09_state_resolved_data_claimed": local_adf09_count == 0,
    }
    summary = {
        "milestone": "CR v1.3 M9-03 additional DR terminal sensitivity on final M9 explicit model",
        "date": "2026-12-27", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "base_model": m9s["model"]["dataset_path"], "base_dataset_sha256": m9s["model"]["dataset_sha256"],
        "scenario_D": meta,
        "process_count_A": len(base.processes), "process_count_D": len(variant.processes),
        "model_solve_seconds": seconds,
        "key_condition_impact_D_vs_A": impact,
        "adf09_local_state_resolved_data_present": bool(local_adf09_count > 0),
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "Scenario D is an explicitly counterfactual terminal allocation sensitivity; it does not claim state-resolved DR rates or ADF09 data.",
            "Only statistical-weight allocation over 490 explicit high ArI states (superlevels excluded) is added here; M8 B/C low 4s/4p allocations remain separate sensitivity references.",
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
    print(json.dumps({"run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"], "scenario_D": {k: v for k, v in summary["scenario_D"].items() if k != "targets"}, "impact": summary["key_condition_impact_D_vs_A"], "solve_seconds": summary["model_solve_seconds"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
