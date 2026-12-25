# ruff: noqa: E501
"""CR v1.3 M3-02 radiative cascade network audit.

Verifies transition direction, energy gaps, Einstein A consistency, branching ratios and
radiative lifetimes; compares the E20 new-state transition table with the FAC TR text
table; computes population-weighted radiative cascade destinations for representative
conditions; and records the existing one-factor channel sensitivity evidence.
"""

from __future__ import annotations

import argparse
import json
import re
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels, parse_fac_transition_table
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.atomic.state_roles import StateRole
from arspectwin.simulate.cr_metrics import solve_and_measure
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_model_entry,
    load_registry,
    state_roles_for_derived_dataset,
)
from scripts.akd_common import new_run_dir, write_json

TRACKED = ROOT / "docs/CRV13_M3_RADIATIVE_AUDIT_SUMMARY.json"
ASSEMBLY = ROOT / "docs/CRV13_SPD_ASSEMBLY_SUMMARY.json"
CONVERGENCE = ROOT / "docs/CRV13_CONVERGENCE_SUMMARY.json"
KEY_CONDITIONS = (("fixed_ne", 1.5, 1e18, "fixed_Te1.5_ne1e+18"), ("quasineutral", 1.5, None, "quasineutral_Te1.5"))
WAVELENGTH_CONST = 1239.841984
LOW_GROUP_CONFIGS = {"3p6", "3p54s1", "3p54p1", "3p53d1", "3p55s1", "3p55p1", "3p54d1", "3p55d1", "3p56d1", "3p54f1", "3p55f1"}


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _norm(conf: str) -> str:
    return str(conf).replace(".", "").replace(" ", "")


