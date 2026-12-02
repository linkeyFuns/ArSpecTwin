"""Pure pairing fixtures: no training, optimizer, or physical reference data."""

import pytest

from arspectwin.infer.m1_native_job_pairing import join_saved_rows
from arspectwin.infer.m1_observation_task import TARGET_NAMES, TARGET_UNITS


def fixture():
    identities = [
        dict(
            learning_observation_id="software:0",
            packet_observation_id="native-zero",
            packet_index=0,
            observable_sha256="software-digest",
        )
    ]
    physical = [
        dict(
            observation_id="native-zero",
            observation_index=0,
            arm="fixed_shapes",
            status="boundary_solution",
            estimated_physical=[1, 2, 3, 4, -1, 0.05],
            best_on_boundary=True,
            inconsistent_solutions=False,
            error_message=None,
        )
    ]
    learning = [
        dict(
            observation_id="software:0",
            model_id="software-model",
            status="predicted_with_warnings",
            warnings=["software_warning"],
            parameters=[
                dict(name=n, unit_SI=u, value_SI=-i)
                for i, (n, u) in enumerate(zip(TARGET_NAMES, TARGET_UNITS, strict=True))
            ],
        )
    ]
    return identities, physical, learning


def test_exact_identity_units_fixed_flags_warning_and_signed_values():
    ids, fits, predictions = fixture()
    rows = join_saved_rows(ids, fits, predictions, ["software-model"], ["fixed_shapes"])
    assert len(rows) == 12
    assert {r["observation_id"] for r in rows} == {"software:0"}
    assert [r["is_fixed"] for r in rows[:6]] == [False] * 4 + [True] * 2
    assert rows[4]["value_SI"] == -1
    assert rows[7]["value_SI"] == -1
    assert rows[6]["warnings"] == ["software_warning"]


@pytest.mark.parametrize("which", ["duplicate", "wrong_id", "missing", "wrong_unit", "wrong_index"])
def test_no_partial_or_ambiguous_pairing(which):
    ids, fits, predictions = fixture()
    if which == "duplicate":
        predictions *= 2
    elif which == "wrong_id":
        predictions[0]["observation_id"] = "other:0"
    elif which == "missing":
        fits = []
    elif which == "wrong_unit":
        predictions[0]["parameters"][0]["unit_SI"] = "eV"
    else:
        fits[0]["observation_index"] = 1
    with pytest.raises(ValueError):
        join_saved_rows(ids, fits, predictions, ["software-model"], ["fixed_shapes"])


def test_failed_rows_kept_as_null_not_zero():
    ids, fits, predictions = fixture()
    fits[0].update(
        status="source_blocked", estimated_physical=None, error_message="excluded_noise_off"
    )
    for p in predictions[0]["parameters"]:
        p["value_SI"] = None
    predictions[0]["status"] = "excluded_source"
    rows = join_saved_rows(ids, fits, predictions, ["software-model"], ["fixed_shapes"])
    assert len(rows) == 12 and all(r["value_SI"] is None for r in rows)
    assert all(r["error_message"] == "excluded_noise_off" for r in rows[:6])
