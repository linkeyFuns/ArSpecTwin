"""ATM-11 fixed-resource observation-design tests."""

from __future__ import annotations

import math

from scripts.run_atm11_observation_design import (
    PHOTON_BUDGET,
    _fisher_metrics,
    _line_metadata,
    evaluate_band_design,
    evaluate_line_design,
    evaluate_multiexposure,
    evaluate_ratio_design,
)


def test_line_metadata_and_fixed_photon_design() -> None:
    meta = _line_metadata()
    assert len(meta["ids"]) == 32
    assert sum(1 for species in meta["species"] if species == "ArII") == 3
    design = evaluate_line_design([0, 1], budget_mode="fixed_photon")
    assert design["rank"] == 2
    assert math.isclose(design["total_signal_counts"], PHOTON_BUDGET, rel_tol=1e-6)
    assert design["D_opt_logdet"] is not None
    assert design["relative_std_te"] is not None and design["relative_std_te"] > 0
    assert design["relative_std_ne"] is not None and design["relative_std_ne"] > 0


def test_exposure_split_and_ratio_band_metrics() -> None:
    full = evaluate_line_design(list(range(32)), budget_mode="fixed_photon")
    split = evaluate_multiexposure(list(range(32)), [0.5, 0.5], budget_mode="fixed_photon")
    assert split["D_opt_logdet"] is not None and full["D_opt_logdet"] is not None
    assert split["D_opt_logdet"] <= full["D_opt_logdet"] + 1e-9
    ratio = evaluate_ratio_design([(0, 1), (2, 1)], budget_mode="fixed_photon")
    assert ratio["rank"] >= 1
    band = evaluate_band_design([[0, 1, 2], [3, 4, 5]], budget_mode="fixed_photon")
    assert band["rank"] == 2
    assert band["channel_count"] == 2


def test_fisher_metrics_singular_and_regular() -> None:
    singular = _fisher_metrics(
        [[1.0, 0.0], [0.0, 0.0]], exposure_s=1.0, channel_count=1, total_signal_counts=10.0,
    )
    assert singular["rank"] == 1
    assert singular["D_opt_logdet"] is None
    regular = _fisher_metrics(
        [[4.0, 0.0], [0.0, 1.0]], exposure_s=1.0, channel_count=2, total_signal_counts=10.0,
    )
    assert regular["rank"] == 2
    assert math.isclose(regular["D_opt_logdet"], math.log(4.0), rel_tol=1e-9)
    assert math.isclose(regular["E_opt_min_eig"], 1.0, rel_tol=1e-9)
    assert math.isclose(regular["A_opt_trace_cov"], 1.25, rel_tol=1e-9)
