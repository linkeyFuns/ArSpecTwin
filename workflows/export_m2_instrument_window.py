"""Export a completed detector-window result without recomputing the spectrum."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from arspectwin.instrument.config import GeneralSpectrometerConfig
from arspectwin.learn.m1_frozen_predictor import merge_sources, pin, read_json
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from workflows.build_m2_te2p5_holdout import checked_parent
from workflows.export_m2_10pct_pixels import validate_pixels

PRODUCER = Path("workflows/simulate_m2_instrument_window.py")


def export(source: Path, output: Path):
    manifest, bindings = checked_parent(source, "manifest.json")
    if manifest.get("direct_producer") != pin(PRODUCER):
        raise ValueError("unsupported instrument-window producer")
    if not all(
        name in manifest["output_hashes"]
        for name in ("instrument.json", "zero_onset.npz", "clipped_table.npz")
    ):
        raise ValueError("missing declared outputs")
    instrument = GeneralSpectrometerConfig.model_validate(read_json(source / "instrument.json"))
    expected = instrument.to_model().pixel_centers_m * 1e9
    arrays = {}
    for policy in ("zero_onset", "clipped_table"):
        with np.load(source / f"{policy}.npz", allow_pickle=False) as saved:
            centers, counts = validate_pixels(
                saved["pixel_center_wavelength_nm"], saved["expected_linear_counts"]
            )
            if not np.array_equal(centers, expected):
                raise ValueError("pixel axis mismatch")
            arrays[policy] = counts.copy()
    sources = merge_sources([*bindings, pin(Path(__file__))])
    parallel_check(sources)
    root = output.resolve()
    safe_output(root, [source.resolve()])
    root.mkdir(parents=True, exist_ok=False)
    file = root / "expected_pixels.csv"
    with file.open("w", encoding="utf-8", newline="") as f:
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
            (i, wavelength, arrays["zero_onset"][i], arrays["clipped_table"][i])
            for i, wavelength in enumerate(expected)
        )
    (root / "manifest.json").write_text(
        json.dumps(
            dict(
                sources=sources,
                output=pin(file),
                pixels=len(expected),
                wavelength_medium=instrument.wavelength_medium.value,
                unit="expected linear counts per pixel including dark",
            ),
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"Exported {len(expected)} pixels: {file}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    export(args.source, args.output)
