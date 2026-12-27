# ruff: noqa: E501
"""Authoritative CR research CLI: registry-bound fixed model, unified core solver/metrics and structured domain matching."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from arspectwin.simulate.cr_metrics import DEFAULT_LOS_M, solve_and_measure
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_model_entry,
    load_registry,
    match_condition,
    model_state_roles,
    resolve_model_asset,
    verify_model_dataset,
)

DEFAULT_MODEL_ID = "crv12_306state"


def _display_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return str(path)


def run_condition(
    model_id: str = DEFAULT_MODEL_ID,
    *,
    mode: str = "fixed_ne",
    te_eV: float = 2.0,
    ne_m3: float | None = 1e17,
    total_ar_m3: float = 1e18,
    registry_path: Path | None = None,
    asset_root: Path | str | None = None,
    los_m: float = DEFAULT_LOS_M,
) -> dict[str, Any]:
    registry = load_registry(registry_path)
    entry = get_model_entry(registry, model_id)
    resolved = resolve_model_asset(entry, asset_root=asset_root)
    dataset = verify_model_dataset(entry, asset_root=asset_root)
    roles = model_state_roles(entry, dataset)
    metrics = solve_and_measure(
        dataset,
        roles=roles,
        mode=mode,
        te_eV=te_eV,
        ne_m3=ne_m3 if mode == "fixed_ne" else None,
        total_ar_m3=total_ar_m3,
        los_m=los_m,
    )
    match = match_condition(
        entry,
        mode=mode,
        te_eV=te_eV,
        ne_m3=ne_m3 if mode == "fixed_ne" else None,
        total_ar_m3=total_ar_m3,
    )
    result = dict(metrics)
    result.update({
        "model_id": entry["model_id"],
        "asset_id": resolved.get("asset_id"),
        "asset_resolution_mode": resolved["resolution_mode"],
        "dataset_path": _display_path(Path(resolved["path"])),
        "dataset_sha256": entry["dataset_sha256"],
        "condition_identity": condition_identity_for_entry(entry, mode=mode, te_eV=te_eV, ne_m3=ne_m3 if mode == "fixed_ne" else None, total_ar_m3=total_ar_m3),
        "condition_match": match["condition_match"],
        "applicability_status": match["applicability_status"],
        "in_primary_applicability_domain": match["in_primary_applicability_domain"],
        "scanned_condition": match["scanned_condition"],
        "error_bounds": match.get("error_bounds"),
        "matched_evidence_row": match.get("matched_row"),
        "research_only": True,
        "production_admission": False,
    })
    return result


def condition_identity_for_entry(
    entry: dict[str, Any],
    *,
    mode: str,
    te_eV: float,
    ne_m3: float | None,
    total_ar_m3: float,
) -> str:
    from arspectwin.simulate.cr_model_registry import condition_identity

    return condition_identity(
        model_id=str(entry["model_id"]),
        dataset_sha256=str(entry["dataset_sha256"]),
        mode=mode,
        te_eV=te_eV,
        ne_m3=ne_m3,
        total_ar_m3=total_ar_m3,
    )


def run_model(
    dataset_path: Path | str,
    dataset_sha256: str,
    te_eV: float,
    ne_m3: float | None,
    mode: str,
    total_ar_m3: float,
    *,
    manifest_path: Path | None = None,
) -> dict[str, Any]:
    """Deprecated compatibility wrapper for frozen historical release scripts."""
    del manifest_path
    registry = load_registry()
    target_sha = str(dataset_sha256)
    matches = [entry for entry in registry.get("models", []) if entry.get("dataset_sha256") == target_sha]
    if len(matches) != 1:
        raise ValueError(f"legacy dataset identity is not uniquely registered: {target_sha}")
    expected_path = resolve_model_asset(matches[0])["path"]
    if Path(dataset_path).resolve() != Path(expected_path).resolve():
        raise ValueError(f"legacy dataset path does not match registry entry for {matches[0]['model_id']}")
    return run_condition(
        str(matches[0]["model_id"]),
        mode=mode,
        te_eV=te_eV,
        ne_m3=ne_m3 if mode == "fixed_ne" else None,
        total_ar_m3=total_ar_m3,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-id", default=DEFAULT_MODEL_ID)
    parser.add_argument("--registry", default=None)
    parser.add_argument("--asset-root", default=None)
    parser.add_argument("--te", type=float, default=2.0)
    parser.add_argument("--ne", type=float, default=1e17)
    parser.add_argument("--mode", choices=("fixed_ne", "quasineutral"), default="fixed_ne")
    parser.add_argument("--total", type=float, default=1e18)
    parser.add_argument("--los-m", type=float, default=DEFAULT_LOS_M)
    parser.add_argument("--out", default=None)
    args = parser.parse_args()
    result = run_condition(
        args.model_id,
        mode=args.mode,
        te_eV=args.te,
        ne_m3=args.ne if args.mode == "fixed_ne" else None,
        total_ar_m3=args.total,
        registry_path=Path(args.registry) if args.registry else None,
        asset_root=Path(args.asset_root) if args.asset_root else None,
        los_m=args.los_m,
    )
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "model_id": result["model_id"], "asset_id": result["asset_id"],
        "asset_resolution_mode": result["asset_resolution_mode"],
        "dataset_path": result["dataset_path"], "dataset_sha256": result["dataset_sha256"],
        "te_eV": result["te_eV"], "ne_m3": result["ne_m3"], "mode": result["mode"], "fractions": result["fractions"],
        "full_matrix_normalized_residual": result.get("full_matrix_normalized_residual"),
        "solution_acceptance": result.get("solution_acceptance"),
        "visible_NIR_300_900_line_sum_W_m2_sr": result["visible_NIR_300_900_line_sum_W_m2_sr"],
        "line_of_sight_m": result.get("line_of_sight_m"),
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
