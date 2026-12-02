"""Compare the saved 2.5 eV holdout on a verified detector window."""

import argparse
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.identifiability.deterministic_spectrum_distance import compare_saved_spectra
from arspectwin.instrument.affine_response_lines import CPU_GOLDEN_RELATIVE_L2_TOLERANCE
from arspectwin.instrument.config import GeneralSpectrometerConfig
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m2_line_response_library import (
    build_line_response_basis,
    combine_line_radiances,
)
from arspectwin.simulate.m2_population_spectrum_checked import PopulationSpectrumRequest
from workflows.build_m2_ngfsrdw_comparison import _csv, _rows
from workflows.build_m2_te2p5_holdout import (
    LIBRARY,
    POLICIES,
    QUERY,
    ROOT,
    TEMPERATURES,
    checked_parent,
    select_fixed_candidates,
)
from workflows.simulate_m2_instrument_window import detector_request


def compare(window: Path, output: Path) -> dict[str, Any]:
    no_links(output.absolute())
    root = output.resolve()
    safe_output(root, [window.resolve(), QUERY, LIBRARY])
    if any(list(parent.glob("*.manifest.json")) for parent in root.parents):
        raise ValueError("output inside frozen artifacts forbidden")

    window_manifest, window_sources = checked_parent(window, "manifest.json")
    if window_manifest.get("direct_producer") != pin(
        ROOT / "workflows/simulate_m2_instrument_window.py"
    ):
        raise ValueError("registered instrument-window producer required")
    required = {"instrument.json", *(f"{policy}.npz" for policy in POLICIES)}
    if not required <= set(window_manifest["output_hashes"]):
        raise ValueError("registered instrument and both window policies required")
    query_manifest, query_sources = checked_parent(QUERY, "te2p5.manifest.json")
    _, library_sources = checked_parent(LIBRARY, "full-library.manifest.json")
    fixed_conditions = ("temperature_eV", "electron_density_m3", "beta_1s4", "beta_1s2")
    if [query_manifest[field] for field in fixed_conditions] != [2.5, 1e16, 0.01, 0.1]:
        raise ValueError("unexpected saved holdout condition")

    query_snapshot = read_json(QUERY / "request.snapshot.json")
    query_spec = query_snapshot["spectrum_request"]
    library_spec = read_json(LIBRARY / "request.snapshot.json")["spectrum_request"]
    instrument = GeneralSpectrometerConfig.model_validate(read_json(window / "instrument.json"))
    request = detector_request(
        PopulationSpectrumRequest.model_validate(query_spec),
        instrument.wavelength_min_nm,
        instrument.wavelength_max_nm,
        instrument.pixel_count,
    )
    if request.instrument != instrument:
        raise ValueError(
            "window must match the holdout optics with only its pixel geometry changed"
        )

    atomic_path = Path(query_snapshot["atomic_path"])
    basis = build_line_response_basis(load_atomic_snapshot(atomic_path).snapshot, request)
    dark = instrument.exposure_s * instrument.dark_rate_counts_s
    checks = []
    # Independent full-forward spectra from the wall-return case test only the instrument basis.
    for policy in POLICIES:
        with np.load(window / f"{policy}.npz", allow_pickle=False) as saved:
            if not np.array_equal(saved["pixel_center_wavelength_nm"], basis.pixel_centers_m * 1e9):
                raise ValueError("window and new basis pixel axes differ")
            reference = saved["expected_linear_counts"]
            counts = (
                combine_line_radiances(saved["line_radiance"][None, :], basis)[0]
                * instrument.exposure_s
                + dark
            )
            error = float(np.linalg.norm(counts - reference) / np.linalg.norm(reference))
            if not np.isfinite(error) or error > CPU_GOLDEN_RELATIVE_L2_TOLERANCE:
                raise ValueError("new basis differs from saved full forward beyond CPU tolerance")
            checks.append(dict(onset_policy=policy, relative_L2=error))

    with (
        np.load(QUERY / "spectra.npz", allow_pickle=False) as query,
        np.load(LIBRARY / "pixel-library.npz", allow_pickle=False) as library,
        np.load(LIBRARY / "line-basis.npz", allow_pickle=False) as old_basis,
    ):
        if (
            tuple(query["onset_policies"]) != POLICIES
            or tuple(query["transition_ids"]) != basis.transition_ids
            or tuple(old_basis["transition_ids"]) != basis.transition_ids
        ):
            raise ValueError("saved query and library branch orders must match the new basis")
        indices = select_fixed_candidates(
            _rows(LIBRARY / "library.csv"),
            library["candidate_ids"].tolist(),
            query_spec,
            library_spec,
        )
        query_counts = (
            combine_line_radiances(query["line_radiance_W_m2_sr"], basis) * instrument.exposure_s
            + dark
        )
        ids = library["candidate_ids"][indices]
        radiances = library["line_radiance_W_m2_sr"][indices]
        candidate_rates = combine_line_radiances(
            radiances.reshape(-1, len(basis.transition_ids)), basis
        )
        candidate_counts = (
            candidate_rates.reshape(ids.shape + (instrument.pixel_count,)) * instrument.exposure_s
            + dark
        )

    scores = []
    for p, policy in enumerate(POLICIES):
        distances = [
            compare_saved_spectra(query_counts[p], candidate, dark_counts=dark)
            for candidate in candidate_counts[p]
        ]
        for mode in ("fixed", "profiled"):
            order = sorted(
                range(len(distances)),
                key=lambda t: (getattr(distances[t], mode + "_sse"), str(ids[p, t])),
            )
            for rank, t in enumerate(order, 1):
                result = distances[t]
                scores.append(
                    dict(
                        onset_policy=policy,
                        mode=mode,
                        candidate_id=str(ids[p, t]),
                        temperature_eV=TEMPERATURES[t],
                        brightness_scale=1.0 if mode == "fixed" else result.brightness_scale,
                        raw_sse=getattr(result, mode + "_sse"),
                        relative_l2=getattr(result, mode + "_relative_l2"),
                        rank=rank,
                    )
                )

    bindings = merge_sources(
        [
            *window_sources,
            *query_sources,
            *library_sources,
            pin(atomic_path),
            pin(Path(__file__)),
            pin(ROOT / "src/arspectwin/simulate/m2_line_response_library.py"),
            pin(ROOT / "src/arspectwin/identifiability/deterministic_spectrum_distance.py"),
        ]
    )
    parallel_check(bindings)
    root.mkdir(parents=True, exist_ok=False)
    atomic_json(root / "request.snapshot.json", request.model_dump(mode="json"))
    _csv(root / "scores.csv", scores)
    _csv(root / "basis-validation.csv", checks)
    np.savez_compressed(
        root / "window-comparison.npz",
        pixel_centers_m=basis.pixel_centers_m,
        transition_ids=np.array(basis.transition_ids),
        source_count_rate_per_radiance=basis.source_count_rate_per_radiance,
        profile_integral_errors=basis.profile_integral_errors,
        onset_policies=np.array(POLICIES),
        query_counts=query_counts,
        candidate_ids=ids,
        candidate_counts=candidate_counts,
    )
    manifest = dict(
        status="completed",
        method="same_window_fixed_ne_beta_analytic_brightness",
        source_review_status=query_manifest["source_review_status"],
        source_bindings=bindings,
        validation_reference=pin(window / "manifest.json"),
        output_hashes={path.name: pin(path)["sha256"] for path in root.iterdir()},
        line_response_forwards=len(basis.transition_ids),
        analytic_brightness_projections=len(POLICIES) * len(TEMPERATURES),
        sse_unit="counts^2",
        dark_counts_per_pixel=dark,
        new_rate_averages=0,
        population_solves=0,
        full_spectrum_forwards=0,
        random_noise_frames=0,
    )
    manifest["content_sha256"] = digest(manifest)
    atomic_json(root / "manifest.json", manifest)
    print(f"Saved {len(scores)} deterministic scores on {instrument.pixel_count} pixels.")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("window", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    compare(args.window, args.output)
