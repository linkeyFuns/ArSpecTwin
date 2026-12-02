"""Software-only tests for complete-status, known-truth fit-error summaries."""

from __future__ import annotations

import pytest

from arspectwin.simulate.m1_width_batch_diagnostics import summarize_width_fit_errors


def test_summary_keeps_boundary_and_unestimated_rows() -> None:
    rows = [
        {"label": "nominal", "replicate_index": 0, "arm": "fixed_ilsf",
         "status": "recovered", "estimated_physical": [1.5, 1e10, 2e-11, 30.0]},
        {"label": "nominal", "replicate_index": 1, "arm": "fixed_ilsf",
         "status": "boundary_limited", "estimated_physical": [1.8, 9e9, 2.2e-11, 33.0]},
        {"label": "nominal", "replicate_index": 0, "arm": "no_constraint",
         "status": "not_identifiable", "estimated_physical": None},
        {"label": "nominal", "replicate_index": 1, "arm": "no_constraint",
         "status": "fit_exception", "estimated_physical": None},
    ]
    result = summarize_width_fit_errors(
        rows, truth_physical=(1.5, 1e10, 2e-11, 30.0),
        labels=("nominal",), arms=("fixed_ilsf", "no_constraint"),
    )
    assert len(result.rows) == 4
    assert result.rows[2]["absolute_relative_error"] is None
    fixed = result.summaries["nominal"]["fixed_ilsf"]
    assert fixed["status_counts"] == {"boundary_limited": 1, "recovered": 1}
    assert fixed["estimated_row_count"] == 2
    assert fixed["median_absolute_relative_error"][0] == pytest.approx(0.1)
    blocked = result.summaries["nominal"]["no_constraint"]
    assert blocked["row_count"] == 2
    assert blocked["estimated_row_count"] == 0
    assert blocked["median_absolute_relative_error"] is None


def test_summary_rejects_duplicate_or_nonphysical_estimates() -> None:
    row = {"label": "nominal", "replicate_index": 0, "arm": "fixed_ilsf",
           "status": "recovered", "estimated_physical": [1.5, 1e10, 2e-11, 30.0]}
    with pytest.raises(ValueError, match="duplicate"):
        summarize_width_fit_errors(
            [row, row], truth_physical=(1.5, 1e10, 2e-11, 30.0),
            labels=("nominal",), arms=("fixed_ilsf",),
        )
    with pytest.raises(ValueError, match="estimated physical"):
        summarize_width_fit_errors(
            [{**row, "estimated_physical": [0.0, 1e10, 2e-11, 30.0]}],
            truth_physical=(1.5, 1e10, 2e-11, 30.0),
            labels=("nominal",), arms=("fixed_ilsf",),
        )
