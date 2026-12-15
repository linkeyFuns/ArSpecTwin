"""Authoritative task-to-entry registry and unified L6 Python facade (V0.8-R4, A07).

Maps each scientific research task to its single authoritative core/REST computation entry,
while explicitly distinguishing registered historical reference implementations.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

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


AUTHORITATIVE_TASK_ENTRIES: tuple[AuthoritativeTaskEntry, ...] = (
    AuthoritativeTaskEntry(
        task_id="population_kinetics",
        task_label_zh="计算粒子布居与动力学",
        authoritative_python_entry="arspectwin.kinetics.{reduced,eedf,transient_cr}",
        authoritative_rest_entry="/api/scene-lab/virtual/synthesize (and /api/m2/simulator/*)",
        authoritative_frontend_tab="sceneLab",
        registered_reference_entries=("arspectwin.kinetics.reduced::simulate_reduced_cr",),
        notes="15-state steady Maxwellian/EEDF CR, HiPIMS stiff transient CR, and Ar Boltzmann.",
    ),
    AuthoritativeTaskEntry(
        task_id="physical_spectrum",
        task_label_zh="计算物理源谱（仪器无关）",
        authoritative_python_entry="arspectwin.simulate.scene::synthesize_scene",
        authoritative_rest_entry="/api/scene-lab/virtual/synthesize",
        authoritative_frontend_tab="sceneLab",
        registered_reference_entries=(
            "arspectwin.simulate.forward::execute_forward",
            "arspectwin.forward::forward_spectrum",
            "backend.broadband_ar_i::BroadbandArISimulatorService",
        ),
        notes="Decoupled SourceSynthesisSpec + ScientificModelSpec; zero instrument coupling.",
    ),
    AuthoritativeTaskEntry(
        task_id="virtual_observation",
        task_label_zh="模拟虚拟仪器观测",
        authoritative_python_entry=(
            "arspectwin.simulate.virtual_observation::"
            "observe_steady_spectrum_with_virtual_instrument"
        ),
        authoritative_rest_entry="/api/scene-lab/virtual/observe",
        authoritative_frontend_tab="sceneLab",
        registered_reference_entries=(
            "arspectwin.simulate.scene::observe_scene",
            "arspectwin.instrument.general::simulate_general_spectrometer",
        ),
        notes="Reuses cached physical spectra across 5 virtual instrument kinds.",
    ),
    AuthoritativeTaskEntry(
        task_id="line_id_and_fit",
        task_label_zh="光谱识别与拟合",
        authoritative_python_entry="arspectwin.infer.line_identification",
        authoritative_rest_entry="/api/diagnostics/identify-lines",
        authoritative_frontend_tab="diagnostics",
        registered_reference_entries=("backend.routers.fit",),
        notes="3319-row / 735-transition NIST full-vacuum catalog with blend & missing-A flags.",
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
    ),
    AuthoritativeTaskEntry(
        task_id="batch_virtual_experiments",
        task_label_zh="批量虚拟实验与泄漏审计",
        authoritative_python_entry="arspectwin.datasets.virtual_experiment_sweep",
        authoritative_rest_entry="CLI / Python batch (arspectwin.datasets.virtual_sweep_dataset)",
        authoritative_frontend_tab="diagnostics",
        registered_reference_entries=("arspectwin.datasets.synthetic_sweep",),
        notes="Dual-axis physical x instrument sweeps with physical_group_id leakage audit.",
    ),
    AuthoritativeTaskEntry(
        task_id="artifact_persistence_and_replay",
        task_label_zh="科研结果管理与确定性重放",
        authoritative_python_entry="arspectwin.run::RunSpec",
        authoritative_rest_entry="/api/scene-lab/virtual/runs/{run_id}/artifacts/{name}",
        authoritative_frontend_tab="sceneLab",
        registered_reference_entries=("backend.runs::RunService", "backend.portal_manager"),
        notes="Receipt + manifest SHA-256 bound archives for both pure-physics and observed runs.",
    ),
)

AUTHORITATIVE_TASK_BY_ID: dict[str, AuthoritativeTaskEntry] = {
    entry.task_id: entry for entry in AUTHORITATIVE_TASK_ENTRIES
}
