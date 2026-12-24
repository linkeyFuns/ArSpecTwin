# ruff: noqa: E501
"""AKD-63: key levels/radiative network for Ar II 487.99 nm upper state, 4p 2D*/2P* candidates and explicit gaps."""

from __future__ import annotations

import argparse
import csv
import json
import math
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from scripts.akd_common import ROOT, new_run_dir, sha256_file, write_csv, write_json
from scripts.akd_open_adas_research import parse_adf04_research
from scripts.run_akd19_23_cr_full_research import OPEN_ADAS_MANIFEST, _load_yaml
from scripts.run_akd31_38_science_convergence import _load_model_context
from scripts.run_akd44_ar2_4p2d5p import NEW_STATE_ID, _build_54state_scenario

TRACKED_SUMMARY = ROOT / "docs/AKD_63_KEY_LEVELS_RADIATIVE_NETWORK_SUMMARY.json"
AKD19_SUMMARY = ROOT / "docs/AKD_19_23_CR_FULL_SUMMARY.json"
NIST_AR2_RAW = ROOT / "data/raw/nist_asd_ArII_vacuum_20261211.tsv"
FAC_AR2_LEV = ROOT / "outputs/akd01-akd07/fac/akd33/ar2/ar2_ci/ar2_ci.lev"
NIST_ENERGY_2D5P = 19.680048951
ADF_INDEX_2D5P = 35
ADF_ENERGY_2D5P = 19.114805468332197
CRITICAL_MISSING_A = 10
CRITICAL_CONFLICTS = 10


def _j_value(text: str) -> float:
    text = str(text).strip()
    if "/" in text:
        num, den = text.split("/", 1)
        return float(num) / float(den)
    return float(text)


def _read_csv(path: Path, delimiter: str = ",") -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream, delimiter=delimiter))


def _nist_4p_2d2p_states(states: list[dict[str, Any]]) -> dict[str, Any]:
    rows = _read_csv(NIST_AR2_RAW, delimiter="	")
    target_index = {
        (s["nist_conf"], s["nist_term"], s["nist_j"]): s["target_state_id"]
        for s in states if s["species"] == "ArII"
    }
    unique: dict[tuple[str, str, str, float], dict[str, Any]] = {}
    for row in rows:
        for prefix, energy_key in (("i", "Ei(eV)"), ("k", "Ek(eV)")):
            conf = (row.get(f"conf_{prefix}") or "").strip()
            term = (row.get(f"term_{prefix}") or "").strip()
            j = (row.get(f"J_{prefix}") or "").strip()
            energy_text = (row.get(energy_key) or "").strip()
            if conf != "3s2.3p4.(3P).4p" or term not in ("2D*", "2P*") or not energy_text:
                continue
            energy = float(energy_text)
            key = (conf, term, j, round(energy, 6))
            unique[key] = {
                "nist_conf": conf,
                "nist_term": term,
                "nist_j": j,
                "nist_energy_eV": energy,
                "in_baseline_target": target_index.get((conf, term, j)),
            }
    # Enrich with ADF04 same-J/orbital candidates (no nearest-energy assignment).
    manifest = _load_yaml(OPEN_ADAS_MANIFEST)
    entry = next(item for item in manifest["files"] if item["filename"] == "ssh42_cs_ic_ar1.dat")
    path = ROOT / entry["path"]
    adf = parse_adf04_research(
        path.read_text(encoding="utf-8", errors="replace"),
        filename=path.name,
        source_sha256=str(entry["sha256"]),
    )
    adf_rows = []
    for level in adf.levels:
        if "3p4" in str(level.raw_state) and "4p1" in str(level.raw_state) and int(level.multiplicity) == 2 and int(level.orbital_l) in (1, 2):
            adf_rows.append(level)
    result_rows = []
    for item in sorted(unique.values(), key=lambda r: (r["nist_term"], _j_value(r["nist_j"]), r["nist_energy_eV"])):
        l_value = 2 if item["nist_term"] == "2D*" else 1
        candidates = [
            {
                "adf_index": level.index,
                "adf_energy_eV": level.excitation_energy_eV,
                "adf_j": level.last_coupling_value,
                "energy_difference_adf_minus_nist_eV": level.excitation_energy_eV - item["nist_energy_eV"],
            }
            for level in adf_rows
            if int(level.orbital_l) == l_value and abs(float(level.last_coupling_value) - _j_value(item["nist_j"])) < 1e-6
        ]
        result_rows.append({
            **item,
            "adf_candidate_count": len(candidates),
            "adf_candidates": candidates,
            "classification": "manual_candidate_pending_human_review" if item["nist_term"] == "2D*" and item["nist_j"] == "5/2" else "unverified_missing_candidate",
        })
    return {"rows": result_rows, "count": len(result_rows), "adf_manifest": entry["filename"], "adf_sha256": sha256_file(path)}


