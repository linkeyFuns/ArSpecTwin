"""Core transient Ar I 15-state stiff CR source solver (V09.1-D).

Sunk from ``backend/transient_molecular_workbench.py`` into ``arspectwin.simulate`` so
``backend/virtual_lab.py`` and batch workflows never depend on legacy V0.7 workbench code.
"""

from __future__ import annotations

from dataclasses import dataclass
from threading import RLock

import numpy as np

from arspectwin.kinetics.transient_cr import (
    StiffMethod,
    TabulatedMaxwellianRateProvider,
    TransientCRSolution,
    TransientPlasmaDrive,
    build_maxwellian_transient_provider,
    solve_transient_cr,
)
from arspectwin.schemas import AtomicSnapshot
from arspectwin.simulate.m2_public_sources import (
    M2PublicSourceBinding,
    M2PublicSourceRepository,
)


@dataclass(frozen=True)
class TransientArSource:
    """Instrument-free stiff ODE transient Ar I 15-state CR solution + data bindings."""

    atomic: AtomicSnapshot
    provider: TabulatedMaxwellianRateProvider
    solution: TransientCRSolution
    source_bindings: tuple[M2PublicSourceBinding, ...]


class TransientArSourceEngine:
    """Thread-safe provider cache and solver for ground-initialized 15-state transient CR."""

    def __init__(self, m2_repo: M2PublicSourceRepository) -> None:
        self._m2_repo = m2_repo
        self._lock = RLock()
        self._provider_cache: (
            tuple[tuple[tuple[str, str], ...], TabulatedMaxwellianRateProvider] | None
        ) = None

    def get_provider(
        self,
    ) -> tuple[
        AtomicSnapshot, TabulatedMaxwellianRateProvider, tuple[M2PublicSourceBinding, ...],
    ]:
        inputs = self._m2_repo.load_public_inputs()
        with self._lock:
            if self._provider_cache is not None and self._provider_cache[0] == inputs.fingerprint:
                return (
                    inputs.atomic_loaded.snapshot,
                    self._provider_cache[1],
                    inputs.source_bindings,
                )
            provider = build_maxwellian_transient_provider(
                atomic=inputs.atomic_loaded.snapshot,
                resonance=inputs.resonance,
                resonance_1s4_id=inputs.resonance_1s4_id,
                resonance_1s2_id=inputs.resonance_1s2_id,
                ground_mapped=inputs.ground_mapped,
                stepwise_mapped=inputs.stepwise_mapped,
                mixing_mapped=inputs.mixing_mapped,
                temperature_grid_eV=(1.0, 2.0, 3.0, 4.0, 5.0),
                beta_1s4=0.01,
                beta_1s2=0.1,
                onset_policy="zero_onset",
            )
            self._provider_cache = (inputs.fingerprint, provider)
            return inputs.atomic_loaded.snapshot, provider, inputs.source_bindings

    def solve(
        self,
        drive: TransientPlasmaDrive,
        *,
        method: StiffMethod = "Radau",
        rtol: float = 1e-7,
        atol_rel: float = 1e-15,
        eval_points: int = 121,
    ) -> TransientArSource:
        """Solve the shared ground-initialized 15-state transient CR model without an instrument."""
        atomic, provider, bindings = self.get_provider()
        y0 = np.zeros(len(provider.state_ids), dtype=np.float64)
        ground_idx = (
            provider.state_ids.index("ar-i-ground") if "ar-i-ground" in provider.state_ids else 0
        )
        y0[ground_idx] = drive.neutral_argon_density_m3
        solution = solve_transient_cr(
            provider,
            drive,
            initial_populations_m3=y0,
            eval_times_s=np.linspace(drive.t_start_s, drive.t_end_s, eval_points, dtype=np.float64),
            method=method,
            rtol=rtol,
            atol_rel=atol_rel,
        )
        return TransientArSource(
            atomic=atomic,
            provider=provider,
            solution=solution,
            source_bindings=bindings,
        )
