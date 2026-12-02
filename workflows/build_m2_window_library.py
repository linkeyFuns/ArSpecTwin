"""Assemble saved line radiances on a saved M2 window basis and audit scoring coverage."""

import argparse
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_line_response_library import LineResponseBasis, combine_line_radiances
from arspectwin.simulate.m2_population_spectrum_checked import PopulationSpectrumRequest
from workflows.build_m2_ngfsrdw_comparison import _csv, _rows
from workflows.build_m2_te2p5_holdout import LIBRARY, QUERY, ROOT, checked_parent
from workflows.retrieve_m2_simulation_demo import APERTURES
from workflows.simulate_m2_instrument_window import detector_request

LINE_SELECTION = ROOT / "reports/m2_adjacent_temperature_confusion_20261023_v0.1.0"
MASK_RULE = ROOT / "reports/m2_adjacent_pixel_preview_20261023_v0.1.0/request.snapshot.json"


def aperture_coverage(
    pixels_nm: NDArray[np.float64],
    line_centers_nm: NDArray[np.float64],
    pair_indices: list[int],
    low_nm: float,
    high_nm: float,
    half_width_nm: float,
) -> tuple[dict[str, NDArray[np.bool_]], list[dict[str, Any]]]:
    """Apply the inherited nearest-line pixel-center rule and report lost coverage."""
    distances = np.abs(pixels_nm[:, None] - line_centers_nm)
    nearest = distances.argmin(axis=1)
    covered = distances.min(axis=1) <= half_width_nm
    masks = {
        "covered_two_line_mask": covered & np.isin(nearest, pair_indices),
        "covered_ten_line_mask": covered,
    }
    rows = []
    for i, center in enumerate(line_centers_nm):
        lower, upper = center - half_width_nm, center + half_width_nm
        if lower >= low_nm and upper <= high_nm:
            geometry = "full"
        elif upper <= low_nm or lower >= high_nm:
            geometry = "outside"
        else:
            geometry = "clipped"
        selected = pixels_nm[covered & (nearest == i)]
        rows.append(
            dict(
                center_nm=float(center),
                aperture_min_nm=float(lower),
                aperture_max_nm=float(upper),
                geometric_coverage=geometry,
                in_two_line_set=i in pair_indices,
                pixel_count=int(selected.size),
                first_pixel_center_nm=float(selected[0]) if selected.size else None,
                last_pixel_center_nm=float(selected[-1]) if selected.size else None,
            )
        )
    return masks, rows


