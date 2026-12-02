from dataclasses import replace

import pytest

from arspectwin.kinetics.wall_edge_patches import edge_patch_processes
from workflows.build_m2_excited_return import Case, surfaces


def sample():
    return dict(
        radius_m=0.1,
        length_m=0.2,
        reference_ion_density_m3=1e16,
        total_nuclei_density_m3=1e20,
        radial_ratio=0.45,
        radial_speed_m_s=500,
        axial_ratio=0.2,
        axial_speed_m_s=500,
        source_reference="synthetic",
        excited_fraction=0.05,
        excited_state_id="excited",
    )


def test_branch_split_conserves_total_frequency():
    case = Case.model_validate(sample())
    volume, edges = surfaces(case)
    branches = (("ar-i-ground", 0.95), ("excited", 0.05))
    wall = edge_patch_processes(
        ("ar-i-ground", "excited", "ion"),
        ion_state_id="ion",
        volume_m3=volume,
        edges=tuple(replace(e, neutral_branches=branches) for e in edges),
    )
    assert sum(p.rate_s for p in wall) == pytest.approx(5500)
    assert sum(p.rate_s for p in wall if p.to_state == "excited") == pytest.approx(275)


@pytest.mark.parametrize("value", [-0.1, 1.1, float("inf")])
def test_invalid_fraction_rejected(value):
    with pytest.raises(ValueError):
        Case.model_validate(dict(sample(), excited_fraction=value))
