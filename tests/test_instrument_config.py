from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from arspectwin.instrument import (
    GeneralSpectrometerConfig,
    load_general_spectrometer_config,
)


def test_repository_generic_config_is_explicitly_assumption_only() -> None:
    path = Path(__file__).parents[1] / "configs" / "instruments" / "generic_silicon_oes_v1.yaml"
    loaded = load_general_spectrometer_config(path)
    assert loaded.config.simulation_assumption_only
    assert loaded.model.pixel_edges_m.size == 2049
    assert loaded.model.pixel_edges_m[0] == pytest.approx(200e-9)
    assert loaded.model.pixel_edges_m[-1] == pytest.approx(1100e-9)
    assert loaded.config.curve_out_of_bounds_policy == "error"
    assert loaded.model.curve_out_of_bounds_policy == "error"
    assert loaded.file_hash.startswith("sha256:")


def test_config_rejects_mismatched_ilsf_arrays() -> None:
    with pytest.raises(ValidationError, match="ILSF arrays"):
        GeneralSpectrometerConfig(
            schema_version="1.0.0",
            model_id="invalid-test-model",
            simulation_assumption_only=True,
            wavelength_medium="air",
            wavelength_min_nm=200.0,
            wavelength_max_nm=1100.0,
            pixel_count=10,
            ilsf_wavelength_nm=(200.0, 1100.0),
            ilsf_fwhm_nm=(0.5,),
            ilsf_lorentz_fraction=(0.0, 0.0),
            response_wavelength_nm=(200.0, 1100.0),
            relative_response=(1.0, 1.0),
            exposure_s=0.1,
            conversion_counts_m2_sr_per_joule=1.0,
            dark_rate_counts_s=0.0,
            read_noise_std_counts=0.0,
            full_well_counts=100.0,
            adc_bits=8,
            nonlinearity_curvature=0.0,
        )
