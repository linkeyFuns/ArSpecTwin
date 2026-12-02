import pytest

from workflows.build_m2_excited_return import Case
from workflows.run_m2_return_comparison import COMPARISON_FIELDS, validate_baseline


def test_only_matched_conditions_allow_fraction_comparison():
    values = dict(
        radius_m=0.1,
        length_m=0.2,
        reference_ion_density_m3=1e16,
        total_nuclei_density_m3=1e20,
        radial_ratio=0.45,
        radial_speed_m_s=500,
        axial_ratio=0.2,
        axial_speed_m_s=500,
        source_reference="hypothetical",
        excited_fraction=0.05,
        excited_state_id="excited",
    )
    case = Case.model_validate(values)
    baseline = {key: values[key] for key in COMPARISON_FIELDS}
    validate_baseline(case, baseline)
    for key in COMPARISON_FIELDS:
        with pytest.raises(ValueError, match="conditions differ"):
            validate_baseline(case, {**baseline, key: baseline[key] * 2})
    del baseline["radius_m"]
    with pytest.raises(ValueError, match="missing comparison fields"):
        validate_baseline(case, baseline)