def build(holdout: Path, output: Path) -> dict[str, Any]:
    no_links(output.absolute())
    root = output.resolve()
    safe_output(root, [holdout.resolve(), LIBRARY, LINE_SELECTION, APERTURES.parent])
    if any(list(parent.glob("*.manifest.json")) for parent in root.parents):
        raise ValueError("output inside frozen artifacts forbidden")
    window, ws = checked_parent(holdout, "manifest.json")
    _, ls = checked_parent(LIBRARY, "full-library.manifest.json")
    if (
        window.get("method") != "same_window_fixed_ne_beta_analytic_brightness"
        or pin(LIBRARY / "full-library.manifest.json") not in ws
        or not {"window-comparison.npz", "request.snapshot.json"} <= set(window["output_hashes"])
    ):
        raise ValueError("completed window basis from the registered library required")
    selection_path = LINE_SELECTION / "analysis-reference.json"
    if any(pin(path) not in ls for path in (selection_path, MASK_RULE, APERTURES)):
        raise ValueError("the original aperture definition and masks must be bound by the library")

    original = PopulationSpectrumRequest.model_validate(
        read_json(LIBRARY / "request.snapshot.json")["spectrum_request"]
    )
    request = PopulationSpectrumRequest.model_validate(read_json(holdout / "request.snapshot.json"))
    instrument = request.instrument
    if request != detector_request(
        original, instrument.wavelength_min_nm, instrument.wavelength_max_nm, instrument.pixel_count
    ):
        raise ValueError("saved window must use original optics with changed pixel geometry only")
    model = instrument.to_model()
    atomic_path = Path(read_json(QUERY / "request.snapshot.json")["atomic_path"])
    if pin(atomic_path) not in ws:
        raise ValueError("atomic snapshot must be bound by the saved window")
    atomic = load_atomic_snapshot(atomic_path).snapshot
    selection = read_json(selection_path)
    line_ids = selection["selected_transition_ids"]
    pair_indices = [line_ids.index(tid) for tid in selection["policy"]["pair_transition_ids"]]
    lines_by_id = {t.transition_id: t for t in atomic.transitions}
    half_width = read_json(MASK_RULE)["aperture_half_width_nm"]
    centers_nm = np.array([lines_by_id[tid].wavelength_nm * 1e-9 for tid in line_ids]) * 1e9
    if any(lines_by_id[tid].wavelength_medium != instrument.wavelength_medium for tid in line_ids):
        raise ValueError("aperture lines and instrument wavelength media differ")

    with (
        np.load(holdout / "window-comparison.npz", allow_pickle=False) as saved,
        np.load(LIBRARY / "line-basis.npz", allow_pickle=False) as old_basis,
        np.load(LIBRARY / "pixel-library.npz", allow_pickle=False) as old,
    ):
        basis = LineResponseBasis(
            tuple(saved["transition_ids"].tolist()),
            saved["pixel_centers_m"],
            saved["source_count_rate_per_radiance"],
            saved["profile_integral_errors"],
        )
        ids = old["candidate_ids"]
        if (
            basis.transition_ids != tuple(lines_by_id)
            or basis.transition_ids != tuple(old_basis["transition_ids"])
            or not np.array_equal(basis.pixel_centers_m, model.pixel_centers_m)
            or basis.source_count_rate_per_radiance.shape
            != (len(basis.transition_ids), instrument.pixel_count)
            or ids.tolist() != [r["candidate_id"] for r in _rows(LIBRARY / "library.csv")]
            or len(set(ids)) != 1080
        ):
            raise ValueError("registered line, pixel and ordered candidate axes required")
        rates = combine_line_radiances(old["line_radiance_W_m2_sr"], basis)

    original_model = original.instrument.to_model()
    original_masks, _ = aperture_coverage(
        original_model.pixel_centers_m * 1e9,
        centers_nm,
        pair_indices,
        original.instrument.wavelength_min_nm,
        original.instrument.wavelength_max_nm,
        half_width,
    )
    with np.load(APERTURES, allow_pickle=False) as old_apertures:
        if not np.array_equal(
            old_apertures["pixel_centers_m"], original_model.pixel_centers_m
        ) or any(
            not np.array_equal(old_apertures[key.removeprefix("covered_")], mask)
            for key, mask in original_masks.items()
        ):
            raise ValueError("reconstructed aperture rule differs from the saved reference")
    masks, rows = aperture_coverage(
        basis.pixel_centers_m * 1e9,
        centers_nm,
        pair_indices,
        instrument.wavelength_min_nm,
        instrument.wavelength_max_nm,
        half_width,
    )
    for row, line_id in zip(rows, line_ids, strict=True):
        row["transition_id"] = line_id

    bindings = merge_sources([*ws, *ls, pin(Path(__file__))])
    parallel_check(bindings)
    root.mkdir(parents=True, exist_ok=False)
    atomic_json(
        root / "request.snapshot.json",
        dict(
            spectrum_request=request.model_dump(mode="json"),
            candidate_count=int(ids.size),
            aperture_half_width_nm=half_width,
            wavelength_medium=instrument.wavelength_medium.value,
        ),
    )
    (root / "library.csv").write_bytes((LIBRARY / "library.csv").read_bytes())
    np.savez_compressed(
        root / "pixel-library.npz",
        candidate_ids=ids,
        pixel_centers_m=basis.pixel_centers_m,
        source_rate_counts_s=rates,
    )
    np.savez_compressed(
        root / "window-apertures.npz", pixel_centers_m=basis.pixel_centers_m, **masks
    )
    _csv(root / "aperture-coverage.csv", rows)

    full = [r["geometric_coverage"] == "full" and r["pixel_count"] > 0 for r in rows]
    manifest = dict(
        status="completed",
        method="saved_line_radiances_times_saved_window_basis",
        source_review_status=window["source_review_status"],
        source_bindings=bindings,
        output_hashes={path.name: pin(path)["sha256"] for path in root.iterdir()},
        assembled_candidates=int(ids.size),
        window_pixels=instrument.pixel_count,
        original_two_line_fully_covered=all(full[i] for i in pair_indices),
        original_ten_line_fully_covered=all(full),
        covered_mask_pixels={key: int(mask.sum()) for key, mask in masks.items()},
        new_rate_averages=0,
        population_solves=0,
        line_response_forwards=0,
        random_noise_frames=0,
        retrieval_calls=0,
    )
    manifest["content_sha256"] = digest(manifest)
    atomic_json(root / "full-library.manifest.json", manifest)
    print(f"Saved {rates.shape[0]} templates on {rates.shape[1]} pixels and aperture coverage.")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("holdout", type=Path, help="Completed saved-window holdout directory.")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.holdout, args.output)
