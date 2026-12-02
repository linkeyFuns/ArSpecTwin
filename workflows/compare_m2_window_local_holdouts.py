"""Project saved 2.25/2.75 eV line radiances and score registered window masks."""

import argparse
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.infer.m2_multiexposure_library import rank_multiexposure_counts
from arspectwin.instrument.affine_response_lines import CPU_GOLDEN_RELATIVE_L2_TOLERANCE
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_line_response_library import LineResponseBasis, combine_line_radiances
from arspectwin.simulate.m2_population_spectrum_checked import PopulationSpectrumRequest
from workflows.build_m2_ngfsrdw_comparison import _csv, _rows
from workflows.build_m2_te2p5_holdout import LIBRARY, POLICIES, QUERY, TEMPERATURES, checked_parent
from workflows.compare_m2_window_nine_line import candidate_groups
from workflows.simulate_m2_instrument_window import detector_request

LOCAL_TEMPERATURES = (2.25, 2.75)
APERTURE_SETS = ("two_line", "plus_810", "plus_842", "plus_both", "nine_line")


def _basis(data: Any) -> LineResponseBasis:
    return LineResponseBasis(
        tuple(data["transition_ids"].tolist()),
        data["pixel_centers_m"],
        data["source_count_rate_per_radiance"],
        data["profile_integral_errors"],
    )


