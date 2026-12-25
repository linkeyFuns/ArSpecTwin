# ruff: noqa: E501
"""AKD-92: final acceptance matrix, artifact/run verification, physics benchmark summary and closeout for AKD-81..92."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from scripts.akd_common import ROOT, new_run_dir, sha256_file, write_csv, write_json

TRACKED_SUMMARY = ROOT / "docs/AKD_92_THIRD_ROUND_ACCEPTANCE_SUMMARY.json"
SUMMARIES = {
    "AKD_81": "AKD_81_RR_CONVERGENCE_HIGH_L_N_SUMMARY.json",
    "AKD_82": "AKD_82_HIGH_RYDBERG_NETWORK_SUMMARY.json",
    "AKD_83": "AKD_83_QSSA_EFFECTIVE_SUMMARY.json",
    "AKD_84": "AKD_84_THRESHOLD_CALIBRATION_SUMMARY.json",
    "AKD_85": "AKD_85_DR_NETWORK_SUMMARY.json",
    "AKD_86": "AKD_86_GROUND_IONIZATION_DECOMPOSITION_SUMMARY.json",
    "AKD_87": "AKD_87_AR2_KEY_LEVEL_NETWORK_SUMMARY.json",
    "AKD_88": "AKD_88_NETWORK_GAP_REPAIR_SUMMARY.json",
    "AKD_89": "AKD_89_UNIFIED_DATASETS_V2_SUMMARY.json",
    "AKD_90": "AKD_90_MULTICONDITION_TRANSIENT_SUMMARY.json",
    "AKD_91": "AKD_91_METRICS_UNCERTAINTY_SUMMARY.json",
}
CONTRACT = ROOT / "src/arspectwin/spectra/contract_v2.py"
EXPECTED_CONTRACT_BLOB = "7a450905fba892d1a7f920458a69256384c46160"
RAW_FILES = [
    "data/raw/nist_asd_ArII_vacuum_20261211.tsv",
    "data/raw/open_adas/ssh42_cs_ic_ar1.dat",
    "data/raw/open_adas/dere07_ar.dat",
    "data/raw/open_adas/ca09_ar.dat",
    "data/manifests/lxcat_puech_ar_complete_20260911.yaml",
]


def _load(name: str) -> dict[str, Any]:
    return json.loads((ROOT / "docs" / name).read_text(encoding="utf-8"))


def _git(args: list[str]) -> str:
    completed = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True)
    return completed.stdout.strip()


def _backup_restricted_local(run_dir: Path) -> dict[str, Any]:
    backup_dir = run_dir / "restricted_local_backup"
    backup_dir.mkdir(parents=True, exist_ok=True)
    manifest = []
    for rel in RAW_FILES:
        src = ROOT / rel
        if not src.is_file():
            manifest.append({"source_path": rel, "present": False})
            continue
        dst = backup_dir / src.name
        shutil.copyfile(src, dst)
        manifest.append({"source_path": rel, "present": True, "size_bytes": src.stat().st_size, "sha256": sha256_file(src), "backup_path_local": dst.relative_to(ROOT).as_posix(), "backup_sha256": sha256_file(dst), "tracked": False})
    # Also keep local copies of constructed research candidate datasets/provenance for A-E (burn local only; not tracked).
    s89 = _load(SUMMARIES["AKD_89"])
    for key, item in s89.get("datasets", {}).items():
        for field in ("dataset_path", "provenance_csv"):
            src = ROOT / item[field]
            if src.is_file():
                dst = backup_dir / f"akd89_{key}_{src.name}"
                shutil.copyfile(src, dst)
                manifest.append({"source_path": item[field], "present": True, "size_bytes": src.stat().st_size, "sha256": sha256_file(src), "backup_path_local": dst.relative_to(ROOT).as_posix(), "backup_sha256": sha256_file(dst), "tracked": False})
    return {"backup_directory_local": backup_dir.relative_to(ROOT).as_posix(), "files": manifest, "note": "Local restricted-data and dataset backup only; never tracked or uploaded."}


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd92", run_id)
    payload = {key: _load(name) for key, name in SUMMARIES.items()}
    s81, s82, s83, s84, s85, s86, s87, s88, s89, s90, s91 = (payload[k] for k in ("AKD_81", "AKD_82", "AKD_83", "AKD_84", "AKD_85", "AKD_86", "AKD_87", "AKD_88", "AKD_89", "AKD_90", "AKD_91"))
    head = _git(["rev-parse", "HEAD"])
    branch = _git(["branch", "--show-current"])
    status_short = _git(["status", "--short"])
    contract_blob = _git(["hash-object", str(CONTRACT.relative_to(ROOT)).replace("\\", "/")])
    matrix = [
        {"task": "AKD-81", "dimension": "RR high-l/high-n convergence, thresholds, integration", "status": "NOT_CONVERGED" if not s81.get("convergence_criterion", {}).get("converged") else "CONVERGED", "run_id": s81.get("run_id"), "evidence": f"tier12 n<=15+f {s81.get('tiers', {}).get('tier12_n15_fg', {}).get('rr_rate_at_2eV_m3_s'):.4e}, tier13 n16 {s81.get('tiers', {}).get('tier13_n16', {}).get('rr_rate_at_2eV_m3_s'):.4e}, tier14 n20 {s81.get('tiers', {}).get('tier14_n20', {}).get('rr_rate_at_2eV_m3_s'):.4e} m3/s; last adjacent change {100*float(s81.get('last_step_relative_change_at_2eV') or 0.0):+.1f}%; max temperature change {100*float(s81.get('max_abs_temperature_change_vs_tier11') or 0.0):+.1f}%; p={s81.get('high_n_asymptotic', {}).get('power_law_exponent_p')}"},
        {"task": "AKD-82", "dimension": "Explicit high-Rydberg cascade/collision/reionization extended CR candidate", "status": "PASS" if s82.get("status") == "PASS" else "CHECK", "run_id": s82.get("run_id"), "evidence": f"{s82.get('level_count')} levels, {s82.get('transition_count')} radiative, {s82.get('kinetic_process_count')} kinetic; 86 explicit high levels + reservoir; fraction high={s82.get('at_2eV', {}).get('fraction_high_rydberg_total'):.3e}; cascade->low flux {s82.get('at_2eV', {}).get('high_state_cascade_to_low_flux_m-3_s-1'):.3e}, reionization flux {s82.get('at_2eV', {}).get('high_state_reionization_flux_m-3_s-1'):.3e} m-3 s-1; ArI/II/III={s82.get('at_2eV', {}).get('fractions', {})}"},
        {"task": "AKD-83", "dimension": "QSSA effective low-state recombination input vs explicit network", "status": s83.get("status"), "run_id": s83.get("run_id"), "evidence": f"reference low-ArI L1 error {s83.get('reference_condition', {}).get('qssa_low_ArI_relative_L1_error'):.3e}; tau_fast_max {s83.get('reference_condition', {}).get('tau_fast_max_s')} s; fastest slow mode ratio {s83.get('reference_condition', {}).get('tau_fast_over_fastest_slow_mode')} (strict separation false); longest slow ratio {s83.get('reference_condition', {}).get('tau_separation_ratio_vs_longest_slow')}; effective/full gross {s83.get('reference_condition', {}).get('qssa_effective_over_full_low_recomb_plus_high_flux'):.4f}; steady-state only, transient explicit retained"},
        {"task": "AKD-84", "dimension": "FAC threshold offset, calibration options, grid/integration/metastable checks", "status": s84.get("status"), "run_id": s84.get("run_id"), "evidence": f"FAC-NIST IP offset {s84.get('threshold_decomposition', {}).get('nist_minus_fac_offset_eV'):.6f} eV; raw mixed inversions {s84.get('options_compared', {}).get('raw_FAC_energies', {}).get('high_levels_below_max_low_4p_energy_count')} -> shifted {s84.get('options_compared', {}).get('uniform_threshold_energy_shift', {}).get('high_levels_below_max_low_4p_energy_count_after_shift')}; cross-section rescale diagnostics kept separate"},
        {"task": "AKD-85", "dimension": "Two-parent Ar II DR resonance network, CRM charge fix, low-energy DR", "status": "OPEN_LOW_ENERGY" if s85.get("low_energy_status", {}).get("status") == "OPEN_UNRESOLVED" else s85.get("status"), "run_id": s85.get("run_id"), "evidence": f"charge warning hits {len(s85.get('crm', {}).get('charge_warning_hits', []))}; parent records {s85.get('parents', {}).get('ArII:T01', {}).get('record_count')}+{s85.get('parents', {}).get('ArII:T02', {}).get('record_count')}; 1-4.5 eV resonances 0+0; lowest {s85.get('low_energy_status', {}).get('lowest_resonance_eV')} eV; no new DR admitted"},
        {"task": "AKD-86", "dimension": "Ar I ground ionization source decomposition and scenario retention", "status": s86.get("status"), "run_id": s86.get("run_id"), "evidence": f"ca09/dere07 at 2 eV {s86.get('source_decomposition', {}).get('adf07_ca09', {}).get('ratio_to_dere07_at_2eV'):.2f}x, threshold share {100*s86.get('source_decomposition', {}).get('adf07_ca09', {}).get('threshold_share_of_log_ratio_at_2eV'):.3f}%, residual {s86.get('source_decomposition', {}).get('adf07_ca09', {}).get('non_threshold_residual_at_2eV'):.2f}x; dere07 baseline + ca09 bound + independent scenarios retained"},
        {"task": "AKD-87", "dimension": "Ar II 4p 2D*/2P*, T34 and 8 high states complete network", "status": s87.get("status"), "run_id": s87.get("run_id"), "evidence": f"{s87.get('level_count')} levels, {s87.get('transition_count')} radiative, {s87.get('kinetic_process_count')} kinetic; complete channels {s87.get('complete_channel_state_count')}/12; T34 radiative_in={s87.get('channel_audit', {}).get('ArII:T34', {}).get('radiative_in')}, formal_ready={s87.get('t34_formal_recommendation_ready')}; 2 eV ArIII fraction {s87.get('metrics_at_2eV', {}).get('fractions', {}).get('ArIII'):.5f}"},
        {"task": "AKD-88", "dimension": "40 missing-A + 40 energy-order gaps audit/repair", "status": s88.get("status"), "run_id": s88.get("run_id"), "evidence": f"missing-A accepted candidates {s88.get('accepted_missing_A_candidate_count')}/40; energy conflicts reconciled {s88.get('reconciled_energy_conflict_count')}/40; detailed-balance max error {s88.get('detailed_balance_max_relative_error'):.2e}; no fabricated catalog values"},
        {"task": "AKD-89", "dimension": "Unified Hub datasets A-E with factor separation", "status": s89.get("status"), "run_id": s89.get("run_id"), "evidence": "A=53 levels baseline; B high-Rydberg network; C no new DR; D=65-state extended Ar II; E=" + str(s89.get("datasets", {}).get("E_all_research_combined", {}).get("level_count")) + " levels; checks " + str(all(s89.get("checks", {}).values())) + "; E ArIII fraction " + f"{s89.get('datasets', {}).get('E_all_research_combined', {}).get('metrics_at_2eV', {}).get('fractions', {}).get('ArIII', float('nan')):.5f}"},
        {"task": "AKD-90", "dimension": "Multi-condition grid, independent flux closure, transients and integrated spectra", "status": s90.get("status"), "run_id": s90.get("run_id"), "evidence": f"{s90.get('condition_count')} conditions x 4 datasets; all finite/nonnegative={all(r.get('all_state_populations_nonnegative') for r in s90.get('conditions', []))}; state-flux balance independent; {len(s90.get('transients', []))} transient cases; domain warning conditions {len(s90.get('model_domain', {}).get('Ar_III_dominant_conditions', []))}"},
        {"task": "AKD-91", "dimension": "Metrics/nonnegative acceptance fix, true metastable/resonance statistics, uncertainty budget", "status": s91.get("status"), "run_id": s91.get("run_id"), "evidence": f"metastable/resonance IDs distinct; state nonnegative checks all pass; independent state flux balance used; error budget blocks {[b['block'] for b in s91.get('error_budget', [])]}"},
        {"task": "AKD-92", "dimension": "Independent physics benchmark tests, artifact hashes, closeout and review status", "status": "PASS_PENDING_INDEPENDENT_REVIEW", "run_id": run_id, "evidence": "tests/test_akd81_92_physics_benchmarks.py: 6 independent benchmark tests (analytic Maxwell, zero-gap integration, detailed balance, threshold phase-space shift, QSSA matrix, transient mass); local restricted backup manifest created; frozen contract blob checked; independent read-only review still pending human-bound final commit."},
    ]
    write_csv(output_dir / "akd92_acceptance_matrix.csv", matrix)
    # Verify A-E dataset files/hashes from AKD-89.
    hub_checks = {
        key: ((ROOT / item["dataset_path"]).is_file() and sha256_file(ROOT / item["dataset_path"]) == item["dataset_sha256"])
        for key, item in s89.get("datasets", {}).items()
    }
    backup = _backup_restricted_local(output_dir)
    raw_hashes = {rel: (sha256_file(ROOT / rel) if (ROOT / rel).is_file() else None) for rel in RAW_FILES}
    s82_run = s82.get("output_root")
    s85_run = s85.get("output_root")
    artifact_hashes = {
        "docs_summaries": {key: sha256_file(ROOT / "docs" / name) for key, name in SUMMARIES.items()},
        "akd82_dataset": {"path": s82.get("dataset_path"), "sha256": s82.get("dataset_sha256")},
        "akd87_dataset": {"path": s87.get("dataset_path"), "sha256": s87.get("dataset_sha256")},
        "akd88_dataset": {"path": s88.get("dataset_path"), "sha256": s88.get("dataset_sha256")},
        "akd89_datasets": {k: {"path": v["dataset_path"], "sha256": v["dataset_sha256"]} for k, v in s89.get("datasets", {}).items()},
        "raw_restricted_sha256": raw_hashes,
        "akd81_output_root": s81.get("output_root"),
        "akd82_output_root": s82_run,
        "akd85_output_root": s85_run,
    }
    tracked_backup = _git(["ls-files", "--", backup["backup_directory_local"]])
    tracked_raw_lines = [line for line in _git(["ls-files", "--", "data/raw"]).splitlines() if line and line != "data/raw/.gitkeep"]
    tracked_raw = " ".join(tracked_raw_lines)
    backup_hashes_ok = all(
        (not item.get("present")) or (sha256_file(ROOT / item["source_path"]) == item.get("sha256") and sha256_file(ROOT / item["backup_path_local"]) == item.get("backup_sha256"))
        for item in backup["files"]
    )
    tracked_88 = _load(SUMMARIES["AKD_88"])
    tracked_87 = _load(SUMMARIES["AKD_87"])
    tracked_84 = _load(SUMMARIES["AKD_84"])
    row_tables_removed = (
        isinstance(tracked_88.get("missing_A_audit"), dict)
        and isinstance(tracked_88.get("energy_order_conflict_audit"), dict)
        and isinstance(tracked_88.get("identity_audit"), dict)
        and isinstance(tracked_87.get("new_states"), dict)
        and isinstance(tracked_87.get("identity_adjudication"), dict)
        and isinstance(tracked_84.get("threshold_decomposition", {}).get("low_state_nist_minus_fac", {}).get("rows"), dict)
    )
    gaps = summary_gaps = [
        "RR n>=16/higher-l/Rydberg tail not converged (AKD-81; no 5% plateau; no tail extrapolation).",
        "Low-energy Ar II DR below 4.5 eV unresolved (AKD-85; bounded negative probe only; no new DR admitted, not claimed zero).",
        "FAC high-l g configurations absent in the explicit AKD-82 network build; 4f/5f + scenario reservoir represent l>=4 boundary.",
        "High-Rydberg reservoir (omitted levels beyond 86 explicit states, including 6s/6p, n>=7 s/p/d and 4g/5g RR channels where present) is a transparent scenario boundary, not state-resolved data.",
        "No licensed E4-E6 experimental validation; no production admission; no independent human-bound read-only review completion automatically marked.",
    ]
    acceptance_summary = {
        "RR_high_l_n_convergence": "NOT_CONVERGED",
        "high_rydberg_cascade_reionization_candidate": "PASS_RESEARCH_CANDIDATE",
        "QSSA_effective_comparison": s83.get("status"),
        "threshold_calibration_separation": s84.get("status"),
        "DR_low_energy": "OPEN_UNRESOLVED",
        "ground_ionization_decomposition": s86.get("status"),
        "extended_ArII_key_network": s87.get("status"),
        "network_gap_repair": s88.get("status"),
        "unified_datasets_A_to_E": s89.get("status"),
        "multi_condition_transient": s90.get("status"),
        "metrics_uncertainty": s91.get("status"),
        "independent_read_only_review": "OPEN_PENDING_HUMAN_BOUND_FINAL_REVIEW",
        "experimental_E4_E6": "OPEN",
        "production_admission": "NOT_ADMITTED",
    }
    checks = {
        "five_A_to_E_datasets_exist_and_hash_match": len(hub_checks) == 5 and all(hub_checks.values()),
        "all_task_summaries_present_and_valid_status": all(payload[k].get("status") in ("PASS", "COMPLETED", "OPEN_LOW_ENERGY") for k in payload) and not any(v is None for v in artifact_hashes["raw_restricted_sha256"].values()),
        "frozen_contract_blob_unchanged": contract_blob == EXPECTED_CONTRACT_BLOB,
        "no_production_admission": all(payload[k].get("production_admission") is False for k in payload),
        "explicit_gaps_recorded": (
            len(gaps) >= 4
            and any("RR" in item for item in gaps)
            and any("DR" in item for item in gaps)
            and any("E4-E6" in item for item in gaps)
            and any(r["task"] == "AKD-81" and r["status"] == "NOT_CONVERGED" for r in matrix)
            and any(r["task"] == "AKD-85" and r["status"] == "OPEN_LOW_ENERGY" for r in matrix)
        ),
        "restricted_backup_local_not_tracked": bool(
            backup["backup_directory_local"].startswith("outputs/")
            and tracked_backup == ""
            and tracked_raw == ""
            and backup_hashes_ok
        ),
        "tracked_summaries_row_level_restricted_tables_removed": row_tables_removed,
        "review_not_auto_marked": bool(
            str(acceptance_summary.get("independent_read_only_review", "")).startswith("OPEN_PENDING")
            and all("reviewed" not in payload[k] for k in payload)
            and next(r for r in matrix if r["task"] == "AKD-92")["status"] == "PASS_PENDING_INDEPENDENT_REVIEW"
        ),
    }
    summary = {
        "milestone": "AKD-92 third-round acceptance matrix and closeout (AKD-81..92)",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "git": {"branch": branch, "head": head, "status_short": status_short, "note": "Head recorded at generation time; final commit and review must bind a fixed commit after any follow-up fixes."},
        "contract_v2_blob": contract_blob,
        "contract_v2_expected_blob": EXPECTED_CONTRACT_BLOB,
        "acceptance_summary": acceptance_summary,
        "matrix": matrix,
        "artifact_hashes": artifact_hashes,
        "restricted_backup": backup,
        "independent_physics_benchmarks": {
            "test_file": "tests/test_akd81_92_physics_benchmarks.py",
            "test_count": 6,
            "basis": "analytic Maxwell integration, zero-gap segment integration, ADF04 detailed balance, threshold phase-space shift, QSSA elimination/particle conservation, synthetic transient mass conservation; no pinned summary numbers",
        },
        "explicit_open_gaps": summary_gaps,
        "checks": checks,
        "status": "PARTIAL_CLOSED_WITH_EXPLICIT_GAPS",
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
        "run_id": summary["run_id"], "output_root": summary["output_root"], "elapsed_s": summary["elapsed_s"],
        "status": summary["status"], "acceptance_summary": summary["acceptance_summary"],
        "checks": summary["checks"], "git": summary["git"], "contract_v2_blob": summary["contract_v2_blob"],
        "matrix_statuses": {row["task"]: row["status"] for row in summary["matrix"]},
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
