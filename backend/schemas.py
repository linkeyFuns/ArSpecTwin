"""Pydantic request/response models for the FastAPI backend."""

from __future__ import annotations

from pydantic import BaseModel, Field


class SpectrumPreviewRequest(BaseModel):
    """Parameters for a synthetic single-line forward preview."""

    center_wavelength_nm: float = Field(default=750.0, gt=100.0, lt=2000.0)
    gaussian_sigma_pm: float = Field(default=20.0, ge=0.1, le=1e4)
    lorentz_hwhm_pm: float = Field(default=0.0, ge=0.0, le=1e4)
    integrated_radiance: float = Field(default=1e-3, ge=0.0)
    tau_scale: float = Field(default=0.2, ge=0.0, le=100.0)
    sample_count: int = Field(default=2001, ge=101, le=200001)


class SpectrumPreviewResponse(BaseModel):
    """Downsampled arrays plus conservation audit for the preview."""

    wavelength_nm: list[float]
    source_spectral_density: list[float]
    emergent_spectral_radiance: list[float]
    optical_depth: list[float]
    source_integral: float
    emergent_integral: float
    transfer_retained_fraction: float | None
    synthetic_test_only: bool
