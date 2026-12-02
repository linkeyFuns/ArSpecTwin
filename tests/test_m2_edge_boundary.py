import pytest

from tests.test_wall_boundary import example
from workflows.compare_m2_edge_boundary_v4 import edge_case


def test_edge_configuration_preserves_closure_and_converts_flux():
    original = example(ion_flux_m2_s=4.0, reference_ion_density_m3=1.0)
    result = edge_case(original, 0.5, 8.0)
    assert result == original


@pytest.mark.parametrize("ratio,speed", [(-1, 2), (0.5, float("inf")), (True, 2), (0, 2)])
def test_invalid_edge_configuration_rejected(ratio, speed):
    with pytest.raises(ValueError):
        edge_case(example(), ratio, speed)
