"""Independent numerical validation, repeated-recovery evaluation and performance benchmarks.

All built-in cases are original synthetic fixtures. Analytic and independent reference
comparisons are E2; same-model synthetic recovery trials remain E3. No scope string can
promote synthetic evidence to experimental E4-E6. Existing authoritative solvers and
uncertainty budgets are reused without modifying formulas or tolerances.
"""

from __future__ import annotations

import time
import tracemalloc
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from math import sqrt
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray

from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticProcess,
    KineticSpecies,
)
from arspectwin.infer.unified_problem import ParameterSpec
from arspectwin.instrument.general import (
    GeneralSpectrometerModel,
    build_generic_silicon_oes_model,
)
from arspectwin.kinetics.coupled_cr import (
    _build_coupled_cr_system_cached,
    build_coupled_cr_system,
    evolve_coupled_cr_at_times,
    solve_coupled_cr_steady,
)
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.simulate.coupled_cr_experiment import (
    CoupledCRExperimentSpec,
    coupled_cr_experiment_identity,
    make_coupled_cr_inference_problem,
    make_coupled_cr_observation,
)
from arspectwin.simulate.coupled_cr_forward import (
    CoupledCRPeriod,
    _array_sha256,
    _canonical_sha256,
)
from arspectwin.simulate.coupled_cr_inversion import solve_coupled_cr_inversion
from arspectwin.simulate.coupled_cr_timeline import (
    CoupledCRExposureWindow,
    run_coupled_cr_timeline,
)
from arspectwin.spectra.lines import _cached_voigt_profile

FloatArray = NDArray[np.float64]
_SRC = "synthetic-v012d"

EvidenceLevel = Literal["E0", "E1", "E2", "E3", "E4", "E5", "E6"]


class ValidationBasis(StrEnum):
    SAME_MODEL_SYNTHETIC = "same_model_synthetic_cycle"
    HELD_OUT_CONDITION = "held_out_synthetic_condition"
    INDEPENDENT_REFERENCE = "independent_reference_computation"
    EXPERIMENTAL = "experimental_validation"


@dataclass(frozen=True)
class ValidationEvidence:
    basis: ValidationBasis
    evidence_level: EvidenceLevel
    synthetic_only: bool
    experimental_validation: Literal["not_run_blocked"] = "not_run_blocked"
    note: str = ""

    def __post_init__(self) -> None:
        basis = ValidationBasis(self.basis)
        if basis is ValidationBasis.EXPERIMENTAL:
            raise ValueError("experimental validation evidence cannot be constructed as validated")
        expected = "E2" if basis is ValidationBasis.INDEPENDENT_REFERENCE else "E3"
        if self.evidence_level != expected:
            raise ValueError(
                f"validation basis {basis.value!r} supports only {expected}; "
                f"cannot claim {self.evidence_level}"
            )
        if self.synthetic_only is not True:
            raise ValueError("synthetic/reference validation evidence must remain synthetic_only")
        object.__setattr__(self, "basis", basis)


@dataclass(frozen=True)
class ValidationBenchmarkItem:
    benchmark_id: str
    basis: ValidationBasis
    evidence_level: EvidenceLevel
    passed: bool
    max_abs_error: float | None
    metrics: dict[str, Any]


@dataclass(frozen=True)
class CoupledCRValidationSuiteReport:
    suite_id: str
    items: tuple[ValidationBenchmarkItem, ...]
    experimental_validation: Literal["not_run_blocked"] = "not_run_blocked"
    all_synthetic_or_reference_passed: bool = True


@dataclass(frozen=True)
class CoupledCRPerformanceReport:
    state_count: int
    process_count: int
    transition_count: int
    time_sample_count: int
    pixel_count: int
    wavelength_count: int
    repeats: int
    cold_seconds: float
    warm_seconds_per_repeat: float
    speedup: float
    peak_memory_bytes: int
    result_sha256: str
    identical_results: bool
    evidence: ValidationEvidence


@dataclass(frozen=True)
class CoupledCRRecoveryTrialSummary:
    seed: int
    observation_id: str
    observation_digest: str
    result_status: str
    accepted: bool
    verdict: str
    estimated_physical: dict[str, float] | None
    confidence_intervals_1sigma_physical: dict[str, tuple[float, float]] | None
    rejection_reasons: tuple[str, ...]


