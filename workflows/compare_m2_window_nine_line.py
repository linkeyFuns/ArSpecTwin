"""Extend a saved two-line mean-control retrieval to nine complete apertures."""

import argparse
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.infer.m2_multiexposure_library import rank_multiexposure_counts
from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import PopulationSpectrumRequest
from workflows.build_m2_ngfsrdw_comparison import _csv, _rows
from workflows.build_m2_te2p5_holdout import POLICIES, TEMPERATURES, checked_parent


def candidate_groups(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    return {
        "fixed_ne_beta": [row for row in rows if row["in_fixed_group"]],
        "free_ne_only": [
            row for row in rows if (float(row["beta_1s4"]), float(row["beta_1s2"])) == (0.01, 0.1)
        ],
        "free_beta_only": [row for row in rows if float(row["density_m3"]) == 1e16],
        "free_ne_beta": rows,
    }


def compare(two_line: Path, holdout: Path, library: Path, output: Path) -> dict[str, Any]:
    no_links(output.absolute())
    root = output.resolve()
    safe_output(root, [path.resolve() for path in (two_line, holdout, library)])
    if any(list(parent.glob("*.manifest.json")) for parent in root.parents):
        raise ValueError("output inside frozen artifacts forbidden")
    previous, bindings = checked_parent(two_line, "manifest.json")
    if previous["method"] != "saved_two_line_mean_control_same_policy_weighted_sse":
        raise ValueError("completed two-line control required")

    # Its checked lineage already covers the query, library, apertures and instrument.
    required_paths = (
        two_line / "candidate-scores.csv",
        holdout / "manifest.json",
        holdout / "window-comparison.npz",
        holdout / "request.snapshot.json",
        library / "full-library.manifest.json",
        library / "pixel-library.npz",
        library / "window-apertures.npz",
        library / "aperture-coverage.csv",
    )
    if any(pin(path) not in bindings for path in required_paths):
        raise ValueError("query and library must be those bound by the two-line control")
    coverage = _rows(library / "aperture-coverage.csv")
    if Counter(row["geometric_coverage"] for row in coverage) != {"full": 9, "outside": 1} or any(
        (int(row["pixel_count"]) > 0) != (row["geometric_coverage"] == "full") for row in coverage
    ):
        raise ValueError("the nine covered apertures must be complete")

    request = PopulationSpectrumRequest.model_validate(read_json(holdout / "request.snapshot.json"))
    model = request.instrument.to_model()
    pixels = model.pixel_centers_m
    with (
        np.load(holdout / "window-comparison.npz", allow_pickle=False) as obs,
        np.load(library / "pixel-library.npz", allow_pickle=False) as templates,
        np.load(library / "window-apertures.npz", allow_pickle=False) as apertures,
    ):
        if (
            any(
                not np.array_equal(data["pixel_centers_m"], pixels)
                for data in (obs, templates, apertures)
            )
            or tuple(obs["onset_policies"]) != POLICIES
        ):
            raise ValueError("shared exact pixel axis and ordered policies required")
        ids = tuple(templates["candidate_ids"].tolist())
        rates = templates["source_rate_counts_s"]
        observations = obs["query_counts"]
        mask = apertures["covered_ten_line_mask"]
        pair = apertures["covered_two_line_mask"]
    if (
        pair.dtype != bool
        or mask.dtype != bool
        or pair.shape != pixels.shape
        or mask.shape != pixels.shape
        or not np.all(~pair | mask)
        or int(mask.sum()) != sum(int(row["pixel_count"]) for row in coverage)
    ):
        raise ValueError("complete covered mask must contain the original two-line pixels")

    old_rows = _rows(two_line / "candidate-scores.csv")
    old_scores = {row["candidate_id"]: row for row in old_rows}
    if len(ids) != 1080 or len(old_rows) != len(old_scores) or set(ids) != set(old_scores):
        raise ValueError("same 1080 candidate identities required")
    all_scores, temperature_rows = [], []
    usable = {}
    for policy, counts in zip(POLICIES, observations, strict=True):
        indices = [i for i, cid in enumerate(ids) if old_scores[cid]["onset_policy"] == policy]
        if len(indices) != 540:
            raise ValueError("540 candidates for each onset policy required")
        rank = rank_multiexposure_counts(
            counts[None, :],
            [model.exposure_s],
            rates[indices],
            tuple(ids[i] for i in indices),
            model,
            mask,
        )
        usable[policy] = rank.unique_usable_pixels
        scores = []
        for fit in rank.candidates:
            old = old_scores[fit.candidate_id]
            scores.append(
                dict(
                    candidate_id=fit.candidate_id,
                    onset_policy=policy,
                    temperature_eV=float(old["temperature_eV"]),
                    density_m3=float(old["density_m3"]),
                    beta_1s4=float(old["beta_1s4"]),
                    beta_1s2=float(old["beta_1s2"]),
                    in_fixed_group=old["in_fixed_group"] == "True",
                    two_line_candidate_rank=int(old["rank"]),
                    two_line_weighted_sse=float(old["weighted_sse"]),
                    two_line_brightness_scale=float(old["brightness_scale"]),
                    nine_line_candidate_rank=fit.rank,
                    nine_line_weighted_sse=fit.weighted_sse,
                    nine_line_brightness_scale=fit.brightness_scale,
                    nine_line_saturation_limited=fit.saturation_limited,
                )
            )
        all_scores.extend(scores)
        for scope, rows in candidate_groups(scores).items():
            first_by_te = {}
            for row in rows:
                first_by_te.setdefault(row["temperature_eV"], row)
            if set(first_by_te) != set(TEMPERATURES):
                raise ValueError("all five temperature nodes required in each comparison")
            for rank_num, row in enumerate(first_by_te.values(), 1):
                temperature_rows.append(
                    dict(
                        row,
                        candidate_group=scope,
                        temperature_rank=rank_num,
                        delta_weighted_sse=(
                            row["nine_line_weighted_sse"] - rows[0]["nine_line_weighted_sse"]
                        ),
                    )
                )

    bindings.append(pin(Path(__file__)))
    root.mkdir(parents=True, exist_ok=False)
    _csv(root / "candidate-scores.csv", all_scores)
    _csv(root / "temperature-rankings.csv", temperature_rows)
    manifest = dict(
        status="completed",
        method="saved_nine_line_mean_control_same_policy_weighted_sse",
        source_review_status=previous["source_review_status"],
        source_bindings=bindings,
        output_hashes={path.name: pin(path)["sha256"] for path in root.iterdir()},
        detector_window_nm=previous["detector_window_nm"],
        exposure_s=model.exposure_s,
        covered_line_centers_nm=[
            float(row["center_nm"]) for row in coverage if row["geometric_coverage"] == "full"
        ],
        excluded_line_centers_nm=[
            float(row["center_nm"]) for row in coverage if row["geometric_coverage"] == "outside"
        ],
        usable_pixels=usable,
        candidate_fits=len(all_scores),
        retrieval_calls=len(POLICIES),
        new_rate_averages=0,
        population_solves=0,
        line_response_forwards=0,
        random_noise_frames=0,
    )
    manifest["content_sha256"] = digest(manifest)
    atomic_json(root / "manifest.json", manifest)
    print(f"Saved {len(all_scores)} paired candidate scores and {len(temperature_rows)} summaries.")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("two_line", type=Path)
    parser.add_argument("holdout", type=Path)
    parser.add_argument("library", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    compare(args.two_line, args.holdout, args.library, args.output)
