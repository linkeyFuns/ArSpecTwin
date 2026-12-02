"""Paired background-template mismatch diagnostics keep every selected draw."""

from __future__ import annotations

import pytest

from arspectwin.infer.m1_background_shape_mismatch import summarize_paired_shape_errors


def test_paired_errors_retain_failed_and_boundary_rows() -> None:
    truth = (1.5, 1.0e10, 2.0e-11, 3.0e4)
    rows = (
        {"replicate_index": 0, "arm": "matched", "status": "recovered",
         "estimated_physical": truth},
        {"replicate_index": 0, "arm": "flat", "status": "boundary_limited",
         "estimated_physical": (1.65, 1.0e10, 2.0e-11, 3.0e4)},
        {"replicate_index": 1, "arm": "matched", "status": "fit_failed",
         "estimated_physical": None},
        {"replicate_index": 1, "arm": "flat", "status": "recovered",
         "estimated_physical": truth},
    )
    result = summarize_paired_shape_errors(
        rows, truth_physical=truth, indices=(0, 1), arms=("matched", "flat")
    )
    assert len(result["rows"]) == 4
    assert result["arms"]["flat"]["status_counts"] == {
        "boundary_limited": 1, "recovered": 1
    }
    assert result["arms"]["flat"]["paired_count"] == 1
    paired_temperature = result["arms"]["flat"][
        "median_paired_delta_absolute_relative_error"
    ][0]
    assert paired_temperature == pytest.approx(0.1)
    missing = [row for row in result["rows"] if row["replicate_index"] == 1]
    assert all(row["paired_delta_absolute_relative_error"] is None for row in missing)


def test_paired_errors_reject_incomplete_or_duplicate_topology() -> None:
    row = {"replicate_index": 0, "arm": "matched", "status": "recovered",
           "estimated_physical": (1.5, 1.0e10, 2.0e-11, 3.0e4)}
    with pytest.raises(ValueError, match="topology"):
        summarize_paired_shape_errors(
            (row,), truth_physical=row["estimated_physical"],
            indices=(0,), arms=("matched", "flat")
        )
    with pytest.raises(ValueError, match="duplicate"):
        summarize_paired_shape_errors(
            (row, row), truth_physical=row["estimated_physical"],
            indices=(0,), arms=("matched",)
        )
