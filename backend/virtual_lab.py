"""V08-D companion service: decoupled physical synthesis & parametric virtual instrument lab.

Keeps ``backend/scene_lab.py`` focused and backward-compatible while exposing:
- Instrument-free physical synthesis (``Ar I`` vacuum Boltzmann, ``Ar I + Ar II``, and
  ``N2 SPS`` molecular bands) cached by system-issued 12-hex ``physics_cache_id``;
- Decoupled virtual instrument observation reusing cached physical spectra without
  recomputing plasma kinetics (``kinetics_recomputed=False``);
- Path B grating optics derivation (``derive_grating_spectrometer_parameters``);
- Atomic, symlink-safe save & reload of user-defined ``VirtualInstrumentConfig`` JSON files.
"""

from __future__ import annotations

import contextlib
import hashlib
import re
import uuid
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from threading import RLock
from typing import Annotated, Any, Literal

import numpy as np
from numpy.typing import NDArray
from pydantic import BeforeValidator, ConfigDict, Field, model_validator

from arspectwin.atomic_io import replace_with_retry
from arspectwin.common.filesystem import reject_linked_path
from arspectwin.instrument.virtual_twin import (
    DerivedGratingOptics,
    GratingOpticsSpec,
    InstrumentCapabilityLevel,
    VirtualInstrumentConfig,
    builtin_virtual_instrument_presets,
    derive_grating_spectrometer_parameters,
)
from arspectwin.schemas import StrictModel, WavelengthMedium
from arspectwin.simulate.broadband_forward import (
    BroadbandForwardParameters,
    VacuumPlasmaSourceInput,
    calculate_vacuum_plasma_source,
)
from arspectwin.simulate.line_catalog import load_nist_line_source
from arspectwin.simulate.virtual_observation import (
    observe_steady_spectrum_with_virtual_instrument,
)
from arspectwin.spectra.contract_v2 import (
    SpectralGridDeclaration,
    SpectrumV2,
    spectrum_v2,
)
from arspectwin.spectra.coordinates import SpectralDensityUnit
from arspectwin.spectra.molecular_n2_reference import (
    TripletReferenceSpectrum,
    synthesize_n2_sps_triplet_reference,
)
from arspectwin.spectra.molecular_n2_sps import (
    MolecularBandSpectrum,
    load_n2_sps_catalog,
    synthesize_n2_sps_spectrum,
)
from arspectwin.spectra.photon_energy import PhotonEnergyConvention
from backend.m1_simulator import (
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
)
from backend.m2_eedf_rates import M2EEDFCRRequest
from backend.m2_simulator import (
    DEFAULT_M2_ATOMIC_SNAPSHOT,
    DEFAULT_MIXING_MANIFEST,
    DEFAULT_NIST_RAW,
    DEFAULT_PUECH_RAW,
    DEFAULT_STEPWISE_MANIFEST,
    PUECH_MANIFEST,
    M2MaxwellianSourceConditions,
    M2SimulatorService,
)
from backend.runs import PROJECT_ROOT, RUN_ID_PATTERN, RUNS_ROOT, display_path, sanitize_paths

_NM = 1e-9
_SAFE_CONFIG_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_MAX_CACHE_ENTRIES = 16
_N2_CATALOG_REL = Path("configs") / "models" / "n2_sps_v0_minimal_v0.1.0.yaml"
_HARDWARE_PROFILE_REL = (
    Path("configs") / "experiments" / "sr500i_sr430_r928_profile_v0.1.0.yaml"
)
_SOURCE_MANIFESTS = {
    "Ar I": "ar_i_nist_asd_5.12_full_vacuum_20261211.yaml",
    "Ar II": "ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml",
}
VirtualPhysicsMode = Literal["ar_i", "ar_i_ar_ii", "n2_sps", "n2_triplet", "m2_cr", "m2_eedf"]


def _reject_bool_num(value: Any) -> Any:
    if isinstance(value, bool):
        raise ValueError("数值参数不接受布尔值")
    return value


_NO_BOOL_FLOAT = Annotated[float, BeforeValidator(_reject_bool_num)]


@dataclass
class _RawV2:
    wavelength_m: NDArray[np.float64]
    spectral_density_W_m2_sr_m: NDArray[np.float64]
    wavelength_medium: WavelengthMedium
    photon_energy_convention: PhotonEnergyConvention


