"""Compare saved spectra after shifting a fixed-width detector by half a pixel."""

import json
from pathlib import Path

import numpy as np

from arspectwin.instrument.config import GeneralSpectrometerConfig
from arspectwin.learn.m1_frozen_predictor import merge_sources, pin, read_json
from arspectwin.platform.m2_parallel_runtime import parallel_check
from workflows.build_m2_te2p5_holdout import checked_parent
from workflows.compare_m2_pixel_line_shapes import LINES, sampled_profile

PARENT = Path("reports/m2_return_self_describing_3pct_20261119_v0.1.0")
UNSHIFTED = Path("reports/m2_instrument_window_700_900_20261119_v0.1.0")
SHIFTED = Path("reports/m2_instrument_phase_half_20261119_v0.1.0")
OUT = Path("reports/m2_pixel_phase_comparison_20261119_v0.1.0")


def validate_phase(base, shifted):
    ignore = {"wavelength_min_nm", "wavelength_max_nm"}
    before, after = base.model_dump(mode="json"), shifted.model_dump(mode="json")
    if {k: v for k, v in before.items() if k not in ignore} != {
        k: v for k, v in after.items() if k not in ignore
    }:
        raise ValueError("only detector window origin may change")
    width = (base.wavelength_max_nm - base.wavelength_min_nm) / base.pixel_count
    if not np.isclose(
        shifted.wavelength_max_nm - shifted.wavelength_min_nm,
        base.wavelength_max_nm - base.wavelength_min_nm,
        rtol=0,
        atol=1e-10,
    ):
        raise ValueError("detector span differs")
    if not np.isclose(
        shifted.wavelength_min_nm - base.wavelength_min_nm, width / 2, rtol=0, atol=1e-10
    ):
        raise ValueError("expected half-pixel shift")
    return width


def main():
    sources = []
    parent_binding = pin(PARENT / "manifest.json")
    for root in (PARENT, UNSHIFTED, SHIFTED):
        manifest, bindings = checked_parent(root, "manifest.json")
        if root != PARENT and parent_binding not in manifest["source_bindings"]:
            raise ValueError("detector result is not bound to the expected population")
        sources.extend(bindings)
    base = GeneralSpectrometerConfig.model_validate(read_json(UNSHIFTED / "instrument.json"))
    shifted = GeneralSpectrometerConfig.model_validate(read_json(SHIFTED / "instrument.json"))
    width = validate_phase(base, shifted)
    dark = base.dark_rate_counts_s * base.exposure_s
    rows = []
    for policy in ("zero_onset", "clipped_table"):
        for label, root, config in (
            ("unshifted", UNSHIFTED, base),
            ("half_pixel", SHIFTED, shifted),
        ):
            with np.load(root / f"{policy}.npz", allow_pickle=False) as d:
                centers = config.to_model().pixel_centers_m * 1e9
                if not np.array_equal(centers, d["pixel_center_wavelength_nm"]):
                    raise ValueError("saved axis differs from configuration")
                for line in LINES:
                    rows.append(
                        dict(
                            policy=policy,
                            phase=label,
                            reference_wavelength_nm=line,
                            **sampled_profile(
                                centers, d["expected_linear_counts"], width, dark, line
                            ),
                        )
                    )
    sources = merge_sources(
        [*sources, pin(Path(__file__)), pin(Path("workflows/compare_m2_pixel_line_shapes.py"))]
    )
    parallel_check(sources)
    OUT.mkdir(parents=True, exist_ok=False)
    result = dict(
        pixel_width_nm=width,
        shift_nm=width / 2,
        half_window_nm=0.4,
        rows=rows,
        rate_averages=0,
        population_solves=0,
        spectrum_forwards=0,
    )
    (OUT / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    (OUT / "manifest.json").write_text(
        json.dumps(dict(sources=sources, output=pin(OUT / "result.json")), indent=2) + "\n",
        encoding="utf-8",
    )
    for r in rows:
        if r["reference_wavelength_nm"] == 811.5311:
            print(r)


if __name__ == "__main__":
    main()
