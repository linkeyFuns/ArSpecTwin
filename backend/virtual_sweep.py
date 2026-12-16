"""REST and batch adapters for the authoritative two-axis sweep."""

from __future__ import annotations

import uuid
from hashlib import sha256
from pathlib import Path
from typing import Literal
from zipfile import BadZipFile

from pydantic import Field, model_validator

from arspectwin.common.filesystem import reject_linked_path
from arspectwin.datasets.virtual_experiment_sweep import (
    PhysicalSweepCondition,
    VirtualSweepLeakageReport,
    VirtualSweepRecord,
)
from arspectwin.datasets.virtual_sweep_dataset import (
    VirtualSweepDataset,
    VirtualSweepDatasetManifest,
    VirtualSweepDefinition,
    load_virtual_sweep_dataset,
    load_virtual_sweep_manifest,
    write_virtual_sweep_dataset,
)
from arspectwin.instrument.virtual_twin import VirtualInstrumentConfig
from arspectwin.schemas import StrictModel
from arspectwin.simulate.authoritative_entries import build_virtual_sweep_dataset
from arspectwin.simulate.scientific_spec import NoBoolFloat
from arspectwin.spectra.contract_v2 import SpectrumV2
from backend.m1_simulator import (
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
)
from backend.runs import RUN_ID_PATTERN
from backend.virtual_lab import (
    SWEEP_AXIS_BY_MODEL,
    SweepAxis,
    VirtualCompatibilityCheckRequest,
    VirtualLabService,
    VirtualPhysicsRequest,
)
from backend.virtual_lab_results import CODE_SHA256

SWEEP_ARTIFACTS = ("manifest.json", "dataset.npz")
SWEEP_ARTIFACT_PATH = "/api/scene-lab/virtual/sweeps"


class WorkbenchSweepRequest(StrictModel):
    physics: VirtualPhysicsRequest
    parameter: SweepAxis
    values: tuple[NoBoolFloat, ...] = Field(min_length=2, max_length=8)
    instruments: tuple[VirtualInstrumentConfig, ...] = Field(min_length=1, max_length=4)
    save_artifacts: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def _validate_axes(self) -> WorkbenchSweepRequest:
        if self.physics.scientific_spec is not None or self.physics.save_artifacts:
            raise ValueError("sweeps require a preset source without single-run persistence")
        if SWEEP_AXIS_BY_MODEL.get(self.physics.species_mode) != self.parameter:
            raise ValueError("source preset does not support the requested sweep parameter")
        if len(set(self.values)) != len(self.values):
            raise ValueError("sweep parameter values must be distinct")
        if any(item.kind == "ideal_spectrum" for item in self.instruments):
            raise ValueError("instrument sweep requires a detector configuration")
        return self


class WorkbenchSweepResponse(StrictModel):
    dataset_id: str
    physical_synthesis_count: int
    instrument_config_count: int
    total_observations: int
    records: tuple[VirtualSweepRecord, ...]
    leakage_audit: VirtualSweepLeakageReport
    dataset_sha256: str
    run_id: str | None = None
    artifacts: dict[str, str] = Field(default_factory=dict)
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False


class WorkbenchSweepReplay(StrictModel):
    run_id: str
    archived_dataset_sha256: str
    replayed_dataset_sha256: str
    replay_matched: bool


def _build_sweep(
    service: VirtualLabService, request: WorkbenchSweepRequest, run_id: str | None,
) -> VirtualSweepDataset:
    """Bind each steady source once to the datasets layer's approved sweep operator."""
    base = request.physics.model_dump()
    conditions = tuple(
        PhysicalSweepCondition(
            physical_group_id=f"plasma-{index + 1:02d}", parameters={request.parameter: value},
        )
        for index, value in enumerate(request.values)
    )
    requests = {
        item.physical_group_id: VirtualPhysicsRequest.model_validate({**base, **item.parameters})
        for item in conditions
    }
    for physics in requests.values():
        for config in request.instruments:
            # Same declared science and domain policy as single-run observation.
            compatibility = service.check_compatibility(VirtualCompatibilityCheckRequest(
                physics=physics, instrument=config,
            ))
            if not compatibility.compatible:
                raise SimulatorInvalidRequestError("；".join(compatibility.rejection_reasons))

    spectra: dict[str, SpectrumV2] = {}
    sources: dict[str, str] | None = None
    for group_id, physics in requests.items():
        spectrum, bound_sources = service.synthesize_steady_source(physics)
        spectra[group_id] = spectrum
        if sources is None:
            sources = bound_sources
        elif sources != bound_sources:
            raise SimulatorUnavailableError("物理源表在参数扫描期间发生变化")
    if not sources:
        raise SimulatorUnavailableError("参数扫描缺少物理源表身份")

    def synthesize(item: PhysicalSweepCondition) -> SpectrumV2:
        return spectra[item.physical_group_id]

    digest = sha256(request.model_dump_json(exclude={"save_artifacts"}).encode()).hexdigest()
    definition = VirtualSweepDefinition(
        dataset_id=f"workbench-{digest}", model_id=request.physics.species_mode,
        model_input={
            "workbench_request": request.model_dump(mode="json", exclude={"save_artifacts"}),
            "workbench_run_id": run_id,
        },
        code_sha256=CODE_SHA256, source_sha256_by_role=sources,
        physical_conditions=conditions, instrument_configs=request.instruments,
    )
    return build_virtual_sweep_dataset(definition, synthesize)