@dataclass(frozen=True)
class _CachedPhysicsEntry:
    cache_id: str
    request: VirtualPhysicsRequest
    species_mode: VirtualPhysicsMode
    intrinsic: SpectrumV2
    emergent: SpectrumV2
    spectrum_sha256: str
    line_counts: dict[str, int]
    scientific_scope: str
    review_status: Literal["simulation_assumption_only", "unreviewed"] | None = None
    source_sha256_by_role: dict[str, str] | None = None


class VirtualPhysicsRequest(StrictModel):
    """Instrument-free physical plasma spectrum specification."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    species_mode: VirtualPhysicsMode = "ar_i"
    source_min_nm: _NO_BOOL_FLOAT = Field(default=740.0, ge=190.0, lt=1150.0)
    source_max_nm: _NO_BOOL_FLOAT = Field(default=820.0, gt=190.0, le=1150.0)
    source_sampling_fwhm_nm: _NO_BOOL_FLOAT = Field(default=0.05, ge=0.005, le=2.0)
    # Ar parameters
    excitation_temperature_eV: _NO_BOOL_FLOAT = Field(default=1.0, ge=0.1, le=10.0)
    gas_temperature_K: _NO_BOOL_FLOAT = Field(default=600.0, ge=250.0, le=5000.0)
    line_of_sight_m: _NO_BOOL_FLOAT = Field(default=0.10, gt=0.0, le=5.0)
    total_upper_column_density_m2: _NO_BOOL_FLOAT = Field(default=1.0e15, gt=0.0, le=1.0e24)
    ar_ii_ion_fraction: _NO_BOOL_FLOAT = Field(default=0.05, ge=0.0, le=0.95)
    # N2 SPS parameters
    n2_rotational_temperature_K: _NO_BOOL_FLOAT = Field(default=650.0, ge=150.0, le=3000.0)
    n2_upper_v0_column_density_m2: _NO_BOOL_FLOAT = Field(default=2.0e14, gt=0.0, le=1.0e21)
    n2_gaussian_sigma_nm: _NO_BOOL_FLOAT = Field(default=0.012, ge=0.002, le=0.5)
    maxwellian: M2MaxwellianSourceConditions | None = None
    eedf: M2EEDFCRRequest | None = None
    m2_gaussian_sigma_pm: _NO_BOOL_FLOAT = Field(default=20.0, gt=0.0, le=1e5)
    m2_lorentz_hwhm_pm: _NO_BOOL_FLOAT = Field(default=0.0, ge=0.0, le=1e5)

    @model_validator(mode="after")
    def _validate_bounds(self) -> VirtualPhysicsRequest:
        if self.source_max_nm <= self.source_min_nm:
            raise ValueError("source_max_nm must exceed source_min_nm")
        if (self.species_mode == "m2_cr") != (self.maxwellian is not None):
            raise ValueError("maxwellian conditions must be supplied only for m2_cr")
        if (self.species_mode == "m2_eedf") != (self.eedf is not None):
            raise ValueError("eedf conditions must be supplied only for m2_eedf")
        return self


class VirtualSpectrumCurves(StrictModel):
    wavelength_nm: list[float]
    intrinsic_W_m2_sr_nm: list[float]
    emergent_W_m2_sr_nm: list[float]
    convolved_W_m2_sr_nm: list[float] | None = None
    full_point_count: int


class VirtualSynthesizeResponse(StrictModel):
    physics_cache_id: str
    species_mode: VirtualPhysicsMode
    wavelength_medium: Literal["vacuum"] = "vacuum"
    spectrum_sha256: str
    line_counts: dict[str, int]
    scientific_scope: str
    review_status: Literal["simulation_assumption_only", "unreviewed"] | None = None
    source_sha256_by_role: dict[str, str] = Field(default_factory=dict)
    evidence_level: Literal["E2", "E3"] = "E2"
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False
    spectrum: VirtualSpectrumCurves


class VirtualObserveRequest(StrictModel):
    """Observe either a cached physical spectrum or freshly synthesized plasma state."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    physics_cache_id: str | None = None
    physics: VirtualPhysicsRequest | None = None
    require_cached: bool = Field(default=False, strict=True)
    instrument_enabled: bool = True
    instrument: VirtualInstrumentConfig | None = None
    random_seed: int | None = Field(strict=True, default=None, ge=0, le=2**31 - 1)

    @model_validator(mode="after")
    def _require_source(self) -> VirtualObserveRequest:
        if self.physics_cache_id is None and self.physics is None:
            raise ValueError("either physics_cache_id or physics specification must be provided")
        if self.require_cached and self.physics_cache_id is None:
            raise ValueError("require_cached requires physics_cache_id")
        return self


