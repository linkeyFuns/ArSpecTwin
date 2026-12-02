"""Read-only comparison diagnostics and native geometry; fixtures are nonphysical."""

import copy
from pathlib import Path

import numpy as np
import pytest
import yaml

from arspectwin.infer import m1_observation_comparison as comparison
from arspectwin.infer import m1_observation_inputs as inputs
from arspectwin.infer import m1_observation_task as task

REPO = Path(__file__).resolve().parents[1]
INSTRUMENTS = (
    "generic_silicon_oes_ilsf_0p25nm_v0.1.0.yaml",
    "generic_silicon_oes_ilsf_0p10nm_4096px_v0.1.0.yaml",
    "generic_silicon_oes_650_950nm_8192px_v0.1.0.yaml",
)


def _request():
    return yaml.safe_load(
        (REPO / "configs/infer/ar_i_m1_observation_task_resolution_v0.1.0.yaml").read_bytes()
    )


@pytest.mark.parametrize("observed_profile", range(3))
@pytest.mark.parametrize("requested_profile", range(3))
def test_native_pairing_rejects_all_six_cross_instrument_pairs(
    tmp_path, monkeypatch, observed_profile, requested_profile
):
    monkeypatch.setattr(task, "_build_backend", lambda *a, **k: pytest.fail("unexpected CPU"))
    models = [task._load_instrument(REPO / "configs/instruments" / p) for p in INSTRUMENTS]
    model = models[observed_profile]
    n = model.pixel_centers_m.size
    root = inputs.write_observation_packet(
        tmp_path / "software-packet",
        packet_id="software-only-native-grid",
        source_kind="software_fixture",
        wavelength_medium="air",
        arrays=dict(
            pixel_centers_m=model.pixel_centers_m,
            pixel_edges_m=model.pixel_edges_m,
            observed_counts=np.zeros((1, n)),
            sigma_counts=np.ones((1, n)),
            usable_mask=np.ones((1, n), dtype=bool),
            exposure_s=np.ones(1),
        ),
        records=[dict(observation_id="fixture", status="ready", source_status="software")],
        source_bindings=[],
    )
    config = task.ObservationTaskRequest.model_validate(_request())
    packet = inputs.load_observation_packet(root)
    if observed_profile == requested_profile:
        assert (
            task._geometry(config, packet, models[requested_profile]).sum()
            == (683, 1365, 8192)[observed_profile]
        )
    else:
        with pytest.raises(ValueError, match="match exactly"):
            task._geometry(config, packet, models[requested_profile])


def _arm(estimate=True):
    return dict(
        record=dict(
            arm="joint_shapes",
            status="converged" if estimate else "sample_failed",
            estimated_physical=[1.0] * 6 if estimate else None,
            data_chi_square=5.0 if estimate else None,
            fit_pixel_count=2,
            best_on_boundary=False,
            inconsistent_solutions=False,
            error_message=None if estimate else "software fixture failure",
        ),
        displayed_data_chi_square=5.0 if estimate else None,
        weighted_residual=[1.0, None, 2.0] if estimate else [None] * 3,
        parameter_is_fixed=[False] * 6,
    )


def test_rms_is_per_valid_pixel_not_reduced_chi_square():
    result = comparison.summarize_arm(_arm())
    assert result["valid_residual_pixel_count"] == 2
    assert result["weighted_residual_rms"] == np.sqrt(5 / 2)
    assert result["data_chi_square_per_valid_pixel"] == 5 / 2
    assert result["record"]["estimated_physical"] == [1] * 6


def test_failed_arm_remains_explicit_and_has_no_fabricated_diagnostic():
    result = comparison.summarize_arm(_arm(False))
    assert result["record"]["status"] == "sample_failed"
    assert result["record"]["error_message"]
    assert result["weighted_residual_rms"] is None
    assert result["data_chi_square_per_valid_pixel"] is None
    assert result["valid_residual_pixel_count"] == 0


def test_saved_objective_mismatch_is_not_relabelled_as_success():
    arm = _arm()
    arm["record"]["data_chi_square"] = 6
    with pytest.raises(ValueError, match="objective"):
        comparison.summarize_arm(arm)


@pytest.mark.parametrize("field", ["lower_parameters_SI", "initial_bound_fractions", "fit_arms"])
def test_comparison_rejects_changed_protocol(field):
    first = _request()
    other = copy.deepcopy(first)
    other[field] = other[field][:-1]
    with pytest.raises(ValueError, match="protocol"):
        comparison.common_protocol([first, other])


def test_instrument_paths_do_not_change_shared_fit_protocol():
    first, other = _request(), _request()
    other["instrument_config"] = INSTRUMENTS[1]
    other["task_id"] = "different-task"
    other["observation_directory"] = "different-packet"
    assert comparison.common_protocol([first, other])["fixed_shapes"] == [0, 0.05]
