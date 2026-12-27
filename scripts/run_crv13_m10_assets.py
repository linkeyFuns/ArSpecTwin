# ruff: noqa: E501
"""CR v1.3 M10 local scientific asset manifest and isolated restore verification."""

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

TRACKED = ROOT / "docs/CRV13_M10_ASSET_MANIFEST.json"
SUMMARY_NAMES = (
    "CRV13_M10_AR2_3D_GAP_SUMMARY.json",
    "CRV13_M10_SPD_CROSS_FULLBAND_SUMMARY.json",
    "CRV13_M10_TAIL_VARIANTS_SUMMARY.json",
    "CRV13_M10_ACCEPTANCE_SUMMARY.json",
    "CRV13_M10_RELEASE_SUMMARY.json",
)
M10_SCRIPTS = (
    "scripts/fac_inputs/crv13_m10_ce_spd_cross_fullband.py",
    "scripts/fac_inputs/run_crv13_m10_spd_cross_fullband.sh",
    "scripts/run_crv13_m10_ar2_3d_gap.py",
    "scripts/run_crv13_m10_spd_cross_fullband.py",
    "scripts/run_crv13_m10_tail_variants.py",
    "scripts/run_crv13_m10_acceptance.py",
    "scripts/run_crv13_m10_release.py",
    "scripts/run_crv13_m10_assets.py",
    "scripts/render_crv13_m10_report.py",
)
CORE_FILES = (
    "scripts/crv1_run.py",
    "src/arspectwin/simulate/cr_metrics.py",
)
CONFIG_FILES = (
    "configs/models/cr_model_registry_v1.0.0.json",
    "configs/models/cr_data_manifest_v1.0.0.json",
)
CROSS_PAIRS = (
    (19, 20), (17, 18), (18, 19), (16, 17), (17, 19), (18, 20),
    (16, 18), (16, 19), (17, 20), (16, 20),
    (14, 15), (13, 15), (12, 15), (11, 15), (13, 14), (12, 14), (11, 14), (12, 13), (11, 13), (11, 12),
)


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _collect_m10_assets() -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    seen: set[str] = set()

    def put(rel: str, kind: str, asset_id: str) -> None:
        target = ROOT / rel
        if not target.is_file():
            raise FileNotFoundError(f"M10 asset missing: {rel}")
        if rel in seen:
            return
        seen.add(rel)
        entries.append({"asset_id": asset_id, "path": rel, "kind": kind})

    for name in SUMMARY_NAMES:
        put(f"docs/{name}", "tracked_summary", f"summary:{name}")
    release = _read_json(ROOT / "docs/CRV13_M10_RELEASE_SUMMARY.json")
    put(release["stable_local_model_path"], "cr_dataset_m10_release", "dataset:crv13_m10_explicit_560")
    put(release["provenance_csv_path"], "cr_dataset_m10_release_provenance", "provenance:crv13_m10_explicit_560")
    fac_base = ROOT / "outputs/crv13_m10_fac/spd_cross_fullband"
    for nlo, nhi in CROSS_PAIRS:
        d = fac_base / f"n{nlo}_{nhi}"
        for suffix in (".lev", ".basis", "_ce.ce", "_ce.cer"):
            path = d / f"m10spdpair{nlo}_{nhi}{suffix}"
            put(path.relative_to(ROOT).as_posix(), "fac_m10_spd_cross_fullband", f"fac:m10_spd_cross:{path.name}")
        log = d / "ce.log"
        put(log.relative_to(ROOT).as_posix(), "fac_m10_spd_cross_fullband_log", f"fac:m10_spd_cross:ce{nlo}_{nhi}.log")
    put((fac_base / "run.log").relative_to(ROOT).as_posix(), "fac_m10_spd_cross_fullband_log", "fac:m10_spd_cross:run.log")
    for rel in M10_SCRIPTS:
        put(rel, "fac_input_script", f"script:{rel}")
    for rel in CORE_FILES:
        put(rel, "core_cli_metric", f"core:{rel}")
    for rel in CONFIG_FILES:
        put(rel, "registry_manifest", f"config:{rel}")
    put("tests/test_crv13_m10_closure.py", "test", "test:test_crv13_m10_closure.py")
    return entries


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m10_assets", run_id)
    restore_root = out_dir / "restored_asset_root"
    assets = []
    for entry in _collect_m10_assets():
        source = ROOT / entry["path"]
        digest = sha256_file(source)
        restore_rel = f"{entry['kind']}/{source.name}"
        target = restore_root / restore_rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        restored_digest = sha256_file(target)
        assets.append({**entry, "sha256": digest, "bytes": source.stat().st_size, "canonical_relpath": restore_rel, "restored_sha256": restored_digest, "restore_verified": restored_digest == digest})
    counts = {kind: sum(1 for item in assets if item["kind"] == kind) for kind in sorted({item["kind"] for item in assets})}
    expected_total = len(SUMMARY_NAMES) + 2 + (len(CROSS_PAIRS) * 5 + 1) + len(M10_SCRIPTS) + len(CORE_FILES) + len(CONFIG_FILES) + 1
    checks = {
        "all_restore_hashes_match": all(item["restore_verified"] for item in assets),
        "summaries_complete": counts.get("tracked_summary") == len(SUMMARY_NAMES),
        "release_dataset_and_provenance_present": counts.get("cr_dataset_m10_release") == 1 and counts.get("cr_dataset_m10_release_provenance") == 1,
        "fac_outputs_complete": counts.get("fac_m10_spd_cross_fullband") == len(CROSS_PAIRS) * 4 and counts.get("fac_m10_spd_cross_fullband_log") == len(CROSS_PAIRS) + 1,
        "scripts_complete": counts.get("fac_input_script") == len(M10_SCRIPTS),
        "core_files_present": counts.get("core_cli_metric") == len(CORE_FILES),
        "registry_configs_present": counts.get("registry_manifest") == len(CONFIG_FILES),
        "test_file_present": counts.get("test") == 1,
        "asset_count_expected": len(assets) == expected_total,
    }
    summary = {
        "milestone": "CR v1.3 M10 local scientific asset manifest and isolated restore verification",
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
    print(json.dumps({"run_id": result["run_id"], "status": result["status"], "checks": result["checks"], "asset_count": result["asset_count"], "total_bytes": result["total_bytes"], "kind_counts": result["kind_counts"], "m10_stage": True}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
