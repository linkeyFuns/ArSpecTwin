"""Rank the saved off-grid mean controls on a window with complete two-line coverage."""

import argparse
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.infer.m2_multiexposure_library import rank_multiexposure_counts
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_population_spectrum_checked import PopulationSpectrumRequest
from workflows.build_m2_ngfsrdw_comparison import _csv, _rows
from workflows.build_m2_te2p5_holdout import POLICIES, ROOT, TEMPERATURES, checked_parent
from workflows.retrieve_m2_simulation_demo import checked_library


def retrieve(holdout: Path, library: Path, output: Path) -> dict[str, Any]:
    for path in (holdout, library, output):
        no_links(path.absolute())
    holdout, library, root = (path.resolve() for path in (holdout, library, output))
    safe_output(root, [holdout, library])
    if any(list(parent.glob("*.manifest.json")) for parent in root.parents):
        raise ValueError("output inside frozen artifacts forbidden")

    lib, library_sources = checked_library(library)
    if (
        lib.get("method") != "saved_line_radiances_times_saved_window_basis"
        or lib.get("original_two_line_fully_covered") is not True
    ):
        raise ValueError(
            "registered window library with complete original two-line coverage required"
        )
    query, query_sources = checked_parent(holdout, "manifest.json")
    if (
        query.get("method") != "same_window_fixed_ne_beta_analytic_brightness"
        or pin(holdout / "manifest.json") not in lib["source_bindings"]
    ):
        raise ValueError("library must bind this specific completed window holdout")
    spec = read_json(library / "request.snapshot.json")["spectrum_request"]
    request = PopulationSpectrumRequest.model_validate(spec)
    if request != PopulationSpectrumRequest.model_validate(
        read_json(holdout / "request.snapshot.json")
    ):
        raise ValueError("holdout and library must use the same instrument and forward contract")
    model = request.instrument.to_model()
    pixels = model.pixel_centers_m
    with (
        np.load(holdout / "window-comparison.npz", allow_pickle=False) as obs,
        np.load(library / "pixel-library.npz", allow_pickle=False) as candidates,
        np.load(library / "window-apertures.npz", allow_pickle=False) as apertures,
    ):
        if (
            any(
                not np.array_equal(table["pixel_centers_m"], pixels)
                for table in (obs, candidates, apertures)
            )
            or tuple(obs["onset_policies"]) != POLICIES
        ):
            raise ValueError("registered query, candidate and aperture axes must match")
        observations = obs["query_counts"]
        fixed_ids = obs["candidate_ids"]
        ids = tuple(candidates["candidate_ids"].tolist())
        rates = candidates["source_rate_counts_s"]
        mask = apertures["covered_two_line_mask"]

    labels = _rows(library / "library.csv")
    if (
        observations.shape != (len(POLICIES), len(pixels))
        or fixed_ids.shape != (len(POLICIES), len(TEMPERATURES))
        or ids != tuple(row["candidate_id"] for row in labels)
        or len(ids) != 1080
        or {row["onset_policy"] for row in labels} != set(POLICIES)
        or int(mask.sum()) != lib["covered_mask_pixels"]["covered_two_line_mask"]
    ):
        raise ValueError("holdout, mask and ordered candidate layout mismatch")
    by_id = {row["candidate_id"]: row for row in labels}
    scores, temperatures = [], []
    usable = {}
    for policy, counts, fixed in zip(POLICIES, observations, fixed_ids, strict=True):
        index = [i for i, row in enumerate(labels) if row["onset_policy"] == policy]
        selected_ids = tuple(ids[i] for i in index)
        if any(
            cid not in selected_ids
            or tuple(
                float(by_id[cid][key])
                for key in ("temperature_eV", "density_m3", "beta_1s4", "beta_1s2")
            )
            != (te, 1e16, 0.01, 0.1)
            for te, cid in zip(TEMPERATURES, fixed.tolist(), strict=True)
        ):
            raise ValueError("saved fixed candidates must match the holdout conditions")
        ranking = rank_multiexposure_counts(
            counts[None, :], [model.exposure_s], rates[index], selected_ids, model, mask
        )
        usable[policy] = ranking.unique_usable_pixels
        rows = [
            dict(by_id[fit.candidate_id], **asdict(fit), in_fixed_group=fit.candidate_id in fixed)
            for fit in ranking.candidates
        ]
        scores.extend(rows)
        # Each fit uses the same weights and mask, so the fixed group can reuse its fit scores.
        for group, candidates_in_group in (
            ("fixed_ne_beta", [row for row in rows if row["in_fixed_group"]]),
            ("free_ne_beta", rows),
        ):
            best_by_te = {}
            for row in candidates_in_group:
                best_by_te.setdefault(float(row["temperature_eV"]), row)
            if set(best_by_te) != set(TEMPERATURES):
                raise ValueError("all five temperature nodes required in each comparison")
            best_score = candidates_in_group[0]["weighted_sse"]
            for temperature_rank, row in enumerate(best_by_te.values(), 1):
                temperatures.append(
                    dict(
                        row,
                        candidate_group=group,
                        temperature_rank=temperature_rank,
                        delta_weighted_sse=row["weighted_sse"] - best_score,
                    )
                )

    bindings = merge_sources(
        [
            *query_sources,
            *library_sources,
            pin(Path(__file__)),
            pin(ROOT / "src/arspectwin/infer/m2_multiexposure_library.py"),
            pin(ROOT / "src/arspectwin/infer/m1_counts.py"),
        ]
    )
    parallel_check(bindings)
    root.mkdir(parents=True, exist_ok=False)
    _csv(root / "candidate-scores.csv", scores)
    _csv(root / "temperature-rankings.csv", temperatures)
    manifest = dict(
        status="completed",
        method="saved_two_line_mean_control_same_policy_weighted_sse",
        source_review_status=query["source_review_status"],
        source_bindings=bindings,
        output_hashes={path.name: pin(path)["sha256"] for path in root.iterdir()},
        detector_window_nm=[
            request.instrument.wavelength_min_nm,
            request.instrument.wavelength_max_nm,
        ],
        exposure_s=model.exposure_s,
        usable_pixels=usable,
        candidate_fits=len(scores),
        retrieval_calls=len(POLICIES),
        window_pixels=len(pixels),
        new_rate_averages=0,
        population_solves=0,
        line_response_forwards=0,
        random_noise_frames=0,
    )
    manifest["content_sha256"] = digest(manifest)
    atomic_json(root / "manifest.json", manifest)
    print(f"Saved {len(scores)} fits and {len(temperatures)} temperature summaries.")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("holdout", type=Path)
    parser.add_argument("library", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    retrieve(args.holdout, args.library, args.output)
