"""Run and export a vacuum plasma scene through a synthetic instrument."""

from __future__ import annotations

import json
import subprocess
import uuid
from datetime import UTC, datetime
from pathlib import Path
from platform import python_version
from typing import Annotated, Literal

import numpy as np
from numpy.typing import NDArray
from pydantic import ConfigDict, Field, StringConstraints, model_validator

from arspectwin.atomic.io import file_sha256
from arspectwin.common.filesystem import reject_linked_path
from arspectwin.instrument.acquisition import ScanAcquisitionBlockedError, ScanAxis, TimeBinSpec
from arspectwin.instrument.config import GeneralSpectrometerConfig
from arspectwin.instrument.sr430 import SR430Configuration, SR430SyntheticCalibration
from arspectwin.run import RunSpec, _digest, _inventory, _write_json
from arspectwin.schemas import StrictModel, WavelengthMedium
from arspectwin.simulate.authoritative_entries import execute_scene
from arspectwin.simulate.broadband_forward import (
    BroadbandForwardParameters,
    BroadbandSourceResult,
    VacuumPlasmaSourceInput,
)
from arspectwin.simulate.line_catalog import NistLineSource, load_nist_line_source
from arspectwin.simulate.scene import (
    ObservedSceneResult,
    SceneSpec,
    vacuum_plasma_sources,
)
from arspectwin.simulate.scene_observation import (
    ArraySceneAcquisition,
    ArraySceneObservation,
    SceneAcquisition,
    SR430SceneAcquisition,
)
from backend.m1_simulator import (
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
)
from backend.runs import PROJECT_ROOT, RUN_ID_PATTERN, RUNS_ROOT, display_path, sanitize_paths

_NM = 1e-9
_VACUUM = WavelengthMedium.VACUUM
_SOURCE_MANIFESTS = {
    "Ar I": "ar_i_nist_asd_5.12_full_vacuum_20261211.yaml",
    "Ar II": "ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml",
}
_DOWNLOADS = ("result.json", "manifest.json", "receipt.json")
InstrumentLabel = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)
]


class LabPlasma(BroadbandForwardParameters):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    photon_energy_convention: Literal["level_energy_difference"] = "level_energy_difference"
    include_detector_noise: Literal[False] = False
    wavelength_min_nm: float = Field(default=200.0, ge=190.0, lt=1150.0)
    wavelength_max_nm: float = Field(default=1100.0, gt=190.0, le=1150.0)


class LabBand(StrictModel):
    min_nm: float = Field(ge=190, lt=1150)
    max_nm: float = Field(gt=190, le=1150)

    @model_validator(mode="after")
    def _ordered(self) -> LabBand:
        if self.max_nm <= self.min_nm:
            raise ValueError("波长上限必须大于下限")
        return self


class LabInstrument(LabBand):
    random_seed: int | None = Field(default=None, ge=0, le=2**31 - 1)


class LabArray(LabInstrument):
    kind: Literal["array"]
    instrument_label: InstrumentLabel = "scene-lab-vacuum-synthetic-array/1"
    fwhm_nm: float = Field(default=0.1, ge=0.01, le=5.0)
    fwhm_end_nm: float | None = Field(default=None, ge=0.01, le=5.0)
    ilsf_lorentz_fraction: float = Field(default=0.0, ge=0.0, le=1.0)
    pixels: int = Field(default=256, ge=8, le=2048)
    exposure_s: float = Field(default=0.03, gt=0, le=30)
    response_start: float = Field(default=1.0, gt=0.0, le=100.0)
    response_end: float = Field(default=1.0, gt=0.0, le=100.0)
    conversion_counts_m2_sr_per_joule: float = Field(default=1e4, gt=0.0, le=1e12)
    dark_rate_counts_s: float = Field(default=8.0, ge=0.0, le=1e7)
    read_noise_std_counts: float = Field(default=2.0, ge=0.0, le=1e5)
    full_well_counts: float = Field(default=1e5, gt=0.0, le=1e9)
    adc_bits: int = Field(default=16, ge=8, le=24)
    nonlinearity_curvature: float = Field(default=0.0, ge=-0.5, le=0.5)


