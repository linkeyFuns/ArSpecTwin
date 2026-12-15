"""Unified virtual observation executor reusing existing SpectrumV2 and count operators (V08-B/C).

Applies an optional :class:`VirtualInstrumentConfig` to an already-computed physical
``SceneSpectrum`` / ``SpectrumV2`` (steady-state) or ``TransientCRSolution`` (time-resolved),
preserving exact source provenance so switching or tuning instrument parameters NEVER forces
unconditional plasma kinetics re-solving.

Explicit semantic guarantees:
- ``kind="ideal_spectrum"`` returns the pure emergent physical spectrum with zero distortion;
- Synthetic virtual forward operators strictly execute ``mode="ideal"`` or ``mode="parametric"``
  and ALWAYS emit ``calibrated_absolute_counts=False`` and ``simulation_assumption_only=True``;
  attempting to execute ``mode="calibrated"`` through synthetic operators is rejected;
- Partial configs (e.g., ILSF known but etendue/slit unknown, as in the SR-500i manual
  dial-mark profile) cleanly degrade to ``broadened_shape_only`` or ``relative_spectral_shape``
  instead of fabricating absolute counts;
- Steady-state sources cannot run ``pmt_mcs_time_resolved`` or ``gated_intensified_array``
  (refusing to mislabel steady exposure as true transient gating);
- Transient sources reuse ``observe_transient_sr430`` or explicit adaptive-grid time-integrated
  ICCD gating over ``[gate_delay_s, gate_delay_s + gate_width_s]`` with photoelectron-stage
  shot-noise sampling before ``intensifier_gain`` amplification.
"""

from __future__ import annotations

import hashlib
import math
from contextlib import suppress
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray

from arspectwin.instrument.acquisition import ScanAxis, TimeBinSpec
from arspectwin.instrument.config import GeneralSpectrometerConfig
from arspectwin.instrument.detector import DetectorObservation, sample_detector
from arspectwin.instrument.general import digitize_array_counts, variable_pseudo_voigt_ilsf
from arspectwin.instrument.sr430 import (
    RectangularPreviewBudgetExceeded,
    SR430Configuration,
    SR430SyntheticCalibration,
    integrate_rectangular_passbands,
)
from arspectwin.instrument.virtual_twin import (
    InstrumentCapabilityAssessment,
    InstrumentCapabilityLevel,
    VirtualInstrumentConfig,
    assess_instrument_capabilities,
)
from arspectwin.kinetics.transient_cr import TransientCRSolution
from arspectwin.schemas import AtomicSnapshot, WavelengthMedium
from arspectwin.simulate.m2_forward import _build_m2_adaptive_source_grid
from arspectwin.simulate.scene import SceneSpectrum
from arspectwin.simulate.scene_observation import (
    ArraySceneAcquisition,
    ArraySceneObservation,
    SR430SceneAcquisition,
    SR430SceneObservation,
    _resolve_sampling,
    observe_exit_spectrum,
)
from arspectwin.simulate.transient_sr430 import (
    TransientSR430Acquisition,
    TransientSR430Observation,
    integrate_transient_gate,
    observe_transient_sr430,
)
from arspectwin.spectra.contract_v2 import (
    SpectralGridDeclaration,
    SpectrumV2,
    spectrum_v2,
)
from arspectwin.spectra.coordinates import (
    SpectralDensityUnit,
    convert_wavelength_medium,
    energy_radiance_to_photon_radiance,
)
from arspectwin.spectra.cr import atomic_cr_spectrum
from arspectwin.spectra.photon_energy import (
    LEGACY_PHOTON_ENERGY_CONVENTION,
    PhotonEnergyConvention,
)

FloatArray = NDArray[np.float64]


def _require_domain(
    name: str, declared: tuple[float, float] | None, actual: tuple[float, float] | None,
) -> None:
    if declared is None:
        return
    if actual is None:
        raise ValueError(f"{name} has a declared validity domain but no applicable coordinate")
    if not all(map(math.isfinite, actual)) or actual[1] < actual[0]:
        raise ValueError(f"{name} evaluation interval must be finite and ordered")
    rounding = 32.0 * np.finfo(np.float64).eps * max(map(abs, (*declared, *actual)))
    if actual[0] < declared[0] - rounding or actual[1] > declared[1] + rounding:
        raise ValueError(f"{name} {declared} does not cover evaluation interval {actual}")


def _validate_observation_domains(
    config: VirtualInstrumentConfig,
    capability: InstrumentCapabilityAssessment,
    *,
    time_s: tuple[float, float] | None,
    source_grid_m: FloatArray | None = None,
    rectangular_passband: bool = False,
) -> None:
    """Bind the declared domains to shifted wavelength and elapsed acquisition time."""
    if config.wavelength_offset_nm.value is None:
        raise ValueError("wavelength_offset_nm is required for instrument observation")
    offset = config.wavelength_offset_nm.value
    half_width = (config.ilsf_fwhm_nm.value or 0.0) / 2.0 if rectangular_passband else 0.0
    band = (config.band_min_nm + offset - half_width, config.band_max_nm + offset + half_width)
    if not all(map(math.isfinite, band)) or not 0.0 < band[0] < band[1]:
        raise ValueError("shifted instrument wavelength interval must be finite and positive")
    _require_domain("instrument valid_wavelength_nm", config.valid_wavelength_nm, band)
    for name, parameter in config.iter_tracked_parameters():
        if capability.parameter_roles[name] != "operator" or parameter.value is None:
            continue
        evaluation_band = band
        if name.startswith("ilsf_") and source_grid_m is not None:
            evaluation_band = (float(source_grid_m[0]) * 1e9, float(source_grid_m[-1]) * 1e9)
        _require_domain(f"{name}.valid_wavelength_nm", parameter.valid_wavelength_nm,
                        evaluation_band)
        _require_domain(f"{name}.valid_time_s", parameter.valid_time_s, time_s)


