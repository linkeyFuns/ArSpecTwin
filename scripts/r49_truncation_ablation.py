"""R4.9: causal truncation ablation for CE-only, RR-only and combined variants.

Builds the CE-only and RR-only variant datasets from the Top-25 parent and R4.7
combined candidate, then invokes the existing unchanged 72-run truncation replay
for each variant. The combined replay is the retained R4.7 candidate replay
(same process values; snapshot id differs only in variant labeling).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from scripts.r48_ablation import build_variant

VARIANTS = (
    ("r48_ce_only_candidate", True, False, False),
    ("r48_rr_only_candidate", False, True, False),
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top25-dataset", type=Path, required=True)
    parser.add_argument("--combined-dataset", type=Path, required=True)
    parser.add_argument("--variant-root", type=Path, default=Path("outputs/r4-9/variants"))
    parser.add_argument("--replay-root", type=Path, default=Path("outputs/r4-9/truncation"))
    parser.add_argument(
        "--combined-replay", type=Path,
        default=Path("outputs/r4-7/truncation-replay-candidate.json"),
    )
    parser.add_argument(
        "--out", type=Path, default=Path("outputs/r4-9/truncation-ablation.json"),
    )
    args = parser.parse_args()
    parent = AtomicKineticDataset.model_validate_json(
        args.top25_dataset.read_text(encoding="utf-8")
    )
    combined = AtomicKineticDataset.model_validate_json(
        args.combined_dataset.read_text(encoding="utf-8")
    )
    replays: dict[str, Any] = {}
    for variant_id, include_ce, include_rr, include_cross in VARIANTS:
        variant, manifest = build_variant(
            parent, combined, variant_id, include_ce, include_rr, include_cross,
        )
        folder = args.variant_root / variant_id
        folder.mkdir(parents=True, exist_ok=True)
        dataset_path = folder / "dataset.json"
        dataset_path.write_text(variant.model_dump_json() + "\n", encoding="utf-8",
                                newline="\n")
        manifest["dataset_sha256"] = sha256_file(dataset_path)
        (folder / "manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n",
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
        replays[variant_id] = {
            "dataset_path": dataset_path.as_posix(),
            "dataset_sha256": manifest["dataset_sha256"],
            "replay_path": out_path.as_posix(),
            "replay_sha256": sha256_file(out_path),
        }
    if args.combined_replay.is_file():
        replays["r48_combined_candidate"] = {
            "dataset_path": args.combined_dataset.as_posix(),
            "dataset_sha256": sha256_file(args.combined_dataset),
            "replay_path": args.combined_replay.as_posix(),
            "replay_sha256": sha256_file(args.combined_replay),
            "note": "Retained R4.7 candidate replay; process values identical to combined variant.",
        }
    summaries = {}
    for name, replay in replays.items():
        data = json.loads(Path(replay["replay_path"]).read_text(encoding="utf-8"))
        summaries[name] = {
            "passes_by_policy": data.get("passes_by_policy"),
            "slice_level_counts": data.get("slice_level_counts"),
            "slice_process_counts": data.get("slice_process_counts"),
            "segment_max_visible_nir": {
                segment: max(
                    float(row[segment]["visible_NIR_abs_relative_change"])
                    for row in data["rows"]
                )
                for segment in ("C10_to_E15", "E15_to_E20")
            },
            "segment_max_charge_fraction_pp": {
                segment: max(
                    float(row[segment]["charge_fraction_max_abs_change_pp"])
                    for row in data["rows"]
                )
                for segment in ("C10_to_E15", "E15_to_E20")
            },
            "segment_max_main_nonweak_line": {
                segment: max(
                    float(row[segment]["main_nonweak_line_max_abs_relative_change"])
                    for row in data["rows"]
                )
                for segment in ("C10_to_E15", "E15_to_E20")
            },
        }
    payload = {
        "schema_version": "r4.9-truncation-ablation/1",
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
