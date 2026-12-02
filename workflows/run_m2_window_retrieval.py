"""Propagate a saved wall-return case on a candidate library's window and rank it."""

import argparse
from pathlib import Path

from arspectwin.learn.m1_frozen_predictor import pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import PopulationSpectrumRequest
from workflows import build_m2_window_library, simulate_m2_instrument_window
from workflows.build_m2_te2p5_holdout import POLICIES, QUERY, checked_parent
from workflows.export_m2_described_pixels import validate_metadata
from workflows.retrieve_m2_instrument_window import APERTURES, retrieve
from workflows.retrieve_m2_simulation_demo import checked_library


def _window_dimensions(source: Path, library: Path, aperture: str) -> tuple[float, float, int]:
    if aperture not in APERTURES:
        raise ValueError(f"unsupported aperture: {aperture}")
    mask_name, coverage_name = APERTURES[aperture]
    case, sources = checked_parent(source, "manifest.json")
    if not {f"{policy}.npz" for policy in POLICIES} <= set(case["output_hashes"]):
        raise ValueError("both wall-return policy spectra must be registered")
    spec = read_json(validate_metadata(case, sources))
    original = PopulationSpectrumRequest.model_validate(spec["spectrum_request"])
    atomic = pin(Path(spec["atomic_path"]))
    if atomic not in sources:
        raise ValueError("wall-return case must bind its atomic snapshot")

    manifest, bindings = checked_library(library)
    basis = QUERY / "request.snapshot.json"
    if manifest.get("method") != "saved_line_radiances_times_saved_window_basis" or any(
        pin(path) not in bindings for path in (Path(build_m2_window_library.__file__), basis)
    ):
        raise ValueError("a registered window candidate library is required")
    reference = PopulationSpectrumRequest.model_validate(
        read_json(library / "request.snapshot.json")["spectrum_request"]
    )
    instrument = reference.instrument
    dimensions = (
        instrument.wavelength_min_nm,
        instrument.wavelength_max_nm,
        instrument.pixel_count,
    )
    library_atomic = pin(Path(read_json(basis)["atomic_path"]))
    if (
        simulate_m2_instrument_window.detector_request(original, *dimensions) != reference
        or atomic["sha256"] != library_atomic["sha256"]
    ):
        raise ValueError("case and library must use the same forward and instrument contract")
    if aperture == "two-line" and manifest[coverage_name] is not True:
        raise ValueError("two-line scoring requires full coverage of both registered apertures")
    if manifest["covered_mask_pixels"][mask_name] <= 0:
        raise ValueError("registered aperture contains no scoring pixels")
    return dimensions


def run_pipeline(
    source: Path, library: Path, window_output: Path, ranking_output: Path, aperture: str
) -> None:
    for path in (source, library, window_output, ranking_output):
        no_links(path.absolute())
    source, library, window, ranking = (
        path.resolve() for path in (source, library, window_output, ranking_output)
    )
    for dest, other in ((window, ranking), (ranking, window)):
        safe_output(dest, [source, library, other])
        if any(
            (parent / "manifest.json").is_file() or any(parent.glob("*.manifest.json"))
            for parent in dest.parents
        ):
            raise ValueError("output inside a frozen artifact is forbidden")

    dimensions = _window_dimensions(source, library, aperture)
    simulate_m2_instrument_window.run(source, window, *dimensions)
    try:
        retrieve(window, library, ranking, aperture)
    except Exception as error:
        raise RuntimeError(
            f"Window forward saved at {window}. Ranking failed: {error}. "
            "Use workflows.retrieve_m2_instrument_window with that window and a new ranking output."
        ) from error


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Completed self-describing wall-return case.")
    parser.add_argument(
        "library", type=Path, help="Completed candidate library on the desired grid."
    )
    parser.add_argument("window_output", type=Path, help="Fresh directory for the window forward.")
    parser.add_argument("ranking_output", type=Path, help="Fresh directory for candidate rankings.")
    parser.add_argument("--aperture", required=True, choices=APERTURES)
    args = parser.parse_args()
    run_pipeline(args.source, args.library, args.window_output, args.ranking_output, args.aperture)