@dataclass(frozen=True)
class CoupledCRRecoveryTrialReport:
    problem_id: str
    generator_identity: dict[str, Any]
    predictor_identity: dict[str, Any]
    noise_model: str
    seeds: tuple[int, ...]
    sample_size: int
    accepted_count: int
    rejection_rate: float
    parameter_summary: dict[str, dict[str, Any]]
    trials: tuple[CoupledCRRecoveryTrialSummary, ...]
    evidence: ValidationEvidence
    unknown_uncertainty_note: str


def make_validation_evidence(
    basis: ValidationBasis | str,
    *,
    claimed_level: EvidenceLevel | str | None = None,
    approval_record_id: str | None = None,
) -> ValidationEvidence:
    """Map validation basis to the only evidence level it can support."""

    resolved = ValidationBasis(basis)
    if resolved is ValidationBasis.EXPERIMENTAL:
        if not approval_record_id:
            raise ValueError(
                "experimental validation requires an approved record and approved real data; "
                "synthetic evidence cannot be promoted"
            )
        raise ValueError(
            "experimental validation path is blocked in V0.12-D; synthetic validation cannot "
            "be upgraded to E4-E6"
        )
    expected: EvidenceLevel = (
        "E2" if resolved is ValidationBasis.INDEPENDENT_REFERENCE else "E3"
    )
    if claimed_level is not None and claimed_level != expected:
        raise ValueError(
            f"validation basis {resolved.value!r} supports only {expected}; "
            f"cannot claim {claimed_level}"
        )
    note = (
        "Independent analytic/numerical reference comparison on synthetic fixtures."
        if resolved is ValidationBasis.INDEPENDENT_REFERENCE
        else (
            "Same-model synthetic closed-loop software validation only; not real-plasma "
            "diagnostic evidence."
            if resolved is ValidationBasis.SAME_MODEL_SYNTHETIC
            else "Synthetic held-out condition; still E3, not experimental validation."
        )
    )
    return ValidationEvidence(
        basis=resolved,
        evidence_level=expected,
        synthetic_only=True,
        experimental_validation="not_run_blocked",
        note=note,
    )


def _level(
    level_id: str, energy_eV: float, *, species_id: str = "synthetic-He",
) -> AtomicLevel:
    return AtomicLevel(
        level_id=level_id, species=species_id, energy_eV=energy_eV, degeneracy=1,
        display_name=level_id, source_id=_SRC,
    )


def _process(
    process_id: str,
    from_level_id: str,
    to_level_id: str,
    kind: Literal["excitation", "deexcitation", "ionization", "recombination"],
    rate: float,
    *,
    mechanism: Literal["radiative", "dielectronic", "three_body", "effective"] | None = None,
    unit: Literal["m3/s"] = "m3/s",
    quantity: Literal["maxwellian_rate"] = "maxwellian_rate",
) -> KineticProcess:
    return KineticProcess(
        process_id=process_id,
        from_level_id=from_level_id,
        to_level_id=to_level_id,
        kind=kind,
        recombination_mechanism=mechanism,
        quantity=quantity,
        unit=unit,
        axis="electron_temperature_eV",
        grid_eV=(1.0, 4.0),
        density_grid_m3=(),
        values=(rate, rate),
        source_id=_SRC,
    )


def _snapshot(
    levels: tuple[AtomicLevel, ...],
    transitions: tuple[Transition, ...],
    *,
    snapshot_id: str,
) -> AtomicSnapshot:
    return AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id=snapshot_id,
        sources=(SourceRecord(
            source_id=_SRC, source_version="1", access_date=date(2026, 12, 21),
            source_hash="sha256:" + "d" * 64, license_status=LicenseStatus.REVIEWED,
        ),),
        levels=levels,
        transitions=transitions,
    )


