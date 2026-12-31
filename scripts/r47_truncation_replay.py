"""R4.7 WP4: same-source high-state truncation replay for the R4.7 candidate.

Constructs C10 / E15 / E20 slices from the completed independent candidate
dataset with the same cut rules used for McElroy45, solves the 12 node and 12
off-grid conditions per slice, and reports pass counts under the existing
unchanged criteria.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.atomic.mcelroy_product import slice_dataset
from arspectwin.kinetics.atomic_dataset_solver import require_solution_acceptance
from arspectwin.simulate.cr_metrics import DEFAULT_LOS_M, solve_and_measure
from arspectwin.simulate.cr_model_registry import (
    get_model_entry,
    load_registry,
    state_roles_for_derived_dataset,
)
from scripts.r45_truncation_replay import OFFGRID
from scripts.run_r2_mcelroy_truncation import _conditions, _segment_row

TOTAL_AR_M3 = 1.0e18


def build_conditions() -> list[tuple[float, float | None, str]]:
    conditions = [
        (
            float(row["te_eV"]),
            None if row["ne_m3"] is None else float(row["ne_m3"]),
            "frozen_default",
        )
        for row in _conditions()
    ]
    conditions.extend(
        (te, ne, policy)
        for te, ne in OFFGRID
        for policy in ("continuous_upsilon_logte_v1", "continuous_upsilon_te_v1")
    )
    return conditions


def normalize_configuration(configuration: str) -> str:
    return str(configuration).replace(".", "").replace(" ", "")


def cut_level_ids(dataset: AtomicKineticDataset) -> dict[str, set[str]]:
    c10_ids = {
        level.level_id for level in dataset.snapshot.levels
        if not level.level_id.startswith("ArI:CRV13_")
    }
    e15_ids = {
        level.level_id for level in dataset.snapshot.levels
        if not level.level_id.startswith("ArI:CRV13_")
        or any(
            normalize_configuration(level.configuration) == f"3p5{n}{ang}1"
            for n in range(11, 16) for ang in ("s", "p", "d")
        )
    }
    return {"C10": c10_ids, "E15": e15_ids}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate-dataset", type=Path, required=True)
    parser.add_argument(
        "--frozen-truncation", type=Path, default=Path("outputs/r4-5/truncation-replay-bound.json"),
    )
    parser.add_argument(
        "--out", type=Path, default=Path("outputs/r4-7/truncation-replay-candidate.json"),
    )
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(f"use a new replay output path: {args.out}")
    dataset_bytes = args.candidate_dataset.read_bytes()
    dataset_sha256 = hashlib.sha256(dataset_bytes).hexdigest()
    full = AtomicKineticDataset.model_validate_json(dataset_bytes)
    base_entry = get_model_entry(load_registry(), "crv12_306state")
    conditions = build_conditions()
    level_ids = cut_level_ids(full)
    slice_level_counts: dict[str, int] = {}
    slice_process_counts: dict[str, int] = {}
    results: dict[str, list[dict[str, Any]]] = {}
    for cut in ("C10", "E15", "E20"):
        if cut == "E20":
            dataset = full
        else:
            dataset = slice_dataset(full, level_ids[cut], f"r47-candidate-{cut.lower()}-sliced")
        slice_level_counts[cut] = len(dataset.snapshot.levels)
        slice_process_counts[cut] = len(dataset.processes)
        roles = state_roles_for_derived_dataset(base_entry, dataset)
        results[cut] = []
        for index, (te, ne, policy) in enumerate(conditions):
            mode = "quasineutral" if ne is None else "fixed_ne"
            row = solve_and_measure(
                dataset, roles=roles, mode=mode, te_eV=te, ne_m3=ne,
                total_ar_m3=TOTAL_AR_M3, los_m=DEFAULT_LOS_M, temperature_policy=policy,
            )
            require_solution_acceptance(row["solution_acceptance"], mode=mode)
            results[cut].append(row)
            print(f"{cut} condition {index + 1}/{len(conditions)} accepted", flush=True)
        if cut != "E20":
            del dataset
    rows = []
    passes: dict[str, int] = {}
    for index, (te, ne, policy) in enumerate(conditions):
        segment_a = _segment_row(results["C10"][index], results["E15"][index])
        segment_b = _segment_row(results["E15"][index], results["E20"][index])
        passed = bool(segment_a["all_criteria_met"] and segment_b["all_criteria_met"])
        passes[policy] = passes.get(policy, 0) + int(passed)
        rows.append({
            "te_eV": te, "input_ne_m3": ne, "temperature_policy": policy,
            "passed": passed, "C10_to_E15": segment_a, "E15_to_E20": segment_b,
        })
    frozen_reference = None
    if args.frozen_truncation.is_file():
        frozen = json.loads(args.frozen_truncation.read_text(encoding="utf-8"))
        frozen_reference = {
            "path": args.frozen_truncation.as_posix(),
            "sha256": sha256_file(args.frozen_truncation),
            "passes_by_policy": frozen.get("passes_by_policy"),
            "data_sha256": frozen.get("data_sha256"),
        }
    result = {
        "schema_version": "r4.7-truncation-replay-candidate/1",
        "scope": (
            "Same-source C10/E15/E20 truncation replay on the R4.7 research "
            "candidate; criteria unchanged; research only."
        ),
        "candidate_dataset": args.candidate_dataset.as_posix(),
        "candidate_dataset_sha256": dataset_sha256,
        "candidate_snapshot_id": full.snapshot.snapshot_id,
        "slice_level_counts": slice_level_counts,
        "slice_process_counts": slice_process_counts,
        "passes_by_policy": passes,
        "frozen_reference": frozen_reference,
        "rows": rows,
        "research_only": True,
        "production_admission": False,
        "result_digest_sha256": hashlib.sha256(
            json.dumps(rows, sort_keys=True).encode("utf-8")
        ).hexdigest(),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, allow_nan=False, default=lambda x: x.tolist())
    print(json.dumps({"passes_by_policy": passes, "rows": len(rows)}, indent=2))


if __name__ == "__main__":
    main()
