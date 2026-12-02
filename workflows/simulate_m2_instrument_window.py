"""Propagate a saved wall-return population through a selected detector window."""

import argparse
from pathlib import Path

import numpy as np

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_native_jobs import atomic_json
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import (
    PopulationSpectrumRequest,
    simulate_population_spectrum,
)
from workflows.build_m2_te2p5_holdout import checked_parent
from workflows.export_m2_described_pixels import validate_metadata

BASE = Path("reports/m2_te2p5_forward_20261025_v0.1.1")


def detector_request(request: PopulationSpectrumRequest, low: float, high: float, pixels: int):
    original = request.instrument
    if original.bad_pixel_indices:
        raise ValueError("window remapping of bad pixels is not supported")
    if not (original.wavelength_min_nm <= low < high <= original.wavelength_max_nm):
        raise ValueError("window must lie within the original detector response domain")
    payload = original.model_dump(mode="python")
    payload.update(
        wavelength_min_nm=low, wavelength_max_nm=high, pixel_count=pixels, bad_pixel_indices=()
    )
    instrument = type(original).model_validate(payload)
    return PopulationSpectrumRequest.model_validate(
        {**request.model_dump(mode="python"), "instrument": instrument.model_dump(mode="python")}
    )


def run(source: Path, output: Path, low: float, high: float, pixels: int):
    parent, bindings = checked_parent(source, "manifest.json")
    snapshot_path = validate_metadata(parent, bindings)
    _, base_sources = checked_parent(BASE, "te2p5.manifest.json")
    spec = read_json(snapshot_path)
    atomic_path = Path(spec["atomic_path"])
    atomic = load_atomic_snapshot(atomic_path).snapshot
    request = detector_request(
        PopulationSpectrumRequest.model_validate(spec["spectrum_request"]), low, high, pixels
    )
    sources = merge_sources([*bindings, *base_sources, pin(Path(__file__)), pin(atomic_path)])
    parallel_check(sources)
    dest = output.resolve()
    safe_output(dest, [source.resolve(), BASE.resolve(), snapshot_path.resolve()])
    dest.mkdir(parents=True, exist_ok=False)
    manifest = dict(
        status="running",
        source_bindings=sources,
        population_solves=0,
        rate_averages=0,
        spectrum_forwards=0,
        direct_producer=pin(Path(__file__)),
    )
    atomic_json(dest / "manifest.json", manifest)
    try:
        atomic_json(dest / "instrument.json", request.instrument.model_dump(mode="json"))
        for policy in ("zero_onset", "clipped_table"):
            with np.load(source / f"{policy}.npz", allow_pickle=False) as saved:
                ids = tuple(str(x) for x in saved["state_ids"])[:-1]
                population = saved["population_m3"][:-1].copy()
                previous_lines = saved["line_radiance"].copy()
            density = float(population.sum())
            if not np.isfinite(density) or density <= 0 or np.any(population < 0):
                raise ValueError("invalid neutral population")
            configured = request.model_copy(update={"total_argon_density_m3": density})
            result = simulate_population_spectrum(
                snapshot=atomic,
                state_ids=ids,
                population_fraction=population / density,
                request=configured,
            )
            manifest["spectrum_forwards"] += 1
            np.testing.assert_allclose(
                result.integrated_line_radiance_W_m2_sr, previous_lines, rtol=1e-13, atol=0
            )
            np.savez_compressed(
                dest / f"{policy}.npz",
                pixel_center_wavelength_nm=result.observation.pixel_centers_m * 1e9,
                expected_linear_counts=result.observation.expected_linear_counts,
                line_radiance=result.integrated_line_radiance_W_m2_sr,
            )
        parallel_check(sources)
        manifest.update(
            status="completed",
            output_hashes={
                p.name: pin(p)["sha256"] for p in dest.iterdir() if p.name != "manifest.json"
            },
        )
        manifest["content_sha256"] = digest(manifest)
        atomic_json(dest / "manifest.json", manifest)
    except Exception as error:
        manifest.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        atomic_json(dest / "manifest.json", manifest)
        raise
    print(f"Saved two instrument-window spectra to {dest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--min-nm", type=float, required=True)
    parser.add_argument("--max-nm", type=float, required=True)
    parser.add_argument("--pixels", type=int, required=True)
    args = parser.parse_args()
    run(args.source, args.output, args.min_nm, args.max_nm, args.pixels)