def _two_level_dataset() -> AtomicKineticDataset:
    return AtomicKineticDataset(
        schema_version="atomic-kinetics/1",
        origin="synthetic",
        species=(KineticSpecies(
            species_id="synthetic-He", element="He", atomic_number=2, charge=0,
        ),),
        snapshot=_snapshot(
            (_level("g", 0.0), _level("e", 2.0)),
            (Transition(
                transition_id="down", upper_level_id="e", lower_level_id="g",
                wavelength_nm=1239.841984 / 2.0, einstein_a_s=5.0, source_id=_SRC,
                wavelength_medium=WavelengthMedium.VACUUM,
            ),),
            snapshot_id="synthetic-v012d-two-level",
        ),
        processes=(
            _process("up", "g", "e", "excitation", 1.0e-17),
        ),
    )


def _three_level_cascade_dataset() -> AtomicKineticDataset:
    return AtomicKineticDataset(
        schema_version="atomic-kinetics/1",
        origin="synthetic",
        species=(KineticSpecies(
            species_id="synthetic-He", element="He", atomic_number=2, charge=0,
        ),),
        snapshot=_snapshot(
            (_level("g", 0.0), _level("e1", 2.0), _level("e2", 2.5)),
            (
                Transition(
                    transition_id="down1", upper_level_id="e1", lower_level_id="g",
                    wavelength_nm=1239.841984 / 2.0, einstein_a_s=1.0, source_id=_SRC,
                    wavelength_medium=WavelengthMedium.VACUUM,
                ),
                Transition(
                    transition_id="down2", upper_level_id="e2", lower_level_id="e1",
                    wavelength_nm=1239.841984 / 0.5, einstein_a_s=2.0, source_id=_SRC,
                    wavelength_medium=WavelengthMedium.VACUUM,
                ),
            ),
            snapshot_id="synthetic-v012d-cascade",
        ),
        processes=(),
    )


def _charge_state_dataset() -> AtomicKineticDataset:
    return AtomicKineticDataset(
        schema_version="atomic-kinetics/1",
        origin="synthetic",
        species=(
            KineticSpecies(
                species_id="synthetic-ArI", element="Ar", atomic_number=18, charge=0,
            ),
            KineticSpecies(
                species_id="synthetic-ArII", element="Ar", atomic_number=18, charge=1,
            ),
        ),
        snapshot=_snapshot(
            (
                _level("ArI:g", 0.0, species_id="synthetic-ArI"),
                _level("ArII:g", 0.0, species_id="synthetic-ArII"),
            ),
            (),
            snapshot_id="synthetic-v012d-charge-states",
        ),
        processes=(
            _process("ionize", "ArI:g", "ArII:g", "ionization", 1.0e-17),
            _process(
                "recombine", "ArII:g", "ArI:g", "recombination", 2.0e-17,
                mechanism="radiative",
            ),
        ),
    )


def _item(
    benchmark_id: str,
    basis: ValidationBasis,
    passed: bool,
    max_abs_error: float | None,
    metrics: dict[str, Any],
) -> ValidationBenchmarkItem:
    evidence = make_validation_evidence(basis)
    return ValidationBenchmarkItem(
        benchmark_id=benchmark_id,
        basis=evidence.basis,
        evidence_level=evidence.evidence_level,
        passed=bool(passed),
        max_abs_error=max_abs_error,
        metrics=metrics,
    )


def run_two_level_analytic_benchmark() -> ValidationBenchmarkItem:
    dataset = _two_level_dataset()
    network = build_coupled_cr_system(
        dataset, process_ids=("up",), radiative_ids=("down",),
        electron_temperature_eV=2.0, electron_density_m3=1.0e17,
    )
    a = 1.0e-17 * 1.0e17
    b = 5.0
    times = np.linspace(0.0, 1.0, 11)
    evolved = evolve_coupled_cr_at_times([1.0, 0.0], ((network, 1.0),), times)
    excited = a / (a + b) * (1.0 - np.exp(-(a + b) * times))
    expected = np.column_stack([1.0 - excited, excited])
    error = float(np.max(np.abs(evolved - expected)))
    conservation = float(np.max(np.abs(evolved.sum(axis=1) - 1.0)))
    nonnegative = bool(np.all(evolved >= -1e-12))
    passed = error < 1e-10 and conservation < 1e-12 and nonnegative
    return _item(
        "two_level_analytic", ValidationBasis.INDEPENDENT_REFERENCE, passed, error,
        {
            "conservation_error": conservation,
            "nonnegative": nonnegative,
            "samples": int(times.size),
        },
    )