def _fac_candidates_for_t34() -> dict[str, Any]:
    from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels

    levels = parse_fac_levels(FAC_AR2_LEV)
    candidates = []
    for level in levels:
        if str(level["configuration"]).replace(".", "") == "3p44p1" and int(level["two_j"]) == 5:
            candidates.append({
                "fac_index": int(level["index"]),
                "fac_two_j": int(level["two_j"]),
                "fac_energy_eV": float(level["energy_eV"]),
                "fac_tail": level.get("tail", ""),
                "energy_difference_fac_minus_nist_eV": float(level["energy_eV"]) - NIST_ENERGY_2D5P,
                "energy_difference_fac_minus_adf35_eV": float(level["energy_eV"]) - ADF_ENERGY_2D5P,
            })
    nearest_nist = min(candidates, key=lambda row: abs(row["energy_difference_fac_minus_nist_eV"])) if candidates else None
    nearest_adf = min(candidates, key=lambda row: abs(row["energy_difference_fac_minus_adf35_eV"])) if candidates else None
    return {
        "fac_source": FAC_AR2_LEV.relative_to(ROOT).as_posix(),
        "fac_sha256": sha256_file(FAC_AR2_LEV),
        "config_3p4_4p1_2J5_candidates": candidates,
        "nearest_to_nist_candidate": nearest_nist,
        "nearest_to_adf35_candidate": nearest_adf,
        "conclusion": "No unique FAC 4p 2D* 5/2 identity can be assigned from configuration+2J alone because five 2J=5 levels exist; FAC candidate energies are systematically offset and require LS/core-resolved wavefunction evidence. Cross-check only; no fabricated FAC mapping.",
    }


def _nist_incoming_lines_to_t34(states: list[dict[str, Any]]) -> dict[str, Any]:
    rows = _read_csv(NIST_AR2_RAW, delimiter="	")
    target_index = {
        (s["nist_conf"], s["nist_term"], s["nist_j"]): s["target_state_id"]
        for s in states if s["species"] == "ArII"
    }
    incoming = []
    for row in rows:
        if not (
            (row.get("conf_i") or "").strip() == "3s2.3p4.(3P).4p"
            and (row.get("term_i") or "").strip() == "2D*"
            and (row.get("J_i") or "").strip() == "5/2"
        ):
            continue
        upper_key = (
            (row.get("conf_k") or "").strip(),
            (row.get("term_k") or "").strip(),
            (row.get("J_k") or "").strip(),
        )
        aki_text = (row.get("Aki(s^-1)") or "").strip()
        aki = float(aki_text) if aki_text else None
        incoming.append({
            "wavelength_vacuum_nm": float(row["obs_wl_vac(nm)"]) if row.get("obs_wl_vac(nm)") else None,
            "aki_s-1": aki,
            "upper_conf": upper_key[0],
            "upper_term": upper_key[1],
            "upper_j": upper_key[2],
            "upper_target_state": target_index.get(upper_key),
            "missing_from_baseline_target": upper_key not in target_index,
        })
    strong = sorted([row for row in incoming if row["aki_s-1"]], key=lambda row: -row["aki_s-1"])
    return {
        "total_nist_lines_with_t34_lower": len(incoming),
        "upper_states_present_in_baseline_target": sum(1 for row in incoming if row["upper_target_state"]),
        "scored_incoming_lines": len(strong),
        "strongest_incoming_lines": strong[:12],
        "missing_upper_configurations": sorted({f"{row['upper_conf']} {row['upper_term']} J={row['upper_j']}" for row in incoming if row["missing_from_baseline_target"]})[:20],
        "note": "All NIST lines with 4p 2D* 5/2 as lower state have upper states missing from the 53-state baseline; therefore radiative entry to T34 is explicitly absent and must be restored with additional cascade states before formal recommendation.",
    }