def _scan_time_bounds(acquisition: TransientSR430Acquisition) -> tuple[float, float]:
    """Time interval sampled by the SR430 model, including the outer GH jitter node."""
    delay = acquisition.time_bins.time_zero_s + acquisition.trigger_delay_s
    jitter = 0.0
    if acquisition.trigger_jitter_std_s > 0.0:
        nodes, _ = np.polynomial.hermite.hermgauss(acquisition.jitter_quadrature_order)
        jitter = math.sqrt(2.0) * acquisition.trigger_jitter_std_s * float(np.max(np.abs(nodes)))
    duration = acquisition.time_bins.bin_width_s * acquisition.time_bins.bin_count
    return delay - jitter, delay + duration + jitter


@dataclass
class _TransientGateSpectrumSource:
    wavelength_m: FloatArray
    spectral_density_W_m2_sr_m: FloatArray
    wavelength_medium: WavelengthMedium
    photon_energy_convention: PhotonEnergyConvention


@dataclass(frozen=True)
class ICCDReadout:
    """Primary photoelectron expectation and intensified detector output in separate stages."""

    expected_primary_photoelectrons: FloatArray
    linear_variance_counts2: FloatArray
    expected_full_well_mask: NDArray[np.bool_]
    sampled_readout: DetectorObservation | None


@dataclass(frozen=True)
class VirtualObservationResult:
    """Unified output of observing a physical spectrum through a VirtualInstrumentConfig."""

    temporal_regime: Literal["steady_state", "transient_gated"]
    source_spectrum_sha256: str
    config: VirtualInstrumentConfig
    capability: InstrumentCapabilityAssessment
    output_capability: InstrumentCapabilityLevel
    wavelength_medium: WavelengthMedium
    source_wavelength_m: FloatArray
    emergent_spectral_density: FloatArray
    convolved_spectral_density: FloatArray | None
    observation_axis_m: FloatArray
    observation_unit: str
    expected_observation: FloatArray
    sampled_observation: FloatArray | None
    native_array: ArraySceneObservation | None = None
    native_sr430: SR430SceneObservation | None = None
    native_transient_sr430: TransientSR430Observation | None = None
    calibrated_absolute_counts: Literal[False] = False
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False
    degradation_reasons: tuple[str, ...] = ()
    physical_integration_bounds_m: tuple[float, float] | None = None
    temporal_quadrature_panel_count: int | None = None
    temporal_quadrature_relative_error_estimate: float | None = None
    iccd_readout: ICCDReadout | None = None


def _spectrum_sha256(spectrum: SpectrumV2) -> str:
    h = hashlib.sha256()
    h.update(spectrum.grid.wavelength_medium.value.encode("utf-8"))
    h.update(np.ascontiguousarray(spectrum.wavelength_m, dtype="<f8").tobytes())
    h.update(np.ascontiguousarray(spectrum.spectral_density, dtype="<f8").tobytes())
    return "sha256:" + h.hexdigest()


def _clamped_ilsf_curve_nm(
    config: VirtualInstrumentConfig, source_wl_m: FloatArray
) -> tuple[tuple[float, ...], tuple[float, ...], tuple[float, ...]]:
    """Build aligned clamped ILSF nodes spanning the full source grid and observation band."""
    assert config.ilsf_fwhm_nm.value is not None
    w0_nm = float(config.ilsf_fwhm_nm.value)
    w1_nm = (
        float(config.ilsf_fwhm_end_nm.value)
        if config.ilsf_fwhm_end_nm is not None and config.ilsf_fwhm_end_nm.value is not None
        else w0_nm
    )
    lor = float(config.ilsf_lorentz_fraction.value or 0.0)
    offset_nm = float(config.wavelength_offset_nm.value or 0.0)
    b_lo = config.band_min_nm + offset_nm
    b_hi = config.band_max_nm + offset_nm
    src_lo = float(source_wl_m[0]) * 1e9
    src_hi = float(source_wl_m[-1]) * 1e9
    ilsf_lo = min(b_lo, src_lo) - 1e-6
    ilsf_hi = max(b_hi, src_hi) + 1e-6

    pts: list[tuple[float, float]] = [(ilsf_lo, w0_nm)]
    if b_lo > ilsf_lo + 1e-9:
        pts.append((b_lo, w0_nm))
    if b_hi > pts[-1][0] + 1e-9:
        pts.append((b_hi, w1_nm))
    if ilsf_hi > pts[-1][0] + 1e-9:
        pts.append((ilsf_hi, w1_nm))
    wls = tuple(p[0] for p in pts)
    fwhms = tuple(p[1] for p in pts)
    lors = (lor,) * len(pts)
    return wls, fwhms, lors


