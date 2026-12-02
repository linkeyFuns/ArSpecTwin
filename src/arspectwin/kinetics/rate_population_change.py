"""Symmetric algebraic attribution of changes in a rate*population product."""

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class RatePopulationChange:
    before_flux: float
    after_flux: float
    delta_flux: float
    population_component: float
    rate_component: float


def split_rate_population_change(
    rate_before: float, population_before: float, rate_after: float, population_after: float
) -> RatePopulationChange:
    """Δ(kf)=mean(k)*Δf+mean(f)*Δk; no ordering, refit or causal interpretation.

    Components are signed and can cancel. Zero factors and zero net changes are
    valid; no logarithms or shares of a near-zero delta are formed.
    """
    values = (rate_before, population_before, rate_after, population_after)
    if any(isinstance(v, bool) or not isfinite(v) or v < 0 for v in values):
        raise ValueError("finite nonnegative rates and donor populations required")
    before = rate_before * population_before
    after = rate_after * population_after
    population = (0.5 * rate_before + 0.5 * rate_after) * (population_after - population_before)
    rate = (0.5 * population_before + 0.5 * population_after) * (rate_after - rate_before)
    if not all(isfinite(v) for v in (before, after, after - before, population, rate)):
        raise ValueError("finite products and change components required")
    return RatePopulationChange(before, after, after - before, population, rate)
