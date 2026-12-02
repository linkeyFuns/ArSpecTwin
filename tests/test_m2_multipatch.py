import pytest

from arspectwin.kinetics.wall_edge_patches import edge_patch_processes
from workflows.build_m2_multipatch import Case, surfaces


def test_cylinder_geometry_and_frequency():
    case = Case.model_validate(
        dict(
            radius_m=0.1,
            length_m=0.2,
            reference_ion_density_m3=1e16,
            total_nuclei_density_m3=1e20,
            radial_ratio=0.45,
            radial_speed_m_s=500,
            axial_ratio=0.2,
            axial_speed_m_s=500,
            source_reference="synthetic",
        )
    )
    volume, edges = surfaces(case)
    wall = edge_patch_processes(
        ("ar-i-ground", "ion"), ion_state_id="ion", volume_m3=volume, edges=edges
    )
    assert sum(p.rate_s for p in wall) == pytest.approx(5500)
    assert edges[0].area_m2 / volume == pytest.approx(20)
    assert edges[1].area_m2 / volume == pytest.approx(10)


def test_invalid_geometry_rejected():
    with pytest.raises(ValueError):
        Case.model_validate(
            dict(
                radius_m=0,
                length_m=0.2,
                reference_ion_density_m3=1e16,
                total_nuclei_density_m3=1e20,
                radial_ratio=0.45,
                radial_speed_m_s=500,
                axial_ratio=0.2,
                axial_speed_m_s=500,
                source_reference="synthetic",
            )
        )