class LabScan(LabInstrument):
    kind: Literal["sr430"]
    instrument_label: InstrumentLabel = "scene-lab-synthetic-sr430/1"
    grating: Literal[1, 2] = Field(default=2, description="Synthetic configuration identity.")
    entrance_slit_um: float = Field(
        default=50.0, gt=0.0, le=5000.0, description="Identity only. Set the passband separately."
    )
    exit_slit_um: float = Field(
        default=100.0, gt=0.0, le=5000.0, description="Identity only. Set the passband separately."
    )
    passband_nm: float = Field(default=0.15, ge=0.02, le=5.0)
    setpoints: int = Field(default=81, ge=2, le=512)
    bin_width_s: float = Field(default=0.005, gt=0, le=1.0)
    bin_count: int = Field(default=20, ge=1, le=1024)
    time_zero_s: float = Field(default=0.0, ge=-10.0, le=10.0)
    windows: int = Field(default=3, ge=1, le=1000)
    quantum_efficiency_start: float = Field(default=0.5, gt=0.0, le=1.0)
    quantum_efficiency_end: float = Field(default=0.5, gt=0.0, le=1.0)
    collection_etendue_m2_sr: float = Field(default=1e-15, gt=0.0, le=1e-4)
    monochromator_transmission: float = Field(default=0.25, gt=0.0, le=1.0)
    wavelength_offset_pm: float = Field(default=0.0, ge=-5000.0, le=5000.0)
    dark_rate_counts_s: float = Field(default=8.0, ge=0.0, le=1e7)
    maximum_linear_rate_counts_s: float = Field(default=1e6, gt=0.0, le=1e10)
    synthetic_test_only: Literal[True] = True


class InstrumentPreset(StrictModel):
    preset_id: str
    label: str
    kind: Literal["array", "sr430"]
    summary: str
    sampling_fwhm_nm: float
    parameters: dict[str, float | int | str | bool]


class SceneLabRequest(StrictModel):
    wavelength_medium: Literal["vacuum"]
    plasma: LabPlasma
    source_domain: LabBand
    source_sampling_fwhm_nm: float = Field(default=0.06, ge=0.005, le=5.0)
    instrument: Annotated[LabArray | LabScan, Field(discriminator="kind")]

    @model_validator(mode="after")
    def _covered(self) -> SceneLabRequest:
        if isinstance(self.instrument, LabScan):
            half_band = self.instrument.passband_nm / 2
            offset_nm = self.instrument.wavelength_offset_pm * 1e-3
            lo_need = self.instrument.min_nm + offset_nm - half_band
            hi_need = self.instrument.max_nm + offset_nm + half_band
            roundoff_nm = 32 * float(np.finfo(np.float64).eps) * self.source_domain.max_nm
        else:
            lo_need = self.instrument.min_nm
            hi_need = self.instrument.max_nm
            roundoff_nm = 0.0
        if lo_need < self.source_domain.min_nm - roundoff_nm or (
            hi_need > self.source_domain.max_nm + roundoff_nm
        ):
            raise ValueError("源谱积分域必须覆盖全部像素或完整扫描通带（含波长偏置）")
        return self


class SceneLabStatus(StrictModel):
    available: bool
    ar_ii_available: bool
    reason: str | None
    ar_ii_reason: str | None
    manifests: dict[str, str]
    supported_band_nm: tuple[float, float] = (190.0, 1150.0)
    instrument_presets: tuple[InstrumentPreset, ...] = ()


class LabSpectrum(StrictModel):
    wavelength_nm: list[float]
    intrinsic_W_m2_sr_nm: list[float]
    emergent_W_m2_sr_nm: list[float]
    full_point_count: int


class LabArrayObservation(StrictModel):
    kind: Literal["array"] = "array"
    pixel_centers_nm: list[float]
    pixel_edges_nm: list[float]
    exposure_s: float
    expected_linear_counts: list[float]
    recorded_counts: list[float]
    stochastic_sample: bool
    conditional_linear_variance_counts2: list[float]
    saturated_mask: list[bool]
    bad_pixel_mask: list[bool]
    cosmic_ray_mask: list[bool]


