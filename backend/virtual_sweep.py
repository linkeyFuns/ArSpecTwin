"""REST and batch adapters for the authoritative two-axis virtual experiment sweep (V09.1-D)."""

from __future__ import annotations

import uuid
from hashlib import sha256
from pathlib import Path
from typing import Literal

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
from arspectwin.schemas import StrictModel, numeric_schema_bounds
from arspectwin.simulate.authoritative_entries import build_virtual_sweep_dataset
from arspectwin.simulate.capability_registry import evaluate_scientific_compatibility
from arspectwin.simulate.scientific_spec import (
    PHYSICAL_QUANTITY_DICTIONARY,
    VACUUM_CONTINUUM_DENSITY_REQUIRED,
    BoltzmannNeutralGasPopulationSpec,
    BoltzmannUpperColumnPopulationSpec,
    MolecularRotationalBoltzmannSpec,
    NoBoolFloat,
    NumericalSynthesisOptions,
    PrescribedArN2SuperpositionSpec,
    ReducedCRSteadyPopulationSpec,
    ScientificModelSpec,
    requires_positive_continuum_density,
)
from arspectwin.simulate.species_contract import SpeciesIndependentPopulationSpec
from arspectwin.spectra.contract_v2 import SpectrumV2
from backend.errors import (
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
)
from backend.runs import RUN_ID_PATTERN
from backend.virtual_lab import (
    SWEEP_AXIS_BY_MODEL,
    ScientificCompatibilityRequest,
    VirtualLabService,
    VirtualPhysicsRequest,
)
from backend.virtual_lab_results import CODE_SHA256

SWEEP_ARTIFACTS = ("manifest.json", "dataset.npz")
SWEEP_ARTIFACT_PATH = "/api/scene-lab/virtual/sweeps"

ExtendedSweepAxis = Literal[
    "excitation_temperature_eV",
    "gas_temperature_K",
    "ar_ii_to_ar_i_upper_column_ratio",
    "ar_ii_to_ar_i_density_ratio",
    "n2_rotational_temperature_K",
    "electron_temperature_eV",
    "electron_density_m3",
]


_SweepSection = Literal["population_model", "radiation_structure"]
_SweepBinding = tuple[_SweepSection, str]


class WorkbenchSweepAxis(StrictModel):
    parameter: ExtendedSweepAxis
    field_path: str
    unit: str
    definition: str
    current_value: float | None
    minimum: float | None = None
    maximum: float | None = None
    exclusive_minimum: bool = False
    exclusive_maximum: bool = False


def _sweep_bindings(spec: ScientificModelSpec) -> dict[ExtendedSweepAxis, _SweepBinding]:
    if spec.temporal_regime != "steady_state":
        return {}
    pop = spec.population_model
    radiation = spec.radiation_structure
    bindings: dict[ExtendedSweepAxis, _SweepBinding] = {}
    if isinstance(pop, (BoltzmannUpperColumnPopulationSpec, BoltzmannNeutralGasPopulationSpec)):
        bindings["excitation_temperature_eV"] = ("population_model", "excitation_temperature_eV")
        if "Ar II" in spec.species_composition.species:
            abundance_field: ExtendedSweepAxis = (
                "ar_ii_to_ar_i_upper_column_ratio"
                if isinstance(pop, BoltzmannUpperColumnPopulationSpec)
                else "ar_ii_to_ar_i_density_ratio"
            )
            bindings[abundance_field] = ("population_model", abundance_field)
    if isinstance(pop, SpeciesIndependentPopulationSpec):
        boltzmann_components = [
            component for component in pop.components
            if component.kind in ("boltzmann_upper_column", "boltzmann_partition")
        ]
        if len(boltzmann_components) == len(pop.components):
            bindings["excitation_temperature_eV"] = (
                "population_model", "components_excitation_temperature_eV",
            )
    if isinstance(pop, MolecularRotationalBoltzmannSpec):
        bindings["n2_rotational_temperature_K"] = ("population_model", "rotational_temperature_K")
    if isinstance(pop, PrescribedArN2SuperpositionSpec):
        bindings["n2_rotational_temperature_K"] = (
            "population_model", "n2_rotational_temperature_K",
        )
    if radiation.broadening_mode in ("doppler_gas_temperature", "physical_plasma"):
        bindings["gas_temperature_K"] = ("radiation_structure", "gas_temperature_K")
    if radiation.uses_electron_inputs and isinstance(
        pop,
        (BoltzmannUpperColumnPopulationSpec, BoltzmannNeutralGasPopulationSpec,
         SpeciesIndependentPopulationSpec),
    ):
        bindings["electron_temperature_eV"] = ("radiation_structure", "electron_temperature_eV")
        bindings["electron_density_m3"] = ("radiation_structure", "electron_density_m3")
    if isinstance(pop, ReducedCRSteadyPopulationSpec):
        bindings["electron_density_m3"] = ("population_model", "electron_density_m3")
        if pop.eedf_model == "maxwellian":
            bindings["electron_temperature_eV"] = ("population_model", "electron_temperature_eV")
    return bindings