def run_three_level_cascade_benchmark() -> ValidationBenchmarkItem:
    dataset = _three_level_cascade_dataset()
    network = build_coupled_cr_system(
        dataset, process_ids=(), radiative_ids=("down1", "down2"),
        electron_temperature_eV=2.0, electron_density_m3=1.0e17,
    )
    times = np.linspace(0.0, 1.0, 21)
    evolved = evolve_coupled_cr_at_times([0.0, 0.0, 1.0], ((network, 1.0),), times)
    b1 = 1.0
    b2 = 2.0
    n2 = np.exp(-b2 * times)
    n1 = b2 / (b2 - b1) * (np.exp(-b1 * times) - np.exp(-b2 * times))
    ng = 1.0 - n1 - n2
    expected = np.column_stack([ng, n1, n2])
    error = float(np.max(np.abs(evolved - expected)))
    conservation = float(np.max(np.abs(evolved.sum(axis=1) - 1.0)))
    nonnegative = bool(np.all(evolved >= -1e-12))
    passed = error < 1e-10 and conservation < 1e-12 and nonnegative
    return _item(
        "three_level_cascade_analytic", ValidationBasis.INDEPENDENT_REFERENCE, passed, error,
        {
            "conservation_error": conservation,
            "nonnegative": nonnegative,
            "samples": int(times.size),
        },
    )


def run_open_closed_boundary_benchmark() -> ValidationBenchmarkItem:
    dataset = _two_level_dataset()
    a = 1.0e-17 * 1.0e17
    b = 5.0
    closed = build_coupled_cr_system(
        dataset, process_ids=("up",), radiative_ids=("down",),
        electron_temperature_eV=2.0, electron_density_m3=1.0e17, boundary="closed",
    )
    closed_pop = solve_coupled_cr_steady(closed, totals_m3={"He": 1.0e18})
    closed_expected = np.array([b / (a + b), a / (a + b)]) * 1.0e18
    open_network = build_coupled_cr_system(
        dataset, process_ids=("up",), radiative_ids=("down",),
        electron_temperature_eV=2.0, electron_density_m3=1.0e17, boundary="open",
        source_m3_s={"g": 2.0}, loss_s={"e": 3.0},
    )
    open_pop = solve_coupled_cr_steady(open_network)
    open_expected = np.array([(b + 3.0) * 2.0 / (a * 3.0), 2.0 / 3.0])
    error = float(max(
        np.max(np.abs(closed_pop - closed_expected)),
        np.max(np.abs(open_pop - open_expected)),
    ))
    scale = max(float(np.max(np.abs(closed_expected))), 1.0)
    relative_error = float(error / scale)
    nonnegative = bool(np.all(closed_pop >= 0.0) and np.all(open_pop >= 0.0))
    passed = relative_error < 1e-8 and nonnegative
    return _item(
        "open_closed_boundary", ValidationBasis.INDEPENDENT_REFERENCE, passed, error,
        {
            "closed_population": closed_pop.tolist(),
            "open_population": open_pop.tolist(),
            "relative_error": relative_error,
            "nonnegative": nonnegative,
        },
    )


def run_extreme_rate_time_scale_benchmark() -> ValidationBenchmarkItem:
    dataset = _two_level_dataset()
    b = 5.0
    errors: dict[str, float] = {}
    conservation_errors: dict[str, float] = {}
    nonnegative_all = True
    for label, density in (("slow", 1.0e14), ("fast", 1.0e20)):
        network = build_coupled_cr_system(
            dataset, process_ids=("up",), radiative_ids=("down",),
            electron_temperature_eV=2.0, electron_density_m3=density,
        )
        a = 1.0e-17 * density
        times = np.array([0.0, 1.0e-5, 1.0e-4, 1.0e-3, 1.0e-2, 0.1, 1.0])
        evolved = evolve_coupled_cr_at_times([1.0, 0.0], ((network, 1.0),), times)
        excited = a / (a + b) * (1.0 - np.exp(-(a + b) * times))
        expected = np.column_stack([1.0 - excited, excited])
        errors[label] = float(np.max(np.abs(evolved - expected)))
        conservation_errors[label] = float(np.max(np.abs(evolved.sum(axis=1) - 1.0)))
        nonnegative_all &= bool(np.all(evolved >= -1e-12))
    max_error = max(errors.values())
    passed = max_error < 1e-9 and max(conservation_errors.values()) < 1e-12 and nonnegative_all
    return _item(
        "extreme_rates_time_scales", ValidationBasis.INDEPENDENT_REFERENCE, passed, max_error,
        {
            "errors": errors,
            "conservation_errors": conservation_errors,
            "nonnegative": nonnegative_all,
        },
    )


