"""Compare saved detector windows on an exactly aligned common pixel band."""

import json
from pathlib import Path

import numpy as np

from arspectwin.instrument.config import GeneralSpectrometerConfig
from arspectwin.learn.m1_frozen_predictor import merge_sources, pin, read_json
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.simulate.m2_population_spectrum_checked import PopulationSpectrumRequest
from workflows.build_m2_te2p5_holdout import checked_parent

OLD = Path("reports/m2_return_self_describing_3pct_20261119_v0.1.0")
NEW = Path("reports/m2_instrument_window_700_900_20261119_v0.1.0")
BASE = Path("reports/m2_te2p5_forward_20261025_v0.1.1")
OUT = Path("reports/m2_aligned_band_comparison_20261119_v0.1.0")


def common_band(edges_a, edges_b):
    a, b = np.asarray(edges_a, dtype=float), np.asarray(edges_b, dtype=float)
    if any(
        x.ndim != 1 or x.size < 2 or not np.isfinite(x).all() or np.any(np.diff(x) <= 0)
        for x in (a, b)
    ):
        raise ValueError("finite strictly increasing pixel edges required")
    # Absolute tolerance is in nm and only absorbs floating-point coordinate representation.
    tolerance_nm = 1e-9
    matches = []
    for j, value in enumerate(b):
        pos = int(np.searchsorted(a, value))
        candidates = [i for i in (pos - 1, pos) if 0 <= i < len(a)]
        if candidates:
            i = min(candidates, key=lambda k: abs(a[k] - value))
            if abs(a[i] - value) <= tolerance_nm:
                matches.append((i, j))
    if len(matches) < 2:
        raise ValueError("at least two shared pixel boundaries required")
    return matches[0], matches[-1]


def sum_signal(counts, start, stop, dark_per_pixel):
    values = np.asarray(counts, dtype=float)
    if (
        values.ndim != 1
        or not np.isfinite(values).all()
        or not 0 <= start < stop <= len(values)
        or not np.isfinite(dark_per_pixel)
        or dark_per_pixel < 0
    ):
        raise ValueError("invalid pixel counts, band or dark expectation")
    return float(np.sum(values[start:stop] - dark_per_pixel))


def main():
    sources = []
    new_manifest = None
    for directory, name in (
        (OLD, "manifest.json"),
        (NEW, "manifest.json"),
        (BASE, "te2p5.manifest.json"),
    ):
        manifest, bindings = checked_parent(directory, name)
        if directory == NEW:
            new_manifest = manifest
        sources.extend(bindings)
    spec = read_json(BASE / "request.snapshot.json")
    original = PopulationSpectrumRequest.model_validate(spec["spectrum_request"]).instrument
    updated = GeneralSpectrometerConfig.model_validate(read_json(NEW / "instrument.json"))
    ignore = {"wavelength_min_nm", "wavelength_max_nm", "pixel_count"}
    a, b = original.model_dump(mode="json"), updated.model_dump(mode="json")
    if {k: v for k, v in a.items() if k not in ignore} != {
        k: v for k, v in b.items() if k not in ignore
    }:
        raise ValueError("non-geometric instrument parameters differ")
    if original.bad_pixel_indices:
        raise ValueError("bad pixels are unsupported in this comparison")
    if new_manifest is None or pin(OLD / "manifest.json") not in new_manifest["source_bindings"]:
        raise ValueError("saved source manifest not present")
    old_edges, new_edges = (
        original.to_model().pixel_edges_m * 1e9,
        updated.to_model().pixel_edges_m * 1e9,
    )
    (i0, j0), (i1, j1) = common_band(old_edges, new_edges)
    dark = original.dark_rate_counts_s * original.exposure_s
    rows = []
    for policy in ("zero_onset", "clipped_table"):
        with (
            np.load(OLD / f"{policy}.npz", allow_pickle=False) as old,
            np.load(NEW / f"{policy}.npz", allow_pickle=False) as new,
        ):
            if (
                old["expected_linear_counts"].size != original.pixel_count
                or new["expected_linear_counts"].size != updated.pixel_count
            ):
                raise ValueError("pixel count mismatch")
            old_sum = sum_signal(old["expected_linear_counts"], i0, i1, dark)
            new_sum = sum_signal(new["expected_linear_counts"], j0, j1, dark)
            rows.append(
                dict(
                    policy=policy,
                    old_signal=old_sum,
                    new_signal=new_sum,
                    absolute_difference=new_sum - old_sum,
                    relative_difference=(new_sum - old_sum) / old_sum if old_sum else None,
                )
            )
    sources = merge_sources([*sources, pin(Path(__file__))])
    parallel_check(sources)
    OUT.mkdir(parents=True, exist_ok=False)
    result = dict(
        band_nm=[float(old_edges[i0]), float(old_edges[i1])],
        old_pixel_slice=[i0, i1],
        new_pixel_slice=[j0, j1],
        dark_counts_per_pixel=dark,
        rows=rows,
        population_solves=0,
        spectrum_forwards=0,
        rate_averages=0,
    )
    (OUT / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    (OUT / "manifest.json").write_text(
        json.dumps(dict(sources=sources, output=pin(OUT / "result.json")), indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
