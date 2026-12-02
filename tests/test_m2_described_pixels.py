import numpy as np
import pytest

from arspectwin.learn.m1_frozen_predictor import pin
from workflows.export_m2_described_pixels import PRODUCER, validate_axes, validate_metadata


def test_validate_metadata_rejects_unbound_or_missing_fields(tmp_path):
    path = tmp_path / "request.json"
    path.write_text("{}", encoding="utf-8")
    snapshot = pin(path)
    m = dict(
        direct_producer=pin(PRODUCER),
        instrument_request_snapshot=snapshot,
        pixel_coordinate="pixel_center_wavelength_nm",
        wavelength_medium="air",
    )
    assert validate_metadata(m, [snapshot]) == path
    with pytest.raises(ValueError, match="bound source"):
        validate_metadata(m, [])
    with pytest.raises(ValueError, match="direct producer"):
        validate_metadata({**m, "direct_producer": None}, [snapshot])
    with pytest.raises(ValueError, match="coordinate"):
        validate_metadata({**m, "pixel_coordinate": "wrong"}, [snapshot])


def test_reject_wrong_axes_and_counts():
    expected = np.array([400.0, 401.0])
    validate_axes([expected, expected], [np.ones(2), np.ones(2)], expected)
    with pytest.raises(ValueError, match="coordinates differ"):
        validate_axes([expected, expected + 1], [np.ones(2), np.ones(2)], expected)
    with pytest.raises(ValueError, match="invalid pixel"):
        validate_axes([expected, expected], [np.ones(2), np.array([1.0, -1.0])], expected)
