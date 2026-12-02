"""Exposure scaling and inherited detector behavior on saved expectations."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from tests.test_adjacent_pixel_preview import model
from workflows.build_m2_adjacent_exposure_scan import build, scale_mean
from workflows.build_m2_adjacent_pixel_preview import compare_counts


def test_exposure_scales_dark_and_signal_but_not_read_noise():
    m = model()
    means = np.full((2, 1800), 10.02)
    scaled = scale_mean(means, 0.1, 1.0)
    np.testing.assert_allclose(scaled, 100.2)
    assert replace(m, exposure_s=1.0).read_noise_std_counts == 3
    assert np.array_equal(means, scale_mean(means, 0.1, 0.1))
    for exposure in [0, -1, np.nan, np.inf]:
        with pytest.raises(ValueError):
            scale_mean(means, 0.1, exposure)
    with pytest.raises(ValueError):
        scale_mean(np.array([[np.nan]]), 0.1, 1)


def test_longer_exposure_can_remove_saturated_pixels():
    m = model()
    means = np.full((2, 1800), 10000.0)
    masks = {"two_lines": np.ones(1800, dtype=bool), "ten_lines": np.ones(1800, dtype=bool)}
    short = compare_counts(*means, m, masks)
    long = compare_counts(*scale_mean(means, 0.1, 1), replace(m, exposure_s=1), masks)
    assert all(row["status"] == "compared" for row in short)
    assert all(row["status"] == "no_usable_pixels" for row in long)


@pytest.mark.local_reports
def test_saved_baseline_metrics_reproduce():
    import csv
    import json

    from arspectwin.simulate.m2_population_spectrum_checked import PopulationSpectrumRequest

    parent = (
        Path(__file__).resolve().parents[1] / "reports/m2_adjacent_pixel_preview_20261023_v0.1.0"
    )
    request = json.loads((parent / "request.snapshot.json").read_text(encoding="utf-8"))
    m = PopulationSpectrumRequest.model_validate(request["spectrum_request"]).instrument.to_model()
    with np.load(parent / "pixel-preview.npz", allow_pickle=False) as saved:
        ids = {int(s): i for i, s in enumerate(saved["sample_ids"])}
        masks = {"two_lines": saved["two_line_mask"], "ten_lines": saved["ten_line_mask"]}
        with (parent / "pixel-comparisons.csv").open(encoding="utf-8") as stream:
            for expected in csv.DictReader(stream):
                q = saved["expected"][ids[int(expected["query_sample_id"])]]
                a = saved["expected"][ids[int(expected["alternative_sample_id"])]]
                scaled = scale_mean(np.stack([q, a]), m.exposure_s, m.exposure_s)
                actual = next(
                    r
                    for r in compare_counts(*scaled, m, masks)
                    if r["feature_set"] == expected["feature_set"]
                )
                assert actual["distance_fixed_variance"] == pytest.approx(
                    float(expected["distance_fixed_variance"]), rel=1e-12
                )


def test_scan_refuses_existing_output(tmp_path: Path):
    with pytest.raises(FileExistsError):
        build(tmp_path)
