# ruff: noqa: E501
"""CR v1.3 M2-M3 local scientific asset manifest and isolated restore verification.

Collects FAC CE outputs, model datasets, and tracked summary JSONs, records SHA-256 and
byte sizes, then copies them into an isolated restore root under outputs/ and verifies
that every restored file reproduces the manifest hash. Local-only derived assets are not
uploaded; restore is by explicit local copy.
"""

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

TRACKED = ROOT / "docs/CRV13_M2_M3_ASSET_MANIFEST.json"


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _asset_entries() -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    ce_roots = [ROOT / "outputs/akd01-akd07/runs/crv13_m2_ce_chunks", ROOT / "outputs/akd01-akd07/runs/crv13_m2_fast_basis"]
    for root in ce_roots:
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*")):
            if path.is_file() and path.suffix in (".lev", ".cer", ".ce", ".basis", ".log"):
                entries.append({"asset_id": f"fac_m2:{path.relative_to(ROOT).as_posix()}", "path": path.relative_to(ROOT).as_posix(), "kind": "fac_output"})
    for summary_name, key in (("docs/CRV13_M2_ASSEMBLY_SUMMARY.json", "models"),):
        summary_path = ROOT / summary_name
        if summary_path.is_file():
            summary = _load(summary_path)
            for name, model in summary.get(key, {}).items():
                rel = str(model["dataset_path"])
                entries.append({"asset_id": f"dataset:{name}", "path": rel, "kind": "cr_dataset"})
    registry_manifest = ROOT / "configs/models/cr_data_manifest_v1.0.0.json"
    if registry_manifest.is_file():
        manifest = _load(registry_manifest)
        for asset in manifest.get("assets", []):
            rel = str(asset["dataset"]["local_source_path"])
            if (ROOT / rel).is_file():
                entries.append({"asset_id": f"registry_dataset:{asset['asset_id']}", "path": rel, "kind": "cr_dataset"})
    for pattern in (
        "docs/CRV13_M2_CHANNEL_COVERAGE_SUMMARY.json", "docs/CRV13_M2_ASSEMBLY_SUMMARY.json", "docs/CRV13_M2_19P20P_MIXING_EVIDENCE.json",
        "docs/CRV13_M2_HH_SCREENING_SUMMARY.json", "docs/CRV13_M3_ONEFACTOR_SUMMARY.json",
        "docs/CRV13_M3_IONIZATION_TBR_AUDIT_SUMMARY.json", "docs/CRV13_M3_RADIATIVE_AUDIT_SUMMARY.json",
        "docs/CRV13_M3_EXACT_REDUCTION_SUMMARY.json", "docs/CRV13_M3_REGRESSION_SUMMARY.json",
    ):
        path = ROOT / pattern
        if path.is_file():
            entries.append({"asset_id": f"summary:{path.name}", "path": pattern, "kind": "tracked_summary"})
    return entries


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m2_m3_assets", run_id)
    restore_root = out_dir / "restored_asset_root"
    assets = []
    seen: set[str] = set()
    for entry in _asset_entries():
        if entry["path"] in seen:
            continue
        path = ROOT / entry["path"]
        if not path.is_file():
            raise FileNotFoundError(f"asset missing: {entry['path']}")
        seen.add(entry["path"])
        sha = sha256_file(path)
        restore_rel = f"{entry['kind']}/{path.name}"
        target = restore_root / restore_rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        restored_sha = sha256_file(target)
        assets.append({
            **entry, "sha256": sha, "bytes": path.stat().st_size,
            "canonical_relpath": restore_rel, "restored_sha256": restored_sha,
            "restore_verified": restored_sha == sha,
        })
    checks = {
        "assets_present": len(assets) > 0,
        "all_restore_hashes_match": all(a["restore_verified"] for a in assets),
        "fac_outputs_included": any(a["kind"] == "fac_output" for a in assets),
        "datasets_included": sum(1 for a in assets if a["kind"] == "cr_dataset") >= 4,
        "summaries_included": sum(1 for a in assets if a["kind"] == "tracked_summary") >= 4,
    }
    summary = {
        "milestone": "CR v1.3 M2-M3 local scientific asset manifest and isolated restore verification",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "restore_root": restore_root.relative_to(ROOT).as_posix(),
        "restore_mode": "explicit_local_copy_only",
        "asset_count": len(assets), "total_bytes": int(sum(a["bytes"] for a in assets)),
        "assets": assets,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
    }
    write_json(out_dir / "manifest.json", summary)
    write_json(TRACKED, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    s = run_study(args.run_id)
    print(json.dumps({"run_id": s["run_id"], "status": s["status"], "checks": s["checks"], "asset_count": s["asset_count"], "total_bytes": s["total_bytes"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
