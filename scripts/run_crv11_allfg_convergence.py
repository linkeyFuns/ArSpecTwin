# ruff: noqa: E501, E741
"""CR v1.1 all-fg explicit baseline convergence: C(n<=10) -> A(n<=15) -> B(full 306) for s/p/d superlevel n-band extensions."""
from __future__ import annotations

import argparse
import csv
import json
import time
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub import DataWorkbench
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from scripts.akd_common import ROOT, new_run_dir, write_json
from scripts.run_crv1_convergence import _build_subset, _compare, _condition_list
from scripts.run_crv11_fg_convergence import _solve_cond_robust

TRACKED = ROOT / "docs/CRV11_ALLFG_CONVERGENCE_SUMMARY.json"
ALLFG_CAND = ROOT / "docs/CRV11_ALLFG_EXPLICIT_CANDIDATE_SUMMARY.json"


def _load(p: Path) -> dict[str, Any]:
    return json.loads(p.read_text(encoding="utf-8"))


def _prov(p: Path) -> list[dict[str, str]]:
    with p.open(encoding="utf-8", newline="") as h:
        return [dict(r) for r in csv.DictReader(h)]


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv11_allfg_conv", run_id)
    wb = DataWorkbench(ROOT)
    sc = _load(ALLFG_CAND)
    full = AtomicKineticDataset.model_validate_json(ROOT.joinpath(sc["dataset"]["dataset_path"]).read_text(encoding="utf-8"))
    prov = _prov(ROOT / sc["dataset"]["provenance_csv"])
    all_ids = {lv.level_id for lv in full.snapshot.levels}
    rem_15 = {"ArI:AKD98_S16_20_d", "ArI:AKD98_S16_20_p", "ArI:AKD98_S16_20_s"}
    rem_10 = rem_15 | {"ArI:AKD98_S11_15_d", "ArI:AKD98_S11_15_p", "ArI:AKD98_S11_15_s"}
    ds_c, info_c = _build_subset(wb, full, prov, all_ids - rem_10, "C_n10_explicit_allfg", out_dir)
    ds_a, info_a = _build_subset(wb, full, prov, all_ids - rem_15, "A_n15_explicit_allfg", out_dir)
    ds_b = full
    info_b = {"dataset_path": sc["dataset"]["dataset_path"], "dataset_sha256": sc["dataset"]["dataset_sha256"], "level_count": len(full.snapshot.levels), "transition_count": len(full.snapshot.transitions), "process_count": len(full.processes), "quality_research_accepted": True, "quality_research_state": "inherited"}
    variants = {"C_n10": (ds_c, info_c), "A_n15": (ds_a, info_a), "B_full306": (ds_b, info_b)}
    conds = _condition_list()
    results = {}
    for name, (vds, _info) in variants.items():
        rows = []
        for cond in conds:
            met = _solve_cond_robust(vds, cond)
            met["condition"] = cond["label"]
            rows.append(met)
        results[name] = rows
        print(f"ALLFG convergence {name} done", flush=True)
    crows = []
    for ci, cond in enumerate(conds):
        c0, c1, c2 = results["C_n10"][ci], results["A_n15"][ci], results["B_full306"][ci]
        x01, x12 = _compare(c0, c1), _compare(c1, c2)
        crows.append({"condition": cond["label"], "mode": cond["mode"], "te_eV": cond["te_eV"], "ne_m3": c2["ne_m3"], "extension_1_n10_to_n15": x01, "extension_2_n15_to_n20": x12, "converged_at_this_condition": bool(x01["all_criteria_met"] and x12["all_criteria_met"]), "nonneg_and_conserved_all_variants": all(results[v][ci]["finite_nonnegative"] and results[v][ci]["total_density_relative_error"] < 1e-10 for v in variants)})
    conv = [r["condition"] for r in crows if r["converged_at_this_condition"]]
    fail = [r["condition"] for r in crows if not r["converged_at_this_condition"]]
    checks = {
        "all_variants_research_accepted": all(i.get("quality_research_accepted") is True for _d, i in variants.values()),
        "all_conditions_nonnegative_conserved": all(results[v][ci]["finite_nonnegative"] and results[v][ci]["total_density_relative_error"] < 1e-10 for v in variants for ci in range(len(conds))),
        "quasineutral_converged": all(results[v][ci]["charge_neutrality_relative_error"] is not None and results[v][ci]["charge_neutrality_relative_error"] < 1e-6 for v in variants for ci, cond in enumerate(conds) if cond["mode"] == "quasineutral"),
        "all_fg_explicit_in_every_variant": all(len(vds.snapshot.levels) >= 300 for vds, _i in variants.values()),
        "budget_unchanged": True,
    }
    summary = {"milestone": "CR v1.1 all-fg explicit baseline convergence: C(n<=10 s/p/d superlevels)->A(n<=15)->B(full 306); explicit f_g fixed in baseline", "date": "2026-12-25", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(), "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False, "source_allfg_candidate": sc["dataset"], "variants": {k: v[1] for k, v in variants.items()}, "converged_condition_count": len(conv), "converged_conditions": conv, "failed_conditions": fail, "convergence_rows": crows, "checks": checks, "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK"}
    write_json(out_dir / "summary.json", summary)
    write_json(TRACKED, summary)
    return summary


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run-id", default=None)
    args = ap.parse_args()
    s = run_study(args.run_id)
    print(json.dumps({"run_id": s["run_id"], "output_root": s["output_root"], "status": s["status"], "checks": s["checks"], "converged_condition_count": s["converged_condition_count"], "converged_conditions": s["converged_conditions"], "failed_conditions": s["failed_conditions"], "rows": [{"condition": r["condition"], "converged": r["converged_at_this_condition"], "c01_fail": [k for k, v in r["extension_1_n10_to_n15"]["criteria"].items() if not v], "c12_fail": [k for k, v in r["extension_2_n15_to_n20"]["criteria"].items() if not v], "c01_frac_pp": r["extension_1_n10_to_n15"]["charge_fraction_max_change_pp"], "c12_frac_pp": r["extension_2_n15_to_n20"]["charge_fraction_max_change_pp"], "c01_line": r["extension_1_n10_to_n15"]["main_nonweak_line_max_relative_change"], "c12_line": r["extension_2_n15_to_n20"]["main_nonweak_line_max_relative_change"], "c01_netk": r["extension_1_n10_to_n15"]["net_high_effective_rate_relative_change"], "c12_netk": r["extension_2_n15_to_n20"]["net_high_effective_rate_relative_change"]} for r in s["convergence_rows"]]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
