"""Expansion identity/partition contracts use algebraic designs, not physical observations."""

from copy import deepcopy

import pytest

from workflows.audit_shared_expansion import compare_designs


def _plans():
    def plan(prefix, count):
        return dict(
            plan_id=prefix,
            source_context_id="software-context",
            joint_design=dict(
                parameter_order=["software-target"],
                parameter_units=["1"],
                config=dict(
                    sample_count=count,
                    parameter_ranges=[dict(name="software-target", lower=1.0, upper=2.0)],
                    design_method="sobol",
                    grid_relative_tolerance=1e-3,
                ),
            ),
            profiles=[
                dict(
                    profile_id="fixture-a",
                    noise_seed=123 if prefix == "old" else 456,
                    instrument=dict(
                        instrument_config_sha256="software-instrument", wavelength_medium="air"
                    ),
                )
            ],
            case_design=[
                dict(
                    case_id="reference",
                    source_physical_group="shared-reference",
                    split="train",
                    targets_SI=[1.0],
                )
            ]
            + [
                dict(
                    case_id=f"joint-{i:04d}",
                    source_physical_group=f"{prefix}-{i}",
                    split="train" if i < count - 2 else "validation" if i == count - 2 else "test",
                    targets_SI=[float(i + 2)],
                )
                for i in range(count)
            ],
            planned_case_count=count + 1,
            planned_sample_count=2 * (count + 1),
        )

    return plan("old", 4), plan("new", 16)


def test_independent_conditions_and_union_group_counts_preserve_reference_partition():
    old, new = _plans()
    result = compare_designs(old, new)
    assert result["new_joint_physical_group_count"] == 16
    assert result["shared_group_count"] == 1
    assert result["combined_physical_group_count"] == 21
    assert sum(result["combined_group_split_counts"].values()) == 21
    assert result["overlap_policy"] == "only the fixed train reference may overlap"


@pytest.mark.parametrize(
    "change",
    [
        "context",
        "range",
        "size",
        "reference",
        "partition",
        "repeated_joint",
        "instrument",
        "noise_seed",
    ],
)
def test_repeated_conditions_partition_leakage_or_uncontrolled_changes_are_rejected(change):
    old, new = _plans()
    new = deepcopy(new)
    if change == "context":
        new["source_context_id"] = "other-context"
    elif change == "range":
        new["joint_design"]["config"]["parameter_ranges"][0]["upper"] = 3.0
    elif change == "size":
        new["joint_design"]["config"]["sample_count"] = 4
    elif change == "reference":
        new["case_design"][0]["source_physical_group"] = "other-reference"
    elif change == "partition":
        new["case_design"][0]["split"] = "test"
    elif change == "repeated_joint":
        new["case_design"][1]["source_physical_group"] = old["case_design"][1][
            "source_physical_group"
        ]
    elif change == "instrument":
        new["profiles"][0]["instrument"]["instrument_config_sha256"] = "other-instrument"
    else:
        new["profiles"][0]["noise_seed"] = old["profiles"][0]["noise_seed"]
    with pytest.raises(ValueError):
        compare_designs(old, new)
