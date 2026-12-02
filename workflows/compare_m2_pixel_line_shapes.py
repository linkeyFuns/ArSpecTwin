"""Compare sampled line shapes for two saved detector pixelizations."""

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
OUT = Path("reports/m2_pixel_line_shapes_20261119_v0.1.0")
LINES = (750.3869, 763.5106, 811.5311, 842.4648)


def sampled_profile(centers, counts, width_nm, dark, line_nm, half_window_nm=0.4):
    centers, counts = np.asarray(centers, float), np.asarray(counts, float)
    if (
        centers.ndim != 1
        or counts.shape != centers.shape
        or not np.isfinite(centers).all()
        or not np.isfinite(counts).all()
        or np.any(np.diff(centers) <= 0)
        or not np.isfinite([width_nm, dark, line_nm, half_window_nm]).all()
        or width_nm <= 0
        or half_window_nm <= 0
        or dark < 0
    ):
        raise ValueError("invalid sampled profile input")
    selected = np.abs(centers - line_nm) <= half_window_nm
    x, y = centers[selected], (counts[selected] - dark) / width_nm
    if x.size < 3:
        raise ValueError("insufficient pixels in window")
    peak = int(np.argmax(y))
    if peak == 0 or peak == len(y) - 1 or y[peak] <= 0:
        raise ValueError("peak not interior or not positive")
    half = y[peak] / 2
    left = next((i for i in range(peak - 1, -1, -1) if y[i] <= half), None)
    right = next((i for i in range(peak + 1, len(y)) if y[i] <= half), None)
    if left is None or right is None:
        raise ValueError("half-height crossing not contained in window")
    lo = x[left] + (half - y[left]) * (x[left + 1] - x[left]) / (y[left + 1] - y[left])
    hi = x[right - 1] + (half - y[right - 1]) * (x[right] - x[right - 1]) / (
        y[right] - y[right - 1]
    )
    return dict(
        peak_wavelength_nm=float(x[peak]),
        peak_counts_per_nm=float(y[peak]),
        sampled_fwhm_nm=float(hi - lo),
    )


def main():
    sources = []
    new_manifest = None
    for root, name in (
        (OLD, "manifest.json"),
        (NEW, "manifest.json"),
        (BASE, "te2p5.manifest.json"),
    ):
        manifest, bindings = checked_parent(root, name)
        if root == NEW:
            new_manifest = manifest
        sources.extend(bindings)
    if new_manifest is None or pin(OLD / "manifest.json") not in new_manifest["source_bindings"]:
        raise ValueError("window result is not bound to expected population")
    original = PopulationSpectrumRequest.model_validate(
        read_json(BASE / "request.snapshot.json")["spectrum_request"]
    ).instrument
    updated = GeneralSpectrometerConfig.model_validate(read_json(NEW / "instrument.json"))
    ignored = {"wavelength_min_nm", "wavelength_max_nm", "pixel_count"}
    if {k: v for k, v in original.model_dump(mode="json").items() if k not in ignored} != {
        k: v for k, v in updated.model_dump(mode="json").items() if k not in ignored
    }:
        raise ValueError("non-geometric instrument settings differ")
    dark = original.dark_rate_counts_s * original.exposure_s
    rows = []
    for policy in ("zero_onset", "clipped_table"):
        for label, root, config in (("original", OLD, original), ("window", NEW, updated)):
            model = config.to_model()
            widths = np.diff(model.pixel_edges_m) * 1e9
            if not np.allclose(widths, widths[0], rtol=1e-11, atol=1e-12):
                raise ValueError("uniform pixel widths required")
            with np.load(root / f"{policy}.npz", allow_pickle=False) as data:
                centers = model.pixel_centers_m * 1e9
                if not np.array_equal(centers, data["pixel_center_wavelength_nm"]):
                    raise ValueError("saved pixel axis differs from instrument")
                for line in LINES:
                    rows.append(
                        dict(
                            policy=policy,
                            detector=label,
                            reference_wavelength_nm=line,
                            pixel_width_nm=float(widths[0]),
                            **sampled_profile(
                                centers,
                                data["expected_linear_counts"],
                                float(widths[0]),
                                dark,
                                line,
                            ),
                        )
                    )
    sources = merge_sources([*sources, pin(Path(__file__))])
    parallel_check(sources)
    OUT.mkdir(parents=True, exist_ok=False)
    (OUT / "result.json").write_text(
        json.dumps(dict(half_window_nm=0.4, dark_counts_per_pixel=dark, rows=rows), indent=2)
        + "\n",
        encoding="utf-8",
    )
    (OUT / "manifest.json").write_text(
        json.dumps(
            dict(
                sources=sources,
                output=pin(OUT / "result.json"),
                population_solves=0,
                spectrum_forwards=0,
                rate_averages=0,
            ),
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    for row in rows:
        print(row)


if __name__ == "__main__":
    main()
