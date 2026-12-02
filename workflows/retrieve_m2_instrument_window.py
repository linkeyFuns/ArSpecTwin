"""Rank saved synthetic window counts against a matching M2 candidate library."""

import argparse
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.infer.m1_counts import detector_count_fit_mask
from arspectwin.infer.m2_multiexposure_library import rank_multiexposure_counts
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import PopulationSpectrumRequest
from workflows import build_m2_window_library, simulate_m2_instrument_window
from workflows.build_m2_ngfsrdw_comparison import _csv, _rows
from workflows.build_m2_te2p5_holdout import POLICIES, QUERY, ROOT, TEMPERATURES, checked_parent
from workflows.export_m2_described_pixels import PRODUCER as WALL_PRODUCER
from workflows.export_m2_described_pixels import validate_axes, validate_metadata
from workflows.retrieve_m2_simulation_demo import checked_library

APERTURES = {
    "two-line": ("covered_two_line_mask", "original_two_line_fully_covered"),
    "covered-lines": ("covered_ten_line_mask", "original_ten_line_fully_covered"),
}


def _window_contract(
    directory: Path, manifest: dict[str, Any], bindings: list[dict[str, Any]]
) -> tuple[PopulationSpectrumRequest, Path]:
    required = {"instrument.json", *(f"{policy}.npz" for policy in POLICIES)}
    if manifest.get("direct_producer") != pin(
        Path(simulate_m2_instrument_window.__file__)
    ) or not required <= set(manifest["output_hashes"]):
        raise ValueError(
            "a completed instrument-window forward with both policy spectra is required"
        )
    wall_producer = pin(WALL_PRODUCER)
    parents = []
    for row in manifest["source_bindings"]:
        path = Path(row["path"])
        if path.name != "manifest.json":
            continue
        candidate = read_json(path)
        if candidate.get("direct_producer") == wall_producer:
            parents.append(candidate)
    if len(parents) != 1 or wall_producer not in bindings:
        raise ValueError("one bound wall-return forward is required")
    snapshot = read_json(validate_metadata(parents[0], bindings))
    source_request = PopulationSpectrumRequest.model_validate(snapshot["spectrum_request"])
    saved = read_json(directory / "instrument.json")
    request = simulate_m2_instrument_window.detector_request(
        source_request, saved["wavelength_min_nm"], saved["wavelength_max_nm"], saved["pixel_count"]
    )
    if request.instrument.model_dump(mode="json") != saved:
        raise ValueError("saved instrument differs from the bound window request")
    atomic = Path(snapshot["atomic_path"])
    if pin(atomic) not in bindings:
        raise ValueError("window must bind its atomic snapshot")
    return request, atomic


