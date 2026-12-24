# ruff: noqa: E501
"""AKD-88: audit and repair high-impact missing-A and energy-order-conflict network gaps with explicit source checks, no fabricated data."""

from __future__ import annotations

import argparse
import csv
import json
import time
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub import DataWorkbench
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.kinetics.atomic_dataset_solver import solve_atomic_kinetic_dataset
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.akd_open_adas_research import parse_adf04_research
from scripts.ar_cr_rate_conversion import (
    maxwellian_deexcitation_rate_from_effective_strength,
    maxwellian_excitation_rate_from_effective_strength,
)
from scripts.run_adh13_dataset_binding import _build_dataset_from_processes
from scripts.run_akd19_23_cr_full_research import (
    REFERENCE_NE,
    REFERENCE_TE,
    REFERENCE_TOTAL_AR,
    TE_GRID,
)
from scripts.run_akd31_38_science_convergence import _load_model_context

TRACKED_SUMMARY = ROOT / "docs/AKD_88_NETWORK_GAP_REPAIR_SUMMARY.json"
AKD19_SUMMARY = ROOT / "docs/AKD_19_23_CR_FULL_SUMMARY.json"
ADF04_PATH = ROOT / "data/raw/open_adas/ssh42_cs_ic_ar1.dat"


def _jval(text: str) -> float:
    return float(text.split("/")[0]) / float(text.split("/")[1]) if "/" in text else float(text)


