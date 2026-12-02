"""Algebraic software fixtures only; not atomic or experimental reference data."""

import copy
import json
from dataclasses import replace

import numpy as np
import pytest

from arspectwin.learn.m1_common_ridge import GroupedRidgeModel
from arspectwin.learn.m1_frozen_predictor import (
    FeatureObservation,
    LoadedFeatureModel,
    predict_observation,
)


@pytest.fixture
def model():
    # Constant SI output for testing API arithmetic, not a trained physical model.
    numerical = GroupedRidgeModel(
        "bands_only",
        1.0,
        np.ones(2),
        np.zeros(3),
        np.ones(3),
        np.zeros(4),
        np.ones(4),
        np.zeros(3),
        np.ones(3),
        np.array([1000.0, 2.0, 3e-12, 4.0, 0.1, 0.2]),
        np.ones(6),
        np.zeros((3, 6)),
    )
    return LoadedFeatureModel(
        "common_only__bands_only",
        numerical,
        "sha256:" + "1" * 64,
        "sha256:" + "2" * 64,
        ("a", "b"),
        {
            "software-profile": dict(
                instrument_config_sha256="sha256:" + "3" * 64,
                wavelength_medium="air",
                metadata_SI=[1.0, 2.0, 3.0, 4.0],
            )
        },
        (0.1, 0.2),
        np.zeros(2),
        np.ones(2) * 10,
    )


@pytest.fixture
def observation(model):
    return FeatureObservation(
        schema_version="1.0.0",
        observation_id="software-only-row",
        feature_contract_sha256=model.feature_contract_sha256,
        feature_names=("a", "b"),
        rate_counts_s=(2.0, 4.0),
        exposure_s=0.1,
        metadata_SI=(1.0, 2.0, 3.0, 4.0),
        profile_id="software-profile",
        instrument_config_sha256="sha256:" + "3" * 64,
        wavelength_medium="air",
        eligible=True,
        eligibility_reason="eligible",
    )


def test_si_result_no_extra_exposure_division(model, observation, monkeypatch):
    original = GroupedRidgeModel.predict
    seen = []

    def predict(self, rates, exposure, metadata):
        seen.append(rates.copy())
        return original(self, rates, exposure, metadata)

    monkeypatch.setattr(GroupedRidgeModel, "predict", predict)
    result = predict_observation(model, observation)
    assert result["status"] == "predicted"
    assert result["parameters"][0]["value_SI"] == 1000
    assert result["parameters"][1]["unit_SI"] == "m^-2"
    assert result["parameters"][2]["display_value"] == 3
    assert result["parameters"][2]["display_unit"] == "pm"
    np.testing.assert_array_equal(seen[0], [[2.0, 4.0]])
    assert "targets_SI" not in result
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize(
    "change",
    [
        {"feature_contract_sha256": "sha256:" + "4" * 64},
        {"feature_names": ("b", "a")},
        {"feature_unit": "counts"},
        {"profile_id": "unseen"},
        {"wavelength_medium": "vacuum"},
        {"instrument_config_sha256": "sha256:" + "5" * 64},
        {"metadata_SI": (2.0, 2.0, 3.0, 4.0)},
    ],
)
def test_contract_mismatch_retained_without_prediction(model, observation, change, monkeypatch):
    monkeypatch.setattr(GroupedRidgeModel, "predict", lambda *a: pytest.fail("unexpected predict"))
    result = predict_observation(model, observation.model_copy(update=change))
    assert result["status"] == "failed_input_contract"
    assert len(result["parameters"]) == 6
    assert all(r["value_SI"] is None for r in result["parameters"])


@pytest.mark.parametrize(
    "change,status",
    [
        ({"eligible": False, "eligibility_reason": "noise_off_reference"}, "excluded_source"),
        ({"exposure_s": 0.0}, "failed_invalid_exposure"),
        ({"rate_counts_s": (float("nan"), 1.0)}, "failed_nonfinite_features"),
        ({"rate_counts_s": (1.0,)}, "failed_input_contract"),
    ],
)
def test_failed_and_excluded_rows_not_dropped(model, observation, change, status, monkeypatch):
    monkeypatch.setattr(GroupedRidgeModel, "predict", lambda *a: pytest.fail("unexpected predict"))
    result = predict_observation(model, observation.model_copy(update=change))
    assert result["observation_id"] == observation.observation_id
    assert result["status"] == status
    assert result["prediction_evaluation_count"] == 0


def test_nonphysical_outputs_preserved_not_clipped(model, observation):
    changed = replace(
        model, model=replace(model.model, target_mean_SI=np.array([-2.0, 2.0, 3.0, 4.0, 2.0, 0.2]))
    )
    result = predict_observation(changed, observation)
    assert result["status"] == "predicted_nonphysical"
    assert result["parameters"][0]["value_SI"] == -2
    assert result["parameters"][4]["value_SI"] == 2


def test_feature_and_exposure_range_warnings_not_accuracy_claims(model, observation):
    result = predict_observation(
        model, observation.model_copy(update={"exposure_s": 0.3, "rate_counts_s": (20.0, 4.0)})
    )
    assert result["status"] == "predicted_with_warnings"
    assert result["warnings"] == [
        "exposure_outside_training_range",
        "features_outside_training_range",
    ]
    assert result["posterior_uncertainty_available"] is False


def test_runtime_numerical_failure_is_explicit(model, observation, monkeypatch):
    def fail(*args):
        raise FloatingPointError("software failure")

    monkeypatch.setattr(GroupedRidgeModel, "predict", fail)
    result = predict_observation(model, observation)
    assert result["status"] == "failed_feature_or_numerical"
    assert result["error"]["type"] == "FloatingPointError"
    assert result["prediction_evaluation_count"] == 1


def test_truth_field_rejected_by_public_boundary(observation):
    payload = copy.deepcopy(observation.model_dump())
    payload["targets_SI"] = [1.0] * 6
    with pytest.raises(ValueError, match="Extra inputs"):
        FeatureObservation.model_validate(payload)
