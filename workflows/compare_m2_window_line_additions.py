"""Add two selected apertures singly and jointly to the saved two-line control."""

import argparse
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from arspectwin.infer.m1_counts import detector_count_fit_mask
from arspectwin.infer.m2_multiexposure_library import rank_multiexposure_counts
from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import PopulationSpectrumRequest
from workflows.build_m2_ngfsrdw_comparison import _csv, _rows
from workflows.build_m2_te2p5_holdout import POLICIES, TEMPERATURES, checked_parent
from workflows.compare_m2_window_nine_line import candidate_groups

ADDITIONS = {
    "plus_810": "ar-i-transition-da3bfdc060d6",
    "plus_842": "ar-i-transition-cbe2d643eb81",
}


def line_masks(
    pixels_nm: NDArray[np.float64], coverage: list[dict[str, str]]
) -> dict[str, NDArray[np.bool_]]:
    """Use the original nearest-line assignments and inclusive aperture bounds."""
    centers = np.array([float(row["center_nm"]) for row in coverage])
    assignments = np.argmin(np.abs(pixels_nm[:, None] - centers[None, :]), axis=1)
    masks = {}
    for i, row in enumerate(coverage):
        inside = (
            (assignments == i)
            & (pixels_nm >= float(row["aperture_min_nm"]))
            & (pixels_nm <= float(row["aperture_max_nm"]))
        )
        if inside.sum() != int(row["pixel_count"]):
            raise ValueError("reconstructed line aperture differs from saved coverage")
        masks[row["transition_id"]] = inside
    return masks


