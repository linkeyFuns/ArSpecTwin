"""Configuration contracts and analytic CR checks for the standalone demo."""

import numpy as np
import pytest
from pydantic import ValidationError

from arspectwin.simulate.m2_simulation_demo import SimulationDemoConfig, solve_demo_population


def request():
    return dict(
        schema_version="1.0.0",
        temperature_eV=3.0,
        electron_density_m3=2e16,
        beta_1s4=0.5,
        beta_1s2=0.25,
        onset_policy="clipped_table",
        exposures_s=[0.01, 1.0],
        noise_seed=20261024,
    )


def test_strict_config_preserves_exposure_order_and_rejects_unknown_fields():
    c = SimulationDemoConfig.model_validate(request())
    assert c.exposures_s == (0.01, 1.0)
    with pytest.raises(ValidationError):
        SimulationDemoConfig.model_validate(dict(request(), guessed_rate=0))


@pytest.mark.parametrize(
    "field,value",
    [
        ("temperature_eV", 2.5),
        ("temperature_eV", True),
        ("electron_density_m3", 1e14),
        ("beta_1s4", -0.1),
        ("beta_1s2", np.nan),
        ("exposures_s", []),
        ("exposures_s", [0]),
        ("exposures_s", [1] * 9),
        ("noise_seed", -1),
        ("onset_policy", "interpolate"),
    ],
)
def test_invalid_config_is_explicit_failure(field, value):
    data = request()
    data[field] = value
    with pytest.raises(ValidationError):
        SimulationDemoConfig.model_validate(data)


def test_four_part_matrix_and_population_match_analytic_two_level_solution():
    c = SimulationDemoConfig.model_validate(request())
    parts = np.zeros((4, 2, 2))
    parts[0] = [[-2, 0], [2, 0]]
    for i, downward in enumerate([4, 6, 8], 1):
        parts[i] = [[0, downward], [0, -downward]]
    result = solve_demo_population(c, ("g", "e"), parts)
    np.testing.assert_allclose(result.matrix_s, [[-4, 9], [4, -9]], rtol=1e-14)
    np.testing.assert_allclose(result.population_fraction, [9 / 13, 4 / 13], rtol=1e-12)
    assert result.population_fraction.sum() == pytest.approx(1)
    assert result.diagnostics["population_relative_residual"] < 1e-12


def test_bad_matrix_is_rejected_without_repair():
    c = SimulationDemoConfig.model_validate(request())
    with pytest.raises(ValueError):
        solve_demo_population(c, ("g", "e"), np.zeros((3, 2, 2)))


def test_existing_output_is_rejected_without_touching_it(tmp_path):
    import json

    from workflows.run_m2_simulation_demo import build

    config = tmp_path / "input.json"
    config.write_text(json.dumps(request()), encoding="utf-8")
    output = tmp_path / "result"
    output.mkdir()
    marker = output / "original.txt"
    marker.write_text("keep", encoding="utf-8")
    with pytest.raises(FileExistsError):
        build(config, output)
    assert marker.read_text(encoding="utf-8") == "keep"
    assert list(output.iterdir()) == [marker]
