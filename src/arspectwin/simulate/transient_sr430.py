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
from dataclasses import asdict, dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray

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
    if n_setpoints * n_bins * n_q * n_j > _MAX_TRANSIENT_EVAL_WORKLOAD:
        raise ValueError(
            "transient SR430 quadrature workload exceeds memory budget "
            f"({n_setpoints * n_bins * n_q * n_j} > {_MAX_TRANSIENT_EVAL_WORKLOAD})"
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
    else:
        jitter_shifts_s = np.array([0.0], dtype=np.float64)
        jitter_weights = np.array([1.0], dtype=np.float64)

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
    quad_times = bin_starts[:, None] + timing.bin_width_s * gl_fracs[None, :]  # (B, Q)
    all_times = quad_times[:, :, None] + jitter_shifts_s[None, None, :]  # (B, Q, J)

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

    # Evaluate populations at every (B, Q, J) quadrature node and compute instantaneous rates.
    flat_pops = solution.evaluate_at(all_times.reshape(-1))  # (B*Q*J, N)
    sig_rates = (flat_pops @ unit_basis.T).reshape(n_bins, n_q, n_j, n_setpoints)
    total_rates = np.transpose(sig_rates, (3, 0, 1, 2)) + calibration.dark_rate_counts_s
    if not np.all(np.isfinite(total_rates)):
        raise ValueError("transient SR430 instantaneous count rates overflowed to non-finite")

    peak_inst_rate = np.max(total_rates, axis=(2, 3))  # (S, B)
    if float(np.max(peak_inst_rate)) > calibration.maximum_linear_rate_counts_s:
        raise ScanAcquisitionBlockedError(
            "sr430_linear_rate_exceeded",
            f"transient peak instantaneous count rate {float(np.max(peak_inst_rate)):.3e} s^-1 "
            f"exceeds SR430 linear limit {calibration.maximum_linear_rate_counts_s:.3e} s^-1",
        )

    # Average instantaneous rate over Gauss-Legendre bin nodes and Gauss-Hermite jitter weights.
    mean_bin_rate = np.einsum("sbqj,q,j->sb", total_rates, gl_norm_weights, jitter_weights)
    windows_arr = np.asarray(acquisition.acquired_windows, dtype=np.float64)[:, None]
    bin_live_time_s = windows_arr * timing.bin_width_s * np.ones((1, n_bins), dtype=np.float64)
    expected_per_bin = np.asarray(mean_bin_rate * bin_live_time_s, dtype=np.float64)
    expected_total = np.asarray(np.sum(expected_per_bin, axis=1), dtype=np.float64)
    if not (
        np.all(np.isfinite(bin_live_time_s))
        and np.all(np.isfinite(expected_per_bin))
        and np.all(np.isfinite(expected_total))
    ):
        raise ValueError("transient SR430 expected counts or live time overflowed to non-finite")

    sampled_per_bin: IntArray | None = None
    if acquisition.random_seed is not None:
        if float(np.max(expected_per_bin)) > _MAX_POISSON_LAMBDA:
            raise ValueError(
                f"expected_counts_per_bin max {float(np.max(expected_per_bin)):.3e} exceeds "
                f"safe Poisson sampling limit {_MAX_POISSON_LAMBDA:.1e}"
            )
        rng = np.random.default_rng(acquisition.random_seed)
        sampled_per_bin = np.asarray(rng.poisson(expected_per_bin), dtype=np.int64)
        sampled_per_bin.setflags(write=False)

    shifted_edges.setflags(write=False)
    bin_live_time_s.setflags(write=False)
    expected_per_bin.setflags(write=False)
    expected_total.setflags(write=False)
    peak_inst_rate.setflags(write=False)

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
    )
