"""Executable L6 research task entries and their compatibility boundaries."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from arspectwin.datasets.virtual_experiment_sweep import run_two_axis_virtual_sweep
from arspectwin.datasets.virtual_sweep_dataset import build_virtual_sweep_dataset
from arspectwin.infer.bounded_fit import fit_bounded_wls
from arspectwin.infer.line_identification import identify_spectral_peaks
from arspectwin.infer.scene_recovery import run_synthetic_recovery_closed_loop
from arspectwin.infer.unified_problem import solve_inference_problem
from arspectwin.kinetics.eedf_network import solve_eedf_cr_network, solve_tabulated_eedf_cr
from arspectwin.kinetics.temperature_rate_bundle import average_maxwellian_ground_rates
from arspectwin.kinetics.transient_cr import solve_transient_cr
from arspectwin.run import execute_synthetic_run
from arspectwin.simulate.layer_contracts import build_five_part_identity
from arspectwin.simulate.multispecies_scene import synthesize_ar_n2_mixed_scene
from arspectwin.simulate.scene import (
    execute_scene,
    synthesize_scene,
    synthesize_vacuum_plasma_spectra,
)
from arspectwin.simulate.synthetic_line_fit import fit_synthetic_line
from arspectwin.simulate.virtual_observation import (
    observe_steady_spectrum_with_virtual_instrument,
    observe_transient_solution_with_virtual_instrument,
)
from arspectwin.spectra.molecular_n2_reference import synthesize_n2_sps_triplet_reference
from arspectwin.spectra.molecular_n2_sps import synthesize_n2_sps_spectrum

__all__ = [
    "AUTHORITATIVE_TASK_BY_ID",
    "AUTHORITATIVE_TASK_ENTRIES",
    "AuthoritativeTaskEntry",
    "build_virtual_sweep_dataset",
    "execute_scene",
    "execute_synthetic_run",
    "fit_synthetic_line",
    "identify_spectral_peaks",
    "observe_steady_spectrum_with_virtual_instrument",
    "observe_transient_solution_with_virtual_instrument",
    "run_synthetic_recovery_closed_loop",
    "run_two_axis_virtual_sweep",
    "solve_transient_cr",
    "solve_tabulated_eedf_cr",
    "synthesize_ar_n2_mixed_scene",
    "synthesize_n2_sps_spectrum",
    "synthesize_n2_sps_triplet_reference",
    "synthesize_scene",
    "synthesize_vacuum_plasma_spectra",
]

EntryRole = Literal["authoritative", "registered_reference", "compat_adapter"]


@dataclass(frozen=True)
class AuthoritativeTaskEntry:
    """Authoritative entry-point record for one scientific workflow task."""

    task_id: str
    task_label_zh: str
    authoritative_python_entry: str
    authoritative_rest_entry: str
    authoritative_frontend_tab: str
    registered_reference_entries: tuple[str, ...]
    notes: str
    operations: tuple[Callable[..., object], ...]
    compat_adapters: tuple[str, ...] = ()

    def operation(self, name: str) -> Callable[..., object]:
        """Resolve an operation in this task without loading arbitrary code or paths."""
        for operation in self.operations:
            if operation.__name__ == name:
                return operation
        raise KeyError(f"Unknown operation {name!r} in task {self.task_id!r}")


AUTHORITATIVE_TASK_ENTRIES: tuple[AuthoritativeTaskEntry, ...] = (
    AuthoritativeTaskEntry(
        task_id="population_kinetics",
        task_label_zh="计算粒子布居与动力学",
        authoritative_python_entry="arspectwin.kinetics.{reduced,eedf,transient_cr}",
        authoritative_rest_entry="/api/scene-lab/virtual/synthesize (and /api/m2/simulator/*)",
        authoritative_frontend_tab="source",
        registered_reference_entries=("arspectwin.kinetics.reduced::simulate_reduced_cr",),
        notes="15-state steady Maxwellian/EEDF CR, HiPIMS stiff transient CR, and Ar Boltzmann.",
        operations=(
            average_maxwellian_ground_rates, solve_eedf_cr_network,
            solve_tabulated_eedf_cr, solve_transient_cr,
        ),
        compat_adapters=("backend.m2_eedf_rates::solve_eedf_cr_channels",),
    ),
    AuthoritativeTaskEntry(
        task_id="physical_spectrum",
        task_label_zh="计算物理源谱（仪器无关）",
        authoritative_python_entry="arspectwin.simulate.scene::synthesize_scene",
        authoritative_rest_entry="/api/scene-lab/virtual/synthesize",
        authoritative_frontend_tab="source",
        registered_reference_entries=(
            "arspectwin.simulate.forward::execute_forward",
            "arspectwin.forward::forward_spectrum",
            "backend.broadband_ar_i::BroadbandArISimulatorService",
        ),
        notes="Decoupled SourceSynthesisSpec + ScientificModelSpec; zero instrument coupling.",
        operations=(
            synthesize_scene, synthesize_vacuum_plasma_spectra, execute_scene,
            synthesize_n2_sps_spectrum, synthesize_n2_sps_triplet_reference,
            synthesize_ar_n2_mixed_scene, solve_transient_cr,
        ),
        compat_adapters=("backend.scene_lab::SceneLabService",),
    ),
    AuthoritativeTaskEntry(
        task_id="virtual_observation",
        task_label_zh="模拟虚拟仪器观测",
        authoritative_python_entry=(
            "arspectwin.simulate.virtual_observation::"
            "observe_steady_spectrum_with_virtual_instrument"
        ),
        authoritative_rest_entry="/api/scene-lab/virtual/observe",
        authoritative_frontend_tab="instrument",
        registered_reference_entries=(
            "arspectwin.simulate.scene::observe_scene",
            "arspectwin.instrument.general::simulate_general_spectrometer",
        ),
        notes="Reuses cached physical spectra across 5 virtual instrument kinds.",
        operations=(
            observe_steady_spectrum_with_virtual_instrument,
            observe_transient_solution_with_virtual_instrument,
        ),
    ),
    AuthoritativeTaskEntry(
        task_id="line_id_and_fit",
        task_label_zh="光谱识别与拟合",
        authoritative_python_entry="arspectwin.infer.line_identification",
        authoritative_rest_entry="/api/diagnostics/identify-lines",
        authoritative_frontend_tab="diagnostics",
        registered_reference_entries=("backend.routers.fit",),
        notes="3319-row / 735-transition NIST full-vacuum catalog with blend & missing-A flags.",
        operations=(identify_spectral_peaks, fit_bounded_wls, fit_synthetic_line),
        compat_adapters=("backend.routers.fit::fit_line",),
    ),
    AuthoritativeTaskEntry(
        task_id="parameter_inversion",
        task_label_zh="参数反演与可辨识性诊断",
        authoritative_python_entry="arspectwin.infer.unified_problem::solve_inference_problem",
        authoritative_rest_entry="/api/diagnostics/synthetic-study",
        authoritative_frontend_tab="diagnostics",
        registered_reference_entries=(
            "backend.m1_recovery_sim::M1RecoverySimService",
            "backend.transient_molecular_workbench::TransientMolecularWorkbenchService",
        ),
        notes="Unified WLS/MAP/Poisson MLE + Fisher/SVD + 6-class uncertainty + virtual design.",
        operations=(solve_inference_problem, run_synthetic_recovery_closed_loop),
    ),
    AuthoritativeTaskEntry(
        task_id="batch_virtual_experiments",
        task_label_zh="批量虚拟实验与泄漏审计",
        authoritative_python_entry="arspectwin.datasets.virtual_experiment_sweep",
        authoritative_rest_entry="/api/scene-lab/virtual/sweep",
        authoritative_frontend_tab="parameter-sweep",
        registered_reference_entries=("arspectwin.datasets.synthetic_sweep",),
        notes="Dual-axis physical x instrument sweeps with physical_group_id leakage audit.",
        operations=(run_two_axis_virtual_sweep, build_virtual_sweep_dataset),
        compat_adapters=("scripts.virtual_sweep_reference", "scripts.physics_diagnostic_reference"),
    ),
    AuthoritativeTaskEntry(
        task_id="artifact_persistence_and_replay",
        task_label_zh="科研结果管理与确定性重放",
        authoritative_python_entry="arspectwin.simulate.layer_contracts::build_five_part_identity",
        authoritative_rest_entry="/api/scene-lab/virtual/runs/{run_id}/replay",
        authoritative_frontend_tab="run-results",
        registered_reference_entries=(
            "arspectwin.run::execute_synthetic_run", "backend.runs::validate_artifact",
        ),
        notes="Receipt + manifest SHA-256 bound archives for both pure-physics and observed runs.",
        operations=(build_five_part_identity,),
        compat_adapters=("backend.virtual_lab_runs::VirtualLabRunStore", "backend.runs::execute"),
    ),
)

AUTHORITATIVE_TASK_BY_ID: dict[str, AuthoritativeTaskEntry] = {
    entry.task_id: entry for entry in AUTHORITATIVE_TASK_ENTRIES
}
