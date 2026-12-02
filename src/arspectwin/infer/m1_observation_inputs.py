"""Minimal immutable native-count packets, deliberately without targets or predictions."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.infer.m1_native_recovery_run import MANIFEST as RECOVERY_MANIFEST
from arspectwin.infer.m1_native_recovery_run import STATE as RECOVERY_STATE
from arspectwin.infer.m1_native_recovery_run import inspect_native_recovery
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_simulation_job import _canonical

MANIFEST = "observations.manifest.json"
ARRAYS = "observations.npz"
ARRAY_KEYS = (
    "pixel_centers_m",
    "pixel_edges_m",
    "observed_counts",
    "sigma_counts",
    "usable_mask",
    "exposure_s",
)


class SourceBinding(StrictModel):
    path: Path
    sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    role: str

    @model_validator(mode="after")
    def absolute_path(self) -> SourceBinding:
        if not self.path.is_absolute():
            raise ValueError("source provenance paths must be absolute")
        return self


class ObservationRecord(StrictModel):
    observation_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    status: Literal["ready", "blocked"]
    source_status: str
    error_message: str | None = None
    source_global_index: int | None = Field(default=None, ge=0)
    source_profile_id: str | None = None
    source_split: str | None = None

    @model_validator(mode="after")
    def explicit_block(self) -> ObservationRecord:
        if (self.status == "blocked") != (self.error_message is not None):
            raise ValueError(
                "blocked observations require an explicit error; ready ones cannot claim one"
            )
        return self


class ObservationPacketManifest(StrictModel):
    schema_version: Literal["1.0.0"]
    packet_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    source_kind: Literal["simulation_development", "software_fixture"]
    wavelength_medium: Literal["air", "vacuum"]
    array_file: Literal["observations.npz"]
    array_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    records: tuple[ObservationRecord, ...] = Field(min_length=1, max_length=1024)
    source_bindings: tuple[SourceBinding, ...]
    truth_policy: Literal["no_targets_expected_spectra_or_estimates_in_packet"]

    @model_validator(mode="after")
    def unique_observations(self) -> ObservationPacketManifest:
        if len({r.observation_id for r in self.records}) != len(self.records):
            raise ValueError("observation identifiers must be unique")
        return self


@dataclass(frozen=True)
class ObservationPacket:
    directory: Path
    manifest: ObservationPacketManifest
    arrays: dict[str, Any]
    manifest_sha256: str


def check_sources(records: list[dict[str, Any]]) -> None:
    for record in records:
        path = Path(record["path"])
        if (
            any(p.is_symlink() for p in (path, *path.parents))
            or file_sha256(path) != record["sha256"]
        ):
            raise ValueError("source hash mismatch: " + record["role"])


def _check_arrays(arrays: dict[str, Any], n: int) -> None:
    if set(arrays) != set(ARRAY_KEYS):
        raise ValueError(
            "native observation array contract rejects truth, predictions or extra fields"
        )
    for name, value in arrays.items():
        if not isinstance(value, np.ndarray) or value.dtype != (
            np.bool_ if name == "usable_mask" else np.float64
        ):
            raise ValueError("native arrays require float64 and an explicit boolean usable_mask")
    x, edges = arrays["pixel_centers_m"], arrays["pixel_edges_m"]
    if (
        x.ndim != 1
        or x.size < 7
        or edges.shape != (x.size + 1,)
        or not np.isfinite(edges).all()
        or edges[0] <= 0
        or np.any(np.diff(edges) <= 0)
        or not np.array_equal(x, 0.5 * (edges[:-1] + edges[1:]))
    ):
        raise ValueError("finite native edges and exact midpoint centers required")
    if any(
        arrays[k].shape != (n, x.size) for k in ("observed_counts", "sigma_counts", "usable_mask")
    ) or arrays["exposure_s"].shape != (n,):
        raise ValueError("native observation row/pixel alignment mismatch")
    # Nonfinite/negative counts, invalid sigma/exposure and blocked slots survive
    # loading. The task reports them per arm instead of silently cleaning inputs.


def load_observation_packet(
    directory: str | Path, *, verify_sources: bool = True
) -> ObservationPacket:
    root = Path(directory).resolve()
    raw = (root / MANIFEST).read_bytes()
    manifest = ObservationPacketManifest.model_validate_json(raw)
    array_path = root / manifest.array_file
    if array_path.is_symlink() or file_sha256(array_path) != manifest.array_sha256:
        raise ValueError("observation array hash mismatch")
    if verify_sources:
        check_sources([r.model_dump(mode="json") for r in manifest.source_bindings])
    with np.load(array_path, allow_pickle=False) as archive:
        if set(archive.files) != set(ARRAY_KEYS):
            raise ValueError("native observation array contract rejects extra arrays")
        arrays = {k: archive[k].copy() for k in ARRAY_KEYS}
    _check_arrays(arrays, len(manifest.records))
    for values in arrays.values():
        values.flags.writeable = False
    return ObservationPacket(root, manifest, arrays, "sha256:" + hashlib.sha256(raw).hexdigest())


def write_observation_packet(
    directory: str | Path,
    *,
    packet_id: str,
    source_kind: Literal["simulation_development", "software_fixture"],
    wavelength_medium: Literal["air", "vacuum"],
    arrays: dict[str, Any],
    records: list[dict[str, Any]],
    source_bindings: list[dict[str, Any]],
) -> Path:
    root = Path(directory).resolve()
    if root.exists():
        raise FileExistsError("refusing to overwrite observation packet")
    _check_arrays(arrays, len(records))
    provisional = dict(
        schema_version="1.0.0",
        packet_id=packet_id,
        source_kind=source_kind,
        wavelength_medium=wavelength_medium,
        array_file=ARRAYS,
        array_sha256="sha256:" + "0" * 64,
        records=records,
        source_bindings=source_bindings,
        truth_policy="no_targets_expected_spectra_or_estimates_in_packet",
    )
    ObservationPacketManifest.model_validate(provisional)
    check_sources(source_bindings)
    frozen_roles = {"native_observation_source", "source_manifest", "source_state"}
    if any(
        root.is_relative_to(Path(r["path"]).resolve().parent)
        for r in source_bindings
        if r["role"] in frozen_roles
    ):
        raise ValueError("observation packet must not be placed inside its input directories")
    root.mkdir(parents=True, exist_ok=False)
    np.savez(root / ARRAYS, **arrays)
    provisional["array_sha256"] = file_sha256(root / ARRAYS)
    manifest = ObservationPacketManifest.model_validate(provisional)
    (root / MANIFEST).write_bytes(_canonical(manifest.model_dump(mode="json")) + b"\n")
    load_observation_packet(root)
    return root


class FrozenObservationExportConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    packet_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    source_recovery_directory: Path
    profile_id: str
    global_indices: tuple[int, ...] = Field(min_length=1, max_length=1024)

    @model_validator(mode="after")
    def unique_nonnegative(self) -> FrozenObservationExportConfig:
        if min(self.global_indices) < 0 or len(set(self.global_indices)) != len(
            self.global_indices
        ):
            raise ValueError("unique nonnegative global indices required")
        return self


def export_frozen_observations(config_path: str | Path, directory: str | Path) -> Path:
    """Select saved native observations without accessing targets/CPU means/fit arrays."""
    path = Path(config_path).resolve()
    config = FrozenObservationExportConfig.model_validate(yaml.safe_load(path.read_bytes()))
    root = (path.parent / config.source_recovery_directory).resolve()
    if not inspect_native_recovery(root)["status"].startswith("completed"):
        raise ValueError("completed frozen source required")
    payload = json.loads((root / RECOVERY_MANIFEST).read_bytes())
    lookup = {
        r["global_sample_index"]: r
        for r in payload["sample_records"]
        if r["arm"] == payload["config"]["fit_arms"][0] and r["profile_id"] == config.profile_id
    }
    if any(i not in lookup for i in config.global_indices):
        raise ValueError("requested index does not belong to instrument profile")
    native = root / "native" / (config.profile_id + ".npz")
    if native.is_symlink() or not native.resolve().is_relative_to(root):
        raise ValueError("native input must stay within frozen source")
    with np.load(native, allow_pickle=False) as source:
        global_indices = source["global_sample_index"]
        positions = [int(np.flatnonzero(global_indices == i)[0]) for i in config.global_indices]
        arrays = dict(
            pixel_centers_m=source["pixel_centers_m"].copy(),
            pixel_edges_m=source["pixel_edges_m"].copy(),
            observed_counts=source["spectra_counts"][positions].copy(),
            sigma_counts=source["sigma_counts"][positions].copy(),
            usable_mask=source["feature_mask"][positions].copy(),
            exposure_s=source["exposure_s"][positions].copy(),
        )
    records = [
        dict(
            observation_id=f"{config.profile_id}-{i}",
            status="ready",
            source_status=lookup[i]["upstream_status"],
            source_global_index=i,
            source_profile_id=config.profile_id,
            source_split=lookup[i]["frozen_split"],
        )
        for i in config.global_indices
    ]
    instrument = next(
        p
        for p in payload["source_bindings"]
        if Path(p["path"]).name
        == {
            "resolution-2048": "generic_silicon_oes_ilsf_0p25nm_v0.1.0.yaml",
            "sampling-4096": "generic_silicon_oes_ilsf_0p10nm_4096px_v0.1.0.yaml",
            "narrow-8192": "generic_silicon_oes_650_950nm_8192px_v0.1.0.yaml",
        }[config.profile_id]
    )
    from arspectwin.instrument import load_general_spectrometer_config

    model = load_general_spectrometer_config(instrument["path"]).model
    if file_sha256(instrument["path"]) != instrument["sha256"]:
        raise ValueError("frozen source instrument configuration hash mismatch")
    sources = [
        dict(path=str(p.resolve()), sha256=file_sha256(p), role=role)
        for p, role in (
            (native, "native_observation_source"),
            (root / RECOVERY_MANIFEST, "source_manifest"),
            (root / RECOVERY_STATE, "source_state"),
            (path, "export_config"),
            (Path(__file__), "observation_adapter"),
            (Path(instrument["path"]), "source_instrument_config"),
        )
    ]
    medium: Literal["air", "vacuum"] = "air" if model.wavelength_medium.value == "air" else "vacuum"
    return write_observation_packet(
        directory,
        packet_id=config.packet_id,
        source_kind="simulation_development",
        wavelength_medium=medium,
        arrays=arrays,
        records=records,
        source_bindings=sources,
    )