def compare(
    nodes: Path, additions: Path, holdout: Path, library: Path, output: Path
) -> dict[str, Any]:
    protected = (nodes, additions, holdout, library)
    for path in (*protected, output):
        no_links(path.absolute())
    root = output.resolve()
    safe_output(root, [path.resolve() for path in protected])
    if any(list(parent.glob("*.manifest.json")) for parent in root.parents):
        raise ValueError("output inside frozen artifacts forbidden")

    control, control_sources = checked_parent(additions, "manifest.json")
    node_manifest, node_sources = checked_parent(nodes, "local-nodes.manifest.json")
    if control["method"] != "saved_window_aperture_additions_mean_control":
        raise ValueError("completed aperture comparison required")
    native_path = QUERY / "request.snapshot.json"
    original_basis_path = LIBRARY / "line-basis.npz"
    required_paths = (
        additions / "aperture-masks.npz",
        holdout / "request.snapshot.json",
        holdout / "window-comparison.npz",
        library / "library.csv",
        library / "pixel-library.npz",
        original_basis_path,
        native_path,
    )
    if any(pin(path) not in control_sources for path in required_paths):
        raise ValueError("same registered window, library and source settings required")
    if not {"nodes.npz", "request.snapshot.json"} <= set(node_manifest["output_hashes"]):
        raise ValueError("node arrays and request must be declared outputs")

    native_spec = read_json(native_path)
    node_spec = read_json(nodes / "request.snapshot.json")
    native_request = PopulationSpectrumRequest.model_validate(native_spec["spectrum_request"])
    if (
        PopulationSpectrumRequest.model_validate(node_spec["spectrum_request"]) != native_request
        or node_spec["atomic_path"] != native_spec["atomic_path"]
        or tuple(node_spec["temperatures_eV"]) != LOCAL_TEMPERATURES
        or tuple(node_spec[key] for key in ("electron_density_m3", "beta_1s4", "beta_1s2"))
        != (1e16, 0.01, 0.1)
    ):
        raise ValueError("local nodes must match the saved control's optical and fixed CR settings")
    window = PopulationSpectrumRequest.model_validate(read_json(holdout / "request.snapshot.json"))
    instrument = window.instrument
    if window != detector_request(
        native_request,
        instrument.wavelength_min_nm,
        instrument.wavelength_max_nm,
        instrument.pixel_count,
    ):
        raise ValueError(
            "window request must differ from the native request only by pixel geometry"
        )
    model = instrument.to_model()
    with (
        np.load(nodes / "nodes.npz", allow_pickle=False) as data,
        np.load(original_basis_path, allow_pickle=False) as native,
        np.load(holdout / "window-comparison.npz", allow_pickle=False) as saved,
    ):
        basis = _basis(saved)
        original_basis = _basis(native)
        if (
            tuple(data["temperature_eV"]) != LOCAL_TEMPERATURES
            or tuple(data["onset_policies"]) != POLICIES
            or tuple(data["transition_ids"]) != basis.transition_ids
            or basis.transition_ids != original_basis.transition_ids
            or not np.array_equal(data["pixel_centers_m"], original_basis.pixel_centers_m)
            or not np.array_equal(basis.pixel_centers_m, model.pixel_centers_m)
        ):
            raise ValueError("registered temperature, policy, line and pixel axes required")
        radiance = data["line_radiance_W_m2_sr"]
        if radiance.shape != (len(LOCAL_TEMPERATURES), len(POLICIES), len(basis.transition_ids)):
            raise ValueError("one saved line vector per local temperature and policy required")
        rows = radiance.reshape(-1, len(basis.transition_ids))
        native_rate = combine_line_radiances(rows, original_basis)
        native_counts = native_rate * model.exposure_s + model.dark_rate_counts_s * model.exposure_s
        reference = data["expected_linear_counts"].reshape(native_counts.shape)
        errors = np.linalg.norm(native_counts - reference, axis=1) / np.linalg.norm(
            reference, axis=1
        )
        if not np.isfinite(errors).all() or np.any(errors > CPU_GOLDEN_RELATIVE_L2_TOLERANCE):
            raise ValueError("native projection differs from saved forward beyond CPU tolerance")
        counts = (
            combine_line_radiances(rows, basis) * model.exposure_s
            + model.dark_rate_counts_s * model.exposure_s
        ).reshape(len(LOCAL_TEMPERATURES), len(POLICIES), -1)

    with (
        np.load(library / "pixel-library.npz", allow_pickle=False) as templates,
        np.load(additions / "aperture-masks.npz", allow_pickle=False) as stored,
    ):
        if any(
            not np.array_equal(data["pixel_centers_m"], basis.pixel_centers_m)
            for data in (templates, stored)
        ):
            raise ValueError("queries, candidates and masks must share exact pixel axis")
        ids = tuple(templates["candidate_ids"].tolist())
        rates = templates["source_rate_counts_s"]
        masks = {name: stored[name] for name in APERTURE_SETS}
    if {name: int(mask.sum()) for name, mask in masks.items()} != control["selected_pixels"]:
        raise ValueError("saved aperture sizes changed")
    labels = _rows(library / "library.csv")
    if len(ids) != 1080 or ids != tuple(row["candidate_id"] for row in labels):
        raise ValueError("registered 1080 candidates in label order required")
    by_id = {row["candidate_id"]: row for row in labels}
    scores, summary, validation = [], [], []
    for i, te in enumerate(LOCAL_TEMPERATURES):
        for j, policy in enumerate(POLICIES):
            validation.append(
                dict(
                    query_temperature_eV=te,
                    onset_policy=policy,
                    native_forward_relative_l2=float(errors[i * len(POLICIES) + j]),
                )
            )
            index = [k for k, row in enumerate(labels) if row["onset_policy"] == policy]
            if len(index) != 540:
                raise ValueError("540 candidates for each onset policy required")
            selected_ids = tuple(ids[k] for k in index)
            selected_rates = rates[index]
            for name, mask in masks.items():
                ranked = rank_multiexposure_counts(
                    counts[i, j][None, :],
                    [model.exposure_s],
                    selected_rates,
                    selected_ids,
                    model,
                    mask,
                )
                block = []
                for fit in ranked.candidates:
                    row = by_id[fit.candidate_id]
                    ne, beta1, beta2 = map(
                        float, (row["density_m3"], row["beta_1s4"], row["beta_1s2"])
                    )
                    block.append(
                        dict(
                            query_temperature_eV=te,
                            aperture_set=name,
                            onset_policy=policy,
                            candidate_id=fit.candidate_id,
                            candidate_rank=fit.rank,
                            temperature_eV=float(row["temperature_eV"]),
                            density_m3=ne,
                            beta_1s4=beta1,
                            beta_1s2=beta2,
                            in_fixed_group=(ne, beta1, beta2) == (1e16, 0.01, 0.1),
                            weighted_sse=fit.weighted_sse,
                            brightness_scale=fit.brightness_scale,
                            saturation_limited=fit.saturation_limited,
                            usable_pixels=ranked.unique_usable_pixels,
                        )
                    )
                scores.extend(block)
                for scope, candidates in candidate_groups(block).items():
                    first_by_te = {}
                    for row in candidates:
                        first_by_te.setdefault(row["temperature_eV"], row)
                    if set(first_by_te) != set(TEMPERATURES):
                        raise ValueError("all five temperature nodes required in each comparison")
                    for rank, row in enumerate(first_by_te.values(), 1):
                        summary.append(
                            dict(
                                row,
                                candidate_group=scope,
                                temperature_rank=rank,
                                delta_weighted_sse=(
                                    row["weighted_sse"] - candidates[0]["weighted_sse"]
                                ),
                            )
                        )

    root.mkdir(parents=True, exist_ok=False)
    _csv(root / "candidate-scores.csv", scores)
    _csv(root / "temperature-rankings.csv", summary)
    _csv(root / "native-validation.csv", validation)
    np.savez_compressed(
        root / "query-expected-counts.npz",
        pixel_centers_m=basis.pixel_centers_m,
        query_temperatures_eV=np.array(LOCAL_TEMPERATURES),
        onset_policies=np.array(POLICIES),
        expected_linear_counts=counts,
    )
    manifest = dict(
        status="completed",
        method="saved_local_node_window_aperture_holdouts",
        source_review_status=node_manifest["source_review_status"],
        source_bindings=merge_sources([*control_sources, *node_sources, pin(Path(__file__))]),
        output_hashes={path.name: pin(path)["sha256"] for path in root.iterdir()},
        query_temperatures_eV=LOCAL_TEMPERATURES,
        selected_pixels=control["selected_pixels"],
        exposure_s=model.exposure_s,
        candidate_fits=len(scores),
        retrieval_calls=len(LOCAL_TEMPERATURES) * len(POLICIES) * len(masks),
        new_rate_averages=0,
        population_solves=0,
        line_response_forwards=0,
        random_noise_frames=0,
    )
    manifest["content_sha256"] = digest(manifest)
    atomic_json(root / "manifest.json", manifest)
    print(f"Saved {len(scores)} candidate scores and {len(summary)} temperature rows.")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("nodes", type=Path)
    parser.add_argument("additions", type=Path)
    parser.add_argument("holdout", type=Path)
    parser.add_argument("library", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    compare(args.nodes, args.additions, args.holdout, args.library, args.output)