def _destination_config(level: Any) -> str:
    if level.level_id.startswith("ArI:CRV13_"):
        return _norm(level.configuration)
    if "superlevel" in str(level.configuration):
        return str(level.configuration)
    return str(level.configuration)


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m3_radiative", run_id)
    assembly = _load(ASSEMBLY)
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    e20 = AtomicKineticDataset.model_validate_json((ROOT / assembly["models"]["E20_explicit_n11_20"]["dataset_path"]).read_text(encoding="utf-8"))
    roles = state_roles_for_derived_dataset(base_entry, e20)
    levels = {lv.level_id: lv for lv in e20.snapshot.levels}
    new_ids = {sid for sid in levels if sid.startswith("ArI:CRV13_")}
    # --- Structural audit of transitions ---
    duplicate_pairs = len(e20.snapshot.transitions) - len({(t.upper_level_id, t.lower_level_id) for t in e20.snapshot.transitions})
    bad_direction = 0
    max_wavelength_dev_nm = 0.0
    nonpositive_a = 0
    for tr in e20.snapshot.transitions:
        gap = float(levels[tr.upper_level_id].energy_eV) - float(levels[tr.lower_level_id].energy_eV)
        if gap <= 0:
            bad_direction += 1
            continue
        if float(tr.einstein_a_s) <= 0:
            nonpositive_a += 1
        max_wavelength_dev_nm = max(max_wavelength_dev_nm, abs(float(tr.wavelength_nm) - WAVELENGTH_CONST / gap))
    # --- FAC TR vs E20 transition-by-transition check (levels and Einstein A) ---
    fac_dir = ROOT / assembly["fac_inputs"]["fac_dir"]
    tr_rows = parse_fac_transition_table(fac_dir / "spd.tr.txt")
    fast_lev = parse_fac_levels(fac_dir / "spd.lev")
    new_ids = {sid for sid in levels if sid.startswith("ArI:CRV13_")}

    def two_j_of(level: Any) -> int:
        value = getattr(level, "j_value", None)
        if value is not None and str(value).strip():
            text = str(value).strip()
            try:
                if "/" in text:
                    num, den = text.split("/", 1)
                    return int(round(2.0 * float(num) / float(den)))
                return int(round(2.0 * float(text)))
            except (ValueError, ZeroDivisionError):
                pass
        return int(level.degeneracy) - 1

    base_candidates: dict[tuple[str, int], list[Any]] = defaultdict(list)
    new_candidates: dict[tuple[str, int], list[Any]] = defaultdict(list)
    for lv in e20.snapshot.levels:
        if lv.species != "ArI" or "superlevel" in str(lv.configuration):
            continue
        conf_norm = _norm(lv.configuration)
        two_j = two_j_of(lv)
        if lv.level_id in new_ids:
            new_candidates[(conf_norm, two_j)].append(lv)
        elif conf_norm == "3s23p6":
            base_candidates[("3p6", 0)].append(lv)
        elif conf_norm.startswith("3s23p5") and conf_norm.endswith("4s"):
            base_candidates[("3p54s1", two_j)].append(lv)
        elif conf_norm.startswith("3s23p5") and conf_norm.endswith("4p"):
            base_candidates[("3p54p1", two_j)].append(lv)
        elif re.fullmatch(r"3p5\d+[spdfghi]1", conf_norm):
            base_candidates[(conf_norm, two_j)].append(lv)
    for collection in (base_candidates, new_candidates):
        for key in collection:
            collection[key].sort(key=lambda lv: float(lv.energy_eV))
    fast_groups: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for lv in fast_lev:
        fast_groups[(_norm(lv["configuration"]), int(lv["two_j"]))].append(lv)
    fast_to_model: dict[int, str] = {}
    mapping_errors: list[str] = []
    for key, items in fast_groups.items():
        items = sorted(items, key=lambda lv: float(lv["energy_eV"]))
        conf, _two_j = key
        match = re.fullmatch(r"3p5(\d+)([spd])1", conf)
        if match is not None and 11 <= int(match.group(1)) <= 20:
            targets = new_candidates.get(key, [])
        elif conf == "3p5":
            # two Ar II 3p5 parent levels in the fast structure; they are not transition endpoints of TR/CE in this model.
            continue
        elif conf in LOW_GROUP_CONFIGS or re.fullmatch(r"3p5\d+[spdfghi]1", conf):
            targets = base_candidates.get(key, [])
        else:
            mapping_errors.append(f"unexpected fast configuration {conf}")
            continue
        if len(targets) != len(items):
            mapping_errors.append(f"count mismatch for {key}: fast={len(items)} model={len(targets)}")
            continue
        for item, target in zip(items, targets, strict=True):
            fast_to_model[int(item["index"])] = target.level_id
    fast_energy = {int(lv["index"]): float(lv["energy_eV"]) for lv in fast_lev}
    model_tr_a = {
        (t.upper_level_id, t.lower_level_id): float(t.einstein_a_s)
        for t in e20.snapshot.transitions
        if t.upper_level_id in new_ids
    }
    tr_pairs: dict[tuple[str, str], float] = {}
    unmapped_tr_lower = 0
    for row in tr_rows:
        up_idx, lo_idx = int(row["upper_index"]), int(row["lower_index"])
        up_sid = fast_to_model.get(up_idx)
        if up_sid is None or up_sid not in new_ids or row["a_s"] <= 0:
            continue
        if fast_energy[up_idx] <= fast_energy[lo_idx]:
            continue
        lo_sid = fast_to_model.get(lo_idx)
        if lo_sid is None:
            unmapped_tr_lower += 1
            continue
        tr_pairs[(up_sid, lo_sid)] = float(row["a_s"])
    missing_in_model = sorted(set(tr_pairs) - set(model_tr_a))
    extra_in_model = sorted(set(model_tr_a) - set(tr_pairs))
    max_a_rel_diff = 0.0
    for key in set(tr_pairs) & set(model_tr_a):
        if tr_pairs[key] > 0:
            max_a_rel_diff = max(max_a_rel_diff, abs(model_tr_a[key] - tr_pairs[key]) / tr_pairs[key])
    fac_tr_check = {
        "fast_to_model_unmapped_levels": len(fast_lev) - len(fast_to_model),
        "mapping_errors": mapping_errors,
        "fac_tr_pairs_compared": len(set(tr_pairs) & set(model_tr_a)),
        "fac_tr_rows_missing_in_model": len(missing_in_model),
        "model_transitions_missing_in_fac_tr": len(extra_in_model),
        "unmapped_tr_lower_rows": unmapped_tr_lower,
        "max_relative_A_difference": max_a_rel_diff,
    }
    # per-configuration total-A comparison (aggregate view retained for reporting)
    fac_a_by_config: dict[str, float] = defaultdict(float)
    fac_count_by_config: dict[str, int] = defaultdict(int)
    model_a_by_config: dict[str, float] = defaultdict(float)
    model_count_by_config: dict[str, int] = defaultdict(int)
    for (up_sid, _lo_sid), a_value in tr_pairs.items():
        conf = _norm(levels[up_sid].configuration)
        fac_a_by_config[conf] += a_value
        fac_count_by_config[conf] += 1
    for (up_sid, _lo_sid), a_value in model_tr_a.items():
        conf = _norm(levels[up_sid].configuration)
        model_a_by_config[conf] += a_value
        model_count_by_config[conf] += 1
    config_mismatch = []
    for conf in sorted(set(fac_a_by_config) | set(model_a_by_config)):
        fac_count = int(fac_count_by_config.get(conf, 0))
        model_count = int(model_count_by_config.get(conf, 0))
        fac_a = fac_a_by_config.get(conf, 0.0)
        model_a = model_a_by_config.get(conf, 0.0)
        a_rel = abs(model_a - fac_a) / abs(fac_a) if fac_a else None
        if fac_count != model_count or (a_rel is not None and a_rel > 1e-9):
            config_mismatch.append({"configuration": conf, "fac_transition_rows": fac_count, "model_transitions": model_count, "total_A_relative_difference": a_rel})
    # --- Radiative lifetimes and branch destinations for new states ---
    outgoing: dict[str, list[tuple[str, float]]] = defaultdict(list)
    for tr in e20.snapshot.transitions:
        if tr.upper_level_id in new_ids:
            outgoing[tr.upper_level_id].append((tr.lower_level_id, float(tr.einstein_a_s)))
    lifetimes = []
    for sid in sorted(new_ids):
        total_a = float(sum(a for _lo, a in outgoing[sid]))
        top = sorted(outgoing[sid], key=lambda x: -x[1])[:3]
        lifetimes.append({
            "state_id": sid, "a_total_s-1": total_a, "radiative_lifetime_s": (1.0 / total_a if total_a > 0 else None),
            "transition_count": len(outgoing[sid]),
            "top_branches": [{"lower": lo, "lower_config": str(levels[lo].configuration), "a_s-1": a, "branching": a / total_a if total_a > 0 else None} for lo, a in top],
        })
    a_totals = np.asarray([row["a_total_s-1"] for row in lifetimes], dtype=np.float64)
    no_outgoing_new = [row["state_id"] for row in lifetimes if row["a_total_s-1"] <= 0]
    # --- Population-weighted cascade flux for key conditions (upper states restricted to Ar I high states) ---
    high_ids = {sid for sid, role in roles.items() if role in (StateRole.EXPLICIT_HIGH_RYDBERG, StateRole.HIGH_RYDBERG_SUPERLEVEL)}
    low_ids = {sid for sid, role in roles.items() if role is StateRole.LOW_STATE}
    cascade_conditions: dict[str, Any] = {}
    for mode, te, ne, label in KEY_CONDITIONS:
        measured = solve_and_measure(e20, roles=roles, mode=mode, te_eV=te, ne_m3=ne, total_ar_m3=1e18)
        pops = measured["populations_m3"]
        upper_flux: Counter[str] = Counter()
        to_low = 0.0
        to_non_low_ari = 0.0
        to_non_ari = 0.0
        for tr in e20.snapshot.transitions:
            up, lo = tr.upper_level_id, tr.lower_level_id
            if up not in high_ids:
                continue
            flux = float(pops[up]) * float(tr.einstein_a_s)
            upper_flux[up] += flux
            if lo in low_ids:
                to_low += flux
            elif levels[lo].species == "ArI":
                to_non_low_ari += flux
            else:
                to_non_ari += flux
        total_rad = to_low + to_non_low_ari + to_non_ari
        top_states = []
        for sid, flux in upper_flux.most_common(12):
            total_a = float(sum(a for _lo, a in outgoing[sid])) if sid in new_ids else None
            dest: Counter[str] = Counter()
            for tr in e20.snapshot.transitions:
                if tr.upper_level_id == sid:
                    dest[_destination_config(levels[tr.lower_level_id])] += float(pops[sid]) * float(tr.einstein_a_s)
            dest_total = float(sum(dest.values())) or 1.0
            top_states.append({
                "state_id": sid, "configuration": str(levels[sid].configuration), "population_fraction": float(pops[sid]) / 1e18,
                "radiative_flux_m-3_s-1": flux, "a_total_s-1": total_a,
                "cascade_destinations": [{"lower_configuration": cfg, "share": val / dest_total} for cfg, val in dest.most_common(4)],
            })
        cascade_conditions[label] = {
            "ne_m3": float(measured["ne_m3"]), "fractions": measured["fractions"],
            "total_high_radiative_flux_m-3_s-1": total_rad,
            "radiative_flux_to_low_share": to_low / total_rad if total_rad > 0 else None,
            "radiative_flux_to_non_low_share": (to_non_low_ari + to_non_ari) / total_rad if total_rad > 0 else None,
            "radiative_flux_to_non_ari_share": to_non_ari / total_rad if total_rad > 0 else None,
            "top_radiating_upper_states": top_states,
        }
    # --- RR / DR parent constraints ---
    rr_new = [p for p in e20.processes if p.recombination_mechanism == "radiative" and p.to_level_id in new_ids]
    dr_all = [p for p in e20.processes if p.recombination_mechanism == "dielectronic"]
    dr_ar2_to_low = sum(1 for p in dr_all if levels[p.from_level_id].species == "ArII" and levels[p.to_level_id].species == "ArI" and p.to_level_id in {sid for sid, role in roles.items() if role is StateRole.LOW_STATE})
    dr_ar3_to_ar2 = sum(1 for p in dr_all if levels[p.from_level_id].species == "ArIII" and levels[p.to_level_id].species == "ArII")
    dr_touches_high = sum(1 for p in dr_all if p.to_level_id in new_ids or p.from_level_id in new_ids)
    dr_composition_ok = len(dr_all) == 3 and dr_ar2_to_low == 2 and dr_ar3_to_ar2 == 1 and dr_touches_high == 0
    rr_parents = Counter(p.from_level_id for p in rr_new)
    rr_by_state: Counter[str] = Counter()
    for proc in rr_new:
        rr_by_state[proc.to_level_id] += 1
    rr_complete_two_parents = all(rr_by_state[sid] == 2 for sid in new_ids) and set(rr_parents) == {"ArII:T01", "ArII:T02"}
    # --- Existing one-factor evidence from CR v1.3 ---
    conv = _load(CONVERGENCE)
    factor = conv.get("factor_attribution_key_conditions", {})
    factor_summary = {}
    for fname, per_cond in factor.items():
        factor_summary[fname] = {
            cond: {
                "max_fraction_diff_pp": max(abs(row["fraction_delta"][sp] * 100) for sp in ("ArI", "ArII", "ArIII")),
                "visible_NIR_relative_change": row["visible_NIR_relative_change"],
                "net_high_effective_rate_relative_change": row["net_high_effective_rate_relative_change"],
            }
            for cond, row in per_cond.items()
        }
    checks = {
        "transitions_direction_and_wavelength_consistent": bad_direction == 0 and max_wavelength_dev_nm < 1e-3 and nonpositive_a == 0,
        "no_duplicate_upper_lower_transition_pairs": duplicate_pairs == 0,
        "all_new_states_have_outgoing_radiative_decay": len(no_outgoing_new) == 0,
        "fac_tr_transition_A_level_match": len(mapping_errors) == 0 and fac_tr_check["fac_tr_rows_missing_in_model"] == 0 and fac_tr_check["model_transitions_missing_in_fac_tr"] == 0 and fac_tr_check["max_relative_A_difference"] < 1e-9 and fac_tr_check["unmapped_tr_lower_rows"] == 0,
        "fac_tr_configuration_counts_match_model": len(config_mismatch) == 0,
        "cascade_destinations_computed_for_key_conditions": all("top_radiating_upper_states" in v for v in cascade_conditions.values()),
        "cascade_shares_within_unit_interval": all(
            0.0 <= float(v["radiative_flux_to_low_share"]) <= 1.0 and 0.0 <= float(v["radiative_flux_to_non_low_share"]) <= 1.0
            and abs(float(v["radiative_flux_to_low_share"]) + float(v["radiative_flux_to_non_low_share"]) - 1.0) < 1e-12
            for v in cascade_conditions.values()
        ),
        "rr_two_parent_constraint_complete": rr_complete_two_parents,
        "dr_constraint_unchanged_only_low_and_ar3": bool(dr_composition_ok),
        "one_factor_evidence_recorded": bool(factor_summary),
    }
    summary = {
        "milestone": "CR v1.3 M3-02 radiative cascade network audit and one-factor sensitivity record",
        "date": "2026-12-25", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "transition_count_E20": len(e20.snapshot.transitions),
        "new_state_transition_count": sum(len(v) for v in outgoing.values()),
        "new_state_a_total_min_s-1": float(np.min(a_totals)), "new_state_a_total_max_s-1": float(np.max(a_totals)),
        "new_state_radiative_lifetime_range_s": [float(1.0 / np.max(a_totals)), float(1.0 / np.min(a_totals))],
        "fac_tr_transition_level_check": fac_tr_check,
        "fac_tr_configuration_mismatches": config_mismatch,
        "rr_new_process_count": len(rr_new), "rr_parent_counts": dict(rr_parents),
        "dr_process_count": len(dr_all),
        "dr_composition": {"ar2_to_low": dr_ar2_to_low, "ar3_to_ar2": dr_ar3_to_ar2, "touches_explicit_high": dr_touches_high},
        "cascade_conditions": cascade_conditions,
        "representative_lifetimes": [row for row in lifetimes if row["state_id"] in ("ArI:CRV13_11s_tj4_r0", "ArI:CRV13_15d_tj8_r0", "ArI:CRV13_19p_tj2_r1", "ArI:CRV13_20d_tj6_r2", "ArI:CRV13_20s_tj2_r0")],
        "one_factor_sensitivity_crv13": factor_summary,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "DR final-state branching to high states remains unresolved; only the 2 Ar II->low and 1 Ar III->Ar II DR processes exist and the Arnold total-rate constraint is kept.",
            "Radiative cascade diagnostics are structural model results, not experimental validation or confidence intervals; the high-state radiative flux share uses Ar I high upper states defined by the state-role manifest (low/superlevel split explicit).",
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
        "run_id": s["run_id"], "status": s["status"], "checks": s["checks"],
        "lifetime_range": s["new_state_radiative_lifetime_range_s"],
        "mismatches": s["fac_tr_configuration_mismatches"][:5],
        "cascade": {k: {"total_flux": v["total_high_radiative_flux_m-3_s-1"], "to_low_share": v["radiative_flux_to_low_share"], "top": [t["state_id"] for t in v["top_radiating_upper_states"][:5]]} for k, v in s["cascade_conditions"].items()},
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
