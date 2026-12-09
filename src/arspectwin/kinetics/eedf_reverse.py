"""Klein-Rosseland reverse (superelastic de-excitation) cross sections and EEDF rate averages.

Formula source:
    Klein-Rosseland microscopic reversibility (e.g., Hagelaar, *Physics of Plasmas* 32,
    043501, 2025, Eq. 27, doi:10.1063/5.0253023):

        sigma_{u->l}(E) = (g_l / g_u) * ((E + dE) / E) * sigma_{l->u}(E + dE),   E > 0

Units:
    - Electron energy ``E`` and reversible energy gap ``dE``: eV
    - Cross section ``sigma``: m^2
    - Rate coefficient ``k = int sigma(E) * sqrt(2 * e * E / m_e) * P(E) dE``: m^3 / s
    - EEDF ``P(E)``: eV^-1

Applicability & boundaries:
    - Valid only for state-resolved forward/reverse electron-impact transition pairs with
      verified statistical weights ``g_l``, ``g_u``. Must not be applied to momentum-transfer
      cross sections or lumped multi-state cross sections.
    - Requires explicit ``energy_gap_convention`` (``"atomic_gap"`` or
      ``"nominal_threshold"``); raw forward cross-section tables are never shifted or
      extrapolated.
    - All outputs retain ``review_status="unreviewed"`` and
      ``simulation_assumption_only=True`` until source physics review is granted.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal, cast

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.constants import elementary_charge, m_e

from arspectwin.atomic.lxcat import MappedGroundExcitation
from arspectwin.kinetics.electron_average import (
    EnergyProbabilityDensity,
    ExcitationTable,
)
from arspectwin.kinetics.mixing_4s import Mapped4sMixing
from arspectwin.kinetics.ngfsrdw_stepwise import MappedStepwiseCrossSection
from arspectwin.schemas import AtomicSnapshot

FloatArray = NDArray[np.float64]

KLEIN_ROSSELAND_FORMULA_VERSION = "klein_rosseland_v1"
EnergyGapConvention = Literal["atomic_gap", "nominal_threshold"]
ProcessFamily = Literal["ground", "stepwise", "mixing"]

_VELOCITY = float(np.sqrt(2.0 * elementary_charge / m_e))
_NODES, _WEIGHTS = np.polynomial.legendre.leggauss(4)


@dataclass(frozen=True)
class EEDFReverseCrossSection:
    """Pointwise Klein-Rosseland de-excitation cross section on an explicit E > 0 grid."""

    process_id: str
    family: ProcessFamily
    lower_level_id: str
    upper_level_id: str
    energy_eV: tuple[float, ...]
    cross_section_m2: tuple[float, ...]
    energy_gap_eV: float
    energy_gap_convention: EnergyGapConvention
    atomic_gap_eV: float
    nominal_threshold_eV: float
    lower_degeneracy: int
    upper_degeneracy: int
    formula_version: str = KLEIN_ROSSELAND_FORMULA_VERSION
    source_cross_section_sha256: str | None = None
    review_status: str = "unreviewed"
    simulation_assumption_only: bool = True


@dataclass(frozen=True)
class ElectronReverseRateAverage:
    """EEDF-averaged de-excitation rate coefficient with coverage and provenance metadata."""

    process_id: str
    family: ProcessFamily
    lower_level_id: str
    upper_level_id: str
    rate_coefficient_m3_s: float
    integration_min_eV: float
    integration_max_eV: float
    represented_probability: float
    uncovered_probability: float
    energy_gap_eV: float
    energy_gap_convention: EnergyGapConvention
    atomic_gap_eV: float
    nominal_threshold_eV: float
    lower_degeneracy: int
    upper_degeneracy: int
    formula_version: str = KLEIN_ROSSELAND_FORMULA_VERSION
    source_cross_section_sha256: str | None = None
    review_status: str = "unreviewed"
    simulation_assumption_only: bool = True
    tail_rate_error_bounded: bool = False


@dataclass(frozen=True)
class _ResolvedProcess:
    process_id: str
    family: ProcessFamily
    lower_level_id: str
    upper_level_id: str
    lower_degeneracy: int
    upper_degeneracy: int
    atomic_gap_eV: float
    nominal_threshold_eV: float
    energy_eV: FloatArray
    sigma_m2: FloatArray


def _validate_energy_gap_convention(convention: EnergyGapConvention) -> EnergyGapConvention:
    if convention not in ("atomic_gap", "nominal_threshold"):
        raise ValueError(
            "energy_gap_convention must be explicitly 'atomic_gap' or 'nominal_threshold'"
        )
    return convention


def _validate_forward_table(table: ExcitationTable) -> tuple[FloatArray, FloatArray, float]:
    energy = np.asarray(table.energy_eV, dtype=np.float64)
    sigma = np.asarray(table.cross_section_m2, dtype=np.float64)
    threshold = table.threshold_eV
    if (
        threshold is None
        or not math.isfinite(threshold)
        or threshold <= 0.0
        or energy.ndim != 1
        or sigma.shape != energy.shape
        or energy.size < 2
        or not np.all(np.isfinite(energy))
        or not np.all(np.isfinite(sigma))
        or np.any(energy < 0.0)
        or np.any(np.diff(energy) <= 0.0)
        or np.any(sigma < 0.0)
        or energy[0] > threshold
        or energy[-1] <= threshold
        or np.any(sigma[energy < threshold] != 0.0)
    ):
        raise ValueError("invalid forward excitation cross section or unrepresented threshold")
    if float(np.interp(threshold, energy, sigma)) != 0.0:
        raise ValueError("forward cross section must vanish at positive excitation threshold")
    return energy, sigma, float(threshold)


def _resolve_process(
    mapped: MappedGroundExcitation | MappedStepwiseCrossSection | Mapped4sMixing,
    atomic: AtomicSnapshot,
    *,
    ground_state_id: str = "ar-i-ground",
    ground_degeneracy: int = 1,
) -> _ResolvedProcess:
    levels = {level.level_id: level for level in atomic.levels}
    if isinstance(mapped, MappedGroundExcitation):
        ground = next((lvl for lvl in atomic.levels if lvl.energy_eV == 0.0), None)
        if mapped.atomic_level_id not in levels:
            raise ValueError(f"unknown upper level id: {mapped.atomic_level_id!r}")
        hi = levels[mapped.atomic_level_id]
        if ground is not None:
            lo_id = ground.level_id
            lo_deg = int(ground.degeneracy)
            lo_energy = float(ground.energy_eV)
        else:
            if not ground_state_id.strip() or ground_state_id in levels or ground_degeneracy <= 0:
                raise ValueError("valid ground reservoir id and positive degeneracy required")
            lo_id = ground_state_id
            lo_deg = int(ground_degeneracy)
            lo_energy = 0.0
        family: ProcessFamily = "ground"
        process_id = mapped.process_id
        table: ExcitationTable = mapped
    elif isinstance(mapped, MappedStepwiseCrossSection):
        if mapped.lower_level_id not in levels or mapped.upper_level_id not in levels:
            raise ValueError("mapped stepwise levels missing from atomic snapshot")
        lo = levels[mapped.lower_level_id]
        hi = levels[mapped.upper_level_id]
        lo_id, lo_deg, lo_energy = lo.level_id, int(lo.degeneracy), float(lo.energy_eV)
        family = "stepwise"
        process_id = mapped.process.process_id
        table = mapped.process
    elif isinstance(mapped, Mapped4sMixing):
        if mapped.lower_level_id not in levels or mapped.upper_level_id not in levels:
            raise ValueError("mapped mixing levels missing from atomic snapshot")
        lo = levels[mapped.lower_level_id]
        hi = levels[mapped.upper_level_id]
        lo_id, lo_deg, lo_energy = lo.level_id, int(lo.degeneracy), float(lo.energy_eV)
        family = "mixing"
        process_id = mapped.process.process_id
        table = mapped.process
    else:
        raise TypeError("unsupported mapped cross-section type")

    atomic_gap = float(hi.energy_eV - lo_energy)
    if not math.isfinite(atomic_gap) or atomic_gap <= 0.0:
        raise ValueError("atomic energy gap must be finite and positive")
    if not isinstance(mapped, MappedGroundExcitation) and not math.isclose(
        atomic_gap, mapped.atomic_gap_eV, rel_tol=1e-12, abs_tol=1e-12
    ):
        raise ValueError("mapped atomic_gap_eV does not match atomic snapshot levels")
    if lo_deg <= 0 or hi.degeneracy <= 0:
        raise ValueError("positive integer level degeneracies required")

    energy, sigma, threshold = _validate_forward_table(table)
    return _ResolvedProcess(
        process_id=process_id,
        family=family,
        lower_level_id=lo_id,
        upper_level_id=hi.level_id,
        lower_degeneracy=lo_deg,
        upper_degeneracy=int(hi.degeneracy),
        atomic_gap_eV=atomic_gap,
        nominal_threshold_eV=threshold,
        energy_eV=energy,
        sigma_m2=sigma,
    )


def _select_energy_gap(resolved: _ResolvedProcess, convention: EnergyGapConvention) -> float:
    if convention == "atomic_gap":
        return resolved.atomic_gap_eV
    return resolved.nominal_threshold_eV


def klein_rosseland_cross_section(
    mapped: MappedGroundExcitation | MappedStepwiseCrossSection | Mapped4sMixing,
    atomic: AtomicSnapshot,
    evaluation_energy_eV: ArrayLike,
    *,
    energy_gap_convention: EnergyGapConvention,
    source_cross_section_sha256: str | None = None,
) -> EEDFReverseCrossSection:
    """Evaluate Klein-Rosseland de-excitation cross section on an explicit E > 0 grid.

    Rejects ``E <= 0`` (where ``(E + dE) / E`` diverges) and rejects evaluations where
    ``E + dE`` exceeds the tabulated forward cross-section upper energy bound (no
    high-energy extrapolation).
    """

    convention = _validate_energy_gap_convention(energy_gap_convention)
    resolved = _resolve_process(mapped, atomic)
    delta_e = _select_energy_gap(resolved, convention)

    eval_e = np.asarray(evaluation_energy_eV, dtype=np.float64)
    if (
        eval_e.ndim != 1
        or eval_e.size == 0
        or not np.all(np.isfinite(eval_e))
        or np.any(eval_e <= 0.0)
        or (eval_e.size > 1 and np.any(np.diff(eval_e) <= 0.0))
    ):
        raise ValueError(
            "evaluation_energy_eV must be a finite, strictly positive increasing 1-D array"
        )
    if float(eval_e[-1] + delta_e) > float(resolved.energy_eV[-1]):
        raise ValueError("shifted evaluation energy exceeds forward cross-section upper bound")

    shifted = eval_e + delta_e
    sigma_up = np.where(
        shifted < resolved.nominal_threshold_eV,
        0.0,
        np.interp(shifted, resolved.energy_eV, resolved.sigma_m2),
    )
    weight_ratio = float(resolved.lower_degeneracy) / float(resolved.upper_degeneracy)
    sigma_down = weight_ratio * (shifted / eval_e) * sigma_up
    if not np.all(np.isfinite(sigma_down)) or np.any(sigma_down < 0.0):
        raise ValueError("invalid nonfinite or negative reverse cross section")

    return EEDFReverseCrossSection(
        process_id=resolved.process_id,
        family=resolved.family,
        lower_level_id=resolved.lower_level_id,
        upper_level_id=resolved.upper_level_id,
        energy_eV=tuple(float(x) for x in eval_e),
        cross_section_m2=tuple(float(x) for x in sigma_down),
        energy_gap_eV=delta_e,
        energy_gap_convention=convention,
        atomic_gap_eV=resolved.atomic_gap_eV,
        nominal_threshold_eV=resolved.nominal_threshold_eV,
        lower_degeneracy=resolved.lower_degeneracy,
        upper_degeneracy=resolved.upper_degeneracy,
        source_cross_section_sha256=source_cross_section_sha256,
    )


def reverse_rate_from_eedf(
    mapped: MappedGroundExcitation | MappedStepwiseCrossSection | Mapped4sMixing,
    atomic: AtomicSnapshot,
    distribution: EnergyProbabilityDensity,
    *,
    energy_gap_convention: EnergyGapConvention,
    max_uncovered_probability: float = 1e-6,
    source_cross_section_sha256: str | None = None,
) -> ElectronReverseRateAverage:
    """Integrate the Klein-Rosseland de-excitation rate over an explicit EEDF.

    Uses the substitution ``u = sqrt(E)`` (``dE = 2 u du``), which cancels the ``1/E``
    threshold factor against ``v(E) ~ sqrt(E)`` so the integrand is smooth at ``E -> 0``
    and piecewise polynomial of degree <= 6 on each breakpoint interval. Four-point
    Gauss-Legendre quadrature is exact for these piecewise-linear tables.
    """

    convention = _validate_energy_gap_convention(energy_gap_convention)
    if not math.isfinite(max_uncovered_probability) or not 0.0 <= max_uncovered_probability < 1.0:
        raise ValueError("uncovered probability tolerance must be finite in [0, 1)")

    resolved = _resolve_process(mapped, atomic)
    delta_e = _select_energy_gap(resolved, convention)
    max_supported_reverse_eV = float(resolved.energy_eV[-1]) - delta_e
    if max_supported_reverse_eV <= 0.0:
        raise ValueError("forward cross-section upper bound does not exceed reversible energy gap")

    grid = np.asarray(distribution.energy_eV, dtype=np.float64)
    pdf = np.asarray(distribution.probability_per_eV, dtype=np.float64)
    uncovered = distribution.omitted_probability
    if max_supported_reverse_eV < float(grid[-1]):
        tail_grid = np.concatenate(
            ([max_supported_reverse_eV], grid[grid > max_supported_reverse_eV])
        )
        uncovered += float(np.trapezoid(np.interp(tail_grid, grid, pdf), tail_grid))
    if uncovered > max_uncovered_probability:
        raise ValueError(f"uncovered probability {uncovered:.8g} exceeds allowed tail")

    upper = min(max_supported_reverse_eV, float(grid[-1]))
    lower = max(0.0, resolved.nominal_threshold_eV - delta_e)
    rate = 0.0
    if upper > lower:
        shifted_energy = resolved.energy_eV - delta_e
        breaks = np.unique(
            np.concatenate(
                (
                    [lower, upper],
                    shifted_energy[(shifted_energy > lower) & (shifted_energy < upper)],
                    grid[(grid > lower) & (grid < upper)],
                )
            )
        )
        u = np.sqrt(breaks)
        half = np.diff(u) / 2.0
        nodes = (u[1:] + u[:-1])[:, None] / 2.0 + half[:, None] * _NODES
        samples = nodes**2
        shifted_samples = samples + delta_e
        sigma_up = np.where(
            shifted_samples < resolved.nominal_threshold_eV,
            0.0,
            np.interp(shifted_samples, resolved.energy_eV, resolved.sigma_m2),
        )
        weight_ratio = float(resolved.lower_degeneracy) / float(resolved.upper_degeneracy)
        # 2 * u^2 * (1 / u^2) * (u^2 + dE) = 2 * (u^2 + dE); degree <= 6 in u.
        values = (
            2.0
            * weight_ratio
            * (samples + delta_e)
            * sigma_up
            * np.interp(samples, grid, pdf)
        )
        rate = _VELOCITY * float(np.sum(half * (values @ _WEIGHTS)))

    if not math.isfinite(rate) or rate < 0.0:
        raise ValueError("reverse rate average overflow or invalid result")

    return ElectronReverseRateAverage(
        process_id=resolved.process_id,
        family=resolved.family,
        lower_level_id=resolved.lower_level_id,
        upper_level_id=resolved.upper_level_id,
        rate_coefficient_m3_s=rate,
        integration_min_eV=min(lower, upper),
        integration_max_eV=upper,
        represented_probability=distribution.represented_probability,
        uncovered_probability=uncovered,
        energy_gap_eV=delta_e,
        energy_gap_convention=convention,
        atomic_gap_eV=resolved.atomic_gap_eV,
        nominal_threshold_eV=resolved.nominal_threshold_eV,
        lower_degeneracy=resolved.lower_degeneracy,
        upper_degeneracy=resolved.upper_degeneracy,
        source_cross_section_sha256=source_cross_section_sha256,
    )


def parse_energy_gap_convention(raw: str) -> EnergyGapConvention:
    """Validate a raw string into an EnergyGapConvention literal."""
    if raw not in ("atomic_gap", "nominal_threshold"):
        raise ValueError(f"unsupported energy_gap_convention: {raw!r}")
    return cast(EnergyGapConvention, raw)
