# ruff: noqa: E501
"""CR v1.3 M5-03 recombination/DR flux audit on the M4 high-high CE models.

Recomputes recombination flux on M5E20_hh_explicit (and M5R20_hh_reduced for reference), split by
mechanism and species transition (ArII->ArI vs ArIII->ArII), including the ArIII->ArII DR channel
that earlier ArI-final-only budgets omitted. No state-resolved low-energy DR data are available,
so the Arnold per-parent total constraint is retained and no final-state allocation is fabricated.
"""

from __future__ import annotations

import argparse
import json
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.atomic_dataset_solver import solve_cr_condition
from arspectwin.kinetics.rate_evaluation import evaluate_kinetic_process
from arspectwin.simulate.cr_model_registry import ROOT
from scripts.akd_common import new_run_dir, write_json

TRACKED = ROOT / "docs/CRV13_M5_DR_AUDIT_M4_SUMMARY.json"
M4_ASSEMBLY = ROOT / "docs/CRV13_M5_CORRECTED_ASSEMBLY_SUMMARY.json"
M2_ASSEMBLY = ROOT / "docs/CRV13_M2_ASSEMBLY_SUMMARY.json"
M4_DR_SUMMARY = ROOT / "docs/CRV13_M4_DR_LOW_ENERGY_AUDIT_SUMMARY.json"
PRIOR_SUMMARIES = (
    "docs/AKD_93_ARNOLD_DR_SOURCE_SUMMARY.json",
    "docs/AKD_94_DR_PER_PARENT_CAPTURE_SUMMARY.json",
    "docs/AKD_95_FAC_FS_DR_BENCHMARK_SUMMARY.json",
    "docs/AKD_96_DR_TOTAL_FLUX_CONSTRAINT_SUMMARY.json",
)
KEY_CONDITIONS = (("fixed_ne", 1.5, 1e18, "fixed_Te1.5_ne1e+18"), ("quasineutral", 1.5, None, "quasineutral_Te1.5"))
DECISION = "KEEP_ARNOLD_TOTAL_DR_CONSTRAINT_NO_FINAL_STATE_ALLOCATION"


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _dest_class(level_id: str, levels: dict[str, Any]) -> str:
    lv = levels[level_id]
    if "superlevel" in str(lv.configuration):
        return "superlevel"
    if level_id.endswith(":T01"):
        return "ground"
    if ":T" in level_id and int(level_id[-2:]) <= 15:
        return "low_excited"
    return "high_explicit"


