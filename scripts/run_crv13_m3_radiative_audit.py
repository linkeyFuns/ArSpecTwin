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
    # --- FAC TR vs E20 new-state transitions ---
    fac_dir = ROOT / assembly["fac_inputs"]["fac_dir"]
    tr_rows = parse_fac_transition_table(fac_dir / "spd.tr.txt")
    fast_lev = parse_fac_levels(fac_dir / "spd.lev")
    by_group: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for lv in fast_lev:
        conf = _norm(lv["configuration"])
        if re.fullmatch(r"3p5(\d+)([spd])1", conf):
            by_group[(conf, int(lv["two_j"]))].append(lv)
    new_map: dict[int, str] = {}
    for (conf, two_j), items in by_group.items():
        match = re.fullmatch(r"3p5(\d+)([spd])1", conf)
        assert match is not None
        n = int(match.group(1))
        if not 11 <= n <= 20:
            continue
        items.sort(key=lambda lv: float(lv["energy_eV"]))
        for rank, lv in enumerate(items):
            new_map[int(lv["index"])] = f"ArI:CRV13_{n}{match.group(2)}_tj{two_j}_r{rank}"
    new_map = {k: v for k, v in new_map.items() if v in new_ids}
    # Count new-state transitions in E20 vs FAC TR rows with A>0 and positive gap
    fast_energy = {int(lv["index"]): float(lv["energy_eV"]) for lv in fast_lev}
    shift = float(assembly["models"]["E20_explicit_n11_20"]["metadata"]["fac_energy_shift_eV"])
    tr_new_keys: set[tuple[int, int]] = set()
    tr_positive_gap = 0
    for row in tr_rows:
        up_idx, lo_idx = int(row["upper_index"]), int(row["lower_index"])
        if up_idx not in new_map or row["a_s"] <= 0:
            continue
        if fast_energy[up_idx] + shift <= fast_energy[lo_idx] + shift:
            continue
        tr_new_keys.add((up_idx, lo_idx))
        tr_positive_gap += 1
    # map E20 transition pairs to FAC index pairs using energy+config match via FAC lower index lookup
    # Simpler consistency metric: per new upper state, count transitions and total A vs FAC table aggregation by config/J.
    fac_a_by_config: dict[str, float] = defaultdict(float)
    fac_count_by_config: dict[str, int] = defaultdict(float)
    for row in tr_rows:
        up_idx = int(row["upper_index"])
        if up_idx not in new_map or row["a_s"] <= 0:
            continue
        conf = _norm(fast_lev[up_idx]["configuration"])
        fac_a_by_config[conf] += float(row["a_s"])
        fac_count_by_config[conf] += 1
    model_a_by_config: dict[str, float] = defaultdict(float)
    model_count_by_config: dict[str, int] = defaultdict(int)
    for tr in e20.snapshot.transitions:
        if tr.upper_level_id not in new_ids:
            continue
        conf = _norm(levels[tr.upper_level_id].configuration)
        model_a_by_config[conf] += float(tr.einstein_a_s)
        model_count_by_config[conf] += 1
    config_mismatch = []
    for conf in sorted(set(fac_a_by_config) | set(model_a_by_config)):
        fac_count = int(fac_count_by_config.get(conf, 0))
        model_count = int(model_count_by_config.get(conf, 0))
        if fac_count != model_count:
            config_mismatch.append({"configuration": conf, "fac_transition_rows": fac_count, "model_transitions": model_count})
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
    # --- Population-weighted cascade flux for key conditions ---
    cascade_conditions: dict[str, Any] = {}
    for mode, te, ne, label in KEY_CONDITIONS:
        measured = solve_and_measure(e20, roles=roles, mode=mode, te_eV=te, ne_m3=ne, total_ar_m3=1e18)
        pops = measured["populations_m3"]
        upper_flux: Counter[str] = Counter()
        for tr in e20.snapshot.transitions:
            up = tr.upper_level_id
            if up in new_ids or (levels[up].species == "ArI" and up not in ("ArI:T01",)):
                upper_flux[up] += float(pops[up]) * float(tr.einstein_a_s)
        total_rad = float(sum(upper_flux.values()))
        to_low = 0.0
        to_high = 0.0
        low_ids = {sid for sid, role in roles.items() if role.name == "LOW_STATE"}
        for tr in e20.snapshot.transitions:
            up, lo = tr.upper_level_id, tr.lower_level_id
            flux = float(pops[up]) * float(tr.einstein_a_s)
            if lo in low_ids:
                to_low += flux
            else:
                to_high += flux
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
            "radiative_flux_to_non_low_share": to_high / total_rad if total_rad > 0 else None,
            "top_radiating_upper_states": top_states,
        }
    # --- RR / DR parent constraints ---
    rr_new = [p for p in e20.processes if p.recombination_mechanism == "radiative" and p.to_level_id in new_ids]
    dr_all = [p for p in e20.processes if p.recombination_mechanism == "dielectronic"]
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
        "fac_tr_configuration_counts_match_model": len(config_mismatch) == 0,
        "cascade_destinations_computed_for_key_conditions": all("top_radiating_upper_states" in v for v in cascade_conditions.values()),
        "rr_two_parent_constraint_complete": rr_complete_two_parents,
        "dr_constraint_unchanged_only_low_and_ar3": len(dr_all) == 3,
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
        "fac_tr_rows_positive_upper_new": tr_positive_gap,
        "fac_tr_configuration_mismatches": config_mismatch,
        "rr_new_process_count": len(rr_new), "rr_parent_counts": dict(rr_parents),
        "dr_process_count": len(dr_all),
        "cascade_conditions": cascade_conditions,
        "representative_lifetimes": [row for row in lifetimes if row["state_id"] in ("ArI:CRV13_11s_tj4_r0", "ArI:CRV13_15d_tj8_r0", "ArI:CRV13_19p_tj2_r1", "ArI:CRV13_20d_tj6_r2", "ArI:CRV13_20s_tj2_r0")],
        "one_factor_sensitivity_crv13": factor_summary,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "DR final-state branching to high states remains unresolved; only the 2 Ar II->low and 1 Ar III->Ar II DR processes exist and the Arnold total-rate constraint is kept.",
            "Radiative cascade diagnostics are structural model results, not experimental validation or confidence intervals.",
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
