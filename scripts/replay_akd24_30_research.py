"""AKD-30 local replay for the AKD-24..30 research extension.

Re-executes the CR research model with a fresh system-generated run ID, checks
deterministic model results against the tracked summary, and verifies the fresh
run manifest artifact hashes. Research-only; never marks independent review.
"""

from __future__ import annotations

import argparse
import json
import math
from typing import Any

from scripts.akd_common import ROOT, new_run_dir, sha256_file, write_json
from scripts.run_akd19_23_cr_full_research import TRACKED_SUMMARY, run_full_model


def _close(left: float, right: float, *, rel_tol: float = 1e-10, abs_tol: float = 1e-18) -> bool:
    return math.isclose(float(left), float(right), rel_tol=rel_tol, abs_tol=abs_tol)


def _manifest_check(summary: dict[str, Any]) -> dict[str, Any]:
    output_root = ROOT / str(summary["output_root"])
    manifest_path = output_root / "akd30_run_manifest.json"
    if not manifest_path.is_file():
        return {"ok": False, "reason": "manifest missing"}
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    failures = []
    for name, entry in manifest.get("artifacts", {}).items():
        path = ROOT / entry["path"]
        if not path.is_file():
            failures.append({"artifact": name, "reason": "missing"})
            continue
        actual = sha256_file(path)
        if actual != entry["sha256"]:
            failures.append({"artifact": name, "reason": "sha256_mismatch"})
    provenance = summary.get("provenance", {})
    return {
        "ok": (
            not failures
            and manifest.get("model_identity_sha256") == provenance.get("model_identity_sha256")
        ),
        "manifest_path": manifest_path.relative_to(ROOT).as_posix(),
        "artifact_count": len(manifest.get("artifacts", {})),
        "failures": failures,
        "model_identity_sha256": manifest.get("model_identity_sha256"),
    }


def replay(replay_id: str | None = None) -> dict[str, Any]:
    tracked = json.loads(TRACKED_SUMMARY.read_text(encoding="utf-8"))
    fresh = run_full_model(None, write_tracked=False)
    checks: dict[str, bool] = {}
    checks["state_count"] = fresh["state_count"] == tracked["state_count"]
    checks["process_count"] = fresh["process_count"] == tracked["process_count"]
    checks["grade_counts"] = fresh["grade_counts"] == tracked["grade_counts"]
    checks["state_counts_by_species"] = (
        fresh["state_counts_by_species"] == tracked["state_counts_by_species"]
    )
    checks["line_count"] = fresh["line_count"] == tracked["line_count"]
    checks["steady_row_count"] = (
        len(fresh["steady_state_validation"]) == len(tracked["steady_state_validation"])
    )
    steep_ok = checks["steady_row_count"]
    if steep_ok:
        paired = zip(
            fresh["steady_state_validation"], tracked["steady_state_validation"], strict=True,
        )
        for left, right in paired:
            for key in ("fraction_ArI", "fraction_ArII", "fraction_ArIII", "relative_residual"):
                steep_ok = steep_ok and _close(left[key], right[key], rel_tol=1e-10, abs_tol=1e-14)
    checks["steady_results_match"] = steep_ok
    fresh_transient_last = fresh["transient_validation"][-1]
    tracked_transient_last = tracked["transient_validation"][-1]
    checks["transient_final_match"] = all(
        _close(fresh_transient_last[key], tracked_transient_last[key], rel_tol=1e-8, abs_tol=1e-14)
        for key in ("fraction_ArI", "fraction_ArII", "fraction_ArIII")
    )
    fresh_qn = fresh["quasineutral_scan"]
    tracked_qn = tracked["quasineutral_scan"]
    checks["quasineutral_row_count_and_status"] = (
        len(fresh_qn) == len(tracked_qn)
        and [row["status"] for row in fresh_qn] == [row["status"] for row in tracked_qn]
    )
    checks["quasineutral_fraction_match"] = all(
        (
            left["status"] != "converged"
            or all(
                _close(left[key], right[key], rel_tol=1e-8, abs_tol=1e-14)
                for key in (
                    "electron_density_m3", "fraction_ArI", "fraction_ArII", "fraction_ArIII",
                )
            )
        )
        for left, right in zip(fresh_qn, tracked_qn, strict=True)
    )
    checks["missing_A_count"] = (
        fresh["missing_A_error_budget"]["missing_A_pair_count"]
        == tracked["missing_A_error_budget"]["missing_A_pair_count"]
    )
    checks["conflict_scenario_count"] = (
        fresh["conflict_scenario"]["scenario_process_count"]
        == tracked["conflict_scenario"]["scenario_process_count"]
    )
    checks["dataset_counts"] = (
        fresh["unified_atomic_kinetic_dataset"]["level_count"]
        == tracked["unified_atomic_kinetic_dataset"]["level_count"]
        and fresh["unified_atomic_kinetic_dataset"]["transition_count"]
        == tracked["unified_atomic_kinetic_dataset"]["transition_count"]
        and fresh["unified_atomic_kinetic_dataset"]["kinetic_process_count"]
        == tracked["unified_atomic_kinetic_dataset"]["kinetic_process_count"]
    )
    fresh_spectrum_val = fresh["synthetic_forward_spectrum"]["validation"]
    tracked_spectrum_val = tracked["synthetic_forward_spectrum"]["validation"]
    line_diff = fresh_spectrum_val[
        "atomic_cr_spectrum_max_relative_line_radiance_difference_vs_line_list"
    ]
    checks["synthetic_forward_validation"] = (
        fresh_spectrum_val["visible_nir_line_count"]
        == tracked_spectrum_val["visible_nir_line_count"]
        and float(line_diff) < 1e-12
    )
    checks["model_identity_matches_tracked"] = (
        fresh["provenance"]["model_identity_sha256"]
        == tracked["provenance"]["model_identity_sha256"]
    )
    manifest_result = _manifest_check(fresh)
    checks["manifest_artifacts_verified"] = bool(manifest_result["ok"])
    replay_id, output_dir = new_run_dir("akd24-30-replay", replay_id)
    overall = all(checks.values())
    payload = {
        "schema_version": "akd-24-30-replay/1.0.0",
        "replay_id": replay_id,
        "fresh_run_id": fresh["run_id"],
        "fresh_output_root": fresh["output_root"],
        "tracked_run_id": tracked["run_id"],
        "tracked_output_root": tracked["output_root"],
        "overall_passed": overall,
        "checks": checks,
        "fresh_manifest": manifest_result,
        "research_only": True,
        "production_admission": False,
        "independent_scientific_review": (
            "pending_independent_review; replay does not mark review complete"
        ),
        "output_root": output_dir.relative_to(ROOT).as_posix(),
    }
    write_json(output_dir / "summary.json", payload)
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay-id", default=None)
    args = parser.parse_args()
    payload = replay(args.replay_id)
    print(json.dumps({
        "replay_id": payload["replay_id"],
        "fresh_run_id": payload["fresh_run_id"],
        "tracked_run_id": payload["tracked_run_id"],
        "overall_passed": payload["overall_passed"],
        "checks": payload["checks"],
        "fresh_manifest": payload["fresh_manifest"],
        "output_root": payload["output_root"],
    }, ensure_ascii=False, indent=2))
    return 0 if payload["overall_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
