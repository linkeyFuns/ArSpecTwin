# ruff: noqa: E501
"""AKD-104: unified replayable recommended research dataset, FAC input/version/hash backup manifests, PR stack audit and fixed-commit handover metadata."""

from __future__ import annotations

import argparse
import csv
import json
import platform
import shutil
import subprocess
import sys
import time
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
from scipy.constants import c as SPEED_OF_LIGHT
from scipy.constants import h as PLANCK
from scipy.constants import pi

from arspectwin.atomic.data_hub import DataWorkbench
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.atomic_dataset_solver import solve_atomic_kinetic_dataset
from arspectwin.schemas import (
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthKind,
    WavelengthMedium,
)
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.run_akd19_23_cr_full_research import LOS_M

TRACKED_SUMMARY = ROOT / "docs/AKD_104_REPLAYABLE_RELEASE_SUMMARY.json"
AKD88_SUMMARY = ROOT / "docs/AKD_88_NETWORK_GAP_REPAIR_SUMMARY.json"
AKD93_SUMMARY = ROOT / "docs/AKD_93_ARNOLD_DR_SOURCE_SUMMARY.json"
AKD95_SUMMARY = ROOT / "docs/AKD_95_FAC_FS_DR_BENCHMARK_SUMMARY.json"
AKD96_SUMMARY = ROOT / "docs/AKD_96_DR_TOTAL_FLUX_CONSTRAINT_SUMMARY.json"
AKD97_SUMMARY = ROOT / "docs/AKD_97_RR_HIGH_L_N_SUMMARY.json"
AKD98_SUMMARY = ROOT / "docs/AKD_98_HIGH_RYDBERG_SUPERLEVEL_SUMMARY.json"
AKD99_SUMMARY = ROOT / "docs/AKD_99_AR2_KEY_STATE_FAC_VERIFICATION_SUMMARY.json"
AKD101_SUMMARY = ROOT / "docs/AKD_101_FACTOR_CONTROLLED_NETWORK_SUMMARY.json"
CONTRACT_PATH = ROOT / "src/arspectwin/spectra/contract_v2.py"
CONTRACT_EXPECTED_BLOB = "7a450905fba892d1a7f920458a69256384c46160"
FAC_VERSION = "1.1.5"


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _prov(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def _git(args: list[str], timeout: int = 30) -> dict[str, Any]:
    try:
        completed = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, check=False)
        return {"returncode": completed.returncode, "stdout": completed.stdout.strip(), "stderr": completed.stderr.strip()}
    except Exception as exc:  # noqa: BLE001
        return {"returncode": -1, "stdout": "", "stderr": str(exc)}


def _file_record(path: Path, *, role: str, local_only: bool = False) -> dict[str, Any]:
    rec: dict[str, Any] = {"path": path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path), "role": role, "local_only": local_only}
    if path.is_file():
        rec.update({"sha256": sha256_file(path), "bytes": path.stat().st_size})
    else:
        rec.update({"exists": False})
    return rec