def _channel_analysis(states, target_by_id_ext, processes_base, processes_ext) -> dict[str, Any]:
    new_processes = processes_ext[len(processes_base):]
    by_kind = Counter(p["kind"] for p in new_processes)
    t34_processes = [p for p in new_processes if NEW_STATE_ID in (p["from_state"], p["to_state"])]
    excitation = {(p["from_state"], p["to_state"]): p for p in t34_processes if p["kind"] == "excitation"}
    deexcitation = {(p["from_state"], p["to_state"]): p for p in t34_processes if p["kind"] == "deexcitation"}
    excitation_into = [p for p in t34_processes if p["kind"] == "excitation" and p["to_state"] == NEW_STATE_ID]
    excitation_out = [p for p in t34_processes if p["kind"] == "excitation" and p["from_state"] == NEW_STATE_ID]
    deexcitation_out = [p for p in t34_processes if p["kind"] == "deexcitation" and p["from_state"] == NEW_STATE_ID]
    deexcitation_into = [p for p in t34_processes if p["kind"] == "deexcitation" and p["to_state"] == NEW_STATE_ID]
    rad_out = [p for p in t34_processes if p["kind"] == "radiative" and p["from_state"] == NEW_STATE_ID]
    rad_in = [p for p in t34_processes if p["kind"] == "radiative" and p["to_state"] == NEW_STATE_ID]
    ionization_out = [p for p in t34_processes if p["kind"] == "ionization" and p["from_state"] == NEW_STATE_ID]
    tbr_in = [p for p in t34_processes if p["kind"] == "recombination" and p["to_state"] == NEW_STATE_ID]
    coll_pairs = sum(1 for (lo, hi) in excitation if (hi, lo) in deexcitation)
    ion_ids = {p["process_id"] for p in ionization_out}
    tbr_ids = set()
    for p in tbr_in:
        parts = p["process_id"].split("->", 1)
        if len(parts) == 2:
            tbr_ids.add("ion:" + parts[1] + "->" + parts[0].removeprefix("tbr:"))
    paired_ion_tbr = len(ion_ids & tbr_ids)
    endpoint_problems = [p["process_id"] for p in t34_processes if p["from_state"] not in target_by_id_ext or p["to_state"] not in target_by_id_ext]
    return {
        "new_process_counts_by_kind": dict(by_kind),
        "t34_process_count": len(t34_processes),
        "collision_entry_excitation_into_t34": len(excitation_into),
        "collision_out_deexcitation_from_t34": len(deexcitation_out),
        "collision_out_excitation_from_t34": len(excitation_out),
        "collision_entry_deexcitation_into_t34": len(deexcitation_into),
        "collision_excitation_deexcitation_paired_count": coll_pairs,
        "radiative_out_count": len(rad_out),
        "radiative_in_count": len(rad_in),
        "radiative_out_transitions": [
            {"process_id": p["process_id"], "to_state": p["to_state"], "einstein_a_s": float(p["values"][0]), "source": p["source"]}
            for p in sorted(rad_out, key=lambda item: -float(item["values"][0]))
        ],
        "ionization_out_count": len(ionization_out),
        "tbr_in_count": len(tbr_in),
        "ionization_tbr_paired_count": paired_ion_tbr,
        "endpoint_problems": endpoint_problems,
        "radiative_entry_missing": len(rad_in) == 0,
        "formal_recommendation_ready": bool(rad_in) and bool(rad_out) and bool(excitation_into) and bool(deexcitation_out) and bool(ionization_out) and paired_ion_tbr == len(ionization_out) and not endpoint_problems,
        "note": "T34 has collision entry/exit, radiative exit and paired ionization/TBR; radiative entry is absent because all NIST upper states are outside the 53-state target set. Therefore T34 stays an unverified candidate, not a formal recommended state.",
    }


