"""Space-filling parameter designs with explicit linear or logarithmic scales."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray
from scipy.stats import qmc

FloatArray = NDArray[np.float64]
DesignMethod = Literal["sobol", "lhs"]
ParameterScale = Literal["linear", "log"]


@dataclass(frozen=True)
class ParameterRange:
    name: str
    lower: float
    upper: float
    scale: ParameterScale = "linear"

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("parameter name is required")
        if not np.isfinite(self.lower) or not np.isfinite(self.upper) or self.lower >= self.upper:
            raise ValueError("parameter bounds must be finite and strictly increasing")
        if self.scale == "log" and self.lower <= 0.0:
            raise ValueError("log-scaled parameter bounds must be positive")


@dataclass(frozen=True)
class ParameterDesign:
    parameters: tuple[ParameterRange, ...]
    unit_samples: FloatArray
    values: FloatArray
    method: DesignMethod
    seed: int

    def as_columns(self) -> dict[str, FloatArray]:
        return {
            parameter.name: np.asarray(self.values[:, index], dtype=np.float64)
            for index, parameter in enumerate(self.parameters)
        }


def sample_parameter_design(
    parameters: tuple[ParameterRange, ...],
    sample_count: int,
    *,
    method: DesignMethod,
    seed: int,
) -> ParameterDesign:
    """Generate a reproducible Sobol or Latin-hypercube parameter design."""

    if not parameters or len({parameter.name for parameter in parameters}) != len(parameters):
        raise ValueError("parameter definitions must be non-empty with unique names")
    if sample_count <= 0:
        raise ValueError("sample_count must be positive")
    if method == "sobol":
        exponent = int(np.log2(sample_count))
        if 2**exponent != sample_count:
            raise ValueError("Sobol sample_count must be a power of two")
        sampler = qmc.Sobol(d=len(parameters), scramble=True, seed=seed)
        unit = sampler.random_base2(exponent)
    elif method == "lhs":
        sampler = qmc.LatinHypercube(d=len(parameters), scramble=True, seed=seed)
        unit = sampler.random(sample_count)
    else:
        raise ValueError(f"unsupported design method: {method}")

    values = np.empty_like(unit)
    for index, parameter in enumerate(parameters):
        if parameter.scale == "linear":
            values[:, index] = parameter.lower + unit[:, index] * (
                parameter.upper - parameter.lower
            )
        else:
            log_lower = np.log(parameter.lower)
            log_upper = np.log(parameter.upper)
            values[:, index] = np.exp(log_lower + unit[:, index] * (log_upper - log_lower))
    return ParameterDesign(
        parameters=parameters,
        unit_samples=np.asarray(unit, dtype=np.float64),
        values=np.asarray(values, dtype=np.float64),
        method=method,
        seed=seed,
    )

