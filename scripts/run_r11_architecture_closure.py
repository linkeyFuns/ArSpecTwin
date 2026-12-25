# ruff: noqa: E501
"""R1.1 architecture closure: portable manifest restore, isolated CLI replay, unit equivalence, full-matrix solver checks and 12-condition baseline freeze."""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.atomic_dataset_solver import solve_cr_condition
from arspectwin.simulate.cr_metrics import compare_cr_metrics, compute_cr_metrics, solve_and_measure
from arspectwin.simulate.cr_model_registry import (
    DEFAULT_DATA_MANIFEST_PATH,
    ROOT,
    condition_identity,
    get_model_entry,
    load_data_manifest,
    load_registry,
    match_condition,
    model_state_roles,
    restore_model_asset,
    verify_model_dataset,
    verify_restored_asset,
)
from arspectwin.spectra.cr_observables import KEY_LINES
from scripts.akd_common import new_run_dir, write_json

TRACKED = ROOT / "docs/R11_ARCHITECTURE_CLOSURE_SUMMARY.json"
CRV12_CONV = ROOT / "docs/CRV12_CONVERGENCE_SUMMARY.json"
CRV12_MODEL = ROOT / "docs/CRV12_MODEL_SUMMARY.json"
CRV1_MODEL = ROOT / "docs/CRV1_MODEL_SUMMARY.json"
REFERENCE_CONDITION = {"mode": "fixed_ne", "te_eV": 2.0, "ne_m3": 1e17, "total_ar_m3": 1e18}
BUDGET = {"charge_fraction_max_change_pp": 2.0, "visible_NIR_radiance_relative_change": 0.10, "main_nonweak_line_relative_change": 0.10, "key_line_ratio_relative_change": 0.10, "high_state_effective_rate_relative_change": 0.10}
TE_VALUES = (1.0, 1.5, 2.0)
NE_VALUES = (1e16, 1e17, 1e18)


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _conditions() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for te in TE_VALUES:
        for ne in NE_VALUES:
            rows.append({"mode": "fixed_ne", "te_eV": te, "ne_m3": ne, "total_ar_m3": 1e18, "condition": f"fixed_Te{te:g}_ne{ne:.0e}"})
    for te in TE_VALUES:
        rows.append({"mode": "quasineutral", "te_eV": te, "ne_m3": None, "total_ar_m3": 1e18, "condition": f"quasineutral_Te{te:g}"})
    return rows


def _cgs_clone(dataset: AtomicKineticDataset) -> AtomicKineticDataset:
    processes = []
    for p in dataset.processes:
        if p.unit == "m3/s":
            processes.append(p.model_copy(update={"unit": "cm3/s", "values": tuple(float(v) * 1e6 for v in p.values)}))
        elif p.unit == "m6/s":
            processes.append(p.model_copy(update={"unit": "cm6/s", "values": tuple(float(v) * 1e12 for v in p.values)}))
        else:
            raise ValueError(f"unexpected non-SI source unit in baseline dataset: {p.process_id} {p.unit}")
    payload = dataset.model_dump(mode="json")
    payload["processes"] = [p.model_dump(mode="json") for p in processes]
    return AtomicKineticDataset.model_validate(payload)


def _metric_subset(result: dict[str, Any]) -> dict[str, Any]:
    return {
        "fractions": result["fractions"],
        "visible_NIR_300_900_line_sum_W_m2_sr": result["visible_NIR_300_900_line_sum_W_m2_sr"],
        "tagged_RR_cascade_survival": result.get("tagged_RR_cascade_survival"),
        "channel_fluxes_m-3_s-1": result.get("channel_fluxes_m-3_s-1"),
        "gross_and_net_diagnostics": result.get("gross_and_net_diagnostics"),
        "key_ratio_ArII_480p74_over_434p93": result.get("key_ratio_ArII_480p74_over_434p93"),
        "key_ratio_ArI_811p75_over_750p59": result.get("key_ratio_ArI_811p75_over_750p59"),
    }


