"""ATM-02 EEDF comparison and time-resolved spectral analysis over canonical solvers.

All calculations reuse the existing energy-probability-density rate integration,
Klein-Rosseland reverse rates, 15-state EEDF CR assembly and stiff transient CR
solver. Distributions, atomic inputs and results remain synthetic/simulation
assumptions with review_status='unreviewed'; no experimental validation or
production EEDF approval is claimed.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy.constants import h as planck_constant
from scipy.special import gamma, gammaincc

from arspectwin.atomic.lxcat import MappedGroundExcitation
from arspectwin.kinetics.eedf_network import (
    EEDFCRNetwork,
    assemble_eedf_cr_network,
    build_eedf_collision_pairs,
    zero_onset_eedf_channel,
)
from arspectwin.kinetics.eedf_reverse import (
    EnergyGapConvention,
    ProcessFamily,
    reverse_rate_from_eedf,
)
from arspectwin.kinetics.electron_average import (
    EnergyProbabilityDensity,
    average_excitation_rate,
    maxwellian_reference,
)
from arspectwin.kinetics.system import assemble_rate_matrix
from arspectwin.schemas import AtomicSnapshot, WavelengthMedium
from arspectwin.simulate.m2_forward import (
    M2EEDFSourceInput,
    M2EEDFSourceResult,
    calculate_m2_eedf_source,
)
from arspectwin.simulate.m2_public_sources import LoadedM2PublicInputs

FloatArray = NDArray[np.float64]

ATM02_MODEL_VERSION = "atm02-eedf/1.0.0"
ATM02_EVIDENCE_LABEL = (
    "parameterized EEDF simulation assumptions with public Ar I cross sections; "
    "unreviewed E2/E3; no experimental validation or production approval"
)
ATM02_METASTABLE_ENERGIES_EV = (11.54835442, 11.72316039)
ATM02_RESONANCE_ENERGIES_EV = (11.62359272, 11.82807116)
PHOTON_ENERGY_FACTOR_J_M = float(planck_constant * 299792458.0)


@dataclass(frozen=True)
class EEDFDistributionSpec:
    """Named EEDF distribution with its declared shape parameters and mean energy."""

    name: str
    family: str
    distribution: EnergyProbabilityDensity
    mean_energy_eV: float
    equivalent_temperature_eV: float
    parameters: dict[str, Any]


@dataclass(frozen=True)
class PublicEEDFCaseResult:
    """One public-data 15-state EEDF CR case with coverage and rate diagnostics."""

    case_id: str
    distribution_name: str
    energy_gap_convention: EnergyGapConvention
    mean_energy_eV: float
    distribution_stats: dict[str, float]
    result: M2EEDFSourceResult
    coverage: dict[str, Any]
    rates_by_family: dict[str, float]
    population_by_level_id: dict[str, float]
    line_radiance_by_transition: dict[str, float]
    metastable_and_resonance: dict[str, float]


@dataclass(frozen=True)
class EEDFRateComponents:
    """Radiative and collisional EEDF matrices at unit electron density."""

    state_ids: tuple[str, ...]
    radiative_matrix_s: FloatArray
    electron_coeff_matrix_m3_s: FloatArray
    network: EEDFCRNetwork


@dataclass(frozen=True)
class EEDFPhaseRateProvider:
    """Piecewise-EEDF transient provider over existing Tabulated-style matrix interpolation."""

    state_ids: tuple[str, ...]
    radiative_matrix_s: FloatArray
    phase_temperatures_eV: tuple[float, ...]
    electron_coeff_matrices_m3_s: tuple[FloatArray, ...]

    def __post_init__(self) -> None:
        size = len(self.state_ids)
        temperatures = np.asarray(self.phase_temperatures_eV, dtype=np.float64)
        if size < 2 or len(set(self.state_ids)) != size:
            raise ValueError("state_ids must contain at least two unique states")
        if (
            temperatures.ndim != 1
            or temperatures.size < 1
            or not np.all(np.isfinite(temperatures))
            or np.any(temperatures <= 0.0)
            or (temperatures.size > 1 and np.any(np.diff(temperatures) <= 0.0))
        ):
            raise ValueError("phase_temperatures_eV must be strictly increasing and positive")
        radiative = np.asarray(self.radiative_matrix_s, dtype=np.float64)
        if radiative.shape != (size, size) or not np.all(np.isfinite(radiative)):
            raise ValueError("radiative_matrix_s shape or values are invalid")
        for index, matrix in enumerate(self.electron_coeff_matrices_m3_s):
            arr = np.asarray(matrix, dtype=np.float64)
            if arr.shape != (size, size) or not np.all(np.isfinite(arr)):
                raise ValueError(f"electron coefficient matrix {index} is invalid")
            if np.any(arr[~np.eye(size, dtype=bool)] < 0.0):
                raise ValueError("electron coefficient matrix violates Metzler sign")
        self._validate_column_conservation(radiative, "radiative_matrix_s")
        for index, matrix in enumerate(self.electron_coeff_matrices_m3_s):
            self._validate_column_conservation(
                np.asarray(matrix, dtype=np.float64),
                f"electron_coeff_matrices_m3_s[{index}]",
            )

    @staticmethod
    def _validate_column_conservation(matrix: FloatArray, label: str) -> None:
        scale = np.maximum(1.0, np.max(np.abs(matrix), axis=0))
        error = float(np.max(np.abs(matrix.sum(axis=0)) / scale))
        if not math.isfinite(error) or error > 1.0e-10:
            raise ValueError(f"{label} is not column conserved: {error:.3e}")

    def rate_matrix_s(
        self, electron_temperature_eV: float, electron_density_m3: float,
    ) -> FloatArray:
        te = float(electron_temperature_eV)
        ne = float(electron_density_m3)
        if not math.isfinite(te) or te <= 0.0:
            raise ValueError("electron_temperature_eV must be positive and finite")
        if not math.isfinite(ne) or ne < 0.0:
            raise ValueError("electron_density_m3 must be nonnegative and finite")
        temps = np.asarray(self.phase_temperatures_eV, dtype=np.float64)
        tol = 64.0 * np.finfo(np.float64).eps * max(float(temps[-1]), 1.0)
        if te < float(temps[0]) - tol or te > float(temps[-1]) + tol:
            raise ValueError(
                f"phase-averaged temperature {te:.6g} eV lies outside declared "
                f"[{float(temps[0]):.6g}, {float(temps[-1]):.6g}] eV range"
            )
        if temps.size == 1 or math.isclose(te, float(temps[0]), rel_tol=1e-12, abs_tol=tol):
            coll = np.asarray(self.electron_coeff_matrices_m3_s[0], dtype=np.float64)
        elif math.isclose(te, float(temps[-1]), rel_tol=1e-12, abs_tol=tol):
            coll = np.asarray(self.electron_coeff_matrices_m3_s[-1], dtype=np.float64)
        else:
            hi_index = int(np.searchsorted(temps, te, side="right"))
            hi_index = min(max(hi_index, 1), temps.size - 1)
            lo_index = hi_index - 1
            t_lo, t_hi = float(temps[lo_index]), float(temps[hi_index])
            weight = (te - t_lo) / (t_hi - t_lo)
            coll = (
                (1.0 - weight) * self.electron_coeff_matrices_m3_s[lo_index]
                + weight * self.electron_coeff_matrices_m3_s[hi_index]
            )
        matrix = self.radiative_matrix_s + ne * coll
        return np.asarray(matrix, dtype=np.float64)


def _normalization_check(
    energy: FloatArray, pdf: FloatArray, omitted: float, label: str,
) -> EnergyProbabilityDensity:
    mass = float(np.trapezoid(pdf, energy))
    if not math.isfinite(mass) or abs(mass + omitted - 1.0) > 1.0e-6:
        raise ValueError(
            f"{label} normalization mismatch: mass={mass:.12g}, omitted={omitted:.12g}"
        )
    return EnergyProbabilityDensity(
        tuple(float(value) for value in energy),
        tuple(float(value) for value in pdf),
        float(omitted),
        label,
    )


def maxwellian_at_mean(
    mean_energy_eV: float, *, max_energy_eV: float = 120.0, points: int = 4001,
) -> EnergyProbabilityDensity:
    if not math.isfinite(mean_energy_eV) or mean_energy_eV <= 0.0:
        raise ValueError("mean_energy_eV must be positive and finite")
    return maxwellian_reference(
        mean_energy_eV * 2.0 / 3.0, max_energy_eV=max_energy_eV, points=points,
    )


def druyvesteyn_same_mean(
    mean_energy_eV: float, *, max_energy_eV: float = 120.0, points: int = 4001,
) -> EnergyProbabilityDensity:
    """P(E)=C*sqrt(E)*exp(-(E/alpha)^2) with alpha fixed by the requested mean energy."""

    if (
        not math.isfinite(mean_energy_eV) or mean_energy_eV <= 0.0
        or not math.isfinite(max_energy_eV) or max_energy_eV <= 0.0
        or isinstance(points, bool) or not isinstance(points, int) or points < 3
    ):
        raise ValueError("positive mean/max energy and at least three points required")
    alpha = mean_energy_eV * float(gamma(0.75)) / float(gamma(1.25))
    energy = np.linspace(0.0, math.sqrt(max_energy_eV), points) ** 2
    normalization = 2.0 / (alpha ** 1.5 * float(gamma(0.75)))
    pdf = normalization * np.sqrt(energy) * np.exp(-((energy / alpha) ** 2))
    omitted = float(gammaincc(0.75, (max_energy_eV / alpha) ** 2))
    return _normalization_check(
        energy, pdf, omitted,
        f"Druyvesteyn same-mean hypothesis; mean_energy_eV={mean_energy_eV:g}; alpha={alpha:g}",
    )


def bimaxwellian_same_mean(
    mean_energy_eV: float, *,
    cold_temperature_eV: float = 1.5,
    hot_temperature_eV: float = 6.0,
    max_energy_eV: float = 120.0,
    points: int = 4001,
) -> EnergyProbabilityDensity:
    """Two-Maxwellian mixture with hot weight fixed by the requested mean energy."""

    if (
        not math.isfinite(mean_energy_eV) or mean_energy_eV <= 0.0
        or not math.isfinite(cold_temperature_eV) or cold_temperature_eV <= 0.0
        or not math.isfinite(hot_temperature_eV) or hot_temperature_eV <= cold_temperature_eV
        or not math.isfinite(max_energy_eV) or max_energy_eV <= 0.0
        or isinstance(points, bool) or not isinstance(points, int) or points < 3
    ):
        raise ValueError("invalid bi-Maxwellian mean temperature/grid parameters")
    mean_temperature = mean_energy_eV * 2.0 / 3.0
    if not cold_temperature_eV < mean_temperature < hot_temperature_eV:
        raise ValueError("mean equivalent temperature must lie strictly between cold and hot")
    hot_weight = (mean_temperature - cold_temperature_eV) / (
        hot_temperature_eV - cold_temperature_eV
    )
    energy = np.linspace(0.0, math.sqrt(max_energy_eV), points) ** 2

    def component(temperature_eV: float) -> FloatArray:
        values = (
            2.0 / math.sqrt(math.pi) * np.sqrt(energy) / temperature_eV ** 1.5
            * np.exp(-energy / temperature_eV)
        )
        return np.asarray(values, dtype=np.float64)

    pdf = (
        (1.0 - hot_weight) * component(cold_temperature_eV)
        + hot_weight * component(hot_temperature_eV)
    )
    omitted = (
        (1.0 - hot_weight) * float(gammaincc(1.5, max_energy_eV / cold_temperature_eV))
        + hot_weight * float(gammaincc(1.5, max_energy_eV / hot_temperature_eV))
    )
    return _normalization_check(
        energy, pdf, omitted,
        f"bi-Maxwellian same-mean hypothesis; mean_energy_eV={mean_energy_eV:g}; "
        f"Tc={cold_temperature_eV:g}; Th={hot_temperature_eV:g}; hot_weight={hot_weight:g}",
    )


def build_atm02_distributions(
    reference_temperature_eV: float = 2.0,
    *,
    max_energy_eV: float = 120.0,
    points: int = 4001,
) -> tuple[EEDFDistributionSpec, ...]:
    if not math.isfinite(reference_temperature_eV) or reference_temperature_eV <= 0.0:
        raise ValueError("reference_temperature_eV must be positive and finite")
    mean_energy = 1.5 * reference_temperature_eV
    cold = 0.75 * reference_temperature_eV
    hot = 3.0 * reference_temperature_eV
    return (
        EEDFDistributionSpec(
            name="maxwellian_reference",
            family="maxwellian",
            distribution=maxwellian_at_mean(
                mean_energy, max_energy_eV=max_energy_eV, points=points,
            ),
            mean_energy_eV=mean_energy,
            equivalent_temperature_eV=reference_temperature_eV,
            parameters={"temperature_eV": reference_temperature_eV},
        ),
        EEDFDistributionSpec(
            name="druyvesteyn_same_mean",
            family="druyvesteyn",
            distribution=druyvesteyn_same_mean(
                mean_energy, max_energy_eV=max_energy_eV, points=points,
            ),
            mean_energy_eV=mean_energy,
            equivalent_temperature_eV=reference_temperature_eV,
            parameters={
                "mean_energy_eV": mean_energy,
                "alpha_eV": mean_energy * float(gamma(0.75)) / float(gamma(1.25)),
                "formula": "P(E)=C*sqrt(E)*exp(-(E/alpha)^2)",
            },
        ),
        EEDFDistributionSpec(
            name="bimaxwellian_same_mean",
            family="bi_maxwellian",
            distribution=bimaxwellian_same_mean(
                mean_energy,
                cold_temperature_eV=cold,
                hot_temperature_eV=hot,
                max_energy_eV=max_energy_eV,
                points=points,
            ),
            mean_energy_eV=mean_energy,
            equivalent_temperature_eV=reference_temperature_eV,
            parameters={
                "mean_energy_eV": mean_energy,
                "cold_temperature_eV": cold,
                "hot_temperature_eV": hot,
                "hot_weight": (1.5 * reference_temperature_eV - 1.5 * cold)
                / (1.5 * hot - 1.5 * cold),
                "formula": "P(E)=(1-w)*P_Max(Tc)+w*P_Max(Th)",
            },
        ),
    )


def distribution_diagnostics(
    distribution: EnergyProbabilityDensity,
    *,
    thresholds_eV: tuple[float, ...] = (
        ATM02_METASTABLE_ENERGIES_EV[0], ATM02_METASTABLE_ENERGIES_EV[1],
        13.0, 15.7596119,
    ),
) -> dict[str, float]:
    energy = np.asarray(distribution.energy_eV, dtype=np.float64)
    pdf = np.asarray(distribution.probability_per_eV, dtype=np.float64)
    represented = float(np.trapezoid(pdf, energy))
    mean = float(np.trapezoid(energy * pdf, energy))
    second = float(np.trapezoid(energy ** 2 * pdf, energy))
    variance = max(second - mean ** 2, 0.0)
    stats: dict[str, float] = {
        "represented_probability": represented,
        "omitted_probability": float(distribution.omitted_probability),
        "total_declared_probability": represented + float(distribution.omitted_probability),
        "mean_energy_eV": mean,
        "variance_eV2": variance,
        "rms_energy_eV": math.sqrt(max(second, 0.0)),
        "equivalent_temperature_from_mean_eV": mean * 2.0 / 3.0,
    }
    for threshold in thresholds_eV:
        mask = energy >= threshold
        tail = float(np.trapezoid(pdf[mask], energy[mask])) if int(mask.sum()) >= 2 else 0.0
        if threshold <= float(energy[-1]):
            # linear interpolation near the threshold keeps the tail integral consistent
            below = int(np.searchsorted(energy, threshold))
            if 0 < below < energy.size:
                e0, e1 = float(energy[below - 1]), float(energy[below])
                p0, p1 = float(pdf[below - 1]), float(pdf[below])
                p_threshold = p0 + (p1 - p0) * (threshold - e0) / (e1 - e0)
                partial = 0.5 * (p_threshold + p1) * (e1 - threshold)
                tail = partial + (
                    float(np.trapezoid(pdf[below:], energy[below:]))
                    if energy.size - below >= 2 else 0.0
                )
            tail += float(distribution.omitted_probability)
        key = f"probability_above_{threshold:.6f}_eV".replace(".", "p")
        stats[key] = float(tail)
    return stats


def _level_role(level_id: str, atomic: AtomicSnapshot) -> str:
    if level_id == "ar-i-ground":
        return "ground"
    level = next((item for item in atomic.levels if item.level_id == level_id), None)
    if level is None:
        return "unknown"
    configuration = level.configuration or ""
    if ".4s" in configuration:
        return "4s"
    if ".4p" in configuration:
        return "4p"
    for energy in ATM02_METASTABLE_ENERGIES_EV + ATM02_RESONANCE_ENERGIES_EV:
        if math.isclose(level.energy_eV, energy, rel_tol=0.0, abs_tol=1e-4):
            return "4s"
    return "unknown"


def _coverage_for_distribution(
    distribution: EnergyProbabilityDensity,
    loaded: LoadedM2PublicInputs,
    energy_gap_convention: EnergyGapConvention,
    *,
    max_uncovered_probability: float,
) -> dict[str, Any]:
    atomic = loaded.atomic_loaded.snapshot
    channels: list[tuple[ProcessFamily, Any]] = [
        *[("ground", channel) for channel in loaded.ground_mapped],
        *[("stepwise", zero_onset_eedf_channel(channel)) for channel in loaded.stepwise_mapped],
        *[("mixing", zero_onset_eedf_channel(channel)) for channel in loaded.mixing_mapped],
    ]
    max_uncovered = 0.0
    min_represented = 1.0
    tail_flags: list[bool] = []
    min_integration = float("inf")
    max_integration = 0.0
    for _, channel in channels:
        forward = average_excitation_rate(
            channel, distribution, max_uncovered_probability=max_uncovered_probability,
        )
        reverse = reverse_rate_from_eedf(
            channel,
            atomic,
            distribution,
            energy_gap_convention=energy_gap_convention,
            max_uncovered_probability=max_uncovered_probability,
        )
        max_uncovered = max(max_uncovered, forward.uncovered_probability,
                            reverse.uncovered_probability)
        min_represented = min(min_represented, forward.represented_probability,
                              reverse.represented_probability)
        tail_flags.append(bool(reverse.tail_rate_error_bounded))
        min_integration = min(min_integration, forward.integration_min_eV,
                              reverse.integration_min_eV)
        max_integration = max(max_integration, forward.integration_max_eV,
                              reverse.integration_max_eV)
    return {
        "channel_count": len(channels),
        "max_uncovered_probability": max_uncovered,
        "min_represented_probability": min_represented,
        "all_channels_within_uncovered_limit": bool(
            max_uncovered <= max_uncovered_probability
        ),
        "tail_rate_error_bounded": bool(any(tail_flags)),
        "tail_rate_error_bounded_channel_count": int(sum(tail_flags)),
        "integration_min_eV": min_integration,
        "integration_max_eV": max_integration,
    }


def run_public_15state_eedf_case(
    loaded: LoadedM2PublicInputs,
    distribution: EnergyProbabilityDensity,
    *,
    distribution_name: str,
    case_id: str,
    energy_gap_convention: EnergyGapConvention = "atomic_gap",
    electron_density_m3: float = 1.0e16,
    neutral_argon_density_m3: float = 1.0e21,
    line_of_sight_m: float = 0.05,
    beta_1s4: float = 0.01,
    beta_1s2: float = 0.1,
    wavelength_medium: WavelengthMedium = WavelengthMedium.AIR,
    source_bounds_m: tuple[float, float] = (745.0e-9, 815.0e-9),
    sampling_fwhm_m: float = 0.10e-9,
    intrinsic_gaussian_sigma_pm: float = 20.0,
    source_grid_points: int = 501,
    max_uncovered_probability: float = 1.0e-6,
) -> PublicEEDFCaseResult:
    atomic = loaded.atomic_loaded.snapshot
    request = M2EEDFSourceInput(
        atomic=atomic,
        resonance=loaded.resonance,
        resonance_1s4_id=loaded.resonance_1s4_id,
        resonance_1s2_id=loaded.resonance_1s2_id,
        ground_mapped=loaded.ground_mapped,
        stepwise_mapped=loaded.stepwise_mapped,
        mixing_mapped=loaded.mixing_mapped,
        distribution=distribution,
        energy_gap_convention=energy_gap_convention,
        electron_density_m3=electron_density_m3,
        neutral_argon_density_m3=neutral_argon_density_m3,
        line_of_sight_m=line_of_sight_m,
        beta_1s4=beta_1s4,
        beta_1s2=beta_1s2,
        wavelength_medium=wavelength_medium,
        source_bounds_m=source_bounds_m,
        sampling_fwhm_m=sampling_fwhm_m,
        intrinsic_gaussian_sigma_pm=intrinsic_gaussian_sigma_pm,
        source_grid_points=source_grid_points,
        max_uncovered_probability=max_uncovered_probability,
    )
    edge_solution = calculate_m2_eedf_source(request)
    coverage = _coverage_for_distribution(
        distribution, loaded, energy_gap_convention,
        max_uncovered_probability=max_uncovered_probability,
    )
    pairs = edge_solution.solution.network.collision_pairs
    if len(pairs) != 54:
        raise ValueError("expected 54 EEDF collision pairs")
    rates: dict[str, float] = {}
    for family in ("ground", "stepwise", "mixing"):
        family_pairs = [pair for pair in pairs if pair.family == family]
        rates[f"{family}_forward_sum_m3_s"] = float(
            sum(pair.forward_rate_m3_s for pair in family_pairs)
        )
        rates[f"{family}_reverse_sum_m3_s"] = float(
            sum(pair.reverse_rate_m3_s for pair in family_pairs)
        )
    for family in ("ground", "stepwise", "mixing"):
        family_pairs = [pair for pair in pairs if pair.family == family]
        for role in ("4s", "4p"):
            selected = [
                pair for pair in family_pairs
                if _level_role(pair.upper_level_id, atomic) == role
            ]
            if selected:
                rates[f"{family}_to_{role}_forward_sum_m3_s"] = float(
                    sum(pair.forward_rate_m3_s for pair in selected)
                )
                rates[f"{family}_to_{role}_reverse_sum_m3_s"] = float(
                    sum(pair.reverse_rate_m3_s for pair in selected)
                )
    population = {
        level_id: float(value)
        for level_id, value in zip(
            edge_solution.population.level_ids,
            edge_solution.population.values,
            strict=True,
        )
    }
    line_radiance = {
        transition_id: float(value)
        for transition_id, value in zip(
            edge_solution.intrinsic.transition_ids,
            edge_solution.intrinsic.integrated_line_radiance_W_m2_sr,
            strict=True,
        )
    }
    sorted_levels = sorted(atomic.levels, key=lambda level: level.energy_eV)
    four_s_levels = sorted_levels[:4]
    four_p_levels = sorted_levels[4:14]
    total_argon = sum(population.values())
    metastable_total = 0.0
    resonance_total = 0.0
    for level in four_s_levels:
        value = population.get(level.level_id, 0.0)
        if any(
            math.isclose(level.energy_eV, energy, rel_tol=0.0, abs_tol=1e-4)
            for energy in ATM02_METASTABLE_ENERGIES_EV
        ):
            metastable_total += value
        else:
            resonance_total += value
    four_s_total = sum(population.get(level.level_id, 0.0) for level in four_s_levels)
    four_p_total = sum(population.get(level.level_id, 0.0) for level in four_p_levels)
    return PublicEEDFCaseResult(
        case_id=case_id,
        distribution_name=distribution_name,
        energy_gap_convention=energy_gap_convention,
        mean_energy_eV=distribution_diagnostics(distribution)["mean_energy_eV"],
        distribution_stats=distribution_diagnostics(distribution),
        result=edge_solution,
        coverage=coverage,
        rates_by_family=rates,
        population_by_level_id=population,
        line_radiance_by_transition=line_radiance,
        metastable_and_resonance={
            "total_argon_m3": total_argon,
            "ground_population_m3": population.get("ar-i-ground", 0.0),
            "four_s_total_m3": four_s_total,
            "four_p_total_m3": four_p_total,
            "metastable_4s_m3": metastable_total,
            "resonance_4s_m3": resonance_total,
            "metastable_4s_fraction_of_total": metastable_total / total_argon,
            "resonance_4s_fraction_of_total": resonance_total / total_argon,
            "four_s_fraction_of_total": four_s_total / total_argon,
            "four_p_fraction_of_total": four_p_total / total_argon,
        },
    )


def atomic_line_radiances(
    atomic: AtomicSnapshot,
    population_by_level_id: dict[str, float],
    *,
    line_of_sight_m: float,
) -> dict[str, float]:
    if not math.isfinite(line_of_sight_m) or line_of_sight_m <= 0.0:
        raise ValueError("line_of_sight_m must be positive and finite")
    rows: dict[str, float] = {}
    for transition in atomic.transitions:
        upper_population = float(
            population_by_level_id.get(transition.upper_level_id, 0.0)
        )
        wavelength_m = float(transition.wavelength_nm) * 1e-9
        photon_energy = PHOTON_ENERGY_FACTOR_J_M / wavelength_m
        rows[transition.transition_id] = (
            upper_population * line_of_sight_m * float(transition.einstein_a_s)
            * photon_energy / (4.0 * math.pi)
        )
    return rows


def build_eedf_rate_components(
    loaded: LoadedM2PublicInputs,
    distribution: EnergyProbabilityDensity,
    *,
    energy_gap_convention: EnergyGapConvention = "atomic_gap",
    beta_1s4: float = 0.01,
    beta_1s2: float = 0.1,
    max_uncovered_probability: float = 1.0e-6,
) -> EEDFRateComponents:
    """Assemble unit-density radiative and electron-collisional matrices for an EEDF."""

    atomic = loaded.atomic_loaded.snapshot
    stepwise = tuple(zero_onset_eedf_channel(ch) for ch in loaded.stepwise_mapped)
    mixing = tuple(zero_onset_eedf_channel(ch) for ch in loaded.mixing_mapped)
    pairs = build_eedf_collision_pairs(
        distribution,
        atomic,
        loaded.ground_mapped,
        stepwise,
        mixing,
        energy_gap_convention=energy_gap_convention,
        max_uncovered_probability=max_uncovered_probability,
    )
    network = _assemble_components_network(
        loaded,
        pairs,
        energy_gap_convention=energy_gap_convention,
        beta_1s4=beta_1s4,
        beta_1s2=beta_1s2,
    )
    state_ids = network.system.state_ids
    collisional_groups = {
        "electron_ground_to_4s",
        "electron_ground_to_4p",
        "electron_4s_to_ground",
        "electron_4p_to_ground",
        "electron_stepwise_4s_to_4p",
        "electron_stepwise_4p_to_4s",
        "electron_mixing_4s_up",
        "electron_mixing_4s_down",
    }
    unknown = {
        process.process_group for process in network.active_processes
        if process.process_group not in collisional_groups
        and process.process_group != "radiative_4p_to_4s"
        and process.process_group != "4s_resonance_ground_radiation"
    }
    if unknown:
        raise ValueError(f"unclassified EEDF process_group values: {sorted(unknown)}")
    radiative = tuple(
        process for process in network.active_processes
        if process.process_group not in collisional_groups
    )
    collisional = tuple(
        process for process in network.active_processes
        if process.process_group in collisional_groups
    )
    radial_matrix = assemble_rate_matrix(state_ids, radiative).matrix_s
    coll_matrix = assemble_rate_matrix(state_ids, collisional).matrix_s
    for label, matrix in (("radiative", radial_matrix), ("collisional", coll_matrix)):
        scale = np.maximum(1.0, np.max(np.abs(matrix), axis=0))
        error = float(np.max(np.abs(matrix.sum(axis=0)) / scale))
        if error > 1.0e-10:
            raise ValueError(f"EEDF {label} matrix not column conserved: {error:.3e}")
    return EEDFRateComponents(
        state_ids=state_ids,
        radiative_matrix_s=np.asarray(radial_matrix, dtype=np.float64),
        electron_coeff_matrix_m3_s=np.asarray(coll_matrix, dtype=np.float64),
        network=network,
    )


def _assemble_components_network(
    loaded: LoadedM2PublicInputs,
    pairs: tuple[Any, ...],
    *,
    energy_gap_convention: EnergyGapConvention,
    beta_1s4: float,
    beta_1s2: float,
) -> EEDFCRNetwork:
    atomic = loaded.atomic_loaded.snapshot
    return assemble_eedf_cr_network(
        atomic,
        loaded.resonance,
        pairs,
        electron_density_m3=1.0,
        escape_factors={
            loaded.resonance_1s4_id: beta_1s4,
            loaded.resonance_1s2_id: beta_1s2,
        },
        energy_gap_convention=energy_gap_convention,
    )


def build_eedf_phase_provider(
    pulse: EEDFRateComponents,
    afterglow: EEDFRateComponents,
    *,
    pulse_temperature_eV: float = 2.0,
    afterglow_temperature_eV: float = 1.0,
) -> EEDFPhaseRateProvider:
    if pulse.state_ids != afterglow.state_ids:
        raise ValueError("pulse and afterglow EEDF components must share state_ids")
    if not np.allclose(
        pulse.radiative_matrix_s, afterglow.radiative_matrix_s, rtol=1e-12, atol=0.0,
    ):
        raise ValueError("pulse and afterglow radiative matrices differ")
    if pulse_temperature_eV <= afterglow_temperature_eV:
        raise ValueError("pulse_temperature_eV must exceed afterglow_temperature_eV")
    return EEDFPhaseRateProvider(
        state_ids=pulse.state_ids,
        radiative_matrix_s=np.asarray(pulse.radiative_matrix_s, dtype=np.float64),
        phase_temperatures_eV=(afterglow_temperature_eV, pulse_temperature_eV),
        electron_coeff_matrices_m3_s=(
            np.asarray(afterglow.electron_coeff_matrix_m3_s, dtype=np.float64),
            np.asarray(pulse.electron_coeff_matrix_m3_s, dtype=np.float64),
        ),
    )


def eedf_integration_convergence(
    loaded: LoadedM2PublicInputs,
    distribution_factory: Any,
    *,
    mean_energy_eV: float,
    sample_counts: tuple[int, ...] = (1001, 2001, 4001),
    energy_gap_convention: EnergyGapConvention = "atomic_gap",
    max_energy_eV: float = 120.0,
) -> list[dict[str, float]]:
    """Check mean-energy and representative rate convergence with EEDF grid refinement."""

    atomic = loaded.atomic_loaded.snapshot
    channel: MappedGroundExcitation = loaded.ground_mapped[0]
    rows: list[dict[str, float]] = []
    for points in sample_counts:
        distribution = distribution_factory(
            mean_energy_eV, max_energy_eV=max_energy_eV, points=points,
        )
        stats = distribution_diagnostics(distribution)
        forward = average_excitation_rate(channel, distribution)
        reverse = reverse_rate_from_eedf(
            channel,
            atomic,
            distribution,
            energy_gap_convention=energy_gap_convention,
        )
        rows.append({
            "sample_count": float(points),
            "represented_probability": stats["represented_probability"],
            "omitted_probability": stats["omitted_probability"],
            "mean_energy_eV": stats["mean_energy_eV"],
            "forward_rate_m3_s": forward.rate_coefficient_m3_s,
            "reverse_rate_m3_s": reverse.rate_coefficient_m3_s,
            "max_uncovered_probability": max(
                forward.uncovered_probability, reverse.uncovered_probability,
            ),
            "tail_rate_error_bounded": 1.0 if reverse.tail_rate_error_bounded else 0.0,
        })
    return rows


__all__ = [
    "ATM02_EVIDENCE_LABEL",
    "ATM02_MODEL_VERSION",
    "EEDFDistributionSpec",
    "EEDFPhaseRateProvider",
    "EEDFRateComponents",
    "PublicEEDFCaseResult",
    "atomic_line_radiances",
    "bimaxwellian_same_mean",
    "build_atm02_distributions",
    "build_eedf_phase_provider",
    "build_eedf_rate_components",
    "distribution_diagnostics",
    "druyvesteyn_same_mean",
    "eedf_integration_convergence",
    "maxwellian_at_mean",
    "run_public_15state_eedf_case",
]