class LabScanObservation(StrictModel):
    kind: Literal["sr430"] = "sr430"
    setpoints_nm: list[float]
    time_bin_edges_s: list[float]
    acquired_windows: tuple[int, ...]
    live_time_s: list[float]
    expected_counts_per_bin: list[float]
    expected_raw_counts: list[float]
    sampled_raw_counts: list[int] | None
    conditional_poisson_variance_counts2: list[float]


class SceneLabResult(StrictModel):
    run_id: str
    evidence: Literal["simulation_assumption_only"] = "simulation_assumption_only"
    wavelength_medium: Literal["vacuum"] = "vacuum"
    spectrum_sha256: str
    instrument_sha256: str
    line_counts: dict[str, int]
    source_records: tuple[dict[str, str], ...]
    spectrum: LabSpectrum
    observation: Annotated[LabArrayObservation | LabScanObservation, Field(discriminator="kind")]
    artifacts: dict[str, str]


_INSTRUMENT_PRESETS: tuple[InstrumentPreset, ...] = (
    InstrumentPreset(
        preset_id="array-standard",
        label="通用中等分辨阵列（默认）",
        kind="array",
        summary="0.10 nm 高斯线型、平坦响应、16-bit、1e5 满阱",
        sampling_fwhm_nm=0.06,
        parameters={
            "instrument_label": "scene-lab-vacuum-synthetic-array/1",
            "fwhm_nm": 0.1,
            "fwhm_end_nm": 0.1,
            "ilsf_lorentz_fraction": 0.0,
            "pixels": 256,
            "exposure_s": 0.03,
            "response_start": 1.0,
            "response_end": 1.0,
            "conversion_counts_m2_sr_per_joule": 1e4,
            "dark_rate_counts_s": 8.0,
            "read_noise_std_counts": 2.0,
            "full_well_counts": 1e5,
            "adc_bits": 16,
            "nonlinearity_curvature": 0.0,
        },
    ),
    InstrumentPreset(
        preset_id="array-fiber-broadband",
        label="便携光纤光谱仪（宽线型 / 倾斜响应）",
        kind="array",
        summary="0.80 nm 伪 Voigt 线型、响应 1.0→0.55、14-bit、较高读出噪声",
        sampling_fwhm_nm=0.2,
        parameters={
            "instrument_label": "synthetic-fiber-spectrometer/1",
            "fwhm_nm": 0.8,
            "fwhm_end_nm": 0.8,
            "ilsf_lorentz_fraction": 0.25,
            "pixels": 256,
            "exposure_s": 0.05,
            "response_start": 1.0,
            "response_end": 0.55,
            "conversion_counts_m2_sr_per_joule": 3e3,
            "dark_rate_counts_s": 25.0,
            "read_noise_std_counts": 12.0,
            "full_well_counts": 6.5e4,
            "adc_bits": 14,
            "nonlinearity_curvature": 0.0,
        },
    ),
    InstrumentPreset(
        preset_id="array-highres-ccd",
        label="高分辨科研 CCD（窄线型 / 低噪声）",
        kind="array",
        summary="0.03→0.04 nm 窄线型、512 像素、低暗计数 0.5/s、1.5 读出噪声",
        sampling_fwhm_nm=0.02,
        parameters={
            "instrument_label": "synthetic-highres-ccd/1",
            "fwhm_nm": 0.03,
            "fwhm_end_nm": 0.04,
            "ilsf_lorentz_fraction": 0.05,
            "pixels": 512,
            "exposure_s": 0.02,
            "response_start": 0.95,
            "response_end": 0.85,
            "conversion_counts_m2_sr_per_joule": 2.5e4,
            "dark_rate_counts_s": 0.5,
            "read_noise_std_counts": 1.5,
            "full_well_counts": 1.5e5,
            "adc_bits": 16,
            "nonlinearity_curvature": 0.0,
        },
    ),
    InstrumentPreset(
        preset_id="array-highgain-iccd",
        label="高增益阵列（强信号 / 非线性）",
        kind="array",
        summary="0.15 nm 伪 Voigt 线翼、高增益 8e4、40/s 暗计数、0.04 非线性曲率",
        sampling_fwhm_nm=0.06,
        parameters={
            "instrument_label": "synthetic-highgain-array/1",
            "fwhm_nm": 0.15,
            "fwhm_end_nm": 0.15,
            "ilsf_lorentz_fraction": 0.35,
            "pixels": 256,
            "exposure_s": 0.01,
            "response_start": 1.0,
            "response_end": 0.75,
            "conversion_counts_m2_sr_per_joule": 8e4,
            "dark_rate_counts_s": 40.0,
            "read_noise_std_counts": 6.0,
            "full_well_counts": 8e4,
            "adc_bits": 16,
            "nonlinearity_curvature": 0.04,
        },
    ),
    InstrumentPreset(
        preset_id="sr430-standard",
        label="标准 SR430 扫描（默认）",
        kind="sr430",
        summary="0.15 nm 通带、50/100 μm 狭缝、QE 0.50、透过率 0.25、3 窗",
        sampling_fwhm_nm=0.06,
        parameters={
            "instrument_label": "scene-lab-synthetic-sr430/1",
            "grating": 2,
            "entrance_slit_um": 50.0,
            "exit_slit_um": 100.0,
            "passband_nm": 0.15,
            "setpoints": 81,
            "bin_width_s": 0.005,
            "bin_count": 20,
            "time_zero_s": 0.0,
            "windows": 3,
            "quantum_efficiency_start": 0.5,
            "quantum_efficiency_end": 0.5,
            "collection_etendue_m2_sr": 1e-15,
            "monochromator_transmission": 0.25,
            "wavelength_offset_pm": 0.0,
            "dark_rate_counts_s": 8.0,
            "maximum_linear_rate_counts_s": 1e6,
        },
    ),
    InstrumentPreset(
        preset_id="sr430-highres-narrow",
        label="高分辨窄缝扫描（多窗累积）",
        kind="sr430",
        summary="0.04 nm 通带、20/20 μm 狭缝、121 点、透过率 0.10、20 窗",
        sampling_fwhm_nm=0.02,
        parameters={
            "instrument_label": "synthetic-sr430-narrow-slit/1",
            "grating": 2,
            "entrance_slit_um": 20.0,
            "exit_slit_um": 20.0,
            "passband_nm": 0.04,
            "setpoints": 121,
            "bin_width_s": 0.005,
            "bin_count": 20,
            "time_zero_s": 0.0,
            "windows": 20,
            "quantum_efficiency_start": 0.45,
            "quantum_efficiency_end": 0.45,
            "collection_etendue_m2_sr": 1e-15,
            "monochromator_transmission": 0.1,
            "wavelength_offset_pm": 0.0,
            "dark_rate_counts_s": 2.0,
            "maximum_linear_rate_counts_s": 1e6,
        },
    ),
    InstrumentPreset(
        preset_id="sr430-wide-offset",
        label="宽通带高灵敏度（含波长偏置）",
        kind="sr430",
        summary="0.40 nm 通带、200/200 μm 狭缝、QE 0.45→0.25、偏置 +15 pm",
        sampling_fwhm_nm=0.1,
        parameters={
            "instrument_label": "synthetic-sr430-wide-offset/1",
            "grating": 1,
            "entrance_slit_um": 200.0,
            "exit_slit_um": 200.0,
            "passband_nm": 0.4,
            "setpoints": 61,
            "bin_width_s": 0.005,
            "bin_count": 20,
            "time_zero_s": 0.0,
            "windows": 5,
            "quantum_efficiency_start": 0.45,
            "quantum_efficiency_end": 0.25,
            "collection_etendue_m2_sr": 2e-15,
            "monochromator_transmission": 0.35,
            "wavelength_offset_pm": 15.0,
            "dark_rate_counts_s": 25.0,
            "maximum_linear_rate_counts_s": 1e6,
        },
    ),
)


