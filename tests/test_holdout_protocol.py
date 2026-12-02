from __future__ import annotations

import pytest

from arspectwin.identifiability import validate_fixed_rule_holdout


def _manifest(dataset_id: str, design_seed: int, random_seed: int) -> dict[str, object]:
    return {
        "dataset_id": dataset_id,
        "design_seed": design_seed,
        "random_seed": random_seed,
        "parameter_names": [
            "excitation_temperature_eV",
            "total_upper_column_density_m2",
            "intrinsic_gaussian_sigma_m",
        ],
        "sample_count": 128,
    }


def _generation_contract() -> dict[str, object]:
    return {
        "sample_count": 128,
        "design_method": "sobol",
        "forward_model_id": "m1",
        "parameters": [
            {
                "name": "excitation_temperature_eV",
                "unit": "eV",
                "lower": 0.75,
                "upper": 3.0,
                "scale": "linear",
            }
        ],
        "qc_policy": {"max_saturated_fraction": 0.0},
    }


def test_fixed_rule_holdout_accepts_independent_seeds_and_identical_rule() -> None:
    rule = {
        "required_numerical_rank": 3,
        "maximum_predicted_standard_deviation_ln_excitation_temperature": 0.1,
        "reject_best_solution_on_boundary": True,
    }
    result = validate_fixed_rule_holdout(
        development_manifest=_manifest("development", 1, 2),
        validation_manifest=_manifest("validation", 3, 4),
        development_decision_rule=rule,
        validation_decision_rule=dict(rule),
        development_generation_contract=_generation_contract(),
        validation_generation_contract=_generation_contract(),
    )

    assert result.development_dataset_id == "development"
    assert result.validation_dataset_id == "validation"
    assert result.design_seed_changed
    assert result.random_seed_changed
    assert result.decision_rule_unchanged


@pytest.mark.parametrize(
    ("validation_manifest", "message"),
    [
        (_manifest("validation", 1, 4), "design seed"),
        (_manifest("validation", 3, 2), "random seed"),
        (_manifest("development", 3, 4), "dataset IDs"),
    ],
)
def test_fixed_rule_holdout_rejects_nonindependent_dataset(
    validation_manifest: dict[str, object], message: str
) -> None:
    rule = {"maximum_sigma": 0.1}

    with pytest.raises(ValueError, match=message):
        validate_fixed_rule_holdout(
            development_manifest=_manifest("development", 1, 2),
            validation_manifest=validation_manifest,
            development_decision_rule=rule,
            validation_decision_rule=rule,
            development_generation_contract=_generation_contract(),
            validation_generation_contract=_generation_contract(),
        )


def test_fixed_rule_holdout_rejects_changed_decision_rule() -> None:
    with pytest.raises(ValueError, match="decision rule"):
        validate_fixed_rule_holdout(
            development_manifest=_manifest("development", 1, 2),
            validation_manifest=_manifest("validation", 3, 4),
            development_decision_rule={"maximum_sigma": 0.1},
            validation_decision_rule={"maximum_sigma": 0.11},
            development_generation_contract=_generation_contract(),
            validation_generation_contract=_generation_contract(),
        )


def test_fixed_rule_holdout_rejects_changed_parameter_contract() -> None:
    validation = _manifest("validation", 3, 4)
    validation["parameter_names"] = ["excitation_temperature_eV"]

    with pytest.raises(ValueError, match="parameter names"):
        validate_fixed_rule_holdout(
            development_manifest=_manifest("development", 1, 2),
            validation_manifest=validation,
            development_decision_rule={"maximum_sigma": 0.1},
            validation_decision_rule={"maximum_sigma": 0.1},
            development_generation_contract=_generation_contract(),
            validation_generation_contract=_generation_contract(),
        )


def test_fixed_rule_holdout_rejects_changed_generation_contract() -> None:
    validation_contract = _generation_contract()
    validation_contract["parameters"] = [
        {
            "name": "excitation_temperature_eV",
            "unit": "eV",
            "lower": 1.0,
            "upper": 3.0,
            "scale": "linear",
        }
    ]

    with pytest.raises(ValueError, match="generation contract"):
        validate_fixed_rule_holdout(
            development_manifest=_manifest("development", 1, 2),
            validation_manifest=_manifest("validation", 3, 4),
            development_decision_rule={"maximum_sigma": 0.1},
            validation_decision_rule={"maximum_sigma": 0.1},
            development_generation_contract=_generation_contract(),
            validation_generation_contract=validation_contract,
        )
