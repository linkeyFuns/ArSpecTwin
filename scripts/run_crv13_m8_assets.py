# ruff: noqa: E501
"""CR v1.3 M8 local scientific asset manifest and isolated restore verification."""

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

TRACKED = ROOT / "docs/CRV13_M8_ASSET_MANIFEST.json"
SUMMARY_NAMES = (
    "CRV13_M8_AR2_IONIZATION_SUMMARY.json",
    "CRV13_M8_RR_TAIL_SUMMARY.json",
    "CRV13_M8_DR_TERMINAL_CONSTRAINTS_SUMMARY.json",
)
M8_SCRIPTS = (
    "scripts/fac_inputs/crv13_m8_ar2_t03_ci.py",
    "scripts/fac_inputs/crv13_m8_rr_tail.py",
    "scripts/run_crv13_m8_ar2_ionization.py",
    "scripts/run_crv13_m8_rr_tail.py",
    "scripts/run_crv13_m8_dr_terminal_constraints.py",
    "scripts/render_crv13_m8_report.py",
)
FAC_FILES = (
    (ROOT / "outputs/crv13_m8_fac/ar2_t03/t03.lev", "fac_m8_ar2_t03"),
    (ROOT / "outputs/crv13_m8_fac/ar2_t03/t03.cir", "fac_m8_ar2_t03"),
    (ROOT / "outputs/crv13_m8_fac/ar2_t03/run.log", "fac_m8_ar2_t03"),
    (ROOT / "outputs/crv13_m8_fac/rr_tail_21_30/rr_tail_21_30.lev", "fac_m8_rr_tail"),
    (ROOT / "outputs/crv13_m8_fac/rr_tail_21_30/rr_tail_21_30.rr", "fac_m8_rr_tail"),
    (ROOT / "outputs/crv13_m8_fac/rr_tail_21_30/run.log", "fac_m8_rr_tail"),
)


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _collect_m8_assets() -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    seen: set[str] = set()

    def put(rel: str, kind: str, asset_id: str) -> None:
        target = ROOT / rel
        if not target.is_file():
            raise FileNotFoundError(f"M8 asset missing: {rel}")
        if rel in seen:
            return
        seen.add(rel)
        entries.append({"asset_id": asset_id, "path": rel, "kind": kind})

    for name in SUMMARY_NAMES:
        put(f"docs/{name}", "tracked_summary", f"summary:{name}")
    ion = _read_json(ROOT / "docs/CRV13_M8_AR2_IONIZATION_SUMMARY.json")
    put(ion["model"]["dataset_path"], "cr_dataset_m8_ionization", "dataset:M8E20_fac_ar2_ionization")
    for path, kind in FAC_FILES:
        put(path.relative_to(ROOT).as_posix(), kind, f"fac:{kind}:{path.name}")
    for rel in M8_SCRIPTS:
        put(rel, "fac_input_script", f"script:{rel}")
    put("tests/test_crv13_m8_closure.py", "test", "test:test_crv13_m8_closure.py")
    return entries


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m8_assets", run_id)
    restore_root = out_dir / "restored_asset_root"
    assets = []
    for entry in _collect_m8_assets():
        source = ROOT / entry["path"]
        digest = sha256_file(source)
        restore_rel = f"{entry['kind']}/{source.name}"
        target = restore_root / restore_rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        restored_digest = sha256_file(target)
        assets.append({**entry, "sha256": digest, "bytes": source.stat().st_size, "canonical_relpath": restore_rel, "restored_sha256": restored_digest, "restore_verified": restored_digest == digest})
    counts = {kind: sum(1 for item in assets if item["kind"] == kind) for kind in sorted({item["kind"] for item in assets})}
    expected_total = len(SUMMARY_NAMES) + 1 + len(FAC_FILES) + len(M8_SCRIPTS) + 1
    checks = {
        "all_restore_hashes_match": all(item["restore_verified"] for item in assets),
        "summaries_complete": counts.get("tracked_summary") == len(SUMMARY_NAMES),
        "ionization_dataset_present": counts.get("cr_dataset_m8_ionization") == 1,
        "fac_outputs_complete": counts.get("fac_m8_ar2_t03") == 3 and counts.get("fac_m8_rr_tail") == 3,
        "scripts_complete": counts.get("fac_input_script") == len(M8_SCRIPTS),
        "test_file_present": counts.get("test") == 1,
        "asset_count_expected": len(assets) == expected_total,
    }
    summary = {
        "milestone": "CR v1.3 M8 local scientific asset manifest and isolated restore verification",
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
    print(json.dumps({"run_id": result["run_id"], "status": result["status"], "checks": result["checks"], "asset_count": result["asset_count"], "total_bytes": result["total_bytes"], "kind_counts": result["kind_counts"], "m8_stage": True}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
