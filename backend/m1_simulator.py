"""Thin service bridging HTTP requests to the M1 public-DB + instrument forward preview.

This service never reimplements atomic populations, line shapes, ILSF convolution, or artifact
hashing. It validates inputs, writes versioned YAML inputs inside ``runs/m1-sim/<run_id>/``,
delegates to ``arspectwin.simulate.preview``, and returns strictly typed payloads with repo-relative
paths only. Real experimental intake interfaces (``EXP-AR-v1.0.0``) remain completely separate.
"""

from __future__ import annotations

import math
import uuid
from pathlib import Path

import numpy as np
import yaml
from pydantic import BaseModel, Field, model_validator

from arspectwin.atomic import (
    load_atomic_snapshot,
    load_line_selection,
    match_line_selection,
)
from arspectwin.instrument.config import (
    GeneralSpectrometerConfig,
    LoadedGeneralSpectrometerModel,
    load_general_spectrometer_config,
)
from arspectwin.simulate.grid_convergence import M1GridConvergenceError
from arspectwin.simulate.preview import (
    build_m1_simulation_preview,
    load_m1_simulation_preview_config,
    validate_m1_simulation_preview_artifact,
    write_m1_simulation_preview,
)
from backend.runs import PROJECT_ROOT, RUN_ID_PATTERN, RUNS_ROOT, display_path

DEFAULT_ATOMIC_SNAPSHOT = (
    PROJECT_ROOT / "data" / "processed" / "ar_i_4p4s_650_950_nist_asd_5.12_20260911.yaml"
)
DEFAULT_LINE_SELECTION = (
    PROJECT_ROOT / "configs" / "models" / "ar_i_m0_line_selection_v0.1.0.yaml"
)
DEFAULT_PREVIEW_TEMPLATE = (
    PROJECT_ROOT
    / "configs"
    / "simulate"
    / "ar_i_m1_pre_experiment_preview_grid_checked_v0.1.1.yaml"
)
DEFAULT_INSTRUMENTS_DIR = PROJECT_ROOT / "configs" / "instruments"
DEFAULT_SIM_RUNS_ROOT = RUNS_ROOT / "m1-sim"

ARTIFACT_RELATIVE_PATHS: dict[str, tuple[str, ...]] = {
    "spectrum-preview.manifest.json": ("output", "spectrum-preview.manifest.json"),
    "spectrum-preview.npz": ("output", "spectrum-preview.npz"),
    "spectrum-preview.png": ("output", "spectrum-preview.png"),
    "instrument-config.yaml": ("instrument-config.yaml",),
    "preview-config.yaml": ("preview-config.yaml",),
}


class SimulatorUnavailableError(RuntimeError):
    """Raised when required local public-database files are absent or invalid."""


class SimulatorInvalidRequestError(ValueError):
    """Raised when simulation or instrument parameters fail contract validation."""


class SimulatorNotFoundError(LookupError):
    """Raised when a requested simulation run or artifact does not exist."""


class AtomicSourceSummary(BaseModel):
    """Provenance metadata for one public atomic source record."""

    source_id: str
    source_version: str
    access_date: str
    source_hash: str
    license_status: str


class InstrumentPresetSummary(BaseModel):
    """Editable instrument assumption preset loaded from ``configs/instruments/*.yaml``."""

    preset_id: str
    path: str
    model_id: str
    file_sha256: str
    wavelength_medium: str
    wavelength_min_nm: float
    wavelength_max_nm: float
    pixel_count: int
    ilsf_wavelength_nm: list[float]
    ilsf_fwhm_nm: list[float]
    ilsf_lorentz_fraction: list[float]
    response_wavelength_nm: list[float]
    relative_response: list[float]
    exposure_s: float
    conversion_counts_m2_sr_per_joule: float
    dark_rate_counts_s: float
    read_noise_std_counts: float
    full_well_counts: float
    adc_bits: int
    nonlinearity_curvature: float
    curve_out_of_bounds_policy: str
    assumption_notes: list[str]


class M1DefaultPlasmaAssumptions(BaseModel):
    """Default M1 simulation assumptions read from the repository preview template."""

    excitation_temperature_eV: float
    total_upper_column_density_m2: float
    intrinsic_gaussian_sigma_pm: float
    intrinsic_lorentz_hwhm_pm: float
    plot_wavelength_min_nm: float
    plot_wavelength_max_nm: float
    source_grid_points: int
    enable_grid_convergence: bool


class M1SimulatorStatusResponse(BaseModel):
    """Availability status of the public-DB M1 forward simulator."""

    available: bool
    message: str | None
    missing: list[str]
    atomic_snapshot: str
    line_selection: str
    instrument_preset_count: int
    simulation_assumption_only: bool = True
    experimental_interface_preserved: bool = True
    experimental_intake_contract: str = "EXP-AR-v1.0.0"


