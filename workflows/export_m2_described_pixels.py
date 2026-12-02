"""Export pixel axes and expectations from self-describing wall-return results."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from arspectwin.learn.m1_frozen_predictor import merge_sources, pin, read_json
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import PopulationSpectrumRequest
from workflows.build_m2_te2p5_holdout import checked_parent
from workflows.export_m2_10pct_pixels import validate_pixels

ROOT = Path(__file__).resolve().parents[1]
PRODUCER = ROOT / "workflows/build_m2_return_self_describing.py"


def validate_metadata(manifest, bindings):
    producer = pin(PRODUCER)
    if manifest.get("direct_producer") != producer:
        raise ValueError("unsupported direct producer")
    snapshot = manifest.get("instrument_request_snapshot")
    if not isinstance(snapshot, dict) or snapshot not in bindings:
        raise ValueError("instrument request snapshot must be bound source")
    if manifest.get("pixel_coordinate") != "pixel_center_wavelength_nm":
        raise ValueError("unsupported pixel coordinate")
    if manifest.get("wavelength_medium") not in ("air", "vacuum"):
        raise ValueError("unsupported wavelength medium")
    return Path(snapshot["path"])


def validate_axes(axes, counts, expected):
    if len(axes) != 2 or len(counts) != 2:
        raise ValueError("two policies required")
    for axis, values in zip(axes, counts, strict=True):
        validate_pixels(axis, values)
        if not np.array_equal(axis, expected):
            raise ValueError("saved pixel coordinates differ from instrument request")


def export(source: Path, destination: Path):
    manifest, bindings = checked_parent(source, "manifest.json")
    snapshot = validate_metadata(manifest, bindings)
    request = PopulationSpectrumRequest.model_validate(read_json(snapshot)["spectrum_request"])
    if manifest["wavelength_medium"] != request.instrument.wavelength_medium.value:
        raise ValueError("wavelength medium mismatch")
    policies = ("zero_onset", "clipped_table")
    if not all(f"{policy}.npz" in manifest["output_hashes"] for policy in policies):
        raise ValueError("both policy files must be declared outputs")
    axes, counts = [], []
    for policy in policies:
        with np.load(source / f"{policy}.npz", allow_pickle=False) as d:
            axes.append(d["pixel_center_wavelength_nm"].copy())
            counts.append(d["expected_linear_counts"].copy())
    validate_axes(axes, counts, request.instrument.to_model().pixel_centers_m * 1e9)
    sources = merge_sources([*bindings, pin(Path(__file__))])
    parallel_check(sources)
    root = destination.resolve()
    safe_output(root, [source, snapshot])
    root.mkdir(parents=True, exist_ok=False)
    path = root / "expected_pixels.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "pixel_index_zero_based",
                "wavelength_center_nm",
                "zero_onset_expected_linear_counts",
                "clipped_table_expected_linear_counts",
            ]
        )
        writer.writerows((i, value, counts[0][i], counts[1][i]) for i, value in enumerate(axes[0]))
    result = dict(
        sources=sources,
        output=pin(path),
        source_manifest=pin(source / "manifest.json"),
        pixels=len(axes[0]),
        wavelength_medium=manifest["wavelength_medium"],
        unit="expected linear counts per pixel including dark",
        rate_averages=0,
        population_solves=0,
        spectrum_forwards=0,
    )
    (root / "manifest.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"Exported {len(axes[0])} saved pixel coordinates to {path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    export(args.source, args.output)
