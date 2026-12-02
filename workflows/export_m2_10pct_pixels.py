"""Export the saved 10% return synthetic detector expectations with pixel coordinates."""

import csv
import json
from pathlib import Path

import numpy as np

from arspectwin.learn.m1_frozen_predictor import merge_sources, pin, read_json
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.simulate.m2_population_spectrum_checked import PopulationSpectrumRequest
from workflows.build_m2_te2p5_holdout import checked_parent

BASE = Path("reports/m2_te2p5_forward_20261025_v0.1.1")
INPUT = Path("reports/m2_excited_return_10pct_20261119_v0.1.0")
OUTPUT = Path("reports/m2_excited_return_10pct_pixels_20261119_v0.1.0")


def validate_pixels(centers, values):
    centers = np.asarray(centers, dtype=float)
    values = np.asarray(values, dtype=float)
    if (
        centers.ndim != 1
        or centers.size == 0
        or values.shape != centers.shape
        or not np.isfinite(centers).all()
        or not np.isfinite(values).all()
        or np.any(np.diff(centers) <= 0)
        or np.any(values < 0)
    ):
        raise ValueError("invalid pixel centers or expected counts")
    return centers, values


def main():
    sources = []
    for directory, manifest in ((BASE, "te2p5.manifest.json"), (INPUT, "manifest.json")):
        _, bindings = checked_parent(directory, manifest)
        sources.extend(bindings)
    sources = merge_sources([*sources, pin(Path(__file__))])
    spec = read_json(BASE / "request.snapshot.json")
    request = PopulationSpectrumRequest.model_validate(spec["spectrum_request"])
    centers = request.instrument.to_model().pixel_centers_m * 1e9
    data = {}
    for policy in ("zero_onset", "clipped_table"):
        with np.load(INPUT / f"{policy}.npz", allow_pickle=False) as saved:
            _, data[policy] = validate_pixels(centers, saved["expected_linear_counts"])
    parallel_check(sources)
    OUTPUT.mkdir(parents=True, exist_ok=False)
    path = OUTPUT / "expected_pixels.csv"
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
        for i, wavelength in enumerate(centers):
            writer.writerow((i, wavelength, data["zero_onset"][i], data["clipped_table"][i]))
    manifest = dict(
        sources=sources,
        output=pin(path),
        wavelength_medium=request.instrument.wavelength_medium.value,
        pixels=len(centers),
        unit="expected linear counts per pixel including dark",
        rate_averages=0,
        population_solves=0,
        spectrum_forwards=0,
    )
    (OUTPUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Exported {len(centers)} pixels, {centers[0]:.6f}–{centers[-1]:.6f} nm")


if __name__ == "__main__":
    main()
