# ruff: noqa: E501
"""McElroy 2024 Ar II single-factor replacement model on original 45 Ar II states + 12-condition/transient regression."""

from __future__ import annotations

import argparse
import json
import time
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
from scipy.integrate import solve_ivp

from arspectwin.atomic.adf_parsers import parse_adf04_fixed_ityp3
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_adapters import (
    adf04_fixed_rate_processes_from_parsed,
)
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.schemas import LicenseStatus, SourceRecord
from arspectwin.simulate.cr_metrics import (
    DEFAULT_CONVERGENCE_BUDGET,
    DEFAULT_LOS_M,
    solve_and_measure,
)
from arspectwin.simulate.cr_model_registry import (
    get_model_entry,
    load_registry,
    resolve_model_asset,
    state_roles_for_derived_dataset,
)
from scripts.akd_common import new_run_dir, write_json
from scripts.ar1_4s_classification import classify_ar1_4s_levels
from scripts.run_akd65_multicondition_cr import _solve_fixed
from scripts.run_crv13_m4_regression import (
    FROZEN_BUDGET,
    TOTAL,
    _all_conditions,
    _pair_row,
    _read_json,
    _snapshot,
)

ROOT = Path(__file__).resolve().parents[1]
TRACKED = ROOT / "docs/MCELROY_2024_AR2_SINGLE_FACTOR_SUMMARY.json"
MAPPING_SUMMARY = ROOT / "docs/MCELROY_2024_AR2_MAPPING_AUDIT_SUMMARY.json"
MODEL_ID = "crv13_m10_explicit_560"
MC_SOURCE_ID = "mcelroy-2024-ar2-adf04"
MC_PROCESS_PREFIX = "mcelroy2024"
TE_GRID = tuple(round(1.0 + 0.25 * i, 2) for i in range(15))


