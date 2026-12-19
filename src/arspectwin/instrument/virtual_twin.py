"""Parametric virtual instrument twin contract, physics derivation & capability guards (V08-B/C).

Provides a unified, versioned, provenance-tracked virtual instrument contract that supports:
- Three operating modes: ``ideal``, ``parametric``, and ``calibrated``;
- Five explicit instrument kinds: ``ideal_spectrum`` (no distortion / ideal sampling),
  ``array_spectrometer``, ``scanning_monochromator``, ``pmt_mcs_time_resolved``, and
  ``gated_intensified_array``;
- Per-parameter provenance (value, unit, source, uncertainty, valid domains, assumption &
  review flags) so unknown parameters degrade cleanly or fail closed instead of fabricating;
- Path A (direct effective performance parameters) and Path B (grating/optics physics
  derivation tagged ``physics_estimated``);
- Optional adapter loading ``configs/experiments/sr500i_sr430_r928_profile_v0.1.0.yaml``
  without making real laboratory hardware or calibration a runtime dependency and without
  ever fabricating an uncalibrated exit-slit micron width.

Dependency boundary: lives in ``arspectwin.instrument`` and imports only ``arspectwin.schemas``,
``arspectwin.instrument.*``, stdlib, NumPy, Pydantic, and PyYAML (zero ``experiment`` or
``infer`` imports).
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Annotated, Any, Literal

import numpy as np
import yaml
from pydantic import BeforeValidator, ConfigDict, Field, model_validator

from arspectwin.schemas import StrictModel, WavelengthMedium

VIRTUAL_INSTRUMENT_SCHEMA_VERSION: Literal["virtual-instrument-config/1"] = (
    "virtual-instrument-config/1"
)
VIRTUAL_PMT_JITTER_QUADRATURE_ORDER = 5
SOURCE_WINDOW_GRATING_REF = "workbench_source_window_grating"

InstrumentMode = Literal["ideal", "parametric", "calibrated"]
VirtualInstrumentKind = Literal[
    "ideal_spectrum",
    "array_spectrometer",
    "scanning_monochromator",
    "pmt_mcs_time_resolved",
    "gated_intensified_array",
]
ParameterSource = Literal[
    "ideal",
    "preset",
    "user_defined",
    "manufacturer_spec",
    "literature",
    "physics_estimated",
    "measured",
    "calibrated",
    "unknown",
]
InstrumentCapabilityLevel = Literal[
    "ideal_physical_only",
    "broadened_shape_only",
    "relative_spectral_shape",
    "synthetic_absolute_counts",
    "calibrated_absolute_counts",
]
_LINE_SHAPE_PARAMETERS = frozenset({
    "wavelength_offset_nm", "ilsf_fwhm_nm", "ilsf_fwhm_end_nm", "ilsf_lorentz_fraction",
    "ilsf_fwhm_domain_nm",
})
_ARRAY_COUNT_PARAMETERS = frozenset({
    "conversion_counts_m2_sr_per_joule", "dark_rate_counts_s", "read_noise_std_counts",
    "full_well_counts", "adc_bits", "nonlinearity_curvature",
})
_SCAN_COUNT_PARAMETERS = frozenset({
    "collection_etendue_m2_sr", "optical_transmission", "bin_width_s", "bin_count",
    "acquired_windows", "dark_rate_counts_s", "maximum_linear_rate_counts_s",
})
_IDENTITY_PARAMETERS = frozenset({
    "schema_version", "config_id", "label", "mode", "kind", "requires_transient_source",
    "grating_index", "entrance_slit_um", "exit_slit_um", "exit_slit_dial_mark",
    "optics_geometry", "single_bin_register_ceiling", "notes",
})


def _reject_bool_numeric(value: Any) -> Any:
    if isinstance(value, bool):
        raise ValueError("boolean values are not accepted as numeric parameters")
    return value


_NUM = Annotated[float, BeforeValidator(_reject_bool_numeric), Field(allow_inf_nan=False)]
_POSITIVE_FLOAT = Annotated[
    float, BeforeValidator(_reject_bool_numeric), Field(gt=0.0, allow_inf_nan=False)
]
_NONNEG_FLOAT = Annotated[
    float, BeforeValidator(_reject_bool_numeric), Field(ge=0.0, allow_inf_nan=False)
]
_ASSUMPTION_SOURCES = frozenset({
    "ideal", "preset", "user_defined", "physics_estimated", "literature",
})

_TRACKED_PARAMETER_UNITS = {
    "wavelength_offset_nm": "nm",
    "ilsf_fwhm_nm": "nm",
    "ilsf_fwhm_end_nm": "nm",
    "ilsf_lorentz_fraction": "dimensionless",
    "collection_etendue_m2_sr": "m^2 sr",
    "optical_transmission": "dimensionless",
    "conversion_counts_m2_sr_per_joule": "counts m^2 sr / J",
    "exposure_s": "s",
    "bin_width_s": "s",
    "gate_width_s": "s",
    "gate_delay_s": "s",
    "trigger_jitter_sigma_s": "s",
    "dark_rate_counts_s": "counts/s",
    "read_noise_std_counts": "counts",
    "intensifier_gain": "counts/photoelectron",
    "full_well_counts": "counts",
    "maximum_linear_rate_counts_s": "counts/s",
    "entrance_slit_um": "um",
    "exit_slit_um": "um",
}


class ParameterEvidence(StrictModel):
    """One scalar value and the provenance, uncertainty, and domain that apply to it."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    value: _NUM | None = None
    unit: str = Field(min_length=1)
    source: ParameterSource
    source_ref: str = ""
    uncertainty: _NONNEG_FLOAT | None = None
    valid_wavelength_nm: tuple[_POSITIVE_FLOAT, _POSITIVE_FLOAT] | None = None
    valid_time_s: tuple[_NUM, _NUM] | None = None
    is_assumption: bool = True
    reviewed: bool = False

    @model_validator(mode="after")
    def _validate_parameter(self) -> ParameterEvidence:
        if self.source == "unknown":
            if self.value is not None:
                raise ValueError("source='unknown' cannot carry a numeric value")
        elif self.value is None:
            raise ValueError(f"source={self.source!r} requires a finite numeric value")
        if self.source == "literature" and not self.source_ref.strip():
            raise ValueError("source='literature' requires a reference")
        if self.valid_wavelength_nm is not None:
            lo, hi = self.valid_wavelength_nm
            if lo <= 0.0 or hi <= lo:
                raise ValueError("valid_wavelength_nm must satisfy 0 < min < max")
        if self.valid_time_s is not None:
            t0, t1 = self.valid_time_s
            if t1 <= t0:
                raise ValueError("valid_time_s must satisfy t_min < t_max")
        if self.source in _ASSUMPTION_SOURCES and not self.is_assumption:
            raise ValueError(
                f"source={self.source!r} must retain is_assumption=True "
                "(cannot masquerade as measured/calibrated truth)"
            )
        return self


class TrackedParameter(ParameterEvidence):
    """Active scalar with an optional, explicitly inactive previous evidence record."""

    previous_evidence: ParameterEvidence | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="Historical evidence only. It does not validate or constrain the active value.",
    )


