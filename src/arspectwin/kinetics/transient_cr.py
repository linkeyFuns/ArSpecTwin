"""Stiff ODE transient collisional-radiative (CR) kinetics solver (V0.7-B).

Solves the closed, homogeneous time-dependent CR rate equation

    dn(t)/dt = M(t) n(t),   M(t) = M_rad + n_e(t) K(T_e(t)),

using ``scipy.integrate.solve_ivp`` with implicit stiff solvers (``Radau`` or ``BDF``)
and the exact analytic Jacobian ``J(t, n) = M(t)``.

Design and scientific guardrails (see ``docs/V06B_HIPIMS_TRANSIENT_PRESTUDY.zh.md``):
- Reuses existing frozen M2 rate-matrix assembly (``assemble_temperature_node`` and
  ``assemble_rate_matrix``) without altering any steady-state physics or default formulas.
- Explicitly splits integration across every interior ``C^0`` knot of the piecewise-linear
  ``TransientPlasmaDrive`` waveform so adaptive stiff steppers never step over short or
  delayed pulses, then stitches a piecewise continuous dense interpolant.
- Interpolates positive off-diagonal rate coefficients ``K_ij(T_e)`` log-linearly in
  ``1 / T_e`` (Arrhenius form) between temperature knots and reconstructs diagonals
  ``K_jj = -sum_{i != j} K_ij``, preserving Metzler nonnegativity and exact zero column
  sums while reducing Arrhenius midpoint interpolation error from >200% to <1%.
- Hard post-solve and dense-evaluation gates verify convergence, finiteness, particle
  conservation ``|sum(n(t)) - n_Ar| / n_Ar <= conservation_tol``, and nonnegativity.
- Explicitly declares omitted transient physics and tags all outputs
  ``simulation_assumption_only=True``, ``experimental_validation=False``.
"""

from __future__ import annotations

import math
from bisect import bisect_right
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Literal, Protocol

import numpy as np
from numpy.typing import ArrayLike, NDArray
from pydantic import ConfigDict, Field, model_validator
from scipy.integrate import solve_ivp

from arspectwin.atomic.lxcat import MappedGroundExcitation
from arspectwin.kinetics.electron_average import average_excitation_rate, maxwellian_reference
from arspectwin.kinetics.maxwellian_network import (
    GroundExcitationCoefficient,
    maxwellian_deexcitation_coefficient,
)
from arspectwin.kinetics.mixing_4s import Mapped4sMixing, MixingCoefficient
from arspectwin.kinetics.ngfsrdw_stepwise import MappedStepwiseCrossSection, OnsetPolicy
from arspectwin.kinetics.stepwise_4s4p import (
    StepwiseExcitationCoefficient,
    validate_stepwise_coefficients,
)
from arspectwin.kinetics.system import (
    PopulationConstraint,
    RateSystem,
    assemble_rate_matrix,
    solve_population,
)
from arspectwin.kinetics.temperature_node import assemble_temperature_node
from arspectwin.kinetics.temperature_rate_bundle import (
    PairedRate,
    TemperatureRateSelection,
    average_excited_rate,
)
from arspectwin.schemas import AtomicSnapshot, StrictModel

FloatArray = NDArray[np.float64]
StiffMethod = Literal["Radau", "BDF"]

TRANSIENT_MISSING_PHYSICS: tuple[str, ...] = (
    "wall_diffusion_and_quenching",
    "ar_i_ar_ii_ionization_recombination",
    "sputtered_metal_target_cooling",
    "gas_rarefaction_hydrodynamics",
)
_RADIATIVE_PROCESS_GROUPS: frozenset[str] = frozenset(
    {"radiative_4p_to_4s", "4s_resonance_ground_radiation"}
)
_ELECTRON_COLLISIONAL_PROCESS_GROUPS: frozenset[str] = frozenset(
    {
        "electron_ground_to_4s",
        "electron_ground_to_4p",
        "electron_4s_to_ground",
        "electron_4p_to_ground",
        "electron_stepwise_4s_to_4p",
        "electron_stepwise_4p_to_4s",
        "electron_4s_mixing_up",
        "electron_4s_mixing_down",
    }
)