class M1SimulatorCatalogResponse(BaseModel):
    """Public atomic snapshot, line selection, and instrument presets available for M1 runs."""

    simulation_assumption_only: bool = True
    experimental_validation: bool = False
    atomic_snapshot_id: str
    atomic_snapshot_path: str
    atomic_snapshot_sha256: str
    species: str
    wavelength_medium: str
    level_count: int
    transition_count: int
    source_records: list[AtomicSourceSummary]
    line_selection_id: str
    line_selection_path: str
    line_selection_sha256: str
    line_selection_review_status: str
    selected_line_count: int
    selected_wavelengths_nm: list[float]
    instrument_presets: list[InstrumentPresetSummary]
    default_plasma: M1DefaultPlasmaAssumptions


class InstrumentParametersOverride(BaseModel):
    """Optional user overrides applied on top of a chosen instrument preset."""

    model_id: str | None = Field(default=None, min_length=1, max_length=96)
    wavelength_min_nm: float | None = Field(default=None, gt=0.0)
    wavelength_max_nm: float | None = Field(default=None, gt=0.0)
    pixel_count: int | None = Field(default=None, ge=2, le=65536)
    ilsf_fwhm_nm: float | None = Field(default=None, gt=0.0)
    ilsf_lorentz_fraction: float | None = Field(default=None, ge=0.0, le=1.0)
    ilsf_wavelength_nm: list[float] | None = None
    ilsf_fwhm_curve_nm: list[float] | None = None
    ilsf_lorentz_curve: list[float] | None = None
    response_wavelength_nm: list[float] | None = None
    relative_response: list[float] | None = None
    exposure_s: float | None = Field(default=None, gt=0.0)
    conversion_counts_m2_sr_per_joule: float | None = Field(default=None, gt=0.0)
    dark_rate_counts_s: float | None = Field(default=None, ge=0.0)
    read_noise_std_counts: float | None = Field(default=None, ge=0.0)
    full_well_counts: float | None = Field(default=None, gt=0.0)
    adc_bits: int | None = Field(default=None, ge=1, le=32)
    nonlinearity_curvature: float | None = Field(default=None, gt=-1.0, lt=1.0)

    @model_validator(mode="after")
    def validate_finite_values(self) -> InstrumentParametersOverride:
        scalars = (
            self.wavelength_min_nm,
            self.wavelength_max_nm,
            self.ilsf_fwhm_nm,
            self.ilsf_lorentz_fraction,
            self.exposure_s,
            self.conversion_counts_m2_sr_per_joule,
            self.dark_rate_counts_s,
            self.read_noise_std_counts,
            self.full_well_counts,
            self.nonlinearity_curvature,
        )
        for value in scalars:
            if value is not None and not math.isfinite(value):
                raise ValueError("instrument numeric overrides must be finite")
        return self


class M1SimulationRunRequest(BaseModel):
    """Inputs for one traceable M1 public-DB + instrument forward simulation."""

    instrument_preset: str = Field(default="generic_silicon_oes_v1", min_length=1, max_length=128)
    instrument_overrides: InstrumentParametersOverride | None = None
    excitation_temperature_eV: float = Field(default=1.5, gt=0.0, le=100.0)
    total_upper_column_density_m2: float = Field(default=1.0e10, gt=0.0)
    intrinsic_gaussian_sigma_pm: float = Field(default=20.0, gt=0.0, le=1.0e5)
    intrinsic_lorentz_hwhm_pm: float = Field(default=0.0, ge=0.0, le=1.0e5)
    plot_wavelength_min_nm: float = Field(default=650.0, gt=0.0)
    plot_wavelength_max_nm: float = Field(default=950.0, gt=0.0)
    source_grid_points: int = Field(default=45001, ge=2001, le=200001)
    enable_grid_convergence: bool = True

    @model_validator(mode="after")
    def validate_finite_bounds(self) -> M1SimulationRunRequest:
        values = (
            self.excitation_temperature_eV,
            self.total_upper_column_density_m2,
            self.intrinsic_gaussian_sigma_pm,
            self.intrinsic_lorentz_hwhm_pm,
            self.plot_wavelength_min_nm,
            self.plot_wavelength_max_nm,
        )
        if any(not math.isfinite(value) for value in values):
            raise ValueError("M1 simulation parameters must be finite")
        if self.plot_wavelength_max_nm <= self.plot_wavelength_min_nm:
            raise ValueError("plot_wavelength_max_nm must exceed plot_wavelength_min_nm")
        return self


class M1SimulatedLineRow(BaseModel):
    """Authoritative per-line summary directly from ``AtomicM1Spectrum``."""

    transition_id: str
    wavelength_nm: float
    wavelength_medium: str
    upper_level_id: str
    lower_level_id: str
    upper_energy_eV: float
    einstein_a_s: float
    integrated_radiance_W_m2_sr: float
    relative_radiance_fraction: float


