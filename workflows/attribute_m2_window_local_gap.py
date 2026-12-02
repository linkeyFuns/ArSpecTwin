"""Account for the saved 2/3 eV score gap by detector aperture."""

import argparse
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.infer.m1_counts import (
    detector_count_fit_mask,
    detector_count_standard_deviation_counts,
)
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import PopulationSpectrumRequest
from workflows.build_m2_ngfsrdw_comparison import _csv, _rows
from workflows.build_m2_te2p5_holdout import POLICIES, checked_parent
from workflows.compare_m2_window_line_additions import line_masks
from workflows.compare_m2_window_local_holdouts import APERTURE_SETS, LOCAL_TEMPERATURES


def build(
    holdouts: Path, additions: Path, window: Path, library: Path, output: Path
) -> dict[str, Any]:
    inputs = (holdouts, additions, window, library)
    for path in (*inputs, output):
        no_links(path.absolute())
    root = output.resolve()
    safe_output(root, [p.resolve() for p in inputs])
    if any(
        (parent / "manifest.json").is_file() or any(parent.glob("*.manifest.json"))
        for parent in root.parents
    ):
        raise ValueError("output inside a frozen artifact is forbidden")

    parent, bindings = checked_parent(holdouts, "manifest.json")
    if parent["method"] != "saved_local_node_window_aperture_holdouts":
        raise ValueError("completed local holdouts required")
    coverage_path = library / "aperture-coverage.csv"
    library_path = library / "pixel-library.npz"
    apertures_path = additions / "aperture-masks.npz"
    request_path = window / "request.snapshot.json"
    scores_path = holdouts / "temperature-rankings.csv"
    queries_path = holdouts / "query-expected-counts.npz"
    needed = (coverage_path, library_path, apertures_path, request_path, scores_path, queries_path)
    if any(pin(p) not in bindings for p in needed):
        raise ValueError("attribution inputs must be bound by the completed holdout")

    model = PopulationSpectrumRequest.model_validate(read_json(request_path)).instrument.to_model()
    pixels = model.pixel_centers_m
    with (
        np.load(queries_path, allow_pickle=False) as queries,
        np.load(library_path, allow_pickle=False) as templates,
        np.load(apertures_path, allow_pickle=False) as saved_masks,
    ):
        if any(
            not np.array_equal(pixels, data["pixel_centers_m"])
            for data in (queries, templates, saved_masks)
        ):
            raise ValueError("queries, templates and masks require identical detector axes")
        if (
            tuple(queries["query_temperatures_eV"]) != LOCAL_TEMPERATURES
            or tuple(queries["onset_policies"]) != POLICIES
            or model.exposure_s != parent["exposure_s"]
        ):
            raise ValueError("query temperatures, policies and exposure must match saved holdouts")
        counts = queries["expected_linear_counts"]
        source_counts = templates["source_rate_counts_s"] * model.exposure_s
        ids = {cid: i for i, cid in enumerate(templates["candidate_ids"].tolist())}
        masks = {name: saved_masks[name] for name in APERTURE_SETS}

    coverage = _rows(coverage_path)
    per_line = line_masks(pixels * 1e9, coverage)
    original = {row["transition_id"] for row in coverage if row["in_two_line_set"] == "True"}
    rankings = _rows(scores_path)
    dark = model.exposure_s * model.dark_rate_counts_s
    line_rows, summary_rows = [], []
    for i, temperature in enumerate(LOCAL_TEMPERATURES):
        for j, policy in enumerate(POLICIES):
            query = counts[i, j]
            eligible = detector_count_fit_mask(query, model)
            std = detector_count_standard_deviation_counts(query, model)
            for name, mask in masks.items():
                selected = [
                    row
                    for row in rankings
                    if row["candidate_group"] == "free_ne_beta"
                    and row["aperture_set"] == name
                    and row["onset_policy"] == policy
                    and float(row["query_temperature_eV"]) == temperature
                    and float(row["temperature_eV"]) in (2.0, 3.0)
                ]
                selected.sort(key=lambda row: float(row["temperature_eV"]))
                if [float(row["temperature_eV"]) for row in selected] != [2.0, 3.0]:
                    raise ValueError("one saved best fit at each of 2 and 3 eV is required")
                use = eligible & mask
                scaled = np.stack(
                    [
                        source_counts[ids[row["candidate_id"]]] * float(row["brightness_scale"])
                        for row in selected
                    ]
                )
                squared = ((query - dark - scaled) / std) ** 2
                scores = squared[:, use].sum(axis=1)
                np.testing.assert_allclose(
                    scores, [float(row["weighted_sse"]) for row in selected], rtol=1e-12, atol=1e-11
                )
                if any(int(row["usable_pixels"]) != int(use.sum()) for row in selected):
                    raise ValueError("saved usable-pixel count changed")
                common = dict(
                    query_temperature_eV=temperature, onset_policy=policy, aperture_set=name
                )
                grouped = []
                for record in coverage:
                    tid = record["transition_id"]
                    allocated = per_line[tid] & use
                    if allocated.any():
                        sse_2, sse_3 = squared[:, allocated].sum(axis=1)
                        grouped.append(
                            dict(
                                **common,
                                transition_id=tid,
                                center_nm=float(record["center_nm"]),
                                original_two_line=tid in original,
                                usable_pixels=int(allocated.sum()),
                                weighted_sse_2_eV=float(sse_2),
                                weighted_sse_3_eV=float(sse_3),
                                sse_3_minus_2=float(sse_3 - sse_2),
                            )
                        )
                if sum(row["usable_pixels"] for row in grouped) != int(use.sum()):
                    raise ValueError("every usable pixel needs one registered aperture")
                gap = float(scores[1] - scores[0])
                original_gap = sum(
                    row["sse_3_minus_2"] for row in grouped if row["original_two_line"]
                )
                added_gap = sum(
                    row["sse_3_minus_2"] for row in grouped if not row["original_two_line"]
                )
                np.testing.assert_allclose(original_gap + added_gap, gap, rtol=1e-12, atol=1e-11)
                line_rows.extend(grouped)
                summary_rows.append(
                    dict(
                        **common,
                        usable_pixels=int(use.sum()),
                        candidate_2_eV=selected[0]["candidate_id"],
                        candidate_3_eV=selected[1]["candidate_id"],
                        brightness_2_eV=float(selected[0]["brightness_scale"]),
                        brightness_3_eV=float(selected[1]["brightness_scale"]),
                        weighted_sse_2_eV=float(scores[0]),
                        weighted_sse_3_eV=float(scores[1]),
                        sse_3_minus_2=gap,
                        original_two_line_contribution=original_gap,
                        additional_aperture_contribution=added_gap,
                    )
                )

    root.mkdir(parents=True, exist_ok=False)
    _csv(root / "aperture-contributions.csv", line_rows)
    _csv(root / "temperature-pair-summary.csv", summary_rows)
    manifest = dict(
        status="completed",
        method="saved_free_scope_weighted_sse_aperture_accounting",
        score_difference="weighted_sse_3_eV_minus_weighted_sse_2_eV",
        source_review_status=parent["source_review_status"],
        source_bindings=merge_sources([*bindings, pin(Path(__file__))]),
        output_hashes={path.name: pin(path)["sha256"] for path in root.iterdir()},
        comparisons=len(summary_rows),
        aperture_rows=len(line_rows),
        new_candidate_fits=0,
        new_rate_averages=0,
        population_solves=0,
        line_response_forwards=0,
        random_noise_frames=0,
    )
    manifest["content_sha256"] = digest(manifest)
    atomic_json(root / "manifest.json", manifest)
    print(f"Saved {len(summary_rows)} comparisons and {len(line_rows)} aperture rows.")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("holdouts", type=Path)
    parser.add_argument("additions", type=Path)
    parser.add_argument("window", type=Path)
    parser.add_argument("library", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.holdouts, args.additions, args.window, args.library, args.output)