def _acquisition(request: SceneLabRequest) -> SceneAcquisition:
    settings = request.instrument
    lo, hi = request.source_domain.min_nm, request.source_domain.max_nm
    if isinstance(settings, LabArray):
        fwhm_end = settings.fwhm_nm if settings.fwhm_end_nm is None else settings.fwhm_end_nm
        return ArraySceneAcquisition(
            instrument=GeneralSpectrometerConfig(
                schema_version="1.0.0",
                model_id=settings.instrument_label,
                simulation_assumption_only=True,
                wavelength_medium=_VACUUM,
                wavelength_min_nm=settings.min_nm,
                wavelength_max_nm=settings.max_nm,
                pixel_count=settings.pixels,
                exposure_s=settings.exposure_s,
                ilsf_wavelength_nm=(lo, hi),
                ilsf_fwhm_nm=(settings.fwhm_nm, fwhm_end),
                ilsf_lorentz_fraction=(
                    settings.ilsf_lorentz_fraction,
                    settings.ilsf_lorentz_fraction,
                ),
                response_wavelength_nm=(lo, hi),
                relative_response=(settings.response_start, settings.response_end),
                conversion_counts_m2_sr_per_joule=settings.conversion_counts_m2_sr_per_joule,
                dark_rate_counts_s=settings.dark_rate_counts_s,
                read_noise_std_counts=settings.read_noise_std_counts,
                full_well_counts=settings.full_well_counts,
                adc_bits=settings.adc_bits,
                nonlinearity_curvature=settings.nonlinearity_curvature,
            ),
            random_seed=settings.random_seed,
        )
    config = SR430Configuration(
        instrument_id=settings.instrument_label,
        grating=settings.grating,
        entrance_slit_m=settings.entrance_slit_um * 1e-6,
        exit_slit_m=settings.exit_slit_um * 1e-6,
        counting_settings_id="synthetic-linear",
    )
    return SR430SceneAcquisition(
        setpoints=ScanAxis(
            np.linspace(settings.min_nm * _NM, settings.max_nm * _NM, settings.setpoints),
            _VACUUM,
        ),
        time_bins=TimeBinSpec(
            settings.bin_width_s,
            settings.bin_count,
            time_zero_s=settings.time_zero_s,
        ),
        acquired_windows=(settings.windows,) * settings.setpoints,
        configuration=config,
        calibration=SR430SyntheticCalibration(
            configuration=config,
            response_axis=ScanAxis(np.array([lo, hi]) * _NM, _VACUUM),
            quantum_efficiency=(
                settings.quantum_efficiency_start,
                settings.quantum_efficiency_end,
            ),
            collection_etendue_m2_sr=settings.collection_etendue_m2_sr,
            monochromator_passband_m=settings.passband_nm * _NM,
            monochromator_transmission=settings.monochromator_transmission,
            wavelength_offset_m=settings.wavelength_offset_pm * 1e-12,
            dark_rate_counts_s=settings.dark_rate_counts_s,
            maximum_linear_rate_counts_s=settings.maximum_linear_rate_counts_s,
        ),
        synthetic_test_only=settings.synthetic_test_only,
        random_seed=settings.random_seed,
    )


