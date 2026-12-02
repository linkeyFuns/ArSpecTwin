"""Bound a fixed line-band signal across two nonaligned detector phases."""

import json
from pathlib import Path

import numpy as np

from arspectwin.instrument.config import GeneralSpectrometerConfig
from arspectwin.learn.m1_frozen_predictor import merge_sources, pin, read_json
from arspectwin.platform.m2_parallel_runtime import parallel_check
from workflows.build_m2_te2p5_holdout import checked_parent
from workflows.compare_m2_pixel_phase import PARENT, SHIFTED, UNSHIFTED, validate_phase

OUT = Path("reports/m2_phase_line_bands_20261119_v0.1.0")


def band_bounds(edges, counts, dark_per_pixel, low, high):
    edges, counts = np.asarray(edges, float), np.asarray(counts, float)
    if (
        edges.ndim != 1
        or counts.ndim != 1
        or len(edges) != len(counts) + 1
        or not np.isfinite(edges).all()
        or not np.isfinite(counts).all()
        or np.any(np.diff(edges) <= 0)
        or not np.isfinite([dark_per_pixel, low, high]).all()
        or dark_per_pixel < 0
        or not edges[0] <= low < high <= edges[-1]
    ):
        raise ValueError("invalid pixel geometry, counts, dark or band")
    signal = counts - dark_per_pixel
    if np.any(signal < 0):
        raise ValueError("nonnegative dark-subtracted expected signal required")
    contained = (edges[:-1] >= low) & (edges[1:] <= high)
    overlaps = (edges[1:] > low) & (edges[:-1] < high)
    return float(signal[contained].sum()), float(signal[overlaps].sum())


def main():
    sources = []
    parent_binding = pin(PARENT / "manifest.json")
    for root in (PARENT, UNSHIFTED, SHIFTED):
        manifest, bindings = checked_parent(root, "manifest.json")
        if root != PARENT and parent_binding not in manifest["source_bindings"]:
            raise ValueError("detector result is not bound to the expected population")
        sources.extend(bindings)
    configs = [
        GeneralSpectrometerConfig.model_validate(read_json(root / "instrument.json"))
        for root in (UNSHIFTED, SHIFTED)
    ]
    validate_phase(*configs)
    dark = configs[0].dark_rate_counts_s * configs[0].exposure_s
    rows = []
    for policy in ("zero_onset", "clipped_table"):
        for phase, root, config in zip(
            ("unshifted", "half_pixel"), (UNSHIFTED, SHIFTED), configs, strict=True
        ):
            model = config.to_model()
            edges = model.pixel_edges_m * 1e9
            with np.load(root / f"{policy}.npz", allow_pickle=False) as d:
                if not np.array_equal(model.pixel_centers_m * 1e9, d["pixel_center_wavelength_nm"]):
                    raise ValueError("saved pixel axis differs")
                for half in (0.2, 0.4):
                    low, high = 811.5311 - half, 811.5311 + half
                    lower, upper = band_bounds(edges, d["expected_linear_counts"], dark, low, high)
                    rows.append(
                        dict(
                            policy=policy,
                            phase=phase,
                            band_nm=[low, high],
                            lower_counts=lower,
                            upper_counts=upper,
                        )
                    )
    sources = merge_sources(
        [*sources, pin(Path(__file__)), pin(Path("workflows/compare_m2_pixel_phase.py"))]
    )
    parallel_check(sources)
    OUT.mkdir(parents=True, exist_ok=False)
    (OUT / "result.json").write_text(
        json.dumps(
            dict(
                rows=rows,
                dark_counts_per_pixel=dark,
                population_solves=0,
                rate_averages=0,
                spectrum_forwards=0,
            ),
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (OUT / "manifest.json").write_text(
        json.dumps(dict(sources=sources, output=pin(OUT / "result.json")), indent=2) + "\n",
        encoding="utf-8",
    )
    for row in rows:
        print(row)


if __name__ == "__main__":
    main()
