"""Thin service for the M2 reduced-CR (NIST + LXCat Puech/NGFSRDW) + instrument simulator.

Reuses the verified 15-state, 139-process Maxwellian reduced-CR assembly, steady-state population
solver, 29-line optically thin CR spectrum, and general array-spectrometer digital twin without
rewriting any physical formula or tolerance. Real experimental intake interfaces remain separate.
"""

from __future__ import annotations

import json
import math
import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from threading import RLock
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import BaseModel, Field, model_validator

from arspectwin import __version__
from arspectwin.atomic import LoadedAtomicSnapshot, file_sha256, load_atomic_snapshot
from arspectwin.atomic.io import normalize_sha256, parse_yaml_mapping, read_verified_bytes
from arspectwin.atomic.lxcat import (
    LXCatCrossSectionProcess,
    MappedGroundExcitation,
    map_ground_excitation_to_atomic_levels,
    parse_lxcat_cross_sections,
)
from arspectwin.instrument import load_general_spectrometer_config
from arspectwin.instrument.config import GeneralSpectrometerConfig
from arspectwin.kinetics.eedf_reverse import KLEIN_ROSSELAND_FORMULA_VERSION, EnergyGapConvention
from arspectwin.kinetics.mixing_4s import (
    Mapped4sMixing,
    map_4s_mixing,
    read_mixing_export,
)
from arspectwin.kinetics.ngfsrdw_stepwise import (
    MappedStepwiseCrossSection,
    OnsetPolicy,
    map_ngfsrdw_processes,
)
from arspectwin.kinetics.resonance_4s import classify_4s_levels, extract_resonance_snapshot
from arspectwin.schemas import AtomicSnapshot, StrictModel, WavelengthMedium
from arspectwin.simulate.authoritative_entries import execute_scene, synthesize_scene
from arspectwin.simulate.m2_forward import (
    M2EEDFSourceInput,
    M2EEDFSourceResult,
    M2ForwardInput,
    M2SourceInput,
    M2SourceResult,
    calculate_m2_population_spectrum,
)
from arspectwin.simulate.scene import (
    SceneSource,
    SceneSpec,
    SceneSpectrum,
    SourceSynthesisSpec,
    m2_scene_sources,
)
from backend.m1_simulator import (
    DEFAULT_INSTRUMENTS_DIR,
    InstrumentParametersOverride,
    InstrumentPresetSummary,
    M1ThroughputAuditSummary,
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
    _preset_summary,
    _sanitize_error,
    build_instrument_config,
    discover_instrument_presets,
)
from backend.m2_eedf_rates import (
    MAX_UNCOVERED_PROBABILITY,
    M2EEDFCRPairRow,
    M2EEDFCRRequest,
    M2EEDFCRSolverSummary,
    M2EEDFDistributionSummary,
    M2EEDFRateRequest,
    M2EEDFRateRow,
    diagnose_forward_rates,
    solve_eedf_cr_channels,
    summarize_distribution,
)
from backend.runs import PROJECT_ROOT, RUN_ID_PATTERN, RUNS_ROOT, display_path

DEFAULT_M2_ATOMIC_SNAPSHOT = (
    PROJECT_ROOT / "reports" / "m2_radiative_coverage_20261021_v0.1.0" / "candidate-atomic.yaml"
)
DEFAULT_NIST_RAW = PROJECT_ROOT / "data" / "raw" / "nist_asd_ArI_nist_export_20260911.txt"
DEFAULT_PUECH_RAW = PROJECT_ROOT / "data" / "raw" / "lxcat_puech_ar_complete_20260911.txt"
PUECH_MANIFEST = PROJECT_ROOT / "data" / "manifests" / "lxcat_puech_ar_complete_20260911.yaml"
DEFAULT_STEPWISE_MANIFEST = (
    PROJECT_ROOT / "data" / "manifests" / "ar_i_ngfsrdw_stage157_v0.2.0.yaml"
)
DEFAULT_MIXING_MANIFEST = (
    PROJECT_ROOT / "data" / "manifests" / "ar_i_4s_mixing_stage158_v0.2.0.yaml"
)
DEFAULT_M2_SIM_RUNS_ROOT = RUNS_ROOT / "m2-sim"

_SHA256_RE = re.compile(r"^sha256:[0-9a-f]{64}$")

M2_ARTIFACT_RELATIVE_PATHS: dict[str, tuple[str, ...]] = {
    "m2-cr-simulation.manifest.json": ("output", "m2-cr-simulation.manifest.json"),
    "m2-cr-simulation.npz": ("output", "m2-cr-simulation.npz"),
    "instrument-config.yaml": ("instrument-config.yaml",),
    "request.json": ("request.json",),
}


class M2SourceBindingSummary(BaseModel):
    """Repo-relative file path and SHA-256 identity for one public-DB source file."""

    role: str
    path: str
    sha256: str


class M2EEDFRateResponse(BaseModel):
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False
    reverse_rate_status: Literal["not_computed"] = "not_computed"
    excited_onset_policy: Literal["zero_onset"] = "zero_onset"
    max_uncovered_probability: float = MAX_UNCOVERED_PROBABILITY
    atomic_snapshot_id: str
    distribution: M2EEDFDistributionSummary
    source_bindings: list[M2SourceBindingSummary]
    rows: list[M2EEDFRateRow]


class M2EEDFCRResponse(BaseModel):
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False
    review_status: Literal["unreviewed"] = "unreviewed"
    excited_onset_policy: Literal["zero_onset"] = "zero_onset"
    energy_gap_convention: EnergyGapConvention
    formula_version: str = KLEIN_ROSSELAND_FORMULA_VERSION
    scientific_scope_note: str
    atomic_snapshot_id: str
    electron_density_m3: float
    neutral_argon_density_m3: float
    beta_1s4: float
    beta_1s2: float
    distribution: M2EEDFDistributionSummary
    source_bindings: list[M2SourceBindingSummary]
    solver: M2EEDFCRSolverSummary
    rows: list[M2EEDFCRPairRow]
    states: list[M2StatePopulationRow]


class M2EEDFOpticalRequest(M2EEDFCRRequest):
    instrument_preset: str = Field(default="generic_silicon_oes_v1", min_length=1, max_length=128)
    instrument_overrides: InstrumentParametersOverride | None = None
    line_of_sight_m: float = Field(default=0.05, gt=0.0, allow_inf_nan=False)
    intrinsic_gaussian_sigma_pm: float = Field(default=20.0, gt=0.0, le=1e5)
    intrinsic_lorentz_hwhm_pm: float = Field(default=0.0, ge=0.0, le=1e5)
    source_grid_points: int = Field(default=25001, ge=2001, le=200001)


class M2EEDFOpticalResponse(BaseModel):
    cr: M2EEDFCRResponse
    instrument_config: GeneralSpectrometerConfig
    photon_energy_convention: str
    line_of_sight_m: float
    intrinsic_gaussian_sigma_pm: float
    intrinsic_lorentz_hwhm_pm: float
    source_grid_points: int
    resolved_source_grid_points: int
    transition_ids: list[str]
    line_radiances_W_m2_sr: list[float]
    pixel_wavelength_nm: list[float]
    expected_counts: list[float]
    saturated_mask: list[bool]


