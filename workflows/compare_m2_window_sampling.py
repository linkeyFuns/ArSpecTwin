"""Summarize fixed-band sampling changes from saved M2 retrievals."""

import argparse
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from workflows.build_m2_ngfsrdw_comparison import _csv, _rows
from workflows.build_m2_te2p5_holdout import POLICIES, TEMPERATURES, checked_parent
from workflows.build_m2_window_library import MASK_RULE


def _registered(manifest: dict[str, Any], key: str, bindings: list[dict[str, Any]]) -> Path:
    record = manifest[key]
    path = Path(record["path"])
    no_links(path)
    if record not in bindings or pin(path) != record:
        raise ValueError(f"{key} must be bound by the completed retrieval")
    return path


def compare(runs: list[Path], output: Path) -> dict[str, Any]:
    if len(runs) < 2:
        raise ValueError("provide at least two sampling grids, baseline first")
    for path in (*runs, output):
        no_links(path.absolute())
    runs = [path.resolve() for path in runs]
    root = output.resolve()
    safe_output(root, runs)
    if any(
        (parent / "manifest.json").is_file() or any(parent.glob("*.manifest.json"))
        for parent in root.parents
    ):
        raise ValueError("output inside a frozen artifact is forbidden")

    grids: set[int] = set()
    sources = [pin(Path(__file__))]
    rows = []
    baseline_gaps: dict[str, float] = {}
    for root_index, run in enumerate(runs):
        manifest, bindings = checked_parent(run, "manifest.json")
        if (
            manifest.get("method") != "instrument_window_expected_counts_same_policy_weighted_sse"
            or not {"temperature-rankings.csv", "scoring-inputs.npz"}
            <= set(manifest["output_hashes"])
            or pin(MASK_RULE) not in bindings
        ):
            raise ValueError(
                "completed instrument-window retrieval with a registered mask required"
            )
        window = _registered(manifest, "input_window", bindings)
        library = _registered(manifest, "candidate_library", bindings)
        safe_output(root, [window.parent, library.parent])
        if pin(window.with_name("instrument.json")) not in bindings:
            raise ValueError("saved instrument must be bound by the retrieval")
        instrument = read_json(window.with_name("instrument.json"))
        samples = instrument.pop("pixel_count")
        if samples in grids or samples != manifest["window_pixels"]:
            raise ValueError("each retrieval must have a distinct registered pixel count")
        grids.add(samples)
        forward_sources = sorted(
            (entry["path"], entry["sha256"]) for entry in read_json(window)["source_bindings"]
        )
        library_labels = pin(library.with_name("library.csv"))
        if library_labels not in bindings:
            raise ValueError("candidate labels must be bound by the retrieval")
        anchor = (
            instrument,
            forward_sources,
            library_labels["sha256"],
            manifest["aperture_mask_field"],
            manifest["source_review_status"],
        )
        if root_index == 0:
            baseline_anchor = anchor
        elif anchor != baseline_anchor:
            raise ValueError(
                "fixed band, instrument, case sources, candidate labels and aperture rule required"
            )
        sources.extend(bindings)

        rankings = _rows(run / "temperature-rankings.csv")
        pitch = (instrument["wavelength_max_nm"] - instrument["wavelength_min_nm"]) / samples
        dark = instrument["exposure_s"] * instrument["dark_rate_counts_s"]
        with np.load(run / "scoring-inputs.npz", allow_pickle=False) as data:
            frames, usable = data["expected_linear_counts"], data["usable_masks"]
            if (
                tuple(data["onset_policies"]) != POLICIES
                or frames.shape != (len(POLICIES), samples)
                or usable.shape != frames.shape
                or usable.dtype != bool
            ):
                raise ValueError("scoring arrays must match the saved grid and policies")
        for j, policy in enumerate(POLICIES):
            order = sorted(
                (record for record in rankings if record["onset_policy"] == policy),
                key=lambda record: int(record["temperature_rank"]),
            )
            best = {float(record["temperature_eV"]): record for record in order}
            if len(order) != len(TEMPERATURES) or set(best) != set(TEMPERATURES):
                raise ValueError("expected all five temperature ranks for each policy")
            pixels_used = int(usable[j].sum())
            if pixels_used != manifest["usable_pixels"][policy]:
                raise ValueError("usable pixel count differs from the retrieval manifest")
            sse_2, sse_3 = (float(best[t]["weighted_sse"]) for t in (2.0, 3.0))
            gap = sse_3 - sse_2
            if root_index == 0:
                baseline_gaps[policy] = gap
            rows.append(
                dict(
                    pixel_count=samples,
                    pixel_pitch_nm=pitch,
                    onset_policy=policy,
                    temperature_order_eV=" ".join(f"{te:g}" for te in best),
                    usable_pixels=pixels_used,
                    candidate_2_eV=best[2.0]["candidate_id"],
                    candidate_3_eV=best[3.0]["candidate_id"],
                    weighted_sse_2_eV=sse_2,
                    weighted_sse_3_eV=sse_3,
                    sse_3_minus_2=gap,
                    change_from_baseline=gap - baseline_gaps[policy],
                    full_window_source_counts=float((frames[j] - dark).sum()),
                    scored_source_counts=float((frames[j][usable[j]] - dark).sum()),
                )
            )

    root.mkdir(parents=True, exist_ok=False)
    table = root / "sampling-summary.csv"
    _csv(table, rows)
    result = dict(
        status="completed",
        method="fixed_band_saved_retrieval_sampling_comparison",
        source_review_status=baseline_anchor[-1],
        source_bindings=merge_sources(sources),
        output_hashes={table.name: pin(table)["sha256"]},
        baseline=pin(runs[0] / "manifest.json"),
        pixel_counts=sorted(grids),
        comparison_rows=len(rows),
        new_candidate_fits=0,
    )
    result["content_sha256"] = digest(result)
    atomic_json(root / "manifest.json", result)
    print(f"Saved {len(rows)} sampling summaries.")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("runs", type=Path, nargs="+", help="Completed retrievals, baseline first.")
    args = parser.parse_args()
    compare(args.runs, args.output)
