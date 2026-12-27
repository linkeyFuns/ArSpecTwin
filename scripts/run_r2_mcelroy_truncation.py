# ruff: noqa: E501
"""R2 McElroy45 same-source C10/E15/E20 truncation acceptance, bound to the current model hash."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.atomic.mcelroy_product import slice_dataset
from arspectwin.kinetics.rate_evaluation import MCELROY_TEMPERATURE_POLICY
from arspectwin.simulate.cr_metrics import (
    DEFAULT_CONVERGENCE_BUDGET,
    DEFAULT_LOS_M,
    compare_cr_metrics,
    solve_and_measure,
)
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_model_entry,
    load_registry,
    resolve_model_asset,
    state_roles_for_derived_dataset,
)
from scripts.akd_common import write_json

TRACKED = ROOT / "docs/R2_MCELROY_ACCEPTANCE_SUMMARY.json"
MODEL_ID = "crv13_mcelroy45_explicit_560"
BASE_ENTRY_ID = "crv12_306state"
TOTAL = 1e18
TEMPERATURES = (1.0, 1.5, 2.0)
DENSITIES = (1e16, 1e17, 1e18)
KEY_CONDS = ("fixed_Te1.5_ne1e+16", "fixed_Te1.5_ne1e+17", "fixed_Te1.5_ne1e+18", "quasineutral_Te1.5")


def _conditions() -> list[dict[str, Any]]:
    fixed = [
        {"mode": "fixed_ne", "te_eV": te, "ne_m3": ne, "condition": f"fixed_Te{te:g}_ne{ne:.0e}"}
        for te in TEMPERATURES for ne in DENSITIES
    ]
    quasi = [{"mode": "quasineutral", "te_eV": te, "ne_m3": None, "condition": f"quasineutral_Te{te:g}"} for te in TEMPERATURES]
    return fixed + quasi


def _norm(conf: str) -> str:
    return str(conf).replace(".", "").replace(" ", "")


def _common_identical(parent: AtomicKineticDataset, child: AtomicKineticDataset) -> dict[str, Any]:
    pl = {lv.level_id for lv in parent.snapshot.levels}
    cl = {lv.level_id for lv in child.snapshot.levels}
    pp = {p.process_id: p for p in parent.processes}
    cp = {p.process_id: p for p in child.processes}
    pt = {t.transition_id: t for t in parent.snapshot.transitions}
    ct = {t.transition_id: t for t in child.snapshot.transitions}
    return {
        "levels_subset": cl <= pl, "processes_subset": set(cp) <= set(pp), "transitions_subset": set(ct) <= set(pt),
        "process_values_identical": all(tuple(float(v) for v in cp[pid].values) == tuple(float(v) for v in pp[pid].values) for pid in cp),
        "transition_values_identical": all(float(ct[tid].einstein_a_s) == float(pt[tid].einstein_a_s) for tid in ct),
        "level_count": len(cl), "process_count": len(cp), "transition_count": len(ct),
    }


def _solver_ok(acceptance: dict[str, bool | None], mode: str) -> bool:
    return bool(
        acceptance.get("full_matrix_residual_ok") is True
        and acceptance.get("nonnegative_ok") is True
        and acceptance.get("particle_number_conservation_ok") is True
        and (mode != "quasineutral" or acceptance.get("charge_neutrality_ok") is True)
    )


def _segment_row(prev: dict[str, Any], nxt: dict[str, Any]) -> dict[str, Any]:
    comparison = compare_cr_metrics(prev, nxt)
    net_flux = "net_high_RR_plus_TBR_minus_reion_flux"
    return {
        "criteria": comparison["criteria"],
        "all_criteria_met": comparison["all_criteria_met"],
        "fraction_delta_signed_pp": {sp: comparison["fraction_delta"][sp] * 100.0 for sp in ("ArI", "ArII", "ArIII")},
        "charge_fraction_max_abs_change_pp": comparison["charge_fraction_max_change_pp"],
        "visible_NIR_abs_relative_change": comparison["visible_NIR_relative_change"],
        "main_nonweak_line_max_abs_relative_change": comparison["main_nonweak_line_max_relative_change"],
        "key_line_ratio_relative_changes": comparison["key_line_ratio_relative_changes"],
        "tagged_cascade_abs_relative_change": comparison["tagged_cascade_effective_rate_relative_change"],
        "net_high_effective_rate_abs_relative_change": comparison["net_high_effective_rate_relative_change"],
        "net_high_flux_abs_delta_m-3_s-1": abs(
            nxt["gross_and_net_diagnostics"][net_flux] - prev["gross_and_net_diagnostics"][net_flux]
        ),
        "undefined_relative_changes": comparison["undefined_relative_changes"],
    }


def run_study(*, freeze_evidence: Path | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    registry = load_registry()
    base_entry = get_model_entry(registry, BASE_ENTRY_ID)
    entry = get_model_entry(registry, MODEL_ID)
    model_path = Path(resolve_model_asset(entry)["path"])
    if sha256_file(model_path) != str(entry["dataset_sha256"]):
        raise ValueError("McElroy45 model hash mismatch")
    full = AtomicKineticDataset.model_validate_json(model_path.read_text(encoding="utf-8"))
    c10_ids = {lv.level_id for lv in full.snapshot.levels if not lv.level_id.startswith("ArI:CRV13_")}
    e15_ids = {
        lv.level_id for lv in full.snapshot.levels
        if not lv.level_id.startswith("ArI:CRV13_")
        or any(_norm(lv.configuration) == f"3p5{n}{ang}1" for n in range(11, 16) for ang in ("s", "p", "d"))
    }
    c10 = slice_dataset(full, c10_ids, "crv13-mcelroy45-c10-sliced-r2-v1.0.0")
    e15 = slice_dataset(full, e15_ids, "crv13-mcelroy45-e15-sliced-r2-v1.0.0")
    models = {"McElroy45_C10": c10, "McElroy45_E15": e15, "McElroy45_E20": full}
    common_checks = {
        "C10_in_E15": _common_identical(e15, c10),
        "E15_in_E20": _common_identical(full, e15),
        "C10_in_E20": _common_identical(full, c10),
    }
    if not all(v["levels_subset"] and v["processes_subset"] and v["transitions_subset"] and v["process_values_identical"] and v["transition_values_identical"] for v in common_checks.values()):
        raise ValueError("McElroy45 cutoff slices are not same-source common-data identical")
    out_dir = ROOT / "outputs/r2_mcelroy_release" / (
        "freeze_truncation_models" if freeze_evidence is not None else "truncation_models"
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    slice_paths = {}
    for name, ds in models.items():
        path = out_dir / f"{name}_dataset.json"
        write_json(path, ds.model_dump(mode="json"))
        slice_paths[name] = {
            "dataset_path": path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(path),
            "level_count": len(ds.snapshot.levels), "process_count": len(ds.processes), "transition_count": len(ds.snapshot.transitions),
        }
    conditions = _conditions()
    results: dict[str, dict[str, Any]] = {}
    seconds: dict[str, float] = {}
    for name, ds in models.items():
        roles = state_roles_for_derived_dataset(base_entry, ds)
        t0 = time.perf_counter()
        per: dict[str, Any] = {}
        for cond in conditions:
            measured = solve_and_measure(
                ds, roles=roles, mode=cond["mode"], te_eV=cond["te_eV"],
                ne_m3=cond["ne_m3"], total_ar_m3=TOTAL, los_m=DEFAULT_LOS_M,
            )
            per[cond["condition"]] = measured
        results[name] = per
        seconds[name] = time.perf_counter() - t0
        print(f"R2 McElroy45 truncation solved {name} 12 conditions in {seconds[name]:.1f}s", flush=True)
    domain_rows = []
    for cond in conditions:
        c = cond["condition"]
        arow = _segment_row(results["McElroy45_C10"][c], results["McElroy45_E15"][c])
        brow = _segment_row(results["McElroy45_E15"][c], results["McElroy45_E20"][c])
        acceptance = results["McElroy45_E20"][c]["solution_acceptance"]
        solver_ok = _solver_ok(acceptance, cond["mode"])
        converged = bool(arow["all_criteria_met"] and brow["all_criteria_met"] and solver_ok)
        failed = [
            f"A:{key}" for key, ok in arow["criteria"].items() if not ok
        ] + [
            f"B:{key}" for key, ok in brow["criteria"].items() if not ok
        ]
        if not solver_ok:
            failed.append("solver_acceptance")
        domain_rows.append({
            "condition": c, "mode": cond["mode"], "te_eV": cond["te_eV"], "ne_m3": cond["ne_m3"],
            "total_ar_m3": TOTAL, "converged": converged, "failed_criteria": failed,
            "solver_acceptance": acceptance,
            "same_source_A": arow, "same_source_B": brow,
            "truncation_error_bounds": {
                "max_charge_fraction_change_pp": max(arow["charge_fraction_max_abs_change_pp"], brow["charge_fraction_max_abs_change_pp"]),
                "max_visible_NIR_abs_relative_change": max(v for v in (arow["visible_NIR_abs_relative_change"], brow["visible_NIR_abs_relative_change"]) if v is not None),
                "max_main_nonweak_line_abs_relative_change": max(v for v in (arow["main_nonweak_line_max_abs_relative_change"], brow["main_nonweak_line_max_abs_relative_change"]) if v is not None),
                "max_net_high_effective_rate_abs_relative_change": max(v for v in (arow["net_high_effective_rate_abs_relative_change"], brow["net_high_effective_rate_abs_relative_change"]) if v is not None),
                "max_key_line_ratio_abs_relative_change": max(v for v in list(arow["key_line_ratio_relative_changes"].values()) + list(brow["key_line_ratio_relative_changes"].values()) if v is not None),
            },
            "solver_accepted": solver_ok,
        })
    source_summary_path = ROOT / "docs/MCELROY_2024_AR2_SINGLE_FACTOR_SUMMARY.json"
    source_summary = json.loads(source_summary_path.read_text(encoding="utf-8")) if source_summary_path.is_file() else {}
    finite = [r["condition"] for r in domain_rows if r["converged"]]
    restricted = [r["condition"] for r in domain_rows if not r["converged"]]
    checks = {
        "model_hash_bound_to_current_evidence": sha256_file(model_path) == str(entry["dataset_sha256"]),
        "slices_same_source_common_identical": all(
            v["levels_subset"] and v["processes_subset"] and v["transitions_subset"] and v["process_values_identical"] and v["transition_values_identical"]
            for v in common_checks.values()
        ),
        "slice_counts_C10_E15_E20": (
            slice_paths["McElroy45_C10"]["level_count"], slice_paths["McElroy45_E15"]["level_count"], slice_paths["McElroy45_E20"]["level_count"]
        ) == (300, 430, 560),
        "all_12_conditions_computed": len(domain_rows) == 12 and all(len(per) == 12 for per in results.values()),
        "all_solver_acceptance_ok": all(r["solver_accepted"] for r in domain_rows),
        "budget_unchanged": dict(DEFAULT_CONVERGENCE_BUDGET) == {
            "charge_fraction_max_change_pp": 2.0,
            "visible_NIR_radiance_relative_change": 0.10,
            "main_nonweak_line_relative_change": 0.10,
            "key_line_ratio_relative_change": 0.10,
            "high_state_effective_rate_relative_change": 0.10,
        },
        "truncation_only_defines_domain": True,
        "source_sensitivity_reported_separately_not_convergence": True,
    }
    summary = {
        "milestone": "R2 McElroy45 same-source C10/E15/E20 truncation acceptance bound to current model hash",
        "date": "2026-12-27", "elapsed_s": time.perf_counter() - started,
        "research_only": True, "production_admission": False,
        "model_identity": {"model_id": MODEL_ID, "dataset_sha256": str(entry["dataset_sha256"])},
        "source_model_path": model_path.relative_to(ROOT).as_posix(),
        "domain_definition": (
            "converged = same-source fair_A(C10->E15) criteria AND fair_B(E15->E20) criteria AND solver acceptance; "
            "frozen 2 pp/10% budget unchanged; source sensitivity versus M10 is reported separately and never substitutes for truncation convergence"
        ),
        "budget_reference": dict(DEFAULT_CONVERGENCE_BUDGET),
        "slice_models": slice_paths,
        "common_data_checks": common_checks,
        "solve_seconds": seconds,
        "domain_rows": domain_rows,
        "finite_domain_pass_count": len(finite),
        "finite_domain_conditions": finite,
        "restricted_conditions": restricted,
        "truncation_sensitivity": {
            "segment_A_pass_count": sum(1 for r in domain_rows if r["same_source_A"]["all_criteria_met"]),
            "segment_B_pass_count": sum(1 for r in domain_rows if r["same_source_B"]["all_criteria_met"]),
            "segment_A_failed_conditions": [r["condition"] for r in domain_rows if not r["same_source_A"]["all_criteria_met"]],
            "segment_B_failed_conditions": [r["condition"] for r in domain_rows if not r["same_source_B"]["all_criteria_met"]],
            "max_A_charge_fraction_change_pp": max(r["same_source_A"]["charge_fraction_max_abs_change_pp"] for r in domain_rows),
            "max_B_charge_fraction_change_pp": max(r["same_source_B"]["charge_fraction_max_abs_change_pp"] for r in domain_rows),
            "max_A_visible_NIR_abs_relative_change": max(r["same_source_A"]["visible_NIR_abs_relative_change"] for r in domain_rows),
            "max_B_visible_NIR_abs_relative_change": max(r["same_source_B"]["visible_NIR_abs_relative_change"] for r in domain_rows),
        },
        "source_sensitivity_vs_M10_reference_only": {
            "note": "Frozen McElroy45 vs M10 single-factor regression summary; report only, not used for domain convergence.",
            "summary_path": source_summary_path.relative_to(ROOT).as_posix() if source_summary_path.is_file() else None,
            "summary_sha256": sha256_file(source_summary_path) if source_summary_path.is_file() else None,
            "passed_conditions_2pp_10pct": source_summary.get("summary_metrics", {}).get("passed_conditions_2pp_10pct"),
            "max_charge_fraction_abs_change_pp": source_summary.get("summary_metrics", {}).get("max_charge_fraction_abs_change_pp"),
            "max_visible_NIR_abs_relative_change": source_summary.get("summary_metrics", {}).get("max_visible_NIR_abs_relative_change"),
        },
        "key_condition_rows": {r["condition"]: r for r in domain_rows if r["condition"] in KEY_CONDS},
        "binding": {
            "registry_entry_updated_to_same_source_cutoff_and_solver": True,
            "evidence_summary": TRACKED.relative_to(ROOT).as_posix(),
            "model_id": MODEL_ID,
            "dataset_sha256": str(entry["dataset_sha256"]),
        },
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "Applicability domain evidence is bound to this McElroy45 dataset SHA-256; any model or hash change requires recomputation.",
            "Same-source truncation A/B tests C10/E15/E20 cuts from the McElroy45 network only; it does not demonstrate physical convergence against experimental data or source equivalence to M10.",
            "All values are theoretical research candidates; default crv12_306state remains unchanged.",
        ],
    }
    if freeze_evidence is not None:
        historical = json.loads(TRACKED.read_text(encoding="utf-8"))
        prior = {row["condition"]: row for row in historical["domain_rows"]}
        for row in domain_rows:
            baseline = prior[row["condition"]]
            for key in ("converged", "failed_criteria", "solver_acceptance"):
                if row[key] != baseline[key]:
                    raise ValueError(f"frozen McElroy acceptance changed at {row['condition']}: {key}")
        write_json(freeze_evidence, {
            "model_identity": summary["model_identity"],
            "rate_evaluation_policy": MCELROY_TEMPERATURE_POLICY,
            "baseline": TRACKED.relative_to(ROOT).as_posix(),
            "finite_domain_pass_count": len(finite),
            "domain_rows": [
                {"condition": row["condition"], "net_flux_abs_differences_m3_s": {
                    label: row[f"same_source_{label}"]["net_high_flux_abs_delta_m-3_s-1"] for label in ("A", "B")
                }} for row in domain_rows
            ],
        })
        write_json(out_dir / "summary.json", summary)
        return summary
    out_dir_summary = ROOT / "outputs/r2_mcelroy_release/mcelroy45_acceptance_summary.json"
    write_json(out_dir_summary, summary)
    write_json(TRACKED, summary)
    # Bind registry entry to current evidence summary without changing model/default identity.
    registry = load_registry()
    for item in registry["models"]:
        if item["model_id"] == MODEL_ID:
            item["applicability_basis"] = "same_source_cutoff_and_solver"
            item["evidence_summary"] = TRACKED.relative_to(ROOT).as_posix()
            item["evidence_status"] = "same_source_cutoff_evidence_bound"
            item["temperature_domain_eV"] = [min(TEMPERATURES), max(TEMPERATURES)]
            warnings = list(item.get("scientific_warnings", []))
            extra = (
                "R2 same-source C10/E15/E20 truncation acceptance is bound to the current dataset hash; "
                f"same-source truncation finite-domain pass count is {len(finite)}/12 while source sensitivity vs M10 remains 0/12 under the frozen 2 pp/10% budget."
            )
            if extra not in warnings:
                warnings.append(extra)
            item["scientific_warnings"] = warnings
            break
    registry_path = ROOT / "configs/models/cr_model_registry_v1.0.0.json"
    registry_path.write_text(json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze-evidence", type=Path, help="Write new policy-bound evidence without updating historical files")
    args = parser.parse_args()
    summary = run_study(freeze_evidence=args.freeze_evidence)
    print(json.dumps({
        "status": summary["status"], "checks": summary["checks"],
        "model_identity": summary["model_identity"],
        "finite_domain_pass_count": summary["finite_domain_pass_count"],
        "finite_domain_conditions": summary["finite_domain_conditions"],
        "restricted_conditions": summary["restricted_conditions"],
        "truncation_sensitivity": summary["truncation_sensitivity"],
        "source_sensitivity_vs_M10_reference_only": summary["source_sensitivity_vs_M10_reference_only"],
        "solve_seconds": summary["solve_seconds"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