class VirtualObserveResponse(StrictModel):
    physics_cache_id: str
    kinetics_recomputed: bool
    species_mode: VirtualPhysicsMode
    spectrum_sha256: str
    instrument_enabled: bool
    config_id: str
    config_sha256: str
    mode: str
    kind: str
    capability_level: InstrumentCapabilityLevel
    calibrated_absolute_counts: Literal[False] = False
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False
    degradation_reasons: tuple[str, ...]
    assumption_parameters: tuple[str, ...]
    provenance_summary: dict[str, str]
    scientific_scope: str
    review_status: Literal["simulation_assumption_only", "unreviewed"] | None = None
    source_sha256_by_role: dict[str, str] = Field(default_factory=dict)
    applicability_notes: tuple[str, ...] = ()
    parameter_roles: dict[str, Literal["operator", "identity_only", "inactive"]] = Field(
        default_factory=dict
    )
    line_counts: dict[str, int]
    spectrum: VirtualSpectrumCurves
    observation_axis_nm: list[float]
    observation_unit: str
    expected_observation: list[float]
    sampled_observation: list[float] | None


class SavedInstrumentConfigSummary(StrictModel):
    config_id: str
    label: str
    mode: str
    kind: str
    config_sha256: str
    relative_path: str


class VirtualLabPresetsResponse(StrictModel):
    ar_i_available: bool
    ar_ii_available: bool
    m2_available: bool
    m2_eedf_available: bool
    n2_sps_available: bool
    hardware_profile_available: bool
    builtin_presets: tuple[VirtualInstrumentConfig, ...]
    saved_configs: tuple[SavedInstrumentConfigSummary, ...]