def _eval_ilsf_arrays(
    wavelength_m: FloatArray, config: VirtualInstrumentConfig
) -> tuple[FloatArray, FloatArray]:
    wls_nm, fwhms_nm, lors = _clamped_ilsf_curve_nm(config, wavelength_m)
    wls_m = np.asarray(wls_nm, dtype=np.float64) * 1e-9
    fwhm_m = np.interp(wavelength_m, wls_m, np.asarray(fwhms_nm, dtype=np.float64) * 1e-9)
    lorentz = np.full_like(wavelength_m, lors[0])
    return np.asarray(fwhm_m, dtype=np.float64), lorentz


def _interpolate_curve_on_m(
    wavelength_m: FloatArray,
    curve_wl_nm: tuple[float, ...],
    curve_vals: tuple[float, ...],
) -> FloatArray:
    c_wl_m = np.asarray(curve_wl_nm, dtype=np.float64) * 1e-9
    c_val = np.asarray(curve_vals, dtype=np.float64)
    if wavelength_m[0] < c_wl_m[0] or wavelength_m[-1] > c_wl_m[-1]:
        raise ValueError("spectral response/QE curve does not cover the full source grid")
    return np.asarray(np.interp(wavelength_m, c_wl_m, c_val), dtype=np.float64)


def _build_array_config(
    config: VirtualInstrumentConfig, source_wl_m: FloatArray
) -> GeneralSpectrometerConfig:
    assert config.ilsf_fwhm_nm.value is not None
    assert config.relative_response is not None
    assert config.conversion_counts_m2_sr_per_joule.value is not None
    assert config.exposure_s.value is not None
    assert config.dark_rate_counts_s.value is not None
    assert config.read_noise_std_counts.value is not None
    assert config.full_well_counts.value is not None
    assert config.adc_bits is not None

    offset_nm = float(config.wavelength_offset_nm.value or 0.0)
    wl_min_nm = config.band_min_nm + offset_nm
    wl_max_nm = config.band_max_nm + offset_nm
    if wl_min_nm <= 0.0:
        raise ValueError("wavelength_offset_nm shifted pixel edges to non-positive wavelength")
    ilsf_wls, ilsf_fwhms, ilsf_lors = _clamped_ilsf_curve_nm(config, source_wl_m)
    return GeneralSpectrometerConfig(
        schema_version="1.0.0",
        model_id=config.config_id,
        wavelength_medium=config.wavelength_medium,
        wavelength_min_nm=wl_min_nm,
        wavelength_max_nm=wl_max_nm,
        pixel_count=config.n_channels,
        ilsf_wavelength_nm=ilsf_wls,
        ilsf_fwhm_nm=ilsf_fwhms,
        ilsf_lorentz_fraction=ilsf_lors,
        response_wavelength_nm=config.relative_response.wavelength_nm,
        relative_response=config.relative_response.values,
        exposure_s=config.exposure_s.value,
        conversion_counts_m2_sr_per_joule=config.conversion_counts_m2_sr_per_joule.value,
        dark_rate_counts_s=config.dark_rate_counts_s.value,
        read_noise_std_counts=config.read_noise_std_counts.value,
        full_well_counts=config.full_well_counts.value,
        adc_bits=config.adc_bits,
        nonlinearity_curvature=config.nonlinearity_curvature,
        simulation_assumption_only=True,
    )


def _build_sr430_acquisition(
    config: VirtualInstrumentConfig, *, random_seed: int | None
) -> SR430SceneAcquisition:
    assert config.ilsf_fwhm_nm.value is not None
    assert config.collection_etendue_m2_sr.value is not None
    assert config.optical_transmission.value is not None
    assert config.quantum_efficiency is not None
    assert config.bin_width_s.value is not None
    assert config.bin_count is not None
    assert config.acquired_windows is not None
    assert config.dark_rate_counts_s.value is not None
    assert config.maximum_linear_rate_counts_s.value is not None
    assert config.entrance_slit_um.value is not None
    assert config.exit_slit_um.value is not None

    setpoints_m = np.linspace(config.band_min_nm, config.band_max_nm, config.n_channels) * 1e-9
    sr_cfg = SR430Configuration(
        instrument_id=config.config_id,
        grating=config.grating_index or 2,
        entrance_slit_m=config.entrance_slit_um.value * 1e-6,
        exit_slit_m=config.exit_slit_um.value * 1e-6,
        counting_settings_id=f"{config.config_id}:virtual",
    )
    sr_cal = SR430SyntheticCalibration(
        configuration=sr_cfg,
        response_axis=ScanAxis(
            np.asarray(config.quantum_efficiency.wavelength_nm, dtype=np.float64) * 1e-9,
            config.wavelength_medium,
        ),
        quantum_efficiency=config.quantum_efficiency.values,
        collection_etendue_m2_sr=config.collection_etendue_m2_sr.value,
        monochromator_passband_m=config.ilsf_fwhm_nm.value * 1e-9,
        monochromator_transmission=config.optical_transmission.value,
        wavelength_offset_m=(config.wavelength_offset_nm.value or 0.0) * 1e-9,
        dark_rate_counts_s=config.dark_rate_counts_s.value,
        maximum_linear_rate_counts_s=config.maximum_linear_rate_counts_s.value,
    )
    return SR430SceneAcquisition(
        setpoints=ScanAxis(setpoints_m, config.wavelength_medium),
        time_bins=TimeBinSpec(bin_width_s=config.bin_width_s.value, bin_count=config.bin_count),
        acquired_windows=(config.acquired_windows,) * config.n_channels,
        configuration=sr_cfg,
        calibration=sr_cal,
        synthetic_test_only=True,
        random_seed=random_seed,
    )