def _export_observation(
    result: ObservedSceneResult[BroadbandSourceResult],
) -> LabArrayObservation | LabScanObservation:
    observation = result.observation
    if isinstance(observation, ArraySceneObservation):
        array = observation.native
        return LabArrayObservation(
            pixel_centers_nm=(array.pixel_centers_m / _NM).tolist(),
            pixel_edges_nm=(observation.pixel_edges_m / _NM).tolist(),
            exposure_s=observation.acquisition.instrument.exposure_s,
            expected_linear_counts=array.expected_linear_counts.tolist(),
            recorded_counts=array.counts.tolist(),
            saturated_mask=array.saturated_mask.tolist(),
            bad_pixel_mask=array.bad_pixel_mask.tolist(),
            cosmic_ray_mask=array.cosmic_ray_mask.tolist(),
            stochastic_sample=observation.acquisition.random_seed is not None,
            conditional_linear_variance_counts2=observation.conditional_linear_variance_counts2.tolist(),
        )
    scan, acquisition = observation.native, observation.acquisition
    return LabScanObservation(
        setpoints_nm=(acquisition.setpoints.center_wavelengths_m / _NM).tolist(),
        time_bin_edges_s=observation.time_bin_edges_s.tolist(),
        acquired_windows=acquisition.acquired_windows,
        live_time_s=scan.live_time_s.tolist(),
        expected_counts_per_bin=scan.expected_counts_per_bin.tolist(),
        expected_raw_counts=scan.expected_raw_counts.tolist(),
        sampled_raw_counts=(
            None if scan.sampled_raw_counts is None else scan.sampled_raw_counts.tolist()
        ),
        conditional_poisson_variance_counts2=scan.conditional_poisson_variance_counts2.tolist(),
    )


