# ruff: noqa: E501
"""Runnable CR v1 research model entry: load fixed dataset (hash-checked), solve fixed-ne or quasi-neutral steady state, and emit populations/line results."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from scripts.akd_common import ROOT, write_json
from scripts.run_akd65_multicondition_cr import _solve_fixed, _solve_quasineutral
from scripts.run_crv1_convergence import _metrics

MODEL_SUMMARY_V1 = ROOT / "docs/CRV1_MODEL_SUMMARY.json"
MODEL_SUMMARY_V11 = ROOT / "docs/CRV11_MODEL_SUMMARY.json"
MODEL_SUMMARY_V12 = ROOT / "docs/CRV12_MODEL_SUMMARY.json"
MODEL_SUMMARY = MODEL_SUMMARY_V12 if MODEL_SUMMARY_V12.is_file() else (MODEL_SUMMARY_V11 if MODEL_SUMMARY_V11.is_file() else MODEL_SUMMARY_V1)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_model(dataset_path: Path, expected_sha: str | None, te: float, ne: float | None, mode: str, total: float, manifest_path: Path | None = None) -> dict[str, Any]:
    if not dataset_path.is_file():
        raise FileNotFoundError(f"CR v1 dataset not found: {dataset_path}")
    sha = _sha(dataset_path)
    if expected_sha and sha != expected_sha:
        raise ValueError(f"CR v1 dataset hash mismatch: {sha} != {expected_sha}")
    ds = AtomicKineticDataset.model_validate_json(dataset_path.read_text(encoding="utf-8"))
    if mode == "fixed_ne":
        if ne is None:
            raise ValueError("--ne is required for fixed_ne mode")
        solved = _solve_fixed(ds, te, float(ne), total)
        ne_used = float(ne)
        charge_err = None
    else:
        solved = _solve_quasineutral(ds, te, total)
        ne_used = float(solved["ne_m3"])
        charge_err = float(solved.get("charge_neutrality_relative_error", 0.0))
    met = _metrics(ds, solved, te, ne_used, total)
    met["mode"] = mode
    met["ne_m3"] = ne_used
    met["charge_neutrality_relative_error"] = charge_err
    met["populations_m3"] = {lv.level_id: float(solved["population_m3"][i]) for i, lv in enumerate(ds.snapshot.levels)}
    met["dataset_path"] = dataset_path.relative_to(ROOT).as_posix() if dataset_path.is_relative_to(ROOT) else str(dataset_path)
    met["dataset_sha256"] = sha
    met["production_admission"] = False
    met["research_only"] = True
    manifest = None
    manifest_file = manifest_path if manifest_path is not None else MODEL_SUMMARY
    if manifest_file.is_file():
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    if manifest is not None:
        cond_label = f"fixed_Te{te:g}_ne{float(ne_used):.0e}" if mode == "fixed_ne" else f"quasineutral_Te{te:g}"
        domain = manifest.get("applicability_domain", {})
        rows = {r["condition"]: r for r in manifest.get("domain_rows", [])}
        if cond_label in domain.get("converged_conditions", []):
            status = "PRIMARY_APPLICABILITY_DOMAIN_CONVERGED"
            in_primary = True
            scanned = True
            error_bounds = None
        elif cond_label in domain.get("restricted_or_failed_conditions", []):
            status = "SCANNED_RESTRICTED_WITH_EXPLICIT_ERROR_BOUNDS"
            in_primary = False
            scanned = True
            row = rows.get(cond_label, {})
            error_bounds = {k: row.get(k) for k in ("charge_fraction_max_change_pp_M0_M1", "charge_fraction_max_change_pp_M1_M2", "visible_NIR_relative_change_M0_M1", "visible_NIR_relative_change_M1_M2", "main_line_max_relative_change_M0_M1", "main_line_max_relative_change_M1_M2", "key_ratio_max_relative_change_M0_M1", "key_ratio_max_relative_change_M1_M2", "tagged_cascade_rate_relative_change_M0_M1", "tagged_cascade_rate_relative_change_M1_M2", "net_high_rate_relative_change_M0_M1", "net_high_rate_relative_change_M1_M2", "failed_criteria")}
        else:
            status = "OUT_OF_SCANNED_DOMAIN_NOT_CONVERGED"
            in_primary = False
            scanned = False
            error_bounds = None
        met["applicability_status"] = status
        met["in_primary_applicability_domain"] = in_primary
        met["scanned_condition"] = scanned
        met["condition_label"] = cond_label
        met["error_bounds"] = error_bounds
        met["applicability_warning"] = None if in_primary else ("condition is outside the scanned domain; do not treat as converged" if not scanned else "condition is scanned but failed full convergence budget; use only with explicit error bounds")
    else:
        met["applicability_status"] = "MANIFEST_MISSING_UNKNOWN_APPLICABILITY"
        met["in_primary_applicability_domain"] = False
        met["scanned_condition"] = False
        met["condition_label"] = None
        met["error_bounds"] = None
        met["applicability_warning"] = "CRV1_MODEL_SUMMARY missing; applicability domain unknown"
    return met


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", default=None, help="CR v1 dataset JSON path (default from CRV1_MODEL_SUMMARY)")
    parser.add_argument("--variant", default="recommended", help="variant name from CRV1_MODEL_SUMMARY (default recommended)")
    parser.add_argument("--te", type=float, default=2.0)
    parser.add_argument("--ne", type=float, default=1e17)
    parser.add_argument("--mode", choices=("fixed_ne", "quasineutral"), default="fixed_ne")
    parser.add_argument("--total", type=float, default=1e18)
    parser.add_argument("--out", default=None, help="optional output JSON path")
    parser.add_argument("--manifest", default=None, help="model summary manifest path (default CRV11 if present else CRV1)")
    args = parser.parse_args()
    expected_sha = None
    dataset_path = Path(args.dataset) if args.dataset else None
    manifest_path = Path(args.manifest) if args.manifest else MODEL_SUMMARY
    if dataset_path is None:
        if not manifest_path.is_file():
            raise FileNotFoundError(f"{manifest_path} missing; run scripts.run_crv11_release first or pass --dataset")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        variants = manifest["variants"]
        if args.variant not in variants:
            raise ValueError(f"unknown variant {args.variant}; available: {sorted(variants)}")
        dataset_path = ROOT / variants[args.variant]["dataset_path"]
        expected_sha = variants[args.variant]["dataset_sha256"]
    result = run_model(dataset_path, expected_sha, args.te, args.ne if args.mode == "fixed_ne" else None, args.mode, args.total, manifest_path=manifest_path)
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        write_json(out_path, result)
    print(json.dumps({
        "dataset_path": result["dataset_path"], "dataset_sha256": result["dataset_sha256"],
        "te_eV": result["te_eV"], "ne_m3": result["ne_m3"], "mode": result["mode"], "fractions": result["fractions"],
        "visible_NIR_300_900_line_sum_W_m2_sr": result["visible_NIR_300_900_line_sum_W_m2_sr"],
        "tagged_RR_cascade_survival": result["tagged_RR_cascade_survival"],
        "gross_and_net_diagnostics": result["gross_and_net_diagnostics"],
        "applicability_status": result["applicability_status"],
        "in_primary_applicability_domain": result["in_primary_applicability_domain"],
        "scanned_condition": result["scanned_condition"],
        "error_bounds": result["error_bounds"],
        "out": str(args.out) if args.out else None,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