def retrieve(window: Path, library: Path, output: Path, aperture: str) -> dict[str, Any]:
    if aperture not in APERTURES:
        raise ValueError(f"unsupported aperture: {aperture}")
    mask_name, coverage_name = APERTURES[aperture]
    for path in (window, library, output):
        no_links(path.absolute())
    window, library, root = (path.resolve() for path in (window, library, output))
    safe_output(root, [window, library])
    if any(
        (parent / "manifest.json").is_file() or any(parent.glob("*.manifest.json"))
        for parent in root.parents
    ):
        raise ValueError("output inside a frozen artifact is forbidden")

    case, case_sources = checked_parent(window, "manifest.json")
    request, atomic = _window_contract(window, case, case_sources)
    lib, lib_sources = checked_library(library)
    library_basis_snapshot = QUERY / "request.snapshot.json"
    if lib.get("method") != "saved_line_radiances_times_saved_window_basis" or any(
        pin(path) not in lib_sources
        for path in (Path(build_m2_window_library.__file__), library_basis_snapshot)
    ):
        raise ValueError("a registered window candidate library is required")
    reference = PopulationSpectrumRequest.model_validate(
        read_json(library / "request.snapshot.json")["spectrum_request"]
    )
    library_atomic = Path(read_json(library_basis_snapshot)["atomic_path"])
    if request != reference or pin(atomic)["sha256"] != pin(library_atomic)["sha256"]:
        raise ValueError("window and library must use the same forward and instrument contract")
    complete = lib[coverage_name]
    if aperture == "two-line" and complete is not True:
        raise ValueError("two-line scoring requires full coverage of both registered apertures")

    model = request.instrument.to_model()
    pixels = model.pixel_centers_m
    with (
        np.load(library / "pixel-library.npz", allow_pickle=False) as saved,
        np.load(library / "window-apertures.npz", allow_pickle=False) as apertures,
    ):
        if any(not np.array_equal(pixels, data["pixel_centers_m"]) for data in (saved, apertures)):
            raise ValueError("candidate and aperture pixel axes must match the instrument exactly")
        ids = tuple(saved["candidate_ids"].tolist())
        rates = saved["source_rate_counts_s"]
        mask = apertures[mask_name]
    if (
        mask.dtype != bool
        or mask.shape != pixels.shape
        or int(mask.sum()) != lib["covered_mask_pixels"][mask_name]
    ):
        raise ValueError("registered aperture mask mismatch")
    labels = _rows(library / "library.csv")
    if ids != tuple(row["candidate_id"] for row in labels) or rates.shape != (
        len(ids),
        len(pixels),
    ):
        raise ValueError("candidate labels and template rows must have identical order")
    if set(row["onset_policy"] for row in labels) != set(POLICIES):
        raise ValueError("candidate library must have both onset policies")

    observed, axes = [], []
    for policy in POLICIES:
        with np.load(window / f"{policy}.npz", allow_pickle=False) as saved:
            observed.append(saved["expected_linear_counts"])
            axes.append(saved["pixel_center_wavelength_nm"])
    validate_axes(axes, observed, pixels * 1e9)

    by_id = {row["candidate_id"]: row for row in labels}
    scores, temperatures, usable = [], [], []
    for policy, counts in zip(POLICIES, observed, strict=True):
        indices = [i for i, row in enumerate(labels) if row["onset_policy"] == policy]
        ranked = rank_multiexposure_counts(
            counts[None, :],
            [model.exposure_s],
            rates[indices],
            tuple(ids[i] for i in indices),
            model,
            mask,
        )
        best_score = ranked.candidates[0].weighted_sse
        best_by_te = {}
        for fit in ranked.candidates:
            row = dict(by_id[fit.candidate_id], **asdict(fit))
            scores.append(row)
            best_by_te.setdefault(float(row["temperature_eV"]), row)
        if set(best_by_te) != set(TEMPERATURES):
            raise ValueError("each onset policy must rank all five temperature nodes")
        for rank, row in enumerate(best_by_te.values(), 1):
            temperatures.append(
                dict(
                    row,
                    temperature_rank=rank,
                    delta_weighted_sse=row["weighted_sse"] - best_score,
                )
            )
        usable.append(detector_count_fit_mask(counts, model) & mask)

    sources = merge_sources(
        [
            *case_sources,
            *lib_sources,
            pin(Path(__file__)),
            pin(ROOT / "src/arspectwin/infer/m2_multiexposure_library.py"),
            pin(ROOT / "src/arspectwin/infer/m1_counts.py"),
        ]
    )
    parallel_check(sources)
    root.mkdir(parents=True, exist_ok=False)
    _csv(root / "candidate-scores.csv", scores)
    _csv(root / "temperature-rankings.csv", temperatures)
    np.savez_compressed(
        root / "scoring-inputs.npz",
        pixel_centers_m=pixels,
        expected_linear_counts=np.stack(observed),
        onset_policies=np.array(POLICIES),
        aperture_mask=mask,
        usable_masks=np.stack(usable),
    )
    manifest = dict(
        status="completed",
        method="instrument_window_expected_counts_same_policy_weighted_sse",
        source_review_status=lib["source_review_status"],
        source_bindings=sources,
        input_window=pin(window / "manifest.json"),
        candidate_library=pin(library / "full-library.manifest.json"),
        output_hashes={path.name: pin(path)["sha256"] for path in root.iterdir()},
        observation_kind="synthetic_expected_linear_counts",
        aperture=aperture,
        aperture_mask_field=mask_name,
        full_original_mask_coverage=complete,
        window_pixels=len(pixels),
        exposure_s=model.exposure_s,
        usable_pixels={
            policy: int(use.sum()) for policy, use in zip(POLICIES, usable, strict=True)
        },
        candidate_fits=len(scores),
        retrieval_calls=len(POLICIES),
        new_rate_averages=0,
        population_solves=0,
        spectrum_forwards=0,
        random_noise_frames=0,
    )
    manifest["content_sha256"] = digest(manifest)
    atomic_json(root / "manifest.json", manifest)
    print(f"Saved {len(scores)} candidate fits and {len(temperatures)} temperature rows.")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("window", type=Path)
    parser.add_argument("library", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--aperture", required=True, choices=APERTURES)
    args = parser.parse_args()
    retrieve(args.window, args.library, args.output, args.aperture)