def run_charge_particle_conservation_benchmark() -> ValidationBenchmarkItem:
    dataset = _charge_state_dataset()
    full = build_coupled_cr_system(
        dataset, process_ids=("ionize", "recombine"), radiative_ids=(),
        electron_temperature_eV=2.0, electron_density_m3=1.0e17, boundary="closed",
    )
    total = 1.0e18
    steady = solve_coupled_cr_steady(full, totals_m3={"Ar": total})
    a = 1.0e-17 * 1.0e17
    b = 2.0e-17 * 1.0e17
    expected = np.array([b / (a + b), a / (a + b)]) * total
    error = float(np.max(np.abs(steady - expected)))
    conserved = float(abs(float(steady.sum()) - total))
    relative_error = float(error / max(float(np.max(np.abs(expected))), 1.0))
    particle_relative_deficit = float(conserved / total)
    nonnegative = bool(np.all(steady >= 0.0))
    charge_states = set(full.charge_by_state)
    passed = (
        relative_error < 1e-8 and particle_relative_deficit < 1e-8
        and nonnegative and charge_states == {0, 1}
    )
    return _item(
        "charge_particle_conservation", ValidationBasis.INDEPENDENT_REFERENCE, passed, error,
        {
            "steady_population": steady.tolist(),
            "particle_relative_deficit": particle_relative_deficit,
            "charge_states": sorted(charge_states),
            "relative_error": relative_error,
            "nonnegative": nonnegative,
        },
    )


def run_exposure_integration_count_balance_benchmark() -> ValidationBenchmarkItem:
    dataset = _two_level_dataset()
    a = 1.0e-17 * 1.0e17
    b = 5.0
    periods = (
        CoupledCRPeriod(2.0, 1.0e17, duration_s=0.5),
        CoupledCRPeriod(2.0, 0.0, duration_s=0.5),
    )
    wavelength = np.linspace(300.0e-9, 800.0e-9, 1001)
    instrument = build_generic_silicon_oes_model(
        exposure_s=1.0,
        conversion_counts_m2_sr_per_joule=1.0e7,
        ilsf_fwhm_m=0.5e-9,
        dark_rate_counts_s=0.5,
        read_noise_std_counts=0.0,
        full_well_counts=1.0e9,
        wavelength_min_m=300.0e-9,
        wavelength_max_m=800.0e-9,
        pixel_count=32,
        adc_bits=32,
        wavelength_medium=WavelengthMedium.VACUUM,
    )
    result = run_coupled_cr_timeline(
        dataset,
        process_ids=("up",),
        radiative_ids=("down",),
        periods=periods,
        sample_times_s=(0.0, 0.5, 1.0),
        initial_population_m3=(1.0, 0.0),
        exposures=(CoupledCRExposureWindow(0.0, 1.0),),
        boundary="closed",
        wavelength_m=wavelength,
        wavelength_medium=WavelengthMedium.VACUUM,
        line_of_sight_m=0.1,
        gaussian_sigma_m=0.05e-9,
        lorentz_hwhm_m=0.01e-9,
        instrument_model=instrument,
        quadrature_rtol=1.0e-9,
    )
    pulse_integral = a / (a + b) * (0.5 - (1.0 - np.exp(-(a + b) * 0.5)) / (a + b))
    end_excited = a / (a + b) * (1.0 - np.exp(-(a + b) * 0.5))
    afterglow_integral = end_excited * (1.0 - np.exp(-b * 0.5)) / b
    expected_integral = pulse_integral + afterglow_integral
    exposure = result.exposures[0]
    error = float(abs(exposure.integrated_population_m3_s[1] - expected_integral))
    observation = exposure.forward.instrument_observation
    assert observation is not None
    balance = exposure.forward.conservation.count_balance_relative_error
    mean_consistency = float(np.max(np.abs(
        exposure.mean_population_m3 - exposure.integrated_population_m3_s / exposure.exposure_s
    )))
    counts_valid = bool(
        np.all(np.isfinite(observation.expected_linear_counts))
        and np.all(observation.expected_linear_counts >= 0.0)
    )
    passed = (
        error < 2e-8 and balance is not None and balance < 1e-12
        and mean_consistency < 1e-12 and counts_valid
    )
    return _item(
        "exposure_integration_count_balance",
        ValidationBasis.INDEPENDENT_REFERENCE,
        passed,
        error,
        {
            "count_balance_relative_error": balance,
            "mean_integral_consistency": mean_consistency,
            "counts_valid": counts_valid,
        },
    )


