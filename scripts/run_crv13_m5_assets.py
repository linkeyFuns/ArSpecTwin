# ruff: noqa: E501
"""CR v1.3 M5 local scientific asset manifest and isolated restore verification."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.simulate.cr_model_registry import ROOT
from scripts.akd_common import new_run_dir, write_json

TRACKED = ROOT / "docs/CRV13_M5_ASSET_MANIFEST.json"
SUMMARY_NAMES = (
    "CRV13_M5_CORRECTED_ASSEMBLY_SUMMARY.json",
    "CRV13_M5_FAIR_CUTOFF_SUMMARY.json",
    "CRV13_M5_LEVEL_IDENTITY_SUMMARY.json",
    "CRV13_M5_EXACT_REDUCTION_M4_SUMMARY.json",
    "CRV13_M5_DETAILED_BALANCE_M4_SUMMARY.json",
    "CRV13_M5_DR_AUDIT_M4_SUMMARY.json",
)
SPLIT_BASIS_DIR = ROOT / "outputs/akd01-akd07/runs/crv13_m5_split_basis"


def _read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _collect_assets() -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    seen_paths: set[str] = set()

    def record(rel: str, kind: str, asset_id: str) -> None:
        path = ROOT / rel
        if not path.is_file():
            raise FileNotFoundError(f"M5 asset missing: {rel}")
        if rel in seen_paths:
            return
        seen_paths.add(rel)
        entries.append({"asset_id": asset_id, "path": rel, "kind": kind})

    corrected = _read(ROOT / "docs/CRV13_M5_CORRECTED_ASSEMBLY_SUMMARY.json")
    for name, model in corrected["models"].items():
        record(model["dataset_path"], "cr_dataset", f"dataset:{name}")
    fair = _read(ROOT / "docs/CRV13_M5_FAIR_CUTOFF_SUMMARY.json")
    record(fair["c10_hh_construction"]["dataset_path"], "cr_dataset", "dataset:C10_n10_hh_fair")
    for name in SUMMARY_NAMES:
        record(f"docs/{name}", "tracked_summary", f"summary:{name}")
    for chunk in (1, 2, 3):
        for group in (0, 1, 2):
            for suffix in (".basis", ".lev", ".lev.b"):
                path = SPLIT_BASIS_DIR / f"m4sp{chunk}_{group}{suffix}"
                record(path.relative_to(ROOT).as_posix(), "split_basis_probe", f"basis_probe:m4sp{chunk}_{group}{suffix}")
    record("scripts/fac_inputs/crv13_m5_split_basis_probe.py", "fac_input_script", "script:crv13_m5_split_basis_probe.py")
    record("scripts/fac_inputs/run_crv13_m5_split_basis_probes.sh", "fac_input_script", "script:run_crv13_m5_split_basis_probes.sh")
    return entries


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m5_assets", run_id)
    restore_root = out_dir / "restored_asset_root"
    assets = []
    for entry in _collect_assets():
        source = ROOT / entry["path"]
        digest = sha256_file(source)
        restore_rel = f"{entry['kind']}/{source.name}"
        target = restore_root / restore_rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        restored = sha256_file(target)
        assets.append({**entry, "sha256": digest, "bytes": source.stat().st_size, "canonical_relpath": restore_rel, "restored_sha256": restored, "restore_verified": restored == digest})
    checks = {
        "assets_present": len(assets) >= 39,
        "all_restore_hashes_match": all(item["restore_verified"] for item in assets),
        "corrected_datasets_included": sum(1 for item in assets if item["kind"] == "cr_dataset") == 5,
        "tracked_summaries_included": sum(1 for item in assets if item["kind"] == "tracked_summary") == len(SUMMARY_NAMES),
        "split_basis_files_included": sum(1 for item in assets if item["kind"] == "split_basis_probe") == 27,
        "fac_probe_scripts_included": sum(1 for item in assets if item["kind"] == "fac_input_script") == 2,
    }
    summary = {
        "milestone": "CR v1.3 M5 local scientific asset manifest and isolated restore verification",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "restore_root": restore_root.relative_to(ROOT).as_posix(),
        "restore_mode": "explicit_local_copy_only", "asset_count": len(assets), "total_bytes": int(sum(item["bytes"] for item in assets)),
        "assets": assets, "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
    }
    write_json(out_dir / "manifest.json", summary)
    write_json(TRACKED, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run-id", dest="run_id", default=None, help="override the generated run directory name")
    parsed = parser.parse_args()
    summary = run_study(parsed.run_id)
    payload = {"run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"], "asset_count": summary["asset_count"], "total_bytes": summary["total_bytes"]}
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
