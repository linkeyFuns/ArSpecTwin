"""Unified executable scientific task registry (V09.1-C).

Defines ``ScientificTaskDefinition`` as the single authoritative metadata + executable
binding contract shared across Python core use cases, REST API routes, CLI commands,
and batch workflows. ``authoritative_entries.AUTHORITATIVE_TASK_ENTRIES`` and
``backend.workbench_operations.WORKBENCH_OPERATIONS`` both derive from and validate
against this registry so two registries can never diverge.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from arspectwin.datasets.virtual_experiment_sweep import run_two_axis_virtual_sweep
from arspectwin.datasets.virtual_sweep_dataset import build_virtual_sweep_dataset
from arspectwin.infer.bounded_fit import fit_bounded_wls
from arspectwin.infer.line_identification import identify_spectral_peaks
from arspectwin.infer.molecular_recovery import run_n2_rotational_temperature_recovery
from arspectwin.infer.scene_recovery import run_synthetic_recovery_closed_loop
from arspectwin.infer.unified_problem import solve_inference_problem
from arspectwin.kinetics.eedf_network import solve_eedf_cr_network, solve_tabulated_eedf_cr
from arspectwin.kinetics.temperature_rate_bundle import average_maxwellian_ground_rates
from arspectwin.kinetics.transient_cr import solve_transient_cr
from arspectwin.simulate.coupled_cr_experiment import evaluate_coupled_cr_experiment
from arspectwin.simulate.coupled_cr_joint import compare_joint_and_single_diagnosis
from arspectwin.simulate.coupled_cr_sensitivity import analyze_coupled_cr_sensitivity
from arspectwin.simulate.coupled_cr_validation import run_validation_benchmark_suite
from arspectwin.simulate.layer_contracts import build_five_part_identity
from arspectwin.simulate.multispecies_scene import synthesize_ar_n2_mixed_scene
from arspectwin.simulate.scene import (
    execute_scene,
    synthesize_scene,
    synthesize_vacuum_plasma_spectra,
)
from arspectwin.simulate.species_recovery import recover_species_boltzmann_component
from arspectwin.simulate.synthetic_line_fit import fit_synthetic_line
from arspectwin.simulate.virtual_observation import (
    observe_steady_spectrum_with_virtual_instrument,
    observe_transient_solution_with_virtual_instrument,
)
from arspectwin.spectra.molecular_n2_reference import synthesize_n2_sps_triplet_reference
from arspectwin.spectra.molecular_n2_sps import synthesize_n2_sps_spectrum

ScientificDomain = Literal[
    "kinetics",
    "radiation",
    "observation",
    "diagnostics",
    "virtual_experiments",
    "run_management",
]

PersistencePolicy = Literal[
    "optional_archive",
    "always_archive",
    "read_only_replay",
    "stateless",
]


@dataclass(frozen=True)
class ScientificTaskDefinition:
    """Single authoritative definition of a scientific research task."""

    task_id: str
    scientific_domain: ScientificDomain
    task_label_zh: str
    request_schema: str
    response_schema: str
    authoritative_use_case: str
    scientific_operators: tuple[Callable[..., object], ...]
    capability_requirements: tuple[str, ...]
    rest_bindings: tuple[str, ...]
    cli_bindings: tuple[str, ...]
    persistence_policy: PersistencePolicy
    validation_tests: tuple[str, ...]
    workspace_id: Literal["simulation", "analysis", "virtual-experiments", "results", "system"]
    registered_reference_entries: tuple[str, ...] = ()
    compat_adapters: tuple[str, ...] = ()
    notes: str = ""

    def operator(self, name: str) -> Callable[..., object]:
        """Resolve an executable scientific operator by exact function name."""
        for op in self.scientific_operators:
            if op.__name__ == name:
                return op
        raise KeyError(f"Unknown operation {name!r} in task {self.task_id!r}")


class ScientificTaskRegistry:
    """Explicit, duplicate-checked registry for all authoritative scientific tasks."""

    def __init__(self, definitions: tuple[ScientificTaskDefinition, ...] = ()) -> None:
        self._by_id: dict[str, ScientificTaskDefinition] = {}
        self._by_rest: dict[str, ScientificTaskDefinition] = {}
        self._by_cli: dict[str, ScientificTaskDefinition] = {}
        for definition in definitions:
            self.register(definition)

    def register(self, definition: ScientificTaskDefinition) -> None:
        if definition.task_id in self._by_id:
            raise ValueError(f"Duplicate scientific task_id: {definition.task_id!r}")
        if not definition.scientific_operators:
            raise ValueError(f"Task {definition.task_id!r} must bind at least one operator")
        op_names = [op.__name__ for op in definition.scientific_operators]
        if len(op_names) != len(set(op_names)):
            raise ValueError(f"Duplicate operator names in task {definition.task_id!r}")
        for rest in definition.rest_bindings:
            if rest in self._by_rest:
                raise ValueError(
                    f"REST binding {rest!r} already bound to {self._by_rest[rest].task_id!r}"
                )
        for cli in definition.cli_bindings:
            if cli in self._by_cli:
                raise ValueError(
                    f"CLI binding {cli!r} already bound to {self._by_cli[cli].task_id!r}"
                )
        self._by_id[definition.task_id] = definition
        for rest in definition.rest_bindings:
            self._by_rest[rest] = definition
        for cli in definition.cli_bindings:
            self._by_cli[cli] = definition

    def get(self, task_id: str) -> ScientificTaskDefinition:
        try:
            return self._by_id[task_id]
        except KeyError as err:
            raise KeyError(f"Unknown scientific task_id: {task_id!r}") from err

    def resolve_by_rest(self, rest_path: str) -> ScientificTaskDefinition:
        try:
            return self._by_rest[rest_path]
        except KeyError as err:
            raise KeyError(f"Unregistered REST task path: {rest_path!r}") from err

    def resolve_by_cli(self, command: str) -> ScientificTaskDefinition:
        try:
            return self._by_cli[command]
        except KeyError as err:
            raise KeyError(f"Unregistered CLI task command: {command!r}") from err

    def all(self) -> tuple[ScientificTaskDefinition, ...]:
        return tuple(self._by_id.values())

    def task_ids(self) -> tuple[str, ...]:
        return tuple(self._by_id.keys())

    def validate_binding(self, *, task_id: str, rest_path: str, command: str) -> None:
        """Fail fast if a REST/CLI adapter disagrees with the authoritative task registry."""
        task = self.get(task_id)
        if rest_path not in task.rest_bindings:
            raise ValueError(
                f"REST path {rest_path!r} is not registered under task {task_id!r}; "
                f"expected one of {task.rest_bindings}"
            )
        if command not in task.cli_bindings:
            raise ValueError(
                f"CLI command {command!r} is not registered under task {task_id!r}; "
                f"expected one of {task.cli_bindings}"
            )


SCIENTIFIC_TASK_DEFINITIONS: tuple[ScientificTaskDefinition, ...] = (
    ScientificTaskDefinition(
        task_id="population_kinetics",
        scientific_domain="kinetics",
        task_label_zh="计算粒子布居与动力学",
        request_schema="ScientificSynthesisRequest",
        response_schema="VirtualSynthesizeResponse",
        authoritative_use_case="arspectwin.kinetics.{reduced,eedf_network,transient_cr}",
        scientific_operators=(
            average_maxwellian_ground_rates,
            solve_eedf_cr_network,
            solve_tabulated_eedf_cr,
            solve_transient_cr,
        ),
        capability_requirements=(
            "ar_i_15state_cr_maxwellian",
            "ar_i_15state_cr_eedf",
            "transient_ar_i_15state_cr",
        ),
        rest_bindings=("/api/scene-lab/virtual/spec/synthesize",),
        cli_bindings=("synthesize-spec",),
        persistence_policy="optional_archive",
        validation_tests=(
            "tests/test_m2_maxwellian_network.py",
            "tests/test_m2_eedf_network.py",
            "tests/test_v091_scientific_model_spec.py",
            "tests/test_v091_scientific_regressions.py",
        ),
        workspace_id="simulation",
        registered_reference_entries=("arspectwin.kinetics.reduced::simulate_reduced_cr",),
        compat_adapters=(),
        notes="15-state steady Maxwellian/EEDF CR, HiPIMS stiff transient CR, and Ar Boltzmann.",
    ),
    ScientificTaskDefinition(
        task_id="physical_spectrum",
        scientific_domain="radiation",
        task_label_zh="计算物理源谱（仪器无关）",
        request_schema="ScientificSynthesisRequest",
        response_schema="VirtualSynthesizeResponse",
        authoritative_use_case="backend.virtual_lab::VirtualLabService.synthesize_spec",
        scientific_operators=(
            synthesize_scene,
            synthesize_vacuum_plasma_spectra,
            execute_scene,
            synthesize_n2_sps_spectrum,
            synthesize_n2_sps_triplet_reference,
            synthesize_ar_n2_mixed_scene,
            solve_transient_cr,
        ),
        capability_requirements=(
            "ar_i_boltzmann_broadband",
            "ar_i_ar_ii_boltzmann_broadband",
            "ar_i_15state_cr_maxwellian",
            "ar_i_15state_cr_eedf",
            "n2_sps_v0_hund_b",
            "n2_sps_v0_triplet_reference",
            "ar_n2_independent_superposition",
            "transient_ar_i_15state_cr",
        ),
        rest_bindings=(
            "/api/scene-lab/virtual/spec/synthesize",
            "/api/scene-lab/virtual/synthesize",
        ),
        cli_bindings=("synthesize-spec", "synthesize"),
        persistence_policy="optional_archive",
        validation_tests=(
            "tests/test_v091_scientific_model_spec.py",
            "tests/test_v091_task_registry_and_dispatch.py",
            "tests/test_v08_r4_entries_and_dependency_guard.py",
            "tests/test_v08_r5_pure_physics_artifacts_and_replay.py",
        ),
        workspace_id="simulation",
        registered_reference_entries=(
            "arspectwin.simulate.forward::execute_forward",
            "arspectwin.forward::forward_spectrum",
        ),
        compat_adapters=(),
        notes="Decoupled ScientificModelSpec + ScientificTaskDispatcher; zero instrument coupling.",
    ),
    ScientificTaskDefinition(
        task_id="virtual_observation",
        scientific_domain="observation",
        task_label_zh="模拟虚拟仪器观测",
        request_schema="ScientificObservationRequest",
        response_schema="VirtualObserveResponse",
        authoritative_use_case="backend.virtual_lab::VirtualLabService.observe_spec",
        scientific_operators=(
            observe_steady_spectrum_with_virtual_instrument,
            observe_transient_solution_with_virtual_instrument,
        ),
        capability_requirements=(
            "ar_i_boltzmann_broadband",
            "ar_i_ar_ii_boltzmann_broadband",
            "ar_i_15state_cr_maxwellian",
            "ar_i_15state_cr_eedf",
            "n2_sps_v0_hund_b",
            "n2_sps_v0_triplet_reference",
            "ar_n2_independent_superposition",
            "transient_ar_i_15state_cr",
        ),
        rest_bindings=(
            "/api/scene-lab/virtual/spec/observe",
            "/api/scene-lab/virtual/observe",
        ),
        cli_bindings=("observe-spec", "observe"),
        persistence_policy="optional_archive",
        validation_tests=(
            "tests/test_v091_scientific_model_spec.py",
            "tests/test_v091_task_registry_and_dispatch.py",
            "tests/test_backend_virtual_lab.py",
        ),
        workspace_id="virtual-experiments",
        registered_reference_entries=(
            "arspectwin.simulate.scene::observe_scene",
            "arspectwin.instrument.general::simulate_general_spectrometer",
        ),
        notes="Reuses cached physical spectra across 5 virtual instrument kinds.",
    ),
    ScientificTaskDefinition(
        task_id="line_id_and_fit",
        scientific_domain="diagnostics",
        task_label_zh="光谱识别与拟合",
        request_schema="LineIdentificationRequest | LineFitRequest",
        response_schema="LineIdentificationResponse | LineFitResponse",
        authoritative_use_case="backend.diagnostics_engine::DiagnosticsEngineService.identify_lines",
        scientific_operators=(
            identify_spectral_peaks,
            fit_bounded_wls,
            fit_synthetic_line,
        ),
        capability_requirements=(
            "ar_i_boltzmann_broadband",
            "ar_i_ar_ii_boltzmann_broadband",
        ),
        rest_bindings=(
            "/api/diagnostics/identify-lines",
            "/api/diagnostics/fit-line",
        ),
        cli_bindings=("identify-lines", "fit-line"),
        persistence_policy="stateless",
        validation_tests=(
            "tests/test_v09_authoritative_entries.py",
            "tests/test_v091_scientific_regressions.py",
            "tests/test_diagnostics_engine.py",
        ),
        workspace_id="analysis",
        registered_reference_entries=(),
        compat_adapters=(),
        notes="3319-row / 735-transition NIST full-vacuum catalog with blend & missing-A flags.",
    ),
    ScientificTaskDefinition(
        task_id="parameter_inversion",
        scientific_domain="diagnostics",
        task_label_zh="参数反演与可辨识性诊断",
        request_schema=(
            "SyntheticDiagnosticStudyRequest | SpeciesRecoveryRequest | N2TrotRecoveryRequest"
        ),
        response_schema=(
            "SyntheticDiagnosticStudyResponse | SpeciesRecoveryResponse | N2TrotRecoveryResult"
        ),
        authoritative_use_case=(
            "backend.diagnostics_engine::DiagnosticsEngineService.run_synthetic_study | "
            "DiagnosticsEngineService.run_species_recovery"
        ),
        scientific_operators=(
            solve_inference_problem,
            run_synthetic_recovery_closed_loop,
            run_n2_rotational_temperature_recovery,
            recover_species_boltzmann_component,
        ),
        capability_requirements=(
            "ar_i_boltzmann_broadband",
            "n2_sps_v0_hund_b",
            "n2_sps_v0_triplet_reference",
            "species_independent_boltzmann_catalog",
        ),
        rest_bindings=(
            "/api/diagnostics/synthetic-study",
            "/api/diagnostics/molecular-study",
            "/api/diagnostics/species-recovery",
        ),
        cli_bindings=("synthetic-study", "molecular-study", "species-recovery"),
        persistence_policy="optional_archive",
        validation_tests=(
            "tests/test_v09_authoritative_entries.py",
            "tests/test_diagnostics_engine.py",
            "tests/test_v016_frontend_sync.py",
        ),
        workspace_id="analysis",
        registered_reference_entries=(
            "arspectwin.infer.molecular_recovery::run_n2_rotational_temperature_recovery",
            "arspectwin.simulate.species_recovery::recover_species_boltzmann_component",
        ),
        notes=(
            "Unified WLS/MAP/Poisson MLE + Fisher/SVD + 6-class uncertainty + virtual design; "
            "generic species Boltzmann synthetic closed-loop recovery (E3/E2 only)."
        ),
    ),
    ScientificTaskDefinition(
        task_id="batch_virtual_experiments",
        scientific_domain="virtual_experiments",
        task_label_zh="批量虚拟实验与泄漏审计",
        request_schema="WorkbenchSweepRequest",
        response_schema="WorkbenchSweepResponse",
        authoritative_use_case="backend.virtual_sweep::run_workbench_sweep",
        scientific_operators=(
            run_two_axis_virtual_sweep,
            build_virtual_sweep_dataset,
        ),
        capability_requirements=(
            "ar_i_boltzmann_broadband",
            "ar_i_ar_ii_boltzmann_broadband",
            "n2_sps_v0_hund_b",
            "n2_sps_v0_triplet_reference",
        ),
        rest_bindings=("/api/scene-lab/virtual/sweep",),
        cli_bindings=("sweep",),
        persistence_policy="optional_archive",
        validation_tests=(
            "tests/test_v09_authoritative_entries.py",
            "tests/test_virtual_experiment_sweep.py",
        ),
        workspace_id="virtual-experiments",
        registered_reference_entries=("arspectwin.datasets.synthetic_sweep",),
        compat_adapters=("scripts.virtual_sweep_reference", "scripts.physics_diagnostic_reference"),
        notes="Dual-axis physical x instrument sweeps with physical_group_id leakage audit.",
    ),
    ScientificTaskDefinition(
        task_id="artifact_persistence_and_replay",
        scientific_domain="run_management",
        task_label_zh="科研结果管理与确定性重放",
        request_schema="run_id: str",
        response_schema="VirtualReplayVerificationResponse | WorkbenchSweepReplay",
        authoritative_use_case="backend.virtual_lab::VirtualLabService.replay_run",
        scientific_operators=(build_five_part_identity,),
        capability_requirements=(),
        rest_bindings=(
            "/api/scene-lab/virtual/runs/{run_id}/replay",
            "/api/scene-lab/virtual/sweeps/{run_id}/replay",
        ),
        cli_bindings=("replay", "sweep-replay"),
        persistence_policy="read_only_replay",
        validation_tests=(
            "tests/test_v08_r5_pure_physics_artifacts_and_replay.py",
            "tests/test_v091_scientific_model_spec.py",
            "tests/test_v09_authoritative_entries.py",
        ),
        workspace_id="results",
        registered_reference_entries=(
            "arspectwin.run::execute_synthetic_run",
            "backend.runs::validate_artifact",
        ),
        compat_adapters=("backend.virtual_lab_runs::VirtualLabRunStore", "backend.runs::execute"),
        notes="Receipt + manifest SHA-256 bound archives for both pure-physics and observed runs.",
    ),
    ScientificTaskDefinition(
        task_id="coupled_cr_synthetic_workbench",
        scientific_domain="virtual_experiments",
        task_label_zh="合成耦合 CR 科研工作台（仅合成 E3）",
        request_schema=(
            "CoupledCRSimulateRequest | CoupledCRScanRequest | "
            "CoupledCRSensitivityRequest | CoupledCRJointRequest"
        ),
        response_schema=(
            "CoupledCRSimulateResponse | CoupledCRScanResponse | "
            "CoupledCRSensitivityResponse | CoupledCRJointResponse | CoupledCRReplayResponse"
        ),
        authoritative_use_case="backend.coupled_cr_workbench::CoupledCRWorkbenchService",
        scientific_operators=(
            evaluate_coupled_cr_experiment,
            analyze_coupled_cr_sensitivity,
            compare_joint_and_single_diagnosis,
            run_validation_benchmark_suite,
        ),
        capability_requirements=(),
        rest_bindings=(
            "/api/scene-lab/virtual/coupled-cr/simulate",
            "/api/scene-lab/virtual/coupled-cr/scan",
            "/api/scene-lab/virtual/coupled-cr/sensitivity",
            "/api/scene-lab/virtual/coupled-cr/joint",
            "/api/scene-lab/virtual/coupled-cr/runs/{run_id}/replay",
        ),
        cli_bindings=(
            "coupled-cr-simulate", "coupled-cr-scan", "coupled-cr-sensitivity",
            "coupled-cr-joint", "coupled-cr-replay",
        ),
        persistence_policy="optional_archive",
        validation_tests=(
            "tests/test_v013a_coupled_cr_workbench.py",
            "tests/test_v012d_validation_performance.py",
        ),
        workspace_id="virtual-experiments",
        registered_reference_entries=(
            "arspectwin.simulate.coupled_cr_timeline::run_coupled_cr_timeline",
            "arspectwin.simulate.coupled_cr_inversion::solve_coupled_cr_inversion",
            "arspectwin.simulate.coupled_cr_synthetic::build_synthetic_coupled_cr_dataset",
        ),
        compat_adapters=(),
        notes=(
            "Synthetic-only coupled-CR workbench (E3); Layer D BLOCKED, no real kinetics "
            "admission, unified REST/CLI/React entry."
        ),
    ),
)

# population_kinetics executes via physical_spectrum's ScientificModelSpec synthesis endpoint
# (/api/scene-lab/virtual/spec/synthesize + synthesize-spec); keep primary REST/CLI index unique
# by assigning /spec/synthesize and synthesize-spec ownership to physical_spectrum.
_REGISTRY_DEFINITIONS: tuple[ScientificTaskDefinition, ...] = tuple(
    ScientificTaskDefinition(
        **{
            **defn.__dict__,
            "rest_bindings": (),
            "cli_bindings": (),
        }
    )
    if defn.task_id == "population_kinetics"
    else defn
    for defn in SCIENTIFIC_TASK_DEFINITIONS
)

SCIENTIFIC_TASK_REGISTRY = ScientificTaskRegistry(_REGISTRY_DEFINITIONS)