def compare(nine_line: Path, holdout: Path, library: Path, output: Path) -> dict[str, Any]:
    no_links(output.absolute())
    root = output.resolve()
    safe_output(root, [path.resolve() for path in (nine_line, holdout, library)])
    if any(list(parent.glob("*.manifest.json")) for parent in root.parents):
        raise ValueError("output inside frozen artifacts forbidden")
    previous, bindings = checked_parent(nine_line, "manifest.json")
    if previous["method"] != "saved_nine_line_mean_control_same_policy_weighted_sse":
        raise ValueError("completed nine-line comparison required")
    sources = (
        nine_line / "candidate-scores.csv",
        holdout / "request.snapshot.json",
        holdout / "window-comparison.npz",
        library / "pixel-library.npz",
        library / "window-apertures.npz",
        library / "aperture-coverage.csv",
    )
    if any(pin(path) not in bindings for path in sources):
        raise ValueError("same registered holdout and library required")

    coverage = _rows(library / "aperture-coverage.csv")
    model = PopulationSpectrumRequest.model_validate(
        read_json(holdout / "request.snapshot.json")
    ).instrument.to_model()
    pixels = model.pixel_centers_m
    with (
        np.load(holdout / "window-comparison.npz", allow_pickle=False) as obs,
        np.load(library / "pixel-library.npz", allow_pickle=False) as lib,
        np.load(library / "window-apertures.npz", allow_pickle=False) as stored,
    ):
        if any(not np.array_equal(d["pixel_centers_m"], pixels) for d in (obs, lib, stored)):
            raise ValueError("exact shared pixel axis required")
        if tuple(obs["onset_policies"]) != POLICIES:
            raise ValueError("saved query policy order changed")
        observations = obs["query_counts"]
        ids = tuple(lib["candidate_ids"].tolist())
        rates = lib["source_rate_counts_s"]
        pair, nine = stored["covered_two_line_mask"], stored["covered_ten_line_mask"]
    per_line = line_masks(pixels * 1e9, coverage)
    base = np.logical_or.reduce(
        [per_line[row["transition_id"]] for row in coverage if row["in_two_line_set"] == "True"]
    )
    if not np.array_equal(base, pair) or not np.array_equal(
        np.logical_or.reduce(list(per_line.values())), nine
    ):
        raise ValueError("reconstructed two-line and nine-line masks must match saved masks")
    added = {name: per_line[tid] for name, tid in ADDITIONS.items()}
    full_ids = {row["transition_id"] for row in coverage if row["geometric_coverage"] == "full"}
    if not set(ADDITIONS.values()) <= full_ids or any(
        not values.any() or np.any(values & pair) for values in added.values()
    ):
        raise ValueError("additions must be complete new line apertures")
    masks = {
        "two_line": pair,
        "plus_810": pair | added["plus_810"],
        "plus_842": pair | added["plus_842"],
        "plus_both": pair | added["plus_810"] | added["plus_842"],
        "nine_line": nine,
    }

    rows = _rows(nine_line / "candidate-scores.csv")
    labels = {row["candidate_id"]: row for row in rows}
    if len(ids) != 1080 or len(rows) != len(labels) or set(ids) != set(labels):
        raise ValueError("same candidate identities required")
    all_scores, summary = [], []
    usable = {}
    for policy, counts in zip(POLICIES, observations, strict=True):
        index = [i for i, cid in enumerate(ids) if labels[cid]["onset_policy"] == policy]
        if len(index) != 540:
            raise ValueError("540 candidates for each onset policy required")
        eligible = detector_count_fit_mask(counts, model)
        for name, mask in masks.items():
            if name in ("two_line", "nine_line"):
                fits = [
                    (
                        ids[i],
                        float(labels[ids[i]][f"{name}_weighted_sse"]),
                        float(labels[ids[i]][f"{name}_brightness_scale"]),
                    )
                    for i in index
                ]
                usable[policy, name] = int((eligible & mask).sum())
            else:
                ranking = rank_multiexposure_counts(
                    counts[None, :],
                    [model.exposure_s],
                    rates[index],
                    tuple(ids[i] for i in index),
                    model,
                    mask,
                )
                usable[policy, name] = ranking.unique_usable_pixels
                fits = [
                    (f.candidate_id, f.weighted_sse, f.brightness_scale) for f in ranking.candidates
                ]
            ordered = sorted(fits, key=lambda fit: (fit[1], fit[0]))
            scores = [
                dict(
                    aperture_set=name,
                    candidate_rank=rank,
                    candidate_id=cid,
                    onset_policy=policy,
                    temperature_eV=float(labels[cid]["temperature_eV"]),
                    density_m3=float(labels[cid]["density_m3"]),
                    beta_1s4=float(labels[cid]["beta_1s4"]),
                    beta_1s2=float(labels[cid]["beta_1s2"]),
                    in_fixed_group=labels[cid]["in_fixed_group"] == "True",
                    weighted_sse=sse,
                    brightness_scale=brightness,
                )
                for rank, (cid, sse, brightness) in enumerate(ordered, 1)
            ]
            all_scores.extend(scores)
            for group, candidates in candidate_groups(scores).items():
                best_by_te = {}
                for row in candidates:
                    best_by_te.setdefault(row["temperature_eV"], row)
                if set(best_by_te) != set(TEMPERATURES):
                    raise ValueError("all five temperature nodes required in each comparison")
                for rank, row in enumerate(best_by_te.values(), 1):
                    summary.append(
                        dict(
                            row,
                            candidate_group=group,
                            temperature_rank=rank,
                            delta_weighted_sse=row["weighted_sse"] - candidates[0]["weighted_sse"],
                        )
                    )

    root.mkdir(parents=True, exist_ok=False)
    _csv(root / "candidate-scores.csv", all_scores)
    _csv(root / "temperature-rankings.csv", summary)
    np.savez_compressed(root / "aperture-masks.npz", pixel_centers_m=pixels, **masks)
    manifest = dict(
        status="completed",
        method="saved_window_aperture_additions_mean_control",
        source_review_status=previous["source_review_status"],
        source_bindings=[*bindings, pin(Path(__file__))],
        output_hashes={path.name: pin(path)["sha256"] for path in root.iterdir()},
        added_transition_ids=ADDITIONS,
        selected_pixels={name: int(mask.sum()) for name, mask in masks.items()},
        usable_pixels={
            policy: {name: usable[policy, name] for name in masks} for policy in POLICIES
        },
        reused_candidate_fits=2160,
        new_candidate_fits=len(all_scores) - 2160,
        new_rate_averages=0,
        population_solves=0,
        line_response_forwards=0,
        random_noise_frames=0,
    )
    manifest["content_sha256"] = digest(manifest)
    atomic_json(root / "manifest.json", manifest)
    print(f"Saved {len(all_scores)} candidate scores and {len(summary)} temperature rows.")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("nine_line", type=Path)
    parser.add_argument("holdout", type=Path)
    parser.add_argument("library", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    compare(args.nine_line, args.holdout, args.library, args.output)