class SpectralCurveSpec(StrictModel):
    """Tabulated dimensionless wavelength-dependent curve (transmission, QE, or response)."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    wavelength_nm: tuple[_POSITIVE_FLOAT, ...] = Field(min_length=2)
    values: tuple[_NONNEG_FLOAT, ...] = Field(min_length=2)
    unit: Literal["dimensionless"] = "dimensionless"
    source: ParameterSource = "preset"
    source_ref: str = ""
    is_assumption: bool = True
    reviewed: bool = False

    @model_validator(mode="after")
    def _validate_curve(self) -> SpectralCurveSpec:
        if self.source == "unknown":
            raise ValueError("a spectral curve with numeric values requires a known source")
        if len(self.wavelength_nm) != len(self.values):
            raise ValueError("curve wavelength_nm and values must have identical length")
        for idx, wl in enumerate(self.wavelength_nm):
            if idx > 0 and wl <= self.wavelength_nm[idx - 1]:
                raise ValueError("curve wavelength_nm must be strictly increasing")
        if max(self.values) <= 0.0:
            raise ValueError("curve must contain at least one strictly positive value")
        if self.source == "literature" and not self.source_ref.strip():
            raise ValueError("curve source='literature' requires a reference")
        if self.source in _ASSUMPTION_SOURCES and not self.is_assumption:
            raise ValueError(
                f"curve source={self.source!r} must retain is_assumption=True "
                "(cannot masquerade as measured/calibrated truth)"
            )
        return self


class GratingOpticsGeometry(StrictModel):
    """Physical grating geometry shared by the explicit and source-window interfaces."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    groove_density_lines_per_mm: _POSITIVE_FLOAT
    diffraction_order: int = Field(strict=True, default=1, ge=1, le=5)
    focal_length_m: _POSITIVE_FLOAT
    f_number: _POSITIVE_FLOAT
    included_deviation_deg: Annotated[
        float, BeforeValidator(_reject_bool_numeric), Field(ge=0.0, lt=85.0)
    ] = 0.0
    entrance_slit_um: _POSITIVE_FLOAT
    exit_slit_um: _POSITIVE_FLOAT | None = None
    slit_height_mm: _POSITIVE_FLOAT | None = None
    pixel_pitch_um: _POSITIVE_FLOAT | None = None
    source_ref: str = "grating_equation_path_b"


class GratingOpticsSpec(GratingOpticsGeometry):
    """Physical grating geometry evaluated at an explicit reference wavelength."""

    reference_wavelength_nm: _POSITIVE_FLOAT


