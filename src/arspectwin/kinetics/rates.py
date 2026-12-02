"""Version-neutral interpolation for externally generated rate tables."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class RateTable:
    """Electron-impact rate coefficient tabulated against reduced electric field."""

    reduced_field_Td: FloatArray
    rate_coefficient_m3_s: FloatArray
    process_id: str
    source_id: str

    def __post_init__(self) -> None:
        field = np.asarray(self.reduced_field_Td, dtype=np.float64)
        rate = np.asarray(self.rate_coefficient_m3_s, dtype=np.float64)
        if field.ndim != 1 or rate.ndim != 1 or field.size != rate.size or field.size < 2:
            raise ValueError("rate-table arrays must be matching one-dimensional arrays")
        if not np.all(np.isfinite(field)) or not np.all(np.isfinite(rate)):
            raise ValueError("rate-table values must be finite")
        if np.any(field <= 0.0) or np.any(np.diff(field) <= 0.0):
            raise ValueError("reduced field must be positive and strictly increasing")
        if np.any(rate <= 0.0):
            raise ValueError("rate coefficients must be positive for log interpolation")
        if not self.process_id or not self.source_id:
            raise ValueError("process_id and source_id are required")
        object.__setattr__(self, "reduced_field_Td", field)
        object.__setattr__(self, "rate_coefficient_m3_s", rate)


def interpolate_rate_table(table: RateTable, reduced_field_Td: ArrayLike) -> FloatArray:
    """Log-log interpolate a rate table and refuse extrapolation."""

    query = np.asarray(reduced_field_Td, dtype=np.float64)
    if not np.all(np.isfinite(query)) or np.any(query <= 0.0):
        raise ValueError("query reduced field must be positive and finite")
    lower = table.reduced_field_Td[0]
    upper = table.reduced_field_Td[-1]
    if np.any(query < lower) or np.any(query > upper):
        raise ValueError(f"reduced field outside table range [{lower}, {upper}] Td")
    result = np.exp(
        np.interp(
            np.log(query),
            np.log(table.reduced_field_Td),
            np.log(table.rate_coefficient_m3_s),
        )
    )
    return np.asarray(result, dtype=np.float64)

