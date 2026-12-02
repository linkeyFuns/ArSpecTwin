"""Fixed-coordinate profiles: compensation, boundaries and honest failure states."""

import numpy as np
import pytest

from arspectwin.infer.m2_parameter_profiles import refine_fixed_coordinate


def compensated_signal(p):
    return np.array([1.0, np.exp(p[0] - p[1]), np.exp(p[2])])


@pytest.mark.parametrize("fixed", [-1.0, 0.0, 1.0])
def test_fixed_parameter_is_exact_and_compensation_recovered(fixed):
    result = refine_fixed_coordinate(
        compensated_signal,
        np.array([2.0, 2.0, 2 * np.exp(0.3)]),
        np.ones(3),
        np.full(3, 100.0),
        np.zeros(3),
        np.full(3, -1.0),
        np.full(3, 1.0),
        axis=0,
        value=fixed,
    )
    assert result.parameters[0] == fixed
    assert result.fit.optimizer_success
    np.testing.assert_allclose(result.parameters, [fixed, fixed, 0.3], atol=2e-4)
    assert result.fit.weighted_sse < 1e-7
    assert result.fit.brightness_scale == pytest.approx(2.0, abs=2e-4)


@pytest.mark.parametrize("axis,value", [(3, 0.0), (-1, 0.0), (True, 0.0), (0, 2.0), (0, np.nan)])
def test_invalid_fixed_coordinate_rejected(axis, value):
    with pytest.raises(ValueError):
        refine_fixed_coordinate(
            compensated_signal,
            np.ones(3),
            np.ones(3),
            np.ones(3) * 100,
            np.zeros(3),
            np.full(3, -1.0),
            np.ones(3),
            axis=axis,
            value=value,
        )


def test_budget_exhaustion_retains_feasible_slice_point_without_false_success():
    result = refine_fixed_coordinate(
        compensated_signal,
        np.array([2.0, 2.0, 3.0]),
        np.ones(3),
        np.ones(3) * 100,
        np.zeros(3),
        np.full(3, -1.0),
        np.ones(3),
        axis=1,
        value=0.5,
        max_nfev=1,
    )
    assert result.parameters[1] == 0.5
    assert not result.fit.optimizer_success
    assert result.fit.optimizer_status == 0
    assert result.fit.weighted_sse <= result.fit.initial_sse
    assert result.fit.log_parameters.shape == (2,)


def test_scan_records_all_policy_starts_and_selects_each_node_minimum(monkeypatch):
    from workflows import build_m2_parameter_profiles as workflow

    monkeypatch.setattr(workflow, "LOWER", np.full(3, -1.0))
    monkeypatch.setattr(workflow, "UPPER", np.ones(3))

    class Response:
        signal = staticmethod(compensated_signal)

    starts = {p: [np.zeros(3), np.full(3, 0.1)] for p in workflow.POLICIES}
    attempts, profiles = workflow.scan_case(
        {"case_id": "test", "refined_Te_eV": "2"},
        starts,
        {p: Response() for p in workflow.POLICIES},
        np.array([2.0, 2.0, 2 * np.exp(0.3)]),
        np.ones(3),
        np.full(3, 100.0),
    )
    assert len(profiles) == 51 and len(attempts) == 204
    for point in profiles:
        local = [a for a in attempts if a["profile_id"] == point["profile_id"]]
        assert point["weighted_sse"] == min(a["weighted_sse"] for a in local)
        axis = workflow.PARAMETERS.index(point["parameter"])
        assert all(a[workflow.PARAMETERS[axis]] == point["fixed_value"] for a in local)
        assert {a["onset_policy"] for a in local} == set(workflow.POLICIES)
        assert {a["start_kind"] for a in local} == {"saved_refined", "original_grid"}


def test_parent_hash_tampering_rejected(tmp_path):
    from arspectwin.learn.m1_frozen_predictor import digest, pin
    from arspectwin.platform.m1_native_jobs import atomic_json
    from workflows.build_m2_parameter_profiles import inspect_parent

    payload = tmp_path / "payload.json"
    atomic_json(payload, {"value": 1})
    manifest = dict(
        status="completed", source_bindings=[], output_hashes={payload.name: pin(payload)["sha256"]}
    )
    manifest["content_sha256"] = digest(manifest)
    atomic_json(tmp_path / "refinement.manifest.json", manifest)
    assert inspect_parent(tmp_path)["status"] == "completed"
    atomic_json(payload, {"value": 2})
    with pytest.raises(ValueError, match="output changed"):
        inspect_parent(tmp_path)