class DerivedGratingOptics(StrictModel):
    """Physics-estimated dispersion, bandpass, resolution, and optional geometric etendue."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    incidence_angle_deg: float
    diffraction_angle_deg: float
    reciprocal_linear_dispersion_nm_per_mm: TrackedParameter
    slit_bandpass_nm: TrackedParameter
    diffraction_limit_nm: TrackedParameter
    pixel_dispersion_nm: TrackedParameter | None
    estimated_fwhm_nm: TrackedParameter
    geometric_etendue_m2_sr: TrackedParameter
    approximation_notes: tuple[str, ...]


def derive_grating_spectrometer_parameters(optics: GratingOpticsSpec) -> DerivedGratingOptics:
    """Estimate dispersion, resolution, and geometric etendue from Path B physical optics.

    Solves the grating equation ``m * lambda = d * (sin(alpha) + sin(beta))`` with
    included deviation angle ``2 * phi = beta - alpha`` (Littrow when ``phi = 0``):
    ``sin(theta_g) = m * lambda / (2 * d * cos(phi))``, ``alpha = theta_g - phi``,
    ``beta = theta_g + phi``.

    All derived quantities carry ``source="physics_estimated"`` and ``is_assumption=True``;
    they must never be presented as measured ILSF or real instrument calibration.
    """
    groove_pitch_m = 1e-3 / optics.groove_density_lines_per_mm
    lam_m = optics.reference_wavelength_nm * 1e-9
    phi_rad = math.radians(0.5 * optics.included_deviation_deg)
    sin_theta = (optics.diffraction_order * lam_m) / (2.0 * groove_pitch_m * math.cos(phi_rad))
    if abs(sin_theta) >= 0.999:
        raise ValueError(
            f"diffraction order m={optics.diffraction_order} at "
            f"{optics.reference_wavelength_nm} nm is evanescent "
            f"(|sin(theta_g)|={abs(sin_theta):.3f})"
        )
    theta_rad = math.asin(sin_theta)
    alpha_rad = theta_rad - phi_rad
    beta_rad = theta_rad + phi_rad
    cos_beta = math.cos(beta_rad)
    if cos_beta <= 1e-3 or abs(alpha_rad) >= math.pi / 2.0 or abs(beta_rad) >= math.pi / 2.0:
        raise ValueError("grating geometry exceeds physical incidence/diffraction angle limits")

    # Reciprocal linear dispersion d(lambda)/dx = d * cos(beta) / (m * f) [m/m -> nm/mm]
    rld_m_per_m = (groove_pitch_m * cos_beta) / (optics.diffraction_order * optics.focal_length_m)
    rld_nm_per_mm = rld_m_per_m * 1e6

    notes: list[str] = [
        "derived via ideal grating equation assuming paraxial aberration-free imaging",
        "diffraction limit uses paraxial illuminated groove count N_eff = G * (f / F#)",
        "physics_estimated values do not replace measured ILSF or radiometric calibration",
    ]

    w_in_mm = optics.entrance_slit_um * 1e-3
    if optics.exit_slit_um is not None:
        w_out_mm = optics.exit_slit_um * 1e-3
        eff_slit_mm = max(w_in_mm, w_out_mm)
    else:
        eff_slit_mm = w_in_mm
        notes.append("exit_slit_um not supplied; slit bandpass estimated from entrance slit only")
    slit_bandpass_nm = rld_nm_per_mm * eff_slit_mm

    beam_width_mm = (optics.focal_length_m / optics.f_number) * 1e3
    n_grooves_illuminated = optics.groove_density_lines_per_mm * beam_width_mm
    diff_limit_nm = optics.reference_wavelength_nm / (
        optics.diffraction_order * n_grooves_illuminated
    )

    pix_param: TrackedParameter | None = None
    quad_terms = [slit_bandpass_nm**2, diff_limit_nm**2]
    if optics.pixel_pitch_um is not None:
        pix_disp_nm = rld_nm_per_mm * (optics.pixel_pitch_um * 1e-3)
        quad_terms.append(pix_disp_nm**2)
        pix_param = TrackedParameter(
            value=pix_disp_nm,
            unit="nm/pixel",
            source="physics_estimated",
            source_ref=optics.source_ref,
            is_assumption=True,
            reviewed=False,
        )
    est_fwhm_nm = math.sqrt(sum(quad_terms))

    # Geometric etendue requires slit height AND either exit_slit (monochromator) or pixel_pitch
    # (array spectrograph). When both slits are known, use limiting width min(w_in, w_out).
    if optics.slit_height_mm is None:
        notes.append("slit_height_mm absent; geometric etendue left unknown (not fabricated)")
        etendue_param = TrackedParameter(
            value=None,
            unit="m^2 sr",
            source="unknown",
            source_ref=optics.source_ref,
            is_assumption=True,
            reviewed=False,
        )
    elif optics.exit_slit_um is None and optics.pixel_pitch_um is None:
        notes.append(
            "exit_slit_um and pixel_pitch_um both absent; monochromator geometric etendue "
            "left unknown (not fabricated)"
        )
        etendue_param = TrackedParameter(
            value=None,
            unit="m^2 sr",
            source="unknown",
            source_ref=optics.source_ref,
            is_assumption=True,
            reviewed=False,
        )
    else:
        limiting_slit_um = (
            min(optics.entrance_slit_um, optics.exit_slit_um)
            if optics.exit_slit_um is not None
            else optics.entrance_slit_um
        )
        slit_area_m2 = (limiting_slit_um * 1e-6) * (optics.slit_height_mm * 1e-3)
        solid_angle_sr = math.pi / (4.0 * optics.f_number * optics.f_number)
        etendue_param = TrackedParameter(
            value=slit_area_m2 * solid_angle_sr,
            unit="m^2 sr",
            source="physics_estimated",
            source_ref=optics.source_ref,
            is_assumption=True,
            reviewed=False,
        )

    return DerivedGratingOptics(
        incidence_angle_deg=math.degrees(alpha_rad),
        diffraction_angle_deg=math.degrees(beta_rad),
        reciprocal_linear_dispersion_nm_per_mm=TrackedParameter(
            value=rld_nm_per_mm,
            unit="nm/mm",
            source="physics_estimated",
            source_ref=optics.source_ref,
            is_assumption=True,
            reviewed=False,
        ),
        slit_bandpass_nm=TrackedParameter(
            value=slit_bandpass_nm,
            unit="nm",
            source="physics_estimated",
            source_ref=optics.source_ref,
            is_assumption=True,
            reviewed=False,
        ),
        diffraction_limit_nm=TrackedParameter(
            value=diff_limit_nm,
            unit="nm",
            source="physics_estimated",
            source_ref=optics.source_ref,
            is_assumption=True,
            reviewed=False,
        ),
        pixel_dispersion_nm=pix_param,
        estimated_fwhm_nm=TrackedParameter(
            value=est_fwhm_nm,
            unit="nm",
            source="physics_estimated",
            source_ref=optics.source_ref,
            is_assumption=True,
            reviewed=False,
        ),
        geometric_etendue_m2_sr=etendue_param,
        approximation_notes=tuple(notes),
    )


class VirtualInstrumentConfig(StrictModel):
    """Unified, versioned, provenance-tracked parametric virtual instrument configuration.

    Covers ideal physical output, array spectrometers, scanning monochromators (PMT+MCS),
    time-resolved PMT+MCS, and gated intensified arrays (ICCD) without duplicating lower-level
    count operators.
    """

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    schema_version: Literal["virtual-instrument-config/1"] = VIRTUAL_INSTRUMENT_SCHEMA_VERSION
    config_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:/-]{0,95}$")
    label: str = Field(min_length=1, max_length=120)
    mode: InstrumentMode
    kind: VirtualInstrumentKind
    wavelength_medium: WavelengthMedium = WavelengthMedium.VACUUM
    band_min_nm: _POSITIVE_FLOAT
    band_max_nm: _POSITIVE_FLOAT
    valid_wavelength_nm: tuple[_POSITIVE_FLOAT, _POSITIVE_FLOAT] | None = None
    requires_transient_source: bool = False

    # Dispersion & sampling axis
    n_channels: int = Field(strict=True, default=256, ge=2, le=4096)
    wavelength_offset_nm: TrackedParameter = Field(
        default_factory=lambda: TrackedParameter(
            value=0.0, unit="nm", source="ideal", is_assumption=True
        )
    )

    # Instrumental line-shape function (ILSF)
    ilsf_fwhm_nm: TrackedParameter = Field(
        default_factory=lambda: TrackedParameter(
            value=None, unit="nm", source="unknown", is_assumption=True
        )
    )
    ilsf_fwhm_end_nm: TrackedParameter | None = None
    ilsf_fwhm_domain_nm: tuple[_POSITIVE_FLOAT, _POSITIVE_FLOAT] | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description=(
            "Physical wavelength coordinates (instrument medium) at which ilsf_fwhm_nm "
            "and ilsf_fwhm_end_nm apply, linearly interpolated and clamped outside. "
            "None preserves the legacy band-anchored definition."
        ),
    )
    ilsf_lorentz_fraction: TrackedParameter = Field(
        default_factory=lambda: TrackedParameter(
            value=0.0, unit="dimensionless", source="ideal", is_assumption=True
        )
    )

    # Optical throughput, filter, response & detector QE
    collection_etendue_m2_sr: TrackedParameter = Field(
        default_factory=lambda: TrackedParameter(
            value=None, unit="m^2 sr", source="unknown", is_assumption=True
        )
    )
    optical_transmission: TrackedParameter = Field(
        default_factory=lambda: TrackedParameter(
            value=None, unit="dimensionless", source="unknown", is_assumption=True
        )
    )
    conversion_counts_m2_sr_per_joule: TrackedParameter = Field(
        default_factory=lambda: TrackedParameter(
            value=None, unit="counts m^2 sr / J", source="unknown", is_assumption=True
        )
    )
    relative_response: SpectralCurveSpec | None = None
    quantum_efficiency: SpectralCurveSpec | None = None

    # Timing / exposure / gating
    exposure_s: TrackedParameter = Field(
        default_factory=lambda: TrackedParameter(
            value=None, unit="s", source="unknown", is_assumption=True
        )
    )
    bin_width_s: TrackedParameter = Field(
        default_factory=lambda: TrackedParameter(
            value=None, unit="s", source="unknown", is_assumption=True
        )
    )
    bin_count: int | None = Field(strict=True, default=None, ge=1, le=100_000)
    acquired_windows: int | None = Field(strict=True, default=None, ge=1, le=100_000)
    gate_width_s: TrackedParameter = Field(
        default_factory=lambda: TrackedParameter(
            value=None, unit="s", source="unknown", is_assumption=True
        )
    )
    gate_delay_s: TrackedParameter = Field(
        default_factory=lambda: TrackedParameter(
            value=0.0, unit="s", source="ideal", is_assumption=True
        )
    )
    trigger_jitter_sigma_s: TrackedParameter = Field(
        default_factory=lambda: TrackedParameter(
            value=0.0, unit="s", source="ideal", is_assumption=True
        )
    )

    # Detector noise, gain, nonlinearity, saturation & digitization
    dark_rate_counts_s: TrackedParameter = Field(
        default_factory=lambda: TrackedParameter(
            value=0.0, unit="counts/s", source="ideal", is_assumption=True
        )
    )
    read_noise_std_counts: TrackedParameter = Field(
        default_factory=lambda: TrackedParameter(
            value=None, unit="counts", source="unknown", is_assumption=True
        )
    )
    intensifier_gain: TrackedParameter = Field(
        default_factory=lambda: TrackedParameter(
            value=None, unit="counts/photoelectron", source="unknown", is_assumption=True
        )
    )
    full_well_counts: TrackedParameter = Field(
        default_factory=lambda: TrackedParameter(
            value=None, unit="counts", source="unknown", is_assumption=True
        )
    )
    adc_bits: int | None = Field(strict=True, default=None, ge=8, le=24)
    nonlinearity_curvature: Annotated[
        float, BeforeValidator(_reject_bool_numeric), Field(ge=-0.5, le=0.5)
    ] = 0.0
    maximum_linear_rate_counts_s: TrackedParameter = Field(
        default_factory=lambda: TrackedParameter(
            value=None, unit="counts/s", source="unknown", is_assumption=True
        )
    )
    single_bin_register_ceiling: int | None = Field(strict=True, default=None, ge=1)

    # Optional Path B optics geometry and hardware metadata
    grating_index: Literal[1, 2] | None = None
    entrance_slit_um: TrackedParameter = Field(
        default_factory=lambda: TrackedParameter(
            value=None, unit="um", source="unknown", is_assumption=True
        )
    )
    exit_slit_um: TrackedParameter = Field(
        default_factory=lambda: TrackedParameter(
            value=None, unit="um", source="unknown", is_assumption=True
        )
    )
    exit_slit_dial_mark: str | None = None
    optics_geometry: GratingOpticsSpec | None = None
    notes: tuple[str, ...] = ()

    def observation_band_nm(self) -> tuple[float, float]:
        """Return the shifted detector interval including any rectangular half passband."""
        if self.kind == "ideal_spectrum":
            return self.band_min_nm, self.band_max_nm
        offset = self.wavelength_offset_nm.value
        if offset is None:
            raise ValueError("wavelength_offset_nm is required for instrument observation")
        half_width = (
            (self.ilsf_fwhm_nm.value or 0.0) / 2.0
            if self.kind in ("scanning_monochromator", "pmt_mcs_time_resolved")
            else 0.0
        )
        band = (self.band_min_nm + offset - half_width, self.band_max_nm + offset + half_width)
        if not all(map(math.isfinite, band)) or not 0.0 < band[0] < band[1]:
            raise ValueError("shifted instrument wavelength interval must be finite and positive")
        return band

    def has_wavelength_dependent_ilsf(self) -> bool:
        """Return True when the two ILSF end widths differ."""
        start = self.ilsf_fwhm_nm.value
        end = None if self.ilsf_fwhm_end_nm is None else self.ilsf_fwhm_end_nm.value
        return start is not None and end is not None and end != start

    def freeze_ilsf_domain(self) -> VirtualInstrumentConfig:
        """Pin a legacy band-relative width ramp to its current physical coordinates.

        Configs without ``ilsf_fwhm_domain_nm`` read the varying-width ramp between the
        observation band edges. Before changing the band or offset, record those
        shifted physical coordinates so the width curve keeps its physical meaning.
        """
        if self.ilsf_fwhm_domain_nm is not None or not self.has_wavelength_dependent_ilsf():
            return self
        offset = float(self.wavelength_offset_nm.value or 0.0)
        lo = self.band_min_nm + offset
        hi = self.band_max_nm + offset
        if hi <= lo:
            raise ValueError("cannot anchor ILSF wavelength domain: shifted band is not ordered")
        return self.model_copy(update={"ilsf_fwhm_domain_nm": (lo, hi)})

    def with_observation_band(
        self, band_min_nm: float, band_max_nm: float,
    ) -> VirtualInstrumentConfig:
        """Observe a new band while preserving the physical ILSF width curve and evidence."""
        if (band_min_nm, band_max_nm) == (self.band_min_nm, self.band_max_nm):
            return self
        anchored = self.freeze_ilsf_domain()
        return VirtualInstrumentConfig.model_validate({
            **anchored.model_dump(),
            "band_min_nm": band_min_nm,
            "band_max_nm": band_max_nm,
        })

    def iter_tracked_parameters(self) -> tuple[tuple[str, TrackedParameter], ...]:
        """Return every present TrackedParameter field for uniform auditing."""
        items: list[tuple[str, TrackedParameter]] = []
        for fname in _TRACKED_PARAMETER_UNITS:
            param = getattr(self, fname)
            if isinstance(param, TrackedParameter):
                items.append((fname, param))
        return tuple(items)

    def pmt_observation_time_s(self) -> tuple[float, float]:
        """Return the PMT gate interval, including the outer trigger jitter nodes."""
        bin_width_s = self.bin_width_s.value
        if self.kind != "pmt_mcs_time_resolved" or bin_width_s is None or self.bin_count is None:
            raise ValueError("PMT time bounds require a PMT configuration with time bins")
        delay = self.gate_delay_s.value or 0.0
        with np.errstate(over="ignore", invalid="ignore"):
            edges = delay + np.arange(self.bin_count + 1, dtype=np.float64) * bin_width_s
        if not np.all(np.isfinite(edges)) or not np.all(edges[1:] > edges[:-1]):
            raise ValueError("PMT gate interval must be finite and strictly increasing")
        sigma = self.trigger_jitter_sigma_s.value or 0.0
        jitter = 0.0
        if sigma > 0.0:
            nodes, _ = np.polynomial.hermite.hermgauss(VIRTUAL_PMT_JITTER_QUADRATURE_ORDER)
            jitter = math.sqrt(2.0) * sigma * float(np.max(np.abs(nodes)))
        gate = float(edges[0]) - jitter, float(edges[-1]) + jitter
        if not all(map(math.isfinite, gate)) or gate[1] <= gate[0]:
            raise ValueError("PMT gate interval must be finite and strictly increasing")
        return gate

    def active_tracked_parameters(
        self, capability: InstrumentCapabilityAssessment,
    ) -> tuple[tuple[str, TrackedParameter], ...]:
        """Return populated parameters consumed by the selected observation operator."""
        return tuple(
            (name, parameter)
            for name, parameter in self.iter_tracked_parameters()
            if capability.parameter_roles[name] == "operator" and parameter.value is not None
        )

    def require_parameter_units(self) -> None:
        """Verify declared scalar units, including for copies made with model_copy."""
        for name, parameter in self.iter_tracked_parameters():
            required_unit = _TRACKED_PARAMETER_UNITS[name]
            if parameter.unit != required_unit:
                raise ValueError(f"{name} requires unit {required_unit!r}, got {parameter.unit!r}")

    @model_validator(mode="after")
    def _validate_combinations(self) -> VirtualInstrumentConfig:
        self.require_parameter_units()
        if self.band_max_nm <= self.band_min_nm:
            raise ValueError("band_max_nm must be strictly greater than band_min_nm")
        if self.valid_wavelength_nm is not None:
            v_lo, v_hi = self.valid_wavelength_nm
            if v_lo <= 0.0 or v_hi <= v_lo:
                raise ValueError("valid_wavelength_nm must satisfy 0 < min < max")
            offset = 0.0 if self.kind == "ideal_spectrum" else self.wavelength_offset_nm.value
            if offset is not None and (
                self.band_min_nm + offset < v_lo - 1e-9 or self.band_max_nm + offset > v_hi + 1e-9
            ):
                raise ValueError(
                    f"requested shifted band [{self.band_min_nm + offset}, "
                    f"{self.band_max_nm + offset}] nm exceeds "
                    f"instrument valid_wavelength_nm [{v_lo}, {v_hi}] nm"
                )
        if self.quantum_efficiency is not None and any(
            v > 1.0 for v in self.quantum_efficiency.values
        ):
            raise ValueError("quantum_efficiency values must lie in [0, 1]")

        # Strict physical sign & domain checks on all TrackedParameter fields
        positive_fields = (
            ("ilsf_fwhm_nm", self.ilsf_fwhm_nm),
            ("collection_etendue_m2_sr", self.collection_etendue_m2_sr),
            ("conversion_counts_m2_sr_per_joule", self.conversion_counts_m2_sr_per_joule),
            ("exposure_s", self.exposure_s),
            ("bin_width_s", self.bin_width_s),
            ("gate_width_s", self.gate_width_s),
            ("intensifier_gain", self.intensifier_gain),
            ("full_well_counts", self.full_well_counts),
            ("maximum_linear_rate_counts_s", self.maximum_linear_rate_counts_s),
            ("entrance_slit_um", self.entrance_slit_um),
            ("exit_slit_um", self.exit_slit_um),
        )
        for fname, param in positive_fields:
            if param.value is not None and param.value <= 0.0:
                raise ValueError(f"{fname} must be strictly positive when provided")
        if self.ilsf_fwhm_end_nm is not None and (
            self.ilsf_fwhm_end_nm.value is None or self.ilsf_fwhm_end_nm.value <= 0.0
        ):
            raise ValueError("ilsf_fwhm_end_nm must be strictly positive when provided")
        if self.ilsf_fwhm_domain_nm is not None:
            d_lo, d_hi = self.ilsf_fwhm_domain_nm
            if d_lo <= 0.0 or d_hi <= d_lo:
                raise ValueError("ilsf_fwhm_domain_nm must satisfy 0 < min < max")
            if self.ilsf_fwhm_nm.value is None:
                raise ValueError("ilsf_fwhm_domain_nm requires ilsf_fwhm_nm")

        nonneg_fields = (
            ("dark_rate_counts_s", self.dark_rate_counts_s),
            ("read_noise_std_counts", self.read_noise_std_counts),
            ("gate_delay_s", self.gate_delay_s),
            ("trigger_jitter_sigma_s", self.trigger_jitter_sigma_s),
        )
        for fname, param in nonneg_fields:
            if param.value is not None and param.value < 0.0:
                raise ValueError(f"{fname} must be nonnegative when provided")

        if self.ilsf_lorentz_fraction.value is not None and not (
            0.0 <= self.ilsf_lorentz_fraction.value <= 1.0
        ):
            raise ValueError("ilsf_lorentz_fraction must lie in [0, 1]")
        if self.optical_transmission.value is not None and not (
            0.0 < self.optical_transmission.value <= 1.0
        ):
            raise ValueError("optical_transmission must lie in (0, 1]")

        # Illegal component combination guards across instrument kinds
        if self.kind in ("ideal_spectrum", "array_spectrometer", "scanning_monochromator") and (
            self.requires_transient_source
        ):
            raise ValueError(
                f"steady-state kind={self.kind!r} cannot set requires_transient_source=True"
            )
        if self.kind in ("scanning_monochromator", "pmt_mcs_time_resolved"):
            if (
                self.ilsf_fwhm_end_nm is not None
                or self.ilsf_lorentz_fraction.value not in (0, None)
                or self.ilsf_fwhm_domain_nm is not None
            ):
                raise ValueError(
                    f"kind={self.kind!r} uses a fixed rectangular passband; "
                    "variable FWHM and Lorentz fraction apply to array pseudo-Voigt only"
                )
            if (
                self.read_noise_std_counts.value is not None
                or self.full_well_counts.value is not None
                or self.adc_bits is not None
            ):
                raise ValueError(
                    f"kind={self.kind!r} (single-channel PMT+MCS) cannot specify CCD array "
                    "electronics (read_noise_std_counts, full_well_counts, adc_bits)"
                )
            if (
                self.gate_width_s.value is not None
                or self.intensifier_gain.value is not None
                or self.exposure_s.value is not None
            ):
                raise ValueError(
                    f"kind={self.kind!r} cannot specify array exposure_s or ICCD gate_width_s / "
                    "intensifier_gain (use bin_width_s and bin_count)"
                )
        if self.kind == "array_spectrometer":
            if self.bin_width_s.value is not None or self.bin_count is not None:
                raise ValueError(
                    "kind='array_spectrometer' cannot specify MCS time-binning parameters "
                    "(use pmt_mcs_time_resolved or gated_intensified_array)"
                )
            if self.gate_width_s.value is not None or self.intensifier_gain.value is not None:
                raise ValueError(
                    "steady-state array_spectrometer cannot carry ICCD gate_width_s or "
                    "intensifier_gain; use kind='gated_intensified_array' with a transient source"
                )
        if self.kind == "gated_intensified_array":
            if not self.requires_transient_source:
                raise ValueError(
                    "kind='gated_intensified_array' must set requires_transient_source=True "
                    "(steady-state exposure cannot be relabeled as true ICCD transient gating)"
                )
            if self.gate_width_s.value is None or self.intensifier_gain.value is None:
                raise ValueError(
                    "kind='gated_intensified_array' requires positive gate_width_s and "
                    "intensifier_gain"
                )
            if self.trigger_jitter_sigma_s.value not in (None, 0.0):
                raise ValueError(
                    "nonzero trigger_jitter_sigma_s is not yet supported for ICCD observation"
                )
            if (
                self.bin_width_s.value is not None
                or self.bin_count is not None
                or self.acquired_windows is not None
                or self.maximum_linear_rate_counts_s.value is not None
                or self.single_bin_register_ceiling is not None
                or self.exposure_s.value is not None
            ):
                raise ValueError(
                    "kind='gated_intensified_array' cannot mix MCS bin/count-rate or steady "
                    "exposure_s fields with ICCD gate_width_s"
                )
        if self.kind == "pmt_mcs_time_resolved":
            if not self.requires_transient_source:
                raise ValueError(
                    "kind='pmt_mcs_time_resolved' must set requires_transient_source=True"
                )
            if self.bin_width_s.value is None or self.bin_count is None:
                raise ValueError(
                    "kind='pmt_mcs_time_resolved' requires bin_width_s and bin_count"
                )
        if self.kind == "ideal_spectrum" and self.mode == "calibrated":
            raise ValueError("kind='ideal_spectrum' cannot declare mode='calibrated'")
        if self.mode == "calibrated":
            # Audit EVERY TrackedParameter and curve — zero omissions permitted
            for fname, param in self.iter_tracked_parameters():
                if param.value is not None and (
                    param.source != "calibrated" or not param.reviewed or param.is_assumption
                ):
                    raise ValueError(
                        f"mode='calibrated' requires {fname} to have source='calibrated', "
                        "reviewed=True, and is_assumption=False"
                    )
            for cname, curve in (
                ("relative_response", self.relative_response),
                ("quantum_efficiency", self.quantum_efficiency),
            ):
                if curve is not None and (
                    curve.source != "calibrated" or not curve.reviewed or curve.is_assumption
                ):
                    raise ValueError(
                        f"mode='calibrated' requires {cname} to have source='calibrated', "
                        "reviewed=True, and is_assumption=False"
                    )
        return self

    @property
    def config_sha256(self) -> str:
        canonical = json.dumps(
            self.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class InstrumentCapabilityAssessment(StrictModel):
    """Explicit report of what a VirtualInstrumentConfig can and cannot validly output."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    config_id: str
    config_sha256: str
    mode: InstrumentMode
    kind: VirtualInstrumentKind
    capability_level: InstrumentCapabilityLevel
    can_output_ideal_spectrum: bool
    can_output_broadened_shape: bool
    can_output_relative_spectrum: bool
    can_output_synthetic_counts: bool
    can_claim_calibrated_counts: bool
    missing_for_absolute_counts: tuple[str, ...]
    assumption_parameters: tuple[str, ...]
    provenance_summary: dict[str, str]
    parameter_roles: dict[str, Literal["operator", "identity_only", "inactive"]] = Field(
        default_factory=dict
    )


