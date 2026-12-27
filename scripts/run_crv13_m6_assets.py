# ruff: noqa: E501
"""CR v1.3 M6 local scientific asset manifest and isolated restore verification."""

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

TRACKED = ROOT / "docs/CRV13_M6_ASSET_MANIFEST.json"
SUMMARY_NAMES = (
    "CRV13_M6_MISSING_PRIORITY_SUMMARY.json",
    "CRV13_M6_DEVIATION_REPAIR_SUMMARY.json",
    "CRV13_M6_UNIFIED_ASSEMBLY_SUMMARY.json",
    "CRV13_M6_REGRESSION_SUMMARY.json",
)
FAC_SOURCE_DIRS = (
    ("spd_cross", ROOT / "outputs/akd01-akd07/runs/crv13_m6_spd_cross", [f"spd{c}/m6spd{c}" for c in range(5)]),
    ("fg_internal", ROOT / "outputs/akd01-akd07/runs/crv13_m6_fg_internal", [f"fg{c}/m6fg{c}" for c in range(11) if c != 6] + [f"fg6_p{u}/m6fgp6_{u}" for u in (7, 8, 9, 10, 11)]),
    ("fgspd", ROOT / "outputs/akd01-akd07/runs/crv13_m6_fgspd", [f"fg{idx}_{g}/m6fgspd{idx}_{g}" for idx in (0, 4, 5, 9) for g in (0, 1)]),
    ("low", ROOT / "outputs/akd01-akd07/runs/crv13_m6_low", ["m6low"]),
)
M6_SCRIPTS = (
    "scripts/fac_inputs/crv13_m6_ce_spd.py", "scripts/fac_inputs/crv13_m6_ce_fg.py",
    "scripts/fac_inputs/crv13_m6_ce_fgspd.py", "scripts/fac_inputs/crv13_m6_ce_low.py",
    "scripts/fac_inputs/run_crv13_m6_all.sh", "scripts/fac_inputs/run_crv13_m6_spd_cross.sh",
    "scripts/fac_inputs/run_crv13_m6_fg_internal.sh", "scripts/fac_inputs/run_crv13_m6_fgspd.sh",
    "scripts/fac_inputs/run_crv13_m6_low.sh",
    "scripts/fac_inputs/crv13_m6_ce_fg_pair.py", "scripts/fac_inputs/run_crv13_m6_missing_jobs.sh",
    "scripts/fac_inputs/crv13_m6_resume_watcher.sh",
)


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _collect_m6_assets() -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    seen: set[str] = set()

    def put(rel: str, kind: str, asset_id: str) -> None:
        target = ROOT / rel
        if not target.is_file():
            raise FileNotFoundError(f"M6 asset missing: {rel}")
        if rel in seen:
            return
        seen.add(rel)
        entries.append({"asset_id": asset_id, "path": rel, "kind": kind})

    for name in SUMMARY_NAMES:
        put(f"docs/{name}", "tracked_summary", f"summary:{name}")
    assembly = _read_json(ROOT / "docs/CRV13_M6_UNIFIED_ASSEMBLY_SUMMARY.json")
    for name, model in assembly["models"].items():
        put(model["dataset_path"], "cr_dataset_unified", f"dataset:{name}")
    repair = _read_json(ROOT / "docs/CRV13_M6_DEVIATION_REPAIR_SUMMARY.json")
    for name, model in repair["repaired_models"].items():
        put(model["dataset_path"], "cr_dataset_repaired", f"dataset:{name}")
    for kind, base, stems in FAC_SOURCE_DIRS:
        for stem in stems:
            for suffix in (".lev", ".basis", "_ce.cer"):
                path = base / f"{stem}{suffix}"
                rel = path.relative_to(ROOT).as_posix()
                put(rel, f"fac_{kind}", f"fac:{kind}:{path.name}")
    for rel in M6_SCRIPTS:
        put(rel, "fac_input_script", f"script:{rel}")
    return entries


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m6_assets", run_id)
    restore_root = out_dir / "restored_asset_root"
    assets = []
    for entry in _collect_m6_assets():
        source = ROOT / entry["path"]
        digest = sha256_file(source)
        restore_rel = f"{entry['kind']}/{source.name}"
        target = restore_root / restore_rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        restored_digest = sha256_file(target)
        assets.append({**entry, "sha256": digest, "bytes": source.stat().st_size, "canonical_relpath": restore_rel, "restored_sha256": restored_digest, "restore_verified": restored_digest == digest})
    counts = {kind: sum(1 for item in assets if item["kind"] == kind) for kind in sorted({item["kind"] for item in assets})}
    checks = {
        "all_restore_hashes_match": all(item["restore_verified"] for item in assets),
        "summaries_complete": counts.get("tracked_summary") == 4,
        "unified_datasets_complete": counts.get("cr_dataset_unified") == 4,
        "repaired_datasets_complete": counts.get("cr_dataset_repaired") == 4,
        "fac_outputs_complete": sum(counts.get(k, 0) for k in ("fac_spd_cross", "fac_fg_internal", "fac_fgspd", "fac_low")) == 87,
        "fac_scripts_complete": counts.get("fac_input_script") == len(M6_SCRIPTS),
        "asset_count_expected": len(assets) == 111,
    }
    summary = {
        "milestone": "CR v1.3 M6 local scientific asset manifest and isolated restore verification",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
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
    print(json.dumps({"run_id": result["run_id"], "status": result["status"], "checks": result["checks"], "asset_count": result["asset_count"], "total_bytes": result["total_bytes"], "kind_counts": result["kind_counts"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
