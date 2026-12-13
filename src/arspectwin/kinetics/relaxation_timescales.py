"""Kinetic relaxation-timescale and stiffness diagnostics for CR rate matrices (V06-11).

Analyzes an existing closed, homogeneous, Metzler collisional-radiative ``RateSystem``
matrix ``M`` (``dn/dt = M n`` with zero column sums, nonnegative off-diagonal rates, and
zero external source) without introducing any unreviewed transient solver or new kinetic
assumptions. Provides:

- Exact structural and spectral validation (column conservation against actual column rate
  scales, Metzler off-diagonal nonnegativity, unique closed communicating component and
  column-equilibrated rank ``N - 1``);
- Exact eigenvalue spectrum of ``M`` separating the conserved steady-state zero mode from
  the ``N - 1`` strictly decaying relaxation modes;
- Fastest and slowest relaxation timescales ``tau_k = -1 / Re(lambda_k)`` and stiffness
  ratio ``tau_max / tau_min``;
- Quasi-steady-state (QSS) and gate-smearing applicability check comparing ``tau_max`` and
  the SR430 gate width against a declared discharge pulse modulation timescale.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from arspectwin.kinetics.system import RateSystem

FloatArray = NDArray[np.float64]
ComplexArray = NDArray[np.complex128]


@dataclass(frozen=True)
class KineticRelaxationDiagnostics:
    """Spectral timescale and stiffness summary of a closed CR rate matrix."""

    state_count: int
    column_conservation_error: float
    zero_mode_magnitude_s: float
    eigenvalues_s: ComplexArray
    decay_rates_s: FloatArray
    relaxation_times_s: FloatArray
    fastest_relaxation_time_s: float
    slowest_relaxation_time_s: float
    stiffness_ratio: float
    max_imaginary_part_s: float
    # Verified postcondition (unstable or reducible matrices raise ValueError).
    asymptotically_stable: bool
    recommended_integrator: Literal["implicit_stiff_bdf_or_radau", "explicit_non_stiff_acceptable"]


@dataclass(frozen=True)
class QuasiSteadyAssessment:
    """Comparison of CR relaxation timescales against pulse and SR430 gate durations."""

    pulse_timescale_s: float
    gate_width_s: float
    slowest_relaxation_time_s: float
    fastest_relaxation_time_s: float
    slowest_to_pulse_ratio: float
    gate_to_pulse_ratio: float
    gate_to_fastest_ratio: float
    gate_smearing_detected: bool
    quasi_steady_valid: bool
    assessment_note: str


def _count_closed_communicating_classes(matrix: FloatArray) -> int:
    """Count closed (sink) strongly connected components of the positive-rate transition graph.

    In a finite-state Metzler matrix with zero column sums (continuous-time Markov generator),
    the multiplicity of the zero eigenvalue equals the number of closed communicating classes.
    """
    n = matrix.shape[0]
    adj: list[list[int]] = [[] for _ in range(n)]
    for col in range(n):
        for row in range(n):
            if row != col and matrix[row, col] > 0.0:
                adj[col].append(row)

    # Kosaraju's algorithm for strongly connected components.
    visited = [False] * n
    order: list[int] = []

    def dfs1(start: int) -> None:
        stack: list[tuple[int, int]] = [(start, 0)]
        visited[start] = True
        while stack:
            node, idx = stack[-1]
            if idx < len(adj[node]):
                stack[-1] = (node, idx + 1)
                nxt = adj[node][idx]
                if not visited[nxt]:
                    visited[nxt] = True
                    stack.append((nxt, 0))
            else:
                stack.pop()
                order.append(node)

    for i in range(n):
        if not visited[i]:
            dfs1(i)

    radj: list[list[int]] = [[] for _ in range(n)]
    for u in range(n):
        for v in adj[u]:
            radj[v].append(u)

    comp = [-1] * n
    comp_count = 0
    for start in reversed(order):
        if comp[start] != -1:
            continue
        stack2 = [start]
        comp[start] = comp_count
        while stack2:
            node = stack2.pop()
            for nxt in radj[node]:
                if comp[nxt] == -1:
                    comp[nxt] = comp_count
                    stack2.append(nxt)
        comp_count += 1

    has_outgoing = [False] * comp_count
    for u in range(n):
        cu = comp[u]
        for v in adj[u]:
            if comp[v] != cu:
                has_outgoing[cu] = True
                break
    return sum(1 for outgoing in has_outgoing if not outgoing)


def analyze_kinetic_relaxation_timescales(
    system: RateSystem,
    *,
    column_conservation_tol: float = 1e-10,
    stiffness_threshold: float = 100.0,
) -> KineticRelaxationDiagnostics:
    """Compute exact relaxation timescales and stiffness ratio from a closed CR matrix."""
    if not math.isfinite(column_conservation_tol) or column_conservation_tol <= 0.0:
        raise ValueError("column_conservation_tol must be finite and positive")
    if not math.isfinite(stiffness_threshold) or stiffness_threshold <= 1.0:
        raise ValueError("stiffness_threshold must be finite and > 1.0")

    matrix = np.asarray(system.matrix_s, dtype=np.float64)
    n_states = matrix.shape[0]
    if matrix.ndim != 2 or matrix.shape != (n_states, n_states) or n_states < 2:
        raise ValueError("RateSystem.matrix_s must be a square matrix of size >= 2")
    if not np.all(np.isfinite(matrix)):
        raise ValueError("RateSystem.matrix_s must be finite")

    source = np.asarray(system.source_m3_s, dtype=np.float64)
    if source.shape != (n_states,) or not np.all(np.isfinite(source)):
        raise ValueError("RateSystem.source_m3_s must be a finite 1-D vector matching state count")
    if np.any(source != 0.0):
        raise ValueError(
            "relaxation timescale analysis requires a closed homogeneous RateSystem "
            "(source_m3_s must be identically zero)"
        )

    offdiag_mask = ~np.eye(n_states, dtype=bool)
    if np.any(matrix[offdiag_mask] < 0.0):
        raise ValueError(
            "RateSystem.matrix_s must be a Metzler matrix (all off-diagonal rates >= 0)"
        )

    col_scale = np.max(np.abs(matrix), axis=0)
    if np.any(col_scale <= 0.0):
        raise ValueError(
            "RateSystem.matrix_s contains an all-zero column (disconnected absorbing state)"
        )

    col_err = float(np.max(np.abs(matrix.sum(axis=0)) / col_scale))
    if col_err > column_conservation_tol:
        raise ValueError(
            f"rate matrix is not column-conserved (rel error {col_err:.3e} > "
            f"{column_conservation_tol:.3e})"
        )

    closed_classes = _count_closed_communicating_classes(matrix)
    if closed_classes != 1:
        raise ValueError(
            f"rate matrix has {closed_classes} closed communicating components; "
            "unique steady-state relaxation analysis requires exactly 1 connected sink component"
        )

    equilibrated = matrix / col_scale[None, :]
    rank = int(np.linalg.matrix_rank(equilibrated))
    if rank != n_states - 1:
        raise ValueError(
            f"column-equilibrated rate matrix rank is {rank}, expected {n_states - 1} "
            "(disconnected or numerically rank-deficient CR network)"
        )

    eigvals = np.linalg.eigvals(matrix)
    order = np.argsort(np.abs(eigvals))
    sorted_eigs = np.asarray(eigvals[order], dtype=np.complex128)
    zero_mag = float(abs(sorted_eigs[0]))
    max_rate = float(np.max(col_scale))
    zero_bound = max(column_conservation_tol, 1e-10) * max_rate
    if zero_mag > zero_bound:
        raise ValueError(
            f"smallest eigenvalue magnitude {zero_mag:.3e} s^-1 exceeds zero-mode bound "
            f"{zero_bound:.3e} s^-1"
        )

    nonzero_eigs = sorted_eigs[1:]
    real_parts = np.real(nonzero_eigs)
    imag_max = float(np.max(np.abs(np.imag(nonzero_eigs))))
    if not bool(np.all(real_parts < 0.0)):
        raise ValueError(
            "non-zero CR eigenvalues must have strictly negative real parts for relaxation analysis"
        )

    decay_rates = np.sort(-real_parts)  # ascending decay rate -> descending relaxation time
    min_decay = float(decay_rates[0])
    roundoff_floor = 1e-13 * max_rate
    if min_decay <= roundoff_floor:
        raise ValueError(
            f"slowest non-zero decay rate {min_decay:.3e} s^-1 is indistinguishable from "
            f"floating-point zero (floor {roundoff_floor:.3e} s^-1)"
        )

    relax_times = 1.0 / decay_rates
    fastest = float(np.min(relax_times))
    slowest = float(np.max(relax_times))
    stiffness = slowest / fastest

    sorted_eigs.setflags(write=False)
    decay_rates.setflags(write=False)
    relax_times.setflags(write=False)
    integrator: Literal["implicit_stiff_bdf_or_radau", "explicit_non_stiff_acceptable"] = (
        "implicit_stiff_bdf_or_radau"
        if stiffness >= stiffness_threshold
        else "explicit_non_stiff_acceptable"
    )
    return KineticRelaxationDiagnostics(
        state_count=n_states,
        column_conservation_error=col_err,
        zero_mode_magnitude_s=zero_mag,
        eigenvalues_s=sorted_eigs,
        decay_rates_s=decay_rates,
        relaxation_times_s=relax_times,
        fastest_relaxation_time_s=fastest,
        slowest_relaxation_time_s=slowest,
        stiffness_ratio=stiffness,
        max_imaginary_part_s=imag_max,
        asymptotically_stable=True,
        recommended_integrator=integrator,
    )


def assess_quasi_steady_validity(
    diagnostics: KineticRelaxationDiagnostics,
    *,
    pulse_timescale_s: float,
    gate_width_s: float,
    qss_ratio_limit: float = 0.1,
) -> QuasiSteadyAssessment:
    """Assess whether stationary CR / steady-state SR430 binning is valid for a pulsed discharge."""
    if not math.isfinite(pulse_timescale_s) or pulse_timescale_s <= 0.0:
        raise ValueError("pulse_timescale_s must be finite and positive")
    if not math.isfinite(gate_width_s) or gate_width_s <= 0.0:
        raise ValueError("gate_width_s must be finite and positive")
    if not math.isfinite(qss_ratio_limit) or not (0.0 < qss_ratio_limit < 1.0):
        raise ValueError("qss_ratio_limit must lie in (0, 1)")

    slow_ratio = diagnostics.slowest_relaxation_time_s / pulse_timescale_s
    gate_pulse_ratio = gate_width_s / pulse_timescale_s
    gate_fast_ratio = gate_width_s / diagnostics.fastest_relaxation_time_s
    kinetic_qss_ok = slow_ratio <= qss_ratio_limit
    gate_smearing = gate_pulse_ratio > qss_ratio_limit
    qss_ok = kinetic_qss_ok and (not gate_smearing)

    if qss_ok:
        note = (
            f"Slowest kinetic mode ({diagnostics.slowest_relaxation_time_s:.3e} s) and SR430 "
            f"gate width ({gate_width_s:.3e} s) are both <= {qss_ratio_limit:.0%} of pulse "
            f"timescale ({pulse_timescale_s:.3e} s); instantaneous quasi-steady binning may be "
            "locally reasonable if Te(t)/ne(t) vary slowly."
        )
    else:
        reasons: list[str] = []
        if not kinetic_qss_ok:
            reasons.append(
                f"slowest kinetic mode ({diagnostics.slowest_relaxation_time_s:.3e} s) is "
                f"{slow_ratio:.2f}x the pulse timescale ({pulse_timescale_s:.3e} s)"
            )
        if gate_smearing:
            reasons.append(
                f"SR430 gate width ({gate_width_s:.3e} s) is {gate_pulse_ratio:.2f}x the pulse "
                f"timescale (temporal smearing over {gate_fast_ratio:.2f}x fastest decay time)"
            )
        note = (
            "Quasi-steady-state / stationary SR430 binning FAILS: "
            + "; ".join(reasons)
            + "; time-dependent dn/dt integration and finite-gate convolution are required."
        )
    return QuasiSteadyAssessment(
        pulse_timescale_s=pulse_timescale_s,
        gate_width_s=gate_width_s,
        slowest_relaxation_time_s=diagnostics.slowest_relaxation_time_s,
        fastest_relaxation_time_s=diagnostics.fastest_relaxation_time_s,
        slowest_to_pulse_ratio=slow_ratio,
        gate_to_pulse_ratio=gate_pulse_ratio,
        gate_to_fastest_ratio=gate_fast_ratio,
        gate_smearing_detected=gate_smearing,
        quasi_steady_valid=qss_ok,
        assessment_note=note,
    )
