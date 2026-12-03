"""Cross-section averages for an explicit energy PDF, not a Boltzmann solver.

Energy is in eV, probability density in eV^-1 and sigma in m^2. Both tabulations
are piecewise linear. No renormalization, high-energy sigma extrapolation or Te/E-N
conversion is performed. A probability-tail check is NOT a rate-error bound.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import numpy as np
from scipy.constants import elementary_charge, m_e
from scipy.special import gammaincc

from arspectwin.atomic.lxcat import MappedGroundExcitation
from arspectwin.kinetics.mixing_4s import Mapped4sMixing
from arspectwin.kinetics.ngfsrdw_stepwise import MappedStepwiseCrossSection

_VELOCITY = float(np.sqrt(2 * elementary_charge / m_e))
_NODES, _WEIGHTS = np.polynomial.legendre.leggauss(4)
_NORMALIZATION_TOLERANCE = 1e-6


class ExcitationTable(Protocol):
    @property
    def energy_eV(self) -> tuple[float, ...]: ...

    @property
    def cross_section_m2(self) -> tuple[float, ...]: ...

    @property
    def threshold_eV(self) -> float | None: ...


def _excitation_table(
    process: MappedGroundExcitation | MappedStepwiseCrossSection | Mapped4sMixing,
) -> ExcitationTable:
    if isinstance(process, MappedGroundExcitation):
        return process
    return process.process


@dataclass(frozen=True)
class EnergyProbabilityDensity:
    """An energy PDF starting at zero, with explicitly declared mass past its grid.

    The integral of the piecewise-linear table plus omitted_probability must be
    unity within1e-6. Callers remain responsible for the physical distribution
    and the truth of their tail declaration; EEPF samples must be converted first.
    """

    energy_eV: tuple[float, ...]
    probability_per_eV: tuple[float, ...]
    omitted_probability: float
    description: str

    def __post_init__(self) -> None:
        energy = np.asarray(self.energy_eV, dtype=np.float64)
        pdf = np.asarray(self.probability_per_eV, dtype=np.float64)
        if (
            energy.ndim != 1
            or pdf.shape != energy.shape
            or energy.size < 2
            or not np.all(np.isfinite(energy))
            or not np.all(np.isfinite(pdf))
            or energy[0] != 0
            or np.any(np.diff(energy) <= 0)
            or np.any(pdf < 0)
        ):
            raise ValueError(
                "finite nonnegative PDF on an increasing energy grid from zero required"
            )
        if (
            not np.isfinite(self.omitted_probability)
            or not 0 <= self.omitted_probability < 1
            or not self.description.strip()
        ):
            raise ValueError("explicit description and finite omitted probability in[0,1) required")
        mass = float(np.trapezoid(pdf, energy))
        if (
            not np.isfinite(mass)
            or abs(mass + self.omitted_probability - 1) > _NORMALIZATION_TOLERANCE
        ):
            raise ValueError("energy PDF normalization mismatch; no automatic renormalization")
        object.__setattr__(self, "energy_eV", tuple(float(x) for x in energy))
        object.__setattr__(self, "probability_per_eV", tuple(float(x) for x in pdf))

    @property
    def represented_probability(self) -> float:
        return float(np.trapezoid(self.probability_per_eV, self.energy_eV))


@dataclass(frozen=True)
class ElectronRateAverage:
    rate_coefficient_m3_s: float
    integration_min_eV: float
    integration_max_eV: float
    represented_probability: float
    uncovered_probability: float
    tail_rate_error_bounded: bool = False


def maxwellian_reference(
    temperature_eV: float, *, max_energy_eV: float, points: int
) -> EnergyProbabilityDensity:
    """Sample P(E)=2/sqrt(pi)*sqrt(E)/Te^1.5*exp(-E/Te) without renormalizing.

    A quadratic energy grid resolves the origin. The analytic probability beyond
    max_energy is recorded using the regularized upper incomplete gamma function.
    This describes an assumed Maxwellian, not an EEDF obtained from E/N.
    """
    if (
        not np.isfinite(temperature_eV)
        or temperature_eV <= 0
        or not np.isfinite(max_energy_eV)
        or max_energy_eV <= 0
        or not isinstance(points, int)
        or isinstance(points, bool)
        or points < 3
    ):
        raise ValueError("positive finite temperature, energy bound and at least3 points required")
    energy = np.linspace(0, np.sqrt(max_energy_eV), points) ** 2
    pdf = 2 / np.sqrt(np.pi) * np.sqrt(energy) / temperature_eV**1.5
    pdf *= np.exp(-energy / temperature_eV)
    return EnergyProbabilityDensity(
        tuple(energy),
        tuple(pdf),
        float(gammaincc(1.5, max_energy_eV / temperature_eV)),
        f"Maxwellian reference; temperature_eV={temperature_eV:g}",
    )


def average_excitation_rate(
    process: MappedGroundExcitation | MappedStepwiseCrossSection | Mapped4sMixing,
    distribution: EnergyProbabilityDensity,
    *,
    max_uncovered_probability: float = 1e-6,
) -> ElectronRateAverage:
    """Compute the covered integral of sigma(E)*sqrt(2eE/me)*P(E).

    Sigma is exactly zero below the declared excitation threshold. A missing
    threshold-to-first-sample interval or material high-energy probability is
    rejected, not filled. Accepted omitted probability does not bound omitted k.
    """
    source = _excitation_table(process)
    energy = np.asarray(source.energy_eV, dtype=np.float64)
    sigma = np.asarray(source.cross_section_m2, dtype=np.float64)
    threshold = source.threshold_eV
    if threshold is None:
        raise ValueError("explicit excitation threshold required")
    if (
        energy.ndim != 1
        or sigma.shape != energy.shape
        or energy.size < 2
        or not np.all(np.isfinite(energy))
        or not np.all(np.isfinite(sigma))
        or np.any(energy < 0)
        or np.any(np.diff(energy) <= 0)
        or np.any(sigma < 0)
        or threshold is None
        or not np.isfinite(threshold)
        or threshold < 0
        or energy[0] > threshold
        or energy[-1] <= threshold
        or np.any(sigma[energy < threshold] != 0)
    ):
        raise ValueError("invalid excitation cross section or unrepresented threshold interval")
    if threshold > 0 and float(np.interp(threshold, energy, sigma)) != 0:
        raise ValueError("cross section must vanish at a positive excitation threshold")
    if not np.isfinite(max_uncovered_probability) or not 0 <= max_uncovered_probability < 1:
        raise ValueError("uncovered probability tolerance must be finite in[0,1)")
    grid = np.asarray(distribution.energy_eV)
    pdf = np.asarray(distribution.probability_per_eV)
    uncovered = distribution.omitted_probability
    if energy[-1] < grid[-1]:
        tail_grid = np.concatenate(([energy[-1]], grid[grid > energy[-1]]))
        uncovered += float(np.trapezoid(np.interp(tail_grid, grid, pdf), tail_grid))
    if uncovered > max_uncovered_probability:
        raise ValueError(f"uncovered probability {uncovered:.8g} exceeds allowed tail")
    upper = min(float(energy[-1]), float(grid[-1]))
    rate = 0.0
    if upper > threshold:
        breaks = np.unique(
            np.concatenate(
                (
                    [threshold, upper],
                    energy[(energy > threshold) & (energy < upper)],
                    grid[(grid > threshold) & (grid < upper)],
                )
            )
        )
        # With u=sqrt(E), 2*u^2*sigma(u^2)*P(u^2) is degree<=6 on each
        # joined interval. Four-point Gauss-Legendre is exact for these interpolants.
        u = np.sqrt(breaks)
        half = np.diff(u) / 2
        nodes = (u[1:] + u[:-1])[:, None] / 2 + half[:, None] * _NODES
        samples = nodes**2
        values = 2 * nodes**2 * np.interp(samples, energy, sigma) * np.interp(samples, grid, pdf)
        rate = _VELOCITY * float(np.sum(half * (values @ _WEIGHTS)))
    if not np.isfinite(rate) or rate < 0:
        raise ValueError("rate average overflow or invalid result")
    return ElectronRateAverage(
        rate, min(threshold, upper), upper, distribution.represented_probability, uncovered
    )