def _max_rel_diff(a: Any, b: Any) -> float:
    if isinstance(a, dict) and isinstance(b, dict):
        diffs = [_max_rel_diff(a[k], b[k]) for k in a.keys() & b.keys() if isinstance(a[k], (int, float, dict)) and isinstance(b[k], (int, float, dict))]
        return max(diffs) if diffs else 0.0
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        fa, fb = float(a), float(b)
        if fa == fb:
            return 0.0
        return abs(fa - fb) / max(abs(fa), abs(fb), 1e-300)
    return 0.0 if a == b else math.inf


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("r11_arch", run_id)
    registry = load_registry()
    manifest = load_data_manifest(DEFAULT_DATA_MANIFEST_PATH)
    model_ids = [m["model_id"] for m in registry["models"]]
    # 1. Registry/manifest binding and no implicit dataset_path.
    manifest_assets = {a["asset_id"]: a for a in manifest["assets"]}
    registry_checks = {
        "registry_entries_have_no_dataset_path": all("dataset_path" not in m for m in registry["models"]),
        "all_registry_models_bound_to_manifest": all(m.get("asset_id") in manifest_assets for m in registry["models"]),
        "manifest_hashes_match_registry": all(manifest_assets[m["asset_id"]]["dataset"]["sha256"] == m["dataset_sha256"] for m in registry["models"]),
        "all_assets_have_rebuild_commands_and_local_copy_restore": all(bool(a.get("rebuild_commands")) and a.get("restore_mode") == "local_copy_to_explicit_asset_root" for a in manifest["assets"]),
        "candidate_has_fac_provenance": bool((manifest_assets["crv12_306state"].get("fac_provenance") or {}).get("fac_version")),
    }
    # 2. Portability: restore local-only assets to an isolated explicit asset root and replay reference condition from cwd=temp.
    isolated_root = Path(tempfile.mkdtemp(prefix=f"arspectwin-r11-{run_id}-", dir=os.environ.get("TEMP") or None))
    restored: dict[str, Any] = {}
    isolated_results: dict[str, Any] = {}
    baseline_results: dict[str, Any] = {}
    replay_checks: dict[str, Any] = {}
    for mid in model_ids:
        restored[mid] = restore_model_asset(mid, isolated_root, registry=registry, manifest=manifest)
        restored[mid]["destination_root"] = f"<SYSTEM_TEMP>/{isolated_root.name}"
        verified = verify_restored_asset(mid, isolated_root)
        out_path = isolated_root / f"{mid}_reference.json"
        env = dict(os.environ)
        env["ARSPECTWIN_CR_ASSET_ROOT"] = str(isolated_root)
        env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
        command = [
            sys.executable, "-m", "scripts.crv1_run",
            "--model-id", mid, "--te", str(REFERENCE_CONDITION["te_eV"]), "--ne", str(REFERENCE_CONDITION["ne_m3"]),
            "--mode", REFERENCE_CONDITION["mode"], "--total", str(REFERENCE_CONDITION["total_ar_m3"]),
            "--asset-root", str(isolated_root), "--out", str(out_path),
        ]
        proc = subprocess.run(command, cwd=isolated_root, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"isolated CLI replay failed for {mid}: {proc.stderr[-1000:]}")
        isolated = json.loads(out_path.read_text(encoding="utf-8"))
        baseline = solve_and_measure(verify_model_dataset(get_model_entry(registry, mid)), roles=model_state_roles(get_model_entry(registry, mid)), mode="fixed_ne", te_eV=REFERENCE_CONDITION["te_eV"], ne_m3=REFERENCE_CONDITION["ne_m3"], total_ar_m3=REFERENCE_CONDITION["total_ar_m3"])
        isolated_results[mid] = {
            "dataset_sha256": isolated["dataset_sha256"],
            "asset_resolution_mode": isolated["asset_resolution_mode"],
            "asset_id": isolated["asset_id"],
            "fractions": isolated["fractions"],
            "visible_NIR_300_900_line_sum_W_m2_sr": isolated["visible_NIR_300_900_line_sum_W_m2_sr"],
            "tagged_survival_probability": isolated["tagged_RR_cascade_survival"].get("total", {}).get("survival_probability"),
            "condition_identity": isolated["condition_identity"],
        }
        baseline_results[mid] = {
            "fractions": baseline["fractions"],
            "visible_NIR_300_900_line_sum_W_m2_sr": baseline["visible_NIR_300_900_line_sum_W_m2_sr"],
            "tagged_survival_probability": baseline["tagged_RR_cascade_survival"].get("total", {}).get("survival_probability"),
        }
        replay_checks[mid] = {
            "restored_hash_verified": verified["sha256"] == get_model_entry(registry, mid)["dataset_sha256"],
            "explicit_asset_root_used": isolated["asset_resolution_mode"] == "explicit_asset_root" and isolated["asset_id"] == mid,
            "max_delta_vs_local_baseline": _max_rel_diff(_metric_subset(isolated_results[mid]), baseline_results[mid]),
            "fractions_match": all(abs(isolated["fractions"][sp] - baseline["fractions"][sp]) <= 1e-12 for sp in ("ArI", "ArII", "ArIII")),
        }
        print(f"R11 isolated replay {mid} done", flush=True)
    portability_ok = all(v["restored_hash_verified"] and v["explicit_asset_root_used"] and v["fractions_match"] and v["max_delta_vs_local_baseline"] <= 1e-12 for v in replay_checks.values())
    # 3. Unit equivalence SI vs CGS on 306 state baseline.
    entry306 = get_model_entry(registry, "crv12_306state")
    ds306 = verify_model_dataset(entry306)
    roles306 = model_state_roles(entry306, ds306)
    ds306_cgs = _cgs_clone(ds306)
    s_si = solve_cr_condition(ds306, mode="fixed_ne", te_eV=2.0, total_ar_m3=1e18, ne_m3=1e17)
    s_cgs = solve_cr_condition(ds306_cgs, mode="fixed_ne", te_eV=2.0, total_ar_m3=1e18, ne_m3=1e17)
    m_si = compute_cr_metrics(ds306, s_si, roles306)
    m_cgs = compute_cr_metrics(ds306_cgs, s_cgs, roles306)
    matrix_max_abs = max(float(np.max(np.abs(s_si["matrix"]))), 1e-300)
    matrix_diff = float(np.max(np.abs(s_si["matrix"] - s_cgs["matrix"])))
    pop_si = s_si["population_array_m3"]
    pop_cgs = s_cgs["population_array_m3"]
    pop_l2_rel = float(np.linalg.norm(pop_si - pop_cgs) / max(np.linalg.norm(pop_si), 1e-300))
    pop_max_over_total = float(np.max(np.abs(pop_si - pop_cgs)) / 1e18)
    unit_checks = {
        "matrix_max_abs_difference": matrix_diff,
        "matrix_relative_difference": matrix_diff / matrix_max_abs,
        "population_max_relative_difference": float(np.max(np.abs(pop_si - pop_cgs) / np.maximum(pop_si, 1e-300))),
        "population_l2_relative_difference": pop_l2_rel,
        "population_max_abs_difference_over_total": pop_max_over_total,
        "fraction_max_abs_difference": max(abs(m_si["fractions"][sp] - m_cgs["fractions"][sp]) for sp in ("ArI", "ArII", "ArIII")),
        "flux_max_relative_difference": _max_rel_diff(m_si["channel_fluxes_m-3_s-1"], m_cgs["channel_fluxes_m-3_s-1"]),
        "visible_line_sum_relative_difference": _max_rel_diff({"v": m_si["visible_NIR_300_900_line_sum_W_m2_sr"]}, {"v": m_cgs["visible_NIR_300_900_line_sum_W_m2_sr"]}),
        "equivalence_tolerance": {"matrix_relative": 1e-12, "population_l2_relative": 1e-8, "fraction_absolute": 1e-8, "flux_relative": 1e-8},
    }
    # 3b. Explicit out-of-domain rejection, no silent extrapolation.
    try:
        solve_cr_condition(ds306, mode="fixed_ne", te_eV=5.0, total_ar_m3=1e18, ne_m3=1e17)
        out_of_domain_rejected = False
    except ValueError as exc:
        out_of_domain_rejected = "outside rate domain" in str(exc)
    unit_checks["out_of_grid_temperature_raises_without_explicit_extrapolation"] = out_of_domain_rejected
    # 3c. Identity checks: transition IDs, vacuum/air wavelengths, state roles and structured condition identity.
    transitions306 = {t.transition_id: t for t in ds306.snapshot.transitions}
    levels306 = {lv.level_id: lv for lv in ds306.snapshot.levels}
    key_line_identity = []
    for name, spec in KEY_LINES.items():
        tr = transitions306.get(str(spec["transition_id"]))
        key_line_identity.append({
            "name": name, "transition_id": spec["transition_id"],
            "transition_present": tr is not None,
            "upper_species": levels306[tr.upper_level_id].species if tr is not None else None,
            "species_matches": tr is not None and levels306[tr.upper_level_id].species == spec["species"],
            "wavelength_medium": tr.wavelength_medium.value if tr is not None else None,
            "vacuum_wavelength_nm_dataset": float(tr.wavelength_nm) if tr is not None else None,
            "vacuum_wavelength_nm_registry": float(spec["vacuum_nm"]),
            "vacuum_wavelength_abs_delta_nm": abs(float(tr.wavelength_nm) - float(spec["vacuum_nm"])) if tr is not None else None,
            "air_approx_nm_registry": float(spec["air_approx_nm"]),
            "identity_ok": bool(tr is not None and levels306[tr.upper_level_id].species == spec["species"] and tr.wavelength_medium.value == "vacuum" and abs(float(tr.wavelength_nm) - float(spec["vacuum_nm"])) <= 1e-3 and float(spec["air_approx_nm"]) > 0),
        })
    ci_a = condition_identity(model_id="crv12_306state", dataset_sha256=entry306["dataset_sha256"], mode="fixed_ne", te_eV=2.0, ne_m3=1e17, total_ar_m3=1e18)
    ci_b = condition_identity(model_id="crv12_306state", dataset_sha256=entry306["dataset_sha256"], mode="fixed_ne", te_eV=2.0, ne_m3=1e17, total_ar_m3=1e18)
    ci_c = condition_identity(model_id="crv12_306state", dataset_sha256=entry306["dataset_sha256"], mode="fixed_ne", te_eV=1.5, ne_m3=1e18, total_ar_m3=1e18)
    identity_checks = {
        "dataset_sha256_matches_registry": entry306["dataset_sha256"] == "9666e6d2de63515e00a23f889b7272249f52afe8916d794775ea1bf2885e72dd",
        "state_roles_valid_and_cover_256_ar1": len(roles306) == 256 and sum(1 for r in roles306.values() if r.value == "explicit_high_rydberg") == 230,
        "key_line_ids_species_vacuum_air_ok": all(item["identity_ok"] for item in key_line_identity),
        "key_line_identity": key_line_identity,
        "condition_identity_deterministic": ci_a == ci_b,
        "condition_identity_changes_with_condition": ci_a != ci_c,
        "condition_identity_sample": ci_a,
    }
    # 4. Full-matrix residual/conservation checks on all 12 conditions for fixed physical dataset.
    conditions = _conditions()
    rows = []
    b_metrics_by_cond: dict[str, dict[str, Any]] = {}
    for cond in conditions:
        solved = solve_cr_condition(ds306, mode=cond["mode"], te_eV=cond["te_eV"], total_ar_m3=cond["total_ar_m3"], ne_m3=cond["ne_m3"])
        met = compute_cr_metrics(ds306, solved, roles306)
        b_metrics_by_cond[cond["condition"]] = met
        rows.append({
            "condition": cond["condition"], "mode": cond["mode"], "te_eV": cond["te_eV"], "ne_m3": met["ne_m3"],
            "fractions": met["fractions"], "solver_path": met["solver_path"],
            "full_matrix_normalized_residual": solved["full_matrix_normalized_residual"],
            "full_matrix_max_abs_residual_m-3_s-1": solved["full_matrix_max_abs_residual_m-3_s-1"],
            "dropped_row": solved.get("dropped_row"),
            "dropped_row_residual_m-3_s-1": solved.get("dropped_row_residual_m-3_s-1"),
            "total_density_relative_error": solved["total_density_relative_error"],
            "charge_neutrality_relative_error": solved["charge_neutrality_relative_error"],
            "finite_nonnegative": solved["finite_nonnegative"],
            "solution_acceptance": solved["solution_acceptance"],
            "tagged_survival_probability": met["tagged_RR_cascade_survival"].get("total", {}).get("survival_probability"),
            "missing_key_lines": met["metric_status"]["missing_key_lines"],
            "undefined_ratios": [k for k, v in met["metric_status"]["key_ratio_status"].items() if v != "defined"],
        })
    solver_checks = {
        "all_12_conditions_full_matrix_residual_le_1e-8": all(r["solution_acceptance"]["full_matrix_residual_ok"] for r in rows),
        "all_12_conditions_nonnegative_conserved": all(r["finite_nonnegative"] and r["total_density_relative_error"] <= 1e-10 for r in rows),
        "all_quasineutral_charge_error_le_1e-6": all(r["charge_neutrality_relative_error"] is not None and r["charge_neutrality_relative_error"] <= 1e-6 for r in rows if r["mode"] == "quasineutral"),
        "no_missing_key_lines_or_undefined_ratios": all(not r["missing_key_lines"] and not r["undefined_ratios"] for r in rows),
    }
    # 5. Recompute 12-condition superlevel convergence C_n10 -> A_n15 -> B306 and compare with frozen summary.
    ca_metrics: dict[str, dict[str, dict[str, Any]]] = {}
    for mid in ("crv12_306state_C_n10", "crv12_306state_A_n15"):
        ca_entry = get_model_entry(registry, mid)
        ca_ds = verify_model_dataset(ca_entry)
        ca_roles = model_state_roles(ca_entry, ca_ds)
        ca_metrics[mid] = {}
        for cond in conditions:
            ca_metrics[mid][cond["condition"]] = solve_and_measure(
                ca_ds, roles=ca_roles, mode=cond["mode"], te_eV=cond["te_eV"],
                ne_m3=cond["ne_m3"], total_ar_m3=cond["total_ar_m3"],
            )
    crv12 = _load(CRV12_CONV)
    saved = {r["condition"]: r for r in crv12["domain_rows"]}
    freeze_rows = []
    recomputed_converged_conditions: list[str] = []
    for row in rows:
        c = row["condition"]
        saved_row = saved[c]
        ext1 = compare_cr_metrics(ca_metrics["crv12_306state_C_n10"][c], ca_metrics["crv12_306state_A_n15"][c])
        ext2 = compare_cr_metrics(ca_metrics["crv12_306state_A_n15"][c], b_metrics_by_cond[c])
        converged_after = bool(ext1["all_criteria_met"] and ext2["all_criteria_met"])
        recomputed_failed = [f"n10_to_n15:{k}" for k, v in ext1["criteria"].items() if not v] + [f"n15_to_n20:{k}" for k, v in ext2["criteria"].items() if not v]
        if converged_after:
            recomputed_converged_conditions.append(c)
        freeze_rows.append({
            "condition": c,
            "converged_before": bool(saved_row["converged"]),
            "converged_after": converged_after,
            "failed_criteria_before": list(saved_row["failed_criteria"]),
            "failed_criteria_after": recomputed_failed,
            "failed_criteria_match": sorted(saved_row["failed_criteria"]) == sorted(recomputed_failed),
            "applicability_status": match_condition(entry306, mode=row["mode"], te_eV=row["te_eV"], ne_m3=row["ne_m3"], total_ar_m3=1e18)["applicability_status"],
            "tagged_survival_saved": saved_row["tagged_survival_probability_B"],
            "tagged_survival_recomputed": row["tagged_survival_probability"],
            "tagged_survival_delta": abs(float(row["tagged_survival_probability"]) - float(saved_row["tagged_survival_probability_B"])),
        })
    freeze_checks = {
        "12_condition_strict_domain_unchanged_6_of_12": len(recomputed_converged_conditions) == 6 and crv12["converged_condition_count"] == 6 and all(r["converged_before"] == r["converged_after"] for r in freeze_rows),
        "failed_criteria_match_frozen_history": all(r["failed_criteria_match"] for r in freeze_rows),
        "tagged_survival_reproduced_within_1e-10": all(r["tagged_survival_delta"] <= 1e-10 for r in freeze_rows),
        "model_dataset_sha_unchanged": entry306["dataset_sha256"] == crv12["model_identity"]["dataset_sha256"],
    }
    # Reference expected from saved baseline shift (v1.1 164-state reference metrics + CRv1.1->v1.2 delta).
    crv12_model = _load(CRV12_MODEL)
    crv1_model = _load(CRV1_MODEL)
    old_frac = crv1_model["reference_metrics"]["fractions"]
    shift = crv12_model["baseline_shift_from_CRv11"]["reference_fixed_Te2_ne1e17"]["delta_fractions"]
    expected_frac = {sp: float(old_frac[sp]) + float(shift[sp]) for sp in ("ArI", "ArII", "ArIII")}
    ref_result = next(r for r in rows if r["condition"] == "fixed_Te2_ne1e+17")
    ref_check = {
        "expected_fractions_from_frozen_crv11_plus_disclosed_shift": expected_frac,
        "recomputed_fractions": ref_result["fractions"],
        "fraction_max_abs_difference": max(abs(ref_result["fractions"][sp] - expected_frac[sp]) for sp in ("ArI", "ArII", "ArIII")),
    }
    ref_check["reference_fraction_matches_frozen_history"] = ref_check["fraction_max_abs_difference"] <= 1e-9
    checks = {
        "registry_manifest_binding": all(registry_checks.values()),
        "identity_checks": all(identity_checks[k] for k in ("dataset_sha256_matches_registry", "state_roles_valid_and_cover_256_ar1", "key_line_ids_species_vacuum_air_ok", "condition_identity_deterministic", "condition_identity_changes_with_condition")),
        "isolated_restore_and_cli_replay": portability_ok,
        "si_cgs_equivalence": unit_checks["matrix_relative_difference"] <= 1e-12 and unit_checks["population_l2_relative_difference"] <= 1e-8 and unit_checks["fraction_max_abs_difference"] <= 1e-8 and unit_checks["flux_max_relative_difference"] <= 1e-8 and unit_checks["visible_line_sum_relative_difference"] <= 1e-8 and unit_checks["out_of_grid_temperature_raises_without_explicit_extrapolation"],
        "solver_residual_conservation_and_metrics": all(solver_checks.values()),
        "frozen_12_condition_baseline": all(freeze_checks.values()) and ref_check["reference_fraction_matches_frozen_history"],
    }
    summary = {
        "milestone": "R1.1 architecture closure: portable manifest restore with isolated explicit asset-root replay, unified SI rate evaluation, full-matrix residual/conservation checks, frozen 306-state 12-condition baseline",
        "date": "2026-12-25", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(), "elapsed_s": time.perf_counter() - started,
        "research_only": True, "production_admission": False,
        "reproducibility_levels": {
            "code_reproducible": True,
            "data_restorable": "local_copy_only (all 5 model datasets; manifest hashes and rebuild commands recorded)",
            "result_reproducible": "verified by isolated asset-root CLI replay for all 5 models; deltas <= 1e-12",
        },
        "registry_checks": registry_checks,
        "identity_checks": identity_checks,
        "portability": {
            "isolated_asset_root": f"<SYSTEM_TEMP>/{isolated_root.name}",
            "isolated_cwd": f"<SYSTEM_TEMP>/{isolated_root.name}",
            "isolated_root_absolute_local_only_omitted": True,
            "explicit_env": "ARSPECTWIN_CR_ASSET_ROOT",
            "restored_assets": restored,
            "replay_checks": replay_checks,
            "isolated_reference_results": isolated_results,
            "local_baseline_reference_results": baseline_results,
            "note": "Replays ran from cwd=isolated_root with explicit asset root; local outputs/ was not used by the resolver.",
        },
        "unit_checks": unit_checks,
        "solver_checks": solver_checks,
        "domain_12_conditions": rows,
        "frozen_baseline_comparison": freeze_rows,
        "freeze_checks": freeze_checks,
        "recomputed_converged_conditions": recomputed_converged_conditions,
        "reference_condition_freeze": ref_check,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "All model datasets are local-only derived research assets; independent restore requires explicit local copy of manifest-listed files.",
            "FAC-derived channels remain theoretical research candidates; no experimental validation is claimed.",
            "306-state physical dataset and 12-condition strict applicability domain remain unchanged in R1.1; CR v1.3 physics is a separate candidate stage.",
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
    print(json.dumps({
        "run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"],
        "portability_ok": all(v["restored_hash_verified"] and v["explicit_asset_root_used"] and v["fractions_match"] for v in summary["portability"]["replay_checks"].values()),
        "unit_checks": summary["unit_checks"], "solver_checks": summary["solver_checks"],
        "freeze_checks": summary["freeze_checks"], "reference_freeze_diff": summary["reference_condition_freeze"]["fraction_max_abs_difference"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
