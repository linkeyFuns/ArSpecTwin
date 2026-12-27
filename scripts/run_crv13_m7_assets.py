# ruff: noqa: E501
"""CR v1.3 M7 local scientific asset manifest and isolated restore verification."""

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

TRACKED = ROOT / "docs/CRV13_M7_ASSET_MANIFEST.json"
SUMMARY_NAMES = (
    "CRV13_M7_MODEL_CONTROL_SUMMARY.json",
    "CRV13_M7_LINE_BLOCKING_SUMMARY.json",
    "CRV13_M7_UNIFIED_ASSEMBLY_SUMMARY.json",
    "CRV13_M7_HIGHPREC_CHECK_SUMMARY.json",
    "CRV13_M7_EXACT_REDUCTION_SUMMARY.json",
    "CRV13_M7_REDUCTION_VALIDATION_SUMMARY.json",
    "CRV13_M7_AR2_TAIL_PREPARATION_SUMMARY.json",
    "CRV13_M7_REGRESSION_SUMMARY.json",
    "CRV13_M7_NEAR_DEGENERATE_SENSITIVITY_SUMMARY.json",
)
M7_SCRIPTS = (
    "scripts/fac_inputs/crv13_m7_ce_spd_pair.py",
    "scripts/fac_inputs/crv13_m7_ce_spd_within_compact.py",
    "scripts/fac_inputs/crv13_m7_ce_low_extra.py",
    "scripts/fac_inputs/crv13_m7_ce_highprec.py",
    "scripts/fac_inputs/crv13_m7_ce_fg_same.py",
    "scripts/fac_inputs/run_crv13_m7_fac_fast.sh",
    "scripts/fac_inputs/run_crv13_m7_fg_same.sh",
    "scripts/fac_inputs/run_crv13_m7_fg_same_after_pairs.sh",
    "scripts/fac_inputs/run_crv13_m7_supervisor.sh",
    "scripts/run_crv13_m7_model_control.py",
    "scripts/run_crv13_m7_line_blocking.py",
    "scripts/run_crv13_m7_unified_assembly.py",
    "scripts/run_crv13_m7_highprec_comparison.py",
    "scripts/run_crv13_m7_reduction_validation.py",
    "scripts/run_crv13_m7_ar2_tail_preparation.py",
    "scripts/run_crv13_m7_regression.py",
    "scripts/run_crv13_m7_near_degenerate_sensitivity.py",
    "scripts/render_crv13_m7_report.py",
)
SPDI_PAIRS = (
    (11, 12), (11, 13), (11, 14), (11, 15), (12, 13), (12, 14), (12, 15), (13, 14), (13, 15), (14, 15),
    (16, 17), (16, 18), (16, 19), (16, 20), (17, 18), (17, 19), (17, 20), (18, 19), (18, 20), (19, 20),
)
FAC_SOURCE_DIRS = (
    ("m7_fgspd", ROOT / "outputs/akd01-akd07/runs/crv13_m7_fgspd", [f"fg{idx}_{g}/m6fgspd{idx}_{g}" for idx in (1, 2, 3, 6, 7, 8, 10, 11) for g in (0, 1)]),
    ("m7_spd_internal_cross", ROOT / "outputs/akd01-akd07/runs/crv13_m7_spd_internal", [f"pair{nlo}_{nhi}/m7spdpair{nlo}_{nhi}" for nlo, nhi in SPDI_PAIRS]),
    ("m7_spd_internal_within", ROOT / "outputs/akd01-akd07/runs/crv13_m7_spd_internal", [f"within{n}/m7spdw{n}" for n in range(11, 21)]),
    ("m7_low", ROOT / "outputs/akd01-akd07/runs/crv13_m7_low", ["pp/m7lowpp", "fg/m7lowfg"]),
    ("m7_highprec", ROOT / "outputs/akd01-akd07/runs/crv13_m7_highprec", ["hp0/m7hp0", "hp1/m7hp1"]),
)


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _collect_m7_assets() -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    seen: set[str] = set()

    def put(rel: str, kind: str, asset_id: str) -> None:
        target = ROOT / rel
        if not target.is_file():
            raise FileNotFoundError(f"M7 asset missing: {rel}")
        if rel in seen:
            return
        seen.add(rel)
        entries.append({"asset_id": asset_id, "path": rel, "kind": kind})

    for name in SUMMARY_NAMES:
        put(f"docs/{name}", "tracked_summary", f"summary:{name}")
    assembly = _read_json(ROOT / "docs/CRV13_M7_UNIFIED_ASSEMBLY_SUMMARY.json")
    for name, model in assembly["models"].items():
        put(model["dataset_path"], "cr_dataset_unified", f"dataset:{name}")
    control = _read_json(ROOT / "docs/CRV13_M7_MODEL_CONTROL_SUMMARY.json")
    for name, model in control["models"].items():
        put(model["dataset_path"], "cr_dataset_control", f"dataset:{name}")
    for kind, base, stems in FAC_SOURCE_DIRS:
        for stem in stems:
            for suffix in (".lev", ".basis", "_ce.cer"):
                path = base / f"{stem}{suffix}"
                put(path.relative_to(ROOT).as_posix(), f"fac_{kind}", f"fac:{kind}:{path.name}")
    fg_same_base = ROOT / "outputs/akd01-akd07/runs/crv13_m7_fg_same"
    for idx in range(12):
        stem = f"fg{idx}/m7fgs{idx}"
        if all((fg_same_base / f"{stem}{suffix}").is_file() and (fg_same_base / f"{stem}{suffix}").stat().st_size > 0 for suffix in (".lev", ".basis", "_ce.cer")):
            for suffix in (".lev", ".basis", "_ce.cer"):
                path = fg_same_base / f"{stem}{suffix}"
                put(path.relative_to(ROOT).as_posix(), "fac_m7_fg_same", f"fac:m7_fg_same:{path.name}")
    for rel in M7_SCRIPTS:
        put(rel, "fac_input_script", f"script:{rel}")
    return entries


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m7_assets", run_id)
    restore_root = out_dir / "restored_asset_root"
    assets = []
    for entry in _collect_m7_assets():
        source = ROOT / entry["path"]
        digest = sha256_file(source)
        restore_rel = f"{entry['kind']}/{source.name}"
        target = restore_root / restore_rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        restored_digest = sha256_file(target)
        assets.append({**entry, "sha256": digest, "bytes": source.stat().st_size, "canonical_relpath": restore_rel, "restored_sha256": restored_digest, "restore_verified": restored_digest == digest})
    counts = {kind: sum(1 for item in assets if item["kind"] == kind) for kind in sorted({item["kind"] for item in assets})}
    expected_total = len(SUMMARY_NAMES) + 5 + 3 + (16 + 20 + 10 + 2 + 2) * 3 + counts.get("fac_m7_fg_same", 0) + len(M7_SCRIPTS)
    checks = {
        "all_restore_hashes_match": all(item["restore_verified"] for item in assets),
        "summaries_complete": counts.get("tracked_summary") == len(SUMMARY_NAMES),
        "unified_datasets_complete": counts.get("cr_dataset_unified") == 5,
        "control_datasets_complete": counts.get("cr_dataset_control") == 3,
        "fac_outputs_complete": counts.get("fac_m7_fgspd") == 48 and counts.get("fac_m7_spd_internal_cross") == 60 and counts.get("fac_m7_spd_internal_within") == 30 and counts.get("fac_m7_low") == 6 and counts.get("fac_m7_highprec") == 6,
        "fac_scripts_complete": counts.get("fac_input_script") == len(M7_SCRIPTS),
        "asset_count_expected": len(assets) == expected_total,
    }
    summary = {
        "milestone": "CR v1.3 M7 local scientific asset manifest and isolated restore verification",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "restore_root": restore_root.relative_to(ROOT).as_posix(),
        "restore_mode": "explicit_local_copy_only", "asset_count": len(assets), "total_bytes": int(sum(item["bytes"] for item in assets)),
        "kind_counts": counts, "fg_same_config_assets_present": counts.get("fac_m7_fg_same", 0) == 36,
        "assets": assets, "checks": checks,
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
    print(json.dumps({"run_id": result["run_id"], "status": result["status"], "checks": result["checks"], "asset_count": result["asset_count"], "total_bytes": result["total_bytes"], "kind_counts": result["kind_counts"], "fg_same_config_assets_present": result["fg_same_config_assets_present"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