def observe_steady_spectrum_with_virtual_instrument(
    source: SceneSpectrum[Any] | SpectrumV2,
    config: VirtualInstrumentConfig,
    *,
    random_seed: int | None = None,
) -> VirtualObservationResult:
    """Apply a VirtualInstrumentConfig to an immutable steady-state SceneSpectrum or SpectrumV2.

    Never recomputes plasma kinetics or radiative transfer. Strictly refuses transient-only
    instrument kinds on steady-state spectra and refuses executing ``mode="calibrated"``
    through synthetic-only forward operators.
    """
    if config.mode == "calibrated":
        raise ValueError(
            "synthetic virtual observation operators cannot execute mode='calibrated'; "
            "use mode='parametric' for synthetic studies or an approved calibrated forward "
            "operator for real experimental evaluation"
        )
    if config.requires_transient_source or config.kind in (
        "pmt_mcs_time_resolved",
        "gated_intensified_array",
    ):
        raise ValueError(
            f"instrument kind={config.kind!r} requires a transient plasma source "
            "(cannot run true time-resolved gating on a steady-state spectrum)"
        )

    if isinstance(source, SceneSpectrum):
        spectrum = source.emergent
        src_sha = source.emergent_sha256
    else:
        spectrum = source
        src_sha = _spectrum_sha256(spectrum)

    if spectrum.grid.spectral_density_unit is not SpectralDensityUnit.PER_METRE:
        raise ValueError("virtual instrument observation requires energy radiance per metre")
    if spectrum.grid.wavelength_medium is not config.wavelength_medium:
        raise ValueError(
            f"wavelength medium mismatch: spectrum={spectrum.grid.wavelength_medium.value!r}, "
            f"instrument={config.wavelength_medium.value!r}"
        )

    wl_m = np.asarray(spectrum.wavelength_m, dtype=np.float64)
    rad = np.asarray(spectrum.spectral_density, dtype=np.float64)
    cap = assess_instrument_capabilities(config)

    # 1. Ideal physical spectrum (no instrumental distortion)
    if config.kind == "ideal_spectrum" or cap.capability_level == "ideal_physical_only":
        _require_domain(
            "instrument valid_wavelength_nm", config.valid_wavelength_nm,
            (config.band_min_nm, config.band_max_nm),
        )
        lo_m = config.band_min_nm * 1e-9
        hi_m = config.band_max_nm * 1e-9
        rounding_m = 32.0 * np.finfo(np.float64).eps * hi_m
        mask = (wl_m >= lo_m - rounding_m) & (wl_m <= hi_m + rounding_m)
        if config.valid_wavelength_nm is not None:
            valid_lo_nm, valid_hi_nm = config.valid_wavelength_nm
            mask &= (wl_m >= valid_lo_nm * 1e-9) & (wl_m <= valid_hi_nm * 1e-9)
        if not np.any(mask):
            raise ValueError("ideal observation band has no overlap with source wavelength grid")
        return VirtualObservationResult(
            temporal_regime="steady_state",
            source_spectrum_sha256=src_sha,
            config=config,
            capability=cap,
            output_capability="ideal_physical_only",
            wavelength_medium=config.wavelength_medium,
            source_wavelength_m=wl_m,
            emergent_spectral_density=rad,
            convolved_spectral_density=rad.copy(),
            observation_axis_m=wl_m[mask],
            observation_unit="W m^-2 sr^-1 m^-1",
            expected_observation=rad[mask],
            sampled_observation=None,
            degradation_reasons=cap.missing_for_absolute_counts,
        )

    # Select the same optical kernel for preview, shape and counts within each instrument kind.
    duration_s = config.exposure_s.value
    scanning = config.kind == "scanning_monochromator"
    if scanning and config.bin_width_s.value is not None and config.bin_count is not None:
        duration_s = config.bin_width_s.value * config.bin_count
    _validate_observation_domains(
        config, cap, time_s=(0.0, duration_s) if duration_s is not None else None,
        source_grid_m=None if scanning else wl_m, rectangular_passband=scanning,
    )
    assert config.ilsf_fwhm_nm.value is not None
    width_m = config.ilsf_fwhm_nm.value * 1e-9
    if scanning:
        _resolve_sampling(wl_m, width_m)
        # Preview shares the source axis. Leave it unavailable if that entire axis cannot
        # be shown under the instrument's domain. The separately bound scan still runs.
        domains = (config.valid_wavelength_nm, config.ilsf_fwhm_nm.valid_wavelength_nm)
        preview_supported = all(
            domain is None or domain[0] * 1e-9 <= wl_m[0] - width_m / 2.0
            and wl_m[-1] + width_m / 2.0 <= domain[1] * 1e-9
            for domain in domains
        )
        convolved = None
        if preview_supported:
            # The native scan does not depend on this optional source-axis curve.
            with suppress(RectangularPreviewBudgetExceeded):
                convolved = integrate_rectangular_passbands(
                    wl_m, rad, wl_m, width_m, medium=config.wavelength_medium,
                    response=wl_m[[0, -1]], efficiency=(1.0, 1.0), photon_weighted=False,
                    clip_coordinate_roundoff=True, preview_zero_outside_source=True,
                ) / width_m
    else:
        if config.ilsf_lorentz_fraction.value is None:
            raise ValueError("ilsf_lorentz_fraction is required for pseudo-Voigt evaluation")
        fwhm_m, lor = _eval_ilsf_arrays(wl_m, config)
        _resolve_sampling(wl_m, float(np.min(fwhm_m)))
        convolved = variable_pseudo_voigt_ilsf(
            wl_m, rad, fwhm_m, lor, max_truncated_mass_fraction=1e-3
        )

    # 2. Full synthetic array counts (reuses existing ArraySceneAcquisition + observe_exit_spectrum)
    if config.kind == "array_spectrometer" and cap.can_output_synthetic_counts:
        arr_cfg = _build_array_config(config, wl_m)
        native_arr = observe_exit_spectrum(
            spectrum, ArraySceneAcquisition(instrument=arr_cfg, random_seed=random_seed)
        )
        assert isinstance(native_arr, ArraySceneObservation)
        offset_m = float(config.wavelength_offset_nm.value or 0.0) * 1e-9
        centers = 0.5 * (native_arr.pixel_edges_m[:-1] + native_arr.pixel_edges_m[1:]) - offset_m
        sampled = (
            np.asarray(native_arr.native.counts, dtype=np.float64)
            if random_seed is not None
            else None
        )
        return VirtualObservationResult(
            temporal_regime="steady_state",
            source_spectrum_sha256=src_sha,
            config=config,
            capability=cap,
            output_capability="synthetic_absolute_counts",
            wavelength_medium=config.wavelength_medium,
            source_wavelength_m=wl_m,
            emergent_spectral_density=rad,
            convolved_spectral_density=convolved,
            observation_axis_m=centers,
            observation_unit="counts",
            expected_observation=np.asarray(
                native_arr.native.expected_linear_counts, dtype=np.float64
            ),
            sampled_observation=sampled,
            native_array=native_arr,
        )

    # 3. Full synthetic SR430 scanning counts (reuses existing SR430SceneAcquisition)
    if config.kind == "scanning_monochromator" and cap.can_output_synthetic_counts:
        sr_acq = _build_sr430_acquisition(config, random_seed=random_seed)
        native_sr = observe_exit_spectrum(spectrum, sr_acq)
        assert isinstance(native_sr, SR430SceneObservation)
        sampled_sr = (
            np.asarray(native_sr.native.sampled_raw_counts, dtype=np.float64)
            if native_sr.native.sampled_raw_counts is not None
            else None
        )
        return VirtualObservationResult(
            temporal_regime="steady_state",
            source_spectrum_sha256=src_sha,
            config=config,
            capability=cap,
            output_capability="synthetic_absolute_counts",
            wavelength_medium=config.wavelength_medium,
            source_wavelength_m=wl_m,
            emergent_spectral_density=rad,
            convolved_spectral_density=convolved,
            observation_axis_m=sr_acq.setpoints.center_wavelengths_m.copy(),
            observation_unit="counts",
            expected_observation=np.asarray(
                native_sr.native.expected_raw_counts, dtype=np.float64
            ),
            sampled_observation=sampled_sr,
            native_sr430=native_sr,
        )

    # 4. Graceful degradation: broadened_shape_only or relative_spectral_shape.
    # Never fabricates absolute counts!
    axis_m = np.linspace(config.band_min_nm, config.band_max_nm, config.n_channels) * 1e-9
    offset_m = (config.wavelength_offset_nm.value or 0.0) * 1e-9
    query_m = axis_m + offset_m
    source_domain_m = (float(wl_m[0]), float(wl_m[-1]))
    _require_domain(
        "source wavelength domain", source_domain_m, (float(query_m[0]), float(query_m[-1])),
    )
    if not scanning:
        query_m = np.clip(query_m, *source_domain_m)
    curve = config.relative_response or config.quantum_efficiency
    if scanning:
        curve = config.quantum_efficiency or config.relative_response
        spectral_shape = integrate_rectangular_passbands(
            wl_m, rad, query_m, width_m, medium=config.wavelength_medium,
            response=np.asarray(curve.wavelength_nm) * 1e-9 if curve else wl_m[[0, -1]],
            efficiency=curve.values if curve else (1.0, 1.0),
            photon_weighted=config.quantum_efficiency is not None,
            clip_coordinate_roundoff=True,
        ) / width_m
    elif curve is not None:
        weights = _interpolate_curve_on_m(wl_m, curve.wavelength_nm, curve.values)
        input_density = rad
        if config.relative_response is None:
            vac = convert_wavelength_medium(
                wl_m, source=config.wavelength_medium, target=WavelengthMedium.VACUUM,
            )
            input_density = energy_radiance_to_photon_radiance(vac, rad)
        fwhm_m, lor = _eval_ilsf_arrays(wl_m, config)
        weighted = variable_pseudo_voigt_ilsf(
            wl_m, input_density * weights, fwhm_m, lor, max_truncated_mass_fraction=1e-3,
        )
        spectral_shape = np.asarray(np.interp(query_m, wl_m, weighted), dtype=np.float64)
    else:
        assert convolved is not None
        spectral_shape = np.asarray(np.interp(query_m, wl_m, convolved), dtype=np.float64)
    if cap.capability_level == "relative_spectral_shape":
        peak = float(np.max(spectral_shape))
        norm_out = spectral_shape / peak if peak > 0.0 else spectral_shape
        unit_label = "relative_normalized_shape"
    else:
        norm_out = spectral_shape
        unit_label = "W m^-2 sr^-1 m^-1 (ILSF-broadened)"

    return VirtualObservationResult(
        temporal_regime="steady_state",
        source_spectrum_sha256=src_sha,
        config=config,
        capability=cap,
        output_capability=cap.capability_level,
        wavelength_medium=config.wavelength_medium,
        source_wavelength_m=wl_m,
        emergent_spectral_density=rad,
        convolved_spectral_density=convolved,
        observation_axis_m=axis_m,
        observation_unit=unit_label,
        expected_observation=norm_out,
        sampled_observation=None,
        degradation_reasons=cap.missing_for_absolute_counts,
    )


