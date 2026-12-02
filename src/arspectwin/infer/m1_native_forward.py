"""SI facade over the frozen affine-line/bilinear-continuum forward implementations."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy.constants import Boltzmann, elementary_charge

from arspectwin.infer.m1_joint_response_background import _make_forward, encode_joint_parameters
from arspectwin.instrument import GeneralSpectrometerModel
from arspectwin.instrument.bilinear_continuum import (
    BilinearContinuumBasis,
    build_bilinear_continuum_basis,
)
from arspectwin.simulate.preview import load_m1_simulation_preview_config

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class ForwardSource:
    inputs: dict[str, dict[str, str]]
    model: GeneralSpectrometerModel


@dataclass(frozen=True)
class NativeForward:
    corner_unit_rate_counts_s: FloatArray
    legacy_one_second_forward: Callable[[FloatArray], FloatArray]
    new_cpu_corner_evaluation_count: int = 0

    def predict_counts_SI(self, physical_SI: FloatArray, exposure_s: float) -> FloatArray:
        """K public temperature; convert at legacy atomic API boundary only."""
        if not np.isfinite(exposure_s) or exposure_s <= 0:
            raise ValueError("positive finite exposure_s required")
        values = np.asarray(physical_SI, dtype=float).copy()
        if values.shape != (6,) or not np.isfinite(values).all() or np.any(values[:4] <= 0):
            raise ValueError("six finite SI parameters with four positive quantities required")
        values[0] *= Boltzmann / elementary_charge
        return np.asarray(
            self.legacy_one_second_forward(encode_joint_parameters(values)) * exposure_s
        )


def build_native_forward(
    model: GeneralSpectrometerModel,
    source_bindings: list[dict[str, Any]],
    lower_SI: FloatArray,
    upper_SI: FloatArray,
    corners_counts_s: FloatArray | None = None,
) -> NativeForward:
    """Four CPU continuum corners once; supplied saved corners never run CPU on replay."""
    inputs = {}
    for role in ("atomic_snapshot", "line_selection", "preview_config"):
        found = [r for r in source_bindings if r.get("role") == role]
        if not found or len({(r["path"], r["sha256"]) for r in found}) != 1:
            raise ValueError("one bound physical source required: " + role)
        inputs[role] = found[0]
    preview = load_m1_simulation_preview_config(inputs["preview_config"]["path"]).config
    if preview.intrinsic_lorentz_hwhm_m != 0:
        raise ValueError("restricted native backend requires Gaussian source lines")
    unit_model = replace(model, exposure_s=1.0)
    r_bounds = (float(lower_SI[4]), float(upper_SI[4]))
    b_bounds = (float(lower_SI[5]), float(upper_SI[5]))
    if corners_counts_s is None:
        fine_points = 2 * (preview.source_grid_points - 1) + 1
        grid = np.linspace(
            preview.source_wavelength_min_nm * 1e-9,
            preview.source_wavelength_max_nm * 1e-9,
            fine_points,
        )
        basis = build_bilinear_continuum_basis(
            unit_model,
            grid,
            r_bounds,
            b_bounds,
            max_truncated_mass_fraction=preview.max_ilsf_truncated_mass_fraction,
        )
    else:
        if corners_counts_s.shape != (4, model.pixel_centers_m.size):
            raise ValueError("saved continuum rate basis/native pixels mismatch")
        basis = BilinearContinuumBasis(r_bounds, b_bounds, corners_counts_s.copy())
    forward = _make_forward(ForwardSource(inputs, unit_model), basis)
    return NativeForward(
        basis.corner_unit_signal_counts.copy(), forward, 4 if corners_counts_s is None else 0
    )
