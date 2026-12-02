"""Software-only numerical tests for the width-background exposure handoff."""

from __future__ import annotations

import numpy as np
import pytest

from arspectwin.simulate.m1_width_background_exposures import (
    M1WidthBackgroundExposureConfig,
    compose_background_counts,
    summarize_fit_statuses,
)


def test_fixed_source_amplitude_is_applied_to_each_width_response() -> None:
    cpu = np.array([[1.0, 4.0], [2.0, 5.0], [3.0, 6.0]])
    units = np.array([[0.1, 0.2], [0.2, 0.3], [0.3, 0.4]])
    background, total = compose_background_counts(cpu, units, 10.0)
    np.testing.assert_array_equal(background, [[1., 2.], [2., 3.], [3., 4.]])
    np.testing.assert_array_equal(total, [[2., 6.], [4., 8.], [6., 10.]])


def test_fixed_source_amplitude_rejects_invalid_inputs() -> None:
    with pytest.raises(ValueError, match="shape"):
        compose_background_counts(np.ones((3, 2)), np.ones((2, 2)), 10.0)
    with pytest.raises(ValueError, match="amplitude"):
        compose_background_counts(np.ones((3, 2)), np.ones((3, 2)), -1.0)


def test_batch_fit_selection_is_explicit_unique_and_backward_compatible() -> None:
    base = {
        "ensemble_id": "software-test-only", "scenario_id": "test",
        "noise_mode": "shot_read", "seed": 7, "replicates_per_width": 8,
    }
    old = M1WidthBackgroundExposureConfig.model_validate({
        **base, "schema_version": "1.0.0", "fit_replicate_index": 0,
    })
    assert old.selected_fit_indices == (0,)
    batch = M1WidthBackgroundExposureConfig.model_validate({
        **base, "schema_version": "1.1.0", "fit_replicate_indices": [0, 2, 5],
    })
    assert batch.selected_fit_indices == (0, 2, 5)
    with pytest.raises(ValueError, match="strictly increasing"):
        M1WidthBackgroundExposureConfig.model_validate({
            **base, "schema_version": "1.1.0", "fit_replicate_indices": [0, 2, 2],
        })
    with pytest.raises(ValueError, match="less than replicate count"):
        M1WidthBackgroundExposureConfig.model_validate({
            **base, "schema_version": "1.1.0", "fit_replicate_indices": [0, 8],
        })


def test_fit_status_summary_retains_boundary_and_failed_rows() -> None:
    rows = (
        {"label": "narrow", "arm": "fixed_ilsf", "status": "boundary_limited"},
        {"label": "narrow", "arm": "fixed_ilsf", "status": "fit_exception"},
        {"label": "narrow", "arm": "no_constraint", "status": "not_identifiable"},
    )
    summary = summarize_fit_statuses(rows)
    assert summary["narrow"]["fixed_ilsf"] == {
        "boundary_limited": 1, "fit_exception": 1,
    }
    assert summary["narrow"]["no_constraint"] == {"not_identifiable": 1}