def _is_finite_float(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


class TransientPlasmaDrive(StrictModel):
    """Declared time-dependent plasma drive waveform for closed-density transient CR."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    time_s: tuple[float, ...] = Field(min_length=2)
    electron_temperature_eV: tuple[float, ...] = Field(min_length=2)
    electron_density_m3: tuple[float, ...] = Field(min_length=2)
    neutral_argon_density_m3: float = Field(gt=0.0)
    line_of_sight_m: float = Field(gt=0.0)
    interpolation: Literal["linear"] = "linear"

    @model_validator(mode="after")
    def _validate_drive(self) -> TransientPlasmaDrive:
        n = len(self.time_s)
        if len(self.electron_temperature_eV) != n or len(self.electron_density_m3) != n:
            raise ValueError(
                "time_s, electron_temperature_eV, and electron_density_m3 must have equal length"
            )
        t_arr = np.asarray(self.time_s, dtype=np.float64)
        te_arr = np.asarray(self.electron_temperature_eV, dtype=np.float64)
        ne_arr = np.asarray(self.electron_density_m3, dtype=np.float64)
        if not (
            np.all(np.isfinite(t_arr))
            and np.all(np.isfinite(te_arr))
            and np.all(np.isfinite(ne_arr))
        ):
            raise ValueError("TransientPlasmaDrive waveforms must be finite")
        if np.any(np.diff(t_arr) <= 0.0):
            raise ValueError("TransientPlasmaDrive.time_s must be strictly increasing")
        if np.any(te_arr <= 0.0):
            raise ValueError("TransientPlasmaDrive.electron_temperature_eV must be positive")
        if np.any(ne_arr < 0.0):
            raise ValueError("TransientPlasmaDrive.electron_density_m3 must be nonnegative")
        return self

    @property
    def t_start_s(self) -> float:
        return self.time_s[0]

    @property
    def t_end_s(self) -> float:
        return self.time_s[-1]

    def evaluate(self, t_s: float) -> tuple[float, float]:
        """Return interpolated ``(T_e [eV], n_e [m^-3])`` inside ``[t_start_s, t_end_s]``."""
        if not _is_finite_float(t_s):
            raise ValueError("evaluation time t_s must be finite")
        t0, tf = self.time_s[0], self.time_s[-1]
        tol = 32.0 * np.finfo(np.float64).eps * max(abs(t0), abs(tf), 1.0)
        if t_s < t0 - tol or t_s > tf + tol:
            raise ValueError(
                f"evaluation time {t_s:.6e} s lies outside drive domain [{t0:.6e}, {tf:.6e}] s "
                "(extrapolation is forbidden)"
            )
        t_clamped = min(max(t_s, t0), tf)
        te = float(np.interp(t_clamped, self.time_s, self.electron_temperature_eV))
        ne = float(np.interp(t_clamped, self.time_s, self.electron_density_m3))
        return te, ne


class TransientRateMatrixProvider(Protocol):
    """Protocol providing a closed Metzler CR rate matrix ``M(t)`` for stiff ODE integration."""

    @property
    def state_ids(self) -> tuple[str, ...]: ...

    def rate_matrix_s(
        self, electron_temperature_eV: float, electron_density_m3: float
    ) -> FloatArray: ...


def _validate_closed_metzler_matrix(
    matrix: FloatArray,
    *,
    label: str,
    conservation_tol: float = 1e-10,
) -> None:
    if matrix.ndim != 2 or matrix.shape[0] != matrix.shape[1] or matrix.shape[0] < 2:
        raise ValueError(f"{label} must be a square matrix of size >= 2")
    if not np.all(np.isfinite(matrix)):
        raise ValueError(f"{label} must contain only finite entries")
    n = matrix.shape[0]
    offdiag = ~np.eye(n, dtype=bool)
    if np.any(matrix[offdiag] < 0.0):
        raise ValueError(f"{label} violates Metzler nonnegativity (negative off-diagonal entry)")
    col_scale = np.max(np.abs(matrix), axis=0)
    nonzero = col_scale > 0.0
    if np.any(nonzero):
        rel_err = float(np.max(np.abs(matrix.sum(axis=0)[nonzero]) / col_scale[nonzero]))
        if rel_err > conservation_tol:
            raise ValueError(
                f"{label} is not column-conserved (max rel error {rel_err:.3e} > "
                f"{conservation_tol:.3e})"
            )


@dataclass(frozen=True)
class ConstantRateMatrixProvider:
    """Exact time-invariant closed CR rate matrix wrapper (e.g. step-response E2 benchmarks)."""

    system: RateSystem

    def __post_init__(self) -> None:
        if np.any(self.system.source_m3_s != 0.0):
            raise ValueError("ConstantRateMatrixProvider requires a homogeneous system (source=0)")
        _validate_closed_metzler_matrix(
            self.system.matrix_s, label="ConstantRateMatrixProvider.matrix_s"
        )

    @property
    def state_ids(self) -> tuple[str, ...]:
        return self.system.state_ids

    def rate_matrix_s(
        self, electron_temperature_eV: float, electron_density_m3: float
    ) -> FloatArray:
        del electron_temperature_eV, electron_density_m3
        return self.system.matrix_s


@dataclass(frozen=True)
class TabulatedMaxwellianRateProvider:
    """Decomposed ``M(T_e, n_e) = M_rad + n_e * K(T_e)`` with Arrhenius-Metzler interpolation."""

    state_ids: tuple[str, ...]
    radiative_matrix_s: FloatArray
    temperature_grid_eV: FloatArray
    electron_coeff_matrices_m3_s: FloatArray
    onset_policy: OnsetPolicy
    beta_1s4: float
    beta_1s2: float

    def __post_init__(self) -> None:
        n = len(self.state_ids)
        if n < 2 or len(set(self.state_ids)) != n or any(not s.strip() for s in self.state_ids):
            raise ValueError("state_ids must contain at least 2 unique non-empty state IDs")
        for label, beta in (("beta_1s4", self.beta_1s4), ("beta_1s2", self.beta_1s2)):
            if not _is_finite_float(beta) or not 0.0 <= beta <= 1.0:
                raise ValueError(f"{label} must be finite and lie in [0, 1]")
        rad = np.asarray(self.radiative_matrix_s, dtype=np.float64).copy()
        temps = np.asarray(self.temperature_grid_eV, dtype=np.float64).copy()
        coeffs = np.asarray(self.electron_coeff_matrices_m3_s, dtype=np.float64).copy()
        if rad.shape != (n, n):
            raise ValueError("radiative_matrix_s shape must match state_ids")
        if (
            temps.ndim != 1
            or temps.size < 1
            or not np.all(np.isfinite(temps))
            or np.any(temps <= 0.0)
        ):
            raise ValueError("temperature_grid_eV must be finite, positive, and 1-D")
        if temps.size > 1 and np.any(np.diff(temps) <= 0.0):
            raise ValueError("temperature_grid_eV must be strictly increasing")
        if coeffs.shape != (temps.size, n, n):
            raise ValueError("electron_coeff_matrices_m3_s shape must be (len(T), N, N)")
        _validate_closed_metzler_matrix(rad, label="radiative_matrix_s")
        for idx in range(temps.size):
            _validate_closed_metzler_matrix(
                coeffs[idx], label=f"electron_coeff_matrices_m3_s[{idx}]"
            )
        rad.setflags(write=False)
        temps.setflags(write=False)
        coeffs.setflags(write=False)
        object.__setattr__(self, "radiative_matrix_s", rad)
        object.__setattr__(self, "temperature_grid_eV", temps)
        object.__setattr__(self, "electron_coeff_matrices_m3_s", coeffs)

    def rate_matrix_s(
        self, electron_temperature_eV: float, electron_density_m3: float
    ) -> FloatArray:
        if not _is_finite_float(electron_temperature_eV) or electron_temperature_eV <= 0.0:
            raise ValueError("electron_temperature_eV must be finite and positive")
        if not _is_finite_float(electron_density_m3) or electron_density_m3 < 0.0:
            raise ValueError("electron_density_m3 must be finite and nonnegative")

        temps = self.temperature_grid_eV
        if temps.size == 1:
            if not math.isclose(
                electron_temperature_eV, float(temps[0]), rel_tol=1e-12, abs_tol=1e-12
            ):
                raise ValueError(
                    f"T_e={electron_temperature_eV:.6g} eV does not match single knot "
                    f"{float(temps[0]):.6g} eV"
                )
            k_mat = self.electron_coeff_matrices_m3_s[0]
        else:
            t_lo, t_hi = float(temps[0]), float(temps[-1])
            tol = 32.0 * np.finfo(np.float64).eps * max(t_lo, t_hi, 1.0)
            if electron_temperature_eV < t_lo - tol or electron_temperature_eV > t_hi + tol:
                raise ValueError(
                    f"T_e={electron_temperature_eV:.6g} eV lies outside tabulated domain "
                    f"[{t_lo:.6g}, {t_hi:.6g}] eV (extrapolation is forbidden)"
                )
            t_val = min(max(electron_temperature_eV, t_lo), t_hi)
            hi_idx = int(np.searchsorted(temps, t_val, side="right"))
            hi_idx = min(max(hi_idx, 1), temps.size - 1)
            lo_idx = hi_idx - 1
            t1, t2 = float(temps[lo_idx]), float(temps[hi_idx])
            # Arrhenius interpolation: linear in 1 / T_e in log-rate space for positive
            # off-diagonal entries, with exact diagonal reconstruction for zero column sum.
            inv_w = (1.0 / t_val - 1.0 / t1) / (1.0 / t2 - 1.0 / t1)
            lin_w = (t_val - t1) / (t2 - t1)
            k1 = self.electron_coeff_matrices_m3_s[lo_idx]
            k2 = self.electron_coeff_matrices_m3_s[hi_idx]
            n = k1.shape[0]
            offdiag = ~np.eye(n, dtype=bool)
            both_pos = offdiag & (k1 > 0.0) & (k2 > 0.0)
            k_interp = np.zeros((n, n), dtype=np.float64)
            # Linear fallback for zero-valued entries; Arrhenius log-linear for positive pairs.
            k_interp[offdiag] = (1.0 - lin_w) * k1[offdiag] + lin_w * k2[offdiag]
            if np.any(both_pos):
                k_interp[both_pos] = np.exp(
                    (1.0 - inv_w) * np.log(k1[both_pos]) + inv_w * np.log(k2[both_pos])
                )
            np.fill_diagonal(k_interp, -np.sum(k_interp, axis=0))
            k_mat = k_interp
        return np.asarray(self.radiative_matrix_s + electron_density_m3 * k_mat, dtype=np.float64)


def _ground_rates_for_temperature(
    mapped: tuple[MappedGroundExcitation, ...],
    atomic: AtomicSnapshot,
    temperature_eV: float,
) -> tuple[PairedRate, ...]:
    max_energy_eV = min(process.energy_eV[-1] for process in mapped)
    distribution = maxwellian_reference(temperature_eV, max_energy_eV=max_energy_eV, points=4001)
    levels = {level.level_id: level for level in atomic.levels}
    rates: list[PairedRate] = []
    for process in mapped:
        level = levels[process.atomic_level_id]
        averaged = average_excitation_rate(process, distribution, max_uncovered_probability=1e-6)
        forward = averaged.rate_coefficient_m3_s
        reverse = maxwellian_deexcitation_coefficient(
            forward,
            gap_eV=level.energy_eV,
            temperature_eV=temperature_eV,
            lower_degeneracy=1,
            upper_degeneracy=level.degeneracy,
        )
        rates.append(
            PairedRate(
                family="ground",
                process_id=process.process_id,
                lower_level_id="ar-i-ground",
                upper_level_id=level.level_id,
                electron_temperature_eV=temperature_eV,
                onset_policy="shared_ground",
                atomic_gap_eV=level.energy_eV,
                nominal_threshold_eV=process.threshold_eV,
                lower_degeneracy=1,
                upper_degeneracy=level.degeneracy,
                excitation_m3_s=forward,
                deexcitation_m3_s=reverse,
                origin="direct_average",
            )
        )
    return tuple(rates)


def build_maxwellian_transient_provider(
    *,
    atomic: AtomicSnapshot,
    resonance: AtomicSnapshot,
    resonance_1s4_id: str,
    resonance_1s2_id: str,
    ground_mapped: tuple[MappedGroundExcitation, ...],
    stepwise_mapped: tuple[MappedStepwiseCrossSection, ...],
    mixing_mapped: tuple[Mapped4sMixing, ...],
    temperature_grid_eV: ArrayLike,
    beta_1s4: float,
    beta_1s2: float,
    onset_policy: OnsetPolicy = "zero_onset",
) -> TabulatedMaxwellianRateProvider:
    """Precompute exact ``M_rad`` and ``K(T_e)`` tables using frozen M2 node assembly."""
    temps = np.asarray(temperature_grid_eV, dtype=np.float64)
    if temps.ndim != 1 or temps.size < 1 or not np.all(np.isfinite(temps)) or np.any(temps <= 0.0):
        raise ValueError("temperature_grid_eV must be a finite positive 1-D array")
    if temps.size > 1 and np.any(np.diff(temps) <= 0.0):
        raise ValueError("temperature_grid_eV must be strictly increasing")
    for label, beta in (("beta_1s4", beta_1s4), ("beta_1s2", beta_1s2)):
        if not _is_finite_float(beta) or not 0.0 <= beta <= 1.0:
            raise ValueError(f"{label} must be finite and lie in [0, 1]")

    state_ids: tuple[str, ...] | None = None
    rad_matrix: FloatArray | None = None
    coeff_mats: list[FloatArray] = []

    for te in temps.tolist():
        ground_rows = _ground_rates_for_temperature(ground_mapped, atomic, te)
        stepwise_rows = [
            average_excited_rate(item, atomic, te, onset_policy=onset_policy)[0]
            for item in stepwise_mapped
        ]
        mixing_rows = [
            average_excited_rate(item, atomic, te, onset_policy=onset_policy)[0]
            for item in mixing_mapped
        ]
        ground_coeffs = tuple(
            GroundExcitationCoefficient(
                r.process_id, r.upper_level_id, r.nominal_threshold_eV, r.excitation_m3_s
            )
            for r in ground_rows
        )
        stepwise_coeffs = tuple(
            StepwiseExcitationCoefficient(
                r.process_id,
                r.lower_level_id,
                r.upper_level_id,
                r.atomic_gap_eV,
                r.excitation_m3_s,
            )
            for r in stepwise_rows
        )
        validate_stepwise_coefficients(atomic, stepwise_coeffs, coverage_mode="declared_subset")
        mixing_coeffs = tuple(
            MixingCoefficient(
                r.process_id,
                r.lower_level_id,
                r.upper_level_id,
                r.atomic_gap_eV,
                r.excitation_m3_s,
            )
            for r in mixing_rows
        )
        selected = TemperatureRateSelection(
            electron_temperature_eV=te,
            onset_policy=onset_policy,
            ground=ground_coeffs,
            stepwise=stepwise_coeffs,
            mixing=mixing_coeffs,
            coverage_mode="strict",
            missing_pairs=(),
            coverage_basis="frozen_14_34_6",
            expected_stepwise_pairs=tuple(
                (c.lower_level_id, c.upper_level_id) for c in stepwise_coeffs
            ),
        )
        # Assemble at unit n_e = 1.0 m^-3 and partition via explicit fail-closed process groups.
        network = assemble_temperature_node(
            atomic,
            resonance,
            selected,
            electron_density_m3=1.0,
            escape_factors={resonance_1s4_id: beta_1s4, resonance_1s2_id: beta_1s2},
        )
        unknown_groups = {
            p.process_group
            for p in network.active_processes
            if p.process_group not in _RADIATIVE_PROCESS_GROUPS
            and p.process_group not in _ELECTRON_COLLISIONAL_PROCESS_GROUPS
        }
        if unknown_groups:
            raise ValueError(
                f"unclassified M2 process_group(s) in transient decomposition: "
                f"{sorted(unknown_groups)}"
            )
        rad_procs = tuple(
            p for p in network.active_processes if p.process_group in _RADIATIVE_PROCESS_GROUPS
        )
        coll_procs = tuple(
            p
            for p in network.active_processes
            if p.process_group in _ELECTRON_COLLISIONAL_PROCESS_GROUPS
        )
        rad_sys = assemble_rate_matrix(network.system.state_ids, rad_procs)
        coll_sys = assemble_rate_matrix(network.system.state_ids, coll_procs)
        if state_ids is None:
            state_ids = network.system.state_ids
            rad_matrix = rad_sys.matrix_s.copy()
        else:
            if network.system.state_ids != state_ids:
                raise ValueError("inconsistent state_ids across temperature knots")
            if rad_matrix is None or not np.allclose(
                rad_sys.matrix_s, rad_matrix, rtol=1e-13, atol=0.0
            ):
                raise ValueError("radiative matrix unexpectedly varied across temperature knots")
        coeff_mats.append(coll_sys.matrix_s.copy())

    if state_ids is None or rad_matrix is None:
        raise ValueError("failed to assemble transient rate provider")
    return TabulatedMaxwellianRateProvider(
        state_ids=state_ids,
        radiative_matrix_s=rad_matrix,
        temperature_grid_eV=temps,
        electron_coeff_matrices_m3_s=np.stack(coeff_mats, axis=0),
        onset_policy=onset_policy,
        beta_1s4=beta_1s4,
        beta_1s2=beta_1s2,
    )


class _PiecewiseDenseSolution:
    """Stitched continuous ODE dense output across piecewise-smooth drive segments."""

    def __init__(
        self,
        segment_edges: tuple[float, ...],
        segment_solvers: tuple[Callable[[FloatArray], FloatArray], ...],
        total_density_m3: float,
    ) -> None:
        self._edges = segment_edges
        self._solvers = segment_solvers
        self._n_total = total_density_m3

    def __call__(self, t_query: FloatArray) -> FloatArray:
        # Returns shape (len(t_query), N) in physical density m^-3.
        n_q = t_query.size
        first_eval = np.asarray(self._solvers[0](np.array([self._edges[0]])), dtype=np.float64)
        n_states = int(first_eval.shape[0])
        out = np.empty((n_q, n_states), dtype=np.float64)
        n_segs = len(self._solvers)
        for idx, t_val in enumerate(t_query.tolist()):
            seg_idx = bisect_right(self._edges, t_val) - 1
            seg_idx = min(max(seg_idx, 0), n_segs - 1)
            seg_lo = self._edges[seg_idx]
            seg_hi = self._edges[seg_idx + 1]
            t_clamped = min(max(t_val, seg_lo), seg_hi)
            val = np.asarray(self._solvers[seg_idx](np.array([t_clamped])), dtype=np.float64)
            out[idx] = val[:, 0] * self._n_total
        return out


@dataclass(frozen=True)
class TransientCRSolution:
    """Verified stiff-ODE transient CR population trajectory with gated dense evaluation."""

    state_ids: tuple[str, ...]
    time_s: FloatArray
    populations_m3: FloatArray
    total_density_m3: float
    line_of_sight_m: float
    method: StiffMethod
    rtol: float
    atol_rel: float
    conservation_tol: float
    negativity_tol: float
    nfev: int
    njev: int
    nlu: int
    segment_count: int
    max_conservation_error: float
    min_raw_population_m3: float
    _dense_solution: _PiecewiseDenseSolution
    drive_knots_s: tuple[float, ...] = ()
    ode_step_times_s: FloatArray | None = None
    missing_physics: tuple[str, ...] = TRANSIENT_MISSING_PHYSICS
    evidence_level: Literal["E2", "E3"] = "E3"
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False

    def evaluate_at(self, times_s: ArrayLike) -> FloatArray:
        """Evaluate gated piecewise dense ODE interpolant inside ``[time_s[0], time_s[-1]]``."""
        arr = np.asarray(times_s, dtype=np.float64)
        scalar = arr.ndim == 0
        t_vec = np.atleast_1d(arr)
        if t_vec.ndim != 1 or t_vec.size == 0 or not np.all(np.isfinite(t_vec)):
            raise ValueError("times_s must be a non-empty finite scalar or 1-D array")
        t0, tf = float(self.time_s[0]), float(self.time_s[-1])
        tol = 32.0 * np.finfo(np.float64).eps * max(abs(t0), abs(tf), 1.0)
        if float(np.min(t_vec)) < t0 - tol or float(np.max(t_vec)) > tf + tol:
            raise ValueError(
                f"requested evaluation times lie outside solved span [{t0:.6e}, {tf:.6e}] s"
            )
        t_clamped = np.clip(t_vec, t0, tf)
        raw = self._dense_solution(t_clamped)
        if not np.all(np.isfinite(raw)):
            raise ValueError("dense transient CR interpolant produced non-finite values")
        min_raw = float(np.min(raw))
        if min_raw < -self.negativity_tol * self.total_density_m3:
            raise ValueError(
                f"dense transient CR negativity gate failed: min population {min_raw:.3e} m^-3 < "
                f"-{self.negativity_tol:.3e} * n_total"
            )
        clamped = np.asarray(np.maximum(raw, 0.0), dtype=np.float64)
        cons_err = float(
            np.max(np.abs(np.sum(clamped, axis=1) - self.total_density_m3) / self.total_density_m3)
        )
        if cons_err > self.conservation_tol:
            raise ValueError(
                f"dense transient CR particle conservation gate failed: {cons_err:.3e} > "
                f"{self.conservation_tol:.3e}"
            )
        return np.asarray(clamped[0], dtype=np.float64) if scalar else clamped

    def population_dict_at(self, index: int) -> dict[str, float]:
        row = self.populations_m3[index]
        return {sid: float(val) for sid, val in zip(self.state_ids, row, strict=True)}


@dataclass(frozen=True)
class TransientQSSComparison:
    """Point-by-point comparison between transient CR trajectory and instantaneous QSS."""

    time_s: FloatArray
    qss_populations_m3: FloatArray
    excited_l2_relative_lag: FloatArray
    max_excited_relative_lag: float
    peak_lag_time_s: float
    ground_state_id: str


def _normalize_initial_populations(
    state_ids: tuple[str, ...],
    initial_populations_m3: Mapping[str, float] | ArrayLike,
    total_density_m3: float,
    conservation_tol: float,
) -> FloatArray:
    if isinstance(initial_populations_m3, Mapping):
        if set(initial_populations_m3.keys()) != set(state_ids):
            raise ValueError("initial_populations_m3 keys must exactly match provider.state_ids")
        y0 = np.asarray([float(initial_populations_m3[s]) for s in state_ids], dtype=np.float64)
    else:
        y0 = np.asarray(initial_populations_m3, dtype=np.float64)
    if y0.ndim != 1 or y0.shape != (len(state_ids),):
        raise ValueError("initial_populations_m3 shape must match state count")
    if not np.all(np.isfinite(y0)) or np.any(y0 < 0.0):
        raise ValueError("initial_populations_m3 must be finite and nonnegative")
    rel_err = abs(float(np.sum(y0)) - total_density_m3) / total_density_m3
    if rel_err > conservation_tol:
        raise ValueError(
            f"initial_populations_m3 sum conservation error {rel_err:.3e} > {conservation_tol:.3e}"
        )
    return y0


def solve_transient_cr(
    provider: TransientRateMatrixProvider,
    drive: TransientPlasmaDrive,
    *,
    initial_populations_m3: Mapping[str, float] | ArrayLike,
    eval_times_s: ArrayLike,
    method: StiffMethod = "Radau",
    rtol: float = 1e-8,
    atol_rel: float = 1e-16,
    conservation_tol: float = 1e-7,
    negativity_tol: float = 1e-10,
    max_step_s: float | None = None,
) -> TransientCRSolution:
    """Integrate ``dn/dt = M(t) n`` piecewise across drive knots with an implicit stiff solver."""
    if method not in ("Radau", "BDF"):
        raise ValueError("solve_transient_cr requires an implicit stiff method ('Radau' or 'BDF')")
    for name, val in (
        ("rtol", rtol),
        ("atol_rel", atol_rel),
        ("conservation_tol", conservation_tol),
        ("negativity_tol", negativity_tol),
    ):
        if not _is_finite_float(val) or val <= 0.0:
            raise ValueError(f"{name} must be finite and positive")
    if max_step_s is not None and (not _is_finite_float(max_step_s) or max_step_s <= 0.0):
        raise ValueError("max_step_s must be finite and positive when provided")

    t_eval = np.asarray(eval_times_s, dtype=np.float64)
    if t_eval.ndim != 1 or t_eval.size < 2 or not np.all(np.isfinite(t_eval)):
        raise ValueError("eval_times_s must be a finite 1-D array with at least 2 points")
    if np.any(np.diff(t_eval) <= 0.0):
        raise ValueError("eval_times_s must be strictly increasing")
    if float(t_eval[0]) < drive.t_start_s or float(t_eval[-1]) > drive.t_end_s:
        raise ValueError("eval_times_s must lie inside [drive.t_start_s, drive.t_end_s]")

    n_total = drive.neutral_argon_density_m3
    y0 = _normalize_initial_populations(
        provider.state_ids, initial_populations_m3, n_total, conservation_tol
    )

    # Validate matrix accessibility across all declared drive knots before integration.
    for te_chk, ne_chk in zip(
        drive.electron_temperature_eV, drive.electron_density_m3, strict=True
    ):
        provider.rate_matrix_s(te_chk, ne_chk)

    def _rhs(t_val: float, y_vec: FloatArray) -> FloatArray:
        te, ne = drive.evaluate(t_val)
        mat = provider.rate_matrix_s(te, ne)
        return np.asarray(mat @ y_vec, dtype=np.float64)

    def _jac(t_val: float, y_vec: FloatArray) -> FloatArray:
        del y_vec
        te, ne = drive.evaluate(t_val)
        return provider.rate_matrix_s(te, ne)

    # Split integration explicitly at every interior C^0 corner of drive.time_s so adaptive
    # stiff steppers can NEVER step over short or delayed HiPIMS pulses (C1).
    t_start = float(t_eval[0])
    t_end = float(t_eval[-1])
    interior_knots = [t_k for t_k in drive.time_s if t_start < t_k < t_end]
    segment_edges = tuple([t_start, *interior_knots, t_end])

    u_curr = y0 / n_total
    seg_solvers: list[Callable[[FloatArray], FloatArray]] = []
    step_time_chunks: list[FloatArray] = []
    nfev_tot = 0
    njev_tot = 0
    nlu_tot = 0
    min_raw_all = float(np.min(y0))

    for seg_lo, seg_hi in zip(segment_edges[:-1], segment_edges[1:], strict=True):
        ivp_kwargs: dict[str, object] = {
            "method": method,
            "jac": _jac,
            "dense_output": True,
            "rtol": rtol,
            "atol": atol_rel,
        }
        if max_step_s is not None:
            ivp_kwargs["max_step"] = max_step_s
        sol = solve_ivp(_rhs, (seg_lo, seg_hi), u_curr, **ivp_kwargs)
        if not sol.success or sol.sol is None:
            raise ValueError(
                f"stiff transient CR ODE integration failed on [{seg_lo:.3e}, {seg_hi:.3e}] s: "
                f"{sol.message}"
            )
        seg_raw = np.asarray(sol.y, dtype=np.float64) * n_total
        if not np.all(np.isfinite(seg_raw)):
            raise ValueError("transient CR solver produced non-finite population values")
        min_raw_all = min(min_raw_all, float(np.min(seg_raw)))
        if min_raw_all < -negativity_tol * n_total:
            raise ValueError(
                f"transient CR negativity gate failed: min population {min_raw_all:.3e} m^-3 < "
                f"-{negativity_tol:.3e} * n_total"
            )
        seg_solvers.append(sol.sol)
        step_time_chunks.append(np.asarray(sol.t, dtype=np.float64))
        nfev_tot += int(sol.nfev)
        njev_tot += int(sol.njev)
        nlu_tot += int(sol.nlu)
        u_curr = np.asarray(sol.y[:, -1], dtype=np.float64)

    ode_steps = np.unique(np.concatenate(step_time_chunks))
    ode_steps.setflags(write=False)

    piecewise_dense = _PiecewiseDenseSolution(segment_edges, tuple(seg_solvers), n_total)
    raw_pop = piecewise_dense(t_eval)
    if not np.all(np.isfinite(raw_pop)):
        raise ValueError("transient CR evaluation produced non-finite population values")

    min_raw = min(min_raw_all, float(np.min(raw_pop)))
    if min_raw < -negativity_tol * n_total:
        raise ValueError(
            f"transient CR negativity gate failed: min population {min_raw:.3e} m^-3 < "
            f"-{negativity_tol:.3e} * n_total"
        )

    clamped_pop = np.asarray(np.maximum(raw_pop, 0.0), dtype=np.float64)
    cons_errors = np.abs(np.sum(clamped_pop, axis=1) - n_total) / n_total
    max_cons_err = float(np.max(cons_errors))
    if max_cons_err > conservation_tol:
        raise ValueError(
            f"transient CR particle conservation gate failed: max rel error "
            f"{max_cons_err:.3e} > {conservation_tol:.3e}"
        )

    t_out = t_eval.copy()
    t_out.setflags(write=False)
    clamped_pop.setflags(write=False)

    return TransientCRSolution(
        state_ids=provider.state_ids,
        time_s=t_out,
        populations_m3=clamped_pop,
        total_density_m3=n_total,
        line_of_sight_m=drive.line_of_sight_m,
        method=method,
        rtol=rtol,
        atol_rel=atol_rel,
        conservation_tol=conservation_tol,
        negativity_tol=negativity_tol,
        nfev=nfev_tot,
        njev=njev_tot,
        nlu=nlu_tot,
        segment_count=len(seg_solvers),
        max_conservation_error=max_cons_err,
        min_raw_population_m3=min_raw,
        _dense_solution=piecewise_dense,
        drive_knots_s=segment_edges,
        ode_step_times_s=ode_steps,
    )


def compare_transient_against_qss(
    solution: TransientCRSolution,
    provider: TransientRateMatrixProvider,
    drive: TransientPlasmaDrive,
    *,
    ground_state_id: str | None = None,
) -> TransientQSSComparison:
    """Compute instantaneous stationary QSS populations and excited-state relative lag."""
    if provider.state_ids != solution.state_ids:
        raise ValueError("provider.state_ids must exactly match solution.state_ids")
    if not math.isclose(
        solution.total_density_m3, drive.neutral_argon_density_m3, rel_tol=1e-12, abs_tol=0.0
    ):
        raise ValueError(
            "solution.total_density_m3 does not match drive.neutral_argon_density_m3"
        )

    if ground_state_id is None:
        g_id = "ar-i-ground" if "ar-i-ground" in solution.state_ids else solution.state_ids[0]
    else:
        if ground_state_id not in solution.state_ids:
            raise ValueError(f"ground_state_id={ground_state_id!r} not in solution.state_ids")
        g_id = ground_state_id
    ground_idx = solution.state_ids.index(g_id)
    excited_mask = np.ones(len(solution.state_ids), dtype=bool)
    excited_mask[ground_idx] = False

    n_t = solution.time_s.size
    n_s = len(solution.state_ids)
    qss = np.empty((n_t, n_s), dtype=np.float64)
    constraint = PopulationConstraint(total_density_m3=drive.neutral_argon_density_m3)
    zeros_src = np.zeros(n_s, dtype=np.float64)

    for idx, t_val in enumerate(solution.time_s.tolist()):
        te, ne = drive.evaluate(t_val)
        if ne <= 0.0:
            raise ValueError(
                f"instantaneous stationary QSS is undefined at t={t_val:.3e} s where n_e=0 "
                "(closed CR matrix with metastables has rank < N - 1 without electron collisions)"
            )
        mat = provider.rate_matrix_s(te, ne)
        sys_t = RateSystem(solution.state_ids, mat, zeros_src)
        try:
            qss[idx] = solve_population(sys_t, constraint).population_m3
        except ValueError as error:
            raise ValueError(
                f"instantaneous stationary QSS is undefined at t={t_val:.3e} s "
                f"(T_e={te:.3g} eV, n_e={ne:.3e} m^-3): {error}"
            ) from error

    exc_trans = solution.populations_m3[:, excited_mask]
    exc_qss = qss[:, excited_mask]
    diff_norm = np.linalg.norm(exc_trans - exc_qss, axis=1)
    ref_norm = np.maximum(np.linalg.norm(exc_qss, axis=1), 1e-30)
    rel_lag = np.asarray(diff_norm / ref_norm, dtype=np.float64)
    peak_idx = int(np.argmax(rel_lag))

    qss.setflags(write=False)
    rel_lag.setflags(write=False)
    return TransientQSSComparison(
        time_s=solution.time_s,
        qss_populations_m3=qss,
        excited_l2_relative_lag=rel_lag,
        max_excited_relative_lag=float(rel_lag[peak_idx]),
        peak_lag_time_s=float(solution.time_s[peak_idx]),
        ground_state_id=g_id,
    )
