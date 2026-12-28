"""Write a small, hash-indexed inventory of local research results."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = args.evidence.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("evidence root must be a directory")
    if args.output.resolve().is_relative_to(root):
        raise ValueError("summary output must be outside the evidence root")
    entries = []
    for path in sorted(root.rglob("*.json")):
        if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root):
            raise ValueError(f"unsafe evidence path: {path}")
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        data = json.loads(path.read_bytes())
        if not isinstance(data, dict):
            raise ValueError(f"research JSON must be an object: {path}")
        result = data.get("result", data)
        if not isinstance(result, dict):
            raise ValueError(f"research result must be an object: {path}")
        entry = {
            "path": path.relative_to(root).as_posix(),
            "bytes": path.stat().st_size,
            "sha256": digest,
        }
        for key in (
            "model_id",
            "dataset_sha256",
            "condition_identity",
            "observation_identity",
            "temperature_evaluation",
            "input",
            "applicability_status",
            "unvalidated_offgrid",
            "failed_criteria",
            "warnings",
            "solver_acceptance",
            "fractions",
            "key_lines",
            "visible_line_radiance_W_m2_sr",
            "visible_W_m2_sr",
            "line_count",
        ):
            if key in result:
                entry[key] = result[key]
        for key in (
            "method", "prototype_identity", "scientific_status", "source_data_identity",
            "raw_source_sha256", "source_sha256",
        ):
            if key in data:
                entry[key] = data[key]
        if "models" in data and isinstance(data["models"], dict):
            entry["models"] = {
                model: {
                    "dataset_sha256": row.get("dataset_sha256"),
                    "paired_channels": row.get("paired_channels", row.get("pairs")),
                    "methods": {
                        method: {
                            "cross_validation": details.get("cross_validation"),
                            "exploratory_spectra": details.get("exploratory_spectra"),
                            "mixed_knot_cross_validation": details.get("unweighted"),
                        }
                        for method, details in row.get(
                            "methods", row.get("candidate_methods", {}),
                        ).items()
                    },
                }
                for model, row in data["models"].items()
                if isinstance(row, dict)
            }
        entries.append(entry)
    if not entries:
        raise ValueError("no JSON evidence found")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    output_parent = args.output.resolve().parent
    try:
        root_location = os.path.relpath(root, output_parent)
    except ValueError:
        root_location = str(root)
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(
            {
                "schema": "r2.2-local-evidence-index/1",
                "evidence_root_from_index": root_location,
                "files": entries,
            },
            stream,
            indent=2,
            allow_nan=False,
        )
        stream.write("\n")


if __name__ == "__main__":
    main()
