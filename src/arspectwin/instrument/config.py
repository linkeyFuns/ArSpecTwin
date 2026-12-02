"""YAML contract for generic spectrometer assumptions and future calibrated models."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.instrument.general import GeneralSpectrometerModel
from arspectwin.schemas import StrictModel, WavelengthMedium


class GeneralSpectrometerConfig(StrictModel):
    schema_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    model_id: str = Field(min_length=1)
    simulation_assumption_only: bool
    assumption_notes: tuple[str, ...] = ()
    wavelength_medium: WavelengthMedium
    wavelength_min_nm: float = Field(gt=0.0)
    wavelength_max_nm: float = Field(gt=0.0)
    pixel_count: int = Field(ge=2)
    ilsf_wavelength_nm: tuple[float, ...]
    ilsf_fwhm_nm: tuple[float, ...]
    ilsf_lorentz_fraction: tuple[float, ...]
    response_wavelength_nm: tuple[float, ...]
    relative_response: tuple[float, ...]
    exposure_s: float = Field(gt=0.0)
    conversion_counts_m2_sr_per_joule: float = Field(gt=0.0)
    dark_rate_counts_s: float = Field(ge=0.0)
    read_noise_std_counts: float = Field(ge=0.0)
    full_well_counts: float = Field(gt=0.0)
    adc_bits: int = Field(ge=1, le=32)
    nonlinearity_curvature: float = Field(gt=-1.0, lt=1.0)
    bad_pixel_indices: tuple[int, ...] = ()
    curve_out_of_bounds_policy: Literal["error", "constant_endpoint"] = "error"

    @model_validator(mode="after")
    def validate_curves_and_domain(self) -> GeneralSpectrometerConfig:
        if self.wavelength_max_nm <= self.wavelength_min_nm:
            raise ValueError("wavelength maximum must exceed wavelength minimum")
        curve_lengths = (
            len(self.ilsf_wavelength_nm),
            len(self.ilsf_fwhm_nm),
            len(self.ilsf_lorentz_fraction),
        )
        if len(set(curve_lengths)) != 1 or curve_lengths[0] < 2:
            raise ValueError("ILSF arrays must have matching lengths of at least two")
        response_lengths = (len(self.response_wavelength_nm), len(self.relative_response))
        if len(set(response_lengths)) != 1 or response_lengths[0] < 2:
            raise ValueError("response arrays must have matching lengths of at least two")
        return self

    def to_model(self) -> GeneralSpectrometerModel:
        """Convert explicit nm configuration fields to SI-core arrays."""

        return GeneralSpectrometerModel(
            model_id=self.model_id,
            wavelength_medium=self.wavelength_medium,
            pixel_edges_m=np.linspace(
                self.wavelength_min_nm * 1e-9,
                self.wavelength_max_nm * 1e-9,
                self.pixel_count + 1,
            ),
            ilsf_wavelength_m=np.asarray(self.ilsf_wavelength_nm) * 1e-9,
            ilsf_fwhm_m=np.asarray(self.ilsf_fwhm_nm) * 1e-9,
            ilsf_lorentz_fraction=np.asarray(self.ilsf_lorentz_fraction),
            response_wavelength_m=np.asarray(self.response_wavelength_nm) * 1e-9,
            response=np.asarray(self.relative_response),
            exposure_s=self.exposure_s,
            conversion_counts_m2_sr_per_joule=self.conversion_counts_m2_sr_per_joule,
            dark_rate_counts_s=self.dark_rate_counts_s,
            read_noise_std_counts=self.read_noise_std_counts,
            full_well_counts=self.full_well_counts,
            adc_bits=self.adc_bits,
            nonlinearity_curvature=self.nonlinearity_curvature,
            bad_pixel_indices=self.bad_pixel_indices,
            curve_out_of_bounds_policy=self.curve_out_of_bounds_policy,
        )


@dataclass(frozen=True)
class LoadedGeneralSpectrometerModel:
    config: GeneralSpectrometerConfig
    model: GeneralSpectrometerModel
    file_hash: str
    path: Path


def load_general_spectrometer_config(path: str | Path) -> LoadedGeneralSpectrometerModel:
    """Load, validate, hash, and convert a spectrometer YAML configuration."""

    file_path = Path(path).resolve()
    with file_path.open("r", encoding="utf-8") as stream:
        payload: Any = yaml.safe_load(stream)
    if not isinstance(payload, dict):
        raise ValueError("spectrometer configuration must be a YAML mapping")
    config = GeneralSpectrometerConfig.model_validate(payload)
    return LoadedGeneralSpectrometerModel(
        config=config,
        model=config.to_model(),
        file_hash=file_sha256(file_path),
        path=file_path,
    )
