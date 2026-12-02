"""Export verified multipatch or excited-return detector expectations as CSV."""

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
from workflows.export_m2_10pct_pixels import BASE, validate_pixels

ROOT = Path(__file__).resolve().parents[1]


def require_binding(bindings, path):
    expected = pin(path)
    if not any(
        Path(row["path"]).resolve() == path.resolve() and row["sha256"] == expected["sha256"]
        for row in bindings
    ):
        raise ValueError(f"input does not bind required source: {path}")


def export(source: Path, output: Path):
    manifest, bindings = checked_parent(source, "manifest.json")
    _, base_bindings = checked_parent(BASE, "te2p5.manifest.json")
    snapshot = BASE / "request.snapshot.json"
    require_binding(bindings, snapshot)
    scripts = [
        ROOT / "workflows/build_m2_multipatch.py",
        ROOT / "workflows/build_m2_excited_return.py",
    ]
    if not any(
        any(
            Path(r["path"]).resolve() == p.resolve() and r["sha256"] == pin(p)["sha256"]
            for r in bindings
        )
        for p in scripts
    ):
        raise ValueError("unsupported producer: require a verified wall-spectrum workflow")
    if not all(f"{p}.npz" in manifest["output_hashes"] for p in ("zero_onset", "clipped_table")):
        raise ValueError("both policy arrays must be declared outputs")
    request = PopulationSpectrumRequest.model_validate(read_json(snapshot)["spectrum_request"])
    centers = request.instrument.to_model().pixel_centers_m * 1e9
    data = {}
    for policy in ("zero_onset", "clipped_table"):
        with np.load(source / f"{policy}.npz", allow_pickle=False) as saved:
            _, data[policy] = validate_pixels(centers, saved["expected_linear_counts"])
    sources = merge_sources([*bindings, *base_bindings, pin(Path(__file__))])
    parallel_check(sources)
    root = output.resolve()
    safe_output(root, [source, BASE])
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
        writer.writerows(
            (i, v, data["zero_onset"][i], data["clipped_table"][i]) for i, v in enumerate(centers)
        )
    result = dict(
        sources=sources,
        output=pin(path),
        pixels=len(centers),
        wavelength_medium=request.instrument.wavelength_medium.value,
        unit="expected linear counts per pixel including dark",
        rate_averages=0,
        population_solves=0,
        spectrum_forwards=0,
    )
    (root / "manifest.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"Exported {len(centers)} pixels to {path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    export(args.source, args.output)