def _parameter_roles(
    config: VirtualInstrumentConfig, level: InstrumentCapabilityLevel,
) -> dict[str, Literal["operator", "identity_only", "inactive"]]:
    active = {"band_min_nm", "band_max_nm", "wavelength_medium", "valid_wavelength_nm"}
    if level != "ideal_physical_only":
        active.update(_LINE_SHAPE_PARAMETERS | {"n_channels"})
        if config.kind in ("scanning_monochromator", "pmt_mcs_time_resolved"):
            active.difference_update({
                "ilsf_fwhm_end_nm", "ilsf_lorentz_fraction", "ilsf_fwhm_domain_nm",
            })
    if level == "relative_spectral_shape":
        scan_qe = config.kind == "scanning_monochromator" and config.quantum_efficiency is not None
        active.add("quantum_efficiency" if scan_qe or config.relative_response is None else
                   "relative_response")
    if level in ("synthetic_absolute_counts", "calibrated_absolute_counts"):
        if config.kind in ("scanning_monochromator", "pmt_mcs_time_resolved"):
            active.update(_SCAN_COUNT_PARAMETERS | {"quantum_efficiency"})
            if config.kind == "pmt_mcs_time_resolved":
                active.update({"gate_delay_s", "trigger_jitter_sigma_s"})
        else:
            active.update(_ARRAY_COUNT_PARAMETERS | {"relative_response"})
            if config.kind == "array_spectrometer":
                active.add("exposure_s")
            else:
                active.update({"gate_width_s", "gate_delay_s", "intensifier_gain"})
    return {
        name: "operator" if name in active else
        "identity_only" if name in _IDENTITY_PARAMETERS else "inactive"
        for name in type(config).model_fields
    }