def _export_spectrum(
    result: ObservedSceneResult[BroadbandSourceResult],
    indices: NDArray[np.intp] | slice,
) -> LabSpectrum:
    intrinsic, emergent = result.spectrum.intrinsic, result.spectrum.emergent
    return LabSpectrum(
        wavelength_nm=(intrinsic.wavelength_m[indices] / _NM).tolist(),
        intrinsic_W_m2_sr_nm=(intrinsic.spectral_density[indices] * _NM).tolist(),
        emergent_W_m2_sr_nm=(emergent.spectral_density[indices] * _NM).tolist(),
        full_point_count=int(intrinsic.wavelength_m.size),
    )


def _preview_indices(result: ObservedSceneResult[BroadbandSourceResult]) -> NDArray[np.intp]:
    intrinsic, emergent = result.spectrum.intrinsic, result.spectrum.emergent
    if intrinsic.wavelength_m.size <= 4096:
        return np.arange(intrinsic.wavelength_m.size, dtype=np.intp)
    # Retain real samples, including extrema of both spectra in physical wavelength bins.
    boundaries = np.linspace(intrinsic.wavelength_m[0], intrinsic.wavelength_m[-1], 1024)
    divisions = np.searchsorted(intrinsic.wavelength_m, boundaries)
    picked = [0, intrinsic.wavelength_m.size - 1]
    for lower, upper in zip(divisions[:-1], divisions[1:], strict=True):
        if upper > lower:
            for density in (intrinsic.spectral_density, emergent.spectral_density):
                chunk = density[lower:upper]
                picked.extend([int(lower + chunk.argmin()), int(lower + chunk.argmax())])
    return np.unique(np.asarray(picked, dtype=np.intp))


def _commit() -> str | None:
    try:
        git = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return git.stdout.strip() if git.returncode == 0 else None


def _code_hashes() -> dict[str, str]:
    paths = (
        "backend/scene_lab.py",
        "src/arspectwin/instrument/general.py",
        "src/arspectwin/instrument/sr430.py",
        "src/arspectwin/simulate/broadband_forward.py",
        "src/arspectwin/simulate/scene.py",
        "src/arspectwin/simulate/scene_observation.py",
        "src/arspectwin/spectra/contract_v2.py",
    )
    return {path: file_sha256(PROJECT_ROOT / path) for path in paths}


def _source_tree_digest() -> str:
    """Fingerprint the application source files present at server startup."""
    paths = [PROJECT_ROOT / "pyproject.toml"]
    for package in ("backend", "src/arspectwin"):
        paths.extend((PROJECT_ROOT / package).rglob("*.py"))
    return _digest({
        path.relative_to(PROJECT_ROOT).as_posix(): file_sha256(path) for path in paths
    })


_CODE_IDENTITY = {
    "git_commit": _commit(),
    "code_sha256": _code_hashes(),
    "source_tree_sha256": _source_tree_digest(),
}