class M2DefaultConditions(BaseModel):
    """Default reduced-CR simulation conditions (assumed Maxwellian Te, not E/N)."""

    electron_temperature_eV: float = 2.5
    electron_density_m3: float = 1.0e16
    neutral_argon_density_m3: float = 1.0e21
    line_of_sight_m: float = 0.05
    beta_1s4: float = 0.01
    beta_1s2: float = 0.1
    onset_policy: OnsetPolicy = "zero_onset"
    intrinsic_gaussian_sigma_pm: float = 20.0
    intrinsic_lorentz_hwhm_pm: float = 0.0
    plot_wavelength_min_nm: float = 650.0
    plot_wavelength_max_nm: float = 950.0
    source_grid_points: int = 25001


class M2SimulatorStatusResponse(BaseModel):
    """Availability status of the public-DB M2 reduced-CR simulator."""

    available: bool
    message: str | None
    missing: list[str]
    atomic_snapshot: str
    puech_raw: str
    stepwise_manifest: str
    mixing_manifest: str
    instrument_preset_count: int
    simulation_assumption_only: bool = True
    experimental_interface_preserved: bool = True
    experimental_intake_contract: str = "EXP-AR-v1.0.0"


class M2SimulatorCatalogResponse(BaseModel):
    """Public NIST + LXCat Puech/NGFSRDW inventory and instrument presets for M2 CR runs."""

    simulation_assumption_only: bool = True
    experimental_validation: bool = False
    atomic_snapshot_id: str
    atomic_snapshot_path: str
    atomic_snapshot_sha256: str
    wavelength_medium: str
    state_count: int
    optical_transition_count: int
    ground_channel_count: int
    stepwise_channel_count: int
    mixing_channel_count: int
    resonance_branch_count: int
    expected_active_process_count: int
    onset_policies: list[str]
    source_bindings: list[M2SourceBindingSummary]
    instrument_presets: list[InstrumentPresetSummary]
    default_conditions: M2DefaultConditions
    scientific_scope_note: str


class M2SimulationRunRequest(BaseModel):
    """Inputs for one traceable M2 reduced-CR + instrument forward simulation."""

    instrument_preset: str = Field(default="generic_silicon_oes_v1", min_length=1, max_length=128)
    instrument_overrides: InstrumentParametersOverride | None = None
    electron_temperature_eV: float = Field(default=2.5, ge=0.3, le=15.0)
    electron_density_m3: float = Field(default=1.0e16, gt=0.0)
    neutral_argon_density_m3: float = Field(default=1.0e21, gt=0.0)
    line_of_sight_m: float = Field(default=0.05, gt=0.0)
    beta_1s4: float = Field(default=0.01, ge=0.0, le=1.0)
    beta_1s2: float = Field(default=0.1, ge=0.0, le=1.0)
    onset_policy: OnsetPolicy = "zero_onset"
    intrinsic_gaussian_sigma_pm: float = Field(default=20.0, gt=0.0, le=1.0e5)
    intrinsic_lorentz_hwhm_pm: float = Field(default=0.0, ge=0.0, le=1.0e5)
    plot_wavelength_min_nm: float = Field(default=650.0, gt=0.0)
    plot_wavelength_max_nm: float = Field(default=950.0, gt=0.0)
    source_grid_points: int = Field(default=25001, ge=2001, le=200001)

    @model_validator(mode="after")
    def validate_finite_inputs(self) -> M2SimulationRunRequest:
        values = (
            self.electron_temperature_eV,
            self.electron_density_m3,
            self.neutral_argon_density_m3,
            self.line_of_sight_m,
            self.beta_1s4,
            self.beta_1s2,
            self.intrinsic_gaussian_sigma_pm,
            self.intrinsic_lorentz_hwhm_pm,
            self.plot_wavelength_min_nm,
            self.plot_wavelength_max_nm,
        )
        if any(not math.isfinite(value) for value in values):
            raise ValueError("M2 CR simulation parameters must be finite")
        if self.plot_wavelength_max_nm <= self.plot_wavelength_min_nm:
            raise ValueError("plot_wavelength_max_nm must exceed plot_wavelength_min_nm")
        return self


class M2MaxwellianSourceConditions(StrictModel):
    """Plasma inputs shared by all instruments observing the Maxwellian M2 source."""

    electron_temperature_eV: float = Field(default=2.5, ge=0.3, le=15.0, strict=True)
    electron_density_m3: float = Field(default=1e16, gt=0.0, strict=True, allow_inf_nan=False)
    neutral_argon_density_m3: float = Field(default=1e21, gt=0.0, strict=True, allow_inf_nan=False)
    beta_1s4: float = Field(default=0.01, ge=0.0, le=1.0, strict=True)
    beta_1s2: float = Field(default=0.1, ge=0.0, le=1.0, strict=True)
    onset_policy: OnsetPolicy = "zero_onset"


class M2StatePopulationRow(BaseModel):
    """Authoritative steady-state population for one of the 15 CR model states."""

    state_id: str
    display_name: str
    role: Literal["ground", "4s_metastable", "4s_resonance", "4p"]
    energy_eV: float
    degeneracy: int
    density_m3: float
    fraction: float


class M2SimulatedLineRow(BaseModel):
    """Authoritative 29-line CR integrated radiance directly from ``AtomicCRSpectrum``."""

    transition_id: str
    wavelength_nm: float
    wavelength_medium: str
    upper_level_id: str
    lower_level_id: str
    upper_energy_eV: float
    einstein_a_s: float
    integrated_radiance_W_m2_sr: float
    relative_radiance_fraction: float
    in_detector_band: bool


class M2SolverDiagnostics(BaseModel):
    """Steady-state matrix and coverage diagnostics from the core CR solver."""

    active_process_count: int
    disabled_process_count: int
    ground_channel_count: int
    stepwise_channel_count: int
    mixing_channel_count: int
    resonance_branch_count: int
    matrix_rank: int
    condition_number: float
    relative_residual: float
    max_column_conservation_error: float


class M2SimulationRunResponse(BaseModel):
    """Full traceable output of one public-DB M2 reduced-CR forward simulation."""

    run_id: str
    status: str
    simulation_assumption_only: bool = True
    experimental_validation: bool = False
    scientific_scope_note: str
    onset_policy: str
    electron_temperature_eV: float
    electron_density_m3: float
    neutral_argon_density_m3: float
    line_of_sight_m: float
    beta_1s4: float
    beta_1s2: float
    atomic_snapshot_id: str
    atomic_snapshot_sha256: str
    instrument_model_id: str
    instrument_preset: str
    instrument_config_sha256: str
    manifest_sha256: str
    arrays_sha256: str
    wavelength_medium: str
    source_grid_points: int
    pixel_count: int
    optical_line_count: int
    saturated_pixel_count: int
    bad_pixel_count: int
    peak_detector_counts: float
    full_well_counts: float
    total_integrated_line_radiance_W_m2_sr: float
    plot_wavelength_min_nm: float
    plot_wavelength_max_nm: float
    solver: M2SolverDiagnostics
    spectral_throughput_audit: M1ThroughputAuditSummary
    source_bindings: list[M2SourceBindingSummary]
    states: list[M2StatePopulationRow]
    lines: list[M2SimulatedLineRow]
    intrinsic_wavelength_nm: list[float]
    intrinsic_spectral_density_W_m2_sr_nm: list[float]
    pixel_centers_nm: list[float]
    pixel_edges_nm: list[float]
    detector_counts: list[float]
    expected_linear_counts: list[float]
    saturated_mask: list[bool]
    artifacts: list[str]


