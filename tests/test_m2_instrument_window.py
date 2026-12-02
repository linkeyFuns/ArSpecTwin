from pathlib import Path

import pytest

from arspectwin.learn.m1_frozen_predictor import read_json
from arspectwin.simulate.m2_population_spectrum_checked import PopulationSpectrumRequest
from workflows.simulate_m2_instrument_window import detector_request

pytestmark = pytest.mark.local_reports


def test_window_validation_and_pixel_geometry():
    spec = read_json(Path("reports/m2_te2p5_forward_20261025_v0.1.1/request.snapshot.json"))
    request = PopulationSpectrumRequest.model_validate(spec["spectrum_request"])
    result = detector_request(request, 700, 900, 2048)
    assert result.instrument.pixel_count == 2048
    assert result.instrument.wavelength_min_nm == 700
    assert result.instrument.wavelength_max_nm == 900
    assert result.instrument.relative_response == request.instrument.relative_response
    with pytest.raises(ValueError, match="window"):
        detector_request(request, 600, 900, 2048)
    with pytest.raises(ValueError):
        detector_request(request, 700, 900, 1)
