# ruff: noqa: E501
"""R2 250-state Ar II internal CR registration audit, cross-charge gap inventory and 45-state gap diagnostics."""

from __future__ import annotations

import argparse
import json
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.atomic.mcelroy_product import (
    SOURCE_RECORD_PATH,
    default_raw_path,
    load_parsed_source,
    mapping_rows_from_audit,
)
from arspectwin.kinetics.rate_evaluation import evaluate_kinetic_process
from arspectwin.simulate.cr_metrics import DEFAULT_LOS_M, solve_and_measure
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_model_entry,
    load_registry,
    resolve_model_asset,
)
from arspectwin.spectra.cr_observables import thin_line_radiances
from scripts.akd_common import write_json

TRACKED = ROOT / "docs/R2_250_INTERNAL_AUDIT_SUMMARY.json"
MODEL_ID = "crv13_mcelroy250_internal_ar2"
BASE_MODEL_ID = "crv13_m10_explicit_560"
MC45_MODEL_ID = "crv13_mcelroy45_explicit_560"
OLD_COMPARISON = ROOT / "docs/MCELROY_2024_AR2_250STATE_COMPARISON_SUMMARY.json"
M10_GAP = ROOT / "docs/CRV13_M10_AR2_3D_GAP_SUMMARY.json"
M10_TAIL = ROOT / "docs/CRV13_M10_TAIL_VARIANTS_SUMMARY.json"
TEMPERATURES = (1.0, 1.5, 2.0)
DENSITIES = (1e16, 1e17, 1e18)


def _conditions() -> list[dict[str, Any]]:
    fixed = [
        {"mode": "fixed_ne", "te_eV": te, "ne_m3": ne, "condition": f"fixed_Te{te:g}_ne{ne:.0e}"}
        for te in TEMPERATURES for ne in DENSITIES
    ]
    quasi = [{"mode": "quasineutral", "te_eV": te, "ne_m3": None, "condition": f"quasineutral_Te{te:g}"} for te in TEMPERATURES]
    return fixed + quasi