def _composition_axis_restriction(
    spec: ScientificModelSpec, parameter: ExtendedSweepAxis,
) -> str | None:
    pop = spec.population_model
    if not isinstance(pop, BoltzmannNeutralGasPopulationSpec):
        return None
    if parameter == "ar_ii_to_ar_i_density_ratio" and pop.total_argon_density_m3 is not None:
        return "声明总氩密度时，Ar II 丰度受粒子数账本约束，不能独立扫描"
    if pop.charge_balance_mode == "require_quasineutral_argon_only" and parameter in (
        "ar_ii_to_ar_i_density_ratio", "electron_density_m3",
    ):
        return "强制准中性时，Ar II 丰度与电子密度必须一致，不能独立扫描"
    return None


def workbench_sweep_axes(spec: ScientificModelSpec) -> tuple[WorkbenchSweepAxis, ...]:
    """Expose the same axis bindings and numeric field bounds used by the sweep executor."""
    compatibility = evaluate_scientific_compatibility(spec)
    bindings = _sweep_bindings(spec)
    if not compatibility.compatible:
        # A density scan may replace zero at every point when all fixed inputs are valid.
        if compatibility.rejection_reasons != (VACUUM_CONTINUUM_DENSITY_REQUIRED,):
            return ()
        density = bindings.get("electron_density_m3")
        if density is None:
            return ()
        bindings = {"electron_density_m3": density}
    quantities = {entry.field_name: entry for entry in PHYSICAL_QUANTITY_DICTIONARY}
    axes: list[WorkbenchSweepAxis] = []
    for parameter, (section, field) in bindings.items():
        if _composition_axis_restriction(spec, parameter) is not None:
            continue
        group = spec.population_model if section == "population_model" else spec.radiation_structure
        if field == "components_excitation_temperature_eV":
            assert isinstance(group, SpeciesIndependentPopulationSpec)
            first = group.components[0]
            limits = numeric_schema_bounds(
                type(first).model_json_schema()["properties"]["excitation_temperature_eV"]
            )
            values = {
                float(component.excitation_temperature_eV)
                for component in group.components
                if hasattr(component, "excitation_temperature_eV")
            }
            current_value = next(iter(values)) if len(values) == 1 else None
        else:
            limits = numeric_schema_bounds(type(group).model_json_schema()["properties"][field])
            current_value = (
                group.resolved_ar_ii_density_ratio()
                if parameter == "ar_ii_to_ar_i_density_ratio"
                and isinstance(group, BoltzmannNeutralGasPopulationSpec)
                else getattr(group, field)
            )
        if (section, field) == ("radiation_structure", "electron_density_m3") and (
            requires_positive_continuum_density(
                spec.spectral_representation.wavelength_medium,
                spec.radiation_structure.include_continuum,
            )
        ):
            limits.pop("minimum", None)
            limits["exclusiveMinimum"] = 0.0
        quantity = quantities[parameter]
        axes.append(WorkbenchSweepAxis(
            parameter=parameter,
            field_path=f"{section}.{field}",
            unit=quantity.unit,
            definition=quantity.definition,
            current_value=current_value,
            minimum=limits.get("minimum", limits.get("exclusiveMinimum")),
            maximum=limits.get("maximum", limits.get("exclusiveMaximum")),
            exclusive_minimum="exclusiveMinimum" in limits,
            exclusive_maximum="exclusiveMaximum" in limits,
        ))
    return tuple(axes)