class M2SimulationValidateResponse(BaseModel):
    """Independent manifest/NPZ hash and shape verification outcome."""

    run_id: str
    status: str
    state_count: int
    optical_line_count: int
    pixel_count: int
    active_process_count: int
    manifest_sha256: str
    arrays_sha256: str
    instrument_config_sha256: str


@dataclass(frozen=True)
class _LoadedM2PublicInputs:
    fingerprint: tuple[tuple[str, str], ...]
    atomic_loaded: LoadedAtomicSnapshot
    resonance: AtomicSnapshot
    resonance_1s4_id: str
    resonance_1s2_id: str
    ground_mapped: tuple[MappedGroundExcitation, ...]
    stepwise_mapped: tuple[MappedStepwiseCrossSection, ...]
    mixing_mapped: tuple[Mapped4sMixing, ...]
    source_bindings: tuple[M2SourceBindingSummary, ...]


def _parse_manifest_files(
    manifest_path: Path, root: Path, *, content: bytes | None = None
) -> list[tuple[Path, str, int]]:
    payload = parse_yaml_mapping(
        manifest_path.read_bytes() if content is None else content, display_path(manifest_path)
    )
    if not isinstance(payload.get("files"), list):
        raise ValueError(f"invalid LXCat manifest structure: {display_path(manifest_path)}")
    entries: list[tuple[Path, str, int]] = []
    for record in payload["files"]:
        if not isinstance(record, dict):
            raise ValueError("manifest file entry must be a mapping")
        rel_path = str(record["path"])
        expected_sha = str(record["sha256"])
        expected_count = len(record.get("selected_process_ids", []))
        resolved = (root / rel_path).resolve()
        if not resolved.is_relative_to(root.resolve()):
            raise ValueError(f"manifest file escapes repository root: {rel_path}")
        entries.append((resolved, expected_sha, expected_count))
    return entries


def validate_m2_simulation_artifact(run_dir: Path) -> M2SimulationValidateResponse:
    """Verify stored manifest hashes, simulation-only status, and NPZ array consistency."""

    output_dir = run_dir / "output"
    manifest_path = output_dir / "m2-cr-simulation.manifest.json"
    arrays_path = output_dir / "m2-cr-simulation.npz"
    instrument_path = run_dir / "instrument-config.yaml"
    if not manifest_path.is_file() or not arrays_path.is_file() or not instrument_path.is_file():
        raise SimulatorNotFoundError(f"incomplete M2 simulation artifact directory: {run_dir.name}")

    payload: Any = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("M2 simulation manifest must be a JSON object")
    if payload.get("schema_version") != "1.0.0":
        raise ValueError("unsupported M2 simulation manifest schema_version")
    if payload.get("status") != "simulation_assumptions_only":
        raise ValueError("M2 simulation manifest status must be simulation_assumptions_only")
    if payload.get("experimental_validation") is not False:
        raise ValueError("M2 simulation manifest cannot claim experimental_validation")

    arrays_sha = file_sha256(arrays_path)
    instrument_sha = file_sha256(instrument_path)
    if arrays_sha != payload.get("arrays_file_sha256"):
        raise ValueError("M2 simulation arrays SHA-256 does not match manifest")
    if instrument_sha != payload.get("instrument_config_file_sha256"):
        raise ValueError("M2 simulation instrument config SHA-256 does not match manifest")
    for key in (
        "atomic_snapshot_file_sha256",
        "arrays_file_sha256",
        "instrument_config_file_sha256",
    ):
        val = payload.get(key)
        if not isinstance(val, str) or _SHA256_RE.fullmatch(val) is None:
            raise ValueError(f"invalid SHA-256 field in M2 manifest: {key}")

    with np.load(arrays_path, allow_pickle=False) as arrays:
        expected_names = {
            "source_wavelength_m",
            "intrinsic_spectral_density_W_m2_sr_m",
            "line_wavelength_m",
            "integrated_line_radiance_W_m2_sr",
            "state_population_m3",
            "pixel_centers_m",
            "expected_linear_counts",
            "detector_counts",
            "saturated_mask",
            "bad_pixel_mask",
            "cosmic_ray_mask",
        }
        if set(arrays.files) != expected_names:
            raise ValueError("M2 simulation NPZ fields do not match schema")
        source = arrays["source_wavelength_m"]
        density = arrays["intrinsic_spectral_density_W_m2_sr_m"]
        line_wl = arrays["line_wavelength_m"]
        line_rad = arrays["integrated_line_radiance_W_m2_sr"]
        pops = arrays["state_population_m3"]
        pixels = arrays["pixel_centers_m"]
        expected_counts = arrays["expected_linear_counts"]
        counts = arrays["detector_counts"]
        masks = (arrays["saturated_mask"], arrays["bad_pixel_mask"], arrays["cosmic_ray_mask"])
        if (
            source.ndim != 1
            or source.size < 3
            or density.shape != source.shape
            or line_wl.ndim != 1
            or line_rad.shape != line_wl.shape
            or pops.ndim != 1
            or pops.size != 15
            or pixels.ndim != 1
            or pixels.size < 2
            or expected_counts.shape != pixels.shape
            or counts.shape != pixels.shape
            or any(m.shape != pixels.shape or m.dtype != np.dtype("bool") for m in masks)
        ):
            raise ValueError("M2 simulation NPZ shapes or dtypes are inconsistent")
        if any(
            not np.all(np.isfinite(arr)) or np.any(arr < 0.0)
            for arr in (source, density, line_wl, line_rad, pops, pixels, expected_counts, counts)
        ):
            raise ValueError("M2 simulation NPZ arrays contain non-finite or negative values")
        if np.any(np.diff(source) <= 0.0) or np.any(np.diff(pixels) <= 0.0):
            raise ValueError("M2 simulation coordinate grids must strictly increase")
        state_count = int(pops.size)
        line_count = int(line_wl.size)
        pixel_count = int(pixels.size)

    solver = payload.get("solver")
    if not isinstance(solver, dict) or not isinstance(solver.get("active_process_count"), int):
        raise ValueError("M2 simulation manifest lacks solver diagnostics")
    if (
        payload.get("state_count") != state_count
        or payload.get("optical_line_count") != line_count
        or payload.get("pixel_count") != pixel_count
    ):
        raise ValueError("M2 simulation manifest counts do not match NPZ arrays")

    return M2SimulationValidateResponse(
        run_id=run_dir.name,
        status="valid",
        state_count=state_count,
        optical_line_count=line_count,
        pixel_count=pixel_count,
        active_process_count=int(solver["active_process_count"]),
        manifest_sha256=file_sha256(manifest_path),
        arrays_sha256=arrays_sha,
        instrument_config_sha256=instrument_sha,
    )