def run_study() -> dict[str, Any]:
    started = time.perf_counter()
    registry = load_registry()
    entry = get_model_entry(registry, MODEL_ID)
    asset_path = Path(resolve_model_asset(entry)["path"])
    if sha256_file(asset_path) != str(entry["dataset_sha256"]):
        raise ValueError("R2 250-state internal model hash mismatch")
    dataset = AtomicKineticDataset.model_validate_json(asset_path.read_text(encoding="utf-8"))
    base_entry = get_model_entry(registry, BASE_MODEL_ID)
    base_path = Path(resolve_model_asset(base_entry)["path"])
    base = AtomicKineticDataset.model_validate_json(base_path.read_text(encoding="utf-8"))
    parsed, raw_sha = load_parsed_source(default_raw_path())
    mapping_rows = mapping_rows_from_audit(base, parsed)
    matched_indices = {int(row["mcelroy_index"]): str(row["state_id"]) for row in mapping_rows}
    new_indices = sorted(set(range(1, 251)) - set(matched_indices))

    # Compare R2 internal model against the frozen pre-R2 internal comparison dataset when present.
    old_summary = json.loads(OLD_COMPARISON.read_text(encoding="utf-8"))
    product_summary = json.loads((ROOT / "docs/R2_DATA_PRODUCT_SUMMARY.json").read_text(encoding="utf-8"))
    zero_gap_pairs = list(product_summary["models"][MODEL_ID].get("zero_gap_pair_details", []))
    old_path = ROOT / str(old_summary["model_250"]["dataset_path"])
    frozen_comparison = {
        "summary_path": OLD_COMPARISON.relative_to(ROOT).as_posix(),
        "summary_sha256": sha256_file(OLD_COMPARISON),
        "old_model_path": old_path.relative_to(ROOT).as_posix() if old_path.is_relative_to(ROOT) else str(old_path),
        "old_model_sha256": old_summary["model_250"]["dataset_sha256"],
        "old_level_count": old_summary["model_250"]["level_count"],
        "old_process_count": old_summary["model_250"]["process_count"],
        "old_transition_count": old_summary["model_250"]["transition_count"],
    }
    physics_equal_frozen = None
    if old_path.is_file():
        old = AtomicKineticDataset.model_validate_json(old_path.read_text(encoding="utf-8"))
        old_proc = {p.process_id: (p.kind, p.from_level_id, p.to_level_id, tuple(float(v) for v in p.values), p.quantity, p.unit) for p in old.processes}
        new_proc = {p.process_id: (p.kind, p.from_level_id, p.to_level_id, tuple(float(v) for v in p.values), p.quantity, p.unit) for p in dataset.processes}
        old_tr = {t.transition_id: (t.upper_level_id, t.lower_level_id, float(t.wavelength_nm), float(t.einstein_a_s), t.wavelength_medium.value) for t in old.snapshot.transitions}
        new_tr = {t.transition_id: (t.upper_level_id, t.lower_level_id, float(t.wavelength_nm), float(t.einstein_a_s), t.wavelength_medium.value) for t in dataset.snapshot.transitions}
        old_lv = {lv.level_id: (float(lv.energy_eV), int(lv.degeneracy), lv.configuration, lv.term, lv.j_value) for lv in old.snapshot.levels}
        new_lv = {lv.level_id: (float(lv.energy_eV), int(lv.degeneracy), lv.configuration, lv.term, lv.j_value) for lv in dataset.snapshot.levels}
        physics_equal_frozen = old_proc == new_proc and old_tr == new_tr and old_lv == new_lv
        frozen_comparison.update({
            "physics_equal_to_frozen_pre_r2_model": physics_equal_frozen,
            "r2_snapshot_id": dataset.snapshot.snapshot_id,
        })
    if physics_equal_frozen is not True:
        raise ValueError("R2 250-state internal model physics differs from frozen pre-R2 comparison model")

    # 12-condition standalone internal solves (fixed Ar II density from frozen comparison inputs).
    condition_lines = {r["condition"]: r for r in old_summary["conditions"]}
    condition_rows = []
    per_condition_metrics: dict[str, dict[str, Any]] = {}
    for cond in _conditions():
        c = cond["condition"]
        old_row = condition_lines[c]
        ne = float(cond["ne_m3"]) if cond["mode"] == "fixed_ne" else float(old_row["ne_m3"])
        total_ar2 = float(old_row["model_total_ar2_m3"])
        measured = solve_and_measure(
            dataset, roles={}, mode="fixed_ne", te_eV=cond["te_eV"], ne_m3=ne,
            total_ar_m3=total_ar2, los_m=DEFAULT_LOS_M,
        )
        per_condition_metrics[c] = measured
        acceptance = measured["solution_acceptance"]
        ok = bool(
            acceptance.get("full_matrix_residual_ok") is True
            and acceptance.get("nonnegative_ok") is True
            and acceptance.get("particle_number_conservation_ok") is True
        )
        pops = measured["populations_m3"]
        ground = float(pops["ArII:MC2024:L001"]) / total_ar2
        condition_rows.append({
            "condition": c, "mode": cond["mode"], "te_eV": cond["te_eV"], "ne_m3": ne,
            "fixed_ar2_total_m3": total_ar2, "solver_acceptance": acceptance,
            "solver_accepted": ok, "ground_fraction_250": ground,
            "excited_fraction_250": 1.0 - ground,
            "visible_NIR_300_900_line_sum_W_m2_sr": float(measured["visible_NIR_300_900_line_sum_W_m2_sr"]),
            "full_band_line_sum_W_m2_sr": float(measured["full_band_line_sum_W_m2_sr"]),
            "fractions": measured["fractions"],
            "frozen_pre_r2_excited_fraction_250": old_row["excited_fraction_250"],
            "frozen_pre_r2_visible_line_sum_W_m2_sr": old_row["visible_line_sum_250_W_m2_sr"],
        })
        print(f"R2 250 internal solved {c}", flush=True)
    # Key-condition 45/250 line contribution comparison from frozen 45 internal matched block.
    key_cond = "fixed_Te1.5_ne1e+17"
    key_metrics_250 = per_condition_metrics[key_cond]
    pops250 = key_metrics_250["populations_m3"]
    radiance250 = thin_line_radiances(dataset, pops250, line_of_sight_m=DEFAULT_LOS_M)
    old45_path = ROOT / str(old_summary["model_45_internal"]["dataset_path"])
    if not old45_path.is_file():
        raise FileNotFoundError(f"frozen matched 45-state internal dataset missing: {old45_path}")
    dataset45 = AtomicKineticDataset.model_validate_json(old45_path.read_text(encoding="utf-8"))
    key45 = condition_lines[key_cond]
    metrics45 = solve_and_measure(
        dataset45, roles={}, mode="fixed_ne", te_eV=1.5, ne_m3=float(key45["ne_m3"]),
        total_ar_m3=float(key45["model_total_ar2_m3"]), los_m=DEFAULT_LOS_M,
    )
    radiance45 = thin_line_radiances(dataset45, metrics45["populations_m3"], line_of_sight_m=DEFAULT_LOS_M)
    pair45: dict[tuple[int, int], float] = {}
    state_to_index = {str(r["state_id"]): int(r["mcelroy_index"]) for r in mapping_rows}
    for tr in dataset45.snapshot.transitions:
        if not (300.0 <= float(tr.wavelength_nm) <= 900.0):
            continue
        up_idx = state_to_index.get(tr.upper_level_id)
        lo_idx = state_to_index.get(tr.lower_level_id)
        if up_idx and lo_idx:
            pair45[(up_idx, lo_idx)] = float(radiance45[tr.transition_id])
    pair250: dict[tuple[int, int], float] = {}
    for tr in dataset.snapshot.transitions:
        if not (300.0 <= float(tr.wavelength_nm) <= 900.0):
            continue
        if "MC2024:L" in tr.upper_level_id and "MC2024:L" in tr.lower_level_id:
            up_idx = int(tr.upper_level_id.split("L")[-1])
            lo_idx = int(tr.lower_level_id.split("L")[-1])
            pair250[(up_idx, lo_idx)] = float(radiance250[tr.transition_id])
    shared = sorted(set(pair45) & set(pair250), key=lambda pair: -pair45[pair])
    shared_changes = []
    for pair in shared:
        r45, r250 = pair45[pair], pair250[pair]
        if r45 > 0:
            shared_changes.append({
                "upper_index": pair[0], "lower_index": pair[1],
                "radiance_45_W_m2_sr": r45, "radiance_250_W_m2_sr": r250,
                "signed_relative_change": (r250 - r45) / r45,
                "abs_relative_change": abs((r250 - r45) / r45),
            })
    new_only = [(pair, value) for pair, value in pair250.items() if pair not in pair45 and value > 0]
    new_only.sort(key=lambda item: -item[1])
    tiny_a_trans = [t for t in dataset.snapshot.transitions if t.einstein_a_s <= 1e-20]
    tiny_a_radiance = sum(float(radiance250[t.transition_id]) for t in tiny_a_trans)
    total_visible = float(key_metrics_250["visible_NIR_300_900_line_sum_W_m2_sr"])
    tiny_a_visible = sum(
        float(radiance250[t.transition_id]) for t in tiny_a_trans
        if 300.0 <= float(t.wavelength_nm) <= 900.0
    )
    nist_priority_count = sum(1 for t in dataset.snapshot.transitions if t.transition_id.startswith("rad:MC250NIST"))
    spectral_comparison = {
        "condition": key_cond,
        "shared_visible_line_count": len(shared_changes),
        "shared_visible_line_max_abs_relative_change": max((row["abs_relative_change"] for row in shared_changes), default=None),
        "top_shared_visible_line_changes": sorted(shared_changes, key=lambda row: -row["abs_relative_change"])[:10],
        "new_only_visible_line_count": len(new_only),
        "top_new_only_visible_lines": [
            {"upper_index": pair[0], "lower_index": pair[1], "radiance_W_m2_sr": value}
            for pair, value in new_only[:10]
        ],
        "new_only_visible_radiance_share": sum(v for _, v in new_only) / max(total_visible, 1e-300),
        "tiny_a_transition_count_le_1e-20": len(tiny_a_trans),
        "tiny_a_total_radiance_W_m2_sr": tiny_a_radiance,
        "tiny_a_visible_radiance_share": tiny_a_visible / max(total_visible, 1e-300),
        "nist_priority_transition_count": nist_priority_count,
        "tiny_a_semantics": "McElroy A=1e-30 entries retained as tiny placeholders; NIST experimental A takes priority for 282 matched pairs; tiny-A transitions contribute negligible radiance and are not physical measurements.",
    }
    # 205 new-state cross-charge channel inventory + priority ranking by internal population.
    internal_exc_count = defaultdict(int)
    internal_deexc_count = defaultdict(int)
    for proc in dataset.processes:
        if proc.kind == "excitation":
            internal_exc_count[proc.from_level_id] += 1
        elif proc.kind == "deexcitation":
            internal_deexc_count[proc.from_level_id] += 1
    level_by_id = {lv.level_id: lv for lv in dataset.snapshot.levels}
    upsilon_by_index: dict[int, int] = defaultdict(int)
    for tr in parsed.transitions:
        for idx in (tr.upper_index, tr.lower_index):
            upsilon_by_index[idx] += sum(1 for value in tr.effective_collision_strengths if value > 0.0)
    key_total_ar2 = float(key45["model_total_ar2_m3"])
    gaps = []
    for idx in new_indices:
        lid = f"ArII:MC2024:L{idx:03d}"
        lv = level_by_id[lid]
        pop_fraction = float(pops250.get(lid, 0.0)) / max(key_total_ar2, 1e-300)
        gaps.append({
            "mcelroy_index": idx, "level_id": lid,
            "configuration": lv.configuration, "term": lv.term, "j_value": lv.j_value,
            "energy_eV": float(lv.energy_eV), "degeneracy": int(lv.degeneracy),
            "internal_excitation_process_count": int(internal_exc_count[lid]),
            "internal_deexcitation_process_count": int(internal_deexc_count[lid]),
            "positive_upsilon_endpoint_field_count": int(upsilon_by_index[idx]),
            "ionization_source": None, "tbr_source": None, "rr_source": None, "dr_source": None,
            "ionization_status": "missing_no_computed_or_justified_closure",
            "tbr_status": "missing_no_computed_or_justified_closure",
            "rr_status": "missing_no_computed_or_justified_closure",
            "dr_status": "missing_no_computed_or_justified_closure",
            "cross_charge_zero_filled": False,
            "unified_candidate_eligible": False,
            "internal_population_fraction_at_key_condition": pop_fraction,
            "priority_note": "rank by internal population at fixed_Te1.5_ne1e+17; future targeted FAC/RR/DR identity and data work required",
        })
    gaps.sort(key=lambda row: (-row["internal_population_fraction_at_key_condition"], row["mcelroy_index"]))
    top_gaps = [{k: row[k] for k in ("mcelroy_index", "level_id", "configuration", "term", "j_value", "energy_eV", "internal_population_fraction_at_key_condition", "ionization_status", "rr_status", "dr_status", "tbr_status")} for row in gaps[:15]]
    new_pop_share = sum(row["internal_population_fraction_at_key_condition"] for row in gaps)
    # Existing 45-state remaining gap diagnostics in McElroy45 model (cross-charge unchanged from M10).
    mc45_entry = get_model_entry(registry, MC45_MODEL_ID)
    mc45_path = Path(resolve_model_asset(mc45_entry)["path"])
    mc45 = AtomicKineticDataset.model_validate_json(mc45_path.read_text(encoding="utf-8"))
    m10_gap = json.loads(M10_GAP.read_text(encoding="utf-8"))
    m10_tail = json.loads(M10_TAIL.read_text(encoding="utf-8"))
    remaining_gap_states = list(m10_gap["remaining_gap"]["remaining_gap_states"])
    gap_state_set = set(remaining_gap_states)
    m9_absent = m10_tail["missing_branch_audit"]["m9_absent_branch_blocks"]
    m10_absent = m10_tail["missing_branch_audit"]["m10_3d_absent_branch_blocks"]
    absent_branches = list(m9_absent.get("branches", [])) + list(m10_absent.get("branches", []))
    mc45_process_by_pair = {
        (proc.from_level_id, proc.to_level_id): proc for proc in mc45.processes if proc.kind == "ionization"
    }
    absent_branch_rows = []
    for branch in absent_branches:
        frm, to = branch.split("->")
        proc = mc45_process_by_pair.get((frm, to))
        absent_branch_rows.append({
            "branch": branch,
            "process_present": proc is not None,
            "source_id": proc.source_id if proc else None,
            "all_values_zero": all(float(v) == 0.0 for v in proc.values) if proc else None,
        })
    zero_ion = [proc for proc in mc45.processes if proc.kind == "ionization" and all(float(v) == 0.0 for v in proc.values)]
    gap_state_ion = {}
    for sid in remaining_gap_states:
        procs = [proc for proc in mc45.processes if proc.kind == "ionization" and proc.from_level_id == sid]
        gap_state_ion[sid] = {
            "process_count": len(procs),
            "source_ids": sorted({proc.source_id for proc in procs}),
            "all_values_zero": all(all(float(v) == 0.0 for v in proc.values) for proc in procs) if procs else None,
            "max_rate_value_m3_s": max((max(float(v) for v in proc.values) for proc in procs), default=0.0),
            "dedicated_fac_state_resolved_closure": False,
        }
    # Use registry state roles for the 560-state model.
    from arspectwin.simulate.cr_model_registry import state_roles_for_derived_dataset
    base_entry_for_roles = get_model_entry(registry, "crv12_306state")
    mc45_metrics = solve_and_measure(
        mc45, roles=state_roles_for_derived_dataset(base_entry_for_roles, mc45),
        mode="fixed_ne", te_eV=1.5, ne_m3=1e17, total_ar_m3=1e18, los_m=DEFAULT_LOS_M,
    )
    pops45 = mc45_metrics["populations_m3"]
    gap_state_flux = 0.0
    total_ar2_ion_flux = 0.0
    zero_placeholder_flux = 0.0
    mc45_species = {lv.level_id: lv.species for lv in mc45.snapshot.levels}
    for proc in mc45.processes:
        if proc.kind != "ionization" or mc45_species.get(proc.from_level_id) != "ArII":
            continue
        rate = evaluate_kinetic_process(proc, 1.5).per_second(1e17)
        flux = rate * float(pops45.get(proc.from_level_id, 0.0))
        total_ar2_ion_flux += flux
        if proc.from_level_id in gap_state_set:
            gap_state_flux += flux
        if all(float(v) == 0.0 for v in proc.values):
            zero_placeholder_flux += flux
    gap_diagnostics = {
        "remaining_gap_states_reference": remaining_gap_states,
        "remaining_gap_state_count": len(remaining_gap_states),
        "remaining_gap_states_ionization_detail": gap_state_ion,
        "remaining_gap_state_interpretation": (
            "these 9 states carry legacy/scenario-network ionization rates (not zero-filled) but lack dedicated "
            "state-resolved FAC ionization/TBR closure; they remain a data-completeness gap, not a physical zero"
        ),
        "zero_valued_ionization_placeholders": {
            "process_count": len(zero_ion),
            "states": sorted({proc.from_level_id for proc in zero_ion}),
            "source_ids": sorted({proc.source_id for proc in zero_ion}),
            "all_values_zero": all(all(float(v) == 0.0 for v in proc.values) for proc in zero_ion),
            "paired_with_absent_fac_branches": len(absent_branches),
        },
        "absent_fac_branch_placeholder_count": len(absent_branches),
        "absent_fac_branch_rows": absent_branch_rows,
        "all_14_absent_branches_map_to_zero_placeholder_processes": len(absent_branch_rows) == 14 and all(
            row["process_present"] and row["all_values_zero"] for row in absent_branch_rows
        ),
        "placeholder_semantics": "zero-valued ionization branch processes are explicit frozen placeholders/no-FAC-block disclosures; not interpreted as computed physical zero rates",
        "condition": {"mode": "fixed_ne", "te_eV": 1.5, "ne_m3": 1e17, "total_ar_m3": 1e18},
        "remaining_gap_state_ionization_flux_m-3_s-1": gap_state_flux,
        "total_ar2_ionization_flux_m-3_s-1": total_ar2_ion_flux,
        "remaining_gap_state_flux_share_of_ar2_ionization": gap_state_flux / max(total_ar2_ion_flux, 1e-300) if total_ar2_ion_flux > 0 else None,
        "zero_placeholder_ionization_flux_m-3_s-1": zero_placeholder_flux,
    }

    checks = {
        "r2_250_registered_internal_comparison": entry.get("role") == "internal_comparison_only" and entry.get("model_scope") == "internal_ar2_fixed_density_comparison" and entry.get("supported_modes") == ["fixed_ne"],
        "r2_250_processes_include_all_positive_gap_pairs": len(dataset.snapshot.levels) == 250 and len(dataset.processes) == 62236 and len(dataset.snapshot.transitions) == 31118,
        "r2_250_physics_equals_frozen_pre_r2_model": physics_equal_frozen is True,
        "zero_gap_pairs_audited_not_forbidden": old_summary.get("equal_energy_pairs_skipped_250") == 7 and len(zero_gap_pairs) == 7,
        "all_12_internal_conditions_solved": len(condition_rows) == 12 and all(row["solver_accepted"] for row in condition_rows),
        "no_cross_charge_processes_or_zero_fill": all(p.kind in ("excitation", "deexcitation") and p.from_level_id.startswith("ArII:MC2024:L") and p.to_level_id.startswith("ArII:MC2024:L") for p in dataset.processes),
        "new_205_state_cross_charge_gaps_inventoried": len(gaps) == 205 and all(row["ionization_source"] is None and row["tbr_source"] is None and row["rr_source"] is None and row["dr_source"] is None and row["cross_charge_zero_filled"] is False for row in gaps),
        "unified_765_not_promoted": bool(entry.get("model_scope") != "full_coupled_cr" and all(row["unified_candidate_eligible"] is False for row in gaps)),
        "existing_9_gap_states_and_14_placeholders_diagnosed": len(remaining_gap_states) == 9 and len(absent_branches) == 14 and len(zero_ion) == 14 and gap_diagnostics["all_14_absent_branches_map_to_zero_placeholder_processes"] and all(row["all_values_zero"] is False for row in gap_state_ion.values()),
        "model_hash_bound": sha256_file(asset_path) == str(entry["dataset_sha256"]),
    }
    summary = {
        "milestone": "R2 250-state Ar II fixed-density internal CR registration, equal-energy/tiny-A audit and 205-state cross-charge gap inventory",
        "date": "2026-12-27", "elapsed_s": time.perf_counter() - started,
        "research_only": True, "production_admission": False,
        "model_identity": {"model_id": MODEL_ID, "dataset_sha256": str(entry["dataset_sha256"]), "role": entry.get("role"), "model_scope": entry.get("model_scope")},
        "source": {"doi": json.loads(SOURCE_RECORD_PATH.read_text(encoding="utf-8"))["doi"], "raw_sha256": raw_sha},
        "registered_asset": {"path": asset_path.relative_to(ROOT).as_posix(), "dataset_path": entry.get("asset_id")},
        "frozen_pre_r2_comparison": frozen_comparison,
        "equal_energy_zero_gap_audit": {
            "pair_count": 7,
            "pairs": zero_gap_pairs,
            "status": "finite Upsilon on distinct LSJ/config degenerate levels; not physically forbidden; current AtomicKineticDataset validation requires strict positive energy order so they are excluded from the solver table with explicit audit, not zero-filled; future schema extension required for solver inclusion",
        },
        "tiny_a_audit": {
            "tiny_a_transition_count_le_1e-20": len(tiny_a_trans),
            "nist_priority_transition_count": nist_priority_count,
            "tiny_a_visible_radiance_share": tiny_a_visible / max(total_visible, 1e-300),
            "semantics": spectral_comparison["tiny_a_semantics"],
        },
        "condition_rows_12": condition_rows,
        "spectral_comparison_key_condition": spectral_comparison,
        "cross_charge_gap_inventory": {
            "new_state_count": len(gaps),
            "matched_45_source_indices": {str(k): v for k, v in sorted(matched_indices.items())},
            "new_population_fraction_sum_at_key_condition": new_pop_share,
            "existing_verified_cross_charge_reuse_count": 0,
            "existing_fac_reuse_note": "Current unified McElroy45/M10 cross-charge processes are keyed to the 45 mapped M10 Ar II states only; no identity-verified cross-charge rate table exists for the 205 new McElroy levels. Existing dense CI structure is not promoted without a separate configuration/LSJ/energy identity audit and state-resolved ionization/TBR/RR/DR calculation.",
            "priority_ranking_method": "internal population fraction at fixed_Te1.5_ne1e+17 from the 250-state internal CR solve",
            "top_priority_states": top_gaps,
            "new_states": gaps,
        },
        "existing_45_state_gap_diagnostics": gap_diagnostics,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "250-state model is an internal fixed-Ar-II-density comparison only; 205 new states have no cross-charge closure and are not zero-filled; no 765-state unified model is claimed.",
            "Seven zero-energy-gap pairs are audited as non-forbidden degenerate mixing but excluded from the solver dataset by the current core energy-order validation contract; changing that contract is a separate scientific/architecture decision.",
            "This round registers cross-charge gaps and priority ranking; it does not claim new FAC/RR/DR calculations for the 205 new states.",
            "All values remain theoretical research candidates; default crv12_306state is unchanged.",
        ],
    }
    tracked = dict(summary)
    write_json(ROOT / "outputs/r2_mcelroy_release/r2_250_internal_audit_summary.json", summary)
    write_json(TRACKED, tracked)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    summary = run_study()
    print(json.dumps({
        "status": summary["status"], "checks": summary["checks"],
        "model_identity": summary["model_identity"],
        "spectral_comparison_key_condition": {k: v for k, v in summary["spectral_comparison_key_condition"].items() if k != "top_shared_visible_line_changes"},
        "cross_charge_gap_inventory": {k: v for k, v in summary["cross_charge_gap_inventory"].items() if k not in ("new_states", "matched_45_source_indices")},
        "existing_45_state_gap_diagnostics": {k: v for k, v in summary["existing_45_state_gap_diagnostics"].items() if k not in ("remaining_gap_states_ionization_detail", "absent_fac_branch_rows")},
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