def _recombination_audit(dataset: AtomicKineticDataset, solved: dict[str, Any]) -> dict[str, Any]:
    levels = {lv.level_id: lv for lv in dataset.snapshot.levels}
    pops = {sid: float(solved["population_array_m3"][i]) for i, sid in enumerate(solved["state_ids"])}
    te, ne = float(solved["te_eV"]), float(solved["ne_m3"])
    by_mech_species: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    by_mech_dest: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    dr_rows = []
    for proc in dataset.processes:
        if proc.kind != "recombination":
            continue
        mech = proc.recombination_mechanism
        if mech not in ("radiative", "dielectronic", "three_body"):
            continue
        mech_key = {"radiative": "RR", "dielectronic": "DR", "three_body": "TBR"}[mech]
        frm_species = str(levels[proc.from_level_id].species)
        to_species = str(levels[proc.to_level_id].species)
        pair = f"{frm_species}->{to_species}"
        flux = evaluate_kinetic_process(proc, te).per_second(ne) * pops.get(proc.from_level_id, 0.0)
        by_mech_species[mech_key][pair] += flux
        by_mech_dest[mech_key][_dest_class(proc.to_level_id, levels)] += flux
        if mech == "dielectronic":
            dr_rows.append({
                "process_id": proc.process_id, "from": proc.from_level_id, "to": proc.to_level_id,
                "species_transition": pair, "destination_class": _dest_class(proc.to_level_id, levels),
                "flux_m-3_s-1": flux,
            })
    mech_totals = {mech: float(sum(counts.values())) for mech, counts in by_mech_species.items()}
    for mech in ("RR", "DR", "TBR"):
        mech_totals.setdefault(mech, 0.0)
    total = sum(mech_totals.values())
    dr_pairs = {pair: float(value) for pair, value in by_mech_species["DR"].items()}
    return {
        "by_mechanism_species": {mech: dict(counts) for mech, counts in sorted(by_mech_species.items())},
        "by_mechanism_destination_class": {mech: dict(counts) for mech, counts in sorted(by_mech_dest.items())},
        "mechanism_totals": mech_totals,
        "total_recombination_flux": total,
        "DR_by_species_transition": dr_pairs,
        "DR_ArII_to_ArI_flux": float(sum(v for k, v in dr_pairs.items() if k.startswith("ArII->"))),
        "DR_ArIII_to_ArII_flux": float(sum(v for k, v in dr_pairs.items() if k.startswith("ArIII->"))),
        "DR_share_of_total_recombination_flux": mech_totals["DR"] / max(total, 1e-300),
        "DR_ArII_to_ArI_share_of_total_recombination_flux": float(sum(v for k, v in dr_pairs.items() if k.startswith("ArII->"))) / max(total, 1e-300),
        "DR_ArIII_to_ArII_share_of_total_recombination_flux": float(sum(v for k, v in dr_pairs.items() if k.startswith("ArIII->"))) / max(total, 1e-300),
        "DR_process_rows": dr_rows,
        "scope": "all recombination mechanisms and final species, split by species transition and destination class",
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m5_dr_audit_m4", run_id)
    m4_summary = _load(M4_ASSEMBLY)
    m2_summary = _load(M2_ASSEMBLY)

    def ds_from(summary: dict[str, Any], key: str) -> AtomicKineticDataset:
        return AtomicKineticDataset.model_validate_json((ROOT / summary["models"][key]["dataset_path"]).read_text(encoding="utf-8"))

    models = {
        "M5E20_hh_explicit": ds_from(m4_summary, "M5E20_hh_explicit"),
        "M5R20_hh_reduced": ds_from(m4_summary, "M5R20_hh_reduced"),
        "M2E20_ce11_explicit": ds_from(m2_summary, "M2E20_ce11_explicit"),
    }
    dr_info = {}
    for name, ds in models.items():
        levels = {lv.level_id: lv for lv in ds.snapshot.levels}
        new_ids = {sid for sid in levels if sid.startswith("ArI:CRV13_")}
        super_ids = {sid for sid in levels if "superlevel" in str(levels[sid].configuration)}
        dr_procs = [p for p in ds.processes if p.recombination_mechanism == "dielectronic"]
        dr_info[name] = {
            "dr_process_count": len(dr_procs),
            "dr_species_transition_counts": {
                "ArII->ArI": sum(1 for p in dr_procs if levels[p.from_level_id].species == "ArII" and levels[p.to_level_id].species == "ArI"),
                "ArIII->ArII": sum(1 for p in dr_procs if levels[p.from_level_id].species == "ArIII" and levels[p.to_level_id].species == "ArII"),
                "other": sum(1 for p in dr_procs if not ((levels[p.from_level_id].species == "ArII" and levels[p.to_level_id].species == "ArI") or (levels[p.from_level_id].species == "ArIII" and levels[p.to_level_id].species == "ArII"))),
            },
            "dr_rows": [
                {
                    "process_id": p.process_id, "from": p.from_level_id, "to": p.to_level_id,
                    "from_species": levels[p.from_level_id].species, "to_species": levels[p.to_level_id].species,
                    "marks_to_explicit_high": p.to_level_id in new_ids, "marks_to_superlevel": p.to_level_id in super_ids,
                }
                for p in dr_procs
            ],
            "dr_to_explicit_high_or_superlevel_count": sum(1 for p in dr_procs if p.to_level_id in new_ids or p.to_level_id in super_ids),
        }
    condition_rows: dict[str, dict[str, Any]] = {}
    for name, ds in models.items():
        per = {}
        for mode, te, ne, label in KEY_CONDITIONS:
            solved = solve_cr_condition(ds, mode=mode, te_eV=te, total_ar_m3=1e18, ne_m3=ne)
            audit = _recombination_audit(ds, solved)
            per[label] = {"mode": mode, "te_eV": te, "ne_m3": float(solved["ne_m3"]), "recombination_audit": audit}
        condition_rows[name] = per
    prior = {}
    for rel in PRIOR_SUMMARIES:
        path = ROOT / rel
        if path.is_file():
            data = _load(path)
            prior[path.name] = {"status": data.get("status"), "physical_statement": data.get("physical_statement")}
    manifest_hits = sorted(p.name for p in (ROOT / "data/manifests").glob("*") if "dr" in p.name.lower() or "dielectronic" in p.name.lower())
    raw_hits = sorted(p.name for p in (ROOT / "data/raw").glob("*") if "dr" in p.name.lower() or "dielectronic" in p.name.lower())
    state_resolved_sources = [
        name for name in (*(f"data/manifests/{n}" for n in manifest_hits), *(f"data/raw/{n}" for n in raw_hits))
        if any(token in name.lower() for token in ("adf09", "final-state", "final_state", "statedr", "state-resolved"))
    ]
    previous = _load(M4_DR_SUMMARY) if M4_DR_SUMMARY.is_file() else None
    previous_comparison = None
    if previous is not None:
        previous_comparison = {
            "m4_audit_dr_total": {c: previous["dr_flux_share_by_condition"][c]["flux_budget"]["DR_total"] for c in previous["dr_flux_share_by_condition"]},
            "m5_m4_model_dr_total": {c: condition_rows["M5E20_hh_explicit"][c]["recombination_audit"]["mechanism_totals"]["DR"] for c in condition_rows["M5E20_hh_explicit"]},
            "note": "M4 audit used M2E20 (all mechanisms/species); M5 recomputes on M4E20 and separately reports ArII->ArI and ArIII->ArII channels.",
        }
    m4_fixed = condition_rows["M5E20_hh_explicit"]["fixed_Te1.5_ne1e+18"]["recombination_audit"]
    m4_quasi = condition_rows["M5E20_hh_explicit"]["quasineutral_Te1.5"]["recombination_audit"]
    checks = {
        "m4_models_have_three_dr_processes": dr_info["M5E20_hh_explicit"]["dr_process_count"] == 3 and dr_info["M5R20_hh_reduced"]["dr_process_count"] == 3,
        "dr_species_split_recorded": dr_info["M5E20_hh_explicit"]["dr_species_transition_counts"]["ArII->ArI"] == 2 and dr_info["M5E20_hh_explicit"]["dr_species_transition_counts"]["ArIII->ArII"] == 1,
        "no_dr_to_explicit_high_or_superlevel": all(item["dr_to_explicit_high_or_superlevel_count"] == 0 for item in dr_info.values()),
        "no_state_resolved_low_energy_dr_source_locally": len(state_resolved_sources) == 0,
        "species_breakdown_sums_to_total": all(
            abs(sum(audit["DR_by_species_transition"].values()) - audit["mechanism_totals"]["DR"]) < 1e-12 * max(audit["mechanism_totals"]["DR"], 1e-300)
            and abs(sum(audit["mechanism_totals"].values()) - audit["total_recombination_flux"]) < 1e-12 * max(audit["total_recombination_flux"], 1e-300)
            for per in condition_rows.values() for audit in (per[c]["recombination_audit"] for c in per)
        ),
        "dr_both_species_channels_nonzero_on_m4": m4_fixed["DR_ArII_to_ArI_flux"] > 0 and m4_fixed["DR_ArIII_to_ArII_flux"] > 0 and m4_quasi["DR_ArII_to_ArI_flux"] > 0 and m4_quasi["DR_ArIII_to_ArII_flux"] > 0,
        "akd95_low_energy_fac_status_recorded": prior.get("AKD_95_FAC_FS_DR_BENCHMARK_SUMMARY.json", {}).get("status") == "PARTIAL_BLOCKED_NIST_ENERGY_SHIFT",
        "dr_flux_share_quantified": all(0 <= per[c]["recombination_audit"]["DR_share_of_total_recombination_flux"] < 0.1 for per in condition_rows.values() for c in per),
    }
    summary = {
        "milestone": "CR v1.3 M5-03 recombination/DR flux audit on M4 models with ArII->ArI vs ArIII->ArII species breakdown",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "decision": DECISION,
        "models_sha256": {"M5E20_hh_explicit": m4_summary["models"]["M5E20_hh_explicit"]["dataset_sha256"], "M5R20_hh_reduced": m4_summary["models"]["M5R20_hh_reduced"]["dataset_sha256"], "M2E20_ce11_explicit": m2_summary["models"]["M2E20_ce11_explicit"]["dataset_sha256"]},
        "dr_process_summary_by_model": dr_info,
        "prior_dr_sources": prior,
        "local_source_search": {"manifest_name_hits": manifest_hits, "raw_name_hits": raw_hits, "state_resolved_sources_found": state_resolved_sources},
        "recombination_audit_by_model_condition": condition_rows,
        "m4_audit_vs_m5_model_basis": previous_comparison,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "No state-resolved low-energy Ar+ DR final-state data are available locally (no ADF09-type file); AKD-95 low-energy FAC resonances below 4.5 eV are absent and NIST-aligned recalculation remains open (PARTIAL_BLOCKED).",
            "The existing per-parent Arnold total DR constraint is retained; final-state branching to high/excited states is not allocated or fabricated.",
            "Flux budgets now include all recombination mechanisms and final species on the M4 high-high CE models; DR ArII->ArI and ArIII->ArII channels are reported separately.",
            "All results are theoretical research candidates; no experimental validation.",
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
    compact = {}
    for name, per in summary["recombination_audit_by_model_condition"].items():
        compact[name] = {}
        for cond, row in per.items():
            a = row["recombination_audit"]
            compact[name][cond] = {
                "DR_total": a["mechanism_totals"]["DR"],
                "DR_ArII_to_ArI": a["DR_ArII_to_ArI_flux"],
                "DR_ArIII_to_ArII": a["DR_ArIII_to_ArII_flux"],
                "DR_share": a["DR_share_of_total_recombination_flux"],
                "RR_ArII_to_ArI": a["by_mechanism_species"].get("RR", {}).get("ArII->ArI"),
                "RR_ArIII_to_ArII": a["by_mechanism_species"].get("RR", {}).get("ArIII->ArII"),
                "TBR_ArII_to_ArI": a["by_mechanism_species"].get("TBR", {}).get("ArII->ArI"),
                "TBR_ArIII_to_ArII": a["by_mechanism_species"].get("TBR", {}).get("ArIII->ArII"),
            }
    print(json.dumps({"run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"], "decision": summary["decision"], "compact": compact}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
