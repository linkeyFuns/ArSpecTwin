"""Guards for fixed-rule evaluation on an independent synthetic holdout."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class FixedRuleHoldoutValidation:
    """Recorded result of the independent-seed and frozen-rule checks."""

    development_dataset_id: str
    validation_dataset_id: str
    design_seed_changed: bool
    random_seed_changed: bool
    decision_rule_unchanged: bool


def _required_string(mapping: Mapping[str, object], key: str) -> str:
    value = mapping.get(key)
    if not isinstance(value, str) or not value:
        raise ValueError(f"{key} must be a non-empty string")
    return value


def _required_integer(mapping: Mapping[str, object], key: str) -> int:
    value = mapping.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{key} must be an integer")
    return value


def validate_fixed_rule_holdout(
    *,
    development_manifest: Mapping[str, object],
    validation_manifest: Mapping[str, object],
    development_decision_rule: Mapping[str, object],
    validation_decision_rule: Mapping[str, object],
    development_generation_contract: Mapping[str, object],
    validation_generation_contract: Mapping[str, object],
) -> FixedRuleHoldoutValidation:
    """Reject reused seeds, changed parameter contracts, or a retuned decision rule."""

    development_id = _required_string(development_manifest, "dataset_id")
    validation_id = _required_string(validation_manifest, "dataset_id")
    if development_id == validation_id:
        raise ValueError("development and validation dataset IDs must differ")

    development_design_seed = _required_integer(development_manifest, "design_seed")
    validation_design_seed = _required_integer(validation_manifest, "design_seed")
    if development_design_seed == validation_design_seed:
        raise ValueError("validation design seed must differ from development design seed")

    development_random_seed = _required_integer(development_manifest, "random_seed")
    validation_random_seed = _required_integer(validation_manifest, "random_seed")
    if development_random_seed == validation_random_seed:
        raise ValueError("validation random seed must differ from development random seed")

    if development_manifest.get("parameter_names") != validation_manifest.get(
        "parameter_names"
    ):
        raise ValueError("development and validation parameter names must match exactly")
    if development_manifest.get("sample_count") != validation_manifest.get("sample_count"):
        raise ValueError("development and validation sample counts must match exactly")
    if dict(development_decision_rule) != dict(validation_decision_rule):
        raise ValueError("validation decision rule must be identical to development decision rule")
    if dict(development_generation_contract) != dict(validation_generation_contract):
        raise ValueError(
            "validation generation contract must be identical to development generation contract"
        )

    return FixedRuleHoldoutValidation(
        development_dataset_id=development_id,
        validation_dataset_id=validation_id,
        design_seed_changed=True,
        random_seed_changed=True,
        decision_rule_unchanged=True,
    )