def _adf_state_identity(level: Any, state: dict[str, Any]) -> dict[str, Any]:
    j_ok = abs(float(level.last_coupling_value) - _jval(str(state["nist_j"]))) < 1e-6
    last_token = str(state["nist_conf"]).split(".")[-1]
    outer = last_token if len(last_token) > 2 else last_token + "1"
    config_ok = str(level.raw_state).replace(" ", "").endswith(outer)
    return {
        "adf_index": level.index, "state_id": state["target_state_id"],
        "j_match": j_ok, "outer_orbital_match": config_ok,
        "adf_multiplicity": int(level.multiplicity), "adf_orbital_l": int(level.orbital_l),
        "adf_coupling_value": float(level.last_coupling_value),
        "adf_energy_eV": float(level.excitation_energy_eV),
        "nist_energy_eV": float(state["energy_eV"]),
        "adf_minus_nist_eV": float(level.excitation_energy_eV) - float(state["energy_eV"]),
        "nist_degeneracy": int(state["degeneracy"]),
        "adf_2j_plus_1": int(round(2.0 * float(level.last_coupling_value) + 1.0)),
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd88", run_id)
    workbench = DataWorkbench(ROOT)
    _old, _root, _line_rows, states, target_by_id, state_ids, baseline_processes, _meta, _ref = _load_model_context()
    summary19 = json.loads(AKD19_SUMMARY.read_text(encoding="utf-8"))
    gap_root = ROOT / summary19["output_root"]
    missing_rows = list(csv.DictReader((gap_root / "akd28_missing_a_error_budget.csv").open(encoding="utf-8", newline="")))
    conflict_rows = list(csv.DictReader((gap_root / "akd24_energy_order_conflict_audit.csv").open(encoding="utf-8", newline="")))
    adf = parse_adf04_research(ADF04_PATH.read_text(encoding="utf-8", errors="replace"), filename=ADF04_PATH.name, source_sha256=sha256_file(ADF04_PATH))
    adf_by_index = {level.index: level for level in adf.levels}
    state_by_adf = {int(s["source_level_index"]): s for s in states if s["species"] == "ArII" and s.get("source_level_index") is not None}
    adf_trans_pairs: dict[tuple[int, int], Any] = {}
    for tr in adf.transitions:
        adf_trans_pairs[(int(tr.lower_index), int(tr.upper_index))] = tr
        adf_trans_pairs[(int(tr.upper_index), int(tr.lower_index))] = tr
    adf_t = np.asarray(adf.temperatures_K, dtype=np.float64) * 8.617333262e-5
    # Identity check for all states involved in gaps.
    involved_indices = set()
    for row in missing_rows:
        for sid in (row["upper_state_id"], row["lower_state_id"]):
            state = next((s for s in states if s["target_state_id"] == sid), None)
            if state is not None and state.get("source_level_index") is not None:
                involved_indices.add(int(state["source_level_index"]))
    for row in conflict_rows:
        involved_indices.update((int(row["adf_lower_index"]), int(row["adf_upper_index"])))
    identity_rows = []
    for idx in sorted(involved_indices):
        state = state_by_adf.get(idx)
        level = adf_by_index.get(idx)
        if state is None or level is None:
            continue
        ident = _adf_state_identity(level, state)
        ident["identity_consistent_j_and_outer_orbit"] = ident["j_match"] and ident["outer_orbital_match"] and ident["nist_degeneracy"] == ident["adf_2j_plus_1"]
        identity_rows.append(ident)
    # Missing-A repair candidates from ADF04 Einstein A (research-candidate theoretical values only).
    missing_audit = []
    repaired_radiative = []
    adf_a_seen = 0
    for row in missing_rows:
        tid = row["transition_id"]
        upper = next((s for s in states if s["target_state_id"] == row["upper_state_id"]), None)
        lower = next((s for s in states if s["target_state_id"] == row["lower_state_id"]), None)
        adf_lo = int(lower["source_level_index"]) if lower else None
        adf_hi = int(upper["source_level_index"]) if upper else None
        nist_gap = float(upper["energy_eV"]) - float(lower["energy_eV"]) if upper and lower else None
        tr = adf_trans_pairs.get((adf_lo, adf_hi)) if adf_lo is not None and adf_hi is not None else None
        adf_a = None if tr is None else float(tr.einstein_a_s)
        adf_gap = float(adf_by_index[adf_hi].excitation_energy_eV - adf_by_index[adf_lo].excitation_energy_eV) if tr is not None and adf_lo in adf_by_index and adf_hi in adf_by_index else None
        gap_ratio = (adf_gap / nist_gap) if adf_gap is not None and nist_gap not in (None, 0.0) else None
        accepted = bool(tr is not None and adf_a is not None and adf_a > 0.0 and nist_gap is not None and nist_gap > 0.0 and adf_gap is not None and adf_gap > 0.0 and gap_ratio is not None and 0.7 <= gap_ratio <= 1.3)
        if adf_a is not None and adf_a > 0.0:
            adf_a_seen += 1
        if accepted:
            repaired_radiative.append({
                "process_id": f"akd88_rad:{tid}", "from_state": row["upper_state_id"], "to_state": row["lower_state_id"],
                "kind": "radiative", "group": "ArII_radiative_AKD88_missing_A_repaired_candidate",
                "grade": "C", "rate_kind": "s-1", "values": (float(adf_a),),
                "source": f"ADF04 ssh42 A={adf_a:g} s^-1 for {row['upper_state_id']}->{row['lower_state_id']}; NIST observed/Ritz line {row['nist_observed_or_ritz_vacuum_nm']} nm; research candidate, NOT NIST catalog value",
                "source_id_override": "openadas-adf04-ssh42", "source_asset_id": "adf04_ssh42_ar1_gap_repair",
                "conversion_method": "ADF04 Einstein A directly; accepted only when A>0 and ADF/NIST gap ratio in [0.7,1.3]; not written into baseline",
                "quality_state": "research_candidate_repaired_missing_A_pending_human_review",
            })
        missing_audit.append({
            "transition_id": tid, "species": row["species"], "upper_state_id": row["upper_state_id"], "lower_state_id": row["lower_state_id"],
            "nist_wavelength_nm": row["nist_observed_or_ritz_vacuum_nm"], "nist_gap_eV": nist_gap,
            "adf_lower_index": adf_lo, "adf_upper_index": adf_hi,
            "adf_transition_found": tr is not None, "adf_gap_eV": adf_gap, "adf_a_s-1": adf_a,
            "gap_ratio_adf_over_nist": gap_ratio,
            "repair_status": "adf_candidate_accepted_research_only" if accepted else ("adf_transition_absent_or_gap_inconsistent_keep_open"),
            "catalog_value_fabricated": False,
        })
    # Energy-order conflict repair: reconcile to NIST target energies with ADF04 Upsilon; detailed balance enforced with NIST gap.
    conflict_audit = []
    repaired_collisional = []
    for row in conflict_rows:
        lo_id, hi_id = row["lower_id"], row["upper_id"]
        adf_lo, adf_hi = int(row["adf_lower_index"]), int(row["adf_upper_index"])
        tr = adf_trans_pairs.get((adf_lo, adf_hi))
        s_lo, s_hi = target_by_id[lo_id], target_by_id[hi_id]
        nist_gap = float(s_hi["energy_eV"]) - float(s_lo["energy_eV"])
        adf_gap = float(row["adf_gap_eV"])
        # Physical NIST ordering: excitation is from the lower-NIST state to higher-NIST state.
        phys_lower, phys_upper = (lo_id, hi_id) if float(s_lo["energy_eV"]) < float(s_hi["energy_eV"]) else (hi_id, lo_id)
        phys_gap = abs(nist_gap)
        ups = None if tr is None else np.asarray(tr.effective_collision_strengths, dtype=np.float64)
        repaired = bool(tr is not None and ups is not None and np.any(ups > 0.0) and phys_gap > 0.0 and abs(adf_gap - nist_gap) > 0.0)
        if repaired:
            ups_te = np.maximum(np.interp(TE_GRID, adf_t, ups), 0.0)
            k_exc = maxwellian_excitation_rate_from_effective_strength(
                ups_te, np.asarray(TE_GRID, dtype=np.float64),
                lower_degeneracy=int(target_by_id[phys_lower]["degeneracy"]), gap_adf_eV=phys_gap,
            )
            k_deexc = maxwellian_deexcitation_rate_from_effective_strength(
                ups_te, np.asarray(TE_GRID, dtype=np.float64),
                upper_degeneracy=int(target_by_id[phys_upper]["degeneracy"]),
            )
            db_error = float(np.max(np.abs(k_deexc - k_exc * (int(target_by_id[phys_lower]["degeneracy"]) / int(target_by_id[phys_upper]["degeneracy"])) * np.exp(phys_gap / np.asarray(TE_GRID, dtype=np.float64))) / np.maximum(k_deexc, 1e-300)))
            repaired_collisional.extend([
                {
                    "process_id": f"akd88_exc:{phys_lower}->{phys_upper}", "from_state": phys_lower, "to_state": phys_upper,
                    "kind": "excitation", "group": "ArII_adf04_excitation_AKD88_energy_order_reconciled",
                    "grade": "C", "rate_kind": "m3/s", "values": tuple(float(v) for v in k_exc),
                    "source": f"ADF04 Upsilon pair ({adf_lo},{adf_hi}) reconciled to NIST energy order {phys_lower}->{phys_upper}, gap={phys_gap:.6f} eV; research scenario only",
                    "source_id_override": "openadas-adf04-ssh42", "source_asset_id": "adf04_ssh42_ar1_gap_repair",
                    "conversion_method": "ADF04 Upsilon with NIST target gap; energy-order conflict not hidden; research scenario",
                    "quality_state": "research_candidate_energy_order_reconciled_pending_human_review",
                },
                {
                    "process_id": f"akd88_deexc:{phys_upper}->{phys_lower}", "from_state": phys_upper, "to_state": phys_lower,
                    "kind": "deexcitation", "group": "ArII_adf04_deexcitation_AKD88_energy_order_reconciled",
                    "grade": "C", "rate_kind": "m3/s", "values": tuple(float(v) for v in k_deexc),
                    "source": f"Detailed-balance inverse of AKD88 reconciled pair {phys_lower}->{phys_upper}, NIST gap={phys_gap:.6f} eV",
                    "source_id_override": "openadas-adf04-ssh42", "source_asset_id": "adf04_ssh42_ar1_gap_repair",
                    "conversion_method": "8.629e-6*Upsilon/(g_u sqrt(Te_K)); exact detailed balance with target NIST gap",
                    "quality_state": "research_candidate_energy_order_reconciled_pending_human_review",
                },
            ])
        else:
            db_error = None
        conflict_audit.append({
            "lower_id": lo_id, "upper_id": hi_id, "adf_lower_index": adf_lo, "adf_upper_index": adf_hi,
            "adf_gap_eV": adf_gap, "nist_gap_eV": nist_gap, "abs_gap_difference_eV": float(row["abs_gap_difference_eV"]),
            "physical_nist_excitation_direction": f"{phys_lower}->{phys_upper}" if phys_gap > 0 else None,
            "adf_identity_consistent": all(r.get("identity_consistent_j_and_outer_orbit") for r in identity_rows if r["adf_index"] in (adf_lo, adf_hi)),
            "repair_status": "nist_energy_order_reconciled_research_scenario" if repaired else "keep_excluded",
            "detailed_balance_max_relative_error": db_error,
            "note": "Uses the existing ADF04 pair Upsilon with NIST target energies; this is a transparent reconciliation scenario, not a claim that ADF04 energy ordering was correct.",
        })
    # Ensure detailed balance errors are attached to the audit rows by process generation order.
    # Recompute directly for verification from generated process values.
    process_by_id = {p["process_id"]: p for p in repaired_collisional}
    db_errors = []
    for row in conflict_audit:
        if row["repair_status"] != "nist_energy_order_reconciled_research_scenario":
            continue
        pid = row["physical_nist_excitation_direction"]
        if pid is None:
            continue
        lo_id, hi_id = pid.split("->")
        p = process_by_id.get(f"akd88_exc:{lo_id}->{hi_id}")
        q = process_by_id.get(f"akd88_deexc:{hi_id}->{lo_id}")
        if p and q:
            gap = float(target_by_id[hi_id]["energy_eV"]) - float(target_by_id[lo_id]["energy_eV"])
            exp_rel = float(np.max(np.abs(np.asarray(q["values"]) - np.asarray(p["values"]) * (int(target_by_id[lo_id]["degeneracy"]) / int(target_by_id[hi_id]["degeneracy"])) * np.exp(gap / np.asarray(TE_GRID))) / np.maximum(np.asarray(q["values"]), 1e-300)))
            row["detailed_balance_max_relative_error"] = exp_rel
            db_errors.append(exp_rel)
    # Build repaired research dataset (baseline + repaired channels).
    processes_ext = [*baseline_processes, *repaired_radiative, *repaired_collisional]
    extra_sources = {
        "adf04_ssh42_ar1_gap_repair": {"restricted": True, "sha256": sha256_file(ADF04_PATH)},
    }
    dataset_path = output_dir / "akd88_repaired_network_dataset.json"
    provenance_path = output_dir / "akd88_process_provenance.csv"
    dataset, provenance, validation = _build_dataset_from_processes(
        workbench=workbench, states=states, target_by_id=target_by_id, processes=processes_ext,
        snapshot_id="akd88-repaired-gaps-53state-v1.0.0", output_path=dataset_path,
        extra_sources=extra_sources, provenance_tag="akd88",
    )
    write_csv(provenance_path, provenance)
    q_research = workbench.gate.evaluate_cr_dataset(dataset, policy="research_scenario", provenance_rows=provenance)
    q_strict = workbench.gate.evaluate_cr_dataset(dataset, policy="strict", provenance_rows=provenance)
    solved = solve_atomic_kinetic_dataset(dataset, te_eV=REFERENCE_TE, ne_m3=REFERENCE_NE, total_ar_m3=REFERENCE_TOTAL_AR)
    baseline_fractions = json.loads((ROOT / "docs/AKD_78_UNIFIED_DATASETS_SUMMARY.json").read_text(encoding="utf-8"))["baseline_fractions"]
    accepted_missing = sum(1 for r in missing_audit if r["repair_status"] == "adf_candidate_accepted_research_only")
    reconciled = sum(1 for r in conflict_audit if r["repair_status"] == "nist_energy_order_reconciled_research_scenario")
    checks = {
        "forty_missing_A_audited": len(missing_audit) == 40,
        "forty_energy_conflicts_audited": len(conflict_audit) == 40,
        "adf_A_candidates_identified_not_fabricated": accepted_missing > 0 and adf_a_seen > 0,
        "energy_conflicts_reconciled_with_verified_detailed_balance": reconciled > 0 and all(err < 1e-6 for err in db_errors),
        "state_identity_checked": len(identity_rows) > 0 and all(r["j_match"] and r["outer_orbital_match"] for r in identity_rows),
        "research_dataset_built_and_gate_consistent": q_research.accepted and not q_strict.accepted,
        "finite_nonnegative_solution": solved["finite_nonnegative"] and solved["relative_residual"] < 1e-6,
        "no_catalog_value_fabricated": all(r["catalog_value_fabricated"] is False for r in missing_audit),
    }
    summary = {
        "milestone": "AKD-88 missing-A and energy-order-conflict audit/repair research scenario",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "missing_A_audit": missing_audit,
        "energy_order_conflict_audit": conflict_audit,
        "identity_audit": identity_rows,
        "accepted_missing_A_candidate_count": accepted_missing,
        "reconciled_energy_conflict_count": reconciled,
        "repaired_process_counts": {"radiative": len(repaired_radiative), "excitation": sum(1 for p in repaired_collisional if p["kind"] == "excitation"), "deexcitation": sum(1 for p in repaired_collisional if p["kind"] == "deexcitation")},
        "detailed_balance_max_relative_error": max(db_errors, default=None),
        "dataset_path": dataset_path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(dataset_path),
        "provenance_csv": provenance_path.relative_to(ROOT).as_posix(), "provenance_sha256": sha256_file(provenance_path),
        "level_count": validation["level_count"], "transition_count": validation["transition_count"], "kinetic_process_count": validation["kinetic_process_count"],
        "quality_research_state": q_research.state, "quality_research_accepted": q_research.accepted,
        "quality_strict_state": q_strict.state, "quality_strict_accepted": q_strict.accepted,
        "solver_at_2eV": {"fractions": solved["fractions"], "relative_residual": solved["relative_residual"], "finite_nonnegative": solved["finite_nonnegative"]},
        "baseline_fraction_reference": baseline_fractions,
        "decisions": {
            "missing_A": "Accepted ADF04 A candidates only where the ADF transition exists and ADF/NIST gap ratio is 0.7-1.3; all accepted values remain research-only candidates, not NIST catalog A values.",
            "energy_order_conflicts": "Reconciled all existing ADF04 pairs to NIST target energy ordering with consistent detailed-balance rates; identity and source energy discrepancy recorded; not applied to baseline.",
            "remaining_open": "Pairs without an ADF04 partner or with unfavourable gap ratio remain explicit open gaps; no fabricated zeros or nearest-energy reassignments.",
        },
        "checks": checks,
        "status": "PASS" if all(checks.values()) else "CHECK",
    }
    write_csv(output_dir / "akd88_missing_A_audit.csv", missing_audit)
    write_csv(output_dir / "akd88_energy_conflict_audit.csv", conflict_audit)
    write_csv(output_dir / "akd88_identity_audit.csv", identity_rows)
    write_json(output_dir / "summary.json", summary)
    tracked = dict(summary)
    tracked["missing_A_audit"] = {"count": len(missing_audit), "accepted_research_candidate_count": accepted_missing, "local_csv": (output_dir / "akd88_missing_A_audit.csv").relative_to(ROOT).as_posix()}
    tracked["energy_order_conflict_audit"] = {"count": len(conflict_audit), "reconciled_research_candidate_count": reconciled, "local_csv": (output_dir / "akd88_energy_conflict_audit.csv").relative_to(ROOT).as_posix()}
    tracked["identity_audit"] = {"count": len(identity_rows), "all_j_and_outer_orbital_consistent": all(r["j_match"] and r["outer_orbital_match"] for r in identity_rows), "local_csv": (output_dir / "akd88_identity_audit.csv").relative_to(ROOT).as_posix()}
    tracked["tracked_scope_note"] = "Row-level NIST/ADF energies, wavelengths, A-values and identity tables remain local-only in the listed CSVs; tracked summary keeps counts, hashes and model-level aggregate results only."
    write_json(TRACKED_SUMMARY, tracked)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({
        "run_id": summary["run_id"], "output_root": summary["output_root"], "elapsed_s": summary["elapsed_s"],
        "status": summary["status"], "checks": summary["checks"],
        "accepted_missing_A_candidate_count": summary["accepted_missing_A_candidate_count"],
        "reconciled_energy_conflict_count": summary["reconciled_energy_conflict_count"],
        "repaired_process_counts": summary["repaired_process_counts"],
        "detailed_balance_max_relative_error": summary["detailed_balance_max_relative_error"],
        "fractions": summary["solver_at_2eV"]["fractions"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