def assess_instrument_capabilities(
    config: VirtualInstrumentConfig,
) -> InstrumentCapabilityAssessment:
    """Determine the exact output capability level and missing-parameter boundaries."""
    config.require_parameter_units()
    missing_abs: list[str] = []
    assumptions: list[str] = []
    provenance: dict[str, str] = {}

    for pname, p in config.iter_tracked_parameters():
        provenance[pname] = p.source
        if p.value is not None and p.is_assumption:
            assumptions.append(pname)
    if config.relative_response is not None:
        provenance["relative_response"] = config.relative_response.source
        if config.relative_response.is_assumption:
            assumptions.append("relative_response")
    if config.quantum_efficiency is not None:
        provenance["quantum_efficiency"] = config.quantum_efficiency.source
        if config.quantum_efficiency.is_assumption:
            assumptions.append("quantum_efficiency")

    if config.kind == "ideal_spectrum":
        return InstrumentCapabilityAssessment(
            config_id=config.config_id,
            config_sha256=config.config_sha256,
            mode=config.mode,
            kind=config.kind,
            capability_level="ideal_physical_only",
            can_output_ideal_spectrum=True,
            can_output_broadened_shape=False,
            can_output_relative_spectrum=False,
            can_output_synthetic_counts=False,
            can_claim_calibrated_counts=False,
            missing_for_absolute_counts=("instrument_disabled_ideal_only",),
            assumption_parameters=tuple(sorted(set(assumptions))),
            provenance_summary=provenance,
            parameter_roles=_parameter_roles(config, "ideal_physical_only"),
        )

    has_ilsf = config.ilsf_fwhm_nm.value is not None
    has_line_shape = has_ilsf and config.wavelength_offset_nm.value is not None
    has_rel_resp = (
        config.relative_response is not None or config.quantum_efficiency is not None
    )

    if config.kind == "array_spectrometer":
        if not has_ilsf:
            missing_abs.append("ilsf_fwhm_nm")
        if config.relative_response is None:
            missing_abs.append("relative_response")
        if config.conversion_counts_m2_sr_per_joule.value is None:
            missing_abs.append("conversion_counts_m2_sr_per_joule")
        if config.exposure_s.value is None:
            missing_abs.append("exposure_s")
        if config.read_noise_std_counts.value is None:
            missing_abs.append("read_noise_std_counts")
        if config.full_well_counts.value is None:
            missing_abs.append("full_well_counts")
        if config.adc_bits is None:
            missing_abs.append("adc_bits")
    elif config.kind in ("scanning_monochromator", "pmt_mcs_time_resolved"):
        if not has_ilsf:
            missing_abs.append("ilsf_fwhm_nm")
        if config.collection_etendue_m2_sr.value is None:
            missing_abs.append("collection_etendue_m2_sr")
        if config.optical_transmission.value is None:
            missing_abs.append("optical_transmission")
        if config.quantum_efficiency is None:
            missing_abs.append("quantum_efficiency")
        if config.bin_width_s.value is None:
            missing_abs.append("bin_width_s")
        if config.bin_count is None:
            missing_abs.append("bin_count")
        if config.acquired_windows is None:
            missing_abs.append("acquired_windows")
        if config.maximum_linear_rate_counts_s.value is None:
            missing_abs.append("maximum_linear_rate_counts_s")
        if config.entrance_slit_um.value is None:
            missing_abs.append("entrance_slit_um")
        if config.exit_slit_um.value is None:
            missing_abs.append(
                "exit_slit_um_uncalibrated_dial_mark"
                if config.exit_slit_dial_mark is not None
                else "exit_slit_um"
            )
    elif config.kind == "gated_intensified_array":
        if not has_ilsf:
            missing_abs.append("ilsf_fwhm_nm")
        if config.relative_response is None:
            missing_abs.append("relative_response")
        if config.conversion_counts_m2_sr_per_joule.value is None:
            missing_abs.append("conversion_counts_m2_sr_per_joule")
        if config.gate_width_s.value is None:
            missing_abs.append("gate_width_s")
        if config.intensifier_gain.value is None:
            missing_abs.append("intensifier_gain")
        if config.read_noise_std_counts.value is None:
            missing_abs.append("read_noise_std_counts")
        if config.full_well_counts.value is None:
            missing_abs.append("full_well_counts")
        if config.adc_bits is None:
            missing_abs.append("adc_bits")

    if config.dark_rate_counts_s.value is None:
        missing_abs.append("dark_rate_counts_s")
    if config.wavelength_offset_nm.value is None:
        missing_abs.append("wavelength_offset_nm")
    if config.kind in ("array_spectrometer", "gated_intensified_array") and (
        config.ilsf_lorentz_fraction.value is None
    ):
        missing_abs.append("ilsf_lorentz_fraction")
        has_line_shape = False
    if config.kind in ("pmt_mcs_time_resolved", "gated_intensified_array"):
        if config.gate_delay_s.value is None:
            missing_abs.append("gate_delay_s")
        if config.trigger_jitter_sigma_s.value is None:
            missing_abs.append("trigger_jitter_sigma_s")

    can_synth_counts = len(missing_abs) == 0
    can_claim_cal = (
        can_synth_counts
        and config.mode == "calibrated"
        and len(assumptions) == 0
    )

    if can_claim_cal:
        level: InstrumentCapabilityLevel = "calibrated_absolute_counts"
    elif can_synth_counts:
        level = "synthetic_absolute_counts"
    elif has_line_shape and has_rel_resp:
        level = "relative_spectral_shape"
    elif has_line_shape:
        level = "broadened_shape_only"
    else:
        level = "ideal_physical_only"

    return InstrumentCapabilityAssessment(
        config_id=config.config_id,
        config_sha256=config.config_sha256,
        mode=config.mode,
        kind=config.kind,
        capability_level=level,
        can_output_ideal_spectrum=True,
        can_output_broadened_shape=has_line_shape,
        can_output_relative_spectrum=has_line_shape and has_rel_resp,
        can_output_synthetic_counts=can_synth_counts,
        can_claim_calibrated_counts=can_claim_cal,
        missing_for_absolute_counts=tuple(missing_abs),
        assumption_parameters=tuple(sorted(set(assumptions))),
        provenance_summary=provenance,
        parameter_roles=_parameter_roles(config, level),
    )