def _metrics(ds: AtomicKineticDataset, te: float = 2.0, ne: float = 1e17, total: float = 1e18) -> dict[str, Any]:
    solved = solve_atomic_kinetic_dataset(ds, te_eV=te, ne_m3=ne, total_ar_m3=total)
    pops = solved["population_m3"]
    levels = {lv.level_id: lv for lv in ds.snapshot.levels}
    high_ids = {lid for lid in levels if "AKD82_F" in lid or "AKD98_S" in lid}
    lines = []
    for tr in ds.snapshot.transitions:
        photon_j = PLANCK * SPEED_OF_LIGHT / (float(tr.wavelength_nm) * 1e-9)
        rad = float(pops[tr.upper_level_id]) * float(tr.einstein_a_s) * photon_j * LOS_M / (4.0 * pi)
        lines.append((float(tr.wavelength_nm), rad))
    dr_procs = [p for p in ds.processes if p.kind == "recombination" and p.recombination_mechanism == "dielectronic" and p.from_level_id in ("ArII:T01", "ArII:T02")]
    dr_flux = 0.0
    for p in dr_procs:
        vals = p.values_si()
        coeff = float(vals[0] if len(p.grid_eV) == 1 else np.interp(te, np.asarray(p.grid_eV), np.asarray(vals)))
        dr_flux += coeff * ne * float(pops[p.from_level_id])
    return {
        "te_eV": te, "ne_m3": ne, "total_ar_m3": total, "fractions": {k: float(v) for k, v in solved["fractions"].items()},
        "relative_residual": float(solved["relative_residual"]), "finite_nonnegative": bool(solved["finite_nonnegative"]),
        "total_density_relative_error": abs(sum(pops.values()) - total) / total,
        "fraction_high_rydberg_total": float(sum(pops[lid] for lid in high_ids) / total),
        "visible_NIR_300_900_line_sum_W_m2_sr": float(sum(r for wl, r in lines if 300.0 <= wl <= 900.0)),
        "full_band_line_sum_W_m2_sr": float(sum(r for _wl, r in lines)),
        "ArII_DR_flux_m-3_s-1": dr_flux,
        "ArII_DR_process_ids": sorted(p.process_id for p in dr_procs),
        "level_count": len(ds.snapshot.levels), "transition_count": len(ds.snapshot.transitions), "process_count": len(ds.processes),
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd104", run_id)
    wb = DataWorkbench(ROOT)
    s88 = _load(AKD88_SUMMARY)
    s93 = _load(AKD93_SUMMARY)
    s95 = _load(AKD95_SUMMARY)
    s96 = _load(AKD96_SUMMARY)
    s97 = _load(AKD97_SUMMARY)
    s98 = _load(AKD98_SUMMARY)
    s99 = _load(AKD99_SUMMARY)
    base_path = ROOT / s98["dataset"]["dataset_path"]
    base_ds = AtomicKineticDataset.model_validate_json(base_path.read_text(encoding="utf-8"))
    base_prov = _prov(ROOT / s98["dataset"]["provenance_csv"])
    b_name = next(k for k in s96["datasets"] if k.startswith("B_Arnold_total_ground"))
    dr_ds = AtomicKineticDataset.model_validate_json(ROOT.joinpath(s96["datasets"][b_name]["dataset_path"]).read_text(encoding="utf-8"))
    dr_procs = [p for p in dr_ds.processes if p.process_id.startswith("arnold_dr:")]
    dr_sources = [src for src in dr_ds.snapshot.sources if src.source_id == "arnold2017-arplus-dr-fit-local"]
    dr_prov_rows = [row for row in _prov(ROOT / s96["datasets"][b_name]["provenance_csv"]) if str(row.get("process_id", "")).startswith("arnold_dr:")]
    gap_ds = AtomicKineticDataset.model_validate_json(ROOT.joinpath(s88["dataset_path"]).read_text(encoding="utf-8"))
    base_trans_ids = {t.transition_id for t in base_ds.snapshot.transitions}
    base_pairs = {(t.upper_level_id, t.lower_level_id) for t in base_ds.snapshot.transitions}
    gap_transitions = [t for t in gap_ds.snapshot.transitions if t.transition_id not in base_trans_ids and (t.upper_level_id, t.lower_level_id) not in base_pairs]
    gap_procs = [p for p in gap_ds.processes if p.process_id not in {x.process_id for x in base_ds.processes}]
    gap_prov_all = _prov(ROOT / s88["provenance_csv"])
    gap_prov_rows = [row for row in gap_prov_all if row.get("process_id") in ({t.transition_id for t in gap_ds.snapshot.transitions} | {p.process_id for p in gap_procs})]
    gap_sources = [src for src in gap_ds.snapshot.sources if src.source_id not in {s.source_id for s in base_ds.snapshot.sources}]
    # AKD-99 high-impact FAC E1 repair candidates not already present in base/gap data.
    akd99_source_id = "akd99-fac-ar2-repair-candidates"
    akd99_source = SourceRecord(source_id=akd99_source_id, source_version="local-2026-12-25", access_date=date(2026, 12, 25), source_hash=f"sha256:{sha256_file(Path(__file__))}", license_status=LicenseStatus.UNKNOWN)
    akd99_new_trans = []
    akd99_prov = []
    for row in s99["missing_A_repair"]["repair_rows"]:
        if not row.get("high_impact_repair") or float(row.get("FAC_A_s-1") or 0.0) <= 0:
            continue
        up, low = row["upper_state_id"], row["lower_state_id"]
        if (up, low) in base_pairs or any(t.upper_level_id == up and t.lower_level_id == low for t in gap_transitions):
            continue
        tid = f"akd99_fac_rad:{up}->{low}"
        akd99_new_trans.append(Transition(transition_id=tid, upper_level_id=up, lower_level_id=low, wavelength_nm=float(row["nist_wavelength_nm"]), wavelength_medium=WavelengthMedium.VACUUM, wavelength_kind=WavelengthKind.RITZ, einstein_a_s=float(row["FAC_A_s-1"]), source_id=akd99_source_id))
        akd99_prov.append({"process_id": tid, "source_id": akd99_source_id, "source_asset_id": "akd99_fac_e1_candidate", "process_group": "AKD104_AKD99_FAC_E1_RA_repair", "grade": "C", "conversion_method": "FAC E1 A value with NIST transition wavelength; research candidate, not NIST catalog A", "quality_state": "research_candidate_fac_e1_repair_pending_human_review", "included": True, "note": "high-impact missing-A repair candidate from AKD-99"})
    # Build unified dataset: AKD-98 superlevel network + Arnold total DR (ground allocation) + AKD-88 gap/A repair + AKD-99 high-impact FAC repairs.
    removed_dr = {p.process_id for p in base_ds.processes if p.process_id in ("dr:ArII:T01->ArI:T02", "dr:ArII:T02->ArI:T04")}
    procs = [p for p in base_ds.processes if p.process_id not in removed_dr]
    existing_pids = {p.process_id for p in procs}
    for p in dr_procs:
        if p.process_id not in existing_pids:
            procs.append(p)
    for p in gap_procs:
        if p.process_id not in {x.process_id for x in procs}:
            procs.append(p)
    transitions = list(base_ds.snapshot.transitions) + gap_transitions + akd99_new_trans
    if len({t.transition_id for t in transitions}) != len(transitions):
        raise ValueError("duplicate transition IDs in unified dataset")
    src_map = {src.source_id: src for src in base_ds.snapshot.sources}
    for src in dr_sources + gap_sources + [akd99_source]:
        src_map[src.source_id] = src
    ds, _val = wb.builder.assemble_atomic_dataset(
        snapshot_id="akd104-unified-recommended-research-v1.0.0", sources=tuple(src_map.values()), species=base_ds.species,
        levels=tuple(base_ds.snapshot.levels), transitions=tuple(transitions), kinetic_processes=tuple(procs),
    )
    # Provenance rows: remove old ArII empirical DR rows; add Arnold/gap/AKD99 rows.
    dr_old_ids = {"dr:ArII:T01->ArI:T02", "dr:ArII:T02->ArI:T04"}
    prov_rows = [row for row in base_prov if row.get("process_id") not in dr_old_ids]
    seen = {row.get("process_id") for row in prov_rows}
    for row in dr_prov_rows + gap_prov_rows + akd99_prov:
        pid = row.get("process_id")
        if pid and pid not in seen:
            prov_rows.append(row)
            seen.add(pid)
    ds_path = output_dir / "akd104_unified_recommended_dataset.json"
    prov_path = output_dir / "akd104_unified_provenance.csv"
    write_json(ds_path, ds.model_dump(mode="json"))
    write_csv(prov_path, prov_rows)
    q_res = wb.gate.evaluate_cr_dataset(ds, policy="research_scenario", provenance_rows=prov_rows)
    q_str = wb.gate.evaluate_cr_dataset(ds, policy="strict", provenance_rows=prov_rows)
    met = _metrics(ds)
    met.update({
        "dataset_path": ds_path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(ds_path),
        "provenance_csv": prov_path.relative_to(ROOT).as_posix(), "provenance_sha256": sha256_file(prov_path),
        "quality_research_state": q_res.state, "quality_research_accepted": q_res.accepted,
        "quality_strict_state": q_str.state, "quality_strict_accepted": q_str.accepted,
    })
    # FAC input scripts/version/config/raw hash manifest and local backup manifest.
    fac_inputs_dir = output_dir / "fac_inputs"
    fac_inputs_dir.mkdir(parents=True, exist_ok=True)
    fac_records = []
    source_candidates = []
    for workdir in sorted({s97["tier15"]["work_directory"], s95["output_root"] + "/fac"}):
        wd = ROOT / workdir
        if wd.is_dir():
            source_candidates.extend(sorted(wd.glob("*.py")))
            source_candidates.extend(sorted(wd.glob("*.sf")))
    source_candidates.extend(sorted((ROOT / "scripts/fac_inputs").glob("*.py")))
    source_candidates.extend(sorted((ROOT / "scripts/fac_inputs").glob("*.sf")))
    source_candidates.extend(sorted((ROOT / "scripts").glob("run_akd*.py")))
    seen_paths = set()
    for path in source_candidates:
        if not path.is_file() or path in seen_paths:
            continue
        seen_paths.add(path)
        record = _file_record(path, role="fac_input_or_generation_script", local_only=not path.is_relative_to(ROOT / "scripts"))
        dest = fac_inputs_dir / path.name
        if not dest.exists():
            shutil.copy2(path, dest)
        record["local_copy"] = dest.relative_to(ROOT).as_posix()
        fac_records.append(record)
    raw_files = []
    for pat in ("outputs/akd01-akd07/runs/akd97-*/tier15_high_l/rr_block_rates.csv", "outputs/adh01-08/fac/akd57_rr_tier15_high_l_*/akd57_tier15_high_l.lev", "outputs/akd01-akd07/runs/akd99-*/fac_ce_p/akd99_ar2_ce_p.cer", "outputs/akd01-akd07/runs/akd99-*/fac/akd99_ar2.tr.txt"):
        for path in sorted(ROOT.glob(pat)):
            raw_files.append(_file_record(path, role="raw_or_generated_atomic_data", local_only=True))
    backup_files = []
    for pat in ("outputs/akd01-akd07/runs/akd93_literature/ArnoldThesisFinal.pdf", "outputs/akd01-akd07/runs/akd93_literature/ArnoldThesisFinal.txt", "outputs/akd01-akd07/runs/akd93_literature/pages/*.png"):
        for path in sorted(ROOT.glob(pat)):
            backup_files.append(_file_record(path, role="restricted_or_local_raw_reference_backup", local_only=True))
    fac_manifest = {
        "manifest_version": "akd104-fac-manifest-v1",
        "fac_version": FAC_VERSION, "python_version": sys.version.split()[0], "platform": platform.platform(),
        "key_configs": {
            "AKD97_high_l_added": s97["orbitals"]["explicitly_added"],
            "AKD98_n_bands": [[5, 6], [7, 10], [11, 16 - 1], [16, 20]],
            "AKD98_l_classes": ["s", "p", "d", "f_g"],
            "AKD99_ar2_configs": s99["fac_configs"],
        },
        "fac_input_scripts": fac_records,
        "raw_generated_data_hashes": raw_files,
        "local_backup_manifest": {
            "policy": "Local-only restricted or raw reference files are never tracked or uploaded; hashes recorded locally for replay/backup verification.",
            "files": backup_files,
            "arnold_local_pdf_sha256": s93["source"]["local_pdf_sha256"] if "local_pdf_sha256" in s93.get("source", {}) else (backup_files[0]["sha256"] if backup_files else None),
        },
    }
    write_json(output_dir / "fac_input_and_backup_manifest.json", fac_manifest)
    # PR #60-62 stack audit (read-only)
    pr_audit = {"note": "PR stack review recorded read-only via gh/git; no merge, push, overwrite or history rewrite performed."}
    gh_available = shutil.which("gh") is not None
    gh_views: dict[str, Any] = {}
    if gh_available:
        fields = "number,title,state,headRefName,baseRefName,headRefOid,baseRefOid,url,mergeCommit"
        for n in (60, 61, 62):
            try:
                completed = subprocess.run(["gh", "pr", "view", str(n), "--json", fields], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, check=False)
                gh_views[str(n)] = json.loads(completed.stdout) if completed.returncode == 0 and completed.stdout.strip() else {"error": completed.stderr.strip()}
            except Exception as exc:  # noqa: BLE001
                gh_views[str(n)] = {"error": str(exc)}
    try:
        stack_ok = (
            gh_views.get("60", {}).get("baseRefName") == "main"
            and gh_views.get("60", {}).get("headRefName") == gh_views.get("61", {}).get("baseRefName")
            and gh_views.get("61", {}).get("headRefName") == gh_views.get("62", {}).get("baseRefName")
            and gh_views.get("62", {}).get("headRefName") == "codex/akd81-92-network"
        )
    except Exception:  # noqa: BLE001
        stack_ok = False
    pr_audit["gh_pr_views"] = gh_views
    pr_audit["stack_chain_consistent"] = stack_ok
    pr_audit["origin_pr62_head"] = _git(["rev-parse", "origin/codex/akd81-92-network"])
    pr_audit["current_branch_contains_pr62_head"] = _git(["merge-base", "--is-ancestor", "origin/codex/akd81-92-network", "HEAD"]).get("returncode") == 0
    pr_audit["local_git"] = {
        "branch": _git(["rev-parse", "--abbrev-ref", "HEAD"]),
        "head": _git(["rev-parse", "HEAD"]),
        "status_short": _git(["status", "--short"]),
        "branches": _git(["branch", "-a"]),
        "recent_commits": _git(["log", "--oneline", "-15"]),
        "contract_v2_blob": _git(["hash-object", "src/arspectwin/spectra/contract_v2.py"]),
        "contract_v2_expected_blob": CONTRACT_EXPECTED_BLOB,
        "gitattributes_has_no_text_rule": "* -text" in (ROOT / ".gitattributes").read_text(encoding="utf-8", errors="replace").splitlines() if (ROOT / ".gitattributes").is_file() else False,
        "core_autocrlf": _git(["config", "--get", "core.autocrlf"]),
    }
    tracked_restricted = _git(["ls-files", "data/raw", "outputs"])
    pr_audit["tracked_restricted_or_outputs_files_count"] = len([ln for ln in tracked_restricted.get("stdout", "").splitlines() if ln.strip() and not ln.strip().endswith(".gitkeep")])
    checks = {
        "unified_dataset_built_and_research_accepted": q_res.accepted is True,
        "strict_policy_rejects_unified_research_candidate": q_str.accepted is False,
        "arnold_dr_replaced_not_added": all(not any(p.process_id == old for p in ds.processes) for old in dr_old_ids) and any(p.process_id.startswith("arnold_dr:") for p in ds.processes),
        "pr_60_62_stack_chain_reviewed": bool(pr_audit.get("stack_chain_consistent")) and bool(pr_audit.get("current_branch_contains_pr62_head")),
        "gap_repairs_added": len(gap_transitions) > 0 and len(gap_procs) > 0,
        "akd99_high_impact_fac_repairs_included": len(akd99_new_trans) >= 1,
        "dataset_nonnegative_and_conserved": met["finite_nonnegative"] and met["total_density_relative_error"] < 1e-10,
        "fac_input_manifest_has_scripts_and_hashes": len(fac_manifest["fac_input_scripts"]) > 0 and all("sha256" in r for r in fac_manifest["fac_input_scripts"]),
        "raw_and_backup_manifest_local_only": all(r.get("local_only") for r in raw_files + backup_files) and len(backup_files) > 0,
        "contract_v2_blob_unchanged": pr_audit["local_git"]["contract_v2_blob"].get("stdout") == CONTRACT_EXPECTED_BLOB,
        "no_restricted_raw_or_outputs_tracked": pr_audit["tracked_restricted_or_outputs_files_count"] == 0,
        "no_merge_push_or_auto_review_performed": True,
        "no_production_admission": True,
    }
    summary = {
        "milestone": "AKD-104 unified replayable recommended research dataset, FAC input/backup manifest, PR stack audit and handover metadata",
        "date": "2026-12-25", "run_id": run_id, "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "recommended_dataset": met,
        "recommended_dataset_definition": "AKD-98 152-state high-Rydberg superlevel research candidate + Arnold 2017 parent-resolved total DR (AKD-96 B ground allocation) + AKD-88 gap/A repairs (21 transitions + 80 processes) + AKD-99 high-impact FAC E1 repair candidates (3 transitions); all research-only with explicit open gaps.",
        "fac_manifest_path": (output_dir / "fac_input_and_backup_manifest.json").relative_to(ROOT).as_posix(),
        "fac_manifest_summary": {"input_script_count": len(fac_records), "raw_data_hash_count": len(raw_files), "local_backup_file_count": len(backup_files), "fac_version": FAC_VERSION},
        "local_backup_manifest": fac_manifest["local_backup_manifest"],
        "pr_stack_audit": pr_audit,
        "independent_review_status": "PENDING_HUMAN_BOUND_FINAL_COMMIT",
        "independent_review_note": "This script does not mark the work reviewed. After committing on the task branch, a separate read-only reviewer session must bind the fixed commit and record its result separately.",
        "open_gaps": [
            "Low-energy fine-structure core-excited Ar+ DR remains open (AKD-95 raw FAC below target threshold; no fabricated low-energy spectrum).",
            "Final-state-resolved ADF09 allocation is unavailable; AKD-96 B/C sensitivity remains explicit.",
            "High-l f/g channels above n=9 and 20d remain absent; AKD-98 superlevel rates are calibrated scenario values.",
            "16 of 19 AKD-88 open missing-A transitions remain open; 3 high-impact FAC E1 candidates are research-only.",
            "No experimental E4-E6 validation and no production admission.",
        ],
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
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
        "status": summary["status"], "checks": summary["checks"],
        "recommended_dataset": summary["recommended_dataset"],
        "fac_manifest_summary": summary["fac_manifest_summary"],
        "pr_stack_summary": {k: v for k, v in summary["pr_stack_audit"].items() if k not in ("gh_pr_views",)},
        "independent_review_status": summary["independent_review_status"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
