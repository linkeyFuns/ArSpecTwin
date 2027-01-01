"""R4.8 WP2: single-factor ablation of R4.7 candidate dynamics.

Builds CE-only, RR-only, cross-charge-only and combined research candidates from
the frozen Top-25 internal extension parent and the R4.7 candidate. Solves all
models at the same six conditions and compares fractions, key lines and bands.
Research-only; frozen models and admission gates are not modified.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.simulate.cr_research import MCELROY45_MODEL_ID, load_cr_research_model
from scripts.r46_convergence_reassessment import CONDITIONS, evaluate_dataset
from scripts.r47_candidate_and_convergence import (
    CE_SOURCE_ID,
    CROSS_CHARGE_SOURCE_ID,
    RR_SOURCE_ID,
    compare_rows,
)

TOP25_ID = "crv13_mcelroy45_r44_top25_internal_extension_control"
VARIANTS = (
    ("r48_ce_only_candidate", True, False, False),
    ("r48_rr_only_candidate", False, True, False),
    ("r48_cross_only_candidate", False, False, True),
    ("r48_combined_candidate", True, True, True),
)


def build_variant(
    parent: AtomicKineticDataset,
    combined: AtomicKineticDataset,
    variant_id: str,
    include_ce: bool,
    include_rr: bool,
    include_cross: bool,
) -> tuple[AtomicKineticDataset, dict[str, Any]]:
    parent_by_id = {process.process_id: process for process in parent.processes}
    included_sources = {
        CE_SOURCE_ID if include_ce else None,
        RR_SOURCE_ID if include_rr else None,
        CROSS_CHARGE_SOURCE_ID if include_cross else None,
    }
    included_sources.discard(None)
    parent_sources = list(parent.snapshot.sources)
    combined_sources = {
        source.source_id: source for source in combined.snapshot.sources
    }
    for source_item in parent_sources:
        if source_item.source_id in included_sources:
            raise ValueError(f"variant source id collision: {source_item.source_id}")
    if not included_sources <= set(combined_sources):
        raise ValueError("combined candidate is missing required source records")
    processes = []
    changed_from_parent = 0
    added = 0
    for process in combined.processes:
        if process.source_id == CROSS_CHARGE_SOURCE_ID:
            if include_cross:
                processes.append(process)
                added += 1
            continue
        if (
            process.source_id in (CE_SOURCE_ID, RR_SOURCE_ID)
            and process.source_id not in included_sources
        ):
            if process.process_id not in parent_by_id:
                raise ValueError(f"variant fallback parent process missing: {process.process_id}")
            original = parent_by_id[process.process_id]
            processes.append(original)
            continue
        if process.source_id in included_sources:
            if process.process_id not in parent_by_id:
                raise ValueError(f"unexpected new non-cross process: {process.process_id}")
            if process != parent_by_id[process.process_id]:
                changed_from_parent += 1
        processes.append(process)
    if len(processes) != len(parent.processes) + added:
        raise ValueError("variant process count mismatch")
    if added != (30 if include_cross else 0):
        raise ValueError(f"unexpected added cross-charge count {added}")
    expected_changed = (172 if include_ce else 0) + (3 if include_rr else 0)
    if changed_from_parent != expected_changed:
        raise ValueError(
            f"unexpected changed process count {changed_from_parent}, expected {expected_changed}"
        )
    sources = tuple(parent_sources) + tuple(
        combined_sources[source_id] for source_id in (
            CE_SOURCE_ID, RR_SOURCE_ID, CROSS_CHARGE_SOURCE_ID
        ) if source_id in included_sources
    )
    variant = combined.model_copy(update={
        "snapshot": combined.snapshot.model_copy(update={
            "snapshot_id": variant_id,
            "sources": sources,
        }),
        "processes": tuple(processes),
    })
    manifest = {
        "model_id": variant_id,
        "parent_model_id": TOP25_ID,
        "include_ce": include_ce,
        "include_rr": include_rr,
        "include_cross_charge": include_cross,
        "process_count": len(variant.processes),
        "changed_process_count": changed_from_parent,
        "added_process_count": added,
        "source_ids": sorted(included_sources),
        "research_only": True,
        "production_admission": False,
    }
    return variant, manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-root", type=Path, required=True)
    parser.add_argument("--top25-dataset", type=Path, required=True)
    parser.add_argument("--combined-dataset", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("outputs/r4-8/ablation-candidates.json"))
    args = parser.parse_args()

    base = load_cr_research_model(MCELROY45_MODEL_ID, asset_root=args.asset_root)
    parent = AtomicKineticDataset.model_validate_json(
        args.top25_dataset.read_text(encoding="utf-8")
    )
    combined = AtomicKineticDataset.model_validate_json(
        args.combined_dataset.read_text(encoding="utf-8")
    )
    variants: dict[str, AtomicKineticDataset] = {}
    variant_manifests: dict[str, dict[str, Any]] = {}
    for variant_id, include_ce, include_rr, include_cross in VARIANTS:
        variant, manifest = build_variant(
            parent, combined, variant_id, include_ce, include_rr, include_cross,
        )
        variants[variant_id] = variant
        encoded = (variant.model_dump_json() + "\n").encode("utf-8")
        manifest["dataset_sha256"] = hashlib.sha256(encoded).hexdigest()
        variant_manifests[variant_id] = manifest
    models: dict[str, AtomicKineticDataset] = {
        "frozen_mcelroy45": base.dataset,
        TOP25_ID: parent,
        **variants,
    }
    rows: dict[str, list[dict[str, Any]]] = {name: [] for name in models}
    for condition in CONDITIONS:
        for name, dataset in models.items():
            print(f"solve {name} {condition['label']}", flush=True)
            rows[name].append(evaluate_dataset(dataset, condition))
    frozen_rows = rows["frozen_mcelroy45"]
    combined_rows = rows["r48_combined_candidate"]
    comparisons = {}
    for name in (TOP25_ID, *variants):
        entry = {
            "vs_frozen_mcelroy45": compare_rows(rows[name], frozen_rows),
            "vs_r47_combined": compare_rows(rows[name], combined_rows),
        }
        if name != TOP25_ID:
            entry["vs_parent_top25"] = compare_rows(rows[name], rows[TOP25_ID])
        comparisons[name] = entry
    for rows_by_model in rows.values():
        for row in rows_by_model:
            row.pop("_band_values", None)
    result = {
        "schema_version": "r4.8-ablation-candidates/1",
        "scope": (
            "Single-factor ablation of R4.7 research candidate; frozen model, "
            "default model and admission gates unchanged."
        ),
        "models": list(models),
        "conditions": list(CONDITIONS),
        "variant_manifests": variant_manifests,
        "input_sha256": {
            "top25_dataset": sha256_file(args.top25_dataset),
            "combined_dataset": sha256_file(args.combined_dataset),
        },
        "rows": rows,
        "comparisons": comparisons,
        "all_solution_acceptance_ok": all(
            bool(row["solution_acceptance"].get("full_matrix_residual_ok"))
            and bool(row["solution_acceptance"].get("nonnegative_ok"))
            and bool(row["solution_acceptance"].get("particle_number_conservation_ok"))
            for rows_by_model in rows.values() for row in rows_by_model
        ),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, allow_nan=False)
    print(json.dumps({
        "variants": variant_manifests,
        "acceptance_ok": result["all_solution_acceptance_ok"],
    }, indent=2))


if __name__ == "__main__":
    main()