def load_virtual_instrument_from_hardware_profile(
    profile_yaml: Path,
    *,
    grating: Literal[1, 2] = 2,
    band_nm: tuple[float, float] | None = None,
    n_channels: int = 81,
    assumed_etendue_m2_sr: float | None = None,
    assumed_transmission: float | None = None,
    assumed_quantum_efficiency: float | None = None,
    assumed_max_linear_rate_counts_s: float | None = None,
) -> VirtualInstrumentConfig:
    """Build an optional parametric VirtualInstrumentConfig from a read-only hardware profile YAML.

    Never fabricates unknown physical parameters (such as the manual exit-slit micron width).
    """
    raw = yaml.safe_load(profile_yaml.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or "hardware_chain" not in raw:
        raise ValueError(f"invalid hardware profile YAML: {profile_yaml}")

    chain = raw["hardware_chain"]
    mono = chain["monochromator"]
    det = chain["detector"]
    scaler = chain["scaler"]
    base = raw["measured_station_baselines"]

    det_lo, det_hi = float(det["spectral_sensitivity_range_nm"][0]), float(
        det["spectral_sensitivity_range_nm"][1]
    )
    if band_nm is None:
        if grating == 2:
            b_lo, b_hi = (
                float(base["recommended_ar_i_window_nm"][0]),
                float(base["recommended_ar_i_window_nm"][1]),
            )
        else:
            b_lo, b_hi = (
                float(base["recommended_n2_sps_window_nm"][0]),
                float(base["recommended_n2_sps_window_nm"][1]),
            )
    else:
        b_lo, b_hi = float(band_nm[0]), float(band_nm[1])

    fwhm_lo, fwhm_hi = float(base["measured_ilsf_fwhm_nm"][0]), float(
        base["measured_ilsf_fwhm_nm"][1]
    )
    fwhm_mid = 0.5 * (fwhm_lo + fwhm_hi)
    fwhm_unc = 0.5 * abs(fwhm_hi - fwhm_lo)
    dark_cps = float(base["merged_dark_baseline_mean_cps"])
    dark_lo, dark_hi = map(float, base["merged_dark_baseline_range_nm"])
    profile_ref = str(raw["profile_id"])

    qe_curve: SpectralCurveSpec | None = None
    if assumed_quantum_efficiency is not None:
        if not (0.0 < assumed_quantum_efficiency <= 1.0):
            raise ValueError("assumed_quantum_efficiency must lie in (0, 1]")
        qe_curve = SpectralCurveSpec(
            wavelength_nm=(det_lo, det_hi),
            values=(assumed_quantum_efficiency, assumed_quantum_efficiency),
            unit="dimensionless",
            source="user_defined",
            source_ref="caller_assumption_override",
            is_assumption=True,
            reviewed=False,
        )

    etendue_param = (
        TrackedParameter(
            value=assumed_etendue_m2_sr,
            unit="m^2 sr",
            source="user_defined",
            source_ref="caller_assumption_override",
            is_assumption=True,
        )
        if assumed_etendue_m2_sr is not None
        else TrackedParameter(
            value=None,
            unit="m^2 sr",
            source="unknown",
            source_ref=profile_ref,
            is_assumption=True,
        )
    )
    trans_param = (
        TrackedParameter(
            value=assumed_transmission,
            unit="dimensionless",
            source="user_defined",
            source_ref="caller_assumption_override",
            is_assumption=True,
        )
        if assumed_transmission is not None
        else TrackedParameter(
            value=None,
            unit="dimensionless",
            source="unknown",
            source_ref=profile_ref,
            is_assumption=True,
        )
    )
    max_lin = (
        TrackedParameter(
            value=assumed_max_linear_rate_counts_s,
            unit="counts/s",
            source="user_defined",
            source_ref="caller_assumption_override",
            is_assumption=True,
        )
        if assumed_max_linear_rate_counts_s is not None
        else TrackedParameter(
            value=float(scaler["approx_saturation_rate_counts_s"]),
            unit="counts/s",
            source="manufacturer_spec",
            source_ref=profile_ref,
            is_assumption=True,
        )
    )

    grating_meta = mono["gratings"][grating]
    optics_geom = GratingOpticsSpec(
        groove_density_lines_per_mm=float(grating_meta["grooves_per_mm"]),
        diffraction_order=1,
        focal_length_m=float(mono["focal_length_m"]),
        f_number=float(mono["f_number"]),
        reference_wavelength_nm=0.5 * (b_lo + b_hi),
        entrance_slit_um=float(mono["entrance_slit"]["nominal_width_um"]),
        exit_slit_um=None,
        source_ref=profile_ref,
    )

    return VirtualInstrumentConfig(
        config_id=f"{profile_ref}-g{grating}",
        label=f"{mono['model']} G{grating} + {det['model']} + {scaler['model']} (参数化)",
        mode="parametric",
        kind="scanning_monochromator",
        wavelength_medium=WavelengthMedium.VACUUM,
        band_min_nm=b_lo,
        band_max_nm=b_hi,
        valid_wavelength_nm=(det_lo, det_hi),
        n_channels=n_channels,
        ilsf_fwhm_nm=TrackedParameter(
            value=fwhm_mid,
            unit="nm",
            source="physics_estimated",
            source_ref=f"{profile_ref}:measured_ilsf_fwhm_nm_rectangular_proxy",
            uncertainty=fwhm_unc,
            valid_wavelength_nm=(det_lo, det_hi),
            is_assumption=True,
            reviewed=False,
        ),
        collection_etendue_m2_sr=etendue_param,
        optical_transmission=trans_param,
        quantum_efficiency=qe_curve,
        bin_width_s=TrackedParameter(
            value=0.00032768,
            unit="s",
            source="preset",
            source_ref=f"{profile_ref}:BWTH14",
            is_assumption=True,
        ),
        bin_count=int(scaler["bin_count"]),
        acquired_windows=4,
        dark_rate_counts_s=TrackedParameter(
            value=dark_cps,
            unit="counts/s",
            source="measured",
            source_ref=profile_ref,
            valid_wavelength_nm=(dark_lo, dark_hi),
            is_assumption=False,
            reviewed=False,
        ),
        maximum_linear_rate_counts_s=max_lin,
        single_bin_register_ceiling=int(scaler["single_bin_register_ceiling"]),
        grating_index=grating,
        entrance_slit_um=TrackedParameter(
            value=float(mono["entrance_slit"]["nominal_width_um"]),
            unit="um",
            source="preset",
            source_ref=profile_ref,
            is_assumption=True,
        ),
        exit_slit_um=TrackedParameter(
            value=None,
            unit="um",
            source="unknown",
            source_ref=profile_ref,
            is_assumption=True,
        ),
        exit_slit_dial_mark=str(mono["exit_slit"]["dial_mark"]),
        optics_geometry=optics_geom,
        notes=(
            "Optional parametric configuration seeded from read-only station hardware profile.",
            "The lamp ILSF FWHM is a proxy for an assumed rectangular passband width.",
            "exit_slit micron width intentionally unknown (dial mark '10'); not fabricated.",
        ),
    )


def builtin_virtual_instrument_presets(
    *, hardware_profile_yaml: Path | None = None
) -> tuple[VirtualInstrumentConfig, ...]:
    """Return built-in steady and transient virtual configs, with optional station profiles."""
    presets: list[VirtualInstrumentConfig] = [
        VirtualInstrumentConfig(
            config_id="ideal-physical-off",
            label="无仪器（纯物理本征/出射谱）",
            mode="ideal",
            kind="ideal_spectrum",
            wavelength_medium=WavelengthMedium.VACUUM,
            band_min_nm=745.0,
            band_max_nm=815.0,
            n_channels=256,
            notes=("Ideal physical emergent spectrum without instrumental distortion.",),
        ),
        VirtualInstrumentConfig(
            config_id="array-standard-v08",
            label="通用中等分辨阵列光谱仪（参数化）",
            mode="parametric",
            kind="array_spectrometer",
            wavelength_medium=WavelengthMedium.VACUUM,
            band_min_nm=745.0,
            band_max_nm=815.0,
            n_channels=256,
            ilsf_fwhm_nm=TrackedParameter(value=0.10, unit="nm", source="preset"),
            ilsf_lorentz_fraction=TrackedParameter(
                value=0.0, unit="dimensionless", source="preset"
            ),
            relative_response=SpectralCurveSpec(
                wavelength_nm=(190.0, 1150.0),
                values=(1.0, 1.0),
                source="preset",
                source_ref="flat_reference",
            ),
            conversion_counts_m2_sr_per_joule=TrackedParameter(
                value=1.0e4, unit="counts m^2 sr / J", source="preset"
            ),
            exposure_s=TrackedParameter(value=0.03, unit="s", source="preset"),
            dark_rate_counts_s=TrackedParameter(value=8.0, unit="counts/s", source="preset"),
            read_noise_std_counts=TrackedParameter(value=2.0, unit="counts", source="preset"),
            full_well_counts=TrackedParameter(value=1.0e5, unit="counts", source="preset"),
            adc_bits=16,
            nonlinearity_curvature=0.0,
        ),
        VirtualInstrumentConfig(
            config_id="array-fiber-broad-v08",
            label="便携光纤光谱仪（0.60 nm 伪 Voigt / 倾斜响应）",
            mode="parametric",
            kind="array_spectrometer",
            wavelength_medium=WavelengthMedium.VACUUM,
            band_min_nm=745.0,
            band_max_nm=815.0,
            n_channels=256,
            ilsf_fwhm_nm=TrackedParameter(value=0.60, unit="nm", source="preset"),
            ilsf_lorentz_fraction=TrackedParameter(
                value=0.25, unit="dimensionless", source="preset"
            ),
            relative_response=SpectralCurveSpec(
                wavelength_nm=(190.0, 1150.0),
                values=(1.0, 0.55),
                source="preset",
                source_ref="tilted_fiber_response",
            ),
            conversion_counts_m2_sr_per_joule=TrackedParameter(
                value=3.0e3, unit="counts m^2 sr / J", source="preset"
            ),
            exposure_s=TrackedParameter(value=0.05, unit="s", source="preset"),
            dark_rate_counts_s=TrackedParameter(value=25.0, unit="counts/s", source="preset"),
            read_noise_std_counts=TrackedParameter(value=12.0, unit="counts", source="preset"),
            full_well_counts=TrackedParameter(value=6.5e4, unit="counts", source="preset"),
            adc_bits=14,
            nonlinearity_curvature=0.0,
        ),
        VirtualInstrumentConfig(
            config_id="scanning-sr430-parametric-v08",
            label="扫描单色仪 + PMT/SR430（参数化合成计数）",
            mode="parametric",
            kind="scanning_monochromator",
            wavelength_medium=WavelengthMedium.VACUUM,
            band_min_nm=748.0,
            band_max_nm=815.0,
            n_channels=81,
            ilsf_fwhm_nm=TrackedParameter(value=0.15, unit="nm", source="preset"),
            collection_etendue_m2_sr=TrackedParameter(
                value=1.0e-15, unit="m^2 sr", source="preset"
            ),
            optical_transmission=TrackedParameter(
                value=0.25, unit="dimensionless", source="preset"
            ),
            quantum_efficiency=SpectralCurveSpec(
                wavelength_nm=(190.0, 1150.0),
                values=(0.50, 0.50),
                source="preset",
            ),
            bin_width_s=TrackedParameter(value=0.005, unit="s", source="preset"),
            bin_count=20,
            acquired_windows=3,
            dark_rate_counts_s=TrackedParameter(value=8.0, unit="counts/s", source="preset"),
            maximum_linear_rate_counts_s=TrackedParameter(
                value=1.0e6, unit="counts/s", source="preset"
            ),
            grating_index=2,
            entrance_slit_um=TrackedParameter(value=50.0, unit="um", source="preset"),
            exit_slit_um=TrackedParameter(value=100.0, unit="um", source="preset"),
        ),
        VirtualInstrumentConfig(
            config_id="iccd-gated-v08",
            label="门控增强阵列 ICCD（合成计数）",
            mode="parametric", kind="gated_intensified_array", requires_transient_source=True,
            wavelength_medium=WavelengthMedium.VACUUM,
            band_min_nm=748.0, band_max_nm=754.0, n_channels=80,
            ilsf_fwhm_nm=TrackedParameter(value=0.15, unit="nm", source="preset"),
            relative_response=SpectralCurveSpec(
                wavelength_nm=(190.0, 1150.0), values=(1.0, 1.0), source="preset",
            ),
            conversion_counts_m2_sr_per_joule=TrackedParameter(
                value=1.0e4, unit="counts m^2 sr / J", source="preset",
            ),
            gate_delay_s=TrackedParameter(value=15e-6, unit="s", source="preset"),
            gate_width_s=TrackedParameter(value=8e-6, unit="s", source="preset"),
            intensifier_gain=TrackedParameter(
                value=20.0, unit="counts/photoelectron", source="preset",
            ),
            dark_rate_counts_s=TrackedParameter(value=10.0, unit="counts/s", source="preset"),
            read_noise_std_counts=TrackedParameter(value=2.0, unit="counts", source="preset"),
            full_well_counts=TrackedParameter(value=1.0e5, unit="counts", source="preset"),
            adc_bits=16,
        ),
        VirtualInstrumentConfig(
            config_id="pmt-mcs-transient-v08",
            label="扫描 PMT/MCS（瞬态合成计数）",
            mode="parametric", kind="pmt_mcs_time_resolved", requires_transient_source=True,
            wavelength_medium=WavelengthMedium.VACUUM,
            band_min_nm=748.0, band_max_nm=754.0, n_channels=17,
            ilsf_fwhm_nm=TrackedParameter(value=0.2, unit="nm", source="preset"),
            collection_etendue_m2_sr=TrackedParameter(
                value=1.0e-15, unit="m^2 sr", source="preset",
            ),
            optical_transmission=TrackedParameter(
                value=0.25, unit="dimensionless", source="preset",
            ),
            quantum_efficiency=SpectralCurveSpec(
                wavelength_nm=(190.0, 1150.0), values=(0.5, 0.5), source="preset",
            ),
            gate_delay_s=TrackedParameter(value=8e-6, unit="s", source="preset"),
            bin_width_s=TrackedParameter(value=6e-6, unit="s", source="preset"),
            bin_count=8, acquired_windows=40,
            dark_rate_counts_s=TrackedParameter(value=8.0, unit="counts/s", source="preset"),
            maximum_linear_rate_counts_s=TrackedParameter(
                value=1.0e6, unit="counts/s", source="preset",
            ),
            grating_index=2,
            entrance_slit_um=TrackedParameter(value=50.0, unit="um", source="preset"),
            exit_slit_um=TrackedParameter(value=100.0, unit="um", source="preset"),
        ),
    ]
    if hardware_profile_yaml is not None and hardware_profile_yaml.is_file():
        presets.append(
            load_virtual_instrument_from_hardware_profile(
                hardware_profile_yaml,
                grating=2,
                band_nm=(748.0, 815.0),
                n_channels=81,
            )
        )
    return tuple(presets)


__all__ = [
    "VIRTUAL_INSTRUMENT_SCHEMA_VERSION",
    "DerivedGratingOptics",
    "GratingOpticsSpec",
    "InstrumentCapabilityAssessment",
    "InstrumentCapabilityLevel",
    "InstrumentMode",
    "ParameterSource",
    "SpectralCurveSpec",
    "TrackedParameter",
    "VirtualInstrumentConfig",
    "VirtualInstrumentKind",
    "assess_instrument_capabilities",
    "builtin_virtual_instrument_presets",
    "derive_grating_spectrometer_parameters",
    "load_virtual_instrument_from_hardware_profile",
]
