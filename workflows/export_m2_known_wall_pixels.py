"""Export identified historical wall-spectrum cases using their known instrument."""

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

KNOWN_MANIFESTS = {
    "sha256:9d89ccfc7b7d4cbc0a44fe2a1f7a8101cbdea736a59842023413b75f794ecaab": (
        "multipatch ground return"
    ),
    "sha256:b738d73386396d82f57f9b30e797d5d05f622c33729b5021e38b0b6e57eba196": (
        "excited return 5 percent"
    ),
    "sha256:3fdc6a0835aa9d803589c9fe91f5a80c8633a502b9e7c344f195aee05ecee8e7": (
        "excited return 10 percent"
    ),
}


def identify_case(manifest):
    case = KNOWN_MANIFESTS.get(manifest.get("content_sha256"))
    if case is None:
        raise ValueError("unknown historical manifest; instrument provenance not established")
    return case


def require_binding(bindings, path):
    expected = pin(path)
    if not any(
        Path(row["path"]).resolve() == path.resolve() and row["sha256"] == expected["sha256"]
        for row in bindings
    ):
        raise ValueError(f"input does not bind required source: {path}")


def export(source: Path, output: Path):
    manifest, bindings = checked_parent(source, "manifest.json")
    case = identify_case(manifest)
    _, base_bindings = checked_parent(BASE, "te2p5.manifest.json")
    snapshot = BASE / "request.snapshot.json"
    require_binding(bindings, snapshot)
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
        known_case=case,
        source_manifest_content_sha256=manifest["content_sha256"],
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
