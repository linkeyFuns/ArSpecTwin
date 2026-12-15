"""Time-resolved finite-gate synthetic SR430 observation for transient CR kinetics (V0.7-B).

Explicitly separated from stationary ``SR430SceneAcquisition`` so steady-state time
binning is never confused with time-resolved pulsed-plasma OES. Reuses existing
``atomic_cr_spectrum`` and ``predict_synthetic_sr430_counts`` to compute the exact
per-upper-level spectral-to-count-rate basis matrix, then integrates the continuous
transient population trajectory over each delayed/jittered SR430 gate bin using
Gauss-Legendre (and optional Gauss-Hermite trigger-jitter) quadrature.

Peak instantaneous total count rate ``R_signal(t) + R_dark`` is checked against
``calibration.maximum_linear_rate_counts_s`` at every quadrature node so brief pulse
spikes cannot bypass PMT/SR430 dead-time limits behind a low bin average.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import minimize_scalar

from arspectwin.instrument.acquisition import ScanAcquisitionBlockedError, ScanAxis, TimeBinSpec
from arspectwin.instrument.sr430 import (
    SR430Configuration,
    SR430SyntheticCalibration,
    predict_synthetic_sr430_counts,
)
from arspectwin.kinetics.transient_cr import TRANSIENT_MISSING_PHYSICS, TransientCRSolution
from arspectwin.schemas import AtomicSnapshot, WavelengthMedium
from arspectwin.simulate.m2_forward import _build_m2_adaptive_source_grid
from arspectwin.spectra.cr import atomic_cr_spectrum
from arspectwin.spectra.photon_energy import (
    LEGACY_PHOTON_ENERGY_CONVENTION,
    PhotonEnergyConvention,
)

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]

_MAX_TRANSIENT_EVAL_WORKLOAD = 20_000_000
_MAX_POISSON_LAMBDA = 1.0e15


def _is_finite_float(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


@dataclass(frozen=True, kw_only=True)
class TransientSR430Acquisition:
    """Explicitly time-resolved SR430 gate, trigger delay/jitter, and calibration contract."""

    setpoints: ScanAxis
    time_bins: TimeBinSpec
    acquired_windows: tuple[int, ...]
    configuration: SR430Configuration
    calibration: SR430SyntheticCalibration | None
    synthetic_test_only: bool
    trigger_delay_s: float = 0.0
    trigger_jitter_std_s: float = 0.0
    quadrature_order: int = 5
    jitter_quadrature_order: int = 5
    adaptive_subintervals: bool = True
    quadrature_rtol: float = 1e-5
    max_subintervals_per_bin: int = 64
    resolve_ode_steps: bool = False
    random_seed: int | None = None

    def __post_init__(self) -> None:
        if not _is_finite_float(self.trigger_delay_s) or self.trigger_delay_s < 0.0:
            raise ValueError("trigger_delay_s must be a finite nonnegative number")
        if not _is_finite_float(self.trigger_jitter_std_s) or self.trigger_jitter_std_s < 0.0:
            raise ValueError("trigger_jitter_std_s must be a finite nonnegative number")
        if type(self.quadrature_order) is not int or not 2 <= self.quadrature_order <= 16:
            raise ValueError("quadrature_order must be an integer in [2, 16]")
        if (
            type(self.jitter_quadrature_order) is not int
            or not 3 <= self.jitter_quadrature_order <= 11
        ):
            raise ValueError("jitter_quadrature_order must be an integer in [3, 11]")
        if not _is_finite_float(self.quadrature_rtol) or self.quadrature_rtol <= 0.0:
            raise ValueError("quadrature_rtol must be finite and positive")
        if type(self.resolve_ode_steps) is not bool:
            raise ValueError("resolve_ode_steps must be a boolean")
        if self.resolve_ode_steps and not self.adaptive_subintervals:
            raise ValueError("ODE step resolution requires adaptive_subintervals")
        min_panels = 2 if self.resolve_ode_steps else 1
        max_panels = 1024 if self.resolve_ode_steps else 256
        if (
            type(self.max_subintervals_per_bin) is not int
            or not min_panels <= self.max_subintervals_per_bin <= max_panels
        ):
            raise ValueError(
                f"max_subintervals_per_bin must be an integer in [{min_panels}, {max_panels}]"
            )
        if self.random_seed is not None and (
            type(self.random_seed) is not int or self.random_seed < 0
        ):
            raise ValueError("random_seed must be a nonnegative integer or None")


@dataclass(frozen=True)
class TransientSR430Observation:
    """Time-resolved 2-D ``(setpoints x time_bins)`` synthetic SR430 count prediction."""

    setpoints_m: FloatArray
    wavelength_medium: WavelengthMedium
    time_bin_edges_s: FloatArray
    bin_live_time_s: FloatArray
    expected_counts_per_bin: FloatArray
    expected_total_counts: FloatArray
    sampled_counts_per_bin: IntArray | None
    peak_instantaneous_rate_counts_s: FloatArray
    trigger_delay_s: float
    trigger_jitter_std_s: float
    configuration_sha256: str
    per_trigger_jitter_extra_variance_per_bin: FloatArray | None = None
    per_trigger_bin_covariance: FloatArray | None = None
    jitter_support_sigma_halfwidth: float = 0.0
    jitter_tail_probability_outside_nodes: float = 0.0
    max_quadrature_subintervals_used: int = 1
    max_quadrature_rel_error_estimate: float = 0.0
    sampled_counts_semantics: Literal[
        "not_sampled",
        "poisson_at_expected_mean_no_jitter",
        "per_trigger_gh_multinomial_poisson",
    ] = "not_sampled"
    peak_rate_search_method: Literal["continuous_knot_and_bounded_search"] = (
        "continuous_knot_and_bounded_search"
    )
    observation_regime: Literal["transient_time_resolved_synthetic"] = (
        "transient_time_resolved_synthetic"
    )
    missing_physics: tuple[str, ...] = TRANSIENT_MISSING_PHYSICS
    evidence_level: Literal["E3"] = "E3"
    simulation_assumption_only: Literal[True] = True
    experimental_validation: Literal[False] = False


def _bind_transient_sr430_config(
    acquisition: TransientSR430Acquisition,
    calibration: SR430SyntheticCalibration,
    setpoints: ScanAxis,
    *,
    line_of_sight_m: float,
    source_bounds_m: tuple[float, float],
    sampling_fwhm_m: float,
    intrinsic_gaussian_sigma_pm: float,
    intrinsic_lorentz_hwhm_pm: float,
    source_grid_points: int,
    photon_energy_convention: PhotonEnergyConvention,
    clip_coordinate_roundoff: bool,
) -> str:
    cal_rec = asdict(calibration)
    cal_rec["response_axis"]["center_wavelengths_m"] = (
        calibration.response_axis.center_wavelengths_m.tolist()
    )
    payload = json.dumps(
        {
            "observation_regime": "transient_time_resolved_synthetic",
            "calibration": cal_rec,
            "setpoints_m": setpoints.center_wavelengths_m.tolist(),
            "wavelength_medium": setpoints.wavelength_medium.value,
            "time_bins": asdict(acquisition.time_bins),
            "acquired_windows": list(acquisition.acquired_windows),
            "trigger_delay_s": acquisition.trigger_delay_s,
            "trigger_jitter_std_s": acquisition.trigger_jitter_std_s,
            "quadrature_order": acquisition.quadrature_order,
            "jitter_quadrature_order": acquisition.jitter_quadrature_order,
            "adaptive_subintervals": acquisition.adaptive_subintervals,
            "quadrature_rtol": acquisition.quadrature_rtol,
            "max_subintervals_per_bin": acquisition.max_subintervals_per_bin,
            **({"resolve_ode_steps": True} if acquisition.resolve_ode_steps else {}),
            "random_seed": acquisition.random_seed,
            "synthetic_test_only": acquisition.synthetic_test_only,
            "line_of_sight_m": line_of_sight_m,
            "source_bounds_m": [float(source_bounds_m[0]), float(source_bounds_m[1])],
            "sampling_fwhm_m": sampling_fwhm_m,
            "intrinsic_gaussian_sigma_pm": intrinsic_gaussian_sigma_pm,
            "intrinsic_lorentz_hwhm_pm": intrinsic_lorentz_hwhm_pm,
            "source_grid_points": source_grid_points,
            "photon_energy_convention": photon_energy_convention.value,
            "clip_coordinate_roundoff": clip_coordinate_roundoff,
        },
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return f"sha256:{hashlib.sha256(payload.encode('utf-8')).hexdigest()}"


def integrate_transient_gate(
    evaluate: Callable[[FloatArray], FloatArray],
    *,
    t_a: float,
    t_b: float,
    drive_knots: FloatArray,
    gl_fracs: FloatArray,
    gl_norm_weights: FloatArray,
    output_size: int,
    baseline: float,
    adaptive: bool,
    max_panels: int,
    rtol: float,
    enforce_seed_budget: bool = True,
) -> tuple[FloatArray, FloatArray, int, float]:
    """Integrate a vector trajectory over seconds using knot-aware Gauss quadrature.

    Returns the integral, quadrature-node peak, final panel count and estimated
    maximum relative integration error. Continuous detector peak checks may
    refine the node peak independently of the quadrature error estimator.
    """
    if not math.isfinite(t_a) or not math.isfinite(t_b) or t_b <= t_a:
        raise ValueError("transient gate endpoints must be finite and strictly increasing")

    def _gl_panel_integral(t_lo: float, t_hi: float) -> tuple[FloatArray, FloatArray]:
        dt = t_hi - t_lo
        nodes = t_lo + dt * gl_fracs
        rates = evaluate(nodes)
        integral = dt * (gl_norm_weights @ rates)
        return np.asarray(integral, dtype=np.float64), np.max(rates, axis=0)

    # 1. Split at all supplied interior drive or dense-output knots.
    if adaptive and drive_knots.size > 0:
        inner_knots = drive_knots[(drive_knots > t_a) & (drive_knots < t_b)]
        edges = [t_a, *inner_knots.tolist(), t_b]
    else:
        edges = [t_a, t_b]
    subintervals: list[tuple[float, float]] = [
        (edges[i], edges[i + 1]) for i in range(len(edges) - 1) if edges[i + 1] > edges[i]
    ]

    seed_panel_count = len(subintervals) * (2 if adaptive and max_panels >= 2 else 1)
    if enforce_seed_budget and seed_panel_count > max_panels:
        raise ValueError("time knots exceed the transient gate integration panel budget")

    # 2. Largest-error-first adaptive bisection across subintervals.
    panel_cache: dict[tuple[float, float], tuple[FloatArray, FloatArray]] = {}

    def _get_panel(lo: float, hi: float) -> tuple[FloatArray, FloatArray]:
        key = (lo, hi)
        if key not in panel_cache:
            panel_cache[key] = _gl_panel_integral(lo, hi)
        return panel_cache[key]

    max_rel_est = 0.0
    if adaptive and max_panels >= 2:
        # Each entry: (lo, hi, fine_integral, err_vec, peak_vec)
        def _eval_split(
            lo: float, hi: float
        ) -> tuple[float, float, FloatArray, FloatArray, FloatArray]:
            coarse, _ = _get_panel(lo, hi)
            mid = 0.5 * (lo + hi)
            if mid <= lo or mid >= hi:
                return lo, hi, coarse, np.zeros_like(coarse), _get_panel(lo, hi)[1]
            l_val, l_pk = _get_panel(lo, mid)
            r_val, r_pk = _get_panel(mid, hi)
            fine = l_val + r_val
            err = np.abs(fine - coarse)
            return lo, hi, fine, err, np.maximum(l_pk, r_pk)

        entries = [_eval_split(lo, hi) for lo, hi in subintervals]
        while len(entries) * 2 + 2 <= max_panels:
            tot_est = np.sum([e[2] for e in entries], axis=0)
            scale = np.maximum(np.abs(tot_est), 1e-30)
            tot_rel_err = float(np.max(np.sum([e[3] for e in entries], axis=0) / scale))
            if tot_rel_err <= rtol:
                break
            panel_scores = [float(np.max(e[3] / scale)) for e in entries]
            worst_idx = int(np.argmax(panel_scores))
            lo, hi, _, _, _ = entries[worst_idx]
            mid = 0.5 * (lo + hi)
            if mid <= lo or mid >= hi or panel_scores[worst_idx] == 0.0:
                break
            entries.pop(worst_idx)
            entries.append(_eval_split(lo, mid))
            entries.append(_eval_split(mid, hi))

        tot_est = np.sum([e[2] for e in entries], axis=0)
        scale = np.maximum(np.abs(tot_est), 1e-30)
        tot_err = np.sum([e[3] for e in entries], axis=0)
        max_rel_est = float(np.max(tot_err / scale))
        total_counts = np.asarray(tot_est, dtype=np.float64)
        peak_rate = np.full(output_size, baseline, dtype=np.float64)
        for _, _, _, _, pk in entries:
            peak_rate = np.maximum(peak_rate, pk)
        n_panels_used = len(entries) * 2
    else:
        total_counts = np.zeros(output_size, dtype=np.float64)
        peak_rate = np.full(output_size, baseline, dtype=np.float64)
        for lo, hi in subintervals:
            seg_counts, seg_peak = _get_panel(lo, hi)
            total_counts += seg_counts
            peak_rate = np.maximum(peak_rate, seg_peak)
        n_panels_used = len(subintervals)

    return total_counts, peak_rate, n_panels_used, max_rel_est


def observe_transient_sr430(
    solution: TransientCRSolution,
    atomic: AtomicSnapshot,
    acquisition: TransientSR430Acquisition,
    *,
    line_of_sight_m: float | None = None,
    wavelength_medium: Literal[WavelengthMedium.AIR, WavelengthMedium.VACUUM],
    source_bounds_m: tuple[float, float],
    sampling_fwhm_m: float,
    intrinsic_gaussian_sigma_pm: float,
    intrinsic_lorentz_hwhm_pm: float = 0.0,
    source_grid_points: int = 1001,
    photon_energy_convention: PhotonEnergyConvention = LEGACY_PHOTON_ENERGY_CONVENTION,
) -> TransientSR430Observation:
    """Integrate optically thin transient CR emission over delayed/jittered SR430 gate bins."""
    if not acquisition.synthetic_test_only or acquisition.calibration is None:
        raise ScanAcquisitionBlockedError(
            "sr430_calibration_required",
            "transient SR430 observation requires a synthetic_test_only flag and calibration",
        )
    calibration = acquisition.calibration
    if acquisition.configuration != calibration.configuration:
        raise ValueError("SR430 acquisition and calibration configuration differ")
    medium = WavelengthMedium(wavelength_medium)
    if medium not in (WavelengthMedium.AIR, WavelengthMedium.VACUUM):
        raise ValueError("wavelength_medium must be AIR or VACUUM")

    los_m = solution.line_of_sight_m if line_of_sight_m is None else line_of_sight_m
    if not _is_finite_float(los_m) or los_m <= 0.0:
        raise ValueError("line_of_sight_m must be finite and positive")
    if not math.isclose(los_m, solution.line_of_sight_m, rel_tol=1e-12, abs_tol=0.0):
        raise ValueError(
            f"line_of_sight_m={los_m:.6g} m differs from solved drive line_of_sight_m="
            f"{solution.line_of_sight_m:.6g} m"
        )
    if not _is_finite_float(sampling_fwhm_m) or sampling_fwhm_m <= 0.0:
        raise ValueError("sampling_fwhm_m must be finite and positive")
    if (
        not _is_finite_float(intrinsic_gaussian_sigma_pm)
        or intrinsic_gaussian_sigma_pm < 0.0
        or not _is_finite_float(intrinsic_lorentz_hwhm_pm)
        or intrinsic_lorentz_hwhm_pm < 0.0
        or (intrinsic_gaussian_sigma_pm == 0.0 and intrinsic_lorentz_hwhm_pm == 0.0)
    ):
        raise ValueError("intrinsic line widths must be finite, nonnegative, and > 0")
    if type(source_grid_points) is not int or source_grid_points < 2:
        raise ValueError("source_grid_points must be an integer >= 2")

    setpoints = ScanAxis(
        acquisition.setpoints.center_wavelengths_m.copy(),
        acquisition.setpoints.wavelength_medium,
    )
    setpoints.center_wavelengths_m.setflags(write=False)
    if (
        setpoints.wavelength_medium is not medium
        or calibration.response_axis.wavelength_medium is not medium
    ):
        raise ValueError("SR430 source, scan, and calibration wavelength media must match")

    timing = acquisition.time_bins
    if type(timing.bin_count) is not int or not 1 <= timing.bin_count <= 200_000:
        raise ValueError("transient SR430 bin_count must be an integer in [1, 200000]")
    if len(acquisition.acquired_windows) != setpoints.center_wavelengths_m.size or any(
        type(w) is not int or w <= 0 for w in acquisition.acquired_windows
    ):
        raise ValueError("transient SR430 requires one positive integer window count per setpoint")

    n_setpoints = setpoints.center_wavelengths_m.size
    n_bins = timing.bin_count
    n_q = acquisition.quadrature_order
    n_j = acquisition.jitter_quadrature_order if acquisition.trigger_jitter_std_s > 0.0 else 1
    effective_sub = (
        acquisition.max_subintervals_per_bin if acquisition.adaptive_subintervals else 1
    )
    drive_knots = np.asarray(solution.drive_knots_s, dtype=np.float64)
    ode_steps = (
        solution.ode_step_times_s
        if solution.ode_step_times_s is not None
        else np.asarray(solution.time_s, dtype=np.float64)
    )
    integration_knots = (
        np.union1d(drive_knots, ode_steps) if acquisition.resolve_ode_steps else drive_knots
    )
    probe_cost = max(17, 2 * n_q + 1) + 40 * n_setpoints
    budgeted_sub = min(4, effective_sub) if acquisition.resolve_ode_steps else effective_sub
    est_workload = n_bins * n_j * (n_setpoints * n_q * budgeted_sub + probe_cost)
    if acquisition.adaptive_subintervals:
        # Across disjoint bins each interior knot can seed at most one split per jitter node.
        est_workload += n_j * len(integration_knots) * (2 * n_setpoints * n_q + 1)
    if est_workload > _MAX_TRANSIENT_EVAL_WORKLOAD:
        raise ValueError(
            "transient SR430 quadrature/peak-search workload exceeds CPU/memory budget "
            f"({est_workload} > {_MAX_TRANSIENT_EVAL_WORKLOAD})"
        )

    shifted_edges = (
        timing.time_zero_s
        + acquisition.trigger_delay_s
        + np.arange(n_bins + 1, dtype=np.float64) * timing.bin_width_s
    )
    if not np.all(np.isfinite(shifted_edges)) or not np.all(np.diff(shifted_edges) > 0.0):
        raise ValueError("transient SR430 shifted time-bin edges must be strictly increasing")

    # Build Gauss-Legendre bin nodes and optional Gauss-Hermite trigger-jitter shifts.
    gl_nodes, gl_weights = np.polynomial.legendre.leggauss(n_q)
    gl_fracs = 0.5 * (gl_nodes + 1.0)
    gl_norm_weights = 0.5 * gl_weights  # sums to 1.0 over each bin

    if acquisition.trigger_jitter_std_s > 0.0:
        gh_nodes, gh_weights = np.polynomial.hermite.hermgauss(n_j)
        jitter_shifts_s = np.sqrt(2.0) * acquisition.trigger_jitter_std_s * gh_nodes
        jitter_weights = gh_weights / np.sqrt(np.pi)  # sums to 1.0
        max_gh = float(np.max(np.abs(gh_nodes)))
        jitter_support_sigma = float(math.sqrt(2.0) * max_gh)
        jitter_tail_prob = float(math.erfc(max_gh))
    else:
        jitter_shifts_s = np.array([0.0], dtype=np.float64)
        jitter_weights = np.array([1.0], dtype=np.float64)
        jitter_support_sigma = 0.0
        jitter_tail_prob = 0.0

    # Check BOTH full shifted gate endpoints (incl. jitter shifts) AND quadrature nodes (C2).
    t_sol_lo = float(solution.time_s[0])
    t_sol_hi = float(solution.time_s[-1])
    time_tol = 32.0 * np.finfo(np.float64).eps * max(abs(t_sol_lo), abs(t_sol_hi), 1.0)
    gate_lo_req = float(shifted_edges[0] + np.min(jitter_shifts_s))
    gate_hi_req = float(shifted_edges[-1] + np.max(jitter_shifts_s))
    if gate_lo_req < t_sol_lo - time_tol or gate_hi_req > t_sol_hi + time_tol:
        raise ValueError(
            f"transient SR430 gate/jitter window [{gate_lo_req:.6e}, {gate_hi_req:.6e}] s lies "
            f"outside solved ODE time span [{t_sol_lo:.6e}, {t_sol_hi:.6e}] s"
        )

    bin_starts = shifted_edges[:-1]
    bin_ends = shifted_edges[1:]

    lower_m, upper_m = source_bounds_m
    if not (_is_finite_float(lower_m) and _is_finite_float(upper_m) and 0.0 < lower_m < upper_m):
        raise ValueError("source_bounds_m must be finite, positive, and strictly increasing")
    sigma_m = intrinsic_gaussian_sigma_pm * 1e-12
    gamma_m = intrinsic_lorentz_hwhm_pm * 1e-12
    wavelength_m = _build_m2_adaptive_source_grid(
        atomic,
        wavelength_medium=wavelength_medium,
        lower_m=lower_m,
        upper_m=upper_m,
        sampling_fwhm_m=sampling_fwhm_m,
        gaussian_sigma_m=sigma_m,
        lorentz_hwhm_m=gamma_m,
        source_grid_points=source_grid_points,
    )
    # Check source sampling resolves the monochromator passband (matches observe_exit_spectrum).
    rounding_m = 32.0 * np.finfo(np.float64).eps * wavelength_m[-1]
    max_step = float(np.max(np.diff(wavelength_m)))
    if max_step > calibration.monochromator_passband_m / 6.0 + rounding_m:
        raise ValueError("source sampling does not resolve the SR430 monochromator passband")

    # Compute exact linear count-rate basis B[s, u] (counts s^-1 per m^-3 of upper state u)
    # by delegating directly to atomic_cr_spectrum and predict_synthetic_sr430_counts.
    state_index = {sid: idx for idx, sid in enumerate(solution.state_ids)}
    upper_ids = tuple(sorted({tr.upper_level_id for tr in atomic.transitions}))
    missing_states = [uid for uid in upper_ids if uid not in state_index]
    if missing_states:
        raise ValueError(
            f"TransientCRSolution is missing radiating upper state(s): {missing_states}"
        )

    unit_basis = np.zeros((n_setpoints, len(solution.state_ids)), dtype=np.float64)
    cal_for_basis = SR430SyntheticCalibration(
        configuration=calibration.configuration,
        response_axis=calibration.response_axis,
        quantum_efficiency=calibration.quantum_efficiency,
        collection_etendue_m2_sr=calibration.collection_etendue_m2_sr,
        monochromator_passband_m=calibration.monochromator_passband_m,
        monochromator_transmission=calibration.monochromator_transmission,
        wavelength_offset_m=calibration.wavelength_offset_m,
        dark_rate_counts_s=0.0,
        maximum_linear_rate_counts_s=1e300,
    )
    probe_time = TimeBinSpec(bin_width_s=1.0, bin_count=1, time_zero_s=0.0)
    probe_windows = (1,) * n_setpoints
    source_axis = ScanAxis(wavelength_m, medium)

    for uid in upper_ids:
        unit_pop = {
            level.level_id: (1.0 if level.level_id == uid else 0.0) for level in atomic.levels
        }
        spec_u = atomic_cr_spectrum(
            atomic,
            atomic.transitions,
            wavelength_m,
            population_by_level_m3=unit_pop,
            line_of_sight_m=los_m,
            gaussian_sigma_m=sigma_m,
            lorentz_hwhm_m=gamma_m,
            wavelength_medium=medium,
            photon_energy_convention=photon_energy_convention,
        )
        pred_u = predict_synthetic_sr430_counts(
            source_axis=source_axis,
            spectral_radiance_W_m2_sr_m=spec_u.spectral_density_W_m2_sr_m,
            setpoints=setpoints,
            time_bins=probe_time,
            acquired_windows=probe_windows,
            configuration=acquisition.configuration,
            calibration=cal_for_basis,
            synthetic_test_only=True,
            rng=None,
            clip_coordinate_roundoff=True,
        )
        unit_basis[:, state_index[uid]] = pred_u.signal_rate_counts_s

    # Knot-aware adaptive composite Gauss-Legendre integration + verifiable continuous peak search.
    dark_rate = float(calibration.dark_rate_counts_s)

    def _rates_at_times(t_arr: FloatArray) -> FloatArray:
        pops = solution.evaluate_at(t_arr)  # (T, N)
        rates = pops @ unit_basis.T + dark_rate  # (T, S)
        if not np.all(np.isfinite(rates)):
            raise ValueError("transient SR430 instantaneous count rates overflowed to non-finite")
        return np.asarray(rates, dtype=np.float64)

    def _integrate_and_peak_interval(
        t_a: float, t_b: float
    ) -> tuple[FloatArray, FloatArray, int, float]:
        total_counts, peak_rate, n_panels_used, max_rel_est = integrate_transient_gate(
            _rates_at_times,
            t_a=t_a, t_b=t_b, drive_knots=integration_knots,
            gl_fracs=gl_fracs, gl_norm_weights=gl_norm_weights,
            output_size=n_setpoints, baseline=dark_rate,
            adaptive=acquisition.adaptive_subintervals,
            max_panels=effective_sub,
            rtol=acquisition.quadrature_rtol,
            # Preserve legacy drive-knot behavior; the new virtual path uses a strict budget.
            enforce_seed_budget=acquisition.resolve_ode_steps,
        )
        if acquisition.resolve_ode_steps and max_rel_est > acquisition.quadrature_rtol:
            raise ValueError(f"transient PMT gate quadrature did not converge ({max_rel_est:.3g})")

        # 3. Verifiable continuous peak search: union of endpoints, drive knots, ODE step times,
        #    and dense samples, followed by bounded scalar refinement around top discrete peak.
        probe_parts: list[FloatArray] = [
            np.array([t_a, t_b], dtype=np.float64),
            np.linspace(t_a, t_b, max(17, 2 * n_q + 1), dtype=np.float64),
        ]
        if drive_knots.size > 0:
            inner_d = drive_knots[(drive_knots > t_a) & (drive_knots < t_b)]
            if inner_d.size > 0:
                probe_parts.append(inner_d)
        if ode_steps.size > 0:
            inner_o = ode_steps[(ode_steps > t_a) & (ode_steps < t_b)]
            if inner_o.size > 0:
                probe_parts.append(inner_o)
        probe_times = np.unique(np.concatenate(probe_parts))
        probe_rates = _rates_at_times(probe_times)  # (P, S)
        peak_rate = np.maximum(peak_rate, np.max(probe_rates, axis=0))

        # Bounded continuous refinement around the discrete maximizing time for each setpoint.
        if probe_times.size >= 3:
            width = max(t_b - t_a, 1e-15)
            for s_idx in range(n_setpoints):
                best_i = int(np.argmax(probe_rates[:, s_idx]))
                br_lo = float(probe_times[max(0, best_i - 1)])
                br_hi = float(probe_times[min(probe_times.size - 1, best_i + 1)])
                if br_hi > br_lo:
                    basis_row = unit_basis[s_idx]

                    def _neg_rate(
                        t_scalar: float, _row: FloatArray = basis_row
                    ) -> float:
                        pop_t = solution.evaluate_at(t_scalar)
                        return -(float(np.dot(pop_t, _row)) + dark_rate)

                    opt = minimize_scalar(
                        _neg_rate,
                        bounds=(br_lo, br_hi),
                        method="bounded",
                        options={"xatol": 1e-10 * width, "maxiter": 40},
                    )
                    if opt.success and math.isfinite(float(opt.fun)):
                        peak_rate[s_idx] = max(peak_rate[s_idx], -float(opt.fun))

        return total_counts, peak_rate, n_panels_used, max_rel_est

    # Single-window integrated counts lambda[s, b, j] and verified continuous peak rate[s, b].
    single_window_counts = np.empty((n_setpoints, n_bins, n_j), dtype=np.float64)
    peak_inst_rate = np.full((n_setpoints, n_bins), dark_rate, dtype=np.float64)
    max_sub_used = 1
    max_quad_rel_err = 0.0
    work_used = 0

    for b_idx in range(n_bins):
        t0_b = float(bin_starts[b_idx])
        t1_b = float(bin_ends[b_idx])
        for j_idx in range(n_j):
            shift = float(jitter_shifts_s[j_idx])
            counts_sbj, peak_sbj, n_sub, rel_est = _integrate_and_peak_interval(
                t0_b + shift, t1_b + shift
            )
            single_window_counts[:, b_idx, j_idx] = counts_sbj
            peak_inst_rate[:, b_idx] = np.maximum(peak_inst_rate[:, b_idx], peak_sbj)
            max_sub_used = max(max_sub_used, n_sub)
            max_quad_rel_err = max(max_quad_rel_err, rel_est)
            if acquisition.resolve_ode_steps:
                work_used += 2 * n_sub * n_q * n_setpoints + probe_cost
                if work_used > _MAX_TRANSIENT_EVAL_WORKLOAD:
                    raise ValueError("transient PMT quadrature exceeded the aggregate work budget")

    if float(np.max(peak_inst_rate)) > calibration.maximum_linear_rate_counts_s:
        raise ScanAcquisitionBlockedError(
            "sr430_linear_rate_exceeded",
            f"transient peak instantaneous count rate {float(np.max(peak_inst_rate)):.3e} s^-1 "
            f"exceeds SR430 linear limit {calibration.maximum_linear_rate_counts_s:.3e} s^-1",
        )

    # Exact expectation and Law-of-Total-Covariance extra variance / inter-bin covariance
    # across W_s independent triggered sweeps with random jitter delta_t ~ N(0, sigma^2).
    mean_single_window = np.einsum("sbj,j->sb", single_window_counts, jitter_weights)
    windows_arr = np.asarray(acquisition.acquired_windows, dtype=np.float64)[:, None]
    bin_live_time_s = windows_arr * timing.bin_width_s * np.ones((1, n_bins), dtype=np.float64)
    expected_per_bin = np.asarray(windows_arr * mean_single_window, dtype=np.float64)
    expected_total = np.asarray(np.sum(expected_per_bin, axis=1), dtype=np.float64)

    centered = single_window_counts - mean_single_window[:, :, None]  # (S, B, J)
    jitter_extra_var = np.asarray(
        windows_arr * np.einsum("sbj,sbj,j->sb", centered, centered, jitter_weights),
        dtype=np.float64,
    )
    bin_cov: FloatArray | None = None
    if n_bins <= 256:
        jitter_cov = (
            windows_arr[:, :, None]
            * np.einsum("saj,sbj,j->sab", centered, centered, jitter_weights)
        )
        bin_cov = np.asarray(jitter_cov, dtype=np.float64)
        for s_idx in range(n_setpoints):
            bin_cov[s_idx] += np.diag(expected_per_bin[s_idx])
        bin_cov.setflags(write=False)

    if not (
        np.all(np.isfinite(bin_live_time_s))
        and np.all(np.isfinite(expected_per_bin))
        and np.all(np.isfinite(expected_total))
        and np.all(np.isfinite(jitter_extra_var))
        and (bin_cov is None or np.all(np.isfinite(bin_cov)))
    ):
        raise ValueError("transient SR430 expected counts or covariance overflowed to non-finite")

    sampled_per_bin: IntArray | None = None
    sampled_semantics: Literal[
        "not_sampled",
        "poisson_at_expected_mean_no_jitter",
        "per_trigger_gh_multinomial_poisson",
    ] = "not_sampled"
    if acquisition.random_seed is not None:
        if float(np.max(expected_per_bin)) > _MAX_POISSON_LAMBDA:
            raise ValueError(
                f"expected_counts_per_bin max {float(np.max(expected_per_bin)):.3e} exceeds "
                f"safe Poisson sampling limit {_MAX_POISSON_LAMBDA:.1e}"
            )
        rng = np.random.default_rng(acquisition.random_seed)
        if acquisition.trigger_jitter_std_s > 0.0:
            # Exact Law-of-Total-Covariance per-trigger sampling over GH jitter weights:
            # K ~ Multinomial(W_s, jitter_weights), C_{s,b} = sum_j Poisson(K_j * lambda_{s,b,j}).
            sampled_arr = np.zeros((n_setpoints, n_bins), dtype=np.int64)
            norm_w = jitter_weights / np.sum(jitter_weights)
            for s_idx, n_win in enumerate(acquisition.acquired_windows):
                k_counts = rng.multinomial(n_win, norm_w)
                lam_sb = np.einsum("bj,j->b", single_window_counts[s_idx], k_counts)
                if float(np.max(lam_sb)) > _MAX_POISSON_LAMBDA:
                    raise ValueError(
                        "jittered per-trigger Poisson rate exceeded safe sampling limit"
                    )
                sampled_arr[s_idx] = rng.poisson(np.maximum(lam_sb, 0.0))
            sampled_per_bin = sampled_arr
            sampled_semantics = "per_trigger_gh_multinomial_poisson"
        else:
            sampled_per_bin = np.asarray(rng.poisson(expected_per_bin), dtype=np.int64)
            sampled_semantics = "poisson_at_expected_mean_no_jitter"
        sampled_per_bin.setflags(write=False)

    shifted_edges.setflags(write=False)
    bin_live_time_s.setflags(write=False)
    expected_per_bin.setflags(write=False)
    expected_total.setflags(write=False)
    peak_inst_rate.setflags(write=False)
    jitter_extra_var.setflags(write=False)

    config_sha = _bind_transient_sr430_config(
        acquisition,
        calibration,
        setpoints,
        line_of_sight_m=los_m,
        source_bounds_m=(lower_m, upper_m),
        sampling_fwhm_m=sampling_fwhm_m,
        intrinsic_gaussian_sigma_pm=intrinsic_gaussian_sigma_pm,
        intrinsic_lorentz_hwhm_pm=intrinsic_lorentz_hwhm_pm,
        source_grid_points=source_grid_points,
        photon_energy_convention=photon_energy_convention,
        clip_coordinate_roundoff=True,
    )
    return TransientSR430Observation(
        setpoints_m=setpoints.center_wavelengths_m,
        wavelength_medium=medium,
        time_bin_edges_s=shifted_edges,
        bin_live_time_s=bin_live_time_s,
        expected_counts_per_bin=expected_per_bin,
        expected_total_counts=expected_total,
        sampled_counts_per_bin=sampled_per_bin,
        peak_instantaneous_rate_counts_s=peak_inst_rate,
        trigger_delay_s=acquisition.trigger_delay_s,
        trigger_jitter_std_s=acquisition.trigger_jitter_std_s,
        configuration_sha256=config_sha,
        per_trigger_jitter_extra_variance_per_bin=jitter_extra_var,
        per_trigger_bin_covariance=bin_cov,
        jitter_support_sigma_halfwidth=jitter_support_sigma,
        jitter_tail_probability_outside_nodes=jitter_tail_prob,
        max_quadrature_subintervals_used=max_sub_used,
        max_quadrature_rel_error_estimate=max_quad_rel_err,
        sampled_counts_semantics=sampled_semantics,
    )