def _apply_sweep_parameter_to_spec(
    base: ScientificModelSpec,
    parameter: ExtendedSweepAxis,
    value: float,
) -> ScientificModelSpec:
    binding = _sweep_bindings(base).get(parameter)
    if binding is None:
        raise ValueError(f"unsupported sweep parameter {parameter!r} for this scientific model")
    section, field = binding
    payload = base.model_dump()
    if section == "population_model" and field == "components_excitation_temperature_eV":
        for component in payload["population_model"]["components"]:
            if component.get("kind") not in ("boltzmann_upper_column", "boltzmann_partition"):
                raise ValueError("excitation_temperature_eV sweep requires Boltzmann components")
            component["excitation_temperature_eV"] = value
        return ScientificModelSpec.model_validate(payload)
    payload[section][field] = value
    if parameter == "ar_ii_to_ar_i_density_ratio":
        payload[section]["single_ionization_fraction"] = None
    return ScientificModelSpec.model_validate(payload)


class WorkbenchSweepRequest(StrictModel):
    scientific_spec: ScientificModelSpec | None = None
    physics: VirtualPhysicsRequest | None = None
    numerical_options: NumericalSynthesisOptions | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    parameter: ExtendedSweepAxis
    values: tuple[NoBoolFloat, ...] = Field(min_length=2, max_length=8)
    instruments: tuple[VirtualInstrumentConfig, ...] = Field(min_length=1, max_length=4)
    save_artifacts: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def _validate_axes(self) -> WorkbenchSweepRequest:
        if (self.scientific_spec is None) == (self.physics is None):
            raise ValueError("provide exactly one of scientific_spec or legacy physics")
        if self.physics is not None:
            if self.numerical_options is not None:
                raise ValueError("numerical_options requires a scientific_spec sweep")
            if self.physics.scientific_spec is not None or self.physics.save_artifacts:
                raise ValueError("sweeps require a preset source without single-run persistence")
            if SWEEP_AXIS_BY_MODEL.get(self.physics.species_mode) != self.parameter:
                raise ValueError("source preset does not support the requested sweep parameter")
        if self.scientific_spec is not None:
            if self.scientific_spec.temporal_regime != "steady_state":
                raise ValueError(
                    "workbench steady sweep requires a steady_state ScientificModelSpec"
                )
            for value in self.values:
                _apply_sweep_parameter_to_spec(self.scientific_spec, self.parameter, value)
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
    *, replaying_archive: bool = False,
) -> VirtualSweepDataset:
    """Bind each steady source once to the datasets layer's approved sweep operator."""
    conditions = tuple(
        PhysicalSweepCondition(
            physical_group_id=f"plasma-{index + 1:02d}", parameters={request.parameter: value},
        )
        for index, value in enumerate(request.values)
    )
    if request.scientific_spec is not None:
        base_spec = request.scientific_spec
        specs_by_group = {
            item.physical_group_id: _apply_sweep_parameter_to_spec(
                base_spec, request.parameter, float(item.parameters[request.parameter])
            )
            for item in conditions
        }
        model_id = base_spec.inferred_preset_id()
    else:
        assert request.physics is not None
        base = request.physics.model_dump()
        specs_by_group = {
            item.physical_group_id: VirtualPhysicsRequest.model_validate(
                {**base, **item.parameters}
            ).resolve_scientific_spec()
            for item in conditions
        }
        model_id = request.physics.species_mode

    for spec in specs_by_group.values():
        for config in request.instruments:
            compatibility = service.check_spec_compatibility(
                ScientificCompatibilityRequest(
                    scientific_spec=spec, instrument=config,
                    numerical_options=request.numerical_options,
                ),
                replaying_archive=replaying_archive,
            )
            if not compatibility.compatible:
                raise SimulatorInvalidRequestError("；".join(compatibility.rejection_reasons))

    spectra: dict[str, SpectrumV2] = {}
    sources: dict[str, str] | None = None
    for group_id, spec in specs_by_group.items():
        spectrum, bound_sources = service.synthesize_steady_spec(spec, request.numerical_options)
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
        dataset_id=f"workbench-{digest}", model_id=model_id,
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
    if request.scientific_spec is not None:
        reason = _composition_axis_restriction(request.scientific_spec, request.parameter)
        if reason is not None:
            raise SimulatorInvalidRequestError(reason)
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
    except (OSError, ValueError) as error:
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
    replayed = _build_sweep(service, request, run_id, replaying_archive=True).manifest
    return WorkbenchSweepReplay(
        run_id=run_id, archived_dataset_sha256=saved.dataset_sha256,
        replayed_dataset_sha256=replayed.dataset_sha256,
        replay_matched=saved.dataset_sha256 == replayed.dataset_sha256,
    )
