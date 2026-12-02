from types import SimpleNamespace as Item

import pytest

from workflows.report_m2_stepwise_gaps import map_gaps


def test_gap_maps_only_matching_upper_state_lines():
    snapshot = Item(
        levels=[Item(level_id="lower", display_name="L"), Item(level_id="upper", display_name="U")],
        transitions=[
            Item(
                upper_level_id="upper",
                transition_id="line",
                wavelength_nm=800,
                wavelength_medium=Item(value="air"),
            )
        ],
    )
    coverage = [
        dict(
            family="stepwise",
            status="absent_from_export",
            lower_level_id="lower",
            upper_level_id="upper",
            process_id="",
        ),
        dict(
            family="stepwise",
            status="included",
            lower_level_id="lower",
            upper_level_id="upper",
            process_id="present",
        ),
    ]
    result = map_gaps(coverage, snapshot)
    assert len(result) == 1
    assert result[0]["line_id"] == "line"
    assert result[0]["missing_process_id"] == ""
    snapshot.transitions[0].wavelength_medium.value = "vacuum"
    with pytest.raises(ValueError, match="not in air"):
        map_gaps(coverage, snapshot)
