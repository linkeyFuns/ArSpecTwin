"""Exact temperature-grid merge; provenance belongs to the artifact workflow."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from numpy.typing import NDArray

from arspectwin.kinetics.maxwellian_network import (
    MaxwellianReferenceNetwork,
    assemble_maxwellian_network,
)
from arspectwin.kinetics.mixing_4s import add_4s_mixing_pairs
from arspectwin.kinetics.resonance_4s import add_resonance_losses
from arspectwin.kinetics.stepwise_4s4p import add_stepwise_pairs
from arspectwin.kinetics.system import RateSystem
from arspectwin.kinetics.temperature_rate_bundle import TemperatureRateSelection
from arspectwin.schemas import AtomicSnapshot

ArrayGrid = dict[str, NDArray[Any]]
BETA_AXIS = (0.0, 1e-6, 1e-4, 1e-2, 0.1, 1.0)
DENSITIES = (1e15, 1e16, 1e17)
DATA_FIELDS = {
    "population_fraction": (15,),
    "matrix_s": (15, 15),
    "line_radiance_W_m2_sr": (29,),
}
IDENTITY_FIELDS = (
    "state_ids",
    "transition_ids",
    "line_centers_m",
    "onset_policies",
    "beta_1s4",
    "beta_1s2",
    "electron_density_m3",
)


def assemble_temperature_network(
    atomic: AtomicSnapshot,
    resonance: AtomicSnapshot,
    selection: TemperatureRateSelection,
    *,
    electron_density_m3: float,
    escape_factors: dict[str, float],
) -> MaxwellianReferenceNetwork:
    """Compose existing source-independent assemblers; do not average rates or solve.

    Coefficients must come from the source-bound loader in scientific workflows.
    Explicit switches retain28ground,29red/NIR,2resonance,68stepwise,12mixing processes.
    """
    te = selection.electron_temperature_eV
    if (
        isinstance(electron_density_m3, bool)
        or not math.isfinite(electron_density_m3)
        or electron_density_m3 <= 0
        or isinstance(te, bool)
        or te not in (2.0, 4.0)
        or selection.onset_policy not in ("zero_onset", "clipped_table")
        or [len(selection.ground), len(selection.stepwise), len(selection.mixing)] != [14, 34, 6]
    ):
        raise ValueError("complete Te2/4 coefficient selection and positive finite ne required")
    base = assemble_maxwellian_network(
        atomic,
        selection.ground,
        electron_temperature_eV=te,
        electron_density_m3=electron_density_m3,
        ground_state_id="ar-i-ground",
        ground_degeneracy=1,
        distribution_model="Maxwellian",
        include_deexcitation=True,
        include_radiation=True,
    )
    base = add_resonance_losses(
        base, atomic, resonance, ground_state_id="ar-i-ground", escape_factors=escape_factors
    )
    base = add_stepwise_pairs(
        base,
        atomic,
        selection.stepwise,
        electron_temperature_eV=te,
        electron_density_m3=electron_density_m3,
        distribution_model="Maxwellian",
        coverage_mode="declared_subset",
        include_excitation=True,
        include_deexcitation=True,
    ).network
    base = add_4s_mixing_pairs(
        base,
        atomic,
        selection.mixing,
        electron_temperature_eV=te,
        electron_density_m3=electron_density_m3,
        distribution_model="Maxwellian",
        coverage_mode="complete_4s_pairs",
        include_excitation=True,
        include_deexcitation=True,
    ).network
    if len(base.active_processes) != 139 or base.disabled_processes:
        raise ValueError("139 active and zero disabled processes required")
    return base


def population_diagnostics(system: RateSystem, population: NDArray[np.float64]) -> dict[str, float]:
    """Apply existing conservation/residual/normalization limits without solving."""
    matrix = system.matrix_s
    pop = np.asarray(population, dtype=np.float64)
    if (
        pop.shape != (len(system.state_ids),)
        or not np.all(np.isfinite(pop))
        or np.any(pop < 0)
        or abs(float(pop.sum()) - 1.0) > 1e-10
        or np.any(system.source_m3_s != 0)
    ):
        raise ValueError("finite nonnegative normalized closed-system fractions required")
    scale = float(np.max(np.sum(abs(matrix), axis=0)))
    if scale <= 0:
        raise ValueError("nonempty rate matrix required")
    conservation = float(np.max(abs(matrix.sum(axis=0))) / scale)
    residual = float(
        np.linalg.norm(matrix @ pop)
        / max(float(np.linalg.norm(matrix, ord=2) * np.linalg.norm(pop)), np.finfo(float).tiny)
    )
    if not math.isfinite(residual) or residual > 1e-10 or conservation > 1e-14:
        raise ValueError("population residual/conservation invariant failed")
    return dict(population_relative_residual=residual, relative_column_conservation=conservation)


def validate_temperature_grid(
    z: ArrayGrid, temperatures: tuple[float, ...]
) -> list[tuple[float, float]]:
    n = len(temperatures) * len(DENSITIES)
    if (
        not np.array_equal(z["temperature_eV"], temperatures)
        or not np.array_equal(z["electron_density_m3"], DENSITIES)
        or not np.array_equal(z["beta_1s4"], BETA_AXIS)
        or not np.array_equal(z["beta_1s2"], BETA_AXIS)
        or not np.array_equal(z["onset_policies"], ["zero_onset", "clipped_table"])
        or not np.array_equal(z["case_index"], np.arange(n))
        or z["case_temperature_eV"].shape != (n,)
        or z["case_electron_density_m3"].shape != (n,)
        or z["state_ids"].shape != (15,)
        or z["transition_ids"].shape != (29,)
        or len(set(z["state_ids"])) != 15
        or len(set(z["transition_ids"])) != 29
        or z["line_centers_m"].shape != (29,)
        or not np.all(np.isfinite(z["line_centers_m"]))
        or np.any(z["line_centers_m"] <= 0)
    ):
        raise ValueError("complete fixed grid and state/branch identities required")
    coords = [
        (float(t), float(d))
        for t, d in zip(z["case_temperature_eV"], z["case_electron_density_m3"], strict=True)
    ]
    expected = {(t, d) for t in temperatures for d in DENSITIES}
    if len(set(coords)) != n or set(coords) != expected:
        raise ValueError("unique complete temperature/density coordinates required")
    for key, tail in DATA_FIELDS.items():
        a = z[key]
        if a.dtype != np.dtype("float64") or a.shape != (2, n, 6, 6, *tail):
            raise ValueError("float64 arrays with complete population/matrix/line shapes required")
        if not np.all(np.isfinite(a)):
            raise ValueError("finite population/matrix/line arrays required")
    if np.any(z["population_fraction"] < 0) or np.any(z["line_radiance_W_m2_sr"] <= 0):
        raise ValueError("nonnegative populations and positive lines required")
    return coords


def merge_temperature_grids(old: ArrayGrid, new: ArrayGrid) -> ArrayGrid:
    """Copy648 old+432 new points exactly by Te/ne, never interpolate or solve.

    Grid order is onset,case,beta1s4,beta1s2,then state/branch. Origin case indices
    address the original source array, not a guessed ordinal temperature order.
    This numerical API does not certify either grid's source bytes or physics.
    """
    old_coords = validate_temperature_grid(old, (1.0, 3.0, 5.0))
    new_coords = validate_temperature_grid(new, (2.0, 4.0))
    if any(not np.array_equal(old[k], new[k]) for k in IDENTITY_FIELDS):
        raise ValueError("old/new identity axes must match exactly")
    coords = [(t, d) for t in (1.0, 2.0, 3.0, 4.0, 5.0) for d in DENSITIES]
    lookup = {c: (old, i, True) for i, c in enumerate(old_coords)}
    lookup.update({c: (new, i, False) for i, c in enumerate(new_coords)})
    out = {k: old[k].copy() for k in IDENTITY_FIELDS}
    out.update(
        case_index=np.arange(15),
        temperature_eV=np.array([1.0, 2.0, 3.0, 4.0, 5.0]),
        case_temperature_eV=np.array([t for t, _ in coords]),
        case_electron_density_m3=np.array([d for _, d in coords]),
        origin_case_index=np.array([lookup[c][1] for c in coords]),
        reused_old_scan=np.zeros((2, 15, 6, 6), dtype=bool),
        origin=np.full((2, 15, 6, 6), "computed", dtype="U8"),
    )
    for key, tail in DATA_FIELDS.items():
        out[key] = np.empty((2, 15, 6, 6, *tail), dtype=np.float64)
    for j, c in enumerate(coords):
        source, i, reused = lookup[c]
        for key in DATA_FIELDS:
            out[key][:, j] = source[key][:, i]
        out["reused_old_scan"][:, j] = reused
        out["origin"][:, j] = "reused" if reused else "computed"
    return out
