"""Fixed-electron reference framework for atomic CR preparation.

This library is not dispatched by the scientific workbench. Rates and states
have to be provided explicitly. Synthetic cases carry no production claim.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import lru_cache
from hashlib import sha256
from math import fsum, isfinite
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike
from scipy.linalg import expm

from arspectwin.atomic.kinetic_admission import AdmittedKinetics, require_channels
from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticApplicability,
    KineticUncertainty,
)
from arspectwin.kinetics.rate_evaluation import MCELROY_SOURCE_ID, evaluate_kinetic_process
from arspectwin.kinetics.system import (
    FloatArray,
    PopulationConstraint,
    RateProcess,
    RateSystem,
    assemble_rate_matrix,
    solve_population,
)

Boundary = Literal["closed", "open"]
ElectronClosure = Literal["fixed", "quasineutral"]


@dataclass(frozen=True)
class CoupledRateRecord:
    """Retained selected-channel metadata for applicability and uncertainty audit."""

    process_id: str
    channel: Literal["kinetic", "radiative", "boundary"]
    from_state: str
    to_state: str | None
    quantity: str
    unit: str
    source_id: str | None
    applicability: KineticApplicability | None = None
    uncertainty: KineticUncertainty | None = None


@dataclass(frozen=True, init=False)
class CoupledCRSystem:
    """Population vector ordered by system.state_ids, in m⁻³."""

    _state_ids: tuple[str, ...] = field(init=False, repr=False)
    _matrix_bytes: bytes = field(init=False, repr=False)
    _source_bytes: bytes = field(init=False, repr=False)
    element_by_state: tuple[str, ...]
    charge_by_state: tuple[int, ...]
    boundary: Boundary
    origin: Literal["synthetic", "external"]
    state_basis_sha256: str
    admission_sha256: str | None
    electron_temperature_eV: float
    electron_density_m3: float
    process_records: tuple[CoupledRateRecord, ...]
    receipt_applicability: KineticApplicability | None

    def __init__(self, *args: object, **kwargs: object) -> None:
        raise ValueError("CoupledCRSystem must come from build_coupled_cr_system")

    @property
    def system(self) -> RateSystem:
        """Return read-only data with fresh NumPy shape and dtype metadata."""
        size = len(self._state_ids)
        return RateSystem(
            self._state_ids,
            np.frombuffer(self._matrix_bytes, dtype=np.float64).reshape(size, size),
            np.frombuffer(self._source_bytes, dtype=np.float64),
        )


def _issue_system(
    *,
    system: RateSystem,
    element_by_state: tuple[str, ...],
    charge_by_state: tuple[int, ...],
    boundary: Boundary,
    origin: Literal["synthetic", "external"],
    state_basis_sha256: str,
    admission_sha256: str | None,
    electron_temperature_eV: float,
    electron_density_m3: float,
    process_records: tuple[CoupledRateRecord, ...],
    receipt_applicability: KineticApplicability | None,
) -> CoupledCRSystem:
    instance = object.__new__(CoupledCRSystem)
    for name, value in (
        ("_state_ids", system.state_ids),
        ("_matrix_bytes", system.matrix_s.tobytes()),
        ("_source_bytes", system.source_m3_s.tobytes()),
        ("element_by_state", element_by_state),
        ("charge_by_state", charge_by_state),
        ("boundary", boundary),
        ("origin", origin),
        ("state_basis_sha256", state_basis_sha256),
        ("admission_sha256", admission_sha256),
        ("electron_temperature_eV", electron_temperature_eV),
        ("electron_density_m3", electron_density_m3),
        ("process_records", process_records),
        ("receipt_applicability", receipt_applicability),
    ):
        object.__setattr__(instance, name, value)
    return instance


def _check_applicability(
    app: KineticApplicability, temperature_eV: float, density_m3: float, context: str,
) -> None:
    if app.temperature_min_eV is not None and app.temperature_max_eV is not None and not (
        app.temperature_min_eV <= temperature_eV <= app.temperature_max_eV
    ):
        raise ValueError(f"electron temperature outside declared applicability: {context}")
    if app.density_min_m3 is not None and app.density_max_m3 is not None and not (
        app.density_min_m3 <= density_m3 <= app.density_max_m3
    ):
        raise ValueError(f"electron density outside declared applicability: {context}")
    distribution = app.electron_distribution
    if distribution is not None and distribution.casefold() != "maxwellian":
        raise ValueError(f"electron distribution must be Maxwellian: {context}")
    if app.metastable_group is not None:
        raise ValueError(f"metastable-group assumptions require a grouped model: {context}")


def build_coupled_cr_system(
    data: AtomicKineticDataset | AdmittedKinetics, *,
    process_ids: tuple[str, ...], radiative_ids: tuple[str, ...],
    electron_temperature_eV: float, electron_density_m3: float,
    boundary: Boundary = "closed", electron_closure: ElectronClosure = "fixed",
    source_m3_s: Mapping[str, float] | None = None,
    loss_s: Mapping[str, float] | None = None,
) -> CoupledCRSystem:
    """Assemble n' = M n + source for fixed electron conditions at one instant.

    State-resolved thermal coefficients are interpolated linearly inside their
    declared temperature domain. Explicit process and receipt applicability
    are checked jointly. The solver uses Maxwellian, state-resolved rates and
    cannot infer a metastable group's populations. Quantity conversion does not average spectra
    or convert tabulated effective particle coefficients into elementary rates.
    """
    sources = tuple(sorted((source_m3_s or {}).items()))
    losses = tuple(sorted((loss_s or {}).items()))
    return _build_coupled_cr_system_cached(
        data,
        process_ids,
        radiative_ids,
        electron_temperature_eV,
        electron_density_m3,
        boundary,
        electron_closure,
        sources,
        losses,
    )


@lru_cache(maxsize=64)
def _build_coupled_cr_system_cached(
    data: AtomicKineticDataset | AdmittedKinetics,
    process_ids: tuple[str, ...],
    radiative_ids: tuple[str, ...],
    electron_temperature_eV: float,
    electron_density_m3: float,
    boundary: Boundary,
    electron_closure: ElectronClosure,
    source_items: tuple[tuple[str, float], ...],
    loss_items: tuple[tuple[str, float], ...],
) -> CoupledCRSystem:
    return _build_coupled_cr_system_uncached(
        data,
        process_ids=process_ids,
        radiative_ids=radiative_ids,
        electron_temperature_eV=electron_temperature_eV,
        electron_density_m3=electron_density_m3,
        boundary=boundary,
        electron_closure=electron_closure,
        source_m3_s=dict(source_items) if source_items else None,
        loss_s=dict(loss_items) if loss_items else None,
    )


def _build_coupled_cr_system_uncached(
    data: AtomicKineticDataset | AdmittedKinetics, *,
    process_ids: tuple[str, ...], radiative_ids: tuple[str, ...],
    electron_temperature_eV: float, electron_density_m3: float,
    boundary: Boundary = "closed", electron_closure: ElectronClosure = "fixed",
    source_m3_s: Mapping[str, float] | None = None,
    loss_s: Mapping[str, float] | None = None,
) -> CoupledCRSystem:
    if electron_closure != "fixed":
        raise ValueError("quasineutral feedback requires a separate, nonlinear solver")
    if boundary not in ("closed", "open") or (boundary == "closed" and (source_m3_s or loss_s)):
        raise ValueError("closed populations cannot include external sources or losses")
    if (
        isinstance(electron_temperature_eV, bool) or isinstance(electron_density_m3, bool)
        or not isfinite(electron_temperature_eV) or electron_temperature_eV <= 0
        or not isfinite(electron_density_m3) or electron_density_m3 < 0
    ):
        raise ValueError("finite positive electron temperature and nonnegative density required")
    dataset = data.dataset if isinstance(data, AdmittedKinetics) else data
    admission = None
    if dataset.origin == "external":
        if not isinstance(data, AdmittedKinetics):
            raise ValueError("external rates require local data admission")
        if set(process_ids) != data.process_ids or set(radiative_ids) != data.radiative_ids:
            raise ValueError("external rates must use exactly the admitted channel coverage")
        admission = data.manifest_sha256
        if data.applicability is not None:
            _check_applicability(
                data.applicability, electron_temperature_eV, electron_density_m3,
                "admission receipt",
            )
    require_channels(dataset, process_ids=process_ids, radiative_ids=radiative_ids)
    states = tuple(level.level_id for level in dataset.snapshot.levels)
    species = {item.species_id: item for item in dataset.species}
    sources = source_m3_s or {}
    losses = loss_s or {}
    if not set(sources).union(losses) <= set(states) or any(
        isinstance(value, bool) or not isfinite(value) or value < 0
        for value in (*sources.values(), *losses.values())
    ):
        raise ValueError("invalid boundary source or loss")

    tabulated = {p.process_id: p for p in dataset.processes}
    transitions = {t.transition_id: t for t in dataset.snapshot.transitions}
    rates: list[RateProcess] = []
    records: list[CoupledRateRecord] = []
    selected: set[tuple[str, str, str, str | None]] = set()
    for process_id in process_ids:
        p = tabulated[process_id]
        key = (p.from_level_id, p.to_level_id, p.kind, p.recombination_mechanism)
        if key in selected:
            raise ValueError(f"overlapping elementary channels selected: {process_id}")
        selected.add(key)
        if p.quantity not in ("maxwellian_rate", "maxwellian_three_body_rate"):
            raise ValueError(f"process requires an elementary thermal rate: {process_id}")
        if p.source_id == MCELROY_SOURCE_ID:
            rate = evaluate_kinetic_process(p, electron_temperature_eV).coefficient_si
        elif len(p.grid_eV) == 1:
            if electron_temperature_eV != p.grid_eV[0]:
                raise ValueError(f"electron temperature outside process domain: {process_id}")
            rate = float(p.values_si()[0])
        else:
            if not p.grid_eV[0] <= electron_temperature_eV <= p.grid_eV[-1]:
                raise ValueError(f"electron temperature outside process domain: {process_id}")
            rate = float(np.interp(electron_temperature_eV, p.grid_eV, p.values_si()))
        if p.applicability is not None:
            _check_applicability(
                p.applicability, electron_temperature_eV, electron_density_m3, process_id,
            )
        frequency = rate * electron_density_m3
        if p.quantity == "maxwellian_three_body_rate":
            frequency *= electron_density_m3
        if rate > 0 and electron_density_m3 > 0 and frequency == 0:
            raise ValueError(f"reaction frequency underflow: {process_id}")
        rates.append(RateProcess(process_id, p.from_level_id, p.to_level_id, frequency))
        records.append(CoupledRateRecord(
            process_id=process_id,
            channel="kinetic",
            from_state=p.from_level_id,
            to_state=p.to_level_id,
            quantity=p.quantity,
            unit=p.unit,
            source_id=p.source_id,
            applicability=p.applicability,
            uncertainty=p.uncertainty,
        ))
    for transition_id in radiative_ids:
        t = transitions[transition_id]
        rates.append(RateProcess(transition_id, t.upper_level_id, t.lower_level_id, t.einstein_a_s))
        radiative_uncertainty = (
            KineticUncertainty(kind="relative", value=t.einstein_a_relative_uncertainty)
            if t.einstein_a_relative_uncertainty is not None else None
        )
        records.append(CoupledRateRecord(
            process_id=transition_id,
            channel="radiative",
            from_state=t.upper_level_id,
            to_state=t.lower_level_id,
            quantity="einstein_a",
            unit="1/s",
            source_id=t.source_id,
            uncertainty=radiative_uncertainty,
        ))
    for state, value in losses.items():
        rates.append(RateProcess(f"boundary-loss:{state}", state, None, value))
        records.append(CoupledRateRecord(
            process_id=f"boundary-loss:{state}",
            channel="boundary",
            from_state=state,
            to_state=None,
            quantity="first_order_loss",
            unit="1/s",
            source_id=None,
        ))
    return _issue_system(
        system=assemble_rate_matrix(
            states, tuple(rates), [sources.get(state, 0.0) for state in states],
        ),
        element_by_state=tuple(species[level.species].element for level in dataset.snapshot.levels),
        charge_by_state=tuple(species[level.species].charge for level in dataset.snapshot.levels),
        boundary=boundary,
        origin=dataset.origin,
        state_basis_sha256=sha256(dataset.snapshot.model_dump_json().encode("utf-8")).hexdigest(),
        admission_sha256=admission,
        electron_temperature_eV=float(electron_temperature_eV),
        electron_density_m3=float(electron_density_m3),
        process_records=tuple(records),
        receipt_applicability=(
            data.applicability if isinstance(data, AdmittedKinetics) else None
        ),
    )


def _valid_population(values: ArrayLike, size: int) -> FloatArray:
    populations = np.asarray(values, dtype=np.float64)
    if populations.shape != (size,) or not np.all(np.isfinite(populations)) or np.any(
        populations < 0
    ):
        raise ValueError("population must have one finite nonnegative density per state")
    return populations


def quasineutral_electron_density(
    network: CoupledCRSystem, populations_m3: ArrayLike,
) -> float:
    """Charge balance for the declared nonnegative ions, in m⁻³.

    This diagnostic is a closure relation, not an implicit update of the fixed
    rates compiled into the network.
    """
    n = _valid_population(populations_m3, len(network.charge_by_state))
    density = fsum(float(value) * q for value, q in zip(n, network.charge_by_state, strict=True))
    if not isfinite(density):
        raise ValueError("quasineutral electron density overflow")
    return density


def solve_coupled_cr_steady(
    network: CoupledCRSystem, *, totals_m3: Mapping[str, float] | None = None,
) -> FloatArray:
    """Solve each closed element with its own conserved inventory, or an open balance."""
    system = network.system
    if network.boundary == "open":
        if totals_m3 is not None:
            raise ValueError("an open balance cannot be assigned a closed inventory constraint")
        solved = solve_population(system)
        if not isfinite(solved.relative_residual) or solved.relative_residual > 1e-9:
            raise ValueError("open steady residual exceeds tolerance")
        return _valid_population(solved.population_m3, len(system.state_ids))
    if totals_m3 is None or set(totals_m3) != set(network.element_by_state):
        raise ValueError("closed balance needs a total for each element")
    populations = np.zeros(len(system.state_ids), dtype=np.float64)
    elements = np.asarray(network.element_by_state)
    for element, total in totals_m3.items():
        if isinstance(total, bool):
            raise ValueError("element inventory must be positive and finite")
        indices = np.flatnonzero(elements == element)
        block = RateSystem(
            tuple(system.state_ids[i] for i in indices),
            system.matrix_s[np.ix_(indices, indices)], system.source_m3_s[indices],
        )
        solved = solve_population(block, PopulationConstraint(total))
        if not isfinite(solved.relative_residual) or solved.relative_residual > 1e-9:
            raise ValueError(f"steady residual exceeds tolerance: {element}")
        populations[indices] = solved.population_m3
        if not np.isclose(populations[indices].sum(), total, rtol=1e-10, atol=0.):
            raise ValueError(f"steady particle deficit: {element}")
    return _valid_population(populations, len(system.state_ids))


def evolve_coupled_cr(
    initial_m3: ArrayLike, segments: tuple[tuple[CoupledCRSystem, float], ...],
) -> FloatArray:
    """Propagate piecewise constant affine balances and return the initial/endpoint states.

    The augmented matrix exponential propagates sources without inverting a
    singular closed rate matrix. Durations are seconds and strictly positive.
    """
    if not segments:
        raise ValueError("at least one kinetic segment is required")
    first = segments[0][0]
    state_ids = first.system.state_ids
    size = len(state_ids)
    population = _valid_population(initial_m3, size)
    endpoints = [population]
    elements = np.asarray(first.element_by_state)
    masks = [elements == element for element in dict.fromkeys(first.element_by_state)]
    for network, duration in segments:
        system = network.system
        if (
            system.state_ids != state_ids
            or network.element_by_state != first.element_by_state
            or network.charge_by_state != first.charge_by_state
            or network.origin != first.origin or network.boundary != first.boundary
            or network.state_basis_sha256 != first.state_basis_sha256
            or network.admission_sha256 != first.admission_sha256
        ):
            raise ValueError("kinetic segments must share states, provenance and boundary")
        if isinstance(duration, bool) or not isfinite(duration) or duration <= 0:
            raise ValueError("segment duration must be positive and finite")
        generator = np.zeros((size + 1, size + 1), dtype=np.float64)
        with np.errstate(over="ignore", invalid="ignore"):
            generator[:size, :size] = system.matrix_s * duration
            injected = system.source_m3_s * duration
        if not np.all(np.isfinite(generator)) or not np.all(np.isfinite(injected)):
            raise ValueError("integrated kinetic rates overflow")
        scale = max(1., float(np.max(population)), float(np.max(injected)))
        generator[:size, size] = injected / scale
        with np.errstate(over="ignore", invalid="ignore"):
            advanced = (expm(generator) @ np.r_[population / scale, 1.])[:size] * scale
        if not np.all(np.isfinite(advanced)) or np.any(advanced < -1e-12 * scale):
            raise ValueError("unstable or negative transient solution")
        advanced = np.maximum(advanced, 0.)
        if network.boundary == "closed":
            for mask in masks:
                initial_total = fsum(population[mask])
                final_total = fsum(advanced[mask])
                if not np.isclose(final_total, initial_total, rtol=1e-10, atol=0.):
                    raise ValueError("transient violates closed element conservation")
        population = advanced
        endpoints.append(population)
    return np.stack(endpoints)


def evolve_coupled_cr_at_times(
    initial_m3: ArrayLike,
    segments: tuple[tuple[CoupledCRSystem, float], ...],
    sample_times_s: ArrayLike,
) -> FloatArray:
    """Propagate piecewise-constant affine balances to arbitrary strictly increasing times.

    The same augmented matrix exponential used by ``evolve_coupled_cr`` is applied
    between consecutive output times and drive boundaries. Closed element inventories
    and nonnegativity are checked at every propagation step.
    """

    if not segments:
        raise ValueError("at least one kinetic segment is required")
    first = segments[0][0]
    state_ids = first.system.state_ids
    size = len(state_ids)
    population = _valid_population(initial_m3, size)
    elements = np.asarray(first.element_by_state)
    masks = [elements == element for element in dict.fromkeys(first.element_by_state)]
    times = np.asarray(sample_times_s, dtype=np.float64)
    if (
        times.ndim != 1
        or times.size == 0
        or not np.all(np.isfinite(times))
        or np.any(times < 0.0)
        or (times.size > 1 and np.any(np.diff(times) <= 0.0))
    ):
        raise ValueError(
            "sample_times_s must be a non-empty finite nonnegative strictly increasing 1-D array"
        )
    total_duration = 0.0
    for network, duration in segments:
        system = network.system
        if (
            system.state_ids != state_ids
            or network.element_by_state != first.element_by_state
            or network.charge_by_state != first.charge_by_state
            or network.origin != first.origin or network.boundary != first.boundary
            or network.state_basis_sha256 != first.state_basis_sha256
            or network.admission_sha256 != first.admission_sha256
        ):
            raise ValueError("kinetic segments must share states, provenance and boundary")
        if isinstance(duration, bool) or not isfinite(duration) or duration <= 0.0:
            raise ValueError("segment duration must be positive and finite")
        total_duration += duration
    if times[-1] > total_duration + 1e-12 * max(1.0, total_duration):
        raise ValueError("sample time exceeds total kinetic segment duration")

    def _advance(current: FloatArray, network: CoupledCRSystem, dt: float) -> FloatArray:
        if dt <= 0.0:
            return current.copy()
        system = network.system
        generator = np.zeros((size + 1, size + 1), dtype=np.float64)
        with np.errstate(over="ignore", invalid="ignore"):
            generator[:size, :size] = system.matrix_s * dt
            injected = system.source_m3_s * dt
        if not np.all(np.isfinite(generator)) or not np.all(np.isfinite(injected)):
            raise ValueError("integrated kinetic rates overflow")
        scale = max(1.0, float(np.max(current)), float(np.max(injected)))
        generator[:size, size] = injected / scale
        with np.errstate(over="ignore", invalid="ignore"):
            advanced = (expm(generator) @ np.r_[current / scale, 1.0])[:size] * scale
        if not np.all(np.isfinite(advanced)) or np.any(advanced < -1e-12 * scale):
            raise ValueError("unstable or negative transient solution")
        advanced = np.maximum(advanced, 0.0)
        if network.boundary == "closed":
            for mask in masks:
                initial_total = fsum(current[mask])
                final_total = fsum(advanced[mask])
                if not np.isclose(final_total, initial_total, rtol=1e-10, atol=0.0):
                    raise ValueError("transient violates closed element conservation")
        return np.asarray(advanced, dtype=np.float64)

    boundaries: list[float] = []
    elapsed = 0.0
    for _, duration in segments:
        elapsed += duration
        boundaries.append(elapsed)
    results: list[FloatArray] = []
    current = population
    current_time = 0.0
    seg_index = 0
    for target in times.tolist():
        while (
            seg_index < len(segments) - 1
            and target > boundaries[seg_index] + 1e-14 * max(1.0, boundaries[seg_index])
        ):
            end_time = min(boundaries[seg_index], total_duration)
            if end_time > current_time:
                current = _advance(current, segments[seg_index][0], end_time - current_time)
                current_time = end_time
            seg_index += 1
        dt = target - current_time
        if dt > 0.0:
            current = _advance(current, segments[seg_index][0], dt)
            current_time = target
        results.append(current.copy())
    return np.stack(results)
