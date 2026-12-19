"""Core repository for SHA-256 verified M2 Ar I 15-state public data & steady CR sources (V09.1-D).

Sunk from ``backend/m2_simulator.py`` into L2/L6 ``arspectwin.simulate`` so active
services (``backend/virtual_lab.py``), transient CR providers, and batch scripts never
import legacy M2 simulator HTTP service code.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from pathlib import Path
from threading import RLock
from typing import Literal

from arspectwin.atomic import LoadedAtomicSnapshot, file_sha256, load_atomic_snapshot
from arspectwin.atomic.io import normalize_sha256, parse_yaml_mapping, read_verified_bytes
from arspectwin.atomic.lxcat import (
    LXCatCrossSectionProcess,
    MappedGroundExcitation,
    map_ground_excitation_to_atomic_levels,
    parse_lxcat_cross_sections,
)
from arspectwin.kinetics.eedf_reverse import EnergyGapConvention
from arspectwin.kinetics.electron_average import EnergyProbabilityDensity
from arspectwin.kinetics.mixing_4s import Mapped4sMixing, map_4s_mixing, read_mixing_export
from arspectwin.kinetics.ngfsrdw_stepwise import (
    MappedStepwiseCrossSection,
    OnsetPolicy,
    map_ngfsrdw_processes,
)
from arspectwin.kinetics.resonance_4s import extract_resonance_snapshot
from arspectwin.schemas import AtomicSnapshot, WavelengthMedium
from arspectwin.simulate.m2_forward import (
    M2EEDFSourceInput,
    M2EEDFSourceResult,
    M2SourceInput,
    M2SourceResult,
)
from arspectwin.simulate.scene import (
    SceneSource,
    SceneSpectrum,
    SourceSynthesisSpec,
    m2_scene_sources,
    synthesize_scene,
)
from arspectwin.spectra.photon_energy import (
    LEGACY_PHOTON_ENERGY_CONVENTION,
    PhotonEnergyConvention,
)

DEFAULT_M2_ATOMIC_SNAPSHOT_REL = (
    Path("reports") / "m2_radiative_coverage_20261021_v0.1.0" / "candidate-atomic.yaml"
)
DEFAULT_NIST_RAW_REL = Path("data") / "raw" / "nist_asd_ArI_nist_export_20260911.txt"
DEFAULT_PUECH_RAW_REL = Path("data") / "raw" / "lxcat_puech_ar_complete_20260911.txt"
DEFAULT_PUECH_MANIFEST_REL = Path("data") / "manifests" / "lxcat_puech_ar_complete_20260911.yaml"
DEFAULT_STEPWISE_MANIFEST_REL = (
    Path("data") / "manifests" / "ar_i_ngfsrdw_stage157_v0.2.0.yaml"
)
DEFAULT_MIXING_MANIFEST_REL = (
    Path("data") / "manifests" / "ar_i_4s_mixing_stage158_v0.2.0.yaml"
)


class M2PublicSourceUnavailableError(RuntimeError):
    """Raised when required local M2 public data files are missing or fail SHA-256 verification."""


@dataclass(frozen=True)
class M2PublicSourceBinding:
    """Repo-relative file path and SHA-256 identity for one M2 public database file."""

    role: str
    path: str
    sha256: str


@dataclass(frozen=True)
class M2PublicSourcePaths:
    """File paths for the 15-state Ar I M2 public atomic/cross-section database."""

    project_root: Path
    atomic_snapshot: Path
    nist_raw: Path
    puech_raw: Path
    stepwise_manifest: Path
    mixing_manifest: Path
    puech_manifest: Path

    @classmethod
    def from_project_root(cls, project_root: Path) -> M2PublicSourcePaths:
        return cls(
            project_root=project_root,
            atomic_snapshot=project_root / DEFAULT_M2_ATOMIC_SNAPSHOT_REL,
            nist_raw=project_root / DEFAULT_NIST_RAW_REL,
            puech_raw=project_root / DEFAULT_PUECH_RAW_REL,
            stepwise_manifest=project_root / DEFAULT_STEPWISE_MANIFEST_REL,
            mixing_manifest=project_root / DEFAULT_MIXING_MANIFEST_REL,
            puech_manifest=project_root / DEFAULT_PUECH_MANIFEST_REL,
        )


@dataclass(frozen=True)
class LoadedM2PublicInputs:
    """Verified, mapped 15-state Ar I atomic + LXCat cross-section inputs."""

    fingerprint: tuple[tuple[str, str], ...]
    atomic_loaded: LoadedAtomicSnapshot
    resonance: AtomicSnapshot
    resonance_1s4_id: str
    resonance_1s2_id: str
    ground_mapped: tuple[MappedGroundExcitation, ...]
    stepwise_mapped: tuple[MappedStepwiseCrossSection, ...]
    mixing_mapped: tuple[Mapped4sMixing, ...]
    source_bindings: tuple[M2PublicSourceBinding, ...]


def _rel_display(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.name


def parse_lxcat_manifest_files(
    manifest_path: Path, root: Path, *, content: bytes | None = None
) -> list[tuple[Path, str, int]]:
    """Parse an LXCat manifest YAML and verify all referenced paths stay inside root."""
    payload = parse_yaml_mapping(
        manifest_path.read_bytes() if content is None else content,
        _rel_display(manifest_path, root),
    )
    if not isinstance(payload.get("files"), list):
        raise ValueError(
            f"invalid LXCat manifest structure: {_rel_display(manifest_path, root)}"
        )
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


class M2PublicSourceRepository:
    """Thread-safe, SHA-256-verified loader and source synthesizer for M2 Ar I 15-state CR."""

    def __init__(self, paths: M2PublicSourcePaths) -> None:
        self._paths = paths
        self._lock = RLock()
        self._cache: LoadedM2PublicInputs | None = None

    @classmethod
    def for_project_root(cls, project_root: Path) -> M2PublicSourceRepository:
        return cls(M2PublicSourcePaths.from_project_root(project_root))

    @property
    def paths(self) -> M2PublicSourcePaths:
        return self._paths

    def missing_paths(self) -> list[str]:
        root = self._paths.project_root
        required = (
            self._paths.atomic_snapshot,
            self._paths.nist_raw,
            self._paths.puech_raw,
            self._paths.stepwise_manifest,
            self._paths.mixing_manifest,
        )
        missing = [_rel_display(path, root) for path in required if not path.is_file()]
        for manifest in (self._paths.stepwise_manifest, self._paths.mixing_manifest):
            if manifest.is_file():
                try:
                    for raw_path, _, _ in parse_lxcat_manifest_files(manifest, root):
                        if not raw_path.is_file():
                            missing.append(_rel_display(raw_path, root))
                except Exception:
                    pass
        return missing

    def source_availability(self) -> tuple[bool, bool]:
        """Return (maxwellian_available, eedf_available) without running a kinetics solve."""
        available = not self.missing_paths()
        return available, available and self._paths.puech_manifest.is_file()

    def load_public_inputs(self) -> LoadedM2PublicInputs:
        missing = self.missing_paths()
        if missing:
            raise M2PublicSourceUnavailableError(
                "missing required M2 public database files: " + ", ".join(missing)
            )
        root = self._paths.project_root
        stepwise_bytes, stepwise_hash = read_verified_bytes(self._paths.stepwise_manifest, None)
        mixing_bytes, mixing_hash = read_verified_bytes(self._paths.mixing_manifest, None)
        puech_bytes, puech_hash = read_verified_bytes(self._paths.puech_raw, None)
        stepwise_entries = parse_lxcat_manifest_files(
            self._paths.stepwise_manifest, root, content=stepwise_bytes
        )
        mixing_entries = parse_lxcat_manifest_files(
            self._paths.mixing_manifest, root, content=mixing_bytes
        )
        atomic_hash = file_sha256(self._paths.atomic_snapshot)

        bindings: list[M2PublicSourceBinding] = [
            M2PublicSourceBinding(
                role="atomic_29line_snapshot",
                path=_rel_display(self._paths.atomic_snapshot, root),
                sha256=atomic_hash,
            ),
            M2PublicSourceBinding(
                role="nist_raw_resonance",
                path=_rel_display(self._paths.nist_raw, root),
                sha256=file_sha256(self._paths.nist_raw),
            ),
            M2PublicSourceBinding(
                role="lxcat_puech_ground",
                path=_rel_display(self._paths.puech_raw, root),
                sha256=puech_hash,
            ),
            M2PublicSourceBinding(
                role="lxcat_ngfsrdw_stepwise_manifest",
                path=_rel_display(self._paths.stepwise_manifest, root),
                sha256=stepwise_hash,
            ),
            M2PublicSourceBinding(
                role="lxcat_ngfsrdw_mixing_manifest",
                path=_rel_display(self._paths.mixing_manifest, root),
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
                    raise M2PublicSourceUnavailableError(
                        f"SHA-256 mismatch for {_rel_display(raw_path, root)}: "
                        "manifest binding failed"
                    )
                cross_sections[raw_path] = content
                bindings.append(
                    M2PublicSourceBinding(
                        role=role, path=_rel_display(raw_path, root), sha256=actual_sha
                    )
                )

        fingerprint = tuple((b.path, b.sha256) for b in bindings)
        with self._lock:
            if self._cache is not None and self._cache.fingerprint == fingerprint:
                return self._cache

            atomic_loaded = load_atomic_snapshot(
                self._paths.atomic_snapshot, expected_sha256=atomic_hash
            )
            atomic = atomic_loaded.snapshot
            resonance = extract_resonance_snapshot(self._paths.nist_raw, atomic)

            levels_by_id = {lvl.level_id: lvl for lvl in atomic.levels}
            res_upper_ids = sorted(
                (t.upper_level_id for t in resonance.transitions),
                key=lambda lid: levels_by_id[lid].energy_eV,
            )
            if len(res_upper_ids) != 2:
                raise M2PublicSourceUnavailableError(
                    "expected exactly 2 resonance 4s states (1s4, 1s2)"
                )
            resonance_1s4_id, resonance_1s2_id = res_upper_ids

            puech_dataset = parse_lxcat_cross_sections(puech_bytes.decode("utf-8"))
            ground_mapped = map_ground_excitation_to_atomic_levels(
                puech_dataset, atomic, tolerance_eV=0.01
            )
            if len(ground_mapped) != 14:
                raise M2PublicSourceUnavailableError(
                    f"expected 14 mapped Puech ground excitations, got {len(ground_mapped)}"
                )

            stepwise_processes: list[LXCatCrossSectionProcess] = []
            for raw_path, _, expected_count in stepwise_entries:
                ds = parse_lxcat_cross_sections(cross_sections[raw_path].decode("utf-8"))
                if expected_count and len(ds.processes) != expected_count:
                    raise M2PublicSourceUnavailableError(
                        f"unexpected process count in {_rel_display(raw_path, root)}"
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
                    raise M2PublicSourceUnavailableError(
                        f"unexpected mixing process count in {_rel_display(raw_path, root)}"
                    )
                mixing_processes.extend(ds.processes)
            mixing_mapped = tuple(
                item
                for item in map_4s_mixing(tuple(mixing_processes), atomic)
                if item.threshold_interval_supported
            )

            loaded = LoadedM2PublicInputs(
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

    def load_verified_eedf_inputs(self) -> tuple[LoadedM2PublicInputs, M2PublicSourceBinding]:
        root = self._paths.project_root
        inputs = self.load_public_inputs()
        try:
            manifest_bytes, manifest_hash = read_verified_bytes(self._paths.puech_manifest, None)
            manifest = parse_yaml_mapping(manifest_bytes, "Puech source manifest")
            expected_digest = normalize_sha256(manifest["raw_artifact"]["sha256"])
        except Exception as error:
            raise M2PublicSourceUnavailableError(str(error)) from error
        ground_binding = next(
            binding for binding in inputs.source_bindings if binding.role == "lxcat_puech_ground"
        )
        if ground_binding.sha256 != expected_digest:
            raise M2PublicSourceUnavailableError(
                f"SHA-256 mismatch for {ground_binding.path}: manifest binding failed"
            )
        manifest_binding = M2PublicSourceBinding(
            role="lxcat_puech_ground_manifest",
            path=_rel_display(self._paths.puech_manifest, root),
            sha256=manifest_hash,
        )
        return inputs, manifest_binding

    def synthesize_maxwellian_source(
        self,
        *,
        electron_temperature_eV: float,
        electron_density_m3: float,
        neutral_argon_density_m3: float,
        beta_1s4: float,
        beta_1s2: float,
        onset_policy: OnsetPolicy,
        source_bounds_m: tuple[float, float],
        sampling_fwhm_m: float,
        line_of_sight_m: float,
        gaussian_sigma_pm: float,
        lorentz_hwhm_pm: float,
        wavelength_medium: Literal[
            WavelengthMedium.AIR, WavelengthMedium.VACUUM
        ] = WavelengthMedium.VACUUM,
        photon_energy_convention: PhotonEnergyConvention = LEGACY_PHOTON_ENERGY_CONVENTION,
        source_grid_points: int = 2001,
    ) -> SceneSpectrum[M2SourceResult]:
        loaded = self.load_public_inputs()
        source = M2SourceInput(
            atomic=loaded.atomic_loaded.snapshot,
            resonance=loaded.resonance,
            resonance_1s4_id=loaded.resonance_1s4_id,
            resonance_1s2_id=loaded.resonance_1s2_id,
            ground_mapped=loaded.ground_mapped,
            stepwise_mapped=loaded.stepwise_mapped,
            mixing_mapped=loaded.mixing_mapped,
            electron_temperature_eV=electron_temperature_eV,
            electron_density_m3=electron_density_m3,
            neutral_argon_density_m3=neutral_argon_density_m3,
            line_of_sight_m=line_of_sight_m,
            beta_1s4=beta_1s4,
            beta_1s2=beta_1s2,
            onset_policy=onset_policy,
            wavelength_medium=wavelength_medium,
            source_bounds_m=source_bounds_m,
            sampling_fwhm_m=sampling_fwhm_m,
            intrinsic_gaussian_sigma_pm=gaussian_sigma_pm,
            intrinsic_lorentz_hwhm_pm=lorentz_hwhm_pm,
            photon_energy_convention=photon_energy_convention,
            source_grid_points=source_grid_points,
        )
        spec = SourceSynthesisSpec(
            run_id=uuid.uuid4().hex[:12],
            wavelength_medium=wavelength_medium,
            transfer="optically_thin",
            evidence="simulation_assumption_only",
            sources=m2_scene_sources(
                source,
                extra_sources=tuple(
                    SceneSource(role=f"{entry.role}:{entry.path}", sha256=entry.sha256)
                    for entry in loaded.source_bindings
                ),
            ),
        )
        return synthesize_scene(spec, source)

    def synthesize_eedf_source(
        self,
        *,
        distribution: EnergyProbabilityDensity,
        energy_gap_convention: EnergyGapConvention,
        electron_density_m3: float,
        neutral_argon_density_m3: float,
        beta_1s4: float,
        beta_1s2: float,
        source_bounds_m: tuple[float, float],
        sampling_fwhm_m: float,
        line_of_sight_m: float,
        gaussian_sigma_pm: float,
        lorentz_hwhm_pm: float,
        wavelength_medium: Literal[
            WavelengthMedium.AIR, WavelengthMedium.VACUUM
        ] = WavelengthMedium.VACUUM,
        photon_energy_convention: PhotonEnergyConvention = LEGACY_PHOTON_ENERGY_CONVENTION,
        source_grid_points: int = 2001,
    ) -> SceneSpectrum[M2EEDFSourceResult]:
        loaded, manifest_binding = self.load_verified_eedf_inputs()
        source = M2EEDFSourceInput(
            atomic=loaded.atomic_loaded.snapshot,
            resonance=loaded.resonance,
            resonance_1s4_id=loaded.resonance_1s4_id,
            resonance_1s2_id=loaded.resonance_1s2_id,
            ground_mapped=loaded.ground_mapped,
            stepwise_mapped=loaded.stepwise_mapped,
            mixing_mapped=loaded.mixing_mapped,
            distribution=distribution,
            energy_gap_convention=energy_gap_convention,
            electron_density_m3=electron_density_m3,
            neutral_argon_density_m3=neutral_argon_density_m3,
            line_of_sight_m=line_of_sight_m,
            beta_1s4=beta_1s4,
            beta_1s2=beta_1s2,
            wavelength_medium=wavelength_medium,
            source_bounds_m=source_bounds_m,
            sampling_fwhm_m=sampling_fwhm_m,
            intrinsic_gaussian_sigma_pm=gaussian_sigma_pm,
            intrinsic_lorentz_hwhm_pm=lorentz_hwhm_pm,
            photon_energy_convention=photon_energy_convention,
            source_grid_points=source_grid_points,
        )
        spec = SourceSynthesisSpec(
            run_id=uuid.uuid4().hex[:12],
            wavelength_medium=wavelength_medium,
            transfer="optically_thin",
            evidence="simulation_assumption_only",
            sources=m2_scene_sources(
                source,
                extra_sources=tuple(
                    SceneSource(role=f"{entry.role}:{entry.path}", sha256=entry.sha256)
                    for entry in (*loaded.source_bindings, manifest_binding)
                ),
            ),
        )
        return synthesize_scene(spec, source)
