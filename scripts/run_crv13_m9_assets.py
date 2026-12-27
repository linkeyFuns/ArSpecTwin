# ruff: noqa: E501
"""CR v1.3 M9 local scientific asset manifest and isolated restore verification."""

from __future__ import annotations

import argparse
import json
import shutil
import time
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.simulate.cr_model_registry import ROOT
from scripts.akd_common import new_run_dir, write_json

TRACKED = ROOT / "docs/CRV13_M9_ASSET_MANIFEST.json"
SUMMARY_NAMES = (
    "CRV13_M9_IONIZATION_BRANCH_TBR_SUMMARY.json",
    "CRV13_M9_SPD_INTERNAL_PRIORITY_SUMMARY.json",
    "CRV13_M9_TAIL_RECOMBINATION_SUMMARY.json",
    "CRV13_M9_ACCEPTANCE_SUMMARY.json",
    "CRV13_M9_DR_SENSITIVITY_SUMMARY.json",
    "CRV13_M9_RELEASE_SUMMARY.json",
)
M9_SCRIPTS = (
    "scripts/fac_inputs/crv13_m9_ce_spd_within_fullband.py",
    "scripts/fac_inputs/run_crv13_m9_spd_within_fullband.sh",
    "scripts/run_crv13_m9_ionization_branch_tbr.py",
    "scripts/run_crv13_m9_spd_internal_priority.py",
    "scripts/run_crv13_m9_tail_recombination.py",
    "scripts/run_crv13_m9_dr_sensitivity.py",
    "scripts/run_crv13_m9_acceptance.py",
    "scripts/run_crv13_m9_release.py",
    "scripts/run_crv13_m9_assets.py",
    "scripts/render_crv13_m9_report.py",
)
CONFIG_FILES = (
    "configs/models/cr_model_registry_v1.0.0.json",
    "configs/models/cr_data_manifest_v1.0.0.json",
)


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _collect_m9_assets() -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    seen: set[str] = set()

    def put(rel: str, kind: str, asset_id: str) -> None:
        target = ROOT / rel
        if not target.is_file():
            raise FileNotFoundError(f"M9 asset missing: {rel}")
        if rel in seen:
            return
        seen.add(rel)
        entries.append({"asset_id": asset_id, "path": rel, "kind": kind})

    for name in SUMMARY_NAMES:
        put(f"docs/{name}", "tracked_summary", f"summary:{name}")
    release = _read_json(ROOT / "docs/CRV13_M9_RELEASE_SUMMARY.json")
    put(release["stable_local_model_path"], "cr_dataset_m9_release", "dataset:crv13_m9_explicit_560")
    put(release["provenance_csv_path"], "cr_dataset_m9_release_provenance", "provenance:crv13_m9_explicit_560")
    fac_base = ROOT / "outputs/crv13_m9_fac/spd_within_fullband"
    for n in range(17, 21):
        for suffix in (".lev", ".basis", "_ce.ce", "_ce.cer"):
            path = fac_base / f"n{n}" / f"m9spdwfb{n}{suffix}"
            put(path.relative_to(ROOT).as_posix(), "fac_m9_spd_fullband", f"fac:m9_spd_within_fullband:{path.name}")
        log = fac_base / f"n{n}" / "ce.log"
        put(log.relative_to(ROOT).as_posix(), "fac_m9_spd_fullband_log", f"fac:m9_spd_within_fullband:ce{n}.log")
    run_log = fac_base / "run.log"
    put(run_log.relative_to(ROOT).as_posix(), "fac_m9_spd_fullband_log", "fac:m9_spd_within_fullband:run.log")
    for rel in M9_SCRIPTS:
        put(rel, "fac_input_script", f"script:{rel}")
    for rel in CONFIG_FILES:
        put(rel, "registry_manifest", f"config:{rel}")
    put("tests/test_crv13_m9_closure.py", "test", "test:test_crv13_m9_closure.py")
    return entries


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m9_assets", run_id)
    restore_root = out_dir / "restored_asset_root"
    assets = []
    for entry in _collect_m9_assets():
        source = ROOT / entry["path"]
        digest = sha256_file(source)
        restore_rel = f"{entry['kind']}/{source.name}"
        target = restore_root / restore_rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        restored_digest = sha256_file(target)
        assets.append({**entry, "sha256": digest, "bytes": source.stat().st_size, "canonical_relpath": restore_rel, "restored_sha256": restored_digest, "restore_verified": restored_digest == digest})
    counts = {kind: sum(1 for item in assets if item["kind"] == kind) for kind in sorted({item["kind"] for item in assets})}
    expected_total = len(SUMMARY_NAMES) + 2 + (4 * 5 + 1) + len(M9_SCRIPTS) + len(CONFIG_FILES) + 1
    checks = {
        "all_restore_hashes_match": all(item["restore_verified"] for item in assets),
        "summaries_complete": counts.get("tracked_summary") == len(SUMMARY_NAMES),
        "release_dataset_and_provenance_present": counts.get("cr_dataset_m9_release") == 1 and counts.get("cr_dataset_m9_release_provenance") == 1,
        "fac_outputs_complete": counts.get("fac_m9_spd_fullband") == 16 and counts.get("fac_m9_spd_fullband_log") == 5,
        "scripts_complete": counts.get("fac_input_script") == len(M9_SCRIPTS),
        "registry_configs_present": counts.get("registry_manifest") == len(CONFIG_FILES),
        "test_file_present": counts.get("test") == 1,
        "asset_count_expected": len(assets) == expected_total,
    }
    summary = {
        "milestone": "CR v1.3 M9 local scientific asset manifest and isolated restore verification",
        "date": "2026-12-27", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "restore_root": restore_root.relative_to(ROOT).as_posix(),
        "restore_mode": "explicit_local_copy_only", "asset_count": len(assets), "total_bytes": int(sum(item["bytes"] for item in assets)),
        "kind_counts": counts, "assets": assets, "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
    }
    write_json(out_dir / "manifest.json", summary)
    write_json(TRACKED, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    result = run_study(args.run_id)
    print(json.dumps({"run_id": result["run_id"], "status": result["status"], "checks": result["checks"], "asset_count": result["asset_count"], "total_bytes": result["total_bytes"], "kind_counts": result["kind_counts"], "m9_stage": True}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