def _gap_audit(states, ref_population) -> dict[str, Any]:
    summary19 = json.loads(AKD19_SUMMARY.read_text(encoding="utf-8"))
    base = ROOT / str(summary19["output_root"])
    missing_a_path = base / "akd28_missing_a_error_budget.csv"
    conflict_path = base / "akd24_energy_order_conflict_audit.csv"
    missing_rows = _read_csv(missing_a_path)
    conflict_rows = _read_csv(conflict_path)
    pop_by_state = {state["target_state_id"]: float(ref_population[i]) for i, state in enumerate(states)}
    total_pop = sum(pop_by_state.values())
    missing_enriched = []
    for row in missing_rows:
        upper = row.get("upper_state_id", "")
        pop = pop_by_state.get(upper, 0.0)
        wl = float(row.get("wavelength_vacuum_nm") or 0.0)
        missing_enriched.append({
            "species": row.get("species"),
            "transition_id": row.get("transition_id"),
            "upper_state_id": upper,
            "lower_state_id": row.get("lower_state_id"),
            "wavelength_vacuum_nm": wl,
            "upper_known_A_sum_s-1": float(row.get("upper_known_A_sum_s-1") or 0.0),
            "scenario_A_s-1": float(row.get("scenario_A_s-1") or 0.0),
            "scenario_basis": row.get("scenario_basis"),
            "upper_population_fraction": pop / max(total_pop, 1e-300),
            "in_visible_NIR_300_900nm": 300.0 <= wl <= 900.0,
            "classification": "explicit_missing_A_not_catalog_value",
        })
    missing_sorted = sorted(missing_enriched, key=lambda row: (-row["upper_population_fraction"], row["wavelength_vacuum_nm"]))
    for rank, row in enumerate(missing_sorted, start=1):
        row["contribution_rank"] = rank
        row["high_contribution_flag"] = rank <= CRITICAL_MISSING_A
    conflict_enriched = []
    for row in conflict_rows:
        lower = row.get("lower_id", "")
        upper = row.get("upper_id", "")
        pop = pop_by_state.get(lower, 0.0) + pop_by_state.get(upper, 0.0)
        conflict_enriched.append({
            "lower_id": lower,
            "upper_id": upper,
            "adf_lower_index": int(row.get("adf_lower_index") or 0),
            "adf_upper_index": int(row.get("adf_upper_index") or 0),
            "adf_gap_eV": float(row.get("adf_gap_eV") or 0.0),
            "nist_gap_eV": float(row.get("nist_gap_eV") or 0.0),
            "abs_gap_difference_eV": float(row.get("abs_gap_difference_eV") or 0.0),
            "decision": row.get("decision"),
            "reason": row.get("reason"),
            "endpoint_population_fraction_sum": pop / max(total_pop, 1e-300),
            "classification": "explicit_energy_order_conflict_not_remapped",
        })
    conflict_sorted = sorted(conflict_enriched, key=lambda row: (-row["endpoint_population_fraction_sum"], -row["abs_gap_difference_eV"]))
    for rank, row in enumerate(conflict_sorted, start=1):
        row["contribution_rank"] = rank
        row["high_contribution_flag"] = rank <= CRITICAL_CONFLICTS
    return {
        "missing_A_pair_count": len(missing_rows),
        "conflict_pair_count": len(conflict_rows),
        "missing_A_rows": missing_sorted,
        "energy_order_conflict_rows": conflict_sorted,
        "high_contribution_missing_A_top": missing_sorted[:CRITICAL_MISSING_A],
        "high_contribution_conflicts_top": conflict_sorted[:CRITICAL_CONFLICTS],
        "source_files": {
            "missing_A_csv": missing_a_path.relative_to(ROOT).as_posix(),
            "missing_A_sha256": sha256_file(missing_a_path),
            "conflict_csv": conflict_path.relative_to(ROOT).as_posix(),
            "conflict_sha256": sha256_file(conflict_path),
        },
        "note": "Missing-A and energy-order conflicts remain explicit omitted items; scenario A values are not catalog values; no nearest-energy reassignment or silent filling.",
    }