def run_validation_benchmark_suite() -> CoupledCRValidationSuiteReport:
    items = (
        run_two_level_analytic_benchmark(),
        run_three_level_cascade_benchmark(),
        run_open_closed_boundary_benchmark(),
        run_extreme_rate_time_scale_benchmark(),
        run_charge_particle_conservation_benchmark(),
        run_exposure_integration_count_balance_benchmark(),
    )
    return CoupledCRValidationSuiteReport(
        suite_id="coupled-cr-v012d-synthetic-validation",
        items=items,
        experimental_validation="not_run_blocked",
        all_synthetic_or_reference_passed=all(item.passed for item in items),
    )


def _timeline_digest(result: Any) -> str:
    payload = {
        "sample_times_s": _array_sha256(result.sample_times_s),
        "populations_m3": _array_sha256(result.populations_m3),
        "spectral_density": _array_sha256(
            result.time_resolved_spectral_density_W_m2_sr_m
        ),
        "instant_lines": _array_sha256(result.instant_line_radiance_W_m2_sr),
        "exposure_counts": [
            _array_sha256(
                exposure.forward.instrument_observation.expected_linear_counts
            )
            for exposure in result.exposures
        ],
    }
    return _canonical_sha256(payload)


def benchmark_coupled_cr_timeline(
    dataset: AtomicKineticDataset | Any,
    *,
    process_ids: tuple[str, ...],
    radiative_ids: tuple[str, ...],
    periods: tuple[CoupledCRPeriod, ...],
    sample_times_s: tuple[float, ...],
    initial_population_m3: tuple[float, ...],
    exposures: tuple[CoupledCRExposureWindow, ...],
    boundary: Literal["closed", "open"] = "closed",
    wavelength_m: NDArray[np.float64] | tuple[float, ...],
    wavelength_medium: WavelengthMedium,
    line_of_sight_m: float,
    gaussian_sigma_m: float,
    lorentz_hwhm_m: float,
    instrument_model: GeneralSpectrometerModel,
    repeats: int = 3,
) -> CoupledCRPerformanceReport:
    """Benchmark repeated timeline calculation with cold/warm cache comparison."""

    if isinstance(repeats, bool) or not isinstance(repeats, int) or repeats < 1:
        raise ValueError("repeats must be a positive integer")

    def _run() -> Any:
        return run_coupled_cr_timeline(
            dataset,
            process_ids=process_ids,
            radiative_ids=radiative_ids,
            periods=periods,
            sample_times_s=sample_times_s,
            initial_population_m3=initial_population_m3,
            exposures=exposures,
            boundary=boundary,
            wavelength_m=wavelength_m,
            wavelength_medium=wavelength_medium,
            line_of_sight_m=line_of_sight_m,
            gaussian_sigma_m=gaussian_sigma_m,
            lorentz_hwhm_m=lorentz_hwhm_m,
            instrument_model=instrument_model,
            quadrature_rtol=1.0e-8,
        )

    _build_coupled_cr_system_cached.cache_clear()
    _cached_voigt_profile.cache_clear()
    tracemalloc.start()
    cold_start = time.perf_counter()
    cold_result = _run()
    cold_seconds = time.perf_counter() - cold_start
    digests = [_timeline_digest(cold_result)]
    warm_times: list[float] = []
    for _ in range(repeats):
        start = time.perf_counter()
        warm_result = _run()
        warm_times.append(time.perf_counter() - start)
        digests.append(_timeline_digest(warm_result))
    _, peak_memory = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    warm_mean = float(sum(warm_times) / len(warm_times))
    dataset_obj = dataset.dataset if hasattr(dataset, "dataset") else dataset
    state_count = len(dataset_obj.snapshot.levels)
    return CoupledCRPerformanceReport(
        state_count=state_count,
        process_count=len(dataset_obj.processes),
        transition_count=len(dataset_obj.snapshot.transitions),
        time_sample_count=len(sample_times_s),
        pixel_count=int(instrument_model.pixel_edges_m.size - 1),
        wavelength_count=int(np.asarray(wavelength_m).size),
        repeats=repeats,
        cold_seconds=cold_seconds,
        warm_seconds_per_repeat=warm_mean,
        speedup=(cold_seconds / warm_mean) if warm_mean > 0.0 else 0.0,
        peak_memory_bytes=int(peak_memory),
        result_sha256=_canonical_sha256(digests),
        identical_results=len(set(digests)) == 1,
        evidence=make_validation_evidence(ValidationBasis.HELD_OUT_CONDITION),
    )