class M1UpperLevelRow(BaseModel):
    """Authoritative Boltzmann upper-level population directly from ``AtomicM1Spectrum``."""

    level_id: str
    energy_eV: float
    degeneracy: int
    relative_population: float


class M1ThroughputAuditSummary(BaseModel):
    """Spectral throughput audit returned by the core detector forward model."""

    source_spectral_integral_W_m2_sr: float
    response_weighted_spectral_integral_W_m2_sr: float
    broadened_spectral_integral_W_m2_sr: float
    detector_band_spectral_integral_W_m2_sr: float
    response_weighted_to_source_ratio: float | None
    ilsf_retained_fraction: float | None
    detector_band_retained_fraction: float | None
    expected_signal_counts_sum: float
    expected_dark_counts_sum: float
    expected_total_counts_sum: float


class M1GridConvergenceSummary(BaseModel):
    """Summary of the core M1 source-grid convergence audit when enabled."""

    status: str
    relative_tolerance: float
    refinement_levels: int
    final_source_grid_points: int
    final_relative_l1_difference: float | None
    final_max_peak_difference: float | None


class M1SimulationRunResponse(BaseModel):
    """Full traceable output of one public-DB M1 forward simulation."""

    run_id: str
    status: str
    simulation_assumption_only: bool = True
    experimental_validation: bool = False
    excitation_temperature_note: str
    atomic_snapshot_id: str
    atomic_snapshot_sha256: str
    line_selection_id: str
    line_selection_sha256: str
    line_selection_review_status: str
    instrument_model_id: str
    instrument_preset: str
    instrument_config_sha256: str
    manifest_sha256: str
    arrays_sha256: str
    figure_sha256: str
    wavelength_medium: str
    source_grid_points: int
    pixel_count: int
    selected_line_count: int
    saturated_pixel_count: int
    bad_pixel_count: int
    peak_detector_counts: float
    full_well_counts: float
    total_integrated_line_radiance_W_m2_sr: float
    plot_wavelength_min_nm: float
    plot_wavelength_max_nm: float
    grid_convergence: M1GridConvergenceSummary | None
    spectral_throughput_audit: M1ThroughputAuditSummary
    lines: list[M1SimulatedLineRow]
    upper_levels: list[M1UpperLevelRow]
    intrinsic_wavelength_nm: list[float]
    intrinsic_spectral_density_W_m2_sr_nm: list[float]
    pixel_centers_nm: list[float]
    pixel_edges_nm: list[float]
    detector_counts: list[float]
    expected_linear_counts: list[float]
    saturated_mask: list[bool]
    artifacts: list[str]


class M1SimulationValidateResponse(BaseModel):
    """Independent artifact hash and alignment re-validation result."""

    run_id: str
    status: str
    preview_id: str
    source_grid_points: int
    pixel_count: int
    selected_line_count: int
    manifest_sha256: str
    arrays_sha256: str
    figure_sha256: str


def _sanitize_error(error: Exception) -> str:
    """Replace absolute repository prefixes in exception text with repo-relative paths."""

    text = str(error)
    root = str(PROJECT_ROOT.resolve())
    posix_root = PROJECT_ROOT.resolve().as_posix()
    for prefix in (root + "\\", root + "/", root, posix_root + "/", posix_root):
        if prefix in text:
            text = text.replace(prefix, "")
    return f"{type(error).__name__}: {text}"


def _preset_summary(
    preset_id: str, loaded: LoadedGeneralSpectrometerModel
) -> InstrumentPresetSummary:
    cfg = loaded.config
    return InstrumentPresetSummary(
        preset_id=preset_id,
        path=display_path(loaded.path),
        model_id=cfg.model_id,
        file_sha256=loaded.file_hash,
        wavelength_medium=cfg.wavelength_medium.value,
        wavelength_min_nm=cfg.wavelength_min_nm,
        wavelength_max_nm=cfg.wavelength_max_nm,
        pixel_count=cfg.pixel_count,
        ilsf_wavelength_nm=list(cfg.ilsf_wavelength_nm),
        ilsf_fwhm_nm=list(cfg.ilsf_fwhm_nm),
        ilsf_lorentz_fraction=list(cfg.ilsf_lorentz_fraction),
        response_wavelength_nm=list(cfg.response_wavelength_nm),
        relative_response=list(cfg.relative_response),
        exposure_s=cfg.exposure_s,
        conversion_counts_m2_sr_per_joule=cfg.conversion_counts_m2_sr_per_joule,
        dark_rate_counts_s=cfg.dark_rate_counts_s,
        read_noise_std_counts=cfg.read_noise_std_counts,
        full_well_counts=cfg.full_well_counts,
        adc_bits=cfg.adc_bits,
        nonlinearity_curvature=cfg.nonlinearity_curvature,
        curve_out_of_bounds_policy=cfg.curve_out_of_bounds_policy,
        assumption_notes=list(cfg.assumption_notes),
    )


