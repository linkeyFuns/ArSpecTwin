# ruff: noqa: E501
"""CR v1.3 M4 local scientific asset manifest and isolated restore verification."""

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

TRACKED = ROOT / "docs/CRV13_M4_ASSET_MANIFEST.json"
SUMMARY_NAMES = (
    "CRV13_M4_MISSING_CHANNEL_PRIORITY_SUMMARY.json", "CRV13_M4_HIGHHIGH_ASSEMBLY_SUMMARY.json", "CRV13_M4_CONTROL_SUMMARY.json",
    "CRV13_M4_EXACT_REDUCTION_SUMMARY.json", "CRV13_M4_REDUCTION_AUDIT_SUMMARY.json", "CRV13_M4_DETAILED_BALANCE_SUMMARY.json",
    "CRV13_M4_DR_LOW_ENERGY_AUDIT_SUMMARY.json", "CRV13_M4_REGRESSION_SUMMARY.json",
)


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _collect() -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add(rel: str, kind: str, asset_id: str) -> None:
        path = ROOT / rel
        if not path.is_file():
            raise FileNotFoundError(f"M4 asset missing: {rel}")
        if rel in seen:
            return
        seen.add(rel)
        entries.append({"asset_id": asset_id, "path": rel, "kind": kind})

    asm = _load(ROOT / "docs/CRV13_M4_HIGHHIGH_ASSEMBLY_SUMMARY.json")
    for item in asm["fac_inputs"]["input_files"]:
        add(item["path"], "fac_output", f"fac_m4:{item['path']}")
    for name, model in asm["models"].items():
        add(model["dataset_path"], "cr_dataset", f"dataset:{name}")
    for name in SUMMARY_NAMES:
        add(f"docs/{name}", "tracked_summary", f"summary:{name}")
    # runner scripts/logs as provenance copies
    for rel in ("scripts/fac_inputs/crv13_m4_ce_hh.py", "scripts/fac_inputs/crv13_m4_ce_hh_split.py", "scripts/fac_inputs/run_crv13_m4_ce_chunks.sh", "scripts/fac_inputs/run_crv13_m4_split_jobs.sh", "scripts/fac_inputs/run_crv13_m4_split_probes.sh"):
        add(rel, "fac_input_script", f"script:{rel}")
    return entries


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m4_assets", run_id)
    restore_root = out_dir / "restored_asset_root"
    assets = []
    for entry in _collect():
        path = ROOT / entry["path"]
        sha = sha256_file(path)
        restore_rel = f"{entry['kind']}/{path.name}"
        target = restore_root / restore_rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        restored_sha = sha256_file(target)
        assets.append({**entry, "sha256": sha, "bytes": path.stat().st_size, "canonical_relpath": restore_rel, "restored_sha256": restored_sha, "restore_verified": restored_sha == sha})
    checks = {
        "assets_present": len(assets) > 0,
        "all_restore_hashes_match": all(a["restore_verified"] for a in assets),
        "fac_outputs_included": sum(1 for a in assets if a["kind"] == "fac_output") >= 16,
        "datasets_included": sum(1 for a in assets if a["kind"] == "cr_dataset") == 4,
        "summaries_included": sum(1 for a in assets if a["kind"] == "tracked_summary") == len(SUMMARY_NAMES),
    }
    summary = {
        "milestone": "CR v1.3 M4 local scientific asset manifest and isolated restore verification",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "restore_root": restore_root.relative_to(ROOT).as_posix(),
        "restore_mode": "explicit_local_copy_only", "asset_count": len(assets), "total_bytes": int(sum(a["bytes"] for a in assets)),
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
    result = run_study(parsed.run_id)
    payload = {
        "run_id": result["run_id"],
        "status": result["status"],
        "checks": result["checks"],
        "asset_count": result["asset_count"],
        "total_bytes": result["total_bytes"],
    }
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
