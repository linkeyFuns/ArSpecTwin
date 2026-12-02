import numpy as np
import pytest

from arspectwin.kinetics.system import RateProcess
from arspectwin.learn.m1_frozen_predictor import read_json
from workflows.build_m2_wall_boundary import ION, ROOT, BoundaryCase, Experiment, solve_boundary


def example(**updates):
    values = dict(
        case_id="test",
        mode="closed_total",
        volume_m3=1.0,
        area_m2=1.0,
        ion_flux_m2_s=4.0,
        reference_ion_density_m3=1.0,
        recycling_fraction=1.0,
        return_state_id="ar-i-ground",
        source_reference="synthetic fixture",
        total_nuclei_density_m3=9.0,
    )
    values.update(updates)
    return BoundaryCase.model_validate(values)


def test_closed_projection_keeps_neutral_density_separate_from_nuclei():
    r = solve_boundary(
        ("ar-i-ground", ION), (RateProcess("ionize", "ar-i-ground", ION, 2),), example()
    )
    np.testing.assert_allclose(r.solution.population_m3, [6, 3], rtol=1e-14)
    assert r.neutral_density_m3 == pytest.approx(6)
    np.testing.assert_array_equal(r.neutral_fraction, [1.0])
    assert r.balance.total_density_m3 == pytest.approx(9)
    assert r.balance.total_loss_m3_s == 0


def test_open_supply_uses_full_balance_without_total_normalization():
    r = solve_boundary(
        ("ar-i-ground", ION),
        (RateProcess("ionize", "ar-i-ground", ION, 2),),
        example(
            mode="open_supply",
            recycling_fraction=0.5,
            total_nuclei_density_m3=None,
            ground_source_m3_s=6.0,
        ),
    )
    np.testing.assert_allclose(r.solution.population_m3, [6, 3], rtol=1e-14)
    assert r.balance.total_source_m3_s == pytest.approx(6)
    assert r.balance.total_loss_m3_s == pytest.approx(6)


@pytest.mark.parametrize(
    "updates",
    [
        dict(recycling_fraction=0.5),
        dict(ground_source_m3_s=1.0),
        dict(total_nuclei_density_m3=None),
        dict(mode="open_supply"),
        dict(case_id="../escape"),
        dict(volume_m3=0),
        dict(ion_flux_m2_s=float("inf")),
    ],
)
def test_invalid_closure_or_input_rejected(updates):
    with pytest.raises(ValueError):
        example(**updates)


def test_unknown_return_target_rejected():
    with pytest.raises(ValueError, match="branches"):
        solve_boundary(("ar-i-ground", ION), (), example(return_state_id="missing"))


def test_missing_ion_identity_rejected():
    with pytest.raises(ValueError, match="aggregate ion"):
        solve_boundary(("ar-i-ground",), (), example())


def test_registered_config_and_unique_case_contract():
    data = read_json(ROOT / "configs/m2_wall_boundary_20261103.json")
    exp = Experiment.model_validate(data)
    assert len(exp.cases) == 3
    assert exp.cases[0].area_m2 / exp.cases[0].volume_m3 == pytest.approx(30)
    data["cases"].append(data["cases"][0])
    with pytest.raises(ValueError, match="unique"):
        Experiment.model_validate(data)