class SaveInstrumentConfigRequest(StrictModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    config_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
    config: VirtualInstrumentConfig


class SaveInstrumentConfigResponse(StrictModel):
    config_id: str
    config_sha256: str
    relative_path: str
    config: VirtualInstrumentConfig


def _preview_indices(size: int, *arrays: NDArray[np.float64]) -> NDArray[np.intp]:
    if size <= 2048:
        return np.arange(size, dtype=np.intp)
    edges = np.linspace(0, size - 1, 512, dtype=np.intp)
    picked: list[int] = [0, size - 1]
    for lo, hi in zip(edges[:-1], edges[1:], strict=True):
        if hi > lo:
            for arr in arrays:
                seg = arr[lo:hi]
                picked.append(int(lo + np.argmax(seg)))
                picked.append(int(lo + np.argmin(seg)))
    return np.unique(np.asarray(picked, dtype=np.intp))


def _sha256_spectrum(spec: SpectrumV2) -> str:
    h = hashlib.sha256()
    h.update(spec.grid.wavelength_medium.value.encode("utf-8"))
    h.update(np.ascontiguousarray(spec.wavelength_m, dtype="<f8").tobytes())
    h.update(np.ascontiguousarray(spec.spectral_density, dtype="<f8").tobytes())
    return "sha256:" + h.hexdigest()


def _n2_applicability(
    model: VirtualPhysicsMode,
    config: VirtualInstrumentConfig,
    capability: InstrumentCapabilityLevel,
) -> tuple[str, ...]:
    if model != "n2_sps":
        return ()
    omitted = "Hund case (b) 省略三重态精细结构。"
    if capability == "ideal_physical_only":
        return (omitted + "可用三重态参考谱对照理想源谱。",)
    if config.kind == "scanning_monochromator":
        return (omitted + "矩形通带宽度不可直接套用 Gaussian 0.25 nm 的数值验证边界。",)
    start = config.ilsf_fwhm_nm.value
    assert start is not None
    end = config.ilsf_fwhm_end_nm.value if config.ilsf_fwhm_end_nm is not None else start
    assert end is not None
    if min(start, end) < 0.25:
        return (omitted + "最小仪器 FWHM 小于 0.25 nm，建议用三重态参考谱核对混线及转动温度。",)
    if config.ilsf_lorentz_fraction.value != 0.0 or start != end:
        return (omitted + "0.25 nm 的既有证据限于固定 Gaussian 线型。",)
    return (omitted + "当前固定 Gaussian FWHM 落在已对照的分辨率范围，适用性仍取决于工况。",)


class VirtualLabService:
    """Thread-safe companion service for V08-D unified virtual instrument lab."""

    def __init__(
        self, source_root: Path, runs_root: Path, *, m2_service: M2SimulatorService | None = None,
    ) -> None:
        self.source_root = source_root
        self.runs_root = runs_root
        self.configs_root = runs_root / "virtual_instruments"
        self._lock = RLock()
        self._cache: OrderedDict[str, _CachedPhysicsEntry] = OrderedDict()
        self._m2 = m2_service or M2SimulatorService(
            project_root=source_root,
            atomic_snapshot=source_root / DEFAULT_M2_ATOMIC_SNAPSHOT.relative_to(PROJECT_ROOT),
            nist_raw=source_root / DEFAULT_NIST_RAW.relative_to(PROJECT_ROOT),
            puech_raw=source_root / DEFAULT_PUECH_RAW.relative_to(PROJECT_ROOT),
            stepwise_manifest=source_root / DEFAULT_STEPWISE_MANIFEST.relative_to(PROJECT_ROOT),
            mixing_manifest=source_root / DEFAULT_MIXING_MANIFEST.relative_to(PROJECT_ROOT),
            puech_manifest=source_root / PUECH_MANIFEST.relative_to(PROJECT_ROOT),
        )

    def _manifest_path(self, species: str) -> Path:
        return self.source_root / "data" / "manifests" / _SOURCE_MANIFESTS[species]

    def _species_available(self, species: str) -> bool:
        try:
            src = load_nist_line_source(self._manifest_path(species), self.source_root, species)
            return src.snapshot is not None
        except (FileNotFoundError, ValueError, OSError):
            return False

    def _config_file(self, config_id: str, *, create_dir: bool = False) -> Path:
        if not _SAFE_CONFIG_ID_RE.fullmatch(config_id):
            raise SimulatorInvalidRequestError("配置 ID 仅允许字母、数字、点、下划线和连字符")
        try:
            reject_linked_path(self.runs_root)
            reject_linked_path(self.configs_root)
        except ValueError as err:
            raise SimulatorInvalidRequestError("配置根目录不可使用符号链接") from err
        if create_dir:
            try:
                self.configs_root.mkdir(parents=True, exist_ok=True)
            except OSError as err:
                raise SimulatorUnavailableError(
                    f"无法创建仪器配置目录：{sanitize_paths(str(err))}"
                ) from err
        target = self.configs_root / f"{config_id}.json"
        try:
            reject_linked_path(target)
        except ValueError as err:
            raise SimulatorInvalidRequestError("配置路径不可使用符号链接") from err
        if not target.resolve().is_relative_to(self.configs_root.resolve()):
            raise SimulatorInvalidRequestError("配置路径超出受管根目录")
        return target

    def presets(self) -> VirtualLabPresetsResponse:
        hw_candidate = self.source_root / _HARDWARE_PROFILE_REL
        hw_path = hw_candidate if hw_candidate.is_file() else None
        builtins = builtin_virtual_instrument_presets(hardware_profile_yaml=hw_path)
        saved: list[SavedInstrumentConfigSummary] = []
        if self.configs_root.is_dir():
            try:
                reject_linked_path(self.configs_root)
                for path in sorted(self.configs_root.glob("*.json")):
                    try:
                        reject_linked_path(path)
                        cfg = VirtualInstrumentConfig.model_validate_json(
                            path.read_text(encoding="utf-8")
                        )
                        saved.append(
                            SavedInstrumentConfigSummary(
                                config_id=path.stem,
                                label=cfg.label,
                                mode=cfg.mode,
                                kind=cfg.kind,
                                config_sha256=cfg.config_sha256,
                                relative_path=display_path(path),
                            )
                        )
                    except (ValueError, OSError):
                        continue
            except ValueError:
                pass
        m2_available, m2_eedf_available = self._m2.source_availability()
        return VirtualLabPresetsResponse(
            ar_i_available=self._species_available("Ar I"),
            ar_ii_available=self._species_available("Ar II"),
            m2_available=m2_available,
            m2_eedf_available=m2_eedf_available,
            n2_sps_available=(self.source_root / _N2_CATALOG_REL).is_file(),
            hardware_profile_available=hw_path is not None,
            builtin_presets=builtins,
            saved_configs=tuple(saved),
        )

    def _synthesize_entry(self, req: VirtualPhysicsRequest) -> _CachedPhysicsEntry:
        if req.species_mode in ("m2_cr", "m2_eedf"):
            conditions = req.maxwellian if req.species_mode == "m2_cr" else req.eedf
            assert conditions is not None
            scene = self._m2.synthesize_cr_source(
                conditions,
                source_bounds_m=(req.source_min_nm * _NM, req.source_max_nm * _NM),
                sampling_fwhm_m=req.source_sampling_fwhm_nm * _NM,
                line_of_sight_m=req.line_of_sight_m,
                gaussian_sigma_pm=req.m2_gaussian_sigma_pm,
                lorentz_hwhm_pm=req.m2_lorentz_hwhm_pm,
            )
            return _CachedPhysicsEntry(
                cache_id=scene.synthesis_spec.run_id, request=req, species_mode=req.species_mode,
                intrinsic=scene.intrinsic, emergent=scene.emergent,
                spectrum_sha256=_sha256_spectrum(scene.emergent),
                line_counts={"Ar I CR": len(scene.native.intrinsic.transition_ids)},
                scientific_scope=(
                    "Ar I 15 态光学薄 CR，非 Maxwellian EEDF 逆向速率未审核。"
                    if req.species_mode == "m2_eedf" else
                    "Ar I 15 态 Maxwellian 碰撞辐射平衡与光学薄线谱。"
                ),
                review_status=scene.capabilities.review_status,
                source_sha256_by_role={x.role: x.sha256 for x in scene.synthesis_spec.sources},
            )
        if req.species_mode in ("n2_sps", "n2_triplet"):
            n2_path = self.source_root / _N2_CATALOG_REL
            if not n2_path.is_file():
                raise SimulatorUnavailableError(
                    "缺少 N2 SPS 常数配置 configs/models/n2_sps_v0_minimal_v0.1.0.yaml"
                )
            catalog, catalog_sha = load_n2_sps_catalog(n2_path)
            step_nm = min(req.source_sampling_fwhm_nm / 6.0, 0.005)
            if req.species_mode == "n2_triplet":
                step_nm = min(step_nm, req.n2_gaussian_sigma_nm / 3.0)
            n_pts = max(int(np.ceil((req.source_max_nm - req.source_min_nm) / step_nm)) + 1, 200)
            if n_pts > 80_000:
                raise SimulatorInvalidRequestError("N2 源谱采样点数超过工作台预算（> 80000）")
            grid_m = np.linspace(req.source_min_nm * _NM, req.source_max_nm * _NM, n_pts)
            res: MolecularBandSpectrum | TripletReferenceSpectrum
            if req.species_mode == "n2_triplet":
                try:
                    res = synthesize_n2_sps_triplet_reference(
                        catalog,
                        rotational_temperature_K=req.n2_rotational_temperature_K,
                        upper_v0_column_density_m2=req.n2_upper_v0_column_density_m2,
                        wavelength_m=grid_m,
                        wavelength_medium=WavelengthMedium.VACUUM,
                        gaussian_sigma_m=req.n2_gaussian_sigma_nm * _NM,
                        max_j_upper=100,
                    )
                except ValueError as error:
                    raise SimulatorInvalidRequestError(f"N₂ 三重态源谱：{error}") from error
                scope = "N₂ SPS v'=0 中间耦合三重态参考谱，包含精细结构，证据 E2。"
                line_label = "N2 SPS triplet (v'=0)"
            else:
                res = synthesize_n2_sps_spectrum(
                    catalog,
                    rotational_temperature_K=req.n2_rotational_temperature_K,
                    upper_v0_column_density_m2=req.n2_upper_v0_column_density_m2,
                    wavelength_m=grid_m,
                    wavelength_medium=WavelengthMedium.VACUUM,
                    gaussian_sigma_m=req.n2_gaussian_sigma_nm * _NM,
                    catalog_sha256=catalog_sha,
                )
                scope = "N₂ SPS v'=0 Hund case (b) 光学薄合成谱，使用自旋求和线强。"
                line_label = "N2 SPS (v'=0)"
            spec_sha = _sha256_spectrum(res.spectrum_v2)
            cache_id = uuid.uuid4().hex[:12]
            return _CachedPhysicsEntry(
                cache_id=cache_id,
                request=req,
                species_mode=req.species_mode,
                intrinsic=res.spectrum_v2,
                emergent=res.spectrum_v2,
                spectrum_sha256=spec_sha,
                line_counts={line_label: len(res.lines)},
                scientific_scope=scope,
            )

        # Ar I or Ar I + Ar II vacuum Boltzmann source
        try:
            neutral = load_nist_line_source(self._manifest_path("Ar I"), self.source_root, "Ar I")
            ion = (
                load_nist_line_source(self._manifest_path("Ar II"), self.source_root, "Ar II")
                if req.species_mode == "ar_i_ar_ii"
                else None
            )
        except (FileNotFoundError, ValueError, OSError) as err:
            raise SimulatorUnavailableError(
                f"Ar 原子线表不可用：{sanitize_paths(str(err))}"
            ) from err
        if neutral.snapshot is None or (ion is not None and ion.snapshot is None):
            raise SimulatorUnavailableError("Ar 原子线表缺少可计算跃迁")

        params = BroadbandForwardParameters(
            wavelength_min_nm=req.source_min_nm,
            wavelength_max_nm=req.source_max_nm,
            excitation_temperature_eV=req.excitation_temperature_eV,
            gas_temperature_K=req.gas_temperature_K,
            line_of_sight_m=req.line_of_sight_m,
            total_upper_column_density_m2=req.total_upper_column_density_m2,
            include_ar_ii=req.species_mode == "ar_i_ar_ii",
            ar_ii_ion_fraction=req.ar_ii_ion_fraction,
            photon_energy_convention="level_energy_difference",
            include_detector_noise=False,
        )
        src_in = VacuumPlasmaSourceInput(
            parameters=params,
            neutral_snapshot=neutral.snapshot,
            ion_snapshot=ion.snapshot if ion is not None else None,
            source_bounds_m=(req.source_min_nm * _NM, req.source_max_nm * _NM),
            sampling_fwhm_m=req.source_sampling_fwhm_nm * _NM,
        )
        try:
            src_res = calculate_vacuum_plasma_source(src_in)
        except ValueError as err:
            raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err

        grid_decl = SpectralGridDeclaration(
            wavelength_medium=WavelengthMedium.VACUUM,
            photon_energy_convention=PhotonEnergyConvention.LEVEL_ENERGY_DIFFERENCE,
            spectral_density_unit=SpectralDensityUnit.PER_METRE,
        )
        intr = spectrum_v2(
            _RawV2(
                wavelength_m=src_res.source_wavelength_m,
                spectral_density_W_m2_sr_m=src_res.radiance.thin_density_W_m2_sr_m,
                wavelength_medium=WavelengthMedium.VACUUM,
                photon_energy_convention=PhotonEnergyConvention.LEVEL_ENERGY_DIFFERENCE,
            ),
            grid=grid_decl,
        )
        emer = spectrum_v2(
            _RawV2(
                wavelength_m=src_res.source_wavelength_m,
                spectral_density_W_m2_sr_m=src_res.radiance.emergent_density_W_m2_sr_m,
                wavelength_medium=WavelengthMedium.VACUUM,
                photon_energy_convention=PhotonEnergyConvention.LEVEL_ENERGY_DIFFERENCE,
            ),
            grid=grid_decl,
        )
        spec_sha = _sha256_spectrum(emer)
        counts = {"Ar I": src_res.lines.neutral_count}
        if req.species_mode == "ar_i_ar_ii":
            counts["Ar II"] = src_res.lines.ion_count
        return _CachedPhysicsEntry(
            cache_id=uuid.uuid4().hex[:12],
            request=req,
            species_mode=req.species_mode,
            intrinsic=intr,
            emergent=emer,
            spectrum_sha256=spec_sha,
            line_counts=counts,
            scientific_scope=(
                "全真空 Ar I/Ar II 玻尔兹曼光学薄/均匀平板合成物理源谱（E2，"
                "仪器无关，simulation_assumption_only=True）。"
            ),
        )

    def _put_cache(self, entry: _CachedPhysicsEntry) -> None:
        with self._lock:
            self._cache[entry.cache_id] = entry
            self._cache.move_to_end(entry.cache_id)
            while len(self._cache) > _MAX_CACHE_ENTRIES:
                self._cache.popitem(last=False)

    def _get_cache(self, cache_id: str) -> _CachedPhysicsEntry | None:
        if not RUN_ID_PATTERN.fullmatch(cache_id):
            raise SimulatorInvalidRequestError("physics_cache_id 必须为 12 位十六进制")
        with self._lock:
            entry = self._cache.get(cache_id)
            if entry is not None:
                self._cache.move_to_end(cache_id)
            return entry

    def synthesize(self, req: VirtualPhysicsRequest) -> VirtualSynthesizeResponse:
        entry = self._synthesize_entry(req)
        self._put_cache(entry)
        wl = entry.emergent.wavelength_m
        intr = entry.intrinsic.spectral_density
        emer = entry.emergent.spectral_density
        idx = _preview_indices(int(wl.size), intr, emer)
        return VirtualSynthesizeResponse(
            physics_cache_id=entry.cache_id,
            species_mode=entry.species_mode,
            spectrum_sha256=entry.spectrum_sha256,
            line_counts=entry.line_counts,
            scientific_scope=entry.scientific_scope,
            review_status=entry.review_status,
            source_sha256_by_role=entry.source_sha256_by_role or {},
            spectrum=VirtualSpectrumCurves(
                wavelength_nm=(wl[idx] / _NM).tolist(),
                intrinsic_W_m2_sr_nm=(intr[idx] * _NM).tolist(),
                emergent_W_m2_sr_nm=(emer[idx] * _NM).tolist(),
                convolved_W_m2_sr_nm=None,
                full_point_count=int(wl.size),
            ),
        )

    def observe(self, req: VirtualObserveRequest) -> VirtualObserveResponse:
        entry: _CachedPhysicsEntry | None = None
        kinetics_recomputed = False
        if req.physics_cache_id is not None:
            entry = self._get_cache(req.physics_cache_id)
            if entry is not None and req.physics is not None and entry.request != req.physics:
                raise SimulatorInvalidRequestError("物理输入与缓存不一致，请重新合成物理源谱")
            if entry is None and (req.require_cached or req.physics is None):
                raise SimulatorNotFoundError(
                    "未找到对应的物理源谱缓存，请重新点击合成物理源谱或附带 physics 参数"
                )
        if entry is None:
            assert req.physics is not None
            entry = self._synthesize_entry(req.physics)
            self._put_cache(entry)
            kinetics_recomputed = True

        wl_src = entry.emergent.wavelength_m
        src_lo_nm = float(wl_src[0]) / _NM
        src_hi_nm = float(wl_src[-1]) / _NM

        if not req.instrument_enabled or req.instrument is None:
            cfg = VirtualInstrumentConfig(
                config_id="ideal-physical-off",
                label="无仪器（纯物理本征/出射谱）",
                mode="ideal",
                kind="ideal_spectrum",
                wavelength_medium=WavelengthMedium.VACUUM,
                band_min_nm=src_lo_nm,
                band_max_nm=src_hi_nm,
                n_channels=min(int(wl_src.size), 2048),
            )
            enabled = False
        else:
            cfg = req.instrument
            enabled = cfg.kind != "ideal_spectrum"

        try:
            obs = observe_steady_spectrum_with_virtual_instrument(
                entry.emergent, cfg, random_seed=req.random_seed
            )
        except ValueError as err:
            raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err

        intr = entry.intrinsic.spectral_density
        emer = entry.emergent.spectral_density
        conv = obs.convolved_spectral_density
        arrs = (intr, emer, conv) if conv is not None else (intr, emer)
        idx = _preview_indices(int(wl_src.size), *arrs)

        # Downsample ideal observation axis if larger than 2048 points
        obs_ax = obs.observation_axis_m
        obs_exp = obs.expected_observation
        obs_smp = obs.sampled_observation
        if obs_ax.size > 2048:
            o_idx = _preview_indices(int(obs_ax.size), obs_exp)
            obs_ax = obs_ax[o_idx]
            obs_exp = obs_exp[o_idx]
            if obs_smp is not None:
                obs_smp = obs_smp[o_idx]

        return VirtualObserveResponse(
            physics_cache_id=entry.cache_id,
            kinetics_recomputed=kinetics_recomputed,
            species_mode=entry.species_mode,
            spectrum_sha256=entry.spectrum_sha256,
            instrument_enabled=enabled,
            config_id=cfg.config_id,
            config_sha256=cfg.config_sha256,
            mode=cfg.mode,
            kind=cfg.kind,
            capability_level=obs.output_capability,
            calibrated_absolute_counts=obs.calibrated_absolute_counts,
            simulation_assumption_only=obs.simulation_assumption_only,
            degradation_reasons=obs.degradation_reasons,
            assumption_parameters=obs.capability.assumption_parameters,
            provenance_summary=obs.capability.provenance_summary,
            parameter_roles=obs.capability.parameter_roles,
            scientific_scope=entry.scientific_scope,
            review_status=entry.review_status,
            source_sha256_by_role=entry.source_sha256_by_role or {},
            applicability_notes=_n2_applicability(entry.species_mode, cfg, obs.output_capability),
            line_counts=entry.line_counts,
            spectrum=VirtualSpectrumCurves(
                wavelength_nm=(wl_src[idx] / _NM).tolist(),
                intrinsic_W_m2_sr_nm=(intr[idx] * _NM).tolist(),
                emergent_W_m2_sr_nm=(emer[idx] * _NM).tolist(),
                convolved_W_m2_sr_nm=(None if conv is None else (conv[idx] * _NM).tolist()),
                full_point_count=int(wl_src.size),
            ),
            observation_axis_nm=(obs_ax / _NM).tolist(),
            observation_unit=obs.observation_unit,
            expected_observation=obs_exp.tolist(),
            sampled_observation=(None if obs_smp is None else obs_smp.tolist()),
        )

    def derive_optics(self, optics: GratingOpticsSpec) -> DerivedGratingOptics:
        try:
            return derive_grating_spectrometer_parameters(optics)
        except ValueError as err:
            raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err

    def save_config(self, req: SaveInstrumentConfigRequest) -> SaveInstrumentConfigResponse:
        with self._lock:
            target = self._config_file(req.config_id, create_dir=True)
            tmp = target.with_name(f".{target.name}.{uuid.uuid4().hex[:8]}.tmp")
            try:
                reject_linked_path(tmp)
                tmp.write_text(req.config.model_dump_json(indent=2), encoding="utf-8")
                replace_with_retry(tmp, target)
            except ValueError as err:
                raise SimulatorInvalidRequestError(sanitize_paths(str(err))) from err
            except OSError as err:
                raise SimulatorUnavailableError(
                    f"保存仪器配置失败：{sanitize_paths(str(err))}"
                ) from err
            finally:
                if tmp.exists():
                    with contextlib.suppress(OSError):
                        tmp.unlink()
        return SaveInstrumentConfigResponse(
            config_id=req.config_id,
            config_sha256=req.config.config_sha256,
            relative_path=display_path(target),
            config=req.config,
        )

    def load_config(self, config_id: str) -> SaveInstrumentConfigResponse:
        target = self._config_file(config_id, create_dir=False)
        if not target.is_file():
            raise SimulatorNotFoundError(f"未找到仪器配置 {config_id}")
        try:
            cfg = VirtualInstrumentConfig.model_validate_json(target.read_text(encoding="utf-8"))
        except (ValueError, OSError) as err:
            raise SimulatorInvalidRequestError(
                f"仪器配置文件无效：{sanitize_paths(str(err))}"
            ) from err
        return SaveInstrumentConfigResponse(
            config_id=config_id,
            config_sha256=cfg.config_sha256,
            relative_path=display_path(target),
            config=cfg,
        )


virtual_lab_service = VirtualLabService(PROJECT_ROOT, RUNS_ROOT)
