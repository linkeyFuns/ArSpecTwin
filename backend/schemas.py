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


class SyntheticRunRequest(BaseModel):
    """Synthetic run parameters in human-friendly units (converted to metres in the router)."""

    seed: int = Field(default=0, ge=0)
    wavelength_min_nm: float = Field(default=730.0, gt=0.0)
    wavelength_max_nm: float = Field(default=770.0, gt=0.0)
    sample_count: int = Field(default=401, ge=3, le=10001)
    line_center_nm: float = Field(default=750.0, gt=0.0)
    line_sigma_pm: float = Field(default=150.0, gt=0.0)
    tau_scale: float = Field(default=0.2, ge=0.0)
    scan_center_count: int = Field(default=9, ge=1)
    trigger_count: int = Field(default=3, ge=1)
    repeat_count: int = Field(default=2, ge=1)
    time_bin_count: int = Field(default=4, ge=1)
    time_bin_width_s: float = Field(default=0.25, gt=0.0)
    trigger_interval_s: float = Field(default=1.0, gt=0.0)


class RunResultResponse(BaseModel):
    """Summary of one synthetic run plus arrays for plotting."""

    run_id: str
    status: str
    reason_code: str | None
    message: str | None
    synthetic_test_only: bool
    artifact_count: int | None
    manifest_sha256: str | None
    receipt_sha256: str | None
    wavelength_nm: list[float]
    emergent_spectral_radiance: list[float]
    optical_depth: list[float]
    scan_center_nm: list[float]
    scan_time_bins_s: list[float]
    scan_trigger_times_s: list[float]
    scan_counts: list[list[list[list[float]]]]
    scan_expected_counts: list[list[list[list[float]]]]
    scan_accumulated_counts: list[list[list[float]]]
    forward_audit: dict[str, float | None]


class RunArtifactResult(BaseModel):
    """Validation summary for an existing run directory."""

    run_id: str
    status: str
    reason_code: str | None
    message: str | None
    artifact_count: int | None


class RunBackupResult(BaseModel):
    """Portable backup outcome."""

    run_id: str
    status: str
    reason_code: str | None
    archive: str | None
    receipt: str | None


class RunRestoreResult(BaseModel):
    """Portable restore outcome."""

    run_id: str
    status: str
    reason_code: str | None
    restored: str | None


class LineFitRequest(BaseModel):
    """Fit line centre and width against a synthetic observed spectrum."""

    line_center_nm: float = Field(default=750.0, gt=100.0, lt=2000.0)
    line_sigma_pm: float = Field(default=150.0, gt=0.0)
    amplitude: float = Field(default=1e-3, gt=0.0)
    tau_scale: float = Field(default=0.2, ge=0.0)
    noise_scale: float = Field(default=0.05, ge=0.0, le=1.0)
    initial_center_nm: float = Field(default=752.0, gt=100.0, lt=2000.0)
    initial_sigma_pm: float = Field(default=180.0, gt=0.0)
    max_evaluations: int = Field(default=200, ge=1, le=10000)
    sample_count: int = Field(default=201, ge=51, le=10001)


class LineFitAttempt(BaseModel):
    """One bounded-fit start attempt."""

    start_index: int
    status: str
    evaluations: int | None
    objective: float | None
    message: str


class LineFitResponse(BaseModel):
    """Fit outcome plus observed and fitted curves for plotting."""

    status: str
    reason_code: str | None
    true_center_nm: float
    true_sigma_pm: float
    fitted_center_nm: float | None
    fitted_sigma_pm: float | None
    objective: float | None
    evaluations: int
    attempts: list[LineFitAttempt]
    wavelength_nm: list[float]
    observed: list[float]
    fitted: list[float]


class PortalArgument(BaseModel):
    """One CLI argument accepted by a legacy portal script."""

    name: str
    required: bool
    kind: str
    default: object | None = None
    choices: list[str] | None = None
    help: str = ""
    positional: bool = False


class PortalInfo(BaseModel):
    """One legacy M1/M2 web portal discovered from its serve workflow."""

    name: str
    description: str
    script: str
    category: str
    arguments: list[PortalArgument]
    running: bool = False
    url: str | None = None
    pid: int | None = None
    last_error: str | None = None


class PortalListResponse(BaseModel):
    """All legacy portals available to start from the unified workbench."""

    portals: list[PortalInfo]


class PortalLaunchRequest(BaseModel):
    """Values for a portal script's declared CLI arguments."""

    values: dict[str, object] = {}


class PortalLaunchResult(BaseModel):
    """Result of starting or stopping one portal service."""

    name: str
    status: str
    url: str | None = None
    pid: int | None = None
    message: str | None = None