def _write_gap_csv(output_dir: Path, gap: dict[str, Any]) -> dict[str, str]:
    missing_path = output_dir / "akd63_missing_a_40_items.csv"
    conflict_path = output_dir / "akd63_energy_order_conflicts_40_items.csv"
    write_csv(missing_path, gap["missing_A_rows"])
    write_csv(conflict_path, gap["energy_order_conflict_rows"])
    return {
        "missing_A_csv": missing_path.relative_to(ROOT).as_posix(),
        "conflict_csv": conflict_path.relative_to(ROOT).as_posix(),
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd63", run_id)
    (
        _old_summary, _old_root, states, target_by_id, state_ids, processes, ref,
        _states_ext, target_ext, _state_ids_ext, processes_ext, evidence_rows, radiative_rows, _skipped,
    ) = _build_54state_scenario()
    fac_check = _fac_candidates_for_t34()
    four_p = _nist_4p_2d2p_states(states)
    incoming = _nist_incoming_lines_to_t34(states)
    channels = _channel_analysis(states, target_ext, processes, processes_ext)
    gap = _gap_audit(states, ref["population_m3"])
    gap_files = _write_gap_csv(output_dir, gap)
    # Additional 4p candidate summary
    write_csv(output_dir / "akd63_4p_2d2p_candidates.csv", [
        {
            "nist_conf": row["nist_conf"],
            "nist_term": row["nist_term"],
            "nist_j": row["nist_j"],
            "nist_energy_eV": row["nist_energy_eV"],
            "in_baseline_target": row["in_baseline_target"],
            "adf_candidate_count": row["adf_candidate_count"],
            "adf_candidates": row["adf_candidates"],
            "classification": row["classification"],
        }
        for row in four_p["rows"]
    ])
    t34_row = next((row for row in four_p["rows"] if row["nist_term"] == "2D*" and row["nist_j"] == "5/2"), None)
    # Existing baseline target 4p terms for context
    baseline_4p = [
        {
            "target_state_id": s["target_state_id"],
            "nist_conf": s["nist_conf"],
            "nist_term": s["nist_term"],
            "nist_j": s["nist_j"],
            "energy_eV": s["energy_eV"],
        }
        for s in states if s["species"] == "ArII" and ".4p" in str(s.get("nist_conf", ""))
    ]
    summary = {
        "milestone": "AKD-63 Ar II 487.99 nm key level/radiative network, 4p 2D*/2P* inventory and explicit gap audit",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "scope": "Ar II 4p 2D* 5/2 (487.99 nm air / 488.12263 nm vacuum) and 4p 2D*/2P* inventory; 40 missing-A and 40 energy-order conflict items",
        "t34_crosscheck": {
            "state_id": NEW_STATE_ID,
            "classic_air_nm": 487.99,
            "nist_vacuum_nm": 488.12263,
            "nist_upper": "3s2.3p4.(3P).4p 2D* J=5/2",
            "nist_energy_eV": NIST_ENERGY_2D5P,
            "adf_selected_index": ADF_INDEX_2D5P,
            "adf_selected_energy_eV": ADF_ENERGY_2D5P,
            "nist_minus_adf_energy_eV": NIST_ENERGY_2D5P - ADF_ENERGY_2D5P,
            "nist_einstein_a_s-1": 82300000.0,
            "adf_selected_line_a_s-1": 87900000.0,
            "adf_nist_crosscheck_rows": evidence_rows,
            "nist_radiative_lines_added": len(radiative_rows),
            "nist_4p_2d2p_inventory_row": t34_row,
            "fac_crosscheck": fac_check,
            "classification": "manual_research_candidate_pending_human_review",
            "not_formal_recommended_reason": "ADF index35 vs index49 identity is manually adjudicated from A/E1 evidence; energy difference 0.565 eV; FAC cannot resolve unique 2J=5 identity; radiative entry channels are missing from current target set.",
        },
        "four_p_2d2p_inventory": {
            "nist_states_found": four_p["rows"],
            "count": four_p["count"],
            "baseline_existing_4p_states": baseline_4p,
            "baseline_existing_4p_terms": sorted({row["nist_term"] for row in baseline_4p}),
            "note": "The 53-state baseline already contains 4p 4P*,4D*,4S*,2S* states but no 4p 2D*/2P* states; all 2D*/2P* NIST states remain unverified candidates until identity and channel completion are approved.",
        },
        "t34_channel_completeness": channels,
        "t34_incoming_radiative_network": incoming,
        "missing_A_and_energy_order_audit": {
            "missing_A_pair_count": gap["missing_A_pair_count"],
            "conflict_pair_count": gap["conflict_pair_count"],
            "high_contribution_missing_A_top": gap["high_contribution_missing_A_top"],
            "high_contribution_conflicts_top": gap["high_contribution_conflicts_top"],
            "source_files": gap["source_files"],
            "local_csv_outputs": gap_files,
            "all_missing_A_items_local": gap_files["missing_A_csv"],
            "all_conflict_items_local": gap_files["conflict_csv"],
            "note": gap["note"],
        },
        "state_classification": {
            "formal_recommended_new_states": [],
            "existing_baseline_target_states": {"count": len(states), "status": "existing research baseline target identities pending human review; EXP-AR-v1.0.0 remains paused"},
            "verified_research_candidates": [
                {"state_id": NEW_STATE_ID, "status": "pending_human_review", "provided_by": "ADF04 index 35 + NIST 488.12263 nm, 54-state scenario only", "formal_recommended": False},
            ],
            "unverified_missing_candidates": [
                {"nist_term": row["nist_term"], "nist_j": row["nist_j"], "nist_energy_eV": row["nist_energy_eV"], "status": row["classification"]}
                for row in four_p["rows"] if not (row["nist_term"] == "2D*" and row["nist_j"] == "5/2")
            ],
            "policy": "No new state is formal-recommended without human approval, complete collision/radiative entry-exit channels and resolved ADF/NIST/FAC identity.",
        },
        "limitations": [
            "T34 has no radiative entry channel in the 54-state scenario because all NIST upper states for lines with T34 as lower lie outside the current 53-state target set; additional cascade states are required for a complete network.",
            "FAC 4p 2J=5 manifold has five levels and no unique configuration-only assignment; LS/core-resolved evidence is required.",
            "The 40 missing-A and 40 energy-order-conflict items remain excluded from baseline; no catalog A values are fabricated and no nearest-energy reassignment is allowed.",
        ],
        "status": "COMPLETED",
    }
    write_json(output_dir / "summary.json", summary)
    write_json(TRACKED_SUMMARY, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({
        "run_id": summary["run_id"],
        "output_root": summary["output_root"],
        "elapsed_s": summary["elapsed_s"],
        "t34_classification": summary["t34_crosscheck"]["classification"],
        "fac_conclusion": summary["t34_crosscheck"]["fac_crosscheck"]["conclusion"],
        "channel_counts": {k: v for k, v in summary["t34_channel_completeness"].items() if k.endswith("_count") or k.startswith("radiative_entry") or k == "formal_recommendation_ready"},
        "missing_A_count": summary["missing_A_and_energy_order_audit"]["missing_A_pair_count"],
        "conflict_count": summary["missing_A_and_energy_order_audit"]["conflict_pair_count"],
        "four_p_count": summary["four_p_2d2p_inventory"]["count"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
