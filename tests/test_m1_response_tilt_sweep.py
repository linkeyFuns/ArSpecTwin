"""Prespecified response-tilt sweep merges only paired, compatible artifacts."""

from __future__ import annotations

import copy

import pytest

from arspectwin.infer.m1_response_tilt_sweep import merge_response_tilt_artifacts

TRUTH = (1.5, 1.0e10, 2.0e-11, 3.0e4)


def _artifact(tilts: tuple[float, ...]) -> dict:
    records = [{"arm": "matched", "response_tilt_fraction": 0.0}]
    rows = [{"replicate_index": 0, "arm": "matched", "status": "recovered",
             "estimated_physical": TRUTH}]
    for tilt in tilts:
        arm = f"tilt_{tilt}"
        records.append({"arm": arm, "response_tilt_fraction": tilt})
        rows.append({
            "replicate_index": 0, "arm": arm,
            "status": "boundary_limited" if tilt == -0.2 else "recovered",
            "estimated_physical": (1.5 + abs(tilt), 1.0e10, 2.0e-11, 3.0e4),
        })
    return {
        "exposure_manifest_sha256": "sha256:exposure",
        "source_manifest_sha256": "sha256:source",
        "preview_config_sha256": "sha256:preview",
        "scenario_id": "reference",
        "truth_physical": TRUTH,
        "fit_pixel_count": 27,
        "config": {"fit_replicate_indices": [0]},
        "arm_records": records,
        "fit_rows": rows,
    }


def test_merge_retains_all_levels_and_first_tested_boundary() -> None:
    result = merge_response_tilt_artifacts(
        (_artifact((-0.2, 0.2)), _artifact((-0.1, 0.1))),
        expected_tilt_fractions=(-0.2, -0.1, 0.0, 0.1, 0.2),
    )
    assert [row["response_tilt_fraction"] for row in result["levels"]] == [
        -0.2, -0.1, 0.0, 0.1, 0.2
    ]
    assert result["first_tested_boundary_by_sign"]["negative"] == -0.2
    assert result["first_tested_boundary_by_sign"]["positive"] is None
    assert result["levels"][0]["status_counts"] == {"boundary_limited": 1}
    assert result["levels"][0]["median_paired_delta_absolute_relative_error"][0] == (
        pytest.approx(0.2 / 1.5)
    )


def test_merge_rejects_duplicate_levels_or_unpaired_control() -> None:
    with pytest.raises(ValueError, match="duplicate"):
        merge_response_tilt_artifacts(
            (_artifact((-0.2,)), _artifact((-0.2,))),
            expected_tilt_fractions=(-0.2, 0.0),
        )
    shifted = copy.deepcopy(_artifact((0.2,)))
    shifted["fit_rows"][0]["estimated_physical"] = (1.6, 1.0e10, 2.0e-11, 3.0e4)
    with pytest.raises(ValueError, match="matched"):
        merge_response_tilt_artifacts(
            (_artifact((-0.2,)), shifted),
            expected_tilt_fractions=(-0.2, 0.0, 0.2),
        )
    different_exposure = copy.deepcopy(_artifact((0.2,)))
    different_exposure["exposure_manifest_sha256"] = "sha256:other"
    with pytest.raises(ValueError, match="invariants"):
        merge_response_tilt_artifacts(
            (_artifact((-0.2,)), different_exposure),
            expected_tilt_fractions=(-0.2, 0.0, 0.2),
        )
