"""Report a fixed band of a saved synthetic detector-window result."""

import argparse
from dataclasses import asdict
from pathlib import Path

import numpy as np

from arspectwin.instrument.band_bounds import expected_band_integral_bounds
from arspectwin.instrument.config import GeneralSpectrometerConfig
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_native_jobs import atomic_json
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from workflows.build_m2_te2p5_holdout import checked_parent

PRODUCER = Path("workflows/simulate_m2_instrument_window.py")


def report(source: Path, output: Path, low: float, high: float) -> None:
    manifest, bindings = checked_parent(source, "manifest.json")
    if manifest.get("direct_producer") != pin(PRODUCER):
        raise ValueError("unsupported detector-window source")
    required = ("instrument.json", "zero_onset.npz", "clipped_table.npz")
    if not all(name in manifest["output_hashes"] for name in required):
        raise ValueError("detector outputs missing from manifest")
    config = GeneralSpectrometerConfig.model_validate(read_json(source / "instrument.json"))
    if config.bad_pixel_indices:
        raise ValueError("bad pixels are not supported by this band report")
    model = config.to_model()
    edges = model.pixel_edges_m * 1e9
    centers = model.pixel_centers_m * 1e9
    dark = config.dark_rate_counts_s * config.exposure_s
    rows = []
    for policy in ("zero_onset", "clipped_table"):
        with np.load(source / f"{policy}.npz", allow_pickle=False) as data:
            if not np.array_equal(centers, data["pixel_center_wavelength_nm"]):
                raise ValueError("pixel center axis does not match instrument")
            result = expected_band_integral_bounds(
                edges,
                data["expected_linear_counts"],
                dark,
                band_min_nm=low,
                band_max_nm=high,
                assume_nonnegative_net_density=True,
            )
            rows.append(dict(policy=policy, **asdict(result)))
    sources = merge_sources(
        [*bindings, pin(Path(__file__)), pin(Path("src/arspectwin/instrument/band_bounds.py"))]
    )
    parallel_check(sources)
    root = output.resolve()
    safe_output(root, [source.resolve()])
    root.mkdir(parents=True, exist_ok=False)
    result = dict(
        band_nm=[low, high],
        wavelength_medium=config.wavelength_medium.value,
        dark_counts_per_pixel=dark,
        assumption="continuous background-subtracted expected signal is nonnegative",
        interpretation="geometric bounds, not confidence intervals or isolated-line measurements",
        rows=rows,
    )
    atomic_json(root / "result.json", result)
    result_manifest = dict(
        status="completed",
        source_bindings=sources,
        output_hashes={"result.json": pin(root / "result.json")["sha256"]},
        rate_averages=0,
        population_solves=0,
        spectrum_forwards=0,
    )
    result_manifest["content_sha256"] = digest(result_manifest)
    atomic_json(root / "manifest.json", result_manifest)
    print(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--min-nm", type=float, required=True)
    parser.add_argument("--max-nm", type=float, required=True)
    args = parser.parse_args()
    report(args.source, args.output, args.min_nm, args.max_nm)