def sweep_archive_root(service: VirtualLabService) -> Path:
    return service.runs_root / "virtual_sweeps"


def _archive_dir(service: VirtualLabService, run_id: str) -> Path:
    if not RUN_ID_PATTERN.fullmatch(run_id):
        raise SimulatorInvalidRequestError("参数扫描运行 ID 必须为 12 位十六进制")
    root = sweep_archive_root(service)
    path = root / run_id
    try:
        for segment in (root.parent, root, path):
            reject_linked_path(segment)
        if not path.resolve().is_relative_to(root.resolve()):
            raise ValueError("参数扫描路径超出运行目录")
    except (OSError, ValueError) as error:
        raise SimulatorInvalidRequestError("参数扫描运行路径不可访问") from error
    return path


def run_workbench_sweep(
    service: VirtualLabService, request: WorkbenchSweepRequest,
) -> WorkbenchSweepResponse:
    run_id = uuid.uuid4().hex[:12] if request.save_artifacts else None
    dataset = _build_sweep(service, request, run_id)
    manifest = dataset.manifest
    artifacts = {}
    if run_id is not None and manifest.leakage_audit.passed:
        try:
            write_virtual_sweep_dataset(dataset, _archive_dir(service, run_id))
        except (OSError, ValueError) as error:
            raise SimulatorUnavailableError(f"参数扫描 {run_id} 无法归档") from error
        artifacts = {name: f"{SWEEP_ARTIFACT_PATH}/{run_id}/artifacts/{name}"
                     for name in SWEEP_ARTIFACTS}
    else:
        run_id = None
    return WorkbenchSweepResponse(
        dataset_id=manifest.definition.dataset_id,
        dataset_sha256=manifest.dataset_sha256,
        physical_synthesis_count=len(manifest.definition.physical_conditions),
        instrument_config_count=len(manifest.definition.instrument_configs),
        total_observations=len(manifest.records), records=manifest.records,
        leakage_audit=manifest.leakage_audit, run_id=run_id, artifacts=artifacts,
    )


def _load_archive(
    service: VirtualLabService, run_id: str, *, verify_arrays: bool,
) -> tuple[Path, VirtualSweepDatasetManifest]:
    directory = _archive_dir(service, run_id)
    try:
        payload_path = directory / "dataset.npz"
        reject_linked_path(payload_path)
        if not payload_path.is_file():
            raise FileNotFoundError("参数扫描数组缺失")
        manifest = (load_virtual_sweep_dataset(directory).manifest if verify_arrays
                    else load_virtual_sweep_manifest(directory))
        if manifest.definition.model_input.get("workbench_run_id") != run_id:
            raise ValueError("参数扫描归档与目录的运行身份不一致")
    except FileNotFoundError as error:
        raise SimulatorNotFoundError("未找到参数扫描归档") from error
    except (OSError, ValueError, BadZipFile) as error:
        raise SimulatorUnavailableError("参数扫描归档完整性校验失败") from error
    return directory, manifest


def workbench_sweep_artifact(service: VirtualLabService, run_id: str, name: str) -> Path:
    if name not in SWEEP_ARTIFACTS:
        raise SimulatorNotFoundError("文件不在参数扫描导出清单")
    directory, _ = _load_archive(service, run_id, verify_arrays=name == "dataset.npz")
    return directory / name


def replay_workbench_sweep(service: VirtualLabService, run_id: str) -> WorkbenchSweepReplay:
    _, saved = _load_archive(service, run_id, verify_arrays=True)
    try:
        request = WorkbenchSweepRequest.model_validate(
            saved.definition.model_input["workbench_request"],
        )
    except (KeyError, ValueError) as error:
        raise SimulatorUnavailableError("参数扫描归档请求无法重放") from error
    replayed = _build_sweep(service, request, run_id).manifest
    return WorkbenchSweepReplay(
        run_id=run_id, archived_dataset_sha256=saved.dataset_sha256,
        replayed_dataset_sha256=replayed.dataset_sha256,
        replay_matched=saved.dataset_sha256 == replayed.dataset_sha256,
    )