class M1SimulatorService:
    """Traceable M1 public-DB + configurable-instrument simulator service."""

    def __init__(
        self,
        *,
        atomic_snapshot: Path = DEFAULT_ATOMIC_SNAPSHOT,
        line_selection: Path = DEFAULT_LINE_SELECTION,
        preview_template: Path = DEFAULT_PREVIEW_TEMPLATE,
        instruments_dir: Path = DEFAULT_INSTRUMENTS_DIR,
        runs_root: Path = DEFAULT_SIM_RUNS_ROOT,
    ) -> None:
        self._atomic_snapshot = atomic_snapshot
        self._line_selection = line_selection
        self._preview_template = preview_template
        self._instruments_dir = instruments_dir
        self._runs_root = runs_root

    def _discover_presets(
        self, medium: str | None = None
    ) -> dict[str, LoadedGeneralSpectrometerModel]:
        presets: dict[str, LoadedGeneralSpectrometerModel] = {}
        if not self._instruments_dir.is_dir():
            return presets
        paths = sorted(self._instruments_dir.glob("*.yaml"))
        # Put generic_silicon_oes_v1 first so it is always the default UI choice.
        paths.sort(key=lambda p: (0 if p.stem == "generic_silicon_oes_v1" else 1, p.stem))
        for path in paths:
            try:
                loaded = load_general_spectrometer_config(path)
            except Exception:
                continue
            if not loaded.config.simulation_assumption_only:
                continue
            if medium is not None and loaded.config.wavelength_medium.value != medium:
                continue
            presets[path.stem] = loaded
        return presets

    def _missing_paths(self) -> list[str]:
        missing: list[str] = []
        for path in (self._atomic_snapshot, self._line_selection):
            if not path.is_file():
                missing.append(display_path(path))
        return missing

    def status(self) -> M1SimulatorStatusResponse:
        missing = self._missing_paths()
        presets = self._discover_presets()
        if not presets:
            missing.append(display_path(self._instruments_dir))
        if missing:
            return M1SimulatorStatusResponse(
                available=False,
                message="missing required public database or instrument presets: "
                + ", ".join(missing),
                missing=missing,
                atomic_snapshot=display_path(self._atomic_snapshot),
                line_selection=display_path(self._line_selection),
                instrument_preset_count=len(presets),
            )
        try:
            atomic = load_atomic_snapshot(self._atomic_snapshot)
            selection = load_line_selection(self._line_selection)
            transitions = match_line_selection(atomic.snapshot, selection)
            medium = transitions[0].wavelength_medium.value
            matching_presets = self._discover_presets(medium=medium)
            if not matching_presets:
                raise ValueError(f"no simulation instrument preset matches medium={medium}")
        except Exception as error:
            return M1SimulatorStatusResponse(
                available=False,
                message=_sanitize_error(error),
                missing=[],
                atomic_snapshot=display_path(self._atomic_snapshot),
                line_selection=display_path(self._line_selection),
                instrument_preset_count=len(presets),
            )
        return M1SimulatorStatusResponse(
            available=True,
            message=None,
            missing=[],
            atomic_snapshot=display_path(self._atomic_snapshot),
            line_selection=display_path(self._line_selection),
            instrument_preset_count=len(matching_presets),
        )

    def _default_plasma(self) -> M1DefaultPlasmaAssumptions:
        if self._preview_template.is_file():
            try:
                tpl = load_m1_simulation_preview_config(self._preview_template).config
                return M1DefaultPlasmaAssumptions(
                    excitation_temperature_eV=tpl.excitation_temperature_eV,
                    total_upper_column_density_m2=tpl.total_upper_column_density_m2,
                    intrinsic_gaussian_sigma_pm=tpl.intrinsic_gaussian_sigma_m * 1e12,
                    intrinsic_lorentz_hwhm_pm=tpl.intrinsic_lorentz_hwhm_m * 1e12,
                    plot_wavelength_min_nm=tpl.plot_wavelength_min_nm,
                    plot_wavelength_max_nm=tpl.plot_wavelength_max_nm,
                    source_grid_points=tpl.source_grid_points,
                    enable_grid_convergence=tpl.grid_convergence_relative_tolerance is not None,
                )
            except Exception:
                pass
        return M1DefaultPlasmaAssumptions(
            excitation_temperature_eV=1.5,
            total_upper_column_density_m2=1.0e10,
            intrinsic_gaussian_sigma_pm=20.0,
            intrinsic_lorentz_hwhm_pm=0.0,
            plot_wavelength_min_nm=650.0,
            plot_wavelength_max_nm=950.0,
            source_grid_points=45001,
            enable_grid_convergence=True,
        )

    def catalog(self) -> M1SimulatorCatalogResponse:
        missing = self._missing_paths()
        if missing:
            raise SimulatorUnavailableError(
                "missing required public database files: " + ", ".join(missing)
            )
        try:
            atomic = load_atomic_snapshot(self._atomic_snapshot)
            selection = load_line_selection(self._line_selection)
            transitions = match_line_selection(atomic.snapshot, selection)
        except Exception as error:
            raise SimulatorUnavailableError(_sanitize_error(error)) from error
        medium = transitions[0].wavelength_medium.value
        presets = self._discover_presets(medium=medium)
        if not presets:
            raise SimulatorUnavailableError(
                f"no simulation-assumption-only instrument preset found for medium={medium}"
            )
        species = ", ".join(sorted({level.species for level in atomic.snapshot.levels}))
        return M1SimulatorCatalogResponse(
            atomic_snapshot_id=atomic.snapshot.snapshot_id,
            atomic_snapshot_path=display_path(atomic.path),
            atomic_snapshot_sha256=atomic.file_hash,
            species=species,
            wavelength_medium=medium,
            level_count=len(atomic.snapshot.levels),
            transition_count=len(atomic.snapshot.transitions),
            source_records=[
                AtomicSourceSummary(
                    source_id=src.source_id,
                    source_version=src.source_version,
                    access_date=src.access_date.isoformat(),
                    source_hash=src.source_hash,
                    license_status=src.license_status.value,
                )
                for src in atomic.snapshot.sources
            ],
            line_selection_id=selection.selection_id,
            line_selection_path=display_path(self._line_selection),
            line_selection_sha256=load_m1_line_selection_hash(self._line_selection),
            line_selection_review_status=selection.review_status,
            selected_line_count=len(transitions),
            selected_wavelengths_nm=[t.wavelength_nm for t in transitions],
            instrument_presets=[
                _preset_summary(preset_id, loaded) for preset_id, loaded in presets.items()
            ],
            default_plasma=self._default_plasma(),
        )

    def _run_dir(self, run_id: str) -> Path:
        if not RUN_ID_PATTERN.fullmatch(run_id):
            raise SimulatorInvalidRequestError(
                "run_id must be the 12-character hexadecimal id issued by simulator run"
            )
        root = self._runs_root.resolve()
        resolved = (root / run_id).resolve()
        if not resolved.is_relative_to(root):
            raise SimulatorInvalidRequestError("run_id resolves outside the simulator runs root")
        return resolved

    def _build_instrument_config(
        self,
        preset: LoadedGeneralSpectrometerModel,
        overrides: InstrumentParametersOverride | None,
    ) -> GeneralSpectrometerConfig:
        base = preset.config.model_dump(mode="python")
        # Always preserve simulation-assumption boundary and matching wavelength medium.
        base["simulation_assumption_only"] = True
        if overrides is None:
            return GeneralSpectrometerConfig.model_validate(base)

        if overrides.model_id is not None:
            base["model_id"] = overrides.model_id
        if overrides.wavelength_min_nm is not None:
            base["wavelength_min_nm"] = overrides.wavelength_min_nm
        if overrides.wavelength_max_nm is not None:
            base["wavelength_max_nm"] = overrides.wavelength_max_nm
        if overrides.pixel_count is not None:
            base["pixel_count"] = overrides.pixel_count
        if overrides.exposure_s is not None:
            base["exposure_s"] = overrides.exposure_s
        if overrides.conversion_counts_m2_sr_per_joule is not None:
            base["conversion_counts_m2_sr_per_joule"] = (
                overrides.conversion_counts_m2_sr_per_joule
            )
        if overrides.dark_rate_counts_s is not None:
            base["dark_rate_counts_s"] = overrides.dark_rate_counts_s
        if overrides.read_noise_std_counts is not None:
            base["read_noise_std_counts"] = overrides.read_noise_std_counts
        if overrides.full_well_counts is not None:
            base["full_well_counts"] = overrides.full_well_counts
        if overrides.adc_bits is not None:
            base["adc_bits"] = overrides.adc_bits
        if overrides.nonlinearity_curvature is not None:
            base["nonlinearity_curvature"] = overrides.nonlinearity_curvature

        w_min = float(base["wavelength_min_nm"])
        w_max = float(base["wavelength_max_nm"])
        w_mid = 0.5 * (w_min + w_max)

        # Custom multi-point ILSF curves take precedence; otherwise apply scalar FWHM/Lorentz
        # overrides across the instrument domain without silently extrapolating custom curves.
        if (
            overrides.ilsf_wavelength_nm is not None
            or overrides.ilsf_fwhm_curve_nm is not None
            or overrides.ilsf_lorentz_curve is not None
        ):
            if (
                overrides.ilsf_wavelength_nm is None
                or overrides.ilsf_fwhm_curve_nm is None
                or overrides.ilsf_lorentz_curve is None
            ):
                raise SimulatorInvalidRequestError(
                    "custom ILSF curves require ilsf_wavelength_nm, ilsf_fwhm_curve_nm, "
                    "and ilsf_lorentz_curve together"
                )
            base["ilsf_wavelength_nm"] = tuple(overrides.ilsf_wavelength_nm)
            base["ilsf_fwhm_nm"] = tuple(overrides.ilsf_fwhm_curve_nm)
            base["ilsf_lorentz_fraction"] = tuple(overrides.ilsf_lorentz_curve)
        elif (
            overrides.ilsf_fwhm_nm is not None
            or overrides.ilsf_lorentz_fraction is not None
            or overrides.wavelength_min_nm is not None
            or overrides.wavelength_max_nm is not None
        ):
            fwhm = (
                overrides.ilsf_fwhm_nm
                if overrides.ilsf_fwhm_nm is not None
                else float(preset.config.ilsf_fwhm_nm[0])
            )
            lorentz = (
                overrides.ilsf_lorentz_fraction
                if overrides.ilsf_lorentz_fraction is not None
                else float(preset.config.ilsf_lorentz_fraction[0])
            )
            base["ilsf_wavelength_nm"] = (w_min, w_mid, w_max)
            base["ilsf_fwhm_nm"] = (fwhm, fwhm, fwhm)
            base["ilsf_lorentz_fraction"] = (lorentz, lorentz, lorentz)

        if overrides.response_wavelength_nm is not None or overrides.relative_response is not None:
            if overrides.response_wavelength_nm is None or overrides.relative_response is None:
                raise SimulatorInvalidRequestError(
                    "custom response curve requires response_wavelength_nm and relative_response"
                )
            base["response_wavelength_nm"] = tuple(overrides.response_wavelength_nm)
            base["relative_response"] = tuple(overrides.relative_response)
        elif overrides.wavelength_min_nm is not None or overrides.wavelength_max_nm is not None:
            # Only resize flat preset response endpoints when the user changed the wavelength span.
            unique_response = set(preset.config.relative_response)
            if len(unique_response) == 1:
                flat = float(preset.config.relative_response[0])
                base["response_wavelength_nm"] = (w_min, w_max)
                base["relative_response"] = (flat, flat)

        # Drop bad pixel indices outside the new pixel_count if pixel_count was shrunk.
        pixel_count = int(base["pixel_count"])
        base["bad_pixel_indices"] = tuple(
            idx for idx in preset.config.bad_pixel_indices if 0 <= idx < pixel_count
        )
        base["assumption_notes"] = tuple(preset.config.assumption_notes) + (
            "Web workbench simulation override; not an experimental spectrometer calibration.",
        )
        try:
            return GeneralSpectrometerConfig.model_validate(base)
        except Exception as error:
            raise SimulatorInvalidRequestError(_sanitize_error(error)) from error

    def run(self, request: M1SimulationRunRequest) -> M1SimulationRunResponse:
        missing = self._missing_paths()
        if missing:
            raise SimulatorUnavailableError(
                "missing required public database files: " + ", ".join(missing)
            )
        try:
            atomic = load_atomic_snapshot(self._atomic_snapshot)
            selection = load_line_selection(self._line_selection)
            transitions = match_line_selection(atomic.snapshot, selection)
        except Exception as error:
            raise SimulatorUnavailableError(_sanitize_error(error)) from error

        medium = transitions[0].wavelength_medium.value
        presets = self._discover_presets(medium=medium)
        preset = presets.get(request.instrument_preset)
        if preset is None:
            raise SimulatorInvalidRequestError(
                f"unknown or incompatible instrument preset: {request.instrument_preset}"
            )

        instrument_cfg = self._build_instrument_config(preset, request.instrument_overrides)
        source_min_nm = instrument_cfg.wavelength_min_nm
        source_max_nm = instrument_cfg.wavelength_max_nm
        if (
            request.plot_wavelength_min_nm < source_min_nm
            or request.plot_wavelength_max_nm > source_max_nm
        ):
            raise SimulatorInvalidRequestError(
                f"plot wavelength range [{request.plot_wavelength_min_nm}, "
                f"{request.plot_wavelength_max_nm}] nm must lie inside instrument range "
                f"[{source_min_nm}, {source_max_nm}] nm"
            )

        run_id = uuid.uuid4().hex[:12]
        self._runs_root.mkdir(parents=True, exist_ok=True)
        run_dir = self._run_dir(run_id)
        run_dir.mkdir(parents=True, exist_ok=False)

        instrument_path = run_dir / "instrument-config.yaml"
        instrument_payload = instrument_cfg.model_dump(mode="json")
        instrument_path.write_text(
            yaml.safe_dump(instrument_payload, sort_keys=False, allow_unicode=True),
            encoding="utf-8",
            newline="\n",
        )

        preview_payload: dict[str, object] = {
            "schema_version": "1.0.0",
            "preview_id": f"web-m1-{run_id}",
            "validation_status": "simulation_assumptions_unreviewed",
            "source_wavelength_min_nm": source_min_nm,
            "source_wavelength_max_nm": source_max_nm,
            "source_grid_points": request.source_grid_points,
            "plot_wavelength_min_nm": request.plot_wavelength_min_nm,
            "plot_wavelength_max_nm": request.plot_wavelength_max_nm,
            "excitation_temperature_eV": request.excitation_temperature_eV,
            "total_upper_column_density_m2": request.total_upper_column_density_m2,
            "intrinsic_gaussian_sigma_m": request.intrinsic_gaussian_sigma_pm * 1e-12,
            "intrinsic_lorentz_hwhm_m": request.intrinsic_lorentz_hwhm_pm * 1e-12,
            "max_ilsf_truncated_mass_fraction": 1.0e-3,
            "grid_convergence_relative_tolerance": (
                1.0e-3 if request.enable_grid_convergence else None
            ),
            "max_grid_refinements": 2 if request.enable_grid_convergence else 0,
        }
        preview_config_path = run_dir / "preview-config.yaml"
        preview_config_path.write_text(
            yaml.safe_dump(preview_payload, sort_keys=False, allow_unicode=True),
            encoding="utf-8",
            newline="\n",
        )

        try:
            preview = build_m1_simulation_preview(
                preview_config_path,
                self._atomic_snapshot,
                self._line_selection,
                instrument_path,
            )
            written = write_m1_simulation_preview(preview, run_dir / "output")
            validated = validate_m1_simulation_preview_artifact(written.output_directory)
        except (ValueError, M1GridConvergenceError) as error:
            raise SimulatorInvalidRequestError(_sanitize_error(error)) from error

        # Authoritative per-line and upper-level tables directly from core AtomicM1Spectrum.
        levels_by_id = {level.level_id: level for level in preview.atomic.snapshot.levels}
        line_radiances = preview.intrinsic.integrated_line_radiance_W_m2_sr
        total_line_radiance = float(np.sum(line_radiances))
        lines: list[M1SimulatedLineRow] = []
        for transition, rad in zip(preview.selected_transitions, line_radiances, strict=True):
            rad_val = float(rad)
            fraction = rad_val / total_line_radiance if total_line_radiance > 0.0 else 0.0
            lines.append(
                M1SimulatedLineRow(
                    transition_id=transition.transition_id,
                    wavelength_nm=transition.wavelength_nm,
                    wavelength_medium=transition.wavelength_medium.value,
                    upper_level_id=transition.upper_level_id,
                    lower_level_id=transition.lower_level_id,
                    upper_energy_eV=levels_by_id[transition.upper_level_id].energy_eV,
                    einstein_a_s=transition.einstein_a_s,
                    integrated_radiance_W_m2_sr=rad_val,
                    relative_radiance_fraction=fraction,
                )
            )

        upper_levels = [
            M1UpperLevelRow(
                level_id=level_id,
                energy_eV=levels_by_id[level_id].energy_eV,
                degeneracy=levels_by_id[level_id].degeneracy,
                relative_population=float(pop),
            )
            for level_id, pop in zip(
                preview.intrinsic.upper_level_ids,
                preview.intrinsic.upper_relative_population,
                strict=True,
            )
        ]

        # Exact slice of authoritative intrinsic spectrum to the requested plot window.
        source_nm = preview.intrinsic.wavelength_m * 1e9
        density_per_nm = preview.intrinsic.spectral_density_W_m2_sr_m * 1e-9
        mask = (source_nm >= request.plot_wavelength_min_nm) & (
            source_nm <= request.plot_wavelength_max_nm
        )
        sliced_nm = source_nm[mask]
        sliced_density = density_per_nm[mask]

        pixel_centers_nm = preview.detector.pixel_centers_m * 1e9
        pixel_edges_nm = preview.instrument.model.pixel_edges_m * 1e9
        detector_counts = preview.detector.counts
        expected_linear = preview.detector.expected_linear_counts
        saturated_mask = preview.detector.saturated_mask

        throughput = preview.detector.spectral_throughput_audit
        throughput_summary = M1ThroughputAuditSummary(
            source_spectral_integral_W_m2_sr=throughput.source_spectral_integral_W_m2_sr,
            response_weighted_spectral_integral_W_m2_sr=(
                throughput.response_weighted_spectral_integral_W_m2_sr
            ),
            broadened_spectral_integral_W_m2_sr=throughput.broadened_spectral_integral_W_m2_sr,
            detector_band_spectral_integral_W_m2_sr=(
                throughput.detector_band_spectral_integral_W_m2_sr
            ),
            response_weighted_to_source_ratio=throughput.response_weighted_to_source_ratio,
            ilsf_retained_fraction=throughput.ilsf_retained_fraction,
            detector_band_retained_fraction=throughput.detector_band_retained_fraction,
            expected_signal_counts_sum=throughput.expected_signal_counts_sum,
            expected_dark_counts_sum=throughput.expected_dark_counts_sum,
            expected_total_counts_sum=throughput.expected_total_counts_sum,
        )

        convergence_summary: M1GridConvergenceSummary | None = None
        if preview.grid_convergence is not None:
            final_rec = preview.grid_convergence.records[-1]
            convergence_summary = M1GridConvergenceSummary(
                status=preview.grid_convergence.status,
                relative_tolerance=preview.grid_convergence.relative_tolerance,
                refinement_levels=len(preview.grid_convergence.records),
                final_source_grid_points=final_rec.source_grid_points,
                final_relative_l1_difference=final_rec.relative_l1_signal_count_difference,
                final_max_peak_difference=final_rec.maximum_pixel_difference_over_peak_signal,
            )

        return M1SimulationRunResponse(
            run_id=run_id,
            status="validated",
            excitation_temperature_note=(
                "Excitation temperature (T_exc) is an effective Boltzmann parameter for M1, "
                "not an electron temperature (T_e). Simulation assumptions only; not calibrated."
            ),
            atomic_snapshot_id=preview.atomic.snapshot.snapshot_id,
            atomic_snapshot_sha256=preview.atomic.file_hash,
            line_selection_id=preview.selection_id,
            line_selection_sha256=preview.selection_file_hash,
            line_selection_review_status=preview.selection_review_status,
            instrument_model_id=preview.instrument.model.model_id,
            instrument_preset=request.instrument_preset,
            instrument_config_sha256=preview.instrument.file_hash,
            manifest_sha256=validated.manifest_file_hash,
            arrays_sha256=validated.arrays_file_hash,
            figure_sha256=validated.figure_file_hash,
            wavelength_medium=preview.instrument.model.wavelength_medium.value,
            source_grid_points=validated.source_grid_points,
            pixel_count=validated.pixel_count,
            selected_line_count=validated.selected_line_count,
            saturated_pixel_count=int(np.count_nonzero(saturated_mask)),
            bad_pixel_count=int(np.count_nonzero(preview.detector.bad_pixel_mask)),
            peak_detector_counts=float(np.max(detector_counts)) if detector_counts.size else 0.0,
            full_well_counts=preview.instrument.model.full_well_counts,
            total_integrated_line_radiance_W_m2_sr=total_line_radiance,
            plot_wavelength_min_nm=request.plot_wavelength_min_nm,
            plot_wavelength_max_nm=request.plot_wavelength_max_nm,
            grid_convergence=convergence_summary,
            spectral_throughput_audit=throughput_summary,
            lines=lines,
            upper_levels=upper_levels,
            intrinsic_wavelength_nm=sliced_nm.tolist(),
            intrinsic_spectral_density_W_m2_sr_nm=sliced_density.tolist(),
            pixel_centers_nm=pixel_centers_nm.tolist(),
            pixel_edges_nm=pixel_edges_nm.tolist(),
            detector_counts=detector_counts.tolist(),
            expected_linear_counts=expected_linear.tolist(),
            saturated_mask=[bool(v) for v in saturated_mask.tolist()],
            artifacts=sorted(ARTIFACT_RELATIVE_PATHS),
        )

    def validate(self, run_id: str) -> M1SimulationValidateResponse:
        run_dir = self._run_dir(run_id)
        output_dir = run_dir / "output"
        if not output_dir.is_dir():
            raise SimulatorNotFoundError(f"simulation run not found: {run_id}")
        try:
            validated = validate_m1_simulation_preview_artifact(output_dir)
        except Exception as error:
            raise SimulatorUnavailableError(_sanitize_error(error)) from error
        return M1SimulationValidateResponse(
            run_id=run_id,
            status="valid",
            preview_id=validated.preview_id,
            source_grid_points=validated.source_grid_points,
            pixel_count=validated.pixel_count,
            selected_line_count=validated.selected_line_count,
            manifest_sha256=validated.manifest_file_hash,
            arrays_sha256=validated.arrays_file_hash,
            figure_sha256=validated.figure_file_hash,
        )

    def artifact(self, run_id: str, name: str) -> Path:
        run_dir = self._run_dir(run_id)
        parts = ARTIFACT_RELATIVE_PATHS.get(name)
        if parts is None:
            raise SimulatorNotFoundError(f"unknown simulator artifact: {name}")
        target = run_dir.joinpath(*parts).resolve()
        if not target.is_relative_to(run_dir) or not target.is_file():
            raise SimulatorNotFoundError(f"artifact not found: {name}")
        return target


def load_m1_line_selection_hash(path: Path) -> str:
    from arspectwin.atomic import file_sha256

    return file_sha256(path)


service = M1SimulatorService()
