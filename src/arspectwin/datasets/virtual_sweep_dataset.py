"""Versioned ragged steady and gated datasets from the virtual instrument sweep."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal
from zipfile import BadZipFile, is_zipfile
from zlib import error as CompressionError

import numpy as np
from numpy.lib.npyio import NpzFile
from pydantic import Field, JsonValue

from arspectwin.atomic_io import replace_with_retry
from arspectwin.common.filesystem import reject_linked_path
from arspectwin.datasets.synthetic_sweep import _arrays_payload_digest
from arspectwin.datasets.virtual_experiment_sweep import (
    FloatArray,
    PhysicalSweepCondition,
    VirtualExperimentSweepResult,
    VirtualSweepLeakageReport,
    VirtualSweepRecord,
    VirtualSweepSynthesis,
    assign_physical_group_splits,
    audit_virtual_sweep_leakage,
    run_two_axis_virtual_sweep,
    virtual_observation_payload_sha256,
)
from arspectwin.instrument.virtual_twin import VirtualInstrumentConfig
from arspectwin.schemas import DatasetRole, StrictModel

_Digest = Annotated[str, Field(pattern=r"^sha256:[0-9a-f]{64}$")]


class VirtualSweepDefinition(StrictModel):
    dataset_id: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,95}$")
    model_id: str = Field(min_length=1)
    model_input: dict[str, JsonValue]
    code_sha256: _Digest
    source_sha256_by_role: dict[str, _Digest] = Field(min_length=1)
    physical_conditions: tuple[PhysicalSweepCondition, ...] = Field(min_length=1)
    instrument_configs: tuple[VirtualInstrumentConfig, ...] = Field(min_length=1)
    instrument_groups: dict[str, str] | None = None
    cohort_role: DatasetRole | None = None
    split_ratios: tuple[float, float, float] = (0.6, 0.2, 0.2)
    split_seed: int = Field(default=20261214, ge=0, strict=True)
    base_noise_seed: int | None = Field(default=None, ge=0, strict=True)
    near_duplicate_rel_tol: float = Field(default=1e-9, ge=0.0, allow_inf_nan=False)


class VirtualSweepDatasetManifest(StrictModel):
    schema_version: Literal["virtual-sweep-dataset/1", "virtual-sweep-dataset/2"] = (
        "virtual-sweep-dataset/2"
    )
    definition: VirtualSweepDefinition
    records: tuple[VirtualSweepRecord, ...] = Field(min_length=1)
    leakage_audit: VirtualSweepLeakageReport
    arrays_sha256: _Digest
    dataset_sha256: _Digest
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False


@dataclass(frozen=True)
class VirtualSweepDataset:
    manifest: VirtualSweepDatasetManifest
    arrays: dict[str, FloatArray]


def _digest_manifest(manifest: VirtualSweepDatasetManifest) -> str:
    record = manifest.model_dump(mode="json", exclude={"dataset_sha256"})
    if manifest.schema_version == "virtual-sweep-dataset/1":
        if (manifest.definition.cohort_role is not None
                or not manifest.leakage_audit.requires_development):
            raise ValueError("virtual sweep dataset version 1 cannot declare a standalone cohort")
        record["definition"].pop("cohort_role")
        record["leakage_audit"].pop("requires_development")
    encoded = json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return f"sha256:{hashlib.sha256(encoded.encode('utf-8')).hexdigest()}"


def _payload(sweep: VirtualExperimentSweepResult) -> dict[str, FloatArray]:
    arrays: dict[str, FloatArray] = {}
    for idx, (wave, expected, sampled, edges) in enumerate(zip(
        sweep.observation_axes_m, sweep.expected_observations, sweep.sampled_observations,
        sweep.time_bin_edges_s, strict=True,
    )):
        arrays[f"{idx}_wavelength_m"] = wave
        arrays[f"{idx}_expected"] = expected
        if sampled is not None:
            arrays[f"{idx}_sampled"] = sampled
        if edges is not None:
            arrays[f"{idx}_time_bin_edges_s"] = edges
    return arrays


def build_virtual_sweep_dataset(
    definition: VirtualSweepDefinition, synthesize: VirtualSweepSynthesis,
) -> VirtualSweepDataset:
    sweep = run_two_axis_virtual_sweep(
        dataset_id=definition.dataset_id, physical_conditions=definition.physical_conditions,
        instrument_configs=definition.instrument_configs,
        synthesize_physical_spectrum=synthesize, split_seed=definition.split_seed,
        split_ratios=definition.split_ratios, base_noise_seed=definition.base_noise_seed,
        instrument_groups=definition.instrument_groups,
        near_duplicate_rel_tol=definition.near_duplicate_rel_tol,
        cohort_role=definition.cohort_role,
    )
    arrays = _payload(sweep)
    manifest = VirtualSweepDatasetManifest(
        definition=definition, records=sweep.records, leakage_audit=sweep.leakage_audit,
        arrays_sha256=_arrays_payload_digest(arrays), dataset_sha256="sha256:" + "0" * 64,
    )
    return VirtualSweepDataset(
        manifest.model_copy(update={"dataset_sha256": _digest_manifest(manifest)}), arrays,
    )


def _validate_arrays(dataset: VirtualSweepDataset) -> None:
    manifest, arrays = dataset.manifest, dataset.arrays
    if _digest_manifest(manifest) != manifest.dataset_sha256:
        raise ValueError("virtual sweep dataset manifest digest mismatch")
    if _arrays_payload_digest(arrays) != manifest.arrays_sha256:
        raise ValueError("virtual sweep dataset array digest mismatch")

    definition = manifest.definition
    groups = tuple(condition.physical_group_id for condition in definition.physical_conditions)
    configs = definition.instrument_configs
    if len(set(groups)) != len(groups) or len({cfg.config_id for cfg in configs}) != len(configs):
        raise ValueError("duplicate virtual sweep group or instrument configuration")
    splits = (
        assign_physical_group_splits(
            groups, split_ratios=definition.split_ratios, split_seed=definition.split_seed,
        ) if definition.cohort_role is None else dict.fromkeys(groups, definition.cohort_role)
    )
    planned = [(condition, cfg) for condition in definition.physical_conditions for cfg in configs]
    if len(planned) != len(manifest.records):
        raise ValueError("virtual sweep is missing planned group/instrument observations")

    keys: set[str] = set()
    configured_groups = definition.instrument_groups
    if configured_groups is not None and (
        set(configured_groups) != {cfg.config_id for cfg in configs}
        or any(not group.strip() for group in configured_groups.values())
    ):
        raise ValueError("invalid virtual sweep instrument group assignments")
    rows = zip(planned, manifest.records, strict=True)
    for idx, ((condition, config), record) in enumerate(rows):
        group_id = condition.physical_group_id
        instrument_group = (configured_groups or {}).get(config.config_id, config.config_id)
        seed = (None if definition.base_noise_seed is None else definition.base_noise_seed + idx)
        if (
            record.record_id != f"{group_id}__{config.config_id}"
            or record.physical_group_id != group_id or record.split != splits[group_id]
            or record.physical_parameters != condition.parameters
            or record.instrument_config_id != config.config_id
            or record.instrument_config_sha256 != config.config_sha256
            or record.instrument_kind != config.kind
            or record.instrument_group_id != instrument_group or record.random_seed != seed
        ):
            raise ValueError("virtual sweep observation record disagrees with its declared plan")

        wave_key, expected_key = f"{idx}_wavelength_m", f"{idx}_expected"
        sampled_key, edges_key = f"{idx}_sampled", f"{idx}_time_bin_edges_s"
        if wave_key not in arrays or expected_key not in arrays:
            raise ValueError("virtual sweep archive is missing an observation array")
        wave, expected = arrays[wave_key], arrays[expected_key]
        sampled, edges = arrays.get(sampled_key), arrays.get(edges_key)
        keys.update((wave_key, expected_key))
        if wave.ndim != 1 or wave.size < 1 or np.any(np.diff(wave) <= 0) or np.any(wave <= 0):
            raise ValueError("invalid virtual sweep wavelength coordinates")
        if edges is None:
            shape = wave.shape
        else:
            if edges.ndim != 1 or edges.size < 2 or np.any(np.diff(edges) <= 0):
                raise ValueError("invalid virtual sweep time-bin edges")
            keys.add(edges_key)
            shape = (wave.size, edges.size - 1)
        if (edges is not None) != (config.kind == "pmt_mcs_time_resolved"):
            raise ValueError("virtual sweep time axis disagrees with instrument kind")
        if expected.shape != shape or (sampled is not None and sampled.shape != shape):
            raise ValueError("virtual sweep observation shape disagrees with native axes")
        sample_digest = None
        if sampled is not None:
            keys.add(sampled_key)
            sample_digest = virtual_observation_payload_sha256(wave, sampled, edges)
        expected_digest = virtual_observation_payload_sha256(wave, expected, edges)
        if (record.expected_payload_sha256 != expected_digest
                or record.sampled_payload_sha256 != sample_digest):
            raise ValueError("virtual sweep observation content digest mismatch")
    if set(arrays) != keys or any(not np.all(np.isfinite(arr)) for arr in arrays.values()):
        raise ValueError("virtual sweep archive contains invalid or unexpected arrays")

    audit = audit_virtual_sweep_leakage(
        manifest.records, near_duplicate_rel_tol=definition.near_duplicate_rel_tol,
        require_development=definition.cohort_role in (None, DatasetRole.DEVELOPMENT),
    )
    if audit != manifest.leakage_audit or not audit.passed:
        raise ValueError("virtual sweep dataset failed the independent leakage audit")


def write_virtual_sweep_dataset(dataset: VirtualSweepDataset, destination: Path) -> Path:
    _validate_arrays(dataset)
    reject_linked_path(destination)
    destination.mkdir(parents=True, exist_ok=False)
    with (destination / "dataset.npz").open("xb") as handle:
        np.savez(handle, **dataset.arrays)  # type: ignore[arg-type]
    temporary = destination / "manifest.tmp.json"
    temporary.write_text(dataset.manifest.model_dump_json(indent=2) + "\n", encoding="utf-8")
    replace_with_retry(temporary, destination / "manifest.json")
    return destination


def load_virtual_sweep_manifest(directory: Path) -> VirtualSweepDatasetManifest:
    """Read and verify the manifest without loading the observation arrays."""
    manifest_path = directory / "manifest.json"
    reject_linked_path(manifest_path)
    manifest = VirtualSweepDatasetManifest.model_validate_json(manifest_path.read_bytes())
    if _digest_manifest(manifest) != manifest.dataset_sha256:
        raise ValueError("virtual sweep dataset manifest digest mismatch")
    return manifest


def load_virtual_sweep_dataset(directory: Path) -> VirtualSweepDataset:
    manifest = load_virtual_sweep_manifest(directory)
    npz_path = directory / "dataset.npz"
    reject_linked_path(npz_path)
    try:
        with npz_path.open("rb") as handle:
            if not is_zipfile(handle):
                raise ValueError("virtual sweep array payload must be an NPZ archive")
            handle.seek(0)
            data = np.load(handle, allow_pickle=False)
            if not isinstance(data, NpzFile):
                raise ValueError("virtual sweep array payload must be an NPZ archive")
            with data:
                arrays = {key: data[key] for key in data.files}
    except (BadZipFile, CompressionError, EOFError, KeyError, RuntimeError) as error:
        raise ValueError("virtual sweep NPZ archive is unreadable") from error
    if any(
        not isinstance(array, np.ndarray) or array.dtype.kind not in "fiu"
        for array in arrays.values()
    ):
        raise ValueError("virtual sweep NPZ entries must contain real numerical arrays")
    dataset = VirtualSweepDataset(manifest, arrays)
    _validate_arrays(dataset)
    for array in arrays.values():
        array.setflags(write=False)
    return dataset


def verify_virtual_sweep_replay(directory: Path, synthesize: VirtualSweepSynthesis) -> str:
    saved = load_virtual_sweep_dataset(directory)
    replay = build_virtual_sweep_dataset(saved.manifest.definition, synthesize)
    if replay.manifest.dataset_sha256 != saved.manifest.dataset_sha256:
        raise ValueError("virtual sweep deterministic replay digest mismatch")
    return saved.manifest.dataset_sha256
