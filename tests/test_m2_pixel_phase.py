from pathlib import Path

import pytest

from arspectwin.instrument.config import GeneralSpectrometerConfig
from arspectwin.learn.m1_frozen_predictor import read_json
from workflows.compare_m2_pixel_phase import validate_phase

pytestmark = pytest.mark.local_reports


def test_half_pixel_phase_requires_fixed_span_and_settings():
    base = GeneralSpectrometerConfig.model_validate(
        read_json(Path("reports/m2_instrument_window_700_900_20261119_v0.1.0/instrument.json"))
    )
    width = (base.wavelength_max_nm - base.wavelength_min_nm) / base.pixel_count
    shifted = base.model_copy(
        update=dict(
            wavelength_min_nm=base.wavelength_min_nm + width / 2,
            wavelength_max_nm=base.wavelength_max_nm + width / 2,
        )
    )
    assert validate_phase(base, shifted) == pytest.approx(width)
    with pytest.raises(ValueError, match="half-pixel"):
        validate_phase(base, base)
    with pytest.raises(ValueError, match="only detector"):
        validate_phase(base, shifted.model_copy(update={"exposure_s": base.exposure_s * 2}))