def run_repeated_recovery_trials(
    spec: CoupledCRExperimentSpec,
    *,
    problem_id_prefix: str,
    parameter_specs: tuple[ParameterSpec, ...],
    truth_physical: dict[str, float],
    seeds: tuple[int, ...],
    noise_model: Literal[
        "noise_free_uniform", "synthetic_poisson_variance"
    ] = "synthetic_poisson_variance",
    max_evaluations: int = 240,
    relative_solution_tolerance: float = 1e-4,
    validation_scope: Literal[
        "same_model_synthetic_cycle", "independent_condition_test"
    ] = "same_model_synthetic_cycle",
) -> CoupledCRRecoveryTrialReport:
    """Repeat noisy synthetic inversions and report bias/RMSE/rejection/coverage."""

    if not seeds or len(set(seeds)) != len(seeds):
        raise ValueError("seeds must be non-empty and unique")
    if any(isinstance(seed, bool) or not isinstance(seed, int) or seed < 0 for seed in seeds):
        raise ValueError("seeds must be nonnegative integers")
    if noise_model not in ("noise_free_uniform", "synthetic_poisson_variance"):
        raise ValueError("unsupported synthetic noise_model")
    free = tuple(item for item in parameter_specs if item.role == "free")
    if not free:
        raise ValueError("repeated recovery requires at least one free parameter")
    missing = [item.name for item in free if item.name not in truth_physical]
    if missing:
        raise ValueError(f"truth_physical missing free parameter(s): {missing}")
    identity = coupled_cr_experiment_identity(spec, truth_physical)
    example_problem = make_coupled_cr_inference_problem(
        spec, problem_id=f"{problem_id_prefix}-identity", parameter_specs=parameter_specs,
    )
    predictor_identity = {
        "model_id": example_problem.forward_model.model_id,
        "model_family": example_problem.forward_model.model_family,
        "population_model": example_problem.forward_model.population_model,
        "transfer_mode": example_problem.forward_model.transfer_mode,
        "source_hashes": dict(sorted(example_problem.forward_model.source_hashes.items())),
        "parameter_specs_sha256": _canonical_sha256(
            [item.model_dump(mode="json") for item in parameter_specs]
        ),
    }
    generator_identity = {
        "spec_identity_sha256": identity.identity_sha256,
        "truth_physical": {str(key): float(value) for key, value in sorted(truth_physical.items())},
        "noise_model": noise_model,
        "variance_floor_counts2": 1.0,
        "evidence_level": "E3",
        "same_model_synthetic_cycle": validation_scope == "same_model_synthetic_cycle",
    }
    trials: list[CoupledCRRecoveryTrialSummary] = []
    accepted_estimates: dict[str, list[float]] = {item.name: [] for item in free}
    covered: dict[str, int] = {item.name: 0 for item in free}
    accepted_count = 0
    for seed in seeds:
        observation = make_coupled_cr_observation(
            spec,
            truth_physical,
            observation_id=f"{problem_id_prefix}-{seed}",
            noisy_seed=seed,
            noise_model=noise_model,
            variance_floor_counts2=1.0,
        )
        report = solve_coupled_cr_inversion(
            spec,
            problem_id=f"{problem_id_prefix}-{seed}",
            parameter_specs=parameter_specs,
            observation=observation,
            max_evaluations=max_evaluations,
            relative_solution_tolerance=relative_solution_tolerance,
            validation_scope=validation_scope,
        )
        estimated = (
            None if report.result.estimated_physical is None
            else {
                item.name: float(report.result.estimated_physical[item.name])
                for item in free
                if item.name in report.result.estimated_physical
            }
        )
        intervals = report.confidence_intervals_1sigma_physical
        trials.append(CoupledCRRecoveryTrialSummary(
            seed=seed,
            observation_id=observation.observation_id,
            observation_digest=observation.digest(),
            result_status=report.result.status,
            accepted=report.accepted,
            verdict=report.reliability.verdict,
            estimated_physical=estimated,
            confidence_intervals_1sigma_physical=(
                None if intervals is None else dict(intervals)
            ),
            rejection_reasons=tuple(report.reliability.rejection_reasons),
        ))
        if report.accepted and estimated is not None:
            accepted_count += 1
            for item in free:
                value = estimated[item.name]
                accepted_estimates[item.name].append(value)
                if intervals is not None and item.name in intervals:
                    low, high = intervals[item.name]
                    if low <= float(truth_physical[item.name]) <= high:
                        covered[item.name] += 1
    sample_size = len(seeds)
    parameter_summary: dict[str, dict[str, Any]] = {}
    for item in free:
        truth = float(truth_physical[item.name])
        values = accepted_estimates[item.name]
        count = len(values)
        if count:
            errors = [value - truth for value in values]
            bias = float(sum(errors) / count)
            rmse = float(sqrt(sum(error * error for error in errors) / count))
            coverage = float(covered[item.name] / count)
        else:
            bias = None
            rmse = None
            coverage = None
        parameter_summary[item.name] = {
            "truth": truth,
            "lower_bound": item.lower,
            "upper_bound": item.upper,
            "accepted_sample_size": count,
            "bias": bias,
            "rmse": rmse,
            "interval_coverage_fraction": coverage,
            "covered_count": covered[item.name],
        }
    return CoupledCRRecoveryTrialReport(
        problem_id=problem_id_prefix,
        generator_identity=generator_identity,
        predictor_identity=predictor_identity,
        noise_model=noise_model,
        seeds=tuple(seeds),
        sample_size=sample_size,
        accepted_count=accepted_count,
        rejection_rate=float((sample_size - accepted_count) / sample_size),
        parameter_summary=parameter_summary,
        trials=tuple(trials),
        evidence=make_validation_evidence(ValidationBasis.SAME_MODEL_SYNTHETIC),
        unknown_uncertainty_note=(
            "Reuses the existing six-category uncertainty budget. Unspecified real-data or "
            "instrument uncertainty sources remain unknown and are not assigned assumed "
            "distributions; reported coverage is limited to this synthetic noise model."
        ),
    )


__all__ = [
    "CoupledCRPerformanceReport",
    "CoupledCRRecoveryTrialReport",
    "CoupledCRRecoveryTrialSummary",
    "CoupledCRValidationSuiteReport",
    "ValidationBasis",
    "ValidationBenchmarkItem",
    "ValidationEvidence",
    "benchmark_coupled_cr_timeline",
    "make_validation_evidence",
    "run_charge_particle_conservation_benchmark",
    "run_exposure_integration_count_balance_benchmark",
    "run_extreme_rate_time_scale_benchmark",
    "run_open_closed_boundary_benchmark",
    "run_repeated_recovery_trials",
    "run_three_level_cascade_benchmark",
    "run_two_level_analytic_benchmark",
    "run_validation_benchmark_suite",
]
