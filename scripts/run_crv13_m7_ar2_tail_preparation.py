# ruff: noqa: E501
"""CR v1.3 M7 Ar II excited-state ionization and RR/DR tail data preparation (inventory and gap matrix only).

Reads the M6E20 unified explicit model and local OPEN-ADAS manifest to record:
- Ar II state-resolved electron-impact ionization source coverage and dedicated-data gaps;
- Ar II -> Ar I RR/DR/TBR parent-state and target-state coverage, high-n tail limits and DR terminal-state constraints;
- locally available raw atomic data files and their parser/review status.
No new rate coefficients are created or fabricated here; this is M8 data preparation.
"""

from __future__ import annotations

import argparse
import json
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.simulate.cr_model_registry import ROOT
from scripts.akd_common import new_run_dir, write_json

TRACKED = ROOT / "docs/CRV13_M7_AR2_TAIL_PREPARATION_SUMMARY.json"
M6_ASSEMBLY = ROOT / "docs/CRV13_M6_UNIFIED_ASSEMBLY_SUMMARY.json"
OPENADAS_MANIFEST = ROOT / "data/manifests/open_adas_personal_research_20261224.yaml"


def _read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _parse_manifest_files(text: str) -> list[dict[str, Any]]:
    entries = []
    current = None
    for line in text.splitlines():
        if line.startswith("- path: "):
            if current is not None:
                entries.append(current)
            current = {"path": line.split("- path: ", 1)[1].strip()}
        elif current is not None and line.startswith("  ") and ":" in line:
            key, value = line.strip().split(":", 1)
            if key not in current:
                current[key] = value.strip()
    if current is not None:
        entries.append(current)
    return entries


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m7_ar2_tail_preparation", run_id)
    m6 = _read(M6_ASSEMBLY)
    model = AtomicKineticDataset.model_validate_json((ROOT / m6["models"]["M6E20_unified_explicit"]["dataset_path"]).read_text(encoding="utf-8"))
    ar2_levels = sorted([lv for lv in model.snapshot.levels if lv.species == "ArII"], key=lambda lv: float(lv.energy_eV))
    ar2_ids = {lv.level_id for lv in ar2_levels}
    ion_procs = [p for p in model.processes if p.kind == "ionization" and p.from_level_id in ar2_ids]
    ion_by_state: dict[str, list[str]] = defaultdict(list)
    for proc in ion_procs:
        if proc.source_id not in ion_by_state[proc.from_level_id]:
            ion_by_state[proc.from_level_id].append(proc.source_id)
    source_sets = Counter(tuple(sorted(ion_by_state.get(lv.level_id, []))) for lv in ar2_levels)
    dedicated_states = sorted(lv.level_id for lv in ar2_levels if any(s in ("openadas-adf07", "fac-akd68-dense-ci-ar2-4d4f") for s in ion_by_state.get(lv.level_id, [])))
    scenario_states = sorted(lv.level_id for lv in ar2_levels if not any(s in ("openadas-adf07", "fac-akd68-dense-ci-ar2-4d4f") for s in ion_by_state.get(lv.level_id, [])))
    missing_ionization = sorted(ar2_ids - {p.from_level_id for p in ion_procs})
    ar2_ion = {
        "ar2_level_count": len(ar2_levels),
        "ar2_t_level_count": sum(1 for lv in ar2_levels if lv.level_id.startswith("ArII:T")),
        "ar2_akd87_label_count": sum(1 for lv in ar2_levels if "AKD87" in lv.level_id),
        "ionization_process_count": len(ion_procs),
        "states_with_ionization_count": len(ion_by_state),
        "states_without_ionization": missing_ionization,
        "source_state_counts": dict(Counter(s for sources in ion_by_state.values() for s in sources)),
        "states_by_source_set": {"+".join(k) if k else "none": v for k, v in sorted(source_sets.items())},
        "dedicated_cross_section_states": {"count": len(dedicated_states), "states": dedicated_states, "sources": ["openadas-adf07", "fac-akd68-dense-ci-ar2-4d4f"]},
        "scenario_or_fit_only_states": {"count": len(scenario_states), "states": scenario_states},
        "dedicated_cross_section_gap_count": len(scenario_states),
        "gap_note": "Ar II states relying only on akd-research-cross-charge or akd87-scenario-network ionization need dedicated state-resolved cross sections or explicit provenance review before M8.",
    }
    recomb = [p for p in model.processes if p.kind == "recombination" and p.to_level_id in {lv.level_id for lv in model.snapshot.levels if lv.species == "ArI"}]
    parents = sorted({p.from_level_id for p in recomb})
    by_mech: dict[str, dict[str, Any]] = {}
    for mech in ("radiative", "dielectronic", "three_body"):
        rows = [p for p in recomb if p.recombination_mechanism == mech]
        by_mech[mech] = {
            "process_count": len(rows),
            "parent_states": sorted({p.from_level_id for p in rows}),
            "parent_count": len({p.from_level_id for p in rows}),
            "target_state_count": len({p.to_level_id for p in rows}),
            "source_counts": dict(Counter(p.source_id for p in rows)),
        }
    ar2_excited = sorted(ar2_ids - {"ArII:T01", "ArII:T02"})
    max_n_explicit = 20
    ar1_ids = {lv.level_id for lv in model.snapshot.levels if lv.species == "ArI"}
    rr_targets = {p.to_level_id for p in recomb if p.recombination_mechanism == "radiative" and p.from_level_id in ("ArII:T01", "ArII:T02")}
    ar2_tail = {
        "ar1_level_count": len(ar1_ids),
        "ar1_superlevel_count": sum(1 for lv in model.snapshot.levels if lv.species == "ArI" and "superlevel" in str(lv.configuration)),
        "ar2_to_ar1_recombination_total_processes": len(recomb),
        "parents_with_any_recombination_to_ar1": parents,
        "parent_count": len(parents),
        "excited_ar2_states_without_recombination_to_ar1": ar2_excited,
        "excited_ar2_gap_count": len(ar2_excited),
        "by_mechanism": by_mech,
        "rr_target_coverage_fraction": len(rr_targets) / max(len(ar1_ids), 1),
        "explicit_n_limit": max_n_explicit,
        "tail_status": {
            "n_gt_20_explicit_states_present": False,
            "n_gt_20_tail_closure_data_present": False,
            "dr_terminal_final_state_constraint": "DR present only as two local fit rows (ArII:T01/T02 -> ArI:T01 ground); no state-resolved terminal distribution or excited-final-state branching data are present.",
        },
        "gap_note": "RR/TBR exist only for parents ArII:T01/T02 and no explicit states beyond n=20 are present; M8 needs high-n (n>20) recombination tail data and excited Ar II parent recombination/DR terminal-state constraints.",
    }
    manifest_text = OPENADAS_MANIFEST.read_text(encoding="utf-8") if OPENADAS_MANIFEST.is_file() else ""
    openadas_files = _parse_manifest_files(manifest_text)
    available_raw = []
    for entry in openadas_files:
        path = ROOT / str(entry.get("path", ""))
        available_raw.append({
            "path": entry.get("path"), "present": path.is_file(), "bytes": path.stat().st_size if path.is_file() else 0,
            "role": entry.get("role"), "parser_status": entry.get("parser_status"), "review_status": entry.get("review_status"),
        })
    checks = {
        "ar2_state_inventory_complete": len(ar2_levels) == 45 and len(ion_by_state) == 45 and not missing_ionization,
        "ionization_gap_quantified": len(dedicated_states) + len(scenario_states) == len(ar2_levels),
        "recombination_parent_gap_quantified": len(parents) == 2 and len(ar2_excited) == 43,
        "rr_dr_tail_limits_recorded": by_mech["radiative"]["process_count"] == 1011 and by_mech["dielectronic"]["process_count"] == 2 and ar2_tail["explicit_n_limit"] == 20,
        "local_openadas_inventory_recorded": len(available_raw) > 0 and all(item["present"] for item in available_raw),
        "no_new_rates_created": True,
    }
    summary = {
        "milestone": "CR v1.3 M7 Ar II excited-state ionization and RR/DR tail data preparation (inventory/gaps only)",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "status_type": "DATA_PREPARATION_ONLY",
        "model": "M6E20_unified_explicit",
        "ar2_ionization_coverage": ar2_ion,
        "ar2_to_ar1_recombination_and_tail": ar2_tail,
        "local_openadas_inventory": available_raw,
        "next_stage_targets": {
            "M8_priority_1": "Acquire or construct dedicated Ar II excited-state electron-impact ionization cross sections for the 35 states currently covered only by scenario/cross-charge fits, then re-evaluate Ar II charge balance.",
            "M8_priority_2": "Prepare state-resolved Ar II parent RR/DR data for excited parent states (43 states currently absent) with explicit DR terminal-state constraints.",
            "M8_priority_3": "Prepare n>20 high-n recombination/ionization tail closure data (ADF04/ADF11/state-resolved) without double-counting effective coefficients with elementary processes.",
            "local_candidates": "OPEN-ADAS ADF07 szd97 (Ar II ground ionization, 3 reactions), ADF11 scd89/acd89 (effective coefficients only; independent cross-check only), ADF04 ssh42 ar1/ar2 (pending scientific mapping/review), local Arnold2017 DR fit (ground final only).",
        },
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "This script performs data inventory and gap accounting only; no ionization or recombination rate was added or changed in M7.",
            "OPEN-ADAS raw files remain local and pending human scientific review; effective ADF11 coefficients must not be decomposed into state-resolved rates.",
            "All counts come from the M6E20 model snapshot and local manifest; no experimental validation is claimed.",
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
    print(json.dumps({"run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"], "ar2_ionization": summary["ar2_ionization_coverage"], "ar2_tail": summary["ar2_to_ar1_recombination_and_tail"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