class SceneLabService:
    def __init__(self, source_root: Path, runs_root: Path) -> None:
        self.source_root = source_root
        self.runs_root = runs_root

    def _manifest(self, species: str) -> Path:
        return self.source_root / "data" / "manifests" / _SOURCE_MANIFESTS[species]

    def _load(self, species: str) -> NistLineSource:
        try:
            source = load_nist_line_source(self._manifest(species), self.source_root, species)
        except FileNotFoundError as error:
            raise SimulatorUnavailableError(
                f"{species} 数据不可用：缺少清单或原始数据；请检查仓库相对路径 "
                f"data/manifests/{_SOURCE_MANIFESTS[species]} 及清单引用的原始文件。"
            ) from error
        except (ValueError, OSError) as error:
            raise SimulatorUnavailableError(
                f"{species} 数据不可用：源清单或内容校验失败；请检查仓库相对路径 "
                f"data/manifests/{_SOURCE_MANIFESTS[species]} 及清单引用的原始文件。"
            ) from error
        if source.snapshot is None:
            raise SimulatorUnavailableError(f"{species} 缺少可计算跃迁")
        return source

    def status(self) -> SceneLabStatus:
        reasons: dict[str, str | None] = {}
        for species in _SOURCE_MANIFESTS:
            try:
                self._load(species)
            except SimulatorUnavailableError as error:
                reasons[species] = str(error)
            else:
                reasons[species] = None
        return SceneLabStatus(
            available=reasons["Ar I"] is None,
            ar_ii_available=reasons["Ar II"] is None,
            reason=reasons["Ar I"],
            ar_ii_reason=reasons["Ar II"],
            manifests={
                species: display_path(self._manifest(species)) for species in _SOURCE_MANIFESTS
            },
            instrument_presets=_INSTRUMENT_PRESETS,
        )

    def _run_dir(self, run_id: str) -> Path:
        if not RUN_ID_PATTERN.fullmatch(run_id):
            raise SimulatorInvalidRequestError("运行 ID 必须为系统签发的 12 位十六进制")
        path = self.runs_root / run_id
        try:
            reject_linked_path(path)
        except ValueError as error:
            raise SimulatorInvalidRequestError("运行目录不可使用链接") from error
        if not path.resolve().is_relative_to(self.runs_root.resolve()):
            raise SimulatorInvalidRequestError("运行目录超出工作台运行根目录")
        return path

    def run(self, request: SceneLabRequest) -> SceneLabResult:
        neutral = self._load("Ar I")
        ion = self._load("Ar II") if request.plasma.include_ar_ii else None
        assert neutral.snapshot is not None
        try:
            acquisition = _acquisition(request)
        except ValueError as error:
            raise SimulatorInvalidRequestError(sanitize_paths(str(error))) from error
        inputs = VacuumPlasmaSourceInput(
            parameters=request.plasma,
            neutral_snapshot=neutral.snapshot,
            ion_snapshot=ion.snapshot if ion is not None else None,
            source_bounds_m=(
                request.source_domain.min_nm * _NM,
                request.source_domain.max_nm * _NM,
            ),
            sampling_fwhm_m=request.source_sampling_fwhm_nm * _NM,
        )
        run_id = uuid.uuid4().hex[:12]
        destination = self._run_dir(run_id)
        run = RunSpec(
            config=destination / "request.json",
            output=destination / "output",
            reports_root=self.runs_root,
        )
        spec = SceneSpec(
            run_id=run_id,
            sources=vacuum_plasma_sources(inputs),
            wavelength_medium=_VACUUM,
            transfer="optically_thin"
            if request.plasma.self_absorption_mode == "none"
            else "uniform_slab",
            observation=(
                "array_expected_counts"
                if isinstance(acquisition, ArraySceneAcquisition)
                else "sr430_scan_expected_counts"
            ),
            evidence="simulation_assumption_only",
        )
        run.output.mkdir(parents=True)
        _write_json(run.config, request.model_dump(mode="json"))
        started = datetime.now(UTC).isoformat()
        try:
            result = execute_scene(spec, inputs, acquisition=acquisition)
            records = tuple(
                {
                    "species": species,
                    "manifest": display_path(self._manifest(species)),
                    "manifest_sha256": source.manifest_sha256,
                    "raw_sha256": source.raw_sha256,
                    "database_version": source.version,
                }
                for species, source in (("Ar I", neutral), ("Ar II", ion))
                if source is not None
            )
            response = SceneLabResult(
                run_id=run_id,
                spectrum_sha256=result.spectrum.emergent_sha256,
                instrument_sha256=result.observation.configuration_sha256,
                line_counts={
                    "Ar I": result.spectrum.native.lines.neutral_count,
                    "Ar II": result.spectrum.native.lines.ion_count,
                },
                source_records=records,
                spectrum=_export_spectrum(result, slice(None)),
                observation=_export_observation(result),
                artifacts={
                    name: f"/api/scene-lab/runs/{run_id}/artifacts/{name}" for name in _DOWNLOADS
                },
            )
            _write_json(run.output / "result.json", response.model_dump(mode="json"))
            _write_json(
                run.output / "manifest.json",
                {
                    "schema_version": "scene-lab/2",
                    "run_spec_version": run.schema_version,
                    "run_id": run_id,
                    "scene": spec.model_dump(mode="json"),
                    "sources": records,
                    "model_input": json.loads(result.spectrum.model_input_json),
                    "request": request.model_dump(mode="json"),
                    "request_sha256": file_sha256(run.config),
                    "spectrum_sha256": response.spectrum_sha256,
                    "instrument_sha256": response.instrument_sha256,
                    "instrument_configuration": json.loads(result.observation.configuration_json),
                    **_CODE_IDENTITY,
                    "python": python_version(),
                    "numpy": np.__version__,
                    "artifacts": _inventory(run.output),
                    "scientific_validation_performed": False,
                },
            )
            receipt = {
                "run_id": run_id,
                "status": "completed",
                "started_at": started,
                "completed_at": datetime.now(UTC).isoformat(),
                "manifest_sha256": file_sha256(run.output / "manifest.json"),
            }
            receipt_record = {**receipt, "content_sha256": _digest(receipt)}
            _write_json(run.output / "receipt.json", receipt_record)
        except (ValueError, ScanAcquisitionBlockedError, OSError) as error:
            _write_json(
                run.output / "receipt.json",
                {
                    "run_id": run_id,
                    "status": "blocked",
                    "started_at": started,
                    "failed_at": datetime.now(UTC).isoformat(),
                    "reason": sanitize_paths(str(error)),
                },
            )
            raise SimulatorInvalidRequestError(
                f"{sanitize_paths(str(error))}（{run_id}）"
            ) from error
        return response.model_copy(
            update={"spectrum": _export_spectrum(result, _preview_indices(result))}
        )

    def artifact(self, run_id: str, name: str) -> Path:
        if name not in _DOWNLOADS:
            raise SimulatorNotFoundError("此文件不在场景导出清单中")
        run_dir = self._run_dir(run_id)
        output = run_dir / "output"
        path = output / name
        receipt = output / "receipt.json"
        manifest = output / "manifest.json"
        request = run_dir / "request.json"
        try:
            for candidate in (path, receipt, manifest, request):
                reject_linked_path(candidate)
            status = json.loads(receipt.read_bytes())
            if status.get("status") != "completed" or status.get("run_id") != run_id:
                raise SimulatorUnavailableError("场景运行结果不可下载")
            if status.get("manifest_sha256") != file_sha256(manifest):
                raise SimulatorUnavailableError("场景来源清单摘要不符")
            record = json.loads(manifest.read_bytes())
            version = record.get("schema_version")
            if version == "scene-lab/2":
                content_hash = status.pop("content_sha256", None)
                if content_hash != _digest(status):
                    raise SimulatorUnavailableError("场景运行凭据内容摘要不符")
            elif version != "scene-lab/1":
                raise SimulatorUnavailableError("场景来源清单版本不受支持")
            if record.get("request_sha256") != file_sha256(request):
                raise SimulatorUnavailableError("场景请求快照摘要不符")
            if name == "result.json":
                inventory = record["artifacts"]
                actual_hash = file_sha256(path)
                if not any(
                    item.get("path") == name and item.get("sha256") == actual_hash
                    for item in inventory
                ):
                    raise SimulatorUnavailableError("场景结果摘要不符")
        except FileNotFoundError as error:
            raise SimulatorNotFoundError("未找到场景运行或文件") from error
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            raise SimulatorUnavailableError("无法读取场景运行记录") from error
        return path


service = SceneLabService(PROJECT_ROOT, RUNS_ROOT / "scene-lab")