def observe_transient_solution_with_virtual_instrument(
    solution: TransientCRSolution,
    atomic: AtomicSnapshot,
    *,
    line_of_sight_m: float,
    config: VirtualInstrumentConfig,
    intrinsic_gaussian_sigma_m: float = 2.0e-12,
    intrinsic_lorentz_hwhm_m: float = 0.0,
    random_seed: int | None = None,
) -> VirtualObservationResult:
    """Observe a time-resolved TransientCRSolution via PMT+MCS or gated intensified array.

    Explicitly separates transient gated semantics from steady-state exposure:
    - ``pmt_mcs_time_resolved`` delegates directly to ``observe_transient_sr430``;
    - ``gated_intensified_array`` integrates the continuous transient population trajectory
      over ``[gate_delay_s, gate_delay_s + gate_width_s]`` using knot-aware adaptive quadrature,
      synthesizes the gate-integrated emergent ``SpectrumV2`` on an adaptive line-resolving
      grid, and applies photoelectron-stage Poisson sampling prior to ``intensifier_gain``
      amplification.
    """
    if config.mode == "calibrated":
        raise ValueError(
            "synthetic transient virtual observation operators cannot execute mode='calibrated'"
        )
    if config.kind not in ("pmt_mcs_time_resolved", "gated_intensified_array"):
        raise ValueError(
            f"transient observation requires kind in ('pmt_mcs_time_resolved', "
            f"'gated_intensified_array'); got {config.kind!r}"
        )
    if not math.isfinite(line_of_sight_m) or line_of_sight_m <= 0.0:
        raise ValueError("line_of_sight_m must be finite and positive")
    if not math.isclose(line_of_sight_m, solution.line_of_sight_m, rel_tol=1e-12, abs_tol=0.0):
        raise ValueError(
            f"line_of_sight_m={line_of_sight_m:.6g} m differs from solved drive "
            f"line_of_sight_m={solution.line_of_sight_m:.6g} m"
        )

    cap = assess_instrument_capabilities(config)
    sol_hash = "sha256:" + hashlib.sha256(
        np.ascontiguousarray(solution.populations_m3, dtype="<f8").tobytes()
    ).hexdigest()

    if config.kind == "pmt_mcs_time_resolved":
        if not cap.can_output_synthetic_counts:
            raise ValueError(
                "pmt_mcs_time_resolved missing required parameters: "
                f"{cap.missing_for_absolute_counts}"
            )
        sr_acq = _build_sr430_acquisition(config, random_seed=random_seed)
        tr_acq = TransientSR430Acquisition(
            setpoints=sr_acq.setpoints,
            time_bins=sr_acq.time_bins,
            acquired_windows=sr_acq.acquired_windows,
            configuration=sr_acq.configuration,
            calibration=sr_acq.calibration,
            synthetic_test_only=True,
            trigger_delay_s=float(config.gate_delay_s.value or 0.0),
            trigger_jitter_std_s=float(config.trigger_jitter_sigma_s.value or 0.0),
            max_subintervals_per_bin=1024,
            resolve_ode_steps=True,
            random_seed=random_seed,
        )
        _validate_observation_domains(
            config, cap, time_s=_scan_time_bounds(tr_acq), rectangular_passband=True,
        )
        assert config.ilsf_fwhm_nm.value is not None
        pad_m = max(12.0 * config.ilsf_fwhm_nm.value * 1e-9, 1.0e-9)
        offset_m = tr_acq.calibration.wavelength_offset_m if tr_acq.calibration else 0.0
        src_bounds_m = (
            max(config.band_min_nm * 1e-9 + offset_m - pad_m, 1e-9),
            config.band_max_nm * 1e-9 + offset_m + pad_m,
        )
        tr_obs = observe_transient_sr430(
            solution,
            atomic,
            acquisition=tr_acq,
            wavelength_medium=config.wavelength_medium,
            source_bounds_m=src_bounds_m,
            sampling_fwhm_m=config.ilsf_fwhm_nm.value * 1e-9,
            line_of_sight_m=line_of_sight_m,
            intrinsic_gaussian_sigma_pm=intrinsic_gaussian_sigma_m * 1e12,
            intrinsic_lorentz_hwhm_pm=intrinsic_lorentz_hwhm_m * 1e12,
        )
        sampled_2d = (
            np.asarray(tr_obs.sampled_counts_per_bin, dtype=np.float64)
            if tr_obs.sampled_counts_per_bin is not None
            else None
        )
        return VirtualObservationResult(
            temporal_regime="transient_gated",
            source_spectrum_sha256=sol_hash,
            config=config,
            capability=cap,
            output_capability="synthetic_absolute_counts",
            wavelength_medium=config.wavelength_medium,
            source_wavelength_m=tr_obs.setpoints_m.copy(),
            emergent_spectral_density=np.zeros_like(tr_obs.setpoints_m),
            convolved_spectral_density=None,
            observation_axis_m=tr_obs.setpoints_m.copy(),
            observation_unit="counts_per_gate_bin (2D: setpoints x time_bins)",
            expected_observation=np.asarray(tr_obs.expected_counts_per_bin, dtype=np.float64),
            sampled_observation=sampled_2d,
            native_transient_sr430=tr_obs,
            physical_integration_bounds_m=src_bounds_m,
        )

    # Gated intensified array (ICCD)
    if not cap.can_output_synthetic_counts:
        raise ValueError(
            "gated_intensified_array missing required parameters: "
            f"{cap.missing_for_absolute_counts}"
        )
    if float(config.trigger_jitter_sigma_s.value or 0.0) > 0.0:
        raise ValueError(
            "nonzero trigger_jitter_sigma_s is not yet supported on gated_intensified_array; "
            "use pmt_mcs_time_resolved for jittered transient gating"
        )
    if config.ilsf_lorentz_fraction.value is None:
        raise ValueError("ilsf_lorentz_fraction is required for pseudo-Voigt evaluation")
    assert config.gate_width_s.value is not None
    assert config.intensifier_gain.value is not None
    assert config.ilsf_fwhm_nm.value is not None
    assert config.relative_response is not None
    assert config.conversion_counts_m2_sr_per_joule.value is not None
    assert config.dark_rate_counts_s.value is not None
    assert config.read_noise_std_counts.value is not None
    assert config.full_well_counts.value is not None
    assert config.adc_bits is not None

    t_start = float(config.gate_delay_s.value or 0.0)
    t_end = t_start + float(config.gate_width_s.value)
    if t_start < solution.time_s[0] - 1e-12 or t_end > solution.time_s[-1] + 1e-12:
        raise ValueError(
            f"ICCD gate [{t_start:.6g}, {t_end:.6g}] s lies outside transient solution "
            f"[{solution.time_s[0]:.6g}, {solution.time_s[-1]:.6g}] s"
        )
    gl_nodes, gl_weights = np.polynomial.legendre.leggauss(5)
    quadrature_rtol = 1e-5
    split_times = np.asarray(solution.drive_knots_s, dtype=np.float64)
    if solution.ode_step_times_s is not None:
        # Resolve population relaxation inside constant drives using the dense-output segments.
        split_times = np.union1d(split_times, solution.ode_step_times_s)
    integrated_pop, _, panel_count, rel_error = integrate_transient_gate(
        solution.evaluate_at,
        t_a=t_start, t_b=t_end, drive_knots=split_times,
        gl_fracs=0.5 * (gl_nodes + 1.0), gl_norm_weights=0.5 * gl_weights,
        output_size=len(solution.state_ids), baseline=0.0,
        adaptive=True, max_panels=1024, rtol=quadrature_rtol,
    )
    if rel_error > quadrature_rtol:
        raise ValueError(f"ICCD gate population quadrature did not converge ({rel_error:.3g})")
    mean_pop = integrated_pop / float(config.gate_width_s.value)
    pop_dict = {
        lvl: float(max(val, 0.0))
        for lvl, val in zip(solution.state_ids, mean_pop.tolist(), strict=True)
    }

    transitions = tuple(tr for tr in atomic.transitions if tr.upper_level_id in pop_dict)
    if not transitions:
        raise ValueError("atomic snapshot has no transitions matching solved transient state_ids")

    # Build adaptive source grid resolving BOTH intrinsic line widths and ILSF passband (C1)
    offset_nm = float(config.wavelength_offset_nm.value or 0.0)
    wl_min_nm = config.band_min_nm + offset_nm
    wl_max_nm = config.band_max_nm + offset_nm
    if wl_min_nm <= 0.0:
        raise ValueError("wavelength_offset_nm shifted ICCD band to non-positive wavelength")
    max_fwhm_nm = max(
        config.ilsf_fwhm_nm.value,
        float(
            config.ilsf_fwhm_end_nm.value
            if config.ilsf_fwhm_end_nm is not None and config.ilsf_fwhm_end_nm.value is not None
            else config.ilsf_fwhm_nm.value
        ),
    )
    pad_m = max(12.0 * max_fwhm_nm * 1e-9, 1.0e-9)
    grid_lo_m = max(wl_min_nm * 1e-9 - pad_m, 1.0e-9)
    grid_hi_m = wl_max_nm * 1e-9 + pad_m
    min_fwhm_m = min(
        config.ilsf_fwhm_nm.value * 1e-9,
        float(
            config.ilsf_fwhm_end_nm.value * 1e-9
            if config.ilsf_fwhm_end_nm is not None and config.ilsf_fwhm_end_nm.value is not None
            else config.ilsf_fwhm_nm.value * 1e-9
        ),
    )
    grid_m = _build_m2_adaptive_source_grid(
        atomic,
        wavelength_medium=config.wavelength_medium,
        lower_m=grid_lo_m,
        upper_m=grid_hi_m,
        sampling_fwhm_m=min_fwhm_m,
        gaussian_sigma_m=intrinsic_gaussian_sigma_m,
        lorentz_hwhm_m=intrinsic_lorentz_hwhm_m,
        source_grid_points=max(1001, int(math.ceil((grid_hi_m - grid_lo_m) / (min_fwhm_m / 10.0)))),
    )
    _validate_observation_domains(config, cap, time_s=(t_start, t_end), source_grid_m=grid_m)

    cr_spec = atomic_cr_spectrum(
        atomic,
        transitions,
        population_by_level_m3=pop_dict,
        line_of_sight_m=line_of_sight_m,
        wavelength_m=grid_m,
        wavelength_medium=config.wavelength_medium,
        gaussian_sigma_m=intrinsic_gaussian_sigma_m,
        lorentz_hwhm_m=intrinsic_lorentz_hwhm_m,
        photon_energy_convention=LEGACY_PHOTON_ENERGY_CONVENTION,
    )
    gate_v2 = spectrum_v2(
        _TransientGateSpectrumSource(
            wavelength_m=grid_m,
            spectral_density_W_m2_sr_m=cr_spec.spectral_density_W_m2_sr_m,
            wavelength_medium=config.wavelength_medium,
            photon_energy_convention=LEGACY_PHOTON_ENERGY_CONVENTION,
        ),
        grid=SpectralGridDeclaration(
            wavelength_medium=config.wavelength_medium,
            photon_energy_convention=LEGACY_PHOTON_ENERGY_CONVENTION,
            spectral_density_unit=SpectralDensityUnit.PER_METRE,
        ),
    )

    # First evaluate expected pre-intensifier photoelectron counts (G = 1, noise-free)
    gain = float(config.intensifier_gain.value)
    ilsf_wls, ilsf_fwhms, ilsf_lors = _clamped_ilsf_curve_nm(config, grid_m)
    pe_arr_cfg = GeneralSpectrometerConfig(
        schema_version="1.0.0",
        model_id=config.config_id,
        wavelength_medium=config.wavelength_medium,
        wavelength_min_nm=wl_min_nm,
        wavelength_max_nm=wl_max_nm,
        pixel_count=config.n_channels,
        ilsf_wavelength_nm=ilsf_wls,
        ilsf_fwhm_nm=ilsf_fwhms,
        ilsf_lorentz_fraction=ilsf_lors,
        response_wavelength_nm=config.relative_response.wavelength_nm,
        relative_response=config.relative_response.values,
        exposure_s=float(config.gate_width_s.value),
        conversion_counts_m2_sr_per_joule=float(config.conversion_counts_m2_sr_per_joule.value),
        dark_rate_counts_s=float(config.dark_rate_counts_s.value),
        read_noise_std_counts=0.0,
        full_well_counts=float(config.full_well_counts.value),
        adc_bits=config.adc_bits,
        nonlinearity_curvature=0.0,
        simulation_assumption_only=True,
    )
    native_pe = observe_exit_spectrum(
        gate_v2, ArraySceneAcquisition(instrument=pe_arr_cfg, random_seed=None)
    )
    assert isinstance(native_pe, ArraySceneObservation)
    expected_pe = np.asarray(native_pe.native.expected_linear_counts, dtype=np.float64)
    read_noise = config.read_noise_std_counts.value
    full_well = config.full_well_counts.value
    with np.errstate(over="ignore", invalid="ignore"):
        expected_intensified = gain * expected_pe
        variance = gain * expected_intensified + read_noise * read_noise
    if not np.all(np.isfinite(variance)) or not np.all(np.isfinite(expected_intensified)):
        raise ValueError("ICCD linear count expectation or variance is non-finite")

    sampled: DetectorObservation | None = None
    if random_seed is not None:
        # Sample photoelectron Poisson shot noise BEFORE multiplying by intensifier gain G
        # so intensified shot-noise variance scales physically as G^2 * N_pe (+ read_noise^2).
        rng = np.random.default_rng(random_seed)
        pe_draw = sample_detector(expected_pe, 0.0, rng)
        read_draw = rng.normal(0.0, read_noise, size=pe_draw.shape) if read_noise > 0.0 else 0.0
        sampled = digitize_array_counts(
            gain * pe_draw + read_draw, full_well_counts=full_well, adc_bits=config.adc_bits,
            nonlinearity_curvature=config.nonlinearity_curvature,
        )

    offset_m = offset_nm * 1e-9
    centers = 0.5 * (native_pe.pixel_edges_m[:-1] + native_pe.pixel_edges_m[1:]) - offset_m
    fwhm_arr, lor_arr = _eval_ilsf_arrays(grid_m, config)
    conv = variable_pseudo_voigt_ilsf(
        grid_m, gate_v2.spectral_density, fwhm_arr, lor_arr, max_truncated_mass_fraction=1e-3
    )
    return VirtualObservationResult(
        temporal_regime="transient_gated",
        source_spectrum_sha256=sol_hash,
        config=config,
        capability=cap,
        output_capability="synthetic_absolute_counts",
        wavelength_medium=config.wavelength_medium,
        source_wavelength_m=grid_m,
        emergent_spectral_density=np.asarray(gate_v2.spectral_density, dtype=np.float64),
        convolved_spectral_density=conv,
        observation_axis_m=centers,
        observation_unit="counts (ICCD gate-integrated, gain-amplified)",
        expected_observation=expected_intensified,
        sampled_observation=None if sampled is None else sampled.counts,
        native_array=native_pe,
        physical_integration_bounds_m=(grid_lo_m, grid_hi_m),
        temporal_quadrature_panel_count=panel_count,
        temporal_quadrature_relative_error_estimate=rel_error,
        iccd_readout=ICCDReadout(expected_pe, variance, expected_intensified >= full_well, sampled),
    )


__all__ = [
    "ICCDReadout",
    "VirtualObservationResult",
    "observe_steady_spectrum_with_virtual_instrument",
    "observe_transient_solution_with_virtual_instrument",
]
