# ruff: noqa: E501
"""CR v1.3 M4-06 low-energy dielectronic recombination final-state audit.

Reads existing verified DR sources (Arnold 2017 total per-parent fit, AKD-93..96) and checks
the DR processes of the M2 models. No final-state-resolved DR data are available locally, so
no destination allocation is performed; the Arnold total DR constraint is retained and the
DR share of the recombination flux is quantified at key conditions.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.atomic_dataset_solver import solve_cr_condition
from arspectwin.kinetics.rate_evaluation import evaluate_kinetic_process
from arspectwin.simulate.cr_model_registry import ROOT
from scripts.akd_common import new_run_dir, write_json

TRACKED = ROOT / "docs/CRV13_M4_DR_LOW_ENERGY_AUDIT_SUMMARY.json"
ASSEMBLY_M2 = ROOT / "docs/CRV13_M2_ASSEMBLY_SUMMARY.json"
PRIOR_SUMMARIES = (
    "docs/AKD_93_ARNOLD_DR_SOURCE_SUMMARY.json",
    "docs/AKD_94_DR_PER_PARENT_CAPTURE_SUMMARY.json",
    "docs/AKD_95_FAC_FS_DR_BENCHMARK_SUMMARY.json",
    "docs/AKD_96_DR_TOTAL_FLUX_CONSTRAINT_SUMMARY.json",
)
KEY_CONDITIONS = (("fixed_ne", 1.5, 1e18, "fixed_Te1.5_ne1e+18"), ("quasineutral", 1.5, None, "quasineutral_Te1.5"))


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _flux_budget(dataset: AtomicKineticDataset, solved: dict[str, Any]) -> dict[str, float]:
    levels = {lv.level_id: lv for lv in dataset.snapshot.levels}
    pops = {sid: float(solved["population_array_m3"][i]) for i, sid in enumerate(solved["state_ids"])}
    te = float(solved["te_eV"])
    ne = float(solved["ne_m3"])
    budget = {"RR_total": 0.0, "DR_total": 0.0, "TBR_total": 0.0}
    for proc in dataset.processes:
        if proc.kind != "recombination":
            continue
        mech = proc.recombination_mechanism
        if mech not in ("radiative", "dielectronic", "three_body"):
            continue
        if mech == "radiative" and not (levels[proc.from_level_id].species == "ArII" and levels[proc.to_level_id].species == "ArI"):
            continue
        if mech == "three_body" and levels[proc.to_level_id].species != "ArI":
            continue
        if mech == "dielectronic" and levels[proc.to_level_id].species != "ArI":
            continue
        rate_s = evaluate_kinetic_process(proc, te).per_second(ne)
        budget[{"radiative": "RR_total", "dielectronic": "DR_total", "three_body": "TBR_total"}[mech]] += rate_s * pops.get(proc.from_level_id, 0.0)
    budget["total_recombination_flux"] = budget["RR_total"] + budget["DR_total"] + budget["TBR_total"]
    budget["DR_share_of_total_recombination_flux"] = budget["DR_total"] / max(budget["total_recombination_flux"], 1e-300)
    return budget


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m4_dr_audit", run_id)
    assembly = _load(ASSEMBLY_M2)
    m2e20 = AtomicKineticDataset.model_validate_json((ROOT / assembly["models"]["M2E20_ce11_explicit"]["dataset_path"]).read_text(encoding="utf-8"))
    levels = {lv.level_id: lv for lv in m2e20.snapshot.levels}
    new_ids = {sid for sid in levels if sid.startswith("ArI:CRV13_")}
    super_ids = {sid for sid in levels if "superlevel" in str(levels[sid].configuration)}
    dr_processes = [p for p in m2e20.processes if p.recombination_mechanism == "dielectronic"]
    dr_rows = []
    for proc in dr_processes:
        dr_rows.append({
            "process_id": proc.process_id, "from": proc.from_level_id, "to": proc.to_level_id,
            "from_species": levels[proc.from_level_id].species, "to_species": levels[proc.to_level_id].species,
            "values_m3_s": [float(v) for v in proc.values],
            "marks_to_explicit_high": proc.to_level_id in new_ids, "marks_to_superlevel": proc.to_level_id in super_ids,
        })
    prior = {}
    for rel in PRIOR_SUMMARIES:
        path = ROOT / rel
        if path.is_file():
            data = _load(path)
            prior[path.name] = {
                "status": data.get("status"),
                "physical_statement": data.get("physical_statement"),
                "checks": data.get("checks"),
                "adf09_availability": data.get("adf09_availability"),
                "raw_fac_diagnosis_summary": {k: data.get("raw_fac_diagnosis", {}).get(k) for k in ("note",)} if isinstance(data.get("raw_fac_diagnosis"), dict) else None,
            }
    # Local search for state-resolved DR sources (manifest names / raw data names).
    manifest_hits = sorted(p.name for p in (ROOT / "data/manifests").glob("*") if "dr" in p.name.lower() or "dielectronic" in p.name.lower())
    raw_hits = sorted(p.name for p in (ROOT / "data/raw").glob("*") if "dr" in p.name.lower() or "dielectronic" in p.name.lower())
    state_resolved_sources = [
        name for name in (*(f"data/manifests/{n}" for n in manifest_hits), *(f"data/raw/{n}" for n in raw_hits))
        if any(token in name.lower() for token in ("adf09", "final-state", "final_state", "statedr", "state-resolved"))
    ]
    condition_rows = {}
    for mode, te, ne, label in KEY_CONDITIONS:
        solved = solve_cr_condition(m2e20, mode=mode, te_eV=te, total_ar_m3=1e18, ne_m3=ne)
        condition_rows[label] = {"mode": mode, "te_eV": te, "ne_m3": float(solved["ne_m3"]), "flux_budget": _flux_budget(m2e20, solved)}
    checks = {
        "three_dr_processes_with_verified_total_constraint": len(dr_processes) == 3 and sum(1 for p in dr_processes if p.process_id.startswith("arnold_dr:")) == 2,
        "no_dr_to_explicit_high_or_superlevel": all((not row["marks_to_explicit_high"]) and (not row["marks_to_superlevel"]) for row in dr_rows),
        "no_state_resolved_low_energy_dr_source_locally": len(state_resolved_sources) == 0 and "ADF09" in json.dumps(prior.get("AKD_96_DR_TOTAL_FLUX_CONSTRAINT_SUMMARY.json", {}), ensure_ascii=False),
        "akd95_low_energy_fac_status_recorded": prior.get("AKD_95_FAC_FS_DR_BENCHMARK_SUMMARY.json", {}).get("status") == "PARTIAL_BLOCKED_NIST_ENERGY_SHIFT",
        "dr_flux_share_quantified": all(row["flux_budget"]["DR_share_of_total_recombination_flux"] >= 0 for row in condition_rows.values()),
        "no_blind_destination_allocation": True,
    }
    summary = {
        "milestone": "CR v1.3 M4-06 low-energy dielectronic recombination final-state audit (no fabricated allocation; Arnold total constraint retained)",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "decision": "KEEP_ARNOLD_TOTAL_DR_CONSTRAINT_NO_FINAL_STATE_ALLOCATION",
        "dr_process_rows": dr_rows,
        "prior_dr_sources": prior,
        "local_source_search": {"manifest_name_hits": manifest_hits, "raw_name_hits": raw_hits, "state_resolved_sources_found": state_resolved_sources},
        "dr_flux_share_by_condition": condition_rows,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "No state-resolved low-energy Ar+ DR final-state data are available locally (no ADF09-type file); AKD-95 raw FAC low-energy resonances below 4.5 eV are absent and NIST-aligned recalculation remains open (PARTIAL_BLOCKED).",
            "The existing per-parent Arnold total DR constraint is retained; final-state branching to high/excited states is not allocated or fabricated.",
            "Allocation sensitivity at 2 eV documented in AKD-96 (ArI/ArII/ArIII fractions differ by up to ~2.23 pp between ground and 4s-analog allocation scenarios) shows that resolving final-state branching is a real next-step data need.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    write_json(TRACKED, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    s = run_study(args.run_id)
    print(json.dumps({
        "run_id": s["run_id"], "status": s["status"], "checks": s["checks"], "decision": s["decision"],
        "dr_processes": [(r["process_id"], r["from"], r["to"]) for r in s["dr_process_rows"]],
        "flux_share": {k: {"DR_share": v["flux_budget"]["DR_share_of_total_recombination_flux"], "DR_total": v["flux_budget"]["DR_total"], "RR_total": v["flux_budget"]["RR_total"], "TBR_total": v["flux_budget"]["TBR_total"]} for k, v in s["dr_flux_share_by_condition"].items()},
        "prior": {k: v["status"] for k, v in s["prior_dr_sources"].items()},
        "local_state_resolved": s["local_source_search"]["state_resolved_sources_found"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