class M2SimulatorService:
    """Traceable M2 reduced-CR (15-state / 139-process / 29-line) + instrument simulator."""

    def __init__(
        self,
        *,
        project_root: Path = PROJECT_ROOT,
        atomic_snapshot: Path = DEFAULT_M2_ATOMIC_SNAPSHOT,
        nist_raw: Path = DEFAULT_NIST_RAW,
        puech_raw: Path = DEFAULT_PUECH_RAW,
        stepwise_manifest: Path = DEFAULT_STEPWISE_MANIFEST,
        mixing_manifest: Path = DEFAULT_MIXING_MANIFEST,
        puech_manifest: Path | None = None,
        instruments_dir: Path = DEFAULT_INSTRUMENTS_DIR,
        runs_root: Path = DEFAULT_M2_SIM_RUNS_ROOT,
    ) -> None:
        self._project_root = project_root
        self._atomic_snapshot = atomic_snapshot
        self._nist_raw = nist_raw
        self._puech_raw = puech_raw
        self._stepwise_manifest = stepwise_manifest
        self._mixing_manifest = mixing_manifest
        self._puech_manifest = puech_manifest
        self._instruments_dir = instruments_dir
        self._runs_root = runs_root
        self._cache: _LoadedM2PublicInputs | None = None
        self._lock = RLock()

    def _missing_paths(self) -> list[str]:
        missing: list[str] = []
        for path in (
            self._atomic_snapshot,
            self._nist_raw,
            self._puech_raw,
            self._stepwise_manifest,
            self._mixing_manifest,
        ):
            if not path.is_file():
                missing.append(display_path(path))
        for manifest in (self._stepwise_manifest, self._mixing_manifest):
            if manifest.is_file():
                try:
                    for raw_path, _, _ in _parse_manifest_files(manifest, self._project_root):
                        if not raw_path.is_file():
                            missing.append(display_path(raw_path))
                except Exception:
                    pass
        return missing

    def _load_public_inputs(self) -> _LoadedM2PublicInputs:
        missing = self._missing_paths()
        if missing:
            raise SimulatorUnavailableError(
                "missing required M2 public database files: " + ", ".join(missing)
            )
        stepwise_bytes, stepwise_hash = read_verified_bytes(self._stepwise_manifest, None)
        mixing_bytes, mixing_hash = read_verified_bytes(self._mixing_manifest, None)
        puech_bytes, puech_hash = read_verified_bytes(self._puech_raw, None)
        stepwise_entries = _parse_manifest_files(
            self._stepwise_manifest, self._project_root, content=stepwise_bytes
        )
        mixing_entries = _parse_manifest_files(
            self._mixing_manifest, self._project_root, content=mixing_bytes
        )
        atomic_hash = file_sha256(self._atomic_snapshot)

        bindings: list[M2SourceBindingSummary] = [
            M2SourceBindingSummary(
                role="atomic_29line_snapshot",
                path=display_path(self._atomic_snapshot),
                sha256=atomic_hash,
            ),
            M2SourceBindingSummary(
                role="nist_raw_resonance",
                path=display_path(self._nist_raw),
                sha256=file_sha256(self._nist_raw),
            ),
            M2SourceBindingSummary(
                role="lxcat_puech_ground",
                path=display_path(self._puech_raw),
                sha256=puech_hash,
            ),
            M2SourceBindingSummary(
                role="lxcat_ngfsrdw_stepwise_manifest",
                path=display_path(self._stepwise_manifest),
                sha256=stepwise_hash,
            ),
            M2SourceBindingSummary(
                role="lxcat_ngfsrdw_mixing_manifest",
                path=display_path(self._mixing_manifest),
                sha256=mixing_hash,
            ),
        ]
        cross_sections: dict[Path, bytes] = {}
        for role, entries in (
            ("lxcat_ngfsrdw_stepwise_raw", stepwise_entries),
            ("lxcat_ngfsrdw_mixing_raw", mixing_entries),
        ):
            for raw_path, expected_sha, _ in entries:
                content, actual_sha = read_verified_bytes(raw_path, None)
                if actual_sha != expected_sha:
                    raise SimulatorUnavailableError(
                        f"SHA-256 mismatch for {display_path(raw_path)}: manifest binding failed"
                    )
                cross_sections[raw_path] = content
                bindings.append(
                    M2SourceBindingSummary(
                        role=role, path=display_path(raw_path), sha256=actual_sha
                    )
                )

        fingerprint = tuple((b.path, b.sha256) for b in bindings)
        with self._lock:
            if self._cache is not None and self._cache.fingerprint == fingerprint:
                return self._cache

            atomic_loaded = load_atomic_snapshot(self._atomic_snapshot, expected_sha256=atomic_hash)
            atomic = atomic_loaded.snapshot
            resonance = extract_resonance_snapshot(self._nist_raw, atomic)

            # Identify 1s4 (lower energy J=1, ~11.6236 eV) vs 1s2 (higher energy J=1, ~11.8281 eV).
            levels_by_id = {lvl.level_id: lvl for lvl in atomic.levels}
            res_upper_ids = sorted(
                (t.upper_level_id for t in resonance.transitions),
                key=lambda lid: levels_by_id[lid].energy_eV,
            )
            if len(res_upper_ids) != 2:
                raise SimulatorUnavailableError("expected exactly 2 resonance 4s states (1s4, 1s2)")
            resonance_1s4_id, resonance_1s2_id = res_upper_ids

            puech_dataset = parse_lxcat_cross_sections(puech_bytes.decode("utf-8"))
            ground_mapped = map_ground_excitation_to_atomic_levels(
                puech_dataset, atomic, tolerance_eV=0.01
            )
            if len(ground_mapped) != 14:
                raise SimulatorUnavailableError(
                    f"expected 14 mapped Puech ground excitations, got {len(ground_mapped)}"
                )

            stepwise_processes: list[LXCatCrossSectionProcess] = []
            for raw_path, _, expected_count in stepwise_entries:
                ds = parse_lxcat_cross_sections(cross_sections[raw_path].decode("utf-8"))
                if expected_count and len(ds.processes) != expected_count:
                    raise SimulatorUnavailableError(
                        f"unexpected process count in {display_path(raw_path)}"
                    )
                stepwise_processes.extend(ds.processes)
            stepwise_mapped = tuple(
                item
                for item in map_ngfsrdw_processes(tuple(stepwise_processes), atomic)
                if item.threshold_interval_supported
            )

            mixing_processes: list[LXCatCrossSectionProcess] = []
            for raw_path, _, expected_count in mixing_entries:
                ds = read_mixing_export(
                    cross_sections[raw_path].decode("utf-8"), duplicate_policy="keep_first"
                ).dataset
                if expected_count and len(ds.processes) != expected_count:
                    raise SimulatorUnavailableError(
                        f"unexpected mixing process count in {display_path(raw_path)}"
                    )
                mixing_processes.extend(ds.processes)
            mixing_mapped = tuple(
                item
                for item in map_4s_mixing(tuple(mixing_processes), atomic)
                if item.threshold_interval_supported
            )

            loaded = _LoadedM2PublicInputs(
                fingerprint=fingerprint,
                atomic_loaded=atomic_loaded,
                resonance=resonance,
                resonance_1s4_id=resonance_1s4_id,
                resonance_1s2_id=resonance_1s2_id,
                ground_mapped=ground_mapped,
                stepwise_mapped=stepwise_mapped,
                mixing_mapped=mixing_mapped,
                source_bindings=tuple(bindings),
            )
            self._cache = loaded
            return loaded

    def _load_verified_eedf_inputs(
        self,
    ) -> tuple[_LoadedM2PublicInputs, M2SourceBindingSummary]:
        puech_manifest = self._puech_manifest or PUECH_MANIFEST
        try:
            inputs = self._load_public_inputs()
            manifest_bytes, manifest_hash = read_verified_bytes(puech_manifest, None)
            manifest = parse_yaml_mapping(manifest_bytes, "Puech source manifest")
            expected_digest = normalize_sha256(manifest["raw_artifact"]["sha256"])
        except SimulatorUnavailableError:
            raise
        except Exception as error:
            raise SimulatorUnavailableError(_sanitize_error(error)) from error

        ground_binding = next(
            binding for binding in inputs.source_bindings if binding.role == "lxcat_puech_ground"
        )
        if ground_binding.sha256 != expected_digest:
            raise SimulatorUnavailableError(
                f"SHA-256 mismatch for {ground_binding.path}: manifest binding failed"
            )
        manifest_binding = M2SourceBindingSummary(
            role="lxcat_puech_ground_manifest",
            path=display_path(puech_manifest),
            sha256=manifest_hash,
        )
        return inputs, manifest_binding

    def source_availability(self) -> tuple[bool, bool]:
        """Return Maxwellian and EEDF prerequisite presence without solving either model."""
        available = not self._missing_paths()
        return available, available and (self._puech_manifest or PUECH_MANIFEST).is_file()

    def synthesize_cr_source(
        self,
        conditions: M2MaxwellianSourceConditions | M2EEDFCRRequest,
        *,
        source_bounds_m: tuple[float, float],
        sampling_fwhm_m: float,
        line_of_sight_m: float,
        gaussian_sigma_pm: float,
        lorentz_hwhm_pm: float,
    ) -> SceneSpectrum[M2SourceResult] | SceneSpectrum[M2EEDFSourceResult]:
        """Run the bound M2 source in vacuum, independently of any instrument configuration."""
        extra: tuple[M2SourceBindingSummary, ...] = ()
        if isinstance(conditions, M2EEDFCRRequest):
            distribution = conditions.distribution()
            loaded, manifest = self._load_verified_eedf_inputs()
            extra = (manifest,)
        else:
            distribution = None
            try:
                loaded = self._load_public_inputs()
            except (ValueError, OSError) as error:
                raise SimulatorUnavailableError(_sanitize_error(error)) from error

        if isinstance(conditions, M2EEDFCRRequest):
            assert distribution is not None
            source: M2SourceInput | M2EEDFSourceInput = M2EEDFSourceInput(
                atomic=loaded.atomic_loaded.snapshot, resonance=loaded.resonance,
                resonance_1s4_id=loaded.resonance_1s4_id, resonance_1s2_id=loaded.resonance_1s2_id,
                ground_mapped=loaded.ground_mapped, stepwise_mapped=loaded.stepwise_mapped,
                mixing_mapped=loaded.mixing_mapped, distribution=distribution,
                energy_gap_convention=conditions.energy_gap_convention,
                electron_density_m3=conditions.electron_density_m3,
                neutral_argon_density_m3=conditions.neutral_argon_density_m3,
                line_of_sight_m=line_of_sight_m, beta_1s4=conditions.beta_1s4,
                beta_1s2=conditions.beta_1s2, wavelength_medium=WavelengthMedium.VACUUM,
                source_bounds_m=source_bounds_m, sampling_fwhm_m=sampling_fwhm_m,
                intrinsic_gaussian_sigma_pm=gaussian_sigma_pm,
                intrinsic_lorentz_hwhm_pm=lorentz_hwhm_pm,
            )
        else:
            source = M2SourceInput(
                atomic=loaded.atomic_loaded.snapshot, resonance=loaded.resonance,
                resonance_1s4_id=loaded.resonance_1s4_id, resonance_1s2_id=loaded.resonance_1s2_id,
                ground_mapped=loaded.ground_mapped, stepwise_mapped=loaded.stepwise_mapped,
                mixing_mapped=loaded.mixing_mapped,
                electron_temperature_eV=conditions.electron_temperature_eV,
                electron_density_m3=conditions.electron_density_m3,
                neutral_argon_density_m3=conditions.neutral_argon_density_m3,
                line_of_sight_m=line_of_sight_m, beta_1s4=conditions.beta_1s4,
                beta_1s2=conditions.beta_1s2, onset_policy=conditions.onset_policy,
                wavelength_medium=WavelengthMedium.VACUUM, source_bounds_m=source_bounds_m,
                sampling_fwhm_m=sampling_fwhm_m, intrinsic_gaussian_sigma_pm=gaussian_sigma_pm,
                intrinsic_lorentz_hwhm_pm=lorentz_hwhm_pm,
            )
        spec = SourceSynthesisSpec(
            run_id=uuid.uuid4().hex[:12], wavelength_medium=WavelengthMedium.VACUUM,
            transfer="optically_thin",
            evidence="simulation_assumption_only",
            sources=m2_scene_sources(source, extra_sources=tuple(
                SceneSource(role=f"{entry.role}:{entry.path}", sha256=entry.sha256)
                for entry in (*loaded.source_bindings, *extra)
            )),
        )
        try:
            return synthesize_scene(spec, source)
        except ValueError as error:
            raise SimulatorInvalidRequestError(_sanitize_error(error)) from error

    def diagnose_eedf(self, request: M2EEDFRateRequest) -> M2EEDFRateResponse:
        distribution = request.distribution()
        inputs, manifest_binding = self._load_verified_eedf_inputs()
        return M2EEDFRateResponse(
            atomic_snapshot_id=inputs.atomic_loaded.snapshot.snapshot_id,
            distribution=summarize_distribution(distribution),
            source_bindings=[*inputs.source_bindings, manifest_binding],
            rows=diagnose_forward_rates(
                distribution, inputs.ground_mapped, inputs.stepwise_mapped, inputs.mixing_mapped
            ),
        )

    def solve_eedf_cr(self, request: M2EEDFCRRequest) -> M2EEDFCRResponse:
        _, response = self._compute_eedf_cr(request)
        return response

    def _compute_eedf_cr(
        self, request: M2EEDFCRRequest,
    ) -> tuple[AtomicSnapshot, M2EEDFCRResponse]:
        distribution = request.distribution()
        inputs, manifest_binding = self._load_verified_eedf_inputs()
        atomic = inputs.atomic_loaded.snapshot
        solution, rows, solver = solve_eedf_cr_channels(
            distribution,
            atomic,
            inputs.resonance,
            inputs.ground_mapped,
            inputs.stepwise_mapped,
            inputs.mixing_mapped,
            energy_gap_convention=request.energy_gap_convention,
            electron_density_m3=request.electron_density_m3,
            neutral_argon_density_m3=request.neutral_argon_density_m3,
            escape_factors={
                inputs.resonance_1s4_id: request.beta_1s4,
                inputs.resonance_1s2_id: request.beta_1s2,
            },
        )
        levels_by_id = {lvl.level_id: lvl for lvl in atomic.levels}
        roles_4s = classify_4s_levels(atomic)
        total_pop = float(np.sum(solution.population.population_m3))
        states: list[M2StatePopulationRow] = []
        for state_id, pop_val in zip(
            solution.network.system.state_ids, solution.population.population_m3, strict=True
        ):
            density = float(pop_val)
            fraction = density / total_pop if total_pop > 0.0 else 0.0
            if state_id == "ar-i-ground":
                states.append(
                    M2StatePopulationRow(
                        state_id=state_id,
                        display_name="3p6 1S0 (ground)",
                        role="ground",
                        energy_eV=0.0,
                        degeneracy=1,
                        density_m3=density,
                        fraction=fraction,
                    )
                )
            else:
                lvl = levels_by_id[state_id]
                role_4s = roles_4s.get(state_id)
                role: Literal["ground", "4s_metastable", "4s_resonance", "4p"] = (
                    "4s_resonance"
                    if role_4s == "resonance"
                    else "4s_metastable"
                    if role_4s == "metastable"
                    else "4p"
                )
                states.append(
                    M2StatePopulationRow(
                        state_id=state_id,
                        display_name=lvl.display_name,
                        role=role,
                        energy_eV=lvl.energy_eV,
                        degeneracy=lvl.degeneracy,
                        density_m3=density,
                        fraction=fraction,
                    )
                )
        scope_note = (
            "simulation_assumption_only; unreviewed Klein-Rosseland EEDF inverse rates "
            "and 15-state / 139-process reduced-CR steady-state solution (public DB, "
            "no experimental validation)"
        )
        return atomic, M2EEDFCRResponse(
            energy_gap_convention=request.energy_gap_convention,
            scientific_scope_note=scope_note,
            atomic_snapshot_id=atomic.snapshot_id,
            electron_density_m3=request.electron_density_m3,
            neutral_argon_density_m3=request.neutral_argon_density_m3,
            beta_1s4=request.beta_1s4,
            beta_1s2=request.beta_1s2,
            distribution=summarize_distribution(distribution),
            source_bindings=[*inputs.source_bindings, manifest_binding],
            solver=solver,
            rows=rows,
            states=states,
        )

    def simulate_eedf_spectrum(self, request: M2EEDFOpticalRequest) -> M2EEDFOpticalResponse:
        atomic, cr = self._compute_eedf_cr(request)
        medium = atomic.transitions[0].wavelength_medium.value
        preset = discover_instrument_presets(self._instruments_dir, medium=medium).get(
            request.instrument_preset
        )
        if preset is None:
            raise SimulatorInvalidRequestError(
                f"unknown or incompatible instrument preset: {request.instrument_preset}"
            )
        try:
            instrument = build_instrument_config(preset, request.instrument_overrides)
            intrinsic, detector = calculate_m2_population_spectrum(
                atomic,
                {state.state_id: state.density_m3 for state in cr.states},
                instrument,
                line_of_sight_m=request.line_of_sight_m,
                gaussian_sigma_m=request.intrinsic_gaussian_sigma_pm * 1e-12,
                lorentz_hwhm_m=request.intrinsic_lorentz_hwhm_pm * 1e-12,
                source_grid_points=request.source_grid_points,
            )
        except (ValueError, OSError) as error:
            raise SimulatorInvalidRequestError(_sanitize_error(error)) from error
        return M2EEDFOpticalResponse(
            cr=cr,
            instrument_config=instrument,
            photon_energy_convention=intrinsic.photon_energy_convention.value,
            line_of_sight_m=request.line_of_sight_m,
            intrinsic_gaussian_sigma_pm=request.intrinsic_gaussian_sigma_pm,
            intrinsic_lorentz_hwhm_pm=request.intrinsic_lorentz_hwhm_pm,
            source_grid_points=request.source_grid_points,
            resolved_source_grid_points=len(intrinsic.wavelength_m),
            transition_ids=list(intrinsic.transition_ids),
            line_radiances_W_m2_sr=list(map(float, intrinsic.integrated_line_radiance_W_m2_sr)),
            pixel_wavelength_nm=list(map(float, detector.pixel_centers_m * 1e9)),
            expected_counts=list(map(float, detector.expected_linear_counts)),
            saturated_mask=list(map(bool, detector.saturated_mask)),
        )

    def status(self) -> M2SimulatorStatusResponse:
        missing = self._missing_paths()
        presets = discover_instrument_presets(self._instruments_dir, medium="air")
        if not presets:
            missing.append(display_path(self._instruments_dir))
        if missing:
            return M2SimulatorStatusResponse(
                available=False,
                message="missing required M2 public database or instrument presets: "
                + ", ".join(missing),
                missing=missing,
                atomic_snapshot=display_path(self._atomic_snapshot),
                puech_raw=display_path(self._puech_raw),
                stepwise_manifest=display_path(self._stepwise_manifest),
                mixing_manifest=display_path(self._mixing_manifest),
                instrument_preset_count=len(presets),
            )
        try:
            self._load_public_inputs()
        except Exception as error:
            return M2SimulatorStatusResponse(
                available=False,
                message=_sanitize_error(error),
                missing=[],
                atomic_snapshot=display_path(self._atomic_snapshot),
                puech_raw=display_path(self._puech_raw),
                stepwise_manifest=display_path(self._stepwise_manifest),
                mixing_manifest=display_path(self._mixing_manifest),
                instrument_preset_count=len(presets),
            )
        return M2SimulatorStatusResponse(
            available=True,
            message=None,
            missing=[],
            atomic_snapshot=display_path(self._atomic_snapshot),
            puech_raw=display_path(self._puech_raw),
            stepwise_manifest=display_path(self._stepwise_manifest),
            mixing_manifest=display_path(self._mixing_manifest),
            instrument_preset_count=len(presets),
        )

    def catalog(self) -> M2SimulatorCatalogResponse:
        try:
            inputs = self._load_public_inputs()
        except SimulatorUnavailableError:
            raise
        except Exception as error:
            raise SimulatorUnavailableError(_sanitize_error(error)) from error

        atomic = inputs.atomic_loaded.snapshot
        medium = atomic.transitions[0].wavelength_medium.value
        presets = discover_instrument_presets(self._instruments_dir, medium=medium)
        if not presets:
            raise SimulatorUnavailableError(
                f"no simulation-assumption-only instrument preset matches medium={medium}"
            )
        return M2SimulatorCatalogResponse(
            atomic_snapshot_id=atomic.snapshot_id,
            atomic_snapshot_path=display_path(inputs.atomic_loaded.path),
            atomic_snapshot_sha256=inputs.atomic_loaded.file_hash,
            wavelength_medium=medium,
            state_count=len(atomic.levels) + 1,
            optical_transition_count=len(atomic.transitions),
            ground_channel_count=len(inputs.ground_mapped),
            stepwise_channel_count=len(inputs.stepwise_mapped),
            mixing_channel_count=len(inputs.mixing_mapped),
            resonance_branch_count=len(inputs.resonance.transitions),
            expected_active_process_count=139,
            onset_policies=["zero_onset", "clipped_table"],
            source_bindings=list(inputs.source_bindings),
            instrument_presets=[_preset_summary(pid, cfg) for pid, cfg in presets.items()],
            default_conditions=M2DefaultConditions(),
            scientific_scope_note=(
                "Assumed Maxwellian Te (not an E/N Boltzmann solve), 15-state 139-process "
                "reduced neutral-Ar CR (34/40 NGFSRDW stepwise coverage), optically thin 29-line "
                "emission, unreviewed LXCat contributor tables; simulation assumptions only."
            ),
        )

    def _run_dir(self, run_id: str) -> Path:
        if not RUN_ID_PATTERN.fullmatch(run_id):
            raise SimulatorInvalidRequestError(
                "run_id must be the 12-character hexadecimal id issued by M2 simulator run"
            )
        root = self._runs_root.resolve()
        resolved = (root / run_id).resolve()
        if not resolved.is_relative_to(root):
            raise SimulatorInvalidRequestError("run_id resolves outside the M2 simulator runs root")
        return resolved

    def run(self, request: M2SimulationRunRequest) -> M2SimulationRunResponse:
        try:
            inputs = self._load_public_inputs()
        except SimulatorUnavailableError:
            raise
        except Exception as error:
            raise SimulatorUnavailableError(_sanitize_error(error)) from error

        atomic = inputs.atomic_loaded.snapshot
        medium = atomic.transitions[0].wavelength_medium.value
        presets = discover_instrument_presets(self._instruments_dir, medium=medium)
        preset = presets.get(request.instrument_preset)
        if preset is None:
            raise SimulatorInvalidRequestError(
                f"unknown or incompatible instrument preset: {request.instrument_preset}"
            )

        instrument_cfg = build_instrument_config(preset, request.instrument_overrides)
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
        try:
            scene = SceneSpec(
                run_id=run_id, wavelength_medium=instrument_cfg.wavelength_medium,
                transfer="optically_thin", observation="array_expected_counts",
                evidence="simulation_assumption_only",
                sources=(
                    *(SceneSource(role=b.role, sha256=b.sha256) for b in inputs.source_bindings),
                    SceneSource(role="instrument_preset", sha256=preset.file_hash),
                ),
            )
            forward = execute_scene(
                scene,
                M2ForwardInput(
                    atomic=atomic,
                    resonance=inputs.resonance,
                    resonance_1s4_id=inputs.resonance_1s4_id,
                    resonance_1s2_id=inputs.resonance_1s2_id,
                    ground_mapped=inputs.ground_mapped,
                    stepwise_mapped=inputs.stepwise_mapped,
                    mixing_mapped=inputs.mixing_mapped,
                    instrument=instrument_cfg,
                    electron_temperature_eV=request.electron_temperature_eV,
                    electron_density_m3=request.electron_density_m3,
                    neutral_argon_density_m3=request.neutral_argon_density_m3,
                    line_of_sight_m=request.line_of_sight_m,
                    beta_1s4=request.beta_1s4,
                    beta_1s2=request.beta_1s2,
                    onset_policy=request.onset_policy,
                    intrinsic_gaussian_sigma_pm=request.intrinsic_gaussian_sigma_pm,
                    intrinsic_lorentz_hwhm_pm=request.intrinsic_lorentz_hwhm_pm,
                    source_grid_points=request.source_grid_points,
                )
            ).native
        except Exception as error:
            raise SimulatorInvalidRequestError(_sanitize_error(error)) from error

        network = forward.network
        selected = forward.selection
        solution = forward.solution
        intrinsic = forward.intrinsic
        detector = forward.detector
        col_conservation_error = forward.max_column_conservation_error

        # Persist traceable run artifacts inside runs/m2-sim/<run_id>/ and independently validate.
        self._runs_root.mkdir(parents=True, exist_ok=True)
        run_dir = self._run_dir(run_id)
        output_dir = run_dir / "output"
        output_dir.mkdir(parents=True, exist_ok=False)

        instrument_path = run_dir / "instrument-config.yaml"
        instrument_path.write_text(
            yaml.safe_dump(
                instrument_cfg.model_dump(mode="json"), sort_keys=False, allow_unicode=True
            ),
            encoding="utf-8",
            newline="\n",
        )
        instrument_loaded = load_general_spectrometer_config(instrument_path)

        request_path = run_dir / "request.json"
        request_path.write_text(
            json.dumps(request.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )

        arrays_path = output_dir / "m2-cr-simulation.npz"
        np.savez_compressed(
            arrays_path,
            source_wavelength_m=intrinsic.wavelength_m,
            intrinsic_spectral_density_W_m2_sr_m=intrinsic.spectral_density_W_m2_sr_m,
            line_wavelength_m=np.array([t.wavelength_nm * 1e-9 for t in atomic.transitions]),
            integrated_line_radiance_W_m2_sr=intrinsic.integrated_line_radiance_W_m2_sr,
            state_population_m3=solution.population_m3,
            pixel_centers_m=detector.pixel_centers_m,
            expected_linear_counts=detector.expected_linear_counts,
            detector_counts=detector.counts,
            saturated_mask=detector.saturated_mask,
            bad_pixel_mask=detector.bad_pixel_mask,
            cosmic_ray_mask=detector.cosmic_ray_mask,
        )
        arrays_sha = file_sha256(arrays_path)

        solver_diag = M2SolverDiagnostics(
            active_process_count=len(network.active_processes),
            disabled_process_count=len(network.disabled_processes),
            ground_channel_count=len(selected.ground),
            stepwise_channel_count=len(selected.stepwise),
            mixing_channel_count=len(selected.mixing),
            resonance_branch_count=len(inputs.resonance.transitions),
            matrix_rank=solution.rank,
            condition_number=solution.condition_number,
            relative_residual=solution.relative_residual,
            max_column_conservation_error=col_conservation_error,
        )
        throughput = detector.spectral_throughput_audit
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

        scope_note = (
            "Assumed Maxwellian Te (not an E/N Boltzmann solve); 15-state 139-process reduced "
            "neutral-Ar CR (34/40 NGFSRDW stepwise coverage); optically thin 29-line emission; "
            "simulation assumptions only, not experimentally calibrated."
        )
        manifest_payload = {
            "schema_version": "1.0.0",
            "run_id": run_id,
            "status": "simulation_assumptions_only",
            "experimental_validation": False,
            "software_version": __version__,
            "atomic_snapshot_id": atomic.snapshot_id,
            "atomic_snapshot_file_sha256": inputs.atomic_loaded.file_hash,
            "instrument_model_id": instrument_loaded.model.model_id,
            "instrument_config_file_sha256": instrument_loaded.file_hash,
            "arrays_file_sha256": arrays_sha,
            "wavelength_medium": medium,
            "state_count": len(network.system.state_ids),
            "optical_line_count": len(atomic.transitions),
            "pixel_count": int(detector.pixel_centers_m.size),
            "conditions": {
                "electron_temperature_eV": request.electron_temperature_eV,
                "electron_density_m3": request.electron_density_m3,
                "neutral_argon_density_m3": request.neutral_argon_density_m3,
                "line_of_sight_m": request.line_of_sight_m,
                "beta_1s4": request.beta_1s4,
                "beta_1s2": request.beta_1s2,
                "onset_policy": request.onset_policy,
                "intrinsic_gaussian_sigma_pm": request.intrinsic_gaussian_sigma_pm,
                "intrinsic_lorentz_hwhm_pm": request.intrinsic_lorentz_hwhm_pm,
                "source_grid_points": request.source_grid_points,
            },
            "solver": solver_diag.model_dump(mode="json"),
            "spectral_throughput_audit": throughput_summary.model_dump(mode="json"),
            "source_bindings": [b.model_dump(mode="json") for b in inputs.source_bindings],
            "scientific_scope_note": scope_note,
        }
        manifest_path = output_dir / "m2-cr-simulation.manifest.json"
        manifest_path.write_text(
            json.dumps(manifest_payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        validated = validate_m2_simulation_artifact(run_dir)

        # Build authoritative state and 29-line tables in backend (zero frontend recalculation).
        levels_by_id = {lvl.level_id: lvl for lvl in atomic.levels}
        roles_4s = classify_4s_levels(atomic)
        total_density = float(np.sum(solution.population_m3))
        states: list[M2StatePopulationRow] = []
        for state_id, density_val in zip(
            network.system.state_ids, solution.population_m3, strict=True
        ):
            density = float(density_val)
            fraction = density / total_density if total_density > 0.0 else 0.0
            if state_id == "ar-i-ground":
                states.append(
                    M2StatePopulationRow(
                        state_id=state_id,
                        display_name="Ar I ground (3p6 1S0)",
                        role="ground",
                        energy_eV=0.0,
                        degeneracy=1,
                        density_m3=density,
                        fraction=fraction,
                    )
                )
            else:
                lvl = levels_by_id[state_id]
                role_4s = roles_4s.get(state_id)
                role: Literal["ground", "4s_metastable", "4s_resonance", "4p"] = (
                    "4s_resonance"
                    if role_4s == "resonance"
                    else "4s_metastable"
                    if role_4s == "metastable"
                    else "4p"
                )
                states.append(
                    M2StatePopulationRow(
                        state_id=state_id,
                        display_name=lvl.display_name,
                        role=role,
                        energy_eV=lvl.energy_eV,
                        degeneracy=lvl.degeneracy,
                        density_m3=density,
                        fraction=fraction,
                    )
                )

        line_radiances = intrinsic.integrated_line_radiance_W_m2_sr
        total_line_rad = float(np.sum(line_radiances))
        lines: list[M2SimulatedLineRow] = []
        for transition, rad_val in zip(atomic.transitions, line_radiances, strict=True):
            rad = float(rad_val)
            frac = rad / total_line_rad if total_line_rad > 0.0 else 0.0
            lines.append(
                M2SimulatedLineRow(
                    transition_id=transition.transition_id,
                    wavelength_nm=transition.wavelength_nm,
                    wavelength_medium=transition.wavelength_medium.value,
                    upper_level_id=transition.upper_level_id,
                    lower_level_id=transition.lower_level_id,
                    upper_energy_eV=levels_by_id[transition.upper_level_id].energy_eV,
                    einstein_a_s=transition.einstein_a_s,
                    integrated_radiance_W_m2_sr=rad,
                    relative_radiance_fraction=frac,
                    in_detector_band=(source_min_nm <= transition.wavelength_nm <= source_max_nm),
                )
            )

        source_nm = intrinsic.wavelength_m * 1e9
        density_per_nm = intrinsic.spectral_density_W_m2_sr_m * 1e-9
        plot_mask = (source_nm >= request.plot_wavelength_min_nm) & (
            source_nm <= request.plot_wavelength_max_nm
        )
        pixel_centers_nm = detector.pixel_centers_m * 1e9
        pixel_edges_nm = instrument_loaded.model.pixel_edges_m * 1e9

        return M2SimulationRunResponse(
            run_id=run_id,
            status="validated",
            scientific_scope_note=scope_note,
            onset_policy=request.onset_policy,
            electron_temperature_eV=request.electron_temperature_eV,
            electron_density_m3=request.electron_density_m3,
            neutral_argon_density_m3=request.neutral_argon_density_m3,
            line_of_sight_m=request.line_of_sight_m,
            beta_1s4=request.beta_1s4,
            beta_1s2=request.beta_1s2,
            atomic_snapshot_id=atomic.snapshot_id,
            atomic_snapshot_sha256=inputs.atomic_loaded.file_hash,
            instrument_model_id=instrument_loaded.model.model_id,
            instrument_preset=request.instrument_preset,
            instrument_config_sha256=validated.instrument_config_sha256,
            manifest_sha256=validated.manifest_sha256,
            arrays_sha256=validated.arrays_sha256,
            wavelength_medium=medium,
            source_grid_points=int(intrinsic.wavelength_m.size),
            pixel_count=validated.pixel_count,
            optical_line_count=validated.optical_line_count,
            saturated_pixel_count=int(np.count_nonzero(detector.saturated_mask)),
            bad_pixel_count=int(np.count_nonzero(detector.bad_pixel_mask)),
            peak_detector_counts=float(np.max(detector.counts)) if detector.counts.size else 0.0,
            full_well_counts=instrument_loaded.model.full_well_counts,
            total_integrated_line_radiance_W_m2_sr=total_line_rad,
            plot_wavelength_min_nm=request.plot_wavelength_min_nm,
            plot_wavelength_max_nm=request.plot_wavelength_max_nm,
            solver=solver_diag,
            spectral_throughput_audit=throughput_summary,
            source_bindings=list(inputs.source_bindings),
            states=states,
            lines=lines,
            intrinsic_wavelength_nm=source_nm[plot_mask].tolist(),
            intrinsic_spectral_density_W_m2_sr_nm=density_per_nm[plot_mask].tolist(),
            pixel_centers_nm=pixel_centers_nm.tolist(),
            pixel_edges_nm=pixel_edges_nm.tolist(),
            detector_counts=detector.counts.tolist(),
            expected_linear_counts=detector.expected_linear_counts.tolist(),
            saturated_mask=[bool(v) for v in detector.saturated_mask.tolist()],
            artifacts=sorted(M2_ARTIFACT_RELATIVE_PATHS),
        )

    def validate(self, run_id: str) -> M2SimulationValidateResponse:
        run_dir = self._run_dir(run_id)
        if not (run_dir / "output").is_dir():
            raise SimulatorNotFoundError(f"M2 simulation run not found: {run_id}")
        try:
            return validate_m2_simulation_artifact(run_dir)
        except SimulatorNotFoundError:
            raise
        except Exception as error:
            raise SimulatorUnavailableError(_sanitize_error(error)) from error

    def artifact(self, run_id: str, name: str) -> Path:
        run_dir = self._run_dir(run_id)
        parts = M2_ARTIFACT_RELATIVE_PATHS.get(name)
        if parts is None:
            raise SimulatorNotFoundError(f"unknown M2 simulator artifact: {name}")
        target = run_dir.joinpath(*parts).resolve()
        if not target.is_relative_to(run_dir) or not target.is_file():
            raise SimulatorNotFoundError(f"artifact not found: {name}")
        return target


service = M2SimulatorService()
