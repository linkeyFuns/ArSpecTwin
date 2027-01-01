"""Compare hash-bound truncation replays for the Top-25 parent and R4.7 variants."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.simulate.cr_model_registry import get_model_entry, load_registry
from scripts.r46_convergence_reassessment import write_exclusive_payload
from scripts.r47_truncation_replay import build_conditions
from scripts.r48_ablation import TOP25_ID, build_variant

VARIANTS = (
    ("r48_ce_only_candidate", True, False, False),
    ("r48_rr_only_candidate", False, True, False),
    ("r491_ce_rr_candidate", True, True, False),
    ("r48_cross_only_candidate", False, False, True),
)
SEGMENTS = ("C10_to_E15", "E15_to_E20")


def read_bound_replay(path: Path, dataset_sha256: str, snapshot_id: str) -> tuple[dict, str]:
    raw = path.read_bytes()
    replay = json.loads(raw)
    if replay.get("candidate_dataset_sha256") != dataset_sha256:
        raise ValueError(f"replay dataset hash mismatch: {path}")
    if replay.get("candidate_snapshot_id") != snapshot_id:
        raise ValueError(f"replay snapshot identity mismatch: {path}")
    rows = json.dumps(replay["rows"], sort_keys=True).encode("utf-8")
    if hashlib.sha256(rows).hexdigest() != replay.get("result_digest_sha256"):
        raise ValueError(f"replay result digest mismatch: {path}")
    return replay, hashlib.sha256(raw).hexdigest()


def verified_passes(data: dict, replay_name: str) -> dict[str, int]:
    conditions = build_conditions()
    rows = data["rows"]
    roster = [(row["te_eV"], row["input_ne_m3"], row["temperature_policy"]) for row in rows]
    if roster != conditions:
        raise ValueError(f"replay condition grid mismatch: {replay_name}")
    passes = {policy: 0 for _, _, policy in conditions}
    for row in rows:
        segment_passes = []
        for name in SEGMENTS:
            segment = row[name]
            criteria = segment["criteria"]
            if len(criteria) != 6 or any(type(value) is not bool for value in criteria.values()):
                raise ValueError(f"invalid replay segment criteria: {replay_name}, {name}")
            passed = all(criteria.values())
            if passed is not segment["all_criteria_met"]:
                raise ValueError(
                    f"replay segment pass conflicts with criteria: {replay_name}, {name}"
                )
            segment_passes.append(passed)
        passed = all(segment_passes)
        if passed is not row["passed"]:
            raise ValueError(f"replay row pass flags disagree: {replay_name}")
        passes[row["temperature_policy"]] += int(passed)
    if passes != data["passes_by_policy"]:
        raise ValueError(f"replay policy pass counts disagree: {replay_name}")
    return passes


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top25-dataset", type=Path, required=True)
    parser.add_argument("--combined-dataset", type=Path, required=True)
    parser.add_argument("--variant-root", type=Path, default=Path("outputs/r4-9-1/variants"))
    parser.add_argument("--replay-root", type=Path, default=Path("outputs/r4-9-1/truncation"))
    parser.add_argument(
        "--combined-replay", type=Path,
        default=Path("outputs/r4-7/truncation-replay-candidate.json"),
    )
    parser.add_argument(
        "--out", type=Path, default=Path("outputs/r4-9-1/truncation-ablation.json"),
    )
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(f"use a new ablation output path: {args.out}")
    parent_bytes = args.top25_dataset.read_bytes()
    parent_sha = hashlib.sha256(parent_bytes).hexdigest()
    if parent_sha != get_model_entry(load_registry(), TOP25_ID)["dataset_sha256"]:
        raise ValueError("Top-25 parent dataset differs from the registry")
    parent = AtomicKineticDataset.model_validate_json(parent_bytes)
    combined_bytes = args.combined_dataset.read_bytes()
    combined_sha = hashlib.sha256(combined_bytes).hexdigest()
    combined = AtomicKineticDataset.model_validate_json(combined_bytes)
    replays: dict[str, Any] = {}
    replay_rows = {}
    replay_rows["r48_combined_candidate"], combined_replay_sha = read_bound_replay(
        args.combined_replay, combined_sha, combined.snapshot.snapshot_id,
    )
    replays["r48_combined_candidate"] = {
        "dataset_path": args.combined_dataset.as_posix(),
        "dataset_sha256": combined_sha,
        "replay_path": args.combined_replay.as_posix(),
        "replay_sha256": combined_replay_sha,
    }
    for variant_id, include_ce, include_rr, include_cross in VARIANTS:
        variant, manifest = build_variant(
            parent, combined, variant_id, include_ce, include_rr, include_cross,
        )
        folder = args.variant_root / variant_id
        folder.mkdir(parents=True, exist_ok=True)
        dataset_path = folder / "dataset.json"
        write_exclusive_payload(dataset_path, variant.model_dump_json() + "\n")
        manifest["dataset_sha256"] = sha256_file(dataset_path)
        write_exclusive_payload(
            folder / "manifest.json", json.dumps(manifest, indent=2) + "\n",
        )
        out_path = args.replay_root / f"{variant_id}.json"
        if not out_path.is_file():
            print(f"run truncation replay {variant_id}", flush=True)
            subprocess.run(
                [
                    sys.executable, "-m", "scripts.r47_truncation_replay",
                    "--candidate-dataset", str(dataset_path),
                    "--out", str(out_path),
                ],
                check=True,
            )
        replay_rows[variant_id], replay_sha = read_bound_replay(
            out_path, manifest["dataset_sha256"], variant.snapshot.snapshot_id,
        )
        replays[variant_id] = {
            "dataset_path": dataset_path.as_posix(),
            "dataset_sha256": manifest["dataset_sha256"],
            "replay_path": out_path.as_posix(),
            "replay_sha256": replay_sha,
        }
    parent_replay = args.replay_root / "top25_parent.json"
    if not parent_replay.is_file():
        subprocess.run(
            [sys.executable, "-m", "scripts.r47_truncation_replay", "--candidate-dataset",
             str(args.top25_dataset), "--out", str(parent_replay)], check=True,
        )
    replay_rows["top25_parent"], parent_replay_sha = read_bound_replay(
        parent_replay, parent_sha, parent.snapshot.snapshot_id,
    )
    replays["top25_parent"] = {
        "dataset_path": args.top25_dataset.as_posix(), "dataset_sha256": parent_sha,
        "replay_path": parent_replay.as_posix(), "replay_sha256": parent_replay_sha,
    }
    summaries = {}
    for name, data in replay_rows.items():
        summaries[name] = {
            "passes_by_policy": verified_passes(data, name),
            "slice_level_counts": data.get("slice_level_counts"),
            "slice_process_counts": data.get("slice_process_counts"),
            "segment_max_visible_nir": {
                segment: max(
                    float(row[segment]["visible_NIR_abs_relative_change"])
                    for row in data["rows"]
                )
                for segment in SEGMENTS
            },
            "segment_max_charge_fraction_pp": {
                segment: max(
                    float(row[segment]["charge_fraction_max_abs_change_pp"])
                    for row in data["rows"]
                )
                for segment in SEGMENTS
            },
            "segment_max_main_nonweak_line": {
                segment: max(
                    float(row[segment]["main_nonweak_line_max_abs_relative_change"])
                    for row in data["rows"]
                )
                for segment in SEGMENTS
            },
        }
    payload = {
        "schema_version": "r4.9-truncation-ablation/2",
        "scope": (
            "Per-variant truncation replay with unchanged criteria; isolates causal "
            "role of CE vs RR in high-state truncation sensitivity; research only."
        ),
        "research_only": True,
        "production_admission": False,
        "variants": replays,
        "summaries": summaries,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, allow_nan=False)
    print(json.dumps({"summaries": summaries}, indent=2))


if __name__ == "__main__":
    main()
