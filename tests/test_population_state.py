"""Contract checks for population scope and conversion to column densities."""

from dataclasses import replace

import pytest

from arspectwin.simulate.population import PopulationState


def test_selected_fractions_convert_to_columns() -> None:
    population = PopulationState(
        species="Ar II",
        role="emission",
        scope="selected_upper_levels",
        quantity="relative_fraction",
        level_ids=("a", "b"),
        values=(0.25, 0.75),
        selected_upper_column_density_m2=4e12,
        model="selected_upper_boltzmann",
        state_space_id="synthetic-ar-ii",
    )
    assert population.column_populations_m2() == {"a": 1e12, "b": 3e12}
    with pytest.raises(ValueError, match="sum to one"):
        replace(population, values=(0.25, 0.70))
    with pytest.raises(ValueError, match="column scale"):
        replace(population, selected_upper_column_density_m2=None)


def test_complete_network_and_partial_density_have_different_total_contracts() -> None:
    population = PopulationState(
        species="Ar I",
        role="kinetics",
        scope="reduced_network",
        quantity="number_density_m3",
        level_ids=("ground", "excited"),
        values=(9e18, 1e18),
        total_number_density_m3=1e19,
        line_of_sight_m=0.5,
    )
    assert population.column_populations_m2() == {"ground": 4.5e18, "excited": 5e17}
    with pytest.raises(ValueError, match="complete reduced-network"):
        replace(population, values=(1e18, 1e18))
    partial = replace(population, scope="truncated_snapshot", values=(1e18, 1e18))
    assert sum(partial.column_populations_m2().values()) == 1e18
    with pytest.raises(ValueError, match="partial population exceeds"):
        replace(partial, values=(2e19, 1e18))
    with pytest.raises(ValueError, match="declared optical path"):
        replace(partial, line_of_sight_m=None).column_populations_m2()


@pytest.mark.parametrize(
    ("level_ids", "values", "message"),
    [
        (("a", "b"), (1.0,), "aligned"),
        (("a", "a"), (1.0, 2.0), "unique"),
        (("a", " "), (1.0, 2.0), "nonblank"),
        (("a",), (float("nan"),), "finite"),
        (("a",), (-1.0,), "nonnegative"),
    ],
)
def test_invalid_level_or_number_inputs_are_rejected(level_ids, values, message) -> None:
    with pytest.raises(ValueError, match=message):
        PopulationState(
            species="Ar II",
            role="emission",
            scope="selected_upper_levels",
            quantity="column_density_m2",
            level_ids=level_ids,
            values=values,
        )