def _transient_check(dataset: AtomicKineticDataset, te_eV: float, ne_m3: float, total: float, high_metastable: bool) -> dict[str, Any]:
    solved = _solve_fixed(dataset, te_eV, ne_m3, total)
    state_ids = solved["state_ids"]
    levels = list(dataset.snapshot.levels)
    index = {sid: i for i, sid in enumerate(state_ids)}
    ground = next(lv.level_id for lv in levels if lv.species == "ArI" and (lv.configuration or "").replace(".", "") == "3s23p6")
    metastable = list(classify_ar1_4s_levels(levels)["metastable"])
    y0 = np.zeros(len(state_ids), dtype=np.float64)
    if high_metastable:
        y0[index[ground]] = 0.8 * total
        for sid in metastable:
            if sid in index:
                y0[index[sid]] += 0.2 * total / max(len(metastable), 1)
    else:
        y0[index[ground]] = total
    matrix = np.asarray(solved["matrix"], dtype=np.float64)
    diag = np.arange(matrix.shape[0])
    matrix[diag, diag] -= matrix.sum(axis=0)
    steady = np.asarray(solved["population_m3"], dtype=np.float64)
    ar1 = np.asarray([i for i, lv in enumerate(levels) if lv.species == "ArI"], dtype=int)
    ar2 = np.asarray([i for i, lv in enumerate(levels) if lv.species == "ArII"], dtype=int)
    ar3 = np.asarray([i for i, lv in enumerate(levels) if lv.species == "ArIII"], dtype=int)

    def fractions(y: np.ndarray) -> dict[str, float]:
        s = max(float(y.sum()), 1e-300)
        return {"ArI": float(y[ar1].sum() / s), "ArII": float(y[ar2].sum() / s), "ArIII": float(y[ar3].sum() / s)}

    sol = solve_ivp(
        lambda _t, y: matrix @ y, (0.0, 100.0), y0, method="BDF", jac=matrix,
        rtol=1e-7, atol=np.full(len(state_ids), max(total * 1e-12, 1.0)),
    )
    if not sol.success:
        raise RuntimeError(f"transient solver failed: {sol.message}")
    y_end = sol.y[:, -1]
    mass_err = float(np.max(np.abs(sol.y.sum(axis=0) - total) / total))
    return {
        "initialization": "metastable_20pct_4s" if high_metastable else "ground",
        "te_eV": te_eV, "ne_m3": ne_m3, "total_ar_m3": total,
        "steady_fractions": fractions(steady),
        "final_fractions": fractions(y_end),
        "final_minus_steady_ArI_fraction": abs(float(y_end[ar1].sum() / y_end.sum()) - float(steady[ar1].sum() / steady.sum())),
        "mass_relative_error": mass_err,
        "final_time_s": 100.0,
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("mcelroy_ar2_single_factor", run_id)
    mapping = _read_json(MAPPING_SUMMARY)
    if mapping["status"] != "PASS_RESEARCH_CANDIDATE":
        raise ValueError("McElroy mapping audit is not passing")
    registry = load_registry()
    entry = get_model_entry(registry, MODEL_ID)
    base_path = Path(resolve_model_asset(entry)["path"])
    if sha256_file(base_path) != str(entry["dataset_sha256"]):
        raise ValueError("M10 base model hash mismatch")
    base = AtomicKineticDataset.model_validate_json(base_path.read_text(encoding="utf-8"))
    asset_record = _read_json(ROOT / "docs/MCELROY_2024_AR2_SOURCE_RECORD.json")
    mc_path = ROOT / asset_record["raw_file"]["local_source_path"]
    if not mc_path.is_file():
        raise FileNotFoundError(f"McElroy raw file missing: {mc_path}")
    raw_sha = sha256_file(mc_path)
    if raw_sha != asset_record["raw_file"]["sha256"]:
        raise ValueError("McElroy raw SHA mismatch")
    parsed = parse_adf04_fixed_ityp3(mc_path.read_text(encoding="utf-8", errors="replace"), filename=mc_path.name, source_sha256=raw_sha)
    endpoints = {int(row["mcelroy_index"]): str(row["state_id"]) for row in mapping["mapping_rows"]}
    if len(endpoints) != 45 or set(endpoints.values()) != {lv.level_id for lv in base.snapshot.levels if lv.species == "ArII"}:
        raise ValueError("McElroy mapping does not cover exactly the 45 M10 Ar II states")
    level_by_id = {lv.level_id: lv for lv in base.snapshot.levels}
    target_deg = {idx: int(level_by_id[sid].degeneracy) for idx, sid in endpoints.items()}
    target_energy_by_idx = {idx: float(level_by_id[sid].energy_eV) for idx, sid in endpoints.items()}
    mc_processes, conversion_audit = adf04_fixed_rate_processes_from_parsed(
        parsed, endpoints_by_index=endpoints, source_id=MC_SOURCE_ID,
        temperature_grid_eV=TE_GRID, process_id_prefix=MC_PROCESS_PREFIX,
        lower_energies_target_eV=target_energy_by_idx, target_degeneracies=target_deg,
    )
    if conversion_audit["converted_pairs"] != 990 or len(mc_processes) != 1980:
        raise ValueError(f"unexpected McElroy conversion counts: {conversion_audit}")
    ar2_ids = set(endpoints.values())
    removed = [p for p in base.processes if p.kind in ("excitation", "deexcitation") and p.from_level_id in ar2_ids and p.to_level_id in ar2_ids]
    removed_source_counts: dict[str, int] = {}
    for p in removed:
        removed_source_counts[p.source_id] = removed_source_counts.get(p.source_id, 0) + 1
    removed_ids = {p.process_id for p in removed}
    new_processes = [p for p in base.processes if p.process_id not in removed_ids]
    existing_ids = {p.process_id for p in new_processes}
    if any(p.process_id in existing_ids for p in mc_processes):
        raise ValueError("McElroy process id collides with existing process id")
    new_processes.extend(mc_processes)
    sources = list(base.snapshot.sources)
    if all(s.source_id != MC_SOURCE_ID for s in sources):
        sources.append(SourceRecord(
            source_id=MC_SOURCE_ID,
            source_version="McElroy-2024-ar_ii_correct_bp_3-ADF04-ITYP3",
            access_date=date(2026, 12, 27),
            source_hash=f"sha256:{raw_sha}",
            license_status=LicenseStatus.REVIEWED,
        ))
    snapshot = base.snapshot.model_copy(update={
        "snapshot_id": str(base.snapshot.snapshot_id) + "-mcelroy2024-ar2-internal-v1.0.0",
        "sources": tuple(sources),
    })
    reduced = base.model_copy(update={"snapshot": snapshot, "processes": tuple(new_processes)})
    dataset_path = out_dir / "M10E20_mcelroy45_dataset.json"
    write_json(dataset_path, reduced.model_dump(mode="json"))
    model_sha = sha256_file(dataset_path)
    # Full 12-condition regression: original M10 vs 45-state McElroy replacement.
    base_entry = get_model_entry(registry, "crv12_306state")
    roles_base = state_roles_for_derived_dataset(base_entry, base)
    roles_new = state_roles_for_derived_dataset(base_entry, reduced)
    conditions = _all_conditions()
    base_results: dict[str, dict[str, Any]] = {}
    new_results: dict[str, dict[str, Any]] = {}
    rows: list[dict[str, Any]] = []
    for cond in conditions:
        rb = solve_and_measure(base, roles=roles_base, mode=cond["mode"], te_eV=cond["te_eV"], ne_m3=cond["ne_m3"], total_ar_m3=TOTAL, los_m=DEFAULT_LOS_M)
        rn = solve_and_measure(reduced, roles=roles_new, mode=cond["mode"], te_eV=cond["te_eV"], ne_m3=cond["ne_m3"], total_ar_m3=TOTAL, los_m=DEFAULT_LOS_M)
        sb, sn = _snapshot(base, rb), _snapshot(reduced, rn)
        base_results[cond["condition"]] = sb
        new_results[cond["condition"]] = sn
        row = _pair_row(sb, sn, "M10_base", "M10_mcelroy45", cond)
        # Key ArII line radiance comparison from full visible line map.
        base_lines = rb.get("visible_line_radiances_W_m2_sr", {})
        new_lines = rn.get("visible_line_radiances_W_m2_sr", {})
        ar2_line_changes = []
        transition_map = {tr.transition_id: tr for tr in base.snapshot.transitions}
        for tid, rad in sorted(base_lines.items(), key=lambda kv: -kv[1]):
            tr = transition_map.get(tid)
            if tr is None or tr.upper_level_id not in ar2_ids:
                continue
            new_rad = new_lines.get(tid, 0.0)
            if rad <= 0 or new_rad <= 0:
                continue
            ar2_line_changes.append({
                "transition_id": tid,
                "wavelength_nm": float(tr.wavelength_nm),
                "base_radiance_W_m2_sr": float(rad),
                "new_radiance_W_m2_sr": float(new_rad),
                "signed_relative_change": float((new_rad - rad) / rad),
                "abs_relative_change": abs(float((new_rad - rad) / rad)),
            })
        rows.append({
            "condition": cond["condition"], "mode": cond["mode"], "te_eV": cond["te_eV"], "ne_m3": cond["ne_m3"],
            "base_fractions": sb["fractions"], "new_fractions": sn["fractions"],
            "fraction_delta_signed_pp": row["fraction_delta_signed_pp"],
            "charge_fraction_max_abs_change_pp": row["charge_fraction_max_abs_change_pp"],
            "visible_NIR_abs_relative_change": row["visible_NIR_abs_relative_change"],
            "main_nonweak_line_max_abs_relative_change": row["main_nonweak_line_max_abs_relative_change"],
            "net_high_effective_rate_abs_relative_change": row["net_high_effective_rate_abs_relative_change"],
            "net_high_flux_abs_delta_m-3_s-1": row["net_high_flux_abs_delta_m-3_s-1"],
            "key_ratio_ArII_480p74_over_434p93": {"base": sb.get("key_ratio_ArII_480p74_over_434p93"), "new": sn.get("key_ratio_ArII_480p74_over_434p93")},
            "key_ArII_line_count": len(ar2_line_changes),
            "top_ArII_lines": ar2_line_changes[:8],
            "max_abs_relative_change_ArII_visible_lines": max((x["abs_relative_change"] for x in ar2_line_changes), default=None),
            "criteria": row["criteria"],
            "all_criteria_met": row["all_criteria_met"],
        })
        print(f"McElroy single-factor solved {cond['condition']}", flush=True)
    # Transient checks at Te=1.5/ne=1e17 (ground and 20% metastable) for both models.
    transients = {}
    for case, high_meta in (("ground", False), ("metastable_20pct_4s", True)):
        tb = _transient_check(base, 1.5, 1e17, TOTAL, high_meta)
        tn = _transient_check(reduced, 1.5, 1e17, TOTAL, high_meta)
        transients[case] = {
            "base": tb, "new": tn,
            "final_ArI_fraction_delta": tn["final_fractions"]["ArI"] - tb["final_fractions"]["ArI"],
            "final_ArII_fraction_delta": tn["final_fractions"]["ArII"] - tb["final_fractions"]["ArII"],
            "final_ArIII_fraction_delta": tn["final_fractions"]["ArIII"] - tb["final_fractions"]["ArIII"],
            "final_vs_steady_ArI_difference_new": tn["final_minus_steady_ArI_fraction"],
            "mass_error_new": tn["mass_relative_error"],
        }
    passed = sum(1 for r in rows if r["all_criteria_met"])
    max_frac_pp = max(abs(r["charge_fraction_max_abs_change_pp"]) for r in rows)
    max_vis = max(r["visible_NIR_abs_relative_change"] for r in rows)
    checks = {
        "base_model_hash_is_registered_m10": sha256_file(base_path) == str(entry["dataset_sha256"]),
        "mapping_audit_passed": mapping["status"] == "PASS_RESEARCH_CANDIDATE" and all(mapping["checks"].values()),
        "replacement_removed_old_internal_processes_only": len(removed) == 1962 and set(removed_source_counts) == {"openadas-adf04-ssh42"} and len(new_processes) == len(base.processes) - 1962 + 1980,
        "replacement_process_ids_unique": len({p.process_id for p in new_processes}) == len(new_processes),
        "all_mcelroy_rates_si_maxwellian": all(p.quantity == "maxwellian_rate" and p.unit == "m3/s" for p in mc_processes) and conversion_audit["units"] == "m3/s",
        "detailed_balance_strict": conversion_audit["max_detailed_balance_relative_error"] < 1e-12 and conversion_audit["upsilon_or_bethe_treated_as_cross_section"] is False,
        "all_12_conditions_computed": len(rows) == 12,
        "budget_unchanged": dict(DEFAULT_CONVERGENCE_BUDGET) == FROZEN_BUDGET,
        "transients_computed": len(transients) == 2 and all(t["mass_error_new"] < 1e-8 and t["final_vs_steady_ArI_difference_new"] < 1e-3 for t in transients.values()),
        "model_levels_expanded_only_internal_ar2": len(reduced.snapshot.levels) == len(base.snapshot.levels) == 560 and len(reduced.processes) == 260089,
    }
    summary = {
        "milestone": "McElroy 2024 Ar II single-factor internal-collision replacement on original 45 Ar II states and 12-condition/transient regression",
        "date": "2026-12-27", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "base_model": {"model_id": MODEL_ID, "path": base_path.relative_to(ROOT).as_posix(), "dataset_sha256": entry["dataset_sha256"]},
        "source": {"asset_id": "mcelroy_ar2_2024_correct_bp_3", "raw_sha256": raw_sha, "source_record": "docs/MCELROY_2024_AR2_SOURCE_RECORD.json", "doi": asset_record["doi"], "authorization_scope": asset_record["authorization_scope"], "authorization_date": asset_record["authorization_date"]},
        "conversion_audit": conversion_audit,
        "replacement": {"removed_old_internal_processes": len(removed), "removed_source_counts": removed_source_counts, "added_mcelroy_processes": len(mc_processes), "base_process_count": len(base.processes), "new_process_count": len(new_processes), "base_transition_count": len(base.snapshot.transitions), "new_transition_count": len(reduced.snapshot.transitions), "nist_transitions_kept_unchanged": True},
        "model": {"dataset_path": dataset_path.relative_to(ROOT).as_posix(), "dataset_sha256": model_sha, "level_count": len(reduced.snapshot.levels), "process_count": len(reduced.processes), "transition_count": len(reduced.snapshot.transitions)},
        "conditions": rows,
        "summary_metrics": {"passed_conditions_2pp_10pct": passed, "max_charge_fraction_abs_change_pp": max_frac_pp, "max_visible_NIR_abs_relative_change": max_vis},
        "transients": transients,
        "budget_reference": dict(FROZEN_BUDGET),
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "Single-factor model changes only Ar II internal excitation/deexcitation rates on the original 45 M10 Ar II states; levels, radiative transitions (NIST priority) and all cross-charge processes are unchanged.",
            "McElroy Upsilon is linearly interpolated in Te over native 20-point grid; detailed balance uses McElroy source energy gaps and degeneracies (matched to model within 1e-5 eV).",
            "NIST experimental A values are kept priority; McElroy A comparison is reported separately and does not overwrite NIST A.",
            "Default crv12_306state remains unchanged; this candidate requires acceptance and independent review before any default change.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    tracked = dict(summary)
    tracked["conditions"] = [{**r, "top_ArII_lines": r["top_ArII_lines"][:5]} for r in rows]
    write_json(TRACKED, tracked)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({
        "run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"],
        "model": summary["model"], "replacement": summary["replacement"], "metrics": summary["summary_metrics"],
        "transients": {k: {"delta_ArI": v["final_ArI_fraction_delta"], "delta_ArII": v["final_ArII_fraction_delta"], "mass_err": v["mass_error_new"]} for k, v in summary["transients"].items()},
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
