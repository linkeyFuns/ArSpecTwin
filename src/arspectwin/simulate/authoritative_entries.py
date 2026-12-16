"""Executable L6 research task entries derived from the unified ScientificTaskRegistry."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from arspectwin.datasets.virtual_experiment_sweep import run_two_axis_virtual_sweep
from arspectwin.datasets.virtual_sweep_dataset import build_virtual_sweep_dataset
from arspectwin.infer.line_identification import identify_spectral_peaks
from arspectwin.infer.scene_recovery import run_synthetic_recovery_closed_loop
from arspectwin.kinetics.eedf_network import solve_tabulated_eedf_cr
from arspectwin.kinetics.transient_cr import solve_transient_cr
from arspectwin.run import execute_synthetic_run
from arspectwin.simulate.multispecies_scene import synthesize_ar_n2_mixed_scene
from arspectwin.simulate.scene import (
    execute_scene,
    synthesize_scene,
    synthesize_vacuum_plasma_spectra,
)
from arspectwin.simulate.synthetic_line_fit import fit_synthetic_line
from arspectwin.simulate.task_registry import (
    SCIENTIFIC_TASK_REGISTRY,
    ScientificTaskDefinition,
    ScientificTaskRegistry,
)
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
    "SCIENTIFIC_TASK_REGISTRY",
    "ScientificTaskDefinition",
    "ScientificTaskRegistry",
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
    """Compatibility projection of ScientificTaskDefinition for L6 task inspection."""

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


def _to_legacy_entry(defn: ScientificTaskDefinition) -> AuthoritativeTaskEntry:
    return AuthoritativeTaskEntry(
        task_id=defn.task_id,
        task_label_zh=defn.task_label_zh,
        authoritative_python_entry=defn.authoritative_use_case,
        authoritative_rest_entry=(
            defn.rest_bindings[0] if defn.rest_bindings else ""
        ),
        authoritative_frontend_tab=defn.workspace_id,
        registered_reference_entries=defn.registered_reference_entries,
        notes=defn.notes,
        operations=defn.scientific_operators,
        compat_adapters=defn.compat_adapters,
    )


AUTHORITATIVE_TASK_ENTRIES: tuple[AuthoritativeTaskEntry, ...] = tuple(
    _to_legacy_entry(defn) for defn in SCIENTIFIC_TASK_REGISTRY.all()
)

AUTHORITATIVE_TASK_BY_ID: dict[str, AuthoritativeTaskEntry] = {
    entry.task_id: entry for entry in AUTHORITATIVE_TASK_ENTRIES
}
